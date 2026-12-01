#!/usr/bin/env python3
r"""INVARIANT: every summary.parallel_groups entry is genuinely independent: no two
issues in it are linked by an input edge ("Sound. Every reported group is
genuinely independent -- no pair in it shares an edge or a file. That holds
against the original graph too", parallel_groups docstring, lines 574-580).

RELIED ON AT: src/shared/scripts/gi-triage-graph.py:589 builds "linked" from the
ACYCLIC DIRECTED edges only. An undirected input pair that ties on all three
precedence tests gets no edge (direct_edges lines 445-450) and is reported in
summary.co_dependent -- so it is absent from "linked" and both issues land in
the same Kahn level. Consumer: /auto-pilot fans out parallel resolver lanes from
one parallel_groups entry and is told "never infer independence ... here --
/issue-triage already computed the group"
(src/skills/auto-pilot/references/phases/phase-1-triage-pick.md:283-289).

STATUS: COUNTEREXAMPLE.
Minimal input: {"issues":[{"number":1},{"number":2}],"edges":[[1,2]]}
Observed: summary.co_dependent == [[1, 2]] AND summary.parallel_groups == [[1, 2]].
Expected: a pair the scanner linked is never reported as parallelizable.

CONSEQUENCE: the same payload says "1 and 2 are co-dependent" and "1 and 2 can be
worked in parallel"; with autopilot.max_parallel > 1 the two issues may be resolved
in parallel worktrees although the scanner related them. The shared-file guard
(line 598) only helps when both issues list an overlapping affected_files entry;
an edge whose issues list no (or differently spelled) files slips through.
Reachability: two related issues with equal createdAt-absent/equal degree/equal
type -- e.g. untyped issues from a payload without createdAt, or same-second,
same-type issues created by /plan-to-issues in one batch.

Exit 0 = no linked pair shares a group; exit 1 = counterexample reproduced.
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
        print("COUNTEREXAMPLE: group(s) containing an input-linked pair:", offending,
              "-- expected no group to contain two issues the input links")
        return 1
    print("holds for this probe")
    return 0


if __name__ == "__main__":
    sys.exit(main())
