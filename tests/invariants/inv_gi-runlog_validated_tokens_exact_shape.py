#!/usr/bin/env python3
r"""INVARIANT: a field that passed normalize_record has exactly its documented shape:
ts is an ISO-8601 UTC instant to the second that exists on the calendar,
event_id is 1-128 safe identifier characters, a phase name is 1-32 chars of
[a-z0-9_-] -- in particular none of them can end in a newline.

THE RULE: in src/shared/scripts/gi-runlog.py, TS_RE, EVENT_ID_RE and
PHASE_NAME_RE end on "\Z", not "$" ("$" also matches just before a trailing
"\n"), and a ts that matches the pattern must also parse with
datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").

STATUS: COUNTEREXAMPLE, now a regression test. Each of these four probes through
--echo used to exit 0:
  1. "ts": "2026-01-01T00:00:00Z\n"
  2. "ts": "9999-99-99T99:99:99Z"     (no such instant)
  3. "event_id": "run-1:7\n"
  4. "phases": {"build\n": 3}

WHAT THIS CHECKS: all four exit 3.

Exit 0 = all four rejected with exit 3; exit 1 = the rule is broken.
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

BASE = {"issue": 7, "mode": "auto", "skill": "issue-resolver", "outcome": "failed", "pr": None}
PROBES = [
    ("ts with a trailing newline", {"ts": "2026-01-01T00:00:00Z\n"}),
    ("ts that is not an instant", {"ts": "9999-99-99T99:99:99Z"}),
    ("event_id with a trailing newline", {"event_id": "run-1:7\n"}),
    ("phase name with a trailing newline", {"phases": {"build\n": 3}}),
]


def main():
    violations = 0
    for label, extra in PROBES:
        record = dict(BASE, **extra)
        code, out, err = cli("gi-runlog", ["--echo"], json.dumps(record).encode())
        print(f"{label}: stdin {json.dumps(extra)}")
        print(f"    exit={code} stdout={out.strip()} stderr={last_line(err)!r}   (expected exit 3)")
        violations += code != 3
    if violations:
        print(f"COUNTEREXAMPLE: {violations} of {len(PROBES)} malformed tokens were accepted")
        return 1
    print("FIXED: ts, event_id and phase names are accepted only in their exact shape")
    return 0


if __name__ == "__main__":
    sys.exit(main())
