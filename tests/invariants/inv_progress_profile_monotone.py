#!/usr/bin/env python3
"""INVARIANT (gi-progress.py): "profile only moves light -> full" -- no accepted --write turns a
  stored "full" profile back into "light" (a light-profile resume cannot shed the full
  pipeline's obligations), and the cycle counters agree with the SMT model.
RELIED ON AT: src/shared/scripts/gi-progress.py:589-590 (profile vocabulary), :709-712 (_merge).
STATUS: PROVED by exhaustive enumeration with the REAL validate_patch + _merge.
DOMAIN: both skills x stored profile {absent, "light", "full"} x patch profile {absent, "light",
  "full"} = 18 writes: the complete domain, because validate_patch admits no other profile value
  (line 589; ten other values are checked to be refused, which is a sample) and screen()
  re-validates the stored one on load (line 778).
ALSO (supporting evidence only, not part of the proof): the transcription used in
  inv_progress_counters_monotone.smt2 is compared with the real _merge for old, new in 0..12
  and old absent, for cycle (reviewer) and qa.cycle (resolver), and z3 is run on that file.
NOT COVERED: --start replaces the record and may set "light" again.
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
writes = 0
for skill in pg.SKILLS:
    for bad in ("Full", "", None, 1, True, ["full"], {"p": 1}, "medium", "light ", 0.5):
        try:
            pg.validate_patch({"profile": bad}, skill, "write")
            fails.append(("profile admitted", bad))
        except pg.InvalidInput:
            pass
    for stored in (None, "light", "full"):
        for patched in (None, "light", "full"):
            rec = pg._blank(skill, 1, NOW)
            if stored is not None:
                rec["profile"] = stored
            patch = {} if patched is None else {"profile": patched}
            pg.validate_patch(patch, skill, "write")
            writes += 1
            try:
                out = pg._merge(rec, patch, skill, MEASURED, NOW, "write")
            except pg.InvalidInput:
                if not (stored == "full" and patched == "light"):
                    fails.append(("refused a legal move", skill, stored, patched))
                continue
            if stored == "full" and out.get("profile") != "full":
                fails.append(("full was lowered", skill, stored, patched, out.get("profile")))
            if out.get("profile") != (patched if patched is not None else stored):
                fails.append(("unexpected stored profile", skill, stored, patched))

# --- supporting evidence for the SMT file
here = os.path.dirname(os.path.abspath(__file__))
z3 = subprocess.run(["z3", os.path.join(here, "inv_progress_counters_monotone.smt2")],
                    capture_output=True, text=True).stdout.strip()
grid = 0
for old in [None] + list(range(13)):
    for new in [None] + list(range(13)):
        # reviewer cycle: model says refused iff old is int and new < old
        if new is not None:
            rec = pg._blank("issue-pr-review", 1, NOW)
            if old is not None:
                rec["cycle"] = old
            try:
                out = pg._merge(rec, {"cycle": new}, "issue-pr-review", MEASURED, NOW, "write")
                ok, val = True, out["cycle"]
            except pg.InvalidInput:
                ok, val = False, None
            grid += 1
            if ok != (not (old is not None and new < old)) or (ok and val != new):
                fails.append(("cycle model mismatch", old, new, ok, val))
        # resolver qa.cycle: patch qa names cycle or not
        rec = pg._blank("issue-resolver", 1, NOW)
        if old is not None:
            rec["qa"] = {"cycle": old}
        qa = {"ceiling": 3} if new is None else {"cycle": new}
        try:
            out = pg._merge(rec, {"qa": qa}, "issue-resolver", MEASURED, NOW, "write")
            ok, val = True, out["qa"].get("cycle")
        except pg.InvalidInput:
            ok, val = False, None
        grid += 1
        q_new = new if new is not None else old
        refused = old is not None and q_new < old
        if ok == refused or (ok and val != q_new):
            fails.append(("qa.cycle model mismatch", old, new, ok, val))
if z3 != "unsat":
    fails.append(("z3 did not answer unsat", z3))
if fails:
    print("COUNTEREXAMPLE", fails[:10])
    sys.exit(1)
print(f"PROVED: profile never moves full -> light over all {writes} (skill, stored, patch) writes; "
      f"counters SMT file: z3 {z3}, model agrees with the real _merge on {grid} grid points")
