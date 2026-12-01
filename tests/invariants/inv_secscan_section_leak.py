#!/usr/bin/env python3
r"""INVARIANT (gi-secscan): only keys written under the security: section are read
as security.* -- in particular allow_pattern, which switches scanning off for
every path it matches.

Enforced at: src/shared/scripts/gi-secscan.py parse_security_config, where any
top-level (unindented) line ends the security block and only `security:` opens
it again.

This test uses
    security:
      max_file_size_mb: 10
    notes: x
      allow_pattern: "."
where the indented allow_pattern line sits under `notes`, not under security.
It checks that the parser does not read it as security.allow_pattern and that
the file holding a live AWS key id is still scanned and blocked.  A sibling
input nests allow_pattern under a key inside the block (security.nested.*); it
must not be read as security.allow_pattern either (it is exit 3: the parser
reads one indent level only).  Exit 0 = the
rule holds; exit 1 = a key outside the block disabled the scan (regression).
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
# Sibling: a key nested under another key inside the block is not security.*.
NESTED = 'security:\n  nested:\n    allow_pattern: "."\n'


def main():
    sec = load("gi-secscan")
    cfg = load("gi-config")
    tmp = scratch()
    leaked = []
    try:
        with open(os.path.join(tmp, "t.txt"), "wb") as fh:
            fh.write(b"AKIA" + b"A" * 16 + b"\n")
        base_rc, base_out, _ = cli("gi-secscan", ["--no-config", "--quiet", "t.txt"], cwd=tmp)
        print("without config    : exit %d %s" % (base_rc, base_out.strip()))
        for text in (TEXT, NESTED):
            with open(os.path.join(tmp, "v.yml"), "w") as fh:
                fh.write(text)
            rc, out, err = cli("gi-secscan", ["--config", "v.yml", "--quiet", "t.txt"], cwd=tmp)
            try:
                parsed = sec.parse_security_config(text)
            except sec.InvalidInput as exc:
                parsed = {"refused": str(exc)}
            try:
                other = cfg._parse_config_mapping(text, "v.yml")
            except cfg.ParseError as exc:
                other = "refused: %s" % exc
            print("config text       :", repr(text))
            print("gi-secscan parses :", parsed)
            print("gi-config parses  :", other)
            print("with this config  : exit %d %s %s" % (rc, out.strip(), last_line(err)))
            if "allow_pattern" in parsed or rc == 0:
                leaked.append(text)
        if leaked:
            print("REGRESSION: a key outside the security block disabled the scan:", leaked)
            return 1
        print("FIXED: only keys under security: are read as security.*")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
