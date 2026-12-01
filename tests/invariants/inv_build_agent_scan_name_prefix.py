"""Regression test for the guard added by fix 00b67cc (#89): the agent scan
accepts a definition only under its own file stem.

The build's scan of <out>/agents/ aborts on an "agent frontmatter name
mismatch", because Claude Code registers an agent under its frontmatter name
and skills spawn it by the file stem. scripts/build/validation.py
(_scan_dist_agents) requires the frontmatter to hold exactly one `name:` line
whose value equals the stem, so a name that only extends the stem (fixer.md
declaring `name: fixer-old` or `name: fixer2`) is rejected, as is a shorter
or unrelated name.

Property: the scan accepts a definition exactly when its frontmatter name is
the file stem; any other name is rejected. Checked on seeded random stems,
each rendered by the real _render_agent_definition and then rewritten to
declare a name that extends, truncates or replaces the stem.
"""

import contextlib
import io
import string
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True  # loading the build package must not write __pycache__ into the tree
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from proptest import load, prop, run, text  # noqa: E402

FIX = "00b67cc"
FILES = ["scripts/build.py"]

build = load("scripts/build.py")
LOWER = string.ascii_lowercase


def accepted(out_agents):
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            build._scan_dist_agents(out_agents)
    except build.BuildError:
        return False
    return True


@prop()
def scan_accepts_a_definition_only_under_its_file_stem(rnd):
    with tempfile.TemporaryDirectory(prefix="idd-prop-") as tmp:
        out_agents = Path(tmp).resolve() / "agents"
        out_agents.mkdir()
        stem = "ag" + text(rnd, LOWER, 2, 6) + rnd.choice(["", "-" + text(rnd, LOWER + string.digits, 1, 5)])
        rendered = build._render_agent_definition(stem, "# Agent\n\nprompt\n", f"src/shared/agents/{stem}.md")
        path = out_agents / f"{stem}.md"
        path.write_text(rendered, encoding="utf-8")
        assert accepted(out_agents), f"scan rejected {stem}.md declaring its own stem"

        declared = rnd.choice([
            stem + text(rnd, LOWER + string.digits, 1, 4),
            stem + "-" + text(rnd, LOWER, 1, 5),
            stem[:-1],
            "zz" + text(rnd, LOWER, 2, 8),
        ])
        path.write_text(rendered.replace(f"name: {stem}\n", f"name: {declared}\n", 1), encoding="utf-8")
        assert not accepted(out_agents), f"scan accepted {stem}.md declaring `name: {declared}`"


try:
    run()
except SystemExit as exc:
    if exc.code == 0:
        print("FIXED: the agent scan accepts a definition only when its frontmatter name equals the file stem")
    raise
