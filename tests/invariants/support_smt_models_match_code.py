#!/usr/bin/env python3
r"""SUPPORT ARTIFACT (not an invariant of its own): checks that the formulas
transcribed into the .smt2 proofs compute what the real functions compute.

An SMT proof is only as good as its transcription. For each .smt2 file this
script re-evaluates the transcribed formula in Python and compares it with the
REAL function on boundary-heavy random inputs (and, for gi-backlog, on every
combination of a small complete grid, through the real load() with gh stubbed).
Agreement here is evidence that the models are faithful -- it is bounded testing,
not a proof of the transcription. Also probes assumption A1 of
inv_gi-ratelimit_verdict_wait_bounds.smt2 (int(t * 2.5) == floor(5t/2)).

Exit 0 = every comparison agreed; exit 1 = a model disagrees with the code.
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
import random
import tempfile
import types

rl = load("gi-ratelimit")
ci = load("gi-ci-wait")
bl = load("gi-backlog")


def max0(x):
    return x if x >= 0 else 0


def model_verdict(remaining, reset, threshold, deadline, now):
    warn_below = (5 * threshold) // 2
    s2r = (reset - now) if reset is not None else 0
    if remaining >= warn_below:
        return "proceed", 0
    if remaining >= threshold:
        return "warn", 0
    if s2r <= 0:
        return ("stop" if reset is None else "warn"), 0
    if deadline > 0 and now + s2r > deadline:
        return "stop", s2r
    return "wait", s2r


def model_wait(until, deadline, chunk_s, now):
    rem = max0(until - now)
    if rem == 0:
        return 0, 0, True
    chunk = min(chunk_s, rem)
    if deadline > 0 and now + chunk > deadline:
        return 0, rem, False
    left = max0(rem - chunk)
    return chunk, left, left == 0


def model_backoff(a):
    table = {1: 1, 2: 2, 3: 4}.get(a, 8)
    return (0, True) if a > 4 else (min(2 * table, 16), False)


def model_budget(started, mm, now):
    elapsed = max0(now - started)
    if mm == 0:
        return elapsed, None, False
    remaining = max0(60 * mm - elapsed)
    return elapsed, remaining, remaining == 0


def model_bucket(bucket, state):
    b = str(bucket or "pending").lower()
    s = str(state or "").upper()
    if b in ("pass", "skipping", "fail", "cancel"):
        return b
    return "fail" if s in ("STARTUP_FAILURE", "STALE") else b


def main():
    rng = random.Random(7)
    base = 1_700_000_000
    near = lambda center: center + rng.choice([-2, -1, 0, 1, 2, rng.randint(-5000, 5000)])
    count = 0
    for _ in range(40000):
        threshold = rng.choice([0, 1, 2, 3, 200, 201, rng.randint(0, 1000)])
        remaining = near(rng.choice([0, threshold, (5 * threshold) // 2]))
        now = base
        reset = rng.choice([None, near(now), near(now + 3600)])
        deadline = rng.choice([0, near(now), near(now + 3600), -5])
        got = rl.verdict(remaining, reset, threshold, deadline, now)
        if (got["action"], got["wait_s"]) != model_verdict(remaining, reset, threshold, deadline, now):
            print("MISMATCH verdict", remaining, reset, threshold, deadline, now, got)
            return 1
        until = near(now + rng.choice([0, 1, 299, 300, 301, 4000]))
        chunk_s = rng.choice([1, 2, 299, 300, 301])
        got = rl.wait_chunk(until, deadline, chunk_s, now, sleep=lambda seconds: None)
        if (got["waited_s"], got["remaining_s"], got["done"]) != model_wait(until, deadline, chunk_s, now):
            print("MISMATCH wait_chunk", until, deadline, chunk_s, now, got)
            return 1
        mm = rng.choice([0, 1, 2, 60, 1440])
        started = near(now - rng.choice([0, 60 * mm, 60 * mm + 1, 59]))
        got = rl.budget(started, mm, now)
        if (got["elapsed_s"], got["remaining_s"], got["expired"]) != model_budget(started, mm, now):
            print("MISMATCH budget", started, mm, now, got)
            return 1
        count += 3
    for attempt in range(1, 2000):
        got = rl.backoff(attempt)
        if (got["delay_s"], got["exhausted"]) != model_backoff(attempt):
            print("MISMATCH backoff", attempt, got)
            return 1
        count += 1
    for bucket in ("pass", "PASS", "skipping", "fail", "cancel", "pending", "weird", "", None, 0, 7):
        for state in ("SUCCESS", "STALE", "stale", "STARTUP_FAILURE", "", None, 5):
            if ci.effective_bucket({"bucket": bucket, "state": state}) != model_bucket(bucket, state):
                print("MISMATCH effective_bucket", bucket, state)
                return 1
            count += 1
    print(f"ratelimit / ci-wait models agree with the real functions on {count} inputs")

    # Assumption A1 of the verdict proof: binary64 int(t * 2.5) versus exact floor(5t/2).
    probes = list(range(0, 5000)) + [2**k + d for k in range(10, 51) for d in (-3, -2, -1, 0, 1, 2, 3)]
    probes = [t for t in probes if 0 <= t < 2**50]
    bad = [t for t in probes if int(t * rl.WARN_MULTIPLIER) != (5 * t) // 2]
    print(f"A1 int(t*2.5) == floor(5t/2): {len(probes)} probes below 2**50, {len(bad)} mismatches")
    beyond = next((t for t in (2**53 + 1, 2**54 + 1, 2**60 + 1, 10**20 + 1)
                   if int(t * rl.WARN_MULTIPLIER) != (5 * t) // 2), None)
    print("A1 beyond 2**50 (outside the proof): first sampled mismatch at t =", beyond)
    if bad:
        return 1

    # gi-backlog: K1/K2 through the real load(), complete grid N, limit0, limit in 0..7 / 1..7.
    compared = 0
    with tempfile.TemporaryDirectory(prefix="inv-support-") as workdir:
        for total in range(0, 8):
            rows = [{"number": n, "title": str(n)} for n in range(1, total + 1)]

            def fake(args, unavailable, _rows=rows):
                limit = int(args[args.index("--limit") + 1])
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(_rows[:limit]), stderr="")

            bl._RUN_GH = fake
            for first_limit in range(1, 8):
                for limit in range(1, 8):
                    shared = os.path.join(workdir, f"s-{total}-{first_limit}-{limit}")
                    fresh = os.path.join(workdir, f"f-{total}-{first_limit}-{limit}")
                    bl.load(first_limit, ["number"], None, 300, False, shared)
                    got_rows, got_trunc, info = bl.load(limit, ["number"], None, 300, False, shared)
                    live_rows, live_trunc, _ = bl.load(limit, ["number"], None, 0, False, fresh)
                    compared += 1
                    if (got_rows, got_trunc) != (live_rows, live_trunc):
                        print("MISMATCH backlog", total, first_limit, limit, info, got_rows, got_trunc)
                        return 1
    print(f"gi-backlog: snapshot-or-live answer equals the live answer on all {compared} "
          "(N, first limit, limit) combinations in 0..7 x 1..7 x 1..7")
    return 0


if __name__ == "__main__":
    sys.exit(main())
