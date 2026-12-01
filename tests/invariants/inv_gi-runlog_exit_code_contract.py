#!/usr/bin/env python3
r"""INVARIANT: gi-runlog.py exits only 0, 2, 3 or 4: an unusable record is exit 3
("nothing was written"), a failed write exit 4; never a traceback / exit 1
(docstring lines 60-68; main's own comment at 839-842 makes the same argument
for undecodable stdin).

RELIED ON AT: src/shared/scripts/gi-runlog.py:461 render() uses
ensure_ascii=False; line 863 print(line) and line 467 fh.write(line) then encode
to UTF-8. json.loads accepts a lone surrogate escape, UTF-8 does not encode it,
and UnicodeEncodeError is a ValueError -- caught neither by "except RecordError"
(857, 898) nor by "except OSError" (901).

STATUS: COUNTEREXAMPLE.
Minimal input (stdin, pure ASCII; the mode value ends in a lone high-surrogate
ESCAPE, i.e. the six characters backslash-u-d-8-3-d -- what a JSON string looks
like when it was cut in the middle of an emoji's surrogate pair):
  {"issue":1,"mode":"a<backslash>ud83d","skill":"issue-resolver","outcome":"failed","pr":null}
Observed: --echo   -> UnicodeEncodeError traceback, exit 1, nothing printed
          --append -> UnicodeEncodeError traceback, exit 1, an EMPTY log file is created
Expected: exit 3 with "invalid record" (or the character escaped), nothing written.

CONSEQUENCE: the resolver's run record is lost with a code no call site
classifies (the skill prose handles 3 = fix the record, 4 = best-effort skip);
with --echo the orchestrator receives no normalized line at all.
Reachability: a model-written JSON string truncated inside an astral character.

Exit 0 = both modes stayed inside 0/2/3/4; exit 1 = counterexample reproduced.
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

import tempfile

BACKSLASH = chr(92)
STDIN = ('{"issue":1,"mode":"a' + BACKSLASH + 'ud83d","skill":"issue-resolver",'
         '"outcome":"failed","pr":null}').encode("ascii")


def main():
    violations = 0
    with tempfile.TemporaryDirectory(prefix="inv-runlog-") as workdir:
        log = os.path.join(workdir, "runs.jsonl")
        for label, args in (("--echo", ["--echo"]), ("--append", ["--append", "--path", log])):
            code, out, err = cli("gi-runlog", args, STDIN)
            print(f"{label}: stdin={STDIN.decode()!r}")
            print(f"    exit={code} stdout={out.strip()!r} stderr-last={last_line(err)!r}")
            violations += code not in (0, 2, 3, 4)
        if os.path.exists(log):
            print(f"    log file after --append: exists, {os.path.getsize(log)} bytes")
    if violations:
        print(f"COUNTEREXAMPLE: {violations} of 2 modes exited outside 0/2/3/4 (expected exit 3)")
        return 1
    print("holds: both modes exited inside 0/2/3/4")
    return 0


if __name__ == "__main__":
    sys.exit(main())
