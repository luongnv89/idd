"""Bug #431 (fix 2f38365): a STARTUP_FAILURE or STALE check stalled the CI wait.

"gh pr checks" buckets those two terminal states as "pending", so the wait
reset its settle window on every poll, burned the whole timeout and then
answered "pending" for a check that had finished before the first poll.

Properties:
- a check gh leaves in the pending bucket whose state is STARTUP_FAILURE or
  STALE is a failure: beside any number of finished checks the verdict is
  "fail", the wait ends long before the timeout, and "failing", "counts" and
  the stderr report all name it;
- the correction is one-way: a bucket gh already models is counted exactly as
  gh reported it whatever the state says, and an unmodelled bucket with any
  other state keeps the verdict pending, so nothing ever moves toward "pass".
"""

import contextlib
import io
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from proptest import load, prop, run, text  # noqa: E402

FIX = "2f38365"
FILES = ["src/shared/scripts/gi-ci-wait.py"]

ci = load("src/shared/scripts/gi-ci-wait.py")

OK_BUCKETS = ["pass", "skipping"]
BAD_BUCKETS = ["fail", "cancel"]
STALLED_STATES = ["STARTUP_FAILURE", "STALE"]
OTHER_STATES = ["SUCCESS", "FAILURE", "IN_PROGRESS", "QUEUED", "PENDING", "EXPECTED", "WAITING", "", None]
NAME = string.ascii_lowercase + string.digits + "-/ "


class Clock:
    """A clock that only moves when the wait sleeps."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def finished_check(rnd, index):
    bucket = rnd.choice(OK_BUCKETS + BAD_BUCKETS)
    return {"name": f"job-{index}-{text(rnd, NAME, 0, 6)}", "state": rnd.choice(OTHER_STATES[:2]), "bucket": bucket}


def stalled_check(rnd, index):
    """What gh prints for a run that never started: a terminal state in the pending bucket."""
    state = rnd.choice(STALLED_STATES)
    check = {"name": f"stalled-{index}-{text(rnd, NAME, 0, 6)}", "state": rnd.choice([state, state.lower(), state.title()])}
    bucket = rnd.choice(["pending", "PENDING", "", None, "absent"])
    if bucket != "absent":
        check["bucket"] = bucket
    if rnd.random() < 0.5:
        check["link"] = "https://example.invalid/run/" + text(rnd, string.digits, 1, 6)
    return check


def mixed_checks(rnd):
    stalled = [stalled_check(rnd, i) for i in range(rnd.randint(1, 3))]
    finished = [finished_check(rnd, i) for i in range(rnd.randint(0, 5))]
    checks = stalled + finished
    rnd.shuffle(checks)
    return checks, stalled, finished


@prop()
def a_stalled_terminal_state_is_classified_as_a_failure(rnd):
    checks, stalled, finished = mixed_checks(rnd)
    verdict, counts = ci.classify(checks)
    assert verdict == "fail", f"verdict {verdict!r}, want 'fail', for {checks!r}"
    bad = len(stalled) + sum(1 for c in finished if c["bucket"] in BAD_BUCKETS)
    assert counts["fail"] + counts["cancel"] == bad, f"counts {counts!r} do not show {bad} failures for {checks!r}"
    assert counts["pending"] == 0, f"counts {counts!r} still call a finished check pending: {checks!r}"


@prop()
def the_wait_reports_the_failure_instead_of_burning_the_timeout(rnd):
    checks, stalled, finished = mixed_checks(rnd)
    interval = rnd.randint(1, 60)
    settle = rnd.randint(0, 2 * interval)
    # Two unchanged terminal observations, at least settle seconds apart.
    needed = max(1, -(-settle // interval)) * interval
    timeout = needed + interval * rnd.randint(2, 40)
    clock = Clock()
    ci.poll_once = lambda pr, repo: [dict(check) for check in checks]
    result = ci.wait("7", None, interval, timeout, none_grace=rnd.randint(0, 120),
                     settle_window=settle, sleep=clock.sleep, clock=clock)
    case = f"interval={interval} settle={settle} timeout={timeout} checks={checks!r}"
    assert result["verdict"] == "fail", f"verdict {result['verdict']!r} after {result['elapsed_s']}s, want 'fail': {case}"
    assert result["elapsed_s"] == needed, f"waited {result['elapsed_s']}s, want {needed}s: {case}"
    failing_names = sorted(c["name"] for c in result["failing"])
    want_names = sorted([c["name"] for c in stalled] + [c["name"] for c in finished if c["bucket"] in BAD_BUCKETS])
    assert failing_names == want_names, f"failing lists {failing_names!r}, want {want_names!r}: {case}"
    counts = result["counts"]
    assert counts["fail"] + counts["cancel"] == len(result["failing"]), f"counts {counts!r} disagree with failing {failing_names!r}"
    stderr = io.StringIO()
    with contextlib.redirect_stderr(stderr):
        ci.report(result)
    lines = stderr.getvalue().splitlines()
    assert lines and lines[0] == f"✗ CI failed — {len(want_names)} of {len(checks)} checks", f"report says {lines[:1]!r}: {case}"
    for check in stalled:
        assert f"  ✗ {check['name']} (fail)" in lines, f"report does not show {check['name']!r} as (fail): {lines!r}"


def model(checks):
    """The verdict before any correction: gh's bucket decides, unknown means pending."""
    if not checks:
        return "none"
    buckets = [str(c.get("bucket") or "pending").lower() for c in checks]
    if any(b not in OK_BUCKETS + BAD_BUCKETS for b in buckets):
        return "pending"
    return "fail" if any(b in BAD_BUCKETS for b in buckets) else "pass"


@prop()
def the_correction_never_touches_a_modelled_or_running_check(rnd):
    checks = []
    for index in range(rnd.randint(0, 6)):
        if rnd.random() < 0.6:
            # A bucket gh models keeps its meaning even under a stalled-looking state.
            bucket = rnd.choice(OK_BUCKETS + BAD_BUCKETS)
            bucket = rnd.choice([bucket, bucket.upper()])
            state = rnd.choice(OTHER_STATES + STALLED_STATES)
        else:
            # Still running, or a bucket this script does not model: never "done".
            bucket = rnd.choice(["pending", "", None, "queued", "neutral", text(rnd, string.ascii_lowercase, 1, 8) + "x"])
            state = rnd.choice(OTHER_STATES + ["STARTUP", "STALE_CACHE", "NOT_STALE", text(rnd, string.ascii_uppercase, 0, 8) + "Q"])
        checks.append({"name": f"job-{index}", "state": state, "bucket": bucket})
    verdict, counts = ci.classify(checks)
    assert verdict == model(checks), f"verdict {verdict!r}, want {model(checks)!r}, for {checks!r}"
    if verdict == "pass":
        raw = [str(c.get("bucket") or "").lower() for c in checks]
        assert all(b in OK_BUCKETS for b in raw), f"'pass' with a non-passing bucket in {checks!r}"
    for bucket in OK_BUCKETS + BAD_BUCKETS:
        want = sum(1 for c in checks if str(c.get("bucket") or "").lower() == bucket)
        assert counts[bucket] == want, f"counts[{bucket!r}] is {counts[bucket]}, want {want}, for {checks!r}"


run()
