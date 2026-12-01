#!/usr/bin/env python3
"""INVARIANT (gi-state.py): the evidence that lets a phase be recorded belongs to the record that
  claims it -- "a phase that claims progress must carry its evidence: an integer pr for
  returned/review/fix/merge".  A current for issue N at review/merge carries issue N's PR.
RELIED ON AT: src/shared/scripts/gi-state.py (merge_patch: a patch naming another issue starts a
  fresh current record; _validate_current_phase and _require_evidence read the merged record).
RULE: current merges key by key within one issue only.  A patch that names a different issue
  starts from an empty record, so nothing of the previous issue (its pr, outcome, branch) can
  satisfy the new record's evidence gate.
CHECKS: state.current = {issue 1, phase review, pr 77, outcome "merged"}; the patch
  {"current": {"issue": 2, "phase": "review"}} must be refused with "requires an integer pr" and
  leave the state untouched.  Controls: a same-issue patch {"phase": "merge", "current":
  {"phase": "merge"}} keeps pr 77, and a new issue that names its own pr gets no outcome from
  issue 1.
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
s = st.merge_patch(s, {"phase": "review",
                       "current": {"issue": 1, "phase": "review", "pr": 77, "outcome": "merged"}},
                   now=NOW)
patch = {"current": {"issue": 2, "phase": "review"}}
before = copy.deepcopy(s)
failures = []
print("state.current before:", json.dumps(s["current"], sort_keys=True))
print("patch               :", json.dumps(patch))
try:
    s2 = st.merge_patch(s, patch, now=NOW)
    print("state.current after :", json.dumps(s2["current"], sort_keys=True))
    failures.append("issue 2 was accepted at review on issue 1's pr")
except st.InputError as exc:
    print("refused             :", exc)
    if "requires an integer pr" not in str(exc):
        failures.append(f"refused for the wrong reason: {exc}")
if s != before:
    failures.append("the refused patch mutated the state")

same = st.merge_patch(s, {"phase": "merge", "current": {"phase": "merge"}}, now=NOW)
print("control same issue  :", json.dumps(same["current"], sort_keys=True))
if same["current"].get("pr") != 77:
    failures.append("control: a same-issue patch lost its own pr")
other = st.merge_patch(s, {"current": {"issue": 2, "phase": "review", "pr": 88}}, now=NOW)
print("control new issue   :", json.dumps(other["current"], sort_keys=True))
if other["current"].get("pr") != 88 or other["current"].get("outcome") is not None:
    failures.append("control: a new issue inherited issue 1's outcome")
if failures:
    print("COUNTEREXAMPLE:", "; ".join(failures))
    sys.exit(1)
print("FIXED: a patch naming another issue starts a fresh current record; evidence is never inherited")
