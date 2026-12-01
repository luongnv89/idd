#!/usr/bin/env python3
"""INVARIANT (gi-ready.py): stdin that cannot be parsed is exit 4 "cannot complete" with one
  "⚠ gi-ready:" line in every mode, never exit 1 with a traceback.
RULE: main() reads and parses stdin inside one guard that maps ValueError (not JSON, an integer
  past CPython's 4300-digit limit) and RecursionError (JSON nested deeper than the stack) to
  CannotComplete.
STATUS: FIXED (regression test).
INPUTS: in the default, --criteria and --coverage modes: 200000-deep arrays and objects and
  5000-digit integers; each under a UTF-8 and the C locale.
CHECKS: every input exits exactly 4 with no traceback. Exit 0 = the rule holds; 1 = a COUNTEREXAMPLE.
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


CASES = [
    (f"{label} ({' '.join(mode) or 'judge'})", mode, stdin, 4, None, None)
    for mode in ([], ["--criteria"], ["--coverage"])
    for label, stdin in {**DEEP, **BIG}.items()
]

if __name__ == "__main__":
    violations = check("gi-ready.py", CASES)
    if violations:
        print("COUNTEREXAMPLE: wrong exit code on: " + ", ".join(violations))
        sys.exit(1)
    print("FIXED: gi-ready exits 4 on deep and huge-number stdin in every mode")
