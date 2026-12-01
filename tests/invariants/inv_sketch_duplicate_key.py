#!/usr/bin/env python3
"""INVARIANT (gi-sketch.py): the ledger parser never loses an option -- "a misspelled options must
  never read as nothing to check"; a malformed top level is exit 3, never "proceed".
RELIED ON AT: src/shared/scripts/gi-sketch.py:28-32 and :152-168 (missing / unknown / duplicate
  NUMBER checks), :228 (json.loads keeps the LAST value of a repeated key, silently).
STATUS: COUNTEREXAMPLE (low severity: no gi-sketch verdict stops a run).
MINIMAL INPUT: {"recommended":1,"options":[<option 1 whose checker ACCEPTS the invalid caller>,
  <option 2 clean>],"options":[<option 1 clean>,<option 2 clean>]}
OBSERVED: exit 0, verdict "proceed", selected 1 -- the first "options" member, which records
  that design 1 lets the invalid transition through (verdict "switch" to 2 when given alone),
  is discarded.
EXPECTED: exit 3 for a repeated top-level key.
CONSEQUENCE: verdict fails open on a malformed ledger.  Needs the caller to emit a repeated
  key (hand-assembled JSON); a JSON library never does.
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

VALID = {"id": "v", "kind": "valid", "check": {"exit": 0}}
REJECT = {"id": "i", "kind": "invalid", "check": {"exit": 1, "excerpt": "error: no method"}}
ACCEPT = {"id": "i", "kind": "invalid", "check": {"exit": 0}}
leaky = {"number": 1, "shape": "typestate", "types": "struct Open; struct Closed;", "callers": [VALID, ACCEPT]}
clean1 = dict(leaky, callers=[VALID, REJECT])
clean2 = {"number": 2, "shape": "enum", "types": "enum S { Open, Closed }", "callers": [VALID, REJECT]}
first = json.dumps([leaky, clean2])
second = json.dumps([clean1, clean2])
control = cli("gi-sketch.py", [], ('{"recommended":1,"options":' + first + "}").encode())
code, out, err = cli("gi-sketch.py", [], ('{"recommended":1,"options":' + first + ',"options":' + second + "}").encode())
c = json.loads(control[1])
print("first options member alone:", control[0], c["verdict"], "selected", c["selected"])
print("repeated 'options' key    :", code, out.strip()[:90] or err.strip())
if code == 0 and c["verdict"] == "switch" and json.loads(out)["verdict"] == "proceed":
    print("COUNTEREXAMPLE: a repeated top-level key discarded the failing evidence; verdict is proceed")
    sys.exit(1)
print("HOLDS")
