#!/usr/bin/env python3
r"""INVARIANT: leading non-JSON output on gh's stdout (a shell/tool banner) never
hides the JSON issue array that follows it. Exit 4 stays reserved for output
that still has no JSON.

RELIED ON AT: src/shared/scripts/gi-gh.py parse_json(), the one banner-tolerant
read both consumers bind as _parse_gh_json: gi-dup-score.py (_gh_issue_list)
and gi-backlog.py (fetch). It tries each line whose first non-blank character
is "{" or "[" (a blank line is not a candidate), and when the text from that
line on does not parse -- a banner such as "[mise] ..." -- it moves to the next
candidate; the first suffix that parses through to the end wins.

STATUS: REGRESSION TEST. Inputs (gh stdout), expected [{"number": 7}] from both
consumers for each:
  1. '[mise] gh@2.97.0\n[{"number": 7}]\n'   banner that itself starts with "["
  2. '\nmise gh@2.97.0\n[{"number": 7}]\n'   blank line before a banner
Checks: gi-dup-score._gh_issue_list and gi-backlog.fetch, each with gh stubbed
to print the input, return the array instead of raising Unavailable (exit 4).

Exit 0 = the array is recovered in every case; exit 1 = a parse lost it again.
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

import json
import types

dup = load("gi-dup-score")
backlog = load("gi-backlog")
WANT = [{"number": 7}]
CASES = [
    ("bracket-led banner", "[mise] gh@2.97.0\n" + json.dumps(WANT) + "\n"),
    ("blank line before a banner", "\nmise gh@2.97.0\n" + json.dumps(WANT) + "\n"),
]


def main():
    violations = 0
    for label, stdout in CASES:
        fake = lambda command, unavailable, _out=stdout: types.SimpleNamespace(
            returncode=0, stdout=_out, stderr="")
        dup._RUN_GH = fake
        backlog._RUN_GH = fake
        try:
            got_dup = dup._gh_issue_list(100, None, "number")
        except dup.Unavailable as exc:
            got_dup = f"Unavailable({exc})"
        try:
            got_backlog = backlog.fetch(100, None)
        except backlog.Unavailable as exc:
            got_backlog = f"Unavailable({exc})"
        print(f"{label}: gh stdout {stdout!r}")
        print(f"    gi-dup-score._gh_issue_list -> {got_dup!r}")
        print(f"    gi-backlog.fetch            -> {got_backlog!r}   (expected {WANT!r} from both)")
        violations += (got_dup != WANT) + (got_backlog != WANT)
    if violations:
        print(f"REGRESSION: {violations} of {2 * len(CASES)} parses lost the array behind the banner")
        return 1
    print("FIXED: a bracket-led or blank-line-led banner no longer hides gh's JSON array in "
          "gi-dup-score or gi-backlog")
    return 0


if __name__ == "__main__":
    sys.exit(main())
