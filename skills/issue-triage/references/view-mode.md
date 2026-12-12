# View mode — /issue-triage with a cache

Read this file only when `/issue-triage` runs with no `update`, `--limit` or
`--route` and `.idd/triage.json` exists. Step 8 and the *Final Report* block are
SKILL.md sections.

## 2. Parse the cached data

Parse the JSON. If it is malformed, output the error from `references/error-messages.md` and stop:

```
✗ .idd/triage.json is corrupted

  To fix:  rm .idd/triage.json && /issue-triage update
  Check:   was the file edited manually?
```

## 3. Render the cached report

Compute report age from the `updated` timestamp. Render the triage table and the matrix block in Step 8's format, under a cache header; when no cached issue has a `quadrant`, omit the Quad column and the matrix block:

```
◆ Issue Triage (cached)
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Last updated:  {updated timestamp, formatted as YYYY-MM-DD HH:MM UTC}
  Report age:    {Nd Nh} (e.g., "3d 2h")
  Updated by:    {source field from JSON}
  Issues:        {analyzed_count} analyzed

  #  │ Issue              │ Pri │ Quad │ Blocks │ Status
  ───┼────────────────────┼─────┼──────┼────────┼───────────
  1  │ #12 Fix auth       │ P1  │ Q1   │ #15    │ ready
  2  │ #8  Add pagination │ P3  │ Q2   │ —      │ ready

  ⚡ Parallelizable: #12 + #8 (independent)
  ⚠  Stale: 1 issue (>14 days inactive)
  ○  Suggested order: #12 → #8 → #3 → #15
```

## 4. Detect changes and suggest update

Run three local checks against the cache's `updated` timestamp:

1. Count commits since the last triage:

   ```bash
   git log --oneline --since="{updated timestamp from cache}" | wc -l
   ```

2. Compute the report age.
3. Count cached issues whose `updated_at` falls within the 24 hours before `updated` — issues already active at triage time.

Print one line per check that fired, in this order; if none fired, print only the first ending:

```
○ Cached report is up to date. No changes detected since last triage.
○ {N} commit(s) since last triage ({report age} ago).
○ Report is {Nd Nh} old (>24 hours).
○ {N} issue(s) were active at triage time and may have changed.
```

After any fired line, print `  Run /issue-triage update for fresh analysis.` These suggestions are informational — the skill never auto-updates.

Every view-mode exit — corrupted cache, or a rendered report with or without a suggestion — prints the cached *Final Report* block, then closes with the *Run Stats Footer* (`references/run-stats.md`), then **stops**. View mode never writes the file and makes no API call beyond that git log; it skips *Configuration*, so there is no `run_started_epoch` and `elapsed` prints `n/a`.
