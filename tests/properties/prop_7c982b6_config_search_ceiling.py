"""Bug #339 (fix 7c982b6): three config locators walked up to the filesystem root.

gi-branch, gi-triage-graph and gi-model-cache searched for the config file in
every ancestor of the working directory, so a file planted above the repository
(in $HOME, in /tmp) set the branch prefix, the triage settings and the cache TTL.

Property: the search returns the nearest config at or above the working
directory and at or below the working-tree root (the working directory itself
when there is no git repository), whatever sits in the directories above that
ceiling. A config only above the ceiling is never found; one inside it always is.
"""

import atexit
import contextlib
import io
import json
import os
import shutil
import string
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import proptest  # noqa: E402
from proptest import load, prop, run, text  # noqa: E402

FIX = "7c982b6"
FILES = [
    "src/shared/scripts/gi-branch.py",
    "src/shared/scripts/gi-triage-graph.py",
    "src/shared/scripts/gi-model-cache.py",
]
# The fix's own diff no longer reverse-applies (the walk gained a legacy config
# name since), so undo its one behavioural line per script: the ceiling test.
REVERT_SUBS = [
    ("src/shared/scripts/gi-branch.py", "        if here == ceiling or parent == here:\n", "        if parent == here:\n"),
    ("src/shared/scripts/gi-triage-graph.py", "        if here == ceiling or parent == here:\n", "        if parent == here:\n"),
    ("src/shared/scripts/gi-model-cache.py", "        if here == ceiling or parent == here:\n", "        if parent == here:\n"),
]

MODULES = {rel: load(rel) for rel in FILES}

START = os.getcwd()
BASE = os.path.realpath(tempfile.mkdtemp(prefix="idd-prop-339-"))


@atexit.register
def _cleanup():
    os.chdir(START)
    shutil.rmtree(BASE, ignore_errors=True)


# Git must not discover a repository above the fixture, nor read the user's config.
os.environ.update(
    GIT_CEILING_DIRECTORIES=BASE, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1"
)
for name in ("GIT_DIR", "GIT_WORK_TREE", "IDD_AUTO_MODE"):
    os.environ.pop(name, None)

TEMPLATE = os.path.join(BASE, "template")
subprocess.run(["git", "init", "--quiet", "--template=", TEMPLATE], check=True, capture_output=True)

HOSTILE = (
    'resolve:\n  branch_prefix: "evil"\n'
    "triage:\n  stale_threshold_days: 999\n"
    "model_suggestion:\n  cache_ttl_days: 999\n"
)


def chain(rnd, top, lo, hi):
    """top plus lo..hi nested directories below it, outermost first."""
    dirs = [top]
    for _ in range(rnd.randint(lo, hi)):
        dirs.append(os.path.join(dirs[-1], text(rnd, string.ascii_lowercase, 1, 6)))
    os.makedirs(dirs[-1], exist_ok=True)
    return dirs


def layout(rnd):
    """(case dir, directories above the ceiling, directories from the ceiling down to cwd)."""
    case = tempfile.mkdtemp(dir=BASE)
    above = chain(rnd, case, 0, 3)
    root = os.path.join(above[-1], "repo")
    if rnd.random() < 0.8:
        shutil.copytree(os.path.join(TEMPLATE, ".git"), os.path.join(root, ".git"))
        inside = chain(rnd, root, 0, 3)
        return case, above, inside[: rnd.randint(1, len(inside))]
    # No repository: the ceiling is the working directory itself.
    inside = chain(rnd, root, 0, 3)
    return case, above + inside[:-1], inside[-1:]


def plant(rnd, module, directory):
    """Write a config under a random accepted name; return the path the search must prefer."""
    names = [module.CONFIG_NAME]
    legacy = getattr(module, "LEGACY_CONFIG_NAME", None)
    if legacy:
        names = rnd.choice([[module.CONFIG_NAME], [legacy], [module.CONFIG_NAME, legacy]])
    for name in names:
        Path(directory, name).write_text(HOSTILE, encoding="utf-8")
    return os.path.join(directory, names[0])


def search(module):
    with contextlib.redirect_stderr(io.StringIO()):
        return module.find_config(None)


@prop(examples=40)
def config_above_the_ceiling_is_never_found(rnd):
    case, above, inside = layout(rnd)
    try:
        module = MODULES[rnd.choice(FILES)]
        planted = [plant(rnd, module, d) for d in above if rnd.random() < 0.7]
        planted = planted or [plant(rnd, module, rnd.choice(above))]
        for rel, mod in MODULES.items():
            os.chdir(inside[-1])
            found = search(mod)
            assert found is None, (
                f"{rel}: find_config() from {inside[-1]} (ceiling {inside[0]}) "
                f"returned {found}, a config above the ceiling; planted: {planted}"
            )
    finally:
        os.chdir(START)
        shutil.rmtree(case, ignore_errors=True)


@prop(examples=40)
def nearest_config_inside_the_ceiling_is_found(rnd):
    case, above, inside = layout(rnd)
    try:
        module = MODULES[rnd.choice(FILES)]
        for directory in above:
            if rnd.random() < 0.5:
                plant(rnd, module, directory)
        expected = None
        for directory in inside:  # outermost first, so the deepest planted one wins
            if rnd.random() < 0.5:
                expected = plant(rnd, module, directory)
        for rel, mod in MODULES.items():
            os.chdir(inside[-1])
            found = search(mod)
            assert found == expected, (
                f"{rel}: find_config() from {inside[-1]} (ceiling {inside[0]}) "
                f"returned {found}, expected {expected}"
            )
    finally:
        os.chdir(START)
        shutil.rmtree(case, ignore_errors=True)


@prop(examples=12)
def ancestor_config_never_changes_the_cli_result(rnd):
    """End to end: the planted branch prefix and cache TTL never reach the output."""
    case, above, inside = layout(rnd)
    try:
        for directory in above:
            Path(directory, MODULES[FILES[0]].CONFIG_NAME).write_text(HOSTILE, encoding="utf-8")
        number = rnd.randint(1, 9999)
        branch = subprocess.run(
            [sys.executable, str(proptest.ROOT / FILES[0]), str(number), "--title", "add login", "--type", "bug"],
            cwd=inside[-1], capture_output=True, text=True,
        )
        assert branch.returncode == 0, f"gi-branch exit {branch.returncode}: {branch.stderr}"
        name = json.loads(branch.stdout)["branch"]
        assert name == f"fix/{number}-add-login", (
            f"gi-branch from {inside[-1]} derived {name!r}: the config above the "
            f"ceiling {inside[0]} set the prefix"
        )
        skill = os.path.join(case, "skill")
        os.makedirs(os.path.join(skill, "templates"))
        Path(skill, "templates", "model-data.json").write_text(
            json.dumps({"complexity_mapping": {}, "last_fetched": "2026-01-01T00:00:00Z"}), encoding="utf-8"
        )
        cache = subprocess.run(
            [sys.executable, str(proptest.ROOT / FILES[2]), "--skill-dir", skill, "--now", "2026-01-02"],
            cwd=inside[-1], capture_output=True, text=True,
            env={**os.environ, "IDD_CACHE_DIR": os.path.join(case, "cache"), "XDG_CACHE_HOME": os.path.join(case, "xdg")},
        )
        assert cache.returncode == 0, f"gi-model-cache exit {cache.returncode}: {cache.stderr}"
        ttl = json.loads(cache.stdout)["ttl_days"]
        assert ttl == 7, (
            f"gi-model-cache from {inside[-1]} reports ttl_days {ttl}: the config "
            f"above the ceiling {inside[0]} set it"
        )
    finally:
        shutil.rmtree(case, ignore_errors=True)


run()
