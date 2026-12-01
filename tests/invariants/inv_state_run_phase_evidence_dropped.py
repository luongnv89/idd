#!/usr/bin/env python3
"""INVARIANT (gi-state.py): while the top-level phase is review/fix/merge the state carries the PR
  under review -- "phase: 'review' requires current.pr (the PR under review)".
RELIED ON AT: src/shared/scripts/gi-state.py (merge_patch: the run-phase evidence check runs on
  every patch that names phase or current, after current merges).
RULE: a patch that clears or replaces current cannot leave a run phase of review/fix/merge
  without current.pr, exactly as naming that phase on a current-less state is refused.
CHECKS: state {phase "review", current {issue 1, phase review, pr 77}}; the patch
  {"current": null} must be refused with "requires current.pr" and leave the state untouched.
  Controls: {"phase": "review"} on a current-less state is still refused, and the documented
  end-of-iteration patch {"phase": "triage", "current": null} is still accepted.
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
s = st.merge_patch(s, {"phase": "review", "current": {"issue": 1, "phase": "review", "pr": 77}},
                   now=NOW)
failures = []
# control: naming the phase on a current-less state IS refused
control = st.merge_patch(st.normalize_init({}, now=NOW), {"phase": "triage"}, now=NOW)
try:
    st.merge_patch(control, {"phase": "review"}, now=NOW)
    failures.append("control: {'phase':'review'} on current=null was accepted")
except st.InputError as exc:
    print("control  {'phase':'review'} on current=null ->", exc)
patch = {"current": None}
before = copy.deepcopy(s)
try:
    out = st.merge_patch(s, patch, now=NOW)
    print("patch", json.dumps(patch), "-> phase:", out["phase"], "current:", out["current"])
    failures.append("run phase 'review' persisted with no current.pr")
except st.InputError as exc:
    print("patch", json.dumps(patch), "-> refused:", exc)
    if "requires current.pr" not in str(exc):
        failures.append(f"refused for the wrong reason: {exc}")
if s != before:
    failures.append("the refused patch mutated the state")
end = st.merge_patch(s, {"phase": "triage", "current": None}, now=NOW)
print("control end-of-iteration ->", end["phase"], end["current"])
if end["phase"] != "triage" or end["current"] is not None:
    failures.append("control: the end-of-iteration clear was not accepted")
if failures:
    print("COUNTEREXAMPLE:", "; ".join(failures))
    sys.exit(1)
print("FIXED: a run phase of review/fix/merge never persists without current.pr")
