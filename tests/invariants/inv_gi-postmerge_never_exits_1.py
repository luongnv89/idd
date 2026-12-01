#!/usr/bin/env python3
r"""INVARIANT: "This script never exits 1" (docstring line 94): every outcome is exit
0 (answered), 2, 3 or 4; a git or filesystem oddity degrades to exit 4.

RELIED ON AT: src/shared/scripts/gi-postmerge.py:144-150 -- git() runs
subprocess.run(..., text=True), which decodes git's stdout as strict UTF-8, and
catches only OSError. "git status --porcelain -z" (line 233) prints path bytes
verbatim, and a path is any byte string on Linux filesystems and in any git
index. file_digest() (279, 284) encodes with errors="surrogateescape", i.e. it
expects non-UTF-8 names -- but no such string can ever reach it, because the
strict decode in git() fails first.

STATUS: COUNTEREXAMPLE (real git, real script, stub gh; temp sandbox).
Minimal trace: the merged PR's branch is checked out in a linked worktree whose
index holds one path that is not valid UTF-8 (bytes 63 61 66 E9 2E 74 78 74,
"caf<E9>.txt" in Latin-1). The entry is staged with git update-index
--cacheinfo, so the trace also runs on filesystems that refuse such names
(APFS). On Linux an ordinary untracked file with that name should do the same
(same decode; not reproducible on this macOS host, so NOT reproduced here).
Then: gi-postmerge.py --pr 1
Observed: UnicodeDecodeError traceback, exit 1, no JSON.
Expected: exit 0 with the worktree kept as "dirty" (or exit 4).

CONSEQUENCE: the post-merge cleanup dies with the one exit code its contract
rules out; callers that branch on 0/3/4 have no rule for it, and the cleanup
(switching the main checkout to the updated base, pruning) never happens.
Because the crash is in a read-only probe, nothing is half-done.
Reachability: any worktree on the merged branch -- or the main worktree, which
busy_reason() also probes (line 447) -- containing a legacy-encoded file name.

Exit 0 = the script answered inside 0/2/3/4; exit 1 = counterexample reproduced.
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
        print("COUNTEREXAMPLE: exit", code, "-- the script documents that it never exits 1")
        return 1
    print("holds: answered inside 0/2/3/4")
    return 0


if __name__ == "__main__":
    sys.exit(main())
