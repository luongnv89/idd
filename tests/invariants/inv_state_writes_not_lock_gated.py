#!/usr/bin/env python3
"""INVARIANT (gi-state.py): the run lock gives mutual exclusion over the run state -- a process
  whose --lock was refused (exit 3, "a stop ... do not perform the refused write by hand")
  cannot mutate or replace the live run's state.
RELIED ON AT: src/shared/scripts/gi-state.py:1267-1276 (run_init) and :1298-1308 (run_update):
  neither reads the lock's owner before writing; :683 and :1269 (--init ADOPTS whatever run id
  the lock on disk records, whoever holds it).
STATUS: COUNTEREXAMPLE.
TRACE: A: --lock --pid <live>, --init, --update processed[#42].  B: --lock --pid 1 -> exit 3.
  B: --update --pid 1 {"skip_list":[7]} -> exit 0, written.  B: --init {} -> exit 0: A's
  processed[] is gone and the fresh state carries A's run id.
EXPECTED: exit 3 for both of B's writes while a live lock names another owner.
CONSEQUENCE: the lock is advisory only -- the state of a live run is overwritten by a run that
  was told to stop; A's later --unlock and --report still match (same adopted id), so nothing
  flags it.  Reachable from the documented CLI; prevented only by the caller honoring exit 3.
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
    b_lock = cli("gi-state.py", ["--lock", "--dir", d, "--pid", "1"])
    assert b_lock[0] == 3, b_lock
    b_update = cli("gi-state.py", ["--update", "--dir", d, "--pid", "1"], b'{"skip_list": [7]}')
    b_init = cli("gi-state.py", ["--init", "--dir", d], b"{}")
    after = json.loads(cli("gi-state.py", ["--read", "--dir", d])[1])
    print("B --lock            -> exit", b_lock[0])
    print("B --update          -> exit", b_update[0])
    print("B --init            -> exit", b_init[0])
    print("state after B       -> run_id == A's:", after.get("run_id") == a_run,
          "processed:", after.get("processed"), "skip_list:", after.get("skip_list"))
if b_update[0] == 0 and b_init[0] == 0 and after.get("processed") == []:
    print("COUNTEREXAMPLE: a run refused by --lock updated and then replaced the live run's state")
    sys.exit(1)
print("HOLDS")
