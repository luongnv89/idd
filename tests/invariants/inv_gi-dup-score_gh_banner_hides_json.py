#!/usr/bin/env python3
r"""INVARIANT: leading non-JSON output on gh's stdout (a shell/tool banner) never
hides the JSON issue array that follows it -- "skipping leading non-JSON banner
lines ... Exit 4 stays reserved for output that still has no JSON"
(_parse_gh_json docstring).

RELIED ON AT: src/shared/scripts/gi-dup-score.py:520-533 (_parse_gh_json, used by
_gh_issue_list at 545) and its copy src/shared/scripts/gi-backlog.py:115-121
(used by fetch at 140). Both start parsing at the first line whose first
non-blank character is "{" or "[" -- and the test stripped[:1] in "{[" is also
true for a BLANK line, because the empty string is "in" every string.

STATUS: COUNTEREXAMPLE (already known from the property-test pass; recorded here
in invariant-artifact form; see .../props/properties/
suspect_7c66a77_bracket_or_blank_led_banner.py).
Minimal inputs (gh stdout), expected result [{"number": 7}] for each:
  1. '[mise] gh@2.97.0\n[{"number": 7}]\n'   banner that itself starts with "["
  2. '\nmise gh@2.97.0\n[{"number": 7}]\n'   blank line before a banner
Observed: gi-dup-score raises Unavailable("gh printed unparsable JSON ...") and
gi-backlog raises Unavailable likewise, i.e. exit 4, for both inputs.

CONSEQUENCE: the duplicate scorer and the shared backlog snapshot degrade (exit 4)
on a healthy backlog whenever the banner is bracket-led or preceded by a blank
line; the caller falls back to prose duplicate detection / a direct gh call. No
wrong data is produced (fails closed), but the fix it belongs to is incomplete.
Reachability: any shell wrapper that prints "[tool] ..." before gh's output.

Exit 0 = the array is recovered in every case; exit 1 = counterexample reproduced.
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
        print(f"COUNTEREXAMPLE: {violations} of {2 * len(CASES)} parses lost the array behind the banner")
        return 1
    print("holds: the array was recovered in every case")
    return 0


if __name__ == "__main__":
    sys.exit(main())
