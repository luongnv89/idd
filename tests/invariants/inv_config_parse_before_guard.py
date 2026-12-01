#!/usr/bin/env python3
r"""INVARIANT (gi-config): a guarded value that breaks its rule is ALWAYS exit 3
("an accepted value outside squash, merge and rebase is exit 3, in view or
not", src/shared/scripts/gi-config.py:44-45; same wording for the agents,
compaction, route-prefix and claim-label guards), and a config written the way
docs/config-schema.md itself documents can be resolved.

Relied on at: gi-config.py:469-474 -- on a host without PyYAML any YAML the
restricted parser does not model raises Unavailable (exit 4, "degrade") before
merge() and its guards (lines 730-790) ever run.  Callers treat exit 4 as "read
.idd.yml by hand" (issue-resolver SKILL.source.md:55), a path with no guard.

STATUS: COUNTEREXAMPLE on a host without PyYAML (this one).
  1. review.traceability_exempt_labels: []   -- the schema's own spelling
     ("Set to [] to disable label-based exemption", config-schema.md:270) is
     exit 4, not exit 0.
  2. review.merge_method: "squash --admin" plus one trailing comment anywhere
     in the file is exit 4, not exit 3: the parse failure masks the invalid
     value, and the stop becomes a degrade.
With PyYAML importable both files load and case 2 is exit 3, so the gate
depends on an undeclared optional dependency.  Exit 1 = reproduced; exit 0 =
not reproduced (for example PyYAML is installed).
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


def main():
    has_yaml = subprocess.run([sys.executable, "-c", "import yaml"], capture_output=True).returncode == 0
    print("PyYAML importable by this interpreter:", has_yaml)
    tmp = scratch()
    try:
        def run(text):
            with open(os.path.join(tmp, ".idd.yml"), "w") as fh:
                fh.write(text)
            rc, out, err = cli("gi-config", ["--schema", SCHEMA], cwd=tmp)
            return rc, last_line(err)

        doc = "review:\n  traceability_exempt_labels: []\n"
        bad_plain = 'review:\n  merge_method: "squash --admin"\n'
        bad_commented = 'review:\n  merge_method: "squash --admin"\n  auto_merge: false # keep manual\n'
        r_doc, r_plain, r_masked = run(doc), run(bad_plain), run(bad_commented)
        print("1. %r\n   -> exit %d  %s" % (doc, r_doc[0], r_doc[1]))
        print("2a. %r\n   -> exit %d  %s" % (bad_plain, r_plain[0], r_plain[1]))
        print("2b. %r\n   -> exit %d  %s" % (bad_commented, r_masked[0], r_masked[1]))
        found = []
        if r_doc[0] != 0:
            found.append("schema-documented [] is not resolvable (exit %d)" % r_doc[0])
        if r_plain[0] == 3 and r_masked[0] != 3:
            found.append("invalid merge_method is exit %d, not 3, once the file holds a comment" % r_masked[0])
        if found:
            print("COUNTEREXAMPLE:", "; ".join(found))
            return 1
        print("claim holds")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
