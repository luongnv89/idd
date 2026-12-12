#!/usr/bin/env python3
"""Print a split skill in its reading order, as one document.

A skill body may keep a step's lead and point at a per-step reference for the
rest (docs/decisions/shared-contract-pin-artifact.md, D3 as superseded). The
contract tests assert on the *package*, in the order an agent reads it, so this
helper splices each relocated block back where its pointer sits. A test that
needs the raw SKILL file (line cap, pointer checks) reads the file itself.

Usage: skill_flat.py <skill-dir>      (src/skills/<name> or skills/<name>)
Exit 0 with the document on stdout; exit 1 with a message on stderr when a
pointer or a block is missing, so a caller never asserts on a partial document.
"""

import re
import sys
from pathlib import Path

# Each splice: the pointer in the body, the file that holds the block, the
# block's first line, the first line after it (None = end of file), and
# whether the block's headings were demoted one level when it moved.
#   mode "line":   the pointer is a whole line, replaced by the block
#   mode "inline": the pointer is a sentence inside a line, replaced in place
#   mode "after":  the block is inserted after the pointer line, which stays
#   mode "section": the pointer and the heading above it are replaced by the
#                   block, which opens with that heading (and its anchor)
SPLICES = {
    "issue-resolver": [
        dict(pointer=r"^Spawn form — \*\*never set `subagent_type`\*\*", mode="line",
             file="references/pipeline-steps.md",
             start=r"^### Spawning a subagent \(canonical pattern\)", end=r"^\*\*Required return shape"),
        dict(pointer=r"^Run sub-steps 0a–0g in order:", mode="line",
             file="references/steps/step-0-preflight.md",
             start=r"^### 0a — Fetch issue", end=r"^## Step 0e — Workspace$"),
        dict(pointer=r"Design sketches, profiles, the plan comment and the three gates after selection: \*Step 2 — summary\* in `references/steps/step-2-plan\.md`\.",
             mode="inline", file="references/steps/step-2-plan.md",
             after=r"^### Step 2 — summary$", end=None, promote=True),
        dict(pointer=r"^Reviewer and fixer spawns, UI review and the verification recipe:", mode="line",
             file="references/steps/step-4-qa.md",
             after=r"^### Step 4 — summary$", end=None, promote=True),
        dict(pointer=r"^Follow `references/steps/step-5-deliver\.md` in order", mode="line",
             file="references/steps/step-5-deliver.md",
             start=r"^### Verify all tests pass", end=r"^### Deliver-time risk tier"),
        dict(pointer=r"^`--auto` invariants:", mode="line",
             file="references/pipeline-steps.md",
             after=r"^## Auto-Pilot Mode$", end=r"^## Auto-mode behavior by step$"),
    ],
    "issue-pr-review": [
        dict(pointer=r"^Then select the review profile and decide whether an already-QA'd PR is trusted:", mode="line",
             file="references/steps/step-1-gates.md", start=r"^### Depth gate", end=None),
        dict(pointer=r"^At this step, follow `references/steps/step-2-prepass\.md`\.$", mode="section",
             file="references/steps/step-2-prepass.md", start=r"^## ", end=None),
        dict(pointer=r"^At this step, follow `references/steps/step-3-analyze\.md`\.$", mode="section",
             file="references/steps/step-3-analyze.md", start=r"^## ", end=None),
        dict(pointer=r"^At this step, follow `references/steps/step-4-tests\.md`\.$", mode="section",
             file="references/steps/step-4-tests.md", start=r"^## ", end=None),
        dict(pointer=r"^At this step, follow `references/steps/step-5-ci\.md`\.$", mode="section",
             file="references/steps/step-5-ci.md", start=r"^## ", end=None),
        dict(pointer=r"^At this step, follow `references/steps/step-6-fix\.md`\.$", mode="section",
             file="references/steps/step-6-fix.md", start=r"^## ", end=None),
        dict(pointer=r"^At this step, follow `references/steps/review-loop\.md`\.$", mode="section",
             file="references/steps/review-loop.md", start=r"^## ", end=None),
    ],
}


def die(message):
    print(f"skill_flat: {message}", file=sys.stderr)
    sys.exit(1)


def block(path, spec):
    if not path.is_file():
        die(f"{path} is missing")
    lines = path.read_text(encoding="utf-8").split("\n")
    first = spec.get("start") or spec.get("after")
    begin = next((i for i, l in enumerate(lines) if re.search(first, l)), None)
    if begin is None:
        die(f"{path}: no line matches {first!r}")
    if "after" in spec:
        begin += 1
    stop = len(lines)
    if spec.get("end"):
        stop = next((i for i in range(begin + 1, len(lines)) if re.search(spec["end"], lines[i])), None)
        if stop is None:
            die(f"{path}: no line after the block matches {spec['end']!r}")
    body = lines[begin:stop]
    if spec.get("promote"):
        body = [re.sub(r"^#(#+ )", r"\1", l) if l.startswith("####") else l for l in body]
    return "\n".join(body).strip("\n")


def main(argv):
    if len(argv) != 2:
        die("usage: skill_flat.py <skill-dir>")
    root = Path(argv[1])
    skill = next((root / n for n in ("SKILL.source.md", "SKILL.md") if (root / n).is_file()), None)
    if skill is None:
        die(f"{root} holds no SKILL.source.md or SKILL.md")
    text = skill.read_text(encoding="utf-8")
    for spec in SPLICES.get(root.name, []):
        lines = text.split("\n")
        at = next((i for i, l in enumerate(lines) if re.search(spec["pointer"], l)), None)
        if at is None:
            die(f"{skill}: no pointer matches {spec['pointer']!r}")
        moved = block(root / spec["file"], spec)
        if spec["mode"] == "inline":
            lines[at] = re.sub(spec["pointer"], lambda _m: moved, lines[at], count=1)
        elif spec["mode"] == "section":
            top = next(i for i in range(at, -1, -1) if lines[i].startswith("## "))
            lines[top:at + 1] = [moved]
        elif spec["mode"] == "after":
            lines[at] = lines[at] + "\n\n" + moved
        else:
            lines[at] = moved
        text = "\n".join(lines)
    sys.stdout.write(text)


if __name__ == "__main__":
    main(sys.argv)
