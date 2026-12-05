# Error Messages — /issue-pr-review

All errors follow the rich format: symbol + description + fix action.

**A block here that stops the run is followed by the run-stats footer** — see `references/run-stats.md`. A stop is a terminal outcome like any other, so the error block never ends the run without the footer. A stop that happens before the run clock was captured prints `elapsed n/a`. A `⚠` block that warns and continues is not a terminal outcome and prints no footer of its own.

---

## Prerequisite Errors

### Not a git repository

**Trigger:** `git rev-parse --git-dir` fails.

```
✗ Not inside a git repository

  To fix:  cd into your project directory
  Check:   ls -la .git
  Docs:    https://github.com/luongnv89/idd/blob/main/docs/platform-github.md
```

### GitHub CLI not installed

**Trigger:** `which gh` fails.

```
✗ GitHub CLI (gh) not found

  To fix:  brew install gh   (macOS)
           https://cli.github.com (other)
  Docs:    https://cli.github.com
```

### Not authenticated

**Trigger:** `gh auth status` fails.

```
✗ Not authenticated with GitHub

  To fix:  gh auth login
  Docs:    https://cli.github.com/manual/gh_auth_login
```

---

## Configuration Errors

### Invalid config on the default branch

**Trigger:** `gi-config.py --ref "$base_oid"` exits 3.

```
✗ Invalid config: .idd.yml

  origin/{base}: {key} — {reason}

  To fix:  correct .idd.yml on {base}; a PR cannot fix the config that judges it
  Docs:    https://github.com/luongnv89/idd/blob/main/docs/config-schema.md
```

---

## PR Errors

### PR not found

**Trigger:** `gh pr view {N}` fails.

```
✗ PR #{N} not found

  To fix:  gh pr list --json number,title,headRefName
  Check:   is this the right repository?
  Docs:    https://github.com/luongnv89/idd/blob/main/docs/platform-github.md
```

### No PR for current branch

**Trigger:** No PR number provided and `gh pr view` fails for current branch.

```
✗ No PR found for branch {branch_name}

  To fix:  gh pr create
  Or:      /issue-pr-review <PR_NUMBER>
  Docs:    https://github.com/luongnv89/idd/blob/main/docs/platform-github.md
```

### PR already closed/merged

**Trigger:** PR state is `CLOSED` (stop) or `MERGED` (no review; SKILL.md Step 1.4).

```
⚠ PR #{N} is already closed
○ PR #{N} is already merged
```

---

## Linked Issue Errors

### Linked issue unreadable at the review boundary <!-- a:rve-linked-issue-unreadable -->

**Trigger:** the PR body links an issue (`Closes #{N}` or a first-line `Refs #{N}`), but neither the Step 1
*Depth gate* refresh nor its direct-`gh` degrade returns a usable record — on the
first attempt or on the single re-run. This is a **stop**, not a degrade: Step 3
would otherwise verify acceptance criteria against an empty snapshot and report
the `acceptance_criteria` hard-block as `pass`. When
`review.require_acceptance_criteria_check` is `false` (Step 3 reports
`○ acceptance_criteria: disabled`) this error is still raised: the flag governs
how the dimension is reported, not whether the linked issue was read. Full
reasoning: *The empty-record fail-safe* in `references/review-loop-mechanics.md`. A PR
with **no** linked issue is not this error and is never stopped by it — same
section.

**Placeholders:** this is the one entry in this file where `{N}` is **not** the
PR number. Here `{N}` is the **linked issue** being read — the number `Closes #N`
(or `Refs #N`) names — and `{PR}` is the pull request under review. The resume command takes
`{PR}`; re-running the review against the issue number reviews the wrong PR, or
none.

```
✗ Cannot read linked issue #{N} — review stopped

  To fix:  gh issue view {N} --json number,title,body,labels
  Then:    /issue-pr-review {PR}
  Docs:    https://github.com/luongnv89/idd/blob/main/docs/platform-github.md
```

---

## CI Errors

### CI check timeout

**Trigger:** CI checks still running after `review.ci_timeout` seconds.

```
⚠ CI checks still running after {timeout}s

  To fix:  wait and re-run /issue-pr-review {N}
  Check:   gh pr checks {N} --json name,state,bucket
  Docs:    https://github.com/luongnv89/idd/blob/main/docs/platform-github.md
```

### CI failed but was not blocking

**Trigger:** Step 5 reached verdict `fail` while `review.ignore_ci_billing_failures` is `true`.

```
⚠ {N} CI checks failed — not blocking (review.ignore_ci_billing_failures: true)

  Failing: {check_name} ({bucket}/{state})
           {check_link}
  Result:  PARTIAL — ci_status recorded as failed@{sha40}, PR not merged
  To fix:  gh run view {run_id} --log-failed
  Undo:    set review.ignore_ci_billing_failures: false in .idd.yml
  Docs:    https://github.com/luongnv89/idd/blob/main/docs/config-schema.md
```

This is a `⚠`, never a `✓`: the checks did fail, and the flag ignores **any**
terminal CI failure because GitHub exposes no API field naming a billing one.
This skill's own auto-merge gate excludes the path by name — an ignored CI
failure is never clean — and `/auto-pilot` re-runs its own wait and still
refuses to merge.

Print `{bucket}` and `{state}` together, both from the check's `failing[]`
entry. `bucket` is gh's **raw** bucket: a terminal `STARTUP_FAILURE` or `STALE`
still carries `bucket: pending`, so `build (pending)` under a "checks failed"
heading reads as a check that is still running. `{state}` is what names the
failure.

### CI log fetch failed

**Trigger:** `gh run view {run_id} --log-failed` fails.

```
⚠ Could not fetch CI failure logs

  To fix:  gh run view {run_id} --log-failed
  Check:   gh run list --json databaseId,status,conclusion
  Docs:    https://cli.github.com/manual/gh_run_view
```

---

## Fix Errors

### Push failed

**Trigger:** `git push` fails after applying fixes.

```
✗ Failed to push fixes to {branch_name}

  To fix:  check remote access: git remote -v
  Check:   do you have push permission? gh repo view --json viewerPermission
  Docs:    https://github.com/luongnv89/idd/blob/main/docs/platform-github.md
```

### Merge failed

**Trigger:** `gh pr merge` fails and a re-read of `state` is not `MERGED`, including a head that moved after the merge identity check, which `--match-head-commit` refuses.

```
⚠ Auto-merge failed: {reason}

  Manual merge required.
  PR:  {pr_url}
```

### Cleanup incomplete

**Trigger:** the post-merge cleanup reported `ok: false`. The PR **is** merged; something local was kept on purpose (a dirty worktree, one holding untracked or ignored files, unmerged commits, a stash that would not pop, a diverged base). The result stays `MERGED`.

```
⚠ Cleanup incomplete — PR #{N} is merged; {n} item(s) kept
  {problems[0]}
  {problems[1]}

  Docs:  https://github.com/luongnv89/idd/blob/main/docs/post-merge-cleanup.md
```

### Stale merge authorization

**Trigger:** the merge identity check before an auto-merge fails: the head no longer equals `verified_head`, the live base branch is ahead of it (`behind_by` above 0), or the read or compare call failed. Nothing was merged. Patch-id or diff equality with the checked commit never clears it.

```
⚠ Merge identity: stale ({reason}) — not merged

  To fix:  gh pr update-branch {N}
  Then:    re-run /issue-pr-review {N} --auto (the new head gets fresh CI)
  PR:      {pr_url}
  Docs:    https://github.com/luongnv89/idd/blob/main/docs/platform-github.md
```

### Merge conflict with base

**Trigger:** the PR head cannot be rebased onto its base — during the mandatory
repo sync, or when `gh pr merge` reports the branch is not mergeable. Print the
exact rebase command and stop; never resolve a conflict unattended, and never
force-push to "clear" it.

```
✗ PR #{N} conflicts with {base_branch}

  To fix:  git fetch origin && git rebase origin/{base_branch}
  Then:    resolve the conflicts, git rebase --continue, git push --force-with-lease
  PR:      {pr_url}
```

---

## Progress record

### Progress record found
```
◆ Progress record for PR #N — stopped at step {k}/7 {step_name}, cycle {c}
  Completed:   steps {completed}
  Findings:    {open} open, {noted} noted
  Head:        {sha7} ({workspace})
  Written:     {age} ago by {user}@{host}
  ⚠ another session may still be running        (written < 10 min ago only)

  Resume from step {k}/7? [Y/n]
```
**Trigger:** interactive run; `gi-progress.py --read` returned `status: ok` with `verdict: bound` (`references/progress-record-mechanics.md`). `--resume` answers yes without the prompt; a decline clears the record and the review starts fresh.

### Progress record may be live
```
⚠ Progress record for PR #N written {age_s}s ago — another session may still be running

  Not resumed: this review starts fresh and replaces the record.
  To fix:  wait ten minutes and re-run, or pass --resume to take it over
```
**Trigger:** an auto run without `--resume` found its owner's bound record with `age_s` 600 or less (`references/progress-record-mechanics.md`). Non-fatal.

### Conflicting resume flags
```
✗ --resume and --no-resume cannot be combined

  To fix:  /issue-pr-review N --resume     (continue the recorded review)
           /issue-pr-review N --no-resume  (discard it and start over)
```
**Trigger:** both flags were passed. Stops before any read or write.

### Progress record is stale
```
⚠ Progress record is stale ({reason}) — starting from Step 1

  The record for PR #N no longer matches git or GitHub; it was cleared.
  Docs:  https://github.com/luongnv89/idd/blob/main/src/skills/issue-pr-review/references/progress-record-mechanics.md
```
**Trigger:** the record is `corrupt` or `expired`, the script's `verdict` is `stale`, or a live read disagrees (a closed PR, another head branch, an author push, a cross-repository PR). Non-fatal — `--clear`, then a fresh review.

### Progress record unavailable
```
⚠ Progress record unavailable — this review cannot resume if it is killed

  To fix:  check that python3 and git run here, then re-run /issue-pr-review N
```
**Trigger:** `gi-progress.py` exited 4, exited 3 twice, or `python3` is missing. Printed once; the review stops writing records and continues.

## Stagnation

### Same issues across cycles

**Trigger:** Identical issues found in 2 consecutive review cycles.

```
⚠ Stagnation detected — same {N} issues found in cycles {A} and {B}

  The automated fixer cannot resolve these issues.
  Manual attention required:
    ● [category] description (file:line)
```
