#!/usr/bin/env python3
"""INVARIANT (gi-progress.py): exit 3 means "invalid patch -- a forbidden or unknown key, a bad
  value", exit 4 means "cannot complete ... Degrade"; a patch with a bad VALUE is always
  classified 3, never 4.
RULE: effect.kind must be a string before it is looked up in the kind set, and _read_patch
  refuses a patch that cannot be encoded as UTF-8 (a lone surrogate escape) or that is nested
  deeper than the stack, so both reach the caller as exit 3 and nothing is written.
STATUS: FIXED (regression test).
INPUTS (--start --skill issue-resolver --number 7):
  a. {"effect": {"kind": [], "state": "done"}}
  b. {"repro": {"test": "<backslash>ud800"}}
  control {"effect": {"kind": "nope", "state": "done"}} -> exit 3
CHECKS: a and b are exit 3, like the control, and no record file is written.
"""
import importlib.util
import json
import os
import subprocess
import sys

sys.dont_write_bytecode = True
ROOT = os.environ.get("IDD_PROP_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "src", "shared", "scripts")


def load(name):
    """Import the real script (never a re-typed model of it)."""
    spec = importlib.util.spec_from_file_location(
        name.replace("-", "_"), os.path.join(SCRIPTS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cli(script, args, stdin=b"", cwd=None, env=None):
    """Run the real CLI; returns (exit code, stdout, stderr)."""
    e = {k: v for k, v in os.environ.items() if not k.startswith("IDD_")}
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    e.update(env or {})
    p = subprocess.run([sys.executable, "-B", os.path.join(SCRIPTS, script)] + list(args),
                       input=stdin, capture_output=True, cwd=cwd, env=e)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")

import tempfile

SURROGATE = chr(92) + "ud800"
with tempfile.TemporaryDirectory(prefix="inv-progress-") as tmp:
    for cmd in (["init", "-q", "-b", "main"],
                ["-c", "user.email=a@b.c", "-c", "user.name=n", "commit", "-q", "--allow-empty",
                 "-m", "x"]):
        subprocess.run(["git", "-C", tmp] + cmd, check=True, capture_output=True)
    who = ["--start", "--skill", "issue-resolver", "--number", "7"]
    control = cli("gi-progress.py", who, b'{"effect": {"kind": "nope", "state": "done"}}', cwd=tmp)
    a = cli("gi-progress.py", who, b'{"effect": {"kind": [], "state": "done"}}', cwd=tmp)
    b = cli("gi-progress.py", who, ('{"repro": {"test": "' + SURROGATE + '"}}').encode("ascii"),
            cwd=tmp)
    written = os.path.exists(os.path.join(tmp, ".git", "idd", "progress", "issue-resolver-7.json"))
print("control: exit", control[0], control[2].strip()[:100])
print("a unhashable effect.kind: exit", a[0], a[2].strip()[:100])
print("b lone surrogate        : exit", b[0], b[2].strip()[:100])
print("record written:", written)
if not (control[0] == 3 and a[0] == 3 and b[0] == 3 and not written):
    print("COUNTEREXAMPLE: an invalid patch value was not classified exit 3")
    sys.exit(1)
print("FIXED: an unhashable effect.kind and a lone surrogate are exit 3 (invalid patch), never 4")
