#!/usr/bin/env python3
"""INVARIANT (gi-state.py): a lane's phase walk is confined to LANE_TRANSITIONS, so
  (a) every phase a lane can be moved to is itself a key of the table (no dead-end vocabulary),
  (b) "completed" is terminal,
  (c) "completed" is entered only from "logged", and "logged" only from "log_pending"
      (the exactly-once run-log append cannot be skipped),
  (d) a new lane (no prior record) can start only at "planned" or "resolve",
  (e) every one of the 12 phases is reachable from a new lane (no dead phase).
RELIED ON AT: src/shared/scripts/gi-state.py:237-260 (table), :712-746 (_check_transition),
  :781-802 (_validate_lane_phases), :882-901 (merge_patch lane merge).
STATUS: PROVED by exhaustive enumeration over the complete phase vocabulary.
DOMAIN: prior in {None} + 12 table phases + 1 unknown-string representative (14 values),
  new in 12 table phases + None + 1 unknown-string representative (14 values) = 196 calls of the
  REAL _check_transition, then 12x12 + 12 = 156 calls of the REAL merge_patch on a one-lane state
  carrying full evidence, to tie the edge relation to what --update accepts.
NOT COVERED: (1) the "unknown string" is one representative of an infinite class; refusal of
  every other unknown string rests on reading lines 723-727 and 737-741, not on enumeration.
  (2) This is a per-lane-lifetime claim: '"lanes": []' deletes any lane in any phase and the
  issue can then be re-added at planned/resolve (see inv_state_lanes_clear_drops_pending.py).
  (3) The phase is only a label: nothing here shows the run-log line was really appended.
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
T = st.LANE_TRANSITIONS
PHASES = sorted(T)
UNKNOWN = "zz-not-a-phase"


def ok(prior, new):
    try:
        st._check_transition(T, prior, new, context="lanes[1].phase", start=st.LANE_START)
        return True
    except st.InputError:
        return False


fails = []
calls = 0
edge = {}
for prior in [None, UNKNOWN] + PHASES:
    for new in PHASES + [None, UNKNOWN]:
        edge[(prior, new)] = ok(prior, new)
        calls += 1

# (a) closure
for (prior, new), accepted in edge.items():
    if accepted and new not in T:
        fails.append(("accepted a phase outside the table", prior, new))
for src, dsts in T.items():
    for dst in dsts:
        if dst not in T:
            fails.append(("table target is not a key", src, dst))
# unknown prior: only the idempotent self-write could pass, and UNKNOWN as new is refused
for new in PHASES + [None, UNKNOWN]:
    if edge[(UNKNOWN, new)]:
        fails.append(("transition out of an unknown recorded phase", UNKNOWN, new))
# (b) terminal
for new in PHASES:
    if new != "completed" and edge[("completed", new)]:
        fails.append(("completed is not terminal", "completed", new))
# (c) single predecessors
for prior in [None] + PHASES:
    if prior != "completed" and edge[(prior, "completed")] and prior != "logged":
        fails.append(("completed entered from", prior))
    if prior != "logged" and edge[(prior, "logged")] and prior != "log_pending":
        fails.append(("logged entered from", prior))
# (d) starts
starts = {new for new in PHASES if edge[(None, new)]}
if starts != {"planned", "resolve"}:
    fails.append(("start set", sorted(starts)))


def reach(removed=()):
    seen, todo = set(), [None]
    while todo:
        cur = todo.pop()
        for new in PHASES:
            if new in removed or new in seen or new == cur:
                continue
            if edge[(cur, new)]:
                seen.add(new)
                todo.append(new)
    return seen


# (e) + cut-vertex form of (c): no walk reaches completed around logged / log_pending
if reach() != set(PHASES):
    fails.append(("unreachable phases", sorted(set(PHASES) - reach())))
if "completed" in reach(removed={"logged"}):
    fails.append(("completed reachable without logged",))
if "logged" in reach(removed={"log_pending"}) or "completed" in reach(removed={"log_pending"}):
    fails.append(("logged/completed reachable without log_pending",))

# Tie the relation to the real merge_patch: one lane with full evidence, every (prior, new).
NOW = "2026-01-01T00:00:00Z"
EVID = {"branch": "fix/1-x", "pr": 9, "telemetry": {"run_log": {"issue": 1}}}
mp_calls = 0
mp_accepted = 0
for prior in [None] + PHASES:
    for new in PHASES:
        state = st.normalize_init({}, now=NOW)
        if prior is not None:
            state["lanes"] = [dict(EVID, issue=1, phase=prior)]
        patch = {"lanes": [dict(EVID, issue=1, phase=new)]}
        try:
            out = st.merge_patch(state, patch, now=NOW)
            accepted = out["lanes"][0]["phase"] == new
        except st.InputError:
            accepted = False
        mp_calls += 1
        mp_accepted += accepted
        if accepted != edge[(prior, new)]:
            fails.append(("merge_patch disagrees with _check_transition", prior, new, accepted))

if mp_accepted == 0 or mp_accepted == mp_calls:
    fails.append(("vacuous merge_patch tie", mp_accepted, mp_calls))
if fails:
    print("COUNTEREXAMPLE", fails[:10])
    sys.exit(1)
print(f"PROVED: lane table closed, completed terminal and only via log_pending -> logged; "
      f"{calls} _check_transition calls + {mp_calls} merge_patch calls ({mp_accepted} accepted), 0 violations")
