# /issue-creator — Normalize mode

## Mode: Normalize Existing Issue


### Step 1 — Fetch Issue

```bash
python3 references/scripts/gi-issue.py {N} \
  --fields number,title,body,labels,assignees,state,comments
```

Read `.issue` from the JSON envelope. Exit 3 is a stop. No `python3`, exit 2 (an unresolved script path), or exit 4 degrades to `gh issue view {N} --json number,title,body,labels,assignees,state,comments`.

**This mode rewrites the issue body**, and the cache is repo-wide — `/issue-resolver` reads the same issue with the same field list, so a stale entry outlives this skill. Every `gh issue edit` below is therefore followed by a **mandatory** `python3 references/scripts/gi-issue.py {N} --invalidate`, and every verify-after-write read goes straight to `gh` rather than through the cache. Verifying a write against a cached pre-write body proves nothing.

If not found:
```
✗ Issue #42 not found

  To fix:  gh issue list --json number,title
  Check:   is this the right repository?
```

### Step 2 — Check Already Normalized

Look for `<!-- idd:normalized v1 -->` (or legacy `<!-- gitissue:normalized v1 -->`) as a standalone HTML comment in the issue body.

If found, first finish a cut-off run's tail. <!-- a:ic-normalize-tail --> Only when `issue.normalize_comment` is true, read `gh issue view {N} --json state,comments` live. When the issue is open, the latest comment with `viewerDidAuthor` true that holds Step 8's backup summary line was created in the last 24 hours (`date -u` gives now), and no later comment opens with Step 10's `Normalized by IDD Stack` line, post Step 10's comment, print the recovery block of `references/resume-cut-off.md` with `✓ Issue #42: recovered — normalization comment posted`, and stop. A closed issue or an older backup is a finished normalization, which can lack that comment: never post it there. **Staged labels**, on every marker hit and before either output: when `normalize-{N}.json` in the stage directory (`references/stage-file.md`) names issue N and is under 24 hours old, apply its labels as Step 11 does, but only names that the live `gh label list --json name --limit 200` holds and the live issue lacks, passing the live list's value, never the stage's; then remove the stage and say so in the recovery block (`✓ Issue #42: recovered — 2 suggested labels applied`). Every other marker hit prints:
```
✓ Issue #42 is already normalized (v1, 2026-03-20). No changes needed.
```
Stop. The date is today's date in YYYY-MM-DD format.

Important: if the marker text appears inside a code block or blockquote, it is not a real marker — proceed with normalization.

### Step 3 — Check Issue State

If the issue is locked:
```
✗ Issue #42 is locked

  To fix:  unlock the issue in GitHub's web UI, then retry
```
Stop.

If the issue body exceeds 60,000 characters, note this — Metadata will be truncated in Step 5 to stay under GitHub's 65KB limit.

### Step 4 — Security Label Check

Check labels for: `security`, `CVE`, `vulnerability` (case-insensitive).

If found and `--force` not used:
```
⚠ Issue #42 has a security label (security). Skipping normalization.
  Codebase context could reveal exploit details.

  To override: /issue-creator 42 --force
```
Stop.

### Step 5 — Generate Normalization Content

Classify type from the existing issue content, then resolve templates from `issue.template` (same rule as Create Step 4: `"default"` → bundled `templates/`, else the configured directory):

1. Preserve the entire original issue body in `> **Reporter Context**` blockquote
2. Fill all template sections from the issue text (type, description, acceptance criteria, constraints per Create Step 4 item 6 — omitted when none are stated, metadata)
3. Place `<!-- idd:normalized v1 -->` at the top
4. If original body > 60K chars, truncate Metadata to fit under 65KB

**Note:** Normalization is structure-only — it restructures the issue into the standard template without scanning the codebase. No affected files, technical notes, or architecture constraints are added.

### Step 6 — Preview with Confidence Scores

```
● Fetching issue #42...

◆ Normalization Preview
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  + Type:        bug (high)
  + Criteria:    3 acceptance criteria (medium)
  + Labels:      +bug, +auth
  = Original:    preserved in Reporter Context block

Apply normalization? [Y/n/dry-run]
```

`+` = added field, `=` = preserved field. Confidence markers follow the preview and issue-body columns of `references/confidence-scoring.md`.

Wait for confirmation. `n` → stop. `dry-run` → proceed to Step 7.

**Auto mode (`references/docs/auto-mode.md`) — never blocks.** This is the gate an orchestrator hits when it drives `/issue-creator N` to normalize an unstructured issue mid-loop (`/auto-pilot` declares issue-creator as its optional mid-loop normalizer), so it must never wait. Print the preview block (it is the record of what was applied), then **auto-apply** the normalization instead of showing `Apply normalization? [Y/n/dry-run]`, and log:

```
  ⚠ Auto mode: normalization confirmation skipped — applying normalization to issue #42.
```

Auto mode always takes the **apply** path — never `n`, never `dry-run`. An explicitly passed `--dry-run` flag still wins (an explicit request overrides the auto default), exactly as `--refresh-model-data` is honored under auto mode.

Auto-approval covers the *decision to normalize*, nothing else: continue to Step 8 and post the backup comment as normal. **The backup remains mandatory and still aborts the run if it fails** — auto mode removes confirmation prompts, never data-safety stops.

### Step 7 — Dry Run Check

If `--dry-run` was specified or selected at the prompt:
```
○ Dry run complete. No changes applied.
```
Stop.

### Step 8 — Backup Original Body

First, when `issue.labels_auto_suggest` is true and Step 5 suggested new labels, stage them as `normalize-{N}.json` (`{"issue": N, "labels": [...], "created_at": <UTC now>}`, `references/stage-file.md`), so a run cut off before Step 11 keeps them. Remove it after Step 11.


Post a backup comment with the original body before making any edits. This is a data safety requirement — if the backup fails, abort entirely. Never edit the issue body without a verified backup.

**Reuse a cut-off run's backup.** <!-- a:ic-backup-reuse --> First read `gh issue view {N} --json body,comments`: only when a backup comment with `viewerDidAuthor` true already contains that body byte for byte, skip the post, print `○ recovered — backup comment already posted`, and go to Step 9. Any difference posts a new backup:

```bash
gh issue comment {N} --body "<details><summary>Original issue body (backup by IDD Stack)</summary>

{original_body}

</details>"
```

Re-read to verify the backup landed (`references/docs/platform-github.md` driver rule 2) — do not trust the exit code alone:

```bash
gh issue view {N} --json comments --jq '.comments[-1].body'
```

Confirm the output contains the original body inside the `<details>` backup block. If verification fails:
```
✗ Failed to post backup comment for issue #42

  Normalization aborted — original issue body is unchanged.
  To fix:  check your permissions: gh issue comment 42 --body "test"
```
Stop. Do not edit the issue body.

### Step 9 — Update Issue Body

```bash
gh issue edit {N} --body "{normalized_body}"
# MANDATORY, not optional: the cache is now stale by construction, and the
# entry is repo-wide — /issue-resolver reads this issue with the same field
# list, so a surviving pre-normalization body makes it re-normalize an
# already-normalized issue (a second backup comment, and the normalized body
# nested inside a second Reporter Context block).
python3 references/scripts/gi-issue.py {N} --invalidate
```

Re-read the body and confirm `<!-- idd:normalized v1 -->` is the first line. Read it straight from `gh`, never from the cache — verifying a write against a cached pre-write body proves nothing:

```bash
gh issue view {N} --json body --jq '.body'
```

If the marker is missing, stop and report — do not claim normalization succeeded. Also compare the complete fetched body with the approved normalized body; a marker alone does not prove the content was saved. On mismatch, report the update as unverified and retain the backup link.

### Step 10 — Post Normalization Comment

If `issue.normalize_comment` is true:

```bash
gh issue comment {N} --body "🔧 **Normalized by IDD Stack**

Added: type classification, acceptance criteria, structured description.
Original body preserved in Reporter Context block and backup comment above."
```

### Step 11 — Apply Labels

If `issue.labels_auto_suggest` is true and new labels were suggested:

```bash
gh issue edit {N} --add-label "{label1},{label2}"
python3 references/scripts/gi-issue.py {N} --invalidate   # mandatory: labels just changed
```

### Step 12 — Report

Apply references/examples.md (Review contract) before printing the summary. Populate statuses from observed results; the examples below show successful checks, not assumed defaults.

```
◆ Issue Normalized: #{N}
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄

  Fetch:             ✓ pass
  Already normal:    ✓ pass (not yet normalized)
  State check:       ✓ pass (unlocked)
  Security check:    ✓ pass (no security labels)
  Generate:          ✓ pass ({type} template applied)
  Dry-run:           ✓ approved
  Backup:            ✓ pass (comment #{comment_id})
  Update:            ✓ pass
  Labels:            ✓ pass ({N} labels applied)
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Result:            DONE

  #{N}  {title}
  https://github.com/owner/repo/issues/{N}
```

Then the *Run Stats Footer* (`references/run-stats.md`) — the last thing a Normalize run prints, at **every** terminal outcome, the stops of Steps 1-4 and a failed update included.
