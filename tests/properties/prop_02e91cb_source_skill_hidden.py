"""Bug #109 (fix 02e91cb): repo-wide installers discovered the unbundled authoring tree.

Authored skill prompts were named SKILL.md, the filename installers such as asm
look for, so the half-finished packages under src/ were offered for install.
The fix names the authored prompt SKILL.source.md and has the build emit it as
SKILL.md.

Properties, for any source tree written to that convention:
  1. the build discovers exactly the directories holding SKILL.source.md and
     emits each as an installable package: one SKILL.md carrying the authored
     prompt, no SKILL.source.md, every other file at its authored path;
  2. discovery keys on the source name alone: a directory without
     SKILL.source.md is never a skill, whatever else it holds.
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

FIX = "02e91cb"
FILES = ["scripts/build.py"]
# scripts/build.py is a shim over scripts/build/ today, so the fix's hunks are
# undone where they live now: both discovery functions and the emit rename.
REVERT_SUBS = [
    (
        "scripts/build/inventory.py",
        "        if not (entry / SOURCE_SKILL_MD).is_file():\n",
        '        if not (entry / "SKILL.md").is_file():\n',
    ),
    (
        "scripts/build/inventory.py",
        "        skill_md = entry / SOURCE_SKILL_MD\n",
        '        skill_md = entry / "SKILL.md"\n',
    ),
    (
        "scripts/build/emit.py",
        "        dst_rel = Path(OUTPUT_SKILL_MD) if rel == Path(SOURCE_SKILL_MD) else rel\n        dst = out_dir / dst_rel\n",
        "        dst = out_dir / rel\n",
    ),
]

build = load("scripts/build.py")
LOWER = string.ascii_lowercase


def words(rnd, lo=2, hi=8):
    return " ".join(text(rnd, LOWER, 2, 7) for _ in range(rnd.randint(lo, hi)))


def names(rnd, count, prefix):
    out = set()
    while len(out) < count:
        out.add(prefix + text(rnd, LOWER, 3, 7) + rnd.choice(["", "-" + text(rnd, LOWER + string.digits, 1, 4)]))
    return sorted(out)


def prompt(rnd, name, extra=""):
    return f"---\nname: {name}\ndescription: {words(rnd)}\n{extra}---\n# {words(rnd, 1, 3)}\n\n{words(rnd, 3, 20)}\n"


def extra_files(rnd):
    """Authored files beside the prompt: text is copied as written (no logical reference in it)."""
    files = {}
    for _ in range(rnd.randint(0, 4)):
        folder = rnd.choice(["", "references/", "templates/", "references/" + text(rnd, LOWER, 2, 5) + "/"])
        ext = rnd.choice([".md", ".txt", ".yml", ".png"])
        body = bytes(rnd.randrange(256) for _ in range(rnd.randint(0, 40))) if ext == ".png" else (words(rnd, 1, 12) + "\n").encode()
        files[folder + text(rnd, LOWER, 3, 8) + ext] = body
    return files


def write_tree(base, files):
    for rel, body in files.items():
        path = base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)


def tree_of(base):
    return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*") if p.is_file()}


def installable(tree):
    """What a repo-wide installer offers: every directory that holds a SKILL.md."""
    return {p.parent.relative_to(tree).as_posix() for p in tree.rglob("SKILL.md")}


@prop()
def every_authored_skill_is_built_as_an_installable_package(rnd):
    with tempfile.TemporaryDirectory(prefix="idd-prop-") as tmp:
        root = Path(tmp).resolve()
        src, out = root / "src", root / "out"
        authored = {}
        for name in names(rnd, rnd.randint(1, 4), "sk"):
            files = extra_files(rnd)
            files["SKILL.source.md"] = prompt(rnd, name).encode()
            authored[name] = files
            write_tree(src / "skills" / name, files)
        assert installable(src) == set(), "fixture error: the authored tree must hold no SKILL.md"

        log = io.StringIO()
        try:
            with contextlib.redirect_stderr(log), contextlib.redirect_stdout(log):
                build.build(out, src, no_root_skills=True)
        except build.BuildError as exc:
            raise AssertionError(f"build aborted on a conventional source tree {sorted(authored)}: {exc}") from None

        built = installable(out / "skills") if (out / "skills").is_dir() else set()
        assert built == set(authored), f"authored skills {sorted(authored)} but the build made {sorted(built)} installable"
        for name, files in authored.items():
            expected = {("SKILL.md" if rel == "SKILL.source.md" else rel): body for rel, body in files.items()}
            emitted = tree_of(out / "skills" / name)
            assert emitted == expected, (
                f"skill {name!r}: authored {sorted(files)} but emitted {sorted(emitted)}"
                + ("" if sorted(emitted) != sorted(expected) else " with different content")
            )


@prop()
def only_a_source_prompt_makes_a_directory_a_skill(rnd):
    with tempfile.TemporaryDirectory(prefix="idd-prop-") as tmp:
        src = Path(tmp).resolve() / "src"
        (src / "skills").mkdir(parents=True)
        (src / "deprecated-skills").mkdir()
        public, distributed = set(), set()
        for name in names(rnd, rnd.randint(1, 6), "d"):
            kind = rnd.choice(["source", "source", "empty", "readme", "installer-name", "nested-source"])
            files = extra_files(rnd)
            if kind == "source":
                files["SKILL.source.md"] = prompt(rnd, name).encode()
                public.add(name)
            elif kind == "readme":
                files["README.md"] = (words(rnd) + "\n").encode()
            elif kind == "installer-name":
                files["SKILL.md"] = prompt(rnd, name).encode()
            elif kind == "nested-source":
                files["references/SKILL.source.md"] = prompt(rnd, name).encode()
            (src / "skills" / name).mkdir()
            write_tree(src / "skills" / name, files)
        for name in names(rnd, rnd.randint(0, 4), "old"):
            opted_in = rnd.random() < 0.5
            source_named = rnd.random() < 0.7
            body = prompt(rnd, name, "distribute: true\n" if opted_in else "").encode()
            write_tree(src / "deprecated-skills" / name, {"SKILL.source.md" if source_named else "SKILL.md": body})
            if opted_in and source_named:
                distributed.add(name)

        found = build._discover_public_skills(src)
        assert found == sorted(public), f"directories with SKILL.source.md: {sorted(public)}; discovered: {found}"
        found_old = build._discover_distributed_deprecated(src)
        assert found_old == sorted(distributed), (
            f"deprecated skills opting in through SKILL.source.md: {sorted(distributed)}; discovered: {found_old}"
        )


run()
