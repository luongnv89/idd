#!/usr/bin/env python3
r"""INVARIANT: gi-ci-wait.py answers hostile input with its documented exit code: 3 for a PR number it
cannot use, 4 for gh output it cannot read. Exit 1 is never produced.

RULE: main() bounds the PR number to 1-18 decimal digits (int() refuses more than 4300);
poll_once() catches ValueError and RecursionError from json.loads, not only
JSONDecodeError.

STATUS: FIXED (regression test).

INPUTS: PR number of 5000 digits; gh stdout nested 200000 deep or a 5000-digit integer.

CHECKS: each case exits exactly 3 or 4 as listed, with no traceback.
Exit 0 = every input gets its documented code; exit 1 = COUNTEREXAMPLE.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = os.environ.get("IDD_PROP_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "src", "shared", "scripts")
DEEP = b"[" * 200000
BIG = b"1" * 5000
SURROGATE = chr(92) + "ud800"


def last_line(text):
    lines = [line for line in text.strip().splitlines() if line.strip()]
    return lines[-1] if lines else ""


def cli(script, args, gh=None, cwd=None, timeout=30):
    """Run the real script with a stub gh that prints `gh` bytes; (exit, stdout, stderr)."""
    box = tempfile.mkdtemp(prefix="idd-inv-hostile-")
    try:
        bindir = os.path.join(box, "bin")
        os.mkdir(bindir)
        with open(os.path.join(box, "gh.out"), "wb") as handle:
            handle.write(gh if gh is not None else b"{}")
        stub = os.path.join(bindir, "gh")
        with open(stub, "w", encoding="utf-8") as handle:
            handle.write('#!/bin/sh\nexec cat "$(dirname "$0")/../gh.out"\n')
        os.chmod(stub, 0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith("IDD_")}
        env.update(PYTHONDONTWRITEBYTECODE="1", PATH=bindir + os.pathsep + os.environ.get("PATH", ""))
        try:
            proc = subprocess.run(
                [sys.executable, "-B", os.path.join(SCRIPTS, script), *args],
                capture_output=True, cwd=cwd or box, env=env, timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return "timeout", "", ""
        return (proc.returncode, proc.stdout.decode("utf-8", "replace"),
                proc.stderr.decode("utf-8", "replace"))
    finally:
        shutil.rmtree(box, ignore_errors=True)


def judge(script, cases):
    """cases: (label, args, gh bytes, expected exit[, cwd]). Returns the violation count."""
    bad = 0
    for label, args, gh, want, *rest in cases:
        code, out, err = cli(script, args, gh, *rest)
        ok = code == want and "Traceback" not in err
        print(f"{'ok' if ok else 'VIOLATION'}: {label}: exit {code} (want {want}); {last_line(err)[:100]!r}")
        bad += not ok
    return bad


def main():
    checks = json.dumps([{"name": "ci", "state": "SUCCESS", "bucket": "pass", "link": ""}]).encode()
    once = ["--once", "--quiet"]
    bad = judge("gi-ci-wait.py", [
        ("PR number of 5000 digits", ["9" * 5000, *once], checks, 3),
        ("gh stdout nested 200000 deep", ["12", *once], DEEP, 4),
        ("gh stdout a 5000-digit integer", ["12", *once], BIG, 4),
    ])
    if bad:
        print(f"COUNTEREXAMPLE: {bad} hostile input(s) left gi-ci-wait.py's exit-code contract")
        return 1
    print("FIXED: gi-ci-wait.py answers every hostile input with exit 3 or 4, never exit 1")
    return 0


if __name__ == "__main__":
    sys.exit(main())
