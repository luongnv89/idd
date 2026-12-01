#!/usr/bin/env python3
r"""INVARIANT:
  D1  a PR that is not MERGED changes nothing: "does nothing unless state is
      MERGED" (docstring lines 17-18), "merged: false, ok: false, nothing touched";
  D2  --dry-run changes nothing: "runs nothing that changes state (no fetch
      either)" (lines 67-68) -- also together with --delete-remote and with a
      correct --remove-worktree PATH=DIGEST confirmation;
  D3  (real run, safety direction) a local head branch with a commit the PR never
      had is kept, and a worktree with untracked files is kept.

RELIED ON AT: src/shared/scripts/gi-postmerge.py:343-346 (early return),
371-373, 393-394, 421-423, 460-467, 478-479, 527-528, 551-552, 672-675 (every
dry_run guard), 513-526 (branch guard), 405-413 (worktree guard).

STATUS: UNRESOLVED. Bounded evidence only: the REAL script is run (real git,
stub gh, temp sandbox) in 5 repository scenarios x 5 invocations (state OPEN,
state CLOSED, --dry-run, --dry-run --delete-remote, --dry-run --remove-worktree
with the true digest); before and after each run a fingerprint is compared:
every ref of the clone and of the remote, the worktree list, the stash list,
each worktree's HEAD and porcelain status, FETCH_HEAD, and a content hash of
every working file. No change was observed, and D3 held in its two scenarios.
This is not a proof: git states are unbounded (rebases in progress, locked or
prunable worktrees, detached HEADs, fork PRs with colliding names were not all
exercised), and D1/D2 depend on reading every guard correctly.

Exit 0 = no state change observed (NOT a proof); exit 1 = a state change.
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

import hashlib


def fingerprint(box):
    parts = []
    for repo in (box.main, box.origin):
        parts.append(box.git(repo, "for-each-ref", "--format=%(refname) %(objectname)"))
    parts.append(box.git(box.main, "worktree", "list", "--porcelain"))
    parts.append(box.git(box.main, "stash", "list"))
    for tree in (box.main, box.wt):
        if not os.path.isdir(tree):
            parts.append(f"{tree}: absent")
            continue
        parts.append(box.git(tree, "symbolic-ref", "-q", "HEAD", check=False))
        parts.append(box.git(tree, "rev-parse", "HEAD"))
        parts.append(box.git(tree, "status", "--porcelain", "--untracked-files=all", "--ignored"))
        for folder, dirs, files in os.walk(tree):
            dirs[:] = sorted(d for d in dirs if d != ".git")
            for name in sorted(files):
                if name == ".git":
                    continue
                path = os.path.join(folder, name)
                with open(path, "rb") as handle:
                    parts.append(path + " " + hashlib.sha256(handle.read()).hexdigest())
    fetch_head = os.path.join(box.main, ".git", "FETCH_HEAD")
    if os.path.exists(fetch_head):
        with open(fetch_head, "rb") as handle:
            parts.append("FETCH_HEAD " + hashlib.sha256(handle.read()).hexdigest())
    else:
        parts.append("FETCH_HEAD absent")
    return "\n".join(parts)


def clean(box):
    pass


def untracked(box):
    box.write(box.wt, "loose.txt", "x\n")
    box.write(box.wt, "cache/a.txt", "x\n")


def main_on_head_dirty(box):
    box.git(box.main, "worktree", "remove", box.wt)
    box.git(box.main, "checkout", "-q", "feat/1-x")
    box.write(box.main, "README", "edited\n")
    box.write(box.main, "scratch.txt", "x\n")


def extra_commit(box):
    box.write(box.wt, "later.txt", "not in the PR\n")
    box.git(box.wt, "add", "-A")
    box.git(box.wt, "commit", "-q", "-m", "after the merge")


def fork_pr(box):
    with open(box.fixture, encoding="utf-8") as handle:
        record = json.load(handle)
    record["isCrossRepository"] = True
    box.fork = record


SCENARIOS = [("clean linked worktree", clean), ("untracked + ignored files", untracked),
             ("main checkout on the head branch, dirty", main_on_head_dirty),
             ("local head has an extra commit", extra_commit), ("fork PR", fork_pr)]


def set_state(box, state):
    box.set_pr(state)
    if getattr(box, "fork", None):
        record = dict(box.fork, state=state)
        with open(box.fixture, "w", encoding="utf-8") as handle:
            json.dump(record, handle)


def main():
    runs = 0
    for label, prepare in SCENARIOS:
        box = Sandbox()
        try:
            prepare(box)
            set_state(box, "MERGED")
            code, out, err = box.postmerge("--dry-run")
            digest = ""
            if code == 0:
                for entry in json.loads(out)["worktrees"]:
                    digest = entry.get("digest", digest)
            invocations = [("OPEN", []), ("CLOSED", []), ("MERGED", ["--dry-run"]),
                           ("MERGED", ["--dry-run", "--delete-remote"]),
                           ("MERGED", ["--dry-run", "--remove-worktree", f"{box.wt}={digest}"])]
            for state, args in invocations:
                set_state(box, state)
                before = fingerprint(box)
                code, out, err = box.postmerge(*args)
                after = fingerprint(box)
                runs += 1
                if code != 0:
                    print(f"unexpected exit {code} in '{label}' {state} {args}: {last_line(err)}")
                    return 2
                payload = json.loads(out)
                if state != "MERGED" and (payload["merged"] or payload["ok"]):
                    print(f"COUNTEREXAMPLE D1: '{label}' state {state} reported merged/ok")
                    return 1
                if before != after:
                    print(f"COUNTEREXAMPLE D1/D2: state changed in '{label}' with PR state {state}, args {args}")
                    for a, b in zip(before.splitlines(), after.splitlines()):
                        if a != b:
                            print("   before:", a, "\n   after :", b)
                    return 1
            if prepare is clean:
                # Sensitivity control: a real run on this scenario MUST move the fingerprint,
                # otherwise the comparison above would be blind.
                set_state(box, "MERGED")
                before = fingerprint(box)
                box.postmerge()
                runs += 1
                if fingerprint(box) == before:
                    print("harness problem: a real cleanup did not change the fingerprint")
                    return 2
            if prepare in (untracked, extra_commit):
                set_state(box, "MERGED")
                code, out, err = box.postmerge()
                payload = json.loads(out)
                runs += 1
                if prepare is untracked and (not os.path.exists(os.path.join(box.wt, "loose.txt"))
                                             or payload["worktrees"][0]["action"] != "kept"):
                    print("COUNTEREXAMPLE D3: a worktree with untracked files was removed")
                    return 1
                if prepare is extra_commit and (payload["local_branch"]["action"] != "kept" or not box.git(
                        box.main, "rev-parse", "--verify", "-q", "refs/heads/feat/1-x", check=False).strip()):
                    print("COUNTEREXAMPLE D3: a branch with a commit the PR never had was deleted", payload["local_branch"])
                    return 1
        finally:
            box.close()
    print(f"UNRESOLVED (bounded evidence): {len(SCENARIOS)} scenarios, {runs} runs of the real "
          "script, no state change for unmerged/dry-run, D3 guards held")
    return 0


if __name__ == "__main__":
    sys.exit(main())
