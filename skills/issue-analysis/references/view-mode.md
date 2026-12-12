# View mode — /issue-analysis <N> view

Read this file only for the `view` invocation. It replaces the analysis pipeline
(Steps 1-8) and the persist step.

After the *Bundled dependency precheck* in SKILL.md:

1. Check for `.idd/analysis-<N>.json` at the repo root
2. If the file does not exist, output the empty-state message from `references/error-messages.md` and stop:
   ```
   ○ No analysis found for issue #N. Run /issue-analysis N to generate one.
   ```
3. Read and parse the JSON file. Read `references/output-and-persist.md` and apply its *Validate analysis data* checks, including the requested issue number, before rendering.
4. If the JSON is malformed, unparseable, or fails validation, output the error from `references/error-messages.md` and stop:
   ```
   ✗ .idd/analysis-N.json is corrupted

     To fix:  rm .idd/analysis-N.json && /issue-analysis N
     Check:   was the file edited manually?
   ```
5. Compute report age from the `timestamp` field relative to now
6. Render the full analysis report to terminal using the same `references/docs/terminal-style.md` format as Step 8, with a cache header:

```
◆ Issue Analysis (cached)
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Issue:       #N {title}
  Last run:    {timestamp, formatted as YYYY-MM-DD HH:MM UTC}
  Report age:  {Nd Nh} (e.g., "3d 2h")

  ... (full analysis sections rendered from JSON) ...

○ Cached report. Run /issue-analysis N for fresh analysis.
```

Every view-mode exit — empty state, corrupted JSON, rendered report — closes with the *Run Stats Footer* (`references/run-stats.md`), then stops. View mode never writes to the file or makes API calls.
