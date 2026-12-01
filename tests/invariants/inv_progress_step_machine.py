#!/usr/bin/env python3
"""INVARIANT (gi-progress.py): the step record is a monotone high-water-mark machine --
  (1) "step" (the mark) never moves down, on any write;
  (2) "current" is always the step named by the last accepted write;
  (3) a step at or below the mark is always accepted and changes neither mark nor "completed";
  (4) above the mark only FORWARD[skill][mark] or "closing" is accepted; a refused write leaves
      the record untouched;
  (5) "completed" grows by exactly the mark being left, is strictly increasing, holds no
      duplicate, nothing at or above the mark, and never "closing";
  (6) "closing" is absorbing;
  (7) from the DEFAULT start (the skill's first step): the resolver's completed list is exactly
      every step below its mark (no step is skipped), and the reviewer reaches mark 7 only
      through mark 3.
RELIED ON AT: src/shared/scripts/gi-progress.py:183-193 (STEPS, FORWARD), :444-446 (_step),
  :671-684 (_rank, _advance), :687-693 (_merge), :895-899 (binding reads the mark, not current).
STATUS: PROVED by exhaustive exploration of the complete reachable state space with the REAL
  validate_patch + _merge (which calls the real _advance).
DOMAIN: per skill, every state (step, current, completed) reachable from --start with any legal
  step (and separately from the default start), times every step value validate_patch admits
  (STEPS[skill] + "closing").  Sizes are printed.  A step outside that set is refused at line
  445-446; 12 out-of-domain representatives (floats, bools, strings, negatives) are checked to
  be refused, which is a sample, not an enumeration.
NOT COVERED: --start with {"step": N} begins at ANY step with completed == [] (line 691), so
  property (7) does not hold for records started that way: the script lets a fresh record claim
  step 5 / 7 / closing with nothing completed.  The record is "a hint, never an authority", and
  nothing here says a step was really performed.  A record edited on disk is only screened for
  step/current membership (lines 779-780), not for completed's contents.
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
MEASURED = {"head": "a" * 40, "branch": "fix/1-x", "toplevel": "/w", "lane": None,
            "executor": {"user": "u", "uid": 1, "host": "h"}}
fails = []
report = []


def key(rec):
    return (rec["step"], rec["current"], tuple(rec["completed"]))


def rank(step):
    return 100 if step == pg.CLOSING else step


for skill in pg.SKILLS:
    inputs = list(pg.STEPS[skill]) + [pg.CLOSING]
    for bad in (-1, 8, 99, 1.0, 3.5, True, False, "1", "Closing", None, [1], {"a": 1}):
        if bad in inputs and not isinstance(bad, (bool, float)):
            continue
        try:
            pg.validate_patch({"step": bad}, skill, "write")
            fails.append((skill, "out-of-domain step admitted", bad))
        except pg.InvalidInput:
            pass
        except TypeError:
            pass  # unhashable: refused by a crash path, reported in inv_progress_invalid_patch_exit3.py
    for origin in ("any-start", "default-start"):
        starts = inputs if origin == "any-start" else [None]
        seen, todo = {}, []
        for s in starts:
            patch = {} if s is None else {"step": s}
            pg.validate_patch(patch, skill, "start")
            rec = pg._merge(pg._blank(skill, 1, NOW), patch, skill, MEASURED, NOW, "start")
            if key(rec) not in seen:
                seen[key(rec)] = rec
                todo.append(rec)
        transitions = 0
        while todo:
            rec = todo.pop()
            mark, done = rec["step"], list(rec["completed"])
            # state invariants (5)
            if done != sorted(set(done), key=rank) or len(done) != len(set(done)):
                fails.append((skill, origin, "completed not strictly increasing", key(rec)))
            if any(rank(c) >= rank(mark) for c in done) or pg.CLOSING in done:
                fails.append((skill, origin, "completed holds the mark or above", key(rec)))
            if origin == "default-start":
                if skill == "issue-resolver" and mark != pg.CLOSING and done != list(range(mark)):
                    fails.append((skill, origin, "resolver skipped a step", key(rec)))
                if skill == "issue-pr-review" and mark == 7 and 3 not in done:
                    fails.append((skill, origin, "reviewer reached 7 without 3", key(rec)))
            for x in inputs:
                before = json.dumps(rec, sort_keys=True)
                pg.validate_patch({"step": x}, skill, "write")
                try:
                    new = pg._merge(rec, {"step": x}, skill, MEASURED, NOW, "write")
                    accepted = True
                except pg.InvalidInput:
                    accepted = False
                transitions += 1
                if json.dumps(rec, sort_keys=True) != before:
                    fails.append((skill, origin, "input record mutated", key(rec), x))
                rewalk = rank(x) <= rank(mark)
                forward = x == pg.CLOSING or x in pg.FORWARD[skill].get(mark, set())
                if accepted != (rewalk or forward):
                    fails.append((skill, origin, "acceptance", key(rec), x, accepted))
                if not accepted:
                    continue
                if new["current"] != x:
                    fails.append((skill, origin, "current != last write", key(rec), x))
                if rank(new["step"]) < rank(mark):
                    fails.append((skill, origin, "mark moved down", key(rec), x))
                if rewalk and (new["step"] != mark or new["completed"] != done):
                    fails.append((skill, origin, "re-walk changed mark/completed", key(rec), x))
                if not rewalk and (new["step"] != x or new["completed"] != done + [mark]):
                    fails.append((skill, origin, "forward edge bookkeeping", key(rec), x))
                if mark == pg.CLOSING and new["step"] != pg.CLOSING:
                    fails.append((skill, origin, "closing not absorbing", key(rec), x))
                if key(new) not in seen:
                    seen[key(new)] = new
                    todo.append(new)
        report.append(f"{skill}/{origin}: {len(seen)} states x {len(inputs)} inputs = {transitions} writes")

if fails:
    print("COUNTEREXAMPLE", fails[:10])
    sys.exit(1)
print("PROVED: step machine monotone and bookkeeping exact; " + "; ".join(report))
