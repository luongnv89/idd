#!/usr/bin/env python3
"""INVARIANT (gi-premise.py): the ledger parser never loses a failure -- "a misspelled failures
  must never read as nothing failed"; every malformed ledger is exit 3, never "not blocked".
RULE: gi-premise parses stdin with an object_pairs_hook that refuses a key repeated in any
  object, so a repeated "failures" member is exit 3 instead of the last value silently winning.
STATUS: FIXED (regression test).
INPUTS (one line of stdin each):
  repeated top-level key:
    {"failures":[{"cycle":1,"premise_id":"A"},{"cycle":2,"premise_id":"A"}],"revisions":[],"failures":[]}
  repeated key inside a failure (sibling input, pins the nested case):
    {"failures":[{"cycle":1,"premise_id":"A"},{"cycle":2,"premise_id":"A","premise_id":"B"}],"revisions":[]}
CHECKS: the control (each key once) is exit 0 with blocked true; both repeated-key ledgers are
  exit 3 with a one-line "repeated key" reason on stderr and nothing on stdout.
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

stdin = (b'{"failures":[{"cycle":1,"premise_id":"A"},{"cycle":2,"premise_id":"A"}],'
         b'"revisions":[],"failures":[]}')
nested = (b'{"failures":[{"cycle":1,"premise_id":"A"},{"cycle":2,"premise_id":"A","premise_id":"B"}],'
          b'"revisions":[]}')
control = cli("gi-premise.py", [], b'{"failures":[{"cycle":1,"premise_id":"A"},{"cycle":2,"premise_id":"A"}],"revisions":[]}')
print("control (key once)        :", control[0], control[1].strip())
ok = control[0] == 0 and json.loads(control[1])["blocked"]
for label, data in (("repeated 'failures'", stdin), ("repeated nested key", nested)):
    code, out, err = cli("gi-premise.py", [], data)
    print(f"{label:<26}:", code, out.strip() or err.strip())
    ok = ok and code == 3 and not out.strip() and "repeated key" in err
if not ok:
    print("COUNTEREXAMPLE: a repeated key was not refused with exit 3")
    sys.exit(1)
print("FIXED: a key repeated anywhere in the ledger is exit 3, so no failure is silently dropped")
