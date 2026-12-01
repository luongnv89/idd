#!/usr/bin/env python3
"""INVARIANT (gi-state.py): "Free text -- title, outcome -- never reaches a command, so it is only
  length-bounded" (docstring lines 34-35): every free-text field written to run-state.json has
  an upper bound.
RELIED ON AT: src/shared/scripts/gi-state.py:129-131 (TITLE_MAX), :491-493 (the only
  truncation, title), :513-517 / :549-556 / :645-647 (outcome, started_at copied unbounded),
  :869-871 (mode, invocation, report_path unbounded).
STATUS: COUNTEREXAMPLE.
MINIMAL INPUT: --update {"current": {"issue": 1, "title": "t"*1000000, "outcome": "o"*1000000}}.
OBSERVED: exit 0; title stored at 500 characters, outcome stored at 1,000,000.
EXPECTED: outcome truncated or refused like title.
CONSEQUENCE: low -- the documented bound does not exist for outcome (nor for
  processed[].outcome, lanes[].outcome, invocation, mode, report_path), so one oversized value
  bloats every later checkpoint and every --read.  outcome is skill-chosen in the documented
  flow, so reachability is a caller bug rather than hostile input.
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

with tempfile.TemporaryDirectory(prefix="inv-state-") as tmp:
    d = os.path.join(tmp, "idd")
    assert cli("gi-state.py", ["--init", "--dir", d], b"{}")[0] == 0
    patch = json.dumps({"current": {"issue": 1, "title": "t" * 1000000,
                                    "outcome": "o" * 1000000}}).encode()
    code, out, err = cli("gi-state.py", ["--update", "--dir", d], patch)
    cur = json.loads(out)["current"] if code == 0 else {}
    size = os.path.getsize(os.path.join(d, "run-state.json"))
print("exit", code, "len(title) =", len(cur.get("title") or ""),
      "len(outcome) =", len(cur.get("outcome") or ""), "state file bytes =", size)
if code == 0 and len(cur["title"]) == 500 and len(cur["outcome"]) > 500:
    print("COUNTEREXAMPLE: outcome is not length-bounded (title is)")
    sys.exit(1)
print("HOLDS")
