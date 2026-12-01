#!/usr/bin/env python3
r"""INVARIANT (gi-sensitive): two spellings of the same planned path get the same
class -- a path under .github/workflows/ or .circleci/ is ci-workflow however
the planner wrote it ("a one-line change to ... a CI workflow cannot slip
through", src/shared/scripts/gi-sensitive.py module docstring).

Relied on at: gi-sensitive.py path_class, which rebuilds the path from its
PurePosixPath parts (dropping "." parts and repeated slashes) before any test,
and matches a .circleci directory at any depth, as it does .github/workflows/.

STATUS: FIXED (regression test).  The planned "paths" input is agent-authored
and shaped by the untrusted issue, and it decides at Step 2 whether probes and
a challenge run at all.  This runs the real path_class and --classify on
".github//workflows/ci.yml", ".github/./workflows/ci.yml" and an absolute
"/repo/.circleci/config.yml", and on the directory spellings
".github/workflows/", ".circleci/" and ".circleci", and on the ".." spellings
".github/x/../workflows/ci.yml" and "src/../.circleci/config.yml", and
requires class ci-workflow and tier "sensitive", the class of the canonical
spelling.  A ".." that climbs above the root ("../.github/workflows/ci.yml",
"a/../../b") must be refused as invalid input (exit 3), never classified.

Exit 0 = every spelling classifies as ci-workflow; exit 1 = one did not.
"""

import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = os.environ.get("IDD_PROP_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "src", "shared", "scripts")


def load(name):
    """Import the real script (hyphenated file name) as a module."""
    path = os.path.join(SCRIPTS, name + ".py")
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cli(name, args, stdin=b"", cwd=None, env=None):
    """Run the real script as a subprocess; return (exit, stdout, stderr)."""
    e = dict(os.environ)
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    e.pop("IDD_AUTO_MODE", None)
    if env:
        e.update(env)
    p = subprocess.run(
        [sys.executable, "-B", os.path.join(SCRIPTS, name + ".py"), *args],
        input=stdin, capture_output=True, cwd=cwd, env=e,
    )
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def last_line(text):
    lines = text.strip().splitlines()
    return lines[-1] if lines else ""


def scratch():
    """A temp dir outside any git work tree (honours TMPDIR); callers remove it."""
    return tempfile.mkdtemp(prefix="idd-inv-")

CASES = (
    (".github/workflows/ci.yml", ".github//workflows/ci.yml"),
    (".github/workflows/ci.yml", ".github/./workflows/ci.yml"),
    (".circleci/config.yml", "/repo/.circleci/config.yml"),
    (".github/workflows/ci.yml", ".github/workflows/"),
    (".circleci/config.yml", ".circleci/"),
    (".circleci/config.yml", ".circleci"),
    (".github/workflows/ci.yml", ".github/x/../workflows/ci.yml"),
    (".circleci/config.yml", "src/../.circleci/config.yml"),
)
CLIMBS = ("../.github/workflows/ci.yml", "a/../../b")


def main():
    sen = load("gi-sensitive")
    missed = []
    for canonical, variant in CASES:
        a, b = sen.path_class(canonical), sen.path_class(variant)
        rc, out, _ = cli("gi-sensitive", ["--classify"], stdin=json.dumps({"labels": [], "paths": [variant]}).encode())
        if rc != 0:
            print("  %-30s -> exit %d" % (variant, rc))
            missed.append(variant)
            continue
        print("  %-28s -> %-12s | %-30s -> %-5s  --classify: %s" % (canonical, a, variant, b, out.strip()))
        if a != "ci-workflow" or b != "ci-workflow" or rc != 0 or json.loads(out)["tier"] != "sensitive":
            missed.append(variant)
    for variant in CLIMBS:
        rc, out, err = cli("gi-sensitive", ["--classify"], stdin=json.dumps({"labels": [], "paths": [variant]}).encode())
        print("  %-30s -> exit %d %s" % (variant, rc, out.strip() or last_line(err)))
        if rc != 3:
            missed.append(variant)
    if missed:
        print("COUNTEREXAMPLE: CI workflow paths not classified ci-workflow / sensitive, "
              "or a climb above the root not refused:", missed)
        return 1
    print("FIXED: every spelling of a CI workflow path classifies as ci-workflow; "
          "a '..' above the root is exit 3")
    return 0


if __name__ == "__main__":
    sys.exit(main())
