# /issue-triage — Ordering rules

## Steps 3-7 — the prose procedure

`references/scripts/gi-triage-graph.py` implements everything in this section, and
SKILL.md runs it. What follows is the authoritative statement of the rules it
applies — read it to understand or audit an ordering, and **run** it by hand
only on the documented degrade path (no `python3`, exit 2, or unparsable
stdout). Exit 3 is not a degrade: it means the scan handed to the script was
invalid, and the fix is the scan, not this procedure.

### Step 3 — Detect Circular Dependencies

Walk the dependency graph and check for cycles using a depth-first traversal.
Visit nodes, and each node's successors, in ascending issue order, so the same
graph always yields the same cycle list and the same broken edges.

If a cycle is found, warn using the format from `references/error-messages.md`:

```
⚠ Circular dependency detected: #12 → #15 → #12

  These issues share affected files detected by codebase scan.
  Suggestion: resolve #12 first (fewer dependencies).
```

The suggestion should recommend resolving the issue in the cycle that has the fewest outgoing dependencies. If tied, prefer the older issue.

Do not abort on circular dependencies — break the cycle by removing the back-edge, note the cycle in the output, and continue with the remaining graph.

### Step 4 — Compute Execution Order

Perform a topological sort on the dependency graph (after breaking any cycles from Step 3).

- Issues with no incoming dependencies come first — they are "ready" to work on.
- Issues blocked by other issues are ordered after their blockers.
- Within the same topological level, sort by: bugs before features before improvements, then by age (oldest first), then by issue number.

Assign a status to each issue, in this precedence order:
- **maybe-fixed** — flagged in Step 1b as potentially already resolved (high or medium confidence)
- **unclear** — not ready (`needs_clarification`, SKILL.md Step 1)
- **blocked #N** — depends on issue #N being resolved first
- **stale (Nd)** — no activity beyond the threshold (Step 6)
- **ready** — none of the above

Issues flagged as `maybe-fixed` are sorted to the bottom of the execution order — there's no point working on them until someone verifies whether the fix actually landed. They still appear in the triage table so the team can review and close them. `unclear` issues sort just above them: kept in the order, never resolved unattended. An issue blocked by a `maybe-fixed` or `unclear` one moves down with it, after it, so every issue still follows its blockers.

### Step 5 — Identify Parallelizable Issues

Find sets of issues at the same topological level that are independent of each other (no shared affected files, no dependency edges between them, not a co-dependent pair). Report only sets of two or more.

These issues can be worked on simultaneously by different developers. Group them for the recommendation output in Step 8.

### Step 6 — Stale Detection

For each issue, compare `updatedAt` to today's date. If the difference exceeds `triage.stale_threshold_days` (default: 14 days), flag the issue as stale.

The stale flag is reflected in both:
- The Status column of the triage table (e.g., `stale (28d)`)
- The summary warning line

### Step 7 — Priority Suggestions

If `triage.auto_priority` is true, assign a suggested priority to each issue based on these heuristics:

**P1 (Critical)**:
- Issues with the `critical` or `urgent` label
- Bugs that block other issues
- Bugs created more than 2x the stale threshold ago

**P2 (Standard)**:
- Bugs that do not block other issues
- Features that block other issues
- Improvements that block multiple (2+) issues

**P3 (Low)**:
- Everything no rule above places: features that block nothing, improvements that block fewer than two issues, and issues with no type

The stale flag never changes a priority: a stale bug that blocks nothing is P2. Priority never changes the execution order from Step 4; the table stays in that order.

### Step 7b — Important/Urgent Quadrant

If `triage.auto_priority` is true, also place each issue on the important/urgent matrix. Compare labels lowercased.

**Urgent** when any of these holds:
- a `critical`, `urgent`, `priority:critical` or `priority:high` label
- a bug that blocks another issue
- a bug created more than 2x the stale threshold ago

**Important** when any of these holds:
- a `critical`, `priority:critical` or `priority:high` label
- the issue blocks another issue
- the type is bug or feature

A `priority:low` label turns off the type and age rules (the last rule of each list). Labels and blocking still count.

| Quadrant | Important | Urgent | Meaning |
|----------|-----------|--------|---------|
| `Q1` | yes | yes | Do first |
| `Q2` | yes | no | Schedule |
| `Q3` | no | yes | Delegate |
| `Q4` | no | no | Later |

The stale flag never changes a quadrant. The quadrant never changes the execution order from Step 4 and never changes the P1/P2/P3 priority.

If `triage.auto_priority` is false, set every priority and every quadrant to null, omit the Pri and Quad columns and the matrix block, and skip priority suggestions.
