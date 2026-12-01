#!/usr/bin/env python3
r"""INVARIANT (gi-secscan): exit status 1 means "scan completed, something
blocking" and nothing else -- every other failure is 2, 3 or 4
(src/shared/scripts/gi-secscan.py:126-141; the comment at 1071-1073 names the
hazard: an escaped ValueError "would ... exit 1 -- the code reserved for 'a
real secret was found'").

Relied on at: main(), gi-secscan.py:1759-1784, which catches only UsageError,
InvalidInput and Unavailable.

STATUS: COUNTEREXAMPLE.  Two inputs reachable from the documented CLI end in a
Python traceback, exit 1 and an empty stdout:
  1. --files-from with a path holding a NUL byte: os.lstat raises ValueError,
     _read_worktree (lines 1409-1414) catches OSError only.
  2. .idd.yml  security.max_file_size_mb: <4301 digits>: int() at line 698
     raises ValueError (CPython's int-string limit), not InvalidInput.
A caller that stops on exit 1 stops for a secret that does not exist; a caller
that parses stdout first gets nothing.  Exit 1 here = reproduced.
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
    bad = []
    try:
        with open(os.path.join(tmp, "t.txt"), "wb") as fh:
            fh.write(b"clean\n")
        with open(os.path.join(tmp, "big.yml"), "w") as fh:
            fh.write("security:\n  max_file_size_mb: " + "9" * 4301 + "\n")
        cases = (
            ("--files-from - with a NUL in a path",
             ["--no-config", "--quiet", "--files-from", "-"], b"a\0b\n"),
            ("security.max_file_size_mb with 4301 digits",
             ["--config", "big.yml", "--quiet", "t.txt"], b""),
        )
        for label, args, stdin in cases:
            rc, out, err = cli("gi-secscan", args, stdin=stdin, cwd=tmp)
            print("%-45s exit %d stdout %r stderr-tail %r" % (label, rc, out.strip(), last_line(err)[:90]))
            is_block = False
            if out.strip():
                try:
                    is_block = json.loads(out).get("verdict") == "block"
                except ValueError:
                    pass
            if rc == 1 and not is_block:
                bad.append(label)
        if bad:
            print("COUNTEREXAMPLE: exit 1 without a block verdict for:", bad)
            return 1
        print("claim holds")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
