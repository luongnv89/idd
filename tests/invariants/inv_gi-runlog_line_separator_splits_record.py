#!/usr/bin/env python3
r"""INVARIANT: one accepted record is one line for every reader of the log: a record
that gi-runlog validated and appended is found again by --failure-streak and by
--append-once's event_id dedup.

RELIED ON AT: src/shared/scripts/gi-runlog.py:461 render() uses
json.dumps(..., ensure_ascii=False), which writes U+2028, U+2029 and U+0085 RAW
(only C0 controls are escaped); readers split with str.splitlines() (lines 530,
534, 592), which treats exactly those characters as line boundaries. A record
whose free-text field (mode, skipped_reason, breach_reason) contains one is
therefore two unparsable fragments to every reader, and "malformed lines are
skipped" (lines 56-58, 540-544, 668-671).

STATUS: COUNTEREXAMPLE.
Minimal input (stdin record; <LS> is the single character U+2028):
  {"issue":7,"mode":"auto","skill":"issue-resolver","outcome":"failed","pr":null,
   "event_id":"run-1:7","ts":"2026-01-01T00:00:00Z","skipped_reason":"a<LS>b"}
Observed:
  1. --append-once twice -> both print {"status":"appended",...}; the log holds 2
     lines for one event_id. Expected: second call "already_present", 1 line.
  2. --failure-streak 7 -> {"streak":0,...} although the log holds two failed
     records for issue 7. Expected: streak 2.
  3. A success record carrying the character is equally invisible, so it does not
     reset a streak: --append of failed, failed, success-with-<LS>, failed, then
     --failure-streak 7 -> {"streak":3,"quarantine":true}. Expected: streak 1.

CONSEQUENCE: the idempotency guard of the parallel-lane log (resume after a
crash re-appends the event), and the quarantine counter in both directions:
failures that never count, or a success that never clears, so an issue can be
quarantined on a streak it does not have. Reachability: any free-text field an
agent copies from a web page, PDF or model output containing U+2028/U+2029/NEL;
rare, but it needs no malformed input -- the record passes validation (exit 0).

Exit 0 = dedup and streak see the record; exit 1 = counterexample reproduced.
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

LS = chr(0x2028)
RECORD = {"issue": 7, "mode": "auto", "skill": "issue-resolver", "outcome": "failed",
          "pr": None, "event_id": "run-1:7", "ts": "2026-01-01T00:00:00Z",
          "skipped_reason": "a" + LS + "b"}


def main():
    stdin = json.dumps(RECORD, ensure_ascii=False).encode("utf-8")
    with tempfile.TemporaryDirectory(prefix="inv-runlog-") as workdir:
        log = os.path.join(workdir, "runs.jsonl")
        first = cli("gi-runlog", ["--append-once", "--path", log], stdin)
        second = cli("gi-runlog", ["--append-once", "--path", log], stdin)
        with open(log, encoding="utf-8") as handle:
            physical = handle.read().count("\n")
        streak = cli("gi-runlog", ["--failure-streak", "7", "--path", log])
    print("record (ASCII-escaped):", json.dumps(RECORD))
    print(f"--append-once #1: exit={first[0]} {first[1].strip()}")
    print(f"--append-once #2: exit={second[0]} {second[1].strip()}   (expected already_present)")
    print(f"records written: {physical}   (expected 1)")
    print(f"--failure-streak 7: exit={streak[0]} {streak[1].strip()}   (expected streak == records written)")
    reported = json.loads(streak[1])["streak"]
    duplicated = '"appended"' in second[1]

    with tempfile.TemporaryDirectory(prefix="inv-runlog-") as workdir:
        log = os.path.join(workdir, "runs.jsonl")
        for second_no, outcome, reason in ((1, "failed", None), (2, "failed", None),
                                           (3, "success", "a" + LS + "b"), (4, "failed", None)):
            row = {"issue": 7, "mode": "auto", "skill": "issue-resolver", "outcome": outcome,
                   "pr": None, "ts": f"2026-01-01T00:00:0{second_no}Z"}
            if reason:
                row["skipped_reason"] = reason
            code, _, _ = cli("gi-runlog", ["--append", "--path", log],
                             json.dumps(row, ensure_ascii=False).encode("utf-8"))
            assert code == 0, code
        masked = cli("gi-runlog", ["--failure-streak", "7", "--path", log])
    print("appended in order: failed, failed, success (with U+2028 in skipped_reason), failed")
    print(f"--failure-streak 7: exit={masked[0]} {masked[1].strip()}   (expected streak 1, quarantine false)")
    false_quarantine = json.loads(masked[1])["streak"] != 1
    if duplicated or reported != physical or false_quarantine:
        print("COUNTEREXAMPLE: a validated record is invisible to the log's own readers")
        return 1
    print("holds for this probe")
    return 0


if __name__ == "__main__":
    sys.exit(main())
