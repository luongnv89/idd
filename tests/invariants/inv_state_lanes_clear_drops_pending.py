#!/usr/bin/env python3
"""INVARIANT (gi-state.py): '"lanes": []' clears a COMPLETED batch -- a lane that still owes its
  run-log line (log_pending) or is still in flight is never dropped, and "completed" is terminal.
RELIED ON AT: src/shared/scripts/gi-state.py:36-37 and :849-852 (docstrings: "[] clears the
  completed batch"), :886-887 (the clear, unconditional);
  src/skills/auto-pilot/references/phases/phase-0-lock-resume.md:196 ("clears a fully drained
  batch") and phase-5-merge.md:569-571 ("Clear lanes only after every lane completed cleanly").
STATUS: COUNTEREXAMPLE.
MINIMAL INPUT: one lane walked legally to log_pending with telemetry.run_log; patch {"lanes": []}.
OBSERVED: accepted; lanes == [] -- the persisted run-log object is gone, and the same issue can
  be re-added at "planned", so "completed is terminal" / "completed only after logged" hold per
  lane lifetime only.
EXPECTED: exit 3 while any lane is outside completed (or at least outside
  completed/failed/blocked_dirty with its log written).
CONSEQUENCE: record silently dropped -- the exactly-once runs.jsonl line for that lane is never
  written and a resume has no trace of the in-flight lane.  Reachable from the documented CLI in
  one call; only caller discipline prevents it.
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
NOW = "2026-01-01T00:00:00Z"
s = st.normalize_init({}, now=NOW)
for lane in ({"issue": 5, "phase": "planned", "branch": "fix/5-x"},
             {"issue": 5, "phase": "returned", "pr": 9},
             {"issue": 5, "phase": "review"},
             {"issue": 5, "phase": "cleanup"},
             {"issue": 5, "phase": "log_pending", "telemetry": {"run_log": {"issue": 5}}}):
    s = st.merge_patch(s, {"lanes": [lane]}, now=NOW)
print("lanes before:", json.dumps(s["lanes"], sort_keys=True))
try:
    out = st.merge_patch(s, {"lanes": []}, now=NOW)
except st.InputError as exc:
    print("HOLDS: refused --", exc)
    sys.exit(0)
print('patch {"lanes": []} -> lanes after:', out["lanes"])
again = st.merge_patch(out, {"lanes": [{"issue": 5, "phase": "planned", "branch": "fix/5-x"}]},
                       now=NOW)
print("issue 5 re-added   ->", json.dumps(again["lanes"], sort_keys=True))
if out["lanes"] == []:
    print("COUNTEREXAMPLE: a log_pending lane and its telemetry.run_log were dropped by []")
    sys.exit(1)
print("HOLDS")
