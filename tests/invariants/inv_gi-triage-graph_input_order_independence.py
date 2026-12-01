#!/usr/bin/env python3
r"""INVARIANT: the triage payload is a function of the logical graph, not of the
order in which the scanner listed issues or edges, nor of duplicate edges:
permuting "issues", permuting "edges", swapping the two ends of an undirected
pair, or repeating an edge yields a byte-identical payload ("Determinism does
not depend on that tie-break: duplicate edges are canonicalized away before
anything counts them, and every emitted list is sorted", docstring lines 36-38).

RELIED ON AT: src/shared/scripts/gi-triage-graph.py:401-460 (direct_edges),
493-532 (find_cycles), 535-606 (levels, parallel groups), 683-703 (main).
/auto-pilot reuses a cached order across runs and compares payloads.

STATUS: UNRESOLVED. Bounded evidence only: the REAL main() is run in-process on
seeded random requests (3..7 issues, mixed directed/undirected edges, ties on
createdAt/type, maybe-fixed and unclear flags, shared files) and each request is
re-run under 4 random re-orderings; payloads compared byte for byte. No
difference found. Infinite input domain, so not a proof; no mechanised argument
was attempted for the greedy first-fit grouping or the DFS visiting order.

Exit 0 = no difference in the sampled requests (NOT a proof); exit 1 = a differing pair.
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

import contextlib
import io
import json
import random

tg = load("gi-triage-graph")
ARGS = ["--no-config", "--now", "2026-06-01T00:00:00Z"]
STAMPS = ["2026-01-01T00:00:00Z", "2026-01-01T00:00:00Z", "2026-02-01T00:00:00Z",
          "2025-12-01T00:00:00Z", None]
FILES = ["a.py", "b.py", "c.py", "d.py"]


def triage(request):
    stdin, stdout, stderr = io.StringIO(json.dumps(request)), io.StringIO(), io.StringIO()
    saved = sys.stdin
    sys.stdin = stdin
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = tg.main(ARGS)
    finally:
        sys.stdin = saved
    return code, stdout.getvalue()


def random_request(rng):
    numbers = rng.sample(range(1, 40), rng.randint(3, 7))
    issues = []
    for number in numbers:
        issue = {"number": number, "title": f"t{number}",
                 "type": rng.choice(["bug", "feature", "improvement", None, None]),
                 "labels": rng.sample(["bug", "critical", "feature", "x"], rng.randint(0, 2)),
                 "createdAt": rng.choice(STAMPS), "updatedAt": rng.choice(STAMPS),
                 "affected_files": rng.sample(FILES, rng.randint(0, 2))}
        if rng.random() < 0.15:
            issue["potentially_fixed_by"] = "abc1234"
        if rng.random() < 0.15:
            issue["needs_clarification"] = True
        issues.append(issue)
    edges = []
    for _ in range(rng.randint(0, 8)):
        a, b = rng.choice(numbers), rng.choice(numbers)
        kind = rng.random()
        if kind < 0.4:
            edges.append({"from": a, "to": b})
        elif kind < 0.8:
            edges.append({"a": a, "b": b})
        else:
            edges.append([a, b])
    return {"issues": issues, "edges": edges}


def reordered(rng, request):
    issues = list(request["issues"])
    rng.shuffle(issues)
    edges = []
    for edge in request["edges"]:
        if isinstance(edge, list) and rng.random() < 0.5:
            edge = [edge[1], edge[0]]
        elif isinstance(edge, dict) and "a" in edge and rng.random() < 0.5:
            edge = {"a": edge["b"], "b": edge["a"]}
        edges.append(edge)
        if rng.random() < 0.2:
            edges.append(edge)  # a repeated edge must not change anything
    rng.shuffle(edges)
    return {"issues": issues, "edges": edges}


def main():
    rng = random.Random(604)
    requests = 4000
    compared = 0
    for number in range(requests):
        request = random_request(rng)
        code, baseline = triage(request)
        if code != 0:
            print("unexpected exit", code, "for", json.dumps(request))
            return 2
        for _ in range(4):
            variant = reordered(rng, request)
            code2, other = triage(variant)
            compared += 1
            if code2 != code or other != baseline:
                print("COUNTEREXAMPLE: payload depends on input order")
                print("  request A:", json.dumps(request))
                print("  request B:", json.dumps(variant))
                a, b = json.loads(baseline)["summary"], json.loads(other)["summary"]
                for key in a:
                    if a[key] != b.get(key):
                        print(f"  summary.{key}: {a[key]} vs {b.get(key)}")
                return 1
    print(f"UNRESOLVED (bounded evidence): {requests} random requests x 4 re-orderings "
          f"({compared} comparisons), payloads byte-identical")
    return 0


if __name__ == "__main__":
    sys.exit(main())
