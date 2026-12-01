#!/usr/bin/env python3
r"""INVARIANT (gi-criteria): "this script never stops on agent output" and "never
exits 1" (src/shared/scripts/gi-criteria.py:37-38, 46): whatever the judge
returns, the answer is exit 0 with that criterion unverified.

Relied on at: gi-criteria.py:74-83 (_unreadable recurses once per nesting level
of a pass row) and main() lines 222-235, which catch InvalidInput and OSError.

STATUS: COUNTEREXAMPLE.  A pass row whose evidence is a 1,500-deep nested list
(3 kB of brackets) parses, then _unreadable overflows Python's recursion limit:
RecursionError, traceback, exit 1, no stdout.  verdicts is agent output shaped
by an untrusted issue and diff, so the input is reachable; the result is a
crash where the contract promises a downgrade.  Exit 1 = reproduced.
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
    head = "a" * 40
    seen = {}
    for depth in (100, 1500):
        deep = "[" * depth + "]" * depth
        raw = ('{"head":"%s","criteria":["c"],"deferred":[],'
               '"verdicts":[{"n":1,"status":"pass","evidence":%s}]}' % (head, deep)).encode()
        rc, out, err = cli("gi-criteria", [], stdin=raw)
        seen[depth] = rc
        print("pass row, evidence nested %4d deep -> exit %d  %s" % (depth, rc, (out.strip() or last_line(err))[:110]))
    if seen[1500] not in (0, 3):
        print("COUNTEREXAMPLE: exit %d on judge output (documented: never 1, never stops)" % seen[1500])
        return 1
    print("claim holds:", seen)
    return 0


if __name__ == "__main__":
    sys.exit(main())
