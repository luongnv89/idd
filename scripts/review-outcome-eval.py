#!/usr/bin/env python3
"""Reviewer evaluation set from PRs that went wrong, and its catch rate (issue #754).

The deterministic halves of the procedure in docs/review-outcome-eval.md. A
maintainer tool: no skill reads it and nothing under skills/ ships it.

  build   Turn pre-fetched GitHub and git data into the evaluation set: one
          entry per merged PR that was later reverted, whose issue was
          reopened after the merge, or that a bug issue names as its cause.

  score   Read the set, the reviewer's output for each entry and the blind
          judge's verdicts, and print caught / missed / unclear per entry, the
          catch rate and the reviewer commit it measured.

It never runs `gh` or `git` and never touches the network: every input is a
file the doc's read-only commands produced, so the same files always give the
same output.

build inputs
  --repo OWNER/NAME   used only to write evidence URLs
  --merged FILE       gh pr list --state merged --json number,title,body,
                      headRefOid,mergeCommit,mergedAt,files,
                      closingIssuesReferences
  --issues FILE       gh issue list --state all --json number,title,body,
                      labels,state,stateReason,createdAt
  --history FILE      git log --format='%H %P%n%B%x00' origin/main
                      (the parents give each entry's base; a history without
                      them leaves `base` null)
  --timeline DIR      optional: <N>.json per issue, from
                      gh api repos/OWNER/NAME/issues/<N>/timeline --paginate
                      --slurp (a list of events, or a list of pages)
  --stats FILE        optional: gi-stats.py --json; its lookback.prs lists
                      (reverted, reopened, followed_up) add PRs, which still
                      need an evidence link to become entries

Signals, each with an evidence link (a PR without one is never an entry):
  reverted     a history commit carries `This reverts commit <sha>` naming the
               PR's merge commit (or a commit whose subject ends `(#PR)`), or
               `Reverts OWNER/NAME#PR`. Evidence: the revert commit.
  reopened     an issue has a `reopened` timeline event, charged to the PR
               whose commit closed it last before the event (the `closed`
               event's commit_id), else to the last PR that closed it and
               merged before the event. Evidence: the reopen event. With
               --stats only: an issue the PR closed is OPEN or REOPENED now.
  followed_up  an issue labelled `bug` whose body names the PR, or the issue
               it closed, as the cause: `Follow-up to #N`, `Regression from
               #N`, `Discovered in #N` or `Caused by #N` (case-insensitive,
               word-bounded, not after `not`), created after the merge when
               both times are known. With --stats only: gi-stats's rule (a
               bug created after the merge whose body references #PR or
               /pull/PR). Evidence: the follow-up issue, plus the merged PR
               that closed it.

Entry
  pr, pre_merge_head (headRefOid), merge_commit, base (first parent of the
  merge commit, null when the history lacks it), signal (list), evidence
  (list of {kind, ref, url}), defect (one paragraph copied verbatim from the
  evidence, null when it has none), defect_source, defect_files (files the
  revert or the follow-up fix changed that the PR also changed; [] when
  unknown).

score inputs
  --set FILE              the build output
  --reviews FILE          [{"pr": N, "review": <code-reviewer JSON>}, ...]
  --judgements FILE       optional: [{"pr", "finding_index", "verdict":
                          same|different|unsure, "reason"}, ...];
                          finding_index is 0-based into review.issues
  --reviewer-commit SHA   required, 40 hex: the commit of the reviewer measured

score rules, in order, per entry
  1. no review                                  → unclear (no review)
  2. candidates = review.issues whose file, or any locations[].file, is in
     defect_files; every finding when defect_files is empty
  3. no candidate                               → missed
  4. a `same` judgement on a candidate          → caught (cites the finding)
  5. a `different` judgement on every candidate → missed
  6. anything else                              → unclear
  A finding is never `caught` without a `same` judgement: a file overlap names
  a place, not the problem. A `same` on a finding that is not a candidate is
  ignored. catch_rate = caught / (caught + missed), null when that is 0.

Exit codes
  0  ok
  2  usage error
  3  bad input; stderr carries one line `✗ review-outcome-eval: <reason>`.
     Malformed input stops the run; it never drops an entry silently.

Authored at scripts/review-outcome-eval.py — maintainer tool; not bundled
into skills.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
REVERT_FOOTER_RE = re.compile(r"^This reverts commit ([0-9a-fA-F]{40})\b", re.MULTILINE)
REVERT_PR_RE = re.compile(r"^Reverts [\w.-]+/[\w.-]+#(\d+)\s*$", re.MULTILINE)
SUBJECT_PR_RE = re.compile(r"\(#(\d+)\)\s*$")
CLOSING_RE = re.compile(r"(?i)\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d+)\b")
# A negated cause ("It is not caused by #N", "isn't a regression from #N") is
# no cause.
CAUSE_RE = re.compile(
    r"(?i)(?<!\bnot )(?<!n't )(?<!\bnot a )(?<!n't a )"
    r"\b(?:follow[- ]up to|regression from|discovered in|caused by)\s+#(\d+)\b"
)
VERDICTS = ("same", "different", "unsure")
REOPEN_COMMENT_BEFORE = 600   # seconds: "reopen with comment" posts the comment first
REOPEN_COMMENT_AFTER = 3600


class BadInput(Exception):
    """Input that cannot be judged; exit 3."""


# ── helpers ────────────────────────────────────────────────────────────────

def _load_json(path: str, what: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except OSError as exc:
        raise BadInput(f"{what}: cannot read {path} ({exc.strerror})") from None
    except json.JSONDecodeError as exc:
        raise BadInput(f"{what}: {path} is not JSON (line {exc.lineno})") from None


def _epoch(value) -> float | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return datetime.fromisoformat(value.strip().replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _int(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _labels(issue: dict) -> set[str]:
    names = set()
    for label in issue.get("labels") or []:
        name = label.get("name") if isinstance(label, dict) else label
        if isinstance(name, str):
            names.add(name.strip().lower())
    return names


def _paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", text or "") if p.strip()]


def _first_prose(body: str) -> str | None:
    """First paragraph of `## Description` when present, else of the body.

    Headings, HTML comments and quoted reporter context are skipped; the
    paragraph itself is copied verbatim.
    """
    text = re.sub(r"<!--.*?-->", "", body or "", flags=re.S)
    m = re.search(r"^## Description[ \t]*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    for chunk in (m.group(1),) if m else ():
        for para in _paragraphs(chunk):
            if not para.startswith(("#", ">")):
                return para
    for para in _paragraphs(text):
        if not para.startswith(("#", ">")):
            return para
    return None


def _files(pr: dict) -> list[str]:
    out = []
    for item in pr.get("files") or []:
        path = item.get("path") if isinstance(item, dict) else item
        if isinstance(path, str) and path:
            out.append(path.removeprefix("./"))
    return out


# ── build ──────────────────────────────────────────────────────────────────

def parse_history(raw: str) -> list[dict]:
    """`%H %P%n%B%x00` records, newest first. Parents are optional."""
    commits = []
    for chunk in raw.split("\0"):
        chunk = chunk.lstrip("\n")
        if not chunk.strip():
            continue
        head, _, message = chunk.partition("\n")
        tokens = head.split()
        if not tokens or not all(SHA_RE.match(t.lower()) for t in tokens):
            raise BadInput(f"history: record does not start with a 40-hex sha: {head[:60]!r}")
        tokens = [t.lower() for t in tokens]
        commits.append({"sha": tokens[0], "parents": tokens[1:], "message": message})
    return commits


def _check_list(data, what: str) -> list[dict]:
    if not isinstance(data, list):
        raise BadInput(f"{what}: expected a JSON array")
    for i, item in enumerate(data):
        if not isinstance(item, dict) or _int(item.get("number")) is None:
            raise BadInput(f"{what}: item {i} has no integer `number`")
    return data


def _timeline_events(directory: str | None, number: int) -> list[dict] | None:
    if not directory:
        return None
    path = os.path.join(directory, f"{number}.json")
    if not os.path.exists(path):
        return None
    data = _load_json(path, f"timeline #{number}")
    if not isinstance(data, list):
        raise BadInput(f"timeline #{number}: expected a JSON array")
    events = []
    for item in data:  # --slurp gives a list of pages
        for event in item if isinstance(item, list) else [item]:
            if not isinstance(event, dict):
                raise BadInput(f"timeline #{number}: an event is not an object")
            events.append(event)
    return events


def _reopen_comment(events: list[dict], at: float) -> str | None:
    best = None
    for event in events:
        if event.get("event") != "commented":
            continue
        t = _epoch(event.get("created_at"))
        if t is None or not (at - REOPEN_COMMENT_BEFORE <= t <= at + REOPEN_COMMENT_AFTER):
            continue
        if best is None or abs(t - at) < best[0]:
            best = (abs(t - at), event.get("body") or "")
    if best is None:
        return None
    paras = _paragraphs(best[1])
    return paras[0] if paras else None


def build(args) -> list[dict]:
    repo = args.repo
    if not re.match(r"^[\w.-]+/[\w.-]+$", repo):
        raise BadInput(f"--repo must be OWNER/NAME, got {repo!r}")
    base_url = f"https://github.com/{repo}"
    merged = _check_list(_load_json(args.merged, "merged"), "merged")
    issues = _check_list(_load_json(args.issues, "issues"), "issues")
    try:
        with open(args.history, encoding="utf-8", errors="replace") as fh:
            history = parse_history(fh.read())
    except OSError as exc:
        raise BadInput(f"history: cannot read {args.history} ({exc.strerror})") from None
    stats_lists: dict[str, set[int]] = {}
    if args.stats:
        stats = _load_json(args.stats, "stats")
        if not isinstance(stats, dict):
            raise BadInput("stats: expected a JSON object")
        prs = ((stats.get("lookback") or {}).get("prs")) or {}
        for key in ("reverted", "reopened", "followed_up"):
            stats_lists[key] = {n for n in prs.get(key) or [] if _int(n) is not None}

    page = {pr["number"]: pr for pr in merged}
    issue_by_number = {i["number"]: i for i in issues}
    parents = {c["sha"]: c["parents"] for c in history}

    # PR → its commits: the page's merge commit plus subjects ending `(#PR)`.
    commits_by_pr: dict[int, set[str]] = {}
    for c in history:
        subject = c["message"].strip().split("\n", 1)[0].strip()
        if subject.startswith('Revert "'):
            continue
        m = SUBJECT_PR_RE.search(subject)
        if m:
            commits_by_pr.setdefault(int(m.group(1)), set()).add(c["sha"])
    # PR → the issues it closed (closingIssuesReferences ∪ closing keywords).
    closes: dict[int, set[int]] = {}
    for n, pr in page.items():
        nums = {_int(r.get("number")) for r in pr.get("closingIssuesReferences") or []
                if isinstance(r, dict)}
        nums |= {int(x) for x in CLOSING_RE.findall(pr.get("body") or "")}
        closes[n] = {x for x in nums if x is not None}
    closed_by: dict[int, list[int]] = {}
    for n, nums in closes.items():
        for issue in nums:
            closed_by.setdefault(issue, []).append(n)

    found: dict[int, dict] = {}

    def add(pr_number: int, signal: str, evidence, defect=None, source=None, files=()):
        entry = found.setdefault(pr_number, {
            "signals": [], "evidence": [], "defects": [], "files": set(),
        })
        if signal not in entry["signals"]:
            entry["signals"].append(signal)
        for ev in evidence if isinstance(evidence, list) else [evidence]:
            if ev not in entry["evidence"]:
                entry["evidence"].append(ev)
        if defect:
            entry["defects"].append((signal, defect, source))
        entry["files"].update(files)

    # reverted
    for c in history:
        msg = c["message"]
        named_shas = {s.lower() for s in REVERT_FOOTER_RE.findall(msg)}
        named_prs = {int(n) for n in REVERT_PR_RE.findall(msg)}
        if not named_shas and not named_prs:
            continue
        subject = msg.strip().split("\n", 1)[0].strip()
        m = SUBJECT_PR_RE.search(subject)
        revert_pr = page.get(int(m.group(1))) if m else None
        for n, pr in page.items():
            oid = str((pr.get("mergeCommit") or {}).get("oid") or "").lower()
            shas = commits_by_pr.get(n, set()) | ({oid} if oid else set())
            if n not in named_prs and not shas & named_shas:
                continue
            body = [p for p in _paragraphs(msg)[1:]
                    if not REVERT_FOOTER_RE.match(p) and not REVERT_PR_RE.match(p)]
            defect, source = (body[0], "revert_body") if body else (subject, "revert_subject")
            files = set(_files(revert_pr)) & set(_files(pr)) if revert_pr else set()
            add(n, "reverted", {"kind": "revert_commit", "ref": c["sha"],
                                "url": f"{base_url}/commit/{c['sha']}"}, defect, source, files)

    # reopened: a reopen event after the merge. It is charged to the PR whose
    # commit closed the issue last before it (the `closed` event's commit_id),
    # else to the last PR that closed the issue and merged before it.
    pr_by_sha: dict[str, int] = {}
    for n, shas in commits_by_pr.items():
        for sha in shas:
            pr_by_sha.setdefault(sha, n)
    for n, pr in page.items():
        oid = str((pr.get("mergeCommit") or {}).get("oid") or "").lower()
        if oid:
            pr_by_sha[oid] = n
    numbers = set(closed_by)
    if args.timeline and os.path.isdir(args.timeline):
        numbers |= {int(f[:-5]) for f in os.listdir(args.timeline)
                    if f.endswith(".json") and f[:-5].isdigit()}
    for issue_number in sorted(numbers):
        events = _timeline_events(args.timeline, issue_number)
        if not events:
            continue
        last_closer = None
        for event in events:
            kind = event.get("event")
            if kind == "closed":
                last_closer = pr_by_sha.get(str(event.get("commit_id") or "").lower())
                continue
            if kind != "reopened":
                continue
            at = _epoch(event.get("created_at"))
            if at is None:
                raise BadInput(f"timeline #{issue_number}: a reopened event has no created_at")
            pr_number = last_closer
            if pr_number is None:
                before = [(_epoch(page[n].get("mergedAt")), n)
                          for n in closed_by.get(issue_number, [])]
                before = [(t, n) for t, n in before if t is not None and t < at]
                pr_number = max(before)[1] if before else None
            last_closer = None
            if pr_number is None:
                continue
            anchor = f"#event-{event['id']}" if _int(event.get("id")) is not None else ""
            actor = ((event.get("actor") or {}).get("login")) or "?"
            comment = _reopen_comment(events, at)
            add(pr_number, "reopened", {
                "kind": "reopen_event",
                "ref": f"#{issue_number} reopened {event.get('created_at')} by {actor}",
                "url": f"{base_url}/issues/{issue_number}{anchor}",
            }, comment, "reopen_comment")

    # followed_up: a bug issue naming the PR, or the issue it closed, as cause
    def fix_files(follow: dict, pr: dict) -> set[str]:
        out: set[str] = set()
        for fix_n in closed_by.get(follow["number"], []):
            out |= set(_files(page[fix_n])) & set(_files(pr))
        return out

    def follow_evidence(follow: dict) -> list[dict]:
        ev = [{"kind": "follow_up_issue", "ref": f"#{follow['number']}",
               "url": f"{base_url}/issues/{follow['number']}"}]
        for fix_n in sorted(closed_by.get(follow["number"], [])):
            ev.append({"kind": "fix_pr", "ref": f"#{fix_n}", "url": f"{base_url}/pull/{fix_n}"})
        return ev

    def follow_defect(follow: dict) -> str:
        first = _first_prose(follow.get("body") or "")
        title = str(follow.get("title") or "").strip()
        return f"{title}\n\n{first}" if first else title

    for follow in issues:
        if "bug" not in _labels(follow):
            continue
        created = _epoch(follow.get("createdAt"))
        for cited in {int(x) for x in CAUSE_RE.findall(follow.get("body") or "")}:
            targets = [cited] if cited in page else []
            if not targets and cited in closed_by:
                # the cited issue: the last PR that closed it before the follow-up
                cands = [(_epoch(page[n].get("mergedAt")) or 0, n) for n in closed_by[cited]
                         if created is None or (_epoch(page[n].get("mergedAt")) or 0) < created]
                targets = [max(cands)[1]] if cands else []
            for n in targets:
                if n == follow["number"]:
                    continue
                merged_at = _epoch(page[n].get("mergedAt"))
                if created is not None and merged_at is not None and created <= merged_at:
                    continue
                add(n, "followed_up", follow_evidence(follow), follow_defect(follow),
                    "follow_up_issue", fix_files(follow, page[n]))

    # --stats: gi-stats's look-back lists, each still needing its evidence
    unmatched = []
    for key, prs in sorted(stats_lists.items()):
        for n in sorted(prs):
            if n in found and key in found[n]["signals"]:
                continue
            pr = page.get(n)
            hit = False
            if pr is not None and key == "reopened":
                for issue_number in sorted(closes.get(n, ())):
                    issue = issue_by_number.get(issue_number)
                    if issue and (str(issue.get("state")).upper() == "OPEN"
                                  or str(issue.get("stateReason")).upper() == "REOPENED"):
                        add(n, "reopened", {"kind": "reopened_issue", "ref": f"#{issue_number}",
                                            "url": f"{base_url}/issues/{issue_number}"})
                        hit = True
            elif pr is not None and key == "followed_up":
                merged_at = _epoch(pr.get("mergedAt"))
                ref = re.compile(rf"(?:#|/pull/){n}\b")
                for follow in issues:
                    created = _epoch(follow.get("createdAt"))
                    if ("bug" not in _labels(follow) or follow["number"] in closes.get(n, ())
                            or not ref.search(follow.get("body") or "")
                            or (merged_at is not None and created is not None
                                and created <= merged_at)):
                        continue
                    add(n, "followed_up", follow_evidence(follow), follow_defect(follow),
                        "follow_up_issue", fix_files(follow, pr))
                    hit = True
            if not hit:
                unmatched.append(f"#{n} ({key})")
    if unmatched:
        print("⚠ review-outcome-eval: gi-stats flags with no evidence link here, not entries: "
              + ", ".join(unmatched), file=sys.stderr)

    entries = []
    order = {"followed_up": 0, "reopened": 1, "reverted": 2}
    for n in sorted(found):
        pr = page.get(n)
        if pr is None:
            raise BadInput(f"PR #{n} is flagged but missing from the merged page")
        head = str(pr.get("headRefOid") or "").lower()
        if not SHA_RE.match(head):
            raise BadInput(f"PR #{n}: headRefOid is not a 40-hex sha")
        merge = str((pr.get("mergeCommit") or {}).get("oid") or "").lower()
        if not SHA_RE.match(merge):
            raise BadInput(f"PR #{n}: mergeCommit.oid is not a 40-hex sha")
        first_parents = parents.get(merge) or []
        if not first_parents:
            print(f"⚠ review-outcome-eval: PR #{n}: merge commit {merge[:12]} has no parent "
                  "in the history; base is null", file=sys.stderr)
        item = found[n]
        defects = sorted(item["defects"], key=lambda d: order[d[0]])
        entries.append({
            "pr": n,
            "pre_merge_head": head,
            "merge_commit": merge,
            "base": first_parents[0] if first_parents else None,
            "signal": sorted(item["signals"], key=lambda s: order[s]),
            "evidence": item["evidence"],
            "defect": defects[0][1] if defects else None,
            "defect_source": defects[0][2] if defects else "missing",
            "defect_files": sorted(item["files"]),
        })
    return entries


# ── score ──────────────────────────────────────────────────────────────────

def _norm(path) -> str | None:
    return path.removeprefix("./") if isinstance(path, str) and path else None


def score(args) -> dict:
    commit = str(args.reviewer_commit or "").lower()
    if not SHA_RE.match(commit):
        raise BadInput(f"--reviewer-commit must be a 40-hex sha, got {args.reviewer_commit!r}")
    entries = _load_json(args.set, "set")
    if not isinstance(entries, list):
        raise BadInput("set: expected a JSON array")
    by_pr: dict[int, dict] = {}
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict) or _int(entry.get("pr")) is None:
            raise BadInput(f"set: entry {i} has no integer `pr`")
        files = entry.get("defect_files")
        if not isinstance(files, list) or not all(isinstance(f, str) for f in files):
            raise BadInput(f"set: PR #{entry['pr']}: defect_files is not a list of paths")
        if entry["pr"] in by_pr:
            raise BadInput(f"set: PR #{entry['pr']} appears twice")
        by_pr[entry["pr"]] = entry

    reviews_raw = _load_json(args.reviews, "reviews")
    if not isinstance(reviews_raw, list):
        raise BadInput("reviews: expected a JSON array of {pr, review}")
    reviews: dict[int, list[dict]] = {}
    for i, item in enumerate(reviews_raw):
        pr = _int(item.get("pr")) if isinstance(item, dict) else None
        if pr is None:
            raise BadInput(f"reviews: item {i} has no integer `pr`")
        if pr not in by_pr:
            raise BadInput(f"reviews: PR #{pr} is not in the set")
        if pr in reviews:
            raise BadInput(f"reviews: PR #{pr} has two reviews")
        review = item.get("review")
        if not isinstance(review, dict) or not isinstance(review.get("issues"), list) \
                or not all(isinstance(f, dict) for f in review["issues"]):
            raise BadInput(f"reviews: PR #{pr}: review has no `issues` array of objects")
        reviews[pr] = review["issues"]

    judgements: dict[tuple[int, int], dict] = {}
    if args.judgements:
        raw = _load_json(args.judgements, "judgements")
        if not isinstance(raw, list):
            raise BadInput("judgements: expected a JSON array")
        for i, j in enumerate(raw):
            pr = _int(j.get("pr")) if isinstance(j, dict) else None
            idx = _int(j.get("finding_index")) if isinstance(j, dict) else None
            if pr is None or idx is None:
                raise BadInput(f"judgements: item {i} needs integer `pr` and `finding_index`")
            if j.get("verdict") not in VERDICTS:
                raise BadInput(f"judgements: item {i}: verdict must be same, different or unsure")
            if pr not in reviews or not 0 <= idx < len(reviews[pr]):
                raise BadInput(f"judgements: item {i}: PR #{pr} has no reviewed finding {idx}")
            if (pr, idx) in judgements:
                raise BadInput(f"judgements: PR #{pr} finding {idx} is judged twice")
            judgements[(pr, idx)] = j

    results, unclear_list = [], []
    for pr in sorted(by_pr):
        entry = by_pr[pr]
        defect_files = {_norm(f) for f in entry["defect_files"]}
        if pr not in reviews:
            verdict, finding, reason = "unclear", None, "no review"
        else:
            findings = reviews[pr]
            candidates = []
            for idx, f in enumerate(findings):
                paths = {_norm(f.get("file"))} | {
                    _norm(loc.get("file")) for loc in f.get("locations") or []
                    if isinstance(loc, dict)}
                if not defect_files or paths & defect_files:
                    candidates.append(idx)
            same = [i for i in candidates if judgements.get((pr, i), {}).get("verdict") == "same"]
            judged = [judgements.get((pr, i), {}).get("verdict") for i in candidates]
            if not candidates:
                verdict, finding = "missed", None
                reason = "no finding touches the defect files" if findings else "no findings"
            elif same:
                verdict, finding = "caught", same[0]
                why = judgements[(pr, same[0])].get("reason") or ""
                reason = f"judge: same — {why}" if why else "judge: same"
            elif all(v == "different" for v in judged):
                verdict, finding = "missed", None
                reason = f"judge: different on all {len(candidates)} candidate finding(s)"
            else:
                verdict, finding = "unclear", None
                open_ = [i for i, v in zip(candidates, judged) if v != "different"]
                reason = "candidate finding(s) " + ", ".join(map(str, open_)) \
                    + " not judged same or different"
        results.append({"pr": pr, "verdict": verdict, "finding": finding, "reason": reason})
        if verdict == "unclear":
            unclear_list.append({
                "pr": pr, "reason": reason, "defect": entry.get("defect"),
                "evidence": [e.get("url") for e in entry.get("evidence") or []
                             if isinstance(e, dict)],
            })
    counts = {v: sum(r["verdict"] == v for r in results) for v in ("caught", "missed", "unclear")}
    denominator = counts["caught"] + counts["missed"]
    return {
        "reviewer_commit": commit,
        "entries": results,
        **counts,
        "catch_rate": round(counts["caught"] / denominator, 4) if denominator else None,
        "unclear_list": unclear_list,
    }


# ── cli ────────────────────────────────────────────────────────────────────

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="review-outcome-eval.py",
        description="Build a reviewer evaluation set from PRs that went wrong, and score "
                    "a review run against it. Offline: reads files, never calls gh or git.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="pre-fetched gh/git data → evaluation set (JSON array)")
    b.add_argument("--repo", required=True, help="OWNER/NAME, for evidence URLs")
    b.add_argument("--merged", required=True)
    b.add_argument("--issues", required=True)
    b.add_argument("--history", required=True)
    b.add_argument("--timeline", help="directory of <issue>.json timeline pages")
    b.add_argument("--stats", help="gi-stats.py --json output")
    s = sub.add_parser("score", help="set + reviews + judgements → caught/missed/unclear")
    s.add_argument("--set", required=True)
    s.add_argument("--reviews", required=True)
    s.add_argument("--judgements")
    s.add_argument("--reviewer-commit", required=True)
    args = parser.parse_args(argv)
    try:
        out = build(args) if args.cmd == "build" else score(args)
    except BadInput as exc:
        print(f"✗ review-outcome-eval: {exc}", file=sys.stderr)
        return 3
    json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
