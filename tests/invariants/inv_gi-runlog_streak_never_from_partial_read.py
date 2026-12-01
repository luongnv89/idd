#!/usr/bin/env python3
r"""INVARIANT: --failure-streak never reports a streak (let alone quarantine: true)
from evidence it did not fully read: the fail-open line (exit 4, streak 0) is
printed so a caller that ignores the exit code still cannot quarantine an issue
on evidence it never read.

THE RULE: read_log_lines in src/shared/scripts/gi-runlog.py reports the window
unreadable when any segment or the active log exists but cannot be opened or
decoded, so failure_streak answers streak 0 with exit 4. A missing component
(the active log right after a rotation) is skipped, not unreadable. It used to
skip the unreadable component and count over what was left, with exit 0.

STATUS: COUNTEREXAMPLE, now a regression test.
Original trace: three failed records for issue 7 are rotated into a segment; the
active log then receives a success for issue 7 followed by one undecodable byte
(0xFF). It used to print streak 3, quarantine true, exit 0.

WHAT THIS CHECKS:
  1. The original trace -> streak 0 (exit 4, or exit 0 with streak 0).
  2. The same failures on both sides of an undecodable MIDDLE segment that holds
     the success -> streak 0, exit 4.
  3. Segments readable, active log missing after a rotation -> exit 0 and the
     streak the segments hold (a missing active log is not a partial read).

Exit 0 = no stale streak; exit 1 = the rule is broken.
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
from datetime import datetime, timedelta, timezone
from pathlib import Path

rl = load("gi-runlog")
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def line(second, outcome):
    return rl.render(rl.normalize_record(
        {"issue": 7, "mode": "auto", "skill": "issue-resolver", "outcome": outcome,
         "pr": None, "ts": f"2026-01-01T00:00:0{second}Z"}))


def streak_of(log):
    code, out, err = cli("gi-runlog", ["--failure-streak", "7", "--path", str(log)])
    return code, json.loads(out)["streak"], out.strip(), err.strip()


def main():
    with tempfile.TemporaryDirectory(prefix="inv-runlog-") as workdir:
        log = Path(workdir) / "runs.jsonl"
        for second in (1, 2, 3):
            rl.append_line(log, line(second, "failed"))
        rl.rotate_log(log, now=NOW)
        rl.append_line(log, line(4, "success"))
        with open(log, "ab") as handle:
            handle.write(b"\xff\n")
        code, streak, out, err = streak_of(log)
    print("log: segment = failed, failed, failed | active = success + one 0xFF byte")
    print(f"--failure-streak 7: exit={code} stdout={out} stderr={err!r}")
    stale = streak != 0

    with tempfile.TemporaryDirectory(prefix="inv-runlog-") as workdir:
        log = Path(workdir) / "runs.jsonl"
        for second, outcome, damage in ((1, "failed", False), (2, "failed", False),
                                        (3, "success", True), (4, "failed", False),
                                        (5, "failed", False)):
            rl.append_line(log, line(second, outcome))
            if damage:
                with open(log, "ab") as handle:
                    handle.write(b"\xff\n")
            if second in (2, 3):
                rl.rotate_log(log, now=NOW + timedelta(seconds=second))
        mid_code, mid_streak, mid_out, _ = streak_of(log)
    print("log: segment = failed, failed | segment = success + 0xFF | active = failed, failed")
    print(f"--failure-streak 7: exit={mid_code} stdout={mid_out}   (expected streak 0, exit 4)")
    middle_stale = mid_streak != 0 or mid_code != 4

    with tempfile.TemporaryDirectory(prefix="inv-runlog-") as workdir:
        log = Path(workdir) / "runs.jsonl"
        for second in (1, 2, 3):
            rl.append_line(log, line(second, "failed"))
        rl.rotate_log(log, now=NOW)
        gone_code, gone_streak, gone_out, _ = streak_of(log)
    print("log: segment = failed, failed, failed | active log missing")
    print(f"--failure-streak 7: exit={gone_code} stdout={gone_out}   (expected streak 3, exit 0)")
    missing_misread = gone_code != 0 or gone_streak != 3

    if stale or middle_stale:
        print("COUNTEREXAMPLE: a streak was reported although a component of the window "
              "was never read; expected streak 0 and exit 4")
        return 1
    if missing_misread:
        print("COUNTEREXAMPLE: a missing active log was treated as an unreadable one")
        return 1
    print("FIXED: a window component that cannot be read gives streak 0 and exit 4, never a stale streak")
    return 0


if __name__ == "__main__":
    sys.exit(main())
