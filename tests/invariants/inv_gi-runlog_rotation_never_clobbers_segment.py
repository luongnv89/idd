#!/usr/bin/env python3
r"""INVARIANT: rotation never loses records: "Same-second collisions get a numeric
-N suffix rather than clobbering" (rotate_log docstring, lines 623-625), and the
unlocked --append race is benign -- "a lost race just appends to the segment
instead of the fresh log" (main, lines 887-890).

RELIED ON AT: src/shared/scripts/gi-runlog.py:630-633
    while target.exists(): ...      # check
    path.rename(target)             # act -- os.rename REPLACES an existing target
The check and the rename are not atomic, and plain --append takes no lock
(only --append-once does, line 520).

STATUS: COUNTEREXAMPLE (deterministic two-process interleaving, replayed in one
process: process A's whole rotate+append is run at the instant between process
B's target.exists() check and B's rename, by hooking Path.rename for exactly
that one call; every step executed is the real rotate_log / append_line).
Trace: the active log holds 5 records and is due for rotation.
  B: rotation due; target "runs-<stamp>.jsonl" does not exist      (line 630)
  A: rotate_log -> the 5 records move to runs-<stamp>.jsonl; A appends record 8
  B: path.rename(target)  -> renames A's fresh 1-record log OVER the segment
  B: appends record 9
Observed: files = [runs-20260101T000000Z.jsonl, runs.jsonl]; surviving records
          = [8, 9]; the 5 original records are gone.
Expected: all 7 records still on disk.

CONSEQUENCE: silent loss of up to a whole segment (default up to 1 MiB of run
history: /idd-doctor metrics, failure streaks, append-once dedup scope).
Reachability: two unlocked --append writers (or one --append and one
--append-once) hitting the rotation threshold within the same second; narrow
window, but parallel resolver lanes each end with an --append.

Exit 0 = every record survived; exit 1 = counterexample reproduced.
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
from datetime import datetime, timezone
from pathlib import Path

rl = load("gi-runlog")
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def line(second):
    return rl.render(rl.normalize_record(
        {"issue": 7, "mode": "auto", "skill": "issue-resolver", "outcome": "failed",
         "pr": None, "ts": f"2026-01-01T00:00:0{second}Z"}))


def main():
    with tempfile.TemporaryDirectory(prefix="inv-runlog-") as workdir:
        log = Path(workdir) / "runs.jsonl"
        written = []
        for second in range(5):
            rl.append_line(log, line(second))
            written.append(second)

        real_rename = Path.rename
        fired = []

        def interleaved_rename(self, target):
            if not fired and self == log:
                fired.append(True)
                # Process A runs here, after B's exists() check and before B's rename.
                rl.rotate_log(log, now=NOW)
                rl.append_line(log, line(8))
                written.append(8)
            return real_rename(self, target)

        Path.rename = interleaved_rename
        try:
            rl.rotate_log(log, now=NOW)          # process B
        finally:
            Path.rename = real_rename
        rl.append_line(log, line(9))             # process B's record
        written.append(9)

        files = sorted(path.name for path in log.parent.iterdir())
        surviving = []
        for path in sorted(log.parent.iterdir()):
            for raw in path.read_text(encoding="utf-8").splitlines():
                surviving.append(int(json.loads(raw)["ts"][-2]))
    print("records written  :", written)
    print("files on disk    :", files)
    print("records surviving:", sorted(surviving))
    lost = sorted(set(written) - set(surviving))
    if lost:
        print(f"COUNTEREXAMPLE: {len(lost)} record(s) lost by the rotation race: {lost} "
              "(expected every written record on disk)")
        return 1
    print("holds for this interleaving")
    return 0


if __name__ == "__main__":
    sys.exit(main())
