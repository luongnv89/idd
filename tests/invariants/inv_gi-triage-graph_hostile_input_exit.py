#!/usr/bin/env python3
r"""INVARIANT: hostile caller input to gi-triage-graph is exit 3 ("Stop"),
never a traceback (exit 1) and never silently misread. The script's exit codes
are 0/2/3/4 only (src/shared/scripts/gi-triage-graph.py docstring, Exit codes).

RELIED ON AT: src/shared/scripts/gi-triage-graph.py normalize_issues() and
_parse_scalar().
  * normalize_issues() accepts only a JSON boolean (or an absent key) for
    needs_clarification. A string "true" used to read as false, so an issue
    gi-ready.py judged not ready ranked as ready, ahead of every unclear one.
  * _parse_scalar() turns int()'s ValueError on a numeric YAML scalar past
    Python's int-string digit limit into invalid config, exit 3.

STATUS: FIXED (regression test). Probes, all through the documented CLI:
  1. needs_clarification "true", "yes", 1 and null               -> exit 3 each
  2. needs_clarification true / false / absent                    -> exit 0,
     status unclear / ready / ready
  3. --config with triage.stale_threshold_days of 5000 digits     -> exit 3
  4. --config with triage.auto_priority of 5000 digits            -> exit 3
Before the fix, probe 1 exited 0 with status "ready" and probes 3 and 4 exited
1 with a traceback.

Exit 0 = every probe behaves as stated; exit 1 = one does not.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = os.environ.get("IDD_PROP_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "src", "shared", "scripts")
ARGS = ["--no-config", "--now", "2026-01-01T00:00:00Z"]


def cli(name, args, stdin=b"", cwd=None, timeout=60):
    """Run the real script as its documented CLI; returns (exit, stdout, stderr)."""
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", os.path.join(SCRIPTS, name + ".py"), *args],
        input=stdin, capture_output=True, cwd=cwd, timeout=timeout, env=env,
    )
    return proc.returncode, proc.stdout.decode("utf-8", "replace"), proc.stderr.decode("utf-8", "replace")


def last_line(text):
    lines = [line for line in text.strip().splitlines() if line.strip()]
    return lines[-1][:120] if lines else ""


def main():
    violations = []

    for value in ("true", "yes", 1, None):
        request = {"issues": [{"number": 1, "needs_clarification": value}]}
        code, out, err = cli("gi-triage-graph", ARGS, json.dumps(request).encode())
        status = json.loads(out)["issues"][0]["status"] if code == 0 else None
        print(f"probe 1 needs_clarification={value!r}: exit={code} status={status!r} {last_line(err)!r}")
        if code != 3:
            violations.append(f"needs_clarification={value!r}")

    for value, want in ((True, "unclear"), (False, "ready"), ("absent", "ready")):
        issue = {"number": 1} if value == "absent" else {"number": 1, "needs_clarification": value}
        code, out, err = cli("gi-triage-graph", ARGS, json.dumps({"issues": [issue]}).encode())
        status = json.loads(out)["issues"][0]["status"] if code == 0 else None
        print(f"probe 2 needs_clarification={value!r}: exit={code} status={status!r}")
        if code != 0 or status != want:
            violations.append(f"needs_clarification={value!r} -> {status!r}")

    scratch = tempfile.mkdtemp(prefix="idd-inv-")
    try:
        for key in ("stale_threshold_days", "auto_priority"):
            config = os.path.join(scratch, ".idd.yml")
            with open(config, "w", encoding="utf-8") as handle:
                handle.write(f"triage:\n  {key}: {'9' * 5000}\n")
            code, _, err = cli("gi-triage-graph", ["--config", config, "--now", "2026-01-01T00:00:00Z"],
                               b'{"issues":[]}', cwd=scratch)
            print(f"probe 3/4 triage.{key} of 5000 digits: exit={code} {last_line(err)!r}")
            if code != 3:
                violations.append(f"triage.{key} of 5000 digits -> exit {code}")
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    if violations:
        print("COUNTEREXAMPLE: hostile input not rejected with exit 3 or misread:", violations)
        return 1
    print("FIXED: a non-boolean needs_clarification and an over-long config integer exit 3")
    return 0


if __name__ == "__main__":
    sys.exit(main())
