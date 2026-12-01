#!/usr/bin/env python3
r"""INVARIANT (gi-config): the exit status is one of 0, 2, 3, 4 for every
.idd.yml ("a traceback and exit 1 -- a code outside this script's 0/2/3/4
contract, which callers read as 'degrade', silently discarding the repo's real
config", src/shared/scripts/gi-config.py:446-448).

Enforced in parse_user_config(): a ValueError or RecursionError from either
parser (an integer past CPython's 4300-digit int-string limit, an impossible
date, nesting too deep) is ConfigError, exit 3, for the work-tree file and for
--ref alike.

The test writes review.max_cycles with 4301 digits, which once raised an
uncaught ValueError (traceback, exit 1), and asserts the exit is one of 0, 2,
3, 4.  Exit 0 = held; exit 1 = another exit code.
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

SCHEMA = os.path.join(ROOT, "docs", "config-schema.md")


def main():
    tmp = scratch()
    try:
        with open(os.path.join(tmp, ".idd.yml"), "w") as fh:
            fh.write("review:\n  max_cycles: " + "9" * 4301 + "\n")
        rc, out, err = cli("gi-config", ["--schema", SCHEMA], cwd=tmp)
        print("review.max_cycles: <4301 digits> -> exit %d, stdout %r, stderr tail %r"
              % (rc, out.strip(), last_line(err)[:100]))
        if rc not in (0, 2, 3, 4):
            print("COUNTEREXAMPLE: exit %d is outside the documented 0/2/3/4" % rc)
            return 1
        print("FIXED: the exit status is one of 0, 2, 3, 4; got exit", rc)
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
