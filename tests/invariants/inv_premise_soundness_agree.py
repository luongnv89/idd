#!/usr/bin/env python3
"""COMPANION to inv_premise_soundness.smt2 (gi-premise.py decide, lines 125-184).
It (1) runs z3 on the .smt2 file and requires "unsat", and (2) checks that the SMT
transcription (shared / bp / failed_before / acc / blocked) computes the same blocked,
blocking_premises and accepted_revisions as the REAL decide() on every ledger of a bounded
family, so the model is tied to the code and not only to my reading of it.
STATUS: supporting evidence for a PROVED row; part (2) is bounded and NOT a proof by itself.
FAMILY: failures = every sequence of 0..3 entries over premise ids {A, B} x cycles {1, 2, 3}
  (259 lists); revisions = none, or one revision from resets {A, B, absent} x after_cycle
  {absent, 1, 2, 3} x new id {A, B, C, absent} x premise/supports {present, missing} x
  diagnostics {reran clean, mismatched exit} (192), or two revisions from a reduced menu of 8.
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

import itertools

pm = load("gi-premise")
here = os.path.dirname(os.path.abspath(__file__))
z3 = subprocess.run(["z3", os.path.join(here, "inv_premise_soundness.smt2")],
                    capture_output=True, text=True).stdout.strip()
print("z3:", z3)
if z3 != "unsat":
    sys.exit(1)

GOOD = [{"command": "pytest -q", "recorded": {"exit": 1, "excerpt": "E   assert 1 == 2"},
         "rerun": {"exit": 1, "output": "x\nE   assert  1 == 2\ny"}}]
BAD = [dict(GOOD[0], rerun={"exit": 0, "output": "E   assert 1 == 2"})]


def revision(target, after, new, text_ok, diag_ok):
    rev = {"diagnostics": GOOD if diag_ok else BAD}
    if target:
        rev["resets"] = target
    if after is not None:
        rev["after_cycle"] = after
    if new:
        rev["premise_id"] = new
    if text_ok:
        rev.update(premise="the cache key omits the tenant", supports="the rerun shows it")
    return rev, (target or "", after, new or "", text_ok, diag_ok)


def model(failures, revs):
    """The .smt2 definitions, transcribed 1:1."""
    def bp(p, c):  # another failure under p at or before a failure under p at cycle c
        return any(i != j and failures[i][1] == p == failures[j][1] and failures[i][0] == c
                   and failures[j][0] <= c
                   for i in range(len(failures)) for j in range(len(failures)))

    pids = {pid for _, pid in failures}
    shared = sorted(p for p in pids if sum(pid == p for _, pid in failures) >= 2)
    accepted, covered = [], set()
    for target, after, new, text_ok, diag_ok in revs:
        infb = any((after is None or cycle <= after) and pid == new for cycle, pid in failures)
        if (target in shared and after is not None and bp(target, after) and new != ""
                and not infb and text_ok and diag_ok):
            accepted.append(new)
            covered.add((target, after))
    blocking = [p for p in shared
                if any(bp(p, c) and (p, c) not in covered for c, _ in failures)]
    return bool(blocking), blocking, accepted


menu1 = [revision(t, a, n, x, d) for t in ("A", "B", None) for a in (None, 1, 2, 3)
         for n in ("A", "B", "C", None) for x in (True, False) for d in (True, False)]
menu2 = [revision(t, a, n, True, True) for t in ("A", "B") for a in (2, 3) for n in ("B", "C")]
rev_sets = [()] + [(r,) for r in menu1] + list(itertools.product(menu2, repeat=2))
atoms = [(c, p) for p in ("A", "B") for c in (1, 2, 3)]
fail_lists = [seq for n in range(4) for seq in itertools.product(atoms, repeat=n)]
checked = unblocked = 0
bad = []
for failures in fail_lists:
    ledger_failures = [{"cycle": c, "premise_id": p, "premise": "text"} for c, p in failures]
    for revs in rev_sets:
        got = pm.decide({"failures": ledger_failures, "revisions": [r for r, _ in revs]})
        want = model(failures, [m for _, m in revs])
        checked += 1
        unblocked += bool(want[2])
        if (got["blocked"], got["blocking_premises"], got["accepted_revisions"]) != want:
            bad.append((failures, [m for _, m in revs], got, want))
if bad or unblocked == 0:
    print("TRANSCRIPTION DISAGREES WITH THE CODE:", bad[:3])
    sys.exit(1)
print(f"PROVED (z3 unsat) and the SMT model agrees with the real decide() on {checked} ledgers "
      f"({unblocked} of them with an accepted revision)")
