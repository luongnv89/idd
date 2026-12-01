#!/usr/bin/env python3
"""INVARIANT (gi-premise.py): the gate is monotone in failures -- appending a failure to a ledger
  never turns "blocked": true into "blocked": false ("a restored failure can add a block, never"
  lift one, step-4-qa.md:199-200; "A later failure under a reset premise blocks again").
RELIED ON AT: src/shared/scripts/gi-premise.py:134 (latest moves with every new failure),
  :150-151 (a revision is judged against the CURRENT latest, with no record of when it was
  written); src/skills/issue-resolver/references/steps/step-4-qa.md:172-200.
STATUS: COUNTEREXAMPLE.
MINIMAL INPUT: failures [(cycle 1, A), (cycle 2, A)] plus one revision {resets A, after_cycle 3,
  premise_id B, clean diagnostics} -> blocked: true ("after_cycle must equal the latest failure
  under A (2)").  Append the failure (cycle 3, A) -> blocked: false, accepted_revisions ["B"].
OBSERVED: a THIRD failure under the same premise lifts the block, on the strength of a revision
  that was written before that failure existed.
EXPECTED: still blocked -- the revision cannot have covered a failure that came after it.
CONSEQUENCE: gate fails open.  Reachability: needs a revision left in the ledger with
  after_cycle ahead of the latest failure -- exactly the mistake the docstring warns about
  ("never the cycle the revised fix will run in") -- and then a fix that still runs and fails
  under the old premise.  While blocked no fix should run, so in the documented flow this takes
  a caller that proceeds past the block or rebuilds the ledger out of order; the script has no
  field that could tell a pre-dated revision from an honest one.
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

pm = load("gi-premise")
diag = [{"command": "pytest -q", "recorded": {"exit": 1, "excerpt": "E assert"},
         "rerun": {"exit": 1, "output": "... E assert ..."}}]
revision = {"resets": "A", "after_cycle": 3, "premise_id": "B", "premise": "p", "supports": "s",
            "diagnostics": diag}
before = {"failures": [{"cycle": 1, "premise_id": "A"}, {"cycle": 2, "premise_id": "A"}],
          "revisions": [revision]}
after = {"failures": before["failures"] + [{"cycle": 3, "premise_id": "A"}],
         "revisions": [revision]}
r1, r2 = pm.decide(before), pm.decide(after)
print("2 failures under A + revision(after_cycle 3):", json.dumps(r1, sort_keys=True))
print("append failure (cycle 3, A)                 :", json.dumps(r2, sort_keys=True))
if r1["blocked"] and not r2["blocked"]:
    print("COUNTEREXAMPLE: appending a failure under the blocking premise unblocked the gate")
    sys.exit(1)
print("HOLDS")
