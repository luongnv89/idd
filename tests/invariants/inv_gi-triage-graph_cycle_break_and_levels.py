#!/usr/bin/env python3
r"""INVARIANT: for every directed issue graph
  A1  directed minus find_cycles()'s back edges is acyclic ("acyclic is always
      genuinely acyclic", docstring lines 44-46), so the "defensive" branch of
      topological_levels (line 560-561) is dead;
  A2  topological_levels() partitions the nodes: each issue in exactly one level;
  A3  every surviving edge (u, v) has level(u) < level(v);
  A4  every removed back edge (u, v) closes a real cycle (v reaches u in the input),
      and an acyclic input loses no edge;
  A5  a removed back edge's endpoints are still in different levels (the soundness
      argument of parallel_groups, lines 576-580).

RELIED ON AT: src/shared/scripts/gi-triage-graph.py:684-703 (main builds blocks /
blocked_by / order / parallel_groups from these two functions).

STATUS: UNRESOLVED. Bounded evidence only: the REAL find_cycles and
topological_levels are run on EVERY simple digraph with 1..4 nodes (4165 graphs,
complete for those sizes) plus 40000 seeded random digraphs with 5..8 nodes; no
violation. The domain (all finite graphs) is infinite, so this is not a proof.
The textbook argument (removing the back edges of a DFS forest leaves a DAG;
Kahn levels of a DAG are a topological layering) is not machine-checked here.
What was NOT tried: a mechanised proof of the DFS; graphs beyond 8 nodes; very
deep chains (visit() recurses once per node -- line 528 raises the recursion
limit to 4*N+100 -- and topological_levels is O(levels * nodes)).

Exit 0 = no violation in the enumerated/sampled graphs (NOT a proof); exit 1 = violation.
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

import itertools
import random

tg = load("gi-triage-graph")


def reaches(adjacency, source, target):
    stack, seen = [source], set()
    while stack:
        node = stack.pop()
        if node == target:
            return True
        if node in seen:
            continue
        seen.add(node)
        stack.extend(adjacency.get(node, ()))
    return False


def is_dag(nodes, edges):
    incoming = {n: 0 for n in nodes}
    for _, dst in edges:
        incoming[dst] += 1
    ready = [n for n in nodes if incoming[n] == 0]
    done = 0
    while ready:
        node = ready.pop()
        done += 1
        for src, dst in edges:
            if src == node:
                incoming[dst] -= 1
                if incoming[dst] == 0:
                    ready.append(dst)
    return done == len(nodes)


def check(nodes, edges):
    index = {n: {"number": n, "type": None, "created": None, "affected_files": []} for n in nodes}
    cycles, back = tg.find_cycles(list(nodes), list(edges))
    acyclic = [pair for pair in edges if pair not in back]
    levels = tg.topological_levels(list(nodes), acyclic, index)
    flat = [n for level in levels for n in level]
    level_of = {n: i for i, level in enumerate(levels) for n in level}
    adjacency = {}
    for src, dst in edges:
        adjacency.setdefault(src, []).append(dst)
    if not is_dag(nodes, acyclic):
        return "A1 remainder is cyclic"
    if sorted(flat) != sorted(nodes) or len(flat) != len(set(flat)):
        return "A2 levels are not a partition"
    if any(level_of[u] >= level_of[v] for u, v in acyclic):
        return "A3 an edge does not go to a later level"
    if any(not reaches(adjacency, v, u) for u, v in back):
        return "A4 a removed edge closes no cycle"
    if is_dag(nodes, edges) and back:
        return "A4 an acyclic input lost an edge"
    if any(level_of[u] == level_of[v] for u, v in back):
        return "A5 a broken back edge has both ends in one level"
    for cycle in cycles:
        if cycle[0] != cycle[-1] or any((a, b) not in set(edges) for a, b in zip(cycle, cycle[1:])):
            return "reported cycle is not a closed chain of input edges"
    return None


def main():
    covered = 0
    for size in range(1, 5):
        nodes = list(range(1, size + 1))
        pairs = [(a, b) for a in nodes for b in nodes if a != b]
        for mask in range(1 << len(pairs)):
            edges = [pair for bit, pair in enumerate(pairs) if mask >> bit & 1]
            problem = check(nodes, edges)
            covered += 1
            if problem:
                print("COUNTEREXAMPLE:", problem, "nodes", nodes, "edges", edges)
                return 1
    exhaustive = covered
    rng = random.Random(278)
    for _ in range(40000):
        size = rng.randint(5, 8)
        nodes = rng.sample(range(1, 60), size)
        density = rng.choice([0.1, 0.25, 0.5])
        edges = [(a, b) for a in nodes for b in nodes if a != b and rng.random() < density]
        rng.shuffle(edges)
        problem = check(nodes, edges)
        covered += 1
        if problem:
            print("COUNTEREXAMPLE:", problem, "nodes", nodes, "edges", edges)
            return 1
    print(f"UNRESOLVED (bounded evidence): {exhaustive} graphs = every simple digraph on 1..4 "
          f"nodes, plus {covered - exhaustive} random digraphs on 5..8 nodes; 0 violations of A1-A5")
    return 0


if __name__ == "__main__":
    sys.exit(main())
