#!/usr/bin/env python3
"""Detect a repository's language, framework, test runner, and size.

`/init-idd` decides four things by looking at the filesystem: which marker
files exist, which dependency names appear in them, and how many files are
tracked. That is lookup, not reasoning — and doing it with an agent means
reading `package.json`, `pyproject.toml`, `go.mod` and friends into a context
window to answer a question a table already answers. This script runs the
table; the model keeps the part the table cannot do, which is deciding what to
write into `.idd.yml` when nothing in the table matched.

An unmatched field comes back `null` and is listed in `unresolved`, so the
caller knows exactly which fields to fall back to prose for. A `null` language
is a real answer ("no marker file is present"), not a failure — the script
never guesses to avoid an empty field.

Output on stdout, one JSON object:

    {"language": "TypeScript", "language_source": "package.json",
     "framework": "Next.js", "framework_source": "package.json",
     "test_runner": "Jest", "test_runner_source": "jest.config.js",
     "repo_size": "medium", "file_count": 412,
     "file_count_source": "git ls-files", "issue_templates": 3,
     "derived": {"auto_test": true, "test_timeout": 300,
                 "stale_threshold_days": 14},
     "unresolved": [],
     "recipe": {"default_branch": "origin/main", "on_base": null,
                "entry_points": [{"kind": "server", "name": "npm-start",
                                  "source": "package.json"}],
                "starter": {...}, "skip": null}}

`recipe` drafts a starter verification recipe (the `.idd-recipe.json` shape
`gi-recipe.py` validates) with one smoke capability per entry point found at
the repository root: a `package.json` `bin` or `start` script, a
`pyproject.toml` `[project.scripts]` entry, `manage.py`, `main.go` or
`cmd/<name>/main.go`, and a Cargo `src/main.rs` or `[[bin]]`. A recipe has
one launch, so at most one server is listed (`manage.py` before
`npm start`); without one the launch is a stand-in loopback server. Only the
root counts: a fixture or example app nested deeper is not this repo's entry
point. `starter` is null, and `skip` says why, when git knows no
`origin/HEAD`, `origin/main` or `origin/master` (`no_default_branch`), that
ref already carries `.idd-recipe.json` or the legacy `.gitissue-recipe.json`
(`recipe_on_base`), or no entry point was found (`no_entry_point`). The
script prints the starter; it never writes it.

`file_count_source` is reported rather than assumed. The count prefers
`git ls-files`; when git cannot answer, the script walks the tree instead and
*says so*, because a tracked-file count and a filesystem count are different
measurements and a caller reading one as the other would be misled.

No untrusted value is ever passed to this script: it reads the repository
itself. Dependency files are attacker-controlled on a fork or a pull request
branch, so their contents are matched as data and never interpolated anywhere.

Exit codes
  0  detected — including the all-`null` case, which is a real answer
  2  usage error
  3  invalid input — `--root` is not a directory, or `--rules` is not a JSON
     object of the documented shape (stderr: `✗ gi-stack-detect: …`). Stop.
  4  cannot complete — the repository could not be read at all (stderr:
     `⚠ gi-stack-detect: …`). Degrade to the prose detection tables.

Authored at src/shared/scripts/gi-stack-detect.py — do not edit installed
copies; edit the source and run ./scripts/build.sh.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys

try:
    import tomllib
except ImportError:  # Python < 3.11: pyproject and Cargo entry points go undetected
    tomllib = None

# Directories excluded from the file count, per the init-idd spec.
EXCLUDED_DIRS = (
    ".git",
    "node_modules",
    "vendor",
    "__pycache__",
    ".venv",
    "venv",
    "dist",
    "build",
    ".next",
    "target",
)

# Marker file (or glob) → language, in priority order. The first match at the
# shallowest depth wins; `package.json` is refined to TypeScript below.
LANGUAGE_MARKERS = [
    ("package.json", "JavaScript"),
    ("requirements.txt", "Python"),
    ("pyproject.toml", "Python"),
    ("setup.py", "Python"),
    ("Pipfile", "Python"),
    ("go.mod", "Go"),
    ("Cargo.toml", "Rust"),
    ("pom.xml", "Java"),
    ("build.gradle", "Java"),
    ("build.gradle.kts", "Java"),
    ("Gemfile", "Ruby"),
    ("*.csproj", "C#"),
    ("*.sln", "C#"),
]

# Files whose text is searched for framework dependency names.
DEPENDENCY_FILES = (
    "package.json",
    "requirements.txt",
    "pyproject.toml",
    "Pipfile",
    "Gemfile",
    "go.mod",
    "Cargo.toml",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
)

# Dependency name → framework. Order matters: the more specific package wins,
# so `next` is tested before `react`, which every Next.js project also carries.
FRAMEWORK_MARKERS = [
    ("next", "Next.js"),
    ("nuxt", "Nuxt.js"),
    ("@angular/core", "Angular"),
    ("angular", "Angular"),
    ("react-dom", "React"),
    ("react", "React"),
    ("vue", "Vue.js"),
    ("express", "Express"),
    ("fastify", "Fastify"),
    ("django", "Django"),
    ("fastapi", "FastAPI"),
    ("flask", "Flask"),
    ("railties", "Rails"),
    ("rails", "Rails"),
    ("spring-boot", "Spring"),
    ("spring-core", "Spring"),
    ("gin-gonic/gin", "Gin"),
    ("actix-web", "Actix"),
    ("Microsoft.AspNetCore", "ASP.NET"),
    ("ASP.NET", "ASP.NET"),
]

# (kind, pattern, test runner), tried in order — the more specific marker first.
#   `file`         a tracked path matching a glob exists
#   `content`      a substring appears inside a named file
#   `content-any`  a substring appears in any file matching a glob (bounded)
TEST_RUNNER_MARKERS = [
    ("file", "jest.config.*", "Jest"),
    ("content", "package.json::\"jest\"", "Jest"),
    ("file", "vitest.config.*", "Vitest"),
    ("content", "package.json::\"vitest\"", "Vitest"),
    ("file", ".mocharc.*", "Mocha"),
    ("content", "package.json::\"mocha\"", "Mocha"),
    ("file", "karma.conf.js", "Karma"),
    ("file", "pytest.ini", "pytest"),
    ("file", "conftest.py", "pytest"),
    ("content", "pyproject.toml::[tool.pytest", "pytest"),
    ("content", "setup.cfg::[tool:pytest", "pytest"),
    ("content-any", "test_*.py::import unittest", "unittest"),
    ("file", "*_test.go", "Go test"),
    ("content-any", "*.rs::#[cfg(test)]", "Cargo test"),
    ("file", "src/test/*", "JUnit"),
    ("content", "Gemfile::rspec", "RSpec"),
]

# How many files a `content-any` marker may open before giving up. A bound is
# the difference between a detection pass and an unbounded scan of a monorepo.
MAX_CONTENT_ANY_FILES = 40

SIZE_BANDS = [(100, "small"), (1000, "medium")]
TEST_TIMEOUTS = {"small": 60, "medium": 300, "large": 600}
STALE_THRESHOLDS = {"small": 7, "medium": 14, "large": 30}

# Bounds the content reads so a pathological repository cannot hang the scan.
MAX_READ_BYTES = 512 * 1024


# Starter-recipe drafting. Manifest values are attacker-controlled on a fork,
# so a name or path reaches the starter only when it matches these: no
# whitespace, no quoting, no leading `-` that a command would read as a flag.
# Apply them with fullmatch: `$` under match would accept a trailing newline.
ENTRY_NAME_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,99}")
ENTRY_PATH_RE = re.compile(r"[A-Za-z0-9_.][A-Za-z0-9@/._-]{0,99}")
CAPABILITY_NAME_MAX = 40  # gi-recipe.py's NAME_RE length limit
MAX_ENTRY_POINTS = 20
GIT_TIMEOUT_S = 10
RECIPE_FILES = (".idd-recipe.json", ".gitissue-recipe.json")
STARTER_NOTE = (
    "Starter printed by /init-idd. Review and edit it, then commit it to the "
    "default branch as .idd-recipe.json: the skills read it from there only. "
    "auto is empty, so only interactive runs offer it."
)
STANDIN_NOTE = (
    " No server was detected: the launch is a stand-in loopback server, so "
    "replace it if the app has one."
)


class InvalidInput(Exception):
    """Caller-supplied arguments are unusable — exit 3."""


class Unavailable(Exception):
    """The repository could not be read — exit 4, caller degrades."""


def list_files(root: str) -> tuple[list[str], str]:
    """Repository-relative paths, and which method produced them.

    `git ls-files` is preferred because it already honours `.gitignore`. When
    git cannot answer, the tree is walked instead — and the returned source
    string says so, so the difference is visible in the output rather than
    silently folded into one number.
    """
    try:
        proc = subprocess.run(
            ["git", "-C", root, "ls-files", "-z"],
            capture_output=True,
            check=False,
        )
        if proc.returncode == 0:
            names = [
                os.fsdecode(chunk)
                for chunk in proc.stdout.split(b"\0")
                if chunk
            ]
            return names, "git ls-files"
    except (FileNotFoundError, OSError):
        pass

    names = []

    def refuse(exc: OSError) -> None:
        """Turn a walk error into a failure instead of into a smaller number.

        `os.walk` swallows every `OSError` by default, and `os.path.isdir`
        succeeds on a `chmod 000` directory, so the old guard let an unreadable
        root return exit 0 with `file_count: 0` — which `/init-idd` reads
        as a confident `repo_size: small`. A directory this scan could not read
        is not a directory with nothing in it, and there is no way to tell the
        two apart from the count. Raising here makes the whole class
        unreachable: *any* unreadable directory ends the walk as exit 4, at the
        root or three levels down, because a partial walk fabricates a size
        just as confidently as an empty one does.
        """
        raise exc

    try:
        for base, dirs, files in os.walk(root, onerror=refuse):
            dirs[:] = sorted(d for d in dirs if d not in EXCLUDED_DIRS)
            for name in sorted(files):
                rel = os.path.relpath(os.path.join(base, name), root)
                names.append(rel.replace(os.sep, "/"))
    except OSError as exc:
        raise Unavailable(f"cannot walk {root} — {exc}") from exc
    if not os.path.isdir(root):
        raise Unavailable(f"cannot read {root}")
    return names, "filesystem walk"


def read_file(root: str, rel: str) -> str:
    try:
        with open(os.path.join(root, rel), encoding="utf-8", errors="replace") as handle:
            return handle.read(MAX_READ_BYTES)
    except OSError:
        return ""


def depth(path: str) -> int:
    return path.count("/")


def match_paths(files: list[str], pattern: str) -> list[str]:
    """Tracked paths matching a glob, at the repo root or anywhere below it."""
    hits = [f for f in files if fnmatch.fnmatch(f, pattern) or fnmatch.fnmatch(os.path.basename(f), pattern)]
    return sorted(hits, key=lambda f: (depth(f), f))


# `fnmatch` treats only these three as special; a pattern without them matches
# by equality, which an index can answer without touching the file list.
GLOB_METACHARACTERS = ("*", "?", "[")


class RepoIndex:
    """One repository scan, with each glob resolved once and each file read once.

    Detection asks 39 questions of the same file list — 13 language markers, 10
    dependency files, 16 test-runner markers — and `match_paths` answers each by
    walking every tracked path twice through `fnmatch` and then sorting. That is
    O(files x patterns): 174k pattern evaluations on a 3000-file repository, a
    third of them re-asking a question already answered (`package.json` alone is
    globbed five times, and read five times after that).

    Two memos remove the repetition. Repeated globs are answered from a dict,
    and repeated reads return the text already decoded. Most markers are literal
    filenames, so those are resolved through a name index built once instead of
    a scan per pattern; genuine globs still fall through to `match_paths`.

    Nothing here is derived from the marker tables: the index answers whatever
    pattern it is handed, so a `--rules` override that replaces a table outright
    is resolved exactly like a built-in one.

    Both memos trade memory for the repeats they remove, and hold it for the
    process. The reads are bounded by what the markers can open — the two
    `content-any` budgets plus the dependency files — times `MAX_READ_BYTES`;
    the name index holds about two entries per tracked path. A detection pass
    is one short-lived process, so the peak is transient, but it is a peak the
    transient reads it replaces did not have.
    """

    def __init__(self, root: str, files: list[str]) -> None:
        self.root = root
        self.files = files
        self._names: dict[str, list[str]] | None = None
        self._hits: dict[str, list[str]] = {}
        self._texts: dict[str, str] = {}

    def _name_index(self) -> dict[str, list[str]]:
        """Every tracked path under its own name and its basename, in file order."""
        if self._names is None:
            names: dict[str, list[str]] = {}
            for path in self.files:
                # A set: a root-level file, whose path *is* its basename, must
                # be listed once — `match_paths` ors the two tests, not sums.
                for key in {
                    os.path.normcase(path),
                    os.path.normcase(os.path.basename(path)),
                }:
                    names.setdefault(key, []).append(path)
            self._names = names
        return self._names

    def match(self, pattern: str) -> list[str]:
        """`match_paths(self.files, pattern)`, computed at most once per pattern."""
        hits = self._hits.get(pattern)
        if hits is None:
            if any(char in pattern for char in GLOB_METACHARACTERS):
                hits = match_paths(self.files, pattern)
            else:
                found = self._name_index().get(os.path.normcase(pattern), [])
                hits = sorted(found, key=lambda f: (depth(f), f))
            self._hits[pattern] = hits
        # A copy: `match_paths` handed back a fresh list every call, and a
        # caller that sorted or trimmed one in place must not edit the memo.
        return list(hits)

    def read(self, rel: str) -> str:
        """`read_file(self.root, rel)`, decoded at most once per path.

        The unreadable-file empty string is cached too, so an error path stays
        an error path rather than becoming a retry.
        """
        text = self._texts.get(rel)
        if text is None:
            text = read_file(self.root, rel)
            self._texts[rel] = text
        return text


def detect_language(index: RepoIndex, markers: list) -> tuple[str | None, str | None]:
    best: tuple[int, str, str] | None = None
    for pattern, language in markers:
        for hit in index.match(pattern):
            candidate = (depth(hit), hit, language)
            if best is None or candidate[0] < best[0]:
                best = candidate
            break
    if best is None:
        return None, None
    _, source, language = best
    if language == "JavaScript" and "typescript" in index.read(source).lower():
        language = "TypeScript"
    return language, source


def detect_framework(index: RepoIndex, markers: list) -> tuple[str | None, str | None]:
    texts: list[tuple[str, str]] = []
    for name in DEPENDENCY_FILES:
        for hit in index.match(name)[:3]:
            texts.append((hit, index.read(hit)))
    for token, framework in markers:
        pattern = re.compile(r"(?<![\w./@-])" + re.escape(token) + r"(?![\w-])", re.IGNORECASE)
        for source, text in texts:
            if pattern.search(text):
                return framework, source
    return None, None


def detect_test_runner(index: RepoIndex, markers: list) -> tuple[str | None, str | None]:
    for kind, pattern, runner in markers:
        if kind == "file":
            hits = index.match(pattern)
            if hits:
                return runner, hits[0]
        elif kind in ("content", "content-any"):
            name, _, needle = pattern.partition("::")
            budget = 3 if kind == "content" else MAX_CONTENT_ANY_FILES
            for hit in index.match(name)[:budget]:
                if needle and needle.lower() in index.read(hit).lower():
                    return runner, hit
        else:
            raise InvalidInput(f"unknown test-runner marker kind: {kind!r}")
    return None, None


def size_band(count: int) -> str:
    for limit, name in SIZE_BANDS:
        if count < limit:
            return name
    return "large"


def git_out(root: str, *args: str) -> str | None:
    """Stripped stdout of one git command, or None when it fails in any way.

    GIT_NO_LAZY_FETCH stops a partial clone from fetching a missing object
    from the remote: the scan stays offline.
    """
    try:
        proc = subprocess.run(
            ["git", "-C", root, *args],
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_S,
            check=False,
            env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout.strip() if proc.returncode == 0 else None


def default_branch(root: str) -> str | None:
    """The remote default branch as git last fetched it, without the network."""
    head = git_out(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if head:
        return head
    for name in ("main", "master"):
        if git_out(root, "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{name}") is not None:
            return f"origin/{name}"
    return None


def load_toml(index: RepoIndex, rel: str) -> dict:
    if tomllib is None:
        return {}
    try:
        return tomllib.loads(index.read(rel))
    except (ValueError, RecursionError):  # TOMLDecodeError is a ValueError
        return {}


def load_json(index: RepoIndex, rel: str) -> dict:
    try:
        loaded = json.loads(index.read(rel))
    except (ValueError, RecursionError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def entry_points(index: RepoIndex) -> list[tuple[dict, list[str]]]:
    """Root-level entry points, each with the command that smoke-tests it.

    A server's command is its launch; a CLI's is its `--help` drive.
    """
    root_files = set(index.files)
    found: list[tuple[dict, list[str]]] = []

    def add(kind: str, name: object, source: str, command: list[str]) -> None:
        if isinstance(name, str) and ENTRY_NAME_RE.fullmatch(name):
            found.append(({"kind": kind, "name": name, "source": source}, command))

    if "manage.py" in root_files:
        add("server", "manage.py", "manage.py",
            ["python3", "manage.py", "runserver", "127.0.0.1:{port}"])
    package = load_json(index, "package.json") if "package.json" in root_files else {}
    scripts = package.get("scripts")
    if not found and isinstance(scripts, dict) and isinstance(scripts.get("start"), str):
        add("server", "npm-start", "package.json",
            ["env", "PORT={port}", "HOST=127.0.0.1", "npm", "start"])
    bins = package.get("bin")
    if isinstance(bins, str) and isinstance(package.get("name"), str):
        bins = {package["name"].rpartition("/")[2]: bins}
    if isinstance(bins, dict):
        for name, path in sorted(bins.items()):
            if isinstance(path, str) and ENTRY_PATH_RE.fullmatch(path) and ".." not in path.split("/"):
                add("cli", name, "package.json", ["node", path, "--help"])
    if "pyproject.toml" in root_files:
        project = load_toml(index, "pyproject.toml").get("project")
        commands = project.get("scripts") if isinstance(project, dict) else None
        for name in sorted(commands) if isinstance(commands, dict) else []:
            add("cli", name, "pyproject.toml", [name, "--help"])
    if "main.go" in root_files:
        go_mod = index.read("go.mod") if "go.mod" in root_files else ""
        module = re.search(r"^module\s+(\S+)", go_mod, re.MULTILINE)
        add("cli", module.group(1).rpartition("/")[2] if module else "main", "main.go",
            ["go", "run", ".", "--help"])
    for path in sorted(f for f in root_files if re.fullmatch(r"cmd/[^/]+/main\.go", f)):
        name = path.split("/")[1]
        add("cli", name, path, ["go", "run", f"./cmd/{name}", "--help"])
    if "Cargo.toml" in root_files:
        cargo = load_toml(index, "Cargo.toml")
        names = []
        package_table = cargo.get("package")
        if "src/main.rs" in root_files and isinstance(package_table, dict):
            names.append(package_table.get("name"))
        targets = cargo.get("bin")
        names += [t.get("name") for t in targets if isinstance(t, dict)] if isinstance(targets, list) else []
        for name in dict.fromkeys(n for n in names if isinstance(n, str)):
            add("cli", name, "Cargo.toml",
                ["cargo", "run", "--quiet", "--bin", name, "--", "--help"])
    return found[:MAX_ENTRY_POINTS]


def capability_name(kind: str, name: str, taken: set[str]) -> str:
    slug = re.sub(r"[^a-z0-9-]+", "-", f"{kind}-{name}".lower())
    slug = re.sub(r"-{2,}", "-", slug).strip("-")[:CAPABILITY_NAME_MAX].rstrip("-")
    candidate, n = slug, 2
    while candidate in taken:
        suffix = f"-{n}"
        candidate = slug[:CAPABILITY_NAME_MAX - len(suffix)].rstrip("-") + suffix
        n += 1
    taken.add(candidate)
    return candidate


def starter_recipe(found: list[tuple[dict, list[str]]]) -> dict:
    server = next((command for entry, command in found if entry["kind"] == "server"), None)
    note = STARTER_NOTE
    if server is None:
        note += STANDIN_NOTE
        launch = {
            "command": ["python3", "-I", "-m", "http.server", "{port}",
                        "--bind", "127.0.0.1", "--directory", "{instance_dir}"],
            "ready": {"url": "/", "timeout_s": 20},
        }
    else:
        launch = {"command": server, "ready": {"url": "/", "timeout_s": 60}}
    taken: set[str] = set()
    capabilities = []
    for entry, command in found:
        capability = {"name": capability_name(entry["kind"], entry["name"], taken)}
        if entry["kind"] == "server":
            capability["drive"] = ["curl", "-sf", "-o", "{evidence_dir}/index.html", "{app_url}/"]
        else:
            capability["drive"] = command
            if command[0] in ("go", "cargo"):
                capability["timeout_s"] = 300  # the first run compiles
        capabilities.append(capability)
    return {"_comment": note, "version": 1, "auto": [], "launch": launch,
            "capabilities": capabilities}


def detect_recipe(root: str, index: RepoIndex) -> dict:
    branch = default_branch(root)
    on_base = None
    if branch is not None:
        # rev-parse resolves the path from the tree without reading the blob,
        # which a partial clone may not hold locally.
        on_base = next(
            (name for name in RECIPE_FILES
             if git_out(root, "rev-parse", "--verify", "--quiet", f"{branch}:{name}") is not None),
            None,
        )
    found = entry_points(index)
    if branch is None:
        skip = "no_default_branch"
    elif on_base is not None:
        skip = "recipe_on_base"
    elif not found:
        skip = "no_entry_point"
    else:
        skip = None
    return {
        "default_branch": branch,
        "on_base": on_base,
        "entry_points": [entry for entry, _ in found],
        "starter": starter_recipe(found) if skip is None else None,
        "skip": skip,
    }


def load_rules(path: str) -> dict:
    """Read a rules override file and validate its shape."""
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError as exc:
        raise InvalidInput(f"cannot read --rules {path} — {exc}") from exc
    try:
        loaded = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise InvalidInput(f"--rules {path} is not valid JSON — {exc}") from exc
    if not isinstance(loaded, dict):
        raise InvalidInput(f"--rules {path} must hold a JSON object")
    for key, arity in (("language", 2), ("framework", 2), ("test_runner", 3)):
        rows = loaded.get(key)
        if rows is None:
            loaded.pop(key, None)  # null reads as absent: the built-in table
            continue
        if not isinstance(rows, list) or any(
            not isinstance(row, list) or len(row) != arity or
            any(not isinstance(cell, str) for cell in row)
            for row in rows
        ):
            raise InvalidInput(
                f"--rules '{key}' must be an array of {arity}-string arrays"
            )
    return loaded


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gi-stack-detect.py",
        description=(
            "Detect a repository's language, framework, test runner, size, and "
            "issue templates. Prints one JSON object on stdout."
        ),
        epilog="Example: python3 gi-stack-detect.py --root .",
    )
    parser.add_argument("--root", default=".", metavar="DIR", help="repository root (default .)")
    parser.add_argument(
        "--rules",
        metavar="FILE",
        help=(
            "JSON overriding the built-in detection tables: "
            '{"language": [[glob, name]], "framework": [[dep, name]], '
            '"test_runner": [[kind, pattern, name]]}. Entries replace the '
            "matching built-in table outright"
        ),
    )
    args = parser.parse_args(argv)

    try:
        root = os.path.abspath(args.root)
        if not os.path.isdir(root):
            raise InvalidInput(f"--root is not a directory: {args.root}")
        rules = load_rules(args.rules) if args.rules else {}
        language_rules = [tuple(row) for row in rules.get("language", LANGUAGE_MARKERS)]
        framework_rules = [tuple(row) for row in rules.get("framework", FRAMEWORK_MARKERS)]
        runner_rules = [tuple(row) for row in rules.get("test_runner", TEST_RUNNER_MARKERS)]
        files, count_source = list_files(root)
        index = RepoIndex(root, files)
        language, language_source = detect_language(index, language_rules)
        framework, framework_source = detect_framework(index, framework_rules)
        runner, runner_source = detect_test_runner(index, runner_rules)
        recipe = detect_recipe(root, index)
    except InvalidInput as exc:
        sys.stderr.write(f"✗ gi-stack-detect: {exc}\n")
        return 3
    except Unavailable as exc:
        sys.stderr.write(f"⚠ gi-stack-detect: {exc}\n")
        return 4

    templates = [
        f for f in files
        if f.startswith(".github/ISSUE_TEMPLATE/") and f.count("/") == 2
    ]
    count = len(files)
    band = size_band(count)
    unresolved = [
        name
        for name, value in (
            ("language", language),
            ("framework", framework),
            ("test_runner", runner),
        )
        if value is None
    ]

    print(
        json.dumps(
            {
                "language": language,
                "language_source": language_source,
                "framework": framework,
                "framework_source": framework_source,
                "test_runner": runner,
                "test_runner_source": runner_source,
                "repo_size": band,
                "file_count": count,
                "file_count_source": count_source,
                "issue_templates": len(templates),
                "derived": {
                    "auto_test": runner is not None,
                    "test_timeout": TEST_TIMEOUTS[band],
                    "stale_threshold_days": STALE_THRESHOLDS[band],
                },
                "unresolved": unresolved,
                "recipe": recipe,
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
