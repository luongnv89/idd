#!/usr/bin/env python3
"""INVARIANT (gi-state.py): "--unlock releases the lock (only this run's, unless --force)" -- a
  process that does not own the lock cannot release a live run's lock without --force.
RELIED ON AT: src/shared/scripts/gi-state.py:63 (docstring), :1543-1573 (_run_unlock_locked),
  :1385-1399 (_resolve_run_id reads the id from the SHARED state file);
  src/skills/auto-pilot/references/preflight.md:118 and :153-158;
  src/skills/auto-pilot/SKILL.source.md:317 ("Release the run lock on every exit path -- every
  row above", and one of those rows is "Run lock held by a live run").
STATUS: COUNTEREXAMPLE.
TRACE: run A takes the lock with a live pid and writes its state (lock -> init, as documented).
  Run B's --lock is refused (exit 3, held by a live run).  B then runs the plain documented
  release, gi-state.py --unlock: the "this run's id" is read from run-state.json, which is A's,
  so it matches A's lock and the lock is released.  B's next --lock is "acquired" while A is
  still alive.  The ownership test here is run id only; --resume's _owns_lock (lines 1071-1082)
  also requires the owner pid and host, --unlock does not (it has no --pid check at all).
CONSEQUENCE: mutual exclusion fails open without --force; two /auto-pilot runs can mutate one
  working tree.  Reachable from the documented CLI by any second run that follows "release on
  every exit path" after being refused.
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

import tempfile

with tempfile.TemporaryDirectory(prefix="inv-state-") as tmp:
    d = os.path.join(tmp, "idd")
    live = str(os.getpid())  # run A's owner: this process, alive for the whole trace
    a_lock = cli("gi-state.py", ["--lock", "--dir", d, "--pid", live])
    a_init = cli("gi-state.py", ["--init", "--dir", d], b"{}")
    b_lock = cli("gi-state.py", ["--lock", "--dir", d, "--pid", "1"])
    b_unlock = cli("gi-state.py", ["--unlock", "--dir", d])
    b_relock = cli("gi-state.py", ["--lock", "--dir", d, "--pid", "1"])
    assert a_lock[0] == 0 and a_init[0] == 0, (a_lock, a_init)
    assert b_lock[0] == 3, ("precondition: B must be refused", b_lock)
    released = b_unlock[0] == 0 and json.loads(b_unlock[1]).get("status") == "released"
    stolen = b_relock[0] == 0 and json.loads(b_relock[1]).get("status") == "acquired"
    print("A --lock --pid <live>   ->", a_lock[0], a_lock[1].strip())
    print("B --lock --pid 1        ->", b_lock[0], b_lock[2].strip())
    print("B --unlock (no --force) ->", b_unlock[0], b_unlock[1].strip())
    print("B --lock --pid 1        ->", b_relock[0], b_relock[1].strip())
if released and stolen:
    print("COUNTEREXAMPLE: a non-owner released a live run's lock without --force and took it")
    sys.exit(1)
print("HOLDS: the non-owner could not release the live lock")
