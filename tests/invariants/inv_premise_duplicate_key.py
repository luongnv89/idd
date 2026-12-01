#!/usr/bin/env python3
"""INVARIANT (gi-premise.py): the ledger parser never loses a failure -- "a misspelled failures
  must never read as nothing failed"; every malformed top level is exit 3, never "not blocked".
RELIED ON AT: src/shared/scripts/gi-premise.py:31-33 and :116-121 (missing / unknown key
  checks), :191 (json.loads keeps the LAST value of a repeated key, silently).
STATUS: COUNTEREXAMPLE.
MINIMAL INPUT (one line of stdin):
  {"failures":[{"cycle":1,"premise_id":"A"},{"cycle":2,"premise_id":"A"}],"revisions":[],"failures":[]}
OBSERVED: exit 0, {"blocked": false, "blocking_premises": [], ...} -- the two failures under A
  are discarded because the key appears twice.
EXPECTED: exit 3 (a repeated top-level key is a ledger "you built wrong"), or blocked: true.
CONSEQUENCE: gate fails open on a malformed ledger of exactly the class the script says it
  stops on.  Reachability: needs the caller to emit a repeated key -- e.g. a ledger assembled by
  text concatenation or an "append the restored failures" step that writes a second "failures"
  member.  A JSON library never produces it, an LLM writing JSON by hand can.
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
control = cli("gi-premise.py", [], b'{"failures":[{"cycle":1,"premise_id":"A"},{"cycle":2,"premise_id":"A"}],"revisions":[]}')
code, out, err = cli("gi-premise.py", [], stdin)
print("control (key once) :", control[0], control[1].strip())
print("repeated 'failures':", code, out.strip() or err.strip())
if control[0] == 0 and json.loads(control[1])["blocked"] and code == 0 and not json.loads(out)["blocked"]:
    print("COUNTEREXAMPLE: a repeated top-level key silently dropped two failures; the gate reads not blocked")
    sys.exit(1)
print("HOLDS")
