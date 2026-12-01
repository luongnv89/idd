#!/usr/bin/env python3
r"""INVARIANT: adding a stop word (duplicate_detection.extra_stop_words) can only
remove evidence, so it never RAISES a pair's score (docs/config-schema.md:
extra_stop_words "cannot raise a score"; resolve_config enforces
weights.phrase >= weights.title_overlap for the same reason).

RELIED ON AT: src/shared/scripts/gi-dup-score.py, phrase_hit() and score_pair().
  * phrase_hit picks the shared phrase with the most DISTINCT tokens (then the
    longest, then the first). The phrase pays per distinct token, and a stop
    word only removes candidate phrases, so the best one can never improve.
    Picking the longest by position let a stop word break a repetitive phrase
    ("xx yy xx", 2 distinct tokens) and promote a richer one to the phrase rate.
  * score_pair lets a signal CLAIM the tokens it matched even when its weight
    is 0, so a token a higher-precedence signal matched is never paid by a
    lower one. Otherwise a stop word that demotes a phrase token onto a
    zero-weight title_overlap left it free to be paid as a keyword.

STATUS: REGRESSION TEST. Probes (score without, then with, the extra stop word):
  1. item title "xx yy xx then cc dd ee", issue title "xx yy xx also cc dd ee",
     stop word "xx", weights phrase/title_overlap 2/2, 3/1 and 5/1 (the original
     counterexample was 3/1: 9 -> 10).
  2. item title "aa bb cc" with keywords ["aa"], issue title "aa bb cc", stop word
     "bb", weights phrase 1, title_overlap 0, keyword 5 (was 3 -> 5).
Checks: the score with the stop word is <= the score without it in every probe.

Exit 0 = the rule holds; exit 1 = a stop word raised a score again.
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
    item = {"index": 1, "title": "aa bb cc", "keywords": ["aa"], "type": None}
    issue = {"number": 5, "title": "aa bb cc", "body": ""}
    weights = {"phrase": 1, "title_overlap": 0, "keyword": 5}
    scores = []
    for extra in ([], ["bb"]):
        config = dup.resolve_config(
            {"duplicate_detection": {"weights": weights, "extra_stop_words": extra}}, ARGS)
        scored = dup.score_pair(item, issue, config)
        scores.append((scored["score"], [(p["signal"], p["tokens"], p["amount"]) for p in scored["payments"]]))
    flag = "VIOLATION" if scores[1][0] > scores[0][0] else "ok"
    print(f"{flag}: item {item['title']!r} keywords {item['keywords']} vs issue {issue['title']!r}, "
          f"weights {weights}: score {scores[0][0]} {scores[0][1]} -> with stop word 'bb': "
          f"{scores[1][0]} {scores[1][1]}")
    violations += scores[1][0] > scores[0][0]
    if violations:
        print("REGRESSION: adding a stop word raised the score (expected after <= before)")
        return 1
    print("FIXED: adding a stop word never raised a score in any probe")
    return 0


if __name__ == "__main__":
    sys.exit(main())
