#!/usr/bin/env python3
r"""INVARIANT: gi-runlog.py exits only 0, 2, 3 or 4: an unusable record is exit 3
("nothing was written"), a failed write exit 4; never a traceback / exit 1.

THE RULE: in src/shared/scripts/gi-runlog.py, render() raises RecordError on a
string UTF-8 cannot encode (a lone surrogate), and main() renders before any
rotation or write, so the record is exit 3 with nothing written; json.loads
failures on stdin -- a JSON syntax error, an integer past Python's 4300-digit
limit (a plain ValueError) and nesting past the recursion limit (RecursionError)
-- are exit 3. The log readers (--failure-streak, --append-once's dedup scan)
skip a line whose parse raises either one, as they skip any malformed line.

STATUS: COUNTEREXAMPLE, now a regression test. Original input (stdin, pure ASCII;
the mode value ends in a lone high-surrogate ESCAPE, i.e. the six characters
backslash-u-d-8-3-d -- a JSON string cut in the middle of an emoji's surrogate
pair):
  {"issue":1,"mode":"a<backslash>ud83d","skill":"issue-resolver","outcome":"failed","pr":null}
It used to exit 1 with a UnicodeEncodeError traceback under --echo and --append,
and --append left an empty log file behind.

WHAT THIS CHECKS:
  1. The original input under --echo and --append -> exit 3, no log file created.
  2. Stdin with a 5000-digit integer, and stdin nested 200,000 objects deep,
     under --echo -> exit 3.
  3. A log holding a line nested 200,000 objects deep -> --failure-streak and
     --append-once exit inside 0/2/3/4.

Exit 0 = every mode stayed inside 0/2/3/4; exit 1 = the rule is broken.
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
BIG_INT = ('{"issue":' + "9" * 5000 + ',"mode":"a","skill":"issue-resolver",'
           '"outcome":"failed","pr":null}').encode("ascii")
DEEP = b'{"a":' * 200000 + b"1" + b"}" * 200000
RECORD = (b'{"event_id":"e1","issue":1,"mode":"a","skill":"issue-resolver",'
          b'"outcome":"failed","pr":null}')


def main():
    violations = 0
    with tempfile.TemporaryDirectory(prefix="inv-runlog-") as workdir:
        log = os.path.join(workdir, "runs.jsonl")
        for label, args in (("--echo", ["--echo"]), ("--append", ["--append", "--path", log])):
            code, out, err = cli("gi-runlog", args, STDIN)
            print(f"{label}: stdin={STDIN.decode()!r}")
            print(f"    exit={code} stdout={out.strip()!r} stderr-last={last_line(err)!r}   (expected 3)")
            violations += code != 3
        if os.path.exists(log):
            print(f"    log file after --append: exists, {os.path.getsize(log)} bytes   (expected none)")
            violations += 1
        for label, stdin in (("5000-digit integer", BIG_INT), ("200,000-deep nesting", DEEP)):
            code, _, err = cli("gi-runlog", ["--echo"], stdin)
            print(f"--echo, stdin with a {label}: exit={code} stderr-last={last_line(err)[:90]!r}   (expected 3)")
            violations += code != 3
        with open(log, "wb") as handle:
            handle.write(DEEP + b"\n")
        for label, args, stdin in (("--failure-streak", ["--failure-streak", "1", "--path", log], b""),
                                   ("--append-once", ["--append-once", "--path", log], RECORD)):
            code, _, err = cli("gi-runlog", args, stdin)
            print(f"{label}, log with a 200,000-deep line: exit={code} stderr-last={last_line(err)[:90]!r}")
            violations += code not in (0, 2, 3, 4)
    if violations:
        print(f"COUNTEREXAMPLE: {violations} probe(s) exited outside the expected code")
        return 1
    print("FIXED: an unusable record is exit 3 with nothing written, and no probe exits outside 0/2/3/4")
    return 0


if __name__ == "__main__":
    sys.exit(main())
