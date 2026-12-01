#!/usr/bin/env python3
r"""INVARIANT (gi-secscan): exit status 1 means "scan completed, something
blocking" and nothing else -- every other failure is 2, 3 or 4 (the exit-code
list in the gi-secscan.py docstring).  An escaped exception is a traceback and
exit 1, which a caller reads as "a real secret was found".

Enforced at: gi-secscan.py main() catches only UsageError, InvalidInput and
Unavailable, so malformed caller input is turned into InvalidInput (exit 3) at
its parse boundary: collect_targets refuses a --files-from path holding a NUL,
_parse_scalar an integer past CPython's int-string limit, load_overrides a
--config-json that raises ValueError or RecursionError, and _compile a regex
that raises RecursionError or OverflowError.

This test runs each of those inputs through the CLI and checks that none of
them exits 1 without a block verdict on stdout.  Exit 0 = the rule holds;
exit 1 = an input crashed to exit 1 (regression).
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

def main():
    tmp = scratch()
    bad = []
    try:
        with open(os.path.join(tmp, "t.txt"), "wb") as fh:
            fh.write(b"clean\n")
        with open(os.path.join(tmp, "big.yml"), "w") as fh:
            fh.write("security:\n  max_file_size_mb: " + "9" * 4301 + "\n")
        cases = (
            ("--files-from - with a NUL in a path",
             ["--no-config", "--quiet", "--files-from", "-"], b"a\0b\n"),
            ("security.max_file_size_mb with 4301 digits",
             ["--config", "big.yml", "--quiet", "t.txt"], b""),
            ("--config-json with a 4301-digit number",
             ["--no-config", "--quiet", "--config-json", "-", "t.txt"],
             b'{"security.max_file_size_mb": ' + b"9" * 4301 + b"}"),
            ("--config-json nested 100000 deep",
             ["--no-config", "--quiet", "--config-json", "-", "t.txt"], b"[" * 100000),
            ("extra pattern nested 2000 groups deep",
             ["--no-config", "--quiet", "--extra-secret-value-pattern",
              "(" * 2000 + ")" * 2000, "t.txt"], b""),
            ("extra pattern with a repeat count past the limit",
             ["--no-config", "--quiet", "--extra-secret-value-pattern",
              "a{99999999999}", "t.txt"], b""),
        )
        for label, args, stdin in cases:
            rc, out, err = cli("gi-secscan", args, stdin=stdin, cwd=tmp)
            print("%-45s exit %d stdout %r stderr-tail %r" % (label, rc, out.strip(), last_line(err)[:90]))
            is_block = False
            if out.strip():
                try:
                    is_block = json.loads(out).get("verdict") == "block"
                except ValueError:
                    pass
            if rc == 1 and not is_block:
                bad.append(label)
        if bad:
            print("REGRESSION: exit 1 without a block verdict for:", bad)
            return 1
        print("FIXED: exit 1 means a block verdict and nothing else (%d inputs)" % len(cases))
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
