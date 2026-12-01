#!/usr/bin/env python3
"""INVARIANT (gi-state.py): "There is deliberately no verdict exit code 1 ... every non-zero code
  keeps its usual meaning" -- every refused input exits 3 (or 4), never a Python traceback with
  exit 1; and "--read ... Never fails: absence and corruption are both answers".
RELIED ON AT: src/shared/scripts/gi-state.py:15, :28-29, :74-75 (contract), :419-421 and
  :441-444 (only json.JSONDecodeError is caught), :329 (os.kill on an unranged pid),
  :387-388 (strict UTF-8 write of text that may hold a lone surrogate), :1697 (--pid only
  checked for < 0), :1728-1736 (main catches InputError / WriteError / OSError only).
STATUS: COUNTEREXAMPLE (five minimal inputs, each exits 1 with a traceback).
  1. --init, stdin {"limit": <4301-digit integer>}        -> ValueError (int digit limit) is not
     a JSONDecodeError.
  2. --init, stdin {"queue": [[[[ ... 200000 deep           -> RecursionError.
  3. --init, stdin {"invocation": "<backslash>ud800"}       -> UnicodeEncodeError in _atomic_write
     (valid JSON; no state file and no temp file are left behind -- checked below).
  4. --read on a state file holding a 4301-digit integer   -> ValueError: "--read never fails"
     is refuted for this corruption shape (deep nesting does the same).
  5. --lock --pid 4294967296 is accepted (exit 0); every later --lock, WITH --force too,
     dies in os.kill with OverflowError.  The lock can then only leave by --unlock.
EXPECTED: exit 3 for 1-3 and 5 (invalid input), and for 4 the documented
  {"corrupt": true, ...} answer with exit 0.
CONSEQUENCE: crash with traceback instead of exit 3/0.  Callers read any non-zero exit other
  than 3 as "degrade to the prose procedure", so a refused write is performed by hand.  Case 5
  wedges --lock/--force-unlock for the directory.  Reachability: 1-3 need an unusual stdin
  (3 is one malformed escape in an issue title away); 4 needs a corrupt file; 5 needs an
  absurd --pid (the documented "$PPID" never is).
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

SURROGATE = chr(92) + "ud800"  # the six characters of a lone-surrogate JSON escape
hits = []
with tempfile.TemporaryDirectory(prefix="inv-state-") as tmp:
    d = os.path.join(tmp, "idd")
    cases = [
        ("1 --init 4301-digit limit", ["--init", "--dir", d],
         b'{"limit": ' + b"1" * 4301 + b"}"),
        ("2 --init 200000-deep queue", ["--init", "--dir", d],
         b'{"queue": ' + b"[" * 200000 + b"]" * 200000 + b"}"),
        ("3 --init lone surrogate", ["--init", "--dir", d],
         ('{"invocation": "' + SURROGATE + '"}').encode("ascii")),
    ]
    for label, args, stdin in cases:
        code, out, err = cli("gi-state.py", args, stdin)
        print(f"{label}: exit {code}; {err.strip().splitlines()[-1][:110] if err.strip() else out[:80]}")
        if code == 1:
            hits.append(label)
    leftovers = os.listdir(d) if os.path.isdir(d) else []
    print("   files left after the three refused --init calls:", leftovers)

    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "run-state.json"), "w") as fh:
        fh.write('{"run_id": "a", "limit": ' + "1" * 4301 + "}")
    code, out, err = cli("gi-state.py", ["--read", "--dir", d])
    print(f"4 --read corrupt state: exit {code}; {err.strip().splitlines()[-1][:110] if err.strip() else out[:80]}")
    if code == 1:
        hits.append("4 --read")
    os.unlink(os.path.join(d, "run-state.json"))

    first = cli("gi-state.py", ["--lock", "--dir", d, "--pid", "4294967296"])
    second = cli("gi-state.py", ["--lock", "--dir", d, "--pid", "1"])
    forced = cli("gi-state.py", ["--lock", "--force", "--dir", d, "--pid", "1"])
    print(f"5 --lock --pid 4294967296: exit {first[0]}; next --lock: exit {second[0]}; "
          f"--lock --force: exit {forced[0]}; {forced[2].strip().splitlines()[-1][:80] if forced[2].strip() else ''}")
    if second[0] == 1 or forced[0] == 1:
        hits.append("5 --pid overflow")

if hits:
    print("COUNTEREXAMPLE: exit 1 (traceback) on:", "; ".join(hits))
    sys.exit(1)
print("HOLDS: no input exited 1")
