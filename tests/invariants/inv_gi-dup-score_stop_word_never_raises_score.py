#!/usr/bin/env python3
r"""INVARIANT: adding a stop word (duplicate_detection.extra_stop_words) can only
remove evidence, so it never RAISES a pair's score ("Adding a stop word could
then create a new phrase and *raise* a score, the inverse of the option's
contract", _evidence_cached docstring; resolve_config enforces
weights.phrase >= weights.title_overlap at 348-351 for the same reason).

RELIED ON AT: src/shared/scripts/gi-dup-score.py:417-436. phrase_hit (277-292)
returns only the single longest shared phrase and pays set(phrase) -- its
DISTINCT tokens -- at weights.phrase; every other shared title token is paid at
weights.title_overlap. When the longest phrase repeats a token (2 distinct
tokens in 3 positions) and a stop word breaks it, a different phrase with more
distinct tokens is promoted from the overlap rate to the phrase rate.

STATUS: COUNTEREXAMPLE (needs weights.phrase > 2 * weights.title_overlap, a
configuration resolve_config accepts; with the shipped defaults 2/2 the score
drops as intended -- the probe prints both).
Minimal input: item title  "xx yy xx then cc dd ee"
               issue title "xx yy xx also cc dd ee"
               weights.phrase 3, weights.title_overlap 1
  without extra stop words: score 9  = phrase {xx,yy} 6 + title_overlap {cc,dd,ee} 3
  with extra_stop_words ["xx"]: score 10 = phrase {cc,dd,ee} 9 + title_overlap {yy} 1
Expected: score with the stop word <= score without it.

CONSEQUENCE: a user who adds a noisy word to extra_stop_words to cut false
duplicates can push a pair UP a band (medium -> high duplicate) instead. Low
reachability: needs a non-default phrase/overlap weight ratio and a title whose
longest shared phrase repeats a word.

Exit 0 = score did not rise in any probe; exit 1 = counterexample reproduced.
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

dup = load("gi-dup-score")
ARGS = argparse.Namespace(limit=None, high=None, medium=None)
ITEM = {"index": 1, "title": "xx yy xx then cc dd ee", "keywords": [], "type": None}
ISSUE = {"number": 5, "title": "xx yy xx also cc dd ee", "body": ""}


def score(phrase, overlap, extra):
    config = dup.resolve_config(
        {"duplicate_detection": {"weights": {"phrase": phrase, "title_overlap": overlap},
                                 "extra_stop_words": extra}}, ARGS)
    scored = dup.score_pair(ITEM, ISSUE, config)
    return scored["score"], [(p["signal"], p["tokens"], p["amount"]) for p in scored["payments"]]


def main():
    violations = 0
    print(f"item title {ITEM['title']!r} vs issue title {ISSUE['title']!r}")
    for phrase, overlap in ((2, 2), (3, 1), (5, 1)):
        before, how_before = score(phrase, overlap, [])
        after, how_after = score(phrase, overlap, ["xx"])
        flag = "VIOLATION" if after > before else "ok"
        print(f"{flag}: weights phrase={phrase} title_overlap={overlap}: "
              f"score {before} {how_before} -> with stop word 'xx': {after} {how_after}")
        violations += after > before
    if violations:
        print("COUNTEREXAMPLE: adding a stop word raised the score (expected after <= before)")
        return 1
    print("holds for these probes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
