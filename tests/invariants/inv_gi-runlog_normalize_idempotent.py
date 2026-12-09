#!/usr/bin/env python3
r"""INVARIANT: normalization is a canonical form:
  N1  idempotent -- normalize_record(normalize_record(r)) == normalize_record(r),
      i.e. the script accepts and does not further change its own output (needed
      by --echo -> orchestrator -> --append-once, and by resume, which re-submits
      "the exact persisted object");
  N2  render() round-trips: json.loads(render(n)) == n, with keys in KEY_ORDER;
  N3  no optional key survives with a null value; "pr" is always present;
  N4  an accepted record with qa_cycles above its effective ceiling always
      carries a non-blank breach_reason.

RELIED ON AT: src/shared/scripts/gi-runlog.py:275-456 (normalize_record), 459-461
(render), 547-551 (append_once compares a re-submitted record to the stored one).

STATUS: UNRESOLVED. Bounded evidence only: the REAL normalize_record/render are
run on seeded random records that mix valid and invalid values for every key
(60000 records; the accepted ones are checked for N1-N4). No violation found.
The domain (arbitrary JSON objects) is infinite; no proof was constructed. Not
tried: strings with non-BMP or separator characters beyond a small sample (their
effect on the FILE is refuted separately in
inv_gi-runlog_line_separator_splits_record.py), integers beyond 10**18.

Exit 0 = no violation in the sample (NOT a proof); exit 1 = a violating record.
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
import random

rl = load("gi-runlog")
NOW = "2026-01-01T00:00:00Z"
STRINGS = ["", " ", "auto", "interactive", "x y", "why not", "A1", "full", "light", "high",
           "trivial", "complex", "applied", "partial", "disabled", "1.2.3", "01.2.3",
           "fable-5", "2026-01-01T00:00:00Z", "bad", "run-1:7", chr(0x2028) + "z"]
INTS = [-1, 0, 1, 2, 3, 5, 6, 7, 10**18, True, None, 1.5, "3"]


def pick(rng, key):
    if key == "skill":
        return rng.choice(list(rl.OUTCOMES_BY_SKILL) + ["other", None])
    if key == "outcome":
        every = sorted({o for group in rl.OUTCOMES_BY_SKILL.values() for o in group})
        return rng.choice(every + ["nope"])
    if key in ("issue", "pr", "qa_cycles", "ceiling", "duration_s", "tokens", "agents", "revert_pr"):
        return rng.choice(INTS)
    if key == "phases":
        return rng.choice([{}, {"build": 3}, {"build": -1}, {"Build": 1}, {"a": 1, "b": 2}, [], None])
    if key == "first_review":
        return rng.choice(["pass", "fail", "PASS", "", None])
    if key == "rules_hit":
        return rng.choice([[], ["B2", "A1", "A1"], ["a1"], "A1", None, ["D11"]])
    return rng.choice(STRINGS + [None])


def random_record(rng):
    record = {}
    for key in rl.KEY_ORDER:
        required = key in rl.REQUIRED_KEYS
        if rng.random() < (0.97 if required else 0.3):
            record[key] = pick(rng, key)
    if rng.random() < 0.7:   # bias toward acceptable rows so N1-N4 are exercised
        skill = rng.choice(list(rl.OUTCOMES_BY_SKILL))
        record.update(skill=skill, outcome=rng.choice(sorted(rl.OUTCOMES_BY_SKILL[skill])),
                      issue=rng.choice([1, 7, 42]), mode="auto", pr=rng.choice([None, 9]))
        record.pop("ts", None)
        for key in ("revert_pr", "tokens", "agents", "model", "effort", "skill_version",
                    "event_id", "profile", "agent_overrides", "verification", "complexity"):
            if rng.random() < 0.8:
                record.pop(key, None)
        if record["outcome"] == "revert_opened":
            record.update(pr=9, revert_pr=10)
    if rng.random() < 0.02:
        record["surprise"] = 1
    return record


def main():
    rng = random.Random(562)
    total, accepted = 60000, 0
    for _ in range(total):
        record = random_record(rng)
        try:
            first = rl.normalize_record(record, now=NOW)
        except rl.RecordError:
            continue
        except Exception as exc:  # any other exception is itself a finding
            print("COUNTEREXAMPLE: normalize_record raised", type(exc).__name__, exc, "for", record)
            return 1
        accepted += 1
        try:
            second = rl.normalize_record(first, now=NOW)
        except rl.RecordError as exc:
            print("COUNTEREXAMPLE N1: output rejected on re-normalization:", exc, "| input", record)
            return 1
        if second != first or list(second) != list(first):
            print("COUNTEREXAMPLE N1: not idempotent:", record, "->", first, "->", second)
            return 1
        if json.loads(rl.render(first)) != first or list(first) != [k for k in rl.KEY_ORDER if k in first]:
            print("COUNTEREXAMPLE N2: render does not round-trip / key order:", first)
            return 1
        if "pr" not in first or any(first.get(k, 0) is None for k in rl.OPTIONAL_KEYS):
            print("COUNTEREXAMPLE N3: null optional key or missing pr:", first)
            return 1
        ceiling = first.get("ceiling", rl.policy_ceiling(first.get("profile"), first.get("complexity")))
        if first.get("qa_cycles", 0) > ceiling and not str(first.get("breach_reason") or "").strip():
            print("COUNTEREXAMPLE N4: over-ceiling row without breach_reason:", first)
            return 1
    print(f"UNRESOLVED (bounded evidence): {total} random records, {accepted} accepted, "
          "0 violations of N1-N4")
    return 0


if __name__ == "__main__":
    sys.exit(main())
