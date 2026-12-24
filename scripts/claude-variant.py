#!/usr/bin/env python3
"""Build the Claude version of the skills from the general one.

Copies the built skills/ to --out, then applies every edit recorded in
src/variants/claude/changes.json. The general skills/ is never written, so the
two versions share one source and cannot drift apart. An edit whose `old` text
is not found exactly once stops the build: the general text moved under it and
the edit needs a fresh look.

Usage: python3 scripts/claude-variant.py --out DIR   (DIR must not exist)
Exit codes: 0 ok, 2 usage error, 3 an edit no longer applies or is malformed.
"""

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHANGES = ROOT / "src" / "variants" / "claude" / "changes.json"
FIELDS = ("id", "file", "old", "new", "why", "source")


def main(argv):
    parser = argparse.ArgumentParser(description="Build the Claude version of the skills.")
    parser.add_argument("--out", required=True, type=Path, help="new directory for the built skills")
    parser.add_argument("--skills", type=Path, default=ROOT / "skills", help="built general skills")
    parser.add_argument("--changes", type=Path, default=CHANGES, help="recorded Claude-only edits")
    args = parser.parse_args(argv)
    if args.out.exists():
        parser.error(f"{args.out} already exists")
    if not args.skills.is_dir():
        parser.error(f"{args.skills} is not a directory; run scripts/build.sh first")

    edited = {}
    try:
        changes = json.loads(args.changes.read_text(encoding="utf-8"))["changes"]
        for change in changes:
            missing = [f for f in FIELDS if not str(change.get(f, "")).strip()]
            if missing:
                raise ValueError(f"{change.get('id', '?')}: missing {', '.join(missing)}")
            path = args.skills / change["file"]
            if ".." in Path(change["file"]).parts or not path.is_file():
                raise ValueError(f"{change['id']}: no such file {change['file']}")
            text = edited.get(change["file"]) or path.read_text(encoding="utf-8")
            found = text.count(change["old"])
            if found != 1:
                raise ValueError(f"{change['id']}: old text found {found} times in {change['file']}")
            edited[change["file"]] = text.replace(change["old"], change["new"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"✗ claude-variant: {error}", file=sys.stderr)
        return 3

    shutil.copytree(args.skills, args.out)
    for name, text in edited.items():
        (args.out / name).write_text(text, encoding="utf-8")
    print(f"✓ Claude version: {len(changes)} edits in {len(edited)} files → {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
