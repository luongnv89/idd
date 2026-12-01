#!/usr/bin/env python3
"""INVARIANT (gi-progress.py): "A record can never carry a fact that satisfies a gate: tests_state,
  tests, qa_handoff, review, receipt, marker, qa_clean, verdict, ..." and "Nested objects are
  closed key sets too; research alone is opaque data" -- outside the opaque research object, no
  FORBIDDEN_KEYS name appears as a key anywhere in a stored record.
RULE: every qa.premise_ledger entry is walked to any depth and a FORBIDDEN_KEYS name anywhere in
  it is exit 3 with nothing written, exactly as a forbidden key at the top level of the patch.
STATUS: FIXED (regression test).
INPUT: --start --skill issue-resolver --number 7, stdin
  {"qa": {"premise_ledger": [{"kind": "failure", "verdict": "pass", "qa_clean": true,
  "receipt": "r", "tests_state": "green"}]}}
CHECKS: the control (verdict at the top level) is exit 3; the ledger entry is exit 3 too, and
  --read then finds no record (status absent), so nothing was stored.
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

ENTRY = {"kind": "failure", "verdict": "pass", "qa_clean": True, "receipt": "r",
         "tests_state": "green"}
with tempfile.TemporaryDirectory(prefix="inv-progress-") as tmp:
    for cmd in (["init", "-q", "-b", "main"],
                ["-c", "user.email=a@b.c", "-c", "user.name=n", "commit", "-q", "--allow-empty",
                 "-m", "x"]):
        subprocess.run(["git", "-C", tmp] + cmd, check=True, capture_output=True)
    who = ["--skill", "issue-resolver", "--number", "7"]
    control = cli("gi-progress.py", ["--start"] + who, json.dumps({"verdict": "pass"}).encode(),
                  cwd=tmp)
    start = cli("gi-progress.py", ["--start"] + who,
                json.dumps({"qa": {"premise_ledger": [ENTRY]}}).encode(), cwd=tmp)
    read = cli("gi-progress.py", ["--read"] + who, cwd=tmp)
    answer = json.loads(read[1]) if read[0] == 0 else {}
print("control: top-level verdict  -> exit", control[0], control[2].strip())
print("nested in premise_ledger[0] -> exit", start[0])
stored = ((answer.get("record") or {}).get("qa") or {}).get("premise_ledger") or [{}]
print("--read status:", answer.get("status"), "stored entry:", json.dumps(stored[0], sort_keys=True))
forbidden = sorted(k for k in stored[0] if k in ("verdict", "qa_clean", "receipt", "tests_state"))
if not (control[0] == 3 and start[0] == 3 and answer.get("status") == "absent" and not forbidden):
    print("COUNTEREXAMPLE: forbidden keys inside a premise_ledger entry were not refused")
    sys.exit(1)
print("FIXED: a forbidden key inside a premise_ledger entry is exit 3 and nothing is stored")
