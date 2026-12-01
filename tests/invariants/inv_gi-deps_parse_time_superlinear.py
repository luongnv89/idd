#!/usr/bin/env python3
r"""INVARIANT: parsing an issue body takes time proportional to its size, so the
dependency gate always returns promptly on any body GitHub can store (65536
characters). The gate is run unattended by /auto-pilot on bodies anyone can write.

RELIED ON AT: src/shared/scripts/gi-deps.py:38
    local_segment = CROSS_REPO_TOKEN_RE.sub("", line)      # \S+/\S+#\d+   (line 27)
On a marker line holding one long run of non-space characters with many "/" and
no "#digits", the two greedy \S+ runs backtrack against each other from every
start position: cubic time in the length of the run.

STATUS: COUNTEREXAMPLE (measured on the real extract_dependency_issue_numbers,
same process, same machine; input "depends on " + "a/" * n, i.e. 2n characters):
the time grows about 8x per doubling of n. Measured here on each run for
n = 150, 300, 600 and printed; a typical run gives ~0.01 s, ~0.08 s, ~0.6 s,
which extrapolates (cubic) to minutes at n = 4000 (an 8 KB line) and to about a day at
the 64 KB body limit. Expected: linear growth (2x per doubling).

CONSEQUENCE: denial of service of the unattended merge gate: one issue body
with a long slash-separated token on a "Depends on" line (a long URL path list
is enough to hurt; a crafted line hangs it) stalls gi-deps.py, and with it the
/auto-pilot run that invoked it, with no timeout in the script.
Reachability: trivial for anyone who can file or edit an issue.

The check is deliberately small (about 1 s of CPU): it fails when doubling the
input multiplies the time by more than 5 twice in a row. Exit 0 = growth looks
linear; exit 1 = superlinear growth reproduced.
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
    per_unit = times[-1] / sizes[-1] ** 3
    for n in (4000, 32768):
        print(f"cubic extrapolation to a {2 * n}-char line: ~{per_unit * n ** 3:,.0f} s")
    if all(ratio > 5 for ratio in ratios):
        print("COUNTEREXAMPLE: parse time is superlinear (about cubic) in the line length")
        return 1
    print("holds: growth is not superlinear at these sizes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
