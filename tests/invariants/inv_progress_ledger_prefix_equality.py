#!/usr/bin/env python3
"""INVARIANT (gi-progress.py): "qa.premise_ledger only grows (the stored list must stay its
  prefix)" -- an accepted --write never changes an entry already stored.
RULE: _merge compares the stored ledger with the new list's prefix as canonical JSON text
  (sort_keys), not with Python ==, under which 1 == True == 1.0; a changed type is a changed
  entry and the write is exit 3.
STATUS: FIXED (regression test).
INPUT: stored ledger [{"kind":"failure","cycle":1,"premise_id":"A"},
  {"kind":"failure","cycle":2,"premise_id":"A"}]; --write patch rewriting them to cycle true
  and 2.0.
CHECKS: driven through the real validate_patch + _merge, the rewriting write is refused with
  InvalidInput (exit 3 on the CLI); a write that only appends an entry is still accepted.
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
grow = {"qa": {"premise_ledger": first["qa"]["premise_ledger"]
                                 + [{"kind": "failure", "cycle": 3, "premise_id": "B"}]}}
grown = pg._merge(rec, pg.validate_patch(grow, SKILL, "write"), SKILL, MEASURED, NOW, "write")
print("append-only write accepted:", len(grown["qa"]["premise_ledger"]), "entries")
try:
    rec2 = pg._merge(rec, pg.validate_patch(second, SKILL, "write"), SKILL, MEASURED, NOW, "write")
except pg.InvalidInput as exc:
    print("rewriting write refused --", exc)
    print("FIXED: a write that changes a stored premise_ledger entry, even 1 -> true or 2 -> 2.0, is exit 3")
    sys.exit(0)
after = json.dumps(rec2["qa"]["premise_ledger"], sort_keys=True)
print("stored before:", before)
print("stored after :", after)
print("COUNTEREXAMPLE: stored ledger entries were rewritten by a 'grow-only' write")
sys.exit(1)
