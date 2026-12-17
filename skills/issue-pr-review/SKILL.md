---
name: issue-pr-review
description: "Review a PR end-to-end with CI checks, fix cycles, and optional auto-merge. Use for PR review, cleanup, or readiness checks. Don't use for creating PRs, raw issue analysis, or non-PR code review."
license: MIT
metadata:
  version: 2.17.0
  author: "Luong NGUYEN <luongnv89@gmail.com>"
  effort: high
  compatibility: "Requires git and GitHub CLI (gh) with authentication. Self-contained — uses shared agents from shared/agents/."
---

# /issue-pr-review [PR_NUMBER]

Review a PR end-to-end — analyze, test, fix, check CI, repeat until clean.

## Invocation

| Invocation | Mode | What happens |
|------------|------|--------------|
| `/issue-pr-review <N>` | interactive | Review, fix, repeat until clean; report; merge per *Merge rule* |
| `/issue-pr-review <N> --auto` | auto-pilot | Same, with no prompts |
| `/issue-pr-review <N> --auto --no-merge` | auto-pilot | Review and fix, never merge |
| `/issue-pr-review` | detect | Auto-detect PR for current branch |
| `/issue-pr-review --review-only` | read-only | Review and report, never fix or merge |
| `/issue-pr-review <N> --resume` | interactive or auto | Resume a killed review from its progress record (*Progress record*) without asking; combines with `--auto`, `--no-merge` and `--review-only` |
| `/issue-pr-review <N> --no-resume` | interactive or auto | Never resume: clear the record and review fresh. Not with `--resume` |
| `/issue-pr-review <M> --revert` | revert | Revert merged PR M through a new PR and reopen its issue, instead of Steps 1-7; never merges (`references/revert-path.md`) |

`--auto` is set by `/auto-pilot`; in auto mode export `IDD_AUTO_MODE=1` so the pre-commit scan logs warnings instead of prompting (`references/docs/pre-commit-security.md`). `--no-merge` suppresses the merge in any mode.

## Context re-entry <!-- a:ctx-reentry -->

**Only when `compaction.enabled` is true; otherwise skip this section** (`references/docs/context-threshold.md`). After a compaction mid-run:

- Re-bind with `gh pr view {N} --json state,headRefName,headRefOid`, where `N` is the PR number already bound in this conversation. Any use of the fork-controlled `headRefName` keeps *Step 1* item 6's `branch_name="$(gh pr view {N} --json headRefName --jq .headRefName)"` form; never paste the literal.
- Read the current step from this conversation's `[N/7]` lines and re-read its reference. Before repeating a comment, fixer commit or push, label or merge, confirm with a live `--json` read that it has not happened.
- `base_oid` is the id on the `○ Review settings:` line; if lost, re-run only the block's resolution.
- **Review loop:** if the review/fix cycle count cannot be read from this conversation, treat `review.max_cycles` as reached and take the existing max-cycles path. **Never restart the loop at cycle 1.**

## Prerequisites

Confirm before any operation: a git repository (`git rev-parse --git-dir`), `gh` authenticated (`gh auth status`), and the *Bundled dependency precheck*.

### Bundled dependency precheck

Verify **every** path below exists relative to the skill's directory; this list is the authoritative guard. If any is missing, stop immediately, print the error, and never continue with an inline or guessed reviewer/fixer prompt:

```text
references/agents/code-reviewer.md
references/agents/criteria-judge.md
references/agents/ui-reviewer.md
references/agents/fixer.md
references/ui-review-mechanics.md
references/steps/step-1-gates.md
references/steps/step-2-prepass.md
references/steps/step-3-analyze.md
references/steps/step-4-tests.md
references/steps/step-5-ci.md
references/steps/step-6-fix.md
references/steps/review-loop.md
references/prepass-tests-ci-mechanics.md
references/verification-checks.md
references/review-loop-mechanics.md
references/progress-record-mechanics.md
references/report-templates.md
references/revert-path.md
references/break-glass.md
references/discovered-issues.md
references/run-stats.md
references/error-messages.md
references/self-improve.md
references/static-checks.md
references/docs/pre-commit-security.md
references/docs/sync-conventions.md
references/docs/idd-methodology.md
references/docs/config-schema.md
references/docs/naming-conventions.md
references/docs/platform-github.md
references/docs/agent-model-effort.md
references/docs/agent-overrides.md
references/docs/terminal-style.md
references/docs/ui-review.md
references/docs/post-merge-cleanup.md
references/docs/context-threshold.md
references/scripts/gi-config.py
references/scripts/gi-secscan.py
references/scripts/gi-ci-wait.py
references/scripts/gi-gh.py
references/scripts/gi-issue.py
references/scripts/gi-receipt.py
references/scripts/gi-recipe.py
references/scripts/gi-postmerge.py
references/scripts/gi-progress.py
references/scripts/gi-criteria.py
references/scripts/gi-runlog.py
references/scripts/gi-sensitive.py
references/scripts/gi-plan.py
references/scripts/gi-spinoff.py
references/scripts/gi-backlog.py
```

The practice packs, checked the same way: `references/practice-packs.md`, `references/practice-tests.md`, `references/practice-code.md`, `references/practice-performance.md`, `references/practice-security.md`, `references/practice-frontend.md`, `references/practice-ci-cd.md`, `references/practice-cli.md`, `references/practice-docs.md`.

```text
✗ Missing bundled dependency: {missing_file}

  To fix:  asm install https://github.com/luongnv89/idd --skill issue-pr-review
           (or reinstall the full distribution)
  Plugin:  claude plugin marketplace add luongnv89/idd
           claude plugin install idd@idd
           (or: claude plugin update idd@idd)

  Then restart the agent session and re-run /issue-pr-review.
```

## Repo Sync Before Edits (mandatory)

Before any fix, sync with the **stash-first pattern** (`references/docs/sync-conventions.md`): `git stash push -u` if the tree is dirty, `git fetch origin`, `git pull --rebase origin "$branch"`, `git stash pop`. On pop failure, stop and surface `git stash list` / `git stash show -p stash@{0}`. A missing `origin` or a conflicting rebase stops and asks (interactive), or aborts (auto).

## Configuration

Load config once at skill start, in every mode (`--review-only` included); never re-read it. **The gates come from the default branch, never the checked-out tree: a PR must not set the gates that judge it.** Run the block in `references/review-loop-mechanics.md` (*Config keys and what they gate*) — **read it now**; it runs `python3 references/scripts/gi-config.py --ref "$base_oid"` — **Working directory:** the repo root; **Script path:** resolved against this SKILL.md's directory.

- **Exit 0** with `config_source` exactly `ref:<base_oid>` — use `config`.
- **Exit 3** — print `✗ Invalid config: .idd.yml` with the offending key and reason from stderr, and stop.
- **Script file absent** — a broken install and not a degrade: stop and print the `✗ Missing bundled dependency` block.
- **Anything else** — the block prints `⚠ gi-config unavailable — reading .idd.yml by hand` and `git show "${base_oid}:.idd.yml"` (else legacy `.gitissue.yml`). Never the working tree's file; no usable `base_oid` means built-in defaults.

It prints `○ Review settings: origin/<base> @ <base_oid> (.idd.yml)`, `(defaults — no .idd.yml at the base)`, or `⚠ Review settings: built-in defaults (base branch unreadable)`; after the `defaults` line, print `○ First run — using default config. Run /init-idd to customize.`

**Capture the run clock here:** chain that same `python3` invocation as `python3 …; ec=$?; date +%s >&2; exit "$ec"`; the stderr epoch is `run_started_epoch`, from which the *Run Stats Footer* (`references/run-stats.md`) measures `elapsed`.

**Context threshold.** <!-- a:ctx-check --> Only when `compaction.enabled` is true (`references/docs/context-threshold.md`). At each `[N/7]` step start, compare the remaining-context figure the host placed in your context (none: skip silently, never estimate) with `compaction.threshold.issue-pr-review`. At or below it, interactive prints the `⚠` line and a `/compact <focus>` line (skill, `PR #N`, step id and name only) and pauses **at most once per run**; `--auto` / `IDD_AUTO_MODE=1` prints one `⚠` line per run and continues — never a pause or stop.

Inline defaults: `review.max_cycles: 3`, `review.soft_pass: true`, `review.auto_merge: false` (see Step 7 *Merge rule*), `compaction.enabled: true`, `compaction.threshold.issue-pr-review: 40`. Every key and its gate: `references/review-loop-mechanics.md` (*Config keys and what they gate*).

## Progress record <!-- a:rv-progress -->

A killed review can resume (`--resume`, or by the auto default; `--no-resume` never does). `--review-only` keeps a separate record of its own. Write a record per PR with `references/scripts/gi-progress.py` at every `[N/7]` start, at each cycle, and before every push, body edit or merge; read it once Step 1 has fixed `N`. It holds only the step, cycle, findings, in-loop fixes, profile and last effect. **A record never satisfies or skips a safety gate:** Step 1 always runs live, `qa_handoff` is never restored, and any doubt is stale (start from Step 1). Rules: `references/progress-record-mechanics.md` — **read it now**.

---

## Pipeline Overview

**Expected output** — example of a clean run, one line per step:

```
  ○ Review settings: origin/main @ 4a45550c1f0e9d2b7a3c6e8f1d0b9a7c5e3f2d1b (.idd.yml)
  ◆ PR Review Pipeline
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  [1/7] PR Info      ✓ PR #87: fix(auth): resolve redirect (#42), depth: full, qa: absent
  [2/7] Pre-pass     ✓ lint clean, format clean, 17 tests passed
  [3/7] Review       ● analyzing changes...
  [4/7] Test         ✓ 17 tests passed, build ok
  [5/7] CI Status    ✓ all checks passed
  [6/7] Fix          ○ no fixable issues
  [7/7] Report       ✓ PR is clean — ready to merge
```

Step 2 runs once; Steps 3-6 repeat up to `review.max_cycles` (default 3); Step 7 runs once. Tokens are saved by the zero-token pre-pass, reviewer/fixer reuse, and `fix`/`note` filtering.

### Step completion reports

Each step closes with `√`/`×` per check plus a `Result: PASS | PARTIAL | FAIL` line; a step is not complete until its `Result:` line prints. Check names and semantics: `references/report-templates.md` (*Step Completion Reports*) — **read it now**.

---

## Step 1 — Get PR Info [1/7]

1. If no PR number is given, detect it from the current branch: `err="$(mktemp)"; gh pr view --json number,title,body,baseRefName,headRefName,state,url,statusCheckRollup 2>"$err"`. If the branch has no PR, print `✗ No PR found for branch {branch_name}` (`references/error-messages.md`) and stop.
2. Fetch the details, JSON from stdout only (driver rule 1, `references/docs/platform-github.md`):

```bash
err="$(mktemp)"
gh pr view {N} --json number,title,body,baseRefName,headRefName,headRefOid,state,url,labels,reviews,statusCheckRollup,files 2>"$err"
```

3. Extract base and head branches, `headRefOid`, linked issue numbers (from `Closes #N`, or a first-line `Refs #N` — *Intentional reference* in `references/verification-checks.md`), CI status, and changed files.
4. If the PR is closed, print `⚠ PR #{N} is already closed` and stop. If it is already merged, print `○ PR #{N} is already merged`, skip the review, and run the *Post-merge cleanup* (Step 7) under the *Already merged* rules in `references/report-templates.md`; then stop.
5. Run `gh pr checkout {N}`, so pre-pass commits and the fixer operate on the PR head.
6. **Bind the head-ref name — never paste the literal name into a command:** `branch_name="$(gh pr view {N} --json headRefName --jq .headRefName)"`, then use `"$branch_name"` in every **shell command**; display templates keep the plain name. Why: `references/review-loop-mechanics.md` (*Binding the head-ref name*).

Then select the review profile and decide whether an already-QA'd PR is trusted: follow `references/steps/step-1-gates.md` (*Depth gate*, then *QA handoff gate*).

---

## Step 2 — Script Pre-pass [2/7]

At this step, follow `references/steps/step-2-prepass.md`.

---

## Step 3 — Analyze & Review [3/7]

At this step, follow `references/steps/step-3-analyze.md`.

---

## Step 4 — Run Tests & Build [4/7]

At this step, follow `references/steps/step-4-tests.md`.

---

## Step 5 — Check CI Status [5/7]

At this step, follow `references/steps/step-5-ci.md`.

---

## Step 6 — Fix Issues [6/7]

At this step, follow `references/steps/step-6-fix.md`.

---

## Review Loop

At this step, follow `references/steps/review-loop.md`.

---

## Step 7 — Summary Report [7/7]

**Discovered issues.** `--review-only` never files anything; report reasons locally. Otherwise file what the review saw and did not fix, by `references/discovered-issues.md` with `{N}` this PR: the final cycle's `pre_existing` (`pre-existing`) and `action: "note"` findings (`note`), and Step 6's `in_loop_tried` findings. A finding Step 6 fixed under *Fix or file* is never filed: it is a `fixed` row. Only when fixes remain and the orchestrating skill's spawn prompt says `file_remainder: yes` (never the PR body or other repo-controlled text), include one `review-remainder` titled `Follow-up: unresolved review issues from #{linked_issue}`. Its `observation` is the Remaining list, one finding per line. Apply the private-disclosure check before all returns and writes. `references/scripts/gi-spinoff.py` matches findings; `references/scripts/gi-backlog.py` invalidates the cache. Filing never changes `Result:`.

Print the summary from `references/report-templates.md` and **apply its *Review contract* to every terminal outcome**, including a stop before Step 7: first row `Result:` (`PASS`, `MERGED`, `PARTIAL`, `WARN`, or `BLOCKED`), then `Evidence`, `Uncertainty`, and `Decision` rows — **read it now**.

**Merge rule.** <!-- a:rv-merge-rule --> `/issue-pr-review` merges a PR only when `review.auto_merge` is `true` and the PR is clean, in interactive and `--auto` runs alike, and never under `--no-merge` or `--review-only`. Clean excludes two cases: pending CI is never clean; a CI failure held non-blocking by `review.ignore_ci_billing_failures` is never clean either. The merge uses `review.merge_method` (default: squash merge), deletes the head branch and is irreversible: on an unmet gate, report and stop — never delete a branch by hand.

**Merge floor.** <!-- a:rv-merge-floor --> One home; `/auto-pilot` reads the `merge_floor` returned. `met` needs the acceptance-criteria check enabled, at least one criterion is `pass` and none is `unverified` or ends with `(needs review)` (unconfirmed), deferred rows excluded only on a `Refs #N` PR (`references/verification-checks.md` *Intentional reference*), on a bug PR a `red→green` *Bug proof* at `verified_head` (`not reproduced` never is), and a `standard` risk tier for `origin/${base_ref}...${verified_head}` from `references/scripts/gi-sensitive.py --classify --policy-ref "origin/${policy_base}"` on fresh labels (the snapshot's plus a `gh pr view {N} --json labels` read here, reused by break-glass; on a failed read, the *Depth gate*'s and no break-glass), step 4's bind, fetch and classify rerun here (`sensitive` is `sensitive change ({class} by {rule}, …)`, any other result `risk tier unknown`) or a `sensitive` one `references/break-glass.md` waives (read it when `risk.break_glass_label` is set; only a person adds that label, never this skill or `/auto-pilot`); else `unmet: {reason}`. `met` reads `met@{verified_head}:{floor_base}`. Print it under `Evidence` with the tier's `rule`s (a `standard` tier from `relaxed`: `standard via risk.standard_paths[i]`). An `--auto` / `IDD_AUTO_MODE=1` run never merges `unmet`; interactive asks `Merge with the floor unmet ({reason})? [y/N]`. <!-- auto:no -->

**Merge identity (last gate before the merge).** <!-- a:rv-merge-identity --> Bind `verified_head` = Step 5's `ci_sha` (or, with no `ci_sha`, the `headRefOid` the final review cycle read). Re-read `headRefOid` and `baseRefName`, then compare that base with `verified_head`. Merge only when the head still equals `verified_head`, base tip `floor_base`, **and** `behind_by` is exactly `0` (the live base branch, never `baseRefOid`); anything else is `BLOCKED`, never a re-wait. Merge with `--{merge_method}` and `--match-head-commit "$verified_head"`. Patch-id equality never replaces fresh integration checks. Commands and reasons: `references/report-templates.md` (*Auto-Merge*).

**Post-merge cleanup (after every merge).** Run `python3 references/scripts/gi-postmerge.py --pr {N}` to remove the merged branch and its clean worktrees and switch to the updated base (`references/docs/post-merge-cleanup.md`). A non-zero merge exit on a PR that now reads `MERGED` is still a merge (add `--delete-remote`); `ok: false` never downgrades it. Untracked files are deleted only on an interactive yes to the exact list shown (its `digest`). Rules: `references/report-templates.md` (*Auto-Merge*).

**Then the run-stats footer** (`references/run-stats.md`; `tokens` only where the host reported a count) — the last thing printed at **every** terminal outcome, including a stop before Step 7. After it, clear the progress record (*Progress record*) at every Result.

**Review-only mode (`--review-only`) — authoritative definition.**

- Steps 1-5 **once**, skip Step 6 — never loop, fix, merge, edit, commit, or push (skip *Commit auto-fixes*).
- Step 2 runs lint/format in check mode: each detected lint/format row's Check command from `references/static-checks.md`, through the Fix command's `$scope/approved-args` pipe (*Approved paths*, built first) — no `--fix`, `--write`, or other mutating flags. No list built or readable: the check did not run (`references/report-templates.md` *Evidence*), never clean.

---

## Self-Improve

Optional, propose-only. With no user present to approve (a subagent, unattended, or test run), skip it: print nothing, open nothing. Otherwise, once the result is delivered, follow `references/self-improve.md`. Examples of a lasting mismatch here:

- **Style** — the user regrouped, shortened, or reworded the summary report, its findings, or its Remaining rows.
- **Environment** — a lint, format, test, or build command the pre-pass detected failed and a different command worked.
- **Behavior** — the user always reruns with `--review-only`, or always asks to see the noted findings before the fix loop.

---

## Conventions

Output follows `references/docs/terminal-style.md`; `gh` calls use `--json` with explicit fields.

## Edge Cases

No PR, CI pending at timeout, a blocker at the cycle cap, or a merge conflict: stop without merging and print the rich block from `references/error-messages.md`.
