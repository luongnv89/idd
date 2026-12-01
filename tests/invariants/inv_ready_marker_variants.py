#!/usr/bin/env python3
r"""INVARIANT (gi-ready): a criterion or Type value that a person would read as
still marked "(needs review)" keeps the issue not ready.  The rule is written
for a marker that is the last thing on the line
(src/shared/scripts/gi-ready.py:8-10, MARKER_RE line 82) and for the first
non-empty line under Type (line 181); nothing checks that the body follows
that exact shape.

STATUS: COUNTEREXAMPLE (the code does what its docstring says; the unenforced
assumption is that every writer of the marker uses the exact shape).  Each of
these is answered ready: true:
  1. "- [ ] A (needs review)."          trailing full stop
  2. "- [ ] A *(needs review)*"         marker in emphasis
  3. Type value on the second line, after an HTML comment line
The bundled templates write "{criterion} {confidence}" with nothing after it,
so tool-written issues are not affected; hand-edited ones are.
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

BODIES = (
    ("control: exact trailing marker", "## Acceptance Criteria\n\n- [ ] A (needs review)\n"),
    ("trailing full stop", "## Acceptance Criteria\n\n- [ ] A (needs review).\n"),
    ("marker in emphasis", "## Acceptance Criteria\n\n- [ ] A *(needs review)*\n"),
    ("Type marker on the second line",
     "## Type\n\n<!-- bug | feature | improvement -->\nbug (needs review)\n\n## Acceptance Criteria\n\n- [ ] A\n"),
)


def main():
    wrong = []
    for label, body in BODIES:
        rc, out, err = cli("gi-ready", [], stdin=json.dumps({"issue": {"number": 7, "body": body}}).encode())
        print("%-32s %r\n   -> exit %d %s" % (label, body, rc, out.strip()))
        ready = rc == 0 and json.loads(out)["ready"]
        if label.startswith("control"):
            if ready:
                print("setup failed: the control body is ready")
                return 2
        elif ready:
            wrong.append(label)
    if wrong:
        print("COUNTEREXAMPLE: ready: true with a visible (needs review):", wrong)
        return 1
    print("claim holds")
    return 0


if __name__ == "__main__":
    sys.exit(main())
