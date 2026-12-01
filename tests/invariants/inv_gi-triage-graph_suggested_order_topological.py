#!/usr/bin/env python3
r"""INVARIANT: summary.suggested_order (documented as "Execution order by issue
number") is a topological order of the emitted dependency graph: every issue
appears after everything in its own blocked_by list.

RELIED ON AT: src/shared/scripts/gi-triage-graph.py:697-703. Line 697 flattens the
Kahn levels (a topological order); lines 698-703 then move every maybe-fixed and
every needs_clarification issue to the tail WITHOUT moving what they block.
Consumers: /auto-pilot Step 1.2 walks suggested_order front to back
(src/skills/auto-pilot/references/phases/phase-1-triage-pick.md:266).

STATUS: COUNTEREXAMPLE.
Minimal input (documented stdin shape):
  {"issues":[{"number":1,"needs_clarification":true},{"number":2}],
   "edges":[{"from":1,"to":2}]}
Observed: suggested_order == [2, 1] while issue 2 carries blocked_by == [1].
Expected: 1 before 2 (or 2 not listed ahead of its blocker).
The same happens with "potentially_fixed_by" on the blocker.

CONSEQUENCE: the emitted "execution order" lists a blocked issue ahead of its
blocker. /auto-pilot's pick skips issues whose status is "blocked", so it does not
resolve them out of order, but any reader that trusts the list as an order (the
triage report, a human, the interactive skill) is told to do #2 first.
Reachability: any backlog where an unclear or maybe-fixed issue blocks another.

Exit 0 = order is topological for the probe; exit 1 = counterexample reproduced.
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

import json


def main():
    request = {
        "issues": [{"number": 1, "needs_clarification": True}, {"number": 2}],
        "edges": [{"from": 1, "to": 2}],
    }
    code, out, err = cli(
        "gi-triage-graph", ["--no-config", "--now", "2026-01-01T00:00:00Z"],
        json.dumps(request).encode(),
    )
    if code != 0:
        print("unexpected exit", code, last_line(err))
        return 2
    payload = json.loads(out)
    order = payload["summary"]["suggested_order"]
    position = {number: index for index, number in enumerate(order)}
    violations = [
        (record["number"], blocker)
        for record in payload["issues"]
        for blocker in record["blocked_by"]
        if position[blocker] > position[record["number"]]
    ]
    print("input :", json.dumps(request))
    print("output: suggested_order =", order, "| per issue (number, status, blocked_by) =",
          [(r["number"], r["status"], r["blocked_by"]) for r in payload["issues"]])
    if violations:
        print("COUNTEREXAMPLE: (issue, blocker listed after it) =", violations,
              "-- expected every blocker earlier in suggested_order")
        return 1
    print("holds for this probe")
    return 0


if __name__ == "__main__":
    sys.exit(main())
