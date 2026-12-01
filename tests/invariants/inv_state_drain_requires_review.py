#!/usr/bin/env python3
"""INVARIANT (gi-state.py): "fix" and "merge" are never reached without a prior "review" --
  for the top-level run phase, for current.phase and for lanes[].phase -- and a lane reaches
  "review" only after "returned".  The three tables are closed (every target is a key).
RELIED ON AT: src/shared/scripts/gi-state.py:206-260 (tables, CURRENT_START, LANE_START),
  :712-746 (_check_transition), :805-841 (_validate_current_phase), :874-877 (run phase).
STATUS: PROVED by exhaustive enumeration over the complete phase vocabularies.
DOMAIN: (A) every (prior, new) pair of each table through the REAL _check_transition:
  run 8x7, current 6x5, lane 13x12 = 242 calls, then graph reachability with "review" removed.
  (B) the REAL _validate_current_phase over base phase {absent + 5} x same-record {yes,no} x
  run phase {None + 7} x new phase {5} x lane-for-this-issue phase {none + 12} = 6240 calls,
  checked against: a current may ENTER fix/merge only when its effective prior is
  review/fix/merge, or a lane for the same issue is recorded in that very phase.
ASSUMPTIONS (each is itself unenforced): the run starts from normalize_init (phase "init", line
  690); a state file with no "phase" key lets any known phase be written (prior None, start=None,
  lines 730-736) and is outside this proof.  Phases outside the vocabulary are refused by lines
  723-727 / 737-741 (read, not enumerated).
NOT COVERED: "review" is a label -- nothing proves a review happened.  The effective prior of a
  phase-less current is the RUN phase (lines 814-823), so a run at review/fix/merge lends that
  phase to a current that never recorded one.  Evidence carried over from another issue is the
  subject of inv_state_current_evidence_inherited.py.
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

st = load("gi-state")
fails = []
calls = 0


def relation(table, start):
    global calls
    rel = {}
    for prior in [None] + sorted(table):
        for new in sorted(table):
            try:
                st._check_transition(table, prior, new, context="p", start=start)
                rel[(prior, new)] = True
            except st.InputError:
                rel[(prior, new)] = False
            calls += 1
    return rel


def reach(table, rel, origin, removed=()):
    seen, todo = set(), [origin]
    while todo:
        cur = todo.pop()
        for new in sorted(table):
            if new in removed or new in seen:
                continue
            if rel[(cur, new)]:
                seen.add(new)
                todo.append(new)
    return seen


for name, table, start, origin in (
        ("run", st.RUN_TRANSITIONS, None, "init"),
        ("current", st.CURRENT_TRANSITIONS, st.CURRENT_START, None),
        ("lane", st.LANE_TRANSITIONS, st.LANE_START, None)):
    for src, dsts in table.items():
        for dst in dsts:
            if dst not in table:
                fails.append((name, "target is not a key", src, dst))
    rel = relation(table, start)
    full = reach(table, rel, origin)
    for drain in ("fix", "merge"):
        if drain not in full:
            fails.append((name, "drain phase unreachable at all", drain))
    cut = reach(table, rel, origin, removed={"review"})
    if {"fix", "merge"} & cut:
        fails.append((name, "fix/merge reachable without review", sorted(cut)))
    if name == "lane" and "review" in reach(table, rel, origin, removed={"returned"}):
        fails.append((name, "review reachable without returned"))

# (B) the current-record gate, including its two special cases.
CUR = sorted(st.CURRENT_TRANSITIONS)
RUN = [None] + sorted(st.RUN_TRANSITIONS)
LANE = [None] + sorted(st.LANE_TRANSITIONS)
vcalls = 0
drain_entries = 0
for base_phase in [None] + CUR:
    for same in (True, False):
        for run_phase in RUN:
            for new in CUR:
                for lane_phase in LANE:
                    base = {"issue": 1 if same else 2, "pr": 5}
                    if base_phase is not None:
                        base["phase"] = base_phase
                    named = {"phase": new}
                    merged = dict(base, issue=1, phase=new, pr=5)
                    lanes = [] if lane_phase is None else [{"issue": 1, "phase": lane_phase}]
                    try:
                        st._validate_current_phase(base, named, merged, lanes, run_phase=run_phase)
                        accepted = True
                    except st.InputError:
                        accepted = False
                    vcalls += 1
                    prior = base_phase if same else None
                    if same and prior is None and run_phase in st.CURRENT_TRANSITIONS:
                        prior = run_phase
                    if accepted and new in ("fix", "merge") and prior != new:
                        drain_entries += 1
                        justified = prior in ("review", "fix", "merge") or lane_phase == new
                        if not justified:
                            fails.append(("current entered drain", base_phase, same, run_phase,
                                          new, lane_phase))

if drain_entries == 0:
    fails.append(("vacuous: no accepted entry into fix/merge was exercised",))
if fails:
    print("COUNTEREXAMPLE", fails[:10])
    sys.exit(1)
print(f"PROVED: fix/merge unreachable without review in all three tables; tables closed; "
      f"{calls} _check_transition calls + {vcalls} _validate_current_phase calls "
      f"({drain_entries} accepted entries into fix/merge examined), 0 violations")
