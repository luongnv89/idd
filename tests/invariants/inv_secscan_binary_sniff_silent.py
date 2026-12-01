#!/usr/bin/env python3
r"""INVARIANT (gi-secscan): an entry counted in "scanned" with no warning had its
content checked by the secret-value rule -- callers are told to treat exit 0 as
a pass when scanned is not 0 (src/shared/scripts/gi-secscan.py:58-60).

Relied on at: gi-secscan.py:1189-1191.  A NUL in the first 8192 bytes makes
_scan_stream return (True, None) without searching; scan() then counts the
entry as scanned, adds no warning, and the sources record says
decided_early: true with no reason.

STATUS: COUNTEREXAMPLE (the skip itself is a documented design choice, lines
201-204; what is not enforced is any signal to the caller).  A text file that
starts with one NUL byte and then holds a live AWS key id gets verdict clean,
exit 0, scanned 1, warnings [] -- the same key without the NUL blocks.  The
same applies to any UTF-16 text file.  A reviewed branch controls file content,
so this is an evasion the verdict gives no hint of.  Exit 1 = reproduced.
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
        key = b"AKIA" + b"A" * 16 + b"\n"
        out = {}
        for label, body in (("plain", key), ("NUL first", b"\0\n" + key),
                            ("UTF-16", ("AKIA" + "A" * 16 + "\n").encode("utf-16"))):
            with open(os.path.join(tmp, "notes.txt"), "wb") as fh:
                fh.write(body)
            rc, stdout, _ = cli("gi-secscan", ["--no-config", "--quiet", "notes.txt"], cwd=tmp)
            data = json.loads(stdout)
            out[label] = data
            print("%-10s exit %d verdict %-5s scanned %d warnings %r"
                  % (label, rc, data["verdict"], data["scanned"], data["warnings"]))
        silent = [k for k in ("NUL first", "UTF-16")
                  if out[k]["verdict"] == "clean" and out[k]["scanned"] == 1 and not out[k]["warnings"]]
        if out["plain"]["verdict"] == "block" and silent:
            print("COUNTEREXAMPLE: content never searched, yet counted as scanned and clean:", silent)
            return 1
        print("claim holds")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
