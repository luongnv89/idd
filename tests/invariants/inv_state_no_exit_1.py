#!/usr/bin/env python3
"""INVARIANT (gi-state.py): "There is deliberately no verdict exit code 1 ... every non-zero code
  keeps its usual meaning" -- every refused input exits 3 (or 4), never a Python traceback with
  exit 1; and "--read ... Never fails: absence and corruption are both answers".
RELIED ON AT: src/shared/scripts/gi-state.py (contract in the docstring; _parse_json, the one
  parse boundary behind _read_stdin_json and _read_json_file; PID_MAX in _pid_known and the
  --pid range check in main).
RULE: input the state machinery cannot store or print -- an integer past Python's 4300-digit
  limit, nesting too deep to parse, a lone surrogate -- is refused at the parse boundary: exit 3
  with one stderr line on stdin, the {"corrupt": true} answer at exit 0 for --read on a file.
  --pid above the largest pid os.kill accepts is exit 3, and a lock that records such a pid is
  read as having no known owner, so it never wedges --lock or --lock --force.
CHECKS (the five original inputs, each must not exit 1):
  1. --init, stdin {"limit": <4301-digit integer>}        -> exit 3, nothing written.
  2. --init, stdin {"queue": [[[[ ... 200000 deep           -> exit 3, nothing written.
  3. --init, stdin {"invocation": "<backslash>ud800"}       -> exit 3, nothing written.
  4. --read on a state file holding a 4301-digit integer   -> exit 0, {"corrupt": true}.
  5. --lock --pid 4294967296                                -> exit 3; later --lock and
     --lock --force exit 0.
  Sibling inputs pinning the same fix on disk: --read on a state file holding a lone-surrogate
  escape answers corrupt at exit 0, and a lock file that already records pid 4294967296 is
  held (exit 3) for a plain --lock and reclaimed by --lock --force, never a traceback.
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
failures = []


def last_line(err, out):
    return err.strip().splitlines()[-1][:110] if err.strip() else out[:80]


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
        print(f"{label}: exit {code}; {last_line(err, out)}")
        if code != 3 or "Traceback" in err or len(err.strip().splitlines()) != 1:
            failures.append(f"{label} (exit {code})")
    leftovers = sorted(os.listdir(d)) if os.path.isdir(d) else []
    print("   files left after the three refused --init calls:", leftovers)
    if leftovers:
        failures.append(f"refused --init left {leftovers}")

    os.makedirs(d, exist_ok=True)
    state_path = os.path.join(d, "run-state.json")
    for label, body in (
        ("4 --read 4301-digit integer", '{"run_id": "a", "limit": ' + "1" * 4301 + "}"),
        ("4b --read lone surrogate", '{"run_id": "a", "mode": "' + SURROGATE + '"}'),
    ):
        with open(state_path, "w") as fh:
            fh.write(body)
        code, out, err = cli("gi-state.py", ["--read", "--dir", d])
        print(f"{label}: exit {code}; {last_line(err, out)}")
        if code != 0 or not json.loads(out or "{}").get("corrupt"):
            failures.append(f"{label} (exit {code})")
    os.unlink(state_path)

    first = cli("gi-state.py", ["--lock", "--dir", d, "--pid", "4294967296"])
    second = cli("gi-state.py", ["--lock", "--dir", d, "--pid", "1"])
    forced = cli("gi-state.py", ["--lock", "--force", "--dir", d, "--pid", "1"])
    print(f"5 --lock --pid 4294967296: exit {first[0]}; next --lock: exit {second[0]}; "
          f"--lock --force: exit {forced[0]}")
    if first[0] != 3 or second[0] != 0 or forced[0] != 0:
        failures.append("5 --pid overflow")
    cli("gi-state.py", ["--unlock", "--force", "--dir", d])

    with open(os.path.join(d, "run.lock"), "w") as fh:
        json.dump({"run_id": "old", "pid": 4294967296, "host": "h",
                   "started_at": "2999-01-01T00:00:00Z"}, fh)
    held = cli("gi-state.py", ["--lock", "--dir", d, "--pid", "1"])
    taken = cli("gi-state.py", ["--lock", "--force", "--dir", d, "--pid", "1"])
    print(f"5b lock on disk with pid 4294967296: --lock exit {held[0]}; --lock --force exit {taken[0]}")
    if held[0] != 3 or taken[0] != 0:
        failures.append("5b recorded pid overflow")

if failures:
    print("COUNTEREXAMPLE: wrong exit (1 is a traceback) on:", "; ".join(failures))
    sys.exit(1)
print("FIXED: no input exits 1; unusable JSON is exit 3 on stdin and a corrupt answer on --read")
