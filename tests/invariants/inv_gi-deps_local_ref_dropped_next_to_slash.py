#!/usr/bin/env python3
r"""INVARIANT: every local "#N" on a "Depends on" / "Blocked by" line is reported;
only cross-repo "org/repo#N" tokens are ignored (gi-deps.py module docstring;
docs/idd-methodology.md "Multiple dependencies on one line are allowed").
The merge gate treats empty output with exit 0 as "no dependencies", so a
dropped reference would fail OPEN.

RELIED ON AT: src/shared/scripts/gi-deps.py CROSS_REPO_TOKEN_RE, which strips
only an owner/repo#N token made of name characters ([\w.-]) and never starts
right after a name character, "/" or "#", so a comma-glued neighbour is not
swallowed; and BARE_ISSUE_RE, which takes a local #N together with every /#M
glued to it.

STATUS: FIXED (regression test; case 1 first surfaced in the property-test
pass, suspect_8dc3de6_local_ref_glued_to_cross_repo.py).  This runs the real
CLI on each line and requires exactly the local numbers:
  1. "Depends on: acme/lib#15,#7"  -> [7]
  2. "Depends on #7,acme/lib#15"   -> [7]
  3. "Depends on #7/#8"            -> [7, 8]

Exit 0 = every local reference reported; exit 1 = one was dropped.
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
    print("FIXED: a local reference glued to its neighbour by ',' or '/' is still reported")
    return 0


if __name__ == "__main__":
    sys.exit(main())
