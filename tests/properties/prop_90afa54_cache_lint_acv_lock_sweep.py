"""Bug sweep #343 (fix 90afa54): four low-severity bugs in gi-issue.py, idd-lint.py and gi-state.py.

One property per bug, each with the side that must keep working:
- gi-issue wrote every cache entry through one predictable `<entry>.tmp` name, so
  two writers tore each other's temp file. Property: `write_cache` lands the whole
  payload whatever sits at that name, never touches it, and leaves no temp file.
- idd-lint let an unreadable input escape as a traceback. Property: an input that
  is not readable UTF-8 (bad bytes, a directory, a missing file, bad stdin) is
  exit 2, and readable UTF-8 is returned verbatim.
- idd-lint P03 dropped the first table row as "the header" by position. Property:
  the P03 verdict of an Acceptance Criteria Verification table depends on its
  data rows only, the same with or without the header row, and the header row is
  never counted as data.
- gi-state left `run.lock.retired-<pid>` strays behind after a crash. Property:
  every --lock/--unlock removes all of them and nothing else; a dry run removes
  nothing.
"""

import contextlib
import io
import json
import os
import string
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from proptest import ROOT, load, prop, run, text  # noqa: E402

FIX = "90afa54"
FILES = ["src/shared/scripts/gi-issue.py", "scripts/idd-lint.py", "src/shared/scripts/gi-state.py"]
# The gi-issue.py hunk no longer reverse-applies (its imports changed), so the
# whole fix is undone by hand: each entry restores the pre-fix lines.
REVERT_SUBS = [
    (
        "src/shared/scripts/gi-issue.py",
        """        # mkstemp gives every writer its own temp name: two concurrent fetches
        # writing the same entry can no longer tear each other's temp file the
        # way a shared fixed `.tmp` name let them. Written then renamed so a
        # concurrent reader never sees half a file.
        fd, temp = tempfile.mkstemp(
            prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            # mkstemp creates 0600; keep the documented _CACHE_MODE.
            os.chmod(temp, _CACHE_MODE)
            os.replace(temp, path)
        except BaseException:
            try:
                os.close(fd)  # no-op if fdopen already took ownership
            except OSError:
                pass
            try:
                os.unlink(temp)
            except OSError:
                pass
            raise
""",
        """        temp = path.with_suffix(".tmp")
        # Written then renamed so a concurrent reader never sees half a file.
        with open(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, _CACHE_MODE), "w", encoding="utf-8") as handle:
            json.dump(payload, handle)
        os.replace(temp, path)
""",
    ),
    (
        "scripts/idd-lint.py",
        """        data_rows = [r for r in rows if len(r) >= 3 and not _is_acv_header(r)]
""",
        """        data_rows = [r for r in rows[1:] if len(r) >= 3] if rows else []
""",
    ),
    (
        "scripts/idd-lint.py",
        """    try:
        if path is None or path == "-":
            # POSIX Python may configure stdin with surrogateescape, which
            # silently accepts invalid UTF-8. Decode the byte stream strictly
            # so file and stdin inputs honor the same error contract.
            stream = getattr(sys.stdin, "buffer", sys.stdin)
            raw = stream.read()
            return raw.decode("utf-8") if isinstance(raw, bytes) else raw
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except (OSError, UnicodeDecodeError) as exc:
        # Unreadable input is a usage error, not a lint finding: keep the
        # documented 0/1/2 exit contract instead of a traceback.
        print(f"✗ idd-lint: cannot read input {path!r} — {exc}", file=sys.stderr)
        sys.exit(2)
""",
        """    if path is None or path == "-":
        return sys.stdin.read()
    with open(path, encoding="utf-8") as fh:
        return fh.read()
""",
    ),
    (
        "src/shared/scripts/gi-state.py",
        """        _sweep_retired_strays(paths["lock"])
        return _run_lock_locked(args, paths)
""",
        """        return _run_lock_locked(args, paths)
""",
    ),
    (
        "src/shared/scripts/gi-state.py",
        """        _sweep_retired_strays(paths["lock"])
        return _run_unlock_locked(args, paths)
""",
        """        return _run_unlock_locked(args, paths)
""",
    ),
]

ISSUE = "src/shared/scripts/gi-issue.py"
LINT = "scripts/idd-lint.py"
STATE = "src/shared/scripts/gi-state.py"
issue_mod = load(ISSUE)
lint = load(LINT)
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
PRINTABLE = string.ascii_letters + string.digits + " _-./:#"


def snapshot(directory):
    """{name: bytes, or None for a directory} of everything in the directory."""
    return {
        entry.name: (None if entry.is_dir() else entry.read_bytes())
        for entry in Path(directory).iterdir()
    }


# --- gi-issue: cache publication ---------------------------------------------


@prop()
def a_cache_write_never_depends_on_a_predictable_temp_name(rnd):
    payload = {
        "number": rnd.randint(1, 99999),
        "title": text(rnd, PRINTABLE + "é✓", 0, 40),
        "labels": [{"name": text(rnd, string.ascii_lowercase, 1, 8)} for _ in range(rnd.randint(0, 3))],
    }
    with tempfile.TemporaryDirectory() as directory:
        path = issue_mod.cache_path(
            Path(directory), payload["number"], ["number", "title", "labels"], rnd.choice((None, "o/r"))
        )
        # What the old fixed name was: another writer's half-written temp file,
        # or anything else that happens to live there.
        sibling = path.with_suffix(".tmp")
        occupant = rnd.choice(("nothing", "file", "file", "directory"))
        if occupant == "file":
            sibling.write_bytes(text(rnd, PRINTABLE + '{"', 0, 30).encode())
        elif occupant == "directory":
            sibling.mkdir()
        if rnd.random() < 0.3:
            path.write_text('{"stale": true}', encoding="utf-8")
        expected = snapshot(directory)
        issue_mod.write_cache(path, payload)
        shown = f"with {occupant} at {sibling.name}"
        assert path.is_file(), f"the cache entry was not written {shown}"
        assert json.loads(path.read_text(encoding="utf-8")) == payload, f"the cache entry is not the payload {shown}"
        assert path.stat().st_mode & 0o777 == 0o600, f"the cache entry is mode {oct(path.stat().st_mode & 0o777)}"
        expected[path.name] = path.read_bytes()
        assert snapshot(directory) == expected, (
            f"the write touched more than its own entry {shown}: {sorted(snapshot(directory))} "
            f"(expected {sorted(expected)}, contents unchanged)"
        )


# --- idd-lint: unreadable input ----------------------------------------------


def invalid_utf8(rnd):
    bad = rnd.choice((b"\xff", b"\xfe\xff", b"\xc3\x28", b"\xe2\x82", b"\x80", b"\xf8\x88\x80\x80", b"\xed\xa0\x80"))
    return text(rnd, PRINTABLE + "\n", 0, 20).encode() + bad + text(rnd, PRINTABLE + "\n", 0, 20).encode()


def read_input(path):
    """('text', str) when it returns, ('exit', code) on SystemExit, ('raised', why) otherwise."""
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            return "text", lint.read_input(path)
    except SystemExit as exc:
        return "exit", exc.code
    except Exception as exc:  # noqa: BLE001 - the escape is the bug under test
        return "raised", f"{type(exc).__name__}: {exc}"


@prop()
def an_unreadable_input_file_is_exit_2(rnd):
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory) / (text(rnd, string.ascii_lowercase, 1, 8) + ".md")
        kind = rnd.choice(("invalid utf-8", "invalid utf-8", "a directory", "a missing file"))
        if kind == "invalid utf-8":
            target.write_bytes(invalid_utf8(rnd))
            kind = f"invalid utf-8 {target.read_bytes()!r}"
        elif kind == "a directory":
            target.mkdir()
        outcome = read_input(str(target))
        assert outcome == ("exit", 2), f"reading {kind} gave {outcome!r}, not exit 2"


@prop()
def a_readable_input_file_is_returned_verbatim(rnd):
    body = text(rnd, PRINTABLE + "\n\t|é→✓日本", 0, 200)
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory) / "body.md"
        target.write_bytes(body.encode("utf-8"))
        outcome = read_input(str(target))
        assert outcome == ("text", body), f"a readable body {body!r} came back as {outcome!r}"


@prop(examples=8)
def invalid_utf8_on_stdin_is_exit_2(rnd):
    data = invalid_utf8(rnd)
    argv = rnd.choice((["issue"], ["issue", "-"], ["pr", "-"], ["--level", "L2", "pr"]))
    done = subprocess.run(
        [sys.executable, str(ROOT / LINT), *argv], input=data, capture_output=True, env=ENV
    )
    stderr = done.stderr.decode("utf-8", "replace")
    assert done.returncode == 2 and "Traceback" not in stderr, (
        f"idd-lint {' '.join(argv)} with stdin {data!r} exited {done.returncode}: {stderr.strip()[-200:]!r}"
    )


# --- idd-lint: P03 header by content -----------------------------------------


def cell(rnd):
    word = text(rnd, string.ascii_lowercase + string.digits + " ", 1, 14).strip() or "x"
    return word + "x" if word in ("criterion", "status", "evidence") else word


def p03(body):
    found = [f for f in lint.lint_pr(body, None, None, "L2") if f.code == "P03"]
    assert len(found) == 1, f"expected one P03 finding, got {len(found)}"
    return found[0].severity, found[0].message


@prop()
def the_acv_verdict_depends_on_the_data_rows_only(rnd):
    rows = []
    for _ in range(rnd.randint(0, 5)):
        status = rnd.choice(("pass", "pass", "pass", "fail", "unverified", "PASS", "Unverified"))
        if rnd.random() < 0.15:
            status = rnd.choice(("done", "ok", "passed", "yes", "", "n/a"))
        evidence = "" if rnd.random() < 0.15 else cell(rnd)
        rows.append((cell(rnd), status, evidence))
    table = [f"| {c} | {s} | {e} |" for c, s, e in rows]
    header = rnd.choice(("| Criterion | Status | Evidence |", "| criterion | status | evidence |",
                         "|Criterion|Status|Evidence|", "| CRITERION | STATUS | EVIDENCE |"))
    rule = rnd.choice(("|---|---|---|", "| --- | --- | --- |", "|:---|:---:|---:|"))
    top = "Closes #" + str(rnd.randint(1, 999)) + "\n\n## Acceptance Criteria Verification\n\n"
    tail = "\n\n## Changes\n\n- one\n"
    bare = top + "\n".join(([rule] if rnd.random() < 0.3 else []) + table) + tail
    headed = top + "\n".join([header, rule] + table) + tail

    sound = bool(rows) and all(s.lower() in ("pass", "fail", "unverified") and e for _, s, e in rows)
    for name, body in (("headerless", bare), ("headed", headed)):
        severity, message = p03(body)
        assert (severity == "ok") == sound, (
            f"{name} table with data rows {rows!r} was judged {severity}: {message}"
        )
    assert p03(bare) == p03(headed), (
        f"the header row changed the verdict for data rows {rows!r}: "
        f"headerless {p03(bare)!r}, headed {p03(headed)!r}"
    )


# --- gi-state: retired-lock strays -------------------------------------------


@prop(examples=10)
def lock_and_unlock_sweep_retired_strays_and_nothing_else(rnd):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        strays = {f"run.lock.retired-{rnd.randint(1, 4_000_000)}" for _ in range(rnd.randint(1, 4))}
        for name in strays:
            (root / name).write_bytes(rnd.choice((b"", b"null", b'{"run_id": "old", "pid": 7}', b"\xff\x00")))
        for name in rnd.sample(
            ("run.lock.retired", "other.lock.retired-12", "run-state.json.retired-3", "notes.txt",
             "last-run-report.md", "xrun.lock.retired-9"), rnd.randint(0, 4),
        ):
            (root / name).write_bytes(text(rnd, PRINTABLE, 0, 12).encode())
        argv = rnd.choice((
            ["--lock", "--run-id", "r343"], ["--lock", "--run-id", "r343", "--pid", "1"],
            ["--unlock", "--force"], ["--unlock", "--run-id", "r343"],
            ["--lock", "--run-id", "r343", "--dry-run"], ["--unlock", "--force", "--dry-run"],
        ))
        before = snapshot(directory)
        done = subprocess.run(
            [sys.executable, str(ROOT / STATE), *argv, "--dir", directory],
            input="", capture_output=True, text=True, env=ENV,
        )
        assert done.returncode == 0, f"gi-state {' '.join(argv)} exited {done.returncode}: {done.stderr.strip()}"
        after = snapshot(directory)
        after.pop("run.lock", None)  # the lock the command itself took
        shown = f"gi-state {' '.join(argv)} over {sorted(before)}"
        if "--dry-run" in argv:
            assert after == before, f"a dry run changed the directory: {shown} → {sorted(after)}"
        else:
            kept = {name: data for name, data in before.items() if name not in strays}
            left = sorted(set(after) & strays)
            assert not left, f"retired strays survived: {shown} left {left}"
            assert after == kept, f"the sweep touched other files: {shown} → {sorted(after)}"


run()
