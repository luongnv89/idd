"""Bug #522 (fix 5ecaf3f): `gi-state.py --update` accepted any phase name and any jump between phases.

Properties, over random patch sequences fed to `merge_patch`:
- a phase outside the closed vocabulary of its record (run, `current`, lane) is refused;
- no accepted write skips verification: a lane starts at planned/resolve, reaches
  review only with a returned PR, fix/merge only after review, logged only after
  log_pending, completed only after logged, and never leaves completed; the run
  and `current` reach fix/merge only from review/fix/merge;
- a phase that claims progress is refused without its evidence (branch, pr,
  telemetry.run_log, current.pr) and accepted with it;
- a refusal changes nothing: the in-memory state is untouched, and the CLI exits 3
  with empty stdout and a byte-identical state file, under --dry-run too;
- the documented checkpoint edges and phase-less patches are still accepted.
"""

import copy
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

FIX = "5ecaf3f"
FILES = ["src/shared/scripts/gi-state.py"]
# The fix's diff no longer reverse-applies (the docstring and merge_patch moved).
# Undo it by removing the four checks it wired into merge_patch; the tables and
# helpers it added stay behind as dead code.
REVERT_SUBS = [
    (
        "src/shared/scripts/gi-state.py",
        """    if "phase" in patch:
        _check_transition(
            RUN_TRANSITIONS, state.get("phase"), patch["phase"], context="phase"
        )
    for key in PATCH_SCALARS:
""",
        """    for key in PATCH_SCALARS:
""",
    ),
    (
        "src/shared/scripts/gi-state.py",
        """            _validate_lane_phases(existing_lanes, incoming_lanes, out["lanes"])
""",
        "",
    ),
    (
        "src/shared/scripts/gi-state.py",
        """            _validate_current_phase(
                base,
                patch["current"],
                merged,
                out.get("lanes") or [],
                run_phase=state.get("phase"),
            )
""",
        "",
    ),
    (
        "src/shared/scripts/gi-state.py",
        """    run_phase = out.get("phase")
    if (
        ("phase" in patch or "current" in patch)
        and isinstance(run_phase, str)
        and run_phase in _DRAIN
    ):
        current = out.get("current")
        if not (isinstance(current, dict) and _is_int(current.get("pr"))):
            raise InputError(
                f"phase: '{run_phase}' requires current.pr (the PR under review)"
            )
""",
        "",
    ),
]

SCRIPT = "src/shared/scripts/gi-state.py"
state_mod = load(SCRIPT)
NOW = "2026-01-01T00:00:00Z"

RUN_PHASES = ("init", "triage", "resolve", "review", "fix", "merge", "cleanup")
CURRENT_PHASES = ("resolve", "review", "fix", "merge", "cleanup")
LANE_PHASES = (
    "planned", "resolve", "returned", "review", "fix", "merge", "cleanup",
    "log_pending", "logged", "completed", "failed", "blocked_dirty",
)
REVIEWED = ("review", "fix", "merge")
# The usual next checkpoint of a lane: only a bias, so walks get past the start.
NEXT = {
    None: ("planned", "resolve"), "planned": ("resolve",), "resolve": ("returned",),
    "returned": ("review",), "review": ("fix", "merge"), "fix": ("review", "merge"),
    "merge": ("cleanup",), "cleanup": ("log_pending",), "log_pending": ("logged",),
    "logged": ("completed",), "completed": ("completed",),
    "failed": ("log_pending",), "blocked_dirty": ("log_pending",),
}
# Lane edges the fix's table and its S1 sequences name as legal checkpoints.
DOCUMENTED = {
    None: ("planned",),
    "planned": ("planned", "resolve", "returned", "failed"),
    "resolve": ("resolve", "returned", "failed", "blocked_dirty"),
    "returned": ("returned", "resolve", "review"),
    "review": ("review", "fix", "merge", "returned"),
    "fix": ("review", "merge"),
    "merge": ("merge", "cleanup", "returned", "review"),
    "cleanup": ("log_pending",),
    "log_pending": ("logged",),
    "logged": ("completed", "failed", "blocked_dirty", "cleanup"),
    "failed": ("log_pending", "cleanup"),
    "blocked_dirty": ("log_pending",),
    "completed": ("completed",),
}


def fresh():
    return state_mod.normalize_init(
        {"run_id": "r522", "mode": "balanced", "queue": [41, 42, 43]}, now=NOW
    )


def attempt(state, patch):
    """(state afterwards, refusal message or None). A refusal must not touch the state."""
    before = copy.deepcopy(state)
    try:
        after = state_mod.merge_patch(state, copy.deepcopy(patch), now=NOW)
    except state_mod.InputError as exc:
        assert state == before, f"a refused patch still mutated the state: {patch!r}"
        return state, str(exc)
    return after, None


def lane_patch(issue, phase):
    """A lane write carrying every piece of evidence, so only the edge can be refused."""
    return {"lanes": [{
        "issue": issue, "phase": phase, "branch": f"fix/{issue}-lane", "pr": issue + 100,
        "telemetry": {"run_log": {"issue": issue, "outcome": "merged"}},
    }]}


def current_record(issue, phase):
    return {"issue": issue, "branch": f"fix/{issue}-a", "pr": issue + 45, "phase": phase}


def lane_phase(state, issue):
    for lane in state.get("lanes") or []:
        if lane.get("issue") == issue:
            return lane.get("phase")
    return None


def unknown_phase(rnd):
    name = rnd.choice(string.ascii_lowercase) + text(rnd, string.ascii_lowercase + string.digits + "_.-", 0, 12)
    while name in RUN_PHASES or name in LANE_PHASES:
        name += "x"
    return name


@prop()
def a_phase_outside_the_vocabulary_is_refused(rnd):
    slot = rnd.choice(("run", "current", "lane"))
    foreign = {
        "run": [p for p in LANE_PHASES if p not in RUN_PHASES],
        "current": [p for p in RUN_PHASES + LANE_PHASES if p not in CURRENT_PHASES],
        "lane": [p for p in RUN_PHASES if p not in LANE_PHASES],
    }[slot]
    name = rnd.choice(foreign) if rnd.random() < 0.4 else unknown_phase(rnd)
    patch = {
        "run": {"phase": name, "current": current_record(42, "review")},
        "current": {"current": current_record(42, name)},
        "lane": lane_patch(42, name),
    }[slot]
    state = fresh()
    if slot == "run" and rnd.random() < 0.5:
        state, _ = attempt(state, {"phase": "triage"})
    _, refusal = attempt(state, patch)
    assert refusal is not None, f"{slot} phase {name!r} is not in the vocabulary but was written: {patch!r}"


@prop()
def a_lane_never_skips_verification(rnd):
    state = fresh()
    trail = []
    for _ in range(rnd.randint(6, 20)):
        issue = rnd.choice((41, 42, 43))
        prior = lane_phase(state, issue)
        target = rnd.choice(NEXT[prior]) if rnd.random() < 0.55 else rnd.choice(LANE_PHASES)
        after, refusal = attempt(state, lane_patch(issue, target))
        if refusal is None:
            trail.append(f"#{issue}:{prior}→{target}")
            edge = f"lane {issue} moved {prior} → {target} (accepted so far: {' '.join(trail)})"
            assert lane_phase(after, issue) == target, f"accepted but not recorded: {edge}"
            if prior is None:
                assert target in ("planned", "resolve"), f"a new lane started past resolve: {edge}"
            if target in ("fix", "merge"):
                assert prior in REVIEWED, f"fix/merge without a prior review: {edge}"
            if target == "review":
                assert prior in ("returned",) + REVIEWED, f"review without a returned PR: {edge}"
            if target == "logged":
                assert prior in ("log_pending", "logged"), f"logged without log_pending: {edge}"
            if target == "completed":
                assert prior in ("logged", "completed"), f"completed before logged: {edge}"
            if prior == "completed":
                assert target == "completed", f"a completed lane moved again: {edge}"
        state = after


@prop()
def run_and_current_reach_fix_or_merge_only_through_review(rnd):
    state = fresh()
    trail = []
    for _ in range(rnd.randint(4, 16)):
        patch = {}
        if rnd.random() < 0.5:
            # The documented shape: the run and its current record move together.
            phase = rnd.choice(CURRENT_PHASES)
            issue = (state.get("current") or {}).get("issue") or rnd.choice((42, 45))
            if rnd.random() < 0.15:
                issue = rnd.choice((42, 45))
            patch = {"phase": phase, "current": current_record(issue, phase)}
        else:
            if rnd.random() < 0.7:
                patch["phase"] = rnd.choice(RUN_PHASES)
            roll = rnd.random()
            if roll < 0.6:
                patch["current"] = current_record(rnd.choice((42, 45)), rnd.choice(CURRENT_PHASES))
            elif roll < 0.75 or not patch:
                patch["current"] = None
        after, refusal = attempt(state, patch)
        if refusal is None:
            trail.append(json.dumps(patch, sort_keys=True))
            shown = f"{patch!r} after {len(trail) - 1} accepted patch(es) from run phase {state.get('phase')!r}, current {state.get('current')!r}"
            was_run, now_run = state.get("phase"), after.get("phase")
            if now_run in ("fix", "merge") and now_run != was_run:
                assert was_run in REVIEWED, f"the run reached {now_run} without review: {shown}"
            was, now = state.get("current"), after.get("current")
            if isinstance(now, dict) and now.get("phase") in ("fix", "merge"):
                same = isinstance(was, dict) and was.get("issue") == now.get("issue")
                assert same and was.get("phase") in REVIEWED, (
                    f"current reached {now.get('phase')} without review: {shown}"
                )
            if "phase" in patch and now_run in REVIEWED:
                assert isinstance(now, dict) and isinstance(now.get("pr"), int), (
                    f"the run is at {now_run} with no current.pr to act on: {shown}"
                )
        state = after


def _evidence_case(rnd):
    """(setup patches, the claim without its evidence, the same claim with it)."""
    issue = rnd.choice((41, 42, 43))
    branch = f"feat/{issue}-" + text(rnd, string.ascii_lowercase, 1, 8)
    pr = rnd.randint(1, 9999)
    run_log = {"run_log": {"issue": issue, "outcome": rnd.choice(("merged", "failed"))}}
    kind = rnd.choice(("lane-branch", "lane-pr", "lane-run-log", "run-pr", "current-pr", "merged-cleanup"))
    if kind == "lane-branch":
        phase = rnd.choice(("planned", "resolve"))
        bare = {"issue": issue, "phase": phase}
        if rnd.random() < 0.5:
            bare["branch"] = None
        return kind, [], {"lanes": [bare]}, {"lanes": [dict(bare, branch=branch)]}
    planned = {"lanes": [{"issue": issue, "phase": "planned", "branch": branch}]}
    if kind == "lane-pr":
        bare = {"issue": issue, "phase": "returned"}
        if rnd.random() < 0.5:
            bare["pr"] = None
        return kind, [planned], {"lanes": [bare]}, {"lanes": [dict(bare, pr=pr)]}
    if kind == "lane-run-log":
        failed = {"lanes": [{"issue": issue, "phase": "failed"}]}
        bare = {"issue": issue, "phase": "log_pending"}
        junk = rnd.choice(("absent", None, {}, {"status": "failure"}, {"run_log": "appended"}, {"run_log": None}))
        if junk != "absent":
            bare["telemetry"] = junk
        return kind, [planned, failed], {"lanes": [bare]}, {"lanes": [dict(bare, telemetry=run_log)]}
    record = {"issue": issue, "branch": branch}
    if kind == "run-pr":
        phase = "review"
        without = {"phase": phase}
        if rnd.random() < 0.6:
            without["current"] = dict(record, pr=None) if rnd.random() < 0.5 else dict(record)
        return kind, [], without, {"phase": phase, "current": dict(record, pr=pr)}
    if kind == "current-pr":
        bare = dict(record, phase="review")
        return kind, [], {"current": bare}, {"current": dict(bare, pr=pr)}
    bare = dict(record, phase="cleanup", outcome="merged")
    return kind, [], {"current": bare}, {"current": dict(bare, pr=pr)}


@prop()
def a_phase_needs_its_evidence_and_is_accepted_with_it(rnd):
    kind, setup, without, with_it = _evidence_case(rnd)
    state = fresh()
    for patch in setup:
        state, refusal = attempt(state, patch)
        assert refusal is None, f"{kind}: legal setup patch {patch!r} was refused: {refusal}"
    _, refusal = attempt(state, without)
    assert refusal is not None, f"{kind}: written without its evidence: {without!r}"
    _, refusal = attempt(state, with_it)
    assert refusal is None, f"{kind}: refused although the evidence is there: {with_it!r} ({refusal})"


@prop()
def documented_checkpoints_and_phase_less_patches_are_accepted(rnd):
    state = fresh()
    for step in range(rnd.randint(4, 24)):
        if rnd.random() < 0.2:
            patch = rnd.choice((
                {"skip_list": [rnd.randint(1, 99)]},
                {"processed": [{"issue": rnd.randint(1, 99), "outcome": "merged", "pr": 7}]},
                {"borrowed_skills": [{"name": "frontend-design", "origin": "borrowed"}]},
                {"mode": "balanced", "limit": rnd.randint(1, 9)},
            ))
            after, refusal = attempt(state, patch)
            assert refusal is None, f"phase-less patch {patch!r} was refused at step {step}: {refusal}"
            assert after.get("phase") == state.get("phase") and after.get("lanes") == state.get("lanes"), (
                f"phase-less patch {patch!r} moved a phase"
            )
        else:
            issue = rnd.choice((41, 42, 43))
            prior = lane_phase(state, issue)
            target = rnd.choice(DOCUMENTED[prior])
            after, refusal = attempt(state, lane_patch(issue, target))
            assert refusal is None, f"documented lane edge {prior} → {target} was refused: {refusal}"
        state = after


def _cli(directory, mode, payload, *extra):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run(
        [sys.executable, str(ROOT / SCRIPT), mode, "--dir", directory, *extra],
        input=json.dumps(payload), capture_output=True, text=True, env=env,
    )


@prop(examples=10)
def a_refused_update_exits_3_and_writes_nothing(rnd):
    patch = rnd.choice((
        {"phase": unknown_phase(rnd)},
        {"phase": rnd.choice(("fix", "merge")), "current": current_record(42, "review")},
        lane_patch(42, rnd.choice([p for p in LANE_PHASES if p not in ("planned", "resolve")])),
        {"lanes": [{"issue": 42, "phase": rnd.choice(("planned", "resolve"))}]},
        {"phase": "review"},
        {"current": {"issue": 42, "branch": "fix/42-a", "phase": rnd.choice(("fix", "merge")), "pr": 87}},
    ))
    with tempfile.TemporaryDirectory() as directory:
        made = _cli(directory, "--init", {"run_id": "r522", "queue": [42]})
        assert made.returncode == 0, f"--init failed: {made.stderr}"
        state_file = Path(directory) / "run-state.json"
        before = state_file.read_bytes()
        for extra in ((), ("--dry-run",)):
            done = _cli(directory, "--update", patch, *extra)
            shown = f"--update {' '.join(extra)} with {patch!r}"
            assert done.returncode == 3, f"{shown} exited {done.returncode}, not 3: {done.stderr.strip()}"
            assert done.stdout == "", f"{shown} printed a state on refusal: {done.stdout!r}"
            assert state_file.read_bytes() == before, f"{shown} changed the state file"
            assert sorted(os.listdir(directory)) == ["run-state.json"], f"{shown} left files: {os.listdir(directory)}"


run()
