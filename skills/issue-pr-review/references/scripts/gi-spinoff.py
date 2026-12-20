#!/usr/bin/env python3
"""Render spin-off issues: findings a run leaves unfixed, and the parts of a split issue.

Two jobs share one body skeleton, so they share one script:

  inloop                  Before any of those findings is filed: decide, per
                          finding, fix it in this run or file it, by the
                          stated little-effort boundary below.
  discovered --source N   A resolve or review found problems it will not fix.
                          Decide, per finding, create / already filed / waived
                          / deferred, and render each new issue's conforming
                          body, ending in the provenance marker
                          `Discovered in #N`.
  split gate              Decide split / skip / blocked for an issue before it
                          is resolved, from its body and `resolve.split_at`.
  split plan --parent N   Render the sub-issue bodies, each ending `Part of #N`.
  split bind              Render the parent body with its `## Children`
                          checklist and a `Depends on` line.
  split verify            Answer bound / mismatch for the parent body as it
                          was re-read after the edit.

Input is JSON on stdin and nowhere else: issue text is data, never a shell
word. stdin may hold several JSON objects one after another; their keys are
merged, and every `existing` object adds its `issues` to one listing, so each
page a paginated tracker read prints can be piped in as it is, followed by the
request object.

The `existing` listing is what makes a re-run file nothing twice, so a listing
that was not read is never "nothing filed": `discovered` and `split plan` need
at least one `{"existing": {"fetched": true, "issues": [...]}}` and exit 4,
rendering nothing, without it.

discovered — request
  {"issue": 42,              optional: the issue the pull request N closes
   "findings": [{"kind": "pre-existing" | "note" | "flaky-test" |
                         "out-of-scope" | "review-remainder",
                 "title": "<one line>", "type": "Bug" | "Feature" | "Improvement",
                 "description": "<intent only>",
                 "current": "...", "expected": "...",     Bug
                 "current": "...", "proposed": "...",     Improvement
                 "criteria": [{"text": "<one line>", "confidence": "high"}],
                 "priority": "P2", "effort": "S",
                 "confidence": {"type": "medium", "priority": "...", "effort": "..."},
                 "observation": "<what the agent saw, verbatim>",
                 "location": "<path:line>",               optional
                 "file": true | false, "reason": "<why not filed>"}]}

  A finding's identity is its observation as rendered in Reporter Context,
  whitespace normalized and the Location line excluded. An ordinary finding is
  already filed when an eligible issue carries the same observation at the
  same location. An open issue is eligible; a closed one only answers an
  ordinary non-flaky finding from this same N — never a flaky-test or remainder.
  When the line moved inside the same file, the title must also match (case
  and spacing aside); a title alone never matches, and a no-location observation matches
  only a no-location observation. Exact observations are matched one-to-one
  before moved lines, so a re-run creates nothing, reworded or not, and two
  observations at one place get an issue each. A review remainder instead
  compares its normalized unresolved-observation lines as a set, case
  preserved, and only an open auto-pilot-followup remainder from the same N
  answers for it. In one request, copies of one rendered observation are one
  finding: the first is actionable and later copies are waived.
  A confidence that is absent or not `high` / `medium` renders `(needs review)`:
  no Type, criterion or Metadata value is ever rendered unmarked.
  `description`, the type fields and the criteria state intent (SPEC §1.2): a
  recognizable source path or line link, an inferred cause or an implementation
  instruction in one is refused. What the agent saw in the code goes in
  `observation` and `location`, kept as Reporter Context.

  Two limits keep the follow-ups of one issue from spreading without end. They
  apply after the waived and already-filed answers, to the findings that would
  otherwise be created. A flaky-test and a review-remainder always keep an
  issue of their own.
    generation  The worked issue is N when the listing holds it, else `issue`
                (N is then a pull request, which the listing leaves out). A
                worked issue whose body carries a `Discovered in` marker is
                a follow-up itself, at GENERATION_LIMIT: its run files
                nothing further, and each finding is `deferred` with the
                reason `generation`.
    run-limit   The issues whose marker names N, in any state, plus the new
                ones are at most RUN_FILE_LIMIT. Past that, the flaky-test and
                remainder issues count first, the free slots but one stay
                issues of their own in the order given, and the rest share
                one grouped issue: a `create` entry of kind `group` with
                `members`, labelled `discovered` only, its Metadata
                carrying `**Grouped:**` and its Reporter Context one block
                per finding. N gets one grouped issue: a finding with no slot
                left is `deferred` with the reason `run-limit`. A finding
                whose observation and location a grouped issue holds (an
                open one, or one from this N) is already filed.
  So every finding ends in exactly one of `create` (alone or as a member),
  `existing`, `waived` or `deferred`, and a deferred or grouped one
  carries its `reason` and a `report` line.

inloop — request
  {"changed": ["<path the branch changes against its base>", ...],
   "cycle_left": true | false,        a review cycle remains to check the fix
   "attempted": 0,                    fix attempts already spent this run
   "findings": [{"kind": "pre-existing" | "note" | "out-of-scope" |
                         "flaky-test" | "review-remainder",
                 "category": "<the reviewer's category>",       optional
                 "location": "<path:line>",                     optional
                 "locations": ["<path:line>" | {"file", "line"}, ...],  optional
                 "tried": false}]}         this finding already had its attempt

  The little-effort boundary. A finding is fixed in this run, never filed, when
  every rule holds, checked in this order; the first that fails is the reason
  it is filed:
    kind          a pre-existing, note or out-of-scope finding (a flaky test
                  and a review remainder are always filed)
    category      not security (disclosure screening governs it) and not
                  constraints (a stated constraint stays the reporter's call)
    no-location   it names at least one place
    several-files every place it names is in one file
    outside-diff  that file is in `changed`
    tried         it has not had its fix attempt in this run
    no-cycle      `cycle_left` is true
    budget        fewer than IN_LOOP_BUDGET fix attempts are spent this run,
                  counting `attempted` and the fix verdicts before it in this
                  request, so the reviewer's order (highest confidence first)
                  decides which fit
  Each answer depends only on the request, so the same finding in the same
  run state gets the same verdict on every run. Paths compare after `./` and
  repeated `/` are dropped. A `locations` entry may be the reviewer's
  `{"file", "line"}` object; only its file is compared.

split gate — request
  {"body": "<body as first fetched>", "split_at": "S".."XL" | "never",
   "normalized_this_run": false,
   "children": [{"number": 12, "state": "open"}]}        the children's states

  `blocked`: the body lists children (`## Children` checkboxes, or the `- #N`
  lines of a /plan-to-issues plan map) and one is not explicitly `CLOSED`;
  a missing, unknown, malformed or conflicting state counts as open. This
  check runs before `never`, so an open child is never hidden by configuration.
  `split`: the body was already normalized, its `**Effort:**` band is at or
  above `split_at` and not `(needs review)`, and it is not already split: no
  children, no plan map. A sub-issue can itself split when oversized.
  Otherwise `skip`, with a `line` to print when the band alone met the size.

split plan — a sub-issue title lands on the parent's `## Children` line, so a
  title the dependency parser (gi-deps.py) would read a dependency from, or one
  carrying a `Part of #N` or `Discovered in #N` marker, is refused.
  Each sub-issue carries the parent's `## Constraints` section as it is written
  and one `Depends on` line for the issues the parent depends on (its own
  sub-issues aside), so the reporter's invariants and the merge order bind the
  PRs that do the work. `Part of #N` stays the last line. Existing `Part of
  #N` issues from every creator are reconciled by child contract — complete
  acceptance-criterion blocks, Constraints, inherited dependencies and one
  canonical parent marker as the last line — never by title alone. A unique
  contract match returns
  the existing child's actual title; an unmatched, ambiguous or stale contract
  is Unavailable rather than a duplicate. `split bind` and `split verify`
  require `planned`, the child titles returned by the plan in order, and
  compare the submitted children exactly against it.

Exit codes
  0  answered — read the verdict in the JSON. This script never exits 1.
  2  usage error.
  3  invalid input — an inloop request without `changed`, `cycle_left` or
     `findings`, or with a value of the wrong type, a finding without criteria, a finding left unfiled
     without a reason (only a note or an out-of-scope finding may be), a code
     location in a finding's intent text, a parent criterion no sub-issue
     claims, a sub-issue title that reads as a marker, a listed issue whose
     body is neither text nor null, an `issue` the listing does not hold, a
     value outside its set. Stop and fix the request; nothing was rendered.
  4  cannot complete — the `existing` listing was not fetched, the request
     after it is missing, stdin is unreadable, existing split coverage is
     unmatched or ambiguous, or binding would change the parent's acceptance
     criteria. Create nothing.

Authored at src/shared/scripts/gi-spinoff.py — do not edit installed copies;
edit the source and run ./scripts/build.sh.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata

NORMALIZED = "<!-- idd:normalized v1 -->"
NORMALIZED_RE = re.compile(r"<!--\s*(?:gitissue|idd):normalized\s+v\d+\s*-->")
SECTION_RE = re.compile(r"^## +(.+?)\s*$")
CHECKBOX_RE = re.compile(r"^\s*[-*] \[[ xX]\] \S")
CHILD_ITEM_RE = re.compile(r"^\s*[-*] \[[ xX]\] #(\d{1,18})\b")
CHILD_LINE_RE = re.compile(r"^\s*[-*] \[[ xX]\] #(\d{1,18})[ \t]+—[ \t]+(.*?)[ \t]*\r?$")
PLAN_MAP_RE = re.compile(r"(?ms)^<!-- plan-dashboard:start -->\r?$(.*)")
PLAN_CHILD_RE = re.compile(r"(?m)^- #(\d{1,18})\b")
CONFIDENCE_RE = re.compile(r"\((?:high|medium) confidence\)|\(needs review\)")
# The clause grammar of the dependency parser (gi-deps.py): on a mixed line
# every marker owns the local numbers up to the next marker; owner/repo#N is
# another repository's issue.
CLAUSE_RE = re.compile(r"(?i)\b(?:depends\s+on|blocked\s+by|discovered\s+in|part\s+of)\b")
DEPENDENCY_CLAUSE_RE = re.compile(r"(?i)^(?:depends\s+on|blocked\s+by)\b")
PROVENANCE_CLAUSE_RE = re.compile(r"(?i)^discovered\s+in\b")
HIERARCHY_CLAUSE_RE = re.compile(r"(?i)^part\s+of\b")
CROSS_REPO_TOKEN_RE = re.compile(r"(?<![\w.#/-])[\w.-]+/[\w.-]+#\d+")
BARE_ISSUE_RE = re.compile(r"(?<![\w/])#\d+(?:/#\d+)*")
CONTEXT_LOCATION_RE = re.compile(r"^Location:\s*`([^`]+)`\s*$")
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
EFFORT_RE = re.compile(r"^\*\*Effort:\*\*[ \t]*(XS|S|M|L|XL)\b(.*)$", re.MULTILINE)
LABEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._:/-]{0,49}")
# A code location: `dir/file.ext:LINE`, or a bare `file.ext:LINE` with a source or config extension. It
# never starts after `/`, `:`, `.`, `-` or a word character, so a URL's host, port and path stay out, and
# the extension starts with a letter, so a time, a ratio, an address or a version (`12:30`, `1.2.3:4`) does too.
CODE_EXT = "py|js|jsx|ts|tsx|go|rs|rb|java|kt|swift|c|h|cc|cpp|hpp|cs|php|sh|md|yml|yaml|json|toml|sql|html|css"
PATH_LINE_RE = re.compile(
    r"(?<![\w./:-])(?:/?(?:[\w.-]+/)+[\w.-]*\w\.[A-Za-z]\w*|[\w.-]*\w\.(?:" + CODE_EXT + r")):\d+\b"
)
SOURCE_RE = re.compile(
    r"(?i)(?<![\w./:-])(?:/?(?:[\w.-]+/)+[\w.-]+\.(?:" + CODE_EXT + r")\b|[\w.-]+\.(?:"
    + CODE_EXT + r")#L\d+)|#L\d+\b"
)
IMPLEMENTATION_RE = re.compile(
    r"(?i)\b(?:(?:root )?cause (?:is|was)|caused by|(?:change|edit|modify|patch|rewrite) "
    r"(?:the )?(?:function|method|class|module|implementation)\b)"
)

SIZES = ("XS", "S", "M", "L", "XL")
# `resolve.split_at` takes no XS: every issue would be at or above it, and no
# sub-issue could be sized below it.
SPLIT_SIZES = SIZES[1:]
NEVER = "never"
PRIORITIES = ("P0", "P1", "P2", "P3")
KINDS = ("pre-existing", "note", "flaky-test", "out-of-scope", "review-remainder")
# A real problem is always filed; only these may be listed as not worth an issue.
WAIVABLE = ("note", "out-of-scope")
TYPE_FIELDS = {
    "Bug": (("current", "Current behavior"), ("expected", "Expected behavior")),
    "Feature": (),
    "Improvement": (("current", "Current state"), ("proposed", "Proposed change")),
}
CONFIDENCE = {"high": "(high confidence)", "medium": "(medium confidence)"}
DISCOVERED_LABEL = "discovered"
# gi-stats.py counts an issue with this label as planned work, not as a bug
# that followed a merge, so an exhausted review's remainder keeps it.
REMAINDER_LABEL = "auto-pilot-followup"
# inloop: the most findings one run may try to fix instead of filing them.
IN_LOOP_BUDGET = 3
# discovered: how far the follow-ups of one issue may spread. The listing holds
# no pull request, so only the worked issue's own marker is read: an issue that
# carries one is a first-generation follow-up, and its run files nothing more.
GENERATION_LIMIT = 1
# discovered: the most issues one source (a resolve's issue, a review's PR) opens.
RUN_FILE_LIMIT = 3
# Never deferred or grouped: a clean QA receipt needs the flaky test's open
# issue, and a remainder is the merged change's own unfinished work.
OWN_ISSUE_KINDS = ("flaky-test", "review-remainder")
LIMIT_REASONS = {
    "generation": "found while working a discovered issue",
    "run-limit": f"past the run limit of {RUN_FILE_LIMIT} new issues",
}
GROUP_FIELD = "**Grouped:**"
IN_LOOP_KINDS = ("pre-existing", "note", "out-of-scope")
IN_LOOP_NEVER_CATEGORIES = ("security", "constraints")


class InvalidInput(Exception):
    """The request is wrong: exit 3, nothing rendered."""


class Unavailable(Exception):
    """The request cannot be answered safely: exit 4, nothing rendered."""


def marker(level: object) -> str:
    return CONFIDENCE.get(level if isinstance(level, str) else "", "(needs review)")


def fence_transition(line: str, fence: tuple[str, int] | None) -> tuple[str, int] | None:
    """The fence state after `line`. A closing fence takes no suffix but whitespace."""
    mark = FENCE_RE.match(line)
    if not mark:
        return fence
    token = mark.group(1)
    if fence is None:
        return (token[0], len(token))
    if token[0] == fence[0] and len(token) >= fence[1] and not line[mark.end():].strip():
        return None
    return fence


def markdown_lines(body: str):
    """Yield `(index, line, outside)` for each LF-terminated-unit of body.

    `outside` is false inside triple-backtick or triple-tilde fences, so a
    heading in a fenced sample never becomes a section boundary. Lines end at
    a line feed only: a carriage return stays part of its line.
    """
    fence: tuple[str, int] | None = None
    for index, line in enumerate(body.split("\n")):
        outside = fence is None
        yield index, line, outside
        fence = fence_transition(line, fence)


def section(body: str, heading: str) -> str | None:
    """The lines under `## heading`, up to the next heading outside a fence,
    trailing blank lines dropped; None when the body has no such section. The
    first heading of that name wins. Two sections compare byte for byte."""
    lines: list[str] | None = None
    for _, line, outside in markdown_lines(body):
        found = SECTION_RE.match(line) if outside else None
        if found:
            if lines is not None:
                break
            if found.group(1) == heading:
                lines = []
        elif lines is not None:
            lines.append(line)
    if lines is None:
        return None
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


def checkbox_blocks(text: str) -> list[str]:
    """Complete checkbox items outside fences.

    An indented fence that continues a criterion keeps every line through its
    close, even an unindented heading or checkbox-shaped sample. A separate
    unindented fenced example is not a criterion and cannot start one.
    """
    blocks: list[list[str]] = []
    continuing = False
    continuation_fence: tuple[str, int] | None = None
    fence: tuple[str, int] | None = None
    for _, line, outside in markdown_lines(text):
        next_fence = fence_transition(line, fence)
        closes = fence is not None and next_fence is None
        opens = fence is None and next_fence is not None
        if continuation_fence is not None:
            blocks[-1].append(line)
            if closes:
                continuation_fence = None
        elif CHECKBOX_RE.match(line) and outside:
            blocks.append([line])
            continuing = True
        elif continuing and (line.startswith((" ", "\t")) or not line.strip()):
            blocks[-1].append(line)
            if opens and line.startswith((" ", "\t")):
                continuation_fence = next_fence
        elif line.strip():
            continuing = False
        fence = next_fence
    items = []
    for block in blocks:
        while len(block) > 1 and not block[-1].strip():
            block.pop()
        items.append("\n".join(block))
    return items


def _clause_segments(line: str, clause_re: re.Pattern[str]) -> list[str]:
    """The text owned by clauses of one kind. A mixed line is cut at marker
    starts; a one-marker line keeps the historical whole-line scan."""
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


def _local_refs(text: str) -> list[str]:
    refs: list[str] = []
    local = CROSS_REPO_TOKEN_RE.sub(" ", text)
    for run in BARE_ISSUE_RE.finditer(local):
        for digits in re.findall(r"\d+", run.group()):
            refs.append("".join(str(unicodedata.decimal(c)) for c in digits).lstrip("0") or "0")
    return refs


def clause_refs(body: str, clause_re: re.Pattern[str]) -> list[str]:
    """Unique normalized local issue numbers owned by clauses of one kind."""
    found: list[str] = []
    seen: set[str] = set()
    for line in body.splitlines():
        for segment in _clause_segments(line, clause_re):
            for ref in _local_refs(segment):
                if ref not in seen:
                    seen.add(ref)
                    found.append(ref)
    return found


def dependency_refs(body: str) -> list[str]:
    return clause_refs(body, DEPENDENCY_CLAUSE_RE)


def provenance_refs(body: str) -> list[str]:
    return clause_refs(body, PROVENANCE_CLAUSE_RE)


def hierarchy_refs(body: str) -> list[str]:
    return clause_refs(body, HIERARCHY_CLAUSE_RE)


def title_key(title: str) -> str:
    return " ".join(title.split()).casefold()


def _line(obj: dict, key: str, where: str) -> str:
    """A required one-line string."""
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise InvalidInput(f"{where}: `{key}` must be a non-empty string")
    if "\n" in value.strip() or "\r" in value.strip():
        raise InvalidInput(f"{where}: `{key}` must be one line")
    return value.strip()


def _no_marker(value: str, key: str, where: str) -> None:
    """Refuse text a marker reader would take a local reference from: Depends on /
    Blocked by, Discovered in or Part of, using the clause grammar of gi-deps.py."""
    if any(
        clause_refs(value, clause)
        for clause in (DEPENDENCY_CLAUSE_RE, PROVENANCE_CLAUSE_RE, HIERARCHY_CLAUSE_RE)
    ):
        raise InvalidInput(
            f"{where}: `{key}` reads as a Depends on / Blocked by / Part of / "
            "Discovered in marker — reword that line"
        )


def _prose(obj: dict, key: str, where: str) -> str:
    """Required free text that must not change the body's structure or carry a
    marker of its own: a spin-off issue gets exactly the one this script adds."""
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise InvalidInput(f"{where}: `{key}` must be a non-empty string")
    for line in value.splitlines():
        if SECTION_RE.match(line):
            raise InvalidInput(f"{where}: `{key}` holds a `## ` heading line")
    _no_marker(value, key, where)
    return value.strip()


def _intent(obj: dict, key: str, where: str) -> str:
    """`_prose` that states intent only: no code location, cause or implementation order."""
    value = _prose(obj, key, where)
    found = PATH_LINE_RE.search(value) or SOURCE_RE.search(value)
    if found:
        raise InvalidInput(
            f"{where}: `{key}` names a code location ({found.group(0)}) — state the behaviour wanted "
            "and keep the location in `observation` or `location`"
        )
    if IMPLEMENTATION_RE.search(value):
        raise InvalidInput(f"{where}: `{key}` infers a cause or directs implementation — state the behavior wanted")
    return value


def _child_title(child: dict, where: str) -> str:
    title = _line(child, "title", where)
    _no_marker(title, "title", where)
    return title


def _number(value: object, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise InvalidInput(f"{where} must be a positive issue number")
    return value


def _criterion(item: object, where: str, read=_prose) -> str:
    if isinstance(item, str):
        item = {"text": item}
    if not isinstance(item, dict):
        raise InvalidInput(f"{where}: a criterion must be a string or an object with `text`")
    text = read(item, "text", where)
    if "\n" in text:
        raise InvalidInput(f"{where}: a criterion must be one line")
    return f"- [ ] {CONFIDENCE_RE.sub('', text).strip()} {marker(item.get('confidence'))}"


def render_body(
    type_line: str,
    description: str,
    fields: list[tuple[str, str]],
    context: list[str],
    criteria: list[str],
    metadata: list[str],
    tail: str,
    constraints: str = "",
) -> str:
    parts = [NORMALIZED, "", "## Type", "", type_line, "", "## Description", "", description]
    for label, value in fields:
        parts += ["", f"**{label}:** {value}"]
    parts += ["", "> **Reporter Context**"] + [f"> {line}".rstrip() for line in context]
    parts += ["", "## Acceptance Criteria", ""] + criteria
    if constraints:
        parts += ["", "## Constraints", "", constraints]
    parts += ["", "## Metadata", ""] + metadata + ["", tail]
    return "\n".join(parts) + "\n"


def read_request() -> tuple[dict, list[dict] | None]:
    """Every JSON object on stdin, merged, and the `existing` listing (None when no object carried one)."""
    try:
        buffer = getattr(sys.stdin, "buffer", None)
        raw = buffer.read() if buffer is not None else sys.stdin.read().encode()
    except OSError as exc:
        raise Unavailable(f"stdin is unreadable: {exc}") from exc
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InvalidInput(f"stdin is not UTF-8: {exc}") from exc
    decoder = json.JSONDecoder()
    request: dict = {}
    listing: list[dict] | None = None
    position = 0
    while True:
        while position < len(text) and text[position].isspace():
            position += 1
        if position >= len(text):
            break
        try:
            document, position = decoder.raw_decode(text, position)
        except (ValueError, RecursionError) as exc:
            raise InvalidInput(f"stdin is not JSON: {exc}") from exc
        if not isinstance(document, dict):
            raise InvalidInput("stdin must hold JSON objects")
        for key, value in document.items():
            if key == "existing":
                listing = (listing or []) + _listing_rows(value)
            elif key in request:
                raise InvalidInput(f"`{key}` is given twice")
            else:
                request[key] = value
    return request, listing


def _listing_rows(existing: object) -> list[dict]:
    if not isinstance(existing, dict) or existing.get("fetched") is not True:
        raise Unavailable("the listing of existing issues was not fetched (`existing.fetched` is not true)")
    rows = existing.get("issues")
    if not isinstance(rows, list) or not all(
        isinstance(row, dict)
        and isinstance(row.get("number"), int)
        and not isinstance(row.get("number"), bool)
        and row["number"] >= 1
        and isinstance(row.get("title"), str)
        and "body" in row
        and isinstance(row.get("state"), str)
        and row["state"].casefold() in {"open", "closed"}
        for row in rows
    ):
        raise Unavailable("the listing of existing issues is not a list of {number, title, body, state} rows")
    return rows


def _fetched(listing: list[dict] | None) -> list[dict]:
    if listing is None:
        raise Unavailable("no `existing` listing on stdin — read the issues already filed first")
    return sorted(listing, key=lambda row: row["number"])


def _is_open(row: dict) -> bool:
    return row["state"].casefold() == "open"


def _row_body(row: dict) -> str:
    """A listed issue's body. The tracker gives null for an empty one."""
    body = row.get("body")
    if body is None:
        return ""
    if not isinstance(body, str):
        raise InvalidInput(f"existing issue #{row['number']}: `body` must be a string or null")
    return body


# --- discovered ---------------------------------------------------------------


def _finding(raw: object, index: int, source: int) -> dict:
    where = f"findings[{index}]"
    if not isinstance(raw, dict):
        raise InvalidInput(f"{where} must be an object")
    kind = raw.get("kind")
    if kind not in KINDS:
        raise InvalidInput(f"{where}: `kind` must be one of: {', '.join(KINDS)}")
    finding = {"kind": kind, "title": _line(raw, "title", where)}
    location = raw.get("location")
    if location is not None:
        location = _line(raw, "location", where)
        if "`" in location:
            raise InvalidInput(f"{where}: `location` must not hold a backtick")
        _no_marker(location, "location", where)
    finding["location"] = location
    file_it = raw.get("file")
    if not isinstance(file_it, bool):
        raise InvalidInput(f"{where}: `file` must be true or false")
    if not file_it:
        if kind not in WAIVABLE:
            raise InvalidInput(
                f"{where}: a {kind} finding is always filed — only {' or '.join(WAIVABLE)} may be left out"
            )
        finding["reason"] = _line(raw, "reason", f"{where} (not filed)")
        return finding
    issue_type = raw.get("type")
    if not isinstance(issue_type, str) or issue_type not in TYPE_FIELDS:
        raise InvalidInput(f"{where}: `type` must be one of: {', '.join(TYPE_FIELDS)}")
    criteria = raw.get("criteria")
    if not isinstance(criteria, list) or not criteria:
        raise InvalidInput(f"{where}: a filed finding needs at least one acceptance criterion")
    if raw.get("priority") not in PRIORITIES:
        raise InvalidInput(f"{where}: `priority` must be one of: {', '.join(PRIORITIES)}")
    if raw.get("effort") not in SIZES:
        raise InvalidInput(f"{where}: `effort` must be one of: {', '.join(SIZES)}")
    confidence = raw.get("confidence")
    if not isinstance(confidence, dict):
        confidence = {}
    labels = [DISCOVERED_LABEL] + ([REMAINDER_LABEL] if kind == "review-remainder" else [])
    observation = _prose(raw, "observation", where)
    if any(CONTEXT_LOCATION_RE.match(line) for line in observation.splitlines()):
        raise InvalidInput(f"{where}: `observation` uses the reserved Location line — put the location in `location`")
    context = observation.splitlines()
    if location:
        context.append(f"Location: `{location}`")
    finding.update(
        labels=labels,
        observation=observation,
        description=_intent(raw, "description", where),
        fields=[(label, _intent(raw, key, where)) for key, label in TYPE_FIELDS[issue_type]],
        criteria=[_criterion(item, where, _intent) for item in criteria],
        priority=raw["priority"],
        priority_marker=marker(confidence.get("priority")),
        effort=raw["effort"],
    )
    finding["body"] = render_body(
        f"{issue_type} {marker(confidence.get('type'))}",
        finding["description"],
        finding["fields"],
        context,
        finding["criteria"],
        [
            f"**Priority:** {finding['priority']} {finding['priority_marker']}",
            f"**Effort:** {finding['effort']} {marker(confidence.get('effort'))}",
            f"**Labels:** {', '.join(labels)} (high confidence)",
        ],
        f"Discovered in #{source}",
    )
    return finding


def _item(bullet: str, text: str) -> list[str]:
    """`text` as one list item. Its lines stay separate lines: joined, a marker
    word on one and an issue number on the next would read as a marker."""
    first, *rest = text.splitlines()
    return [bullet + first] + [(" " * len(bullet) + line).rstrip() for line in rest]


def _group(members: list[dict], source: int) -> dict:
    """The one issue that holds the findings past the run limit: every member's
    intent and criteria, its observation and location as one block of Reporter
    Context, the highest priority and the largest effort among them."""
    count = len(members)
    intent: list[str] = []
    context: list[str] = []
    for finding in members:
        intent += _item("- ", finding["description"])
        for label, value in finding["fields"]:
            intent += _item(f"  - {label}: ", value)
        context += [""] if context else []
        context += [line for line in finding["observation"].splitlines() if line.strip()]
        if finding["location"]:
            context.append(f"Location: `{finding['location']}`")
    top = min(members, key=lambda finding: PRIORITIES.index(finding["priority"]))
    effort = max((finding["effort"] for finding in members), key=SIZES.index)
    reason = LIMIT_REASONS["run-limit"]
    rows = []
    for finding in members:
        row = {"kind": finding["kind"], "title": finding["title"], "reason": "run-limit",
               "report": f"✓ filed #{{number}} — {finding['title']} (grouped: {reason})"}
        if finding["location"]:
            row["location"] = finding["location"]
        rows.append(row)
    return {
        "kind": "group",
        "title": f"Resolve {count} grouped findings from #{source}",
        "labels": [DISCOVERED_LABEL],
        "members": rows,
        "report": "\n".join(row["report"] for row in rows),
        "body": render_body(
            "Improvement (needs review)",
            f"One run found these {count} problems {reason}, so they share this issue.\n\n" + "\n".join(intent),
            [("Current state", f"The {count} problems listed above are open."),
             ("Proposed change", "Each one is resolved, so every acceptance criterion below holds.")],
            context,
            list(dict.fromkeys(line for finding in members for line in finding["criteria"])),
            [
                f"**Priority:** {top['priority']} {top['priority_marker']}",
                f"**Effort:** {effort} (needs review)",
                f"**Labels:** {DISCOVERED_LABEL} (high confidence)",
                f"{GROUP_FIELD} {count} findings (high confidence)",
            ],
            f"Discovered in #{source}",
        ),
    }


def _reporter_context(body: str) -> list[str]:
    """The generated Reporter Context lines, without their blockquote prefix."""
    lines = body.split("\n")
    start = next((i for i, line in enumerate(lines) if line.strip() == "> **Reporter Context**"), None)
    if start is None:
        return []
    context: list[str] = []
    for line in lines[start + 1:]:
        if not line.startswith(">"):
            break
        text = line[1:]
        if text.startswith(" "):
            text = text[1:]
        context.append(text)
    return context


def _observed(lines: list[str]) -> tuple[list[str], str | None]:
    """Reporter Context lines as the observation's lines and the Location line's value."""
    observations: list[str] = []
    location: str | None = None
    for line in lines:
        found = CONTEXT_LOCATION_RE.match(line)
        if found:
            location = found.group(1).strip()
        else:
            observations.append(line)
    return observations, location


def _rendered_metadata(body: str) -> str:
    """The lines under the last `## Metadata` heading of a body this script
    rendered, up to the next heading, trailing blank lines dropped; "" when it
    has none. Fences are not tracked: `_prose` refuses a `## ` line in every
    value, so each heading in a rendered body is the script's own, while an
    unbalanced fence a value may carry would hide Metadata from `section()`.
    `render_body` writes Metadata last, so no earlier heading can win."""
    lines = body.split("\n")
    headings = [(i, SECTION_RE.match(line)) for i, line in enumerate(lines)]
    starts = [i for i, heading in headings if heading and heading.group(1) == "Metadata"]
    if not starts:
        return ""
    found: list[str] = []
    for line in lines[starts[-1] + 1:]:
        if SECTION_RE.match(line):
            break
        found.append(line)
    while found and not found[-1].strip():
        found.pop()
    return "\n".join(found)


def _group_members(body: str) -> set[tuple[str, str | None]] | None:
    """The findings a grouped issue holds, each as an ordinary finding's identity
    (observation, location); None for any other body. The blocks of its
    Reporter Context are one finding each, and only this script writes the
    Metadata field that marks a grouped issue."""
    metadata = _rendered_metadata(body)
    if not any(line.startswith(GROUP_FIELD) for line in metadata.split("\n")):
        return None
    members: set[tuple[str, str | None]] = set()
    block: list[str] = []
    for line in [*_reporter_context(body), ""]:
        if line.strip():
            block.append(line)
        elif block:
            observations, location = _observed(block)
            members.add((" ".join("\n".join(observations).split()), location))
            block = []
    return members


def context_identity(body: str) -> tuple[bool, object, str | None]:
    """The stable identity carried by a rendered body.

    An ordinary finding is its whitespace-normalized observation plus its
    location (or no location). A review remainder is the sorted set of its
    whitespace-normalized observation lines, case preserved, because those
    lines are the unresolved findings themselves. The Location line is never
    part of the observation.
    """
    observations, location = _observed(_reporter_context(body))
    metadata = _rendered_metadata(body)
    remainder = re.search(r"(?m)^\*\*Labels:\*\*[^\n]*\bauto-pilot-followup\b", metadata) is not None
    if remainder:
        payload: object = tuple(sorted(set(line for line in (" ".join(item.split()) for item in observations) if line)))
    else:
        payload = " ".join("\n".join(observations).split())
    return remainder, payload, location


def _location_file_line(location: str) -> tuple[str, str | None]:
    found = re.match(r"^(.*):(\d+)$", location)
    return (found.group(1), found.group(2)) if found else (location, None)


def _int_refs(refs: list[str]) -> set[int]:
    return {int(ref) for ref in refs if len(ref) <= 18}


def _worked_issue(request: dict, rows: list[dict], source: int) -> dict | None:
    """The listed issue the run worked on: `source`, else the request's `issue`
    (a review's source is a pull request, and the listing holds none). None
    when neither names one: nothing then says the run worked a discovered issue."""
    by_number = {row["number"]: row for row in rows}
    issue = request.get("issue")
    if issue is not None and _number(issue, "`issue`") not in by_number:
        raise InvalidInput(f"`issue` #{issue} is not in the listing of existing issues")
    return by_number.get(source) or by_number.get(issue)


def discovered(request: dict, listing: list[dict] | None, source: int) -> dict:
    rows = _fetched(listing)
    if "findings" not in request:
        raise Unavailable("no `findings` on stdin — the read piped before them failed")
    raw_findings = request["findings"]
    if not isinstance(raw_findings, list):
        raise InvalidInput("`findings` must be a list")
    findings = [_finding(raw, index, source) for index, raw in enumerate(raw_findings)]
    worked = _worked_issue(request, rows, source)

    filed = []
    groups = []
    from_source = 0
    own_group = False
    for row in rows:
        body = _row_body(row)
        identity = context_identity(body)
        sources = _int_refs(provenance_refs(body))
        if not sources:
            continue
        open_now = _is_open(row)
        from_source += source in sources
        held = _group_members(body)
        if held is not None:
            own_group = own_group or source in sources
            if open_now or source in sources:
                groups.append({"row": row, "members": held, "open": open_now})
            continue
        remainder = identity[0]
        if (remainder and open_now and source in sources) or (not remainder and (open_now or source in sources)):
            filed.append({"row": row, "identity": identity, "open": open_now})
    filed.sort(key=lambda candidate: (not candidate["open"], candidate["row"]["number"]))
    groups.sort(key=lambda candidate: (not candidate["open"], candidate["row"]["number"]))

    # Only actionable findings ask the listing, keyed by the identity their own
    # rendered body carries. Exact observation+location matches are one-to-one
    # before a line-shift match may reuse an issue.
    asking: dict[tuple[bool, object, str | None], int] = {}
    for i, finding in enumerate(findings):
        if "reason" not in finding:
            asking.setdefault(context_identity(finding["body"]), i)
    wanted = {i: key for key, i in asking.items()}
    asking_indexes = set(wanted)

    def open_or_reusable_closed(finding: dict, candidate: dict) -> bool:
        return candidate["open"] or finding["kind"] not in OWN_ISSUE_KINDS

    def exact(want: tuple[bool, object, str | None], finding: dict, candidate: dict) -> bool:
        got = candidate["identity"]
        if not open_or_reusable_closed(finding, candidate) or want[0] != got[0] or want[1] != got[1]:
            return False
        return want[0] or want[2] == got[2]

    def line_shifted(want: tuple[bool, object, str | None], finding: dict, candidate: dict) -> bool:
        got = candidate["identity"]
        if (
            not open_or_reusable_closed(finding, candidate)
            or want[0]
            or got[0]
            or want[1] != got[1]
            or not want[2]
            or not got[2]
            or want[2] == got[2]
        ):
            return False
        want_file, want_line = _location_file_line(want[2])
        got_file, got_line = _location_file_line(got[2])
        return (
            want_line is not None
            and got_line is not None
            and want_file == got_file
            and title_key(finding["title"]) == title_key(candidate["row"]["title"])
        )

    matched: dict[int, dict] = {}
    answered: set[int] = set()
    for matches in (exact, line_shifted):
        for i, want in wanted.items():
            if i in matched:
                continue
            for j, candidate in enumerate(filed):
                if j not in answered and matches(want, findings[i], candidate):
                    matched[i] = candidate["row"]
                    answered.add(j)
                    break
    for i, want in wanted.items():
        if i not in matched and findings[i]["kind"] not in OWN_ISSUE_KINDS:
            holder = next((group["row"] for group in groups if want[1:] in group["members"]), None)
            if holder is not None:
                matched[i] = holder

    # The limits, on what is left to create. A flaky test and a remainder keep
    # their own issue and take their slots first.
    creating = [i for i in sorted(wanted) if i not in matched]
    ordinary = [i for i in creating if findings[i]["kind"] not in OWN_ISSUE_KINDS]
    deferred: dict[int, str] = {}
    members: list[int] = []
    generation = int(worked is not None and bool(provenance_refs(_row_body(worked))))
    if generation >= GENERATION_LIMIT:
        deferred = dict.fromkeys(ordinary, "generation")
    elif from_source + len(creating) > RUN_FILE_LIMIT:
        free = max(RUN_FILE_LIMIT - from_source - (len(creating) - len(ordinary)), 0)
        if own_group or not free:
            deferred = dict.fromkeys(ordinary[free:], "run-limit")
        else:
            members = ordinary[free - 1:]

    result: dict = {"source": source, "create": [], "existing": [], "waived": [], "deferred": []}
    for i, finding in enumerate(findings):
        title = finding["title"]
        entry = {"kind": finding["kind"], "title": title}
        if "reason" in finding:
            entry.update(reason=finding["reason"], report=f"○ not filed — {title} ({finding['reason']})")
            result["waived"].append(entry)
        elif i not in asking_indexes:
            reason = "listed twice in this run"
            entry.update(reason=reason, report=f"○ not filed — {title} ({reason})")
            result["waived"].append(entry)
        elif i in matched:
            state = "open" if _is_open(matched[i]) else "closed"
            number = matched[i]["number"]
            entry.update(number=number, state=state, report=f"○ already filed #{number} — {title}")
            result["existing"].append(entry)
        elif i in deferred:
            where = f"{finding['location']}; " if finding["location"] else ""
            if finding["location"]:
                entry["location"] = finding["location"]
            entry.update(reason=deferred[i], report=f"○ deferred — {title} ({where}{LIMIT_REASONS[deferred[i]]})")
            result["deferred"].append(entry)
        elif i not in members:
            entry.update(body=finding["body"], labels=finding["labels"], report=f"✓ filed #{{number}} — {title}")
            result["create"].append(entry)
    if members:
        result["create"].append(_group([findings[i] for i in members], source))
    return result


# --- split --------------------------------------------------------------------


def _split_at(request: dict, allow_never: bool) -> str:
    value = request.get("split_at")
    allowed = SPLIT_SIZES + ((NEVER,) if allow_never else ())
    if not isinstance(value, str) or value not in allowed:
        raise InvalidInput("`split_at` must be one of: " + ", ".join(allowed))
    return value


def _body(request: dict, key: str = "body") -> str:
    value = request.get(key)
    if not isinstance(value, str):
        raise InvalidInput(f"`{key}` must be the issue body as a string")
    return value


def checklist_children(body: str) -> list[int]:
    children = section(body, "Children")
    numbers = [int(m.group(1)) for m in map(CHILD_ITEM_RE.match, (children or "").splitlines()) if m]
    return list(dict.fromkeys(numbers))


def checklist_child_rows(body: str) -> list[tuple[int, str]]:
    children = section(body, "Children")
    return [(int(m.group(1)), m.group(2)) for m in map(CHILD_LINE_RE.match, (children or "").splitlines()) if m]


def _planned_titles(request: dict) -> list[str]:
    raw = request.get("planned")
    if not isinstance(raw, list) or len(raw) < 2:
        raise InvalidInput("`planned` must list at least two child titles from the split plan, in order")
    titles = [_child_title({"title": item}, f"planned[{index}]") for index, item in enumerate(raw)]
    if len({title_key(title) for title in titles}) != len(titles):
        raise InvalidInput("`planned` must not repeat a child title")
    return titles


def split_gate(request: dict) -> dict:
    body = _body(request)
    split_at = _split_at(request, allow_never=True)
    normalized_now = request.get("normalized_this_run")
    if not isinstance(normalized_now, bool):
        raise InvalidInput("`normalized_this_run` must be true or false")
    states = request.get("children", [])
    if not isinstance(states, list) or not all(isinstance(row, dict) for row in states):
        raise InvalidInput("`children` must be a list of {number, state} objects")
    state_by_number: dict[int, object] = {}
    states_untrusted = False
    for row in states:
        number = row.get("number")
        state = row.get("state")
        if isinstance(number, bool) or not isinstance(number, int) or number < 1:
            states_untrusted = True
            continue
        if number in state_by_number and state_by_number[number] != state:
            states_untrusted = True
        state_by_number[number] = state
    closed = {number for number, state in state_by_number.items() if state == "CLOSED"}

    effort = EFFORT_RE.search(section(body, "Metadata") or "")
    band = effort.group(1) if effort else None
    plan = PLAN_MAP_RE.search(body)
    mapped = PLAN_CHILD_RE.findall(plan.group(1).rsplit("<!-- plan-dashboard:end -->", 1)[0]) if plan else []
    children = list(dict.fromkeys(checklist_children(body) + [int(n) for n in mapped]))
    open_children = children[:] if states_untrusted and children else [n for n in children if n not in closed]
    result = {"verdict": "skip", "band": band, "line": "", "children": children, "open_children": open_children}
    big = split_at != NEVER and band is not None and SIZES.index(band) >= SIZES.index(split_at)

    def skip(reason: str, shown: str = "") -> dict:
        result.update(reason=reason, line=f"○ Split: skipped ({shown})" if shown and big else "")
        return result

    if open_children:
        result.update(verdict="blocked", reason="children_open")
        return result
    if split_at == NEVER:
        return skip("never")
    if children or plan:
        return skip("already_split", "already split")
    if not big:
        return skip("below_size" if band else "no_band")
    if normalized_now or not NORMALIZED_RE.search(body):
        return skip("normalized_this_run", "normalized this run")
    if "(needs review)" in effort.group(2):
        return skip("low_confidence", f"Effort {band} is low-confidence")
    result.update(verdict="split", reason="size")
    return result


def child_contract(body: str) -> tuple[tuple[str, ...], str, frozenset[str]]:
    """The reusable part of a sub-issue, independent of its title: complete
    acceptance-criterion blocks, Constraints, and inherited dependencies."""
    return (
        tuple(checkbox_blocks(section(body, "Acceptance Criteria") or "")),
        section(body, "Constraints") or "",
        frozenset(dependency_refs(body)),
    )


def split_plan(request: dict, listing: list[dict] | None, parent: int) -> dict:
    rows = _fetched(listing)
    if "parent" not in request:
        raise Unavailable("no `parent` on stdin — the read piped before the request failed")
    parent_issue = request["parent"]
    if not isinstance(parent_issue, dict):
        raise InvalidInput("`parent` must be an object with the parent's `body`")
    split_at = _split_at(request, allow_never=False)
    body = _body(parent_issue)
    type_line = next((line.strip() for line in (section(body, "Type") or "").splitlines() if line.strip()), "")
    issue_type = CONFIDENCE_RE.sub("", type_line).strip().capitalize()
    if issue_type not in TYPE_FIELDS:
        raise InvalidInput("the parent's `## Type` is not Bug, Feature or Improvement")
    criteria_text = section(body, "Acceptance Criteria") or ""
    parent_criteria = checkbox_blocks(criteria_text)
    if not parent_criteria:
        raise InvalidInput("the parent has no acceptance criteria to hand to its sub-issues")
    metadata = section(body, "Metadata") or ""
    priority = next((line for line in metadata.splitlines() if line.startswith("**Priority:**")), None)
    if priority is None:
        raise InvalidInput("the parent's `## Metadata` has no `**Priority:**` line")
    named = next((line for line in metadata.splitlines() if line.startswith("**Labels:**")), "")
    named_labels = {name.strip() for name in CONFIDENCE_RE.sub("", named[len("**Labels:**"):]).split(",")}
    on_issue = parent_issue.get("labels", [])
    if not isinstance(on_issue, list):
        raise InvalidInput("`parent.labels` must be a list of label names")
    labels = [name for name in on_issue if isinstance(name, str) and name in named_labels and LABEL_RE.fullmatch(name)]

    raw_children = request.get("children")
    if not isinstance(raw_children, list) or len(raw_children) < 2:
        raise InvalidInput("`children` must list at least two sub-issues")

    # Every record that already belongs to this parent counts, whoever created
    # it. A noncanonical or conflicting parent marker is unsafe to ignore: it
    # would make the retry create a duplicate beside the child it could not read.
    part_rows = []
    for row in rows:
        row_body = _row_body(row)
        parents = set(hierarchy_refs(row_body))
        if str(parent) not in parents:
            continue
        lines = row_body.splitlines()
        if parents != {str(parent)} or not lines or lines[-1] != f"Part of #{parent}":
            raise Unavailable(f"existing issue #{row['number']} has a conflicting or noncanonical Part of marker — nothing rendered")
        part_rows.append((row, row_body))

    # The parent's own dependencies, as gi-deps.py reads them. Its sub-issues are not among them: a bound
    # parent depends on each, and a sub-issue that inherited that line would wait for itself. References stay
    # normalized text so an overlong number is never silently dropped or sent through int().
    own = {str(parent), *(str(n) for n in checklist_children(body)), *(str(row["number"]) for row, _ in part_rows)}
    depends = [ref for ref in dependency_refs(body) if ref not in own]
    depends = sorted(depends, key=lambda ref: (len(ref), ref))
    tail = f"Part of #{parent}"
    if depends:
        tail = "Depends on " + ", ".join(f"#{n}" for n in depends) + "\n\n" + tail

    claimed: set[int] = set()
    titles: set[str] = set()
    planned = []
    for index, raw in enumerate(raw_children):
        where = f"children[{index}]"
        if not isinstance(raw, dict):
            raise InvalidInput(f"{where} must be an object")
        title = _child_title(raw, where)
        if title_key(title) in titles:
            raise InvalidInput(f"{where}: two sub-issues share the title {title!r}")
        titles.add(title_key(title))
        effort = raw.get("effort")
        if effort not in SIZES or SIZES.index(effort) >= SIZES.index(split_at):
            raise InvalidInput(f"{where}: `effort` must be a size below {split_at}")
        claims = raw.get("criteria", [])
        if not isinstance(claims, list) or not all(
            isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= len(parent_criteria) for n in claims
        ):
            raise InvalidInput(f"{where}: `criteria` must list parent criterion numbers 1-{len(parent_criteria)}")
        added = raw.get("added_criteria", [])
        if not isinstance(added, list) or not (claims or added):
            raise InvalidInput(f"{where}: a sub-issue needs at least one acceptance criterion")
        claimed.update(claims)
        confidence = raw.get("confidence") if isinstance(raw.get("confidence"), dict) else {}
        rendered = render_body(
            type_line,
            _prose(raw, "description", where),
            [(label, _prose(raw, key, where)) for key, label in TYPE_FIELDS[issue_type]],
            [f"From #{parent}:"] + _prose(raw, "source_text", where).splitlines(),
            [parent_criteria[n - 1] for n in dict.fromkeys(claims)] + [_criterion(item, where) for item in added],
            [
                priority,
                f"**Effort:** {effort} {marker(confidence.get('effort'))}",
                f"**Labels:** {', '.join(labels) or 'none'} (high confidence)",
            ],
            tail,
            "\n".join(line.rstrip("\r") for line in (section(body, "Constraints") or "").split("\n")).strip("\n"),
        )
        planned.append({"title": title, "body": rendered, "contract": child_contract(rendered)})

    unclaimed = [f"AC{n}" for n in range(1, len(parent_criteria) + 1) if n not in claimed]
    if unclaimed:
        raise InvalidInput("no sub-issue claims parent criterion " + ", ".join(unclaimed))
    contracts = [item["contract"] for item in planned]
    if len(set(contracts)) != len(contracts):
        raise Unavailable("two planned sub-issues have the same contract — retry with distinct coverage")

    matched: dict[int, dict] = {}
    for row, row_body in part_rows:
        contract = child_contract(row_body)
        matches = [index for index, item in enumerate(planned) if item["contract"] == contract]
        number = row["number"]
        if not matches:
            raise Unavailable(f"existing child #{number} does not match the planned coverage — nothing rendered")
        index = matches[0]
        if index in matched:
            raise Unavailable(f"existing child #{number} makes the planned coverage ambiguous — nothing rendered")
        matched[index] = row

    children = []
    final_titles: set[str] = set()
    for index, item in enumerate(planned):
        row = matched.get(index)
        if row is not None:
            try:
                title = _child_title(row, f"existing issue #{row['number']}")
            except InvalidInput as exc:
                raise Unavailable(f"existing child #{row['number']} has an unsafe title — nothing rendered") from exc
            child = {"title": title, "verdict": "existing", "number": row["number"]}
        else:
            title = item["title"]
            child = {"title": title, "verdict": "create", "body": item["body"], "labels": labels}
        key = title_key(title)
        if key in final_titles:
            raise Unavailable("two planned or existing children share a title — nothing rendered")
        final_titles.add(key)
        children.append(child)
    return {
        "parent": parent,
        "children": children,
        "create": sum(child["verdict"] == "create" for child in children),
        "existing": sum(child["verdict"] == "existing" for child in children),
    }


def _bound_children(request: dict) -> list[tuple[int, str]]:
    raw = request.get("children")
    if not isinstance(raw, list) or len(raw) < 2:
        raise InvalidInput("`children` must list at least two sub-issues as {number, title}")
    children = []
    for index, child in enumerate(raw):
        if not isinstance(child, dict):
            raise InvalidInput(f"children[{index}] must be an object")
        where = f"children[{index}]"
        children.append((_number(child.get("number"), f"{where}.number"), _child_title(child, where)))
    numbers = [number for number, _ in children]
    if len(set(numbers)) != len(numbers):
        raise InvalidInput("`children` must not repeat a sub-issue number")
    if len({title_key(title) for _, title in children}) != len(children):
        raise InvalidInput("`children` must not repeat a sub-issue title")
    return children


def split_bind(request: dict) -> dict:
    body = _body(request)
    planned = _planned_titles(request)
    children = _bound_children(request)
    if len(children) != len(planned):
        raise InvalidInput("`children` must cover every planned child exactly once")
    for index, ((_, title), expected) in enumerate(zip(children, planned)):
        if title != expected:
            raise InvalidInput(f"children[{index}].title does not match the split plan")
    before = section(body, "Acceptance Criteria")
    if before is None:
        raise InvalidInput("the parent body has no `## Acceptance Criteria` section")
    listed = set(checklist_children(body))
    items = [f"- [ ] #{number} — {title}" for number, title in children if number not in listed]
    lines = body.rstrip("\n").split("\n")
    headings = [i for i, line, outside in markdown_lines("\n".join(lines)) if outside and SECTION_RE.match(line)]
    start = next((i for i in headings if SECTION_RE.match(lines[i]).group(1) == "Children"), None)
    if start is None:
        lines += ["", "## Children", ""] + items
    elif items:
        end = next((i for i in headings if i > start), len(lines))
        last = max((i for i in range(start, end) if CHILD_ITEM_RE.match(lines[i])), default=start)
        lines[last + 1 : last + 1] = items
    new_body = "\n".join(lines)
    depended = set(dependency_refs(new_body))
    missing = [number for number, _ in children if str(number) not in depended]
    if missing:
        new_body += "\n\nDepends on " + ", ".join(f"#{number}" for number in missing)
    new_body += "\n"
    if section(new_body, "Acceptance Criteria") != before:
        raise Unavailable("binding would change the parent's acceptance criteria — nothing rendered")
    return {"body": new_body, "children": [number for number, _ in children]}


def split_verify(request: dict) -> dict:
    before = section(_body(request, "before"), "Acceptance Criteria")
    if before is None:
        raise InvalidInput("`before` has no `## Acceptance Criteria` section")
    planned = _planned_titles(request)
    after = _body(request, "after")
    raw = request.get("children")
    if not isinstance(raw, list) or len(raw) < 2:
        raise InvalidInput("`children` must list at least two sub-issue numbers")
    children = [_number(number, f"children[{index}]") for index, number in enumerate(raw)]
    if len(set(children)) != len(children):
        raise InvalidInput("`children` must not repeat a sub-issue number")
    if len(children) != len(planned):
        raise InvalidInput("`children` must cover every planned child exactly once")
    reasons = []
    if section(after, "Acceptance Criteria") != before:
        reasons.append("the ## Acceptance Criteria section changed")
    rows = checklist_child_rows(after)
    listed = {number for number, _ in rows}
    readback = {}
    counts: dict[int, int] = {}
    for number, title in rows:
        readback.setdefault(number, title)
        counts[number] = counts.get(number, 0) + 1
    depended = set(dependency_refs(after))
    reasons += [f"## Children lists #{n} more than once" for n in sorted(counts) if counts[n] > 1]
    reasons += [f"## Children lists unexpected #{n}" for n in sorted(listed) if n not in children]
    reasons += [f"## Children does not list #{n}" for n in children if n not in listed]
    reasons += [
        f"## Children lists #{n} with a different title"
        for n, expected in zip(children, planned)
        if n in listed and readback.get(n) != expected
    ]
    reasons += [f"no Depends on line names #{n}" for n in children if str(n) not in depended]
    return {"verdict": "mismatch" if reasons else "bound", "reasons": reasons}


# --- inloop -------------------------------------------------------------------


def _repo_path(value: object, where: str) -> str:
    if isinstance(value, dict):
        value = value.get("file")
    if not isinstance(value, str) or not value.strip() or "\n" in value:
        raise InvalidInput(f"{where} must be a one-line path")
    path = value.strip()
    while path.startswith("./"):
        path = path[2:]
    return re.sub(r"/{2,}", "/", path)


def _in_loop_verdict(raw: object, index: int, changed: set[str]) -> str | None:
    """The first rule `raw` fails, or None when it may be fixed (budget and cycle aside)."""
    where = f"findings[{index}]"
    if not isinstance(raw, dict):
        raise InvalidInput(f"{where} must be an object")
    kind = raw.get("kind")
    if kind not in KINDS:
        raise InvalidInput(f"{where}: `kind` must be one of {', '.join(KINDS)}")
    category = raw.get("category")
    if category is not None and not isinstance(category, str):
        raise InvalidInput(f"{where}: `category` must be a string")
    tried = raw.get("tried", False)
    if not isinstance(tried, bool):
        raise InvalidInput(f"{where}: `tried` must be true or false")
    places = []
    if raw.get("location") is not None:
        places.append(raw["location"])
    extra = raw.get("locations", [])
    if not isinstance(extra, list):
        raise InvalidInput(f"{where}: `locations` must be a list")
    places.extend(extra)
    files = {_location_file_line(_repo_path(place, f"{where} location"))[0] for place in places}
    if kind not in IN_LOOP_KINDS:
        return "kind"
    if isinstance(category, str) and category.strip().casefold() in IN_LOOP_NEVER_CATEGORIES:
        return "category"
    if not files:
        return "no-location"
    if len(files) > 1:
        return "several-files"
    if next(iter(files)) not in changed:
        return "outside-diff"
    if tried:
        return "tried"
    return None


def in_loop(request: dict) -> dict:
    changed_raw = request.get("changed")
    if not isinstance(changed_raw, list):
        raise InvalidInput("`changed` must be a list of paths")
    changed = {_repo_path(path, "changed[]") for path in changed_raw}
    cycle_left = request.get("cycle_left")
    if not isinstance(cycle_left, bool):
        raise InvalidInput("`cycle_left` must be true or false")
    attempted = request.get("attempted", 0)
    if isinstance(attempted, bool) or not isinstance(attempted, int) or attempted < 0:
        raise InvalidInput("`attempted` must be a whole number")
    findings = request.get("findings")
    if not isinstance(findings, list):
        raise InvalidInput("`findings` must be a list")
    verdicts: list[dict] = []
    fix: list[int] = []
    for index, raw in enumerate(findings):
        reason = _in_loop_verdict(raw, index, changed)
        if reason is None and not cycle_left:
            reason = "no-cycle"
        if reason is None and attempted + len(fix) >= IN_LOOP_BUDGET:
            reason = "budget"
        if reason is None:
            fix.append(index)
            verdicts.append({"index": index, "verdict": "fix"})
        else:
            verdicts.append({"index": index, "verdict": "file", "reason": reason})
    return {"budget": IN_LOOP_BUDGET, "fix": fix, "verdicts": verdicts}


# --- CLI ----------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gi-spinoff.py",
        description=(
            "Read JSON on stdin; print the verdicts and conforming issue bodies for "
            "findings a run leaves unfixed (inloop, discovered) or for splitting an "
            "issue into sub-issues (split gate | plan | bind | verify)."
        ),
        epilog="Example: cat existing.json findings.json | python3 gi-spinoff.py discovered --source 87",
    )
    modes = parser.add_subparsers(dest="mode", required=True, metavar="{inloop,discovered,split}")
    modes.add_parser("inloop", help="fix in this run / file verdicts by the little-effort boundary")
    found = modes.add_parser(
        "discovered", help="create / already-filed / waived / deferred verdicts for unfixed findings"
    )
    found.add_argument(
        "--source", type=int, required=True, metavar="N", help="issue or PR where the findings were made"
    )
    split = modes.add_parser("split", help="split an issue into sub-issues")
    steps = split.add_subparsers(dest="step", required=True, metavar="{gate,plan,bind,verify}")
    steps.add_parser("gate", help="split | skip | blocked for one issue body")
    plan = steps.add_parser("plan", help="render the sub-issue bodies")
    plan.add_argument("--parent", type=int, required=True, metavar="N", help="the issue being split")
    steps.add_parser("bind", help="render the parent body with its Children checklist")
    steps.add_parser("verify", help="bound | mismatch for the parent body as re-read")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        request, listing = read_request()
        if args.mode == "inloop":
            result = in_loop(request)
        elif args.mode == "discovered":
            result = discovered(request, listing, _number(args.source, "--source"))
        elif args.step == "gate":
            result = split_gate(request)
        elif args.step == "plan":
            result = split_plan(request, listing, _number(args.parent, "--parent"))
        elif args.step == "bind":
            result = split_bind(request)
        else:
            result = split_verify(request)
    except InvalidInput as exc:
        print(f"✗ gi-spinoff: {exc}", file=sys.stderr)
        return 3
    except Unavailable as exc:
        print(f"⚠ gi-spinoff: {exc}", file=sys.stderr)
        return 4
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
