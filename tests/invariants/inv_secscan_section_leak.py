#!/usr/bin/env python3
r"""INVARIANT (gi-secscan): only keys written under the security: section are read
as security.* -- in particular allow_pattern, which switches scanning off for
every path it matches.

Relied on at: src/shared/scripts/gi-secscan.py:725-733.  inside is cleared only
by a line matching _SECTION_RE (line 684: a bare "name:" with nothing after the
colon), so a top-level key that carries a value, an anchor or a comment does
not end the security block.

STATUS: COUNTEREXAMPLE.  With
    security:
      max_file_size_mb: 10
    notes: x
      allow_pattern: "."
the indented allow_pattern line (not valid YAML under a scalar, and not under
security) is taken as security.allow_pattern: every path is skipped, the file
holding a live AWS key id is reported clean with scanned 0.  gi-config's parser
puts the same line at the top level (key `allow_pattern`, not security.*), so
the two readers of one file disagree.  Reachable wherever the
work-tree .idd.yml is the policy (any caller without --policy-ref).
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

TEXT = 'security:\n  max_file_size_mb: 10\nnotes: x\n  allow_pattern: "."\n'


def main():
    sec = load("gi-secscan")
    cfg = load("gi-config")
    tmp = scratch()
    try:
        with open(os.path.join(tmp, "v.yml"), "w") as fh:
            fh.write(TEXT)
        with open(os.path.join(tmp, "t.txt"), "wb") as fh:
            fh.write(b"AKIA" + b"A" * 16 + b"\n")
        base_rc, base_out, _ = cli("gi-secscan", ["--no-config", "--quiet", "t.txt"], cwd=tmp)
        rc, out, err = cli("gi-secscan", ["--config", "v.yml", "--quiet", "t.txt"], cwd=tmp)
        parsed = sec.parse_security_config(TEXT)
        print("config text       :", repr(TEXT))
        print("gi-secscan parses :", parsed)
        print("gi-config parses  :", cfg._parse_config_mapping(TEXT, "v.yml"))
        print("without config    : exit %d %s" % (base_rc, base_out.strip()))
        print("with this config  : exit %d %s %s" % (rc, out.strip(), last_line(err)))
        if "allow_pattern" in parsed and rc == 0:
            print("COUNTEREXAMPLE: a key outside the security block disabled the scan")
            return 1
        print("claim holds")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
