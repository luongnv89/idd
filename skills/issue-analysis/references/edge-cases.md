# Edge cases — /issue-analysis

Read this file only when one of these conditions occurs during a run.

## Issue body is empty

If the issue has no body text and `IDD_AUTO_MODE=1` or the analysis was
invoked/delegated by `/auto-pilot`, do not prompt. Warn and proceed with
title-only keywords:
```
⚠ Issue #N has no description. Continuing with title-only analysis (limited confidence).
```

Otherwise, in interactive mode:
```
⚠ Issue #N has no description. Analysis may be limited.

  Continue anyway? [y/N]
```
Default is No. If declined, stop. If accepted, proceed with title-only keywords — the analysis will note limited confidence. Auto mode's title-only continuation is a listed exception ([auto mode](https://github.com/luongnv89/idd/blob/main/docs/auto-mode.md), *Exception table*). <!-- auto:exception=analysis-empty-body -->

## No relevant files found

If the codebase scan finds no matching files:
```
⚠ Could not find files relevant to issue #N

  The issue may reference components not in this codebase.
  Check:   are the keywords in the issue specific enough?
  Tip:     normalize the issue with /issue-creator N first
```
Stop. Analysis requires at least one relevant file.

## Re-analysis (existing JSON)

If `.idd/analysis-<N>.json` already exists when running a full analysis (not view mode), overwrite it silently only after the new analysis passes validation; replace it atomically per `references/output-and-persist.md`. If validation or replacement fails, retain the old cache; report failed readback as unverified.

## Final Report variants

If a step produced no results (e.g. no git history), mark it with a note:

```
  Git history:       ○ skip (no related commits found)
```

If the issue may already be resolved, the same block marks the research row and result:

```
  Research:          ⚡ may already be fixed by {sha7}
  ...
  Result:            DONE (verify already resolved)
```
