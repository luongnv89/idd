# ADR — A Claude version built from the general skills

**Status:** Proposed (2026-12-24).

## Context

The skills work with any SKILL.md-compatible agent (`docs/VALUES.md`, SI7). The maintainer wants a version tuned for Claude models as well, with the general version still maintained, and expects to refresh the Claude version when a new model ships.

## Decision

- `src/` and the committed `skills/` stay the general version. Nothing Claude-specific goes in them.
- The Claude version is the built `skills/` plus the edits in `src/variants/claude/changes.json`. `python3 scripts/claude-variant.py --out <dir>` builds it. It is not committed, so there is no second copy to keep in step.
- Each edit records the exact text it replaces, its reason and the guidance page behind it. `not_applied` records the guidance that was read and left out, and why.
- An edit whose text is no longer found exactly once stops the build. `tests/test-claude-variant.sh` runs that in CI, so a change to the general text cannot silently drop a Claude edit.
- A change that helps every model goes in `src/`, not here.

## Refreshing it for a new model

Read the new model's prompting guide, set `guidance` to its pages and date, then check every entry in `changes` and `not_applied` against it.

## Open

- How the Claude version is distributed: a second plugin, or a release asset.
- No resolve or review run has compared the two versions yet.
