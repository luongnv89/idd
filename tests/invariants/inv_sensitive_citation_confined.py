#!/usr/bin/env python3
r"""INVARIANT (gi-sensitive): a path:line citation closes a blocker only when it
names "a file under the working directory that has that line"
(src/shared/scripts/gi-sensitive.py:142-145); tests/fixtures/sensitive-gate/
citation-escapes-repo.json pins the "../" case.

Relied on at: gi-sensitive.py:417-423.  The check rejects absolute paths, ".."
parts and a symlink as the FINAL component; it never resolves the path, so a
symlinked directory inside the tree is followed.

STATUS: COUNTEREXAMPLE.  With link -> <a directory outside the work tree>, the
citation "link/f.txt:2" holds and the only blocker closes: verdict "proceed".
The "../outside/f.txt:2" spelling of the same file is refused.  A repository
can commit such a symlink, so the cited line can live anywhere on the host.
Impact is bounded by what a citation proves in the first place (existence of a
line, not relevance).  Exit 1 = reproduced.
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

def main():
    tmp = scratch()
    try:
        repo = os.path.join(tmp, "repo")
        outside = os.path.join(tmp, "outside")
        os.makedirs(repo)
        os.makedirs(outside)
        with open(os.path.join(outside, "f.txt"), "w") as fh:
            fh.write("one\ntwo\n")
        os.symlink(outside, os.path.join(repo, "link"))

        def run(citation):
            ledger = {
                "probes": [{"id": "p1", "assumption": "a", "phase": "pre", "command": "c",
                            "expect": "e", "falsified_if": "f", "result": "held"}],
                "replanned": False,
                "challenge": {"independent": True, "blockers": [{
                    "id": "b1", "claim": "x", "disposition": "rebutted", "rechallenge": None,
                    "rebuttal": {"reason": "covered elsewhere", "citation": citation}}]},
            }
            rc, out, err = cli("gi-sensitive", ["--adjudicate"], stdin=json.dumps(ledger).encode(), cwd=repo)
            return json.loads(out)

        dotdot = run("../outside/f.txt:2")
        linked = run("link/f.txt:2")
        print("citation ../outside/f.txt:2 ->", json.dumps(dotdot, sort_keys=True))
        print("citation link/f.txt:2       ->", json.dumps(linked, sort_keys=True))
        if dotdot["verdict"] == "stop" and linked["verdict"] == "proceed":
            print("COUNTEREXAMPLE: a file outside the working directory closed the blocker")
            return 1
        print("claim holds")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
