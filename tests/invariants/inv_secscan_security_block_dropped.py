#!/usr/bin/env python3
r"""INVARIANT (gi-secscan): a .idd.yml whose security: block sets
extra_secret_value_pattern either applies that pattern or fails the run
(exit 3) -- the block is never silently ignored ("a scan configured wrongly has
not run, so its silence means nothing", gi-secscan.py:133-136).

Relied on at: src/shared/scripts/gi-secscan.py:684-685 (_SECTION_RE, _ENTRY_RE)
and parse_security_config, lines 712-734, which skips every line it does not
recognise.

STATUS: COUNTEREXAMPLE.  Three ordinary YAML spellings make the parser drop or
corrupt the block with exit 0, verdict clean and policy_source "file:...":
  1. a trailing comment on the header     security: # scan policy
  2. a UTF-8 BOM before the header        (what Windows editors write)
  3. a trailing comment on an unquoted value  ...: acme_live_[A-Za-z0-9]+ # acme
     (the comment becomes part of the regex, which then matches nothing)
gi-config's parser refuses all three (ParseError), so the two readers of one
file disagree.  Exit 1 = reproduced.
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
            print("%-34s exit %d verdict %-5s parsed %r | %s"
                  % (label, rc, verdict, sec.parse_security_config(text), other))
            if label != VARIANTS[0][0] and rc == 0 and verdict == "clean":
                dropped.append(label)
        if dropped:
            print("COUNTEREXAMPLE: the configured secret pattern was silently not applied for:", dropped)
            return 1
        print("claim holds for %d spellings" % (len(VARIANTS) - 1))
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
