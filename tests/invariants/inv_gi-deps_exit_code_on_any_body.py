#!/usr/bin/env python3
r"""INVARIANT: gi-deps.py answers for every issue body: its exit status is 0 (parsed)
or 2 (usage); it never exits 1 with a traceback, a code a caller has no way to
tell from a real answer.

RELIED ON AT: src/shared/scripts/gi-deps.py dependency_refs, which keeps each
number as text (ASCII digits, leading zeros dropped) and never calls int() on
it: CPython refuses to convert a decimal string longer than 4300 digits
(sys.get_int_max_str_digits(), Python >= 3.11 and the 3.7-3.10 security
backports), raising ValueError.

STATUS: FIXED (regression test).  An issue body is attacker-controlled, and one
such line used to make the parser fail for the whole body, so the real
"Depends on #N" lines beside it went unreported too.  Input: "Depends on #12",
then "Depends on #" followed by 4301 digits ("9" * 4301).  This runs the real
CLI and requires exit 0 with "12" and then the long number on stdout: the
oversized reference is reported, never dropped, so the gate fails safe.

Exit 0 = the body is parsed with exit 0 and both references are printed.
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

def main():
    digits = "9" * 4301
    body = "Depends on #12\nDepends on #" + digits + "\n"
    code, out, err = cli("gi-deps", [], body.encode())
    print(f"stdin: 'Depends on #12' + newline + 'Depends on #' + '9' * {len(digits)}")
    print(f"exit={code} stdout={out.strip()[:40]!r}... ({len(out)} chars) stderr-last={last_line(err)[:120]!r}")
    if code != 0:
        print("COUNTEREXAMPLE: exit", code, "with a traceback; expected exit 0 and '12' on stdout")
        return 1
    if out.split() != ["12", digits]:
        print("COUNTEREXAMPLE: expected '12' and the 4301-digit number on stdout")
        return 1
    print("FIXED: any body parses with exit 0, and an oversized reference is reported, not dropped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
