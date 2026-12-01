#!/usr/bin/env python3
r"""INVARIANT (gi-plan-map.py): every invalid render input is exit 3 with a "✗ gi-plan-map:" line
  and nothing rendered; nothing exits 1.
RULE: load() maps the parse's ValueError (the 4300-digit integer limit included) and
  RecursionError to die(); it then re-encodes the parsed input as UTF-8, so a \u escape that
  decodes to a lone surrogate is refused as "input is not valid UTF-8" before render() runs. Under
  the C locale stdout's surrogateescape would otherwise write such a value as a raw byte.
STATUS: FIXED (regression test).
INPUTS: 200000-deep arrays and objects, 5000-digit integers, and the plan-map fixture with a lone
  high (U+D800) or low (U+DC80) surrogate in plan_path, baseline, a phase id, title and goal, a
  task title, a deferred row and critical_path; each under a UTF-8 and the C locale.
  Control: the unmodified fixture renders (exit 0).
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


with open(os.path.join(ROOT, "tests", "fixtures", "plan-map", "input.json"), encoding="utf-8") as fh:
    BASE = json.load(fh)


def with_value(path, value):
    """The fixture with one string replaced (a list index or dict key per path step)."""
    data = json.loads(json.dumps(BASE))
    node = data
    for step in path[:-1]:
        node = node[step]
    node[path[-1]] = value
    return json.dumps(data).encode()


FIELDS = [("plan_path",), ("baseline",), ("phases", 0, "id"), ("phases", 0, "title"), ("phases", 0, "goal"),
          ("phases", 0, "tasks", 0, "title"), ("critical_path",), ("deferred",)]
CASES = [(label, [], stdin, 3, None, None) for label, stdin in {**DEEP, **BIG}.items()]
for sur in SURROGATES:
    for path in FIELDS:
        value = sur + "x"
        if path == ("critical_path",):
            value = [value]
        elif path == ("deferred",):
            value = [{"id": "D1", "severity": "low", "why": value, "revisit": "later"}]
        CASES.append((f"U+{ord(sur):04X} in {'.'.join(map(str, path))}", [], with_value(path, value), 3, None, None))
CASES.append(("unmodified fixture (control)", [], json.dumps(BASE).encode(), 0, None, None))

if __name__ == "__main__":
    violations = check("gi-plan-map.py", CASES)
    if violations:
        print("COUNTEREXAMPLE: wrong exit code on: " + ", ".join(violations))
        sys.exit(1)
    print("FIXED: gi-plan-map exits 3 on deep, huge-number and lone-surrogate input")
