#!/usr/bin/env python3
r"""INVARIANT: gi-ratelimit.py exits only 0, 2, 3 or 4. A malformed instant or an
out-of-range number is "invalid input -- exit 3"; exit 1 is never produced
("There is deliberately no verdict exit code 1", docstring lines 77-91).

RELIED ON AT: src/shared/scripts/gi-ratelimit.py:558-563 (main catches only
InvalidInput and Unavailable); every call site classifies 3 = stop, 4 = degrade.

STATUS: COUNTEREXAMPLE. Four kinds of documented-CLI input (five probes below) escape as an uncaught
exception, i.e. a traceback and exit status 1:
  1. --now 2026-13-01T00:00:00Z   TS_RE (line 130) checks the digit shape only;
     datetime.strptime (line 159) raises ValueError for month 13. Same for
     --started-at / --until / --deadline, and for year 0000.
  2. --threshold 1 followed by 400 zeros: threshold * WARN_MULTIPLIER (line 224)
     raises OverflowError (int too large to convert to float).
  3. --wait --until 9e29 --chunk-s 9e29: time.sleep(chunk) (line 286) raises
     OverflowError, which the "except OSError" at line 287 does not catch.
  4. --now with more than 4300 digits: int(text) (line 156) raises ValueError
     (CPython's integer-string conversion limit).
Minimal input: case 1.

CONSEQUENCE: a caller that maps "non-zero other than 3" to "degrade to prose"
degrades instead of stopping on input the script documents as a stop; the
traceback is the only diagnostic. Reachability: case 1 needs a syntactically
well-formed but impossible stamp (a hand-written or model-written --now /
--started-at); cases 2-4 need absurd magnitudes and are low-reachability.

Exit 0 = every probe stayed inside {0, 2, 3, 4}; exit 1 = counterexample reproduced.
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
        verdict = "ok" if code in (0, 2, 3, 4) else "VIOLATION"
        print(f"{verdict}: {label}: gi-ratelimit.py {' '.join(shown)}")
        print(f"    exit={code} stdout={out.strip()!r} stderr-last={last_line(err)!r}")
        if code not in (0, 2, 3, 4):
            violations += 1
    if violations:
        print(f"COUNTEREXAMPLE: {violations} of {len(PROBES)} inputs left the 0/2/3/4 contract "
              "(expected exit 3 with a one-line reason on stderr)")
        return 1
    print(f"holds: all {len(PROBES)} probes exited inside 0/2/3/4")
    return 0


if __name__ == "__main__":
    sys.exit(main())
