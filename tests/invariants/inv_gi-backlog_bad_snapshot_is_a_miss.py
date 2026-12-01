#!/usr/bin/env python3
r"""INVARIANT: the snapshot is only an optimisation --
  M1  whatever bytes sit in the snapshot file, load() and status() never raise
      because of them ("A bad snapshot is never an error", docstring lines 22-25);
  M2  a snapshot is served only when rules (a)-(d) hold: caching on, 0 <= age <=
      ttl, requested fields within meta.fields, enough rows (rule c), same repo;
      in particular a future, NaN, infinite, boolean or oversized fetched_at is a miss;
  M3  a miss performs exactly one live fetch for limit + 1 rows and returns it;
  M4  never more than "limit" rows are returned, each projected to the fields asked.

RELIED ON AT: src/shared/scripts/gi-backlog.py:161-204 (read_snapshot, servable),
233-281 (load), 284-298 (status). Advisory consumers only (triage ordering,
duplicate scoring) -- the docstring forbids serving a safety gate from it.

STATUS: UNRESOLVED. Bounded evidence only: the REAL load()/status() are run
against 8000 seeded snapshot files, half well-formed (fresh, stale, future-dated,
too few rows, other repo, fewer fields) and half drawn from hostile JSON values (wrong types, NaN/Infinity, 10**400, negative limits,
row_count lies, truncated JSON, non-UTF-8 bytes), gh replaced by a stub that
counts calls; each outcome is checked against an oracle for (a)-(d) written from
the docstring. No violation found. The domain (all files) is infinite, so this
is not a proof; rule (c)'s arithmetic is proved separately in
inv_gi-backlog_snapshot_answer_equals_live.smt2.

Exit 0 = no violation in the sample (NOT a proof); exit 1 = a violating snapshot.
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
import math
import random
import tempfile
import time
import types
from pathlib import Path

bl = load("gi-backlog")
LIVE = [{"number": n, "title": f"live {n}", "body": "", "labels": [], "assignees": [],
         "state": "OPEN", "createdAt": "2026-01-01T00:00:00Z", "updatedAt": "2026-01-01T00:00:00Z"}
        for n in range(1, 8)]
calls = []


def fake_gh(args, unavailable):
    limit = int(args[args.index("--limit") + 1])
    calls.append(limit)
    return types.SimpleNamespace(returncode=0, stdout=json.dumps(LIVE[:limit]), stderr="")


bl._RUN_GH = fake_gh


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def oracle_servable(raw_text, limit, fields, repo, ttl, now):
    try:
        snap = json.loads(raw_text)
    except ValueError:
        return False
    if not isinstance(snap, dict):
        return False
    meta, issues = snap.get("meta"), snap.get("issues")
    if not isinstance(meta, dict) or not isinstance(issues, list):
        return False
    if not all(isinstance(row, dict) for row in issues):
        return False
    at = meta.get("fetched_at")
    if isinstance(at, bool) or not isinstance(at, (int, float)):
        return False
    try:
        if not math.isfinite(at):
            return False
    except OverflowError:
        return False
    if not is_int(meta.get("fetch_limit")) or not is_int(meta.get("row_count")):
        return False
    if meta["row_count"] != len(issues):
        return False
    snap_fields = meta.get("fields")
    if not isinstance(snap_fields, list) or not all(isinstance(f, str) for f in snap_fields):
        return False
    if not (meta.get("repo") is None or isinstance(meta.get("repo"), str)):
        return False
    age = now - at
    return (ttl > 0 and 0 <= age <= ttl and set(fields) <= set(snap_fields)
            and (limit + 1 <= meta["fetch_limit"] or meta["row_count"] < meta["fetch_limit"])
            and meta.get("repo") == repo)


def random_snapshot(rng, now):
    rows = [{"number": n, "title": f"snap {n}", "body": "b", "labels": []} for n in range(100, 100 + rng.randint(0, 6))]
    if rng.random() < 0.1:
        rows.append(rng.choice([None, 3, "x", []]))
    weird = [None, True, "5", [], {}, float("nan"), float("inf"), 10**400, -1, 0, 1.5]
    if rng.random() < 0.5:   # a well-formed snapshot, so the serving side is exercised too
        clean = [row for row in rows if isinstance(row, dict)]
        return json.dumps({"meta": {
            "fetched_at": rng.choice([now - 5, now - 120, now - 290, now - 400, now + 60]),
            "fetch_limit": rng.choice([len(clean), len(clean) + 1, 3, 6, 101]),
            "row_count": len(clean),
            "fields": rng.choice([list(bl.SUPERSET), list(bl.SUPERSET), ["number", "title"]]),
            "repo": rng.choice([None, None, "o/r"]),
        }, "issues": clean}).encode()
    meta = {
        "fetched_at": rng.choice([now - 10, now - 10, now - 299, now - 301, now + 50, now - 1e9] + weird),
        "fetch_limit": rng.choice([len(rows), len(rows) + 1, 3, 101] + weird),
        "row_count": rng.choice([len(rows), len(rows), len(rows) + 1] + weird),
        "fields": rng.choice([list(bl.SUPERSET), list(bl.SUPERSET), ["number", "title"], ["number", 5], "number", None]),
        "repo": rng.choice([None, None, "o/r", 7]),
    }
    if rng.random() < 0.05:
        del meta[rng.choice(list(meta))]
    snap = {"meta": meta, "issues": rows}
    roll = rng.random()
    if roll < 0.04:
        return json.dumps(snap)[: rng.randint(0, 40)].encode()
    if roll < 0.06:
        return b"\xff\xfe" + json.dumps(snap).encode()
    if roll < 0.08:
        return json.dumps(rng.choice([[], 3, "x", None, {"meta": 1}])).encode()
    return json.dumps(snap).encode()


def main():
    rng = random.Random(249)
    total, served = 8000, 0
    with tempfile.TemporaryDirectory(prefix="inv-backlog-") as workdir:
        root = Path(workdir)
        for _ in range(total):
            repo = rng.choice([None, None, "o/r"])
            limit = rng.choice([1, 2, 5, 6, 7, 100])
            ttl = rng.choice([300, 300, 0, 1])
            fields = rng.choice([["number", "title"], ["number", "title", "body", "labels"], list(bl.SUPERSET)])
            refresh = rng.random() < 0.05
            path = bl.snapshot_path(root, repo)
            now = time.time()
            raw = random_snapshot(rng, now)
            path.write_bytes(raw)
            calls.clear()
            try:
                bl.status(root, repo, ttl)
                rows, truncated, info = bl.load(limit, fields, repo, ttl, refresh, root)
            except Exception as exc:
                print("COUNTEREXAMPLE M1:", type(exc).__name__, exc, "| snapshot", raw[:300])
                return 1
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                text = "not json"
            lo = oracle_servable(text, limit, fields, repo, ttl, now)
            hi = oracle_servable(text, limit, fields, repo, ttl, time.time())
            may_serve = (lo or hi) and not refresh
            must_serve = lo and hi and not refresh
            context = f"limit={limit} ttl={ttl} repo={repo!r} fields={fields} snapshot={raw[:300]!r}"
            if info["cached"] and not may_serve:
                print("COUNTEREXAMPLE M2: served a snapshot the rule forbids |", context)
                return 1
            if not info["cached"] and must_serve:
                print("COUNTEREXAMPLE M2: missed a snapshot the rule allows |", context)
                return 1
            if info["cached"]:
                served += 1
                if calls:
                    print("COUNTEREXAMPLE M3: fetched although served from the snapshot |", context)
                    return 1
            elif calls != [limit + 1] or rows != [{f: r[f] for f in fields if f in r} for r in LIVE[:limit]]:
                print("COUNTEREXAMPLE M3: a miss did not return one live fetch of limit+1 |", context, calls)
                return 1
            if len(rows) > limit or any(set(row) - set(fields) for row in rows):
                print("COUNTEREXAMPLE M4: too many rows or unrequested fields |", context)
                return 1
    print(f"UNRESOLVED (bounded evidence): {total} snapshot files ({served} served, "
          f"{total - served} misses), 0 violations of M1-M4")
    return 0


if __name__ == "__main__":
    sys.exit(main())
