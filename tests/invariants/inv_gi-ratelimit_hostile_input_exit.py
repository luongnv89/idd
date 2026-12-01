#!/usr/bin/env python3
"""INVARIANT (gi-ratelimit.py): "There is deliberately no verdict exit code 1" -- a --verdict
  payload that cannot be parsed and a --max-minutes too large to compute with are exit 3.
RULE: _parse_json maps ValueError (the 4300-digit integer limit included) and RecursionError to
  InvalidInput; --budget refuses a --max-minutes past the span of years datetime can represent
  (MAX_MINUTES), so remaining_s always prints.
STATUS: FIXED (regression test).
INPUTS: --verdict with 200000-deep arrays and objects and 5000-digit integers on stdin; --budget
  with --max-minutes of 4299 nines and of MAX_MINUTES + 1; each under a UTF-8 and the C locale.
  Control: --max-minutes MAX_MINUTES itself is answered (exit 0).
CHECKS: each input has exactly the exit shown, with no traceback. Exit 0 = the rule holds;
  1 = a COUNTEREXAMPLE.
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
LOCALES = {"utf-8": {"LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8"}, "C": {"LANG": "C", "LC_ALL": "C"}}
DEEP = {
    "200000-deep array": b"[" * 200000,
    "200000-deep object": b'{"a":' * 200000,
    "200000-deep closed array": b"[" * 200000 + b"]" * 200000,
}
BIG = {
    "5000-digit number": b"9" * 5000,
    "5000-digit number in an object": b'{"x":' + b"9" * 5000 + b"}",
}
SURROGATES = (chr(0xD800), chr(0xDC80))  # lone surrogates; json.dumps writes each as an escape


def run(script, args, stdin, locale, workdir, gh=b"[]"):
    """Run the real CLI in workdir with a fake gh on PATH; returns (exit, stderr)."""
    bindir = os.path.join(workdir, "bin")
    os.makedirs(bindir, exist_ok=True)
    with open(os.path.join(workdir, "gh.out"), "wb") as fh:
        fh.write(gh)
    fake = os.path.join(bindir, "gh")
    with open(fake, "w") as fh:
        fh.write('#!/bin/sh\ncat "$FAKE_GH_FILE"\n')
    os.chmod(fake, 0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("IDD_", "LC_", "LANG"))}
    env.update(LOCALES[locale], PYTHONDONTWRITEBYTECODE="1", FAKE_GH_FILE=os.path.join(workdir, "gh.out"),
               PATH=bindir + os.pathsep + env.get("PATH", ""))
    try:
        proc = subprocess.run([sys.executable, "-B", os.path.join(SCRIPTS, script)] + args, input=stdin,
                              capture_output=True, cwd=workdir, env=env, timeout=60)
    except subprocess.TimeoutExpired:
        return "hang", ""
    return proc.returncode, proc.stderr.decode("utf-8", "replace")


def check(script, cases):
    """cases: (label, args, stdin, expected exit, files {name: bytes}, gh stdout or None)."""
    bad = []
    for locale in LOCALES:
        for label, args, stdin, want, files, gh in cases:
            workdir = tempfile.mkdtemp(prefix="idd-hostile-")
            try:
                for name, data in (files or {}).items():
                    with open(os.path.join(workdir, name), "wb") as fh:
                        fh.write(data)
                code, err = run(script, [a.replace("{D}", workdir) for a in args], stdin, locale, workdir,
                                gh if gh is not None else b"[]")
            finally:
                shutil.rmtree(workdir, ignore_errors=True)
            ok = code == want and "Traceback" not in err
            tail = (err.strip().splitlines() or [""])[-1][:110]
            print(f"{'ok' if ok else 'VIOLATION'} [{locale}] {label}: exit {code} (want {want}) {tail}")
            if not ok:
                bad.append(f"{label} [{locale}]")
    return bad


from datetime import datetime, timedelta

MAX_MINUTES = (datetime.max - datetime.min) // timedelta(minutes=1)
VERDICT = ["--verdict", "--now", "1800000000"]
BUDGET = ["--budget", "--started-at", "1800000000", "--now", "1800000060", "--max-minutes"]
CASES = [(f"--verdict, {label}", VERDICT, stdin, 3, None, None) for label, stdin in {**DEEP, **BIG}.items()] + [
    ("--budget --max-minutes of 4299 nines", BUDGET + ["9" * 4299], b"", 3, None, None),
    ("--budget --max-minutes MAX_MINUTES + 1", BUDGET + [str(MAX_MINUTES + 1)], b"", 3, None, None),
    ("--budget --max-minutes MAX_MINUTES (control)", BUDGET + [str(MAX_MINUTES)], b"", 0, None, None),
]

if __name__ == "__main__":
    violations = check("gi-ratelimit.py", CASES)
    if violations:
        print("COUNTEREXAMPLE: wrong exit code on: " + ", ".join(violations))
        sys.exit(1)
    print("FIXED: gi-ratelimit exits 3 on deep or huge-number --verdict stdin and an out-of-range --max-minutes")
