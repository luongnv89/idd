#!/usr/bin/env python3
"""COMPANION to inv_sketch_verdict_soundness.smt2 (gi-sketch.py judge lines 100-148, decide
lines 151-210).  It (1) runs z3 on the .smt2 file and requires "unsat", and (2) checks that the
SMT transcription computes the same status / selected / verdict as the REAL judge() and
decide() on a bounded family, tying the model to the code.
STATUS: supporting evidence for a PROVED row; part (2) is bounded and NOT a proof by itself.
FAMILY: judge -- every set of 0..3 callers drawn from 28 caller shapes (kind {valid, invalid,
  other, absent} x check {not an object, exit null, exit 0, exit 2 without excerpt, exit 0 / 2
  with excerpt, ...}) x {callers a list, callers null, callers [1]} x {shape+types, no shape,
  no types}.  decide -- 1..3 options, each one of {pass, fail, unchecked} x 4 design labels (or
  unsketched), four numberings including unsorted and negative numbers, every recommendation.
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

import itertools

sk = load("gi-sketch")
here = os.path.dirname(os.path.abspath(__file__))
z3 = subprocess.run(["z3", os.path.join(here, "inv_sketch_verdict_soundness.smt2")],
                    capture_output=True, text=True).stdout.strip()
print("z3:", z3)
if z3 != "unsat":
    sys.exit(1)

bad = []
# ---- judge
KINDS = {"valid": 0, "invalid": 1, "maybe": 2, None: 2}
CHECKS = [("nodict", None), ("null", {"exit": None}), ("zero", {"exit": 0}),
          ("zero+x", {"exit": 0, "excerpt": "ok"}), ("two", {"exit": 2}),
          ("two+x", {"exit": 2, "excerpt": "error: no overload"}),
          ("bool", {"exit": True, "excerpt": "x"})]
shapes = []
for kname, kcode in KINDS.items():
    for cname, check in CHECKS:
        caller = {"id": f"{kname}-{cname}"}
        if kname is not None:
            caller["kind"] = kname
        if check is not None:
            caller["check"] = check
        is_int = isinstance(check, dict) and isinstance(check.get("exit"), int) \
            and not isinstance(check.get("exit"), bool)
        shapes.append((caller, kcode, is_int, is_int and check["exit"] == 0,
                       bool(check and str(check.get("excerpt", "")).strip())))


def judge_model(text_ok, callers_ok, callers):
    """The .smt2 definitions, transcribed 1:1 (callers: list of (kind, checked, exit0, excerpt))."""
    if not callers_ok:
        callers = []
    has_valid = any(k == 0 for k, _, _, _ in callers)
    has_invalid = any(k == 1 for k, _, _, _ in callers)
    gap_caller = any(k == 2 or (k != 2 and not ch) or (k == 1 and ch and not e0 and not ex)
                     for k, ch, e0, ex in callers)
    gaps = (not text_ok) or (not callers_ok) or (not has_valid) or (not has_invalid) or gap_caller
    failed_valid = any(k == 0 and ch and not e0 for k, ch, e0, ex in callers)
    accepted_invalid = any(k == 1 and ch and e0 for k, ch, e0, ex in callers)
    if accepted_invalid or failed_valid:
        return "fail"
    return "unchecked" if gaps else "pass"


judged = 0
seen_status = set()
for n in range(4):
    for combo in itertools.combinations(shapes, n):
        for text in ("both", "noshape", "notypes"):
            for shape_kind in ("list", "null", "ints"):
                if shape_kind != "list" and n:
                    continue
                option = {"number": 1, "shape": "enum", "types": "type S = A | B"}
                if text == "noshape":
                    option["shape"] = "   "
                if text == "notypes":
                    del option["types"]
                option["callers"] = {"list": [c[0] for c in combo], "null": None, "ints": [1]}[shape_kind]
                got = sk.judge(option)["status"]
                want = judge_model(text == "both", shape_kind == "list", [c[1:] for c in combo])
                judged += 1
                seen_status.add(got)
                if got != want:
                    bad.append(("judge", option, got, want))

# ---- decide
VALID = {"id": "v", "kind": "valid", "check": {"exit": 0}}
REJECT = {"id": "i", "kind": "invalid", "check": {"exit": 1, "excerpt": "error"}}
ACCEPT = {"id": "i", "kind": "invalid", "check": {"exit": 0}}
CALLERS = {"pass": [VALID, REJECT], "fail": [VALID, ACCEPT], "unchecked": [VALID]}
DESIGNS = {"d1": ("typestate", "struct Open; struct Closed;"), "d2": ("enum", "enum S { Open, Closed }"),
           "d3": ("builder", "struct B<S>(S);"), "d1dup": (" TypeState ", "struct X;"), "none": ("", "")}


def decide_model(statuses, recommended, distinct):
    """statuses: {number: status}.  The .smt2 definitions, transcribed 1:1."""
    passing = sorted(n for n, s in statuses.items() if s == "pass")
    selected = recommended if statuses[recommended] == "pass" else (passing[0] if passing else recommended)
    if distinct and selected in passing:
        return selected, "proceed" if selected == recommended else "switch"
    return selected, "unproven"


decided = 0
verdicts = set()
kinds = [(s, d) for s in CALLERS for d in DESIGNS]
for numbering in ((1, 2, 3), (3, 1, 2), (2, 3, 1), (7, -1, 4)):
    for n in (1, 2, 3):
        for combo in itertools.product(kinds, repeat=n):
            options = [{"number": numbering[i], "shape": DESIGNS[d][0], "types": DESIGNS[d][1],
                        "callers": CALLERS[s]} for i, (s, d) in enumerate(combo)]
            for recommended in numbering[:n]:
                got = sk.decide({"recommended": recommended, "options": options})
                statuses = {o["number"]: o["status"] for o in got["options"]}
                want = decide_model(statuses, recommended, got["distinct"])
                decided += 1
                verdicts.add(got["verdict"])
                if (got["selected"], got["verdict"]) != want:
                    bad.append(("decide", options, recommended, got, want))
                if [o["number"] for o in got["options"]] != sorted(statuses):
                    bad.append(("judged not sorted by number", got["options"]))

if bad or seen_status != {"pass", "fail", "unchecked"} or verdicts != {"proceed", "switch", "unproven"}:
    print("TRANSCRIPTION DISAGREES WITH THE CODE:", bad[:3], seen_status, verdicts)
    sys.exit(1)
print(f"PROVED (z3 unsat) and the SMT model agrees with the real judge() on {judged} options and "
      f"the real decide() on {decided} ledgers")
