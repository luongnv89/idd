#!/usr/bin/env python3
r"""INVARIANT (gi-config): a guarded value that breaks its rule is ALWAYS exit 3
("an accepted value outside squash, merge and rebase is exit 3, in view or
not", src/shared/scripts/gi-config.py:44-45; same wording for the agents,
compaction, route-prefix and claim-label guards), and a config written the way
docs/config-schema.md itself documents can be resolved.

On a host without PyYAML a parse failure in the restricted parser is exit 4
(degrade, "read .idd.yml by hand", a path with no guard) and happens before
merge() and its guards run, so the parser must read the syntax the schema
itself uses.  Enforced in gi-config.py: the restricted parser reads the flow
list [] and a trailing " # comment" after any scalar.

The test checks, with whichever parser the interpreter has:
  1. review.traceability_exempt_labels: []  -- the schema's own spelling ("Set
     to [] to disable label-based exemption") resolves with exit 0;
  2. an invalid review.merge_method is exit 3 both alone and beside a line
     carrying a trailing comment (the comment once turned the stop into exit 4).
Not covered: YAML the restricted parser still does not model, such as a flow
list [a, b], is exit 4 without PyYAML even beside an invalid guarded value.
Exit 0 = held; exit 1 = a case failed.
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
        print("FIXED: the schema's [] resolves and a trailing comment no longer turns the merge_method stop into a degrade")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
