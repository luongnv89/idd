#!/usr/bin/env python3
r"""INVARIANT: gi-postmerge.py answers a PR record it cannot use with exit 4 ("a PR record that is
malformed"); exit 1 is never produced ("This script never exits 1").

RULE: fetch_pr() catches RecursionError from json.loads with ValueError, and refuses a
state, headRefName, headRefOid or baseRefName holding a NUL or a lone surrogate before
any of them reaches a git argument (which raised ValueError or UnicodeEncodeError).

STATUS: FIXED (regression test).

INPUTS: gh pr view stdout nested 200000 deep; headRefName or baseRefName holding a lone
surrogate (JSON escape backslash-ud800) or a NUL (backslash-u0000); all with --dry-run.

CHECKS: each case exits exactly 4 with no traceback.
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
    def record(head="fix/12-x", base="main"):
        return json.dumps({"state": "MERGED", "headRefName": head, "headRefOid": "a" * 40,
                           "baseRefName": base, "isCrossRepository": False}).encode()
    nul = chr(92) + "u0000"
    repo = git_repo()
    try:
        args = ["--pr", "12", "--dry-run"]
        bad = judge("gi-postmerge.py", [
            ("gh stdout nested 200000 deep", args, DEEP, 4, repo),
            ("headRefName with a lone surrogate", args, record(head="fix/" + "SUR").replace(b"SUR", SURROGATE.encode()), 4, repo),
            ("baseRefName with a lone surrogate", args, record(base="SUR").replace(b"SUR", SURROGATE.encode()), 4, repo),
            ("headRefName with a NUL", args, record(head="fix/" + "NUL").replace(b"NUL", nul.encode()), 4, repo),
        ])
    finally:
        shutil.rmtree(repo, ignore_errors=True)
    if bad:
        print(f"COUNTEREXAMPLE: {bad} hostile input(s) left gi-postmerge.py's exit-code contract")
        return 1
    print("FIXED: gi-postmerge.py answers an unreadable or unusable PR record with exit 4, never exit 1")
    return 0


if __name__ == "__main__":
    sys.exit(main())
