#!/usr/bin/env python3
r"""INVARIANT (gi-secscan): in the paths mode the file scanned is "the file on
disk, relative to the working directory, exactly as the caller named it"
(src/shared/scripts/gi-secscan.py:94-95), and byte-source invariant 2 holds:
"The path reported for an entry is exactly the path ... byte for byte -- no
strip" (lines 101-102).

Relied on at: gi-secscan.py:590-595.  Positional paths are joined with "\n" and
sent through _split_lines (lines 336-349), the repair meant only for a
human-written list file: an argv element is split at every newline and loses
one trailing "\r".

STATUS: COUNTEREXAMPLE.  A file literally named "a<LF>b.txt" holding a live AWS
key id, passed as ONE argv element, is never opened: the scan reads the two
clean siblings "a" and "b.txt" and prints verdict clean, scanned 2.  Likewise
"x.txt<CR>" is scanned as "x.txt".  File names are attacker-controlled in a
reviewed branch; reachable when a caller passes paths as arguments (for
example from xargs -0 or an argv built from git output).  Exit 1 = reproduced.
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

SECRET = b"AKIA" + b"A" * 16 + b"\n"


def main():
    tmp = scratch()
    hits = []
    try:
        cases = (("a\nb.txt", ("a", "b.txt")), ("x.txt\r", ("x.txt",)))
        for name, siblings in cases:
            sub = tempfile.mkdtemp(dir=tmp)
            try:
                with open(os.path.join(sub, name), "wb") as fh:
                    fh.write(SECRET)
            except OSError as exc:
                print("skipped %r: this file system refuses the name (%s)" % (name, exc))
                continue
            for sib in siblings:
                with open(os.path.join(sub, sib), "wb") as fh:
                    fh.write(b"nothing to see\n")
            rc, out, err = cli("gi-secscan", ["--no-config", "--quiet", "--emit-sources", name], cwd=sub)
            data = json.loads(out)
            read = [s["path"] for s in data.get("sources", [])]
            print("argv path %r -> exit %d verdict %s scanned %d; files actually read: %r"
                  % (name, rc, data["verdict"], data["scanned"], read))
            if data["verdict"] != "block" and name not in read:
                hits.append(name)
        if hits:
            print("COUNTEREXAMPLE: the named file holds a live key and was never read:", hits)
            return 1
        print("claim holds")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
