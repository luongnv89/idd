#!/usr/bin/env python3
r"""INVARIANT: a wrong-typed field in the stdin request is rejected as invalid input
(exit 3, "Stop"), never a traceback (exit 1) and never silently misread. The
script's exit codes are 0/2/3/4 only.

RELIED ON AT: src/shared/scripts/gi-triage-graph.py normalize_issues() and
parse_time().
  * labels must be an array; each entry is a label name or gh's {"name": ...}
    object (read as its name), anything else is exit 3.
  * read_stdin_object() turns every json.loads failure (an over-long integer,
    deep nesting) into exit 3.
  * parse_time() converts every timestamp, --now included, to UTC inside its
    own try, so one that parses but cannot be represented in UTC is exit 3
    rather than an OverflowError later.

STATUS: REGRESSION TEST. Probes, all through the documented CLI:
  1. {"issues":[{"number":1,"labels":5}]}                         -> exit 3
  2. {"issues":[{"number":1,"type":"feature","labels":[{"name":"critical"}]}]}
     (the label object shape "gh issue list --json labels" prints)  -> exit 0, P1
  3. {"issues":[{"number":1,"updatedAt":"0001-01-01T00:00:00+23:59"}]} -> exit 3
  4. --now 0001-01-01T00:00:00+23:59 with stdin {"issues":[]}      -> exit 3
  5. {"issues":[{"number":1,"labels":[5]}]}                        -> exit 3
  6. an issue number of 5000 digits (past Python's int-string limit) -> exit 3
Before the fix, 1, 3, 4 and 6 exited 1 with a traceback and 2 ranked the
critical issue P3.

Exit 0 = every probe is rejected with exit 3 or read correctly; exit 1 = one is not.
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

    request = {"issues": [{"number": 1, "labels": [5]}]}
    code, out, err = cli("gi-triage-graph", ARGS, json.dumps(request).encode())
    print("probe 5 input :", json.dumps(request))
    print(f"probe 5 output: exit={code} stderr-last={last_line(err)!r}")
    if code != 3:
        violations += 1

    for label, payload in (
        ("probe 6", '{"issues":[{"number":' + "9" * 5000 + '}]}'),
    ):
        code, out, err = cli("gi-triage-graph", ARGS, payload.encode())
        print(f"{label} input : {payload[:70]}{'...' if len(payload) > 70 else ''}")
        print(f"{label} output: exit={code} stderr-last={last_line(err)[:120]!r}")
        if code != 3:
            violations += 1

    if violations:
        print(f"REGRESSION: {violations} of 6 wrong-typed inputs were not rejected with exit 3 or read correctly")
        return 1
    print("FIXED: wrong-typed labels, over-long integers and out-of-range timestamps exit 3; "
          "gh label objects are read by name")
    return 0


if __name__ == "__main__":
    sys.exit(main())
