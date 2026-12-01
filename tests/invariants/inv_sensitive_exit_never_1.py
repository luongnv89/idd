#!/usr/bin/env python3
r"""INVARIANT (gi-sensitive): "This script never exits 1"; a malformed ledger is
exit 3 and an unanswerable one exit 4 (src/shared/scripts/gi-sensitive.py
module docstring, Exit codes).  A caller that sees an undocumented code has no
verdict to read.

Relied on at: gi-sensitive.py citation_holds, which refuses a cited line number
with more digits than the file's line count before calling int() (CPython
refuses to convert more than 4300 digits), and read_stdin, which turns JSON
nested too deeply to parse (RecursionError) into InvalidInput, exit 3.

STATUS: FIXED (regression test).  The ledger is written by the agent the gate
is judging.  This runs the real --adjudicate on a rebuttal citing
"README.md:<4301 nines>", and on "README.md:<4301 nines>-1", and requires exit
0 with verdict "stop" and the blocker left open; and --classify on 200,000
nested arrays, requiring exit 3.

Exit 0 = no input reaches exit 1 and no oversized citation closes a blocker.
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
        wrong = []
        for label, citation in (("'README.md:' + '9' * 4301", "README.md:" + "9" * 4301),
                                ("'README.md:' + '9' * 4301 + '-1'", "README.md:" + "9" * 4301 + "-1")):
            ledger = {
                "probes": [{"id": "p1", "assumption": "a", "phase": "pre", "command": "c",
                            "expect": "e", "falsified_if": "f", "result": "held"}],
                "replanned": False,
                "challenge": {"independent": True, "blockers": [{
                    "id": "b1", "claim": "x", "disposition": "rebutted", "rechallenge": None,
                    "rebuttal": {"reason": "see the file", "citation": citation}}]},
            }
            rc, out, err = cli("gi-sensitive", ["--adjudicate"], stdin=json.dumps(ledger).encode(), cwd=tmp)
            print("citation %s -> exit %d, stdout %r, stderr tail %r"
                  % (label, rc, out.strip(), last_line(err)[:90]))
            verdict = json.loads(out) if rc == 0 else {}
            if verdict.get("verdict") != "stop" or verdict.get("open_blockers") != ["b1"]:
                wrong.append(label)
        rc, out, err = cli("gi-sensitive", ["--classify"], stdin=b"[" * 200000 + b"]" * 200000)
        print("--classify on 200,000 nested arrays -> exit %d, stderr %r" % (rc, last_line(err)[:90]))
        if rc != 3:
            wrong.append("deep nesting")
        if wrong:
            print("COUNTEREXAMPLE: expected exit 0 with the blocker left open (exit 3 for deep "
                  "nesting), got otherwise for:", wrong)
            return 1
        print("FIXED: the script never exits 1, and an oversized line number leaves the blocker open")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
