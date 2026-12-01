#!/usr/bin/env python3
"""INVARIANT (gi-state.py): "Free text -- title, outcome -- never reaches a command, so it is only
  length-bounded" (docstring, --update): every title and outcome written to run-state.json is
  cut to FREE_TEXT_MAX (500) characters.
RELIED ON AT: src/shared/scripts/gi-state.py (FREE_TEXT_MAX; _normalize_record_fields for title,
  _normalize_current, _normalize_lane and _normalize_processed for outcome).
RULE: title and outcome are display-only, so an oversized value is truncated rather than
  refused, in current, in every lane and in every processed entry.  invocation, mode and
  report_path are outside this documented bound.
CHECKS: --update {"current": {"issue": 1, "title": "t"*1000000, "outcome": "o"*1000000}} exits 0
  with both stored at 500 characters.  Sibling input: a lane and a processed entry carrying a
  1,000,000-character outcome are stored at 500 too.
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
    sibling = json.dumps({
        "lanes": [{"issue": 2, "branch": "fix/2-x", "phase": "planned", "outcome": "l" * 1000000}],
        "processed": [{"issue": 3, "outcome": "p" * 1000000, "pr": None}],
    }).encode()
    code2, out2, err2 = cli("gi-state.py", ["--update", "--dir", d], sibling)
    state2 = json.loads(out2) if code2 == 0 else {}
print("exit", code, "len(title) =", len(cur.get("title") or ""),
      "len(outcome) =", len(cur.get("outcome") or ""), "state file bytes =", size)
lane_len = len((state2.get("lanes") or [{}])[0].get("outcome") or "")
proc_len = len((state2.get("processed") or [{}])[0].get("outcome") or "")
print("exit", code2, "len(lanes[0].outcome) =", lane_len, "len(processed[0].outcome) =", proc_len)
if not (code == 0 and len(cur["title"]) == 500 and len(cur["outcome"]) == 500
        and code2 == 0 and lane_len == 500 and proc_len == 500):
    print("COUNTEREXAMPLE: a title or outcome is stored past the 500-character bound")
    sys.exit(1)
print("FIXED: title and outcome are cut to 500 characters in current, lanes and processed")
