#!/usr/bin/env python3
"""INVARIANT (gi-state.py): of N processes racing --lock for a free (or stale) lock path, exactly
  one prints acquired/reclaimed and exits 0; the rest exit 3 (held).
RELIED ON AT: src/shared/scripts/gi-state.py:349-372 (_lock_guard: flock on the parent
  directory), :1147-1180 (_create_lock_exclusive: os.link publish), :1085-1123 (_retire_lock),
  :1424-1429 and :1481-1532 (run_lock / reclaim / fresh acquire).
STATUS: UNRESOLVED.  Neither proved nor refuted.
WHY: the property is about interleavings of flock/link/rename across processes on a real
  filesystem; there is no finite domain to enumerate and no SMT model I can map line-for-line
  to kernel semantics.  A TLA+-style model would be a re-typed model, which the brief excludes.
EVIDENCE TRIED (NOT a proof): 6 rounds x 10 concurrent real CLI processes on a free path, and
  6 rounds x 10 on a path holding a dead-pid (stale) lock, each with a distinct --run-id and
  this live process as --pid.  Exit 0 here means only "no violation observed in 120 racers".
  Exit 1 would be a genuine counterexample.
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


def dead_pid():
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def race(d, n, tag):
    env = {k: v for k, v in os.environ.items() if not k.startswith("IDD_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    procs = [subprocess.Popen([sys.executable, "-B", os.path.join(SCRIPTS, "gi-state.py"),
                               "--lock", "--dir", d, "--pid", str(os.getpid()),
                               "--run-id", f"{tag}-{i}"],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
             for i in range(n)]
    results = []
    for p in procs:
        out = p.communicate()[0].decode()
        results.append((p.returncode, json.loads(out).get("status") if out.strip() else None))
    return results


bad = []
racers = 0
with tempfile.TemporaryDirectory(prefix="inv-state-") as tmp:
    for rnd in range(6):
        for stale in (False, True):
            d = os.path.join(tmp, f"r{rnd}-{int(stale)}")
            if stale:
                code, out, err = cli("gi-state.py", ["--lock", "--dir", d, "--pid", str(dead_pid()),
                                                     "--run-id", "corpse"])
                assert code == 0, (code, err)
            results = race(d, 10, f"r{rnd}{int(stale)}")
            racers += len(results)
            winners = [r for r in results if r[0] == 0]
            others = [r for r in results if r[0] != 0]
            want = "reclaimed" if stale else "acquired"
            if len(winners) != 1 or winners[0][1] != want or any(r != (3, "held") for r in others):
                bad.append((rnd, stale, results))
            strays = [n for n in os.listdir(d) if n != "run.lock"]
            if strays:
                bad.append((rnd, stale, "stray files", strays))
if bad:
    print("COUNTEREXAMPLE", bad[:3])
    sys.exit(1)
print(f"UNRESOLVED (not a proof): {racers} racing --lock processes in 12 rounds, "
      f"exactly one winner each round, no stray files")
