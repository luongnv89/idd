#!/usr/bin/env python3
r"""INVARIANT: gi-postmerge.py never exits 1: every outcome is exit 0
(answered), 2, 3 or 4, and a git or filesystem oddity degrades to exit 4 or is
reported in the JSON answer.

RELIED ON AT: src/shared/scripts/gi-postmerge.py, git(). "git status --porcelain
-z" prints path bytes verbatim, and a path is any byte string in a git index or
on a Linux filesystem. git() decodes git's output with errors="surrogateescape",
so such a name reaches busy_reason() and file_digest() intact (both encode it
back the same way) instead of raising UnicodeDecodeError out of a strict decode.

STATUS: REGRESSION TEST (real git, real script, stub gh; temp sandbox).
Input: the merged PR's branch is checked out in a linked worktree whose index
holds one path that is not valid UTF-8 (bytes 63 61 66 E9 2E 74 78 74,
"caf<E9>.txt" in Latin-1), staged with git update-index --cacheinfo so the
trace also runs on filesystems that refuse such names (APFS).
Then: gi-postmerge.py --pr 1
Checks: the script answers with exit 0 and one JSON object, and keeps that
worktree as "dirty" (it holds a tracked change), so the rest of the cleanup
still runs.
Second input: --pr with 5000 digits, past Python's integer-string limit. main()
accepts at most 18 digits, so this is exit 3 (invalid input), not a ValueError
out of int().

Exit 0 = the rule holds; exit 1 = the script exited 1 again (or answered
without keeping the dirty worktree).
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
import shutil
import tempfile


class Sandbox:
    """A throwaway origin + main clone + linked worktree, and a stub gh on PATH.

    Nothing here touches the audited repository or the network: git works on
    temp directories only and gh is a three-line shell script printing a fixture.
    """

    def __init__(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="inv-postmerge-"))
        self.env = dict(os.environ)
        self.env.update({
            "HOME": self.root, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
            "GIT_TERMINAL_PROMPT": "0", "PYTHONDONTWRITEBYTECODE": "1",
        })
        bindir = os.path.join(self.root, "bin")
        os.mkdir(bindir)
        self.fixture = os.path.join(self.root, "pr.json")
        stub = os.path.join(bindir, "gh")
        with open(stub, "w", encoding="utf-8") as handle:
            handle.write("#!/bin/sh\ncat '" + self.fixture + "'\n")
        os.chmod(stub, 0o755)
        self.env["PATH"] = bindir + os.pathsep + self.env["PATH"]
        self.origin = os.path.join(self.root, "origin.git")
        self.main = os.path.join(self.root, "main")
        self.wt = os.path.join(self.root, "wt")
        self.git(self.root, "init", "-q", "--bare", "-b", "main", self.origin)
        self.git(self.root, "init", "-q", "-b", "main", self.main)
        self.write(self.main, ".gitignore", "cache/\n")
        self.write(self.main, "README", "base\n")
        self.git(self.main, "add", "-A")
        self.git(self.main, "commit", "-q", "-m", "base")
        self.git(self.main, "remote", "add", "origin", self.origin)
        self.git(self.main, "push", "-q", "origin", "main")
        self.git(self.main, "worktree", "add", "-q", "-b", "feat/1-x", self.wt)
        self.write(self.wt, "feature.txt", "work\n")
        self.git(self.wt, "add", "-A")
        self.git(self.wt, "commit", "-q", "-m", "feature")
        self.git(self.wt, "push", "-q", "origin", "feat/1-x")
        self.head = self.git(self.wt, "rev-parse", "HEAD").strip()
        # "merge" the PR on the remote: fast-forward origin/main to the feature head
        self.git(self.wt, "push", "-q", "origin", "feat/1-x:main")
        self.set_pr("MERGED")

    def git(self, cwd, *args, check=True):
        proc = subprocess.run(["git", *args], cwd=cwd, env=self.env, capture_output=True)
        if check and proc.returncode != 0:
            raise RuntimeError(f"git {args} failed: {proc.stderr.decode('utf-8', 'replace')}")
        return proc.stdout.decode("utf-8", "replace")

    def write(self, base, relative, text):
        path = os.path.join(base, relative)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def set_pr(self, state):
        with open(self.fixture, "w", encoding="utf-8") as handle:
            json.dump({"state": state, "headRefName": "feat/1-x", "headRefOid": self.head,
                       "baseRefName": "main", "isCrossRepository": False}, handle)

    def postmerge(self, *args):
        return cli("gi-postmerge", ["--pr", "1", *args], cwd=self.main, env=self.env)

    def close(self):
        shutil.rmtree(self.root, ignore_errors=True)


def main():
    box = Sandbox()
    try:
        blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=box.wt, env=box.env,
                              input=b"x\n", capture_output=True).stdout.strip()
        name = b"caf\xe9.txt"
        proc = subprocess.run([b"git", b"update-index", b"--add", b"--cacheinfo",
                               b"100644," + blob + b"," + name], cwd=box.wt, env=box.env,
                              capture_output=True)
        if proc.returncode != 0:
            print("harness problem: could not stage the path:", proc.stderr.decode("utf-8", "replace"))
            return 2
        raw = subprocess.run(["git", "status", "--porcelain", "-z"], cwd=box.wt, env=box.env,
                             capture_output=True).stdout
        code, out, err = box.postmerge()
    finally:
        box.close()
    print("git status --porcelain -z in the worktree (raw bytes):", raw)
    print(f"gi-postmerge.py --pr 1: exit={code} stdout={out.strip()[:200]!r}")
    print(f"    stderr-last={last_line(err)!r}")
    if code not in (0, 2, 3, 4):
        print("REGRESSION: exit", code, "-- the script documents that it never exits 1")
        return 1
    kept = [w for w in json.loads(out)["worktrees"] if w.get("reason") == "dirty"] if code == 0 else []
    if code != 0 or len(kept) != 1 or kept[0]["action"] != "kept":
        print("REGRESSION: expected exit 0 with the worktree kept as dirty")
        return 1
    code, out, err = cli("gi-postmerge", ["--pr", "9" * 5000])
    print(f"gi-postmerge.py --pr <5000 digits>: exit={code} stderr-last={last_line(err)[:120]!r}")
    if code != 3:
        print("REGRESSION: an over-long --pr must be exit 3")
        return 1
    print("FIXED: a non-UTF-8 path is read losslessly (exit 0, dirty worktree kept) "
          "and an over-long --pr is exit 3")
    return 0


if __name__ == "__main__":
    sys.exit(main())
