#!/usr/bin/env python3
r"""INVARIANT: gi-issue.py answers hostile input with its documented exit code: 3 for a caller argument it
cannot use, 4 for gh output it cannot read, and a cache entry it cannot parse is a miss.
Exit 1 is never produced.

RULE: main() bounds the issue number to 1-18 decimal digits before int() (whose 4300-digit
limit raised ValueError); cache_path() turns a --repo that is not UTF-8 into exit 3;
fetch() catches ValueError and RecursionError from json.loads, not only JSONDecodeError;
read_cache() counts RecursionError as a miss.

STATUS: FIXED (regression test).

INPUTS: issue number of 5000 digits (fetch and --invalidate); gh stdout nested 200000
deep or a 5000-digit integer; a cache entry nested 200000 deep; --repo with byte 0xff.

CHECKS: each case exits exactly 3, 4 or 0 as listed, with no traceback.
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


def seeded_cache_miss():
    """Seed a cache entry, corrupt it to deep nesting, and read again: a miss, exit 0."""
    box = tempfile.mkdtemp(prefix="idd-inv-cache-")
    try:
        gh = json.dumps({"number": 12, "title": "t"}).encode()
        args = ["12", "--fields", "number,title", "--cache-dir", box]
        first = cli("gi-issue.py", args, gh)
        entries = [name for name in os.listdir(box) if name.startswith("issue-12-")]
        if first[0] != 0 or len(entries) != 1:
            print(f"VIOLATION: cache seed failed: exit {first[0]}, entries {entries}")
            return 1
        with open(os.path.join(box, entries[0]), "wb") as handle:
            handle.write(DEEP)
        code, out, err = cli("gi-issue.py", args, gh)
        ok = code == 0 and "Traceback" not in err and json.loads(out or "{}").get("cached") is False
        print(f"{'ok' if ok else 'VIOLATION'}: cache entry nested 200000 deep: exit {code} (want 0, cached false)")
        return 0 if ok else 1
    finally:
        shutil.rmtree(box, ignore_errors=True)


def main():
    good = json.dumps({"number": 12, "title": "t"}).encode()
    bad = judge("gi-issue.py", [
        ("issue number of 5000 digits", ["9" * 5000, "--fields", "number"], good, 3),
        ("issue number of 5000 digits, --invalidate", ["9" * 5000, "--invalidate"], good, 3),
        ("gh stdout nested 200000 deep", ["12", "--fields", "number", "--ttl", "0"], DEEP, 4),
        ("gh stdout a 5000-digit integer", ["12", "--fields", "number", "--ttl", "0"], BIG, 4),
        ("--repo with byte 0xff", ["12", "--fields", "number", "--repo", b"o/\xff"], good, 3),
    ])
    bad += seeded_cache_miss()
    if bad:
        print(f"COUNTEREXAMPLE: {bad} hostile input(s) left gi-issue.py's exit-code contract")
        return 1
    print("FIXED: gi-issue.py answers every hostile input with exit 3, 4 or a cache miss, never exit 1")
    return 0


if __name__ == "__main__":
    sys.exit(main())
