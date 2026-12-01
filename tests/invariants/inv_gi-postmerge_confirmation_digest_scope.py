#!/usr/bin/env python3
r"""INVARIANT: after the user confirmed a worktree removal (--remove-worktree
PATH=DIGEST), the forced removal deletes only what the user was shown. Any change
to the worktree's untracked/ignored entries since then -- a new file, or new
content in a file already listed -- makes the digest differ, and the removal is
refused; an unchanged worktree is removed.

RELIED ON AT: src/shared/scripts/gi-postmerge.py, file_digest() and
_fold_contents(): the digest covers the sorted names that "git status --porcelain
-z --untracked-files=all --ignored" lists AND what each listed entry holds (a
regular file's bytes, a symlink's target, a directory's tree); an entry that
cannot be read gives a digest no later run repeats. _remove_confirmed() compares
the fresh digest with the confirmed one before "git worktree remove --force".

STATUS: REGRESSION TEST (real git, real script, stub gh; temp sandbox).
  control A  new untracked file after confirmation            -> refused
  control B  new file inside an ignored directory              -> refused
  probe   C  an already-listed untracked file is REWRITTEN with new content
             after the confirmation (same name)                -> refused
  control D  nothing changes after the confirmation            -> removed
D pins that the digest is stable over unchanged content, so a refusal in A-C
comes from the change and not from a digest that never repeats.

Exit 0 = the rule holds; exit 1 = a changed worktree was removed, or an
unchanged one was refused.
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


def record_for(payload, path):
    for entry in payload["worktrees"]:
        if entry["path"] == path:
            return entry
    return {}


def scenario(first_file, change):
    box = Sandbox()
    try:
        box.write(box.wt, first_file, "junk the user agreed to lose\n")
        code, out, err = box.postmerge()
        shown = record_for(json.loads(out), box.wt)
        late = change(box)
        code2, out2, err2 = box.postmerge("--remove-worktree", f"{box.wt}={shown.get('digest', '')}")
        after = record_for(json.loads(out2), box.wt)
        return {"shown_files": shown.get("files"), "digest_shown": shown.get("digest"),
                "digest_at_removal": after.get("digest"), "action": after.get("action"),
                "changed_file": late,
                "changed_file_still_exists": os.path.exists(os.path.join(box.wt, late))}
    finally:
        box.close()


def add_file(name):
    def change(box):
        box.write(box.wt, name, "created after the user answered\n")
        return name
    return change


def rewrite(name):
    def change(box):
        box.write(box.wt, name, "IMPORTANT: saved here after the user answered\n")
        return name
    return change


def unchanged(name):
    def change(box):
        return name
    return change


def main():
    control_a = scenario("loose-a.txt", add_file("loose-b.txt"))
    control_b = scenario("cache/a.txt", add_file("cache/b.txt"))
    probe_c = scenario("notes.txt", rewrite("notes.txt"))
    control_d = scenario("scratch.txt", unchanged("scratch.txt"))
    print("control A (new untracked file)      :", json.dumps(control_a))
    print("control B (new file in ignored dir) :", json.dumps(control_b))
    print("probe   C (listed file rewritten)   :", json.dumps(probe_c))
    print("control D (nothing changed)         :", json.dumps(control_d))
    if control_a["action"] != "kept" or control_b["action"] != "kept":
        print("REGRESSION: a file that APPEARED after the confirmation was deleted")
        return 1
    if probe_c["action"] != "kept" or not probe_c["changed_file_still_exists"]:
        print("REGRESSION: content written into a listed file after the confirmation was "
              "deleted (expected: refused)")
        return 1
    if control_d["action"] != "removed" or control_d["changed_file_still_exists"]:
        print("REGRESSION: an unchanged, confirmed worktree was refused (the digest must repeat)")
        return 1
    print("FIXED: a new file or new content in a listed file refuses the confirmed removal; "
          "an unchanged worktree is removed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
