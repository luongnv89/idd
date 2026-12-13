#!/usr/bin/env python3
r"""INVARIANT (gi-config): an integer the resolver accepts lies inside the range
docs/config-schema.md documents for its key ("Minimum: 50 / Maximum: 100",
"integer 1..8", "Integers >= 0"), and a key documented as a list of strings
holds strings.  Skills read these values without re-checking them.

Enforced in gi-config.py: documented_rules() reads each key's range and
"list of strings" rule from the schema's own comments (Minimum / Maximum,
integer A..B, integers >= N), and merge() refuses a value of the right type
that breaks it (exit 3).  Out of range, review.confidence_threshold: 1000 let
no finding reach the threshold, and security.max_file_size_mb: 0 was accepted
here while gi-secscan refuses it.

The test runs nine out-of-range or wrong-element values through the CLI and
asserts none exits 0.  Two siblings pin the other side: each key's documented
default lies inside the range documented_rules() derives for it (so a comment
read against the wrong key would show), and the boundary values 50 and 100 of
review.confidence_threshold still resolve.  Exit 0 = held; exit 1 = a
violation.
"""

import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = os.environ.get("IDD_PROP_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "src", "shared", "scripts")


def load(name):
    """Import the real script (hyphenated file name) as a module."""
    path = os.path.join(SCRIPTS, name + ".py")
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cli(name, args, stdin=b"", cwd=None, env=None):
    """Run the real script as a subprocess; return (exit, stdout, stderr)."""
    e = dict(os.environ)
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    e.pop("IDD_AUTO_MODE", None)
    if env:
        e.update(env)
    p = subprocess.run(
        [sys.executable, "-B", os.path.join(SCRIPTS, name + ".py"), *args],
        input=stdin, capture_output=True, cwd=cwd, env=e,
    )
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def last_line(text):
    lines = text.strip().splitlines()
    return lines[-1] if lines else ""


def scratch():
    """A temp dir outside any git work tree (honours TMPDIR); callers remove it."""
    return tempfile.mkdtemp(prefix="idd-inv-")

SCHEMA = os.path.join(ROOT, "docs", "config-schema.md")
CASES = (
    ("review.confidence_threshold", "review:\n  confidence_threshold: 1000\n", "documented Minimum 50, Maximum 100"),
    ("review.max_cycles", "review:\n  max_cycles: -3\n", "documented Minimum 1, Maximum 10"),
    ("autopilot.max_iterations", "autopilot:\n  max_iterations: 0\n", "documented integer 1..50"),
    ("autopilot.max_parallel", "autopilot:\n  max_parallel: 500\n", "documented integer 1..8"),
    ("autopilot.graduate_after", "autopilot:\n  graduate_after: 1\n", "documented Integer 2..20"),
    ("review.ci_poll_interval", "review:\n  ci_poll_interval: 0\n", "documented Minimum 10, Maximum 120"),
    ("security.max_file_size_mb", "security:\n  max_file_size_mb: 0\n", "documented Minimum 1 (gi-secscan: exit 3)"),
    ("duplicate_detection.weights.keyword", "duplicate_detection:\n  weights:\n    keyword: -5\n", "documented Integers >= 0"),
    ("review.traceability_exempt_labels", "review:\n  traceability_exempt_labels:\n    - 5\n    - true\n    - null\n",
     "documented list of strings"),
)


def main():
    tmp = scratch()
    accepted = []
    try:
        for key, text, rule in CASES:
            with open(os.path.join(tmp, ".idd.yml"), "w") as fh:
                fh.write(text)
            rc, out, err = cli("gi-config", ["--schema", SCHEMA, "--key", key], cwd=tmp)
            print("%-38s -> exit %d value %-20s (%s) %s" % (key, rc, out.strip(), rule, last_line(err)))
            if rc == 0:
                accepted.append(key)
        cfg = load("gi-config")
        rules = cfg.documented_rules(cfg.Path(SCHEMA))
        defaults = cfg.load_schema(cfg.Path(SCHEMA))[0]
        outside = [k for k, (lo, hi, strings) in rules.items() if k in defaults and (
            (isinstance(defaults[k], int) and ((lo is not None and defaults[k] < lo) or (hi is not None and defaults[k] > hi)))
            or (strings and not all(isinstance(i, str) for i in defaults[k])))]
        print("documented defaults outside their derived rule:", outside, "(%d rules)" % len(rules))
        refused = []
        for edge in (50, 100):
            with open(os.path.join(tmp, ".idd.yml"), "w") as fh:
                fh.write("review:\n  confidence_threshold: %d\n" % edge)
            rc, out, err = cli("gi-config", ["--schema", SCHEMA, "--key", "review.confidence_threshold"], cwd=tmp)
            print("review.confidence_threshold: %d -> exit %d %s" % (edge, rc, out.strip()))
            if rc != 0:
                refused.append(edge)
        if accepted or outside or refused or not rules:
            print("COUNTEREXAMPLE: accepted %r, defaults outside %r, in-range refused %r" % (accepted, outside, refused))
            return 1
        print("FIXED: accepted integers lie in the documented range and lists of strings hold strings")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
