#!/usr/bin/env python3
r"""INVARIANT (gi-secscan): a key matching a BUILT-IN value pattern is found
wherever it sits relative to the buffer boundaries of an over-long line: split
across two reads, or next to the point where the carry is trimmed
(src/shared/scripts/gi-secscan.py:1189-1222; SECRET_VALUE_PATTERN, 178-186).

STATUS: UNRESOLVED.  No miss was found, but this file is a bounded sweep, not a
proof: 15 key shapes (one per built-in alternative, plus sk- behind a %2F and
behind a JSON-escaped \n) x 13 placements around the trim point and the read
boundary of the first megabyte, driven through the real _scan_stream with the
real rule set.  inv_secscan_window_coverage.smt2 proves the window arithmetic
for spans up to 4097 bytes; what is still missing for a proof is the regex
step (that pattern.search finds a match whenever the span and its lookbehind
context lie inside one window) and every boundary after the first megabyte.
Exit 0 = every swept placement was found (prints the count); exit 1 = a miss.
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

def keys():
    a = "A" * 60
    return [
        ("sk-", " sk-" + a[:24]),
        ("sk-proj-", " sk-proj-" + a[:24]),
        ("sk- after %2F", "x%2Fsk-" + a[:24]),
        ("sk- after \\n", "x\\nsk-" + a[:24]),
        ("sk_live_", "sk_live_" + a[:24]),
        ("AKIA", "AKIA" + a[:16]),
        ("ASIA", "ASIA" + a[:16]),
        ("ghp_", "ghp_" + a[:36]),
        ("gho_", "gho_" + a[:36]),
        ("ghs_", "ghs_" + a[:36]),
        ("ghu_", "ghu_" + a[:36]),
        ("github_pat_", "github_pat_" + a[:50]),
        ("xoxb-", "xoxb-" + a[:20]),
        ("glpat-", "glpat-" + a[:24]),
        ("AIza", "AIza" + a[:35]),
    ]


def main():
    sec = load("gi-secscan")
    pattern = sec.build_rules({})["secret_value"]
    end = sec._BINARY_SNIFF + sec._CHUNK              # end of the first full buffer
    cut = end - sec._LINE_OVERLAP                     # where the trimmed carry starts
    swept = 0
    for label, text in keys():
        key = text.encode()
        k = len(key)
        starts = sorted({cut - k - 3, cut - k, cut - k // 2, cut - 4, cut - 3, cut - 2, cut - 1,
                         cut, cut + 1, end - k + 1, end - k // 2, end - 3, end - 1})
        for start in starts:
            body = b"." * start + key + b" "
            body += b"." * max(0, end + 4096 - len(body))
            decided, detail = sec._scan_stream(io.BytesIO(body), pattern)
            swept += 1
            if detail is None:
                print("COUNTEREXAMPLE: %s key at byte %d (cut %d, buffer end %d) was not found"
                      % (label, start, cut, end))
                return 1
    print("no miss in %d placements (15 key shapes x 13 offsets) -- bounded evidence only, "
          "the invariant stays UNRESOLVED" % swept)
    return 0


if __name__ == "__main__":
    sys.exit(main())
