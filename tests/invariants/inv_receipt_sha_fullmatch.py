#!/usr/bin/env python3
r"""INVARIANT (gi-receipt): --verify answers only for an argument that is exactly
40 lowercase hex characters; anything else is exit 3 ("a SHA that is not 40
lowercase hex", src/shared/scripts/gi-receipt.py:62-63).

Relied on at: gi-receipt.py:88 (SHA_RE = ^[0-9a-f]{40}$ used with .match at
lines 164, 200, 260, 305).  "$" also matches before a trailing newline -- the
sibling gi-config.py:137-139 uses fullmatch for exactly this reason.

STATUS: COUNTEREXAMPLE.  --verify "<sha40>\n" is accepted: exit 0, an answer
("absent"), and a store path with a newline inside the file name.  The same
regex accepts a newline-terminated tests.sha in the --write record (it is then
refused by git merge-base, so nothing wrong is stored).  Consequence: fails
closed (the caller reads "no receipt"), but the exit-3 contract is not what the
code enforces.  Exit 1 = reproduced.
"""

import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = os.environ.get("IDD_PROP_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "src", "shared", "scripts")


def load(name):
    """Import the real script (hyphenated file name) as a module."""
    path = os.path.join(SCRIPTS, name + ".py")
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cli(name, args, stdin=b"", cwd=None, env=None):
    """Run the real script as a subprocess; return (exit, stdout, stderr)."""
    e = dict(os.environ)
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    e.pop("IDD_AUTO_MODE", None)
    if env:
        e.update(env)
    p = subprocess.run(
        [sys.executable, "-B", os.path.join(SCRIPTS, name + ".py"), *args],
        input=stdin, capture_output=True, cwd=cwd, env=e,
    )
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def last_line(text):
    lines = text.strip().splitlines()
    return lines[-1] if lines else ""


def scratch():
    """A temp dir outside any git work tree (honours TMPDIR); callers remove it."""
    return tempfile.mkdtemp(prefix="idd-inv-")

def git(*args, cwd):
    return subprocess.run(
        ["git", "-c", "user.name=inv", "-c", "user.email=inv@example.invalid",
         "-c", "commit.gpgsign=false", "-c", "init.defaultBranch=work", *args],
        cwd=cwd, capture_output=True, text=True,
    )


def make_repo(tmp):
    repo = os.path.join(tmp, "repo")
    os.makedirs(repo)
    git("init", "-q", cwd=repo)
    with open(os.path.join(repo, "a.txt"), "w") as fh:
        fh.write("x\n")
    git("add", "-A", cwd=repo)
    if git("commit", "-q", "-m", "init", cwd=repo).returncode != 0:
        raise SystemExit(2)
    return repo, git("rev-parse", "HEAD", cwd=repo).stdout.strip()


def main():
    rec = load("gi-receipt")
    tmp = scratch()
    try:
        repo, sha = make_repo(tmp)
        arg = sha + "\n"
        rc, out, err = cli("gi-receipt", ["--verify", arg], cwd=repo)
        print("SHA_RE.match(sha40 + LF) ->", bool(rec.SHA_RE.match(arg)))
        print("--verify %r -> exit %d %s %s" % (arg, rc, out.strip().replace(tmp, "<tmp>"), last_line(err)))
        if rc == 0:
            print("COUNTEREXAMPLE: a 41-character argument was answered (expected exit 3)")
            return 1
        print("claim holds: exit", rc)
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
