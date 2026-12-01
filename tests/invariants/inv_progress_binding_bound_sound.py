#!/usr/bin/env python3
"""INVARIANT (gi-progress.py): the --read binding verdict never fails open -- "bound" is returned
  only when ALL of these hold: the executor (user, uid, host) is the recorded one; the workspace
  is not missing and its status is readable; the recorded head and the live head are both known
  and the live head is equal to or a descendant of the recorded one; a branch_only host is
  clean; the lane identity matches (and inside a lane the workspace is "here"); and a moved head
  or dirty tree is tolerated only while the high-water mark is a step that commits.
RELIED ON AT: src/shared/scripts/gi-progress.py:848-904 (binding), :103-117 (the documented
  rule), :195 (COMMIT_STEPS).
STATUS: PROVED over the complete space of ABSTRACT MEASUREMENT OUTCOMES, driving the REAL
  binding() with its git-measuring helpers stubbed (executor, toplevel, worktrees,
  current_branch, rev, _git merge-base, is_dirty, lane_from_env).
DOMAIN (all combinations, count printed): recorded executor {same, other user, other uid, other
  host, empty} x workspace {here, here-detached, elsewhere, elsewhere-with-top-among-holders,
  branch_only, missing, detached-missing} x recorded head {null, sha} x live head {unreadable,
  equal, descendant, unrelated} x dirty {unreadable, dirty, clean} x env lane {none, invalid,
  L1, L2} x recorded lane {none, L1} x every (skill, step) = 100,800 calls, each compared with
  an independently written oracle of the documented rule; verdict, reasons and workspace must
  all match.
WHAT THIS DOES NOT COVER -- read before trusting the word PROVED: (1) the stubbed helpers
  themselves: whether toplevel/worktrees/rev/is_dirty report git's state correctly is outside
  the proof (is_dirty's porcelain parsing in particular).  (2) binding() depends on the
  helpers' values only through ==, truthiness and membership (read at lines 851-895); the
  enumeration covers every outcome CLASS of those comparisons, with one concrete value per
  class, not every string.  (3) The oracle is my reading of the docstring; agreeing with it
  shows the code implements that reading on every class, not that the rule is the right rule.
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

import itertools
import types

pg = load("gi-progress")
HERE = {"user": "u", "uid": 501, "host": "h"}
EXECUTORS = {"same": dict(HERE), "user": dict(HERE, user="x"), "uid": dict(HERE, uid=0),
             "host": dict(HERE, host="other"), "empty": {}}
TOP, OLD, OTHER = "/w/main", "/w/old", "/w/other"
BR = "fix/1-x"
REC_SHA, DESC_SHA, UNREL_SHA = "a" * 40, "b" * 40, "c" * 40
L1 = {"lane_id": "l1", "event_id": "e1", "base_sha": "d" * 40, "worktree_path": TOP}
L2 = dict(L1, lane_id="l2")
WORKSPACES = ("here", "here_detached", "elsewhere", "elsewhere_top", "branch_only", "missing",
              "detached_missing")
LIVE = ("unreadable", "equal", "descendant", "unrelated")
DIRTY = (None, True, False)
ENV_LANES = (None, "invalid", "L1", "L2")
REC_LANES = (None, "L1")
bad = []
calls = 0
bound = 0


def install(ws, live, dirty, env_lane):
    live_sha = {"unreadable": None, "equal": REC_SHA, "descendant": DESC_SHA,
                "unrelated": UNREL_SHA}[live]
    pg.executor = lambda: dict(HERE)
    pg.toplevel = lambda: TOP
    cur = {"here": BR, "here_detached": "HEAD", "elsewhere": "main", "elsewhere_top": BR,
           "branch_only": "main", "missing": "main", "detached_missing": "HEAD"}[ws]
    pg.current_branch = lambda cwd=None: cur
    trees = {"here": [(TOP, BR)], "here_detached": [(TOP, None)],
             "elsewhere": [(TOP, "main"), (OTHER, BR)], "elsewhere_top": [(OTHER, BR), (TOP, BR)],
             "branch_only": [(TOP, "main")], "missing": [(TOP, "main")],
             "detached_missing": [(TOP, None)]}[ws]
    pg.worktrees = lambda: list(trees)

    def rev(ref, cwd=None):
        if ref.startswith("refs/heads/"):
            return live_sha if ws == "branch_only" else None
        return live_sha
    pg.rev = rev

    def git(*args, cwd=None, check=True):
        assert args[:2] == ("merge-base", "--is-ancestor"), args
        return types.SimpleNamespace(returncode=0 if (args[2], args[3]) == (REC_SHA, DESC_SHA) else 1)
    pg._git = git
    pg.is_dirty = lambda path: dirty
    lane = {None: None, "invalid": {"invalid": True}, "L1": dict(L1), "L2": dict(L2)}[env_lane]
    pg.lane_from_env = lambda strict: lane


def oracle(skill, step, ex, ws, rec_head, live, dirty, env_lane, rec_lane):
    workspace = {"here": "here", "here_detached": "here", "elsewhere": "elsewhere",
                 "elsewhere_top": "elsewhere", "branch_only": "branch_only", "missing": "missing",
                 "detached_missing": "missing"}[ws]
    if ws == "branch_only" and live == "unreadable":
        workspace = "missing"                 # the branch tip IS the existence test (line 860)
    if workspace == "missing":
        live, dirty = "unreadable", None      # nothing is measured without a host
    relation = None
    if rec_head and live != "unreadable":
        relation = {"equal": "equal", "descendant": "descendant", "unrelated": "other"}[live]
    reasons = []
    if ex != "same":
        reasons.append("executor")
    if workspace == "missing" or dirty is None:
        reasons.append("workspace")
    elif relation not in ("equal", "descendant"):
        reasons.append("head")
    if workspace == "branch_only" and dirty:
        reasons.append("dirty")
    in_lane = env_lane is not None
    lanes_agree = (env_lane is None and rec_lane is None) or (env_lane == "L1" and rec_lane == "L1")
    if not lanes_agree or (in_lane and workspace != "here"):
        reasons.append("lane")
    moved = relation == "descendant" or (bool(dirty) and workspace != "branch_only")
    if moved and step not in pg.COMMIT_STEPS[skill]:
        reasons.append("moved")
    return workspace, reasons


for skill in pg.SKILLS:
    for step in list(pg.STEPS[skill]) + [pg.CLOSING]:
        for ex, ws, rec_head, live, dirty, env_lane, rec_lane in itertools.product(
                EXECUTORS, WORKSPACES, (None, REC_SHA), LIVE, DIRTY, ENV_LANES, REC_LANES):
            install(ws, live, dirty, env_lane)
            record = {"executor": EXECUTORS[ex], "branch": "HEAD" if "detached" in ws else BR,
                      "toplevel": TOP if ws in ("here", "here_detached") else OLD,
                      "head": rec_head, "step": step,
                      "lane": dict(L1) if rec_lane else None}
            got = pg.binding(record, skill)
            want_ws, want_reasons = oracle(skill, step, ex, ws, rec_head, live, dirty, env_lane,
                                           rec_lane)
            calls += 1
            want_verdict = "stale" if want_reasons else "bound"
            bound += got["verdict"] == "bound"
            if (got["verdict"], got["reasons"], got["workspace"]) != (want_verdict, want_reasons,
                                                                      want_ws):
                bad.append((skill, step, ex, ws, rec_head, live, dirty, env_lane, rec_lane, got))

if bad or bound == 0 or bound == calls:
    print("COUNTEREXAMPLE (or vacuous run)", bound, calls, bad[:3])
    sys.exit(1)
print(f"PROVED over abstract measurement outcomes: {calls} binding() calls match the documented "
      f"rule exactly ({bound} bound, {calls - bound} stale), 0 mismatches")
