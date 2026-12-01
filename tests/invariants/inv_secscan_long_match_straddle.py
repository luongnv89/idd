#!/usr/bin/env python3
r"""INVARIANT (gi-secscan): a secret that straddles the cut of an over-long line is
always found ("a key whose prefix straddles the cut is still matched ... Any
real key prefix is far shorter", src/shared/scripts/gi-secscan.py:206-210).

Relied on at: gi-secscan.py:1203-1215.  The code keeps a fixed 4096-byte overlap
and does not check that security.extra_secret_value_pattern (lines 1134-1136)
can only match spans that short.

STATUS: COUNTEREXAMPLE for an operator-supplied pattern whose match spans more
than _LINE_OVERLAP + 1 bytes.  Pattern: a three-segment JWT.  Token: 36-byte
header, 6000-byte payload, 43-byte signature (6081 bytes).  Placed early in a
1 MiB line it blocks; placed so that it starts 972 bytes before the cut it is
reported clean: the pre-trim search sees no second dot yet, and the retained
overlap no longer holds "eyJ".  inv_secscan_window_coverage.smt2 shows the
bound is exact.  Exit 1 = reproduced; exit 0 = both placements block.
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
        if seen["inside one window"] == "block" and seen["straddling the cut"] != "block":
            print("COUNTEREXAMPLE: the same token is blocked in one position and passes clean in "
                  "another; --extra-secret-value-pattern", PATTERN)
            return 1
        print("claim holds: verdicts", seen)
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
