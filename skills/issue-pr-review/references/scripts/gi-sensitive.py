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
  OBSERVE_ONLY, which is empty, so `observed` is `[]` and every hit —
  verification-config included — goes to `reasons` and sets the tier.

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

  Names match case-insensitively, and each path is normalised first (`.` parts
  and repeated `/` dropped, `..` resolved; a `..` above the root is exit 3),
  so `.ENV` or `.github//workflows/x.yml` gets the class of its plain
  spelling; a `dir/**` entry matches at any depth, and so does `dir` alone.

    label            a label containing `security`, `cve` or `vulnerability`,
                     case-insensitive — the labels Step 0d already honours
    ci-workflow      .github/workflows/**, .github/actions/**,
                     .gitlab-ci.yml / .yaml, .circleci/**, Jenkinsfile,
                     azure-pipelines.yml, .travis.yml,
                     bitbucket-pipelines.yml, .drone.yml (each also .yaml)
    secrets          .env / .env.* / .envrc, *.pem, *.key, *.p12, *.pfx, id_rsa*,
                     id_ed25519*, or a path word starting secret / credential
    access-policy    CODEOWNERS, SECURITY.md, .github/rulesets/**, and under
                     .github/: dependabot.yml, settings.yml (each also .yaml)
    security-config  .idd.yml, .idd-recipe.json, .idd/** (state IDD reads back),
                     their legacy names .gitissue.yml, .gitissue-recipe.json,
                     .gitissue/** (still read as a fallback, so still policy),
                     .pre-commit-config.yaml, .gitleaks.toml, .gitleaksignore,
                     or a file whose name contains `secscan`
    auth             a path word starting: auth, login, logout, signin,
                     signon, passw, passwd, oauth, session, token, perm, acl,
                     rbac, sso, saml, jwt, crypt, csrf, otp, mfa, secur,
                     polic, guard, role, passport, devise, abilit, omniauth,
                     warden, pundit, cancan

  Path words split on every non-alphanumeric character and on letter/digit
  boundaries, taken both with and without a camelCase split (AuthService →
  auth service authservice, LogIn → log in login, oauth2 → oauth 2), then
  match by prefix. That over-matches on purpose — `author`, `tokenizer`,
  `permalink`, `guardrail`, `policyholder` trigger too: the gate fails closed.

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
    migration        a directory named migrations, migration, migrate or alembic

  Checked last, so a path that matches a class above keeps that class
  (pyproject.toml and package.json stay dependency-manifest):

    verification-config  config of the checks that judge a change, at any
                     depth. Test runner: pytest.ini, conftest.py, tox.ini,
                     jest.config.*, vitest.config.*, playwright.config.*.
                     Lint: .eslintrc*, eslint.config.*, ruff.toml, .ruff.toml,
                     .flake8. Type check: mypy.ini, tsconfig*.json. Coverage:
                     .coveragerc, codecov.yml, .codecov.yml, .nycrc*

--classify --policy-ref <ref>  (issue #755)
  Adds the repository's own `risk` rules, read from the `.idd.yml` at <ref>,
  never from the working tree or the branch under review. <ref> follows the
  `diff` base's rules: the same character set (else exit 3), and `git
  rev-parse --symbolic-full-name` must print exactly `refs/remotes/<ref>` (a
  local branch is exit 4). The script resolves it to a commit id and reads
  the policy file there (`.idd.yml`, else the legacy `.gitissue.yml`, as
  gi-config.py does; a name that is not a readable file is exit 4). With no
  file there are no rules: the tier and reasons are exactly the tables'.
  The same holds, and nothing parses the file, when its text cannot hold a
  `risk` key: once its full-line comments are set aside (a line whose first
  character after spaces and tabs is `#` and that holds no quote mark), it
  has no `risk` (case-sensitive, as both YAML readers keep a key's case) and
  no backslash escape that could spell a letter or join two lines (a
  backslash before x, u, U or a line break, or at the end of the text).
  Any other file goes to the sibling `gi-config.py --ref <commit id>` (absolute
  path beside this script, `sys.executable`, no shell), which applies the
  `risk` keys of its payload (none: no rules). When gi-config exits 3 (the
  config is invalid) or 4 (it cannot read it, e.g. flow lists without
  PyYAML) and the file has no top-level `risk:` line outside a block scalar,
  there are no rules either; with one, exit 3 stays exit 3 and exit 4 stays
  exit 4. Any other failure — no gi-config.py, no JSON, a payload whose
  `config_source` is not that commit — is exit 4. The rules are validated
  again here: each glob list at most 50 entries, all areas' `paths` at most
  100 globs together, each glob 1-200 characters with no NUL, line break,
  backslash, leading `/` or `..` and naming a path (exit 3).

  A glob is normalised like a path (`.` parts and repeated `/` dropped; a
  trailing `/` names the folder and becomes `/**`), then matches the whole
  normalised path case-insensitively: `*`, `?` and `[...]` stay inside one
  directory, `**` crosses directories, and `**/` also matches none. Each glob
  is compiled once into a bit-parallel automaton: the time is linear in the
  path, whatever the glob. The rules, in order:

    1. The tables and labels above classify every path, as without the flag.
    2. A path matching `risk.sensitive_paths[i]` adds a reason
       {source, value, class: "repo-sensitive", rule: "risk.sensitive_paths[i]"}.
    3. A path matching `risk.standard_paths[i]` loses its table hit, which
       moves to `relaxed` with rule `risk.standard_paths[i]` — except a hit in
       PROTECTED_CLASSES (ci-workflow, secrets, access-policy,
       security-config, verification-config), which no rule can drop.
       Verification config under an earlier class is reported as
       verification-config, matched or not. Labels are never dropped.
    4. A path matching an area of `risk.profile.areas[j]` gives
       {…, class: "repo-profile", rule: "risk.profile.areas[j]", area, why}:
       a reason when `risk.profile_enforce` is true, else an `observed` entry
       that leaves the tier unchanged.

  Every reason then carries `rule` (`table:<class>`, `label`, or the key
  above), and the output adds `relaxed`, `policy` ({ref, oid}) and
  `break_glass_eligible`: false when any reason is a label or a path in a
  protected class, the cases no break-glass label may waive. Without the flag the
  output is exactly the four keys above, with no `rule`.

--replay --policy-ref <ref>
  Reads [{"pr": N, "labels": [...], "paths": [...]}, ...] (at most 5000) on
  stdin and enforces nothing: for each PR it prints the tier `today` (no
  policy), with the `overrides` (steps 2-3) and `enforced` (steps 2-4 with the
  profile enforced), each column's `*_rules` that moved the tier, and
  `totals` per column: `standard→sensitive`, `sensitive→standard`,
  `unchanged`. One UTF-8 JSON line: {"policy", "prs", "totals"}.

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
     (including a missing or unknown top-level key, or a malformed `diff`),
     a malformed `--policy-ref`, or an invalid `risk` policy at that ref.
     Fix the record or the policy and re-run; never read this as "not
     sensitive" or "proceed".
  4  cannot complete — stdin unreadable, the `diff` range could not be
     listed, or the `--policy-ref` policy could not be read. The tier is
     unknown: callers treat it as sensitive.

Authored at src/shared/scripts/gi-sensitive.py — do not edit installed copies;
edit the source and run ./scripts/build.sh.
"""

from __future__ import annotations

import argparse
import bisect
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
POLICY_PATHS = (".github/dependabot.yml", ".github/dependabot.yaml", ".github/settings.yml", ".github/settings.yaml")
# The legacy names stay listed while the scripts still read them as a fallback
# (issue #537): what the gate reads is policy, whatever it is called.
SECURITY_CONFIG_FILES = frozenset({
    ".idd.yml", ".gitissue.yml", ".idd-recipe.json", ".gitissue-recipe.json",
    ".pre-commit-config.yaml", ".gitleaks.toml", ".gitleaksignore",
})
STATE_DIRS = frozenset({".idd", ".gitissue"})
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
# Classes that are reported in `observed` and kept out of `reasons` (none).
OBSERVE_ONLY: frozenset[str] = frozenset()
# Classes no `risk.standard_paths` glob can drop and no break-glass label can
# waive: CI that runs on the change, secrets, the files that decide who reviews
# and merges what (`access-policy`), the config and state of these gates
# (`security-config`: `.idd.yml`, the recipe, `.idd/`, the secret-scan config),
# and the config of the checks CI runs (`verification-config`: a change must
# not pass by weakening the tests, lint or coverage that judge it). The repo's
# config must never be able to unlock its own gate.
PROTECTED_CLASSES = frozenset({
    "ci-workflow", "secrets", "access-policy", "security-config", "verification-config",
})
# The `risk` policy's limits; gi-config.py refuses the same shapes (exit 3).
RISK_MAX_ENTRIES = 50
RISK_MAX_GLOB = 200
RISK_MAX_AREA_GLOBS = 100  # every area's `paths` together
# Breaks other than \n that a reader may split on, refused in profile text
# (gi-config.py's `_TEXT_BREAKS`): every line of it is indented on \n alone.
TEXT_BREAKS = "\0\r\x85\u2028\u2029"
GLOB_MEMO = 512  # transitions one compiled glob remembers
# The policy file names gi-config.py --ref reads, in order (issue #537).
POLICY_FILES_AT_REF = (".idd.yml", ".gitissue.yml")
# A top-level `risk` key: when gi-config.py exits 3 or 4, only a file with
# one may hold rules (_risk_config).
RISK_KEY_LINE = re.compile(r"""^(?:risk|"risk"|'risk')[ \t]*:(?:[ \t]|$)""")
# A line that opens a block scalar (`key: |`, `- >-`): the lines indented
# under it are text, never keys.
BLOCK_SCALAR = re.compile(r"(?:^---|[:-])[ \t]+[|>][1-9+-]{0,2}[ \t]*(?:#.*)?$")
# A backslash escape that could spell a letter (\x, \u, \U) or join two lines
# (a backslash before any break str.splitlines knows, or at the end of the
# text): a quoted key holding one may read `risk` with no `risk` in the text.
RISK_ESCAPE = re.compile(r"\\(?:[xuU]|[\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029]|\Z)")
REPLAY_MAX_PRS = 5000
CONFIG_TIMEOUT_S = 120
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


def _parts(raw: str) -> tuple[str, ...]:
    """The normalised parts of one path, the form every rule is tested on."""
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
    return tuple(kept)


def path_class(raw: str) -> str | None:
    """The sensitive class of one planned path, or None."""
    parts = _parts(raw)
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
    if low_name in POLICY_FILES or lower.endswith(POLICY_PATHS) or "/.github/rulesets/" in f"/{lower}/":
        return "access-policy"
    if low_name in SECURITY_CONFIG_FILES or "secscan" in low_name or STATE_DIRS & {p.lower() for p in parts}:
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
    if _verification(low_name):
        return "verification-config"
    return None


def _verification(low_name: str) -> bool:
    """Verification config by name. path_class tests it last, so under an auth,
    infra or migration name it reports that class; classify_with_policy asks
    here too, so the file stays protected and is named verification-config."""
    return (
        low_name in VERIFICATION_FILES or low_name.startswith(VERIFICATION_PREFIXES)
        or (low_name.startswith("tsconfig") and low_name.endswith(".json"))
    )


def normalise_glob(glob: str) -> str:
    """One `risk` glob in the form paths are tested in (see `_parts`).

    `.` parts and repeated `/` are dropped, and a trailing `/` names the folder,
    so it becomes `/**`: `./src//billing/` is `src/billing/**`. A backslash, a
    `..` part or a glob naming no path (`.`, `./.`, spaces) is refused (exit
    3) rather than left to match nothing; gi-config.py's `_glob_problem`
    refuses the same globs by the same rule.
    """
    if "\\" in glob:
        raise InvalidInput(f"glob {glob!r} holds a backslash: use / between directories")
    parts = [p for p in glob.strip().split("/") if p not in ("", ".")]
    if ".." in parts:
        raise InvalidInput(f"glob {glob!r} holds a .. part")
    if not parts and not glob.strip().endswith("/"):
        raise InvalidInput(f"glob {glob!r} names no path")
    if glob.strip().endswith("/"):
        parts.append("**")
    return "/".join(parts)


class Glob:
    """One compiled path glob: a bit-parallel automaton, built once.

    Bit k of a state is set when the first k tokens matched; a `**/` token at
    k also owns bit `n + 1 + k` (inside its directories). Each path character
    costs a fixed number of integer operations, whatever the glob holds, and a
    `[...]` class is kept as (lo, hi) code-point ranges, never expanded.
    """

    __slots__ = ("n", "off", "eps", "star", "any", "dirs", "inner", "accept",
                 "start", "lits", "one", "bounds", "spans", "memo")

    def __init__(self, tokens: tuple[tuple, ...]) -> None:
        self.n = n = len(tokens)
        self.off = n + 1
        bits = {kind: 0 for kind in ("star", "any", "dirs", "one")}
        self.lits: dict[str, int] = {}
        classes: list[tuple[int, tuple[tuple[int, int], ...], bool]] = []
        for k, token in enumerate(tokens):
            if token[0] == "lit":
                self.lits[token[1]] = self.lits.get(token[1], 0) | 1 << k
            elif token[0] == "class":
                classes.append((1 << k, token[1], token[2]))
            else:
                bits[token[0]] |= 1 << k
        self.star, self.any, self.dirs, self.one = bits["star"], bits["any"], bits["dirs"], bits["one"]
        self.eps = self.star | self.any | self.dirs
        self.inner = self.dirs << self.off
        self.accept = 1 << n
        # Code points between two range ends behave alike for every class:
        # `spans[i]` holds the class bits for the points in bucket i.
        self.bounds = sorted({end for _, ranges, _ in classes for lo, hi in ranges for end in (lo, hi + 1)})
        self.spans = []
        for point in [0, *self.bounds]:
            mask = 0
            for bit, ranges, negate in classes:
                if any(lo <= point <= hi for lo, hi in ranges) != negate:
                    mask |= bit
            self.spans.append(mask)
        self.memo: dict[tuple[int, int, bool], int] = {}
        self.start = self._close(1)

    def _close(self, state: int) -> int:
        while True:
            grown = state | ((state & self.eps) << 1)
            if grown == state:
                return state
            state = grown

    def _step(self, state: int, advance: int, slash: bool) -> int:
        pos = state & ((1 << self.off) - 1)
        after = ((pos & advance) << 1) | (pos & self.any)
        if not slash:
            after |= pos & self.star
        inside = ((pos & self.dirs) << self.off) | (state & self.inner)
        after |= inside
        if slash:  # a `/` may end a `**/`
            after |= (inside >> self.off) << 1
        return self._close(after)

    def match(self, path: str) -> bool:
        state = self.start
        memo = self.memo
        for char in path.lower():
            slash = char == "/"
            advance = self.lits.get(char, 0)
            if not slash:
                advance |= self.one | self.spans[bisect.bisect_right(self.bounds, ord(char))]
            key = (state, advance, slash)
            after = memo.get(key)
            if after is None:
                after = self._step(state, advance, slash)
                if len(memo) < GLOB_MEMO:
                    memo[key] = after
            if not after:
                return False
            state = after
        return bool(state & self.accept)


def compile_glob(glob: str) -> Glob:
    """One path glob, compiled once and matched case-insensitively by glob_match.

    `*` and `?` and a `[...]` class never cross `/`; `**` crosses it, and `**/`
    at the start or after a `/` also matches no directory at all.
    """
    tokens: list[tuple] = []
    text = glob.lower()
    i, n = 0, len(text)
    while i < n:
        char = text[i]
        if char == "*":
            j = i
            while j < n and text[j] == "*":
                j += 1
            if j - i == 1:
                tokens.append(("star",))
            elif j < n and text[j] == "/" and (i == 0 or text[i - 1] == "/"):
                tokens.append(("dirs",))
                j += 1
            else:
                tokens.append(("any",))
            i = j
        elif char == "?":
            tokens.append(("one",))
            i += 1
        elif char == "[":
            j = i + 1
            if j < n and text[j] == "!":
                j += 1
            if j < n and text[j] == "]":
                j += 1
            while j < n and text[j] != "]":
                j += 1
            if j >= n:  # no closing bracket: a literal `[`
                tokens.append(("lit", char))
                i += 1
                continue
            body = text[i + 1:j]
            negate = body.startswith("!")
            body = body[1:] if negate else body
            ranges: list[tuple[int, int]] = []
            k = 0
            while k < len(body):
                if k + 2 < len(body) and body[k + 1] == "-":
                    ranges.append((ord(body[k]), ord(body[k + 2])))
                    k += 3
                else:
                    ranges.append((ord(body[k]), ord(body[k])))
                    k += 1
            tokens.append(("class", tuple(ranges), negate))
            i = j + 1
        else:
            tokens.append(("lit", char))
            i += 1
    return Glob(tuple(tokens))


def glob_match(glob: Glob, path: str) -> bool:
    """True when the compiled glob matches the whole normalised path.

    Never a backtracking regex: the time is linear in the path, whatever the
    glob.
    """
    return glob.match(path)


def _glob_list(value: object, where: str) -> list[Glob]:
    """Validate, normalise and compile one list of `risk` globs; a bad one is exit 3."""
    if not isinstance(value, list):
        raise InvalidInput(f"{where} must be a list of path globs")
    if len(value) > RISK_MAX_ENTRIES:
        raise InvalidInput(f"{where} holds {len(value)} entries (at most {RISK_MAX_ENTRIES})")
    compiled = []
    for position, glob in enumerate(value):
        if (
            not isinstance(glob, str) or not glob or len(glob) > RISK_MAX_GLOB
            or any(c in glob for c in "\0\n\r") or glob.startswith("/") or ".." in glob
        ):
            raise InvalidInput(
                f"{where}[{position}] must be a relative glob of 1-{RISK_MAX_GLOB} "
                "characters with no NUL, line break, leading / or .."
            )
        compiled.append(compile_glob(normalise_glob(glob)))  # refuses a backslash
    return compiled


def risk_rules(config: dict) -> dict:
    """The `risk` keys of a gi-config payload, validated and compiled."""
    areas = config.get("risk.profile.areas", [])
    if not isinstance(areas, list) or len(areas) > RISK_MAX_ENTRIES:
        raise InvalidInput(f"risk.profile.areas must be a list of at most {RISK_MAX_ENTRIES} areas")
    total = sum(len(area["paths"]) for area in areas if isinstance(area, dict) and isinstance(area.get("paths"), list))
    if total > RISK_MAX_AREA_GLOBS:
        raise InvalidInput(
            f"risk.profile.areas hold {total} path globs in all (at most {RISK_MAX_AREA_GLOBS})"
        )
    compiled_areas = []
    for j, area in enumerate(areas):
        where = f"risk.profile.areas[{j}]"
        if not isinstance(area, dict) or not set(area) <= {"name", "paths", "why"}:
            raise InvalidInput(f"{where} must be a mapping of name, paths and why")
        name, why = area.get("name"), area.get("why", "")
        if not isinstance(name, str) or not name or not isinstance(why, str):
            raise InvalidInput(f"{where} needs a non-empty name, and why must be a string")
        if any(c in why for c in TEXT_BREAKS):
            raise InvalidInput(f"{where}.why holds a NUL or a line break other than \\n")
        globs = _glob_list(area.get("paths"), f"{where}.paths")
        if not globs:
            raise InvalidInput(f"{where}.paths must not be empty")
        compiled_areas.append({"name": name, "why": why, "globs": globs})
    enforce = config.get("risk.profile_enforce", False)
    if not isinstance(enforce, bool):
        raise InvalidInput("risk.profile_enforce must be true or false")
    return {
        "sensitive": _glob_list(config.get("risk.sensitive_paths", []), "risk.sensitive_paths"),
        "standard": _glob_list(config.get("risk.standard_paths", []), "risk.standard_paths"),
        "areas": compiled_areas,
        "enforce": enforce,
    }


def _risk_config(oid: str, ref: str, text: str) -> dict:
    """The merged config at commit `oid`, from the sibling gi-config.py --ref.

    load_policy calls it only for a policy file whose `text` may hold a
    `risk` key. When gi-config refuses (exit 3) or cannot read (exit 4) one
    whose `text` has no top-level `risk` key, there are no rules: `{}`.
    """
    script = Path(__file__).resolve().parent / "gi-config.py"
    if not script.is_file():
        raise Unavailable(f"no gi-config.py beside this script ({script})")
    try:
        proc = subprocess.run(
            [sys.executable, str(script), "--ref", oid],
            stdin=subprocess.DEVNULL, capture_output=True, check=False,
            env=GIT_ENV, timeout=CONFIG_TIMEOUT_S,
        )
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise Unavailable(f"cannot run gi-config.py — {exc}") from exc
    detail = proc.stderr.decode("utf-8", errors="replace").strip().splitlines()
    last = detail[-1] if detail else "no detail"
    if proc.returncode in (3, 4) and not declares_risk(text):
        return {}
    if proc.returncode == 3:
        # The whole config at the ref is validated, so the bad key may sit
        # outside `risk`: name gi-config's own reason, never "risk policy".
        raise InvalidInput(f"gi-config.py --ref {ref} refused the config there (exit 3): {last}")
    if proc.returncode != 0:
        raise Unavailable(f"gi-config.py --ref {ref} exited {proc.returncode}: {last}")
    try:
        payload = json.loads(proc.stdout.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise Unavailable(f"gi-config.py printed no JSON payload — {exc}") from exc
    if (
        not isinstance(payload, dict) or not isinstance(payload.get("config"), dict)
        or payload.get("config_source") != f"ref:{oid}"
    ):
        raise Unavailable(f"gi-config.py did not report the config at {oid}")
    return payload["config"]


def _policy_text(oid: str) -> str | None:
    """The policy file at commit `oid` (`.idd.yml`, else the legacy name), or None.

    Read the way gi-config.py --ref reads it: a name that exists but is not a
    readable blob is Unavailable, never "no file".
    """
    listing = _git("ls-tree", "--full-tree", "-z", oid, "--", *POLICY_FILES_AT_REF)
    entries = {}
    for entry in listing.split("\0"):
        if entry:
            meta, _, name = entry.partition("\t")
            entries[name] = meta.split()
    for name in POLICY_FILES_AT_REF:
        if name in entries:
            meta = entries[name]
            if len(meta) != 3 or meta[1] != "blob":
                raise Unavailable(f"{name} at {oid} is not a readable file")
            return _git("cat-file", "blob", meta[2])
    return None


def declares_risk(text: str) -> bool:
    """True when the YAML text has a top-level `risk` key (a block scalar's
    text never counts). Only then can the file hold `risk` rules."""
    opener: int | None = None  # indent of the line that opened a block scalar
    for line in text.lstrip("\ufeff").splitlines():
        indent = len(line) - len(line.lstrip(" "))
        if line.startswith(("---", "...")):
            opener = None
        elif opener is not None:
            if not line.strip() or indent > opener:
                continue
            opener = None
        if RISK_KEY_LINE.match(line):
            return True
        if not line.lstrip().startswith("#") and BLOCK_SCALAR.search(line):
            opener = -1 if line.startswith("---") else indent
    return False


def may_declare_risk(text: str) -> bool:
    """False only when no reading of `text` can give a `risk` key: the file
    then holds no rules and need not be parsed.

    Full-line comments are set aside first: a line whose first character
    after spaces and tabs is `#`, unless it holds a quote mark (inside a
    quoted scalar spanning lines, such a line is text, and the scalar may
    close there before a `risk` key on the same line). What is left must
    hold no `risk` and no RISK_ESCAPE. Any doubt answers True: a wrong True
    costs one gi-config run, a wrong False would drop real rules.
    """
    kept = "".join(
        line for line in text.splitlines(keepends=True)
        if not line.lstrip(" \t").startswith("#") or "'" in line or '"' in line
    )
    return "risk" in kept or RISK_ESCAPE.search(kept) is not None


NO_RULES = {"sensitive": [], "standard": [], "areas": [], "enforce": False}


def load_policy(ref: object) -> dict:
    """Resolve `--policy-ref` exactly like a `diff` base, then read its `risk` rules.

    With no policy file, or one whose text cannot hold a `risk` key
    (may_declare_risk), there are no rules and gi-config.py never runs.
    Otherwise gi-config.py reads it and its `risk` keys apply; only when
    gi-config exits 3 or 4 does the text decide: no top-level `risk` key → no
    rules and the tables' tier (a config the no-PyYAML parser cannot read must
    not make every tier unknown).
    """
    if not isinstance(ref, str) or not RANGE_SIDE.fullmatch(ref) or ".." in ref:
        raise InvalidInput("--policy-ref must be a remote-tracking ref using only [A-Za-z0-9._/-]")
    want = ref if ref.startswith("refs/remotes/") else f"refs/remotes/{ref}"
    full = _git("rev-parse", "--verify", "--symbolic-full-name", "--end-of-options", ref).strip()
    if full != want:
        raise Unavailable(f"policy ref {ref} is {full or 'not a ref'}, not the remote-tracking {want}")
    oid = _commit(full)
    text = _policy_text(oid)
    if text is None or not may_declare_risk(text):
        return {"ref": ref, "oid": oid, "rules": NO_RULES}
    return {"ref": ref, "oid": oid, "rules": risk_rules(_risk_config(oid, ref, text))}


def _first(globs: list[Glob], text: str) -> int | None:
    return next((i for i, tokens in enumerate(globs) if glob_match(tokens, text)), None)


def classify_with_policy(labels: list[str], items: list[tuple[str, str]], policy: dict,
                         enforce: bool | None = None) -> dict:
    """The tier with the repo's `risk` rules applied on top of the tables."""
    rules = policy["rules"]
    enforce = rules["enforce"] if enforce is None else enforce
    reasons: list[dict] = []
    observed: list[dict] = []
    relaxed: list[dict] = []
    locked = False  # a reason no break-glass label may waive
    for label in labels:
        if any(word in label.lower() for word in LABEL_WORDS):
            reasons.append({"source": "label", "value": label, "class": "label", "rule": "label"})
    seen = set()
    for source, path in items:
        if path in seen:
            continue
        seen.add(path)
        cls = path_class(path)
        text = "/".join(_parts(path))
        if cls:
            hit = {"source": source, "value": path, "class": cls, "rule": f"table:{cls}"}
            index = _first(rules["standard"], text)
            protected = cls in PROTECTED_CLASSES or _verification(text.rsplit("/", 1)[-1].lower())
            if index is not None and not protected:
                relaxed.append({**hit, "rule": f"risk.standard_paths[{index}]"})
            elif protected and cls not in PROTECTED_CLASSES:
                reasons.append({**hit, "class": "verification-config", "rule": "table:verification-config"})
            else:
                (observed if cls in OBSERVE_ONLY else reasons).append(hit)
            locked = locked or (protected and cls not in OBSERVE_ONLY)
        index = _first(rules["sensitive"], text)
        if index is not None:
            reasons.append({"source": source, "value": path, "class": "repo-sensitive",
                            "rule": f"risk.sensitive_paths[{index}]"})
        for j, area in enumerate(rules["areas"]):
            if _first(area["globs"], text) is not None:
                hit = {"source": source, "value": path, "class": "repo-profile",
                       "rule": f"risk.profile.areas[{j}]", "area": area["name"], "why": area["why"]}
                (reasons if enforce else observed).append(hit)
    sensitive = bool(reasons)
    return {
        "sensitive": sensitive, "tier": "sensitive" if sensitive else "standard",
        "reasons": reasons, "observed": observed, "relaxed": relaxed,
        "policy": {"ref": policy["ref"], "oid": policy["oid"]},
        "break_glass_eligible": not locked and not any(r["source"] == "label" for r in reasons),
    }


def _deciding_rules(today: str, result: dict) -> list[str]:
    """The rules that moved one PR's tier away from today's, else []."""
    if result["tier"] == today:
        return []
    if result["tier"] == "standard":
        return sorted({r["rule"] for r in result["relaxed"]})
    return sorted({r["rule"] for r in result["reasons"] if r["class"] in ("repo-sensitive", "repo-profile")})


def replay(record: object, policy: dict) -> dict:
    """Each past PR's tier today, with overrides, and with the profile enforced."""
    if not isinstance(record, list) or len(record) > REPLAY_MAX_PRS:
        raise InvalidInput(f"stdin must be a JSON array of at most {REPLAY_MAX_PRS} PRs")
    columns = ("overrides", "enforced")
    totals = {c: {"standard→sensitive": 0, "sensitive→standard": 0, "unchanged": 0} for c in columns}
    rows = []
    for entry in record:
        if not isinstance(entry, dict):
            raise InvalidInput("every replay entry must be a JSON object")
        _require_keys(entry, ("pr", "labels", "paths"))
        number = entry["pr"]
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            raise InvalidInput("`pr` must be a positive integer")
        labels = _string_list(entry, "labels")
        items = [("path", p) for p in _string_list(entry, "paths")]
        today = classify({"labels": labels, "paths": [p for _, p in items]})["tier"]
        row = {"pr": number, "today": today}
        for column, enforce in zip(columns, (False, True)):
            result = classify_with_policy(labels, items, policy, enforce=enforce)
            row[column] = result["tier"]
            row[f"{column}_rules"] = _deciding_rules(today, result)
            move = "unchanged" if result["tier"] == today else f"{today}→{result['tier']}"
            totals[column][move] += 1
        rows.append(row)
    return {"policy": {"ref": policy["ref"], "oid": policy["oid"]}, "prs": rows, "totals": totals}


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


def classify(record: object, policy: dict | None = None) -> dict:
    if not isinstance(record, dict):
        raise InvalidInput("stdin must be a JSON object")
    _require_keys(record, ("labels", "paths"), ("diff",))
    labels = _string_list(record, "labels")
    paths = _string_list(record, "paths")
    changed = diff_paths(record["diff"]) if "diff" in record else []
    if policy is not None:
        items = [("path", p) for p in paths] + [("diff", p) for p in changed]
        return classify_with_policy(labels, items, policy)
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
    mode.add_argument("--replay", action="store_true",
                      help="[{pr, labels, paths}, …] on stdin → each PR's tier today, with "
                           "overrides and with the profile enforced, plus totals; needs --policy-ref")
    parser.add_argument("--policy-ref", metavar="REF", default=None,
                        help="with --classify or --replay: apply the risk.* rules of the .idd.yml "
                             "at this remote-tracking ref (the default branch, never the PR)")
    args = parser.parse_args(argv)
    if args.policy_ref is not None and args.adjudicate:
        parser.error("--policy-ref applies to --classify and --replay only")
    if args.replay and args.policy_ref is None:
        parser.error("--replay needs --policy-ref")
    try:
        record = read_stdin()
        if args.adjudicate:
            result = adjudicate(record, Path.cwd())
        else:
            policy = load_policy(args.policy_ref) if args.policy_ref is not None else None
            result = replay(record, policy) if args.replay else classify(record, policy)
    except InvalidInput as exc:
        print(f"✗ gi-sensitive: {exc}", file=sys.stderr)
        return 3
    except OSError as exc:
        print(f"⚠ gi-sensitive: {exc}", file=sys.stderr)
        return 4
    if args.replay:
        sys.stdout.buffer.write((json.dumps(result, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8"))
        sys.stdout.flush()
        return 0
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
