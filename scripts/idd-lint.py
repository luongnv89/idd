#!/usr/bin/env python3
"""idd-lint — IDD Spec conformance checker. No LLM, no network, no dependencies.

Validates Issue-Driven Development artifacts against the IDD Spec
(https://github.com/luongnv89/idd/blob/main/SPEC.md) from plain data:

  idd-lint issue  [FILE|-]              lint an issue body           (L1, §1–§2)
  idd-lint branch NAME                  lint a branch name           (L2, §3.1)
  idd-lint commit MSG [MSG ...]         lint commit message(s)       (L2, §3.2)
  idd-lint commit --range A..B          lint a git commit range      (L2, §3.2)
  idd-lint pr     [FILE|-] [--title T] [--type bug|...]
                                        lint a PR body (+ title)     (L2 §5, L3 §4)
  idd-lint repo   [--base REF]          lint current branch + commits vs base
  idd-lint stats  [--branch REF] [--since DATE] [--no-github] [--json]
                                        evidence report: trace-completeness,
                                        Decision-Record coverage, run outcomes,
                                        slowest recorded run phase, review
                                        rules that never fired
  idd-lint corrections [--record] [--approve KEY | --reject KEY | --landed KEY]
                                        recurring corrections → deduplicated,
                                        approval-gated improvement proposals
                                        (issue #524, docs/correction-guards.md)

FILE of `-` (or omitted) reads stdin. `--level L1|L2|L3` (default L3) selects
the conformance level to enforce; checks above the selected level are skipped.
Exit codes: 0 = conformant (warnings allowed), 1 = errors found, 2 = usage.
`stats` is a report, not a lint of issue/PR text — it exits 0 unless a run-log
row exceeds its class QA-cycle ceiling without `breach_reason` (issue #308).
`--since` accepts any git approxidate. Prefer an unambiguous absolute form —
`--since '2026-08-15 00:00:00'`. A bare `YYYY-MM-DD` is normalized to midnight
before it reaches git, because git otherwise fills the time of day from the
current wall clock and the window silently shifts with the hour you run it.
git reads that date in the *local* zone while a PR's `mergedAt` is UTC, so a PR
merged at `2026-08-14T23:00Z` is inside a `2026-08-15` window in UTC+2.

CI example (GitHub Actions):

  gh pr view "$PR" --json body -q .body \\
    | python3 scripts/idd-lint.py pr - --title "$(gh pr view "$PR" --json title -q .title)"
  python3 scripts/idd-lint.py repo --base origin/main
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import unicodedata
from datetime import datetime, timezone
from typing import Callable, NamedTuple
from pathlib import Path

SPEC_VERSION = "1.4"
SPEC_URL = "https://github.com/luongnv89/idd/blob/main/SPEC.md"

MARKER_RE = re.compile(r"<!--\s*(?:gitissue|idd):normalized\s+v(\d+)\s*-->")
SECTION_RE = re.compile(r"^## +(.+?)\s*$")
CONFIDENCE_RE = re.compile(r"\((?:high|medium) confidence\)|\(needs review\)")
CHECKBOX_RE = re.compile(r"^\s*[-*] \[[ xX]\] \S", re.MULTILINE)
# Dependency markers: a mirror of src/shared/scripts/gi-deps.py, so the lint
# and the merge gate read one set of references.
CLAUSE_RE = re.compile(r"(?i)\b(?:depends\s+on|blocked\s+by|discovered\s+in|part\s+of)\b")
DEPENDENCY_CLAUSE_RE = re.compile(r"(?i)^(?:depends\s+on|blocked\s+by)\b")
PROVENANCE_CLAUSE_RE = re.compile(r"(?i)^discovered\s+in\b")
CROSS_REPO_TOKEN_RE = re.compile(r"(?<![\w.#/-])[\w.-]+/[\w.-]+#\d+")
BARE_ISSUE_RE = re.compile(r"(?<![\w/])#\d+(?:/#\d+)*")
PART_MARKER_RE = re.compile(r"\bpart of:?\s*(#\d+)", re.IGNORECASE)
LIST_ITEM_RE = re.compile(r"^[-*] +(.*\S)")
CONSTRAINT_LABEL_RE = re.compile(r"^(?:\[[ xX]\] )?\*\*(?:Non-goal|Invariant|Limit):\*\*")

ISSUE_TYPES = ("bug", "feature", "improvement")
BRANCH_TYPES = ("fix", "feat", "refactor", "docs", "test", "chore")
COMMIT_TYPES = ("feat", "fix", "refactor", "docs", "test", "chore", "style", "perf")

BRANCH_RE = re.compile(r"^(fix|feat|refactor|docs|test|chore)/(\d+)((?:-[a-z0-9]+)+)$")
BRANCH_EXEMPT_RE = re.compile(r"^(hotfix|release)/[a-z0-9][a-z0-9.-]*$")
COMMIT_RE = re.compile(
    r"^(feat|fix|refactor|docs|test|chore|style|perf)"  # type
    r"(?:\(([a-z0-9._-]+)\))?"                          # optional scope
    r": (.+?) \(#(\d+)\)$"                              # description + issue ref
)

DR_HEADING = "## Decision Record"
BARE_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# Approxidate spellings that legitimately resolve to *now*, so a resolved
# timestamp of ~now from one of these is an answer, not a parse failure.
NOW_TOKENS = {"now", "today", "@now"}
ADR_NO_BACKFILL = "docs/decisions/no-backfill-merged-decision-records.md"

DR_FIELDS = ("Root cause", "Options considered", "Options rejected", "Selected option", "Residual risk")
AC_STATUSES = ("pass", "fail", "unverified")
NO_AC_NOTE_RE = re.compile(r"no acceptance criteria defined", re.IGNORECASE)
# IDD resolver provenance line (issue #567) — an implementation field (§4.1 MAY).
PRODUCED_BY_RE = re.compile(
    r"^- \*\*Produced by:\*\* model [^·\s][^·\n]*? · effort [^·\s][^·\n]*?"
    r" · skill [a-z0-9-]+@\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)? · locally modified (?:yes|unknown)[ \t]*$",
    re.MULTILINE,
)

# IDD resolver verification line (issue #667): how the PR was verified, `none`
# for a part that did not run.
VERIFICATION_LINE_RE = re.compile(r"^- \*\*Verification:\*\*", re.MULTILINE)
VERIFICATION_RE = re.compile(
    r"^- \*\*Verification:\*\* tests (?:none|failed|\d+@[0-9a-f]{7,40})"
    r" · recipe (?:none|(?:pass|fail) \d+/\d+)"
    r" · criteria (?:none|\d+ pass, \d+ unverified, \d+ fail)"
    r" · review (?:none|clean \(\d+ cycles?\)|open \(\d+ findings?\))[ \t]*$",
    re.MULTILINE,
)

LEVELS = ("L1", "L2", "L3")

BRANCH_NAME_WARN_LENGTH = 50
COMMIT_SUBJECT_WARN_LENGTH = 72
COMMIT_LABEL_MAX_LENGTH = 60
SOFT_COMMAND_TIMEOUT_SECONDS = 60
APPROXIDATE_NOW_TOLERANCE_SECONDS = 2
MIN_ISSUE_FETCH_LIMIT = 500
PASS_PERCENT_THRESHOLD = 80
WARN_PERCENT_THRESHOLD = 40
DEFAULT_GITHUB_FETCH_LIMIT = 200

# Bounded tail over rotated run-log segments (F-PERF-006): the same newest-N
# window gi-runlog's readers scan, so every consumer sees one logical log.
MAX_RUN_SEGMENTS = 10

# Corrections subcommand (issue #524): key length cap and default history window.
CORRECTION_KEY_MAX_LENGTH = 40
DEFAULT_CORRECTION_COMMIT_LIMIT = 500


class Finding:
    def __init__(self, severity: str, code: str, message: str) -> None:
        self.severity = severity  # "error" | "warn" | "info" | "ok"
        self.code = code
        self.message = message


def ok(code, msg):
    return Finding("ok", code, msg)


def err(code, msg):
    return Finding("error", code, msg)


def warn(code, msg):
    return Finding("warn", code, msg)


def info(code, msg):
    return Finding("info", code, msg)


# --- Parsing helpers ----------------------------------------------------------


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


# --- Issue checks (L1, §1–§2) ---------------------------------------------------


class IssueLintContext:
    def __init__(self, body: str) -> None:
        self.body = body
        self.sections = split_sections(body)
        self.issue_type: str | None = None


def _check_issue_marker(context: IssueLintContext) -> list[Finding]:
    m = MARKER_RE.search(context.body)
    if not m:
        return [err("I01", "normalization marker '<!-- idd:normalized v1 -->' missing (§1.1)")]
    if not MARKER_RE.search(first_content_line(context.body)):
        return [warn("I01", "normalization marker present but not on the first line (§1.1)")]
    return [ok("I01", f"normalization marker present (v{m.group(1)}) (§1.1)")]


def _check_issue_type(context: IssueLintContext) -> list[Finding]:
    if "Type" not in context.sections:
        return [err("I02", "missing '## Type' section (§1.1)")]
    raw = strip_confidence(first_content_line(context.sections["Type"]))
    context.issue_type = raw.lower()
    if context.issue_type in ISSUE_TYPES:
        return [ok("I02", f"type is '{raw}' (§1.1)")]
    if raw:
        return [warn("I02", f"type '{raw}' is not one of Bug/Feature/Improvement — allowed only as a documented implementation extension (§1.1)")]
    return [err("I02", "'## Type' section is empty (§1.1)")]


def _check_issue_description(context: IssueLintContext) -> list[Finding]:
    if "Description" not in context.sections:
        return [err("I03", "missing '## Description' section (§1.1)")]
    return [ok("I03", "description section present (§1.1)")]


def _check_issue_type_fields(context: IssueLintContext) -> list[Finding]:
    required_fields = {
        "bug": ("**Current behavior:**", "**Expected behavior:**"),
        "improvement": ("**Current state:**", "**Proposed change:**"),
    }.get(context.issue_type or "", ())
    findings: list[Finding] = []
    for field in required_fields:
        if field in context.body:
            findings.append(ok("I04", f"{field} present (§1.1)"))
        else:
            findings.append(err("I04", f"{context.issue_type} issue missing required field {field} (§1.1)"))
    return findings


def _check_reporter_context(context: IssueLintContext) -> list[Finding]:
    if "> **Reporter Context**" in context.body:
        return [ok("I05", "Reporter Context blockquote present (§1.1)")]
    return [warn("I05", "no '> **Reporter Context**' blockquote — required when normalizing, recommended always (§1.1)")]


def _check_acceptance_criteria(context: IssueLintContext) -> list[Finding]:
    section = context.sections.get("Acceptance Criteria")
    if section is None:
        return [err("I06", "missing '## Acceptance Criteria' section (§1.1)")]
    if not CHECKBOX_RE.search(section):
        return [err("I06", "'## Acceptance Criteria' has no '- [ ]' checkbox items (§1.1)")]
    count = len(CHECKBOX_RE.findall(section))
    return [ok("I06", f"acceptance criteria present ({count} checkbox{'es' if count != 1 else ''}) (§1.1)")]


def _check_issue_metadata(context: IssueLintContext) -> list[Finding]:
    section = context.sections.get("Metadata")
    if section is None:
        return [err("I07", "missing '## Metadata' section (§1.1)")]
    findings: list[Finding] = []
    for label in ("**Priority:**", "**Effort:**", "**Labels:**"):
        if label in section:
            findings.append(ok("I07", f"metadata field {label} present (§1.1)"))
        else:
            findings.append(err("I07", f"metadata missing {label} line (§1.1)"))
    return findings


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


def _check_issue_dependencies(context: IssueLintContext) -> list[Finding]:
    deps: list[str] = []
    seen_dep: set[str] = set()
    for line in context.body.splitlines():
        for segment in _clause_segments(line, DEPENDENCY_CLAUSE_RE):
            for ref_digits in _local_issue_refs(segment):
                ref = "#" + ref_digits
                if ref not in seen_dep:
                    seen_dep.add(ref)
                    deps.append(ref)
    return [info("I08", f"dependency markers found: {', '.join(deps)} (§2)")] if deps else []


def _check_issue_hierarchy(context: IssueLintContext) -> list[Finding]:
    parents = [match.group(1) for match in PART_MARKER_RE.finditer(context.body)]
    if not parents:
        return []
    return [info("I09", f"hierarchy marker: Part of {', '.join(parents)} (§2.1)")]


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


def _check_issue_provenance(context: IssueLintContext) -> list[Finding]:
    sources = ["#" + ref for ref in provenance_sources(context.body)]
    if not sources:
        return []
    return [info("I11", f"provenance marker: Discovered in {', '.join(sources)} (§2.2)")]


def _check_issue_constraints(context: IssueLintContext) -> list[Finding]:
    """Optional `## Constraints` (spec 1.2): absent is silent, so every issue
    normalized before the section existed stays conformant."""
    section = context.sections.get("Constraints")
    if section is None:
        return []
    items = [m.group(1) for m in map(LIST_ITEM_RE.match, section.splitlines()) if m]
    if not items:
        return [warn("I10", "'## Constraints' has no list items — omit the section when none were stated (§1.1)")]
    findings: list[Finding] = []
    if CHECKBOX_RE.search(section):
        findings.append(warn("I10", "'## Constraints' uses checkboxes — constraints are plain list items, not acceptance criteria (§1.1)"))
    unlabeled = sum(1 for item in items if not CONSTRAINT_LABEL_RE.match(item))
    if unlabeled:
        findings.append(warn("I10", f"{unlabeled} constraint item(s) lack a **Non-goal:**/**Invariant:**/**Limit:** label (§1.1)"))
    findings.append(ok("I10", f"constraints present ({len(items)} item{'s' if len(items) != 1 else ''}) (§1.1)"))
    return findings


IssueCheck = Callable[[IssueLintContext], list[Finding]]
ISSUE_CHECKS: tuple[IssueCheck, ...] = (
    _check_issue_marker,
    _check_issue_type,
    _check_issue_description,
    _check_issue_type_fields,
    _check_reporter_context,
    _check_acceptance_criteria,
    _check_issue_metadata,
    _check_issue_dependencies,
    _check_issue_hierarchy,
    _check_issue_provenance,
    _check_issue_constraints,
)


def lint_issue(body: str) -> list[Finding]:
    context = IssueLintContext(body)
    return [finding for check in ISSUE_CHECKS for finding in check(context)]


# --- Branch checks (L2, §3.1) ---------------------------------------------------


def lint_branch(name: str) -> list[Finding]:
    findings: list[Finding] = []
    if BRANCH_EXEMPT_RE.match(name):
        findings.append(ok("B01", f"'{name}' is a workflow-driven hotfix/release branch — issue number optional (§3.1)"))
    elif BRANCH_RE.match(name):
        findings.append(ok("B01", f"'{name}' matches <type>/<issue>-<description> (§3.1)"))
    else:
        findings.append(err("B01", f"'{name}' does not match <type>/<issue-number>-<short-description> with type in {'/'.join(BRANCH_TYPES)} — lowercase, hyphen-separated (§3.1)"))
    if len(name) > BRANCH_NAME_WARN_LENGTH:
        findings.append(warn("B02", f"branch name is {len(name)} chars — should stay under {BRANCH_NAME_WARN_LENGTH} (§3.1)"))
    return findings


# --- Commit checks (L2, §3.2) ---------------------------------------------------


def lint_commit(subject: str) -> list[Finding]:
    findings: list[Finding] = []
    subject = subject.strip().splitlines()[0] if subject.strip() else ""
    label = (
        subject
        if len(subject) <= COMMIT_LABEL_MAX_LENGTH
        else subject[:COMMIT_LABEL_MAX_LENGTH - len("...")] + "..."
    )

    if subject.startswith(("Merge ", "Revert ")):
        findings.append(info("C01", f"'{label}' — merge/revert commit, skipped (§3.2)"))
        return findings

    m = COMMIT_RE.match(subject)
    if not m:
        findings.append(err("C01", f"'{label}' does not match <type>(<scope>): <description> (#N) with type in {'/'.join(COMMIT_TYPES)} (§3.2)"))
        return findings

    ctype, scope, desc, issue = m.groups()
    findings.append(ok("C01", f"'{label}' matches the commit grammar (type={ctype}, issue=#{issue}) (§3.2)"))
    if desc and desc[0].isupper():
        findings.append(err("C02", f"'{label}' — description must be lowercase (§3.2)"))
    if desc.rstrip().endswith("."):
        findings.append(err("C03", f"'{label}' — description must not end with a period (§3.2)"))
    if len(subject) > COMMIT_SUBJECT_WARN_LENGTH:
        findings.append(warn("C04", f"'{label}' — first line is {len(subject)} chars, keep under {COMMIT_SUBJECT_WARN_LENGTH} (§3.2)"))
    if not scope:
        findings.append(info("C05", f"'{label}' — no scope; scope is optional but recommended (§3.2)"))
    return findings


# --- PR checks (L2 §3.3+§5, L3 §4) ------------------------------------------------


CLOSING_KEYWORD_RE = r"(?i)\b(close[sd]?|fix(e[sd])?|resolve[sd]?)\s+#{n}\b"


def ac_verification_rows(body: str) -> list[list[str]]:
    """Data rows of the `## Acceptance Criteria Verification` table (§5.2)."""
    acv = split_sections(body).get("Acceptance Criteria Verification") or ""
    rows = [
        [c.strip() for c in line.strip().strip("|").split("|")]
        for line in acv.splitlines()
        if line.strip().startswith("|") and "---" not in line
    ]
    return [
        r for r in rows
        if len(r) >= 3 and not (r[0].lower() == "criterion" and r[1].lower() == "status")
    ]


def is_deferred_row(row: list[str]) -> bool:
    """A criterion the PR declares open: Status `unverified`, Evidence says `deferred` (§5.1)."""
    return row[1].lower() == "unverified" and "deferred" in row[2].lower()


def intentional_reference_problem(body: str, n: str, title: str | None) -> str | None:
    """Why a `Refs #N` first line is not a valid intentional reference, or None (§5.1)."""
    if title is not None:
        m = COMMIT_RE.match(title.strip())
        if m and m.group(4) != n:
            return f"the title names #{m.group(4)}, not #{n}"
    if re.search(CLOSING_KEYWORD_RE.format(n=n), body):
        return f"the body also carries a closing keyword for #{n}"
    rows = ac_verification_rows(body)
    deferred = [r for r in rows if is_deferred_row(r)]
    if not deferred:
        return "no deferred acceptance-criteria row (Status 'unverified', Evidence 'deferred') declares what stays open"
    if len(deferred) == len(rows):
        return "every acceptance-criteria row is deferred — nothing is delivered"
    return None


def lint_pr(body: str, title: str | None, issue_type: str | None, level: str) -> list[Finding]:
    findings: list[Finding] = []
    sections = split_sections(body)

    # P01 (L2) — title follows the commit grammar (§3.3)
    pr_is_fix = False
    if title is None:
        findings.append(info("P01", "no --title given — PR title check skipped (§3.3)"))
    else:
        m = COMMIT_RE.match(title.strip())
        if m:
            pr_is_fix = m.group(1) == "fix"
            findings.append(ok("P01", f"title matches <type>(<scope>): <description> (#N) (§3.3)"))
        else:
            findings.append(err("P01", f"title '{title}' does not match <type>(<scope>): <description> (#N) (§3.3)"))

    # P02 (L2) — first body line is `Closes #N`, or a valid intentional
    # `Refs #N` partial delivery (§3.3, §5.1)
    first = first_content_line(body)
    refs = re.match(r"^Refs #(\d+)$", first)
    if re.match(r"^Closes #\d+$", first):
        findings.append(ok("P02", f"body first line is '{first}' (§5.1)"))
    elif refs:
        problem = intentional_reference_problem(body, refs.group(1), title)
        if problem is None:
            findings.append(ok("P02", f"body first line is '{first}' — intentional partial delivery (§5.1)"))
        else:
            findings.append(err("P02", f"'{first}' is not a valid intentional reference: {problem} (§5.1)"))
    else:
        findings.append(err("P02", "body must start with 'Closes #N' (or a valid intentional 'Refs #N') on its first line (§3.3, §5.1)"))

    # P03 (L2) — Acceptance Criteria Verification table (§5.2)
    acv = sections.get("Acceptance Criteria Verification")
    if acv is None:
        if NO_AC_NOTE_RE.search(body):
            findings.append(ok("P03", "explicit no-acceptance-criteria note present (§5.2)"))
        else:
            findings.append(err("P03", "missing '## Acceptance Criteria Verification' table (or explicit no-criteria note) (§5.2)"))
    else:
        rows = [
            [c.strip() for c in line.strip().strip("|").split("|")]
            for line in acv.splitlines()
            if line.strip().startswith("|") and "---" not in line
        ]

        def _is_acv_header(r: list[str]) -> bool:
            # The canonical header (§5.2). Detected by content, not position,
            # so a headerless table keeps its first data row.
            return (
                len(r) >= 3
                and r[0].lower() == "criterion"
                and r[1].lower() == "status"
                and r[2].lower() == "evidence"
            )

        data_rows = [r for r in rows if len(r) >= 3 and not _is_acv_header(r)]
        if not data_rows:
            if NO_AC_NOTE_RE.search(acv):
                findings.append(ok("P03", "explicit no-acceptance-criteria note present (§5.2)"))
            else:
                findings.append(err("P03", "'## Acceptance Criteria Verification' has no data rows (§5.2)"))
        else:
            bad = [r for r in data_rows if r[1].lower() not in AC_STATUSES]
            no_evidence = [r for r in data_rows if not r[2]]
            if bad:
                findings.append(err("P03", f"AC verification rows with status outside pass/fail/unverified: {len(bad)} (§5.2)"))
            elif no_evidence:
                findings.append(err("P03", f"AC verification rows without evidence: {len(no_evidence)} (§5.2)"))
            else:
                findings.append(ok("P03", f"AC verification table valid ({len(data_rows)} row{'s' if len(data_rows) != 1 else ''}) (§5.2)"))

    if level in ("L1", "L2"):
        return findings

    # P04 (L3) — Decision Record fields (§4.1)
    dr = sections.get("Decision Record")
    if dr is None:
        findings.append(err("P04", "missing '## Decision Record' section (§4.1)"))
    else:
        for field in DR_FIELDS:
            if f"**{field}:**" in dr:
                findings.append(ok("P04", f"Decision Record field **{field}:** present (§4.1)"))
            else:
                findings.append(err("P04", f"Decision Record missing **{field}:** (§4.1 — labels are string-matched, do not rename)"))

        # P05 (L3) — Reproduction required for bug issues (§4.1)
        is_bug = (issue_type or "").lower() == "bug" or (issue_type is None and pr_is_fix)
        if is_bug:
            if "**Reproduction:**" in dr:
                findings.append(ok("P05", "Reproduction evidence present for bug fix (§4.1)"))
            else:
                findings.append(err("P05", "bug fix without **Reproduction:** field in the Decision Record (§4.1)"))

        # P06 (L3) — Analyzed at line (§4.1, SHOULD)
        if re.search(r"^Analyzed at:", dr, re.MULTILINE):
            findings.append(ok("P06", "'Analyzed at:' line present (§4.1)"))
        else:
            findings.append(warn("P06", "no 'Analyzed at: `<branch> @ <sha>` (<date>)' line (§4.1, SHOULD)"))

        # P07 (L3) — provenance line, an IDD resolver convention (§4.1 MAY field)
        if PRODUCED_BY_RE.search(dr):
            findings.append(ok("P07", "'**Produced by:**' provenance line present (IDD convention, §4.1 MAY)"))
        else:
            findings.append(warn("P07", "no well-formed '- **Produced by:** model … · effort … · skill <name>@<version> · locally modified yes|unknown' line (IDD convention, §4.1 MAY)"))

    # P08 (L3) — verification line, an IDD resolver convention
    lines = VERIFICATION_LINE_RE.findall(body)
    shape = "'- **Verification:** tests … · recipe … · criteria … · review …'"
    if len(lines) > 1:
        findings.append(warn("P08", f"{shape} line appears {len(lines)} times — write it exactly once (IDD convention)"))
    elif VERIFICATION_RE.search(body):
        findings.append(ok("P08", "'**Verification:**' line present (IDD convention)"))
    elif lines:
        findings.append(warn("P08", f"malformed {shape} line — each part is a value or 'none' (IDD convention)"))
    else:
        findings.append(warn("P08", f"no {shape} line (IDD convention)"))

    return findings


# --- Git helpers (repo / --range modes) -----------------------------------------


def git(*args: str) -> str:
    proc = subprocess.run(["git", *args], capture_output=True, text=True)
    if proc.returncode != 0:
        print(f"✗ git {' '.join(args)}: {proc.stderr.strip()}", file=sys.stderr)
        sys.exit(2)
    return proc.stdout


def commit_subjects(rev_range: str) -> list[str]:
    out = git("log", "--no-merges", "--format=%s", rev_range)
    return [line for line in out.splitlines() if line.strip()]


# --- Stats (evidence report) -----------------------------------------------------

SUCCESS_OUTCOMES = {"success", "merged"}
SKIP_OUTCOMES = {"skipped", "already_resolved", "revert_opened", "break_glass_merged"}

# A collector that fetched a gh page hands it back under this private key, and
# collect_github_stats pops it before merging the metrics, so the look-back join
# reads the same page instead of fetching it a second time (#568). It never
# reaches the report.
PAGE_KEY = "_page"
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


def _gh_json(*args: str) -> object | None:
    out = _run_soft(["gh", *args])
    if out is None:
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return None


def normalize_since(since: str | None) -> str | None:
    """Pin a bare `YYYY-MM-DD` to midnight.

    Git's approxidate parser fills an unstated time of day from the *current*
    wall clock, so `--since 2026-08-15` means "2026-08-15 at whatever o'clock it
    is now" and the same command returns different windows through the day.
    Anything else (an explicit time, `6 months ago`, a ref-ish date) is passed
    through untouched — git owns that grammar.
    """
    if since is None:
        return None
    stripped = since.strip()
    return f"{stripped} 00:00:00" if BARE_DATE_RE.match(stripped) else since


def _since_epoch(since: str | None) -> tuple[int | None, str | None]:
    """Resolve a git approxidate to a Unix timestamp via `git rev-parse --since=`.

    Using git itself keeps the PR-side `mergedAt` filter and the git-side
    `--since` window on exactly one date grammar.

    Returns `(epoch, error)`. `error` is None when no window was asked for or
    the window resolved; otherwise it is the reason the window could not be
    applied. The two must stay distinguishable: a window that was requested and
    failed to resolve is not the same report as one that was never requested,
    and rendering them alike advises the reader to do what they just did.

    git's approxidate never rejects input — `--since=garbage-typo` silently
    resolves to *now*, which yields an empty window and a green report built
    from nothing. Anything landing within a couple of seconds of now, from a
    string that is not itself a now-token, is read as a parse failure.

    Residual, accepted: approxidate's spellings of *now* are open-ended, so
    `NOW_TOKENS` cannot be completed. `1 second ago` and `2 seconds ago` land
    inside the ±2s band without being listed there, and are therefore reported
    as unparseable. That is the safe direction of the error — the report
    degrades to lifetime and says so, rather than claiming a window it did not
    apply — and it is why this returns an error the caller renders instead of
    exiting non-zero. Do not try to enumerate more tokens; widening the list
    only moves the boundary, it does not remove it.
    """
    if not since:
        return None, None
    out = _run_soft(["git", "rev-parse", f"--since={since}"])
    m = re.search(r"--max-age=(\d+)", out) if out else None
    if not m:
        return None, "could not be resolved (not a git repository?)"
    epoch = int(m.group(1))
    now = int(datetime.now(timezone.utc).timestamp())
    if (
        since.strip().lower() not in NOW_TOKENS
        and abs(now - epoch) <= APPROXIDATE_NOW_TOLERANCE_SECONDS
    ):
        return None, "did not parse as a date"
    return epoch, None


class SinceWindow(NamedTuple):
    """One resolution of `--since`, shared by every section of the report.

    `stats` feeds `--since` to two independent consumers — the local git
    history and the PR-side B1 join. Resolving it separately in each let them
    disagree: git's approxidate accepts `garbage-typo` as *now* and zeroed the
    git section, while the join detected the same string as unparseable and
    printed "window not applied". One report, two answers.

    So the string is resolved exactly once, in `cmd_stats`, and this is what
    both consumers receive. `cutoff is None` means the window could not be
    applied *anywhere*: every section falls back to lifetime and the caller
    renders `error` once, at the top of the report.
    """

    since: str          # the normalized string, as it will be shown to the reader
    cutoff: int | None  # Unix timestamp, or None when the window did not resolve
    error: str | None   # why it did not resolve; None when `cutoff` is set


def resolve_since(raw: str | None) -> SinceWindow | None:
    """Normalize and resolve `--since` once. None means no window was asked for.

    A returned window with `cutoff is None` is a *requested* window that failed
    to resolve — deliberately distinct from this returning None, which means the
    reader never asked for one. Rendering the two alike would advise them to run
    with the flag they just ran with.
    """
    since = normalize_since(raw)
    if since is None:
        return None
    cutoff, error = _since_epoch(since)
    return SinceWindow(since, cutoff, error)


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


def _repo_name_from_remote() -> str | None:
    """Derive owner/repo from the git origin URL (works offline, no gh)."""
    url = _run_soft(["git", "config", "--get", "remote.origin.url"])
    if not url:
        return None
    url = url.strip().removesuffix(".git")
    # git@host:owner/repo  or  https://host/owner/repo  or  ssh://host/owner/repo
    m = re.search(r"[:/]([^/:]+/[^/:]+)$", url)
    return m.group(1) if m else None


def collect_project_info(root: Path, use_github: bool = True) -> dict:
    """Identify the project being analyzed: filesystem location and a name.

    Name preference: GitHub nameWithOwner (via gh, only when use_github) → origin
    remote owner/repo → the checkout's directory basename. Never fails — a name
    is always produced, and offline mode makes no network call.
    """
    name = None
    if use_github:
        gh = _gh_json("repo", "view", "--json", "nameWithOwner")
        if isinstance(gh, dict):
            name = gh.get("nameWithOwner") or None
    if not name:
        name = _repo_name_from_remote()
    if not name:
        name = root.name
    return {"name": name, "location": str(root)}


def detect_default_branch() -> str:
    out = _run_soft(["git", "rev-parse", "--abbrev-ref", "origin/HEAD"])
    if out and "/" in out.strip():
        return out.strip().split("/", 1)[1]
    for cand in ("main", "master"):
        if _run_soft(["git", "rev-parse", "--verify", "--quiet", cand]) is not None:
            return cand
    return "HEAD"


def collect_commit_stats(branch: str, since: str | None) -> dict | None:
    """Trace-completeness and Decision-Record coverage from local git history.

    The Decision-Record denominator is every **PR-derived** commit: one whose
    subject carries a `(#N)` reference *or* whose body opens with `Closes #N`.
    Keying it on `Closes #N` alone — as this did before #180 — silently drops
    the failures out of the sample: a squash landed under GitHub's default
    `squash_merge_commit_message=COMMIT_MESSAGES` carries a bullet list of
    commit subjects and no `Closes #N`, so exactly the commits that *lost* their
    Decision Record at the merge boundary left the denominator instead of
    counting as misses, and the ratio measured the survivors against themselves.

    This is a local proxy, not the verdict: a `(#N)` subject with no `Closes`
    body may be a direct-to-main commit rather than a defeated merge. The
    authoritative measurement is the per-PR join in `collect_dr_binding`.

    `--no-merges` is deliberate. `grammar_pct` and `trace_pct` are claims about
    *authored* commits; folding merge commits in would corrupt both.
    """
    cmd = ["git", "log", "--no-merges", "--format=%s%x1f%b%x1e", branch]
    if since:
        cmd.insert(2, f"--since={since}")
    out = _run_soft(cmd)
    if out is None:
        return None
    records = [r for r in out.split("\x1e") if r.strip()]
    total, grammar = len(records), 0
    subject_ref = closes_body = both = pr_derived = dr = 0
    for rec in records:
        subject, _, body = rec.partition("\x1f")
        subject = subject.strip()
        if COMMIT_RE.match(subject):
            grammar += 1
        has_subject_ref = bool(re.search(r"\(#\d+\)", subject))
        has_closes = bool(re.search(r"^Closes #\d+", body, re.MULTILINE))
        subject_ref += has_subject_ref
        closes_body += has_closes
        both += has_subject_ref and has_closes
        if has_subject_ref or has_closes:
            pr_derived += 1
            if DR_HEADING in body:
                dr += 1
    return {
        "branch": branch,
        "commits": total,
        "grammar_ok": grammar,
        "grammar_pct": _pct(grammar, total),
        "issue_linked": subject_ref,
        "trace_pct": _pct(subject_ref, total),
        "subject_ref_commits": subject_ref,
        "closes_body_commits": closes_body,
        "subject_and_closes_commits": both,
        "pr_derived_commits": pr_derived,
        "decision_records": dr,
        "dr_pct": _pct(dr, pr_derived),
    }


DEFAULT_HIGH_CEILING = 5  # default resolve.qa_max_cycles; high-class policy cap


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


# Practice-pack rule IDs, read from the packs beside this script's checkout.
PRACTICE_DIR = Path(__file__).resolve().parent.parent / "src" / "shared" / "references"
PRACTICE_RULE_RE = re.compile(r"^- \*\*([A-Z]+[0-9]+) [^*]+\.\*\*", re.MULTILINE)


def _rule_sort_key(rule: str) -> tuple:
    match = re.fullmatch(r"([A-Z]+)([0-9]+)", rule)
    return (match.group(1), int(match.group(2)), "") if match else (rule, -1, rule)


def practice_rule_ids() -> set[str] | None:
    """Every rule ID the practice packs define; None when no pack is readable."""
    ids: set[str] = set()
    found = False
    for pack in sorted(PRACTICE_DIR.glob("practice-*.md")):
        try:
            ids.update(PRACTICE_RULE_RE.findall(pack.read_text(encoding="utf-8")))
            found = True
        except (OSError, UnicodeDecodeError):
            continue
    return ids if found else None


def collect_rule_hits(rows: list[dict] | None, known: set[str] | None) -> dict | None:
    """Review rule IDs that produced findings, over rows that record `rules_hit`.

    A row without the field ran no recorded review and is left out of the
    denominator. `zero_hit` is None when no practice pack could be read, and
    `unknown` lists hit IDs no pack defines. A malformed value is skipped.
    """
    if not rows:
        return None
    reviewed = 0
    hits: dict[str, int] = {}
    for row in rows:
        rules = row.get("rules_hit")
        if not isinstance(rules, list):
            continue
        reviewed += 1
        for rule in {r for r in rules if isinstance(r, str) and r}:
            hits[rule] = hits.get(rule, 0) + 1
    return {
        "reviewed": reviewed,
        "hits": {rule: hits[rule] for rule in sorted(hits, key=_rule_sort_key)},
        "zero_hit": None if known is None else sorted(known - set(hits), key=_rule_sort_key),
        "unknown": [] if known is None else sorted(set(hits) - known, key=_rule_sort_key),
    }


def classify_merge_commits(oids: list[str | None]) -> list[str]:
    """Classify all landing commits with one soft `git log --stdin` probe.

    `--ignore-missing` preserves the old per-PR behavior: an oid absent from a
    shallow clone is omitted while resolvable siblings are still classified.
    NUL framing keeps multiline commit messages from becoming record boundaries.
    """
    wanted = list(dict.fromkeys(oid for oid in oids if oid))
    if not wanted:
        return ["no_sha" for _ in oids]
    output = _run_soft(
        [
            "git",
            "log",
            "--no-walk=unsorted",
            "--ignore-missing",
            "-z",
            "--format=%H%x00%B",
            "--stdin",
        ],
        "\n".join(wanted) + "\n",
    )
    by_oid: dict[str, str] = {}
    if output is not None:
        fields = output.split("\0")
        if fields and fields[-1] == "":
            fields.pop()
        if len(fields) % 2 == 0:
            for oid, body in zip(fields[0::2], fields[1::2]):
                by_oid[oid] = "landed" if DR_HEADING in body else "lost"
    return [
        "no_sha" if not oid else by_oid.get(oid.lower(), "not_in_clone")
        for oid in oids
    ]


def classify_merge_commit(oid: str | None) -> str:
    """Classify one commit, preserving support for refs and abbreviated oids."""
    if not oid:
        return "no_sha"
    body = _run_soft(["git", "log", "-1", "--format=%B", oid])
    if body is None:
        return "not_in_clone"
    return "landed" if DR_HEADING in body else "lost"


def collect_dr_binding(merged: list, limit: int, window: SinceWindow | None) -> dict:
    """Join each merged PR to its own landing commit to measure SPEC §4.3 B1.

    The local git-side ratio can only guess which commits came from a PR. This
    joins the two sides directly — PR body → `mergeCommit.oid` → commit message
    — so `dr_lost` is a count of Decision Records demonstrably dropped at the
    merge boundary rather than an inference from message shape.

    Lifetime numbers are informational by design: this repo's B1 binding was
    only repaired on 2026-08-15 and
    `docs/decisions/no-backfill-merged-decision-records.md` accepts the
    historical gap. A `--since` window is what makes a loss actionable.

    `window` arrives already resolved (see `SinceWindow`). Re-resolving it here
    is what let this section and the git-history section disagree about the same
    string, so this must never call `_since_epoch` itself.
    """
    with_dr = [p for p in merged if DR_HEADING in ((p or {}).get("body") or "")]
    counts = {"no_sha": 0, "not_in_clone": 0, "landed": 0, "lost": 0}
    merge_oids = []
    for pr in with_dr:
        mc = pr.get("mergeCommit")
        merge_oids.append(mc.get("oid") if isinstance(mc, dict) else None)
    verdict_by_pr: dict = {}
    for pr, verdict in zip(with_dr, classify_merge_commits(merge_oids)):
        counts[verdict] += 1
        # Keyed on the PR number, not `id(pr)`: identity is only stable while
        # this exact list of dicts is alive, and a future refactor that copies
        # or re-parses a PR would silently miss every lookup.
        verdict_by_pr[pr["number"]] = verdict

    resolved = counts["landed"] + counts["lost"]
    binding = {
        "prs_with_dr": len(with_dr),
        "merge_commit_resolved": resolved,
        "unresolved_no_sha": counts["no_sha"],
        "unresolved_not_in_clone": counts["not_in_clone"],
        "dr_landed": counts["landed"],
        "dr_lost": counts["lost"],
        "landed_pct": _pct(counts["landed"], resolved),
        # `gh pr list --limit N` returns the newest N. A client-side window over
        # a capped page under-reports without saying so, so say so.
        "truncated": len(merged) == limit,
        "window": None,
        # Present on every binding, exactly like `window` above. Absent-on-
        # success made the two siblings behave differently: `b["window"]` is
        # always safe to subscript while `b["window_error"]` raised KeyError on
        # the common path, so consumers had to know which one they were holding.
        "window_error": None,
        "adr": ADR_NO_BACKFILL,
    }

    if window:
        # `gh pr list` has no merged-date flag, so the window is applied here.
        if window.cutoff is None:
            # Say so in the document, not only on the terminal: the caller most
            # likely to be misled is a JSON consumer gating on `dr_lost > 0`,
            # and an absent window is indistinguishable from a clean one.
            binding["window_error"] = {"since": window.since, "reason": window.error}
        else:
            in_window = [
                p for p in with_dr
                if (_merged_at_epoch(p.get("mergedAt")) or -1) >= window.cutoff
            ]
            # Same buckets and the same key names as the lifetime numbers above,
            # so the denominator is `landed + lost` on both sides. Counting the
            # unresolved PRs as misses would render `✗ 0%` from unknown data —
            # in a shallow clone every oid is `not_in_clone`.
            w = {v: [p for p in in_window if verdict_by_pr[p["number"]] == v] for v in counts}
            binding["window"] = {
                "since": window.since,
                "prs_with_dr": len(in_window),
                "merge_commit_resolved": len(w["landed"]) + len(w["lost"]),
                "unresolved_no_sha": len(w["no_sha"]),
                "unresolved_not_in_clone": len(w["not_in_clone"]),
                "dr_landed": len(w["landed"]),
                "dr_lost": len(w["lost"]),
            }
    return binding


def collect_issue_normalization_stats(limit: int) -> dict | None:
    """Collect open-issue normalization metrics, or None when gh is unavailable."""
    open_issues = _gh_json(
        "issue", "list", "--state", "open", "--limit", str(limit),
        "--json", "number,body",
    )
    if open_issues is None:
        return None
    normalized = sum(
        1 for issue in open_issues if MARKER_RE.search(issue.get("body") or "")
    )
    return {
        "open_issues": len(open_issues),
        "open_normalized": normalized,
        "open_normalized_pct": _pct(normalized, len(open_issues)),
    }


def collect_merged_pr_stats(
    limit: int, window: SinceWindow | None = None
) -> dict | None:
    """Collect merged-PR linkage and durable Decision-Record binding metrics.

    The raw page rides along under `PAGE_KEY` for the look-back join (#568).
    """
    # One page, three metrics: `truncated` below is only meaningful because
    # merged_prs, merged_with_dr and dr_binding all read the same fetch.
    merged = _gh_json(
        "pr", "list", "--state", "merged", "--limit", str(limit),
        "--json", "number,body,mergedAt,mergeCommit",
    )
    if merged is None:
        return None
    closes = sum(
        1
        for pr in merged
        if re.search(r"^Closes #\d+", pr.get("body") or "", re.MULTILINE)
    )
    with_dr = sum(1 for pr in merged if DR_HEADING in (pr.get("body") or ""))
    return {
        PAGE_KEY: merged,
        "merged_prs": len(merged),
        "merged_with_closes": closes,
        "merged_closes_pct": _pct(closes, len(merged)),
        "merged_with_dr": with_dr,
        "merged_dr_pct": _pct(with_dr, len(merged)),
        "dr_binding": collect_dr_binding(merged, limit, window),
    }


def collect_run_tier_stats(limit: int, run_rows: list[dict] | None) -> dict | None:
    """Join resolver outcomes to normalized and unnormalized issue bodies.

    The page it fetches is returned under `PAGE_KEY`, even when no tier forms,
    because the look-back join (#568) reads the same issues; that is why the
    page carries state, dates, labels and titles the tiers do not need.
    """
    if not run_rows:
        return None
    issues = sorted(
        {row["issue"] for row in run_rows if isinstance(row.get("issue"), int)}
    )
    if not issues:
        return None
    all_issues = _gh_json(
        "issue", "list", "--state", "all",
        "--limit", str(max(limit, MIN_ISSUE_FETCH_LIMIT)),
        "--json", ISSUE_PAGE_FIELDS,
    )
    if all_issues is None:
        return None

    marker_by_issue = {
        issue["number"]: bool(MARKER_RE.search(issue.get("body") or ""))
        for issue in all_issues
    }
    rows = [
        row for row in run_rows
        if row.get("outcome") not in SKIP_OUTCOMES
    ]

    tiers: dict[str, dict] = {}
    for name, wanted in (("normalized", True), ("unnormalized", False)):
        selected = [
            row for row in rows
            if marker_by_issue.get(row.get("issue")) is wanted
        ]
        if not selected:
            continue
        qa_cycles = [
            row["qa_cycles"]
            for row in selected
            if isinstance(row.get("qa_cycles"), int)
        ]
        succeeded = sum(
            1 for row in selected if row.get("outcome") in SUCCESS_OUTCOMES
        )
        tiers[name] = {
            "runs": len(selected),
            "success_pct": _pct(succeeded, len(selected)),
            "median_qa": _median(qa_cycles),
        }
    if not tiers:
        return {PAGE_KEY: all_issues}

    result: dict = {PAGE_KEY: all_issues, "tiers": tiers}
    normalized = tiers.get("normalized")
    unnormalized = tiers.get("unnormalized")
    if (
        normalized
        and unnormalized
        and normalized["median_qa"] is not None
        and unnormalized["median_qa"] is not None
    ):
        result["qa_cycles_saved"] = (
            unnormalized["median_qa"] - normalized["median_qa"]
        )
    return result


def collect_github_stats(
    limit: int,
    run_rows_path: Path,
    window: SinceWindow | None = None,
    *,
    run_rows: list[dict] | None = None,
    pages: dict | None = None,
) -> dict | None:
    """Orchestrate the three independent gh-backed stats collectors.

    runs.jsonl is parsed exactly once per call (F-PERF-007): load_run_rows runs
    here and the rows feed every downstream consumer. A caller that already
    parsed the log passes `run_rows` to share its read instead of re-parsing.

    A caller that passes a `pages` dict gets the raw merged-PR and issue pages
    back in it (`prs`, `issues`; None when not fetched), so the look-back join
    reuses them and the report makes no extra gh call (#568).
    """
    if run_rows is None:
        run_rows = load_run_rows(run_rows_path)
    result = collect_issue_normalization_stats(limit)
    if result is None:
        return None  # gh missing, unauthenticated, or offline — skip the section
    prs_page = issues_page = None
    merged = collect_merged_pr_stats(limit, window)
    if merged is not None:
        prs_page = merged.pop(PAGE_KEY, None)
        result.update(merged)
    tiers = collect_run_tier_stats(limit, run_rows)
    if tiers is not None:
        issues_page = tiers.pop(PAGE_KEY, None)
        result.update(tiers)
    if pages is not None:
        pages.update(prs=prs_page, issues=issues_page)
    return result


# --- Look back after merge (VW19, #568) -------------------------------------------

# `git revert` writes this footer; a squash body may carry it on any line.
REVERT_FOOTER_RE = re.compile(r"^This reverts commit ([0-9a-fA-F]{40})\b", re.MULTILINE)
# GitHub's Revert button names the reverted PR directly.
REVERT_PR_RE = re.compile(r"^Reverts [\w.-]+/[\w.-]+#(\d+)\s*$", re.MULTILINE)
# Only the LAST `(#N)` closing the subject is the PR: `feat: x (#567) (#598)`
# carries the issue first and the PR last.
SUBJECT_PR_RE = re.compile(r"\(#(\d+)\)\s*$")
RELEASE_TAG_RE = re.compile(r"^v?(\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?)$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
PLANNED_FOLLOWUP_LABEL = "auto-pilot-followup"
UNRELEASED = "unreleased"
HISTORY_FIELDS = 4  # sha, committer time, tag decorations, raw message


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


# Report layout (DESIGN.md: symbols carry meaning without color; dim = secondary;
# bounded width). Ratio rows share one rail: verdict symbol, label, 10-cell meter,
# right-aligned percentage, counts, dim spec citation.

_LABEL_W = 28
_METER_W = 10

_ANSI = {"bold": "1", "dim": "2", "red": "31", "green": "32", "yellow": "33", "cyan": "36"}
_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR") and os.environ.get("TERM") != "dumb"


def _c(text: str, *styles: str) -> str:
    if not _COLOR or not styles:
        return text
    codes = ";".join(_ANSI[s] for s in styles)
    return f"\x1b[{codes}m{text}\x1b[0m"


def _verdict(pct: int) -> tuple[str, str]:
    if pct >= PASS_PERCENT_THRESHOLD:
        return "✓", "green"
    if pct >= WARN_PERCENT_THRESHOLD:
        return "⚠", "yellow"
    return "✗", "red"


def _meter(pct: int) -> str:
    filled = min(_METER_W, round(pct / 100 * _METER_W))
    return "█" * filled + "░" * (_METER_W - filled)


def _ratio_row(label: str, n: int, d: int, cite: str = "") -> str:
    """`  ✓ label……………………  ██████████  100%    1/1   §4` — pad before coloring."""
    pct = _pct(n, d)
    counts = f"{n}/{d}" if d else "—"
    tail = f"  {_c(cite, 'dim')}" if cite else ""
    if pct is None:
        return (f"    {_c('○', 'dim')} {label:<{_LABEL_W}}"
                f" {_c('░' * _METER_W, 'dim')}     {_c('—', 'dim')}  {counts:>7}{tail}")
    sym, tone = _verdict(pct)
    return (f"    {_c(sym, tone)} {label:<{_LABEL_W}}"
            f" {_c(_meter(pct), tone)}  {_c(f'{pct:>3}%', tone, 'bold')}  {counts:>7}{tail}")


def _info_row(label: str, value: str) -> str:
    return f"      {label:<{_LABEL_W}} {value}"


def _section(title: str, context: str = "") -> str:
    head = f"  {_c(title, 'bold')}"
    return f"{head} {_c('— ' + context, 'dim')}" if context else head


def _render_dr_binding(b: dict | None) -> list[str]:
    """The §4.3 B1 headline: did each merged PR's Decision Record reach git?

    A *lifetime* shortfall renders `○` informational, never `⚠`. This repo's
    binding was defeated by a repo setting until 2026-08-15 and
    `docs/decisions/no-backfill-merged-decision-records.md` accepts that history
    as final; a permanent warning over a decided-and-closed gap is noise that
    trains readers to ignore the row. Only an explicit `--since` window — where
    a loss means the binding is being defeated *now* — escalates to `⚠`.
    """
    if not b:
        return []
    lines: list[str] = []
    resolved, landed, lost = b["merge_commit_resolved"], b["dr_landed"], b["dr_lost"]
    win = b.get("window")

    if win:
        # Denominator is `landed + lost`, exactly as the lifetime row computes
        # it. `prs_with_dr` would fold the unresolved PRs in as misses and paint
        # a red `✗ 0%` directly above the caveat line saying they are excluded.
        # At a zero denominator `_ratio_row` falls to its `○ … —` branch, which
        # is the intended reading: unknown, not a miss.
        lines.append(_ratio_row("DR landed in git (window)", win["dr_landed"],
                                win["merge_commit_resolved"], "§4.3"))
        lines.append(_c(f"      window — merged since {win['since']}", "dim"))
        if win["dr_lost"]:
            n = win["dr_lost"]
            lines.append(
                f"    {_c('⚠', 'yellow')} {n} merged PR{'s' if n != 1 else ''} "
                f"in this window lost the Decision Record at merge"
            )
            lines.append(_c("      binding B1 is being defeated (§4.3)", "yellow"))
    else:
        counts = f"{landed}/{resolved}" if resolved else "—"
        lines.append(
            f"    {_c('○', 'dim')} {'DR landed in git (lifetime)':<{_LABEL_W}}"
            f" {_c('░' * _METER_W, 'dim')}     {_c('—', 'dim')}  {counts:>7}  {_c('§4.3', 'dim')}"
        )
        lines.append(_c("      lifetime shortfall is a recorded decision, not a regression", "dim"))
        # The ADR path gets its own line: it is a URL-shaped token, and the
        # joined form exceeded this report's bounded-width rail.
        lines.append(_c(f"      {b['adr']}", "dim"))
        if b.get("window_error"):
            # A window was asked for and could not be applied. Saying nothing
            # here would print the "run with --since" hint below, advising the
            # reader to do the thing they just did. The ⚠ itself belongs at the
            # top of the report, not here: the failure degrades *every* section
            # to lifetime, so pinning it to this one row would read as a B1
            # problem rather than an unusable argument.
            lines.append(_c("      window not applied — see the note at the top", "dim"))
        else:
            lines.append(_c("      run with --since to judge the binding as it stands today", "dim"))

    if lost and not win:
        lines.append(_c(f"      {lost} of {b['prs_with_dr']} PRs with a Decision Record lost it at merge", "dim"))
    # Read the caveat from whichever population the row above counted, or the
    # printed numbers describe a different set of PRs than the ratio does.
    src = win or b
    unresolved = src["unresolved_no_sha"] + src["unresolved_not_in_clone"]
    if unresolved:
        lines.append(_c(
            f"      {unresolved} unresolved ({src['unresolved_no_sha']} no merge sha, "
            f"{src['unresolved_not_in_clone']} not in this clone)", "dim"))
        lines.append(_c("      excluded from the ratio, not counted as misses", "dim"))
    if b["truncated"]:
        # No symbol: in this report ⚠ is a verdict glyph carrying a tone, and
        # this is a scope caveat on a continuation line, not a verdict.
        lines.append(_c("      PR page hit --limit — older merges are not in this sample", "dim"))
    return lines


def _render_stats_header(project: dict | None) -> list[str]:
    lines = [
        f"◆ idd-lint stats {_c('— evidence report · IDD Spec v' + SPEC_VERSION, 'dim')}"
    ]
    if project:
        lines.append(f"  {_c('project', 'bold')}  {project['name']}")
        lines.append(_c(f"  location {project['location']}", "dim"))
    lines.extend((_c("┄" * 59, "dim"), ""))
    return lines


def _render_window_warning(window: SinceWindow | None) -> list[str]:
    if not window or window.cutoff is not None:
        return []
    # Top of the report, once, before any number it invalidates. A window that
    # did not resolve is not applied to *any* section, so a reader knows every
    # ratio below is lifetime, including the git-history section.
    return [
        f"  {_c('⚠', 'yellow')} --since {window.since!r} {window.error}",
        _c("    window not applied — every section below is lifetime", "dim"),
        "",
    ]


def _render_git_history_stats(commit_s: dict | None) -> list[str]:
    if commit_s is None:
        return [_c("  ○ git history — skipped: not a git repository", "dim")]
    count = commit_s["commits"]
    lines = [
        _section(
            "Git history",
            f"{commit_s['branch']} · {count} non-merge commit{'s' if count != 1 else ''}",
        ),
        _ratio_row("conventional grammar", commit_s["grammar_ok"], count, "§3.2"),
        _ratio_row("trace completeness", commit_s["issue_linked"], count, "§5.1"),
    ]
    if commit_s["pr_derived_commits"]:
        lines.extend((
            _ratio_row(
                "DR coverage (local proxy)",
                commit_s["decision_records"],
                commit_s["pr_derived_commits"],
                "§4",
            ),
            _c(
                "      proxy — subject (#N) or `Closes #N` body; the GitHub join is authoritative",
                "dim",
            ),
        ))
    else:
        lines.append(_c(
            "      DR coverage (local proxy) — no PR-derived commits on this branch (§4)",
            "dim",
        ))
    return lines


def _render_run_log_stats(run_s: dict | None) -> list[str]:
    if run_s is None:
        return [_c(
            "  ○ run log — skipped: .idd/runs.jsonl not found or empty", "dim"
        )]
    lines = [
        _section(
            "Run log",
            f".idd/runs.jsonl · {run_s['runs']} run{'s' if run_s['runs'] != 1 else ''}",
        ),
        _info_row(
            "outcomes", " · ".join(f"{key} {value}" for key, value in run_s["outcomes"].items())
        ),
    ]
    if run_s["attempted"]:
        lines.append(_ratio_row("success rate", run_s["succeeded"], run_s["attempted"]))
    if run_s["median_qa_cycles"] is not None:
        lines.append(_info_row("median QA cycles", f"{run_s['median_qa_cycles']:g}"))
    breaches = run_s.get("unexplained_ceiling_breaches") or 0
    if breaches:
        issues = run_s.get("ceiling_breach_issues") or []
        issue_bit = f" (#{', #'.join(str(number) for number in issues)})" if issues else ""
        lines.append(
            f"  {_c('✗', 'red')} unexplained QA ceiling breaches  {breaches}{issue_bit}"
        )
    if run_s["median_duration_s"] is not None:
        lines.append(_info_row("median duration", f"{round(run_s['median_duration_s'])}s"))
    slowest = run_s.get("slowest_phase")
    if slowest:
        phase = run_s["phases"][slowest]
        runs = phase["runs"]
        lines.append(_info_row(
            "slowest phase",
            f"{slowest} (median {round(phase['median_s'])}s"
            f" · {runs} run{'s' if runs != 1 else ''})",
        ))
    if run_s["by_complexity"]:
        parts = [
            f"{level} {values['runs']}"
            + (
                f" (median QA {values['median_qa']:g})"
                if values["median_qa"] is not None
                else ""
            )
            for level, values in run_s["by_complexity"].items()
        ]
        lines.append(_info_row("complexity mix", " · ".join(parts)))
    for skill, cost in (run_s.get("by_skill") or {}).items():
        samples, runs = cost["token_samples"], cost["runs"]
        median = cost["median_tokens"]
        value = f"median {round(median):,}" if median is not None else "no data"
        lines.append(_info_row(
            f"tokens {skill}",
            f"{value} ({samples} of {runs} run{'s' if runs != 1 else ''} reported)",
        ))
    return lines


def _render_rule_hits(rh: dict | None) -> list[str]:
    if rh is None:
        return []
    if not rh["reviewed"]:
        return [_c("  ○ rule hits — skipped: no run-log row records rules_hit", "dim")]
    n = rh["reviewed"]
    lines = [_section("Rule hits", f"{n} reviewed run{'s' if n != 1 else ''}")]
    hits = " · ".join(f"{rule} {count}" for rule, count in rh["hits"].items())
    lines.append(_info_row("hits", hits or "none"))
    if rh["zero_hit"] is None:
        lines.append(_c("      zero hits — skipped: no practice pack found", "dim"))
    else:
        lines.append(_info_row("zero hits", " · ".join(rh["zero_hit"]) or "none"))
    if rh["unknown"]:
        lines.append(_info_row("outside packs", " · ".join(rh["unknown"])))
    return lines


def _render_github_stats(gh_s: dict | None, skipped: str | None) -> list[str]:
    if gh_s is None:
        return [_c(
            f"  ○ GitHub — skipped: {skipped or 'gh unavailable'} (local metrics unaffected)",
            "dim",
        )]
    lines = [
        _section("GitHub", "via gh"),
        _ratio_row(
            "open issues normalized", gh_s["open_normalized"], gh_s["open_issues"], "§1.1"
        ),
    ]
    if "merged_prs" in gh_s:
        lines.extend((
            _ratio_row(
                "merged PRs · Closes #N",
                gh_s["merged_with_closes"],
                gh_s["merged_prs"],
                "§5.1",
            ),
            _ratio_row(
                "merged PRs · Decision Record",
                gh_s["merged_with_dr"],
                gh_s["merged_prs"],
                "§4.1",
            ),
        ))
    lines.extend(_render_dr_binding(gh_s.get("dr_binding")))
    tiers = gh_s.get("tiers")
    if tiers:
        lines.extend(("", _section(
            "Issue quality → outcome", "runs joined with issue bodies"
        )))
        for name, tier in tiers.items():
            qa = (
                f" · median QA {tier['median_qa']:g}"
                if tier["median_qa"] is not None
                else ""
            )
            lines.append(_info_row(
                name, f"n={tier['runs']} · success {tier['success_pct']}%{qa}"
            ))
        saved = gh_s.get("qa_cycles_saved")
        if saved is not None and saved > 0:
            cycles = f"{saved:g} fewer QA cycle{'s' if saved != 1 else ''}"
            lines.append(
                f"    ⚡ normalized issues resolve in {_c(cycles, 'bold')} (median)"
            )
    return lines


def _render_lookback_stats(lb: dict | None, gh_skipped: str | None = None) -> list[str]:
    """`Look back after merge`: totals, then one row per release (#568).

    Counts, not ratio rows: a high rate here is bad, and the ratio rail's
    green-at-high verdicts would invert the reading.
    """
    if lb is None:
        return []
    total = lb["total"]
    n = total["merged_runs"]
    prs = lb["prs"]

    def count(name: str) -> str:
        value = total[name]
        if value is None:
            return _c("— needs GitHub", "dim")
        listed = prs.get(name) or []
        tail = f" (#{', #'.join(map(str, listed))})" if listed else ""
        return f"{value} of {n}{tail}"

    lines = ["", _section(
        "Look back after merge",
        f"{n} merged run{'s' if n != 1 else ''} · reverts, reopened issues, follow-up bugs",
    )]
    lines.append(_info_row("reverted", count("reverted")))
    lines.append(_info_row("reopened", count("reopened")))
    lines.append(_info_row("followed up by a bug", count("followed_up")))
    if total["flagged"] is None:
        lines.append(_info_row("flagged", _c("— needs GitHub", "dim")))
    else:
        pct = total["flagged_pct"]
        lines.append(_info_row(
            "flagged", f"{total['flagged']} of {n}" + (f" ({pct}%)" if pct is not None else "")
        ))
    if total["planned_followups"]:
        lines.append(_info_row("planned follow-ups", f"{total['planned_followups']} (not counted)"))
    lines.append(_info_row(
        "discovered issues",
        _c("— needs GitHub", "dim") if total["discovered"] is None else discovered_text(total["discovered"]),
    ))
    if total["unconfirmed"]:
        lines.append(_info_row(
            "merge not confirmed",
            f"{total['unconfirmed']} (#{', #'.join(map(str, prs['unconfirmed']))})",
        ))
    for release, bucket in lb["by_release"].items():
        merged = bucket["merged_runs"]
        flagged = bucket["flagged"]
        flag_bit = (
            f"{flagged} flagged ({bucket['flagged_pct']}%)"
            if flagged is not None and bucket["flagged_pct"] is not None
            else f"{bucket['reverted']} reverted"
        )
        lines.append(_info_row(f"release {release}", f"{merged} merged · {flag_bit}"))
    if not lb["github"]:
        # Only tell the reader to drop --no-github when they passed it; a failed
        # gh call would otherwise send them to re-run what they just ran.
        why = (
            "run without --no-github" if gh_skipped == "--no-github"
            else gh_skipped or "gh unavailable, unauthenticated, or offline"
        )
        lines.append(_c(f"      reopened and follow-up bugs need GitHub — {why}", "dim"))
    if lb["window"]:
        lines.append(_c(f"      window — runs logged since {lb['window']}", "dim"))
    if lb["truncated"]:
        lines.append(_c("      PR or issue page hit --limit — older items are not in this sample", "dim"))
    return lines


def _na(reason: str) -> str:
    return _c(f"n/a — {reason}", "dim")


def _scorecard_cells(sc: dict) -> tuple[str, str]:
    """(review/fix rounds, tokens per issue) as text; `n/a — reason` when unmeasured."""
    rounds, tokens = sc["review_rounds"], sc["tokens_per_issue"]
    round_text = _na(rounds["reason"]) if rounds["median"] is None else (
        f"median {rounds['median']:g} · max {rounds['max']}"
        f" · {len(rounds['by_pr'])} PR{'s' if len(rounds['by_pr']) != 1 else ''}"
    )
    token_text = _na(tokens["reason"]) if tokens["median"] is None else (
        f"median {round(tokens['median']):,} · {len(tokens['by_issue'])}"
        f" issue{'s' if len(tokens['by_issue']) != 1 else ''}"
        + (f" · {len(tokens['incomplete'])} incomplete" if tokens["incomplete"] else "")
    )
    return round_text, token_text


def _render_scorecard(sc: dict | None, by_label: dict | None, gh_skipped: str | None) -> list[str]:
    """`Scorecard` and `Per label` (#724): the review loop and cost, then each label."""
    if sc is None:
        return []
    round_text, token_text = _scorecard_cells(sc)
    lines = ["", _section("Scorecard", "first-pass PASS, review/fix rounds, tokens per issue")]
    first = sc["first_pass"]
    lines.append(_info_row("first-pass PASS rate", _na(first["reason"]) if first["pct"] is None else (
        f"{first['pct']}% · {first['passed']} of {first['reviewed']}"
        f" PR{'s' if first['reviewed'] != 1 else ''}"
    )))
    lines.append(_info_row("review/fix rounds per PR", round_text))
    lines.append(_info_row("tokens per issue", token_text))
    if by_label is None:
        why = gh_skipped or "gh unavailable, unauthenticated, or offline"
        lines.append(_c(f"      per label needs the issue page from GitHub — {why}", "dim"))
        return lines
    lines.extend(("", _section("Per label", "every metric per label is in --json")))
    for name, entry in by_label.items():
        runs, lookback = entry["runs"], entry["lookback"]
        success = runs["success_pct"]
        total = lookback["total"] if lookback else None
        flagged = "n/a" if not total or total["flagged"] is None or not total["merged_runs"] else (
            f"{total['flagged']} of {total['merged_runs']}"
        )
        first_pct = entry["scorecard"]["first_pass"]["pct"]
        rounds = entry["scorecard"]["review_rounds"]["median"]
        tokens = entry["scorecard"]["tokens_per_issue"]["median"]
        lines.append(_info_row(name, " · ".join((
            f"{runs['runs']} run{'s' if runs['runs'] != 1 else ''}",
            f"success {'n/a' if success is None else f'{success}%'}",
            f"flagged {flagged}",
            f"first-pass {'n/a' if first_pct is None else f'{first_pct}%'}",
            f"rounds {'n/a' if rounds is None else f'{rounds:g}'}",
            f"tokens {'n/a' if tokens is None else f'{round(tokens):,}'}",
        ))))
    return lines


def render_stats(
    commit_s: dict | None,
    run_s: dict | None,
    gh_s: dict | None,
    gh_skipped: str | None,
    project: dict | None = None,
    window: SinceWindow | None = None,
    lookback: dict | None = None,
    rule_hits: dict | None = None,
    scorecard: dict | None = None,
    by_label: dict | None = None,
) -> None:
    out = _render_stats_header(project)
    out.extend(_render_window_warning(window))
    out.extend(_render_git_history_stats(commit_s))
    out.append("")
    out.extend(_render_run_log_stats(run_s))
    if rule_hits is not None:
        out.extend(("", *_render_rule_hits(rule_hits)))
    out.append("")
    out.extend(_render_github_stats(gh_s, gh_skipped))
    out.extend(_render_lookback_stats(lookback, gh_skipped))
    out.extend(_render_scorecard(scorecard, by_label, gh_skipped))
    out.extend(("", _c("┄" * 59, "dim")))
    print("\n".join(out))


def cmd_stats(args: argparse.Namespace) -> int:
    root_out = _run_soft(["git", "rev-parse", "--show-toplevel"])
    root = Path(root_out.strip()) if root_out else Path.cwd()
    runs_path = root / ".idd" / "runs.jsonl"

    project = collect_project_info(root, use_github=not args.no_github)

    branch = args.branch or detect_default_branch()
    # Resolve `--since` once, here, and hand the same verdict to both consumers.
    # Passing the raw string to `git log --since` while the PR join re-resolved
    # it independently is what produced a zeroed git section underneath a
    # warning saying the window had not been applied: git's approxidate reads an
    # unparseable string as *now*, so the "window" it applied was empty.
    window = resolve_since(args.since)
    # An unresolved window degrades to lifetime everywhere rather than refusing
    # to run: `--since '1 second ago'` is a legitimate approxidate this cannot
    # distinguish from a typo, and a false positive must not cost the report.
    git_since = window.since if window and window.cutoff is not None else None
    commit_s = collect_commit_stats(branch, git_since)
    # One parse per command (F-PERF-007): the same rows feed the run-log
    # section and, via collect_github_stats, the normalization-tier join.
    run_rows = load_run_rows(runs_path)
    run_s = collect_run_stats(run_rows)
    rule_hits = collect_rule_hits(run_rows, practice_rule_ids())
    gh_s, gh_skipped = None, None
    pages: dict = {}
    if args.no_github:
        gh_skipped = "--no-github"
    else:
        gh_s = collect_github_stats(
            args.limit, runs_path, window, run_rows=run_rows, pages=pages
        )
        if gh_s is None:
            gh_skipped = "gh unavailable, unauthenticated, or offline"
    # Informational: the look-back section never changes the exit code.
    lookback = None
    history = collect_merge_history(branch) if run_rows else None
    if run_rows:
        lookback = collect_lookback_stats(
            run_rows, pages.get("prs"), pages.get("issues"),
            history, window, limit=args.limit,
        )
    scorecard = collect_scorecard(run_rows)
    by_label = collect_label_breakdown(
        run_rows, pages.get("prs"), pages.get("issues"), history, window, limit=args.limit,
    )

    unexplained = 0
    if run_s:
        unexplained = int(run_s.get("unexplained_ceiling_breaches") or 0)

    if args.json:
        print(json.dumps(
            {
                "spec_version": SPEC_VERSION, "project": project, "git": commit_s,
                "runs": run_s, "github": gh_s, "lookback": lookback,
                "rule_hits": rule_hits, "scorecard": scorecard, "by_label": by_label,
            },
            indent=2, sort_keys=True,
        ))
        return 1 if unexplained else 0

    render_stats(
        commit_s, run_s, gh_s, gh_skipped, project, window, lookback, rule_hits,
        scorecard, by_label,
    )
    return 1 if unexplained else 0


# --- Corrections (recurring correction → enforcement proposal, #524) ------------

# Signal A: the fixer's conventional commit subject (references/steps/
# step-4-qa.md, review-loop-mechanics.md) makes every review-driven fix cycle
# greppable in git history. A scope whose fix cycle repeats is a correction
# the review loop keeps re-teaching — a guard candidate.
REVIEW_FIX_RE = re.compile(r"^fix\(([^)]+)\):\s*address review feedback\b", re.IGNORECASE)

PROPOSAL_EVENTS = ("proposed", "approved", "rejected", "landed")
# A key whose latest ledger event is one of these already has an open or
# settled proposal, so detection never re-proposes it (the dedup rule).
SUPPRESSING_EVENTS = ("proposed", "approved", "landed")


def _correction_key(raw: str) -> str:
    return re.sub(r"[^a-z0-9._-]+", "-", raw.strip().lower()).strip("-")[:CORRECTION_KEY_MAX_LENGTH]


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def collect_review_fix_signals(branch: str | None, limit: int) -> dict[str, list[str]]:
    """Group `fix(<scope>): address review feedback` subjects by normalized scope.

    Default ref is --all, not HEAD: squash-merged repos keep a PR's fix-cycle
    commits on the PR branch only, so first-parent main never names them.
    """
    refs = [branch] if branch else ["--all"]
    out = _run_soft(["git", "log", "--no-merges", "--format=%s", f"-{limit}", *refs])
    signals: dict[str, list[str]] = {}
    for subject in (out or "").splitlines():
        match = REVIEW_FIX_RE.match(subject.strip())
        if match:
            scope = _correction_key(match.group(1)) or "unknown"
            signals.setdefault(scope, []).append(subject.strip())
    return signals


def collect_skip_signals(rows: list[dict] | None) -> dict[str, list[str]]:
    """Group run-log `skipped_reason` values; one skip of a kind is noise."""
    signals: dict[str, list[str]] = {}
    for row in rows or []:
        reason = row.get("skipped_reason")
        if not isinstance(reason, str) or not reason.strip():
            continue
        issue = row.get("issue")
        evidence = f"issue #{issue}" if isinstance(issue, int) else str(row.get("ts", "?"))
        signals.setdefault(_correction_key(reason) or "unknown", []).append(evidence)
    return signals


def load_proposals(path: Path) -> tuple[dict[str, dict], int]:
    """Latest event per proposal key from the append-only ledger.

    Tolerates malformed lines exactly like every runs.jsonl reader: skip and
    count them, never raise. An unreadable ledger reports one malformed line
    and an empty ledger rather than failing the report.
    """
    latest: dict[str, dict] = {}
    malformed = 0
    if path.is_file():
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return {}, 1
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                malformed += 1
                continue
            if (
                not isinstance(record, dict)
                or not isinstance(record.get("key"), str)
                or record.get("event") not in PROPOSAL_EVENTS
            ):
                malformed += 1
                continue
            latest[record["key"]] = record
    return latest, malformed


def append_proposal(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")


def find_recurring_corrections(
    branch: str | None, limit: int, threshold: int, rows: list[dict] | None
) -> list[dict]:
    recurring: list[dict] = []
    for scope, subjects in sorted(collect_review_fix_signals(branch, limit).items()):
        if len(subjects) >= threshold:
            recurring.append({
                "key": f"review-fix:{scope}",
                "count": len(subjects),
                "kind": "helper-guard",
                "summary": f"{len(subjects)} review-feedback fix cycles under scope '{scope}'",
                "evidence": subjects[:5],
            })
    for reason, evidence in sorted(collect_skip_signals(rows).items()):
        if len(evidence) >= threshold:
            recurring.append({
                "key": f"skip:{reason}",
                "count": len(evidence),
                "kind": "convention",
                "summary": f"{len(evidence)} runs skipped with reason '{reason}'",
                "evidence": evidence[:5],
            })
    return recurring


def cmd_corrections(args: argparse.Namespace) -> int:
    root_out = _run_soft(["git", "rev-parse", "--show-toplevel"])
    root = Path(root_out.strip()) if root_out else Path.cwd()
    proposals_path = (
        Path(args.proposals) if args.proposals
        else root / ".idd" / "improvement-proposals.jsonl"
    )
    runs_path = Path(args.log) if args.log else root / ".idd" / "runs.jsonl"

    event_by_flag = {"approve": "approved", "reject": "rejected", "landed": "landed"}
    for flag, event in event_by_flag.items():
        key = getattr(args, flag)
        if key is None:
            continue
        latest, _ = load_proposals(proposals_path)
        current = latest.get(key)
        if current is None:
            print(f"✗ idd-lint: no proposal recorded for key {key!r}", file=sys.stderr)
            return 2
        allowed = {"approved": "proposed", "rejected": "proposed", "landed": "approved"}
        if current["event"] != allowed[event]:
            print(
                f"✗ idd-lint: {key!r} is {current['event']} — only a "
                f"{allowed[event]} proposal can be marked {event}",
                file=sys.stderr,
            )
            return 2
        record = {"ts": _utc_now(), "key": key, "event": event}
        if args.note:
            record["note"] = args.note
        append_proposal(proposals_path, record)
        print(f"✓ {key}: {current['event']} → {event}")
        return 0

    rows = load_run_rows(runs_path)
    latest, malformed = load_proposals(proposals_path)
    recurring = find_recurring_corrections(args.branch, args.limit, args.threshold, rows)
    for item in recurring:
        current = latest.get(item["key"])
        item["status"] = current["event"] if current else "new"

    if args.record:
        # Action confirmations go to stderr under --json so stdout stays pure.
        note = sys.stderr if args.json else sys.stdout
        recorded = 0
        for item in recurring:
            if item["status"] in SUPPRESSING_EVENTS:
                continue
            record = {
                "ts": _utc_now(),
                "key": item["key"],
                "kind": item["kind"],
                "summary": item["summary"],
                "evidence": item["evidence"],
                "count": item["count"],
                "event": "proposed",
            }
            append_proposal(proposals_path, record)
            latest[item["key"]] = record
            item["status"] = "proposed"
            recorded += 1
            print(f"✓ proposed {item['key']} ({item['kind']}) — approval required before any edit", file=note)
        if not recorded:
            print("○ no new proposals — every recurring correction already has one", file=note)

    if args.json:
        print(json.dumps({
            "recurring": recurring,
            "ledger": {key: rec["event"] for key, rec in sorted(latest.items())},
            "malformed": malformed,
            "proposals": str(proposals_path),
        }, indent=2, sort_keys=True))
    else:
        print("◆ idd-lint — corrections (recurring corrections → enforcement guards)")
        print("┄" * 59)
        if not recurring:
            print("  ✓ no recurring corrections found")
        for item in recurring:
            status = item["status"]
            if status == "new":
                symbol, note = "⚠", "no proposal yet"
            elif status == "rejected":
                symbol, note = "○", "proposal rejected — recurred again"
            else:
                symbol, note = "✓", f"proposal {status}"
            print(f"  {symbol} {item['key']} — {item['summary']} ({note})")
            for line in item["evidence"]:
                print(f"      {line}")
        if malformed:
            print(f"  ⚠ {malformed} malformed ledger line(s) skipped in {proposals_path}")
        print("┄" * 59)
        unhandled = sum(1 for item in recurring if item["status"] == "new")
        print(f"  Recurring: {len(recurring)}   Unproposed: {unhandled}   Ledger: {proposals_path}")
        if unhandled:
            print("  To fix:  python3 scripts/idd-lint.py corrections --record")
            print("  Docs:    https://github.com/luongnv89/idd/blob/main/docs/correction-guards.md")

    return 1 if any(item["status"] == "new" for item in recurring) else 0


# --- Rendering -----------------------------------------------------------------


SYMBOLS = {"ok": "✓", "error": "✗", "warn": "⚠", "info": "○"}


def render(findings: list[Finding], label: str, level: str, quiet: bool) -> int:
    errors = sum(1 for f in findings if f.severity == "error")
    warns = sum(1 for f in findings if f.severity == "warn")
    passed = sum(1 for f in findings if f.severity == "ok")

    print(f"◆ idd-lint — {label} (IDD Spec v{SPEC_VERSION}, level {level})")
    print("┄" * 59)
    for f in findings:
        if quiet and f.severity in ("ok", "info"):
            continue
        print(f"  {SYMBOLS[f.severity]} [{f.code}] {f.message}")
    print("┄" * 59)
    print(f"  Passed: {passed}   Warnings: {warns}   Errors: {errors}")
    if errors:
        print(f"  ✗ not conformant — see {SPEC_URL}")
        return 1
    print(f"  ✓ conformant at {level} (spec v{SPEC_VERSION})")
    return 0


def read_input(path: str | None) -> str:
    try:
        if path is None or path == "-":
            # POSIX Python may configure stdin with surrogateescape, which
            # silently accepts invalid UTF-8. Decode the byte stream strictly
            # so file and stdin inputs honor the same error contract.
            stream = getattr(sys.stdin, "buffer", sys.stdin)
            raw = stream.read()
            return raw.decode("utf-8") if isinstance(raw, bytes) else raw
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except (OSError, UnicodeDecodeError) as exc:
        # Unreadable input is a usage error, not a lint finding: keep the
        # documented 0/1/2 exit contract instead of a traceback.
        print(f"✗ idd-lint: cannot read input {path!r} — {exc}", file=sys.stderr)
        sys.exit(2)


# --- CLI -----------------------------------------------------------------------


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="idd-lint",
        description=f"IDD Spec v{SPEC_VERSION} conformance checker — plain data, no LLM. Spec: {SPEC_URL}",
    )
    parser.add_argument("--level", choices=LEVELS, default="L3", help="conformance level to enforce (default: L3)")
    parser.add_argument("--quiet", "-q", action="store_true", help="print only warnings and errors")
    sub = parser.add_subparsers(dest="kind", required=True)

    p_issue = sub.add_parser("issue", help="lint an issue body (L1)")
    p_issue.add_argument("file", nargs="?", help="markdown file, or - for stdin")

    p_branch = sub.add_parser("branch", help="lint a branch name (L2)")
    p_branch.add_argument("name")

    p_commit = sub.add_parser("commit", help="lint commit message(s) (L2)")
    p_commit.add_argument("messages", nargs="*", help="commit subject line(s)")
    p_commit.add_argument("--range", dest="rev_range", help="git rev range, e.g. origin/main..HEAD")

    p_pr = sub.add_parser("pr", help="lint a PR body and optional title (L2+L3)")
    p_pr.add_argument("file", nargs="?", help="markdown file, or - for stdin")
    p_pr.add_argument("--title", help="PR title to check against the naming grammar")
    p_pr.add_argument("--type", dest="issue_type", help="linked issue type (bug/feature/improvement); inferred from a fix() title when omitted")

    p_repo = sub.add_parser("repo", help="lint current branch name + commits vs --base (L2)")
    p_repo.add_argument("--base", default="main", help="base ref to diff commits against (default: main)")

    p_stats = sub.add_parser("stats", help="evidence report: trace-completeness, DR coverage, run outcomes")
    p_stats.add_argument("--branch", help="branch to analyze (default: detected default branch)")
    p_stats.add_argument(
        "--since",
        help="limit the window to commits/merges after DATE, e.g. '2026-08-15 00:00:00' "
             "or '6 months ago'; a bare YYYY-MM-DD is normalized to midnight so the "
             "window does not drift with the wall clock. DATE is read in the local "
             "timezone while a PR's mergedAt is UTC, so a PR merged 2026-08-14T23:00Z "
             "falls inside a 2026-08-15 window in UTC+2",
    )
    p_stats.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_GITHUB_FETCH_LIMIT,
        help=f"max issues/PRs fetched via gh (default: {DEFAULT_GITHUB_FETCH_LIMIT})",
    )
    p_stats.add_argument("--no-github", action="store_true", help="skip gh-backed metrics (offline mode)")
    p_stats.add_argument("--json", action="store_true", help="emit machine-readable JSON instead of text")

    p_corr = sub.add_parser(
        "corrections",
        help="detect recurring corrections and record deduplicated, approval-gated "
             "improvement proposals (issue #524, docs/correction-guards.md)",
    )
    p_corr.add_argument("--branch", help="branch whose history is scanned (default: all refs — squash merges keep fix cycles off main's first-parent history)")
    p_corr.add_argument("--limit", type=int, default=DEFAULT_CORRECTION_COMMIT_LIMIT, help=f"max commits scanned (default: {DEFAULT_CORRECTION_COMMIT_LIMIT})")
    p_corr.add_argument("--threshold", type=int, default=2, help="occurrences before a correction recurs (default: 2)")
    p_corr.add_argument("--log", help="run-log path (default: <repo>/.idd/runs.jsonl)")
    p_corr.add_argument("--proposals", help="proposal ledger path (default: <repo>/.idd/improvement-proposals.jsonl)")
    p_corr.add_argument("--record", action="store_true", help="append a `proposed` proposal for every recurring key without an open proposal")
    p_corr.add_argument("--json", action="store_true", help="emit machine-readable JSON instead of text")
    p_corr.add_argument("--note", help="optional note stored on an --approve/--reject/--landed event")
    p_corr_events = p_corr.add_mutually_exclusive_group()
    p_corr_events.add_argument("--approve", metavar="KEY", help="record human approval of a proposed key (agents never do this in auto mode)")
    p_corr_events.add_argument("--reject", metavar="KEY", help="record rejection of a proposed key")
    p_corr_events.add_argument("--landed", metavar="KEY", help="record that an approved key shipped its negative test + guard")

    args = parser.parse_args(argv)

    if args.kind == "issue":
        findings = lint_issue(read_input(args.file))
        return render(findings, "issue body", "L1", args.quiet)

    if args.kind == "branch":
        return render(lint_branch(args.name), f"branch {args.name}", args.level if args.level != "L1" else "L2", args.quiet)

    if args.kind == "commit":
        subjects = list(args.messages)
        if args.rev_range:
            subjects.extend(commit_subjects(args.rev_range))
        if not subjects:
            print("✗ no commit messages given (pass MSG arguments or --range)", file=sys.stderr)
            return 2
        findings = [f for s in subjects for f in lint_commit(s)]
        return render(findings, f"{len(subjects)} commit(s)", "L2", args.quiet)

    if args.kind == "pr":
        findings = lint_pr(read_input(args.file), args.title, args.issue_type, args.level)
        return render(findings, "pull request", args.level, args.quiet)

    if args.kind == "stats":
        return cmd_stats(args)

    if args.kind == "corrections":
        return cmd_corrections(args)

    if args.kind == "repo":
        branch = git("rev-parse", "--abbrev-ref", "HEAD").strip()
        findings: list[Finding] = []
        if branch in ("main", "master", args.base.split("/")[-1], "HEAD"):
            # "HEAD" = detached checkout (actions/checkout on pull_request):
            # no branch name to check, so skip like the default branch above.
            findings.append(info("B01", f"on '{branch}' — branch name check skipped (§3.1)"))
        else:
            findings.extend(lint_branch(branch))
        subjects = commit_subjects(f"{args.base}..HEAD")
        if subjects:
            findings.extend(f for s in subjects for f in lint_commit(s))
        else:
            findings.append(info("C01", f"no commits in {args.base}..HEAD"))
        return render(findings, f"repo @ {branch}", "L2", args.quiet)

    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
