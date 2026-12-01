#!/usr/bin/env python3
"""INVARIANT (gi-premise.py): "This script never exits 1" -- any stdin is answered with exit 0, or
  refused with exit 3 ("never read this as not blocked"), or 4.
RELIED ON AT: src/shared/scripts/gi-premise.py:52-58 (contract), :190-200 (only
  UnicodeDecodeError / ValueError / OSError are caught around json.loads and decide).
STATUS: COUNTEREXAMPLE.
MINIMAL INPUT: stdin = 200,000 "[" characters (any JSON nested deeper than the interpreter's
  stack allows; a few thousand on interpreters with a 1000-frame recursion limit).
OBSERVED: exit 1, Python traceback (RecursionError is not a ValueError), empty stdout.
EXPECTED: exit 3 "stdin is not UTF-8 JSON".
CONSEQUENCE: crash with traceback instead of exit 3.  The call site reads exit 2/4 (and any
  other non-zero) as "gi-premise unavailable -- checking the ledger by hand", so the
  deterministic gate is bypassed rather than stopped.  Reachability: the ledger is built by the
  orchestrator; it needs a pathologically nested value (for example a diagnostics entry holding
  nested JSON output pasted as structure rather than as a string).  Also searched without
  finding another exit-1 path: 4301-digit integers (ValueError -> exit 3), lone surrogates,
  NaN/Infinity, non-UTF-8 bytes, wrong JSON types in every field (all exit 0 or 3).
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
    "4301-digit cycle": b'{"failures":[{"cycle":' + b"1" * 4301 + b',"premise_id":"A"}],"revisions":[]}',
    "lone surrogate id": ('{"failures":[{"cycle":1,"premise_id":"' + SURROGATE + '"}],"revisions":[]}').encode(),
    "NaN cycle": b'{"failures":[{"cycle":NaN,"premise_id":"A"}],"revisions":[]}',
    "invalid utf-8": b'{"failures":[],"revisions":[],"_x":"\xff"}',
    "wrong types": b'{"failures":[{"cycle":1,"premise_id":"A"},{"cycle":2,"premise_id":"A"}],'
                   b'"revisions":[{"resets":["A"],"after_cycle":"2","premise_id":{},"diagnostics":[1,null,{"recorded":[],"rerun":7}]}]}',
    "empty": b"",
}
hits = []
for label, stdin in probes.items():
    code, out, err = cli("gi-premise.py", [], stdin)
    tail = err.strip().splitlines()[-1][:100] if err.strip() else out.strip()[:100]
    print(f"{label}: exit {code}; {tail}")
    if code not in (0, 3, 4):
        hits.append(label)
if hits:
    print("COUNTEREXAMPLE: exit 1 with a traceback on:", ", ".join(hits))
    sys.exit(1)
print("HOLDS")
