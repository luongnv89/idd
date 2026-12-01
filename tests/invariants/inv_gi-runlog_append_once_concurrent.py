#!/usr/bin/env python3
r"""INVARIANT: --append-once is exactly-once per event_id across processes, and
loses no record while rotating: "The advisory lock covers the whole
cross-process transaction: rotation check, read, identical/conflict decision,
append, flush, and fsync" (append_once docstring, lines 510-514).
  X1  N concurrent identical --append-once calls -> exactly one "appended",
      N-1 "already_present", one line in the log;
  X2  N concurrent --append-once calls with N distinct event_ids and a tiny
      --rotate-max-bytes (every call rotates) -> all N records on disk, each once.

RELIED ON AT: src/shared/scripts/gi-runlog.py:472-496 (_append_once_lock, flock
on runs.jsonl.lock) and 520-557. Parallel /auto-pilot lanes log through it.

STATUS: UNRESOLVED. Bounded evidence only: 5 rounds of 12 concurrent real CLI
processes for X1 and for X2 on this machine (macOS, local filesystem); no
violation observed. A race that needs a particular schedule cannot be excluded
by running; the argument that flock() serialises the transaction was not
mechanised (TLA+ is not available here), and flock semantics on NFS or on a
host without fcntl are outside it (there the script refuses: exit 4, line 476).
NOT covered and known to be FALSE without the lock: plain --append racing a
rotation (inv_gi-runlog_rotation_never_clobbers_segment.py), and the order of
same-second segments X2 leaves behind (inv_gi-runlog_segment_order_chronological.py).

Exit 0 = no violation observed (NOT a proof); exit 1 = a violation.
"""

import importlib.util
import os
import subprocess
import sys

sys.dont_write_bytecode = True
ROOT = os.environ.get("IDD_PROP_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "src", "shared", "scripts")


def load(name):
    """Import the real script by path (no model of it is re-typed here)."""
    spec = importlib.util.spec_from_file_location(
        name.replace("-", "_"), os.path.join(SCRIPTS, name + ".py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def cli(name, args, stdin=b"", cwd=None, timeout=60, env=None):
    """Run the real script as its documented CLI; returns (exit, stdout, stderr)."""
    full_env = dict(os.environ if env is None else env)
    full_env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", os.path.join(SCRIPTS, name + ".py"), *args],
        input=stdin, capture_output=True, cwd=cwd, timeout=timeout, env=full_env,
    )
    return (
        proc.returncode,
        proc.stdout.decode("utf-8", "replace"),
        proc.stderr.decode("utf-8", "replace"),
    )


def last_line(text):
    lines = [line for line in text.strip().splitlines() if line.strip()]
    return lines[-1] if lines else ""

import json
import tempfile
from pathlib import Path

SCRIPT = os.path.join(SCRIPTS, "gi-runlog.py")
WORKERS = 12
ROUNDS = 5


def record(event_id, issue):
    return json.dumps({"issue": issue, "mode": "auto", "skill": "auto-pilot", "outcome": "merged",
                       "pr": 100 + issue, "event_id": event_id, "ts": "2026-01-01T00:00:00Z"}).encode()


def burst(log, payloads, extra):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    procs = [subprocess.Popen([sys.executable, "-B", SCRIPT, "--append-once", "--path", log, *extra],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
             for _ in payloads]
    for proc, payload in zip(procs, payloads):
        proc.stdin.write(payload)
        proc.stdin.close()
    results = []
    for proc in procs:
        out = proc.stdout.read().decode()
        err = proc.stderr.read().decode()
        results.append((proc.wait(), out.strip(), err.strip()))
    return results


def all_lines(log):
    lines = []
    for path in sorted(Path(log).parent.glob("runs*.jsonl")):
        lines.extend(path.read_text(encoding="utf-8").splitlines())
    return lines


def main():
    for round_no in range(ROUNDS):
        with tempfile.TemporaryDirectory(prefix="inv-runlog-") as workdir:
            log = os.path.join(workdir, "runs.jsonl")
            results = burst(log, [record("run-1:7", 7)] * WORKERS, [])
            appended = sum('"appended"' in out for _, out, _ in results)
            present = sum('"already_present"' in out for _, out, _ in results)
            lines = all_lines(log)
            if any(code != 0 for code, _, _ in results) or appended != 1 or present != WORKERS - 1 or len(lines) != 1:
                print(f"COUNTEREXAMPLE X1 (round {round_no}): appended={appended} already_present={present} "
                      f"lines={len(lines)} results={results}")
                return 1
        with tempfile.TemporaryDirectory(prefix="inv-runlog-") as workdir:
            log = os.path.join(workdir, "runs.jsonl")
            results = burst(log, [record(f"run-1:{n}", n) for n in range(WORKERS)], ["--rotate-max-bytes", "1"])
            ids = sorted(json.loads(raw)["event_id"] for raw in all_lines(log))
            want = sorted(f"run-1:{n}" for n in range(WORKERS))
            if any(code != 0 for code, _, _ in results) or ids != want:
                print(f"COUNTEREXAMPLE X2 (round {round_no}): on disk {ids}, expected {want}; results={results}")
                return 1
    print(f"UNRESOLVED (bounded evidence): {ROUNDS} rounds x {WORKERS} concurrent processes, "
          "X1 exactly-once and X2 no-loss-under-rotation held every time")
    return 0


if __name__ == "__main__":
    sys.exit(main())
