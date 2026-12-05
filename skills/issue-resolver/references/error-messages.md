# Error Messages — /issue-resolver

All errors follow the rich error format: what went wrong + `To fix:` command (+ `Docs:` link when useful).

**A block here that stops the run is followed by the run-stats footer** — see `references/run-stats.md` — with the *Closing Summary* `BLOCKED` block (`references/closing-blocked.md`) printed between the two. A stop is a terminal outcome like any other, so the error block never ends the run without the footer. A stop that happens before the run clock was captured prints `elapsed n/a`. A `⚠` block that warns and continues is not a terminal outcome and prints no footer of its own.

## Authentication & Setup

### Not authenticated
```
✗ Not authenticated with GitHub

  To fix:  gh auth login
  Docs:    https://cli.github.com/manual/gh_auth_login
```
**Trigger:** `gh` returns auth error (exit code 4 or "not logged in" in stderr).

### GitHub CLI not found
```
✗ GitHub CLI not found

  To fix:  brew install gh
  Docs:    https://cli.github.com
```
**Trigger:** `gh` command not found in PATH.

### No GitHub remote
```
✗ No GitHub remote configured

  To fix:  git remote add origin <url>
```
**Trigger:** `git remote -v` returns no output or no GitHub URL.

### Not a git repository
```
✗ Not a git repository

  To fix:  git init && git remote add origin <url>
```
**Trigger:** `git rev-parse --git-dir` fails.

### Missing bundled dependency
```
✗ Missing bundled dependency: {missing_file}

  To fix:  asm install https://github.com/luongnv89/idd --skill issue-resolver
           (or reinstall the full distribution)
  Plugin:  claude plugin marketplace add luongnv89/idd
           claude plugin install idd@idd
           (or: claude plugin update idd@idd)

  Then restart the agent session and re-run /issue-resolver.
```
**Trigger:** SKILL.md *Bundled dependency precheck* finds a path in its authoritative list that does not exist relative to the skill directory. Fatal — stop immediately; never continue with an inline or guessed subagent prompt.

## Issue Fetch

### Issue not found
```
✗ Issue #N not found

  To fix:  gh issue list --json number,title
  Check:   is this the right repository?
```
**Trigger:** `gh issue view N` returns 404.

### Issue closed
```
⚠ Issue #N is already closed

  To fix:  gh issue reopen N
  Check:   was this resolved by another PR?
```
**Trigger:** Issue `state` is `closed` in the fetched JSON.

## Guards

### PR already targets issue
```
⚠ PR #{pr_number} already targets issue #N
  https://github.com/owner/repo/pull/{pr_number}

  Use /issue-pr-review {pr_number} to review it instead.
```
**Trigger:** Step 0b finds an open PR whose body contains `Closes #N`, `Fixes #N`, or `Resolves #N`.
**Action:** Stop — the resolve pipeline does not create a second PR for the same issue. Return `status: pr_in_progress` with that PR's `pr_number` and `branch_name`, and **never close the issue**: an unreviewed, unmerged PR is not a resolution, and the caller routes those identifiers into a review of the existing PR (SKILL.md → *0b*, `references/steps/step-1-research.md` → *Early exit*).

### Assigned to another user
```
⚠ Issue #N is assigned to @username

  Proceeding may duplicate work.
  Continue anyway? [y/N]
```
**Trigger:** Issue `assignees` list contains a user other than the current authenticated user.
**Auto:** takes the default No — stop, `skipped_reason: assigned_to_other`. <!-- auto:no -->

### Blocking label
```
⚠ Issue #N has blocking label: {label_name}

  This issue may not be ready for resolution.
  Continue anyway? [y/N]
```
**Trigger:** Issue labels include `wontfix`, `blocked`, or `do-not-merge` (case-insensitive).
**Auto:** takes the default No — stop, `skipped_reason: blocked_label`. <!-- auto:no -->

### Route needs a human
```
⚠ Issue #N has route label: {label_name}

  /issue-triage --route judged it needs a human (the label is the
  verdict; a human removes it to re-route).
  Continue anyway? [y/N]
```
**Trigger:** Issue labels include `triage.route.label_prefix` + `needs-human` (default `route:needs-human`).
**Auto:** takes the default No — stop, `skipped_reason: route_needs_human`. <!-- auto:no -->

### Claimed elsewhere
```
⚠ Issue #N is claimed by run {claim_run} ({claim_login}) on {claim_branch} ({claim_age})

  Another agent may be working on it; a claim never expires on its own.
  To release:  gh issue edit N --remove-label "{claim_label}"
  A dead run's marker under ten minutes old: close it first
  (references/docs/plan-and-claim.md → No expiry).
  Continue anyway? [y/N]
```
**Trigger:** `gi-plan.py check` reads `claim: foreign` at *0c* or in the *Claim write* (`references/docs/plan-and-claim.md`). A yes continues without a claim and never removes the label.
**Auto:** takes the default No — stop, `skipped_reason: claimed_elsewhere`. <!-- auto:no -->

### Plan awaiting approval
```
⚠ Plan for issue #N awaits approval

  The plan comment must be current, and under resolver.plan_approval:
  human approved with the plan-approved label. Then run
  /issue-resolver N again.
  Approve it here and continue? [y/N]
```
**Trigger:** Step 2's *Plan comment*: a plan that had to post could not be posted (an unreadable login included), or, under `human`, no `current` plan with `approved: true` — a fresh post, a stale plan, or a `plan-approved` label that could not be confirmed removed.
**Auto:** takes the default No — stop, `skipped_reason: plan_awaiting_approval`. <!-- auto:no -->

### Issue needs clarification
```
⚠ Issue #N needs clarification: {reasons}

  Resolve anyway? [y/N]
```
**Trigger:** *0c* judges a non-empty body not ready.
**Auto:** takes the default No — stop, `skipped_reason: needs_clarification`. <!-- auto:no -->

## Branch

### Branch already exists (worktree path — Step 0e)
```
⚠ Branch {branch} already exists

  You were creating a worktree for issue #{N}.

  Options:
    continue  — attach a new worktree to the existing branch
              (git worktree add "{wt_dir}" "{branch}")
    fresh     — delete the branch, then retry git worktree add -b

  Choose: [continue/fresh]
```
**Trigger:** `git worktree add -b {branch} {wt_dir}` fails because the branch already exists (Step 0e). On `continue`, set `created_branch_in_step_0e=0` and run `git worktree add "$wt_dir" "$branch"`. On `fresh`, delete the branch, keep `created_branch_in_step_0e=1`, and retry creation.

### Branch already exists (in-place path — Step 0f)
```
⚠ Branch {branch} already exists

  Options:
    continue  — check out the existing branch in this working tree
    fresh     — delete the branch and create it again from {base_branch}

  Choose: [continue/fresh]
```
**Trigger:** `git checkout -b {branch}` fails because the branch already exists (Step 0f, in-place path). On `continue`, run `git checkout {branch}`. On `fresh`, run `git branch -D {branch}` then `git checkout -b {branch}`.

### Worktree creation failed
```
⚠ Could not create the worktree at {wt_dir}

  Falling back to resolving in the current working tree.
  To clean up stale worktrees:  git worktree prune
```
**Trigger:** `git worktree add` fails for a reason other than an existing branch (path already occupied, locked worktree, disk error). Non-fatal — the resolver continues on the in-place path (Repo Sync + branch creation). Interactive only; the worktree offer never runs in auto mode.

### Worktree setup failed
```
⚠ Worktree setup failed at {wt_dir}

  Cleaning up the partial worktree, then falling back to resolving in the
  current working tree.
  Recover manually:  git worktree list && git worktree remove {wt_dir}
                    git worktree prune
```
**Trigger:** local setup preparation fails after the worktree was created (copy error, dependency install failure, bootstrap failure). The resolver removes the partial worktree, deletes only a branch created by this Step 0e, then continues on the in-place path. If cleanup fails, stop and ask the user to run the recovery commands.

## Tests and commits

### Tests failed
```
✗ Tests failed — PR not created

  {test_output_summary}

  To fix:  review failures above and update the code
  Run:     {test_command}
```
**Trigger:** Test runner exits with non-zero status.

### Tests timed out
```
✗ Tests timed out after {timeout}s — PR not created

  The test suite did not complete within the configured timeout.
  To fix:  increase resolve.test_timeout in .idd.yml
  Check:   are tests hanging? Run manually: {test_command}
```
**Trigger:** Test runner does not complete within `resolve.test_timeout` seconds.

### Max commits exceeded
```
⚠ Resolve produced {count} commits (max_commits: {max})

  This may indicate the change is too large for a single issue.
  Continue creating PR? [y/N]
```
**Trigger:** Number of commits created during Step 3 — Implement exceeds `resolve.max_commits`.
**Auto:** takes the default No — no push, no PR; the commits stay on the local branch; recommend splitting the issue, `skipped_reason: max_commits_exceeded`. <!-- auto:no -->

## Deliver

### PR creation failed
```
✗ Failed to create PR

  To fix:  check your permissions and try: gh pr create --title "..." --body "..."
  Check:   is the branch pushed? git push -u origin {branch}
```
**Trigger:** `gh pr create` returns a non-zero exit code.

### Merge conflicts
```
✗ Branch has merge conflicts with {base_branch}

  To fix:  git rebase {base_branch} and resolve conflicts
  Then:    /issue-resolver N (to continue on the rebased branch)
```
**Trigger:** `git push` or `gh pr create` reports merge conflicts with the base branch.

### Push failed
```
✗ Failed to push branch {branch_name}

  To fix:  check remote access: git remote -v
  Check:   do you have push permission? gh repo view --json viewerPermission
```
**Trigger:** `git push -u origin {branch_name}` exits with non-zero status.

### Rate limited during PR creation
```
✗ GitHub API rate limit reached

  To fix:  wait a few minutes, then retry
  Check:   gh api rate_limit --jq '{remaining: .rate.remaining, reset: .rate.reset}'
```
**Trigger:** HTTP 403 with rate limit headers during `gh pr create`.

## Research

### Issue body empty
```
⚠ Issue #N has no description. Resolution may be incomplete.

  Continue anyway? [y/N]
```
**Trigger:** Issue body is empty or null after fetch.
**Auto:** takes the default No — stop, `skipped_reason: empty_body`. <!-- auto:no -->

### Large scope warning
```
⚠ This issue may require changes to {N} files.

  Consider breaking it into smaller issues.
  Continue anyway? [y/N]
```
**Trigger:** Research phase identifies more than 20 potentially affected files.
**Auto:** takes the default No — stop before Step 2 and recommend splitting the issue, `skipped_reason: large_scope`. <!-- auto:no -->

## Progress record

### Progress record found
```
◆ Progress record for issue #N — stopped at step {k}/5 {step_name}
  Completed:   steps {completed}
  Plan:        option {n} — {name}
  QA:          cycle {c}/{ceiling}
  Branch:      {branch_name} @ {sha7} ({workspace})
  Written:     {age} ago by {user}@{host}
  ⚠ another session may still be running        (written < 10 min ago only)

  Resume from step {k}/5? [Y/n]
```
**Trigger:** interactive run; `gi-progress.py --read` returned `status: ok` with `verdict: bound` (*Step 0j — Progress record*). `--resume` answers yes without the prompt. A decline clears the record and the run starts fresh.

### Progress record may be live
```
⚠ Progress record for issue #N written {age_s}s ago — another session may still be running

  Not resumed: this run starts fresh and replaces the record.
  To fix:  wait ten minutes and re-run, or pass --resume to take it over
```
**Trigger:** an auto run without `--resume` found its owner's bound record with `age_s` 600 or less (*Step 0j — Progress record*). Non-fatal.

### Conflicting resume flags
```
✗ --resume and --no-resume cannot be combined

  To fix:  /issue-resolver N --resume     (continue the recorded run)
           /issue-resolver N --no-resume  (discard it and start over)
```
**Trigger:** both flags were passed. Stops before any read or write.

### Progress record is stale
```
⚠ Progress record is stale ({reason}) — starting from Step 0

  The record for issue #N no longer matches git or GitHub; it was cleared.
  Docs:  https://github.com/luongnv89/idd/blob/main/src/skills/issue-resolver/references/steps/step-0j-progress-record.md
```
**Trigger:** the record is `corrupt` or `expired`, the script's `verdict` is `stale`, or the GitHub half of *Step 0j* disagrees (a merged or closed PR, another head branch, a cross-repository PR). Non-fatal — `--clear`, then a fresh run.

### Progress record unavailable
```
⚠ Progress record unavailable — this run cannot resume if it is killed

  To fix:  check that python3 and git run here, then re-run /issue-resolver N
```
**Trigger:** `gi-progress.py` exited 4, exited 3 twice, or `python3` is missing. Printed once; the run stops writing records and continues — only a later resume is lost.

## Safety stops

Not confirmations: auto mode keeps every one of these.

### Sensitive-change blocker unrebutted
```
✗ Sensitive-change gate stopped issue #N — {k} blocker(s) still open

  Triggered by:  {reasons}
  Open:          {blocker_id} — {claim}
  {problems, one per line, when the ledger was incomplete}

  To fix:  amend the plan and re-challenge, or rebut each blocker with a
           file:line or held-probe citation, then re-run /issue-resolver N
  Docs:    https://github.com/luongnv89/idd/blob/main/src/skills/issue-resolver/references/steps/step-2-plan.md
```
**Trigger:** `gi-sensitive.py --adjudicate` returns `stop` with open blockers or ledger problems (no falsifiable probe, a pre-change probe not run, no independent challenge). One blocker is enough — count and confidence never close one. **Interactive:** `Proceed anyway? [y/N]`, default no; a yes is an operator override recorded in the Decision Record. **Auto:** the run ends `failed` at Step 2; no PR. <!-- auto:no -->

### Load-bearing probe falsified
```
✗ Sensitive-change gate stopped issue #N — probe {probe_id} falsified after a replan

  Assumption:  {assumption}
  Observed:    {falsified_if}

  To fix:  revise the issue's scope or plan around what the probe showed,
           then re-run /issue-resolver N
```
**Trigger:** `stop` with `falsified` non-empty and `replanned: true` — the plan already went back to option selection once. The first falsification is a `replan`, not this stop. Same interactive/auto handling as above.

### Plan leaves a criterion uncovered
```
✗ Criteria coverage stopped issue #N — Option {n} leaves {k} uncovered

  Missing:  {id} — {text}

  To fix:  plan an option covering every criterion, or narrow the criteria,
           then re-run /issue-resolver N
```
**Trigger:** `gi-ready.py --coverage` returns `gap`. No prompt; auto ends `failed` at Step 2.

### Premise reset — third fix blocked
```
✗ Premise reset: fix blocked for issue #N — {n} failed fixes share one premise

  Premise:   {premise_id} — {premise}
  Failed:    cycles {cycles}
  To fix:    rerun diagnostics (tests_command or read-only commands you
             build) whose recorded results support a revised premise
```
**Trigger:** `gi-premise.py` returns `blocked: true`. No further fix request is sent; neither the cycle cap nor an interactive continue overrides it. **Auto:** Deliver with the known issues recorded, no QA marker. **Interactive:** report it with the remaining issues.

## Auto-normalize

### Security-labeled issue (skip)
```
⚠ Issue #N has a security label ({label}). Skipping auto-normalization.
  Rewriting security-sensitive issues requires explicit operator confirmation.

  To normalize first: /issue-creator N   (or /issue-creator N --force after review)
```
**Trigger:** Step 0d finds a `security`, `CVE`, or `vulnerability` label (case-insensitive) and the operator has not confirmed a rewrite (auto mode always skips; interactive defaults to skip). Non-fatal — the pipeline continues with the original issue body.

### Auto-normalization failed
```
⚠ Auto-normalization failed for issue #N — proceeding without normalization.

  To fix:  run /issue-creator N manually to normalize
```
**Trigger:** Any failure during the auto-normalize step (backup comment fails, API error, etc.). Non-fatal — the pipeline continues with the original issue body.

## Borrowed skills

### Borrow install failed
```
⚠ Could not borrow skill {name} — continuing without it

  To fix:  npx skills add https://github.com/luongnv89/skills --skill {name}
  Or:      asm install https://github.com/luongnv89/skills --skill {name}
```
**Trigger:** Step 3 selected a catalogued-but-not-installed skill and the install command failed. Non-fatal — remove any partial `~/.claude/skills/{name}` the tool left behind, omit that name from `selected_skills`, and do not record it as `origin: borrowed`. Internal agents remain the fallback.

### Borrow cleanup failed
```
⚠ Partial install of {name} could not be removed

  Path:    ~/.claude/skills/{name}
  Remove it by hand — it carries no borrow marker, so teardown will not
  touch it and the next resolve reads it as your own installed skill.
```
**Trigger:** A borrow install failed and the follow-up `rm -rf` of the partial directory also failed. Non-fatal — the entry is dropped from `borrowed_skills` either way; only a manual removal clears it.

### Borrow teardown leftover
```
⚠ Borrowed skill {name} could not be uninstalled

  Path:    ~/.claude/skills/{name}
  Record remains in run-state so the next resolve retries teardown.
  To fix:  rm -rf ~/.claude/skills/{name}
```
**Trigger:** Teardown `rm -rf` of an `origin: borrowed` skill failed. Fail-soft — never remove `preinstalled` skills. Leave the `borrowed_skills` record so leftover teardown on the next run retries.

### Borrow marker absent
```
⚠ Skill {name} is recorded as borrowed but carries no borrow marker — not removing

  Path:    ~/.claude/skills/{name}
  Missing: ~/.claude/skills/{name}/.idd-borrowed
  Treated as your own install; the stale record is dropped.
```
**Trigger:** Teardown found a recorded `origin: borrowed` directory with neither the `.idd-borrowed` nor the legacy `.gitissue-borrowed` marker. A stale record can outlive a failed uninstall, and the operator may have installed that skill deliberately since. Never `rm -rf` an unmarked directory — drop the `borrowed_skills` entry and warn instead.

### gi-state unavailable (borrow record)
```
⚠ gi-state unavailable — skipping leftover borrow teardown
```
**Trigger:** Any failure of `gi-state.py --read` / `--update` / `--init` on the borrow-record path — no `python3`, exit 2, exit 4, or **exit 3** (invalid patch or corrupt state). All of them degrade the same way, because borrowing is an opt-in sub-step over a machine-local, gitignored file: borrow nothing, tear nothing down, continue the resolve (`references/steps/step-3-implement.md` → *Step 3 — Propose relevant skills*, the exit-code rule at the head of the sub-step — the one scoped exception to `3` = stop). Do not invent a second writer for `.idd/run-state.json` and never repair it by hand. A missing bundled file is still fatal (`✗ Missing bundled dependency`).

## Configuration

### Invalid config
```
✗ Invalid config: .idd.yml

  Line {N}: {field} {validation_message}

  To fix:  edit .idd.yml and correct the values above
  Docs:    https://github.com/luongnv89/idd/blob/main/docs/config-schema.md
```
**Trigger:** Config file exists but contains invalid values (wrong type, out of range, unknown field).
