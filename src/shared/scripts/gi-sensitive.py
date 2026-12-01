#!/usr/bin/env python3
"""Classify a planned change as sensitive, and adjudicate its gate (issue #518).

/issue-resolver's sensitive-change gate (Step 2, `rs-sensitive-gate`) runs on
every profile, so a one-line change to an auth check or a CI workflow cannot
slip through the light path just because it is small. This script holds the two
deterministic halves of that gate; the judgment in between — naming the
load-bearing assumptions, building probes from the codebase, challenging the
plan, writing rebuttals — stays with the agent.

--classify
  Reads one JSON object on stdin:

      {"labels": ["<issue label>", ...], "paths": ["<planned file>", ...],
       "diff": "<base>...<head>"}

  and prints {"sensitive": true | false, "tier": "sensitive" | "standard",
  "reasons": [{"source", "value", "class"}],
  "observed": [{"source", "value", "class"}]}. `tier` is the one risk tier the
  resolver (Step 2, and again at Deliver) and /issue-pr-review (Depth gate,
  Merge floor) read: `sensitive` exactly when `sensitive` is true (issue #569).
  Size never enters: one sensitive path or label is enough, and no Effort or
  size field is an input — an issue cannot lower its own tier. `labels` and
  `paths` are required (an empty list is fine); a missing key, or any other
  top-level key not starting with `_` (`effort` included), is exit 3 — a
  misspelled `paths` must never read as "no sensitive path".

  `observed` is always present. It lists each hit whose class is in
  OBSERVE_ONLY: such a hit is reported and never enters `reasons`, so it
  changes neither `sensitive` nor `tier`. Every other hit goes to `reasons`.

  `diff` is optional: a range `<base>...<head>` whose two sides are each
  non-empty, start with neither `-` nor `.`, use only `[A-Za-z0-9._/-]` and
  hold no `..` (anything else, a trailing newline included, is exit 3). Each
  side is resolved before the diff so no ref name can shadow it (issue #605):
  `<base>` must be a remote-tracking ref — `git rev-parse --symbolic-full-name`
  must print exactly `refs/remotes/<base>` (or `<base>` when it already starts
  `refs/remotes/`), so a local branch `origin/<base>` is refused — and
  `<head>` must be the literal `HEAD` or a full 40- or 64-hex commit id. Both
  resolve to commit ids, and the script runs `git --no-replace-objects diff
  -z --no-renames --no-relative --ignore-submodules=none --name-only
  <base_id>...<head_id> --` in the working directory and classifies every
  changed path (a rename lists both sides, NUL-split so no path is quoted,
  `diff.relative` cannot drop a path outside the cwd, and neither
  `diff.ignoreSubmodules` nor a `.gitmodules` `ignore` can drop a gitlink)
  together with `paths`, source `diff`. Exit 4, never
  "not sensitive": git missing or failing, not a repository, an unknown or
  ambiguous ref, a base that is not that remote-tracking ref, any other head,
  no merge base, a head already contained in the base, or an empty diff (a
  real PR always changes a path). Every git call runs with `LC_ALL=C`.

  Names match case-insensitively, and each path is normalised first (`.`
  parts and repeated `/` dropped, `..` resolved; a `..` above the root is
  exit 3), so `.ENV` or `.github//workflows/x.yml`
  gets the class of its plain spelling; `.circleci` matches at any depth, and
  a CI directory named alone (`.github/workflows`) is ci-workflow too.

    label            a label containing `security`, `cve` or `vulnerability`,
                     case-insensitive — the labels Step 0d already honours
    ci-workflow      .github/workflows/**, .github/actions/**,
                     .gitlab-ci.yml / .yaml, .circleci/**, Jenkinsfile,
                     azure-pipelines.yml, .travis.yml,
                     bitbucket-pipelines.yml, .drone.yml (each also .yaml)
    secrets          .env / .env.* / .envrc, *.pem, *.key, *.p12, *.pfx, id_rsa*,
                     id_ed25519*, or a path word starting secret / credential
    auth             a path word starting: auth, login, logout, signin,
                     signon, passw, passwd, oauth, session, token, perm, acl,
                     rbac, sso, saml, jwt, crypt, csrf, otp, mfa, secur,
                     polic, guard, role, passport, devise, abilit, omniauth,
                     warden, pundit, cancan

  Path words split on every non-alphanumeric character and on letter/digit
  boundaries, taken both with and without a camelCase split (AuthService →
  auth service authservice, LogIn → log in login, oauth2 → oauth 2), then
  match by prefix. That over-matches on purpose — `author`,
  `tokenizer`, `permalink`, `guardrail`, `policyholder` trigger
  too: the gate fails closed.
    access-policy    CODEOWNERS, SECURITY.md, .github/dependabot.yml / .yaml
    security-config  .idd.yml, .idd-recipe.json, their legacy names
                     .gitissue.yml and .gitissue-recipe.json (still read as a
                     fallback, so still policy), .pre-commit-config.yaml,
                     .gitleaks.toml, or a file whose name contains `secscan`

  Checked after auth, in this order:

    dependency-manifest  package.json, package-lock.json, npm-shrinkwrap.json,
                     yarn.lock, pnpm-lock.yaml, bun.lockb, requirements*.txt,
                     pyproject.toml, setup.py, setup.cfg, Pipfile(.lock),
                     poetry.lock, uv.lock, go.mod, go.sum, Cargo.toml/.lock,
                     Gemfile(.lock), *.gemspec, composer.json/.lock, pom.xml,
                     build.gradle(.kts), settings.gradle(.kts),
                     gradle.lockfile, *.csproj, packages.config,
                     Package.swift/.resolved, Podfile(.lock), mix.exs/.lock,
                     pubspec.yaml/.lock — at any depth
    infrastructure   Dockerfile, Dockerfile.*, *.dockerfile,
                     docker-compose*.yml/.yaml, compose.yml/.yaml, *.tf,
                     *.tfvars, Chart.yaml, Vagrantfile, or a directory named
                     terraform, infra, infrastructure, k8s, kubernetes, helm,
                     ansible, pulumi or cloudformation
    migration        a directory named migrations, migration, migrate or
                     alembic

  Checked last, so a path that matches a class above keeps that class
  (pyproject.toml and package.json stay dependency-manifest):

    verification-config  config of the checks that judge a change, at any
                     depth. Test runner: pytest.ini, conftest.py, tox.ini,
                     jest.config.*, vitest.config.*, playwright.config.*.
                     Lint: .eslintrc*, eslint.config.*, ruff.toml, .ruff.toml,
                     .flake8. Type check: mypy.ini, tsconfig*.json. Coverage:
                     .coveragerc, codecov.yml, .codecov.yml, .nycrc*

--adjudicate
  Reads the gate's ledger on stdin:

      {"probes": [{"id", "assumption", "phase": "pre" | "post",
                   "command", "expect", "falsified_if",
                   "result": "held" | "falsified" | null}, ...],
       "replanned": false,
       "challenge": {"independent": true,
                     "blockers": [{"id", "claim",
                                   "disposition": "open" | "amended" | "rebutted",
                                   "rebuttal": {"reason", "citation"} | null,
                                   "rechallenge": "cleared" | "standing" | null},
                                  ...]}}

  and prints {"verdict": "proceed" | "replan" | "stop", "open_blockers",
  "falsified", "test_obligations", "problems"}. `probes` (a list) and
  `replanned` (a boolean) are required; `challenge` may be absent or null
  (recorded as a problem → stop), but when present it must carry a boolean
  `independent` and a `blockers` list, and every blocker a `disposition`. A
  missing key, or any other top-level key not starting with `_`, is exit 3.
  The rules:

    * At least one probe; each needs a non-empty assumption, command, expect
      and falsified_if — a probe that names no observation able to refute it
      is not falsifiable. A `pre` probe must have run (`result` set), and at
      least one must exist: a ledger of only unrun `post` probes has tested
      nothing. Every `post` probe is a Step 3 test obligation; one that
      already carries a result is a problem (it cannot have run before the
      change) — never held, never falsified, never citable. Only a `pre`
      probe can be held or falsified.
    * A falsified probe sends the plan back to option selection once
      (`replan`) whatever the challenge, blockers or problems say — the plan
      is dead, so nothing else about it needs closing. After a replan
      (`replanned: true`) a falsified probe is a `stop`.
    * The challenge must be recorded and `independent: true`.
    * A blocker closes only two ways: `amended` with `rechallenge: cleared`, or
      `rebutted` with a reason and a citation that checks out — `path:line`
      (or `path:line-line`) naming a file under the working directory that has
      that line (resolved, so no symlinked directory leads outside it), or `probe:<id>` naming a probe whose result is `held`.
      Anything else leaves it open.
    * Count, votes and confidence are never read: a single blocker raised by
      one challenger at any confidence stops the gate until it is closed.
    * Otherwise any open blocker or problem is a `stop`.

Exit codes
  0  answered — `proceed`, `replan` and `stop` are all answers. Read
     `verdict`, never the exit status. This script never exits 1.
  2  usage error.
  3  invalid input — stdin is not a JSON object of the documented shape
     (including a missing or unknown top-level key, or a malformed `diff`).
     Fix the record and re-run; never read this as "not sensitive" or
     "proceed".
  4  cannot complete — stdin unreadable, or the `diff` range could not be
     listed. The tier is unknown: callers treat it as sensitive.

Authored at src/shared/scripts/gi-sensitive.py — do not edit installed copies;
edit the source and run ./scripts/build.sh.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

LABEL_WORDS = ("security", "cve", "vulnerability")
AUTH_STEMS = (
    "auth", "login", "logout", "signin", "signon", "passw", "passwd", "oauth",
    "session", "token", "perm", "acl", "rbac", "sso", "saml", "jwt", "crypt",
    "csrf", "otp", "mfa", "secur", "polic", "guard", "role",
    "passport", "devise", "abilit", "omniauth", "warden", "pundit", "cancan",
)
SECRET_STEMS = ("secret", "credential")
SECRET_SUFFIXES = (".pem", ".key", ".p12", ".pfx")
# File-name tables are lower case: names are compared case-insensitively, as
# a case-insensitive file system and the tools that read them resolve them.
CI_FILES = frozenset({
    ".gitlab-ci.yml", ".gitlab-ci.yaml", "jenkinsfile", "azure-pipelines.yml", "azure-pipelines.yaml",
    ".travis.yml", ".travis.yaml", "bitbucket-pipelines.yml", "bitbucket-pipelines.yaml",
    ".drone.yml", ".drone.yaml",
})
CI_DIRS = (".github/workflows/", ".github/actions/")
POLICY_FILES = frozenset({"codeowners", "security.md"})
# The legacy names stay listed while the scripts still read them as a fallback
# (issue #537): a file the gate reads is policy, whatever it is called.
SECURITY_CONFIG_FILES = frozenset({
    ".idd.yml", ".gitissue.yml", ".idd-recipe.json", ".gitissue-recipe.json",
    ".pre-commit-config.yaml", ".gitleaks.toml",
})
DEPENDENCY_FILES = frozenset({
    "package.json", "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml",
    "bun.lockb", "pyproject.toml", "setup.py", "setup.cfg", "pipfile", "pipfile.lock",
    "poetry.lock", "uv.lock", "go.mod", "go.sum", "cargo.toml", "cargo.lock", "gemfile",
    "gemfile.lock", "composer.json", "composer.lock", "pom.xml", "build.gradle",
    "build.gradle.kts", "settings.gradle", "settings.gradle.kts", "gradle.lockfile",
    "packages.config", "package.swift", "package.resolved", "podfile", "podfile.lock",
    "mix.exs", "mix.lock", "pubspec.yaml", "pubspec.lock",
})
DEPENDENCY_SUFFIXES = (".gemspec", ".csproj")
INFRA_FILES = frozenset({"dockerfile", "compose.yml", "compose.yaml", "chart.yaml", "vagrantfile"})
INFRA_SUFFIXES = (".dockerfile", ".tf", ".tfvars")
INFRA_DIRS = frozenset({
    "terraform", "infra", "infrastructure", "k8s", "kubernetes", "helm", "ansible",
    "pulumi", "cloudformation",
})
MIGRATION_DIRS = frozenset({"migrations", "migration", "migrate", "alembic"})
VERIFICATION_FILES = frozenset({
    "pytest.ini", "conftest.py", "tox.ini", "ruff.toml", ".ruff.toml", ".flake8", "mypy.ini",
    ".coveragerc", "codecov.yml", ".codecov.yml",
})
VERIFICATION_PREFIXES = (
    "jest.config.", "vitest.config.", "playwright.config.", ".eslintrc", "eslint.config.", ".nycrc",
)
# Classes that are reported in `observed` and kept out of `reasons`.
OBSERVE_ONLY = frozenset({"verification-config"})
# One side of a `diff` range: no leading `-` (an option) or `.`, no `..`.
RANGE_SIDE = re.compile(r"[A-Za-z0-9_/][A-Za-z0-9._/-]*")
# The head side is a commit, never a ref name a branch could shadow (#605).
HEAD_SIDE = re.compile(r"HEAD|[0-9a-f]{40}|[0-9a-f]{64}")
GIT_ENV = {**os.environ, "LC_ALL": "C"}  # the `ambiguous` check reads English stderr
CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
DIGIT_EDGE = re.compile(r"(?<=[A-Za-z])(?=[0-9])|(?<=[0-9])(?=[A-Za-z])")
NON_WORD = re.compile(r"[^a-z0-9]+")
LINE_CITATION = re.compile(r"^(?P<path>[^\s:]+):(?P<start>[1-9][0-9]*)(?:-(?P<end>[1-9][0-9]*))?$")
PROBE_CITATION = re.compile(r"^probe:(?P<id>\S+)$")


def _words(text: str) -> list[str]:
    """Path words: split on punctuation and digit edges, both with and without
    the camelCase split — the union, so `AuthService` yields `auth` and
    `LogIn` / `PassWord` still yield `login` / `password`."""
    words: list[str] = []
    for variant in (CAMEL.sub(" ", text), text):
        spaced = DIGIT_EDGE.sub(" ", variant)
        words.extend(w for w in NON_WORD.split(spaced.lower()) if w)
    return words


def _stem_hit(words: list[str], stems: tuple[str, ...]) -> bool:
    return any(w.startswith(stems) for w in words)


class InvalidInput(ValueError):
    """stdin is not a record of the documented shape (exit 3)."""


def path_class(raw: str) -> str | None:
    """The sensitive class of one planned path, or None."""
    # PurePosixPath drops `.` parts and repeated slashes, and `..` is resolved
    # here, so every spelling of one path is tested in the same normalised form.
    kept: list[str] = []
    for part in PurePosixPath(raw.strip().replace("\\", "/")).parts:
        if part == "..":
            if not kept:
                raise InvalidInput(f"path {raw!r} climbs above the repository root")
            kept.pop()
        elif part.strip("/"):
            kept.append(part)
    parts = tuple(kept)
    text = "/".join(parts)
    name = parts[-1] if parts else ""
    lower = text.lower()
    low_name = name.lower()
    dirs = {p.lower() for p in parts[:-1]}
    words = _words(text)
    if (
        any(f"{lower}/".startswith(d) or f"/{d}" in f"{lower}/" for d in CI_DIRS)
        or ".circleci" in {p.lower() for p in parts}
        or low_name in CI_FILES
    ):
        return "ci-workflow"
    if (
        low_name in (".env", ".envrc")
        or low_name.startswith(".env.")
        or low_name.endswith(SECRET_SUFFIXES)
        or low_name.startswith(("id_rsa", "id_ed25519"))
        or _stem_hit(words, SECRET_STEMS)
    ):
        return "secrets"
    if low_name in POLICY_FILES or lower.endswith((".github/dependabot.yml", ".github/dependabot.yaml")):
        return "access-policy"
    if low_name in SECURITY_CONFIG_FILES or "secscan" in low_name:
        return "security-config"
    if _stem_hit(words, AUTH_STEMS):
        return "auth"
    if (
        low_name in DEPENDENCY_FILES
        or low_name.endswith(DEPENDENCY_SUFFIXES)
        or (low_name.startswith("requirements") and low_name.endswith(".txt"))
    ):
        return "dependency-manifest"
    if (
        low_name in INFRA_FILES
        or low_name.startswith("dockerfile.")
        or low_name.endswith(INFRA_SUFFIXES)
        or (low_name.startswith("docker-compose") and low_name.endswith((".yml", ".yaml")))
        or dirs & INFRA_DIRS
    ):
        return "infrastructure"
    if dirs & MIGRATION_DIRS:
        return "migration"
    if (
        low_name in VERIFICATION_FILES or low_name.startswith(VERIFICATION_PREFIXES)
        or (low_name.startswith("tsconfig") and low_name.endswith(".json"))
    ):
        return "verification-config"
    return None


def _require_keys(record: dict, required: tuple[str, ...], optional: tuple[str, ...] = ()) -> None:
    """Fail closed on a missing or unknown top-level key (`_`-prefixed keys pass)."""
    missing = [k for k in required if k not in record]
    if missing:
        raise InvalidInput(f"missing required key(s): {', '.join(missing)}")
    allowed = set(required) | set(optional)
    unknown = sorted(k for k in record if k not in allowed and not str(k).startswith("_"))
    if unknown:
        raise InvalidInput(f"unknown key(s): {', '.join(unknown)}")


def _string_list(record: dict, key: str) -> list[str]:
    value = record[key]
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise InvalidInput(f"`{key}` must be a list of strings")
    return value


class Unavailable(OSError):
    """The `diff` range could not be listed (exit 4): the tier is unknown."""


def _git(*args: str) -> str:
    """Run one git command; any failure or ambiguity warning is Unavailable."""
    try:
        proc = subprocess.run(
            ["git", "-c", "core.warnAmbiguousRefs=true", "--no-replace-objects", *args],
            stdin=subprocess.DEVNULL, capture_output=True, check=False, env=GIT_ENV,
        )
    except (OSError, ValueError) as exc:
        raise Unavailable(f"cannot run git — {exc}") from exc
    if proc.returncode != 0 or b"ambiguous" in proc.stderr:
        detail = proc.stderr.decode("utf-8", errors="replace").strip().splitlines()
        raise Unavailable(f"git {args[0]} failed: {detail[-1] if detail else 'unknown'}")
    return proc.stdout.decode("utf-8", errors="surrogateescape")


def _commit(rev: str) -> str:
    return _git("rev-parse", "--verify", "--end-of-options", f"{rev}^{{commit}}").strip()


def diff_paths(rng: object) -> list[str]:
    """Every path `git diff <base>...<head>` changes; a rename lists both sides."""
    if not isinstance(rng, str):
        raise InvalidInput("`diff` must be a string <base>...<head>")
    sides = rng.split("...")
    if len(sides) != 2 or not all(RANGE_SIDE.fullmatch(s) and ".." not in s for s in sides):
        raise InvalidInput("`diff` must be <base>...<head> using only [A-Za-z0-9._/-]")
    base, head = sides
    want = base if base.startswith("refs/remotes/") else f"refs/remotes/{base}"
    full = _git("rev-parse", "--verify", "--symbolic-full-name", "--end-of-options", base).strip()
    if full != want:
        raise Unavailable(f"base {base} is {full or 'not a ref'}, not the remote-tracking {want}")
    if not HEAD_SIDE.fullmatch(head):
        raise Unavailable(f"head {head} must be HEAD or a full commit id, never a ref name")
    base_id, head_id = _commit(full), _commit(head)
    if _git("merge-base", base_id, head_id).strip() == head_id:
        raise Unavailable(f"head {head} is already contained in {base}: nothing to classify")
    out = _git("diff", "-z", "--no-renames", "--no-relative", "--ignore-submodules=none",
               "--name-only", f"{base_id}...{head_id}", "--")
    paths = [p for p in out.split("\0") if p]
    if not paths:
        raise Unavailable(f"git diff {rng} lists no path: a real change always has one")
    return paths


def classify(record: object) -> dict:
    if not isinstance(record, dict):
        raise InvalidInput("stdin must be a JSON object")
    _require_keys(record, ("labels", "paths"), ("diff",))
    labels = _string_list(record, "labels")
    paths = _string_list(record, "paths")
    changed = diff_paths(record["diff"]) if "diff" in record else []
    reasons: list[dict] = []
    observed: list[dict] = []
    for label in labels:
        if any(word in label.lower() for word in LABEL_WORDS):
            reasons.append({"source": "label", "value": label, "class": "label"})
    seen = set()
    for source, items in (("path", paths), ("diff", changed)):
        for path in items:
            if path in seen:
                continue
            seen.add(path)
            cls = path_class(path)
            if cls:
                hits = observed if cls in OBSERVE_ONLY else reasons
                hits.append({"source": source, "value": path, "class": cls})
    sensitive = bool(reasons)
    return {"sensitive": sensitive, "tier": "sensitive" if sensitive else "standard",
            "reasons": reasons, "observed": observed}


def _text(entry: dict, key: str) -> str:
    value = entry.get(key)
    return value.strip() if isinstance(value, str) else ""


def citation_holds(citation: str, held_probes: set[str], root: Path) -> bool:
    """True when the citation names a held probe or a real line of a real file."""
    probe = PROBE_CITATION.match(citation)
    if probe:
        return probe.group("id") in held_probes
    line = LINE_CITATION.match(citation)
    if not line:
        return False
    rel = PurePosixPath(line.group("path"))
    if rel.is_absolute() or ".." in rel.parts:
        return False
    target = root / rel
    try:
        # Resolve both sides: a symlinked directory inside the tree must not
        # lead the citation to a file outside it.
        real_root = Path(os.path.realpath(root))
        if target.is_symlink() or real_root not in Path(os.path.realpath(target)).parents:
            return False
        if not target.is_file():
            return False
        count = len(target.read_bytes().splitlines())
    except (OSError, ValueError):  # ValueError: a NUL or an unencodable character
        return False
    start, end = line.group("start"), line.group("end") or line.group("start")
    # Neither number has a leading zero, so one with more digits than the line
    # count is past the end; checking first keeps int() under its digit limit.
    if max(len(start), len(end)) > len(str(count)):
        return False
    return int(start) <= int(end) <= count


def adjudicate(ledger: object, root: Path) -> dict:
    if not isinstance(ledger, dict):
        raise InvalidInput("stdin must be a JSON object")
    _require_keys(ledger, ("probes", "replanned"), ("challenge",))
    probes = ledger["probes"]
    if not isinstance(probes, list) or not all(isinstance(p, dict) for p in probes):
        raise InvalidInput("`probes` must be a list of objects")
    if not isinstance(ledger["replanned"], bool):
        raise InvalidInput("`replanned` must be a boolean")
    challenge = ledger.get("challenge")
    blockers: list = []
    if challenge is not None:
        if not isinstance(challenge, dict):
            raise InvalidInput("`challenge` must be an object or null")
        missing = [k for k in ("independent", "blockers") if k not in challenge]
        if missing:
            raise InvalidInput(f"`challenge` is missing {', '.join(missing)}")
        if not isinstance(challenge["independent"], bool):
            raise InvalidInput("`challenge.independent` must be a boolean")
        blockers = challenge["blockers"]
        if not isinstance(blockers, list) or not all(isinstance(b, dict) for b in blockers):
            raise InvalidInput("`challenge.blockers` must be a list of objects")
        if not all("disposition" in b for b in blockers):
            raise InvalidInput("every blocker needs a `disposition`")

    problems: list[str] = []
    falsified: list[str] = []
    obligations: list[str] = []
    held: set[str] = set()
    if not probes:
        problems.append("no load-bearing probe recorded")
    for index, probe in enumerate(probes, 1):
        pid = _text(probe, "id") or f"#{index}"
        missing = [k for k in ("assumption", "command", "expect", "falsified_if") if not _text(probe, k)]
        if missing:
            problems.append(f"probe {pid} is not falsifiable: missing {', '.join(missing)}")
        phase = probe.get("phase")
        result = probe.get("result")
        if phase not in ("pre", "post"):
            problems.append(f"probe {pid}: phase must be pre or post")
        if result not in ("held", "falsified", None):
            problems.append(f"probe {pid}: result must be held, falsified or null")
        if phase == "post":
            # Adjudication runs at Step 2, before any change exists: a post
            # probe cannot have run, so a result on one is a malformed record —
            # never evidence (kept out of held and falsified), still an obligation.
            obligations.append(pid)
            if result is not None:
                problems.append(f"post-change probe {pid} cannot have run before the change")
        elif phase == "pre":
            if result == "falsified":
                falsified.append(pid)
            elif result == "held" and not missing:
                held.add(pid)
            elif result is None:
                problems.append(f"pre-change probe {pid} has not run")

    if probes and not any(p.get("phase") == "pre" and p.get("result") in ("held", "falsified") for p in probes):
        problems.append("no pre-change probe has run")

    if challenge is None:
        problems.append("no independent challenge recorded")
    elif challenge.get("independent") is not True:
        problems.append("challenge was not independent")

    open_blockers: list[str] = []
    for index, blocker in enumerate(blockers, 1):
        bid = _text(blocker, "id") or f"#{index}"
        disposition = blocker.get("disposition")
        closed = False
        if disposition == "amended":
            closed = blocker.get("rechallenge") == "cleared"
        elif disposition == "rebutted":
            rebuttal = blocker.get("rebuttal")
            if isinstance(rebuttal, dict) and _text(rebuttal, "reason"):
                closed = citation_holds(_text(rebuttal, "citation"), held, root)
        if not closed:
            open_blockers.append(bid)

    if falsified:
        # A falsified probe kills the plan: replan once, whatever else is open.
        verdict = "stop" if ledger["replanned"] else "replan"
    elif problems or open_blockers:
        verdict = "stop"
    else:
        verdict = "proceed"
    return {
        "verdict": verdict,
        "open_blockers": open_blockers,
        "falsified": falsified,
        "test_obligations": obligations,
        "problems": problems,
    }


def read_stdin() -> object:
    buffer = getattr(sys.stdin, "buffer", None)
    raw = buffer.read() if buffer is not None else sys.stdin.read().encode()
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise InvalidInput(f"stdin is not UTF-8 JSON: {exc}") from exc
    except RecursionError as exc:
        raise InvalidInput("stdin is JSON nested too deeply") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gi-sensitive.py",
        description=(
            "Classify a planned change as sensitive (--classify) or adjudicate "
            "the sensitive-change gate's probe/challenge ledger (--adjudicate). "
            "One JSON object on stdin, one JSON line on stdout."
        ),
        epilog=(
            "Examples: printf '%s' \"$sensitive_json\" | python3 gi-sensitive.py --classify ; "
            "printf '%s' \"$gate_ledger\" | python3 gi-sensitive.py --adjudicate"
        ),
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--classify", action="store_true",
                      help="labels + planned paths (+ optional diff range) on stdin → "
                           "{sensitive, tier, reasons, observed}")
    mode.add_argument("--adjudicate", action="store_true",
                      help="gate ledger on stdin → {verdict, open_blockers, …}")
    args = parser.parse_args(argv)
    try:
        record = read_stdin()
        result = classify(record) if args.classify else adjudicate(record, Path.cwd())
    except InvalidInput as exc:
        print(f"✗ gi-sensitive: {exc}", file=sys.stderr)
        return 3
    except OSError as exc:
        print(f"⚠ gi-sensitive: {exc}", file=sys.stderr)
        return 4
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
