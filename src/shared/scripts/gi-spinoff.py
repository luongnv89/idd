#!/usr/bin/env python3
"""Render spin-off issues: findings a run leaves unfixed, and the parts of a split issue.

Two jobs share one body skeleton, so they share one script:

  discovered --source N   A resolve or review found problems it will not fix.
                          Decide, per finding, create / already filed / waived,
                          and render each new issue's conforming body, ending
                          in the provenance marker `Discovered in #N`.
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
  {"findings": [{"kind": "pre-existing" | "note" | "flaky-test" |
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

  A finding is already filed when an issue in the listing carries a
  `Discovered in` marker, is open or names this same N, and has its exact
  title (case and spacing aside) or its location in its Reporter Context. One
  issue answers for one finding of a request, matched by title and location,
  then by title, then by location: a re-run creates nothing, reworded or not,
  and two findings at one place in a request get an issue each. A lone new
  finding at a place that has an issue cannot be told from a reworded re-run:
  it is reported `already filed #N`, naming the issue it was folded into. In
  a request, the same title at the same location (or none) is one finding.
  A confidence that is absent or not `high` / `medium` renders `(needs review)`:
  no Type, criterion or Metadata value is ever rendered unmarked.
  `description`, the type fields and the criteria state intent (SPEC §1.2): a
  code location in one (`dir/file.ext:LINE`) is refused. What the agent saw in
  the code goes in `observation` and `location`, kept as Reporter Context.

split gate — request
  {"body": "<body as first fetched>", "split_at": "S".."XL" | "never",
   "normalized_this_run": false,
   "children": [{"number": 12, "state": "open"}]}        the children's states

  `blocked`: the body lists children (`## Children` checkboxes, or the `- #N`
  lines of a /plan-to-issues plan map) and one is not closed; no state given
  counts as open. `split`: the body was already normalized, its `**Effort:**`
  band is at or above `split_at` and not `(needs review)`, and it is neither a
  sub-issue (`Part of #N`) nor already split: no children, no plan map.
  Otherwise `skip`, with a `line` to print when the band alone met the size.

split plan — a sub-issue title lands on the parent's `## Children` line, so a
  title the dependency parser (gi-deps.py) would read a dependency from, or one
  carrying a `Part of #N` or `Discovered in #N` marker, is refused.
  Each sub-issue carries the parent's `## Constraints` section as it is written
  and one `Depends on` line for the issues the parent depends on (its own
  sub-issues aside), so the reporter's invariants and the merge order bind the
  PRs that do the work. `Part of #N` stays the last line.

Exit codes
  0  answered — read the verdict in the JSON. This script never exits 1.
  2  usage error.
  3  invalid input — a finding without criteria, a finding left unfiled
     without a reason (only a note or an out-of-scope finding may be), a code
     location in a finding's intent text, a parent criterion no sub-issue
     claims, a sub-issue title that reads as a marker, a listed issue whose
     body is neither text nor null, a value outside its set. Stop and fix the
     request; nothing was rendered.
  4  cannot complete — the `existing` listing was not fetched, the request
     after it is missing, or stdin is unreadable. Create nothing.

Authored at src/shared/scripts/gi-spinoff.py — do not edit installed copies;
edit the source and run ./scripts/build.sh.
"""

from __future__ import annotations

import argparse
import json
import re
import sys

NORMALIZED = "<!-- idd:normalized v1 -->"
NORMALIZED_RE = re.compile(r"<!--\s*(?:gitissue|idd):normalized\s+v\d+\s*-->")
SECTION_RE = re.compile(r"^## +(.+?)\s*$")
CHECKBOX_RE = re.compile(r"^\s*[-*] \[[ xX]\] \S")
CHILD_ITEM_RE = re.compile(r"^\s*[-*] \[[ xX]\] #(\d{1,18})\b")
PLAN_MAP_RE = re.compile(r"(?ms)^<!-- plan-dashboard:start -->\r?$(.*)")
PLAN_CHILD_RE = re.compile(r"(?m)^- #(\d{1,18})\b")
CONFIDENCE_RE = re.compile(r"\((?:high|medium) confidence\)|\(needs review\)")
# The marker grammar of the dependency parser (gi-deps.py): a marker word, then
# every bare local #N on that line; owner/repo#N is another repository's issue.
DEPENDS_RE = re.compile(r"(?i)\b(?:depends\s+on|blocked\s+by)\b")
DISCOVERED_RE = re.compile(r"(?i)\bdiscovered\s+in\b")
PART_OF_RE = re.compile(r"(?i)\bpart\s+of:?\s*#(\d+)")
CROSS_REPO_TOKEN_RE = re.compile(r"(?<![\w.#/-])[\w.-]+/[\w.-]+#\d+")
BARE_ISSUE_RE = re.compile(r"(?<![\w/])#(\d+)")
LOCATION_RE = re.compile(r"^>\s*Location:\s*`([^`]+)`\s*$")
EFFORT_RE = re.compile(r"^\*\*Effort:\*\*[ \t]*(XS|S|M|L|XL)\b(.*)$", re.MULTILINE)
LABEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._:/-]{0,49}")
# A code location: `dir/file.ext:LINE`, or a bare `file.ext:LINE` with a source or config extension. It
# never starts after `/`, `:`, `.`, `-` or a word character, so a URL's host, port and path stay out, and
# the extension starts with a letter, so a time, a ratio, an address or a version (`12:30`, `1.2.3:4`) does too.
CODE_EXT = "py|js|jsx|ts|tsx|go|rs|rb|java|kt|swift|c|h|cc|cpp|hpp|cs|php|sh|md|yml|yaml|json|toml|sql|html|css"
PATH_LINE_RE = re.compile(
    r"(?<![\w./:-])(?:/?(?:[\w.-]+/)+[\w.-]*\w\.[A-Za-z]\w*|[\w.-]*\w\.(?:" + CODE_EXT + r")):\d+\b"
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


class InvalidInput(Exception):
    """The request is wrong: exit 3, nothing rendered."""


class Unavailable(Exception):
    """The request cannot be answered safely: exit 4, nothing rendered."""


def marker(level: object) -> str:
    return CONFIDENCE.get(level if isinstance(level, str) else "", "(needs review)")


def section(body: str, heading: str) -> str | None:
    """The lines under `## heading`, up to the next `## ` heading, trailing
    blank lines dropped; None when the body has no such section. The first
    heading of that name wins. Lines end at a line feed only, so a carriage
    return stays part of its line and two sections compare byte for byte."""
    lines: list[str] | None = None
    for line in body.split("\n"):
        found = SECTION_RE.match(line)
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


def marker_refs(body: str, marker_re: re.Pattern[str]) -> set[int]:
    """Local issue numbers on the lines that carry the marker."""
    refs: set[int] = set()
    for line in body.splitlines():
        if marker_re.search(line):
            local = CROSS_REPO_TOKEN_RE.sub(" ", line)
            refs.update(int(n) for n in BARE_ISSUE_RE.findall(local) if len(n) <= 18)
    return refs


def part_of_refs(body: str) -> set[int]:
    return {int(n) for n in PART_OF_RE.findall(body) if len(n) <= 18}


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
    """Refuse text a marker reader would take a reference from: a Depends on / Blocked by or
    Discovered in line with a local #N (the grammar of gi-deps.py), or a Part of #N."""
    for line in value.splitlines():
        local = CROSS_REPO_TOKEN_RE.sub(" ", line)
        if PART_OF_RE.search(line) or (
            (DEPENDS_RE.search(line) or DISCOVERED_RE.search(line)) and BARE_ISSUE_RE.search(local)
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
    """`_prose` that states intent only: no code location (SPEC §1.2)."""
    value = _prose(obj, key, where)
    found = PATH_LINE_RE.search(value)
    if found:
        raise InvalidInput(
            f"{where}: `{key}` names a code location ({found.group(0)}) — state the behaviour wanted "
            "and keep the location in `observation` or `location`"
        )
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
        and isinstance(row.get("title"), str)
        for row in rows
    ):
        raise Unavailable("the listing of existing issues is not a list of {number, title, body, state} rows")
    return rows


def _fetched(listing: list[dict] | None) -> list[dict]:
    if listing is None:
        raise Unavailable("no `existing` listing on stdin — read the issues already filed first")
    return sorted(listing, key=lambda row: row["number"])


def _is_open(row: dict) -> bool:
    return str(row.get("state") or "").casefold() != "closed"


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
    context = _prose(raw, "observation", where).splitlines()
    if location:
        context.append(f"Location: `{location}`")
    finding["labels"] = labels
    finding["body"] = render_body(
        f"{issue_type} {marker(confidence.get('type'))}",
        _intent(raw, "description", where),
        [(label, _intent(raw, key, where)) for key, label in TYPE_FIELDS[issue_type]],
        context,
        [_criterion(item, where, _intent) for item in criteria],
        [
            f"**Priority:** {raw['priority']} {marker(confidence.get('priority'))}",
            f"**Effort:** {raw['effort']} {marker(confidence.get('effort'))}",
            f"**Labels:** {', '.join(labels)} (high confidence)",
        ],
        f"Discovered in #{source}",
    )
    return finding


def discovered(request: dict, listing: list[dict] | None, source: int) -> dict:
    rows = _fetched(listing)
    if "findings" not in request:
        raise Unavailable("no `findings` on stdin — the read piped before them failed")
    raw_findings = request["findings"]
    if not isinstance(raw_findings, list):
        raise InvalidInput("`findings` must be a list")
    findings = [_finding(raw, index, source) for index, raw in enumerate(raw_findings)]

    filed = []
    for row in rows:
        body = _row_body(row)
        sources = marker_refs(body, DISCOVERED_RE)
        if sources and (_is_open(row) or source in sources):
            locations = {m.group(1).strip() for m in map(LOCATION_RE.match, body.splitlines()) if m}
            filed.append((row, title_key(row["title"]), locations))

    # One finding per (title, location); the first of each asks the listing. A filed issue answers for one
    # finding only. Title and location together are matched first, then titles, then locations, so one
    # title at two places finds the issue of each and a reworded re-run still finds an issue per finding.
    keys = [(title_key(f["title"]), f["location"]) for f in findings]
    asking = [i for i, f in enumerate(findings) if "reason" not in f and keys.index(keys[i]) == i]
    matched: dict[int, dict] = {}
    answered: set[int] = set()
    for by_title, by_place in ((True, True), (True, False), (False, True)):
        for i in asking:
            for j, (row, key, locations) in enumerate(filed):
                same = (not by_title or key == keys[i][0]) and (not by_place or keys[i][1] in locations)
                if same and i not in matched and j not in answered:
                    matched[i] = row
                    answered.add(j)

    result: dict = {"source": source, "create": [], "existing": [], "waived": []}
    for i, finding in enumerate(findings):
        title = finding["title"]
        entry = {"kind": finding["kind"], "title": title}
        if "reason" in finding:
            entry.update(reason=finding["reason"], report=f"○ not filed — {title} ({finding['reason']})")
            result["waived"].append(entry)
        elif i not in asking:
            reason = "listed twice in this run"
            entry.update(reason=reason, report=f"○ not filed — {title} ({reason})")
            result["waived"].append(entry)
        elif i in matched:
            state = "open" if _is_open(matched[i]) else "closed"
            number = matched[i]["number"]
            entry.update(number=number, state=state, report=f"○ already filed #{number} — {title}")
            result["existing"].append(entry)
        else:
            entry.update(body=finding["body"], labels=finding["labels"], report=f"✓ filed #{{number}} — {title}")
            result["create"].append(entry)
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


def split_gate(request: dict) -> dict:
    body = _body(request)
    split_at = _split_at(request, allow_never=True)
    normalized_now = request.get("normalized_this_run")
    if not isinstance(normalized_now, bool):
        raise InvalidInput("`normalized_this_run` must be true or false")
    states = request.get("children", [])
    if not isinstance(states, list) or not all(isinstance(row, dict) for row in states):
        raise InvalidInput("`children` must be a list of {number, state} objects")
    closed = {
        row["number"]
        for row in states
        if isinstance(row.get("number"), int) and str(row.get("state") or "").casefold() == "closed"
    }

    effort = EFFORT_RE.search(section(body, "Metadata") or "")
    band = effort.group(1) if effort else None
    plan = PLAN_MAP_RE.search(body)
    mapped = PLAN_CHILD_RE.findall(plan.group(1).rsplit("<!-- plan-dashboard:end -->", 1)[0]) if plan else []
    children = list(dict.fromkeys(checklist_children(body) + [int(n) for n in mapped]))
    open_children = [n for n in children if n not in closed]
    result = {"verdict": "skip", "band": band, "line": "", "children": children, "open_children": open_children}
    big = split_at != NEVER and band is not None and SIZES.index(band) >= SIZES.index(split_at)

    def skip(reason: str, shown: str = "") -> dict:
        result.update(reason=reason, line=f"○ Split: skipped ({shown})" if shown and big else "")
        return result

    if split_at == NEVER:
        return skip("never")
    if open_children:
        result.update(verdict="blocked", reason="children_open")
        return result
    if children or plan:
        return skip("already_split", "already split")
    if not big:
        return skip("below_size" if band else "no_band")
    if part_of_refs(body):
        return skip("sub_issue", "is a sub-issue")
    if normalized_now or not NORMALIZED_RE.search(body):
        return skip("normalized_this_run", "normalized this run")
    if "(needs review)" in effort.group(2):
        return skip("low_confidence", f"Effort {band} is low-confidence")
    result.update(verdict="split", reason="size")
    return result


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
    parent_criteria = [line for line in criteria_text.split("\n") if CHECKBOX_RE.match(line)]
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
    bound = {title_key(row["title"]): row for row in reversed(rows) if parent in part_of_refs(_row_body(row))}
    # The parent's own dependencies, as gi-deps.py reads them. Its sub-issues are not among them: a bound
    # parent depends on each, and a sub-issue that inherited that line would wait for itself.
    own = {parent, *checklist_children(body), *(row["number"] for row in bound.values())}
    depends = sorted(marker_refs(body, DEPENDS_RE) - own)
    tail = f"Part of #{parent}"
    if depends:
        tail = "Depends on " + ", ".join(f"#{n}" for n in depends) + "\n\n" + tail
    claimed: set[int] = set()
    titles: set[str] = set()
    children = []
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
        match = bound.get(title_key(title))
        if match is not None:
            children.append({"title": title, "verdict": "existing", "number": match["number"]})
        else:
            children.append({"title": title, "verdict": "create", "body": rendered, "labels": labels})
    unclaimed = [f"AC{n}" for n in range(1, len(parent_criteria) + 1) if n not in claimed]
    if unclaimed:
        raise InvalidInput("no sub-issue claims parent criterion " + ", ".join(unclaimed))
    return {
        "parent": parent,
        "children": children,
        "create": sum(child["verdict"] == "create" for child in children),
        "existing": sum(child["verdict"] == "existing" for child in children),
    }


def _bound_children(request: dict) -> list[tuple[int, str]]:
    raw = request.get("children")
    if not isinstance(raw, list) or not raw:
        raise InvalidInput("`children` must list the sub-issues as {number, title}")
    children = []
    for index, child in enumerate(raw):
        if not isinstance(child, dict):
            raise InvalidInput(f"children[{index}] must be an object")
        where = f"children[{index}]"
        children.append((_number(child.get("number"), f"{where}.number"), _child_title(child, where)))
    return children


def split_bind(request: dict) -> dict:
    body = _body(request)
    children = _bound_children(request)
    before = section(body, "Acceptance Criteria")
    if before is None:
        raise InvalidInput("the parent body has no `## Acceptance Criteria` section")
    listed = set(checklist_children(body))
    items = [f"- [ ] #{number} — {title}" for number, title in children if number not in listed]
    lines = body.rstrip("\n").split("\n")
    headings = [i for i, line in enumerate(lines) if SECTION_RE.match(line)]
    start = next((i for i in headings if SECTION_RE.match(lines[i]).group(1) == "Children"), None)
    if start is None:
        lines += ["", "## Children", ""] + items
    elif items:
        end = next((i for i in headings if i > start), len(lines))
        last = max((i for i in range(start, end) if CHILD_ITEM_RE.match(lines[i])), default=start)
        lines[last + 1 : last + 1] = items
    new_body = "\n".join(lines)
    missing = [number for number, _ in children if number not in marker_refs(new_body, DEPENDS_RE)]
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
    after = _body(request, "after")
    raw = request.get("children")
    if not isinstance(raw, list) or not raw:
        raise InvalidInput("`children` must list the sub-issue numbers")
    children = [_number(number, f"children[{index}]") for index, number in enumerate(raw)]
    reasons = []
    if section(after, "Acceptance Criteria") != before:
        reasons.append("the ## Acceptance Criteria section changed")
    listed = set(checklist_children(after))
    depended = marker_refs(after, DEPENDS_RE)
    reasons += [f"## Children does not list #{n}" for n in children if n not in listed]
    reasons += [f"no Depends on line names #{n}" for n in children if n not in depended]
    return {"verdict": "mismatch" if reasons else "bound", "reasons": reasons}


# --- CLI ----------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gi-spinoff.py",
        description=(
            "Read JSON on stdin; print the verdicts and conforming issue bodies for "
            "findings a run leaves unfixed (discovered) or for splitting an issue "
            "into sub-issues (split gate | plan | bind | verify)."
        ),
        epilog="Example: cat existing.json findings.json | python3 gi-spinoff.py discovered --source 87",
    )
    modes = parser.add_subparsers(dest="mode", required=True, metavar="{discovered,split}")
    found = modes.add_parser("discovered", help="create / already-filed / waived verdicts for unfixed findings")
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
        if args.mode == "discovered":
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
