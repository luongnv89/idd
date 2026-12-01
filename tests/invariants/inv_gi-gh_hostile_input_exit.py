#!/usr/bin/env python3
r"""INVARIANT: gi-gh.py, the gh boundary five scripts share, never turns gh output into exit 1 or a hang:
stdout that is not UTF-8 is "gh unavailable" (exit 4) in every consumer, and the
banner-tolerant parse_json() is linear in the size of the output.

RULE: run_gh() turns the UnicodeDecodeError of a non-UTF-8 gh output into the caller's
Unavailable (exit 4); parse_json() stops after a fixed number of failed candidate lines
(_MAX_CANDIDATES), so 200000 lines that each start with "[" no longer re-parse the rest
of the output once per line. A banner of up to three "["-led lines still parses.

STATUS: FIXED (regression test).

INPUTS: gh stdout b"\xff\xfe" through gi-issue, gi-backlog, gi-branch --from-issue, gi-ci-wait and
gi-postmerge --dry-run; gh stdout of 200000 lines "[x" through gi-backlog (timed out at
60 s before the fix); three "[mise]" banner lines before a JSON array.

CHECKS: every non-UTF-8 case exits exactly 4; the 200000-line case exits 4 within 20 s; the banner
case exits 0 with the array; no traceback anywhere.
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



def git_repo():
    """A throwaway one-commit repository to run from."""
    path = tempfile.mkdtemp(prefix="idd-inv-repo-")
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    for args in (["init", "-q", "-b", "main"], ["commit", "-q", "--allow-empty", "-m", "init"]):
        subprocess.run(["git", *args], cwd=path, env=env, check=True, capture_output=True)
    return path


def main():
    junk = b"\xff\xfe not utf-8"
    repo = git_repo()
    try:
        bad = 0
        for script, args in (
            ("gi-issue.py", ["12", "--fields", "number", "--ttl", "0"]),
            ("gi-backlog.py", ["--ttl", "0"]),
            ("gi-branch.py", ["12", "--from-issue", "--no-config"]),
            ("gi-ci-wait.py", ["12", "--once", "--quiet"]),
            ("gi-postmerge.py", ["--pr", "12", "--dry-run"]),
        ):
            bad += judge(script, [(f"{script}: gh stdout not UTF-8", args, junk, 4, repo)])
        bad += judge("gi-backlog.py", [
            ("gi-backlog.py: 200000 gh lines each starting with [", ["--ttl", "0"], b"[x\n" * 200000, 4, repo, 20),
        ])
        banner = b"[mise] a\n[mise] b\n[mise] c\n" + json.dumps([{"number": 7}]).encode()
        code, out, err = cli("gi-backlog.py", ["--ttl", "0", "--fields", "number"], banner, repo)
        try:
            rows = json.loads(out).get("issues")
        except ValueError:
            rows = None
        ok = code == 0 and rows == [{"number": 7}]
        print(f"{'ok' if ok else 'VIOLATION'}: three [-led banner lines before the array: exit {code}, issues {rows!r}")
        bad += not ok
    finally:
        shutil.rmtree(repo, ignore_errors=True)
    if bad:
        print(f"COUNTEREXAMPLE: {bad} gh output(s) left the exit-code contract or hung")
        return 1
    print("FIXED: non-UTF-8 gh output is exit 4 in every consumer, and parse_json stays linear")
    return 0


if __name__ == "__main__":
    sys.exit(main())
