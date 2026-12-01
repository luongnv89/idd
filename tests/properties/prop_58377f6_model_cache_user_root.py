"""Bug #491 (fix 58377f6): the model-data cache lived in the skill folder.

gi-model-cache.py wrote model-data-<date>.json into --skill-dir, which every
install mode replaces or tracks: a plugin update lost the refreshed cache, and
under a git checkout the write left an untracked file. Once a cache existed the
seed was never looked at again, a corrupt cache exited 4, and so did a failed write.

Properties:
  * a run writes only inside the user-level cache root (--cache-dir, else
    $IDD_CACHE_DIR, else absolute $XDG_CACHE_HOME/<subdir>, else
    $HOME/.cache/<subdir>); the skill folder and every other directory stay
    byte-identical;
  * refreshed data survives the skill folder being replaced;
  * of a valid cache and the seed, the newer last_fetched is served (a tie keeps
    the cache);
  * an invalid cache is a miss: the seed is served, never the invalid document;
  * a cache root that cannot be used still serves the data, with persisted false.
"""

import atexit
import datetime as dt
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

FIX = "58377f6"
FILES = ["src/shared/scripts/gi-model-cache.py"]
# The fix's diff no longer reverse-applies. Its two behavioural changes in
# main() are undone by hand: the cache root is the skill folder again, and a
# cache that exists is served without looking at the seed (the pre-fix lines,
# with their skill_dir argument spelled root).
REVERT_SUBS = [
    (
        "src/shared/scripts/gi-model-cache.py",
        "        root = resolve_cache_root(args.cache_dir)\n",
        "        root = skill_dir\n",
    ),
    (
        "src/shared/scripts/gi-model-cache.py",
        '''            cached, root_usable = load_cache(root)
            seed: tuple[dict, str] | None = None
            if not args.no_seed:
                seed_path = os.path.join(skill_dir, SEED_REL)
                try:
                    seed_payload = load_payload(seed_path, "bundled model-data seed")
                    seed = (
                        seed_payload,
                        last_fetched_date(seed_payload, "bundled model-data seed"),
                    )
                except Unavailable as exc:
                    if cached is None:
                        raise
                    warn(str(exc))
            # The newer `last_fetched` date wins; a tie keeps the cache.
            if cached is not None and (seed is None or cached[1] >= seed[1]):
                payload, date, cache_file = cached
                state = "fresh"
            elif seed is not None:
                payload, date = seed
                cache_file = None
                if root_usable:
                    cache_file, pruned = persist(root, payload, date)
                state = "seeded"
            else:
                raise Unavailable("no model-data cache present and --no-seed was given")
''',
        '''            caches = dated_caches(root)
            if caches:
                date, cache_file = caches[0]
                payload = load_payload(cache_file, "model-data cache")
                date = last_fetched_date(payload, "model-data cache")
                state = "fresh"
            elif args.no_seed:
                raise Unavailable("no model-data cache present and --no-seed was given")
            else:
                seed = os.path.join(skill_dir, SEED_REL)
                payload = load_payload(seed, "bundled model-data seed")
                date = last_fetched_date(payload, "bundled model-data seed")
                cache_file, pruned = write_cache(root, payload, date)
                state = "seeded"
''',
    ),
]

SCRIPT = str(proptest.ROOT / FILES[0])
SUBDIR = load(FILES[0]).CACHE_SUBDIR
BASE = os.path.realpath(tempfile.mkdtemp(prefix="idd-prop-491-"))
atexit.register(shutil.rmtree, BASE, ignore_errors=True)
WARN = "⚠ gi-model-cache"


def day(rnd):
    return (dt.date(2026, 1, 1) + dt.timedelta(days=rnd.randint(0, 400))).isoformat()


def doc(rnd, date, tag):
    """A valid model-data document; its source field says which copy it is."""
    stamp = f"{date}T{rnd.randint(0, 23):02d}:{rnd.randint(0, 59):02d}:00Z"
    name = text(rnd, string.ascii_letters, 3, 8)
    return {
        "schema_version": 1,
        "source": f"{tag} {rnd.randint(1, 9)}.{rnd.randint(0, 9)}",
        "last_fetched": stamp,
        "providers": {"openai": {"models": [{"name": name, "cost_per_task_usd": rnd.randint(1, 900) / 100}]}},
        "complexity_mapping": {"low": {"label": "Low", "openai": name, "anthropic": name + " B"}},
    }


def put(path, payload):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Path(path).write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding="utf-8")
    return path


def skill(case, name, seed):
    put(os.path.join(case, name, "templates", "model-data.json"), seed)
    put(os.path.join(case, name, "SKILL.md"), "# skill\n")
    return os.path.join(case, name)


def fixture(rnd):
    """(case dir, expected cache root, extra argv, environment): one of the four ways to name the root."""
    case = tempfile.mkdtemp(dir=BASE)
    env = {k: v for k, v in os.environ.items() if k not in ("IDD_CACHE_DIR", "XDG_CACHE_HOME", "IDD_AUTO_MODE")}
    env["HOME"] = os.path.join(case, "home")
    os.makedirs(env["HOME"])
    os.makedirs(os.path.join(case, "work"))
    how = rnd.choice(["flag", "env", "xdg", "home"])
    if how == "flag":
        env["IDD_CACHE_DIR"] = os.path.join(case, "decoy-env")
        env["XDG_CACHE_HOME"] = os.path.join(case, "decoy-xdg")
        root = os.path.join(case, "chosen", text(rnd, string.ascii_lowercase, 1, 6))
        return case, root, ["--cache-dir", root], env
    if how == "env":
        env["XDG_CACHE_HOME"] = os.path.join(case, "decoy-xdg")
        env["IDD_CACHE_DIR"] = root = os.path.join(case, "from-env", text(rnd, string.ascii_lowercase, 1, 6))
        return case, root, [], env
    if how == "xdg":
        env["XDG_CACHE_HOME"] = os.path.join(case, "xdg")
        return case, os.path.join(case, "xdg", SUBDIR), [], env
    if rnd.random() < 0.5:  # a relative XDG_CACHE_HOME is ignored
        env["XDG_CACHE_HOME"] = rnd.choice(["relcache", "./cache", "../xdg"])
    return case, os.path.join(env["HOME"], ".cache", SUBDIR), [], env


def tree(case):
    """Every path under case: file bytes, 'dir', or the link target. Links are not followed."""
    seen = {}
    for top, dirs, files in os.walk(case):
        for name in dirs + files:
            path = os.path.join(top, name)
            if os.path.islink(path):
                seen[path] = "-> " + os.readlink(path)
            elif os.path.isdir(path):
                seen[path] = "dir"
            else:
                seen[path] = Path(path).read_bytes()
    return seen


def changed(before, after):
    return sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))


def call(case, skill_dir, extra, env, *flags, stdin=None):
    proc = subprocess.run(
        [sys.executable, SCRIPT, "--skill-dir", skill_dir, "--no-config", "--ttl-days", "0",
         "--now", "2028-01-01", *extra, *flags],
        cwd=os.path.join(case, "work"), env=env, input=stdin, capture_output=True, text=True,
    )
    out = json.loads(proc.stdout) if proc.returncode == 0 and proc.stdout.strip() else None
    return proc, out


@prop(examples=25)
def a_run_writes_only_inside_the_cache_root(rnd):
    case, root, extra, env = fixture(rnd)
    try:
        seed_day, new_day = day(rnd), day(rnd)
        skill_dir = skill(case, "skill", doc(rnd, seed_day, "Seed"))
        flags, want_day, want_state = [], seed_day, "seeded"
        if rnd.random() < 0.5:
            flags = ["--install", put(os.path.join(case, "fetched.json"), doc(rnd, new_day, "Fetched"))]
            want_day, want_state = new_day, "installed"
        before = tree(case)
        proc, out = call(case, skill_dir, extra, env, *flags)
        after = tree(case)
        assert out is not None, f"exit {proc.returncode}: {proc.stderr}"
        # Only the root, its missing parents and its contents may appear.
        stray = [
            p for p in changed(before, after)
            if not (p == root or p.startswith(root + os.sep) or root.startswith(p + os.sep))
        ]
        assert not stray, f"wrote outside the cache root {root}: {stray}"
        target = os.path.join(root, f"model-data-{want_day}.json")
        got = (out["state"], out["persisted"], out["cache_file"], out["cache_dir"])
        assert got == (want_state, True, target, root), f"expected {want_state} persisted at {target}, got {got}"
        inside = sorted(p for p in after if p.startswith(root + os.sep))
        assert inside == [target], f"cache root {root} holds {inside}, expected only {target}"
        mode = os.stat(root).st_mode & 0o777
        assert mode == 0o700, f"cache root {root} created with mode {oct(mode)}, expected 0o700"
    finally:
        shutil.rmtree(case, ignore_errors=True)


@prop(examples=12)
def refreshed_data_survives_the_skill_folder_being_replaced(rnd):
    case, root, extra, env = fixture(rnd)
    try:
        days = sorted(day(rnd) for _ in range(3))
        fetched = doc(rnd, days[2], "Fetched")
        old = skill(case, "plugin-1.0", doc(rnd, days[0], "Seed"))
        proc, out = call(case, old, extra, env, "--install", "-", stdin=json.dumps(fetched))
        assert out is not None and out["state"] == "installed", (
            f"install: exit {proc.returncode} {proc.stdout} {proc.stderr}"
        )
        shutil.rmtree(old)
        new = skill(case, "plugin-1.1", doc(rnd, days[1], "Seed"))
        proc, out = call(case, new, extra, env)
        assert out is not None, f"exit {proc.returncode}: {proc.stderr}"
        got = (out["state"], out["source"], out["data_date"])
        assert got == ("fresh", fetched["source"], days[2]), (
            f"data refreshed on {days[2]} was lost when the skill folder was replaced "
            f"(new seed {days[1]}): got {got}"
        )
    finally:
        shutil.rmtree(case, ignore_errors=True)


@prop(examples=30)
def the_newer_of_cache_and_seed_is_served(rnd):
    case, root, extra, env = fixture(rnd)
    try:
        cache_day = day(rnd)
        seed_day = cache_day if rnd.random() < 0.2 else day(rnd)
        cached, seed = doc(rnd, cache_day, "Cached"), doc(rnd, seed_day, "Seed")
        cache_file = put(os.path.join(root, f"model-data-{cache_day}.json"), cached)
        skill_dir = skill(case, "skill", seed)
        proc, out = call(case, skill_dir, extra, env)
        assert out is not None, f"exit {proc.returncode}: {proc.stderr}"
        got = (out["state"], out["source"], out["data_date"], out["cache_file"])
        if cache_day >= seed_day:
            want = ("fresh", cached["source"], cache_day, cache_file)
        else:
            want = ("seeded", seed["source"], seed_day, os.path.join(root, f"model-data-{seed_day}.json"))
        assert got == want, f"cache {cache_day}, seed {seed_day}: expected {want}, got {got}"
        left = sorted(os.listdir(root))
        assert left == [os.path.basename(want[3])], f"cache {cache_day}, seed {seed_day}: cache root holds {left}"
    finally:
        shutil.rmtree(case, ignore_errors=True)


def invalid_cache(rnd, date):
    good = doc(rnd, date, "Cached")
    kind = rnd.choice(["garbage", "truncated", "no-mapping", "escape", "bad-date", "nan", "negative", "list"])
    if kind == "garbage":
        return kind, text(rnd, '{}[]:," abc', 1, 30) + "{"
    if kind == "truncated":
        return kind, json.dumps(good)[: rnd.randint(1, 60)]
    if kind == "nan":
        return kind, json.dumps(good).replace('"schema_version": 1', '"schema_version": NaN')
    if kind == "list":
        return kind, json.dumps([good])
    if kind == "no-mapping":
        del good["complexity_mapping"]
    elif kind == "escape":
        good["source"] = "Cached \x1b[2J" + text(rnd, string.ascii_letters, 0, 6)
    elif kind == "bad-date":
        good["last_fetched"] = rnd.choice(["2026-02-30T00:00:00Z", "2026-13-01T00:00:00Z", "soon", ""])
    else:
        good["providers"]["openai"]["models"][0]["cost_per_task_usd"] = -rnd.randint(1, 99)
    return kind, json.dumps(good)


@prop(examples=20)
def an_invalid_cache_is_a_miss_and_never_served(rnd):
    case, root, extra, env = fixture(rnd)
    try:
        cache_day, seed_day = day(rnd), day(rnd)
        kind, body = invalid_cache(rnd, cache_day)
        put(os.path.join(root, f"model-data-{cache_day}.json"), body)
        seed = doc(rnd, seed_day, "Seed")
        skill_dir = skill(case, "skill", seed)
        if rnd.random() < 0.3:
            proc, out = call(case, skill_dir, extra, env, "--no-seed")
            assert proc.returncode == 4 and not proc.stdout.strip(), (
                f"{kind} cache, --no-seed: expected exit 4 and no data, got exit {proc.returncode}: {proc.stdout}"
            )
            return
        proc, out = call(case, skill_dir, extra, env)
        assert out is not None, f"{kind} cache with a valid seed: exit {proc.returncode}: {proc.stderr}"
        got = (out["state"], out["source"], out["data_date"], out["persisted"])
        assert got == ("seeded", seed["source"], seed_day, True), f"{kind} cache: expected the seed, got {got}"
        assert WARN in proc.stderr, f"{kind} cache replaced without a warning: {proc.stderr!r}"
        left = sorted(os.listdir(root))
        assert left == [f"model-data-{seed_day}.json"], f"{kind} cache: cache root holds {left}"
    finally:
        shutil.rmtree(case, ignore_errors=True)


@prop(examples=20)
def an_unusable_cache_root_still_serves_the_data(rnd):
    case, root, extra, env = fixture(rnd)
    try:
        seed_day, new_day = day(rnd), day(rnd)
        seed, fetched = doc(rnd, seed_day, "Seed"), doc(rnd, new_day, "Fetched")
        skill_dir = skill(case, "skill", seed)
        kind = rnd.choice(["file", "symlink", "under-a-file"])
        if kind == "file":
            put(root, "not a directory\n")
        elif kind == "symlink":
            os.makedirs(os.path.join(case, "elsewhere"))
            os.makedirs(os.path.dirname(root), exist_ok=True)
            os.symlink(os.path.join(case, "elsewhere"), root)
        else:
            put(os.path.dirname(root), "not a directory\n")
        flags, want = [], ("seeded", seed["source"], seed_day)
        if rnd.random() < 0.5:
            flags = ["--install", put(os.path.join(case, "fetched.json"), fetched)]
            want = ("installed", fetched["source"], new_day)
        before = tree(case)
        proc, out = call(case, skill_dir, extra, env, *flags)
        after = tree(case)
        assert out is not None, f"cache root is a {kind}: exit {proc.returncode}: {proc.stderr}"
        got = (out["state"], out["source"], out["data_date"])
        assert got == want, f"cache root is a {kind}: expected {want}, got {got}"
        assert (out["persisted"], out["cache_file"]) == (False, None), (
            f"cache root is a {kind}: reported as persisted at {out['cache_file']}"
        )
        assert not changed(before, after), f"cache root is a {kind}: files changed anyway: {changed(before, after)}"
        assert WARN in proc.stderr, f"cache root is a {kind}: no warning on stderr: {proc.stderr!r}"
    finally:
        shutil.rmtree(case, ignore_errors=True)


run()
