#!/usr/bin/env python3
"""INVARIANT (gi-premise.py): the gate is monotone in failures -- appending a failure to a ledger
  never turns "blocked": true into "blocked": false ("A restored failure never lifts a block",
  step-4-qa.md; "A later failure under a reset premise ... blocks again", gi-premise.py).
RULE: each failure under a shared premise but the earliest is a block point, and a block lifts
  only when every block point has an accepted revision at exactly its cycle.  An appended failure
  only adds block points and only adds failures a revision's new premise_id must avoid, so a
  revision written ahead of a failure can never lift the block that failure raises.
STATUS: FIXED (regression test).
INPUTS:
  failures [(cycle 1, A), (cycle 2, A)] plus one revision {resets A, after_cycle 3, premise_id B,
  clean diagnostics} -> blocked; append the failure (cycle 3, A) -> still blocked (block point 2
  has no revision).  Sibling (pins the lifting path): the three failures with clean revisions at
  after_cycle 2 and 3 -> not blocked.
CHECKS: the inputs above, then a sweep on the real decide(): every failure list of 0..3 entries
  over {A, B} x cycles {1, 2, 3}, with no revision, one, or two from a menu of clean revisions
  (resets A or B, after_cycle 1..3, new id B or C); appending any one failure to a blocked ledger
  leaves it blocked.
"""
import importlib.util
import itertools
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


def rev(target, after, new):
    return {"resets": target, "after_cycle": after, "premise_id": new, "premise": "p",
            "supports": "s", "diagnostics": diag}


revision = rev("A", 3, "B")
before = {"failures": [{"cycle": 1, "premise_id": "A"}, {"cycle": 2, "premise_id": "A"}],
          "revisions": [revision]}
after = {"failures": before["failures"] + [{"cycle": 3, "premise_id": "A"}],
         "revisions": [revision]}
lifted = {"failures": after["failures"], "revisions": [rev("A", 2, "B"), revision]}
r1, r2, r3 = pm.decide(before), pm.decide(after), pm.decide(lifted)
print("2 failures under A + revision(after_cycle 3):", json.dumps(r1, sort_keys=True))
print("append failure (cycle 3, A)                 :", json.dumps(r2, sort_keys=True))
print("3 failures + revisions at 2 and 3           :", json.dumps(r3, sort_keys=True))
if not (r1["blocked"] and r2["blocked"] and not r3["blocked"]):
    print("COUNTEREXAMPLE: the pinned inputs do not give blocked, blocked, not blocked")
    sys.exit(1)

atoms = [(c, p) for p in ("A", "B") for c in (1, 2, 3)]
menu = [rev(t, a, n) for t in ("A", "B") for a in (1, 2, 3) for n in ("B", "C")]
rev_sets = [[]] + [[r] for r in menu] + [[r, s] for r in menu for s in menu]
checked = 0
for n in range(4):
    for seq in itertools.product(atoms, repeat=n):
        failures = [{"cycle": c, "premise_id": p} for c, p in seq]
        for revs in rev_sets:
            if not pm.decide({"failures": failures, "revisions": revs})["blocked"]:
                continue
            for c, p in atoms:
                grown = {"failures": failures + [{"cycle": c, "premise_id": p}], "revisions": revs}
                checked += 1
                if not pm.decide(grown)["blocked"]:
                    print("COUNTEREXAMPLE: appending", (c, p), "to", seq, "with", revs, "unblocked")
                    sys.exit(1)
print(f"FIXED: appending a failure never lifts a block ({checked} appends to blocked ledgers)")
