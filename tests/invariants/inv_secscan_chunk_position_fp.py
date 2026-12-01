#!/usr/bin/env python3
r"""INVARIANT (gi-secscan): the verdict for a file does not depend on where
_scan_stream happens to cut an over-long line -- the same bytes one position
left or right give the same verdict.

Enforced at: src/shared/scripts/gi-secscan.py _scan_stream and _search.  When
an over-long line is trimmed to the last _LINE_OVERLAP bytes, the _LEFT_CONTEXT
bytes before them are kept as context only: the next search starts after them,
so the sk- token-boundary lookbehind ("sk- must start a token: kebab-case
names (risk-...) contain it mid-word") still sees the "ri" in front of "sk-".

This test writes the harmless kebab-case word risk-aaaaaaaaaaaaaaaaaaaaaaaa
into a one-line file longer than the buffer, with "sk-" exactly at the trim
point, one byte after it, and one to four bytes before it.  It checks that
every placement gives the same verdict, clean.  Exit 0 = the rule holds;
exit 1 = a placement blocked (regression).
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
    sec = load("gi-secscan")
    cut = sec._BINARY_SNIFF + sec._CHUNK - sec._LINE_OVERLAP   # first trimmed carry starts here
    end = sec._BINARY_SNIFF + sec._CHUNK
    word = b"risk-" + b"a" * 24 + b" "
    tmp = scratch()
    try:
        results = {}
        placements = [("sk- exactly at the cut", cut), ("one byte later", cut + 1)]
        placements += [("%d bytes before the cut" % d, cut - d) for d in (1, 2, 3, 4)]
        for label, sk_at in placements:
            body = b"." * (sk_at - 2) + word
            body += b"." * (end + 10 - len(body))
            assert b"\n" not in body and body[sk_at:sk_at + 3] == b"sk-"
            name = "bundle.min.js"
            with open(os.path.join(tmp, name), "wb") as fh:
                fh.write(body)
            rc, out, err = cli("gi-secscan", ["--no-config", "--quiet", name], cwd=tmp)
            verdict = json.loads(out)["verdict"] if out.strip() else "exit %d: %s" % (rc, last_line(err))
            results[label] = (rc, verdict, json.loads(out)["blocking"] if out.strip() else None)
            print("%-24s offset of 'sk-' = %d  ->  exit %d, verdict %s  %s"
                  % (label, sk_at, rc, verdict, results[label][2] or ""))
        verdicts = {v[1] for v in results.values()}
        if verdicts != {"clean"}:
            print("REGRESSION: identical content ('.' * k + %r), shifted by one byte, "
                  "changes the verdict; the blocked word is not a secret" % word.decode())
            return 1
        print("FIXED: the verdict does not depend on where a long line is cut "
              "(%d placements, all clean)" % len(placements))
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
