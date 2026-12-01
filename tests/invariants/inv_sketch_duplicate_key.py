#!/usr/bin/env python3
"""INVARIANT (gi-sketch.py): the ledger parser never loses an option -- "a misspelled options must
  never read as nothing to check"; a malformed ledger is exit 3, never "proceed".
RULE: gi-sketch parses stdin with an object_pairs_hook that refuses a key repeated in any
  object, so a repeated "options" member is exit 3 instead of the last value silently winning.
STATUS: FIXED (regression test).
INPUT: {"recommended":1,"options":[<option 1 whose checker ACCEPTS the invalid caller>,
  <option 2 clean>],"options":[<option 1 clean>,<option 2 clean>]}
CHECKS: the first "options" member alone is exit 0 with verdict "switch" (the control); the
  repeated-key ledger is exit 3 with a "repeated key" reason on stderr and nothing on stdout.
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
if not (control[0] == 0 and c["verdict"] == "switch" and code == 3 and not out.strip()
        and "repeated key" in err):
    print("COUNTEREXAMPLE: a repeated top-level key was not refused with exit 3")
    sys.exit(1)
print("FIXED: a key repeated anywhere in the sketch ledger is exit 3, so no option is lost")
