#!/usr/bin/env python3
r"""INVARIANT (gi-criteria): head is accepted only when it is exactly 40 lowercase
hex characters; anything else is exit 3 ("a head that is not 40 lowercase hex
... is exit 3", src/shared/scripts/gi-criteria.py:19-21).

Relied on at: gi-criteria.py:69 and 150 (SHA_RE = ^[0-9a-f]{40}$ with .match:
"$" also matches before a trailing newline; gi-config.py:137-139 uses fullmatch
for this reason).

STATUS: COUNTEREXAMPLE.  head = "<40 hex>\n" (what an unstripped $(git
rev-parse HEAD) capture inside a JSON string looks like) is accepted with
exit 0.  Evidence SHAs are stripped before the comparison (line 112), so they
can never equal that head: every genuine pass is downgraded, with the
self-contradicting reason "evidence ran at aaaaaaa, not head aaaaaaa".  Fails
closed, but the orchestrator's bad record is reported as the judge's fault
instead of exit 3.  Exit 1 = reproduced.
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
    print("claim holds: exit", rc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
