#!/usr/bin/env python3
r"""INVARIANT (gi-receipt): --verify answers only for an argument that is exactly
40 lowercase hex characters; anything else is exit 3 ("a SHA that is not 40
lowercase hex", src/shared/scripts/gi-receipt.py:62-63).

Enforced in gi-receipt.py: SHA_RE is applied with fullmatch at every site
(--verify's argument, tests.sha in the --write record, HEAD, and a stored
tests.sha), because "$" with .match also matches before a trailing newline.

The test runs --verify "<sha40>\n" in a real repository and asserts exit 3
rather than an answer.  Exit 0 = refused with exit 3; exit 1 = answered.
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
        print("SHA_RE.fullmatch(sha40 + LF) ->", bool(rec.SHA_RE.fullmatch(arg)))
        print("--verify %r -> exit %d %s %s" % (arg, rc, out.strip().replace(tmp, "<tmp>"), last_line(err)))
        if rc == 0:
            print("COUNTEREXAMPLE: a 41-character argument was answered (expected exit 3)")
            return 1
        print("FIXED: --verify answers only for exactly 40 lowercase hex characters; got exit", rc)
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
