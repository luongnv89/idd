#!/usr/bin/env python3
r"""INVARIANT (gi-secscan): a secret-bearing file name blocks whatever its letter
case -- server.PEM is the same kind of file as server.pem, and on the
case-insensitive file systems macOS and Windows use, .ENV IS .env.

Enforced at: src/shared/scripts/gi-secscan.py build_rules, which compiles the
built-in SECRET_FILE_PATTERN inside a case-insensitive (?i:...) group.  Rule 2
does not back it up: no built-in value pattern matches a PEM private-key body.

This test writes a private key under each lower-case name and its upper-case
twin (server.PEM, prod.KEY, cert.PFX, ID_RSA, .ENV), scans each with
--no-config, and checks that every upper-case twin blocks as its lower-case
name does.  Exit 0 = the rule holds; exit 1 = a twin passed clean (regression).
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

KEY = b"-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA\n-----END RSA PRIVATE KEY-----\n"
PAIRS = (("server.pem", "server.PEM"), ("prod.key", "prod.KEY"), ("cert.pfx", "cert.PFX"),
         ("id_rsa", "ID_RSA"), (".env", ".ENV"))


def main():
    tmp = scratch()
    bad = []
    try:
        for lower, upper in PAIRS:
            row = []
            for name in (lower, upper):
                sub = tempfile.mkdtemp(dir=tmp)       # one dir per file: no case collision
                with open(os.path.join(sub, name), "wb") as fh:
                    fh.write(KEY)
                rc, out, err = cli("gi-secscan", ["--no-config", "--quiet", name], cwd=sub)
                row.append((name, rc, json.loads(out)["verdict"]))
            print("  %-12s exit %d %-6s | %-12s exit %d %s" % (row[0] + row[1]))
            if row[0][2] == "block" and row[1][2] != "block":
                bad.append(row[1][0])
        if bad:
            print("REGRESSION: clean verdict for secret-bearing file names", bad)
            return 1
        print("FIXED: a secret-bearing file name blocks in any letter case (%d name pairs)" % len(PAIRS))
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
