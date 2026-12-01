#!/usr/bin/env python3
r"""INVARIANT (gi-secscan): a secret that straddles the cut of an over-long line is
always found ("a key whose prefix straddles the cut is still matched ... Any
real key prefix is far shorter", src/shared/scripts/gi-secscan.py:206-210).

Enforced at: gi-secscan.py _scan_stream.  Only the built-in pattern, whose
matches are short, is scanned in trimmed windows (the fixed overlap that
inv_secscan_window_coverage.smt2 proves sufficient for spans of up to
_LINE_OVERLAP + 1 bytes).  Once an operator's extra_secret_value_pattern is in
effect a match can be any length, so each line is searched whole.

This test uses an extra pattern for a three-segment JWT and a 6081-byte token
(36-byte header, 6000-byte payload, 43-byte signature) in a line longer than
the 1 MiB buffer, placed once well inside the first window and once starting
972 bytes before the point where a windowed scan would cut.  It checks that
both placements block.  Exit 0 = the rule holds; exit 1 = regression.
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

PATTERN = r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"


def main():
    sec = load("gi-secscan")
    cut = sec._BINARY_SNIFF + sec._CHUNK - sec._LINE_OVERLAP
    end = sec._BINARY_SNIFF + sec._CHUNK
    jwt = b"eyJ" + b"h" * 33 + b"." + b"p" * 6000 + b"." + b"s" * 43
    tmp = scratch()
    try:
        seen = {}
        for label, at in (("inside one window", 5000), ("straddling the cut", cut - 972)):
            body = b"." * at + b'"' + jwt + b'"'
            body += b"." * max(0, end + 10 - len(body))
            assert b"\n" not in body
            with open(os.path.join(tmp, "data.json"), "wb") as fh:
                fh.write(body)
            rc, out, err = cli(
                "gi-secscan",
                ["--no-config", "--quiet", "--extra-secret-value-pattern", PATTERN, "data.json"],
                cwd=tmp,
            )
            verdict = json.loads(out)["verdict"] if out.strip() else "exit %d: %s" % (rc, last_line(err))
            seen[label] = verdict
            print("%-20s token at byte %d (len %d)  ->  exit %d, verdict %s" % (label, at + 1, len(jwt), rc, verdict))
        if seen["inside one window"] != "block" or seen["straddling the cut"] != "block":
            print("REGRESSION: the same token is blocked in one position and passes clean in "
                  "another; --extra-secret-value-pattern", PATTERN)
            return 1
        print("FIXED: a long operator-pattern match straddling the cut is found:", seen)
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
