"""Bug #192 (fix 8dc3de6): a cross-repo reference on a dependency line was read wrongly.

SPEC section 2: on a "Depends on" / "Blocked by" line only bare local #N
references are dependencies; org/repo#N points at another repository and MUST
be ignored. Before the fix the auto-pilot gate (prose in phases.md) captured
the digits of acme/lib#15 as local issue 15, and the linter's I08 check stopped
reading the line at the first cross-repo token, losing every local reference
after it.

Properties, over dependency lines mixing local and cross-repo references in
any order with the usual separators:
- every local #N on a marker line is reported, once, in first-appearance order;
- no cross-repo number is ever reported, and lines without a marker report
  nothing;
- the dependency-gate parser (gi-deps.py, today's home of the parser this fix
  introduced as scripts/dependency_gate_parse.py) answers the same.

References are separated by whitespace here, as in every SPEC example.
"""

import re
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from proptest import load, prop, run, text  # noqa: E402

FIX = "8dc3de6"
FILES = ["scripts/idd-lint.py"]
# The fix's hunk no longer reverse-applies: the I08 check has since moved into
# its own function. This restores the pre-fix regex and the pre-fix loop there.
# scripts/dependency_gate_parse.py did not exist before the fix, and its
# successor gi-deps.py is left alone: there is no pre-fix parser to restore.
REVERT_SUBS = [
    (
        "scripts/idd-lint.py",
        'DEP_MARKER_RE = re.compile(r"(?i)\\b(?:depends on|blocked by)\\b")\n',
        'DEP_MARKER_RE = re.compile(r"\\b(?:depends on|blocked by):?\\s*(#\\d+(?:\\s*,\\s*#\\d+)*)", re.IGNORECASE)\n',
    ),
    (
        "scripts/idd-lint.py",
        """    deps: list[str] = []
    seen_dep: set[str] = set()
    for line in context.body.splitlines():
        if not DEP_MARKER_RE.search(line):
            continue
        local_segment = CROSS_REPO_TOKEN_RE.sub("", line)
        for match in BARE_ISSUE_RE.finditer(local_segment):
            ref = f"#{match.group(1)}"
            if ref not in seen_dep:
                seen_dep.add(ref)
                deps.append(ref)
""",
        """    deps: list[str] = []
    for m in DEP_MARKER_RE.finditer(context.body):
        deps.extend(re.findall(r"#\\d+", m.group(1)))
""",
    ),
]

lint = load("scripts/idd-lint.py")
deps = load("src/shared/scripts/gi-deps.py")

MARKERS = ["Depends on", "Blocked by", "depends on", "blocked by", "DEPENDS ON", "Blocked By"]
SLUG = string.ascii_lowercase + string.digits + "-"
FILLER = ["## Description", "Steps to reproduce the crash.", "See #9001 and acme/lib#9002 for background.",
          "- [ ] works on mobile", "Part of the Q3 cleanup.", ""]


def cross_repo(rnd, number):
    owner = text(rnd, SLUG, 1, 8).strip("-") or "acme"
    repo = text(rnd, SLUG + "._", 1, 8).strip("-._") or "lib"
    return f"{owner}/{repo}#{number}"


def dependency_line(rnd, numbers):
    """One marker line; returns (line, local numbers on it in order, cross-repo numbers on it)."""
    local, foreign, tokens = [], [], []
    for _ in range(rnd.randint(1, 6)):
        if rnd.random() < 0.5:
            n = rnd.choice(numbers["local"])
            local.append(n)
            tokens.append(f"#{n}")
        else:
            n = rnd.choice(numbers["foreign"])
            foreign.append(n)
            tokens.append(cross_repo(rnd, n))
    line = rnd.choice(["", "- ", "**", "This "]) + rnd.choice(MARKERS) + rnd.choice([" ", ": ", ":  "])
    for index, token in enumerate(tokens):
        if index:
            line += rnd.choice([", ", " and ", ", and ", " ", " + "])
        line += token
    return line + rnd.choice(["", ".", " (see above)"]), local, foreign


def issue_body(rnd):
    # Local and cross-repo numbers come from disjoint pools, so a reported
    # cross-repo number can only be the cross-repo token leaking through.
    pool = rnd.sample(range(1, 500), 12)
    numbers = {"local": pool[:6], "foreign": pool[6:]}
    lines, want, foreign = [], [], set()
    for _ in range(rnd.randint(1, 3)):
        lines.append(rnd.choice(FILLER))
        line, local, cross = dependency_line(rnd, numbers)
        lines.append(line)
        want += [n for n in local if n not in want]
        foreign.update(cross)
    lines.append(rnd.choice(FILLER))
    return "\n".join(lines), list(dict.fromkeys(want)), foreign


def linted_dependencies(body):
    findings = [f.message for f in lint.lint_issue(body) if f.code == "I08"]
    assert len(findings) <= 1, f"I08 reported {len(findings)} times for {body!r}"
    return [int(n) for n in re.findall(r"#(\d+)", findings[0])] if findings else []


@prop()
def lint_reports_every_local_dependency_once_and_in_order(rnd):
    body, want, _ = issue_body(rnd)
    got = linted_dependencies(body)
    assert got == want, f"I08 found {got!r}, want {want!r}, in {body!r}"


@prop()
def lint_never_reports_a_cross_repo_number(rnd):
    body, _, foreign = issue_body(rnd)
    leaked = sorted(set(linted_dependencies(body)) & foreign)
    assert not leaked, f"I08 reported cross-repo number(s) {leaked!r} as local dependencies in {body!r}"


@prop()
def a_line_without_a_marker_declares_no_dependency(rnd):
    body = "\n".join(
        rnd.choice(["See ", "Related to ", "Fixes ", "cc "]) + rnd.choice([f"#{rnd.randint(1, 500)}", cross_repo(rnd, rnd.randint(1, 500))])
        for _ in range(rnd.randint(1, 4))
    )
    assert linted_dependencies(body) == [], f"I08 found {linted_dependencies(body)!r} in a body with no marker: {body!r}"
    assert deps.extract_dependency_issue_numbers(body) == [], f"gate parser found dependencies without a marker: {body!r}"


@prop()
def the_gate_parser_agrees(rnd):
    body, want, foreign = issue_body(rnd)
    got = deps.extract_dependency_issue_numbers(body)
    assert got == want, f"gate parser found {got!r}, want {want!r}, in {body!r}"
    assert not set(got) & foreign, f"gate parser reported a cross-repo number in {body!r}"


run()
