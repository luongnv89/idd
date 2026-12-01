"""Bug #89 (fix 00b67cc): skills were installed without the shared agents they spawn.

Skills name shared agents as subagent types, but the build emitted only skill
packages, so an install had no agent definition to register and the spawn
failed. The fix makes the build emit one Claude Code agent definition per
shared agent under <out>/agents/ and scan what it emitted.

Properties:
  1. for any source tree, every shared agent (and so every agent a built skill
     bundles) is emitted as <out>/agents/<name>.md: frontmatter naming it by
     its file stem with a one-line quoted description, then the authored prompt
     verbatim, and nothing is emitted that has no source;
  2. the scan accepts every definition the build renders and rejects each way a
     definition stops being loadable (no frontmatter, wrong name, no
     description, a non-markdown file, a missing directory).
"""

import contextlib
import io
import json
import string
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True  # loading the build package must not write __pycache__ into the tree
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from proptest import load, prop, run, text  # noqa: E402

FIX = "00b67cc"
FILES = ["scripts/build.py"]
# scripts/build.py is a shim over scripts/build/ today. The fix added the agent
# emission and its scan to build(); both calls are removed where they live now.
REVERT_SUBS = [
    ("scripts/build/pipeline.py", "    _emit_standalone_agents(src, out_agents, conventions)\n", ""),
    ("scripts/build/pipeline.py", "    _scan_dist_agents(out_agents)\n", ""),
]

build = load("scripts/build.py")
LOWER = string.ascii_lowercase
KNOWN = ["code-reviewer", "codebase-researcher", "duplicate-detector", "implementer", "issue-relationship-scanner", "synthesizer"]


def words(rnd, lo=2, hi=8):
    return " ".join(text(rnd, LOWER, 2, 7) for _ in range(rnd.randint(lo, hi)))


def agent_names(rnd):
    out = set(rnd.sample(KNOWN, rnd.randint(0, 3)))
    for _ in range(rnd.randint(0 if out else 1, 4)):
        out.add("ag" + text(rnd, LOWER, 2, 6) + rnd.choice(["", "-" + text(rnd, LOWER + string.digits, 1, 5)]))
    return sorted(out)


def agent_source(rnd):
    parts = [f"# {words(rnd, 1, 3)}\n\n{words(rnd, 3, 15)}\n"]
    for _ in range(rnd.randint(0, 3)):
        parts.append(f"\n## {words(rnd, 1, 3)}\n\n" + "\n".join("- " + words(rnd) for _ in range(rnd.randint(1, 4))) + "\n")
    return "".join(parts)


def make_tree(rnd, root):
    """A buildable source tree: one skill that spawns a random subset of the shared agents."""
    agents = {name: agent_source(rnd) for name in agent_names(rnd)}
    for name, body in agents.items():
        path = root / "src" / "shared" / "agents" / f"{name}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    spawned = sorted(rnd.sample(sorted(agents), rnd.randint(0, len(agents))))
    skill = root / "src" / "skills" / "probe" / "SKILL.source.md"
    skill.parent.mkdir(parents=True)
    skill.write_text(
        "---\nname: probe\ndescription: probe skill\n---\n# Probe\n\n"
        + "".join(f"Spawn the agent in `shared/agents/{name}.md` to {words(rnd)}.\n" for name in spawned),
        encoding="utf-8",
    )
    return agents, spawned


def run_build(root):
    log = io.StringIO()
    try:
        with contextlib.redirect_stderr(log), contextlib.redirect_stdout(log):
            build.build(root / "out", root / "src", no_root_skills=True)
    except build.BuildError as exc:
        raise AssertionError(f"build aborted on a valid source tree: {exc}") from None


def parse_definition(body):
    """(frontmatter mapping, text after the frontmatter) of a Claude Code agent file, or None."""
    lines = body.split("\n")
    if lines[0] != "---" or "---" not in lines[1:]:
        return None
    end = lines.index("---", 1)
    fields = dict(line.split(": ", 1) for line in lines[1:end] if ": " in line)
    return fields, "\n".join(lines[end + 1:])


@prop()
def every_shared_agent_is_emitted_as_a_loadable_definition(rnd):
    with tempfile.TemporaryDirectory(prefix="idd-prop-") as tmp:
        root = Path(tmp).resolve()
        agents, spawned = make_tree(rnd, root)
        run_build(root)

        out_agents = root / "out" / "agents"
        emitted = sorted(p.name for p in out_agents.iterdir()) if out_agents.is_dir() else []
        assert emitted == [f"{name}.md" for name in sorted(agents)], (
            f"shared agents {sorted(agents)} but <out>/agents/ holds {emitted}"
        )
        bundled = root / "out" / "skills" / "probe" / "references" / "agents"
        needed = sorted(p.name for p in bundled.iterdir()) if bundled.is_dir() else []
        assert needed == [f"{name}.md" for name in spawned], f"fixture error: skill bundles {needed}, spawns {spawned}"
        for name, source in agents.items():
            body = (out_agents / f"{name}.md").read_text(encoding="utf-8")
            parsed = parse_definition(body)
            assert parsed is not None, f"agent {name!r}: no YAML frontmatter block in {body[:80]!r}"
            fields, rest = parsed
            assert fields.get("name") == name, f"agent {name!r}: frontmatter name is {fields.get('name')!r}"
            try:
                description = json.loads(fields.get("description", ""))
            except ValueError:
                description = None
            assert isinstance(description, str) and description.strip(), (
                f"agent {name!r}: description is not a quoted non-empty string: {fields.get('description')!r}"
            )
            assert rest.endswith(source), f"agent {name!r}: authored prompt not carried verbatim; emitted tail {rest[-80:]!r}"


BREAKS = ["no-frontmatter", "wrong-name", "no-description", "not-markdown", "no-directory"]


@prop()
def scan_accepts_rendered_definitions_and_rejects_unloadable_ones(rnd):
    with tempfile.TemporaryDirectory(prefix="idd-prop-") as tmp:
        out_agents = Path(tmp).resolve() / "out" / "agents"
        out_agents.mkdir(parents=True)
        names = agent_names(rnd)
        for name in names:
            rendered = build._render_agent_definition(name, agent_source(rnd), f"src/shared/agents/{name}.md")
            (out_agents / f"{name}.md").write_text(rendered, encoding="utf-8")
        log = io.StringIO()
        try:
            with contextlib.redirect_stderr(log):
                build._scan_dist_agents(out_agents)
        except build.BuildError as exc:
            raise AssertionError(f"scan rejected rendered definitions {names}: {exc}") from None

        victim = out_agents / f"{rnd.choice(names)}.md"
        body = victim.read_text(encoding="utf-8")
        how = rnd.choice(BREAKS)
        if how == "no-frontmatter":
            victim.write_text(body.split("---\n", 2)[2], encoding="utf-8")
        elif how == "wrong-name":
            # A name that does not start with the stem. One that only extends it is
            # accepted today: see suspect_00b67cc_agent_scan_name_prefix.py.
            wrong = rnd.choice([victim.stem[:-1], "zz" + text(rnd, LOWER, 2, 8), victim.stem[1:]])
            victim.write_text(body.replace(f"name: {victim.stem}\n", f"name: {wrong}\n", 1), encoding="utf-8")
        elif how == "no-description":
            victim.write_text("\n".join(line for line in body.split("\n") if not line.startswith("description:")), encoding="utf-8")
        elif how == "not-markdown":
            victim.rename(victim.with_suffix(rnd.choice([".txt", ".json", ".markdown", ""])))
        else:
            for path in out_agents.iterdir():
                path.unlink()
            out_agents.rmdir()
        try:
            with contextlib.redirect_stderr(log):
                build._scan_dist_agents(out_agents)
        except build.BuildError:
            return
        raise AssertionError(f"scan accepted an unloadable agent tree ({how}: {victim.name} of {names})")


run()
