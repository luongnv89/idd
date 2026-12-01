#!/usr/bin/env python3
"""COMPANION to inv_state_lock_status_rules.smt2 (gi-state.py lock_status, lines 978-1014).
It does two things: (1) runs z3 on the .smt2 file and requires "unsat"; (2) checks that the
SMT transcription of the decision table agrees with the REAL lock_status on a grid, so the
model in the .smt2 file is tied to the code and not only to my reading of it.
STATUS: supporting evidence for a PROVED row.  Part (2) is a finite grid (age in
  {unreadable, 0, 1, ttl-1, ttl, ttl+1, 10**9} x ttl in {0, 1, 5, 3600} x same_host x pid
  known x pid alive, negative ages skipped = 216 lock dicts), NOT a proof by itself.
  os.kill and socket.gethostname are stubbed so every combination can be produced; the
  timestamps are real strings parsed by the real _parse_ts.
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

import datetime

st = load("gi-state")
here = os.path.dirname(os.path.abspath(__file__))
z3 = subprocess.run(["z3", os.path.join(here, "inv_state_lock_status_rules.smt2")],
                    capture_output=True, text=True)
print("z3:", z3.stdout.strip())
if z3.stdout.strip() != "unsat":
    print("COUNTEREXAMPLE or error from z3:", z3.stdout, z3.stderr)
    sys.exit(1)


def model(age, ttl, same_host, known, alive):
    """The .smt2 definitions, transcribed 1:1."""
    dead_here = same_host and known and not alive
    if age is None:
        reason = "dead-pid" if dead_here else None
    elif age >= ttl:
        reason = "ttl"
    else:
        reason = "dead-pid" if dead_here else None
    return reason


NOW = datetime.datetime(2026, 6, 1, 12, 0, 0, tzinfo=datetime.timezone.utc)
fmt = "%Y-%m-%dT%H:%M:%SZ"
checked = 0
bad = []
for ttl in (0, 1, 5, 3600):
    for age in (None, 0, 1, ttl - 1, ttl, ttl + 1, 10 ** 9):
        if age is not None and age < 0:
            continue
        for same_host in (True, False):
            for known in (True, False):
                for alive in (True, False):
                    st.socket.gethostname = lambda: "this-host"
                    st._pid_alive = lambda pid, alive=alive: alive
                    lock = {"run_id": "r", "pid": 4242 if known else 0,
                            "host": "this-host" if same_host else "other-host"}
                    if age is None:
                        lock["heartbeat"] = "not-a-timestamp"
                    else:
                        lock["heartbeat"] = (NOW - datetime.timedelta(seconds=age)).strftime(fmt)
                    got = st.lock_status(lock, ttl, now=NOW.strftime(fmt))
                    want = model(age, ttl, same_host, known, alive)
                    checked += 1
                    if (got["stale_reason"] != want or got["stale"] != (want is not None)
                            or got["age_s"] != age):
                        bad.append((age, ttl, same_host, known, alive, got, want))
if bad:
    print("TRANSCRIPTION DISAGREES WITH THE CODE:", bad[:5])
    sys.exit(1)
print(f"PROVED (z3 unsat) and the SMT decision table agrees with the real lock_status on "
      f"{checked} grid points")
