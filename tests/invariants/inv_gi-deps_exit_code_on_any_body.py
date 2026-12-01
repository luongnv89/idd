#!/usr/bin/env python3
r"""INVARIANT: gi-deps.py answers for every issue body: its exit status is 0 (parsed)
or 2 (usage); it never exits 1 with a traceback. read_body() exists precisely
for that: "That would exit 1 with a traceback: a code this script does not
otherwise use, and one a caller has no way to tell from a real answer" (lines
50-53).

RELIED ON AT: src/shared/scripts/gi-deps.py:40  number = int(match.group(1)).
CPython refuses to convert a decimal string longer than 4300 digits
(sys.get_int_max_str_digits(), Python >= 3.11 and the 3.7-3.10 security
backports), raising ValueError.

STATUS: COUNTEREXAMPLE.
Minimal input: "Depends on #" followed by 4301 digits ("9" * 4301).
Observed: ValueError: Exceeds the limit (4300 digits) for integer string
conversion, exit 1, no output.
Expected: exit 0 (the token is not a plausible issue number; ignore it or report
it), with every other dependency on the body still printed.

CONSEQUENCE: an issue body is attacker-controlled (anyone can file or edit an
issue on a public repository). One such line makes the parser fail for the whole
body, so real "Depends on #N" lines beside it are not reported either. What the
caller does with exit 1 decides the direction: a caller that "degrades" on any
non-zero exit re-parses by prose; one that only checks for output sees none.
Reachability: trivial for the issue author; 4.3 KB of digits fits in a body.

Exit 0 = the body is parsed with exit 0; exit 1 = counterexample reproduced.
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
    print(f"exit={code} stdout={out.strip()!r} stderr-last={last_line(err)[:120]!r}")
    if code != 0:
        print("COUNTEREXAMPLE: exit", code, "with a traceback; expected exit 0 and '12' on stdout")
        return 1
    print("holds for this probe")
    return 0


if __name__ == "__main__":
    sys.exit(main())
