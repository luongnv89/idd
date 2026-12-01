#!/usr/bin/env python3
r"""INVARIANT (gi-config): each key of .idd.yml is given once, where it appears to
be given -- a duplicate, a child indented under a scalar, or a key with no
value is rejected or reported, never resolved silently ("unsupported YAML
raises rather than silently producing a wrong value",
src/shared/scripts/gi-config.py:245-247).

Enforced in gi-config.py: the restricted parser raises DuplicateKey (exit 3)
for a path given twice or a key indented unlike its siblings, and records a
key with no value and nothing under it as null; with PyYAML, a SafeLoader
subclass refuses a mapping key given twice (safe_load keeps the last one).
Silently, a person reading the first occurrence saw auto_merge: false while
the effective value merged.

The test runs four files through the CLI and asserts none resolves silently to
the surprising value:
  1. review.auto_merge: false ... auto_merge: true;
  2. a second review: section later in the file;
  3. "max_cycles: 2" followed by a deeper-indented "auto_merge: true";
  4. "traceability_exempt_labels:" with no value (YAML null), which kept the
     default ["refactor", "chore"].
Exit 0 = each is refused or reported; exit 1 = one resolved silently.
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
    ("duplicate key", "review:\n  auto_merge: false\n  auto_merge: true\n", "review.auto_merge", "true"),
    ("duplicate section", "review:\n  auto_merge: false\nresolver:\n  require_plan: true\nreview:\n  auto_merge: true\n",
     "review.auto_merge", "true"),
    ("child under a scalar", "review:\n  max_cycles: 2\n    auto_merge: true\n", "review.auto_merge", "true"),
    ("key with no value", "review:\n  traceability_exempt_labels:\n  auto_merge: false\n",
     "review.traceability_exempt_labels", '["refactor", "chore"]'),
)


def main():
    tmp = scratch()
    silent = []
    try:
        for label, text, key, surprising in CASES:
            with open(os.path.join(tmp, ".idd.yml"), "w") as fh:
                fh.write(text)
            rc, out, err = cli("gi-config", ["--schema", SCHEMA, "--key", key], cwd=tmp)
            print("%-22s %r\n   -> exit %d  %s = %s  stderr %r" % (label, text, rc, key, out.strip(), err.strip()))
            if rc == 0 and out.strip() == surprising and not err.strip():
                silent.append(label)
        if silent:
            print("COUNTEREXAMPLE: resolved silently:", silent)
            return 1
        print("FIXED: each key is given once, where it appears; duplicates and misindented keys are exit 3")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
