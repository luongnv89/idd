#!/usr/bin/env python3
"""INVARIANT (gi-progress.py): "A review-only patch carrying an effect or entering step 6 is exit 3,
  because a review-only run never fixes, pushes, edits or merges" -- no review-only record ever
  shows step 6 as its mark, as its current step, or in completed, and none carries an effect.
RELIED ON AT: src/shared/scripts/gi-progress.py:754-759 (_review_only_guard), :940-942 (applied
  to --start and --write before anything else), :189-193 (FORWARD lets the mark go 5 -> 7).
STATUS: PROVED by exhaustive exploration with the REAL validate_patch + _review_only_guard +
  _merge, in the order start_or_write applies them.
DOMAIN: every review-only state reachable from --start with any admitted step, times every
  admitted step (1..7, "closing"); plus the guard against every effect the reviewer vocabulary
  allows: 3 kinds x 2 states x key {absent, {}} = 12 patches, on --start and --write (24 calls).
NOT COVERED: effect.key contents beyond those two shapes (the guard tests only the presence of
  the "effect" key, line 756 -- read, not enumerated).  A fix-mode record at the same PR number
  is a different file and may hold step 6.  A review-only record FILE edited by hand to step 6
  still loads (screen() does not know the record's mode forbids 6, lines 765-816).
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

pg = load("gi-progress")
NOW = "2026-01-01T00:00:00Z"
SKILL = "issue-pr-review"
MEASURED = {"head": "a" * 40, "branch": "fix/1-x", "toplevel": "/w", "lane": None,
            "executor": {"user": "u", "uid": 1, "host": "h"}}
inputs = list(pg.STEPS[SKILL]) + [pg.CLOSING]
fails = []


def apply(rec, patch, mode):
    """start_or_write lines 940-950/959, minus git and the disk."""
    pg.validate_patch(patch, SKILL, mode)
    pg._review_only_guard(patch)
    base = pg._blank(SKILL, 1, NOW, "review-only") if mode == "start" else rec
    return pg._merge(base, patch, SKILL, MEASURED, NOW, mode)


seen, todo, writes = {}, [], 0
for s in inputs:
    try:
        rec = apply(None, {"step": s}, "start")
    except pg.InvalidInput:
        if s != 6:
            fails.append(("start refused", s))
        continue
    if s == 6:
        fails.append(("start at 6 accepted",))
    k = (rec["step"], rec["current"], tuple(rec["completed"]))
    seen[k] = rec
    todo.append(rec)
while todo:
    rec = todo.pop()
    if rec.get("mode") != "review-only":
        fails.append(("mode lost", rec))
    if rec["step"] == 6 or rec["current"] == 6 or 6 in rec["completed"] or "effect" in rec:
        fails.append(("step 6 or effect present", rec["step"], rec["current"], rec["completed"]))
    for x in inputs:
        writes += 1
        try:
            new = apply(rec, {"step": x}, "write")
        except pg.InvalidInput:
            continue
        if x == 6:
            fails.append(("write of step 6 accepted", rec["step"]))
        k = (new["step"], new["current"], tuple(new["completed"]))
        if k not in seen:
            seen[k] = new
            todo.append(new)

effects = 0
some = next(iter(seen.values()))
for kind in sorted(pg.EFFECT_KINDS[SKILL]):
    for state in ("intent", "done"):
        for extra in ({}, {"key": {}}):
            patch = {"effect": dict({"kind": kind, "state": state}, **extra)}
            for mode in ("start", "write"):
                effects += 1
                try:
                    apply(some, patch, mode)
                    fails.append(("effect accepted", patch, mode))
                except pg.InvalidInput:
                    pass

if not seen or fails:
    print("COUNTEREXAMPLE", fails[:10])
    sys.exit(1)
print(f"PROVED: no review-only record reaches step 6 or carries an effect; "
      f"{len(seen)} reachable states x {len(inputs)} steps = {writes} writes, {effects} effect patches refused")
