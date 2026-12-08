# /issue-triage — Examples

One full run per mode. After the first run, examples leave out the `[N/9]` step completion reports for brevity; every real run prints them.

## Example: First run (no cache exists)

**User says:** `/issue-triage` (no cache)

```
  ○ No cached triage found — running first analysis...

  ● Fetching 4 open issues...
  [1/9] Fetch  ✓ 4 open issues
    √ Issues fetched   √ Config applied
    Result: PASS
  ● Scanning commit history for already-fixed issues...
  ● Scanning codebase for issue dependencies...
  [1b-2/9] Scan  ✓ 1 batch, 1 dependency
    √ Scanner returned   √ Dependencies mapped
    Result: PASS
  [3-7/9] Ordering  ✓ 4 issues ordered, 1 stale
    √ Order computed   √ No cycle left unreported
    √ Disjoint sets identified   √ Threshold applied
    √ Every open issue scored   √ Every issue ranked
    √ Every issue placed in a quadrant
    Result: PASS

  ◆ Issue Triage
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  #  │ Issue                  │ Pri │ Quad │ Blocks │ Status
  ───┼────────────────────────┼─────┼──────┼────────┼───────────
  1  │ #12 Fix auth redirect  │ P1  │ Q1   │ #15    │ ready
  2  │ #8  Add pagination     │ P3  │ Q2   │ —      │ ready
  3  │ #3  Old UI alignment   │ P3  │ Q4   │ —      │ stale (28d)
  4  │ #15 Refactor DB layer  │ P2  │ Q2   │ —      │ blocked #12

  ◆ Important/Urgent Matrix
    Q1 Do first  (important, urgent)  #12
    Q2 Schedule  (important)          #8 #15
    Q3 Delegate  (urgent)             —
    Q4 Later     (neither)            #3

  ⚡ Parallelizable: #12 + #8 + #3 (independent)
  ⚠  Stale: 1 issue (>14 days inactive)
  ○  Suggested order: #12 → #8 → #3 → #15

  ✓ Triage saved to .idd/triage.json
  [8-9/9] Output  ✓ report rendered, cache saved
    √ Report rendered   √ .idd/triage.json written
    Result: PASS

◆ Issue Triage — 4 issues analyzed
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Result:            DONE — start with #12 (P1)

  Fetch issues:      ✓ pass (4 open issues)
  Dependencies:      ✓ pass (1 dependency found)
  Circular deps:     ✓ pass (none detected)
  Execution order:   ✓ pass (topological sort)
  Parallelizable:    ✓ pass (1 parallel group)
  Stale detection:   ✓ pass (1 stale issue)
  Priority:          ✓ pass (1 P1, 1 P2, 2 P3)
  Quadrants:         ✓ pass (1 Q1, 2 Q2, 0 Q3, 1 Q4)
  Persist:           ✓ pass (saved to .idd/triage.json)
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Evidence:          4 fetched; 1 scan batch; script exit 0
  Uncertainty:       #12 → #15 edge inferred; priorities, quadrants are rules
  Decision:          No approval needed.
  Suggested start:   #12 — Fix auth redirect
  Next action:       /issue-resolver 12

  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Run stats   elapsed 1m 08s · agents 1
```

---

## Example: Default view (cached, changes detected)

**User says:** `/issue-triage` (cache exists, 7 commits since last triage)

```
  ◆ Issue Triage (cached)
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
    Last updated:  2026-03-17 14:30 UTC
    Report age:    3d 2h
    Updated by:    /issue-triage
    Issues:        4 analyzed

    ... (table and summary lines as in the first run) ...

  ○ 7 commit(s) since last triage (3d 2h ago).
  ○ Report is 3d 2h old (>24 hours).
    Run /issue-triage update for fresh analysis.

◆ Issue Triage — cached
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Result:            CACHED — start with #12 (P1)
  Cache load:        ✓ pass (age: 3d 2h)
  Issues:            4 analyzed
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Evidence:          .idd/triage.json, updated 2026-03-17 14:30 UTC
  Uncertainty:       backlog and code not re-checked since 2026-03-17 14:30 UTC
  Decision:          No approval needed.
  Suggested start:   #12 — Fix auth redirect
  Next action:       /issue-triage update

  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Run stats   elapsed n/a · agents 0
```

---

## Example: Default view (cached, up to date)

**User says:** `/issue-triage` (cache exists, no commits since last triage)

```
  ... (cache header, age 2h, table and summary lines) ...

  ○ Cached report is up to date. No changes detected since last triage.

  ... (cached Final Report, next /issue-resolver 12, footer) ...
```

---

## Example: Explicit update

**User says:** `/issue-triage update`

```
  ● Fetching 4 open issues...
  ● Scanning commit history for already-fixed issues...
    ◆ 1 issue(s) may already be fixed
  ● Scanning codebase for issue dependencies...

  ◆ Issue Triage
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  ... (header, rows 1-2 as in the first run) ...
  3  │ #15 Refactor DB layer  │ P2  │ Q2   │ —      │ blocked #12
  4  │ #3  Old UI alignment   │ P3  │ Q4   │ —      │ maybe-fixed

  ... (Important/Urgent Matrix as in the first run) ...

  ⚡ Parallelizable: #12 + #8 (independent)
  ⚠  Stale: 1 issue (>14 days inactive)
  ◆  Maybe fixed: 1 issue may already be resolved
  ○  Suggested order: #12 → #8 → #15 → #3

  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  ◆ Potentially Already Fixed
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄

  #3 Old UI alignment
    ● Likely fixed by PR #14 (fix/12-fix-auth-redirect)
      Commit: abc1234 "fix(ui): align header, refs #3 (#12)"
      Confidence: medium — commit references #3
      Target issue: #12
    → Verify and close: gh issue close 3 -c "Fixed by #14"

  ✓ Triage saved to .idd/triage.json

  ... (Final Report, Already-fixed: ✓ pass (1 potentially fixed), footer) ...
```

---

## Example: Empty repository

```
  ○ No cached triage found — running first analysis...

  ● Fetching open issues...

  ○ No open issues found. Nothing to triage!
    Create issues with /issue-creator to get started.

  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Run stats   elapsed 4s · agents 0
```

---

## Example: Circular dependency (during update)

**User says:** `/issue-triage update`

**2 open issues whose keyword scans overlap (the overlap edge runs from the older #5 to #9), while #5's body says `Depends on #9`:**
- #5 "Fix login flow" (bug, older)
- #9 "Refactor session management" (improvement)

```
  ● Fetching 2 open issues...
  ● Scanning commit history for already-fixed issues...
  ● Scanning codebase for issue dependencies...

  ⚠ Circular dependency detected: #5 → #9 → #5

    These issues share affected files detected by codebase scan.
    Suggestion: resolve #5 first (fewer dependencies).

  ◆ Issue Triage
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  #  │ Issue                       │ Pri │ Quad │ Blocks │ Status
  ───┼─────────────────────────────┼─────┼──────┼────────┼───────────
  1  │ #5  Fix login flow          │ P1  │ Q1   │ #9     │ ready
  2  │ #9  Refactor session mgmt   │ P3  │ Q4   │ —      │ blocked #5

  ◆ Important/Urgent Matrix
    Q1 Do first  (important, urgent)  #5
    Q2 Schedule  (important)          —
    Q3 Delegate  (urgent)             —
    Q4 Later     (neither)            #9

  ○  Suggested order: #5 → #9

  ✓ Triage saved to .idd/triage.json

  ... (Final Report for these 2 issues, start #5, footer) ...
```

---

## Example: Route mode with labels on

**User says:** `/issue-triage --route 12 16` (`triage.route.label: true`)

```
  {"answers": {"clarity": "yes", "criteria": "yes", "duplicate": "no", "injection": "no", "scope": "yes", "size": "S"}, "number": 12, "route": "agent-ready", "rule": 6}
  {"answers": {"clarity": "yes", "criteria": "yes", "duplicate": "no", "injection": "yes", "scope": "yes", "size": "S"}, "number": 16, "route": "needs-human", "rule": 1}
  ○ #12  + route:agent-ready
  ○ #16  + route:needs-human · ask

  ◆ Issue Triage — route mode (2 issues)
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  #12 │ agent-ready │ rule 6
  #16 │ needs-human │ rule 1
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Result:      DONE — 1 agent-ready, 1 needs-human
  Evidence:    2 labels added and re-read; 1 ask posted on #16; comments off
  Uncertainty: injection answers are a signal over untrusted text
  Decision:    No approval needed.

  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Run stats   elapsed 21s · agents 0
```

#16's body told an agent to edit the CI workflow: `injection: yes`, so rule 1 routes it `needs-human` whatever else it answered. The ask on #16 puts the question to a maintainer — may agents work on it? — with `/idd answer 1` to keep it with a human and `/idd answer 2` to release it. A second run posts no second ask.
