#!/usr/bin/env python3
"""INVARIANT (gi-progress.py): "--read ... Never fails on record content: absent, corrupt and
  expired are answers" -- any bytes in a record file yield exit 0 with a status, and one bad
  record cannot stop work on a DIFFERENT record.
RELIED ON AT: src/shared/scripts/gi-progress.py:34-36 (contract), :833-837 (load catches only
  OSError and ValueError around json.load), :927-931 (_sweep catches OSError, ValueError,
  AttributeError), :1012 (--list loads every record), :1080-1082 (the catch-all turns anything
  else into exit 4).
STATUS: COUNTEREXAMPLE.
MINIMAL INPUT: a record file .git/idd/progress/issue-resolver-7.json holding 200,000 "["
  characters (RecursionError in the JSON scanner is neither OSError nor ValueError).
OBSERVED: --read 7 -> exit 4 "unexpected failure" (not status corrupt); --list -> exit 4 with
  no rows at all; --start for issue 7 AND for the unrelated issue 8 -> exit 4, because _sweep
  opens every record in the store before writing.  Only --clear 7 recovers.
EXPECTED: --read exit 0 {"status": "corrupt", ...}; --list a corrupt row; --start replaces.
CONSEQUENCE: one poisoned file disables progress records for every issue and PR in the clone
  (each skill "stops writing for this run and carries on", so resumes silently restart from
  step one).  Reachability: the file lives inside .git and is written only by this script,
  which cannot produce this shape (a patch that deep fails to parse first); it needs outside
  corruption or a local writer.  On interpreters with a 1000-frame recursion limit a few
  thousand brackets are enough.
"""
import importlib.util
import json
import os
import subprocess
import sys

sys.dont_write_bytecode = True
ROOT = os.environ.get("IDD_PROP_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "src", "shared", "scripts")


def load(name):
    """Import the real script (never a re-typed model of it)."""
    spec = importlib.util.spec_from_file_location(
        name.replace("-", "_"), os.path.join(SCRIPTS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cli(script, args, stdin=b"", cwd=None, env=None):
    """Run the real CLI; returns (exit code, stdout, stderr)."""
    e = {k: v for k, v in os.environ.items() if not k.startswith("IDD_")}
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    e.update(env or {})
    p = subprocess.run([sys.executable, "-B", os.path.join(SCRIPTS, script)] + list(args),
                       input=stdin, capture_output=True, cwd=cwd, env=e)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")

import tempfile

with tempfile.TemporaryDirectory(prefix="inv-progress-") as tmp:
    for cmd in (["init", "-q", "-b", "main"],
                ["-c", "user.email=a@b.c", "-c", "user.name=n", "commit", "-q", "--allow-empty",
                 "-m", "x"]):
        subprocess.run(["git", "-C", tmp] + cmd, check=True, capture_output=True)
    seven = ["--skill", "issue-resolver", "--number", "7"]
    eight = ["--skill", "issue-resolver", "--number", "8"]
    assert cli("gi-progress.py", ["--start"] + seven, b"{}", cwd=tmp)[0] == 0
    store = os.path.join(tmp, ".git", "idd", "progress")
    with open(os.path.join(store, "issue-resolver-7.json"), "w") as fh:
        fh.write("[" * 200000)
    results = {
        "--read 7": cli("gi-progress.py", ["--read"] + seven, cwd=tmp),
        "--list": cli("gi-progress.py", ["--list"], cwd=tmp),
        "--start 7": cli("gi-progress.py", ["--start"] + seven, b"{}", cwd=tmp),
        "--start 8 (unrelated)": cli("gi-progress.py", ["--start"] + eight, b"{}", cwd=tmp),
    }
    control = cli("gi-progress.py", ["--clear"] + seven, cwd=tmp)
    after = cli("gi-progress.py", ["--start"] + eight, b"{}", cwd=tmp)
for label, (code, out, err) in results.items():
    print(f"{label}: exit {code}; {(err.strip() or out.strip())[:120]}")
print("--clear 7: exit", control[0], "; then --start 8: exit", after[0])
if any(code != 0 for code, _, _ in results.values()):
    print("COUNTEREXAMPLE: record content made --read/--list/--start fail (exit 4), "
          "including for an unrelated record")
    sys.exit(1)
print("HOLDS")
