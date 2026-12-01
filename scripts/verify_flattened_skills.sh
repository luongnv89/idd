#!/usr/bin/env bash
# verify_flattened_skills.sh — URL-aware self-containment check for flattened skills.
#
# Usage:
#   ./scripts/verify_flattened_skills.sh <skills-root> [source-inventory] [label]
#   ./scripts/verify_flattened_skills.sh /path/to/dist/skills
#   ./scripts/verify_flattened_skills.sh /path/to/repo/skills
#
# Exit 0 when every skill under <skills-root> passes; exit 1 on any failure.
# Mirrors semantics in tests/test-flattened-self-contained.sh.

set -euo pipefail

SKILLS_ROOT="${1:-}"
if [[ -z "$SKILLS_ROOT" || ! -d "$SKILLS_ROOT" ]]; then
  printf '✗ usage: %s <skills-root>\n' "$(basename "$0")" >&2
  exit 1
fi

SKILLS_ROOT="$(cd -- "$SKILLS_ROOT" && pwd)"
SCRIPT_DIR="$(cd -- "$(dirname -- "$0")" && pwd)"
ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
SRC_SKILLS="${2:-$ROOT/src/skills}"
INVENTORY_LABEL="${3:-public}"
if [[ $# -eq 2 && "$(basename "$SRC_SKILLS")" == internal-skills ]]; then
  INVENTORY_LABEL=internal
fi

# One interpreter scans every skill: a process per file made this step most of
# the build's wall time. It reads the file list on stdin (one path per line,
# grouped by skill directory in argument order), prints a FAIL block per bad
# file and a ✗ line per bad skill, and exits 1 when any skill failed.
SCAN_PY="$(cat <<'PY'
import os
import re
import sys
from pathlib import Path

internal = sys.argv[1] == "internal"
skill_args = sys.argv[2:]

URL_RE = re.compile(r"https?://[^\s<>'\"\)]+")
# Each token pattern starts with its literal and checks the boundary after it:
# "not preceded by a word character or a slash", written as a lookbehind over
# the literal. A pattern that starts with the lookbehind is tried at every
# character; one that starts with the literal lets the engine jump to it.
# (pattern, message) for tokens the build must have rewritten.
UNRESOLVED = (
    (re.compile(r"shared/agents/(?<![\w/]shared/agents/)([a-z][a-z0-9-]+\.md)"), "unresolved 'shared/agents/{}'"),
    (re.compile(r"docs/(?<![\w/]docs/)([a-z][a-z0-9-]+\.md)"), "unresolved 'docs/{}'"),
    (re.compile(r"shared/scripts/(?<![\w/]shared/scripts/)([a-z][a-z0-9-]+\.py)"), "unresolved 'shared/scripts/{}'"),
    (re.compile(r"skills/(?<![\w/]skills/)([a-z][a-z0-9-]+)/SKILL\.md"), "bare 'skills/{}/SKILL.md'"),
    (re.compile(r"\{\{skill:([a-z][a-z0-9-]*)\}\}"), "unresolved '{{{{skill:{}}}}}' token"),
)
# (pattern, references/ subdirectory, kind) for bundled files that must exist.
BUNDLED = (
    (re.compile(r"references/agents/(?<![\w/]references/agents/)([a-z][a-z0-9-]+\.md)"), "agents", "agent"),
    (re.compile(r"references/docs/(?<![\w/]references/docs/)([a-z][a-z0-9-]+\.md)"), "docs", "doc"),
    (re.compile(r"references/scripts/(?<![\w/]references/scripts/)([a-z][a-z0-9-]+\.py)"), "scripts", "script"),
)
# Internal inventories also require authored references, not only shared dirs.
# Keep the established public verifier behavior (cross-skill prose exists there).
LOCAL_REF_RE = re.compile(
    r"references/(?<![\w/]references/)([A-Za-z0-9_./-]+\.(?:md|py|sh|txt|ya?ml|json|toml))"
)


def scan(filepath, skill_dir):
    text = filepath.read_text(encoding="utf-8", errors="replace")
    masked = URL_RE.sub(lambda m: " " * len(m.group(0)), text)
    errors = []

    def line_of(m):
        return masked[: m.start()].count("\n") + 1

    for pattern, message in UNRESOLVED:
        for m in pattern.finditer(masked):
            errors.append(f"{message.format(m.group(1))} at line {line_of(m)}")
    for pattern, subdir, kind in BUNDLED:
        for m in pattern.finditer(masked):
            target = skill_dir / "references" / subdir / m.group(1)
            if not target.is_file():
                errors.append(f"missing referenced {kind} file '{target.name}' at line {line_of(m)}")
    for m in LOCAL_REF_RE.finditer(masked) if internal else ():
        target = skill_dir / "references" / m.group(1)
        if not target.is_file():
            line_no = line_of(m)
            if not any(f"at line {line_no}" in error for error in errors):
                errors.append(f"missing referenced file 'references/{m.group(1)}' at line {line_no}")
    return errors


# find lists each skill's files in turn, every path starting with the
# argument that names its skill directory.
files = {arg: [] for arg in skill_args}
current = 0
for line in os.fsdecode(sys.stdin.buffer.read()).split("\n")[:-1]:
    for later in range(current, len(skill_args)):
        if line.startswith(skill_args[later]):
            current = later
            break
    if skill_args:
        files[skill_args[current]].append(line)

failures = 0
for arg in skill_args:
    skill_dir = Path(arg)
    if not (skill_dir / "SKILL.md").is_file():
        print(f"✗ {skill_dir.name}: SKILL.md missing", file=sys.stderr)
        failures += 1
        continue
    bad = 0
    for line in files[arg]:
        filepath = Path(line)
        try:
            errors = scan(filepath, skill_dir)
        except Exception:
            import traceback

            traceback.print_exc()
            bad += 1
            continue
        if errors:
            bad += 1
            print(f"FAIL: {filepath}")
            for e in errors:
                print(f"  {e}")
            sys.stdout.flush()
    if bad:
        print(f"✗ {skill_dir.name}: {bad} file(s) with unresolved references", file=sys.stderr)
        failures += 1
sys.exit(1 if failures else 0)
PY
)"

failures=0

# Only immediate authored packages are required (not metadata/ordinary dirs).
# Explicit inventories may be absent, e.g. fixtures without internal skills.
if [[ -d "$SRC_SKILLS" ]]; then
  for src_skill_dir in "$SRC_SKILLS"/*/; do
    [[ -d "$src_skill_dir" ]] || continue
    [[ -f "$src_skill_dir/SKILL.source.md" ]] || continue
    name="$(basename "$src_skill_dir")"
    if [[ ! -f "$SKILLS_ROOT/$name/SKILL.md" ]]; then
      printf '✗ missing %s skill output: %s/SKILL.md\n' "$INVENTORY_LABEL" "$name" >&2
      failures=$((failures + 1))
    fi
  done
fi

skill_dirs=()
for skill_dir in "$SKILLS_ROOT"/*/; do
  [[ -d "$skill_dir" ]] || continue
  skill_dirs+=("$skill_dir")
done

if [[ ${#skill_dirs[@]} -gt 0 ]]; then
  if ! { find "${skill_dirs[@]}" -type f \( \
      -name "*.md" -o -name "*.txt" -o -name "*.yml" \
      -o -name "*.yaml" -o -name "*.json" -o -name "*.toml" \
      -o -name "*.py" -o -name "*.sh" \
    \) || true; } | python3 -c "$SCAN_PY" "$INVENTORY_LABEL" "${skill_dirs[@]}"; then
    failures=$((failures + 1))
  fi
fi

if [[ "$failures" -gt 0 ]]; then
  exit 1
fi
exit 0