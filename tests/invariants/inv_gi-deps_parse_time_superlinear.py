#!/usr/bin/env python3
r"""INVARIANT: parsing an issue body takes time proportional to its size, so the
dependency gate always returns promptly on any body GitHub can store (65536
characters). The gate is run unattended by /auto-pilot on bodies anyone can write.

RELIED ON AT: src/shared/scripts/gi-deps.py CROSS_REPO_TOKEN_RE and
BARE_ISSUE_RE.  The cross-repo token is two runs of name characters around one
"/" before "#digits", and it starts only where no name character, "/" or "#"
precedes it; neither run can trade characters with the other, and each run is
tried from one start at most, so the scan is linear.  Seen references are kept
in a set, so many distinct numbers stay linear too.

STATUS: FIXED (regression test).  The old pattern \S+/\S+#\d+ backtracked two
greedy runs against each other from every start: on "depends on " + "a/" * n
the time grew about 8x per doubling (cubic; about a day at the 64 KB limit).
This measures the real extract_dependency_issue_numbers on that input for
n = 150, 300, 600 and fails when doubling multiplies the time by more than 5
twice in a row; then it parses sibling shapes at the 64 KB body limit (one
long run, "a/a#" repeats, a "#1/#1/..." chain, a chain of distinct numbers,
a 65,000-digit number) and fails when any takes longer than 2 s.

Exit 0 = growth is linear and every 64 KB shape parses promptly.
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

import time

deps = load("gi-deps")


def measure(n):
    body = "depends on " + "a/" * n
    best = None
    for _ in range(3):
        started = time.perf_counter()
        result = deps.extract_dependency_issue_numbers(body)
        elapsed = time.perf_counter() - started
        best = elapsed if best is None else min(best, elapsed)
    assert result == []
    return best


def main():
    sizes = [150, 300, 600]
    times = [measure(n) for n in sizes]
    for n, seconds in zip(sizes, times):
        print(f"line of {2 * n + 11:5d} chars ('depends on ' + 'a/' * {n}): {seconds:.4f} s")
    ratios = [times[i + 1] / times[i] for i in range(len(times) - 1)]
    print("time ratio per doubling:", [round(r, 1) for r in ratios], "(linear would be ~2, cubic ~8)")
    if all(ratio > 5 for ratio in ratios):
        print("COUNTEREXAMPLE: parse time is superlinear (about cubic) in the line length")
        return 1
    shapes = {
        "'a/' * 32768": "depends on " + "a/" * 32768,
        "'a' * 65536": "depends on " + "a" * 65536,
        "'a/a#' * 16384": "depends on " + "a/a#" * 16384,
        "'#1/' * 21845": "depends on " + "#1/" * 21845,
        "'#<i>/' for 11000 i": "depends on " + "".join("#%d/" % i for i in range(11000)),
        "'#' + '9' * 65000": "depends on #" + "9" * 65000,
    }
    slow = []
    for label, body in shapes.items():
        started = time.perf_counter()
        deps.dependency_refs(body)
        elapsed = time.perf_counter() - started
        print(f"64 KB shape {label:22s}: {elapsed:.4f} s")
        if elapsed > 2:
            slow.append(label)
    if slow:
        print("COUNTEREXAMPLE: a 64 KB body took longer than 2 s:", slow)
        return 1
    print("FIXED: parse time is linear, and every 64 KB shape parses promptly")
    return 0


if __name__ == "__main__":
    sys.exit(main())
