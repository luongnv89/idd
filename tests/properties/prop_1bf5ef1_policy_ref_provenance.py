"""Bug #274 (fix 1bf5ef1): the branch under review supplied the secret-scan policy.

gi-secscan read security.allow_pattern, which suppresses scanning, from the
checked-out config file, so a pull request committing an allow pattern made the
gate report clean over a live key. A refs/replace entry could likewise swap the
blobs and commits the scan reads.

Properties:
  * under --policy-ref REF the verdict never depends on the work tree's config:
    a secret is blocked whatever allow pattern the checked-out file carries, and
    policy_source names REF;
  * REF's own policy is the one applied (its allow pattern skips, its extra
    secret pattern blocks);
  * a --policy-ref that cannot supply a policy (empty, option-shaped, missing,
    unreadable, ambiguous, or combined with another policy source) stops with
    exit 2 or 4 and no verdict, never a scan under the work tree's config;
  * a refs/replace entry cannot hide a secret or swap the policy commit.
"""

import atexit
import json
import os
import re
import shutil
import string
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import proptest  # noqa: E402
from proptest import load, prop, run, text  # noqa: E402

FIX = "1bf5ef1"
FILES = ["src/shared/scripts/gi-secscan.py"]
# The fix's diff no longer reverse-applies (the policy-ref reader was rewritten
# by #672 and the git readers were batched). Its two behavioural changes are
# undone by hand in today's code: load_overrides() no longer consults
# --policy-ref, so the work-tree search runs as it did before the flag existed,
# and every git invocation loses the --no-replace-objects the fix added.
REVERT_SUBS = [
    (
        "src/shared/scripts/gi-secscan.py",
        """    if args.policy_ref is not None:
        # `--policy-ref` replaces the filesystem search outright. Consulting the
        # work tree as well would re-admit the branch's own file through the
        # merge, which is the whole hole this flag exists to close.
        values, source = read_policy_ref(args.policy_ref)
    elif not args.no_config:
""",
        "    if not args.no_config:\n",
    ),
    (
        "src/shared/scripts/gi-secscan.py",
        '            ["git", "--no-replace-objects", *args],\n            capture_output=True,\n',
        '            ["git", *args],\n            capture_output=True,\n',
    ),
    (
        "src/shared/scripts/gi-secscan.py",
        '            ["git", "--no-replace-objects", *args],\n            input=payload,\n',
        '            ["git", *args],\n            input=payload,\n',
    ),
    (
        "src/shared/scripts/gi-secscan.py",
        '["git", "--no-replace-objects", "rev-parse", "--verify", "--quiet", spec]',
        '["git", "rev-parse", "--verify", "--quiet", spec]',
    ),
    (
        "src/shared/scripts/gi-secscan.py",
        '["git", "--no-replace-objects", "cat-file", "blob", spec]',
        '["git", "cat-file", "blob", spec]',
    ),
    (
        "src/shared/scripts/gi-secscan.py",
        '["git", "--no-replace-objects", "cat-file", "--batch"]',
        '["git", "cat-file", "--batch"]',
    ),
    (
        "src/shared/scripts/gi-secscan.py",
        '["git", "--no-replace-objects", "cat-file", "--batch-check"]',
        '["git", "cat-file", "--batch-check"]',
    ),
]

SCRIPT = str(proptest.ROOT / FILES[0])
secscan = load(FILES[0])
CONFIG = secscan.CONFIG_NAME
LEGACY = getattr(secscan, "LEGACY_CONFIG_NAME", None)

BASE = os.path.realpath(tempfile.mkdtemp(prefix="idd-prop-274-"))
atexit.register(shutil.rmtree, BASE, ignore_errors=True)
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


def put(repo, rel, body):
    path = Path(repo, rel)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


TEMPLATE = os.path.join(BASE, "template")
git(BASE, "init", "-q", "--template=", TEMPLATE)
git(TEMPLATE, "symbolic-ref", "HEAD", "refs/heads/work")


def commit(files):
    """A commit in the template whose tree is readme.md plus files; returns its id."""
    for entry in os.listdir(TEMPLATE):
        if entry != ".git":
            target = os.path.join(TEMPLATE, entry)
            shutil.rmtree(target) if os.path.isdir(target) else os.remove(target)
    put(TEMPLATE, "readme.md", "base\n")
    for rel, body in files.items():
        put(TEMPLATE, rel, body)
    git(TEMPLATE, "add", "-A")
    git(TEMPLATE, "commit", "-q", "--allow-empty", "-m", "c")
    return git(TEMPLATE, "rev-parse", "HEAD")


BENIGN = "review:\n  max_cycles: 3\nsecurity:\n  max_file_size_mb: 5\n"
ALLOW_ALL = 'security:\n  allow_pattern: "."\n'
# Policies the reviewing side might hold on its base branch, none allowing anything.
STRICT = [commit({}), commit({CONFIG: BENIGN})] + ([commit({LEGACY: BENIGN})] if LEGACY else [])
ALLOW_VENDORED = commit({CONFIG: 'security:\n  allow_pattern: "^vendored/"\n'})
EXTRA_PATTERN = commit({CONFIG: 'security:\n  extra_secret_value_pattern: "CORP-[0-9]{8}"\n'})
CONFIG_IS_A_TREE = commit({CONFIG + "/nested": ALLOW_ALL})
HOSTILE = commit({CONFIG: ALLOW_ALL})
git(TEMPLATE, "update-ref", "-d", "refs/heads/work")
os.remove(os.path.join(TEMPLATE, ".git", "index"))

ALNUM = string.ascii_letters + string.digits
WORD = string.ascii_lowercase


def secret(rnd):
    """A value the built-in secret-value rule matches, built here so no key sits in this file."""
    return rnd.choice([
        "sk-" + rnd.choice(["", "proj-"]) + text(rnd, ALNUM, 24, 40),
        "AK" + "IA" + text(rnd, string.ascii_uppercase + string.digits, 16, 16),
        "gh" + "p_" + text(rnd, ALNUM, 36, 40),
    ])


def path(rnd, top=None):
    parts = [text(rnd, WORD, 2, 7) for _ in range(rnd.randint(1, 3))]
    return "/".join(([top] if top else []) + parts) + rnd.choice([".txt", ".py", ".md", ".cfg"])


def repo_with(refs):
    repo = tempfile.mkdtemp(dir=BASE)
    shutil.copytree(os.path.join(TEMPLATE, ".git"), os.path.join(repo, ".git"))
    git(repo, "update-ref", "--stdin", stdin="".join(f"create {ref} {oid}\n" for ref, oid in refs.items()))
    return repo


def trusted_ref(rnd):
    remote = rnd.choice(["origin", "origin", "upstream"])
    branch = rnd.choice(["main", "main", "master", "develop", text(rnd, WORD, 3, 7)])
    full = f"refs/remotes/{remote}/{branch}"
    return full, rnd.choice([f"{remote}/{branch}", full])


def branch_policy(rnd, leak):
    """What a pull request would commit to get its own secret past the gate."""
    pattern = rnd.choice([".", ".*", "^" + re.escape(leak) + "$", re.escape(leak.rsplit("/", 1)[-1]), "^" + leak.split("/")[0]])
    name = rnd.choice([CONFIG, LEGACY]) if LEGACY else CONFIG
    return name, "security:\n  allow_pattern: " + json.dumps(pattern) + "\n"


def scan(rnd, repo, paths, *flags):
    """Run the scan over paths through one of the input modes; (exit code, verdict or None, stderr)."""
    mode = rnd.choice(["paths", "files-from", "staged"])
    argv, stdin = [sys.executable, SCRIPT, "--quiet", *flags], None
    if mode == "paths":
        argv += ["--", *paths] if rnd.random() < 0.5 else list(paths)
    elif mode == "files-from":
        argv += ["--files-from", "-"]
        stdin = "".join(p + "\n" for p in paths)
    else:
        git(repo, "add", "-A")
        argv += ["--staged"]
    proc = subprocess.run(argv, cwd=repo, input=stdin, capture_output=True, text=True)
    verdict = json.loads(proc.stdout) if proc.stdout.strip() else None
    return proc.returncode, verdict, f"[{mode}] {proc.stderr.strip()[-300:]}"


def blocked(verdict, leak):
    return bool(verdict) and verdict["verdict"] == "block" and any(b.get("path") == leak for b in verdict["blocking"])


@prop(examples=14)
def the_reviewed_branch_config_never_governs_a_policy_ref_scan(rnd):
    full, ref = trusted_ref(rnd)
    repo = repo_with({full: rnd.choice(STRICT)})
    try:
        leak = path(rnd)
        put(repo, leak, "token = " + secret(rnd) + "\n")
        name, body = branch_policy(rnd, leak)
        put(repo, name, body)
        code, verdict, err = scan(rnd, repo, [leak], "--policy-ref", ref)
        assert code == 1 and blocked(verdict, leak), (
            f"--policy-ref {ref} (no allow pattern there), work-tree {name} = {body!r}: "
            f"secret in {leak} not blocked — exit {code}, verdict {verdict}, {err}"
        )
        assert verdict["policy_source"] == f"ref:{ref}", f"policy_source {verdict['policy_source']!r}, expected ref:{ref}"
    finally:
        shutil.rmtree(repo, ignore_errors=True)


@prop(examples=10)
def the_policy_ref_own_policy_is_the_one_applied(rnd):
    full, ref = trusted_ref(rnd)
    allow = rnd.random() < 0.5
    repo = repo_with({full: ALLOW_VENDORED if allow else EXTRA_PATTERN})
    try:
        if rnd.random() < 0.5:  # the work tree's own config must not matter either way
            put(repo, CONFIG, BENIGN)
        if allow:
            leak = path(rnd, "vendored")
            put(repo, leak, "token = " + secret(rnd) + "\n")
            code, verdict, err = scan(rnd, repo, [leak], "--policy-ref", ref)
            assert code == 0 and verdict and verdict["verdict"] != "block" and verdict["skipped"] >= 1, (
                f"--policy-ref {ref} allows ^vendored/ but {leak} was not skipped — exit {code}, verdict {verdict}, {err}"
            )
        else:
            leak = path(rnd)
            put(repo, leak, "id = CORP-" + text(rnd, string.digits, 8, 8) + "\n")
            code, verdict, err = scan(rnd, repo, [leak], "--policy-ref", ref)
            assert code == 1 and blocked(verdict, leak), (
                f"--policy-ref {ref} adds the secret pattern CORP-[0-9]{{8}} but {leak} was not blocked — "
                f"exit {code}, verdict {verdict}, {err}"
            )
        assert verdict["policy_source"] == f"ref:{ref}", f"policy_source {verdict['policy_source']!r}, expected ref:{ref}"
    finally:
        shutil.rmtree(repo, ignore_errors=True)


@prop(examples=14)
def a_policy_ref_that_supplies_no_policy_never_falls_back(rnd):
    full, ref = trusted_ref(rnd)
    short = full[len("refs/remotes/"):]
    kind = rnd.choice(["empty", "option", "missing", "config-is-a-tree", "ambiguous", "second-source"])
    refs, flags, want = {full: rnd.choice(STRICT)}, [f"--policy-ref={ref}"], 4
    if kind == "empty":
        flags, want = ["--policy-ref="], 2
    elif kind == "option":
        flags, want = ["--policy-ref=" + rnd.choice(["-x", "--all", "--upload-pack=" + text(rnd, WORD, 1, 5)])], 2
    elif kind == "missing":
        refs = {}
    elif kind == "config-is-a-tree":
        refs = {full: CONFIG_IS_A_TREE}
    elif kind == "ambiguous":  # a local branch named like the remote one
        refs, flags = {full: refs[full], f"refs/heads/{short}": HOSTILE}, [f"--policy-ref={short}"]
    else:
        flags += rnd.choice([["--no-config"], ["--config", CONFIG], ["--config-json", '{"security.allow_pattern": "."}']])
        want = 2
    repo = repo_with(refs)
    try:
        leak = path(rnd)
        put(repo, leak, "token = " + secret(rnd) + "\n")
        put(repo, CONFIG, ALLOW_ALL)
        code, verdict, err = scan(rnd, repo, [leak], *flags)
        assert code == want and verdict is None, (
            f"{kind}: {flags} with refs {refs} — expected exit {want} and no verdict, "
            f"got exit {code}, verdict {verdict}, {err}"
        )
    finally:
        shutil.rmtree(repo, ignore_errors=True)


@prop(examples=10)
def a_replace_ref_cannot_hide_a_secret_from_the_scan(rnd):
    base = STRICT[0]
    kind = rnd.choice(["staged-blob", "range-blob", "range-commit", "policy-commit"])
    repo = repo_with({"refs/heads/work": base, "refs/remotes/origin/main": base})
    try:
        leak = path(rnd)
        put(repo, leak, "token = " + secret(rnd) + "\n")
        if kind == "policy-commit":  # the trusted policy commit is swapped for one that allows everything
            git(repo, "update-ref", f"refs/replace/{base}", HOSTILE)
            argv = ["--policy-ref", "origin/main", leak]
        else:
            git(repo, "reset", "-q")
            git(repo, "add", "-A")
            blob = git(repo, "rev-parse", ":" + leak)
            argv = ["--no-config", "--staged"]
            if kind != "staged-blob":
                git(repo, "commit", "-q", "-m", "add")
                argv = ["--no-config", "--range", base]
            if kind == "range-commit":  # the commit that ships the secret reads as one that ships nothing
                clean = git(repo, "commit-tree", base + "^{tree}", "-p", base, "-m", "clean")
                git(repo, "update-ref", "refs/replace/" + git(repo, "rev-parse", "HEAD"), clean)
            else:  # the blob that carries the secret reads as a clean one
                clean = git(repo, "hash-object", "-w", "--stdin", stdin="nothing here\n")
                git(repo, "update-ref", f"refs/replace/{blob}", clean)
        proc = subprocess.run([sys.executable, SCRIPT, "--quiet", *argv], cwd=repo, capture_output=True, text=True)
        verdict = json.loads(proc.stdout) if proc.stdout.strip() else None
        assert proc.returncode == 1 and blocked(verdict, leak), (
            f"{kind}: a refs/replace entry hid the secret in {leak} — exit {proc.returncode}, "
            f"verdict {verdict}, {proc.stderr.strip()[-300:]}"
        )
    finally:
        shutil.rmtree(repo, ignore_errors=True)


run()
