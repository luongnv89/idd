#!/usr/bin/env python3
"""INVARIANT (gi-state.py): the evidence that lets a phase be recorded belongs to the record that
  claims it -- "a phase that claims progress must carry its evidence: an integer pr for
  returned/review/fix/merge" (docstring lines 39-46).  A current for issue N at review/merge
  carries issue N's PR.
RELIED ON AT: src/shared/scripts/gi-state.py:903-918 (merge_patch merges the patch INTO the
  previous current even when current.issue changes), :812-813 (same_record only resets the
  prior phase), :754-778 (_require_evidence reads the merged record).
STATUS: COUNTEREXAMPLE.
MINIMAL INPUT: state.current = {issue 1, phase review, pr 77, outcome "merged"}; patch
  {"current": {"issue": 2, "phase": "review"}}.
OBSERVED: accepted; current = {issue 2, phase review, pr 77, outcome "merged"} -- issue 2
  passes the "review requires an integer pr" gate on issue 1's PR, and the follow-up patch
  {"phase":"merge","current":{"phase":"merge"}} is accepted too.
EXPECTED: exit 3 "current.phase: phase 'review' requires an integer pr" (issue 2 has none), or
  the stale pr/outcome/branch/title dropped when current.issue changes.
CONSEQUENCE: evidence gate fails open; a resume reads "issue 2 is at merge on PR 77" and would
  re-review / merge the wrong PR.  Reachability: the documented checkpoints avoid it by naming
  every key with null (phase-2-resolve.md:85) and by clearing current at the end of an
  iteration (phase-5-merge.md:566); it needs one checkpoint that names a new issue without
  naming pr while the previous current was not cleared (the "iteration ended before its
  end-of-iteration checkpoint cleared current" case phase-0-lock-resume.md:55-60 describes).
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
s = st.merge_patch(s, {"phase": "review",
                       "current": {"issue": 1, "phase": "review", "pr": 77, "outcome": "merged"}},
                   now=NOW)
patch = {"current": {"issue": 2, "phase": "review"}}
try:
    s2 = st.merge_patch(s, patch, now=NOW)
except st.InputError as exc:
    print("HOLDS: refused --", exc)
    sys.exit(0)
print("state.current before:", json.dumps(s["current"], sort_keys=True))
print("patch               :", json.dumps(patch))
print("state.current after :", json.dumps(s2["current"], sort_keys=True))
try:
    s3 = st.merge_patch(s2, {"phase": "merge", "current": {"phase": "merge"}}, now=NOW)
    print("then phase->merge   :", s3["phase"], json.dumps(s3["current"], sort_keys=True))
except st.InputError as exc:
    print("then phase->merge refused:", exc)
cur = s2["current"]
if cur["issue"] == 2 and cur.get("pr") == 77:
    print("COUNTEREXAMPLE: issue 2 satisfied the pr-evidence gate with issue 1's pr 77")
    sys.exit(1)
print("HOLDS")
