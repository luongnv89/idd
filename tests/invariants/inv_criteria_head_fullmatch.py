#!/usr/bin/env python3
r"""INVARIANT (gi-criteria): head is accepted only when it is exactly 40 lowercase
hex characters; anything else is exit 3 ("a head that is not 40 lowercase hex
... is exit 3", src/shared/scripts/gi-criteria.py:19-21).

Enforced in decide(): head is checked with SHA_RE.fullmatch, because "$" with
.match also matches before a trailing newline.  Accepted, such a head could
never equal a stripped evidence SHA, so every genuine pass was downgraded with
the self-contradicting reason "evidence ran at aaaaaaa, not head aaaaaaa", and
the orchestrator's bad record was reported as the judge's fault.

The test sends head = "<40 hex>\n" (an unstripped $(git rev-parse HEAD)
capture) with one green test row and asserts exit 3.  Exit 0 = refused with
exit 3; exit 1 = accepted.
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
    record = {
        "head": head + "\n",
        "criteria": ["the widget renders"],
        "deferred": [],
        "verdicts": [{"n": 1, "status": "pass",
                      "evidence": {"kind": "test", "name": "test_widget", "exit": 0, "sha": head}}],
    }
    rc, out, err = cli("gi-criteria", [], stdin=json.dumps(record).encode())
    print("stdin :", json.dumps(record))
    print("exit  :", rc)
    print("stdout:", out.strip())
    print("stderr:", err.strip())
    if rc == 0:
        print("COUNTEREXAMPLE: a 41-character head was accepted (expected exit 3)")
        return 1
    print("FIXED: head is accepted only as exactly 40 lowercase hex characters; got exit", rc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
