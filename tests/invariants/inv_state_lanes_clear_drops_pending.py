#!/usr/bin/env python3
"""INVARIANT (gi-state.py): '"lanes": []' clears a COMPLETED batch -- a lane that still owes its
  run-log line (log_pending) or is still in flight is never dropped, and "completed" is terminal.
RELIED ON AT: src/shared/scripts/gi-state.py (docstring and merge_patch: the empty-lanes clear);
  src/skills/auto-pilot/references/phases/phase-0-lock-resume.md (*Step 1.0b*) and
  phase-5-merge.md ("Clear lanes only after every lane completed cleanly"; failed and
  blocked_dirty lanes are retained for resume).
RULE: an empty lanes patch is accepted only when every recorded lane is at completed; otherwise
  it exits 3 naming the lanes that are not, and nothing is written.
CHECKS: one lane walked legally to log_pending with telemetry.run_log; the patch {"lanes": []}
  must be refused and leave the lane and its run-log object in place.  Control: the same lane
  walked on to logged -> completed is cleared by {"lanes": []}.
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

import copy

st = load("gi-state")
NOW = "2026-01-01T00:00:00Z"
s = st.normalize_init({}, now=NOW)
for lane in ({"issue": 5, "phase": "planned", "branch": "fix/5-x"},
             {"issue": 5, "phase": "returned", "pr": 9},
             {"issue": 5, "phase": "review"},
             {"issue": 5, "phase": "cleanup"},
             {"issue": 5, "phase": "log_pending", "telemetry": {"run_log": {"issue": 5}}}):
    s = st.merge_patch(s, {"lanes": [lane]}, now=NOW)
print("lanes before:", json.dumps(s["lanes"], sort_keys=True))
failures = []
before = copy.deepcopy(s)
try:
    out = st.merge_patch(s, {"lanes": []}, now=NOW)
    print('patch {"lanes": []} -> lanes after:', out["lanes"])
    failures.append("a log_pending lane and its telemetry.run_log were dropped by []")
except st.InputError as exc:
    print('patch {"lanes": []} -> refused:', exc)
    if "not completed: 5" not in str(exc):
        failures.append(f"refused for the wrong reason: {exc}")
if s != before:
    failures.append("the refused patch mutated the state")
done = s
for lane in ({"issue": 5, "phase": "logged"}, {"issue": 5, "phase": "completed"}):
    done = st.merge_patch(done, {"lanes": [lane]}, now=NOW)
cleared = st.merge_patch(done, {"lanes": []}, now=NOW)
print("control: completed batch cleared ->", cleared["lanes"])
if cleared["lanes"] != []:
    failures.append("control: a completed batch was not cleared")
if failures:
    print("COUNTEREXAMPLE:", "; ".join(failures))
    sys.exit(1)
print('FIXED: "lanes": [] clears only a batch whose every lane is completed')
