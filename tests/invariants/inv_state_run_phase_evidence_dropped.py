#!/usr/bin/env python3
"""INVARIANT (gi-state.py): while the top-level phase is review/fix/merge the state carries the PR
  under review -- "phase: 'review' requires current.pr (the PR under review)".
RELIED ON AT: src/shared/scripts/gi-state.py:920-927 (checked ONLY when the patch names
  "phase"), versus :801-802 and :839-841 where lane and current evidence is re-checked on every
  patch that touches the record.
STATUS: COUNTEREXAMPLE.
MINIMAL INPUT: state {phase "review", current {issue 1, phase review, pr 77}}; patch
  {"current": null}.
OBSERVED: accepted; persisted state has phase "review" and current null.
EXPECTED: exit 3 (the same refusal the patch {"phase": "review"} gets on a state whose current
  is null), or the run phase forced out of review/fix/merge.
CONSEQUENCE: a resume is handed "phase: review" with no PR to review -- the "phase it cannot
  honor" the evidence rule exists to prevent (lines 757-760).  Reachable from the documented
  CLI in one call; phase-0-lock-resume.md:67 documents the bare {"current": null} patch.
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
s = st.merge_patch(s, {"phase": "review", "current": {"issue": 1, "phase": "review", "pr": 77}},
                   now=NOW)
# control: naming the phase on a current-less state IS refused
control = st.merge_patch(st.normalize_init({}, now=NOW), {"phase": "triage"}, now=NOW)
try:
    st.merge_patch(control, {"phase": "review"}, now=NOW)
    control_refused = False
except st.InputError as exc:
    control_refused = True
    print("control  {'phase':'review'} on current=null ->", exc)
patch = {"current": None}
try:
    out = st.merge_patch(s, patch, now=NOW)
except st.InputError as exc:
    print("HOLDS: refused --", exc)
    sys.exit(0)
print("patch", json.dumps(patch), "-> phase:", out["phase"], "current:", out["current"])
if control_refused and out["phase"] in ("review", "fix", "merge") and out["current"] is None:
    print("COUNTEREXAMPLE: run phase 'review' persisted with no current.pr")
    sys.exit(1)
print("HOLDS")
