#!/usr/bin/env python3
"""Reviewer evaluation set from PRs that went wrong, and its catch rate (issue #754).

The deterministic halves of the procedure in docs/review-outcome-eval.md. A
maintainer tool: no skill reads it and nothing under skills/ ships it.

  build   Turn pre-fetched GitHub and git data into the evaluation set: one
          entry per merged PR that was later reverted, whose issue was
          reopened after the merge, or that a later bug or follow-up issue
          names as its cause.

  score   Read the set, the reviewer's output for each entry and the blind
          judge's verdicts, and print caught / missed / unclear per entry, the
          catch rate and the reviewer commit it measured.

It never runs `gh` or `git` and never touches the network: every input is a
file the doc's read-only commands produced, so the same files always give the
same output.

build inputs
  --repo OWNER/NAME   evidence URLs, and the repo a `Reverts OWNER/NAME#N`
                      line must name
  --merged FILE       gh pr list --state merged --json number,title,body,
                      headRefOid,mergeCommit,mergedAt,files,
                      closingIssuesReferences
  --issues FILE       gh issue list --state all --json number,title,body,
                      labels,state,stateReason,createdAt
  --history FILE      git log --format='%H %P%n%B%x00' of the default branch
                      (origin/<default>), from a full (not shallow) clone;
                      the parents give each entry's base (a history without
                      them leaves `base` null)
  --timeline DIR      optional: <N>.json per issue, from
                      gh api repos/OWNER/NAME/issues/<N>/timeline --paginate
                      --slurp (a list of events, or a list of pages)
  --stats FILE        optional: gi-stats.py --json; its lookback.prs lists
                      (reverted, reopened, followed_up) add PRs, which still
                      need an evidence link to become entries

Signals, each with an evidence link (a PR without one is never an entry):
  reverted     a history commit carries `This reverts commit <sha>` naming the
               PR's merge commit (or a commit whose subject ends `(#PR)`, PR
               a merged PR), or `Reverts OWNER/NAME#PR` for this repo.
               Evidence: the revert commit. The undo chain is walked to its
               end: a revert of the revert or a `Reapply "…"` puts the change
               back (evidence `reapplied_by`), a revert of that takes it out
               again (`revert_commit`). A `Reapply` with a footer (`This
               reverts commit` / `Reverts OWNER/NAME#N`) matches only what
               the footer names; one without matches by subject, and only
               when no commit outside the PR's own carries that subject. A
               chain that ends with the change back is not a signal, and
               stderr names the PR as reapplied (or as counted, when a later
               revert takes it out again). A later
               commit with the PR's own subject is a re-land: the entry stays,
               with that commit as `reapplied_by` evidence, and only when the
               subject occurs exactly once outside the PR's own commits (a
               generic subject never matches). A PR that is itself a
               `Revert "…"` or `Reapply "…"` is never counted as reverted.
  reopened     an issue has a `reopened` timeline event, charged to the PR
               whose commit closed it last before the event (the `closed`
               event's commit_id), else to the last PR whose
               closingIssuesReferences name it and that merged before the
               event. Evidence: the reopen event. With --stats only: an issue
               the PR closed is OPEN or REOPENED now.
  followed_up  an issue labelled `bug`, `regression` or `auto-pilot-followup`
               whose title or body names the PR, or the issue it closed, as
               the cause, and that was created after the merge. The forms
               (case-insensitive, `PR #N` or `#N`): follow-up to / from / for
               #N; regression from / in / introduced by #N; #N regression;
               introduced by / in / via / with #N; #N introduced; #N (closed —
               introduced …); broken by / in #N; caused by #N; discovered in
               #N; came in with #N; follows the <work> (#N/#M); review of PR
               #N noted; #N (…) added (not `Issue #N added`, not `#N
               added to the board / project / milestone / release notes /
               scope`); `(from #N)` in the title; and `since #N` or `since
               <sha> (#N` only on a `bug` or `regression` issue, never
               with `fixed` or `works` at most two words before it. Code
               blocks, inline code, quoted `>` lines and HTML comments are
               not read. A form within three words after `not`, `never`,
               `n't`, `no longer`, `neither` or `nor` does not count, nor
               does a #N that its own sentence negates that way. An explicit
               cause negation ("not a defect / regression / bug in #N", "not
               caused by #N", "#N is not the cause") refuses #N anywhere in
               the issue; any other negation in another sentence does not
               reach it. With --stats only: gi-stats's rule (a
               bug created after the merge whose body references #PR or
               /pull/PR). Evidence: the follow-up issue, plus the merged PR
               that closed it.

Entry
  pr, pre_merge_head (headRefOid), merge_commit, base (first parent of the
  merge commit, null when the history lacks it), signal (list), evidence
  (list of {kind, ref, url}), defect (one paragraph copied verbatim from the
  evidence, null when it has none), defect_source, defect_files (files the
  revert or the follow-up fix changed that the PR also changed; [] when
  unknown), found_in_review (true when every piece of evidence is a
  follow-up saying the PR's own review or QA had reported the defect: the
  `auto-pilot-followup` label, "review of / reviewing / QA tail of #N" naming
  the PR or the issue it closed, or "spotted / found during review"; never
  a review phrase whose clause says the review missed or overlooked it,
  should have caught it, let it through, passed, or was of an unrelated
  change; the clause ends at `:`, `;`, an em dash or a sentence end; nor one
  whose sentence holds a past-tense miss beyond such a cut: `missed`,
  `overlooked`, `did not` / `didn't` catch (spot, find, flag, notice,
  report, raise, see, mention), `nobody` / `no one` / `nothing` caught
  (spotted, found, flagged, noticed, reported, raised, saw, mentioned)).

Shallow history
  A merged PR older than every PR whose merge commit the history holds, with
  its own merge commit absent, or a history that holds no PR's merge commit
  at all, means the history is cut short (a shallow clone): build exits 3
  and names `git fetch --unshallow`.

score inputs
  --set FILE              the build output
  --reviews FILE          [{"pr": N, "review": <code-reviewer JSON>}, ...]
  --judgements FILE       optional: [{"pr", "finding_index", "verdict":
                          same|different|unsure, "reason"}, ...];
                          finding_index is 0-based into review.issues
  --reviewer-commit SHA   required, 40 hex: the commit of the reviewer measured

score rules, in order, per entry
  1. no defect text (null or blank)             → unclear (no defect text)
  2. no review                                  → unclear (no review)
  3. candidates = review.issues whose file, or any locations[].file, is in
     defect_files; every finding when defect_files is empty (empty paths are
     ignored on both sides)
  4. no candidate                               → missed
  5. a `same` judgement on a candidate          → caught (cites the first)
  6. a `different` judgement on every candidate → missed
  7. anything else                              → unclear
  A finding is never `caught` without a `same` judgement: a file overlap names
  a place, not the problem. A `same` on a finding that is not a candidate is
  ignored. catch_rate = caught / (caught + missed), null when that is 0.

score output
  entries (verdict per entry, with found_in_review), caught / missed /
  unclear / catch_rate over all entries, outcome_only (entries, caught,
  missed, unclear, catch_rate over the entries whose found_in_review is not
  true: the headline rate), found_in_review (how many entries carry it),
  unclear_list, reviewer_commit. An entry without found_in_review counts as
  outcome-only.

Exit codes
  0  ok
  2  usage error
  3  bad input (a wrong type, an unparseable time, a shallow history, …);
     stderr carries one line `✗ review-outcome-eval: <reason>`. Malformed
     input stops the run; it never drops an entry or a check silently.

Authored at scripts/review-outcome-eval.py — maintainer tool; not bundled
into skills.
"""

from __future__ import annotations

import argparse
import functools
import json
import os
import re
import sys
from datetime import datetime

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
REVERT_FOOTER_RE = re.compile(r"^This reverts commit ([0-9a-fA-F]{40})\b", re.MULTILINE)
REVERT_PR_RE = re.compile(r"^Reverts ([\w.-]+/[\w.-]+)#(\d+)\s*$", re.MULTILINE)
SUBJECT_PR_RE = re.compile(r"\(#(\d+)\)\s*$")
TRAILING_PRS_RE = re.compile(r"(?:\s*\(#\d+\))+\s*$")
REAPPLY_RE = re.compile(r'^Reapply "(.*)"\s*(?:\(#\d+\))?\s*$')
VERDICTS = ("same", "different", "unsure")
REOPEN_COMMENT_BEFORE = 600   # seconds: "reopen with comment" posts the comment first
REOPEN_COMMENT_AFTER = 3600
FOLLOW_LABELS = {"bug", "regression", "auto-pilot-followup"}
SINCE_LABELS = {"bug", "regression"}

# ── follow-up vocabulary ───────────────────────────────────────────────────
# `#N` or `PR #N`; never `owner/repo#N` or `v1#N`.
_REF = r"(?:(?:PR|pull\s+request)\s+)?(?<![\w/.#-])#(\d+)\b"
_PAREN = r"(?:\s*\([^()]{0,60}\))?"
# `#N added to <a tracking object>` files an issue; it names no cause. A dot
# counts only inside a word ("the v2.1 scope"), so the object is never read
# past a sentence end ("#N added to the scanner. The backlog …" is a cause).
_BOARD = (r"\s+(?:to|into|on|onto)\s+(?:(?:the|a|an|our|this|that|its)\s+)?"
          r"(?:[\w-]+(?:\.[\w-]+)*\s+){0,2}?"
          r"(?:(?:board|project|milestone|backlog|roadmap|column|queue|sprint|tracker|epic|scope)s?"
          r"|notes)\b")
CAUSE_FORMS = [re.compile(p, re.I) for p in (
    rf"\bfollow[- ]?ups?\s+(?:to|from|for|of)\s+{_REF}",
    rf"\bregression\s+(?:from|in|of|introduced\s+(?:by|in)|caused\s+by)\s+{_REF}",
    rf"(?<![\w/.#-])#(\d+)\s+regression\b",
    rf"\bintroduced\s+(?:by|in|via|with)\s+{_REF}",
    rf"{_REF}{_PAREN}\s+introduced\b",
    rf"{_REF}\s*\(\s*(?:closed\W+)?introduced\b",
    rf"\bbroken\s+(?:by|in)\s+{_REF}",
    rf"\bcaused\s+by\s+{_REF}",
    rf"\bdiscovered\s+in\s+{_REF}",
    rf"\bcame\s+in\s+with\s+{_REF}",
    rf"\breview\s+of\s+{_REF}{_PAREN}\s+noted\b",
    # "the regex #N added", "the retry #N added in the client", "#N added (PR #M …)";
    # never "Issue #N added …", "PR #N added to / as …", "#N added to the milestone" or
    # "#N added to the release notes"
    rf"(?<!\bissue\s)(?<!\bPR\s)(?<!\brequest\s)(?<![\w/.#-])#(\d+)\b{_PAREN}"
    rf"\s+added\b(?!{_BOARD})",
    rf"\b(?:PR|pull\s+request)\s+(?<![\w/.#-])#(\d+)\b{_PAREN}"
    rf"\s+added\b(?!\s+(?:to|into|as|on|in)\b)(?!{_BOARD})",
)]
SINCE_FORMS = [re.compile(p, re.I) for p in (
    rf"\bsince\s+{_REF}",
    rf"\bsince\s+(?:commit\s+)?[0-9a-f]{{7,40}}\s*\(\s*{_REF}",
)]
FOLLOWS_THE_FORM = re.compile(r"\bfollows\s+the\s+[^.()\n#]{1,100}?\(((?:\s*#\d+\s*/?)+)\)", re.I)
TITLE_FROM_FORM = re.compile(r"\(from\s+#(\d+)\)", re.I)
# The PR's own review or QA reported the defect: a numbered form names the
# reviewed PR (or the issue it closed); a bare form names no PR.
REVIEW_FORMS = [re.compile(p, re.I) for p in (
    rf"\breview(?:s|ing)?\s+(?:issues\s+)?(?:of|on|from|for)\s+{_REF}",
    rf"\breviewing\s+{_REF}",
    rf"\breviewer\s+(?:observation|note|finding)s?\s+(?:on|of|for)\s+{_REF}",
    rf"\bQA(?:\s+tail)?\s+(?:of|on|for)\s+{_REF}",
)]
# A bare form followed by `(#N)` names that PR's review: it counts as a
# numbered form.
REVIEW_BARE_FORM = re.compile(
    r"\b(?:spotted|found|caught|noted)\s+(?:during|in|while)\s+(?:the\s+)?(?:code\s+)?review\b"
    r"(?:\s*\(\s*(?:PR\s+)?#(\d+)\b[^()]{0,60}\))?(?!\s+(?:of|on|for)\b)", re.I)
REVIEW_LABEL = "auto-pilot-followup"
_NEG = r"(?:\bnot\b|\bnever\b|n[’']t\b|\bno\s+longer\b|\bneither\b|\bnor\b)"
# The clause that holds a review form says the review did not report the
# defect: it missed or overlooked it, failed to or should have caught it, let
# it through, passed despite it, was of an unrelated change or of something
# else, or was a later look again. Only that clause is read (see _clause_at):
# the defect text after "Found in the review of #N:" often holds these words.
_SEEN = (r"(?:catch|caught|spot|spotted|find|found|flag|flagged|notice|noticed|report|reported"
         r"|raise|raised|see|saw|seen|mention|mentioned)\b")
REVIEW_MISS_RE = re.compile(
    r"\bmiss(?:ed|es|ing)?\b|\bfail(?:ed|s)?\s+to\b|\bshould\s+have\b|\bpass(?:ed|es)\s+despite\b"
    r"|\b(?:of|on|for)\s+(?:an?\s+|the\s+)?unrelated\b|\bunrelated\s+(?:change|PR|pull|issue|work)"
    r"|\bsomething\s+else\b|\banother\s+(?:PR|change|issue)\b|\bagain\b"
    r"|\boverlook(?:ed|s|ing)?\b|\bslip(?:ped|s)?\s+(?:through|past|by)\b"
    r"|\blet\s+(?:it|this|that|them)\s+(?:through|slip|pass|by)\b"
    r"|\bescap(?:ed|es|ing)\s+(?:the\s+)?(?:\w+\s+)?(?:review\w*|QA)\b"
    r"|\bdespite\s+(?:the\s+|a\s+)?(?:\w+\s+)?(?:review\w*|QA)\b"
    rf"|\b(?:nothing|nobody|no\s+one)\b(?:[^\w.;:!?]+[\w’']+){{0,6}}?[^\w.;:!?]+{_SEEN}"
    rf"|{_NEG}(?:[^\w.;:!?]+[\w’']+){{0,2}}[^\w.;:!?]+{_SEEN}",
    re.I)
# A past-tense miss counts from the review form to the end of its sentence,
# across the clause cuts: "The review of #N — which missed it — approved the PR", "Review
# of #N: missed", "QA of #N; nobody noticed". Past tense only: the defect text
# after a cut is mostly present tense ("the parser fails to handle CRLF"), and
# a past-tense defect there ("the cache missed invalidation", "the function
# did not find the config file", "nothing reported the failure") is the cost.
# Text before the form is not read: there a miss is another actor's ("CI missed
# it; the review of #N caught it").
REVIEW_MISSED_RE = re.compile(
    r"\bmissed\b|\boverlooked\b"
    r"|\bdid(?:\s+not|n[’']t)\s+(?:catch|spot|find|flag|notice|report|raise|see|mention)\b"
    r"|\b(?:nothing|nobody|no\s+one)\s+"
    r"(?:caught|spotted|found|flagged|noticed|reported|raised|saw|mentioned)\b",
    re.I)
# The review form itself passed: "QA of #N passed", "the review (…) approved".
REVIEW_PASSED_RE = re.compile(
    r"\s*(?:\([^()]{0,60}\)\s*)?,?\s*(?:passed|passes|was\s+(?:green|approved)|approved)\b", re.I)
NEG_BEFORE_RE = re.compile(rf"{_NEG}(?:[^\w.;:!?]+[\w’']+){{0,3}}[^\w.;:!?]*$", re.I)
NEG_REF_RE = re.compile(rf"{_NEG}(?:[^\w.;:!?#]+[\w’']+){{0,4}}[^\w.;:!?#]+#(\d+)\b", re.I)
# An explicit cause negation refuses #N anywhere in the issue, not only in its
# own sentence: "not a defect in #N", "not caused by #N", "#N is not the cause".
CAUSE_NEG_RE = re.compile(
    r"(?:\bnot|n[’']t)\s+(?:(?:a|an|really|really\s+a|actually\s+a)\s+)?"
    r"(?:defect|regression|bug|follow[- ]?up)\s+(?:in|from|of|to|for)\s+"
    r"(?:(?:PR|pull\s+request)\s+)?(?<![\w/.#-])#(\d+)\b"
    r"|(?:\bnot|n[’']t)\s+(?:directly\s+|really\s+)?(?:caused|introduced)\s+by\s+"
    r"(?:(?:PR|pull\s+request)\s+)?(?<![\w/.#-])#(\d+)\b"
    r"|(?<![\w/.#-])#(\d+)\s+(?:is\s+not|isn[’']t)\s+(?:the|a)\s+cause\b",
    re.I)
# "Fixed since <sha> (#N) landed" dates a fix: it names no cause. At most two
# words stand between the fix word and `since` ("Fixed on main since #N",
# "Works again since #N", "Fixed in v2.1 since #N": a dotted word such as a
# version is one word): "crashes on Windows since #N" is a cause, and so are
# "It worked before but fails since #N" and "Fixed in release v2.1 since #N".
FIXED_LEAD_RE = re.compile(
    r"\b(?:fixed|resolved|solved|(works|worked|working|passes|passed|passing))\s+"
    r"((?:[\w’'.-]+\s+){0,2})$", re.I)
# A failure verb after a work word says it broke: "Works but crashes since #N",
# "Passing null crashes since #N". After "without", "no" or an article it is a
# noun ("Works without errors since #N"), and after a fix word it is what was
# fixed ("Fixed the crash since #N"): both stay recovery wording.
FAILURE_GAP_RE = re.compile(
    r"(?<!\bwithout\s)(?<!\bno\s)(?<!\bany\s)(?<!\bthe\s)(?<!\ba\s)(?<!\ban\s)"
    r"\b(?:crash|fail|break|broke|error|hang|throw|panic)\w*", re.I)
# Wording that negates or stops a work word before `since` says the change broke
# it, so it names a cause: "Not working on Windows since #N", "Stopped working
# since #N", "No longer works since #N", "Doesn't pass since #N". The negation is
# the defect's own wording, so neither negation check refuses that reference. A
# negated stop is not broken: "It has not stopped working since #N" names none.
BROKEN_LEAD_RE = re.compile(
    rf"(?:{_NEG}|(?<!\bnot\s)(?<!n[’']t\s)(?<!\bnever\s)(?<!\blonger\s)"
    r"\b(?:stop(?:ped|s)?|ceased?)\b)\s+(?:been\s+)?"
    r"(?:work(?:s|ed|ing)?|pass(?:es|ed|ing)?)\s+(?:[\w’'.-]+\s+){0,2}$", re.I)
CLOSING_RE = re.compile(r"(?i)\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d+)\b")
FENCE_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})[^\n]*\n.*?(?:^[ \t]*\1[ \t]*$|\Z)", re.S | re.M)
BLOCK_START_RE = re.compile(r"(?:\n[ \t]*){2,}|\n[ \t]*(?=#{1,6}[ \t]|[-*+][ \t]|\d+[.)][ \t]|\|)")
SENTENCE_END_RE = re.compile(r"[.!?][\"')\]’”]*\s+")
CLAUSE_CUT_RE = re.compile(r"[:;\u2014]|[.!?](?=\s)|\n")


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


def _time(value, what: str) -> float:
    """A required ISO-8601 time; a missing or unparseable one is bad input."""
    t = _epoch(value)
    if t is None:
        shown = "missing" if value is None else f"not an ISO-8601 time: {str(value)[:40]!r}"
        raise BadInput(f"{what} is {shown}")
    return t


def _int(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _opt_str(value, what: str) -> None:
    if value is not None and not isinstance(value, str):
        raise BadInput(f"{what} is not a string")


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


def _prose(text: str) -> str:
    """The text a person wrote: no HTML comments, fenced or inline code, or
    quoted `>` lines; a blank line, a heading or a list item ends a sentence;
    whitespace collapsed so a line break never hides a negation."""
    text = re.sub(r"<!--.*?-->", " ", text or "", flags=re.S)
    text = FENCE_RE.sub(" ", text)
    text = re.sub(r"`[^`\n]*`", " ", text)
    text = "\n".join(line for line in text.split("\n") if not line.lstrip().startswith(">"))
    text = BLOCK_START_RE.sub(" . ", text)
    return re.sub(r"\s+", " ", text)


def _sentence_span(text: str, pos: int, span: int = 1000) -> tuple[int, int]:
    """(start, end) of the sentence of `text` that holds `pos`, at most
    `span` characters on either side of it."""
    start = max(0, pos - span)
    for m in SENTENCE_END_RE.finditer(text, start, pos):
        start = m.end()
    m = SENTENCE_END_RE.search(text, pos, pos + span)
    return start, m.end() if m else min(len(text), pos + span)


def _sentence_at(text: str, pos: int, span: int = 1000) -> str:
    """The sentence of `text` that holds `pos`, at most `span` characters on
    either side of it."""
    start, end = _sentence_span(text, pos, span)
    return text[start:end]


def _sentence_from(text: str, pos: int, span: int = 1000) -> str:
    """`text` from `pos` to the end of its sentence, at most `span` characters."""
    m = SENTENCE_END_RE.search(text, pos, pos + span)
    return text[pos:m.end() if m else min(len(text), pos + span)]


def _issue_text(issue: dict) -> tuple[str, str]:
    """(title, title + body) as prose; the title is a sentence of its own."""
    return _issue_text_of(issue.get("title") or "", issue.get("body") or "")


@functools.lru_cache(maxsize=256)
def _issue_text_of(title: str, body: str) -> tuple[str, str]:
    title = _prose(title)
    return title, f"{title} . {_prose(body)}"


def _files(pr: dict) -> list[str]:
    out = []
    for item in pr.get("files") or []:
        path = item.get("path") if isinstance(item, dict) else item
        if isinstance(path, str) and path:
            out.append(path.removeprefix("./"))
    return out


def _subject(message: str) -> str:
    return message.strip().split("\n", 1)[0].strip()


def _bare(subject: str) -> str:
    """A subject without its trailing `(#N)` groups."""
    return TRAILING_PRS_RE.sub("", subject).strip()


# ── build: input checks ────────────────────────────────────────────────────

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
    numbers = [item["number"] for item in data]
    if len(set(numbers)) != len(numbers):
        dup = min(n for n in numbers if numbers.count(n) > 1)
        raise BadInput(f"{what}: #{dup} appears twice")
    if len(data) == 1000:
        print(f"⚠ review-outcome-eval: {what} has exactly 1000 items, the --limit; "
              "it may be cut short", file=sys.stderr)
    return data


def _check_pr(pr: dict) -> float:
    """Type-check one merged PR; return its merge time."""
    what = f"merged: PR #{pr['number']}"
    for key in ("title", "body", "headRefOid"):
        _opt_str(pr.get(key), f"{what}: `{key}`")
    merge = pr.get("mergeCommit")
    if merge is not None and not isinstance(merge, dict):
        raise BadInput(f"{what}: `mergeCommit` is not an object")
    _opt_str((merge or {}).get("oid"), f"{what}: `mergeCommit.oid`")
    for key in ("files", "closingIssuesReferences"):
        if pr.get(key) is not None and not isinstance(pr[key], list):
            raise BadInput(f"{what}: `{key}` is not an array")
    for item in pr.get("files") or []:
        path = item.get("path") if isinstance(item, dict) else item
        if not isinstance(path, str):
            raise BadInput(f"{what}: a `files` item has no string path")
    for ref in pr.get("closingIssuesReferences") or []:
        if not isinstance(ref, dict) or _int(ref.get("number")) is None:
            raise BadInput(f"{what}: a `closingIssuesReferences` item has no integer `number`")
    return _time(pr.get("mergedAt"), f"{what}: `mergedAt`")


def _check_issue(issue: dict) -> float:
    """Type-check one issue; return its creation time."""
    what = f"issues: #{issue['number']}"
    for key in ("title", "body", "state", "stateReason"):
        _opt_str(issue.get(key), f"{what}: `{key}`")
    labels = issue.get("labels")
    if labels is not None and not isinstance(labels, list):
        raise BadInput(f"{what}: `labels` is not an array")
    for label in labels or []:
        name = label.get("name") if isinstance(label, dict) else label
        if not isinstance(name, str):
            raise BadInput(f"{what}: a label has no string name")
    return _time(issue.get("createdAt"), f"{what}: `createdAt`")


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
            if event.get("event") in ("reopened", "commented"):
                _time(event.get("created_at"),
                      f"timeline #{number}: a {event['event']} event's created_at")
            events.append(event)
    return events


def _reopen_comment(events: list[dict], at: float) -> str | None:
    best = None
    for event in events:
        if event.get("event") != "commented":
            continue
        t = _epoch(event.get("created_at"))
        if not (at - REOPEN_COMMENT_BEFORE <= t <= at + REOPEN_COMMENT_AFTER):
            continue
        if best is None or abs(t - at) < best[0]:
            body = event.get("body")
            best = (abs(t - at), body if isinstance(body, str) else "")
    if best is None:
        return None
    paras = _paragraphs(best[1])
    return paras[0] if paras else None


def _cause_refs(issue: dict) -> list[tuple[int, frozenset[int]]]:
    """(number, numbers refused beside it) for each number the issue names as
    its cause. A generic negation counts only within the sentence that holds
    the reference; an explicit cause negation ("not a defect in #N", "not
    caused by #N", "#N is not the cause") anywhere in the issue."""
    title, text = _issue_text(issue)
    labels = _labels(issue)
    hits: list[tuple[int, frozenset[int]]] = []
    explicit = frozenset(int(x) for m in CAUSE_NEG_RE.finditer(text) for x in m.groups() if x)

    def take(m: re.Match, numbers, broken: bool = False) -> None:
        before = text[max(0, m.start() - 80):m.start()]
        if not broken and NEG_BEFORE_RE.search(before):
            return
        lo, hi = _sentence_span(text, m.start())
        negated = frozenset(int(n.group(1)) for n in NEG_REF_RE.finditer(text, lo, hi)
                            if not (broken and n.end(1) == m.end(1)))
        hits.extend((int(x), negated | explicit) for x in numbers)

    for form in CAUSE_FORMS:
        for m in form.finditer(text):
            take(m, [m.group(1)])
    if labels & SINCE_LABELS:
        for form in SINCE_FORMS:
            for m in form.finditer(text):
                # a parenthetical "(…, since #N)" dates a fact; it names no cause
                start = max(text.rfind(". ", 0, m.start()), text.rfind("? ", 0, m.start()),
                            text.rfind("! ", 0, m.start())) + 1
                lead = text[start:m.start()]
                if lead.count("(") > lead.count(")"):
                    continue
                if BROKEN_LEAD_RE.search(lead):
                    take(m, [m.group(1)], broken=True)
                else:
                    fixed = FIXED_LEAD_RE.search(lead)
                    if not fixed or (fixed.group(1) and FAILURE_GAP_RE.search(fixed.group(2))):
                        take(m, [m.group(1)])
    for m in FOLLOWS_THE_FORM.finditer(text):
        take(m, re.findall(r"#(\d+)", m.group(1)))
    for m in TITLE_FROM_FORM.finditer(title):
        take(m, [m.group(1)])
    return hits


def _clause_at(text: str, start: int, end: int) -> str:
    """The clause of `text` that holds text[start:end]: cut at `:`, `;`, an em
    dash, a sentence end or a line break."""
    lo = max((m.end() for m in CLAUSE_CUT_RE.finditer(text, max(0, start - 1000), start)),
             default=0)
    m = CLAUSE_CUT_RE.search(text, end)
    return text[lo:m.start() if m else len(text)]


def _review_refs(issue: dict) -> tuple[set[int], bool]:
    """(numbers whose review or QA the issue says found it, whether a form
    that names no PR says the review found it). A form whose clause says the
    review missed it, should have caught it, passed, or was of something else
    never counts, nor does one followed in its sentence by a past-tense miss."""
    _, text = _issue_text(issue)

    def plain(m: re.Match) -> bool:
        return not (NEG_BEFORE_RE.search(text[max(0, m.start() - 80):m.start()])
                    or REVIEW_MISS_RE.search(_clause_at(text, m.start(), m.end()))
                    or REVIEW_MISSED_RE.search(_sentence_from(text, m.start()))
                    or REVIEW_PASSED_RE.match(text, m.end()))
    numbers = {int(m.group(1)) for form in REVIEW_FORMS for m in form.finditer(text) if plain(m)}
    bare = [m for m in REVIEW_BARE_FORM.finditer(text) if plain(m)]
    numbers |= {int(m.group(1)) for m in bare if m.group(1)}
    return numbers, any(not m.group(1) for m in bare)


# ── build ──────────────────────────────────────────────────────────────────

def build(args) -> list[dict]:
    repo = args.repo
    if not re.match(r"^[\w.-]+/[\w.-]+$", repo):
        raise BadInput(f"--repo must be OWNER/NAME, got {repo!r}")
    base_url = f"https://github.com/{repo}"
    merged = _check_list(_load_json(args.merged, "merged"), "merged")
    issues = _check_list(_load_json(args.issues, "issues"), "issues")
    merged_at = {pr["number"]: _check_pr(pr) for pr in merged}
    created_at = {i["number"]: _check_issue(i) for i in issues}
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
        lookback = stats.get("lookback")   # null when no run log was walked
        if lookback is not None and not isinstance(lookback, dict):
            raise BadInput("stats: lookback is not an object")
        prs = (lookback or {}).get("prs") or {}
        if not isinstance(prs, dict):
            raise BadInput("stats: lookback.prs is not an object")
        for key in ("reverted", "reopened", "followed_up"):
            value = prs.get(key) or []
            if not isinstance(value, list) or any(_int(n) is None for n in value):
                raise BadInput(f"stats: lookback.prs.{key} is not a list of PR numbers")
            stats_lists[key] = set(value)

    page = {pr["number"]: pr for pr in merged}
    issue_by_number = {i["number"]: i for i in issues}
    parents = {c["sha"]: c["parents"] for c in history}
    position = {c["sha"]: i for i, c in enumerate(history)}   # 0 = newest

    def merge_oid(pr: dict) -> str:
        return str((pr.get("mergeCommit") or {}).get("oid") or "").lower()

    # A shallow clone cuts the history short: PRs older than the oldest merge
    # commit it holds are missing, and so is any revert among them.
    present = [merged_at[n] for n, pr in page.items() if merge_oid(pr) in parents]
    if present:
        oldest = min(present)
        cut = sorted(n for n, pr in page.items()
                     if merge_oid(pr) and merge_oid(pr) not in parents and merged_at[n] < oldest)
        if cut:
            raise BadInput(f"history: {len(cut)} merged PR(s) older than its oldest merged PR "
                           f"are missing (e.g. #{cut[0]}); the clone looks shallow, run "
                           "`git fetch --unshallow` and rebuild history.txt")
    elif any(merge_oid(pr) for pr in page.values()):
        raise BadInput("history: holds none of the merged PRs' merge commits; the clone looks "
                       "shallow, run `git fetch --unshallow` and rebuild history.txt")

    # PR → its commits: the page's merge commit plus subjects ending `(#PR)`,
    # where PR is a merged PR (a subject may end with an issue number).
    commits_by_pr: dict[int, set[str]] = {}
    for c in history:
        subject = _subject(c["message"])
        if subject.startswith('Revert "'):
            continue
        m = SUBJECT_PR_RE.search(subject)
        if m and int(m.group(1)) in page:
            commits_by_pr.setdefault(int(m.group(1)), set()).add(c["sha"])
    for n, pr in page.items():
        if merge_oid(pr):
            commits_by_pr.setdefault(n, set()).add(merge_oid(pr))
    pr_by_sha: dict[str, int] = {}
    for n, shas in sorted(commits_by_pr.items()):
        for sha in shas:
            pr_by_sha.setdefault(sha, n)
    for n, pr in page.items():
        if merge_oid(pr):
            pr_by_sha[merge_oid(pr)] = n

    # PR → the issues it closed. closingIssuesReferences is GitHub's own
    # record; closing keywords in the body (not negated) add to it for the
    # follow-up rule only.
    refs_closed_by: dict[int, list[int]] = {}
    closed_by: dict[int, list[int]] = {}
    closes: dict[int, set[int]] = {}
    for n, pr in page.items():
        refs = {r["number"] for r in pr.get("closingIssuesReferences") or []}
        body = _prose(pr.get("body") or "")
        words = {int(m.group(1)) for m in CLOSING_RE.finditer(body)
                 if not NEG_BEFORE_RE.search(body[max(0, m.start() - 80):m.start()])}
        closes[n] = refs | words
        for issue in refs:
            refs_closed_by.setdefault(issue, []).append(n)
        for issue in closes[n]:
            closed_by.setdefault(issue, []).append(n)

    found: dict[int, dict] = {}

    def add(pr_number: int, signal: str, evidence, defect=None, source=None, files=(),
            in_review=False):
        entry = found.setdefault(pr_number, {
            "signals": [], "evidence": [], "defects": [], "files": set(), "in_review": [],
        })
        if signal not in entry["signals"]:
            entry["signals"].append(signal)
        for ev in evidence if isinstance(evidence, list) else [evidence]:
            if ev not in entry["evidence"]:
                entry["evidence"].append(ev)
        if defect:
            entry["defects"].append((signal, defect, source))
        entry["files"].update(files)
        entry["in_review"].append(bool(in_review))

    # reverted: walk each revert's undo chain to its end. A revert of the
    # revert or a `Reapply "…"` puts the change back; a revert of that takes
    # it out again. A same-subject commit is a re-land, kept as evidence.
    def reverted_names(c: dict) -> tuple[set[str], set[int]]:
        shas = {s.lower() for s in REVERT_FOOTER_RE.findall(c["message"])}
        prs = {int(n) for r, n in REVERT_PR_RE.findall(c["message"]) if r.lower() == repo.lower()}
        return shas, prs

    subject_count: dict[str, int] = {}
    for c in history:
        bare = _bare(_subject(c["message"]))
        subject_count[bare] = subject_count.get(bare, 0) + 1

    def undoes(later: dict, cur: dict) -> bool:
        """`later` reverts `cur`: its footer names cur, or `Reverts` names cur's PR."""
        shas, prs = reverted_names(later)
        return cur["sha"] in shas or pr_by_sha.get(cur["sha"], -1) in prs

    def reapplies(later: dict, own: list[dict], originals: set[str]) -> bool:
        """`later` is a `Reapply "<subject>"` with no footer whose subject is
        the PR's own and unique (no commit outside the PR's own carries it).
        A Reapply with a footer matches by its footer only (`undoes`)."""
        reapply = REAPPLY_RE.match(_subject(later["message"]))
        if not reapply or any(reverted_names(later)):
            return False
        bare = _bare(reapply.group(1))
        return bare in originals and subject_count.get(bare, 0) == sum(
            _bare(_subject(c["message"])) == bare for c in own)

    def undo_chain(revert: dict, pr: dict, n: int) -> tuple[list[tuple[str, dict]], bool]:
        """([(kind, commit)] from `revert` to the chain's end, whether a revert
        of the revert or a `Reapply` put the change back for good); kind is
        revert_commit or reapplied_by."""
        own = [c for c in history if c["sha"] in commits_by_pr.get(n, ())]
        originals = {_bare(_subject(c["message"])) for c in own} | {_bare(pr.get("title") or "")}
        originals.discard("")
        chain = [("revert_commit", revert)]
        while True:
            kind, cur = chain[-1]
            step = None
            for later in reversed(history[:position[cur["sha"]]]):   # oldest first
                if undoes(later, cur) or (kind == "revert_commit"
                                          and reapplies(later, own, originals)):
                    step = later
                    break
            if step is None:
                break
            chain.append(("reapplied_by" if kind == "revert_commit" else "revert_commit", step))
        if chain[-1][0] == "reapplied_by":
            return chain, True
        # a re-land under the PR's own subject, when that subject occurs exactly
        # once outside the PR's own commits (never a generic one): evidence only
        for later in reversed(history[:position[chain[-1][1]["sha"]]]):
            subject = _subject(later["message"])
            bare = _bare(subject)
            if (subject.startswith(('Revert "', 'Reapply "')) or bare not in originals
                    or later["sha"] in commits_by_pr.get(n, ())):
                continue
            own_count = sum(_bare(_subject(c["message"])) == bare for c in own)
            if subject_count[bare] - own_count == 1:
                chain.append(("reapplied_by", later))
            break
        return chain, False

    walked: dict[int, set[str]] = {}
    back: dict[int, tuple[str, str]] = {}   # PR → (revert, reapply) of a chain that ended back
    for c in reversed(history):   # oldest first: a chain starts at its first revert
        named_shas, named_prs = reverted_names(c)
        if not named_shas and not named_prs:
            continue
        for n, pr in page.items():
            shas = commits_by_pr.get(n, set())
            if n not in named_prs and not shas & named_shas:
                continue
            if c["sha"] in walked.get(n, ()):
                continue
            own = (pr.get("title") or "", *(_subject(x["message"]) for x in history
                                             if x["sha"] == merge_oid(pr)))
            if any(s.startswith(('Revert "', 'Reapply "')) for s in own):
                continue   # a revert or reapply PR: the chain is charged to the original
            chain, reapplied = undo_chain(c, pr, n)
            walked.setdefault(n, set()).update(x["sha"] for _, x in chain)
            if reapplied:
                back.setdefault(n, (c["sha"], chain[-1][1]["sha"]))
                continue
            defect, source, files = None, None, set()
            for kind, x in chain:
                if kind != "revert_commit":
                    continue
                body = [p for p in _paragraphs(x["message"])[1:]
                        if not REVERT_FOOTER_RE.match(p) and not REVERT_PR_RE.match(p)]
                if body and source != "revert_body":
                    defect, source = body[0], "revert_body"
                elif defect is None:
                    defect, source = _subject(x["message"]), "revert_subject"
                m = SUBJECT_PR_RE.search(_subject(x["message"]))
                revert_pr = page.get(int(m.group(1))) if m else None
                if revert_pr is None and x["sha"] in pr_by_sha:
                    revert_pr = page[pr_by_sha[x["sha"]]]
                if revert_pr is not None:
                    files |= set(_files(revert_pr)) & set(_files(pr))
            add(n, "reverted", [{"kind": kind, "ref": x["sha"], "url": f"{base_url}/commit/{x['sha']}"}
                                for kind, x in chain], defect, source, files)

    # a reapplied PR whose original commit a later revert takes out again is
    # counted, and stderr says so
    for n, (revert, reapply) in sorted(back.items()):
        kept = [v["ref"] for v in found.get(n, {}).get("evidence", [])
                if v["kind"] == "revert_commit"]
        if kept:
            print(f"⚠ review-outcome-eval: PR #{n} was reverted ({revert[:12]}), reapplied "
                  f"({reapply[:12]}) and reverted by {kept[0][:12]}; counted as reverted",
                  file=sys.stderr)
        else:
            print(f"⚠ review-outcome-eval: PR #{n} was reverted ({revert[:12]}) and reapplied "
                  f"({reapply[:12]}); not counted as reverted", file=sys.stderr)

    # reopened: a reopen event after the merge. It is charged to the PR whose
    # commit closed the issue last before it (the `closed` event's commit_id),
    # else to the last PR whose closingIssuesReferences name the issue and
    # that merged before it.
    numbers = set(refs_closed_by)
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
                commit_id = event.get("commit_id")
                last_closer = pr_by_sha.get(commit_id.lower()) if isinstance(commit_id, str) else None
                continue
            if kind != "reopened":
                continue
            at = _epoch(event.get("created_at"))
            pr_number = last_closer
            if pr_number is None:
                before = [(merged_at[n], n) for n in refs_closed_by.get(issue_number, [])
                          if merged_at[n] < at]
                pr_number = max(before)[1] if before else None
            last_closer = None
            if pr_number is None:
                continue
            anchor = f"#event-{event['id']}" if _int(event.get("id")) is not None else ""
            actor = event.get("actor")
            actor = (actor.get("login") if isinstance(actor, dict) else None) or "?"
            comment = _reopen_comment(events, at)
            add(pr_number, "reopened", {
                "kind": "reopen_event",
                "ref": f"#{issue_number} reopened {event.get('created_at')} by {actor}",
                "url": f"{base_url}/issues/{issue_number}{anchor}",
            }, comment, "reopen_comment")

    # followed_up: a bug or follow-up issue naming the PR, or the issue it
    # closed, as its cause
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

    def target(cited: int, created: float) -> int | None:
        """The merged PR a cited number stands for at `created`."""
        if cited in page:
            return cited
        cands = [(merged_at[n], n) for n in closed_by.get(cited, []) if merged_at[n] < created]
        return max(cands)[1] if cands else None

    review_cache: dict[int, tuple[set[int], bool]] = {}

    def found_in_review(follow: dict, n: int, created: float) -> bool:
        """The follow-up records what PR n's own review or QA reported: the
        `auto-pilot-followup` label, a review of n (or of the issue it closed),
        or a review form that names no PR."""
        if REVIEW_LABEL in _labels(follow):
            return True
        if follow["number"] not in review_cache:
            review_cache[follow["number"]] = _review_refs(follow)
        numbers, bare = review_cache[follow["number"]]
        return bare or any(target(x, created) == n for x in numbers)

    for follow in issues:
        if not _labels(follow) & FOLLOW_LABELS:
            continue
        created = created_at[follow["number"]]
        cited: set[int] = set()
        for cause, negated in _cause_refs(follow):
            refused = {target(x, created) for x in negated} | negated
            n = target(cause, created)
            if cause not in negated and n is not None and n not in refused:
                cited.add(n)
        for n in sorted(cited):
            if n == follow["number"] or follow["number"] in closes.get(n, ()):
                continue
            if created <= merged_at[n]:
                continue
            add(n, "followed_up", follow_evidence(follow), follow_defect(follow),
                "follow_up_issue", fix_files(follow, page[n]), found_in_review(follow, n, created))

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
                ref = re.compile(rf"(?:#|/pull/){n}\b")
                for follow in issues:
                    if ("bug" not in _labels(follow) or follow["number"] in closes.get(n, ())
                            or not ref.search(follow.get("body") or "")
                            or created_at[follow["number"]] <= merged_at[n]):
                        continue
                    add(n, "followed_up", follow_evidence(follow), follow_defect(follow),
                        "follow_up_issue", fix_files(follow, pr),
                        found_in_review(follow, n, created_at[follow["number"]]))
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
        merge = merge_oid(pr)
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
            # every piece of evidence is a follow-up saying the PR's own review
            # or QA had reported the defect: reported, not surfaced later
            "found_in_review": all(item["in_review"]),
        })
    return entries


# ── score ──────────────────────────────────────────────────────────────────

def _norm(path) -> str | None:
    return path.removeprefix("./") if isinstance(path, str) and path else None


def _check_finding(pr: int, idx: int, f: dict) -> None:
    what = f"reviews: PR #{pr} finding {idx}"
    _opt_str(f.get("file"), f"{what}: `file`")
    locations = f.get("locations")
    if locations is not None and not isinstance(locations, list):
        raise BadInput(f"{what}: `locations` is not an array")
    for loc in locations or []:
        if not isinstance(loc, dict):
            raise BadInput(f"{what}: a `locations` item is not an object")
        _opt_str(loc.get("file"), f"{what}: `locations[].file`")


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
        if not isinstance(files, list) or not all(isinstance(f, str) and f for f in files):
            raise BadInput(f"set: PR #{entry['pr']}: defect_files is not a list of paths")
        _opt_str(entry.get("defect"), f"set: PR #{entry['pr']}: `defect`")
        if not isinstance(entry.get("found_in_review", False), bool):
            raise BadInput(f"set: PR #{entry['pr']}: found_in_review is not true or false")
        evidence = entry.get("evidence")
        if evidence is not None and (not isinstance(evidence, list)
                                     or not all(isinstance(e, dict) for e in evidence)):
            raise BadInput(f"set: PR #{entry['pr']}: evidence is not a list of objects")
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
        for idx, f in enumerate(review["issues"]):
            _check_finding(pr, idx, f)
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
        defect_files = {_norm(f) for f in entry["defect_files"]} - {None, ""}
        if not (entry.get("defect") or "").strip():
            verdict, finding, reason = "unclear", None, "no defect text"
        elif pr not in reviews:
            verdict, finding, reason = "unclear", None, "no review"
        else:
            findings = reviews[pr]
            candidates = []
            for idx, f in enumerate(findings):
                paths = ({_norm(f.get("file"))} | {
                    _norm(loc.get("file")) for loc in f.get("locations") or []
                    if isinstance(loc, dict)}) - {None, ""}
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
        in_review = entry.get("found_in_review", False)
        results.append({"pr": pr, "verdict": verdict, "finding": finding, "reason": reason,
                        "found_in_review": in_review})
        if verdict == "unclear":
            unclear_list.append({
                "pr": pr, "reason": reason, "defect": entry.get("defect"),
                "evidence": [e.get("url") for e in entry.get("evidence") or []],
            })

    def tally(rows: list[dict]) -> dict:
        counts = {v: sum(r["verdict"] == v for r in rows) for v in ("caught", "missed", "unclear")}
        denominator = counts["caught"] + counts["missed"]
        return {"entries": len(rows), **counts,
                "catch_rate": round(counts["caught"] / denominator, 4) if denominator else None}
    every = tally(results)
    return {
        "reviewer_commit": commit,
        "entries": results,
        # all entries, including defects the PR's own review had reported
        "caught": every["caught"], "missed": every["missed"], "unclear": every["unclear"],
        "catch_rate": every["catch_rate"],
        # the headline: entries whose defect surfaced only from the outcome
        "outcome_only": tally([r for r in results if not r["found_in_review"]]),
        "found_in_review": sum(r["found_in_review"] for r in results),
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
