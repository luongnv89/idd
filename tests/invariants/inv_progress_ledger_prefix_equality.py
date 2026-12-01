#!/usr/bin/env python3
"""INVARIANT (gi-progress.py): "qa.premise_ledger only grows (the stored list must stay its
  prefix)" -- an accepted --write never changes an entry already stored.
RELIED ON AT: src/shared/scripts/gi-progress.py:702-706 (the prefix test is Python ==, under
  which 1 == True == 1.0; the NEW list is then stored whole).
STATUS: COUNTEREXAMPLE (low severity).
MINIMAL INPUT: stored ledger [{"kind":"failure","cycle":1,"premise_id":"A"}]; --write stdin
  {"qa":{"premise_ledger":[{"kind":"failure","cycle":true,"premise_id":"A"}]}}
OBSERVED: accepted; the stored entry's cycle is now true (also reproducible with 1.0).
EXPECTED: exit 3 "qa.premise_ledger may only grow".
CONSEQUENCE: a stored failure is rewritten in place.  It fails CLOSED downstream: gi-premise's
  _int() rejects a bool or float cycle, so the restored ledger exits 3 there instead of
  unblocking.  premise_id and kind are strings and cannot be altered this way.  Driven here
  through the real validate_patch + _merge (no git needed); the same patch works on the CLI.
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

pg = load("gi-progress")
pm = load("gi-premise")
NOW = "2026-01-01T00:00:00Z"
MEASURED = {"head": "a" * 40, "branch": "fix/1-x", "toplevel": "/w", "lane": None,
            "executor": {"user": "u", "uid": 1, "host": "h"}}
SKILL = "issue-resolver"
first = {"qa": {"premise_ledger": [{"kind": "failure", "cycle": 1, "premise_id": "A"},
                                   {"kind": "failure", "cycle": 2, "premise_id": "A"}]}}
second = {"qa": {"premise_ledger": [{"kind": "failure", "cycle": True, "premise_id": "A"},
                                    {"kind": "failure", "cycle": 2.0, "premise_id": "A"}]}}
rec = pg._merge(pg._blank(SKILL, 7, NOW), pg.validate_patch(first, SKILL, "start"), SKILL,
                MEASURED, NOW, "start")
before = json.dumps(rec["qa"]["premise_ledger"], sort_keys=True)
try:
    rec2 = pg._merge(rec, pg.validate_patch(second, SKILL, "write"), SKILL, MEASURED, NOW, "write")
except pg.InvalidInput as exc:
    print("HOLDS: refused --", exc)
    sys.exit(0)
after = json.dumps(rec2["qa"]["premise_ledger"], sort_keys=True)
print("stored before:", before)
print("stored after :", after)
try:
    verdict = pm.decide({"failures": rec2["qa"]["premise_ledger"], "revisions": []})
    print("gi-premise on the rewritten ledger:", verdict)
except pm.InvalidInput as exc:
    print("gi-premise on the rewritten ledger: exit 3 --", exc)
if before != after:
    print("COUNTEREXAMPLE: stored ledger entries were rewritten by a 'grow-only' write")
    sys.exit(1)
print("HOLDS")
