#!/usr/bin/env python3
r"""INVARIANT (score_pair's "structural invariant", module docstring lines 18-22):
  Y1  score == sum of payment amounts, and score >= 0;
  Y2  no token is paid twice: the payments' token lists are pairwise disjoint
      and their union is consumed_tokens;
  Y3  keywords are a token union: reordering, duplicating, or re-grouping the
      item's keywords ("a b" vs "a","b") never changes the score;
  Y4  band() is monotone in the score and "low" < medium_threshold <= high_threshold;
  Y5  the CLI output is independent of the order of the backlog file and of the
      items (items carry explicit indexes) -- checked with the batch records'
      "direction" label masked, because that one field has its own regression
      test, inv_gi-dup-score_direction_depends_on_list_order.py.

RELIED ON AT: src/shared/scripts/gi-dup-score.py:388-460 (score_pair), 583-588
(band), 656-766 (main's record ordering).

STATUS: UNRESOLVED. Bounded evidence only: the REAL score_pair/band are run on
seeded random titles, bodies, keyword lists and configurations (Y1-Y4, 30000
pairs) and the REAL main() on 300 random requests under shuffles (Y5); no
violation. The domain (all strings, all weight vectors) is infinite. Y1-Y2 follow
from the set-difference structure of lines 421-446 by inspection, but that is a
reading, not a machine-checked proof. Not tried: Unicode edge cases beyond a
small alphabet (NFKC expansions, casefold of sharp s), 100 x 100 requests.

Exit 0 = no violation in the samples (NOT a proof); exit 1 = a violating input.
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

import argparse
import contextlib
import io
import json
import random
import tempfile

dup = load("gi-dup-score")
ARGS = argparse.Namespace(limit=None, high=None, medium=None)
WORDS = ["login", "crash", "mobile", "auth", "redirect", "loop", "the", "add", "dark",
         "mode", "toggle", "cache", "Straße", "ＡＢＣ", "x", "token", "token", "page"]


def phrase(rng, low, high):
    return " ".join(rng.choice(WORDS) for _ in range(rng.randint(low, high)))


def random_config(rng):
    title = rng.randint(0, 3)
    medium = rng.randint(1, 6)
    return dup.resolve_config({"duplicate_detection": {
        "weights": {"phrase": title + rng.randint(0, 3), "title_overlap": title,
                    "keyword": rng.randint(0, 3), "same_type": rng.randint(0, 2)},
        "medium_threshold": medium, "high_threshold": medium + rng.randint(0, 4),
        "min_token_length": rng.randint(1, 4), "phrase_min_tokens": rng.randint(1, 4),
        "extra_stop_words": rng.sample(WORDS, rng.randint(0, 2)),
    }}, ARGS)


def check_pair(rng):
    config = random_config(rng)
    keywords = [phrase(rng, 1, 2) for _ in range(rng.randint(0, 4))]
    item = {"index": 1, "title": phrase(rng, 1, 7), "keywords": keywords,
            "type": rng.choice(["bug", "feature", None])}
    target = {"number": 9, "title": phrase(rng, 0, 7), "body": phrase(rng, 0, 12),
              "labels": rng.choice([[], ["bug"], [{"name": "enhancement"}]])}
    scored = dup.score_pair(item, target, config)
    paid = [p["tokens"] for p in scored["payments"]]
    flat = [token for tokens in paid for token in tokens]
    if scored["score"] != sum(p["amount"] for p in scored["payments"]) or scored["score"] < 0:
        return "Y1", item, target, config
    if len(flat) != len(set(flat)) or sorted(flat) != scored["consumed_tokens"]:
        return "Y2", item, target, config
    shuffled = keywords + keywords[:1]
    rng.shuffle(shuffled)
    regrouped = [word for keyword in shuffled for word in keyword.split()]
    for variant in (shuffled, regrouped):
        if dup.score_pair(dict(item, keywords=variant), target, config)["score"] != scored["score"]:
            return "Y3", item, target, config
    order = {"low": 0, "medium": 1, "high": 2}
    here = order[dup.band(scored["score"], config)]
    if order[dup.band(scored["score"] + 1, config)] < here or order[dup.band(0, config)] != 0:
        return "Y4", item, target, config
    return None


def run_main(request, issues_path):
    stdin, stdout = io.StringIO(json.dumps(request)), io.StringIO()
    saved = sys.stdin
    sys.stdin = stdin
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(io.StringIO()):
            code = dup.main(["--issues-from", issues_path])
    finally:
        sys.stdin = saved
    return code, stdout.getvalue()


def check_cli_order(rng, workdir):
    issues = [{"number": n, "title": phrase(rng, 1, 6), "body": phrase(rng, 0, 8), "labels": []}
              for n in rng.sample(range(1, 500), rng.randint(1, 8))]
    items = [{"index": i, "title": phrase(rng, 1, 6), "keywords": [phrase(rng, 1, 2)]}
             for i in rng.sample(range(1, 50), rng.randint(1, 5))]
    request = {"items": items, "mode": rng.choice(["create", "batch"])}
    outputs = set()
    for _ in range(3):
        path = os.path.join(workdir, "issues.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(issues, handle)
        code, out = run_main(request, path)
        payload = json.loads(out)
        for key in ("medium_band", "batch_internal_duplicates"):
            for record in payload[key]:
                record.pop("direction", None)
        outputs.add((code, json.dumps(payload, sort_keys=True)))
        issues = issues[:]
        rng.shuffle(issues)
        request = dict(request, items=rng.sample(items, len(items)))
    return None if len(outputs) == 1 else ("Y5", request, issues, None)


def main():
    rng = random.Random(560)
    pairs = 30000
    for _ in range(pairs):
        problem = check_pair(rng)
        if problem:
            print("COUNTEREXAMPLE:", problem[0], "item", problem[1], "target", problem[2],
                  "config", problem[3])
            return 1
    requests = 300
    with tempfile.TemporaryDirectory(prefix="inv-dup-") as workdir:
        for _ in range(requests):
            problem = check_cli_order(rng, workdir)
            if problem:
                print("COUNTEREXAMPLE: Y5 output depends on input order:", problem[1], problem[2])
                return 1
    print(f"UNRESOLVED (bounded evidence): {pairs} random pairs (Y1-Y4) and {requests} "
          "shuffled CLI requests (Y5), 0 violations")
    return 0


if __name__ == "__main__":
    sys.exit(main())
