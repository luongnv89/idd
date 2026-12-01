"""Bug #613 (fix 890da71): gi-progress refused the documented `effect.key.branch` of a pr_create intent.

`branch` is a measured top-level key, and the nested `effect.key` object was
screened against the same forbidden list before its own key set, so the branch
of an in-flight `gh pr create` could never be recorded.

Properties, over random patches fed to `validate_patch`:
- an effect whose `key.branch` is a branch name the naming convention allows is
  accepted, for every effect kind and state and beside any other key field;
- a `key.branch` outside that grammar (shell metacharacters, a leading dash, a
  newline, a non-string) is still refused;
- the measured keys stay refused where they always were: at the top level of a
  patch, and as any other key of `effect.key`.
"""

import string
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from proptest import load, prop, run, text  # noqa: E402

FIX = "890da71"
FILES = ["src/shared/scripts/gi-progress.py"]
# The one-line fix no longer reverse-applies (the key set on that line grew).
REVERT_SUBS = [
    (
        "src/shared/scripts/gi-progress.py",
        """"effect.key", allow={"branch"})""",
        """"effect.key")""",
    ),
]

progress = load("src/shared/scripts/gi-progress.py")
BRANCH_BODY = string.ascii_letters + string.digits + "._/-"
MEASURED = ("branch", "number", "head", "toplevel", "executor", "lane", "completed", "current", "schema", "skill")


def refusal(patch, skill):
    """The InvalidInput message, or None when the patch is accepted."""
    try:
        progress.validate_patch(patch, skill, "write")
    except progress.InvalidInput as exc:
        return str(exc)
    return None


def branch_name(rnd):
    if rnd.random() < 0.6:
        kind = rnd.choice(("fix", "feat", "refactor", "docs", "test", "chore"))
        return f"{kind}/{rnd.randint(1, 9999)}-" + text(rnd, string.ascii_lowercase + string.digits + "-", 1, 30)
    return rnd.choice(string.ascii_letters + string.digits) + text(rnd, BRANCH_BODY, 0, 60)


def effect(rnd, skill, branch):
    kind = "pr_create" if skill == "issue-resolver" and rnd.random() < 0.6 else rnd.choice(sorted(progress.EFFECT_KINDS[skill]))
    key = {"branch": branch}
    if rnd.random() < 0.3:
        key["sha"] = text(rnd, "0123456789abcdef", 40, 40)
    if rnd.random() < 0.3:
        key["pr"] = rnd.randint(1, 9999)
    return {"kind": kind, "state": rnd.choice(("intent", "done")), "key": key}


@prop()
def an_effect_keyed_by_a_conventional_branch_is_accepted(rnd):
    skill = rnd.choice(("issue-resolver", "issue-resolver", "issue-pr-review"))
    patch = {"effect": effect(rnd, skill, branch_name(rnd))}
    if rnd.random() < 0.3:
        patch["pr"] = rnd.randint(1, 9999)
    why = refusal(patch, skill)
    assert why is None, f"{skill} refused the documented effect {patch!r}: {why}"


@prop()
def a_malformed_effect_branch_is_refused(rnd):
    skill = rnd.choice(("issue-resolver", "issue-pr-review"))
    good = branch_name(rnd)
    bad = rnd.choice((
        good + rnd.choice(" $;|&\n\t`\"'()<>*?~^\\") + text(rnd, string.ascii_lowercase, 0, 5),
        rnd.choice("-./_ $") + good,
        "",
        good + "\n",
        "a" * rnd.randint(202, 260),
        rnd.randint(0, 99), None, [good], {"name": good}, True,
    ))
    patch = {"effect": effect(rnd, skill, bad)}
    assert refusal(patch, skill) is not None, f"{skill} recorded a branch outside the naming grammar: {patch!r}"


@prop()
def measured_keys_stay_refused_outside_effect_key_branch(rnd):
    skill = rnd.choice(("issue-resolver", "issue-pr-review"))
    name = rnd.choice(MEASURED)
    value = rnd.choice((branch_name(rnd), rnd.randint(1, 99), text(rnd, "0123456789abcdef", 40, 40)))
    if rnd.random() < 0.5:
        patch = {name: value}
        if rnd.random() < 0.5:
            patch["effect"] = effect(rnd, skill, branch_name(rnd))
        where = "the top level"
    else:
        name = rnd.choice([key for key in MEASURED if key != "branch"])
        patch = {"effect": effect(rnd, skill, branch_name(rnd))}
        patch["effect"]["key"][name] = value
        where = "effect.key"
    assert refusal(patch, skill) is not None, f"{skill} accepted the measured key {name!r} at {where}: {patch!r}"


run()
