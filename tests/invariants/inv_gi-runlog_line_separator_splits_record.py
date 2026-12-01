#!/usr/bin/env python3
r"""INVARIANT: one accepted record is one line for every reader of the log: a record
that gi-runlog validated and appended is found again by --failure-streak and by
--append-once's event_id dedup.

THE RULE: render() escapes U+0085, U+2028 and U+2029, the line boundaries of
str.splitlines() that json.dumps(..., ensure_ascii=False) leaves raw (it escapes
only C0 controls), so a written record holds no character any reader splits on.
gi-runlog's own readers split on "\n" only, so a line appended by hand with one
of those characters raw is still one record to them.

STATUS: COUNTEREXAMPLE, now a regression test. The original input (stdin record;
<LS> is the single character U+2028):
  {"issue":7,"mode":"auto","skill":"issue-resolver","outcome":"failed","pr":null,
   "event_id":"run-1:7","ts":"2026-01-01T00:00:00Z","skipped_reason":"a<LS>b"}
used to append twice under --append-once, count as streak 0, and, on a success
record, fail to reset a streak (streak 3, quarantine true, where the truth is 1).

WHAT THIS CHECKS:
  1. --append-once twice -> the second call is "already_present"; one line on disk.
  2. --failure-streak 7 -> streak equal to the records written.
  3. --append of failed, failed, success-with-<LS>, failed -> streak 1.
  4. render() of a record holding U+0085, U+2028 and U+2029 is one line under
     str.splitlines() and round-trips through json.loads.
  5. A success line appended by hand with a raw U+2028 still resets the streak.

Exit 0 = dedup and streak see the record; exit 1 = the rule is broken.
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
rl = load("gi-runlog")


def row(second, outcome, reason=None):
    record = {"issue": 7, "mode": "auto", "skill": "issue-resolver", "outcome": outcome,
              "pr": None, "ts": f"2026-01-01T00:00:0{second}Z"}
    if reason:
        record["skipped_reason"] = reason
    return record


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
            code, _, _ = cli("gi-runlog", ["--append", "--path", log],
                             json.dumps(row(second_no, outcome, reason), ensure_ascii=False).encode("utf-8"))
            assert code == 0, code
        masked = cli("gi-runlog", ["--failure-streak", "7", "--path", log])
    print("appended in order: failed, failed, success (with U+2028 in skipped_reason), failed")
    print(f"--failure-streak 7: exit={masked[0]} {masked[1].strip()}   (expected streak 1, quarantine false)")
    false_quarantine = json.loads(masked[1])["streak"] != 1

    breaks = chr(0x85) + chr(0x2028) + chr(0x2029)
    rendered = rl.render(rl.normalize_record(row(1, "failed", "a" + breaks + "b")))
    one_line = len(rendered.splitlines()) == 1 and json.loads(rendered)["skipped_reason"] == "a" + breaks + "b"
    print(f"render() with U+0085, U+2028, U+2029: {len(rendered.splitlines())} line(s)   (expected 1, round-trips)")

    with tempfile.TemporaryDirectory(prefix="inv-runlog-") as workdir:
        log = os.path.join(workdir, "runs.jsonl")
        with open(log, "w", encoding="utf-8") as handle:
            for second_no, outcome, reason in ((1, "failed", None), (2, "failed", None),
                                               (3, "success", "a" + LS + "b"), (4, "failed", None)):
                handle.write(json.dumps(row(second_no, outcome, reason), ensure_ascii=False) + "\n")
        by_hand = cli("gi-runlog", ["--failure-streak", "7", "--path", log])
    print(f"hand-appended raw U+2028 success: --failure-streak 7 -> exit={by_hand[0]} {by_hand[1].strip()}   (expected streak 1)")
    hand_masked = json.loads(by_hand[1])["streak"] != 1

    if duplicated or reported != physical or false_quarantine or not one_line or hand_masked:
        print("COUNTEREXAMPLE: a validated record is invisible to the log's own readers")
        return 1
    print("FIXED: a record holding U+0085, U+2028 or U+2029 stays one line for dedup and the streak")
    return 0


if __name__ == "__main__":
    sys.exit(main())
