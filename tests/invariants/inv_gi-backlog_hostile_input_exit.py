#!/usr/bin/env python3
r"""INVARIANT: gi-backlog.py answers hostile input with its documented exit code: 3 for a --repo it cannot
use, and a snapshot it cannot parse is "no snapshot" (--status) or a miss, never exit 1.

RULE: snapshot_path() turns a --repo that is not UTF-8 into InvalidInput (exit 3), for the CLI
and for load(), the API other scripts call; read_snapshot() counts RecursionError as a
bad snapshot, as it already did ValueError.

STATUS: FIXED (regression test).

INPUTS: --repo with byte 0xff (live fetch and --status); a snapshot nested 200000 deep read by
--status. The snapshot case is not in the sweep table: it was found while fixing row 19.

CHECKS: each case exits exactly as listed, with no traceback; --status on the deep snapshot
reports exists false.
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


def deep_snapshot_status():
    box = tempfile.mkdtemp(prefix="idd-inv-snap-")
    try:
        # The snapshot file for no --repo: sha256("")[:12].
        with open(os.path.join(box, "backlog-open-e3b0c44298fc.json"), "wb") as handle:
            handle.write(DEEP)
        code, out, err = cli("gi-backlog.py", ["--status", "--cache-dir", box])
        try:
            exists = json.loads(out).get("exists")
        except ValueError:
            exists = None
        ok = code == 0 and "Traceback" not in err and exists is False
        print(f"{'ok' if ok else 'VIOLATION'}: --status on a snapshot nested 200000 deep: exit {code} "
              f"(want 0, exists false); {last_line(err)[:100]!r}")
        return 0 if ok else 1
    finally:
        shutil.rmtree(box, ignore_errors=True)


def main():
    good = json.dumps([{"number": 1, "title": "t"}]).encode()
    bad = judge("gi-backlog.py", [
        ("--repo with byte 0xff", ["--ttl", "0", "--repo", b"o/\xff"], good, 3),
        ("--repo with byte 0xff, --status", ["--status", "--repo", b"o/\xff"], good, 3),
    ])
    bad += deep_snapshot_status()
    if bad:
        print(f"COUNTEREXAMPLE: {bad} hostile input(s) left gi-backlog.py's exit-code contract")
        return 1
    print("FIXED: gi-backlog.py answers a non-UTF-8 --repo with exit 3 and a too-deep snapshot as "
          "no snapshot, never exit 1")
    return 0


if __name__ == "__main__":
    sys.exit(main())
