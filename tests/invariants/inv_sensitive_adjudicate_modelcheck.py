#!/usr/bin/env python3
r"""INVARIANT (gi-sensitive): same claim as inv_sensitive_adjudicate_proceed.smt2
-- "proceed" only with at least one held pre probe, every probe well formed,
an independent challenge and every blocker closed one of the two documented
ways; a falsified probe gives "replan" exactly once.  This file ties that SMT
model to the real code.

Relied on at: src/shared/scripts/gi-sensitive.py:431-523.

STATUS: PROVED for ledgers of 0-2 probes and 0-2 blockers, by enumeration with
the real adjudicate(): every probe is drawn from all 32 combinations of
(phase: pre / post / other / missing) x (result: held / falsified / null /
other) x (falsifiable or not); every blocker from disposition (4) x
rechallenge (3) x rebuttal (8 shapes, including probe citations to each probe,
to an unknown id, a real file line, a line past EOF and a non-citation); with
no challenge, an independent one and a non-independent one; replanned both
ways.  Each real verdict, and the emptiness of falsified / open_blockers /
problems, is compared with the SMT model's Python twin and the specification.

NOT covered by this file: more than two probes or blockers (the SMT file covers
unbounded lengths for the transcribed control flow); two-blocker ledgers use a
reduced set of 8 blocker shapes; field values outside the representatives.
"""

import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = os.environ.get("IDD_PROP_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "src", "shared", "scripts")


def load(name):
    """Import the real script (hyphenated file name) as a module."""
    path = os.path.join(SCRIPTS, name + ".py")
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cli(name, args, stdin=b"", cwd=None, env=None):
    """Run the real script as a subprocess; return (exit, stdout, stderr)."""
    e = dict(os.environ)
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    e.pop("IDD_AUTO_MODE", None)
    if env:
        e.update(env)
    p = subprocess.run(
        [sys.executable, "-B", os.path.join(SCRIPTS, name + ".py"), *args],
        input=stdin, capture_output=True, cwd=cwd, env=e,
    )
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def last_line(text):
    lines = text.strip().splitlines()
    return lines[-1] if lines else ""


def scratch():
    """A temp dir outside any git work tree (honours TMPDIR); callers remove it."""
    return tempfile.mkdtemp(prefix="idd-inv-")

import itertools
from pathlib import Path

PHASES = ("pre", "post", "Pre", None)            # None = key missing
RESULTS = ("held", "falsified", None, "passed")
DISPOSITIONS = ("open", "amended", "rebutted", "dismissed")
RECHALLENGE = ("cleared", "standing", None)
REBUTTALS = (
    None,
    ("ok", "probe:p1"), ("ok", "probe:p2"), ("ok", "probe:zz"), ("", "probe:p1"),
    ("ok", "README.md:1"), ("ok", "README.md:99"), ("ok", "see above"),
)


def probe(index, phase, result, complete):
    p = {"id": "p%d" % index, "assumption": "a", "command": "c", "falsified_if": "f", "result": result}
    if complete:
        p["expect"] = "e"
    if phase is not None:
        p["phase"] = phase
    return p


def blocker(index, disposition, rechallenge, rebuttal):
    b = {"id": "b%d" % index, "claim": "x", "disposition": disposition, "rechallenge": rechallenge}
    b["rebuttal"] = None if rebuttal is None else {"reason": rebuttal[0], "citation": rebuttal[1]}
    return b


def model(probes, challenge, blockers, replanned):
    """Python twin of the SMT definitions (probes/blockers are class tuples)."""
    def pprob(p):
        phase, result, complete = p
        return ((not complete) or phase not in ("pre", "post") or result not in ("held", "falsified", None)
                or (phase == "post" and result is not None) or (phase == "pre" and result is None))
    held = {"p%d" % i for i, (ph, rs, ok) in enumerate(probes, 1) if ph == "pre" and rs == "held" and ok}
    falsified = any(ph == "pre" and rs == "falsified" for ph, rs, ok in probes)
    problems = (not probes or any(pprob(p) for p in probes)
                or (bool(probes) and not any(ph == "pre" and rs in ("held", "falsified") for ph, rs, ok in probes))
                or challenge is None or challenge is False)

    def closed(b):
        disposition, rechallenge, rebuttal = b
        if disposition == "amended":
            return rechallenge == "cleared"
        if disposition == "rebutted" and rebuttal is not None and rebuttal[0]:
            cite = rebuttal[1]
            if cite.startswith("probe:"):
                return cite[6:] in held
            return cite == "README.md:1"          # the only citation naming a real line
        return False
    open_ = any(not closed(b) for b in blockers)
    verdict = ("stop" if replanned else "replan") if falsified else ("stop" if problems or open_ else "proceed")
    spec = (len(probes) >= 1 and challenge is True
            and all(ok and ((ph == "pre" and rs == "held") or (ph == "post" and rs is None)) for ph, rs, ok in probes)
            and any(ph == "pre" and rs == "held" for ph, rs, ok in probes)
            and all(closed(b) for b in blockers))
    return verdict, falsified, problems, open_, spec


def main():
    sen = load("gi-sensitive")
    tmp = scratch()
    try:
        with open(os.path.join(tmp, "README.md"), "w") as fh:
            fh.write("one\ntwo\n")
        root = Path(tmp)
        pclasses = list(itertools.product(PHASES, RESULTS, (True, False)))
        bclasses = list(itertools.product(DISPOSITIONS, RECHALLENGE, REBUTTALS))
        reduced = [("open", None, None), ("amended", "cleared", None), ("amended", "standing", None),
                   ("rebutted", None, ("ok", "probe:p1")), ("rebutted", None, ("ok", "probe:p2")),
                   ("rebutted", None, ("ok", "README.md:1")), ("rebutted", None, ("ok", "README.md:99")),
                   ("dismissed", "cleared", ("ok", "probe:p1"))]
        probe_lists = [()] + [(a,) for a in pclasses] + list(itertools.product(pclasses, pclasses))
        blocker_lists = [()] + [(b,) for b in bclasses] + list(itertools.product(reduced, reduced))
        cases = 0
        proceeds = 0
        for plist in probe_lists:
            real_probes = [probe(i, *p) for i, p in enumerate(plist, 1)]
            for challenge in (None, True, False):
                for blist in (blocker_lists if challenge is not None else [()]):
                    real_blockers = [blocker(i, *b) for i, b in enumerate(blist, 1)]
                    for replanned in (False, True):
                        ledger = {"probes": real_probes, "replanned": replanned}
                        if challenge is not None:
                            ledger["challenge"] = {"independent": challenge, "blockers": real_blockers}
                        got = sen.adjudicate(ledger, root)
                        verdict, falsified, problems, open_, spec = model(plist, challenge, blist, replanned)
                        cases += 1
                        proceeds += got["verdict"] == "proceed"
                        if (got["verdict"] != verdict or bool(got["falsified"]) != falsified
                                or bool(got["problems"]) != problems or bool(got["open_blockers"]) != open_
                                or (got["verdict"] == "proceed" and not spec)
                                or ((got["verdict"] == "replan") != (falsified and not replanned))):
                            print("COUNTEREXAMPLE: ledger %s\n  real %s\n  model verdict %s spec %s"
                                  % (json.dumps(ledger), json.dumps(got), verdict, spec))
                            return 1
        print("PROVED for 0-2 probes x 0-2 blockers: %d real adjudicate() calls (%d of them 'proceed') "
              "agreed with the SMT model and the specification" % (cases, proceeds))
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
