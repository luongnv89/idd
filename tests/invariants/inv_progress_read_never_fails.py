#!/usr/bin/env python3
"""INVARIANT (gi-progress.py): "--read ... Never fails on record content: absent, corrupt and
  expired are answers" -- any bytes in a record file yield exit 0 with a status, and one bad
  record cannot stop work on a DIFFERENT record.
RULE: load() reads a record file that is nested deeper than the interpreter's stack as
  `corrupt` (RecursionError is caught with OSError and ValueError), a record whose content
  cannot be screened (a lone surrogate escape, nesting too deep) is `corrupt` too, and the
  expiry sweep skips such a file instead of failing.
STATUS: FIXED (regression test).
INPUTS: a record file .git/idd/progress/issue-resolver-7.json holding 200,000 "[" characters;
  sibling input (pins the screen path): issue-resolver-9.json, a valid record whose
  research.note string is rewritten to the escape <backslash>ud800 (a lone surrogate).
CHECKS: --read 7 is exit 0 with status corrupt; --list is exit 0 and reports 7 as corrupt;
  --start for issue 7 and for the unrelated issue 8 are exit 0; --read 9 is exit 0, corrupt.
"""
import importlib.util
import json
import os
import subprocess
import sys

sys.dont_write_bytecode = True
ROOT = os.environ.get("IDD_PROP_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "src", "shared", "scripts")


def load(name):
    """Import the real script (never a re-typed model of it)."""
    spec = importlib.util.spec_from_file_location(
        name.replace("-", "_"), os.path.join(SCRIPTS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cli(script, args, stdin=b"", cwd=None, env=None):
    """Run the real CLI; returns (exit code, stdout, stderr)."""
    e = {k: v for k, v in os.environ.items() if not k.startswith("IDD_")}
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    e.update(env or {})
    p = subprocess.run([sys.executable, "-B", os.path.join(SCRIPTS, script)] + list(args),
                       input=stdin, capture_output=True, cwd=cwd, env=e)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")

import tempfile

with tempfile.TemporaryDirectory(prefix="inv-progress-") as tmp:
    for cmd in (["init", "-q", "-b", "main"],
                ["-c", "user.email=a@b.c", "-c", "user.name=n", "commit", "-q", "--allow-empty",
                 "-m", "x"]):
        subprocess.run(["git", "-C", tmp] + cmd, check=True, capture_output=True)
    seven = ["--skill", "issue-resolver", "--number", "7"]
    eight = ["--skill", "issue-resolver", "--number", "8"]
    nine = ["--skill", "issue-resolver", "--number", "9"]
    assert cli("gi-progress.py", ["--start"] + seven, b"{}", cwd=tmp)[0] == 0
    assert cli("gi-progress.py", ["--start"] + nine, b'{"research": {"note": "tests/x"}}', cwd=tmp)[0] == 0
    store = os.path.join(tmp, ".git", "idd", "progress")
    with open(os.path.join(store, "issue-resolver-7.json"), "w") as fh:
        fh.write("[" * 200000)
    nine_path = os.path.join(store, "issue-resolver-9.json")
    with open(nine_path, encoding="utf-8") as fh:
        text = fh.read()
    with open(nine_path, "w", encoding="utf-8") as fh:
        fh.write(text.replace('"tests/x"', '"' + chr(92) + 'ud800"'))
    results = {
        "--read 7": cli("gi-progress.py", ["--read"] + seven, cwd=tmp),
        "--list": cli("gi-progress.py", ["--list"], cwd=tmp),
        "--read 9 (lone surrogate)": cli("gi-progress.py", ["--read"] + nine, cwd=tmp),
        "--start 7": cli("gi-progress.py", ["--start"] + seven, b"{}", cwd=tmp),
        "--start 8 (unrelated)": cli("gi-progress.py", ["--start"] + eight, b"{}", cwd=tmp),
    }
    control = cli("gi-progress.py", ["--clear"] + seven, cwd=tmp)
    after = cli("gi-progress.py", ["--start"] + eight, b"{}", cwd=tmp)
for label, (code, out, err) in results.items():
    print(f"{label}: exit {code}; {(err.strip() or out.strip())[:120]}")
print("--clear 7: exit", control[0], "; then --start 8: exit", after[0])
ok = all(code == 0 for code, _, _ in results.values())
if ok:
    rows = {r["number"]: r["status"] for r in json.loads(results["--list"][1])["records"]}
    ok = (json.loads(results["--read 7"][1])["status"] == "corrupt" and rows.get(7) == "corrupt"
          and json.loads(results["--read 9 (lone surrogate)"][1])["status"] == "corrupt")
if not ok:
    print("COUNTEREXAMPLE: record content made --read/--list/--start fail, or was not read as corrupt")
    sys.exit(1)
print("FIXED: --read, --list and --start answer exit 0 on any record content; a bad record reads as corrupt")
