#!/usr/bin/env python3
r"""INVARIANT: a cached issue payload is served only while its age is between 0 and
the TTL: "the TTL exists to collapse a burst of reads inside one step, not to
remember an issue between sessions" and "a stale read is a real hazard"
(docstring lines 10-14). The sibling cache states the rule in full: "a timestamp
in the future -- is a miss" (gi-backlog.py docstring line 23, servable line 200).

RELIED ON AT: src/shared/scripts/gi-issue.py:105-109
    age = int(time.time() - path.stat().st_mtime)
    if age > ttl: return None, age
There is no lower bound: an entry whose mtime is in the future has a negative
age, which is never "> ttl".

STATUS: COUNTEREXAMPLE.
Minimal trace: write an entry through the real write_cache(), set its mtime one
day ahead (what a clock stepped back by NTP / a VM resume / a restored backup
leaves behind), call the real read_cache(path, ttl=300).
Observed: ({"title": "stale"}, -86399 or -86400) -- the payload is served, and
keeps being served for a day plus the TTL; the CLI reports "cached": true with a
negative "age_s".
Expected: a miss (None), as gi-backlog does.
Second, smaller deviation in the same expression: int() truncates, so an entry
is still served at age ttl + 0.999 s.

CONSEQUENCE: the resolver reads a stale issue body/labels/state for as long as
the clock is behind the file -- the hazard the short TTL exists to prevent
(e.g. normalising an issue from a body that was edited since).
Reachability: needs a backwards clock step between the write and the read, or a
cache directory restored/copied with future mtimes; uncommon, not exotic.

Exit 0 = a future-dated entry is a miss; exit 1 = counterexample reproduced.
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
          "  (int() truncation: served although older than the TTL)")
    print("fresh entry          : read_cache(ttl=300) ->", fresh)
    print("mtime one day ahead  : read_cache(ttl=300) ->", served, "  (expected (None, ...))")
    if served[0] is not None:
        print("COUNTEREXAMPLE: an entry with a negative age is served as fresh")
        return 1
    print("holds: a future-dated entry is a miss")
    return 0


if __name__ == "__main__":
    sys.exit(main())
