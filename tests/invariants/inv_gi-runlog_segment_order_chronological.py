#!/usr/bin/env python3
r"""INVARIANT: rotated segments are read oldest first, so the concatenation
"segments then active" is append order (segment_paths and read_log_lines in
src/shared/scripts/gi-runlog.py; count_failure_streak scans that concatenation
backwards).

THE RULE: rotate_log names a same-second collision "<stem>-<stamp>-N.jsonl", and
segment_paths sorts by stamp, then by the numeric suffix N (none first). A plain
name sort is wrong twice: "-" (0x2D) sorts before "." (0x2E), so
"runs-<stamp>-1.jsonl" -- the NEWER segment -- came before "runs-<stamp>.jsonl";
and "-10" sorts before "-2".

STATUS: COUNTEREXAMPLE, now a regression test (trace on the real functions,
clock pinned through rotate_log's own now= parameter).
Trace: append failed, failed; rotate; append success; rotate (same second);
       append failed.   True append order for issue 7: failed, failed, success, failed.
It used to read success, failed, failed, failed and report streak 3, quarantine
true.

WHAT THIS CHECKS:
  1. The trace above reads back in append order and failure_streak is 1.
  2. Twelve same-second rotations (suffixes up to -11) list in creation order,
     so "-10" and "-11" come after "-2".

Exit 0 = read order equals append order; exit 1 = the rule is broken.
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

    with tempfile.TemporaryDirectory(prefix="inv-runlog-") as workdir:
        log = Path(workdir) / "runs.jsonl"
        created = []
        for _ in range(12):
            rl.append_line(log, line(1, "failed"))
            created.append(rl.rotate_log(log, now=NOW).name)
        listed = [path.name for path in rl.segment_paths(log, 20)]
    print("12 same-second rotations, listed:", listed[-3:], "...  (expected creation order)")

    if read != appended or verdict["streak"] != 1 or listed != created:
        print("COUNTEREXAMPLE: the tail window is not read in append order")
        return 1
    print("FIXED: rotated segments, same-second suffixes included, are read in append order")
    return 0


if __name__ == "__main__":
    sys.exit(main())
