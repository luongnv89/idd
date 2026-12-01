#!/usr/bin/env python3
r"""INVARIANT (gi-receipt): "This script never exits 1"
(src/shared/scripts/gi-receipt.py:59-60); a malformed --write record is exit 3.

Enforced in gi-receipt.py: write() catches RecursionError beside ValueError
at json.loads, so a record nested too deep to parse is exit 3 like any other
non-JSON stdin; verify() refuses a stored receipt that is nested too deep
("unreadable or not JSON", exit 0, verified false).

The test feeds --write 2,000 and 300,000 nested "[" (the deeper one raised
RecursionError on CPython 3.15) and asserts neither exits 1, then stores a
300,000-deep receipt under HEAD's name and asserts --verify answers exit 0
with verified false.  Exit 0 = no exit 1 seen; exit 1 = an exit 1 seen.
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
        repo, sha = make_repo(tmp)
        seen = {}
        for depth in (2000, 300000):
            rc, out, err = cli("gi-receipt", ["--write"], stdin=b"[" * depth, cwd=repo)
            seen[depth] = rc
            print("--write with %6d nested '[' -> exit %d  %s" % (depth, rc, last_line(err)[:90]))
        store = os.path.join(repo, ".git", "idd", "receipts")
        os.makedirs(store)
        with open(os.path.join(store, sha + ".json"), "wb") as fh:
            fh.write(b"[" * 300000)
        rc, out, err = cli("gi-receipt", ["--verify", sha], cwd=repo)
        seen["verify"] = rc
        print("--verify of a stored receipt nested 300000 deep -> exit %d  %s" % (rc, (out.strip() or last_line(err))[:90]))
        if rc == 0 and json.loads(out)["verified"] is not False:
            print("COUNTEREXAMPLE: a receipt nested too deep verified")
            return 1
        if 1 in seen.values():
            print("COUNTEREXAMPLE: exit 1 from a script documented never to exit 1")
            return 1
        print("FIXED: gi-receipt never exits 1 on nested input; exits seen:", seen)
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
