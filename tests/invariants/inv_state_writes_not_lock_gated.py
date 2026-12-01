#!/usr/bin/env python3
"""INVARIANT (gi-state.py): the run lock gives mutual exclusion over the run state -- a process
  whose --lock was refused (exit 3, "a stop ... do not perform the refused write by hand")
  cannot mutate or replace the live run's state.
RELIED ON AT: src/shared/scripts/gi-state.py (run_init and run_update check
  _live_foreign_owner under _state_guard before writing).
RULE: while the lock names a live owner pid on this host, --update from any other --pid exits 3,
  and --init exits 3 when a state file already exists (it would replace the live run's state).
  A lock with no known owner (pid 0) or a dead owner carries no ownership signal and gates
  nothing.
CHECKS: A: --lock --pid <live>, --init, --update processed[#42].  B: --lock --pid 1 -> exit 3.
  B: --update --pid 1 {"skip_list":[7]} and B: --init {} must both exit 3 naming the owner, and
  A's state must read back unchanged (processed [#42], skip_list []).  Control: A's own
  --update --pid <live> still exits 0 afterwards.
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
    live = str(os.getpid())
    a = [cli("gi-state.py", ["--lock", "--dir", d, "--pid", live]),
         cli("gi-state.py", ["--init", "--dir", d], b"{}"),
         cli("gi-state.py", ["--update", "--dir", d, "--pid", live],
             b'{"processed": [{"issue": 42, "outcome": "merged", "pr": 87}]}')]
    assert [x[0] for x in a] == [0, 0, 0], a
    a_run = json.loads(a[0][1])["lock"]["run_id"]
    state_before = open(os.path.join(d, "run-state.json"), "rb").read()
    b_lock = cli("gi-state.py", ["--lock", "--dir", d, "--pid", "1"])
    assert b_lock[0] == 3, b_lock
    b_update = cli("gi-state.py", ["--update", "--dir", d, "--pid", "1"], b'{"skip_list": [7]}')
    b_init = cli("gi-state.py", ["--init", "--dir", d], b"{}")
    state_after = open(os.path.join(d, "run-state.json"), "rb").read()
    after = json.loads(cli("gi-state.py", ["--read", "--dir", d])[1])
    a_again = cli("gi-state.py", ["--update", "--dir", d, "--pid", live], b'{"skip_list": [8]}')
    print("B --lock            -> exit", b_lock[0])
    print("B --update          -> exit", b_update[0], b_update[2].strip())
    print("B --init            -> exit", b_init[0], b_init[2].strip())
    print("state after B       -> run_id == A's:", after.get("run_id") == a_run,
          "processed:", after.get("processed"), "skip_list:", after.get("skip_list"))
    print("A --update again    -> exit", a_again[0])
failures = []
if b_update[0] != 3 or "does not own it" not in b_update[2]:
    failures.append("B's --update was not refused")
if b_init[0] != 3 or "does not own it" not in b_init[2]:
    failures.append("B's --init was not refused")
if state_after != state_before:
    failures.append("B changed the live run's state file")
if a_again[0] != 0:
    failures.append("control: the owner's own --update was refused")
if failures:
    print("COUNTEREXAMPLE:", "; ".join(failures))
    sys.exit(1)
print("FIXED: a run refused by --lock can neither update nor replace the live run's state")
