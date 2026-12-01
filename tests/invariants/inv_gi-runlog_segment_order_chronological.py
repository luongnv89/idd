#!/usr/bin/env python3
r"""INVARIANT: rotated segments are read oldest first, so the concatenation
"segments then active" is append order ("fixed-width stamps sort in
chronological order without parsing", segment_paths docstring lines 563-565;
"oldest to newest is append order", read_log_lines lines 582-583).

RELIED ON AT: src/shared/scripts/gi-runlog.py:568-576 (sorted() of the segment
paths) and 664 (count_failure_streak scans the concatenation backwards).
rotate_log (lines 627-633) names a same-second collision "<stem>-<stamp>-N.jsonl".
"-" (0x2D) sorts before "." (0x2E), so "runs-<stamp>-1.jsonl" -- the NEWER
segment -- sorts before "runs-<stamp>.jsonl"; and "-10" sorts before "-2".

STATUS: COUNTEREXAMPLE (trace on the real functions, clock pinned through
rotate_log's own now= parameter).
Trace: append failed, failed; rotate; append success; rotate (same second);
       append failed.   True append order for issue 7: failed, failed, success, failed.
Observed: segment_paths -> [runs-20260101T000000Z-1.jsonl, runs-20260101T000000Z.jsonl]
          read order     -> success, failed, failed, failed
          failure_streak -> {"streak": 3, "quarantine": true}
Expected: read order == append order, streak 1, quarantine false.

CONSEQUENCE: an issue whose last success sits in a same-second segment is counted
as a 3-failure streak and quarantined (label applied by /auto-pilot); the same
mis-ordering makes segments[-limit:] drop the wrong segment from the tail window.
Reachability: needs two rotations inside one second. With the default 1 MiB
threshold that happens only through the unlocked --append race (process B finds
rotation due, process A rotates and appends first, B then renames A's fresh log
to "-1") or a small --rotate-max-bytes; it does not happen in a serial default run.

Exit 0 = read order equals append order; exit 1 = counterexample reproduced.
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


def line(second, outcome):
    return rl.render(rl.normalize_record(
        {"issue": 7, "mode": "auto", "skill": "issue-resolver", "outcome": outcome,
         "pr": None, "ts": f"2026-01-01T00:00:0{second}Z"}))


def main():
    with tempfile.TemporaryDirectory(prefix="inv-runlog-") as workdir:
        log = Path(workdir) / "runs.jsonl"
        appended = []
        for second, outcome, rotate_after in ((1, "failed", False), (2, "failed", True),
                                              (3, "success", True), (4, "failed", False)):
            rl.append_line(log, line(second, outcome))
            appended.append(outcome)
            if rotate_after:
                rl.rotate_log(log, now=NOW)
        segments = [path.name for path in rl.segment_paths(log)]
        lines, _ = rl.read_log_lines(log)
        read = [json.loads(raw)["outcome"] for raw in lines]
        verdict, _ = rl.failure_streak(log, 7, 3)
    print("append order :", appended)
    print("segment order:", segments)
    print("read order   :", read)
    print("failure_streak(issue 7, threshold 3):", json.dumps(verdict), "  (expected streak 1, quarantine false)")
    if read != appended:
        print("COUNTEREXAMPLE: the tail window is not read in append order")
        return 1
    print("holds for this trace")
    return 0


if __name__ == "__main__":
    sys.exit(main())
