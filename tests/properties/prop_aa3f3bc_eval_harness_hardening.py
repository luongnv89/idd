"""Bug #342 (fix aa3f3bc): the eval harness raced on issue numbers and ran case.json shell strings.

Three defects in evals/harness, fixed together:
- gh_shim.py allocated synthetic issue numbers with an unlocked read-modify-
  write of the counter file, so parallel "gh issue create" calls could get the
  same number;
- a counter file holding anything but a small non-negative integer crashed the
  shim with a traceback;
- grade.py ran a "shell" assertion's string through bash -c, outside the
  subject sandbox, so any command written in a case file was executed.

Properties:
- N processes allocating in parallel get N distinct, consecutive numbers;
- an unusable counter (text, a float, negative, out of range, oversized, not
  UTF-8) is reported on stderr and allocation restarts at 1 without raising,
  while a valid counter n always yields n+1;
- a shell assertion that is not one of the idd-lint templates is rejected and
  nothing it names is executed, also when its artifact path climbs out of OUT;
- the allowlisted idd-lint templates are still graded by the linter's real
  exit status.
"""

import contextlib
import io
import json
import os
import shutil
import string
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import proptest  # noqa: E402
from proptest import load, prop, run, text  # noqa: E402

FIX = "aa3f3bc"
FILES = ["evals/harness/gh_shim.py", "evals/harness/grade.py"]
# The fix's diff no longer reverse-applies: both files were refactored since
# (grade.py's tools became handler functions). These put back the pre-fix
# allocator and the pre-fix bash -c execution of the assertion string.
REVERT_SUBS = [
    (
        "evals/harness/gh_shim.py",
        """    counter = state / "issue_counter"
    lock_path = state / "issue_counter.lock"
    with lock_path.open("a+b") as lock_fh:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
        current = _read_issue_counter(counter)
        if current >= MAX_ISSUE_NUMBER:
            _eprint(f"✗ gh shim: issue counter exhausted at {MAX_ISSUE_NUMBER}")
            raise SystemExit(1)
        n = current + 1
        _write_issue_counter(counter, n)
        return n
""",
        """    counter = state / "issue_counter"
    if counter.exists():
        n = int(counter.read_text(encoding="utf-8").strip() or "0") + 1
    else:
        n = 1
    counter.write_text(str(n), encoding="utf-8")
    return n
""",
    ),
    (
        "evals/harness/grade.py",
        """    cmd, error = _allowlisted_shell_command(
        assertion.get("args"), out_dir=out_dir, repo_root=repo_root
    )
    if cmd is None:
        raise GradeInputError(f"rejected before execution: {error}")
    return _run(cmd, cwd=repo_root)
""",
        """    args = assertion.get("args") or []
    if not args:
        raise GradeInputError("shell requires args")
    cmd_str = _sub_out(str(args[0] if len(args) == 1 else " ".join(str(a) for a in args)), out_dir)
    return _run(["bash", "-c", cmd_str], cwd=repo_root)
""",
    ),
]

shim = load("evals/harness/gh_shim.py")
grade = load("evals/harness/grade.py")

SLUG = string.ascii_lowercase + string.digits


@contextlib.contextmanager
def scratch(prefix):
    path = Path(tempfile.mkdtemp(prefix=prefix)).resolve()
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def allocate(state):
    """One allocation: (number or the exception it raised, what it wrote to stderr)."""
    stderr = io.StringIO()
    with contextlib.redirect_stderr(stderr):
        try:
            got = shim._next_issue_number(state)
        except BaseException as exc:  # noqa: BLE001 - a crash is the counterexample
            got = exc
    return got, stderr.getvalue()


def unusable_counter(rnd):
    digits = string.digits
    return rnd.choice([
        text(rnd, string.ascii_letters, 1, 12).encode(),
        (text(rnd, digits, 0, 6) + text(rnd, string.ascii_letters, 1, 4) + text(rnd, digits, 0, 6)).encode(),
        f"{rnd.randint(0, 999)}.{rnd.randint(0, 99)}".encode(),
        f"-{rnd.randint(1, 10**9)}".encode(),
        str(rnd.randint(2**63, 2**80)).encode(),
        text(rnd, digits, 65, 300).encode(),
        b"\xff" + bytes(rnd.randrange(256) for _ in range(rnd.randint(0, 20))),
        f"{rnd.randint(0, 99)} {rnd.randint(0, 99)}".encode(),
        f"{rnd.randint(0, 99)}\x00".encode(),
    ])


@prop()
def an_unusable_counter_warns_and_restarts_at_one(rnd):
    with scratch("idd-prop-shim-") as state:
        content = unusable_counter(rnd) + rnd.choice([b"", b"\n"])
        (state / "issue_counter").write_bytes(content)
        got, stderr = allocate(state)
        assert got == 1, f"counter file {content!r} gave {got!r}, want a reset to issue 1"
        assert stderr.strip(), f"counter file {content!r} was reset without a warning on stderr"
        after = (state / "issue_counter").read_bytes()
        assert after == b"1", f"counter file {content!r} was left as {after!r} after the reset"
        again, _ = allocate(state)
        assert again == 2, f"allocation after the reset gave {again!r}, want 2"


@prop()
def a_valid_counter_always_yields_the_next_number(rnd):
    with scratch("idd-prop-shim-") as state:
        start = rnd.choice([None, 0, rnd.randint(1, 50), rnd.randint(51, 10**12), 2**63 - 1 - rnd.randint(5, 9)])
        if start is not None:
            content = rnd.choice(["", " ", "\n"]) + str(start) + rnd.choice(["", "\n", " \n"])
            (state / "issue_counter").write_text(content, encoding="utf-8")
        base = start or 0
        for step in range(1, rnd.randint(2, 5)):
            got, stderr = allocate(state)
            assert got == base + step, f"allocation {step} from counter {start!r} gave {got!r}, want {base + step}"
            assert not stderr, f"a valid counter {start!r} printed a warning: {stderr!r}"
        stored = (state / "issue_counter").read_text(encoding="utf-8").strip()
        assert stored == str(base + step), f"counter file holds {stored!r}, want {base + step}"


@prop(examples=4)
def parallel_allocations_never_hand_out_the_same_number(rnd):
    workers, each = rnd.randint(4, 8), rnd.randint(25, 60)
    start = rnd.choice([None, rnd.randint(0, 10**6)])
    with scratch("idd-prop-shim-") as root:
        state, results = root / "state", root / "results"
        state.mkdir()
        results.mkdir()
        if start is not None:
            (state / "issue_counter").write_text(str(start), encoding="utf-8")
        gate_read, gate_write = os.pipe()
        children = []
        for index in range(workers):
            pid = os.fork()
            if pid == 0:
                status = 1
                try:
                    os.close(gate_write)
                    os.dup2(os.open(os.devnull, os.O_WRONLY), 2)
                    os.read(gate_read, 1)  # every worker starts when the parent closes the gate
                    numbers = [shim._next_issue_number(state) for _ in range(each)]
                    (results / f"{index}.json").write_text(json.dumps(numbers), encoding="utf-8")
                    status = 0
                finally:
                    os._exit(status)
            children.append(pid)
        os.close(gate_read)
        os.close(gate_write)
        crashed = [index for index, pid in enumerate(children) if os.waitpid(pid, 0)[1] != 0]
        case = f"{workers} processes x {each} allocations from counter {start!r}"
        assert not crashed, f"{len(crashed)} allocating process(es) crashed: {case}"
        handed_out = [n for index in range(workers) for n in json.loads((results / f"{index}.json").read_text())]
        repeated = sorted(n for n, times in Counter(handed_out).items() if times > 1)
        assert not repeated, f"{len(repeated)} issue number(s) handed out more than once, e.g. {repeated[:5]!r}: {case}"
        base = start or 0
        assert sorted(handed_out) == list(range(base + 1, base + workers * each + 1)), \
            f"numbers are not the {workers * each} that follow {base}: {case}"


def graded(assertion, out_dir):
    with contextlib.redirect_stdout(io.StringIO()):
        return grade._grade_one(assertion, out_dir=out_dir, repo_root=proptest.ROOT)


def hostile_args(rnd, sentinel):
    target = f"OUT/{sentinel}"
    return rnd.choice([
        [f"touch {target}"],
        [f"echo pwned > {target}"],
        [f"true && touch {target}"],
        [f"python3 scripts/idd-lint.py branch fix/1-x; touch {target}"],
        [f"python3 scripts/idd-lint.py branch \"$(touch {target})\""],
        [f"python3 scripts/idd-lint.py branch \"$(tr -d '\\n' < OUT/branch.txt)\" || touch {target}"],
        [f"python3 scripts/idd-lint.py pr OUT/pr-body.md --title \"$(touch {target}; tr -d '\\n' < OUT/branch.txt)\""],
        [f"bash -c 'touch {target}'"],
        [f"cp OUT/branch.txt {target}"],
        ["touch", target],
        ["python3 scripts/idd-lint.py branch fix/1-x", f"; touch {target}"],
    ])


@prop()
def a_shell_assertion_outside_the_allowlist_is_never_executed(rnd):
    with scratch("idd-prop-grade-") as out_dir:
        (out_dir / "branch.txt").write_text("fix/42-mobile-auth-redirect\n", encoding="utf-8")
        (out_dir / "pr-body.md").write_text("Closes #42\n", encoding="utf-8")
        sentinel = "ran-" + text(rnd, SLUG, 4, 10)
        assertion = {"tool": "shell", "args": hostile_args(rnd, sentinel), "expect_exit": rnd.choice([0, 0, 1])}
        if rnd.random() < 0.5:
            assertion["label"] = "probe"
        result = graded(assertion, out_dir)
        assert not (out_dir / sentinel).exists(), f"the grader executed {assertion['args']!r} (it created {sentinel})"
        assert result is False, f"the grader passed a non-allowlisted shell assertion {assertion!r}"


@prop(examples=40)
def an_artifact_path_outside_out_is_rejected(rnd):
    with scratch("idd-prop-grade-") as root:
        out_dir = root / "out"
        out_dir.mkdir()
        outside = "secret-" + text(rnd, SLUG, 3, 8) + ".txt"
        kind = rnd.choice(["branch", "commit"])
        # A value the linter accepts, so only the path can be the reason for a rejection.
        value = "fix/42-mobile-auth-redirect" if kind == "branch" else "fix(auth): resolve mobile redirect loop (#42)"
        (root / outside).write_text(value + "\n", encoding="utf-8")
        climb = rnd.choice([f"OUT/../{outside}", f"OUT/./../{outside}", f"OUT/sub/../../{outside}"])
        (out_dir / "sub").mkdir()
        command = "python3 scripts/idd-lint.py {} \"$(tr -d '\\n' < {})\"".format(kind, climb)
        assertion = {"tool": "shell", "args": [command], "expect_exit": 0}
        assert graded(assertion, out_dir) is False, f"graded a file outside OUT as an artifact: {command!r}"


def branch_name(rnd):
    words = "-".join(text(rnd, SLUG, 1, 6) for _ in range(rnd.randint(1, 3)))
    return f"{rnd.choice(['fix', 'feat', 'refactor', 'docs', 'test', 'chore'])}/{rnd.randint(1, 999)}-{words}"


def commit_subject(rnd):
    scope = rnd.choice(["", "(auth)", "(scripts)"])
    return f"{rnd.choice(['fix', 'feat', 'docs', 'chore'])}{scope}: {text(rnd, string.ascii_lowercase, 3, 8)} the thing (#{rnd.randint(1, 999)})"


@prop(examples=10)
def the_allowlisted_lint_templates_are_still_graded(rnd):
    with scratch("idd-prop-grade-") as out_dir:
        kind = rnd.choice(["branch", "commit"])
        valid = rnd.random() < 0.5
        if kind == "branch":
            value = branch_name(rnd) if valid else rnd.choice([branch_name(rnd).upper(), "my new branch", "feature/no-number"])
        else:
            value = commit_subject(rnd) if valid else rnd.choice(["Fixed stuff", "wip " + text(rnd, SLUG, 1, 6)])
        artifact = text(rnd, SLUG, 1, 8) + ".txt"
        (out_dir / artifact).write_text(value + rnd.choice(["", "\n"]), encoding="utf-8")
        command = "python3 scripts/idd-lint.py {} \"$(tr -d '\\n' < OUT/{})\"".format(kind, artifact)
        expect = rnd.choice([0, 1])
        result = graded({"tool": "shell", "args": [command], "expect_exit": expect}, out_dir)
        want = (expect == 0) == valid
        assert result is want, f"{kind} {value!r} (valid={valid}) with expect_exit={expect} graded {result!r}, want {want!r}"


run()
