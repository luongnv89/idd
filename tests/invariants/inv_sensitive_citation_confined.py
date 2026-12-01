#!/usr/bin/env python3
r"""INVARIANT (gi-sensitive): a path:line citation closes a blocker only when it
names "a file under the working directory that has that line"
(src/shared/scripts/gi-sensitive.py module docstring, --adjudicate rules);
tests/fixtures/sensitive-gate/citation-escapes-repo.json pins the "../" case.

Relied on at: gi-sensitive.py citation_holds, which rejects absolute paths,
".." parts and a symlink as the final component, then resolves the root and
the target and requires the resolved target to lie under the resolved root.

STATUS: FIXED (regression test).  A repository can commit a symlinked
directory, so without the resolve the cited line could live anywhere on the
host.  With link -> <a directory outside the work tree>, this runs the real
--adjudicate and requires verdict "stop" for both "../outside/f.txt:2" and
"link/f.txt:2", while the control "f.txt:2", a real file in the tree, still
closes the blocker ("proceed"): the root is resolved too, so a temp dir under
a symlinked /var (macOS) is not refused.

Exit 0 = only the in-tree file closes the blocker; exit 1 = otherwise.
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
        with open(os.path.join(repo, "f.txt"), "w") as fh:
            fh.write("one\ntwo\n")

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
        inside = run("f.txt:2")
        print("citation ../outside/f.txt:2 ->", json.dumps(dotdot, sort_keys=True))
        print("citation link/f.txt:2       ->", json.dumps(linked, sort_keys=True))
        print("citation f.txt:2 (control)  ->", json.dumps(inside, sort_keys=True))
        if inside["verdict"] != "proceed":
            print("setup failed: a real line of a file in the tree did not close the blocker")
            return 2
        if dotdot["verdict"] != "stop" or linked["verdict"] != "stop":
            print("COUNTEREXAMPLE: a file outside the working directory closed the blocker")
            return 1
        print("FIXED: a citation closes a blocker only on a file under the working directory")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
