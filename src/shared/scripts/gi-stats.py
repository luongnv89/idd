#!/usr/bin/env python3
# gi-requires: references/scripts/gi-gh.py
"""Report run outcomes, the post-merge look-back and the scorecard from the run log.

`/auto-pilot --stats` runs this from the repository root. It reads
`.idd/runs.jsonl` (plus the newest rotated `runs-*.jsonl` segments) and one
`git log` walk of the default branch, and prints:

  - run outcomes: rows, outcome counts, success rate, unexplained QA ceiling
    breaches, the slowest recorded phase;
  - the look-back after merge (VW19, issue #568), per release and in total:
    merged runs, unconfirmed merges, reverts, reopened issues, follow-up bugs,
    planned follow-ups, and the flagged count and rate; then the discovered
    issues those runs opened, per resolved issue, and the deepest
    `Discovered in` chain among them;
  - the scorecard (issue #724): the first-pass review PASS rate
    (`first_review`), review/fix rounds per PR (`qa_cycles`) and tokens per
    issue, where the run log records them; a metric with no data is `n/a`
    with its reason, never 0;
  - per label: every metric above again for each label of the runs' issues,
    read from the issue page the look-back already fetches.

It is read-only. It never opens a file for writing, creates a directory, takes
a lock, writes a cache, fetches, or switches a branch; every git call runs with
GIT_OPTIONAL_LOCKS=0, so not even git's opportunistic index refresh writes.

One source. The collectors are a verbatim mirror of `scripts/idd-lint.py`:
idd-lint stays a self-contained single file that users `curl` and run, and this
script carries the same function source byte for byte, so the two reports
cannot drift. `tests/test-stats-573.sh` compares every mirrored definition and
the two reports' `runs` and `lookback` objects on one fixture.

The walked ref. By default the walk is `origin/<default>` when that
remote-tracking ref exists, else the local default branch (`origin/HEAD`, else
`main`, else `master`). `--branch REF` walks REF instead. The report names the
ref, its tip sha and its commit date. When the local default branch and
`origin/<default>` differ, or a logged run's merge commit on GitHub is not in
the walk, it warns: the remote-tracking ref is only as fresh as the last
`git fetch`, which this script never runs.

GitHub. Unless `--no-github` is given, exactly two read-only gh calls fetch the
look-back pages, through gi-gh.py; the scorecard and the per-label breakdown
read the same pages and add no call:

    gh pr list --state merged --limit <limit> --json number,body,mergedAt,mergeCommit
    gh issue list --state all --limit <max(limit, 500)> --json <ISSUE_PAGE_FIELDS>

idd-lint reaches the same two pages only behind its normalization sections;
this script fetches them directly, deliberately, because those sections are not
part of this report. When gh is missing, unauthenticated or offline, the report
says why under `github_skipped`, and the GitHub-only counts are null, never 0;
`by_label` is null too, because the labels come from the issue page.

Output. A compact text report by default. `--json` prints one object, keys
sorted:

    {"by_label": {"<label>": {"runs", "lookback", "scorecard"}} | null,
     "github_skipped": null | "<reason>", "lookback": {...} | null,
     "runs": {...} | null, "scorecard": {...} | null,
     "walked": {"ref", "sha", "date"} | null, "warnings": [...]}

`runs`, `lookback`, `scorecard` and `by_label` have exactly the shape of
`idd-lint stats --json`. Every count is traceable: `runs.row_issues` names the
issue of each row behind a run count; `lookback.prs`, and `prs` in each
`lookback.by_release` bucket, list the PRs behind the look-back counts,
`keyed_by` included; `discovered` in `lookback.total` and in each bucket
lists the discovered issues per PR and the issues of the deepest chain; and
`scorecard.success`, `scorecard.first_pass.prs`,
`scorecard.review_rounds.by_pr` and `scorecard.tokens_per_issue.by_issue` list
the issues and PRs behind the scorecard.

Exit codes
  0  a report was printed — also for an empty or missing run log, and for
     QA ceiling breaches, which are data here, not a verdict
  2  usage error, including a --branch that does not resolve
  4  cannot complete — not inside a git repository, or no git on PATH
     (stderr: `⚠ gi-stats: <reason>`). Callers count the run log by hand.

Authored at src/shared/scripts/gi-stats.py — do not edit installed copies;
edit the source and run ./scripts/build.sh.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import runpy
import statistics
import subprocess
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

_RUN_GH = runpy.run_path(str(Path(__file__).with_name("gi-gh.py")))["run_gh"]


class Unavailable(Exception):
    """The report cannot be produced — exit 4."""


class UsageError(Exception):
    """A command-line value is unusable — exit 2."""


# --- Mirrored from scripts/idd-lint.py -----------------------------------------
# Byte-identical definitions; tests/test-stats-573.sh (T3) fails on any drift.
# Change them in scripts/idd-lint.py first, then copy the definition here.

SECTION_RE = re.compile(r"^## +(.+?)\s*$")
CONFIDENCE_RE = re.compile(r"\((?:high|medium) confidence\)|\(needs review\)")
SOFT_COMMAND_TIMEOUT_SECONDS = 60
MIN_ISSUE_FETCH_LIMIT = 500
DEFAULT_GITHUB_FETCH_LIMIT = 200
MAX_RUN_SEGMENTS = 10


def split_sections(text: str) -> dict[str, str]:
    """Split a markdown body into {heading: content} on `## ` headings.
    Content before the first heading is stored under ''. First heading wins
    on duplicates."""
    sections: dict[str, str] = {}
    current = ""
    buf: list[str] = []
    for line in text.splitlines():
        m = SECTION_RE.match(line)
        if m:
            if current not in sections:
                sections[current] = "\n".join(buf)
            current = m.group(1)
            buf = []
        else:
            buf.append(line)
    if current not in sections:
        sections[current] = "\n".join(buf)
    return sections


def strip_confidence(value: str) -> str:
    return CONFIDENCE_RE.sub("", value).strip()


def first_content_line(text: str) -> str:
    for line in text.splitlines():
        if line.strip():
            return line.strip()
    return ""


# The `Discovered in` marker grammar (§2.2), for the discovered-issue chains.
CLAUSE_RE = re.compile(r"(?i)\b(?:depends\s+on|blocked\s+by|discovered\s+in|part\s+of)\b")
PROVENANCE_CLAUSE_RE = re.compile(r"(?i)^discovered\s+in\b")
CROSS_REPO_TOKEN_RE = re.compile(r"(?<![\w.#/-])[\w.-]+/[\w.-]+#\d+")
BARE_ISSUE_RE = re.compile(r"(?<![\w/])#\d+(?:/#\d+)*")


def _clause_segments(line: str, clause_re: re.Pattern[str]) -> list[str]:
    """The text owned by clauses of one kind, mirroring gi-deps.py: a mixed
    line is cut at marker starts, while a one-marker line keeps the historical
    whole-line scan."""
    markers = list(CLAUSE_RE.finditer(line))
    if not markers:
        return []
    if len(markers) == 1:
        return [line] if clause_re.match(markers[0].group(0)) else []
    segments = []
    for index, marker in enumerate(markers):
        if clause_re.match(marker.group(0)):
            end = markers[index + 1].start() if index + 1 < len(markers) else len(line)
            segments.append(line[marker.start():end])
    return segments


def _local_issue_refs(text: str) -> list[str]:
    refs: list[str] = []
    local_segment = CROSS_REPO_TOKEN_RE.sub(" ", text)
    for run in BARE_ISSUE_RE.finditer(local_segment):
        for digits in re.findall(r"\d+", run.group()):
            refs.append("".join(str(unicodedata.decimal(c)) for c in digits).lstrip("0") or "0")
    return refs


def provenance_sources(body: str) -> list[str]:
    """The local numbers a body's `Discovered in` markers name (§2.2), each once, in order."""
    sources: list[str] = []
    seen: set[str] = set()
    for line in body.splitlines():
        for segment in _clause_segments(line, PROVENANCE_CLAUSE_RE):
            for ref in _local_issue_refs(segment):
                if ref not in seen:
                    seen.add(ref)
                    sources.append(ref)
    return sources


def _outside_provenance(body: str) -> str:
    """A body with the text of its `Discovered in` markers (§2.2) blanked out,
    from the marker on, so a reference that is only an issue's provenance is not
    read as a mention."""
    kept = []
    for line in body.splitlines():
        for segment in _clause_segments(line, PROVENANCE_CLAUSE_RE):
            start = CLAUSE_RE.search(segment).start()
            line = line.replace(segment, segment[:start] + " ", 1)
        kept.append(line)
    return "\n".join(kept)


CLOSING_KEYWORD_RE = r"(?i)\b(close[sd]?|fix(e[sd])?|resolve[sd]?)\s+#{n}\b"
SUCCESS_OUTCOMES = {"success", "merged"}
SKIP_OUTCOMES = {"skipped", "already_resolved", "revert_opened", "break_glass_merged"}
ISSUE_PAGE_FIELDS = "number,body,state,stateReason,createdAt,labels,title"


def _run_soft(cmd: list[str], input_text: str | None = None) -> str | None:
    """Run a command, returning stdout or None on any failure (soft probe)."""
    try:
        proc = subprocess.run(
            cmd,
            input=input_text,
            capture_output=True,
            text=True,
            timeout=SOFT_COMMAND_TIMEOUT_SECONDS,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None
    return proc.stdout if proc.returncode == 0 else None


def _merged_at_epoch(value: object) -> int | None:
    """`2026-08-14T19:33:53Z` → Unix timestamp; None when unparsable."""
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None
    return int(dt.replace(tzinfo=timezone.utc).timestamp())


def _pct(n: int, d: int) -> int | None:
    return round(100 * n / d) if d else None


def _median(values: list) -> float | None:
    return statistics.median(values) if values else None


def detect_default_branch() -> str:
    out = _run_soft(["git", "rev-parse", "--abbrev-ref", "origin/HEAD"])
    if out and "/" in out.strip():
        return out.strip().split("/", 1)[1]
    for cand in ("main", "master"):
        if _run_soft(["git", "rev-parse", "--verify", "--quiet", cand]) is not None:
            return cand
    return "HEAD"


DEFAULT_HIGH_CEILING = 5


def policy_ceiling(profile: object, complexity: object, *, high: int = DEFAULT_HIGH_CEILING) -> int:
    """light → 1; full+high → high (default 5); omitted profile/complexity → 2."""
    if profile == "light":
        return 1
    if complexity == "high":
        return high
    return 2


def row_ceiling(row: dict) -> int:
    recorded = row.get("ceiling")
    if isinstance(recorded, int) and not isinstance(recorded, bool) and recorded >= 1:
        return recorded
    return policy_ceiling(row.get("profile"), row.get("complexity"))


def _unexplained_ceiling_breach(row: dict) -> bool:
    qa = row.get("qa_cycles")
    if not isinstance(qa, int) or isinstance(qa, bool):
        return False
    if qa <= row_ceiling(row):
        return False
    reason = row.get("breach_reason")
    return not (isinstance(reason, str) and reason.strip())


def load_run_rows(path: Path) -> list[dict] | None:
    """Parse the run log exactly once — active file plus rotated segments.

    Rotation (F-PERF-006) splits one append-only file into timestamped
    `runs-*.jsonl` segments plus the fresh active log, so a reader that opens
    only the active path silently loses every record before the last rotation.
    This reads the same bounded tail gi-runlog scans — newest segments first,
    oldest to newest, then the active file — and skips malformed lines with the
    no-schema-migration tolerance every runs.jsonl reader shares. Returns None
    when nothing anywhere parsed to a row.
    """

    def append_order(candidate: Path) -> tuple[str, int, str]:
        # gi-runlog's segment order: stamp, then the numeric -N suffix.
        stamp, _, suffix = candidate.name[len(path.stem) + 1 : -len(".jsonl")].partition("-")
        return (stamp, len(suffix), suffix)

    segments = sorted(
        (candidate for candidate in path.parent.glob(f"{path.stem}-*.jsonl") if candidate.is_file()),
        key=append_order,
    )
    rows: list[dict] = []
    for candidate in (*segments[-MAX_RUN_SEGMENTS:], path):
        if not candidate.is_file():
            continue
        try:
            text = candidate.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        # "\n" only: splitlines() would also split a record at a raw U+2028.
        for line in text.split("\n"):
            line = line.strip()
            if not line:
                continue
            try:
                # An integer past 16 characters is no real count; it reads as
                # absent, so no median or total overflows on it.
                row = json.loads(line, parse_int=lambda s: int(s) if len(s) <= 16 else None)
            except (ValueError, RecursionError):
                continue
            if isinstance(row, dict):
                rows.append(row)
    return rows or None


def collect_phase_stats(rows: list[dict]) -> dict[str, dict]:
    """Per-phase seconds across rows carrying the optional `phases` map (#467).

    Tolerant like every runs.jsonl reader: the raw-append fallback bypasses
    gi-runlog's validation, so a non-object `phases` or an entry that is not a
    non-negative integer is skipped, never raised on.
    """
    seconds: dict[str, list[int]] = {}
    for r in rows:
        phases = r.get("phases")
        if not isinstance(phases, dict):
            continue
        for name, value in phases.items():
            if (
                isinstance(name, str)
                and isinstance(value, int)
                and not isinstance(value, bool)
                and value >= 0
            ):
                seconds.setdefault(name, []).append(value)
    return {
        name: {"runs": len(values), "median_s": _median(values), "total_s": sum(values)}
        for name, values in seconds.items()
    }


def slowest_phase(phases: dict[str, dict]) -> str | None:
    """The phase with the highest median; ties go to the larger total, then name."""
    if not phases:
        return None
    return min(
        phases,
        key=lambda name: (-phases[name]["median_s"], -phases[name]["total_s"], name),
    )


def collect_skill_costs(rows: list[dict]) -> dict[str, dict]:
    """Per writing skill: runs, token samples, and median tokens (issue #562).

    A release records one median per flow in the release-costs.md doc, and this
    is where it is read. Only a row that carries a host-reported `tokens`
    count is a sample; `median_tokens` is None when a skill has none — the
    report says "no data", never 0, because a zero would read as a measured
    cost. A malformed value (a raw-appended row bypasses gi-runlog) is skipped.
    """
    costs: dict[str, dict] = {}
    samples: dict[str, list[int]] = {}
    for row in rows:
        skill = row.get("skill")
        if not isinstance(skill, str) or not skill:
            continue
        costs.setdefault(skill, {"runs": 0})["runs"] += 1
        tokens = row.get("tokens")
        if isinstance(tokens, int) and not isinstance(tokens, bool) and tokens > 0:
            samples.setdefault(skill, []).append(tokens)
    for skill, entry in costs.items():
        values = samples.get(skill, [])
        entry["token_samples"] = len(values)
        entry["median_tokens"] = _median(values)
    return dict(sorted(costs.items()))


def collect_run_stats(rows: list[dict] | None) -> dict | None:
    """Outcome/QA/duration aggregates over run-log rows parsed by load_run_rows.

    Every count is a number of rows. `row_issues` names the issue of each row
    behind a count, one entry per row in log order (None for a row without an
    issue number), so each list is as long as its count: all rows, each
    outcome, skill and complexity, the attempted and succeeded rows, each
    skill's token samples, each phase's runs and the unexplained ceiling
    breaches.
    """
    if not rows:
        return None

    def issues_of(sub: list[dict]) -> list[int | None]:
        return [_count(r.get("issue"), 1) for r in sub]

    by_outcome: dict[str, list[dict]] = {}
    by_skill: dict[str, list[dict]] = {}
    for r in rows:
        by_outcome.setdefault(str(r.get("outcome", "unknown")), []).append(r)
        if isinstance(r.get("skill"), str) and r["skill"]:
            by_skill.setdefault(r["skill"], []).append(r)
    attempted = [r for r in rows if str(r.get("outcome")) not in SKIP_OUTCOMES]
    succeeded = [r for r in attempted if str(r.get("outcome")) in SUCCESS_OUTCOMES]
    qa = [r["qa_cycles"] for r in rows if isinstance(r.get("qa_cycles"), int)]
    dur = [r["duration_s"] for r in rows if isinstance(r.get("duration_s"), (int, float))]
    by_complexity: dict[str, dict] = {}
    complexity_issues: dict[str, list[int | None]] = {}
    for level in ("low", "medium", "high"):
        sub = [r for r in rows if r.get("complexity") == level]
        if sub:
            sub_qa = [r["qa_cycles"] for r in sub if isinstance(r.get("qa_cycles"), int)]
            by_complexity[level] = {"runs": len(sub), "median_qa": _median(sub_qa)}
            complexity_issues[level] = issues_of(sub)
    unexplained = [r for r in rows if _unexplained_ceiling_breach(r)]
    phases = collect_phase_stats(rows)
    phase_issues: dict[str, list[int | None]] = {}
    for r in rows:
        for name, value in (r["phases"] if isinstance(r.get("phases"), dict) else {}).items():
            if isinstance(name, str) and _count(value, 0) is not None:
                phase_issues.setdefault(name, []).extend(issues_of([r]))
    return {
        "runs": len(rows),
        "outcomes": {o: len(sub) for o, sub in sorted(by_outcome.items())},
        "attempted": len(attempted),
        "succeeded": len(succeeded),
        "success_pct": _pct(len(succeeded), len(attempted)),
        "median_qa_cycles": _median(qa),
        "median_duration_s": _median(dur),
        "by_complexity": by_complexity,
        "by_skill": collect_skill_costs(rows),
        "phases": phases,
        "slowest_phase": slowest_phase(phases),
        "issues": sorted({r["issue"] for r in rows if isinstance(r.get("issue"), int)}),
        "unexplained_ceiling_breaches": len(unexplained),
        "ceiling_breach_issues": sorted(
            {r["issue"] for r in unexplained if isinstance(r.get("issue"), int)}
        ),
        "row_issues": {
            "rows": issues_of(rows),
            "outcomes": {o: issues_of(sub) for o, sub in sorted(by_outcome.items())},
            "by_skill": {s: issues_of(sub) for s, sub in sorted(by_skill.items())},
            "by_complexity": complexity_issues,
            "attempted": issues_of(attempted),
            "succeeded": issues_of(succeeded),
            "token_samples": {
                s: issues_of([r for r in sub if _count(r.get("tokens"), 1) is not None])
                for s, sub in sorted(by_skill.items())
            },
            "phases": phase_issues,
            "unexplained_ceiling_breaches": issues_of(unexplained),
        },
    }


REVERT_FOOTER_RE = re.compile(r"^This reverts commit ([0-9a-fA-F]{40})\b", re.MULTILINE)
REVERT_PR_RE = re.compile(r"^Reverts [\w.-]+/[\w.-]+#(\d+)\s*$", re.MULTILINE)
SUBJECT_PR_RE = re.compile(r"\(#(\d+)\)\s*$")
RELEASE_TAG_RE = re.compile(r"^v?(\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?)$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
PLANNED_FOLLOWUP_LABEL = "auto-pilot-followup"
UNRELEASED = "unreleased"
HISTORY_FIELDS = 4


def parse_merge_history(raw: str) -> list[dict] | None:
    """Parse the NUL-framed walk into commits, newest first. None when malformed."""
    fields = raw.split("\0")
    if fields and fields[-1] == "":
        fields.pop()
    if len(fields) % HISTORY_FIELDS:
        return None
    commits = []
    for sha, ct, decorations, message in zip(*[iter(fields)] * HISTORY_FIELDS):
        sha = sha.strip().lower()
        if not SHA_RE.match(sha):
            return None
        commits.append({
            "sha": sha,
            "ct": int(ct) if ct.strip().isdigit() else None,
            "tags": [
                ref.strip().removeprefix("tag: ")
                for ref in decorations.split(",")
                if ref.strip()
            ],
            "message": message,
        })
    return commits


def collect_merge_history(branch: str) -> list[dict] | None:
    """One offline `git log` walk of `branch`: messages, commit times, tags.

    Not windowed: a revert can land long after the run it undoes, and the
    release a commit shipped in is named by a tag above it.
    """
    out = _run_soft([
        "git", "log", "-z", "--decorate-refs=refs/tags",
        "--format=%H%x00%ct%x00%D%x00%B", branch,
    ])
    return None if out is None else parse_merge_history(out)


def _release_name(value: object) -> str | None:
    """`0.27.0` or `v0.27.0` → `v0.27.0`; anything that is not a version → None."""
    if not isinstance(value, str):
        return None
    m = RELEASE_TAG_RE.match(value.strip())
    return f"v{m.group(1)}" if m else None


def _release_sort_key(name: str) -> tuple:
    if name == UNRELEASED:
        return (0,)
    core = re.findall(r"\d+", name.split("-", 1)[0].split("+", 1)[0])
    return (1, *(-int(part) for part in core), name)


class _HistoryIndex(NamedTuple):
    commits_by_pr: dict[int, list[str]]  # newest first
    reverted_shas: set[str]
    reverted_prs: set[int]
    release_by_sha: dict[str, str]
    time_by_sha: dict[str, int | None]


def _index_history(history: list[dict]) -> _HistoryIndex:
    commits_by_pr: dict[int, list[str]] = {}
    reverted_shas: set[str] = set()
    reverted_prs: set[int] = set()
    release_by_sha: dict[str, str] = {}
    time_by_sha: dict[str, int | None] = {}
    release = UNRELEASED
    for commit in history:  # newest first
        sha, message = commit["sha"], commit.get("message") or ""
        tag = next(filter(None, map(_release_name, commit.get("tags") or [])), None)
        if tag:
            release = tag
        release_by_sha[sha] = release
        time_by_sha[sha] = commit.get("ct")
        reverted_shas.update(t.lower() for t in REVERT_FOOTER_RE.findall(message))
        reverted_prs.update(int(n) for n in REVERT_PR_RE.findall(message))
        subject = message.strip().split("\n", 1)[0].strip()
        if subject.startswith('Revert "'):
            continue  # a revert is never the commit that landed the PR it names
        m = SUBJECT_PR_RE.search(subject)
        if m:
            commits_by_pr.setdefault(int(m.group(1)), []).append(sha)
    return _HistoryIndex(commits_by_pr, reverted_shas, reverted_prs, release_by_sha, time_by_sha)


def _label_names(issue: dict) -> set[str]:
    names = set()
    for label in issue.get("labels") or []:
        name = label.get("name") if isinstance(label, dict) else label
        if isinstance(name, str):
            names.add(name.strip().lower())
    return names


def _is_bug_issue(issue: dict) -> bool:
    if "bug" in _label_names(issue):
        return True
    if str(issue.get("title") or "").strip().lower().startswith("bug:"):
        return True
    type_section = split_sections(issue.get("body") or "").get("Type", "")
    return strip_confidence(first_content_line(type_section)).lower() == "bug"


def _new_bucket(joined: bool) -> dict:
    gh_count = 0 if joined else None
    return {
        "merged_runs": 0,
        "unconfirmed": 0,
        "reverted": 0,
        "reopened": gh_count,
        "followed_up": gh_count,
        "planned_followups": gh_count,
        "flagged": gh_count,
        "flagged_pct": None,
        "discovered": None,
        "keyed_by": {"skill_version": 0, "history": 0, "none": 0},
    }


def collect_discovery_chains(page: dict[int, dict], issue_list: list[dict]) -> dict[int, dict]:
    """Every issue a `Discovered in` marker makes a follow-up, and its chain. No I/O.

    Keyed by issue number: `sources`, the local numbers its markers name
    (§2.2); `hops`, the markers from it back to an issue nothing discovered;
    `chain`, the issues of that walk, this one first; and `lower_bound`.

    A hop to an issue on the page goes on from that issue. A hop to a merged PR
    on the page goes on from each listed issue its body closes (`Closes`,
    `Fixes` or `Resolves #N`). Any other number (an open PR, one beyond the
    page limit, a PR that closes nothing listed) ends the walk there: the hops
    counted so far are a lower bound. Of several ways back the longest counts.
    A marker that leads into the chain being walked is not followed, so a
    cycle ends.
    """
    listed = {_count(issue.get("number"), 1) for issue in issue_list}
    closing = re.compile(CLOSING_KEYWORD_RE.format(n=r"(\d{1,18})"))
    ups: dict[int, tuple[list[int], bool]] = {}
    sources: dict[int, list[int]] = {}
    for issue in issue_list:
        number = _count(issue.get("number"), 1)
        refs = [int(ref) for ref in provenance_sources(issue.get("body") or "") if len(ref) <= 18]
        if number is None or not refs:
            continue
        parents: list[int] = []
        open_end = False
        for ref in refs:
            if ref in listed:
                parents.append(ref)
                continue
            body = str((page.get(ref) or {}).get("body") or "")
            closed = [n for n in (int(m.group(3)) for m in closing.finditer(body)) if n in listed]
            parents.extend(closed)
            open_end = open_end or not closed
        sources[number], ups[number] = refs, (parents, open_end)

    done: dict[int, tuple[int, bool, list[int]]] = {}
    for start in sorted(ups):
        stack, walking = [start], set()
        while stack:
            node = stack[-1]
            if node in done:
                stack.pop()
                continue
            parents, open_end = ups.get(node, ([], False))
            walking.add(node)
            waiting = [up for up in parents if up not in done and up not in walking]
            if waiting:
                stack.extend(waiting)
                continue
            hops, bound, chain = max(
                (done[up] for up in parents if up in done), key=lambda way: way[0], default=(0, False, [])
            )
            done[node] = (hops + 1 if node in ups else 0, bool(bound or open_end), [node, *chain])
            walking.discard(node)
            stack.pop()
    return {
        number: {
            "sources": refs, "hops": done[number][0],
            "lower_bound": done[number][1], "chain": done[number][2],
        }
        for number, refs in sorted(sources.items())
    }


def summarize_discovered(chains: dict[int, dict], merged: dict[int, int | None]) -> dict:
    """The discovered issues the merged runs `merged` (PR → its issue) opened. No I/O.

    by_pr: per run, the issues whose marker names the run's PR (its review
    found them) or the run's issue (its resolve did). issues: all of them.
    per_merged_run: their count over the runs, which is the discovered issues
    opened per resolved issue; None without a merged run. deepest_chain, chain
    and lower_bound: the longest chain among those issues, as
    collect_discovery_chains counts it; 0 and [] when the runs opened none.
    """
    by_source: dict[int, set[int]] = {}
    for number, entry in chains.items():
        for source in entry["sources"]:
            by_source.setdefault(source, set()).add(number)
    by_pr: dict[str, list[int]] = {}
    for pr, issue in sorted(merged.items()):
        found = by_source.get(pr, set()) | by_source.get(issue, set())
        if found:
            by_pr[str(pr)] = sorted(found)
    issues = sorted({number for found in by_pr.values() for number in found})
    deepest = max((chains[number] for number in issues), key=lambda entry: entry["hops"], default=None)
    return {
        "issues": issues,
        "by_pr": by_pr,
        "per_merged_run": round(len(issues) / len(merged), 2) if merged else None,
        "deepest_chain": deepest["hops"] if deepest else 0,
        "chain": deepest["chain"] if deepest else [],
        "lower_bound": bool(deepest and deepest["lower_bound"]),
    }


def discovered_text(found: dict) -> str:
    """One report line for a bucket's `discovered` object."""
    per = found["per_merged_run"]
    depth = f"{'at least ' if found['lower_bound'] else ''}{found['deepest_chain']}"
    return (
        f"{len(found['issues'])} · {'n/a' if per is None else f'{per:g}'} per resolved issue"
        f" · deepest chain {depth}"
    )


def collect_lookback_stats(
    run_rows: list[dict] | None,
    merged_prs: list | None,
    issues: list | None,
    history: list[dict] | None,
    window: SinceWindow | None,
    *,
    limit: int | None = None,
) -> dict | None:
    """Join merged runs to what happened after the merge (VW19). No I/O.

    This docstring is the contract later work builds on (#571 links the trace
    into the run record, #573 ships it in a skill).

    Inputs: run-log rows; the merged-PR page (`number, body, mergedAt,
    mergeCommit`) and the issue page (`number, body, state, stateReason,
    createdAt, labels, title`), both None offline; the commits of one
    `collect_merge_history` walk, newest first, or None when git failed (then
    this returns None); and the already-resolved `--since` window.

    Denominator. A run is a row with an integer `pr`, deduplicated on `pr`: a
    resolver `success` row and an auto-pilot `merged` row for one PR are one
    run, and the outcome is not read, so an unknown outcome is tolerated,
    except that a `revert_opened` row (#571) is never a run: git alone detects
    the revert. A `break_glass_merged` row (#755) only marks a PR, so it is not
    one either. The
    run counts as merged when the PR page lists it or the walk holds a commit
    for it; otherwise it is `unconfirmed`, never clean. A window keeps rows
    whose `ts` is at or after its cutoff; an unresolved window is lifetime.

    Commit for a PR: the page's `mergeCommit.oid` when given, plus every walk
    commit whose subject ENDS in `(#pr)` — only the last `(#N)` counts, so
    `feat: x (#567) (#598)` is PR 598, and a subject starting `Revert "` is
    never the commit that landed a PR.

    reverted: a commit's message has a line `This reverts commit <sha>` (git
    revert's footer, also inside a squash body) naming one of the run's
    commits, or a line `Reverts owner/repo#<pr>` (GitHub's Revert button). The
    word "revert" without one of those lines does not count. A revert that was
    itself reverted still counts.

    reopened: the run's issue is OPEN now, or its stateReason is REOPENED, and
    the PR body closed it (`Closes`, `Fixes` or `Resolves #<issue>`). A PR that
    is not on the page cannot be judged and does not count.

    followed_up: another issue, created after the merge (page `mergedAt`, else
    the commit time), whose body references `#<pr>` or `/pull/<pr>` outside its
    `Discovered in` markers and which is a bug: a `bug` label, a title starting
    `Bug:`, or a `## Type` of Bug. A marker that names the PR says the issue was
    found while working on it, not caused by it, so it counts under `discovered`
    and never as a follow-up. The run's own issue is skipped. An issue labelled `auto-pilot-followup` is
    planned work: it never counts as followed_up and counts as
    `planned_followups` instead, bug or not.

    reopened, followed_up, planned_followups and flagged are None, not 0, when
    either gh page is missing: a count nobody measured must not read as clean,
    and an offline flagged rate (reverts only) is not comparable with an online
    one. Every count is a number of runs; flagged is the union of the three
    signals and flagged_pct is flagged over merged runs. `discovered`, in the
    total and in each release, is summarize_discovered over that bucket's
    merged runs: what they opened as discovered issues, and how deep the
    chains run. It is None, too, when either gh page is missing. `prs` lists the PRs
    behind each count: merged, each signal, flagged, planned_followups,
    unconfirmed and one `keyed_by_<source>` list per `keyed_by` count; each
    `by_release` bucket has its own `prs`, the same lists for that release.

    Release key: the row's `skill_version` (the IDD release that ran) as
    `vX.Y.Z`, else the version tag at or above the PR's commit in the walk (the
    project release it shipped in; exact on a linear squash history,
    approximate with merge commits), else `unreleased`. Tags that are not
    versions are not boundaries. `keyed_by` counts which source keyed each run.
    """
    if not run_rows or history is None:
        return None
    index = _index_history(history)
    joined = merged_prs is not None and issues is not None
    page = {
        pr["number"]: pr
        for pr in merged_prs or []
        if isinstance(pr, dict) and isinstance(pr.get("number"), int)
    }
    issue_list = [i for i in issues or [] if isinstance(i, dict)]
    issue_by_number = {i.get("number"): i for i in issue_list}
    cutoff = window.cutoff if window else None

    runs: dict[int, dict] = {}
    for row in run_rows:
        pr = row.get("pr")
        if not isinstance(pr, int) or isinstance(pr, bool):
            continue
        if row.get("outcome") in ("revert_opened", "break_glass_merged"):
            continue
        if cutoff is not None and (_merged_at_epoch(row.get("ts")) or -1) < cutoff:
            continue
        run = runs.setdefault(pr, {"issue": None, "version": None})
        issue = row.get("issue")
        if run["issue"] is None and isinstance(issue, int) and not isinstance(issue, bool):
            run["issue"] = issue
        if run["version"] is None:
            run["version"] = _release_name(row.get("skill_version"))

    total = _new_bucket(joined)
    by_release: dict[str, dict] = {}
    prs: dict[str, list[int]] = {
        "merged": [], "reverted": [], "reopened": [], "followed_up": [], "flagged": [],
        "planned_followups": [], "unconfirmed": [],
        "keyed_by_skill_version": [], "keyed_by_history": [], "keyed_by_none": [],
    }
    for pr, run in sorted(runs.items()):
        listed = page.get(pr)
        oid = ""
        if listed is not None and isinstance(listed.get("mergeCommit"), dict):
            oid = str(listed["mergeCommit"].get("oid") or "").lower()
        walk = index.commits_by_pr.get(pr, [])
        shas = list(dict.fromkeys(([oid] if oid else []) + walk))
        placed = [s for s in ([oid] if oid else []) + walk[::-1] if s in index.release_by_sha]

        if run["version"]:
            release, source = run["version"], "skill_version"
        elif placed:
            release, source = index.release_by_sha[placed[0]], "history"
        else:
            release, source = UNRELEASED, "none"
        bucket = by_release.setdefault(release, _new_bucket(joined))
        traces = (prs, bucket.setdefault("prs", {name: [] for name in prs}))
        for target in (total, bucket):
            target["keyed_by"][source] += 1
        for trace in traces:
            trace[f"keyed_by_{source}"].append(pr)

        if listed is None and not walk:
            for trace in traces:
                trace["unconfirmed"].append(pr)
            for target in (total, bucket):
                target["unconfirmed"] += 1
            continue

        signals = {"reverted": any(s in index.reverted_shas for s in shas)
                   or pr in index.reverted_prs}
        planned = False
        if joined:
            issue = issue_by_number.get(run["issue"]) if run["issue"] is not None else None
            closes = bool(
                issue is not None and listed is not None
                and re.search(CLOSING_KEYWORD_RE.format(n=run["issue"]), listed.get("body") or "")
            )
            signals["reopened"] = closes and (
                str(issue.get("state") or "").upper() == "OPEN"
                or str(issue.get("stateReason") or "").upper() == "REOPENED"
            )
            merged_at = _merged_at_epoch(listed.get("mergedAt")) if listed else None
            if merged_at is None and placed:
                merged_at = index.time_by_sha.get(placed[0])
            reference = re.compile(rf"(?:#|/pull/){pr}\b")
            followed = False
            for other in issue_list:
                created = _merged_at_epoch(other.get("createdAt"))
                if (
                    other.get("number") == run["issue"]
                    or merged_at is None or created is None or created <= merged_at
                    or not reference.search(_outside_provenance(other.get("body") or ""))
                ):
                    continue
                if PLANNED_FOLLOWUP_LABEL in _label_names(other):
                    planned = True
                elif _is_bug_issue(other):
                    followed = True
            signals["followed_up"] = followed

        for target in (total, bucket):
            target["merged_runs"] += 1
            for name, hit in signals.items():
                target[name] += hit
            if joined:
                target["planned_followups"] += planned
                target["flagged"] += any(signals.values())
        for trace in traces:
            trace["merged"].append(pr)
            for name, hit in (
                *signals.items(), ("planned_followups", planned),
                ("flagged", joined and any(signals.values())),
            ):
                if hit:
                    trace[name].append(pr)

    chains = collect_discovery_chains(page, issue_list) if joined else {}
    for bucket, trace in ((total, prs), *((b, b["prs"]) for b in by_release.values())):
        if joined:
            bucket["flagged_pct"] = _pct(bucket["flagged"], bucket["merged_runs"])
            bucket["discovered"] = summarize_discovered(
                chains, {pr: runs[pr]["issue"] for pr in trace["merged"]}
            )
    if not joined:
        for trace in (prs, *(bucket["prs"] for bucket in by_release.values())):
            trace["reopened"] = trace["followed_up"] = trace["planned_followups"] = None
            trace["flagged"] = None
    truncated = bool(
        joined and limit is not None
        and (len(merged_prs) >= limit or len(issue_list) >= max(limit, MIN_ISSUE_FETCH_LIMIT))
    )
    return {
        "github": joined,
        "window": window.since if cutoff is not None else None,
        "truncated": truncated,
        "total": total,
        "by_release": dict(sorted(by_release.items(), key=lambda kv: _release_sort_key(kv[0]))),
        "prs": prs,
    }


FIRST_PASS_UNRECORDED = "no run-log row with a PR records first_review"
NO_LABEL = "(none)"
UNKNOWN_LABEL = "(unknown)"


def _count(value: object, minimum: int) -> int | None:
    """A run-log integer at or above `minimum`; None for a bool, junk or less."""
    if isinstance(value, int) and not isinstance(value, bool) and value >= minimum:
        return value
    return None


def collect_scorecard(
    rows: list[dict] | None, *, incomplete_issues: list[int] | None = None
) -> dict | None:
    """The review loop and the cost per issue, from run-log rows alone (#724).

    No I/O. A metric with no data has a null value and a `reason`, never 0: a
    zero would read as measured.

    first_pass: the first /issue-pr-review verdict on a PR's first head, from
    `first_review` (`pass` or `fail`), which /auto-pilot writes on its row. One
    PR counts once, at its earliest row that carries the field: a later review
    of the same PR is not its first. A row without a PR, or with any other
    value, is not counted, and neither is a PR whose rows all lack the field
    (older rows, resolver rows, standalone reviews). `prs` lists the PRs
    behind `passed` and `reviewed`. With no recorded verdict the metric is
    null with FIRST_PASS_UNRECORDED as the reason; it is never inferred from a
    merge or from the absence of fix commits.

    review_rounds: per PR, the review/fix rounds its QA loop ran, from
    `qa_cycles` (an integer >= 0). One loop logged twice, by a resolver row and
    an auto-pilot row, counts once at its largest value. /issue-pr-review's own
    cycles are not in the run log. `missing` lists the PRs that did work but
    have no row carrying the field.

    tokens_per_issue: per issue, the sum of `tokens` over its runs, where the
    rows of one PR are one run at their largest value (the look-back's rule:
    an auto-pilot row copies the resolver's count) and each row without a PR
    is its own run. An issue is `incomplete`, and not counted, when a row that
    did work carries no tokens (a skip outcome did none) or when its PR also
    closed another issue: a batch records its tokens on one line only, so no
    issue's share is known. A partial sum would read as the whole cost.
    `incomplete_issues` names issues a wider set of rows already found
    incomplete; those with a row here are incomplete here too. The per-label
    breakdown passes the whole log's list, because the other issue of a batch
    PR can sit under another label.

    success: the issues behind collect_run_stats' attempted and succeeded rows.
    """
    if not rows:
        return None
    first: dict[int, str] = {}
    rounds: dict[int, int] = {}
    worked_prs: set[int] = set()
    tokens: dict[int, int] = {}
    pr_tokens: dict[tuple[int, int], int] = {}
    issues_by_pr: dict[int, set[int]] = {}
    incomplete: set[int] = set()
    attempted: set[int] = set()
    succeeded: set[int] = set()
    for row in rows:
        outcome = str(row.get("outcome"))
        worked = outcome not in SKIP_OUTCOMES
        pr, issue = _count(row.get("pr"), 1), _count(row.get("issue"), 1)
        qa = _count(row.get("qa_cycles"), 0)
        verdict = row.get("first_review")
        if pr is not None and isinstance(verdict, str) and verdict in ("pass", "fail"):
            first.setdefault(pr, verdict)
        if worked and pr is not None:
            worked_prs.add(pr)
            if qa is not None:
                rounds[pr] = max(rounds.get(pr, qa), qa)
        if issue is None:
            continue
        if worked:
            attempted.add(issue)
            if outcome in SUCCESS_OUTCOMES:
                succeeded.add(issue)
            if pr is not None:
                issues_by_pr.setdefault(pr, set()).add(issue)
        spent = _count(row.get("tokens"), 1)
        if spent is None:
            if worked:
                incomplete.add(issue)
        elif pr is None:
            tokens[issue] = tokens.get(issue, 0) + spent
        else:
            pr_tokens[issue, pr] = max(pr_tokens.get((issue, pr), spent), spent)
    for (issue, _pr), spent in pr_tokens.items():
        tokens[issue] = tokens.get(issue, 0) + spent
    for shared in issues_by_pr.values():
        if len(shared) > 1:
            incomplete |= shared
    incomplete |= set(incomplete_issues or ()) & (attempted | set(tokens))
    complete = {i: n for i, n in sorted(tokens.items()) if i not in incomplete}
    if complete:
        tokens_reason = None
    elif tokens:
        tokens_reason = "no issue has tokens on every run-log row"
    else:
        tokens_reason = "no run-log row records tokens"
    passed = sorted(pr for pr, verdict in first.items() if verdict == "pass")
    return {
        "first_pass": {
            "source": "first_review",
            "pct": _pct(len(passed), len(first)),
            "passed": len(passed) if first else None,
            "reviewed": len(first) or None,
            "prs": {"passed": passed, "reviewed": sorted(first)},
            "reason": None if first else FIRST_PASS_UNRECORDED,
        },
        "review_rounds": {
            "source": "qa_cycles",
            "by_pr": {str(pr): n for pr, n in sorted(rounds.items())},
            "median": _median(list(rounds.values())),
            "max": max(rounds.values(), default=None),
            "missing": sorted(worked_prs - set(rounds)),
            "reason": None if rounds else "no run-log row with a PR records qa_cycles",
        },
        "tokens_per_issue": {
            "by_issue": {str(i): n for i, n in complete.items()},
            "median": _median(list(complete.values())),
            "total": sum(complete.values()) if complete else None,
            "incomplete": sorted(incomplete),
            "reason": tokens_reason,
        },
        "success": {"attempted": sorted(attempted), "succeeded": sorted(succeeded)},
    }


def collect_label_breakdown(
    run_rows: list[dict] | None,
    merged_prs: list | None,
    issues: list | None,
    history: list[dict] | None,
    window: SinceWindow | None,
    *,
    limit: int | None = None,
) -> dict | None:
    """Every metric again, per label of each run's issue (#724). No I/O.

    Labels come from the issue page, lower-cased as the look-back reads them.
    A run counts under every label its issue carries, under NO_LABEL when it
    carries none, and under UNKNOWN_LABEL when its issue is not on the page.
    Each label gets collect_run_stats, collect_lookback_stats and
    collect_scorecard over its own rows, so every metric, old and new, has a
    per-label figure. An issue the whole log finds incomplete for tokens (its
    batch PR's other issue may carry another label) is incomplete under each
    of its labels. None without rows or without the issue page.
    """
    if not run_rows or issues is None:
        return None
    labels: dict[int, list[str]] = {}
    for issue in issues:
        number = _count(issue.get("number"), 1) if isinstance(issue, dict) else None
        if number is not None:
            labels[number] = sorted(_label_names(issue)) or [NO_LABEL]
    groups: dict[str, list[dict]] = {}
    for row in run_rows:
        for name in labels.get(_count(row.get("issue"), 1), [UNKNOWN_LABEL]):
            groups.setdefault(name, []).append(row)
    incomplete = collect_scorecard(run_rows)["tokens_per_issue"]["incomplete"]
    return {
        name: {
            "runs": collect_run_stats(rows),
            "lookback": collect_lookback_stats(
                rows, merged_prs, issues, history, window, limit=limit
            ),
            "scorecard": collect_scorecard(rows, incomplete_issues=incomplete),
        }
        for name, rows in sorted(groups.items())
    }


# --- End of the mirror ---------------------------------------------------------

RUN_LOG = Path(".idd") / "runs.jsonl"
WARN_PR_LIST_MAX = 5


def _git(*args: str) -> str | None:
    """A read-only git call; stdout, or None on any failure."""
    return _run_soft(["git", *args])


def _ref_exists(ref: str) -> bool:
    return _git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}") is not None


def _tip(ref: str) -> dict | None:
    out = _git("log", "-1", "--format=%H%x00%cI", ref)
    if not out or "\0" not in out:
        return None
    sha, date = out.strip().split("\0", 1)
    return {"ref": ref, "sha": sha, "date": date}


def choose_ref(branch: str | None) -> tuple[str, list[str]]:
    """The ref to walk, plus any freshness warning. Never fetches."""
    if branch:
        if not _ref_exists(branch):
            raise UsageError(f"--branch {branch} does not resolve to a commit")
        return branch, []
    default = detect_default_branch()
    remote = f"origin/{default}"
    if default == "HEAD" or not _ref_exists(f"refs/remotes/{remote}"):
        return default, []
    warnings = []
    local = _git("rev-parse", "--verify", "--quiet", f"refs/heads/{default}^{{commit}}")
    upstream = _git("rev-parse", "--verify", "--quiet", f"refs/remotes/{remote}^{{commit}}")
    if local and upstream and local.strip() != upstream.strip():
        warnings.append(
            f"local {default} ({local.strip()[:7]}) and {remote} "
            f"({upstream.strip()[:7]}) differ; walked {remote}, which is as fresh "
            "as the last `git fetch`"
        )
    return remote, warnings


# The type of each page field, when present and not null.
PAGE_FIELD_TYPES = {
    "number": int, "body": str, "mergedAt": str, "mergeCommit": dict, "state": str,
    "stateReason": str, "createdAt": str, "labels": list, "title": str,
}


def _gh_page(args: list[str]) -> list:
    proc = _RUN_GH(args, Unavailable)
    if proc.returncode != 0:
        raise Unavailable("gh unavailable, unauthenticated, or offline")
    try:
        page = json.loads(proc.stdout)
    except (ValueError, RecursionError) as exc:
        raise Unavailable("gh printed unparsable JSON") from exc
    if not isinstance(page, list) or not all(
        isinstance(item, dict) and not isinstance(item.get("number"), bool) and all(
            item.get(key) is None or isinstance(item[key], kind)
            for key, kind in PAGE_FIELD_TYPES.items()
        )
        for item in page
    ):
        raise Unavailable("gh printed an unexpected JSON shape")
    return page


def fetch_pages(limit: int) -> tuple[list, list]:
    """The two look-back pages. Raises Unavailable; makes no other gh call."""
    prs = _gh_page([
        "pr", "list", "--state", "merged", "--limit", str(limit),
        "--json", "number,body,mergedAt,mergeCommit",
    ])
    issues = _gh_page([
        "issue", "list", "--state", "all",
        "--limit", str(max(limit, MIN_ISSUE_FETCH_LIMIT)),
        "--json", ISSUE_PAGE_FIELDS,
    ])
    return prs, issues


def behind_github(rows: list[dict] | None, prs: list | None, history: list[dict]) -> list[int]:
    """Logged runs whose GitHub merge commit is not in the walk, ascending."""
    logged = {
        row["pr"] for row in rows or []
        if isinstance(row.get("pr"), int) and not isinstance(row.get("pr"), bool)
    }
    walked = {commit["sha"] for commit in history}
    missing = []
    for pr in prs or []:
        if not isinstance(pr, dict) or pr.get("number") not in logged:
            continue
        merge = pr.get("mergeCommit")
        oid = str(merge.get("oid") or "").lower() if isinstance(merge, dict) else ""
        if oid and oid not in walked:
            missing.append(pr["number"])
    return sorted(missing)


def build_report(args: argparse.Namespace) -> dict:
    root_out = _git("rev-parse", "--show-toplevel")
    if not root_out:
        raise Unavailable("not inside a git repository (or git is not on PATH)")
    root = Path(root_out.strip())
    ref, warnings = choose_ref(args.branch)

    rows = load_run_rows(root / RUN_LOG)
    prs = issues = None
    skipped = None
    if args.no_github:
        skipped = "--no-github"
    else:
        try:
            prs, issues = fetch_pages(args.limit)
        except Unavailable as exc:
            skipped = str(exc)

    history = collect_merge_history(ref)
    lookback = None
    if history is None:
        warnings.append(f"could not walk {ref} — the look-back needs git history")
    else:
        late = behind_github(rows, prs, history)
        if late:
            shown = ", ".join(f"#{n}" for n in late[:WARN_PR_LIST_MAX])
            more = f" and {len(late) - WARN_PR_LIST_MAX} more" if len(late) > WARN_PR_LIST_MAX else ""
            warnings.append(
                f"merged PR {shown}{more} is not in {ref}; the walked ref is behind "
                "GitHub — `git fetch` refreshes it"
            )
    if rows:
        lookback = collect_lookback_stats(rows, prs, issues, history, None, limit=args.limit)
    by_label = collect_label_breakdown(rows, prs, issues, history, None, limit=args.limit)
    if lookback and lookback["truncated"]:
        warnings.append(
            f"a GitHub page hit --limit {args.limit}; older items are not in this sample"
        )
    return {
        "by_label": by_label,
        "github_skipped": skipped,
        "lookback": lookback,
        "runs": collect_run_stats(rows),
        "scorecard": collect_scorecard(rows),
        "walked": _tip(ref),
        "warnings": warnings,
    }


# --- Text report (DESIGN.md symbols; two-space indent; at most 80 columns) -----

_COLUMNS = (
    ("merged", "merged_runs"), ("unconf", "unconfirmed"), ("revert", "reverted"),
    ("reopen", "reopened"), ("follow", "followed_up"), ("planned", "planned_followups"),
)


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _render_runs(runs: dict | None) -> list[str]:
    if runs is None:
        return ["  ○ Run outcomes — no rows in .idd/runs.jsonl"]
    lines = [f"  ● Run outcomes  {_plural(runs['runs'], 'row')} in .idd/runs.jsonl"]
    lines.append("    " + " · ".join(f"{k} {v}" for k, v in runs["outcomes"].items()))
    if runs["success_pct"] is None:
        lines.append("  ○ success       no attempted runs")
    else:
        lines.append(
            f"  ✓ success       {runs['succeeded']} of {runs['attempted']} attempted"
            f" ({runs['success_pct']}%)"
        )
    breaches = runs["unexplained_ceiling_breaches"]
    if breaches:
        issues = ", ".join(f"#{n}" for n in runs["ceiling_breach_issues"])
        lines.append(f"  ✗ unexplained QA ceiling breaches  {breaches}" + (f" ({issues})" if issues else ""))
    else:
        lines.append("  ✓ no unexplained QA ceiling breach")
    slowest = runs["slowest_phase"]
    if slowest:
        phase = runs["phases"][slowest]
        lines.append(
            f"  ● slowest phase {slowest} (median {round(phase['median_s'])}s"
            f" · {_plural(phase['runs'], 'run')})"
        )
    return lines


def _cell(value: object) -> str:
    return "—" if value is None else str(value)


def _flagged(bucket: dict) -> str:
    if bucket["flagged"] is None:
        return "○"
    pct = bucket["flagged_pct"]
    return f"{bucket['flagged']}" + (f" ({pct}%)" if pct is not None else "")


def _row(label: str, bucket: dict) -> str:
    cells = "".join(f"{_cell(bucket[key]):>8}" for _, key in _COLUMNS)
    return f"    {label:<12}{cells}  {_flagged(bucket)}"


def _render_lookback(lookback: dict | None, skipped: str | None) -> list[str]:
    if lookback is None:
        return ["  ○ Look back after merge — no merged runs to join"]
    total = lookback["total"]
    lines = [f"  ● Look back after merge  {_plural(total['merged_runs'], 'merged run')}"]
    header = "".join(f"{name:>8}" for name, _ in _COLUMNS)
    lines.append(f"    {'release':<12}{header}  flagged")
    for release, bucket in lookback["by_release"].items():
        lines.append(_row(release, bucket))
    lines.append(_row("total", total))
    for name in ("reverted", "reopened", "followed_up"):
        listed = lookback["prs"].get(name)
        if listed:
            lines.append(f"    {name.replace('_', ' ')}: " + ", ".join(f"#{n}" for n in listed))
    if total["discovered"] is not None:
        lines.append(f"    discovered issues: {discovered_text(total['discovered'])}")
    if not lookback["github"]:
        why = skipped or "gh unavailable, unauthenticated, or offline"
        lines.append(f"  ○ needs GitHub — reopen, follow, planned, flagged and discovered ({why})")
    return lines


def _na(reason: str) -> str:
    return f"n/a — {reason}"


def _short(value: float) -> str:
    """A measured value in at most 7 characters: 1.5 · 2,350 · 12M · 124T."""
    if value < 10_000:
        return f"{value:,.1f}".removesuffix(".0")
    for unit, size in (("k", 1e3), ("M", 1e6), ("G", 1e9)):
        if value < size * 10_000:
            return f"{value / size:,.0f}{unit}"
    return f"{value / 1e12:,.0f}T"


def _width(text: str) -> int:
    """Display columns: a wide (CJK, emoji) character takes two."""
    return sum(2 if unicodedata.east_asian_width(char) in "WF" else 1 for char in text)


def _fit(text: str, columns: int) -> str:
    """`text` cut with `…` to at most `columns` display columns, then padded."""
    if _width(text) > columns:
        cut = ""
        for char in text:
            if _width(cut + char) > columns - 1:
                break
            cut += char
        text = cut + "…"
    return text + " " * (columns - _width(text))


def _render_scorecard(scorecard: dict | None) -> list[str]:
    if scorecard is None:
        return []
    rounds, tokens = scorecard["review_rounds"], scorecard["tokens_per_issue"]
    lines = ["  ● Scorecard"]
    first = scorecard["first_pass"]
    if first["pct"] is None:
        lines.append(f"  ○ {'first-pass PASS rate':<20}  {_na(first['reason'])}")
    else:
        lines.append(
            f"  ● {'first-pass PASS rate':<20}  {first['pct']}% · {first['passed']} of"
            f" {_plural(first['reviewed'], 'PR')}"
        )
    if rounds["median"] is None:
        lines.append(f"  ○ {'review/fix rounds':<20}  {_na(rounds['reason'])}")
    else:
        lines.append(
            f"  ● {'review/fix rounds':<20}  median {_short(rounds['median'])}"
            f" · max {_short(rounds['max'])} · {_plural(len(rounds['by_pr']), 'PR')}"
        )
    if tokens["median"] is None:
        lines.append(f"  ○ {'tokens per issue':<20}  {_na(tokens['reason'])}")
    else:
        incomplete = len(tokens["incomplete"])
        lines.append(
            f"  ● {'tokens per issue':<20}  median {_short(round(tokens['median']))}"
            f" · {_plural(len(tokens['by_issue']), 'issue')}"
            + (f" · {incomplete} incomplete" if incomplete else "")
        )
    return lines


_LABEL_ROWS_MAX = 12
_LABEL_HEADER = (
    f"    {'label':<16}{'runs':>5}{'success':>8}{'merged':>7}{'flagged':>10}"
    f"{'1st-pass':>9}{'rounds':>8}{'tokens':>8}"
)


def _label_row(name: str, entry: dict) -> str:
    runs, lookback, scorecard = entry["runs"], entry["lookback"], entry["scorecard"]
    total = lookback["total"] if lookback else None
    success = runs["success_pct"]
    if total is None or total["flagged"] is None or not total["merged_runs"]:
        flagged = "n/a"
    else:
        flagged = f"{total['flagged']}" + (
            f" ({total['flagged_pct']}%)" if total["flagged_pct"] is not None else ""
        )
    first = scorecard["first_pass"]["pct"]
    rounds = scorecard["review_rounds"]["median"]
    tokens = scorecard["tokens_per_issue"]["median"]
    cells = (
        f"{runs['runs']:>5}",
        f"{'n/a' if success is None else f'{success}%':>8}",
        f"{'n/a' if total is None else total['merged_runs']:>7}",
        f"{flagged:>10}",
        f"{'n/a' if first is None else f'{first}%':>9}",
        f"{'n/a' if rounds is None else _short(rounds):>8}",
        f"{'n/a' if tokens is None else _short(round(tokens)):>8}",
    )
    return f"    {_fit(name, 15)} " + "".join(cells)


def _render_by_label(by_label: dict | None, runs: dict | None, skipped: str | None) -> list[str]:
    if runs is None:
        return []
    if by_label is None:
        why = skipped or "gh unavailable, unauthenticated, or offline"
        return [f"  ○ per label — needs GitHub ({why})"]
    ordered = sorted(by_label.items(), key=lambda kv: (-kv[1]["runs"]["runs"], kv[0]))
    lines = [f"  ● Per label  {_plural(len(ordered), 'label')} · every metric in --json"]
    lines.append(_LABEL_HEADER)
    lines.extend(_label_row(name, entry) for name, entry in ordered[:_LABEL_ROWS_MAX])
    if len(ordered) > _LABEL_ROWS_MAX:
        lines.append(f"    … {len(ordered) - _LABEL_ROWS_MAX} more in --json")
    return lines


def render_text(report: dict) -> str:
    walked = report["walked"]
    lines = ["◆ IDD stats — read-only"]
    if walked:
        lines.append(f"  walked {walked['ref']} @ {walked['sha'][:7]} ({walked['date']})")
    lines.append("┄" * 60)
    lines.extend(_render_runs(report["runs"]))
    lines.append("")
    lines.extend(_render_lookback(report["lookback"], report["github_skipped"]))
    if report["scorecard"] is not None:
        lines.append("")
        lines.extend(_render_scorecard(report["scorecard"]))
        lines.append("")
        lines.extend(_render_by_label(report["by_label"], report["runs"], report["github_skipped"]))
    for warning in report["warnings"]:
        lines.append(f"  ⚠ {warning}")
    return "\n".join(lines)


def _positive_int(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not an integer: {raw}") from None
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gi-stats.py",
        description=(
            "Read-only report of run outcomes, the post-merge look-back and the "
            "scorecard (per label too) from .idd/runs.jsonl. Run it from inside "
            "the repository."
        ),
    )
    parser.add_argument("--branch", metavar="REF",
                        help="ref to walk (default: origin/<default>, else the local default branch)")
    parser.add_argument("--limit", type=_positive_int, default=DEFAULT_GITHUB_FETCH_LIMIT,
                        metavar="N", help="merged-PR page size (default: %(default)s)")
    parser.add_argument("--no-github", action="store_true",
                        help="make no gh call; GitHub-only counts are reported as null")
    parser.add_argument("--json", action="store_true", help="print one JSON object")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    os.environ["GIT_OPTIONAL_LOCKS"] = "0"
    try:
        report = build_report(args)
    except UsageError as exc:
        print(f"✗ gi-stats: {exc}", file=sys.stderr)
        return 2
    except Unavailable as exc:
        print(f"⚠ gi-stats: {exc}", file=sys.stderr)
        return 4
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        # A raw-appended row can carry a lone surrogate: escape it, never crash.
        print(render_text(report).encode("utf-8", "backslashreplace").decode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
