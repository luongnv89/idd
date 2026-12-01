#!/usr/bin/env python3
"""INVARIANT (gi-state.py): "--unlock releases the lock (only this run's, unless --force)" -- a
  process that does not own the lock cannot release a live run's lock without --force.
RELIED ON AT: src/shared/scripts/gi-state.py (docstring, --unlock; _run_unlock_locked and
  _live_foreign_owner); src/skills/auto-pilot/references/preflight.md (*Release on every exit
  path*); src/skills/auto-pilot/SKILL.source.md (*Stop Conditions*).
RULE: the run id alone does not prove ownership, because a run refused by --lock reads the live
  run's id from the shared state file.  While the lock names a live owner pid on this host,
  --unlock without --force releases it only for that --pid.
CHECKS: run A takes the lock with a live pid and writes its state (lock -> init, as documented).
  Run B's --lock is refused (exit 3).  B then runs the plain --unlock: it must exit 3 and leave
  A's lock byte-identical, so B's next --lock is still refused.  Control: A's own
  --unlock --pid <A's pid> releases the lock.  The refusal names the live run and offers no
  --force hint: the refused run has no lock to release.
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
    lock_path = os.path.join(d, "run.lock")
    live = str(os.getpid())  # run A's owner: this process, alive for the whole trace
    a_lock = cli("gi-state.py", ["--lock", "--dir", d, "--pid", live])
    a_init = cli("gi-state.py", ["--init", "--dir", d], b"{}")
    b_lock = cli("gi-state.py", ["--lock", "--dir", d, "--pid", "1"])
    lock_before = open(lock_path, "rb").read()
    b_unlock = cli("gi-state.py", ["--unlock", "--dir", d])
    lock_after = open(lock_path, "rb").read() if os.path.exists(lock_path) else None
    b_relock = cli("gi-state.py", ["--lock", "--dir", d, "--pid", "1"])
    a_unlock = cli("gi-state.py", ["--unlock", "--dir", d, "--pid", live])
    assert a_lock[0] == 0 and a_init[0] == 0, (a_lock, a_init)
    assert b_lock[0] == 3, ("precondition: B must be refused", b_lock)
    print("A --lock --pid <live>      ->", a_lock[0], a_lock[1].strip())
    print("B --lock --pid 1           ->", b_lock[0], b_lock[2].strip())
    print("B --unlock (no --force)    ->", b_unlock[0], b_unlock[2].strip())
    print("B --lock --pid 1           ->", b_relock[0], b_relock[2].strip())
    print("A --unlock --pid <live>    ->", a_unlock[0], a_unlock[1].strip())
failures = []
if b_unlock[0] != 3 or "no lock to release" not in b_unlock[2]:
    failures.append("B's plain --unlock was not refused with exit 3")
if lock_after != lock_before:
    failures.append("B's --unlock changed or removed A's lock file")
if b_relock[0] != 3:
    failures.append("B took the lock while A was alive")
if a_unlock[0] != 0 or json.loads(a_unlock[1]).get("status") != "released":
    failures.append("control: the owner's --unlock --pid did not release its own lock")
if failures:
    print("COUNTEREXAMPLE:", "; ".join(failures))
    sys.exit(1)
print("FIXED: --unlock without --force releases a live lock only for its owner pid")
