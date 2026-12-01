#!/usr/bin/env python3
"""INVARIANT (gi-progress.py): every record the script writes reads back as "ok" -- whatever
  validate_patch + _merge accept, screen() accepts after a JSON round trip, with no value
  changed (otherwise a --write could strand its own record as "corrupt", and the next --write
  would exit 4 until a --start).
RELIED ON AT: src/shared/scripts/gi-progress.py:765-816 (screen re-runs validate_patch on the
  stored content), :954-959 (--write refuses a record that does not load ok), :370-379.
STATUS: UNRESOLVED.  Neither proved nor refuted.
WHY: the patch domain is unbounded JSON; there is no finite domain to enumerate, and the claim
  is about a 200-line validator re-accepting its own merged output, which I could not reduce to
  an SMT formula mapped line-for-line.  The argument by reading: stored content keys are a
  subset of the validated patch keys; qa and findings merge field-by-field and each field is
  validated independently; measured keys are screened separately.  That is an argument, not a
  proof.
EVIDENCE TRIED (NOT a proof): 4,000 seeded random patch sequences (1 --start + up to 5 --write
  each) over a grammar that covers every documented key of both skills, boundary sizes (list
  caps 5/20/50/100/200, string caps 32/200/500/2000/4000), null-able fields, unicode, floats
  and bools in findings, re-walks and resume writes; each accepted record is serialized exactly
  as _atomic_write does and passed to the real screen().  Exit 1 would be a real counterexample.
"""
import importlib.util
import json
import os
import subprocess
import sys

sys.dont_write_bytecode = True
ROOT = os.environ.get("IDD_PROP_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "src", "shared", "scripts")


def load(name):
    """Import the real script (never a re-typed model of it)."""
    spec = importlib.util.spec_from_file_location(
        name.replace("-", "_"), os.path.join(SCRIPTS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cli(script, args, stdin=b"", cwd=None, env=None):
    """Run the real CLI; returns (exit code, stdout, stderr)."""
    e = {k: v for k, v in os.environ.items() if not k.startswith("IDD_")}
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    e.update(env or {})
    p = subprocess.run([sys.executable, "-B", os.path.join(SCRIPTS, script)] + list(args),
                       input=stdin, capture_output=True, cwd=cwd, env=e)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")

import random

pg = load("gi-progress")
rng = random.Random(20261201)
NOW = pg._stamp(pg._now())
MEASURED = {"head": "a" * 40, "branch": "fix/1-x", "toplevel": "/w", "lane": None,
            "executor": {"user": "u", "uid": 1, "host": "h"}}
ALPHA = "abc XYZ-_0189 é漢😀\n\t\"\\"


def text(limit):
    n = rng.choice([0, 1, 7, limit - 1, limit]) if rng.random() < 0.5 else rng.randint(0, min(limit, 40))
    return "".join(rng.choice(ALPHA) for _ in range(n))


def finding():
    if rng.random() < 0.4:
        return text(500)
    return {rng.choice(["id", "file", "line", "sev", "msg", "sig"]): rng.choice(
        [text(500), 3, 2.5, True, None]) for _ in range(rng.randint(0, 5))}


def findings(cap):
    return [finding() for _ in range(rng.choice([0, 1, 2, cap]) if rng.random() < 0.2 else rng.randint(0, 3))]


def effect(skill):
    key = {}
    if rng.random() < 0.5:
        key["sha"] = rng.choice("0123456789abcdef") * 40
    if rng.random() < 0.5:
        key["branch"] = "fix/9-y"
    if rng.random() < 0.5:
        key["pr"] = rng.randint(1, 10 ** 6)
    if rng.random() < 0.3:
        key.update(label="in-progress", op=rng.choice(pg.LABEL_OPS))
    out = {"kind": rng.choice(sorted(pg.EFFECT_KINDS[skill])), "state": rng.choice(["intent", "done"])}
    if rng.random() < 0.8:
        out["key"] = key
    return out


def patch_for(skill, mode, ledger):
    p = {}
    if rng.random() < 0.6:
        p["step"] = rng.choice(list(pg.STEPS[skill]) + [pg.CLOSING])
    if rng.random() < 0.3:
        p["effect"] = effect(skill)
    if rng.random() < 0.3:
        p["pr"] = rng.choice([None, 1, 99999])
    if rng.random() < 0.3:
        p["outcome"] = rng.choice([None, "merged", "left_open"])
    if rng.random() < 0.3:
        p["profile"] = rng.choice(pg.PROFILES)
    if mode == "write" and rng.random() < 0.3:
        p["resume"] = rng.choice([True, False])
        if p["resume"] and rng.random() < 0.5:
            p["caller_run_id"] = "run-" + str(rng.randint(1, 9))
    if mode == "start" and rng.random() < 0.5:
        p["caller_run_id"] = "run-1"
    if skill == "issue-resolver":
        if rng.random() < 0.3:
            p["issue_updated_at"] = "2026-05-01T00:00:00Z"
        if rng.random() < 0.3:
            p["analysis_reuse"] = rng.choice(["fresh", "stale", "absent"])
        if rng.random() < 0.3:
            p["worktree"] = rng.choice([True, False])
        if rng.random() < 0.3:
            p["research"] = {"notes": text(2000), "nested": {"a": [1, 2.5, None, {"b": text(50)}]}}
        if rng.random() < 0.4:
            plan = {}
            if rng.random() < 0.7:
                plan["selected"] = rng.choice([None, {
                    "number": rng.randint(1, 5), "name": text(200), "summary": text(2000),
                    "files_to_modify": [text(500) for _ in range(rng.choice([0, 1, 3, 20]))],
                    "files_to_create": [], "test_strategy": text(4000),
                    "complexity": text(32), "risk": text(32)}])
            if rng.random() < 0.5:
                plan["rejected"] = [{"number": i + 1, "name": text(200), "rejection_reason": text(500)}
                                    for i in range(rng.randint(0, 5))]
            if rng.random() < 0.5:
                plan.update(overall_complexity=rng.choice(["XS", "S", "M", "L", "XL"]),
                            overall_risk=rng.choice(["Low", "Medium", "High"]),
                            sensitive=rng.choice([True, False]))
            if rng.random() < 0.5:
                n = rng.choice([0, 1, 3, 100])
                plan["criteria_covered"] = [f"AC{i + 1}" for i in range(n)]
                plan["criteria"] = [{"id": f"AC{i + 1}", "text": text(200)} for i in range(min(n, 12))]
            p["plan"] = plan
        if rng.random() < 0.5:
            qa = {}
            if rng.random() < 0.5:
                qa["cycle"] = rng.randint(0, 3) + len(ledger)
            if rng.random() < 0.3:
                qa["ceiling"] = rng.choice([None, 3])
            if rng.random() < 0.3:
                qa["breach_reason"] = rng.choice([None, text(500)])
            if rng.random() < 0.5 and len(ledger) < 20:
                ledger.append({"kind": "failure", "cycle": len(ledger) + 1, "premise_id": "p" + str(len(ledger) % 3),
                               "premise": text(300)})
                qa["premise_ledger"] = list(ledger)
            if rng.random() < 0.3:
                qa["open_findings"] = findings(50)
            p["qa"] = qa
        if rng.random() < 0.3:
            p["repro"] = {"status": rng.choice([None, "reproduced"]), "test": rng.choice([None, text(500)])}
    else:
        if rng.random() < 0.3:
            p["linked_issue"] = rng.choice([None, 42])
        if rng.random() < 0.3:
            p["prepass_head"] = rng.choice([None, "b" * 40])
        if rng.random() < 0.3:
            p["cycle"] = rng.randint(0, 9)
        if rng.random() < 0.4:
            p["findings"] = {k: findings(50) for k in rng.sample(["open", "noted"], rng.randint(0, 2))}
        if rng.random() < 0.3:
            p["history"] = [[text(500) for _ in range(rng.choice([0, 2, 50]))]
                            for _ in range(rng.randint(0, 2))]
    return p


bad = []
accepted = refused = 0
for seq in range(4000):
    skill = rng.choice(pg.SKILLS)
    review_mode = None if skill == "issue-resolver" else rng.choice(pg.REVIEW_MODES)
    record, ledger = None, []
    for n in range(rng.randint(1, 6)):
        mode = "start" if record is None else "write"
        patch = patch_for(skill, mode, ledger)
        try:
            pg.validate_patch(patch, skill, mode)
            if review_mode == "review-only":
                pg._review_only_guard(patch)
            base = pg._blank(skill, 7, NOW, review_mode) if mode == "start" else record
            record = pg._merge(base, patch, skill, MEASURED, NOW, mode)
        except pg.InvalidInput:
            refused += 1
            if "qa" in patch and "premise_ledger" in patch["qa"] and record is not None:
                ledger[:] = (record.get("qa") or {}).get("premise_ledger") or []
            elif record is None:
                ledger[:] = []
            continue
        accepted += 1
        wire = json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n"   # _atomic_write
        back = json.loads(wire)
        reason = pg.screen(back, skill, 7)
        if reason is not None or back != record:
            bad.append((skill, review_mode, mode, reason, patch))
            break
if bad or accepted < 4000:
    print("COUNTEREXAMPLE (or too few accepted writes)", accepted, refused, bad[:2])
    sys.exit(1)
print(f"UNRESOLVED (not a proof): {accepted} accepted writes ({refused} refused) all read back "
      f"ok through the real screen(); no counterexample found")
