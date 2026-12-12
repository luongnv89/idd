#!/usr/bin/env python3
"""Parse local issue numbers from SPEC §2 dependency markers in an issue body.

Reads the issue body on stdin and prints one local issue number per line, in
first-appearance order, deduplicated. Cross-repo references (`org/repo#N`) MUST
be ignored per SPEC §2 — only issues in the current repository can gate a merge.
A reference glued to its neighbour still counts: `acme/lib#15,#7` reports 7,
and `#7/#8` reports 7 and 8. On a mixed line every Depends on / Blocked by,
Discovered in or Part of clause owns only the text up to the next marker, so a
provenance or hierarchy reference never becomes a merge gate. A number is
printed as written, without leading zeros, however long it is. Parsing takes
time linear in the body's length.

Exit codes
  0  parsed, for any body — including the normal case of a body with no
     dependency markers, which is not an error and prints nothing
  2  usage error (an unrecognized option). `python3` also returns 2 when the
     script path itself does not resolve, so a caller cannot distinguish the
     two — and must not: both mean nothing was parsed. Empty output is only
     "no dependencies" when the exit status is 0.

Authored at src/shared/scripts/gi-deps.py — do not edit installed copies; edit
the source and run ./scripts/build.sh.
"""

from __future__ import annotations

import argparse
import re
import sys
import unicodedata

CLAUSE_RE = re.compile(r"(?i)\b(?:depends\s+on|blocked\s+by|discovered\s+in|part\s+of)\b")
DEPENDENCY_CLAUSE_RE = re.compile(r"(?i)^(?:depends\s+on|blocked\s+by)\b")
# owner/repo#N, made of name characters only. It starts only where no name
# character, `/` or `#` precedes it, so each run of name characters is tried
# from one start at most and the scan stays linear in the line's length.
CROSS_REPO_TOKEN_RE = re.compile(r"(?<![\w.#/-])[\w.-]+/[\w.-]+#\d+")
# A local #N, with every /#M glued to it (#7/#8).
BARE_ISSUE_RE = re.compile(r"(?<![\w/])#\d+(?:/#\d+)*")


def dependency_segments(line: str) -> list[str]:
    """The text owned by Depends on / Blocked by clauses on one line.

    A mixed line is cut at every dependency, provenance or hierarchy marker, so
    a reference inside a Discovered in or Part of clause never becomes a merge
    gate. A line carrying one marker keeps the historical whole-line scan.
    """
    markers = list(CLAUSE_RE.finditer(line))
    if not markers:
        return []
    if len(markers) == 1:
        return [line] if DEPENDENCY_CLAUSE_RE.match(markers[0].group(0)) else []
    segments = []
    for index, marker in enumerate(markers):
        if DEPENDENCY_CLAUSE_RE.match(marker.group(0)):
            end = markers[index + 1].start() if index + 1 < len(markers) else len(line)
            segments.append(line[marker.start():end])
    return segments


def dependency_refs(body: str) -> list[str]:
    """Unique local issue numbers from Depends on / Blocked by clauses, as text:
    ASCII digits without leading zeros. Text, because int() refuses a number
    longer than 4300 digits, and such a reference must still be reported."""
    found: list[str] = []
    seen: set[str] = set()
    for line in body.splitlines():
        for segment in dependency_segments(line):
            local_segment = CROSS_REPO_TOKEN_RE.sub(" ", segment)
            for run in BARE_ISSUE_RE.finditer(local_segment):
                for digits in re.findall(r"\d+", run.group()):
                    ref = "".join(str(unicodedata.decimal(c)) for c in digits).lstrip("0") or "0"
                    if ref not in seen:
                        seen.add(ref)
                        found.append(ref)
    return found


def extract_dependency_issue_numbers(body: str) -> list[int]:
    """dependency_refs() as integers, for in-process callers."""
    return [int(ref) for ref in dependency_refs(body)]


def read_body() -> str:
    """Read the issue body from stdin, tolerating bytes that are not UTF-8.

    `sys.stdin.read()` raises UnicodeDecodeError — a ValueError, so no OSError
    handler catches it — on an issue body carrying, say, a cp1252 quote. That
    would exit 1 with a traceback: a code this script does not otherwise use, and
    one a caller has no way to tell from a real answer.
    Both the markers and the issue numbers this script looks for are ASCII, so
    decoding the raw bytes with `errors="replace"` finds every number a strict
    decode would have found and never fails.
    """
    buffer = getattr(sys.stdin, "buffer", None)
    if buffer is None:  # stdin replaced by a text-only stream (in-process use)
        return sys.stdin.read()
    return buffer.read().decode("utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gi-deps.py",
        description=(
            "Read an issue body on stdin; print each local dependency issue "
            "number on its own line. Cross-repo org/repo#N tokens are ignored."
        ),
        epilog="Example: printf '%s' \"$issue_body\" | python3 gi-deps.py",
    )
    parser.parse_args(argv)
    for ref in dependency_refs(read_body()):
        print(ref)
    return 0


if __name__ == "__main__":
    sys.exit(main())
