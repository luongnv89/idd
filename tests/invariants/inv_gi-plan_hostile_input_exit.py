#!/usr/bin/env python3
r"""INVARIANT (gi-plan.py): "This script never exits 1" -- stdin or an --issue file that is not
  UTF-8 JSON is exit 3, and a label of the wrong type is ignored, not a crash.
RULE: every JSON read (stdin and --issue) goes through _json(), which maps ValueError (the
  4300-digit integer limit and a lone surrogate's UnicodeEncodeError included) and RecursionError
  to InvalidInput; the parsed value is re-encoded as UTF-8 there, so a \u escape that decodes to
  a lone surrogate never reaches body_hash() or stdout. check keeps only string label names.
STATUS: FIXED (regression test).
INPUTS: render-plan, check and conform with 200000-deep arrays and objects and 5000-digit integers;
  render-plan with a lone high (U+D800) or low (U+DC80) surrogate in body, a criterion's text,
  option.name and a task; render-plan --issue FILE with a deep file and with a surrogate body;
  check with a surrogate body; check with a label (and a label name) that is an array or an
  object. Each under a UTF-8 and the C locale.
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


BODY = "## Acceptance Criteria\n- [ ] first thing\n- [ ] second thing\n"
PLAN = {"body": BODY, "criteria": [{"id": "AC1", "text": "first thing"}, {"id": "AC2", "text": "second thing"}],
        "option": {"name": "n", "summary": "s", "files_to_modify": [{"path": "a.py", "changes": "c"}],
                   "criteria_covered": ["AC1", "AC2"], "test_strategy": "t", "risk_details": "r"},
        "tasks": [{"task": "t", "criteria": ["AC1", "AC2"], "files": ["a.py"]}]}
ISSUE = {"body": BODY, "labels": [{"name": "plan-approved"}], "comments": []}
CHECK = ["check", "--login", "me"]


def mutate(base, path, value):
    data = json.loads(json.dumps(base))
    node = data
    for step in path[:-1]:
        node = node[step]
    node[path[-1]] = value
    return json.dumps(data).encode()


CASES = [(f"{label} ({mode[0]})", mode, stdin, 3, None, None)
         for mode in (["render-plan"], CHECK, ["conform"]) for label, stdin in {**DEEP, **BIG}.items()]
CASES.append(("deep --issue file", ["render-plan", "--issue", "{D}/issue.json"],
              mutate(PLAN, ("body",), None), 3, {"issue.json": DEEP["200000-deep array"]}, None))
for sur in SURROGATES:
    tag = f"U+{ord(sur):04X}"
    for path in (("body",), ("criteria", 0, "text"), ("option", "name"), ("tasks", 0, "task")):
        CASES.append((f"{tag} in render-plan {'.'.join(map(str, path))}", ["render-plan"],
                      mutate(PLAN, path, sur + "x"), 3, None, None))
    CASES.append((f"{tag} in the --issue body", ["render-plan", "--issue", "{D}/issue.json"],
                  json.dumps(PLAN).encode(), 3, {"issue.json": mutate(ISSUE, ("body",), sur)}, None))
    CASES.append((f"{tag} in the check body", CHECK, mutate(ISSUE, ("body",), sur), 3, None, None))
for kind, value in (("array", ["x"]), ("object", {"a": 1})):
    CASES.append((f"label that is an {kind} (check)", CHECK, mutate(ISSUE, ("labels", 0), value), 0, None, None))
    CASES.append((f"label name that is an {kind} (check)", CHECK,
                  mutate(ISSUE, ("labels", 0, "name"), value), 0, None, None))

if __name__ == "__main__":
    violations = check("gi-plan.py", CASES)
    if violations:
        print("COUNTEREXAMPLE: wrong exit code on: " + ", ".join(violations))
        sys.exit(1)
    print("FIXED: gi-plan exits 3 on deep, huge-number and lone-surrogate JSON and ignores a non-string label")
