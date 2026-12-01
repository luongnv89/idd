#!/usr/bin/env python3
r"""INVARIANT: every summary.parallel_groups entry is genuinely independent: no two
issues in it are linked by an input edge, directed or not.

RELIED ON AT: src/shared/scripts/gi-triage-graph.py main() and parallel_groups().
An undirected input pair that ties on all three precedence tests gets no
directed edge and is reported in summary.co_dependent; main() passes those
pairs to parallel_groups() together with the acyclic edges, so the two issues
never share a group even when they land in the same Kahn level. Consumer:
/auto-pilot fans out parallel resolver lanes from one parallel_groups entry and
never infers independence itself.

STATUS: REGRESSION TEST.
Input: {"issues":[{"number":1},{"number":2}],"edges":[[1,2]]}
Checks: summary.co_dependent is [[1, 2]] and no parallel_groups entry holds
both 1 and 2 (it was [[1, 2]]).

Exit 0 = no linked pair shares a group; exit 1 = a linked pair is grouped again.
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
    request = {"issues": [{"number": 1}, {"number": 2}], "edges": [[1, 2]]}
    code, out, err = cli(
        "gi-triage-graph", ["--no-config", "--now", "2026-01-01T00:00:00Z"],
        json.dumps(request).encode(),
    )
    if code != 0:
        print("unexpected exit", code, last_line(err))
        return 2
    summary = json.loads(out)["summary"]
    linked = {frozenset(edge) for edge in request["edges"]}
    offending = [
        group for group in summary["parallel_groups"]
        if any(frozenset((a, b)) in linked for a in group for b in group if a != b)
    ]
    print("input :", json.dumps(request))
    print("output: co_dependent =", summary["co_dependent"],
          "| parallel_groups =", summary["parallel_groups"])
    if offending:
        print("REGRESSION: group(s) containing an input-linked pair:", offending,
              "-- expected no group to contain two issues the input links")
        return 1
    if summary["co_dependent"] != [[1, 2]]:
        print("REGRESSION: the tied pair is no longer reported in co_dependent")
        return 1
    print("FIXED: a co-dependent pair is never reported as a parallel group")
    return 0


if __name__ == "__main__":
    sys.exit(main())
