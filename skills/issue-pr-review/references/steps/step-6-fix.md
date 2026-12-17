## Step 6 — Fix Issues [6/7] <!-- a:rv-step6-fix -->

Fix only issues with `action: "fix"`, plus the findings *Fix or file* in `references/discovered-issues.md` decides to fix in this run. Run it on each cycle's `pre_existing` and `action: "note"` findings, except under `--review-only`; a review cycle remains when this cycle is below the effective `review.max_cycles` cap (*Review Loop*). Every other `action: "note"` issue is reported, never fixed; Step 7 files each one or lists it as not filed, with the reason. Carry each `tried` finding to Step 7 as `in_loop_tried`. Keep the attempts in the progress record (*In-loop fix state* below). Sources: each `fail` dimension or UI fix finding, Step 4 test failures, Step 5 CI failures, and each finding with a *Fix or file* `fix` verdict. With none, print `○ no fixable issues (noted: {note_count})` and exit the fix loop; soft-pass is evaluated next, never implied.

The `Closes #{linked_issue}` fix is a **read-modify-write** PR-body edit (driver rule 2 in `references/docs/platform-github.md`): `gh pr view {N} --json body`, prepend `Closes #{linked_issue}` as the **first line** (`references/docs/naming-conventions.md`), `gh pr edit {N} --body "{merged_body}"`, then re-read and confirm `## Decision Record`, the AC Verification table, and any trailing `<!-- idd:qa v1 … -->` marker are still present (a legacy `gitissue:qa` one counts). Never replace the body, and **never** prepend when line 1 is `Refs #{linked_issue}`. <!-- a:rv-closes-body-edit -->

Delegate code fixes to the fixer subagent (`references/agents/fixer.md`), reused across cycles — never edit code in the main context. It scans the staged set (`references/scripts/gi-secscan.py`, Step 2's `--policy-ref`) and commits; you push with `git push origin "$branch_name"`. Spawn: `references/review-loop-mechanics.md`.

```
[6/7] Fix          ✓ fixed {N} issues (noted: {note_count} — not fixed)
```

### In-loop fix state <!-- a:rv-step6-inloop -->

The progress record's `in_loop` carries the *Fix or file* state across a kill. `tried` lists each finding sent with `in_loop: true`, in order, as `{kind, title, location, observation, description}`, written **before** the fixer spawn: the attempt is spent once the request goes out. The script refuses a `tried` that drops or reorders a stored entry. `fixed` lists the `tried` findings the fixer listed under `fixed` that no review since has reported again; each write of it replaces the list.

A resumed review restores both before its first *Fix or file* request or report: `attempted` is the length of `tried`; a finding with the same `kind` and `location` as a `tried` entry goes in with `tried: true`; each `fixed` entry is a `fixed` row unless a review this session reports it again, which files it; every other `tried` entry is `in_loop_tried`.
