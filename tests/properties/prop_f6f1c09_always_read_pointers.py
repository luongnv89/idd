"""Bug #587 (fix f6f1c09): the always-read budget missed unconditional read pointers.

scripts/skill-budget.py sums the bytes of every file SKILL.md tells the agent
to read on every run. Its detector only knew "read X now|first" and "X ... read
it now", so "Read X once", "X; read it once|first" and "Read the *Section* in X"
were not counted and the recorded always_read figures were too low.

Properties:
- every path named by a "read ... once" list, a "read it once|first" sentence or
  a "read the *Section* in ..." list is detected, whatever the casing, list
  shape and surrounding sentence;
- a SKILL.md mixing all pointer forms and near-misses yields exactly the pointed
  paths: sorted, each once, nothing from a near-miss line;
- the forms that were already detected still are, and near-misses alone
  ("Read X when needed", "now reads X once", "Read the table in X", ...) yield
  nothing.
"""

import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from proptest import load, prop, run, text  # noqa: E402

FIX = "f6f1c09"
FILES = ["scripts/skill-budget.py"]

budget = load("scripts/skill-budget.py")

SLUG = string.ascii_lowercase + string.digits + "_-"
TAILS = [".", " at skill start.", " before Phase 0.", ", then print the header.", " — it holds the output contract."]
SECTIONS = ["Review contract", "Closing Summary", "Step 3", "Merge gates", "Output format"]


class Paths:
    """Hands out distinct references/....md paths, so a miss cannot hide behind a duplicate."""

    def __init__(self, rnd):
        self.rnd = rnd
        self.count = 0

    def new(self):
        self.count += 1
        folder = self.rnd.choice(["", "", "docs/", "agents/", "scripts/notes/"])
        return f"references/{folder}{text(self.rnd, SLUG, 0, 8)}f{self.count}.md"


def read_word(rnd):
    return rnd.choice(["Read", "read", "READ", "Then read", "Before anything else, read"])


def listed(rnd, paths):
    """A path list as SKILL.md writes one: backticked items, optional notes, commas and "and"."""
    items = []
    for path in paths:
        item = rnd.choice(["`{}`", "`{}`", "{}"]).format(path)
        if rnd.random() < 0.25:
            item += " (" + rnd.choice(["the catalog", "all of it", "error blocks", "*Closing Summary*"]) + ")"
        items.append(item)
    out = items[0]
    for item in items[1:]:
        out += rnd.choice([", ", " and ", ", and "]) + item
    return out


def once_line(rnd, new):
    paths = [new() for _ in range(rnd.randint(1, 3))]
    return f"{read_word(rnd)} {listed(rnd, paths)} {rnd.choice(['once', 'Once'])}{rnd.choice(TAILS)}", paths


def read_it_line(rnd, new):
    path = new()
    lead = rnd.choice(["Terms are defined in", "The contract lives in", "Output shapes:"])
    middle = rnd.choice(["; ", " — ", ". When the skill starts, ", ", so "])
    word = rnd.choice(["once", "first"])
    return f"{lead} `{path}`{middle}{rnd.choice(['read it', 'Read it'])} {word}{rnd.choice(TAILS)}", [path]


def section_line(rnd, new):
    paths = [new() for _ in range(rnd.randint(1, 3))]
    return f"{read_word(rnd)} the *{rnd.choice(SECTIONS)}* in {listed(rnd, paths)}{rnd.choice(TAILS)}", paths


def older_line(rnd, new):
    """The pointer forms the detector knew before the fix."""
    if rnd.random() < 0.5:
        paths = [new() for _ in range(rnd.randint(1, 3))]
        return f"{read_word(rnd)} {listed(rnd, paths)} {rnd.choice(['now', 'first'])}{rnd.choice(TAILS)}", paths
    path = new()
    return f"The error catalog is `{path}` — **read it now.**", [path]


def near_miss(rnd, new):
    path = new()
    return rnd.choice([
        "Load config once at skill start with `{}`.",
        "The step now reads `{}` once.",
        "Read `{}` when needed.",
        "Read the table in `{}` before merging.",
        "First read `{}`.",
        "Sync now? See `{}`.",
        "On a failure, open `{}` and print the matching block.",
        "Reread `{}` only after a cut-off.",
    ]).format(path)


NEW_FORMS = [once_line, read_it_line, section_line]


@prop()
def once_and_section_pointers_are_detected(rnd):
    new = Paths(rnd).new
    line, paths = rnd.choice(NEW_FORMS)(rnd, new)
    got = budget.always_read_pointers(line)
    assert got == sorted(paths), f"detected {got!r}, want {sorted(paths)!r}, in {line!r}"


@prop()
def a_skill_file_yields_exactly_its_pointed_paths(rnd):
    new = Paths(rnd).new
    lines, want = ["# skill", ""], []
    for _ in range(rnd.randint(2, 8)):
        kind = rnd.random()
        if kind < 0.45:
            line, paths = rnd.choice(NEW_FORMS)(rnd, new)
        elif kind < 0.65:
            line, paths = older_line(rnd, new)
        elif kind < 0.75 and want:
            # The same file pointed at twice counts once.
            again = rnd.choice(want)
            line, paths = f"Read `{again}` once more: read it once per phase.", [again]
        else:
            line, paths = near_miss(rnd, new), []
        lines.append(line)
        want += paths
    rnd.shuffle(lines)
    skill_md = "\n".join(lines) + "\n"
    got = budget.always_read_pointers(skill_md)
    assert got == sorted(set(want)), f"detected {got!r}, want {sorted(set(want))!r}, in {skill_md!r}"


@prop()
def now_and_first_pointers_are_still_detected(rnd):
    new = Paths(rnd).new
    line, paths = older_line(rnd, new)
    got = budget.always_read_pointers(line)
    assert got == sorted(paths), f"detected {got!r}, want {sorted(paths)!r}, in {line!r}"


@prop()
def near_misses_are_not_pointers(rnd):
    new = Paths(rnd).new
    skill_md = "\n".join(near_miss(rnd, new) for _ in range(rnd.randint(1, 6)))
    got = budget.always_read_pointers(skill_md)
    assert got == [], f"detected {got!r} in near-miss lines {skill_md!r}"


run()
