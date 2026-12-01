#!/usr/bin/env python3
r"""INVARIANT (gi-secscan): a git --raw record never becomes a silently skipped
entry.  _target_from_raw yields "absent" (no bytes read) ONLY for status D or
a gitlink (mode 160000), yields a blob carrying the record's own object id for
A/C/M/R/T, and raises Unavailable (exit 4) for every other status letter and
for a missing object id.  scan() relies on this: an "absent" target is counted
as scanned and reaches a clean verdict without any read
(src/shared/scripts/gi-secscan.py:388-409, used at 1534-1560).

STATUS: PROVED by exhaustive enumeration over the complete domain the header
regex admits (_RAW_HEADER_RE, line 371-373): every status letter A-Z (26) x
every 6-octal-digit destination mode (8**6 = 262144) = 6,815,744 calls of the
real _target_from_raw, each compared with the specification above; plus all 26
letters through the real _raw_targets parser (field counting, destination path
of a rename/copy, truncated records).

NOT covered: the object-id argument is infinite -- it is exercised with one
valid 40-hex id on the full product and with zero / short / upper-case /
64-hex ids on a 26 x 5 grid, so the two id regexes (lines 375-376) are sampled,
not enumerated; path strings are opaque to the function; and nothing here
shows git emits only records this parser models.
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

OK_STATUS = "ACMRT"
OID = "a" * 40


def expect(status, mode, oid_ok):
    if status == "D":
        return "absent"
    if status not in OK_STATUS:
        return "raise"
    if mode == "160000":
        return "absent"
    return "blob" if oid_ok else "raise"


def observe(sec, status, mode, oid):
    try:
        target = sec._target_from_raw("some/path", mode, oid, status, "--staged")
    except sec.Unavailable:
        return "raise", None
    return target.kind, target


def main():
    sec = load("gi-secscan")
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    covered = 0
    for status in letters:
        for number in range(8 ** 6):
            mode = "%06o" % number
            got, target = observe(sec, status, mode, OID)
            covered += 1
            if got != expect(status, mode, True) or (
                got == "blob" and (target.oid != OID or target.path != "some/path")
            ):
                print("COUNTEREXAMPLE: status %r mode %s -> %s, expected %s" % (status, mode, got, expect(status, mode, True)))
                return 1
    grid = 0
    for status in letters:
        for mode in ("100644", "100755", "120000", "160000", "000000"):
            for oid, ok in (("0" * 40, False), ("abc", False), ("A" * 40, False), ("b" * 64, True), ("", False)):
                got, _ = observe(sec, status, mode, oid)
                grid += 1
                if got != expect(status, mode, ok):
                    print("COUNTEREXAMPLE: status %r mode %s oid %r -> %s" % (status, mode, oid, got))
                    return 1
    parsed = 0
    for status in letters:
        for score in ("", "100"):
            header = ":100644 100644 %s %s %s%s" % ("c" * 40, OID, status, score)
            wanted = 2 if status in "RC" else 1
            text = header + "\0" + "\0".join(["src-or-only", "dest"][:wanted]) + "\0"
            want = expect(status, "100644", True)
            try:
                targets = sec._raw_targets(text, "--staged")
                got = targets[0].kind if len(targets) == 1 else "count=%d" % len(targets)
                path = targets[0].path if targets else None
            except sec.Unavailable:
                got, path = "raise", None
            parsed += 1
            if got != want or (got != "raise" and path != ("dest" if wanted == 2 else "src-or-only")):
                print("COUNTEREXAMPLE: _raw_targets(%r) -> %s path %r" % (text, got, path))
                return 1
            try:  # a record cut short must raise, never yield fewer targets
                sec._raw_targets(header + "\0", "--staged")
                print("COUNTEREXAMPLE: truncated record accepted for status", status)
                return 1
            except sec.Unavailable:
                parsed += 1
    print("PROVED: %d (status, mode) pairs = 26 x 8**6 matched the specification; "
          "%d object-id grid cases and %d parser records also matched" % (covered, grid, parsed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
