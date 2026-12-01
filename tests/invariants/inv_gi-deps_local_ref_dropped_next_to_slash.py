#!/usr/bin/env python3
r"""INVARIANT: every local "#N" on a "Depends on" / "Blocked by" line is reported;
only cross-repo "org/repo#N" tokens are ignored (module docstring lines 4-6;
docs/idd-methodology.md:217 "Multiple dependencies on one line are allowed").
The merge gate treats empty output with exit 0 as "no dependencies", so a
dropped reference fails OPEN.

RELIED ON AT: src/shared/scripts/gi-deps.py:27 CROSS_REPO_TOKEN_RE = \S+/\S+#\d+
(both runs greedy over ANY non-space character, so a comma-glued neighbour is
swallowed) and line 28 BARE_ISSUE_RE = (?<![\w/])#(\d+) (a "#N" right after "/"
is never local).

STATUS: COUNTEREXAMPLE (case 1 already known from the property-test pass, see
.../props/properties/suspect_8dc3de6_local_ref_glued_to_cross_repo.py; recorded
here in invariant-artifact form with two more members of the same family).
  1. "Depends on: acme/lib#15,#7"  -> []      expected [7]
  2. "Depends on #7,acme/lib#15"   -> []      expected [7]
  3. "Depends on #7/#8"            -> [7]     expected [7, 8]

CONSEQUENCE: /auto-pilot's Phase 5 dependency gate sees no (or fewer)
dependencies and may merge the PR before issue #7 / #8 is merged. Reachability:
a hand-written marker line that separates references with "," or "/" and no
space; exit status is 0, so nothing signals the loss.

Exit 0 = every local reference reported; exit 1 = counterexample reproduced.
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

CASES = [
    ("Depends on: acme/lib#15,#7", [7]),
    ("Depends on #7,acme/lib#15", [7]),
    ("Depends on #7/#8", [7, 8]),
]


def main():
    violations = 0
    for body, want in CASES:
        code, out, err = cli("gi-deps", [], body.encode())
        got = [int(line) for line in out.split()]
        flag = "ok" if got == want else "VIOLATION"
        print(f"{flag}: stdin {body!r} -> exit={code} numbers={got} (expected {want})")
        violations += got != want
    if violations:
        print(f"COUNTEREXAMPLE: {violations} of {len(CASES)} marker lines lost a local dependency "
              "with exit 0 -- the gate fails open")
        return 1
    print("holds for these probes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
