#!/usr/bin/env python3
r"""INVARIANT (gi-secscan): an entry counted in "scanned" with no warning had its
content checked by the secret-value rule -- callers are told to treat exit 0 as
a pass when scanned is not 0 (src/shared/scripts/gi-secscan.py:58-60).

Enforced at: gi-secscan.py scan().  A NUL in the first 8192 bytes makes
_scan_stream stop without searching (the documented binary skip); scan() then
adds a `binary-unscanned` warning for that path, so the verdict is `warn`,
never a silent `clean`.

This test scans a live AWS key id three ways: plain, after one leading NUL, and
encoded as UTF-16.  It checks that the plain file blocks and that neither of the
others is reported clean, counted as scanned, with no warning.  A reviewed
branch controls file content, so a skip with no signal would be an evasion.
Exit 0 = the rule holds; exit 1 = a skip was silent (regression).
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
        if out["plain"]["verdict"] != "block" or silent:
            print("REGRESSION: content never searched, yet counted as scanned and clean:", silent)
            return 1
        print("FIXED: an entry whose content was not searched carries a warning")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
