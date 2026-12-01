#!/usr/bin/env python3
r"""INVARIANT: the scorer's output is a function of the SET of items (each carries an
explicit "index"), not of the order they are listed in: "gi-dup-score owns
tokens, weights, bands, selection order, and pair direction"
(src/shared/agents/duplicate-detector.md:68), and every list it emits is sorted.

RELIED ON AT: src/shared/scripts/gi-dup-score.py:681-705. "pair" is
sorted([left.index, right.index]) and the source item is chosen by score, then
by the smaller index -- both order-independent -- but "direction" is "forward"
when the source is the item that came FIRST IN THE LIST (left) and "reverse"
otherwise.

STATUS: COUNTEREXAMPLE (the only order-dependent field found; everything else
was byte-identical under shuffles, see inv_gi-dup-score_payment_accounting.py).
Minimal input (mode "batch", backlog file "[]"):
  A: items [{"index":1,"title":"login crash mobile"},{"index":2,"title":"login crash mobile"}]
  B: the same two items listed in the other order
Observed: A -> pair [1,2], item_index 1, match_index 2, direction "forward"
          B -> pair [1,2], item_index 1, match_index 2, direction "reverse"
Expected: identical records.

CONSEQUENCE: low. item_index / match_index stay correct; only a reader that
interprets "direction" against the (index-sorted) "pair" is told the opposite
direction when a batch happens to be listed out of index order.

Exit 0 = records identical; exit 1 = counterexample reproduced.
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
import tempfile

dup = load("gi-dup-score")
ITEMS = [{"index": 1, "title": "login crash mobile"}, {"index": 2, "title": "login crash mobile"}]


def records(items, backlog_path):
    stdin, stdout = io.StringIO(json.dumps({"items": items, "mode": "batch"})), io.StringIO()
    saved = sys.stdin
    sys.stdin = stdin
    try:
        with contextlib.redirect_stdout(stdout):
            code = dup.main(["--issues-from", backlog_path])
    finally:
        sys.stdin = saved
    assert code == 0, code
    payload = json.loads(stdout.getvalue())
    return payload["batch_internal_duplicates"] + payload["medium_band"]


def main():
    with tempfile.TemporaryDirectory(prefix="inv-dup-") as workdir:
        backlog_path = os.path.join(workdir, "issues.json")
        with open(backlog_path, "w", encoding="utf-8") as handle:
            handle.write("[]")
        first = records(ITEMS, backlog_path)
        second = records(list(reversed(ITEMS)), backlog_path)
    keys = ("pair", "item_index", "match_index", "direction", "score")
    print("items in index order   :", [{k: r[k] for k in keys} for r in first])
    print("items in reverse order :", [{k: r[k] for k in keys} for r in second])
    if first != second:
        print("COUNTEREXAMPLE: the same item set gave different records (expected identical)")
        return 1
    print("holds for this probe")
    return 0


if __name__ == "__main__":
    sys.exit(main())
