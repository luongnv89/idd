#!/usr/bin/env python3
r"""INVARIANT (gi-config): an integer the resolver accepts lies inside the range
docs/config-schema.md documents for its key ("Minimum: 50 / Maximum: 100",
"integer 1..8", "Integers >= 0"), and a key documented as a list of strings
holds strings.  Skills read these values without re-checking them.

Relied on at: src/shared/scripts/gi-config.py:663-679 (_type_problem checks the
Python type only) and 705-711; only compaction.threshold.* has a range guard
(lines 745-756, whose comment at 193-195 says the schema's "Min/Max comments
are not enforced by the type check").

STATUS: COUNTEREXAMPLE.  Every value below is printed with exit 0.  The sharpest
one: review.confidence_threshold: 1000 (documented 50-100, config-schema.md
lines 191-197) -- no finding can reach that confidence, so the review reports
nothing.  security.max_file_size_mb: 0 is accepted here and is exit 3 in
gi-secscan (line 1119), so the two scripts disagree about one file.
Exit 1 = reproduced.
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
        if accepted:
            print("COUNTEREXAMPLE: out-of-range or wrong-element values accepted for", accepted)
            return 1
        print("claim holds for %d keys" % len(CASES))
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
