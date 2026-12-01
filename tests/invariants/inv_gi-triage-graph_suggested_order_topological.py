#!/usr/bin/env python3
r"""INVARIANT: summary.suggested_order (documented as "Execution order by issue
number") is a topological order of the emitted dependency graph: every issue
appears after everything in its own blocked_by list.

RELIED ON AT: src/shared/scripts/gi-triage-graph.py main(). The Kahn levels are
flattened (a topological order), then unclear issues sort after the ready ones
and maybe-fixed issues last. Each issue takes the latest tier of itself and its
blockers, and the sort is stable, so an issue blocked by an unclear or
maybe-fixed issue moves down with it and stays after it.
Consumers: /auto-pilot Step 1.2 walks suggested_order front to back; the triage
report renders it as the execution order.

STATUS: REGRESSION TEST. Inputs (documented stdin shape):
  1. {"issues":[{"number":1,"needs_clarification":true},{"number":2}],
      "edges":[{"from":1,"to":2}]}
  2. the same with "potentially_fixed_by" on the blocker instead
Checks: in suggested_order every blocker comes before the issue it blocks
(input 1 was [2, 1]).

Exit 0 = the order is topological for every input; exit 1 = a blocked issue
is listed ahead of its blocker again.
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
    for blocker in ({"number": 1, "needs_clarification": True},
                    {"number": 1, "potentially_fixed_by": "#9"}):
        result = check({"issues": [blocker, {"number": 2}], "edges": [{"from": 1, "to": 2}]})
        if result:
            return result
    print("FIXED: suggested_order lists every blocker before the issues it blocks, "
          "unclear and maybe-fixed blockers included")
    return 0


def check(request):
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
        print("REGRESSION: (issue, blocker listed after it) =", violations,
              "-- expected every blocker earlier in suggested_order")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
