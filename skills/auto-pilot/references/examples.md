# /auto-pilot — Examples & Edge-Case Scenarios

Detailed example runs and edge-case behaviors referenced from SKILL.md.

## Example: Full auto-pilot session

**User says:** `/auto-pilot --limit 3`

> Uses the default `autopilot.mode: balanced`, where clean PRs are merged automatically. Under `conservative` mode, each clean PR would end with `Outcome: left_open` instead.

```
● Checking environment...
✓ Environment ready

◆ Auto-Pilot Plan
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Issues to process:  5 (of 8 open)
  Limit:              3
  Resolver lanes:     1 (review/merge serialized)
  Review cycles:      3
  Merge mode:         balanced
  First issue:        #12 — Fix auth redirect loop

  Execution order:
  ○  #12 — Fix auth redirect loop
  ○  #8  — Add pagination to API
  ○  #15 — Refactor middleware

  ⟶ Starting immediately...

○ Triage cache absent — running a full triage
● [Iteration 1/3] Triaging open issues...
✓ Triage updated — 8 open issues

● Picking next issue from triage order...
  Selected: #12 — Fix auth redirect loop
○ Issue payload: captured from Phase 1 (#12) — passed to subagents
  Phase 1 — Triage and Pick
    √ Triage current   √ Issue picked   √ Dependencies clear
    Result: PASS

● [Iteration 1/3] Resolving #12...
  ⟶ Spawning resolver subagent...
  ✓ Resolved #12
    Branch:  fix/12-auth-redirect-loop
    PR:      #45
    Changed: 2 files
    Tests:   4 written, 12 passed
  Phase 2 — Resolve
    √ Resolver returned   √ PR created   √ Telemetry returned   √ Quarantine checked
    Result: PASS

● Reviewing PR #45...
  ⟶ Spawning PR review subagent (/issue-pr-review --auto --no-merge)...

  ✓ PR #45 reviewed
    Review cycles: 1
    Issues found/fixed: 0/0
    Verification: full — AC 3/0/0 pass/fail/unverified
    CI: all checks passed
  Phase 3-4 — PR Review
    √ Review ran   √ Fix cycles converged   √ CI green
    Result: PASS

○ CI verdict: trusted (passed @ 9f2c1ab) — head unchanged, checks green, no re-poll
○ Merge identity: fresh (head 9f2c1ab, base main not ahead) — merging
✓ PR #45 merged — #12 closed
  https://github.com/owner/repo/pull/45
✓ Triage cache updated — #12 resolved, 7 remain
  Phase 5 — Merge
    √ Mergeable   √ Merged   √ Issue closed
    Result: PASS

✓ Iteration 1/3 complete
  Issue:    #12 — Fix auth redirect loop
  PR:       #45
  Outcome:  merged
  Verified: full — AC 3/0/0 pass/fail/unverified
  Duration: 4m 05s
  ────────────────────────────────────
  Remaining: 4 eligible issues

○ Live backlog: 7 open issues — 1 assigned to others
● [Iteration 2/3] Picking next issue from triage order...
  Selected: #8 — Add pagination to API
  ...

◆ Auto-Pilot Summary — 3/3 iterations
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Result:                  LIMIT REACHED — partial: 2 merged, 1 left open (merge floor unmet), 5 issues remain

  Iteration 1:       ✓ merged                — #12 Fix auth redirect loop → PR #45 · AC 3/0/0 pass/fail/unverified
  Iteration 2:       ⚠ left_open             — #8 Add pagination to API → PR #46 · merge floor unmet: 1 criterion unverified
  Iteration 3:       ✓ merged                — #15 Refactor middleware → PR #47 · AC 2/0/0 pass/fail/unverified
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  merged:                  2
  left_open:               1
  partial_followup:        0
  blocked_by_dependency:   0
  failed:                  0
  skipped:                 0
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Mode:                    balanced
  Evidence:                PRs #45, #47 merged after green CI; 3 run-log lines appended
  Uncertainty:             PR #46 has 1 unverified acceptance criterion
  Decision:                No approval needed.

  Remaining:               5 open issues
  Next action:             verify PR #46's criterion and merge it; /auto-pilot to continue
```

---

## Example: Explicit issue list

**User says:** `/auto-pilot --issues #5, #12, #8`

```
● Checking environment...
✓ Environment ready

● Validating issue list...
  ✓ #5  — Fix login crash on mobile (open)
  ✓ #12 — Refactor auth middleware (open)
  ✓ #8  — Add dark mode toggle (open)

● Analyzing 3 issues for optimal resolution strategy...
  ⟶ Spawning analyzer subagent...

◆ Analysis Results
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Issues analyzed:  3

  Dependencies detected:
  ● #12 must come before #8 — #8 touches UI theme which depends on auth context refactored by #12

  Batch opportunities:
  ⚡ #5, #8 share 2 files (styles.css, theme.ts) — can batch-resolve together

  Optimized resolution order:
  1. #12 — Refactor auth middleware (high, dependency of #8)
  2. #5  — Fix login crash on mobile (medium, batched with #8)
  3. #8  — Add dark mode toggle (low, batched with #5)

◆ Auto-Pilot Plan (explicit list)
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Issues to process:  3 (of 3 provided)
  Review cycles:      3
  Merge mode:         {conservative | balanced | aggressive}
  Mode:               explicit list (analyzed + optimized)
  Batches:            1 (saving ~1 iterations)

  Optimized execution order:
  1. #12 — Refactor auth middleware
  2. #5  — Fix login crash on mobile (batched with #8)
  3. #8  — Add dark mode toggle (batched with #5)

  ⟶ Starting immediately...

● [Issue 1/3] Next from optimized order: #12 — Refactor auth middleware

● Resolving #12...
  ⟶ Spawning resolver subagent...
  ✓ Resolved #12
    Branch:  refactor/12-refactor-auth-middleware
    PR:      #50
    Changed: 2 files
    Tests:   3 written, 9 passed

● Reviewing PR #50...
  ⟶ Spawning PR review subagent (/issue-pr-review --auto --no-merge)...
  ✓ PR #50 reviewed (1 cycle, 0 issues)

✓ PR #50 merged — #12 closed
  https://github.com/owner/repo/pull/50

✓ Issue 1/3 complete
  Issue:    #12 — Refactor auth middleware
  PR:       #50
  Outcome:  merged
  Duration: 3m 20s
  ────────────────────────────────────
  Remaining: 2 issues in list

● [Issue 2/3] Resolving #5 (+ batched: #8)...
  ⟶ Spawning batch resolver subagent...
  ✓ Resolved #5 and #8
    Branch:  fix/5-login-crash-mobile
    PR:      #51
    Changed: 3 files
    Tests:   5 written, 13 passed

● Reviewing PR #51...
  ⟶ Spawning PR review subagent (/issue-pr-review --auto --no-merge)...
  ✓ PR #51 reviewed (1 cycle, 0 issues)

✓ PR #51 merged — #5 closed, #8 closed (batched)
  https://github.com/owner/repo/pull/51

✓ Issue 2/3 complete (2 issues resolved via batch)
  Issues:   #5 — Fix login crash on mobile, #8 — Add dark mode toggle
  PR:       #51
  Outcome:  merged
  Duration: 2m 50s
  ────────────────────────────────────
  Remaining: 0 issues in list

○ [Issue 3/3] #8 — already resolved in batch with #5

◆ Auto-Pilot Summary — 2/3 iterations (batch mode)
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Result:                  COMPLETED — complete: 2 merged, #8 resolved in batch
  Analysis: ✓ pass (3 issues, 1 batch groups)

  Iteration 1:       ✓ merged                — #12 Refactor auth middleware → PR #50 · AC 2/0/0 pass/fail/unverified
  Iteration 2:       ✓ merged                — #5 Fix login crash on mobile → PR #51 (batch: +#8) · AC 4/0/0 pass/fail/unverified
  Iteration 3:       ○ skipped               — #8 Add dark mode toggle (already resolved in batch)
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  merged:                  2
  left_open:               0
  partial_followup:        0
  blocked_by_dependency:   0
  failed:                  0
  skipped:                 1
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Mode:                    balanced
  Evidence:                PRs #50, #51 merged after green CI; #8 closed by PR #51
  Uncertainty:             none observed
  Decision:                No approval needed.

  Remaining:               0 open issues
  Next action:             /auto-pilot to continue
```

---

## Example: Explicit list with invalid issues

**User says:** `/auto-pilot --issues 5, 99, 12 --skip 12`

```
● Validating issue list...
  ✓ #5  — Fix login crash on mobile (open)
  ✗ #99 — not found (removing)
      To fix:  check the issue number in --issues
  ○ #12 — skipped (--skip)

◆ Auto-Pilot Plan (explicit list)
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Issues to process:  1 (of 3 provided)
  Review cycles:      3
  Merge mode:         {conservative | balanced | aggressive}
  Mode:               explicit list (analyzed + optimized)

  Optimized execution order:
  1. #5  — Fix login crash on mobile

  Removed:
  ✗ #99 — not found
  ○ #12 — skipped by --skip flag

  ⟶ Starting immediately...
```

---

## Edge Cases

### Review finds issues, fix cycle succeeds

```
● Reviewing PR #45...
  ⟶ Spawning PR review subagent (/issue-pr-review --auto --no-merge)...

  ✓ PR #45 reviewed
    Review cycles: 2
    Issues found/fixed: 2/2
    CI: all checks passed

✓ PR #45 merged — #12 closed
```

### All eligible issues are blocked

```
● Picking next issue from triage order...

⚠ No eligible issues to pick

  Blocked:   3 issues (waiting on dependencies)
  Skipped:   2 issues (skip labels)
  Assigned:  1 issue (assigned to @alice)

  To unblock: resolve dependency issues first
```

### Merge requires CI checks <!-- a:ap-ex-merge-requires-ci -->

First consult *Step 5.1a — CI verdict gate*. The reviewer subagent already
waited on this PR's CI and returned `ci_status` bound to the commit it waited
on. That verdict is `trusted` only on **both** of the gate's conditions: the SHA
still equals the live head, **and** `statusCheckRollup` from the same read is
non-empty with every check in it green. Both are already requested by Step 5.1's
single
`gh pr view {pr_number} --json mergeable,reviewDecision,statusCheckRollup,headRefOid`,
so no second read is issued. A rollup that shows nothing — empty, absent or
unreadable — is `absent`, not `trusted`, and the full wait below runs.
`mergeable` from the same call catches a base that moved **into conflict** and
nothing else; it does not cover a clean base advance — *Step 5.1c — Merge
identity gate* does, after this verdict and before the merge. With both
conditions met there is nothing left to wait for *on this head*:

```
○ CI verdict: trusted (passed @ 9f2c1ab) — head unchanged, checks green, no re-poll
```

On `stale` or `absent` — a moved head, a bare or missing value, a `failed@…`, or
`review.adaptive_depth: false` — the full wait below runs, unchanged:

```
⚠ PR #45 is not mergeable

  Reason: 2 status checks pending (CI / lint)
  Waiting for checks to complete... (timeout: 600s)
```

Wait for CI checks in one call, at `review.ci_poll_interval` up to `review.ci_timeout`:

```bash
python3 references/scripts/gi-ci-wait.py {pr_number} \
  --interval {review.ci_poll_interval} --timeout {review.ci_timeout}
```

Read `verdict`: `pass` proceeds with the merge only when `settled: true`; `fail`
and `pending` both leave the PR open. `none` proceeds only when
`none_confirmed: true`, which requires that no check was ever observed during
the full none-grace. Exit 3 is a stop; a missing `python3`, exit 2 (an unresolved
script path), or exit 4 degrades to the manual procedure below.

**Manual fallback (same safety contract).** First use a trusted `ci_status` only
when it is `passed@<sha40>` and the live `headRefOid` still equals that SHA with
a non-empty, entirely green `statusCheckRollup`. Otherwise poll the full current-
head rollup, not a filtered list that turns all-green or absent output into an
empty success:

```bash
gh pr view {pr_number} --json headRefOid,statusCheckRollup
```

At each `review.ci_poll_interval`, record the returned `headRefOid` and complete
`statusCheckRollup`. Re-read and compare `headRefOid` before merging; any head
change invalidates the result and leaves the PR open. For every non-empty rollup,
require every check to have `status: "COMPLETED"` and `conclusion` in
`SUCCESS`, `NEUTRAL`, or `SKIPPED`; a failed, cancelled, pending, or unknown
check leaves the PR open. The normalized check-name membership must remain
unchanged for the configured settle window before a terminal result is trusted;
additions, removals, and a terminal-to-pending or terminal-to-empty transition
reset the window. An empty, absent, or unreadable rollup is not success on its
first observation: keep polling through the none-grace only when no check has
ever appeared, and leave the PR open for an unconfirmed none or any fallback
failure. Do not claim a manual result is commit-bound when `headRefOid` cannot
be read.

A settled green result, from the waiter or from this fallback, still reaches the
merge only through *Step 5.1c*: re-read the head and base name, require the head
to equal the one this wait checked and `behind_by` to be exactly `0` against the
live base branch (never `baseRefOid`), then merge with
`gh pr merge {pr_number} --{merge_method} --delete-branch --match-head-commit "$verified_head" --body-file "$body_file"`.
A base that moved on while CI ran leaves the PR open:

```
⚠ Merge identity: stale (base main is 3 commits ahead of 9f2c1ab) — PR left open
  Continuing to next issue...
```

If the timeout expires before a non-empty, all-green membership settles, or the
head changes, leave the PR open:
```
⚠ CI checks did not complete within {timeout}s — PR left open
  Continuing to next issue...
```
Leave PR open, continue to next issue. Non-fatal.

### Interrupted run, resumed <!-- a:ap-ex-interrupted-run -->

A run is killed during Phase 3 of its second issue. `--resume` re-enters it
from `.idd/run-state.json`, written at each phase boundary, instead of
re-triaging.

```
$ /auto-pilot --resume

● Preflight...
  ⚠ gi-state: reclaimed a dead-pid lock from run 20260810T0914Z-4471
  ✓ Run lock acquired (run 20260810T0914Z-4471)
● Reading recorded run state...

○ Resuming run 20260810T0914Z-4471 — interrupted at phase review
  Issue:   #42 — Apply new auth middleware to checkout
  Branch:  fix/42-auth-middleware-checkout (confirmed on GitHub)
  PR:      #87 (OPEN)
  Done:    1 issue(s) already processed this run

● Reviewing PR #87...
  ✓ PR #87 review passed (clean in 1 cycle)
● Pre-merge: dependency gate... ○ Dependency gate passed
  ✓ PR #87 merged — #42 closed
  Outcome: merged

● [Iteration 3/10] Triaging open issues...
  Selected:   #45 — Add rate-limit headers to the API client
```

The dead run's lock was reclaimed, the checkpoint supplied the branch and PR,
and GitHub confirmed them: the state file is a hint; GitHub is the authority.
The first issue is in `processed[]`, so it gets no second `runs.jsonl` line.
A bare `/auto-pilot` on the same machine takes the same path: its probes find the
dead lock naming the recorded run, it prints
`○ Resuming cut-off run 20260810T0914Z-4471 — pass --no-resume to start fresh`
before it takes the lock, and the rest matches the block above.

### PR blocked by an unmerged dependency

Issue #42 declares `Depends on #38` in its body. Auto-pilot resolves both #38 and #42 in the same session, but #38's PR is still open when #42's PR reaches Phase 5:

```
● Reviewing PR #87...
  ✓ PR #87 review passed (clean in 1 cycle)
● Pre-merge: dependency gate...
  Found markers: Depends on #38

⚠ BLOCKED — PR #87 cannot merge until PR #84 (closing #38) is merged

  Issue:        #42 — Apply new auth middleware to checkout
  PR:           #87 (https://github.com/owner/repo/pull/87)
  Blocked by:
    ● #38 — Add auth middleware base class (OPEN; PR #84 is OPEN)

  ⚠ Not merged — merging out of dependency order is irreversible.
  ○ PR #87 left open — continuing to next issue.

  To unblock PR #87:
    1. Review and merge the dependency PR(s) above
    2. Re-run /auto-pilot — a later run re-evaluates the gate for
       PR #87 and merges it once the dependency is in
    3. To bypass entirely: set autopilot.respect_dependencies: false in
       .idd.yml (not recommended unless the marker is wrong)

  Iteration 2/10:    ⚠ blocked_by_dependency — #42 → PR #87 (dep: #38, PR #84)

● [Iteration 3/10] Picking next issue from triage order...
  Selected:   #45 — Add rate-limit headers to the API client
```

The run does **not** end here. #42 is recorded as `blocked_by_dependency`, PR #87 stays open and unchanged, #42 is added to the session skip list (so the pick cannot select it again in this run — the skip list is consulted on every pick, cached or freshly triaged), and iteration 3 starts on the next eligible issue. A 30-issue backlog with one dependency-blocked PR still resolves the other 29. Nothing was merged here, so *Step 1.6* does not run and the cached order is untouched; #42 stays in `summary.suggested_order` and the skip list is what keeps it from being re-picked.

Later, the user reviews and merges PR #84 manually and re-invokes `/auto-pilot`. That new run starts with an empty **session** skip list and its own *Step 1.1a* gate — a commit landed since the cached triage, so the cache reads `stale` and the run triages afresh — picks #42 again (still open, PR #87 still waiting), re-evaluates the gate (now satisfied — #38 is CLOSED and PR #84 is MERGED), and merges PR #87.

The gate never merges out of dependency order, but it also never halts the run: the only dependency-related stop is the ordinary `⚠ No eligible issues to pick` condition, once nothing eligible is left. A critical issue whose review cycles ran out does not halt it either: the loop writes an ask on the issue and continues.

**"Empty skip list" is about the session list only.** A quarantined issue is not
in that list on a new run either — it is filtered *earlier*, by its
`autopilot.quarantine_label` in the effective `skip_labels` set, before the
session skip list is ever consulted. So an issue skipped for a dependency comes
back on the next run, while one skipped for a quarantine does not, and neither
fact contradicts the other.

### Critical issue: an ask instead of a stop

Critical #42's PR #87 still has two findings after three review cycles. The loop prints `✓ Ask written on #42 — answer there with /idd answer N`, leaves the PR open (`left_open`) and picks the next issue; the summary lists `Open asks: 1 — #42 (PR #87); …`. A re-run posts no second ask. After a maintainer comments `/idd answer 2`, the next run updates the branch if it is behind its base, reviews that commit once, fixes nothing, and merges PR #87 through the Step 2a gates; a refused merge gets one new ask that names the refusal.

---

## Unattended hardening: quarantine, rate-limit pause, runtime budget

One run showing all three behaviors, with
`autopilot.max_runtime_minutes: 90` and the default `quarantine_after: 3`.

A resolve fails for the third run in a row, so the issue is labelled and the loop
carries on — record-and-continue, never a stop:

```
✗ Resolution failed for #61 at step 4

  Test suite fails on an unrelated fixture the resolver cannot repair
  Outcome: failed
  To fix:  resolve interactively with /issue-resolver 61

⚠ #61 quarantined after 3 consecutive failed runs
  Label:  auto-pilot-quarantined — remove it to let /auto-pilot try again
  Continuing to next issue...

● [Iteration 4/10] Picking next issue from triage order...
  Selected:   #66 — Cache the model catalogue between runs
```

Two iterations later the API budget runs out. The reset is 22 minutes away and
the run still has 51 minutes of its 90, so the wait fits: the loop pauses,
refreshes the run lock every 300s so no other run can reclaim it, and resumes
where it stopped. Nobody was asked anything.

```
○ Rate budget exhausted — pausing until 2026-08-10T14:52:00Z

  Remaining: 143 calls — below the safe threshold of 200.
  Waiting 1320s for the budget to reset, then re-probing. The run
  lock is refreshed every 300s so no other run can reclaim it mid-pause.

○ Rate budget restored — 4998 calls; resuming at iteration 6/10
```

At the top of iteration 8 the wall clock is spent. The check runs *before* the
pick, so nothing is started and no PR is left half-reviewed; the report is
persisted and the lock released on the way out:

```
○ Runtime budget reached (90 min) — stopping cleanly
  Elapsed:   5412s since 2026-08-10T13:22:00Z
  Processed: 7 issue(s) this run
  Remaining work is untouched — re-run /auto-pilot to continue.

◆ Auto-Pilot Summary — 7/10 iterations
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Result:                  BUDGET REACHED — partial: 7 processed, #61 quarantined
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Mode:                    balanced
  Evidence:                runtime budget check at iteration 8; report persisted
  Uncertainty:             none observed
  Decision:                No approval needed.

  Remaining:               12 open issues
  Next action:             /auto-pilot to continue
  Report:                  .idd/last-run-report.md
```

The next run picks up from exactly there — #61 is skipped by its label without
costing a resolve, and the other 12 are untouched.

## Edge cases

- **Empty backlog** — exit with a green "no work remaining" notice, not an error.
- **Issue fails every run** — after `autopilot.quarantine_after` consecutive `failed` runs, label it `autopilot.quarantine_label`; the pick skips it until a human removes the label.
- **Already fixed** — a resolve reporting `already_resolved` records `skipped` and never closes the issue.
- **Follow-up issue creation fails** — still merge; print a warning and list the missing follow-up under `Uncertainty`.
- **Merge permission lost mid-run** — skip auto-merge for that PR and move on.
