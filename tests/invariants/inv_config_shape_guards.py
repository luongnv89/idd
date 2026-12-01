#!/usr/bin/env python3
r"""INVARIANT (gi-config): a value that passes one of the four shape guards cannot
carry a character outside its allow-list, cannot start with "-" (a flag), and
cannot exceed its length bound -- so nothing the guard lets through can break
out of the gh / spawn command line it is substituted into
(src/shared/scripts/gi-config.py:185-223; applied at 736, 763, 774, 786).

  _AGENT_VALUE_RE     [A-Za-z0-9][A-Za-z0-9._:/\[\]-]{0,63}   line 190
  _ROUTE_PREFIX_RE    [A-Za-z0-9][A-Za-z0-9._:-]{0,38}        line 212
  _CLAIM_LABEL_RE     [A-Za-z0-9][A-Za-z0-9._:-]{0,49}        line 223
  _ROUTE_QUESTION_RE  [a-z]+                                  line 216

STATUS: PROVED.  Method, on the module's own compiled patterns:
  (a) structure: re's parser must report exactly <one class><class repeated
      0..k> (or <class repeated 1..inf> for the question id) and nothing else,
      so fullmatch(s) holds iff len(s) is in range, s[0] is in the first class
      and every later character is in the second;
  (b) classes: both classes are enumerated over ALL 1,114,112 Unicode code
      points with the real fullmatch and compared with the allow-list;
  (c) length: the bounds are probed with the real fullmatch at k and k + 1;
  (d) wiring: the real merge() is called with every code point below 0x250 in
      both positions for all four keys and must agree with (b).
Domain covered: 4 patterns x 2 positions x 1,114,112 code points.

NOT covered: step (a) trusts CPython's regex parser output; (d) samples merge()
(592 code points), it does not prove merge reaches the guard on every path;
values loaded by PyYAML with non-string types are handled by isinstance checks
that are read, not enumerated; and config strings with NO guard (for example
autopilot.quarantine_label, checked only in skill prose) are outside the claim.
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

import re

try:
    from re import _parser as sre_parser          # CPython 3.11+
    from re import _constants as sre_constants
except ImportError:                               # older CPython
    import sre_parse as sre_parser
    import sre_constants

ALNUM = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789")
GUARDS = (
    # name, first class, rest class, max length, config key, wrap-in-list?
    ("_AGENT_VALUE_RE", ALNUM, ALNUM | set("._:/[]-"), 64, "agents.model.default", False),
    ("_ROUTE_PREFIX_RE", ALNUM, ALNUM | set("._:-"), 39, "triage.route.label_prefix", False),
    ("_CLAIM_LABEL_RE", ALNUM, ALNUM | set("._:-"), 50, "resolver.claim_label", False),
    ("_ROUTE_QUESTION_RE", set("abcdefghijklmnopqrstuvwxyz"), set("abcdefghijklmnopqrstuvwxyz"), None,
     "triage.route.questions", True),
)


def structure_ok(pattern, bounded):
    items = list(sre_parser.parse(pattern))
    if bounded:
        if len(items) != 2 or items[0][0] is not sre_constants.IN:
            return False
        op, (low, high, sub) = items[1]
        return op is sre_constants.MAX_REPEAT and low == 0 and len(sub) == 1 and sub[0][0] is sre_constants.IN
    if len(items) != 1:
        return False
    op, (low, high, sub) = items[0]
    return (op is sre_constants.MAX_REPEAT and low == 1 and high is sre_constants.MAXREPEAT
            and len(sub) == 1 and sub[0][0] is sre_constants.IN)


def main():
    cfg = load("gi-config")
    schema = os.path.join(ROOT, "docs", "config-schema.md")
    defaults, removed, complete = cfg.load_schema(cfg.Path(schema))
    covered = 0
    wired = 0
    for name, first_want, rest_want, max_len, key, as_list in GUARDS:
        rx = getattr(cfg, name)
        if not structure_ok(rx.pattern, max_len is not None):
            print("cannot verify: %s = %r no longer has the shape this proof assumes" % (name, rx.pattern))
            return 2
        first_got, rest_got = set(), set()
        for cp in range(0x110000):
            ch = chr(cp)
            if rx.fullmatch(ch):
                first_got.add(ch)
            if rx.fullmatch("a" + ch):
                rest_got.add(ch)
            covered += 2
        if first_got != first_want or rest_got != rest_want:
            extra = sorted((first_got - first_want) | (rest_got - rest_want))
            print("COUNTEREXAMPLE: %s accepts characters outside its allow-list: %r" % (name, extra[:20]))
            return 1
        if "-" in first_got or rx.fullmatch("") or rx.fullmatch("a\n") or rx.fullmatch("-a"):
            print("COUNTEREXAMPLE: %s accepts an empty, flag-like or newline-terminated value" % name)
            return 1
        if max_len is not None and not (rx.fullmatch("a" * max_len) and not rx.fullmatch("a" * (max_len + 1))):
            print("COUNTEREXAMPLE: %s length bound is not %d" % (name, max_len))
            return 1
        # (d) the real merge() must refuse exactly what the pattern refuses
        for cp in range(0x250):
            for value in (chr(cp), "a" + chr(cp)):
                override = [value] if as_list else value
                try:
                    cfg.merge(defaults, {key: override}, removed, complete)
                    accepted = True
                except cfg.ConfigError:
                    accepted = False
                wired += 1
                if accepted != bool(rx.fullmatch(value)):
                    print("COUNTEREXAMPLE: merge() and %s disagree on %s = %r" % (name, key, value))
                    return 1
    print("PROVED: 4 guard patterns, %d (pattern, position, code point) checks over all 1,114,112 "
          "code points; merge() agreed on %d wiring probes" % (covered, wired))
    return 0


if __name__ == "__main__":
    sys.exit(main())
