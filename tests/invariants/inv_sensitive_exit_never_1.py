#!/usr/bin/env python3
r"""INVARIANT (gi-sensitive): "This script never exits 1"; a malformed ledger is
exit 3 and an unanswerable one exit 4 (src/shared/scripts/gi-sensitive.py:
151-160).  A caller that sees an undocumented code has no verdict to read.

Relied on at: gi-sensitive.py:427-428 (int() on the cited line numbers) and
main() lines 555-563, which catch InvalidInput and OSError.  InvalidInput
subclasses ValueError (line 251), but a plain ValueError is not caught.

STATUS: COUNTEREXAMPLE.  A rebuttal citation "README.md:<4301 nines>" matches
LINE_CITATION (line 232 puts no bound on the digits); once the file is found,
int() exceeds CPython's 4300-digit limit: ValueError, traceback, exit 1, no
stdout.  The ledger is written by the agent the gate is judging.
Exit 1 = reproduced.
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
        with open(os.path.join(tmp, "README.md"), "w") as fh:
            fh.write("one\ntwo\n")
        ledger = {
            "probes": [{"id": "p1", "assumption": "a", "phase": "pre", "command": "c",
                        "expect": "e", "falsified_if": "f", "result": "held"}],
            "replanned": False,
            "challenge": {"independent": True, "blockers": [{
                "id": "b1", "claim": "x", "disposition": "rebutted", "rechallenge": None,
                "rebuttal": {"reason": "see the file", "citation": "README.md:" + "9" * 4301}}]},
        }
        rc, out, err = cli("gi-sensitive", ["--adjudicate"], stdin=json.dumps(ledger).encode(), cwd=tmp)
        print("citation 'README.md:' + '9' * 4301 -> exit %d, stdout %r, stderr tail %r"
              % (rc, out.strip(), last_line(err)[:90]))
        if rc == 1:
            print("COUNTEREXAMPLE: exit 1 from a script documented never to exit 1 (expected "
                  "exit 0 with the blocker left open)")
            return 1
        print("claim holds: exit", rc)
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
