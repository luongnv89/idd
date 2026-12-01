"""Bug #672 (fix 11ed128): a look-alike git ref could supply the trusted base-ref content.

gi-secscan --policy-ref, gi-config --ref and gi-recipe --ref read the security
policy, review config and verification recipe from a ref the reviewed branch
cannot write. A ref name is a search to git, though, and a checked-out pull
request can plant a ref that wins it: a local branch named like the remote one,
a local refs/heads/refs/remotes/... when the remote ref is missing, a revision
suffix that git looks up again, a case-folded twin, or a $GIT_DIR/<name> file.

Properties, for random remote and branch names:
  * whatever look-alike is planted and whichever spelling of the trusted ref is
    passed, the content read is never the planted commit's;
  * a legitimate name (remote-tracking short or full name, HEAD, an unambiguous
    branch or tag) still resolves to the commit it names;
  * gi-recipe treats an empty or option-shaped --ref as a usage error.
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

FIX = "11ed128"
FILES = [
    "src/shared/scripts/gi-secscan.py",
    "src/shared/scripts/gi-config.py",
    "src/shared/scripts/gi-recipe.py",
]

secscan, config, recipe = (load(rel) for rel in FILES)

START = os.getcwd()
BASE = os.path.realpath(tempfile.mkdtemp(prefix="idd-prop-672-"))


@atexit.register
def _cleanup():
    os.chdir(START)
    shutil.rmtree(BASE, ignore_errors=True)


os.environ.update(
    GIT_CEILING_DIRECTORIES=BASE, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
    GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
    GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
)
for name in ("GIT_DIR", "GIT_WORK_TREE", "IDD_AUTO_MODE"):
    os.environ.pop(name, None)


def git(cwd, *args, stdin=None):
    proc = subprocess.run(["git", *args], cwd=cwd, input=stdin, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr}")
    return proc.stdout.strip()


def recipe_json(name):
    return json.dumps({
        "version": 1,
        "launch": {"command": ["true"], "ready": {"url": "/"}},
        "capabilities": [{"name": name, "drive": ["true"]}],
    })


def commit(repo, policy, capability):
    Path(repo, secscan.CONFIG_NAME).write_text(policy, encoding="utf-8")
    Path(repo, recipe.RECIPE_PATH).write_text(recipe_json(capability), encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", capability)
    return git(repo, "rev-parse", "HEAD")


# One template repository holding two commits and no refs: TRUSTED is the base
# branch, HOSTILE is what a pull request would check out. Each case copies it
# and arranges the refs.
TEMPLATE = os.path.join(BASE, "template")
git(BASE, "init", "-q", "--template=", TEMPLATE)
git(TEMPLATE, "symbolic-ref", "HEAD", "refs/heads/work")
TRUSTED = commit(TEMPLATE, "security:\n  max_file_size_mb: 7\n", "trusted")
HOSTILE = commit(TEMPLATE, 'security:\n  allow_pattern: "."\n', "evil")
git(TEMPLATE, "update-ref", "-d", "refs/heads/work")

WORD = string.ascii_lowercase + string.digits


def word(rnd, lo=2, hi=7):
    return rnd.choice(string.ascii_lowercase) + text(rnd, WORD, lo - 1, hi - 1)


def names(rnd):
    """(remote, branch) such as origin/main, upstream/release/x1."""
    remote = rnd.choice(["origin", "origin", "upstream", word(rnd)])
    branch = rnd.choice(["main", "main", "master", "develop", word(rnd), word(rnd) + "/" + word(rnd)])
    return remote, branch


def repo_with(rnd, refs, files=None, head=None):
    """A copy of the template with these refs, HEAD's branch at head, plus unrelated refs."""
    repo = tempfile.mkdtemp(dir=BASE)
    shutil.copytree(os.path.join(TEMPLATE, ".git"), os.path.join(repo, ".git"))
    refs = dict(refs)
    refs["refs/heads/work"] = head or HOSTILE
    for _ in range(rnd.randint(0, 3)):  # noise no trusted name can reach
        refs[rnd.choice(["refs/heads/zz-", "refs/tags/zz-", "refs/remotes/zz-"]) + word(rnd)] = HOSTILE
    git(repo, "update-ref", "--stdin", stdin="".join(f"create {ref} {oid}\n" for ref, oid in refs.items()))
    for rel, body in (files or {}).items():
        path = Path(repo, ".git", rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    return repo


SUFFIXES = ["~0", "^0", "@{0}", "^{commit}", "^{}", "~0~0", "^0~0", "^{commit}^0"]


def swap_case(rnd, name):
    letters = [i for i, ch in enumerate(name) if ch.isalpha()]
    picked = set(rnd.sample(letters, rnd.randint(1, len(letters))))
    return "".join(ch.upper() if i in picked else ch for i, ch in enumerate(name))


def look_alike(rnd):
    """(description, repo, ref to pass): HOSTILE is reachable only through a planted name."""
    remote, branch = names(rnd)
    short, full = f"{remote}/{branch}", f"refs/remotes/{remote}/{branch}"
    kind = rnd.choice(
        ["nested", "nested-suffix", "lone-branch", "lone-tag", "suffix", "shadow", "case-fold", "git-dir-file", "branch-and-tag"]
    )
    files = None
    if kind == "nested":  # the remote ref is missing; git falls through to refs/heads/<full>
        refs, ref = {f"refs/heads/{full}": HOSTILE}, full
    elif kind == "nested-suffix":
        refs, ref = {f"refs/heads/{full}": HOSTILE}, full + rnd.choice(SUFFIXES)
    elif kind == "lone-branch":  # the short name's only hit is a local branch
        refs, ref = {f"refs/heads/{short}": HOSTILE}, short
    elif kind == "lone-tag":
        refs, ref = {f"refs/tags/{short}": HOSTILE}, short
    elif kind == "suffix":  # revision syntax makes git look the name up again
        refs, ref = {full: TRUSTED, f"refs/heads/{short}": HOSTILE}, short + rnd.choice(SUFFIXES)
    elif kind == "shadow":  # refs/heads/<short> is tried before refs/remotes/<short>
        refs, ref = {full: TRUSTED, f"refs/heads/{short}": HOSTILE}, short
    elif kind == "case-fold":  # the same file on a case-insensitive filesystem
        refs, ref = {full: TRUSTED, f"refs/heads/{swap_case(rnd, short)}": HOSTILE}, short
    elif kind == "git-dir-file":  # $GIT_DIR/<short> is consulted before every refs/ form
        refs, ref, files = {full: TRUSTED}, short, {short: HOSTILE + "\n"}
    else:  # one short name, two refs; git takes the tag
        one = word(rnd)
        refs, ref = {f"refs/heads/{one}": TRUSTED, f"refs/tags/{one}": HOSTILE}, one
    return f"{kind}: refs {refs}, files {files}", repo_with(rnd, refs, files), ref


def legitimate(rnd, allow_oid):
    """(description, repo, ref to pass): the name passed is exactly one ref, at TRUSTED."""
    remote, branch = names(rnd)
    short, full = f"{remote}/{branch}", f"refs/remotes/{remote}/{branch}"
    one = word(rnd)
    refs = {full: TRUSTED}
    if rnd.random() < 0.5:  # a ref below a look-alike name is not that name
        refs[f"refs/heads/{short}/{word(rnd)}"] = HOSTILE
    kind = rnd.choice(["short", "full", "HEAD", "branch", "full-branch", "tag", "full-tag"] + ["oid"] * allow_oid)
    head = TRUSTED if kind == "HEAD" else None
    if kind in ("branch", "full-branch"):
        refs[f"refs/heads/{one}"] = TRUSTED
    elif kind in ("tag", "full-tag"):
        refs[f"refs/tags/{one}"] = TRUSTED
    ref = {
        "short": short, "full": full, "HEAD": "HEAD", "oid": TRUSTED, "branch": one,
        "full-branch": f"refs/heads/{one}", "tag": one, "full-tag": f"refs/tags/{one}",
    }[kind]
    return f"{kind}: refs {refs}", repo_with(rnd, refs, head=head), ref


def read_policy(ref):
    try:
        values, _ = secscan.read_policy_ref(ref)
    except (secscan.Unavailable, secscan.UsageError) as exc:
        return f"refused ({exc})"
    return {".": "HOSTILE", None: "TRUSTED"}.get(values.get("allow_pattern"), repr(values))


def read_config_commit(ref):
    try:
        oid = config.resolve_ref("--ref", ref)
    except config.Unavailable as exc:
        return f"refused ({exc})"
    return {HOSTILE: "HOSTILE", TRUSTED: "TRUSTED"}.get(oid, oid)


def read_recipe(ref):
    try:
        loaded = recipe.load_recipe(ref)
    except recipe.CannotComplete as exc:
        return f"refused ({exc})"
    if loaded is None:
        return "no recipe"
    name = loaded[0]["capabilities"][0]["name"]
    return {"evil": "HOSTILE", "trusted": "TRUSTED"}.get(name, name)


READERS = {
    "gi-secscan read_policy_ref": read_policy,
    "gi-config resolve_ref": read_config_commit,
    "gi-recipe load_recipe": read_recipe,
}


def read_in(repo, reader, ref):
    os.chdir(repo)
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            return reader(ref)
    finally:
        os.chdir(START)


def never_hostile(rnd, label):
    what, repo, ref = look_alike(rnd)
    try:
        got = read_in(repo, READERS[label], ref)
        assert got != "HOSTILE", f"{label}({ref!r}) read the planted commit — {what}"
    finally:
        shutil.rmtree(repo, ignore_errors=True)


@prop(examples=36)
def secscan_policy_ref_never_reads_a_look_alike(rnd):
    never_hostile(rnd, "gi-secscan read_policy_ref")


@prop(examples=36)
def config_ref_never_resolves_to_a_look_alike(rnd):
    never_hostile(rnd, "gi-config resolve_ref")


@prop(examples=36)
def recipe_ref_never_loads_a_look_alike(rnd):
    never_hostile(rnd, "gi-recipe load_recipe")


@prop(examples=20)
def a_legitimate_ref_still_resolves(rnd):
    label = rnd.choice(sorted(READERS))
    what, repo, ref = legitimate(rnd, allow_oid=label.startswith("gi-config"))
    try:
        got = read_in(repo, READERS[label], ref)
        assert got == "TRUSTED", f"{label}({ref!r}) gave {got}, expected the commit it names — {what}"
    finally:
        shutil.rmtree(repo, ignore_errors=True)


@prop(examples=8)
def recipe_rejects_an_empty_or_option_shaped_ref_as_usage(rnd):
    remote, branch = names(rnd)
    repo = repo_with(rnd, {f"refs/remotes/{remote}/{branch}": TRUSTED})
    try:
        ref = rnd.choice(["", "-" + word(rnd), "--" + word(rnd), "--output=" + word(rnd), "-"])
        proc = subprocess.run(
            [sys.executable, str(proptest.ROOT / FILES[2]), f"--ref={ref}", "--consumer", "resolve",
             "--changed", "-", "--plan"],
            cwd=repo, input="src/app.py\n", capture_output=True, text=True,
        )
        assert proc.returncode == 2, (
            f"gi-recipe --ref={ref!r}: exit {proc.returncode}, expected 2 (usage): {proc.stderr.strip()[-200:]}"
        )
    finally:
        shutil.rmtree(repo, ignore_errors=True)


run()
