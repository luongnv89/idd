"""Bug #273 (fix fa46cae): the CI wait answered pass/fail on the first terminal snapshot.

A check that registered a few seconds after an all-green first poll was never
seen, so a caller merged on "pass" while a required check had not started. The
same wait also confirmed "no CI configured" for a PR whose checks had been
seen and then vanished, and returned a terminal verdict from a poll that came
back after the deadline.

Properties, over random poll scripts (check sets that grow, shrink, go pending
and finish; slow polls; any interval, timeout, settle window and grace):
- a pass/fail verdict is only ever returned for a check-name set that was
  terminal and unchanged on at least two consecutive polls spanning the settle
  window, observed before the deadline, and it describes the last snapshot;
- a check that registers after a green first poll decides the verdict;
- a check set that never changes is still answered with its real verdict
  (the wait does not hide behind "pending");
- "none_confirmed" is never true once any poll has shown a check, and is still
  true for a PR that never shows one.
"""

import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from proptest import load, prop, run, text  # noqa: E402

FIX = "fa46cae"
FILES = ["src/shared/scripts/gi-ci-wait.py"]
# The fix's diff no longer reverse-applies (the module docstring and the
# classifier around it were rewritten since). This puts the pre-fix loop back:
# stop on the first terminal snapshot, no deadline re-check, and no memory of
# checks seen earlier. The settle_window parameter and the "settled" key stay
# so the same call works on both trees; pre-fix nothing ever sets them.
REVERT_SUBS = [
    (
        "src/shared/scripts/gi-ci-wait.py",
        """        if once:
            # --once is intentionally a diagnostic escape hatch. It cannot
            # establish that the returned snapshot has settled.
            break

        # Re-read the clock after the poll returns and before considering any
        # terminal verdict. A slow gh call may cross the deadline; timeout wins
        # over settlement so a late snapshot can never authorize a merge.
        elapsed = clock() - started
        if elapsed >= timeout:
            verdict = "pending"
            settled = False
            break

        if verdict in TERMINAL_VERDICTS:
            membership = tuple(
                sorted(str(check.get("name") or "") for check in checks)
            )
            if membership != stable_membership:
                stable_membership = membership
                stable_since = clock()
                terminal_observations = 1
            else:
                terminal_observations += 1
            assert stable_since is not None
            stable_elapsed = clock() - stable_since
            if terminal_observations >= 2 and stable_elapsed >= settle_window:
                settled = True
                break
        else:
            # Pending and empty snapshots are not terminal evidence. A later
            # terminal snapshot must establish a fresh settle window.
            stable_membership = None
            stable_since = None
            terminal_observations = 0

        # Only sleep when a full further interval still fits inside the budget.
        # Sleeping past the deadline would report an elapsed time the caller
        # never agreed to wait. A terminal set that has not settled is reported
        # as pending at the deadline, never as an early pass/fail.
        if elapsed + interval > timeout:
            verdict = "pending"
            break
""",
        """        if once or verdict in TERMINAL_VERDICTS:
            break
        elapsed = clock() - started
        # Only sleep when a full further interval still fits inside the budget.
        # Sleeping past the deadline would report an elapsed time the caller
        # never agreed to wait.
        if elapsed + interval > timeout:
            break
""",
    ),
    (
        "src/shared/scripts/gi-ci-wait.py",
        """            and not once
            and not checks_ever_seen
""",
        """            and not once
""",
    ),
]

ci = load("src/shared/scripts/gi-ci-wait.py")

OK_BUCKETS = ["pass", "skipping"]
BAD_BUCKETS = ["fail", "cancel"]
NAME = string.ascii_lowercase + string.digits + "-"


class Script:
    """A scripted gh: poll N returns snapshot N and takes latency N seconds."""

    def __init__(self, snapshots, latencies):
        self.snapshots = snapshots
        self.latencies = latencies
        self.now = 500.0
        self.started = self.now
        self.seen = []  # (seconds since start when the poll returned, snapshot)

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds

    def poll(self, pr, repo):
        index = min(len(self.seen), len(self.snapshots) - 1)
        self.now += self.latencies[min(len(self.seen), len(self.latencies) - 1)]
        snapshot = self.snapshots[index]
        self.seen.append((self.now - self.started, snapshot))
        return None if snapshot is None else [dict(check) for check in snapshot]


def verdict_of(snapshot):
    if not snapshot:
        return "none"
    buckets = [check["bucket"] for check in snapshot]
    if "pending" in buckets:
        return "pending"
    return "fail" if any(b in BAD_BUCKETS for b in buckets) else "pass"


def names_of(snapshot):
    return sorted(check["name"] for check in snapshot or [])


def random_script(rnd):
    """A check set that evolves from poll to poll the way a real PR's does."""
    current = {}
    fresh = iter(range(1000))

    def add():
        current[f"check-{next(fresh)}-{text(rnd, NAME, 0, 4)}"] = rnd.choice(OK_BUCKETS * 3 + BAD_BUCKETS + ["pending"] * 2)

    for _ in range(rnd.randint(0, 4)):
        add()
    snapshots = []
    for _ in range(rnd.randint(1, 12)):
        move = rnd.random()
        if move < 0.25:
            add()  # a check registers late
        elif move < 0.35 and current:
            del current[rnd.choice(sorted(current))]  # a check disappears
        elif move < 0.60 and current:
            current[rnd.choice(sorted(current))] = rnd.choice(OK_BUCKETS * 3 + BAD_BUCKETS + ["pending"])
        # otherwise nothing changed between two polls
        if not current and rnd.random() < 0.5:
            snapshots.append(None)
        else:
            snapshots.append([{"name": n, "state": b.upper(), "bucket": b} for n, b in sorted(current.items())])
    return snapshots


def run_wait(rnd, snapshots, interval, timeout, settle, grace, slow=True):
    latencies = [rnd.choice([0, 0, 0, 1, 2, rnd.randint(0, interval), rnd.randint(0, timeout)]) if slow else 0
                 for _ in range(len(snapshots) + 1)]
    script = Script(snapshots, latencies)
    ci.poll_once = script.poll
    result = ci.wait("7", None, interval, timeout, none_grace=grace, settle_window=settle,
                     sleep=script.sleep, clock=script.clock)
    case = (f"interval={interval} timeout={timeout} settle_window={settle} none_grace={grace} "
            f"polls(t, verdict, names)={[(t, verdict_of(s), names_of(s)) for t, s in script.seen]!r}")
    return result, script, case


@prop(400)
def a_terminal_verdict_needs_a_settled_check_set(rnd):
    snapshots = random_script(rnd)
    interval = rnd.randint(1, 60)
    timeout = interval * rnd.randint(1, 30) + rnd.randint(0, interval)
    settle = rnd.choice([0, 0, rnd.randint(0, 2 * interval), 30])
    result, script, case = run_wait(rnd, snapshots, interval, timeout, settle, rnd.randint(0, 120))
    verdict = result["verdict"]
    assert result["polls"] == len(script.seen), f"polls={result['polls']} but gh was asked {len(script.seen)} times: {case}"
    if verdict not in ("pass", "fail"):
        assert not result.get("settled"), f"verdict {verdict!r} claims to be settled: {case}"
        return
    last_time, last = script.seen[-1]
    assert verdict == verdict_of(last), f"verdict {verdict!r} does not describe the last snapshot: {case}"
    assert names_of(result["checks"]) == names_of(last), f"checks {names_of(result['checks'])!r} are not the last snapshot: {case}"
    # The run of polls, ending at the last one, that showed this same terminal name set.
    run_start = len(script.seen) - 1
    while run_start > 0:
        _, earlier = script.seen[run_start - 1]
        if verdict_of(earlier) in ("pass", "fail") and names_of(earlier) == names_of(last):
            run_start -= 1
        else:
            break
    observations = len(script.seen) - run_start
    assert observations >= 2, f"verdict {verdict!r} from a check set seen on {observations} poll only: {case}"
    stable_for = last_time - script.seen[run_start][0]
    assert stable_for >= settle, f"verdict {verdict!r} after the set was stable for {stable_for}s < settle window: {case}"
    assert last_time < timeout, f"verdict {verdict!r} from a poll that returned at {last_time}s, past the deadline: {case}"
    assert result.get("settled") is True, f"verdict {verdict!r} is not marked settled: {case}"


@prop()
def a_check_registering_after_a_green_first_poll_decides_the_verdict(rnd):
    green = [{"name": f"early-{i}-{text(rnd, NAME, 0, 4)}", "state": "SUCCESS", "bucket": rnd.choice(OK_BUCKETS)}
             for i in range(rnd.randint(1, 4))]
    late = {"name": "late-" + text(rnd, NAME, 1, 6), "state": "FAILURE", "bucket": rnd.choice(BAD_BUCKETS)}
    running = dict(late, state="IN_PROGRESS", bucket="pending")
    # Green alone on the first poll; then the late check registers, runs, and fails.
    snapshots = [green] + [green + [running]] * rnd.randint(0, 3) + [green + [late]]
    interval = rnd.randint(1, 60)
    settle = rnd.randint(0, interval)
    timeout = interval * (len(snapshots) + 4 + rnd.randint(0, 20))
    result, script, case = run_wait(rnd, snapshots, interval, timeout, settle, rnd.randint(0, 120), slow=False)
    assert result["verdict"] == "fail", f"verdict {result['verdict']!r}, want 'fail' from the late check: {case}"
    assert late["name"] in [c["name"] for c in result["failing"]], f"late check missing from failing: {case}"
    assert late["name"] in names_of(result["checks"]), f"late check missing from checks: {case}"


@prop()
def an_unchanging_terminal_set_gets_its_real_verdict(rnd):
    checks = [{"name": f"job-{i}-{text(rnd, NAME, 0, 4)}", "state": "DONE", "bucket": rnd.choice(OK_BUCKETS * 2 + BAD_BUCKETS)}
              for i in range(rnd.randint(1, 6))]
    interval = rnd.randint(1, 60)
    settle = rnd.randint(0, 3 * interval)
    needed = max(1, -(-settle // interval)) * interval
    timeout = needed + interval * rnd.randint(1, 20)
    result, script, case = run_wait(rnd, [checks], interval, timeout, settle, rnd.randint(0, 120), slow=False)
    assert result["verdict"] == verdict_of(checks), f"verdict {result['verdict']!r}, want {verdict_of(checks)!r}: {case}"
    assert result["elapsed_s"] <= needed, f"waited {result['elapsed_s']}s for a set that settles in {needed}s: {case}"
    assert sorted(c["name"] for c in result["failing"]) == sorted(c["name"] for c in checks if c["bucket"] in BAD_BUCKETS), \
        f"failing does not list the failed checks: {case}"


@prop()
def checks_that_vanished_are_never_confirmed_as_no_ci(rnd):
    seen_first = [[{"name": f"job-{i}", "state": "IN_PROGRESS", "bucket": "pending"} for i in range(rnd.randint(1, 4))]
                  for _ in range(rnd.randint(1, 4))]
    snapshots = seen_first + [rnd.choice([None, []])]  # then gh reports no checks at all, forever
    interval = rnd.randint(1, 60)
    grace = rnd.randint(0, interval * 3)
    timeout = interval * (len(snapshots) + 4) + grace + rnd.randint(0, 600)
    result, script, case = run_wait(rnd, snapshots, interval, timeout, rnd.randint(0, 60), grace, slow=False)
    assert result["verdict"] in ("none", "pending"), f"verdict {result['verdict']!r} for a PR with no finished check: {case}"
    assert result["none_confirmed"] is False, f"none_confirmed is true although checks were seen earlier: {case}"


@prop()
def a_pr_that_never_shows_a_check_is_confirmed_as_no_ci(rnd):
    interval = rnd.randint(1, 60)
    grace = rnd.randint(0, interval * 3)
    timeout = grace + interval * rnd.randint(2, 20)
    result, script, case = run_wait(rnd, [rnd.choice([None, []])], interval, timeout, rnd.randint(0, 60), grace, slow=False)
    assert result["verdict"] == "none", f"verdict {result['verdict']!r}, want 'none': {case}"
    assert result["none_confirmed"] is True, f"an empty check list that outlived the grace window is not confirmed: {case}"
    assert result["elapsed_s"] >= grace, f"confirmed after {result['elapsed_s']}s, before the {grace}s grace window: {case}"


run()
