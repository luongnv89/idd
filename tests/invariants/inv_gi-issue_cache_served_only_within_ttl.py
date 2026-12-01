#!/usr/bin/env python3
r"""INVARIANT: a cached issue payload is served only while its age is between 0 and
the TTL: the TTL exists to collapse a burst of reads inside one step, and a
stale read is a real hazard. The sibling cache gi-backlog states the same rule:
a timestamp in the future is a miss.

THE RULE: read_cache in src/shared/scripts/gi-issue.py serves an entry only when
0 <= now - mtime <= ttl, compared in exact seconds. An entry dated in the future
(a clock stepped back by NTP or a VM resume, a restored backup) has no knowable
age and is a miss. The age was an int() with no lower bound, so a negative age
was served, and truncation served an entry up to 0.999 s past the TTL.

STATUS: COUNTEREXAMPLE, now a regression test.
Trace: write an entry through the real write_cache(), then call the real
read_cache(path, ttl=300) with the entry fresh, with its mtime one day ahead,
and with its mtime 300.6 s ago.

WHAT THIS CHECKS: the fresh entry is served; the future-dated entry and the
entry 300.6 s old are misses.

Exit 0 = only an entry inside [0, TTL] is served; exit 1 = the rule is broken.
"""

import importlib.util
import os
import subprocess
import sys

sys.dont_write_bytecode = True
ROOT = os.environ.get("IDD_PROP_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "src", "shared", "scripts")


def load(name):
    """Import the real script by path (no model of it is re-typed here)."""
    spec = importlib.util.spec_from_file_location(
        name.replace("-", "_"), os.path.join(SCRIPTS, name + ".py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def cli(name, args, stdin=b"", cwd=None, timeout=60, env=None):
    """Run the real script as its documented CLI; returns (exit, stdout, stderr)."""
    full_env = dict(os.environ if env is None else env)
    full_env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", os.path.join(SCRIPTS, name + ".py"), *args],
        input=stdin, capture_output=True, cwd=cwd, timeout=timeout, env=full_env,
    )
    return (
        proc.returncode,
        proc.stdout.decode("utf-8", "replace"),
        proc.stderr.decode("utf-8", "replace"),
    )


def last_line(text):
    lines = [line for line in text.strip().splitlines() if line.strip()]
    return lines[-1] if lines else ""

import tempfile
import time
from pathlib import Path

gi = load("gi-issue")


def main():
    with tempfile.TemporaryDirectory(prefix="inv-issue-") as workdir:
        path = gi.cache_path(Path(workdir), 42, ["body", "title"], None)
        gi.write_cache(path, {"title": "stale"})
        fresh = gi.read_cache(path, 300)
        future = time.time() + 86400
        os.utime(path, (future, future))
        served = gi.read_cache(path, 300)
        past = time.time() - 300.6
        os.utime(path, (past, past))
        late = gi.read_cache(path, 300)
    print("mtime 300.6 s ago    : read_cache(ttl=300) ->", late,
          "  (expected (None, ...))")
    print("fresh entry          : read_cache(ttl=300) ->", fresh)
    print("mtime one day ahead  : read_cache(ttl=300) ->", served, "  (expected (None, ...))")
    if fresh[0] is None:
        print("COUNTEREXAMPLE: a fresh entry was not served")
        return 1
    if served[0] is not None:
        print("COUNTEREXAMPLE: an entry with a negative age is served as fresh")
        return 1
    if late[0] is not None:
        print("COUNTEREXAMPLE: an entry older than the TTL is served")
        return 1
    print("FIXED: a cache entry is served only while 0 <= age <= TTL; a future-dated entry is a miss")
    return 0


if __name__ == "__main__":
    sys.exit(main())
