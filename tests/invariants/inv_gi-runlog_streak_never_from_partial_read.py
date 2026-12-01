#!/usr/bin/env python3
r"""INVARIANT: --failure-streak never reports a streak (let alone quarantine: true)
from evidence it did not fully read: "printed anyway so a caller that ignores
the exit code still cannot quarantine an issue on evidence it never read"
(docstring lines 52-55); "An exit-4 caller ... must land on 'no streak', never
on a stale or invented one" (main, lines 823-824).

RELIED ON AT: src/shared/scripts/gi-runlog.py:588-596 read_log_lines(): a window
component (a segment or the ACTIVE log) that cannot be opened or decoded is
skipped, and readable is true "when any component was read". failure_streak
(691-693) then counts over whatever was left, with exit 0.

STATUS: COUNTEREXAMPLE.
Minimal trace: three failed records for issue 7 are rotated into a segment; the
active log then receives a success for issue 7 followed by one undecodable byte
(0xFF) -- a torn write, a bad sector, or a manual edit. read_text() rejects the
whole active file.
Observed: {"mode":"failure_streak","issue":7,"streak":3,"threshold":3,
           "quarantine":true}, exit 0, no warning.
Expected: streak 0 / exit 4 (the newest evidence was not read), or the streak 0
the readable success implies.
By the same skip (lines 591-595) an unreadable or undecodable MIDDLE segment that
holds the success would let the failures on both sides be concatenated; that
variant is a reading of the code and is NOT separately reproduced here.

CONSEQUENCE: /auto-pilot applies the quarantine label to an issue whose latest
run succeeded -- the durable state the soft counter was designed never to set on
unread evidence. Reachability: needs one damaged or unreadable window component;
gi-runlog itself never writes invalid UTF-8 (a lone surrogate fails before the
write), so the damage must come from outside (crash mid-write, disk, an editor,
or the documented prose fallback that appends to runs.jsonl by hand).

Exit 0 = no stale streak; exit 1 = counterexample reproduced.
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
        for second in (1, 2, 3):
            rl.append_line(log, line(second, "failed"))
        rl.rotate_log(log, now=NOW)
        rl.append_line(log, line(4, "success"))
        with open(log, "ab") as handle:
            handle.write(b"\xff\n")
        code, out, err = cli("gi-runlog", ["--failure-streak", "7", "--path", str(log)])
    print("log: segment = failed, failed, failed | active = success + one 0xFF byte")
    print(f"--failure-streak 7: exit={code} stdout={out.strip()} stderr={err.strip()!r}")
    verdict = json.loads(out)
    if verdict["streak"] != 0 and code == 0:
        print("COUNTEREXAMPLE: a streak was reported with exit 0 although the newest "
              "component (holding a success) was never read; expected streak 0 or exit 4")
        return 1
    print("holds for this probe")
    return 0


if __name__ == "__main__":
    sys.exit(main())
