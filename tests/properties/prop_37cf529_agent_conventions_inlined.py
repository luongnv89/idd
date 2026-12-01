"""Bug #245 (fix 37cf529): shared-agent prompts cited a conventions file the subagent could not open.

Agent prompts are injected into subagents whose working directory is the target
repo, so the skill-relative references/docs/shared-agent-conventions.md path
they cited dangled and the safety rules in it never loaded. The fix splices the
rules into every emitted agent prompt (inside the `## Prompt` fence when the
agent has one, because only the fence body is injected), renders every logical
reference in an agent file as an absolute URL, and aborts the build when the
rules cannot be placed.

Properties, for any conventions document and any set of shared agents:
  1. every emitted copy of every agent carries each required section body
     byte-identical, once, inside the injected region; the review-only section
     goes to review agents only; a look-alike heading is never inlined;
  2. no emitted agent file cites a skill-relative or bare logical path: each
     reference is an absolute URL, existing URLs are untouched, and the skill's
     own SKILL.md keeps its bundle-relative paths, which resolve;
  3. an agent whose `## Prompt` has no parsable fence is never emitted with the
     rules outside its prompt body: the build aborts;
  4. a conventions document with a required section missing, renamed, emptied
     or carrying a code fence aborts the build.
"""

import contextlib
import io
import re
import string
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True  # loading the build package must not write __pycache__ into the tree
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from proptest import load, prop, run, text  # noqa: E402

FIX = "37cf529"
FILES = ["scripts/build.py"]
# scripts/build.py is a shim over scripts/build/ today. Each sub undoes one hunk
# of the fix where it lives now: build() no longer parses the conventions, and
# the three emitters go back to what they wrote before (skill-relative rewrite
# for bundled agents, the authored text for standalone and pi agents).
REVERT_SUBS = [
    (
        "scripts/build/pipeline.py",
        "    conventions = _load_conventions_sections(src.parent)\n",
        "    conventions = None\n",
    ),
    (
        "scripts/build/emit.py",
        "        body = _render_agent_body(Path(name).stem, text, conventions)\n        _write_text(dst_path, banner + body)\n",
        "        _write_text(dst_path, banner + _rewrite_for_standalone(text))\n",
    ),
    (
        "scripts/build/agents.py",
        "        text = _render_agent_body(agent_name, _read_text(f), conventions)\n"
        "        _write_text(out_dir / f.name, _render_agent_definition(agent_name, text, rel))\n",
        "        text = _read_text(f)\n"
        "        _write_text(out_dir / f.name, _render_agent_definition(agent_name, text, rel))\n",
    ),
    (
        "scripts/build/agents.py",
        "        text = _render_agent_body(agent_name, _read_text(f), conventions)\n        _write_text(\n",
        "        text = _read_text(f)\n        _write_text(\n",
    ),
]

build = load("scripts/build.py")
LOWER = string.ascii_lowercase
REQUIRED = list(build.CONVENTIONS_SECTIONS_ALL)
REVIEW_ONLY = list(build.CONVENTIONS_SECTIONS_REVIEW)
REVIEW_AGENTS = sorted(build._REVIEW_AGENTS)
URL = re.compile(r"https?://[^\s<>'\"\)]+")
FENCE = "`" * 3
NL = "\n"


def words(rnd, lo=2, hi=8):
    return " ".join(text(rnd, LOWER, 2, 7) for _ in range(rnd.randint(lo, hi)))


def rule_body(rnd, tag):
    """A section body: unique first line, markdown of every kind except a `## ` line and a code fence."""
    lines = [f"{tag}{text(rnd, LOWER, 6, 6)} {words(rnd)}"]
    for _ in range(rnd.randint(0, 5)):
        lines.append(rnd.choice([
            "", "- " + words(rnd), "### " + words(rnd, 1, 3), "    " + words(rnd, 1, 4),
            "1. " + words(rnd), "> " + words(rnd), "**" + words(rnd, 1, 2) + "** " + words(rnd, 4, 14),
        ]))
    while not lines[-1].strip():
        lines.pop()
    return NL.join(lines)


def conventions_doc(rnd, sections):
    """sections: (heading, body) pairs, written in a random order with random spacing."""
    sections = list(sections)
    rnd.shuffle(sections)
    out = [f"# {words(rnd, 1, 4)}{NL}{NL}{words(rnd, 3, 12)}{NL}{NL}"]
    for heading, body in sections:
        out.append("## " + heading + rnd.choice(["", " ", "\t"]) + NL + NL * rnd.randint(0, 2) + body + NL * rnd.randint(1, 3))
    return "".join(out)


def other_sections(rnd):
    """Sections the build must leave alone: unrelated ones (a fence is fine there) and look-alike headings."""
    out = []
    for _ in range(rnd.randint(0, 3)):
        body = rule_body(rnd, "other")
        if rnd.random() < 0.4:
            body += f"{NL}{NL}{FENCE}{NL}{words(rnd)}{NL}{FENCE}"
        out.append((words(rnd, 1, 3).capitalize(), body))
    for heading in rnd.sample(REQUIRED + REVIEW_ONLY, rnd.randint(0, 2)):
        out.append((heading + rnd.choice([" (draft)", " notes", ":", " v2"]), rule_body(rnd, "decoy")))
    return out


def agent_names(rnd):
    out = set(rnd.sample(REVIEW_AGENTS + ["fixer", "implementer"], rnd.randint(0, 3)))
    for _ in range(rnd.randint(0 if out else 1, 3)):
        out.add("ag" + text(rnd, LOWER, 2, 6) + rnd.choice(["", "-" + text(rnd, LOWER + string.digits, 1, 5)]))
    return sorted(out)


def cite(rnd, token):
    return rnd.choice([
        f"See `{token}` for {words(rnd, 1, 4)}.", f"Read {token} first.", f"- {token}: {words(rnd, 1, 4)}",
        f"{words(rnd, 1, 3)} ({token}) {words(rnd, 1, 3)}", f"Follow {token}.",
    ])


def fence_open(rnd):
    """A `## Prompt` heading and opening fence in every form the build parses."""
    return "## Prompt" + rnd.choice(["", " ", "\t"]) + NL * rnd.randint(1, 3) + FENCE + rnd.choice(["", "text", "markdown", "md"]) + rnd.choice(["", " "]) + NL


def agent_source(rnd, cites, fenced):
    """(source text, opening-fence text or None). cites are lines placed in the prompt."""
    prose = NL.join([words(rnd, 3, 12)] + cites)
    title = f"# {words(rnd, 1, 3)}{NL}{NL}"
    if not fenced:
        tail = "".join(f"{NL}## {words(rnd, 1, 3)}{NL}{NL}{words(rnd, 3, 12)}{NL}" for _ in range(rnd.randint(0, 3)))
        return title + prose + NL + tail, None
    opening = fence_open(rnd)
    inner = f"You are {words(rnd, 1, 3)}.{NL}{NL}{prose}{NL}{NL}## {words(rnd, 1, 2)}{NL}{NL}{words(rnd, 3, 12)}"
    notes = f"{NL}## Notes{NL}{NL}{words(rnd, 3, 10)}{NL}" if rnd.random() < 0.5 else ""
    return f"{title}{words(rnd, 3, 8)}{NL}{NL}## Contract{NL}{NL}{words(rnd, 3, 12)}{NL}{NL}{opening}{inner}{NL}{FENCE}{NL}{notes}", opening


class Tree:
    """A buildable source tree in a temp dir: docs/, src/shared/agents/, one skill that spawns agents."""

    def __init__(self, rnd, root):
        self.root = root
        self.rules = {h: rule_body(rnd, "rule") for h in REQUIRED + REVIEW_ONLY}
        self.others = other_sections(rnd)
        self.docs = sorted({"zz-" + text(rnd, LOWER, 3, 7) + ".md" for _ in range(rnd.randint(1, 3))})
        self.names = agent_names(rnd)
        self.sources, self.openings, self.planted, self.kept_urls = {}, {}, {}, {}
        for name in self.names:
            planted = []
            for _ in range(rnd.randint(0, 3)):
                kind = rnd.choice(["doc", "doc", "agent", "skill"])
                if kind == "doc":
                    doc = rnd.choice(self.docs + [build.CONVENTIONS_DOC])
                    planted.append((f"docs/{doc}", f"/docs/{doc}"))
                elif kind == "agent" and len(self.names) > 1:
                    peer = rnd.choice([n for n in self.names if n != name])
                    planted.append((f"shared/agents/{peer}.md", f"/shared/agents/{peer}.md"))
                else:
                    planted.append(("{{skill:probe}}", "/skills/probe/SKILL.md"))
            url = "https://example.com/" + text(rnd, LOWER, 2, 5) + "/docs/ext-" + text(rnd, LOWER, 3, 6) + ".md"
            cites = [cite(rnd, token) for token, _ in planted] + [f"Background: {url}"]
            rnd.shuffle(cites)
            self.sources[name], self.openings[name] = agent_source(rnd, cites, fenced=rnd.random() < 0.5)
            self.planted[name], self.kept_urls[name] = planted, url
        self.spawned = sorted(rnd.sample(self.names, rnd.randint(1, len(self.names))))
        self.skill_docs = sorted(rnd.sample(self.docs + [build.CONVENTIONS_DOC], rnd.randint(0, 2)))
        self.skill = (
            f"---{NL}name: probe{NL}description: probe skill{NL}---{NL}# Probe{NL}{NL}"
            + "".join(f"Spawn the agent in `shared/agents/{n}.md` to {words(rnd)}.{NL}" for n in self.spawned)
            + "".join(f"Read `docs/{d}` before {words(rnd, 1, 3)}.{NL}" for d in self.skill_docs)
        )

    def write(self, rnd, conventions=None):
        put = lambda rel, body: ((self.root / rel).parent.mkdir(parents=True, exist_ok=True), (self.root / rel).write_text(body, encoding="utf-8"))
        if conventions is None:
            conventions = conventions_doc(rnd, list(self.rules.items()) + self.others)
        put(f"docs/{build.CONVENTIONS_DOC}", conventions)
        for doc in self.docs:
            put(f"docs/{doc}", f"# {words(rnd, 1, 3)}{NL}{NL}{words(rnd, 3, 12)}{NL}")
        for name, source in self.sources.items():
            put(f"src/shared/agents/{name}.md", source)
        put("src/skills/probe/SKILL.source.md", self.skill)

    def build(self):
        """None when the build succeeds, else the abort message."""
        log = io.StringIO()
        try:
            with contextlib.redirect_stderr(log), contextlib.redirect_stdout(log):
                build.build(self.root / "out", self.root / "src", no_root_skills=True)
        except build.BuildError as exc:
            return str(exc) or "aborted"
        return None

    def copies(self, name):
        """Every emitted copy of one agent: (label, text)."""
        places = {
            "out/agents": self.root / "out" / "agents" / f"{name}.md",
            ".pi/agents": self.root / ".pi" / "agents" / f"{name}.md",
            "skill bundle": self.root / "out" / "skills" / "probe" / "references" / "agents" / f"{name}.md",
        }
        found = [(label, path.read_text(encoding="utf-8")) for label, path in places.items() if path.is_file()]
        expected = 3 if name in self.spawned else 2
        assert len(found) >= expected, f"agent {name!r}: emitted to {[label for label, _ in found]} only"
        return found


def injected_region(emitted, opening, closing=NL + FENCE + NL):
    """The text the orchestrator injects: the fence body for a fenced agent, else the whole file."""
    if opening is None:
        return emitted
    start = emitted.index(opening) + len(opening)
    return emitted[start:emitted.index(closing, start)]


def rules_missing_from(tree, name, emitted, region):
    """First required rule body that is not in the injected region exactly once, or None."""
    wanted = REQUIRED + (REVIEW_ONLY if name in REVIEW_AGENTS else [])
    for heading in wanted:
        body = tree.rules[heading]
        if emitted.count(body) != 1 or body not in region:
            return heading
    return None


@prop(examples=150)
def rules_are_inlined_verbatim_in_the_injected_region(rnd):
    with tempfile.TemporaryDirectory(prefix="idd-prop-") as tmp:
        tree = Tree(rnd, Path(tmp).resolve())
        tree.write(rnd)
        failure = tree.build()
        assert failure is None, f"build aborted on a valid tree (agents {tree.names}): {failure}"
        for name in tree.names:
            for label, emitted in tree.copies(name):
                region = injected_region(emitted, tree.openings[name])
                missing = rules_missing_from(tree, name, emitted, region)
                shape = "fenced" if tree.openings[name] else "plain"
                assert missing is None, (
                    f"{label}/{name}.md ({shape}): section {missing!r} is not in the injected prompt exactly once, "
                    f"byte-identical to the document; expected {tree.rules[missing or REQUIRED[0]]!r}"
                )
                if name not in REVIEW_AGENTS:
                    for heading in REVIEW_ONLY:
                        assert tree.rules[heading] not in emitted, f"{label}/{name}.md: review-only section {heading!r} inlined into a non-review agent"
                for heading, body in tree.others:
                    assert body not in emitted, f"{label}/{name}.md: non-inlined section {heading!r} was inlined"


@prop(examples=150)
def agent_files_cite_only_absolute_urls(rnd):
    with tempfile.TemporaryDirectory(prefix="idd-prop-") as tmp:
        tree = Tree(rnd, Path(tmp).resolve())
        tree.write(rnd)
        failure = tree.build()
        assert failure is None, f"build aborted on a valid tree (agents {tree.names}): {failure}"
        for name in tree.names:
            for label, emitted in tree.copies(name):
                urls = URL.findall(emitted)
                outside_urls = URL.sub(" ", emitted)
                dangling = re.search(r"\S*references/\S*", outside_urls)
                assert dangling is None, f"{label}/{name}.md cites the skill-relative path {dangling.group(0)!r}"
                for token, suffix in tree.planted[name]:
                    assert token not in outside_urls, f"{label}/{name}.md still carries the bare reference {token!r}"
                    assert any(u.startswith("https://") and suffix in u for u in urls), (
                        f"{label}/{name}.md: {token!r} is not rendered as an absolute URL; URLs present: {urls}"
                    )
                assert tree.kept_urls[name] in emitted, f"{label}/{name}.md: existing URL {tree.kept_urls[name]!r} was altered"
        skill_dir = tree.root / "out" / "skills" / "probe"
        skill_md = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        for rel in [f"references/agents/{n}.md" for n in tree.spawned] + [f"references/docs/{d}" for d in tree.skill_docs]:
            assert rel in skill_md and (skill_dir / rel).is_file(), f"SKILL.md must cite the bundled {rel} and ship it"


def unparsable_prompt(rnd, inner):
    """(text after the `## Prompt` line, opening line or None, closing line): no fence the build can parse."""
    how = rnd.choice(["no-fence", "prose-first", "tilde", "indented", "four-backticks", "info-string"])
    if how == "no-fence":
        return how, f"{NL}{inner}{NL}", None, None
    if how == "prose-first":
        return how, f"{NL}{words(rnd, 2, 6)}:{NL}{NL}{FENCE}{NL}{inner}{NL}{FENCE}{NL}", FENCE + NL, NL + FENCE + NL
    if how == "tilde":
        return how, f"{NL}~~~{NL}{inner}{NL}~~~{NL}", "~~~" + NL, NL + "~~~" + NL
    if how == "indented":
        pad = " " * rnd.randint(1, 3)
        return how, f"{NL}{pad}{FENCE}{NL}{inner}{NL}{pad}{FENCE}{NL}", pad + FENCE + NL, NL + pad + FENCE + NL
    if how == "four-backticks":
        return how, f"{NL}{FENCE}`{NL}{inner}{NL}{FENCE}`{NL}", FENCE + "`" + NL, NL + FENCE + "`" + NL
    info = rnd.choice(["text-1", "{.md}", "c++", "py3", "markdown title", "md,copy"])
    return how, f"{NL}{FENCE}{info}{NL}{inner}{NL}{FENCE}{NL}", FENCE + info + NL, NL + FENCE + NL


@prop(examples=150)
def rules_never_land_outside_an_unparsable_prompt_body(rnd):
    with tempfile.TemporaryDirectory(prefix="idd-prop-") as tmp:
        tree = Tree(rnd, Path(tmp).resolve())
        victim = rnd.choice(tree.names)
        inner = f"You are {words(rnd, 1, 3)}.{NL}{NL}{words(rnd, 3, 12)}"
        how, after, opening, closing = unparsable_prompt(rnd, inner)
        heading = "## Prompt" + rnd.choice(["", " ", "\t"]) + NL
        tree.sources[victim] = f"# {words(rnd, 1, 3)}{NL}{NL}## Contract{NL}{NL}{words(rnd, 3, 12)}{NL}{NL}{heading}{after}"
        tree.planted[victim] = []
        tree.write(rnd)
        if tree.build() is not None:
            return  # aborted: nothing shipped with the rules misplaced
        for label, emitted in tree.copies(victim):
            start = emitted.index(heading) + len(heading)
            region = "" if opening is None else injected_region(emitted[start:], opening, closing)
            missing = rules_missing_from(tree, victim, emitted, region)
            assert missing is None, (
                f"{label}/{victim}.md shipped with a `## Prompt` whose fence does not parse ({how}) and "
                f"section {missing!r} outside the prompt body; source after the heading: {after!r}"
            )


@prop(examples=150)
def a_broken_conventions_document_aborts_the_build(rnd):
    with tempfile.TemporaryDirectory(prefix="idd-prop-") as tmp:
        tree = Tree(rnd, Path(tmp).resolve())
        heading = rnd.choice(REQUIRED + REVIEW_ONLY)
        how = rnd.choice(["missing", "renamed", "demoted", "empty", "fenced"])
        sections = [(h, b) for h, b in tree.rules.items() if h != heading] + tree.others
        if how == "renamed":
            sections.append((heading + rnd.choice([" rules", ":", " (v2)", "s"]), tree.rules[heading]))
        elif how == "empty":
            sections.append((heading, rnd.choice(["", " ", "\t", NL])))
        elif how == "fenced":
            sections.append((heading, f"{tree.rules[heading]}{NL}{NL}{FENCE}{rnd.choice(['', 'text'])}{NL}{words(rnd)}{NL}{FENCE}"))
        doc = conventions_doc(rnd, sections)
        if how == "demoted":
            doc += f"### {heading}{NL}{NL}{tree.rules[heading]}{NL}"
        tree.write(rnd, conventions=doc)
        failure = tree.build()
        assert failure is not None, (
            f"build shipped agents although the conventions section {heading!r} is {how}; document: {doc!r}"
        )


run()
