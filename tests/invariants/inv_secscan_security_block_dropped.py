#!/usr/bin/env python3
r"""INVARIANT (gi-secscan): a .idd.yml whose security: block sets
extra_secret_value_pattern either applies that pattern or fails the run
(exit 3) -- the block is never silently ignored ("a scan configured wrongly has
not run, so its silence means nothing", gi-secscan.py:133-136).

Enforced at: src/shared/scripts/gi-secscan.py parse_security_config and
_parse_scalar.  A leading UTF-8 BOM is dropped, `security:` may carry a trailing
comment (anything else after it is exit 3), and an unquoted value carrying a
` #` comment is exit 3 rather than read as part of the regex.

This test scans a file holding an acme_live_ key under three ordinary YAML
spellings of the same block:
  1. a trailing comment on the header     security: # scan policy
  2. a UTF-8 BOM before the header        (what Windows editors write)
  3. a trailing comment on an unquoted value  ...: acme_live_[A-Za-z0-9]+ # acme
and checks that none of them ends in exit 0 with verdict clean: the pattern
either applies (block) or the run stops (exit 3).  gi-config's own reading is
printed beside it for comparison.  Exit 0 = the rule holds; exit 1 = a spelling
silently dropped the pattern (regression).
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

GOOD = 'security:\n  extra_secret_value_pattern: "acme_live_[A-Za-z0-9]{24,}"\n'
VARIANTS = (
    ("baseline (no comment)", GOOD),
    ("comment on the section header",
     'security: # scan policy\n  extra_secret_value_pattern: "acme_live_[A-Za-z0-9]{24,}"\n'),
    ("UTF-8 BOM before the header", chr(0xFEFF) + GOOD),
    ("comment after an unquoted value",
     "security:\n  extra_secret_value_pattern: acme_live_[A-Za-z0-9]+ # acme keys\n"),
)


def main():
    sec = load("gi-secscan")
    cfg = load("gi-config")
    tmp = scratch()
    dropped = []
    try:
        with open(os.path.join(tmp, "t.txt"), "wb") as fh:
            fh.write(b"acme_live_" + b"A" * 24 + b"\n")
        for label, text in VARIANTS:
            with open(os.path.join(tmp, "v.yml"), "w", encoding="utf-8") as fh:
                fh.write(text)
            rc, out, err = cli("gi-secscan", ["--config", "v.yml", "--quiet", "t.txt"], cwd=tmp)
            verdict = json.loads(out)["verdict"] if out.strip() else last_line(err)
            try:
                other = "gi-config reads %r" % cfg._parse_config_mapping(text, "v.yml")
            except cfg.ParseError as exc:
                other = "gi-config refuses: %s" % exc
            try:
                parsed = sec.parse_security_config(text)
            except sec.InvalidInput as exc:
                parsed = "refused: %s" % exc
            print("%-34s exit %d verdict %-5s parsed %r | %s"
                  % (label, rc, verdict, parsed, other))
            if label != VARIANTS[0][0] and rc == 0 and verdict == "clean":
                dropped.append(label)
        if dropped:
            print("REGRESSION: the configured secret pattern was silently not applied for:", dropped)
            return 1
        print("FIXED: a security: block is applied or the run stops, for %d spellings" % (len(VARIANTS) - 1))
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
