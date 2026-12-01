#!/usr/bin/env python3
r"""INVARIANT (gi-criteria): same claim as inv_criteria_no_upgrade.smt2 -- a row is
reported "pass" only for exactly one readable, non-deferred judge row with
status "pass" and green-test or observed-command evidence at head.  This file
ties that SMT model to the real code.

Relied on at: src/shared/scripts/gi-criteria.py:114-134 and 201-231.

STATUS: PROVED over the boolean abstraction, by enumeration with the real
decide(): every combination of concrete representatives for the 13 conditions
the SMT file names (status x deferred x row count x readable x evidence shape:
kind, name, exit, command, output, sha) is built as a real record, and the
observed status is compared with the SMT formula's Python twin and with the
specification.  It also checks counts sums to len(criteria) and that every
status is one of pass/fail/unverified/deferred.

NOT covered: values outside the representatives are covered only by the
argument that the code reads these fields through the 13 conditions alone
(by reading lines 114-134 and 204-229, not mechanised); the meaning of the
conditions themselves (any non-blank test name with exit 0 is "re-runnable").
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

HEAD = "a" * 40
MISSING = object()
SUR = chr(0xD800)

STATUS = (("pass", True, True), ("fail", False, True), ("unverified", False, True),
          ("PASS", False, False), (None, False, False), (1, False, False), (["pass"], False, False))
NAMES = (("test_x", True), ("", False), ("   ", False), (5, False), (MISSING, False))
EXITS = ((0, True), (1, False), (True, False), (False, False), ("0", False), (0.0, False),
         (None, False), (MISSING, False))
TEXTS = (("make test", True), ("  ", False), (7, False), (MISSING, False))
SHAS = ((HEAD, True), (" " + HEAD + "\n", True), ("b" * 40, False), (HEAD.upper(), False),
        ("", False), (MISSING, False))
KINDS = (("test", True, False), ("command", False, True), ("other", False, False), (MISSING, False, False))
NON_DICT = (None, "looks fine to me", [], MISSING)


def model(deferred_n, one_row, st_pass, unreadable, st_known, ev_dict, kind_test, kind_cmd,
          name_ok, exit0, cmd_ok, out_ok, sha_eq):
    """Python twin of out_pass in inv_criteria_no_upgrade.smt2."""
    gap_none = ev_dict and ((kind_test and name_ok and exit0) or
                            ((not kind_test) and kind_cmd and cmd_ok and out_ok)) and sha_eq
    if deferred_n or not one_row:
        return False
    if st_pass and unreadable:
        return False
    if not st_known:
        return False
    if st_pass and not gap_none:
        return False
    return st_pass


def spec(deferred_n, one_row, st_pass, unreadable, st_known, ev_dict, kind_test, kind_cmd,
         name_ok, exit0, cmd_ok, out_ok, sha_eq):
    return (not deferred_n and one_row and st_pass and not unreadable and ev_dict and sha_eq
            and ((kind_test and name_ok and exit0) or (kind_cmd and cmd_ok and out_ok)))


def evidences():
    for value in NON_DICT:
        yield value, (False, False, False, False, False, False, False, False)
    for (kind, kt, kc), (name, n_ok), (code, e_ok), (cmd, c_ok), (outp, o_ok), (sha, s_ok) in itertools.product(
            KINDS, NAMES, EXITS, TEXTS, TEXTS, SHAS):
        ev = {}
        for key, value in (("kind", kind), ("name", name), ("exit", code), ("command", cmd),
                           ("output", outp), ("sha", sha)):
            if value is not MISSING:
                ev[key] = value
        yield ev, (True, kt, kc, n_ok, e_ok, c_ok, o_ok, s_ok)


def main():
    crit = load("gi-criteria")
    cases = 0
    seen_atoms = set()
    for ev, ev_atoms in evidences():
        for status, st_pass, st_known in STATUS:
            for unreadable in (False, True):
                row = {"n": 1, "status": status}
                if ev is not MISSING:
                    row["evidence"] = ev
                if unreadable:
                    row["note"] = "x" + SUR
                for rows, one_row in (([row], True), ([], False), ([row, dict(row)], False)):
                    for deferred in ([], [1]):
                        record = {"head": HEAD, "criteria": ["c"], "deferred": deferred,
                                  "verdicts": {"criteria": rows} if cases % 2 else rows}
                        result = crit.decide(record)
                        got = result["rows"][0]["status"]
                        atoms = (bool(deferred), one_row, st_pass, unreadable, st_known) + ev_atoms
                        seen_atoms.add(atoms)
                        cases += 1
                        want_pass = model(*atoms)
                        if (got == "pass") != want_pass or (got == "pass" and not spec(*atoms)):
                            print("COUNTEREXAMPLE: record %r -> status %r, model says pass=%s, spec=%s"
                                  % (record, got, want_pass, spec(*atoms)))
                            return 1
                        if got not in ("pass", "fail", "unverified", "deferred") or sum(result["counts"].values()) != 1:
                            print("COUNTEREXAMPLE: bad status or counts for %r -> %r" % (record, result))
                            return 1
    print("PROVED over the abstraction: %d real decide() calls, %d distinct assignments of the 13 "
          "conditions, every one agreed with the SMT model and the specification" % (cases, len(seen_atoms)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
