#!/usr/bin/env python3
"""Validate, normalize, and append one `.idd/runs.jsonl` telemetry record.

Reads a single JSON object on stdin — the record a skill wants to log — and
either appends it to the run log (`--append`, the default) or prints the
normalized form without writing anything (`--echo`). `--echo` is the machine
form of the `--no-run-log` contract: an inner `/issue-resolver` run suppressed
by `/auto-pilot` still wants its telemetry checked and normalized before it is
returned to the orchestrator, but must not create a second line for the issue.

Normalization is the part worth centralizing: the researcher's 5-value
complexity scale is collapsed to the run log's 3 values, optional keys whose
value is null are dropped rather than written, a missing `ts` is filled from the
UTC clock, and the keys are emitted in the canonical order so the file stays
greppable and diffable.

Cost and provenance (issue #562) are five optional keys, validated here and
never invented: `tokens` (integer >= 1) and `agents` (integer >= 0) are the
values the run's Run Stats Footer printed, `model` and `effort` name the
session that ran it, and `skill_version` is the writing skill's own `X.Y.Z`.
A writer omits what it does not know; `tokens: 0` is rejected because a
host-reported count is never zero and a zero-filled one would pull the
per-release median toward a number nobody measured.

`revert_pr` (issue #571) is the PR a `/issue-pr-review --revert` row opened;
that row's `pr` is the reverted PR, and it needs both as integers; no other
row may carry `revert_pr`.

`first_review` is the PR review's first verdict, `pass` or `fail`, which
`/auto-pilot` records for `--stats`' first-pass rate. Only an auto-pilot row
that names its PR may carry it.

`break_glass` (issue #755) records that the merge floor was met through the
repo's break-glass label. It is a boolean: `true` is written, `false` is
dropped like an absent field on every row, anything else is exit 3, and `true`
is allowed only on a row that records a merge (`merged`, `partial_followup`,
`break_glass_merged`): on any other row it is exit 3. A standalone
`/issue-pr-review` that merged that way writes a `break_glass_merged` row,
which needs an integer `pr` and `break_glass: true`; like `revert_opened` it
marks a PR, it is not a run.

`--failure-streak N` is the one **read** mode. It scans the log backwards and
counts the issue's leading run of `failed` outcomes — the consecutive
most-recent records for that issue — stopping at the first record for that
issue whose outcome is anything else. Records for other issues are stepped over
and never reset the count. It prints one JSON line and writes nothing:

    {"mode":"failure_streak","issue":N,"streak":N,"threshold":F,"quarantine":bool}

`quarantine` is `streak >= threshold` and `threshold > 0`; `--threshold 0`
disables quarantine outright, so it is always false.

Rotation keeps the active log small (F-PERF-006). Before an append-mode write
(`--append` or `--append-once`) the active log is renamed to a timestamped
segment beside itself — `runs-<YYYYMMDDTHHMMSSZ>.jsonl` — when it has reached
`--rotate-max-bytes` or sat idle past `--rotate-max-days`; the new record then
starts a fresh active log. Rotation is best-effort like every other write: a
failed rename warns on stderr and the record still appends. Readers scan a
bounded tail — the newest `--tail-segments` segments plus the active log,
oldest first — so streaks and idempotency checks survive rotation.

The count is deliberately **soft**. The run log is gitignored, best-effort and
deletable, so it can only ever carry *progress toward* quarantine — the durable
state is the label `/auto-pilot` applies at the threshold. That asymmetry sets
the failure behavior: a log that cannot be read in full is not an error that
stops a run, it is exit 4 with a `streak` of 0 and `quarantine` false, printed
anyway so a caller that ignores the exit code still cannot quarantine an issue
on evidence it never read. Losing the log loses progress toward a quarantine,
never an existing one. Malformed individual lines are skipped rather than
fatal, for the same reason a reader must tolerate unknown keys: this file has
no schema migration.

Exit codes
  0  record valid; appended (--append) or printed (--echo). With
     --failure-streak: the log was read and the streak printed
  2  usage error
  3  record invalid — nothing was written
  4  the append itself failed — the record was valid; writing the run log is
     best-effort and non-fatal, so a caller must not fail its run on this.
     With --failure-streak: the log is missing or unreadable — the fail-open
     `streak: 0` line is still printed

Authored at src/shared/scripts/gi-runlog.py — do not edit installed copies;
edit the source and run ./scripts/build.sh.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX hosts fail closed at runtime
    fcntl = None

DEFAULT_LOG_PATH = ".idd/runs.jsonl"

# Rotation (F-PERF-006): the active log never grows without bound. Before an
# append-mode write, a log at or above the byte ceiling — or idle past the day
# ceiling, measured from the file's mtime so backdated `ts` fields never
# trigger it — renames to a timestamped segment beside itself and the append
# lands in a fresh active log.
DEFAULT_ROTATE_MAX_BYTES = 1024 * 1024
DEFAULT_ROTATE_MAX_DAYS = 30

# How deep readers scan: the newest N rotated segments plus the active log,
# oldest first. A bound keeps every read O(window) after years of appends; a
# streak or event_id rotated out of the window has left its scope.
DEFAULT_TAIL_SEGMENTS = 10

# Rotated-segment stamp: compact UTC, sorts lexicographically in chronological
# order because every field is zero-padded and fixed-width.
SEGMENT_STAMP_FORMAT = "%Y%m%dT%H%M%SZ"

# Consecutive failed runs before `/auto-pilot` quarantines an issue. Mirrors the
# documented `autopilot.quarantine_after` default so an omitted --threshold
# answers exactly what the skill's default configuration would have asked for.
DEFAULT_QUARANTINE_AFTER = 3

# The one outcome that extends a streak. Every skill writes `failed` with the
# same meaning, so the count does not have to know which skill wrote the line.
FAILURE_OUTCOME = "failed"

# Canonical emission order. Every optional key that survives normalization is
# written in this position, so lines from different writers stay comparable.
KEY_ORDER = (
    "ts",
    "event_id",
    "issue",
    "mode",
    "skill",
    "complexity",
    "profile",
    "agent_overrides",
    "qa_cycles",
    "ceiling",
    "breach_reason",
    "outcome",
    "pr",
    "revert_pr",
    "first_review",
    "break_glass",
    "verification",
    "rules_hit",
    "duration_s",
    "phases",
    "tokens",
    "agents",
    "model",
    "effort",
    "skill_version",
    "skipped_reason",
)

REQUIRED_KEYS = ("ts", "issue", "mode", "skill", "outcome", "pr")
OPTIONAL_KEYS = (
    "event_id",
    "complexity",
    "profile",
    "agent_overrides",
    "qa_cycles",
    "ceiling",
    "breach_reason",
    "revert_pr",
    "first_review",
    "break_glass",
    "verification",
    "rules_hit",
    "duration_s",
    "phases",
    "tokens",
    "agents",
    "model",
    "effort",
    "skill_version",
    "skipped_reason",
)

# Policy QA-cycle ceiling by class (issue #308). Loop caps (`resolve.qa_max_cycles`
# default 5, `review.max_cycles` default 3) stay the hard bound. Missing
# profile/complexity fail-safe to full + medium → 2.
DEFAULT_HIGH_CEILING = 5

# `ts` is absent-or-valid: absent is filled from the clock, present must be an
# ISO-8601 UTC instant to the second, exactly as the schema's examples show.
# It must also exist on the calendar. Token patterns end on `\Z`, not `$`.
TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z")
EVENT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")

# Terminal outcomes, per writing skill. A resolver row can never carry an
# auto-pilot merge outcome and vice versa — that mix-up is what silently
# corrupts /idd-doctor's resolve-rate metric.
OUTCOMES_BY_SKILL = {
    "issue-resolver": frozenset({"success", "already_resolved", "failed"}),
    "auto-pilot": frozenset(
        {
            "merged",
            "left_open",
            "partial_followup",
            "blocked_by_dependency",
            "failed",
            "skipped",
        }
    ),
    # `/issue-pr-review <M> --revert` (#571): `pr` is the reverted PR M and
    # `revert_pr` the new PR; the row links them, it is not a run.
    # A standalone review that merged through break-glass (#755): a marker row.
    "issue-pr-review": frozenset({"revert_opened", "break_glass_merged"}),
}
# The only rows that record a merge, so the only rows `break_glass` may mark.
BREAK_GLASS_OUTCOMES = frozenset({"merged", "partial_followup", "break_glass_merged"})

PROFILES = frozenset({"light", "full"})

# Whether the configured `agents.*` overrides reached the run's spawns (issue
# #456). Absent means no override was configured — never written as a value.
AGENT_OVERRIDES = frozenset({"applied", "partial", "fallback"})

# What the run verified (#551): full, partial, or disabled by config.
VERIFICATION = frozenset({"full", "partial", "disabled"})

# The PR review's first verdict on the PR's first head (#724): an auto-pilot
# row only. Absent means no verdict was recorded — never written as a value.
FIRST_REVIEW = frozenset({"pass", "fail"})

# Review rule IDs that produced findings: a sorted, unique list of at most
# MAX_RULES_HIT letter-led tokens; `[]` means a review ran and no rule fired,
# so it is kept.
RULE_ID_RE = re.compile(r"[A-Z][A-Z0-9_-]{0,31}")
MAX_RULES_HIT = 64

# Per-phase wall-clock seconds (issue #467): the one object-valued field, a flat
# {phase name: non-negative int} map in the writer's pipeline order. Names are
# open (any skill may record its own phases) but bounded, so a reader can print
# them without escaping; the entry cap keeps one line from growing unbounded.
PHASE_NAME_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}\Z")
MAX_PHASES = 16

# Cost and provenance (issue #562). `model` and `effort` are whatever the host
# calls them, so the shape is open but bounded: one short token with no
# whitespace or control characters, so a reader can print it unescaped.
# `skill_version` is the writing skill's `metadata.version`, always X.Y.Z.
# Both end on `\Z`, not `$`, which would let a trailing newline through.
PROVENANCE_TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/\[\]@+-]{0,63}\Z")
SKILL_VERSION_RE = re.compile(r"^(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})\Z")

# The researcher estimates on five values; the run log stores three.
COMPLEXITY_COLLAPSE = {
    "trivial": "low",
    "low": "low",
    "medium": "medium",
    "high": "high",
    "complex": "high",
}

INT_KEYS = ("issue", "qa_cycles", "ceiling", "duration_s", "tokens", "agents", "revert_pr")
STR_KEYS = (
    "ts",
    "event_id",
    "mode",
    "skill",
    "outcome",
    "profile",
    "agent_overrides",
    "complexity",
    "skipped_reason",
    "breach_reason",
    "first_review",
    "verification",
    "model",
    "effort",
    "skill_version",
)


def policy_ceiling(profile: object, complexity: object, *, high: int = DEFAULT_HIGH_CEILING) -> int:
    """Class ceiling: light=1, full+high=high (default 5), else 2."""
    if profile == "light":
        return 1
    if complexity == "high":
        return high
    return 2


class RecordError(ValueError):
    """The submitted record is not a valid run-log line."""


def _is_int(value: object) -> bool:
    # bool is a subclass of int; a boolean issue number is a caller bug.
    return isinstance(value, int) and not isinstance(value, bool)


def normalize_record(record: object, *, now: str | None = None) -> dict[str, object]:
    """Validate one submitted record and return its canonical form.

    Raises RecordError with a human-readable reason on any violation; the caller
    turns that into exit 3 without writing anything.
    """
    if not isinstance(record, dict):
        raise RecordError("stdin must be a single JSON object")

    unknown = sorted(set(record) - set(KEY_ORDER))
    if unknown:
        raise RecordError("unknown key(s): " + ", ".join(unknown))

    missing = [key for key in REQUIRED_KEYS if key not in record and key != "ts"]
    if missing:
        raise RecordError("missing required key(s): " + ", ".join(missing))

    # `pr` is the only documented nullable field, and `ts` treats an explicit
    # null as absent (filled from the clock below). A null anywhere else in the
    # required set used to sail straight through — the INT_KEYS/STR_KEYS loops
    # skip None and the null-drop pass covers OPTIONAL_KEYS only — so
    # `{"issue": null, ...}` was emitted verbatim as `"issue":null`, a line no
    # reader of this schema accepts.
    nulled = [
        key
        for key in REQUIRED_KEYS
        if key not in ("pr", "ts") and key in record and record[key] is None
    ]
    if nulled:
        raise RecordError(
            "null is not a valid value for: " + ", ".join(nulled) + " (only `pr` is nullable)"
        )

    for key in INT_KEYS:
        if key in record and record[key] is not None and not _is_int(record[key]):
            raise RecordError(f"{key} must be an integer")
    for key in STR_KEYS:
        if key in record and record[key] is not None and not isinstance(record[key], str):
            raise RecordError(f"{key} must be a string")

    if record["pr"] is not None and not _is_int(record["pr"]):
        raise RecordError("pr must be an integer or null")

    skill = record["skill"]
    if skill not in OUTCOMES_BY_SKILL:
        raise RecordError(
            "skill must be one of " + ", ".join(sorted(OUTCOMES_BY_SKILL))
        )
    allowed = OUTCOMES_BY_SKILL[skill]
    if record["outcome"] not in allowed:
        raise RecordError(
            f"outcome '{record['outcome']}' is not valid for skill '{skill}' "
            "(allowed: " + ", ".join(sorted(allowed)) + ")"
        )

    if not record["mode"]:
        raise RecordError("mode must be a non-empty string")

    if record["outcome"] == "revert_opened" and not (
        _is_int(record["pr"]) and _is_int(record.get("revert_pr"))
    ):
        raise RecordError("a revert_opened row needs integer pr (the reverted PR) and revert_pr")
    revert_pr = record.get("revert_pr")
    if revert_pr is not None and record["outcome"] != "revert_opened":
        raise RecordError("revert_pr is only allowed on a revert_opened row")
    if revert_pr is not None and revert_pr < 1:
        raise RecordError("revert_pr must be a positive integer")
    break_glass = record.get("break_glass")
    if break_glass is not None and not isinstance(break_glass, bool):
        raise RecordError("break_glass must be true or false")
    if break_glass is True and record["outcome"] not in BREAK_GLASS_OUTCOMES:
        raise RecordError("break_glass: true is only allowed on a row that records a merge")
    if record["outcome"] == "break_glass_merged" and not (
        _is_int(record["pr"]) and break_glass is True
    ):
        raise RecordError("a break_glass_merged row needs integer pr and break_glass: true")
    if record.get("first_review") is not None and not (
        skill == "auto-pilot" and _is_int(record["pr"])
    ):
        raise RecordError("first_review is only allowed on an auto-pilot row with a pr")

    out: dict[str, object] = dict(record)

    ts = out.get("ts")
    if ts is None:
        out["ts"] = now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    else:
        try:
            if not TS_RE.match(ts):
                raise ValueError
            datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            raise RecordError(
                f"ts {ts!r} is not an ISO-8601 UTC instant (YYYY-MM-DDTHH:MM:SSZ)"
            ) from None

    complexity = out.get("complexity")
    if complexity is not None:
        if complexity not in COMPLEXITY_COLLAPSE:
            raise RecordError(
                f"complexity '{complexity}' is not one of "
                + ", ".join(sorted(COMPLEXITY_COLLAPSE))
            )
        out["complexity"] = COMPLEXITY_COLLAPSE[complexity]

    event_id = out.get("event_id")
    if event_id is not None and not EVENT_ID_RE.match(event_id):
        raise RecordError(
            "event_id must be 1-128 safe identifier characters "
            "([A-Za-z0-9._:-])"
        )

    for key, allowed in (
        ("profile", PROFILES),
        ("agent_overrides", AGENT_OVERRIDES),
        ("verification", VERIFICATION),
        ("first_review", FIRST_REVIEW),
    ):
        value = out.get(key)
        if value is not None and value not in allowed:
            raise RecordError(
                f"{key} '{value}' is not one of " + ", ".join(sorted(allowed))
            )

    phases = out.get("phases")
    if phases is not None:
        if not isinstance(phases, dict):
            raise RecordError("phases must be an object of {phase name: seconds}")
        if len(phases) > MAX_PHASES:
            raise RecordError(f"phases carries {len(phases)} entries (max {MAX_PHASES})")
        for name, seconds in phases.items():
            if not PHASE_NAME_RE.match(name):
                raise RecordError(
                    f"phase name {name!r} must be 1-32 chars of [a-z0-9_-], "
                    "starting with a letter"
                )
            if not _is_int(seconds) or seconds < 0:
                raise RecordError(f"phases.{name} must be a non-negative integer")
        if not phases:
            out["phases"] = None  # an empty map is absent, dropped below

    rules = out.get("rules_hit")
    if rules is not None:
        if not isinstance(rules, list) or len(rules) > MAX_RULES_HIT or not all(
            isinstance(r, str) and RULE_ID_RE.fullmatch(r) for r in rules
        ):
            raise RecordError(
                f"rules_hit must be a list of at most {MAX_RULES_HIT} rule IDs "
                "matching [A-Z][A-Z0-9_-]{0,31}"
            )
        out["rules_hit"] = sorted(set(rules))

    # Cost and provenance (#562). INT_KEYS/STR_KEYS above already rejected the
    # wrong type (a bool included); these are the range and shape checks.
    tokens = out.get("tokens")
    if tokens is not None and tokens < 1:
        raise RecordError(
            "tokens must be a positive integer (omit it when the host reported no count)"
        )
    agents = out.get("agents")
    if agents is not None and agents < 0:
        raise RecordError("agents must be a non-negative integer")
    for key in ("model", "effort"):
        value = out.get(key)
        if value is not None and not PROVENANCE_TOKEN_RE.match(value):
            raise RecordError(
                f"{key} must be 1-64 characters of [A-Za-z0-9._:/[]@+-], "
                "starting with a letter or digit"
            )
    skill_version = out.get("skill_version")
    if skill_version is not None and not SKILL_VERSION_RE.match(skill_version):
        raise RecordError("skill_version must be X.Y.Z")

    if out.get("break_glass") is False:
        out["break_glass"] = None  # only `true` is written
    # Absent optional fields are omitted, never written as null. `pr` is the
    # single documented exception and is required, so it is never dropped.
    for key in OPTIONAL_KEYS:
        if key in out and out[key] is None:
            del out[key]

    qa_cycles = out.get("qa_cycles")
    if qa_cycles is not None and _is_int(qa_cycles) and qa_cycles < 0:
        raise RecordError("qa_cycles must be a non-negative integer")

    ceiling = out.get("ceiling")
    if ceiling is not None:
        if not _is_int(ceiling) or ceiling < 1:
            raise RecordError("ceiling must be a positive integer")
    else:
        ceiling = policy_ceiling(out.get("profile"), out.get("complexity"))

    if (
        qa_cycles is not None
        and _is_int(qa_cycles)
        and qa_cycles > ceiling
    ):
        reason = out.get("breach_reason")
        if not isinstance(reason, str) or not reason.strip():
            raise RecordError(
                f"qa_cycles {qa_cycles} exceeds class ceiling {ceiling}; "
                "breach_reason is required"
            )

    return {key: out[key] for key in KEY_ORDER if key in out}


# The characters str.splitlines() breaks on that json.dumps(ensure_ascii=False)
# leaves raw (it escapes only C0 controls). Escaped, a record stays one line for
# every reader.
LINE_BREAKS = "\x85\N{LINE SEPARATOR}\N{PARAGRAPH SEPARATOR}"


def render(record: dict[str, object]) -> str:
    """One compact JSON line, key order preserved, no trailing newline.

    Raises RecordError when a string holds a lone surrogate, which UTF-8
    cannot encode: the line could be neither printed nor written.
    """
    line = json.dumps(record, separators=(",", ":"), ensure_ascii=False)
    for char in LINE_BREAKS:
        line = line.replace(char, "\\u%04x" % ord(char))
    try:
        line.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise RecordError(f"record is not valid UTF-8 — {exc.reason}") from exc
    return line


def append_line(path: Path, line: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def _log_lines(text: str) -> list[str]:
    """Non-blank lines split on \\n only, the one separator a writer emits:
    str.splitlines() would also split a hand-appended record on U+2028."""
    return [line for line in text.split("\n") if line.strip()]


@contextmanager
def _append_once_lock(path: Path):
    """Hold a portable POSIX advisory lock for an append-once transaction."""
    if fcntl is None:
        raise OSError("portable advisory locking is unavailable on this host")
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_name(path.name + ".lock")
    try:
        lock_fh = open(lock_path, "a", encoding="utf-8")
    except OSError as exc:
        raise OSError(f"cannot open append-once lock {lock_path} — {exc}") from exc
    locked = False
    try:
        try:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
            locked = True
        except OSError as exc:
            raise OSError(f"cannot acquire append-once lock {lock_path} — {exc}") from exc
        yield
    finally:
        try:
            if locked:
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
        finally:
            lock_fh.close()


def append_once(
    path: Path,
    record: dict[str, object],
    *,
    ts_was_supplied: bool,
    rotate_max_bytes: int = DEFAULT_ROTATE_MAX_BYTES,
    rotate_max_days: int = DEFAULT_ROTATE_MAX_DAYS,
    tail: int = DEFAULT_TAIL_SEGMENTS,
) -> bool:
    """Atomically append by event_id; return False for an identical retry.

    The advisory lock covers the whole cross-process transaction: rotation
    check, read, identical/conflict decision, append, flush, and fsync. A lock
    failure is an OSError: the caller keeps the lane log_pending for resume
    and exits 4. The dedup scan sees the same tail window as --failure-streak:
    an event_id rotated out of it is outside the idempotency scope.
    """
    event_id = record.get("event_id")
    if not isinstance(event_id, str):
        raise RecordError("--append-once requires event_id")

    with _append_once_lock(path):
        maybe_rotate(path, max_bytes=rotate_max_bytes, max_days=rotate_max_days)

        # An unreadable active log is fatal here — unlike the streak read,
        # appending without seeing it could double-write a parallel lane's
        # event, so the lane stays log_pending for resume (exit 4) instead.
        # A segment that cannot be read only narrows the dedup window.
        lines: list[str] = []
        for segment in segment_paths(path, tail):
            try:
                lines.extend(_log_lines(segment.read_text(encoding="utf-8")))
            except (OSError, UnicodeDecodeError):
                continue
        try:
            lines.extend(_log_lines(path.read_text(encoding="utf-8")))
        except FileNotFoundError:
            pass
        except (OSError, UnicodeDecodeError) as exc:
            raise OSError(f"cannot read existing log for append-once — {exc}") from exc

        for raw in lines:
            try:
                existing = json.loads(raw)
            except (ValueError, RecursionError):
                continue
            if not isinstance(existing, dict) or existing.get("event_id") != event_id:
                continue
            candidate = dict(record)
            if not ts_was_supplied:
                candidate["ts"] = existing.get("ts")
            if existing == candidate:
                return False
            raise RecordError(
                f"event_id '{event_id}' already exists with a conflicting payload"
            )

        append_line(path, render(record))
        return True


def segment_paths(path: Path, limit: int = DEFAULT_TAIL_SEGMENTS) -> list[Path]:
    """This log's rotated segments, oldest first, at most `limit` of them.

    Segments are `<stem>-<stamp>[-N].jsonl` siblings of the active file — a
    shape that cannot collide with the active log itself or with
    `runs.jsonl.lock`. They sort by stamp, then by the numeric same-second
    suffix: a plain name sort would put `-1` before the unsuffixed segment and
    `-10` before `-2`.
    """

    def append_order(candidate: Path) -> tuple[str, int, str]:
        stamp, _, suffix = candidate.name[len(path.stem) + 1 : -len(".jsonl")].partition("-")
        return (stamp, len(suffix), suffix)

    try:
        found = [c for c in path.parent.glob(f"{path.stem}-*.jsonl") if c.is_file()]
        segments = sorted(found, key=append_order)
    except OSError:
        return []
    # `[-0:]` would be `[:]` — every segment — so 0 needs its own branch.
    return segments[-limit:] if limit > 0 else []


def read_log_lines(path: Path, limit: int = DEFAULT_TAIL_SEGMENTS) -> tuple[list[str], bool]:
    """(lines, readable) across the tail window: segments then active, in order.

    The order matters — oldest to newest is append order, so both consumers can
    treat the concatenation exactly like the single file they used to read. A
    missing component is skipped. `readable` is false when nothing was read, or
    when any component that exists cannot be opened or decoded: a partial read
    could miss the record that ends a streak, so the fail-open streak contract
    (`exit 4`, `streak: 0`) covers it too.
    """
    lines: list[str] = []
    readable = False
    for candidate in (*segment_paths(path, limit), path):
        try:
            lines.extend(_log_lines(candidate.read_text(encoding="utf-8")))
            readable = True
        except FileNotFoundError:
            continue
        except (OSError, UnicodeDecodeError):
            return [], False
    return lines, readable


def rotation_due(path: Path, *, max_bytes: int, max_days: int) -> bool:
    """Whether an append-mode write should rotate first.

    Size reads the byte count; age reads the mtime — how long since the last
    append, not the age of any record inside. Content-based aging would let a
    backdated `ts` field rotate a brand-new log on its second line, and it
    would cost a read on every append to check.
    """
    try:
        stat = path.stat()
    except OSError:
        return False  # missing or unreadable: nothing to rotate yet
    if max_bytes > 0 and stat.st_size >= max_bytes:
        return True
    if max_days > 0:
        idle_s = datetime.now(timezone.utc).timestamp() - stat.st_mtime
        if idle_s >= max_days * 86400:
            return True
    return False


def rotate_log(path: Path, *, now: datetime | None = None) -> Path:
    """Rename the active log to a timestamped segment; return the segment path.

    Same-second collisions get a numeric `-N` suffix rather than clobbering.
    The name is claimed with an exclusive create before the rename, so the
    rename only ever replaces this call's own empty placeholder, never a
    segment another writer rotated in the meantime. OSError propagates —
    rotation is best-effort, so callers warn and append to the un-rotated file
    instead of failing the record.
    """
    stamp = (now or datetime.now(timezone.utc)).strftime(SEGMENT_STAMP_FORMAT)
    target = path.with_name(f"{path.stem}-{stamp}.jsonl")
    suffix = 0
    while True:
        try:
            os.close(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644))
            break
        except FileExistsError:
            suffix += 1
            target = path.with_name(f"{path.stem}-{stamp}-{suffix}.jsonl")
    try:
        path.rename(target)
    except OSError:
        target.unlink(missing_ok=True)
        raise
    return target


def maybe_rotate(path: Path, *, max_bytes: int, max_days: int) -> Path | None:
    """Rotate if due; return the segment written, or None. Never raises."""
    if max_bytes <= 0 and max_days <= 0:
        return None
    if not rotation_due(path, max_bytes=max_bytes, max_days=max_days):
        return None
    try:
        return rotate_log(path)
    except OSError as exc:
        print(
            f"⚠ gi-runlog: could not rotate {path} — appending anyway ({exc})",
            file=sys.stderr,
        )
        return None


def count_failure_streak(lines: list[str], issue: int) -> int:
    """Leading run of `failed` outcomes for `issue`, newest record first.

    Scanning backwards is what makes this a *streak* rather than a total: the
    first record for the issue that is not a failure ends the count, so a single
    success clears every failure before it. Lines for other issues are stepped
    over — an unrelated issue's success must not clear this one's streak — and a
    line that does not parse, or that parses to something other than an object,
    is skipped in the same way a reader of this file tolerates unknown keys.
    """
    streak = 0
    for raw in reversed(lines):
        raw = raw.strip()
        if not raw:
            continue
        try:
            record = json.loads(raw)
        except (ValueError, RecursionError):
            continue
        if not isinstance(record, dict) or record.get("issue") != issue:
            continue
        if record.get("outcome") != FAILURE_OUTCOME:
            break
        streak += 1
    return streak


def failure_streak(
    path: Path, issue: int, threshold: int, *, tail: int = DEFAULT_TAIL_SEGMENTS
) -> tuple[dict[str, object], bool]:
    """Return the streak verdict for `issue` and whether the log was readable.

    The boolean is the exit code's business, not the verdict's: an unreadable
    log still produces a printable line, and that line says `streak: 0` so the
    caller cannot quarantine on evidence nobody read. The read spans the tail
    window (rotated segments plus the active log), so a streak survives the
    rotation that keeps the active file small.
    """
    lines, readable = read_log_lines(path, tail)

    streak = count_failure_streak(lines, issue) if readable else 0
    return (
        {
            "mode": "failure_streak",
            "issue": issue,
            "streak": streak,
            "threshold": threshold,
            "quarantine": threshold > 0 and streak >= threshold,
        },
        readable,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gi-runlog.py",
        description=(
            "Validate and normalize one run-log record read as JSON on stdin, "
            "then append it to .idd/runs.jsonl (--append) or print it "
            "without writing (--echo); or read the log back to count an issue's "
            "consecutive-failure streak (--failure-streak)."
        ),
        epilog=(
            "Exit codes: 0 ok; 2 usage; 3 invalid record (nothing written); "
            "4 append failed, or the log could not be read (non-fatal — "
            "telemetry is best-effort)."
        ),
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--append",
        action="store_true",
        help="append the normalized line to the run log (default)",
    )
    mode.add_argument(
        "--echo",
        action="store_true",
        help="print the normalized line to stdout and write nothing",
    )
    mode.add_argument(
        "--append-once",
        action="store_true",
        help=(
            "append once by required event_id; an identical retry succeeds "
            "without writing, while a conflicting reuse exits 3"
        ),
    )
    mode.add_argument(
        "--failure-streak",
        type=int,
        metavar="ISSUE",
        help=(
            "read the log and print this issue's leading run of failed "
            "outcomes; reads no stdin and writes nothing"
        ),
    )
    parser.add_argument(
        "--no-rotate",
        action="store_true",
        help=(
            "disable rotation: append to the active log however large or "
            "old it is"
        ),
    )
    parser.add_argument(
        "--path",
        "--log",
        default=DEFAULT_LOG_PATH,
        help=(
            f"run-log file to append to, or read with --failure-streak "
            f"(default: {DEFAULT_LOG_PATH})"
        ),
    )
    parser.add_argument(
        "--threshold",
        type=int,
        default=DEFAULT_QUARANTINE_AFTER,
        metavar="F",
        help=(
            f"--failure-streak: streak at which quarantine is true "
            f"(default {DEFAULT_QUARANTINE_AFTER}; 0 disables quarantine)"
        ),
    )
    parser.add_argument(
        "--rotate-max-bytes",
        type=int,
        default=DEFAULT_ROTATE_MAX_BYTES,
        metavar="N",
        help=(
            "append modes: rotate the active log before writing once it is at "
            f"least this size in bytes (default {DEFAULT_ROTATE_MAX_BYTES}); "
            "0 disables the size trigger"
        ),
    )
    parser.add_argument(
        "--rotate-max-days",
        type=int,
        default=DEFAULT_ROTATE_MAX_DAYS,
        metavar="D",
        help=(
            "append modes: rotate before writing when the log has sat idle "
            f"this many days (mtime-based, default {DEFAULT_ROTATE_MAX_DAYS}); "
            "0 disables the age trigger"
        ),
    )
    parser.add_argument(
        "--tail-segments",
        type=int,
        default=DEFAULT_TAIL_SEGMENTS,
        metavar="K",
        help=(
            "how many of the newest rotated segments reads and dedup scans "
            f"cover, oldest first (default {DEFAULT_TAIL_SEGMENTS})"
        ),
    )
    args = parser.parse_args(argv)

    for name in ("rotate_max_bytes", "rotate_max_days", "tail_segments"):
        if getattr(args, name) < 0:
            print(f"✗ gi-runlog: --{name.replace('_', '-')} must be >= 0", file=sys.stderr)
            return 2

    if args.failure_streak is not None:
        if args.threshold < 0:
            print("✗ gi-runlog: --threshold must be >= 0", file=sys.stderr)
            return 3
        result, readable = failure_streak(
            Path(args.path), args.failure_streak, args.threshold,
            tail=args.tail_segments,
        )
        # The line is printed either way. An exit-4 caller that reads stdout
        # anyway must land on "no streak", never on a stale or invented one.
        print(json.dumps(result, separators=(",", ":"), ensure_ascii=False))
        if not readable:
            print(
                f"⚠ gi-runlog: could not read {args.path} — "
                "reporting a streak of 0 (quarantine progress only, never an "
                "existing quarantine)",
                file=sys.stderr,
            )
            return 4
        return 0

    try:
        raw = sys.stdin.read()
    except UnicodeDecodeError as exc:
        # UnicodeDecodeError subclasses ValueError, not OSError, so nothing else
        # here would catch it and the interpreter would exit 1 with a traceback —
        # a code outside this script's 0/2/3/4 contract. Undecodable stdin can
        # never be a valid JSON record, so it is exit 3: nothing written.
        print(
            f"✗ gi-runlog: stdin is not valid UTF-8 — {exc.reason} at byte {exc.start}",
            file=sys.stderr,
        )
        return 3
    try:
        submitted = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        # JSONDecodeError, an integer past Python's digit limit (a plain
        # ValueError) and nesting past the recursion limit are all stdin that
        # is no record: exit 3, never a traceback.
        print(f"✗ gi-runlog: stdin is not valid JSON — {getattr(exc, 'msg', exc)}", file=sys.stderr)
        return 3

    ts_was_supplied = isinstance(submitted, dict) and submitted.get("ts") is not None
    try:
        record = normalize_record(submitted)
        line = render(record)
    except RecordError as exc:
        print(f"✗ gi-runlog: {exc}", file=sys.stderr)
        return 3
    if args.echo:
        print(line)
        return 0

    try:
        if args.append_once:
            written = append_once(
                Path(args.path),
                record,
                ts_was_supplied=ts_was_supplied,
                rotate_max_bytes=0 if args.no_rotate else args.rotate_max_bytes,
                rotate_max_days=0 if args.no_rotate else args.rotate_max_days,
                tail=args.tail_segments,
            )
            print(
                json.dumps(
                    {
                        "status": "appended" if written else "already_present",
                        "event_id": record["event_id"],
                    },
                    separators=(",", ":"),
                )
            )
        else:
            path = Path(args.path)
            # Plain --append has no lock of its own, so rotation races are
            # tolerated rather than serialized: rotate_log never renames over
            # an existing segment, and a writer that loses the race either
            # rotates the fresh log or appends to it.
            if not args.no_rotate:
                maybe_rotate(
                    path,
                    max_bytes=args.rotate_max_bytes,
                    max_days=args.rotate_max_days,
                )
            append_line(path, line)
    except RecordError as exc:
        print(f"✗ gi-runlog: {exc}", file=sys.stderr)
        return 3
    except OSError as exc:
        print(f"⚠ gi-runlog: could not append to {args.path} — {exc}", file=sys.stderr)
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
