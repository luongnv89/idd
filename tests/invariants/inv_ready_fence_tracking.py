#!/usr/bin/env python3
r"""INVARIANT (gi-ready): an issue is reported ready only when no criterion that a
Markdown reader sees ends with "(needs review)" -- "fenced code [is] never
read" (src/shared/scripts/gi-ready.py module docstring) is safe only if the
script and GitHub agree on where a fence starts and ends.

Relied on at: gi-ready.py _sections, which follows CommonMark: a fence opens on
a run of three or more backticks or tildes (a backtick opener's info string
holds no backtick) and closes only on a run of the same character at least as
long, with nothing after it.  An HTML comment block (a line starting "<!--")
is skipped through the first line holding "-->" (the opener's own line
included), and a "<!--" inside a code span opens nothing.

STATUS: FIXED (regression test).  Each body below shows GitHub's reader
"B (needs review)" as a normal list item under Acceptance Criteria; a stray
fence or comment toggle would leave the script "inside" for the rest of the
body and answer ready: true:
  1. a four-backtick block that quotes a single three-backtick fence line
     (how one shows "start your block with ...js" inside Markdown);
  2. a paragraph that starts with an inline triple-backtick code span;
  3. a tilde line inside a backtick fence;
  4. a paragraph that starts with "<!--" inside a code span;
  5. a "<!-->" line, a whole comment that closes on its own opener.
This runs the real CLI on each and requires ready: false.
Exit 0 = every body is not ready; exit 1 = one was judged ready.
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

T3 = chr(96) * 3
T4 = chr(96) * 4
HEAD = "## Type\n\nbug\n\n## Acceptance Criteria\n\n- [ ] A\n\n"
TAIL = "\n- [ ] B (needs review)\n"
BODIES = (
    ("control: no fence", HEAD + TAIL),
    ("4-backtick fence quoting one 3-backtick fence line",
     HEAD + T4 + "md\nStart the block with:\n" + T3 + "js\n" + T4 + "\n" + TAIL),
    ("paragraph starting with an inline triple-backtick span", HEAD + T3 + "make test" + T3 + " passes\n" + TAIL),
    ("tilde line inside a backtick fence", HEAD + T3 + "\n~~~\n" + T3 + "\n" + TAIL),
    ("comment opener inside a code span", HEAD + chr(96) + "<!--" + chr(96) + " opens an HTML comment\n" + TAIL),
    ("comment that closes on its own opener", HEAD + "<!-->\n" + TAIL),
)


def main():
    wrong = []
    for label, body in BODIES:
        rc, out, err = cli("gi-ready", [], stdin=json.dumps({"issue": {"number": 7, "body": body}}).encode())
        print("%-58s exit %d %s" % (label, rc, out.strip()))
        if label.startswith("control"):
            if json.loads(out)["ready"]:
                print("setup failed: the control body is ready")
                return 2
        elif rc == 0 and json.loads(out)["ready"]:
            wrong.append(label)
    if wrong:
        print("COUNTEREXAMPLE: ready: true although a visible criterion ends with (needs review):")
        for label, body in BODIES:
            if label in wrong:
                print("  --- %s ---\n%s" % (label, body))
        return 1
    print("FIXED: fences and comments open and close as GitHub renders them, so no visible marker is skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
