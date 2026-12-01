#!/usr/bin/env python3
r"""INVARIANT: gi-ratelimit.py exits only 0, 2, 3 or 4. A malformed instant or an
out-of-range number is "invalid input -- exit 3"; exit 1 is never produced
("There is deliberately no verdict exit code 1").

RULE: parse_instant() turns the ValueError of an impossible date (month 13, year
0000) or of an integer string past CPython's 4300-digit limit into exit 3;
verdict() turns the OverflowError of a --threshold beyond float range into exit 3;
wait_chunk() turns the OverflowError of a chunk longer than time.sleep accepts
into exit 3. Each prints one "✗ gi-ratelimit: <why>" line and nothing on stdout.

STATUS: FIXED (regression test).

INPUTS (the five original counterexample probes):
  1. --now 2026-13-01T00:00:00Z (and year 0000 in --started-at)
  2. --threshold 1 followed by 400 zeros
  3. --wait --until 9e29 --chunk-s 9e29
  4. --now with more than 4300 digits

CHECKS: every probe exits exactly 3 with an empty stdout and a one-line
"✗ gi-ratelimit:" reason, never a traceback. Exit 0 = the rule holds.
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

PAYLOAD = b'{"rate":{"remaining":5,"reset":10}}'
PROBES = [
    ("impossible month in --now",
     ["--budget", "--started-at", "0", "--now", "2026-13-01T00:00:00Z"], b""),
    ("year 0000 in --started-at",
     ["--budget", "--started-at", "0000-01-01T00:00:00Z", "--now", "5"], b""),
    ("--threshold beyond float range",
     ["--verdict", "--threshold", "1" + "0" * 400, "--now", "5"], PAYLOAD),
    ("--chunk-s beyond C time_t",
     ["--wait", "--until", "9" * 30, "--chunk-s", "9" * 30, "--now", "5"], b""),
    ("--now with 4301 digits",
     ["--backoff", "--attempt", "1", "--now", "9" * 4301], b""),
]


def main():
    violations = 0
    for label, args, stdin in PROBES:
        code, out, err = cli("gi-ratelimit", args, stdin)
        shown = [a if len(a) < 40 else a[:12] + "...(%d chars)" % len(a) for a in args]
        clean = (code == 3 and not out.strip() and "Traceback" not in err
                 and last_line(err).startswith("✗ gi-ratelimit:"))
        print(f"{'ok' if clean else 'VIOLATION'}: {label}: gi-ratelimit.py {' '.join(shown)}")
        print(f"    exit={code} stdout={out.strip()!r} stderr-last={last_line(err)[:100]!r}")
        if not clean:
            violations += 1
    if violations:
        print(f"COUNTEREXAMPLE: {violations} of {len(PROBES)} inputs were not exit 3 "
              "with a one-line reason on stderr")
        return 1
    print(f"FIXED: all {len(PROBES)} malformed or out-of-range inputs are exit 3, never a traceback")
    return 0


if __name__ == "__main__":
    sys.exit(main())
