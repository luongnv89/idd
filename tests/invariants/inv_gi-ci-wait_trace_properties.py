#!/usr/bin/env python3
r"""INVARIANT (trace level, gi-ci-wait wait()): over a whole polling run
  T1  a pass/fail verdict without --once is returned only after a trailing run of
      >= 2 consecutive polls that were all terminal, had the identical multiset of
      check names, and span >= settle_window seconds; any pending/empty poll in
      between restarts the run;
  T2  the returned verdict equals the classification of the LAST snapshot;
  T3  none_confirmed is true only if no poll ever returned a check and
      elapsed_s >= none_grace;
  T4  polls <= floor(timeout / interval) + 1 and no sleep starts when
      elapsed + interval > timeout;
  T5  "failing" lists exactly the checks counted as failing; counts sum to len(checks);
  T6  verdict == pass  =>  every check's raw gh bucket is pass/skipping.

RELIED ON AT: src/shared/scripts/gi-ci-wait.py:252-338 (the loop's bookkeeping of
stable_membership / stable_since / terminal_observations, lines 276-296).

STATUS: UNRESOLVED. This file is bounded evidence, not a proof: it drives the REAL
wait() (poll_once replaced by a scripted source, injected clock/sleep) over
randomly generated traces from a fixed seed and checks T1-T6 against an oracle
written independently of the loop. No violation was found. The exit-path half of
T1 is proved separately (inv_gi-ci-wait_terminal_verdict_requires_settled.smt2),
the poll bound in inv_gi-ci-wait_poll_count_bounded.smt2 and the bucket rule in
inv_gi-ci-wait_bucket_correction_one_way.smt2; what stays unproved is the loop
invariant tying terminal_observations/stable_since to the trace (an unbounded
state space: arbitrary snapshot sequences and real-valued clocks).
Why not proved: no stdlib model checker; a z3 encoding would need an inductive
invariant over sequences that I did not construct.

Also asserts the live constants equal the literals transcribed into the .smt2 files.
Exit 0 = no violation in the sampled traces (NOT a proof); exit 1 = a violating trace.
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

import random

ci = load("gi-ci-wait")

assert ci.TERMINAL_OK == frozenset({"pass", "skipping"}), ci.TERMINAL_OK
assert ci.TERMINAL_BAD == frozenset({"fail", "cancel"}), ci.TERMINAL_BAD
assert ci.TERMINAL_BAD_STATES == frozenset({"STARTUP_FAILURE", "STALE"}), ci.TERMINAL_BAD_STATES
assert ci.TERMINAL_VERDICTS == frozenset({"pass", "fail"}), ci.TERMINAL_VERDICTS

BUCKETS = ["pass", "pass", "pass", "skipping", "fail", "cancel", "pending", "PASS", "weird", None]
STATES = ["SUCCESS", "SUCCESS", "STARTUP_FAILURE", "STALE", "", "stale", None]
NAMES = ["build", "test", "lint", "", None]


def oracle_bucket(check):
    raw = check.get("bucket")
    bucket = str(raw if raw else "pending").lower()
    if bucket in ("pass", "skipping", "fail", "cancel"):
        return bucket
    if str(check.get("state") or "").upper() in ("STARTUP_FAILURE", "STALE"):
        return "fail"
    return bucket


def oracle_verdict(snapshot):
    if not snapshot:
        return "none"
    buckets = [oracle_bucket(c) for c in snapshot]
    if any(b not in ("pass", "skipping", "fail", "cancel") for b in buckets):
        return "pending"
    return "fail" if any(b in ("fail", "cancel") for b in buckets) else "pass"


def members(snapshot):
    return tuple(sorted(str(c.get("name") or "") for c in snapshot))


def random_snapshot(rng, previous):
    roll = rng.random()
    if previous is not None and roll < 0.55:
        return previous
    if roll < 0.62:
        return None
    if roll < 0.70:
        return []
    return [
        {"name": rng.choice(NAMES), "bucket": rng.choice(BUCKETS),
         "state": rng.choice(STATES), "link": "https://example.invalid/x"}
        for _ in range(rng.randint(1, 3))
    ]


def run_trace(rng):
    interval = rng.choice([1, 2, 5, 30])
    timeout = rng.choice([1, 3, 10, 31, 60, 600])
    none_grace = rng.choice([0, 1, 5, 60])
    settle = rng.choice([0, 1, 5, 30, 45])
    once = rng.random() < 0.08
    poll_cost = rng.choice([0.0, 0.0, 0.3, 2.5])
    clock = {"t": 1000.0}
    polled = []      # (time after the poll returned, snapshot)
    sleeps = []      # elapsed at the moment each sleep started
    prev = {"s": None}

    def fake_poll(pr, repo):
        clock["t"] += poll_cost * rng.random()
        snap = random_snapshot(rng, prev["s"])
        prev["s"] = snap
        polled.append((clock["t"], snap))
        return snap

    def fake_sleep(seconds):
        sleeps.append(clock["t"] - 1000.0)
        clock["t"] += seconds

    ci.poll_once = fake_poll
    result = ci.wait(None, None, interval, timeout, once=once, none_grace=none_grace,
                     settle_window=settle, sleep=fake_sleep, clock=lambda: clock["t"])
    ctx = dict(interval=interval, timeout=timeout, none_grace=none_grace, settle=settle,
               once=once, polled=polled, result=result)
    verdict = result["verdict"]
    last_t, last = polled[-1]
    last_list = last or []
    problems = []
    if result["polls"] != len(polled):
        problems.append("polls miscounted")
    if once:
        if len(polled) != 1 or result["settled"] or result["none_confirmed"]:
            problems.append("--once polled more than once, or claimed settled/none_confirmed")
        if verdict != oracle_verdict(last_list):
            problems.append("T2 (--once) verdict differs from the snapshot")
    else:
        if verdict in ("pass", "fail"):
            run = 1
            while (run < len(polled)
                   and oracle_verdict(polled[-run - 1][1] or []) in ("pass", "fail")
                   and members(polled[-run - 1][1] or []) == members(last_list)):
                run += 1
            span = last_t - polled[-run][0]
            if not result["settled"]:
                problems.append("T1 terminal verdict without settled")
            if run < 2 or span < settle:
                problems.append(f"T1 trailing terminal run {run} polls spanning {span}s < window {settle}")
            if verdict != oracle_verdict(last_list):
                problems.append("T2 verdict differs from the last snapshot")
            if last_t - 1000.0 >= timeout:
                problems.append("terminal verdict at or after the timeout")
        elif result["settled"]:
            problems.append("settled without a terminal verdict")
        if result["none_confirmed"]:
            if verdict != "none" or any(snap for _, snap in polled) or result["elapsed_s"] < none_grace:
                problems.append("T3 none_confirmed without an empty history over the grace window")
        if len(polled) > timeout // interval + 1:
            problems.append("T4 more polls than floor(timeout/interval)+1")
        if any(start + interval > timeout for start in sleeps):
            problems.append("T4 a sleep started that ends after the timeout")
    failing = [c for c in last_list if oracle_bucket(c) in ("fail", "cancel")]
    if result["failing"] != failing or sum(result["counts"].values()) != len(last_list):
        problems.append("T5 failing/counts disagree with the snapshot")
    if verdict == "pass" and any(
        str(c.get("bucket") or "").lower() not in ("pass", "skipping") for c in last_list
    ):
        problems.append("T6 pass with a raw bucket outside pass/skipping")
    return problems, ctx


def main():
    rng = random.Random(20261201)
    traces = 30000
    seen = {"pass": 0, "fail": 0, "pending": 0, "none": 0}
    for number in range(traces):
        problems, ctx = run_trace(rng)
        seen[ctx["result"]["verdict"]] += 1
        if problems:
            print("COUNTEREXAMPLE trace", number, problems)
            print("  params:", {k: ctx[k] for k in ("interval", "timeout", "none_grace", "settle", "once")})
            for when, snap in ctx["polled"]:
                print(f"  t={when - 1000.0:.2f} snapshot={snap}")
            print("  result:", {k: ctx["result"][k] for k in ("verdict", "settled", "none_confirmed", "polls", "elapsed_s")})
            return 1
    print(f"UNRESOLVED (bounded evidence): {traces} random traces, 0 violations of T1-T6; "
          f"verdict mix {seen}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
