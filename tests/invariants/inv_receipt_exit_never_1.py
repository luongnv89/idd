#!/usr/bin/env python3
r"""INVARIANT (gi-receipt): "This script never exits 1"
(src/shared/scripts/gi-receipt.py:59-60); a malformed --write record is exit 3.

Relied on at: gi-receipt.py:193-196 (json.loads guarded by "except ValueError")
and main() lines 355-371, which catch InvalidInput and CannotComplete only.

STATUS: COUNTEREXAMPLE (contrived input).  A record of 300,000 nested "["
makes json.loads raise RecursionError, which is not a ValueError: traceback,
exit 1.  2,000 levels are still exit 3 on this interpreter (CPython 3.15), so
the threshold is interpreter-dependent.  Reachability is low: the record is
built by the resolver itself.  The same input gives exit 1 from gi-sensitive,
gi-criteria and gi-ready, which share the pattern.  Exit 1 = reproduced.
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
    tmp = scratch()
    try:
        repo, _ = make_repo(tmp)
        seen = {}
        for depth in (2000, 300000):
            rc, out, err = cli("gi-receipt", ["--write"], stdin=b"[" * depth, cwd=repo)
            seen[depth] = rc
            print("--write with %6d nested '[' -> exit %d  %s" % (depth, rc, last_line(err)[:90]))
        if 1 in seen.values():
            print("COUNTEREXAMPLE: exit 1 from a script documented never to exit 1")
            return 1
        print("claim holds on this interpreter:", seen)
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
