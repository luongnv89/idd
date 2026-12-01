#!/usr/bin/env python3
"""INVARIANT (gi-sketch.py): "This script never exits 1" -- any stdin is answered with exit 0, or
  refused with exit 3 ("never read this as proceed"), or 4.
RELIED ON AT: src/shared/scripts/gi-sketch.py:61-67 (contract), :224-237 (only
  UnicodeDecodeError / ValueError / OSError are caught around json.loads and decide).
STATUS: COUNTEREXAMPLE.
MINIMAL INPUT: stdin = 200,000 "[" characters (JSON nested deeper than the interpreter's stack).
OBSERVED: exit 1, Python traceback (RecursionError), empty stdout.
EXPECTED: exit 3 "stdin is not UTF-8 JSON".
CONSEQUENCE: crash with traceback instead of exit 3; a caller that treats "not 3" as "script
  unavailable, do it by hand" skips the deterministic check.  Low reachability: the ledger is
  orchestrator-built and "types" / "excerpt" are strings, so depth has to come from a malformed
  ledger.  Also probed without finding another exit-1 path: 4301-digit integers, lone surrogates,
  NaN, non-UTF-8 bytes, wrong JSON types in every field, empty input (all exit 0 or 3).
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

SURROGATE = chr(92) + "ud800"
probes = {
    "200000-deep array": b"[" * 200000,
    "4301-digit number": b'{"recommended":1,"options":[{"number":' + b"1" * 4301 + b'}]}',
    "lone surrogate": ('{"recommended":1,"options":[{"number":1,"shape":"' + SURROGATE + '","callers":[{"id":"' + SURROGATE + '"}]}]}').encode(),
    "NaN": b'{"recommended":NaN,"options":[{"number":1}]}',
    "invalid utf-8": b'{"recommended":1,"options":[{"number":1,"shape":"\xff"}]}',
    "wrong types": b'{"recommended":1,"options":[{"number":1,"shape":[],"types":{},"callers":[{"kind":[],"id":{},"transition":7,"check":{"exit":"0","excerpt":[]}},{"kind":"invalid","check":[]}]},{"number":2,"callers":"x"}]}',
    "empty": b"",
}
hits = []
for label, stdin in probes.items():
    code, out, err = cli("gi-sketch.py", [], stdin)
    tail = err.strip().splitlines()[-1][:100] if err.strip() else out.strip()[:100]
    print(f"{label}: exit {code}; {tail}")
    if code not in (0, 3, 4):
        hits.append(label)
if hits:
    print("COUNTEREXAMPLE: exit 1 with a traceback on:", ", ".join(hits))
    sys.exit(1)
print("HOLDS")
