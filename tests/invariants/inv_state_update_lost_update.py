#!/usr/bin/env python3
"""INVARIANT (gi-state.py): --update is a read-modify-write of run-state.json with exactly ONE
  writer at a time; a checkpoint that exited 0 is in the file afterwards.
RELIED ON AT: src/shared/scripts/gi-state.py (run_update and run_init hold _state_guard, the
  lock directory's flock that also serializes every lock-path mutation, across load, merge,
  write and the heartbeat).
RULE: two concurrent --update calls on one --dir are serialized: each reads the state the other
  wrote, so both entries land.
CHECKS: both threads call the real run_update on one directory.  The only instrumentation is a
  barrier placed after merge_patch returns.  With the read-modify-write serialized, the first
  thread waits at the barrier while the second is blocked on the guard, the barrier times out,
  and both updates land with exit 0: skip_list == [1, 2].  A second, uninstrumented section
  races 8 real CLI processes and requires all 8 entries to survive, each with exit 0.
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

import argparse
import tempfile
import threading

st = load("gi-state")
with tempfile.TemporaryDirectory(prefix="inv-state-") as tmp:
    base = os.path.join(tmp, "idd")
    paths = {"state": st.Path(base) / st.STATE_NAME, "lock": st.Path(base) / st.LOCK_NAME,
             "report": st.Path(base) / st.REPORT_NAME}
    st._atomic_write(paths["state"], st._render_json(st.normalize_init({})))

    barrier = threading.Barrier(2, timeout=5)
    real_merge = st.merge_patch
    local = threading.local()
    serialized = []

    def paused_merge(state, patch, **kw):
        out = real_merge(state, patch, **kw)
        try:
            barrier.wait()
        except threading.BrokenBarrierError:
            serialized.append(True)
        return out

    st.merge_patch = paused_merge
    st._read_stdin_json = lambda: local.patch
    st._emit = lambda obj: None
    args = argparse.Namespace(dry_run=False, pid=0)
    codes = {}

    def worker(n):
        local.patch = {"skip_list": [n]}
        codes[n] = st.run_update(args, paths)

    threads = [threading.Thread(target=worker, args=(n,)) for n in (1, 2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    final = json.loads(paths["state"].read_text())["skip_list"]
    print("interleaved real run_update x2: exit codes", codes, "-> skip_list on disk:", final,
          "(serialized by a guard)" if serialized else "")
    lost = not (codes == {1: 0, 2: 0} and sorted(final) == [1, 2])

    # The same race with real, uninstrumented CLI processes.
    env = {k: v for k, v in os.environ.items() if not k.startswith("IDD_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    procs = [subprocess.Popen([sys.executable, "-B", os.path.join(SCRIPTS, "gi-state.py"),
                               "--update", "--dir", base], stdin=subprocess.PIPE,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
             for _ in range(8)]
    for n, p in enumerate(procs):
        p.stdin.write(json.dumps({"skip_list": [100 + n]}).encode())
        p.stdin.close()
    rcs = [p.wait() for p in procs]
    survived = [n for n in json.loads(paths["state"].read_text())["skip_list"] if n >= 100]
    print(f"8 concurrent real --update processes: exit codes {rcs}; {len(survived)}/8 entries survived")
    cli_lost = rcs != [0] * 8 or sorted(survived) != list(range(100, 108))

if lost or cli_lost:
    print("COUNTEREXAMPLE: concurrent --update calls exited 0 and an entry was lost")
    sys.exit(1)
print("FIXED: --update is serialized; every checkpoint that exited 0 is on disk")
