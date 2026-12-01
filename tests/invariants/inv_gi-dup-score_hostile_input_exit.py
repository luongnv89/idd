#!/usr/bin/env python3
r"""INVARIANT (gi-dup-score.py): "Exit codes: 0 scored; 2 usage; 3 invalid input; 4 backlog
  unavailable" -- a hostile request or backlog never exits 1.
RULE: read_request() and load_issue_file() map ValueError (the 4300-digit integer limit, a
  non-UTF-8 file and a lone surrogate included) and RecursionError to InvalidInput (exit 3);
  _gh_issue_list() maps the same to Unavailable (exit 4), and a snapshot holding one falls
  through to that live fetch. _printable() re-encodes each parsed value as UTF-8, so a \u escape
  that decodes to a lone surrogate never reaches the ensure_ascii=False output. The
  medium-context loop skips a backlog row whose number is not an int, as scoring already does.
STATUS: FIXED (regression test).
INPUTS: stdin of 200000-deep arrays and objects and 5000-digit integers; a batch request with a
  lone surrogate in a title; an --issues-from file that is deep, has a 5000-digit integer, is not
  UTF-8, has a row whose number is an array or object, or has a lone high (U+D800) or low (U+DC80)
  surrogate in a body or label; the same number and surrogate rows printed by a fake gh, live and
  with --snapshot; and a snapshot cached with a surrogate label read while gh prints clean rows
  (exit 0: the live fetch answers). Each under a UTF-8 and the C locale. Never calls the real gh.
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


REQUEST = json.dumps({"items": [{"title": "Fix login crash on mobile", "keywords": ["login", "crash"],
                                 "index": 1, "type": "bug"}], "mode": "create"}).encode()
ISSUE = {"number": 7, "title": "Fix login crash on mobile", "body": "login crash", "labels": [{"name": "bug"}]}
FROM = ["--issues-from", "{D}/issues.json"]


def backlog(key=None, value=None, label=False):
    row = json.loads(json.dumps(ISSUE))
    if label:
        row["labels"] = [{"name": value}]
    elif key:
        row[key] = value
    return json.dumps([row]).encode()


CASES = [(f"stdin {label}", FROM, stdin, 3, {"issues.json": b"[]"}, None) for label, stdin in {**DEEP, **BIG}.items()]
for name, data in {**DEEP, **BIG, "non-UTF-8 byte": b"\xff[]"}.items():
    CASES.append((f"--issues-from {name}", FROM, REQUEST, 3, {"issues.json": data}, None))
for kind, value in (("array", [7]), ("object", {"n": 7})):
    CASES.append((f"--issues-from number is an {kind}", FROM, REQUEST, 0, {"issues.json": backlog("number", value)}, None))
    CASES.append((f"gh number is an {kind}", [], REQUEST, 0, None, backlog("number", value)))
    CASES.append((f"gh number is an {kind} (--snapshot)", ["--snapshot"], REQUEST, 0, None, backlog("number", value)))
for sur in SURROGATES:
    tag = f"U+{ord(sur):04X}"
    batch = json.dumps({"items": [{"title": sur + " login crash"}, {"title": "login crash"}], "mode": "batch"}).encode()
    CASES.append((f"{tag} in a batch title", FROM, batch, 3, {"issues.json": b"[]"}, None))
    for where, rows in (("body", backlog("body", sur)), ("label", backlog(value=sur, label=True))):
        CASES.append((f"{tag} in an --issues-from {where}", FROM, REQUEST, 3, {"issues.json": rows}, None))
        CASES.append((f"{tag} in a gh {where}", [], REQUEST, 4, None, rows))
        CASES.append((f"{tag} in a gh {where} (--snapshot)", ["--snapshot"], REQUEST, 4, None, rows))


def bad_snapshot_falls_through():
    """A snapshot cached by gi-backlog.py with a surrogate label, then a clean live gh: exit 0."""
    bad = []
    for locale in LOCALES:
        for sur in SURROGATES:
            label = f"U+{ord(sur):04X} label in a cached snapshot, clean gh (--snapshot) [{locale}]"
            workdir = tempfile.mkdtemp(prefix="idd-hostile-")
            try:
                run("gi-backlog.py", [], b"", locale, workdir, backlog(value=sur, label=True))
                cached = os.path.isdir(os.path.join(workdir, ".idd", "cache")) and any(
                    name.startswith("backlog-open-") for name in os.listdir(os.path.join(workdir, ".idd", "cache")))
                code, err = run("gi-dup-score.py", ["--snapshot"], REQUEST, locale, workdir, backlog())
            finally:
                shutil.rmtree(workdir, ignore_errors=True)
            ok = cached and code == 0 and "Traceback" not in err
            print(f"{'ok' if ok else 'VIOLATION'} {label}: snapshot written {cached}, exit {code} (want 0)")
            if not ok:
                bad.append(label)
    return bad


if __name__ == "__main__":
    violations = check("gi-dup-score.py", CASES) + bad_snapshot_falls_through()
    if violations:
        print("COUNTEREXAMPLE: wrong exit code on: " + ", ".join(violations))
        sys.exit(1)
    print("FIXED: gi-dup-score exits 3 or 4 on deep, huge-number, non-UTF-8 and lone-surrogate input and skips a non-int number")
