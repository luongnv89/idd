#!/usr/bin/env python3
r"""INVARIANT: a wrong-typed field in the stdin request is rejected as invalid input
(exit 3, "Stop"), never a traceback (exit 1) and never silently misread. The
script validates number, affected_files, edges and timestamps this way
(normalize_issues, lines 269-306) and its docstring lists exit codes 0/2/3/4 only.

RELIED ON AT: src/shared/scripts/gi-triage-graph.py:284 --
    labels = [str(label) for label in entry.get("labels") or []]
assumes labels is a list of strings; lines 741 and 749 call astimezone() on a
timestamp that fromisoformat() accepted.

STATUS: COUNTEREXAMPLE (four probes, all through the documented CLI; probe 4 is
probe 3's timestamp passed as --now):
  1. {"issues":[{"number":1,"labels":5}]}
       observed: TypeError: 'int' object is not iterable, exit 1; expected exit 3.
  2. {"issues":[{"number":1,"type":"feature","labels":[{"name":"critical"}]}]}
       (the label OBJECT shape "gh issue list --json labels" prints)
       observed: exit 0, priority "P3" -- the escalating label is stringified to
       "{'name': 'critical'}" and never matches; expected P1 (or exit 3).
  3. {"issues":[{"number":1,"updatedAt":"0001-01-01T00:00:00+23:59"}]}
       observed: OverflowError: date value out of range, exit 1; expected exit 3.
       The same value given as --now also exits 1.

CONSEQUENCE: (1),(3) a caller that treats "not 0, not 3" as an environment
problem degrades to the prose procedure and recomputes from the same wrong scan
-- the outcome the exit-3 rule exists to prevent. (2) is silent: a critical /
urgent issue is prioritised P3 and typed "null" when the scan passes gh's label
objects through instead of flattening them to names.
Reachability: (2) is one un-flattened jq projection away; (1),(3) need a
malformed scan (timestamps come from GitHub and are normally sane).

Exit 0 = all probes handled as invalid input / read correctly; exit 1 = reproduced.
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

ARGS = ["--no-config", "--now", "2026-01-01T00:00:00Z"]


def main():
    violations = 0

    request = {"issues": [{"number": 1, "labels": 5}]}
    code, out, err = cli("gi-triage-graph", ARGS, json.dumps(request).encode())
    print("probe 1 input :", json.dumps(request))
    print(f"probe 1 output: exit={code} stderr-last={last_line(err)!r}")
    if code not in (0, 2, 3, 4):
        violations += 1

    request = {"issues": [{"number": 1, "type": "feature", "labels": [{"name": "critical"}]}]}
    code, out, err = cli("gi-triage-graph", ARGS, json.dumps(request).encode())
    record = json.loads(out)["issues"][0] if code == 0 else {}
    print("probe 2 input :", json.dumps(request))
    print(f"probe 2 output: exit={code} priority={record.get('priority')!r} labels={record.get('labels')!r}")
    if code == 0 and record.get("priority") != "P1":
        violations += 1

    request = {"issues": [{"number": 1, "updatedAt": "0001-01-01T00:00:00+23:59"}]}
    code, out, err = cli("gi-triage-graph", ARGS, json.dumps(request).encode())
    print("probe 3 input :", json.dumps(request))
    print(f"probe 3 output: exit={code} stderr-last={last_line(err)!r}")
    if code not in (0, 2, 3, 4):
        violations += 1

    code, out, err = cli("gi-triage-graph", ["--no-config", "--now", "0001-01-01T00:00:00+23:59"],
                         b'{"issues":[]}')
    print("probe 4 input : --now 0001-01-01T00:00:00+23:59 with stdin {\"issues\":[]}")
    print(f"probe 4 output: exit={code} stderr-last={last_line(err)!r}")
    if code not in (0, 2, 3, 4):
        violations += 1

    if violations:
        print(f"COUNTEREXAMPLE: {violations} of 4 wrong-typed inputs were not rejected with exit 3")
        return 1
    print("holds: all probes rejected or read correctly")
    return 0


if __name__ == "__main__":
    sys.exit(main())
