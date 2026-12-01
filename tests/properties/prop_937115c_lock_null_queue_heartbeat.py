"""Bugs #287 and #289 (fix 937115c): leftover run-lock and run-state review notes in gi-state.py.

Four distinct bugs, one property each (plus the side that must keep working):
- A lock file holding JSON `null` read the same as "no file", so --lock refused
  it forever and --unlock --force reported it absent while leaving it. Property:
  `_read_json_file` answers (None, None) only for a missing path, and a lock file
  that is not a JSON object never blocks --lock and is really removed by
  --unlock --force.
- `queue` is the run's recorded intent, yet an --update patch could rewrite it.
  Property: no patch naming `queue` is accepted, and no accepted patch changes it.
- The --update heartbeat refreshed any lock carrying the run id. Property: only
  the owner (same run id, same known pid, same host) has its heartbeat moved;
  every other lock file is left byte-identical.
- A lock's identity ignored its host. Property: `_retire_lock` retires the lock
  it classified and nothing else: a lock differing in run id, start time, pid or
  host is put back untouched.
"""

import copy
import json
import os
import socket
import string
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from proptest import ROOT, load, prop, run, text  # noqa: E402

FIX = "937115c"
FILES = ["src/shared/scripts/gi-state.py"]
# The fix's diff no longer reverse-applies (later refactors moved every hunk).
# Each entry undoes one of its behaviour changes in today's code.
REVERT_SUBS = [
    (  # JSON null is an error of its own
        "src/shared/scripts/gi-state.py",
        """    if parsed is None:
        return None, f"{path} is JSON null"
    return parsed, None
""",
        """    return parsed, None
""",
    ),
    (  # queue is --init only
        "src/shared/scripts/gi-state.py",
        """PATCH_SCALARS = ("phase", "mode", "invocation", "limit", "report_path")""",
        """PATCH_SCALARS = ("phase", "mode", "invocation", "limit", "queue", "report_path")""",
    ),
    (
        "src/shared/scripts/gi-state.py",
        """        raise InputError("queue is recorded at --init and cannot be patched")
""",
        """        pass
""",
    ),
    (
        "src/shared/scripts/gi-state.py",
        """    _check_str(patch, "report_path")
    if "limit" in patch""",
        """    _check_str(patch, "report_path")
    _check_int_list(patch, "queue")
    if "limit" in patch""",
    ),
    (  # the heartbeat requires ownership, not just the run id
        "src/shared/scripts/gi-state.py",
        """    if not _pid_known(pid):
        return

    def refresh() -> None:""",
        """    def refresh() -> None:""",
    ),
    (
        "src/shared/scripts/gi-state.py",
        """        if not _owns_lock(parsed, run_id, pid):
            return
        observed = _lock_identity(parsed)""",
        """        if parsed.get("run_id") != run_id:
            return
        observed = _lock_identity(parsed)""",
    ),
    (  # the host is part of a lock's identity
        "src/shared/scripts/gi-state.py",
        """        lock.get("pid"),
        lock.get("host"),
    )""",
        """        lock.get("pid"),
    )""",
    ),
]

SCRIPT = "src/shared/scripts/gi-state.py"
state_mod = load(SCRIPT)
NOW = "2026-01-01T00:00:00Z"
OLD = "2000-01-01T00:00:00Z"
HOST = socket.gethostname()
WS = " \t\r\n"


def _cli(directory, *argv, payload=None):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run(
        [sys.executable, str(ROOT / SCRIPT), *argv, "--dir", str(directory)],
        input="" if payload is None else json.dumps(payload),
        capture_output=True, text=True, env=env,
    )


def json_null(rnd):
    return (text(rnd, WS, 0, 3) + "null" + text(rnd, WS, 0, 3)).encode()


def not_an_object(rnd):
    """Bytes of a lock file that cannot name a run: anything but a JSON object."""
    kind = rnd.choice(("null", "null", "null", "scalar", "array", "garbage", "empty", "binary"))
    if kind == "null":
        return json_null(rnd)
    if kind == "scalar":
        return json.dumps(rnd.choice((0, 7, -1, 1.5, True, False, "run.lock", ""))).encode()
    if kind == "array":
        return json.dumps([rnd.randint(0, 9) for _ in range(rnd.randint(0, 3))]).encode()
    if kind == "garbage":
        return text(rnd, string.ascii_letters + "{[:,", 1, 12).encode() + b"{"
    if kind == "empty":
        return text(rnd, WS, 0, 3).encode()
    return bytes(rnd.randrange(128, 256) for _ in range(rnd.randint(1, 8)))


@prop()
def only_a_missing_file_reads_as_absent(rnd):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / rnd.choice(("run.lock", "run-state.json"))
        assert state_mod._read_json_file(path) == (None, None), "a missing file must read as (None, None)"
        if rnd.random() < 0.25:
            value = {"run_id": "r" + text(rnd, string.digits, 1, 6), "pid": rnd.randint(0, 99999)}
            path.write_text(text(rnd, WS, 0, 2) + json.dumps(value), encoding="utf-8")
            assert state_mod._read_json_file(path) == (value, None), f"an object lock did not read back: {value!r}"
            return
        content = not_an_object(rnd)
        path.write_bytes(content)
        parsed, error = state_mod._read_json_file(path)
        assert not (parsed is None and error is None), (
            f"an existing file holding {content!r} read as (None, None), the answer for a missing file"
        )


@prop(examples=10)
def a_lock_that_is_not_an_object_never_blocks(rnd):
    content = json_null(rnd) if rnd.random() < 0.5 else not_an_object(rnd)
    run_id = "r" + text(rnd, string.ascii_lowercase + string.digits, 1, 10)
    with tempfile.TemporaryDirectory() as directory:
        lock = Path(directory) / "run.lock"
        lock.write_bytes(content)
        done = _cli(directory, "--unlock", "--force")
        assert done.returncode == 0, f"--unlock --force failed on {content!r}: {done.stderr.strip()}"
        assert not lock.exists(), (
            f"--unlock --force answered {done.stdout.strip()} but left the lock file holding {content!r}"
        )
        lock.write_bytes(content)
        done = _cli(directory, "--lock", "--run-id", run_id)
        assert done.returncode == 0, (
            f"--lock was refused by a lock file holding {content!r}: exit {done.returncode}, {done.stdout.strip()}"
        )
        taken = json.loads(lock.read_text(encoding="utf-8"))
        assert isinstance(taken, dict) and taken.get("run_id") == run_id, (
            f"after --lock over {content!r} the lock is {taken!r}, not run {run_id}"
        )


def _legal_patch(rnd):
    return rnd.choice((
        {"mode": text(rnd, string.ascii_lowercase, 1, 8)},
        {"invocation": "/auto-pilot " + text(rnd, string.digits + " ", 0, 8)},
        {"limit": rnd.choice((None, rnd.randint(1, 20)))},
        {"skip_list": [rnd.randint(1, 500) for _ in range(rnd.randint(0, 3))]},
        {"processed": [{"issue": rnd.randint(1, 500), "outcome": "merged", "pr": rnd.randint(1, 500)}]},
        {"phase": "triage"},
        {"report_path": ".idd/last-run-report.md"},
    ))


@prop()
def the_queue_recorded_at_init_is_never_rewritten(rnd):
    queue = [rnd.randint(1, 500) for _ in range(rnd.randint(0, 5))]
    state = state_mod.normalize_init({"run_id": "r287", "queue": queue}, now=NOW)
    assert state["queue"] == queue, f"--init did not record the queue {queue!r}"
    for _ in range(rnd.randint(1, 6)):
        patch = _legal_patch(rnd)
        if rnd.random() < 0.5:
            value = rnd.choice((
                [rnd.randint(1, 500) for _ in range(rnd.randint(0, 5))], [], None, list(queue), queue[:-1],
            ))
            patch = dict(patch, queue=value) if rnd.random() < 0.5 else {"queue": value}
            before = copy.deepcopy(state)
            try:
                state_mod.merge_patch(state, copy.deepcopy(patch), now=NOW)
            except state_mod.InputError:
                assert state == before, f"a refused queue patch mutated the state: {patch!r}"
            else:
                raise AssertionError(f"a patch naming queue was accepted over the recorded {queue!r}: {patch!r}")
        else:
            state = state_mod.merge_patch(state, patch, now=NOW)
            assert state["queue"] == queue, f"{patch!r} changed the queue from {queue!r} to {state['queue']!r}"


@prop(examples=14)
def only_the_owner_has_its_heartbeat_refreshed(rnd):
    run_id = "r" + text(rnd, string.ascii_lowercase + string.digits, 1, 10)
    caller_pid = rnd.randint(2, 4_000_000)
    lock = {"run_id": run_id, "pid": caller_pid, "host": HOST, "started_at": OLD, "heartbeat": OLD}
    # Besides the owner, every way a lock carrying this run's id can be someone else's.
    relation = rnd.choice((
        "owner", "owner", "other pid", "other host", "ownerless lock", "no pid in lock",
        "caller names no pid", "other run",
    ))
    if relation == "other pid":
        lock["pid"] = caller_pid + rnd.randint(1, 50)
    elif relation == "other host":
        lock["host"] = HOST + ".elsewhere"
    elif relation == "ownerless lock":
        lock["pid"] = 0
    elif relation == "no pid in lock":
        del lock["pid"]
    elif relation == "caller names no pid":
        caller_pid = 0
        lock["pid"] = rnd.choice((0, rnd.randint(2, 4_000_000)))
    elif relation == "other run":
        lock["run_id"] = run_id + "-other"
    owner = relation == "owner"
    with tempfile.TemporaryDirectory() as directory:
        state = state_mod.normalize_init({"run_id": run_id}, now=NOW)
        (Path(directory) / "run-state.json").write_text(state_mod._render_json(state), encoding="utf-8")
        lock_file = Path(directory) / "run.lock"
        lock_file.write_text(state_mod._render_json(lock), encoding="utf-8")
        before = lock_file.read_bytes()
        state_before = (Path(directory) / "run-state.json").read_bytes()
        done = _cli(directory, "--update", "--pid", str(caller_pid), payload={"mode": "balanced"})
        # A lock naming a live (or unverifiable, foreign-host) owner other than
        # the caller refuses the write itself: exit 3, state and lock unchanged.
        refused = (
            not owner and done.returncode == 3 and "does not own it" in done.stderr
            and (Path(directory) / "run-state.json").read_bytes() == state_before
        )
        assert done.returncode == 0 or refused, f"--update failed: {done.stderr.strip()}"
        shown = f"({relation}) lock {lock!r}, checkpoint by run {run_id} --pid {caller_pid}"
        if owner:
            after = json.loads(lock_file.read_text(encoding="utf-8"))
            assert after.get("heartbeat") != OLD, f"the owner's heartbeat was not refreshed: {shown}"
            assert {**after, "heartbeat": OLD} == lock, f"the heartbeat rewrote more than the heartbeat: {after!r}"
        else:
            assert lock_file.read_bytes() == before, (
                f"a lock this caller does not own was rewritten: {shown} → {lock_file.read_text(encoding='utf-8')!r}"
            )


@prop()
def retire_removes_only_the_lock_it_classified(rnd):
    def lock(run_id, started, pid, host):
        return {"run_id": run_id, "started_at": started, "pid": pid, "host": host, "heartbeat": OLD}

    seen = lock("r" + text(rnd, string.digits, 1, 5), OLD, rnd.randint(0, 99999), rnd.choice((HOST, "host-a")))
    on_disk = dict(seen)
    changed = []
    if rnd.random() < 0.75:
        # Mostly one field, so a host-only difference is drawn often.
        fields = ("run_id", "started_at", "pid", "host")
        changed = [rnd.choice(fields)] if rnd.random() < 0.7 else rnd.sample(fields, rnd.randint(2, 4))
        for field in changed:
            on_disk[field] = {
                "run_id": seen["run_id"] + "x", "started_at": NOW,
                "pid": seen["pid"] + 1, "host": seen["host"] + ".other",
            }[field]
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "run.lock"
        path.write_text(json.dumps(on_disk), encoding="utf-8")
        verdict = state_mod._retire_lock(path, state_mod._lock_identity(seen))
        if changed:
            assert verdict == "changed" and path.exists() and json.loads(path.read_text(encoding="utf-8")) == on_disk, (
                f"classified {seen!r} but retired a lock differing in {changed}: {on_disk!r} (verdict {verdict})"
            )
        else:
            assert verdict == "retired" and not path.exists(), f"the classified lock was not retired: {verdict}"
        assert sorted(os.listdir(directory)) in ([], ["run.lock"]), f"stray files left: {os.listdir(directory)}"


run()
