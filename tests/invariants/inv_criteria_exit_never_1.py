#!/usr/bin/env python3
r"""INVARIANT (gi-criteria): "this script never stops on agent output" and "never
exits 1" (src/shared/scripts/gi-criteria.py:37-38, 46): whatever the judge
returns, the answer is exit 0 with that criterion unverified.

Enforced in gi-criteria.py: _unreadable walks a row with an explicit stack
instead of recursion, the ignored-row and unknown-status messages and render()
fall back to a placeholder when a value is nested too deep to print, and a
stdin too deep for json.loads is exit 3 like any other unparsable stdin.
verdicts is agent output shaped by an untrusted issue and diff, so the depth is
reachable.

The test sends a pass row whose evidence is a 100- and a 1,500-deep nested list
(the 1,500-deep one overflowed the recursion limit) and asserts the answer is
exit 0 or 3, never a traceback.  Exit 0 = held; exit 1 = another exit code.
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
    print("FIXED: gi-criteria answers judge output of any nesting depth without exiting 1:", seen)
    return 0


if __name__ == "__main__":
    sys.exit(main())
