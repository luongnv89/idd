#!/usr/bin/env python3
r"""INVARIANT (gi-ready): reason "no_criteria" is absent only when the body shows a
reader at least one acceptance criterion ("an Acceptance Criteria heading ...
with at least one list item under it", src/shared/scripts/gi-ready.py module
docstring).

Relied on at: gi-ready.py _sections, which skips an HTML comment block (a line
starting "<!--" through the line holding "-->"), and _items, which drops
same-line comments and treats a thematic break ("- - -", "* * *") as the end
of the list, never as an item.

STATUS: FIXED (regression test).  Both bodies render on GitHub with an EMPTY
Acceptance Criteria section:
  1. the section holds only an HTML comment with a template hint
     ("<!--", "- [ ] example criterion", "-->");
  2. the section holds only a thematic break written "- - -".
This runs the real CLI and --criteria on each and requires ready: false, so
no phantom AC1 is numbered for plan coverage to be checked against.
Exit 0 = neither body is ready; exit 1 = one was.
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
    ("control: empty section", "## Acceptance Criteria\n\n_None yet._\n"),
    ("only an HTML comment hint", "## Acceptance Criteria\n\n<!--\n- [ ] example criterion\n-->\n"),
    ("only a thematic break", "## Acceptance Criteria\n\n- - -\n\n## Notes\n\ntext\n"),
)


def main():
    wrong = []
    for label, body in BODIES:
        payload = json.dumps({"issue": {"number": 7, "body": body}}).encode()
        rc, out, err = cli("gi-ready", [], stdin=payload)
        rc2, out2, _ = cli("gi-ready", ["--criteria"], stdin=payload)
        print("%-28s %r\n   -> exit %d %s | --criteria %s" % (label, body, rc, out.strip(), out2.strip()))
        ready = rc == 0 and json.loads(out)["ready"]
        if label.startswith("control"):
            if ready:
                print("setup failed: the control body is ready")
                return 2
        elif ready:
            wrong.append(label)
    if wrong:
        print("COUNTEREXAMPLE: ready: true with no visible criterion:", wrong)
        return 1
    print("FIXED: a hidden comment or a thematic break is never counted as a criterion")
    return 0


if __name__ == "__main__":
    sys.exit(main())
