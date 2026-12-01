#!/usr/bin/env python3
r"""INVARIANT (gi-branch, prefix mode "auto", built-in type map): for every issue
number, title and mapped type for which derive() returns at all,
  V1  the branch matches the repository branch grammar BRANCH_RE (valid == true);
  V2  len(branch) <= max_length (default 49, i.e. "under 50 characters");
  V3  branch == "<type-prefix>/<number>-<slug>", slug is non-empty, lowercase
      [a-z0-9] words joined by single hyphens, with no leading/trailing hyphen;
  V4  the reported "length" equals len(branch).
docs/naming-conventions.md: lowercase, hyphens, issue number, under 50 chars.

RELIED ON AT: src/shared/scripts/gi-branch.py:262-286 (slugify, truncate),
308-365 (derive); callers treat "valid: false under the standard auto prefix" as
a lane failure (src/skills/auto-pilot/references/phases/phase-2-resolve.md).

STATUS: UNRESOLVED for the universal claim (titles are arbitrary strings).
What IS proved, by complete enumeration with the real tables: every value of
DEFAULT_TYPE_MAP (9 entries) is one of BRANCH_RE's six prefixes (so the prefix
part of V1 cannot fail for a built-in type).
Bounded evidence for V1-V4: the REAL derive() on
  - every title over the alphabet {a, B, 1, space, -, /, e-acute} up to length 6
    (137257 titles), for 2 types x 2 numbers x 3 max lengths, and
  - 80000 seeded random titles up to 80 characters (ASCII, punctuation, CJK,
    combining and special-casing characters) with label prefixes.
No violation found. Why not proved: the property quantifies over all Unicode
strings; the regex pipeline (TITLE_LABEL_RE.sub, str.lower, re.sub, truncate)
was not encoded for a solver. Not covered: --type-map overrides (a mapped value
outside the six prefixes yields valid == false by construction) and custom
prefixes (refuted in inv_gi-branch_custom_prefix_invalid_ref.py).

Exit 0 = finite part proved and no violation in the samples (the universal claim
stays UNRESOLVED); exit 1 = a violating input.
"""

import importlib.util
import os
import subprocess
import sys

sys.dont_write_bytecode = True
ROOT = os.environ.get("IDD_PROP_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "src", "shared", "scripts")


def load(name):
    """Import the real script by path (no model of it is re-typed here)."""
    spec = importlib.util.spec_from_file_location(
        name.replace("-", "_"), os.path.join(SCRIPTS, name + ".py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def cli(name, args, stdin=b"", cwd=None, timeout=60, env=None):
    """Run the real script as its documented CLI; returns (exit, stdout, stderr)."""
    full_env = dict(os.environ if env is None else env)
    full_env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", os.path.join(SCRIPTS, name + ".py"), *args],
        input=stdin, capture_output=True, cwd=cwd, timeout=timeout, env=full_env,
    )
    return (
        proc.returncode,
        proc.stdout.decode("utf-8", "replace"),
        proc.stderr.decode("utf-8", "replace"),
    )


def last_line(text):
    lines = [line for line in text.strip().splitlines() if line.strip()]
    return lines[-1] if lines else ""

import itertools
import random
import re

br = load("gi-branch")
SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")


def check(number, title, issue_type, max_length):
    try:
        result = br.derive(number, title, issue_type, "auto", dict(br.DEFAULT_TYPE_MAP), max_length)
    except br.InvalidInput:
        return None
    branch, slug = result["branch"], result["slug"]
    head = f"{br.DEFAULT_TYPE_MAP[issue_type]}/{number}-"
    if not result["valid"] or not br.BRANCH_RE.match(branch):
        return "V1", result
    if len(branch) > max_length:
        return "V2", result
    if branch != head + slug or not SLUG_RE.match(slug):
        return "V3", result
    if result["length"] != len(branch):
        return "V4", result
    return None


def main():
    grammar_prefixes = set(br.BRANCH_RE.pattern.split("(")[1].split(")")[0].split("|"))
    outside = {k: v for k, v in br.DEFAULT_TYPE_MAP.items() if v not in grammar_prefixes}
    if outside:
        print("COUNTEREXAMPLE: built-in type(s) map outside the grammar:", outside)
        return 1
    print(f"PROVED (finite): all {len(br.DEFAULT_TYPE_MAP)} DEFAULT_TYPE_MAP values are in "
          f"BRANCH_RE's prefix set {sorted(grammar_prefixes)}")

    covered = 0
    alphabet = ["a", "B", "1", " ", "-", "/", chr(0xE9)]
    for length in range(0, 7):
        for letters in itertools.product(alphabet, repeat=length):
            title = "".join(letters)
            for issue_type, number, max_length in (("bug", 7, 49), ("feature", 123456, 16),
                                                   ("bug", 7, 8), ("feature", 123456, 49)):
                problem = check(number, title, issue_type, max_length)
                covered += 1
                if problem:
                    print("COUNTEREXAMPLE:", problem[0], repr(title), issue_type, number, max_length, problem[1])
                    return 1
    exhaustive = covered
    rng = random.Random(49)
    pool = list("abcXYZ019 -_/:.#!'\"()[]") + [chr(c) for c in (0xE9, 0x130, 0x212A, 0x2013, 0x6F22, 0x301, 0x1F600, 0xDF, 10, 9)]
    labels = ["", "", "Bug: ", "fix - ", "Fix ", "feat: ", "Test ", "docs" + chr(0x2013) + " ", "Chore:"]
    for _ in range(80000):
        title = rng.choice(labels) + "".join(rng.choice(pool) for _ in range(rng.randint(0, 80)))
        problem = check(rng.choice([0, 7, 42, 10**12]), title, rng.choice(list(br.DEFAULT_TYPE_MAP)),
                        rng.choice([49, 49, 49, 12, 20, 30, 100]))
        covered += 1
        if problem:
            print("COUNTEREXAMPLE:", problem[0], repr(title), problem[1])
            return 1
    print(f"UNRESOLVED (bounded evidence) for V1-V4: {exhaustive} exhaustive short-title cases "
          f"and {covered - exhaustive} random titles, 0 violations")
    return 0


if __name__ == "__main__":
    sys.exit(main())
