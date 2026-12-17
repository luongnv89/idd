# /auto-pilot — Phases 3 & 4: PR Review

One part of `references/phases.md` — the index that maps every step to its file. Read only the part for the step you are on; a pointer to another step (*Step N.n*, *Phase N*) resolves through that index.

## Phase 3 & 4 — PR Review (via /issue-pr-review)

Delegate review to `../issue-pr-review/SKILL.md`, run as `--auto --no-merge`; the merge itself is Phase 5's responsibility for clean PRs.

1. **Script pre-pass** and build/test skip local tests only for a trusted QA handoff marker backed by a verified revision receipt and matching test SHA.
2. Review and fix; no reviewer spawn is saved. CI is never skipped by the marker.

### Step 3.1 — Spawn PR Review Subagent

```
● Reviewing PR #{pr_number}...
  ⟶ Spawning PR review subagent...
```

**Pre-spawn marker.** <!-- a:ctx-prespawn-review --> Only when `compaction.enabled` is true; `false` skips it. Before this spawn the last checkpoint must read `current.phase: review` with this PR. The post-resolve checkpoint (or the drain's copy into `current`) already wrote it, so normally nothing is written; only when it does not, write `{"phase": "review", "current": {"issue": 42, "title": "…", "branch": "fix/42-…", "pr": 87, "outcome": null, "started_at": null, "phase": "review"}}` with the *Step 1.0b* procedure first. It names every `current` key, with this PR's own branch, because `current` merges key by key: a marker naming only `issue`, `pr` and `phase` would keep an earlier branch and outcome, and *Step 1.0* would reconcile that branch. SKILL.md's *Context re-entry* rule reads it as the reviewer in flight.

Spawn the **PR Reviewer Subagent** (`references/prompts/reviewer.md`) per `references/spawning.md`, substituting `{pr_number}`, `{run_id}`, `{caller_merges}`, `{review_cycles}`, `{review_only}`, `{resume}` (`yes` only when *Step 1.0*'s progress-record set names this PR), `{file_remainder}` and, when Step 1.2b captured it, `{issue_payload_ids}` for the issue this PR closes. **The reviewer reads identifying fields from that payload only** — `number`, `title` and `labels`. Omit the body because Step 0d normalization can replace it. The reviewer's acceptance-criteria verification therefore always re-fetches the live body, and the `acceptance_criteria` hard-block is never evaluated against the payload. Run `/issue-pr-review --auto --no-merge`; only Phase 5 may merge clean PRs.

### Step 3.2 — Process Review Result <!-- a:ap-step32-review-result -->

Parse the subagent's response. Extract: `result`, `review_cycles`, `issues_found`,
`issues_fixed`, `issues_noted`, `remaining_issues`, `failures`, `criteria`,
`partial_dimensions`, `disabled_dimensions`, `merge_floor`, `pre_pass_fixes`,
`tests_passed`, `ci_status`, `fix_scopes` (missing reads `[]`; for the summary's
`Rule candidates:`), `rules_hit` (missing reads `[]`; for the run-log line
only), `pre_existing` (missing reads `[]`), `discovered_issues` (missing reads
`[]`), `followup` (missing reads `null`), `break_glass` (missing reads `false`;
for the run-log line only). `pre_existing` feeds only the
critical-issue ask: it never changes the verdict, the merge decision or the
critical-label path. The reviewer files its own findings
(`discovered_issues`); this skill creates no issue for a review.
Read `reviewed_head` and `discoveries`. Before either result, print every
disposition with title and number, location (a `fixed` row) or reason, including
waivers and failures.

**`PASS` is not proof.** Derive `verification` from `criteria`, `partial_dimensions` and
`disabled_dimensions` by `references/docs/run-log-schema.md` (*`verification`*); a missing
field is `partial` (`null` `criteria` under a disabled check is not missing). The
iteration report, summary row and run-log line all carry it and the counts.
Derive `first_review` by `references/docs/run-log-schema.md`, for the run-log line only.

**Retain `ci_status` verbatim** — the string exactly as returned (`passed@<sha40>`,
`failed@<sha40>`, `no_ci`, or a bare value), never re-derived or summarised to a
boolean. It is the only input *Step 5.1a — CI verdict gate* takes from **this
step**; the gate reads `headRefOid` and `statusCheckRollup` live in Phase 5 and
decides on its own conditions. Nothing here prints it, so it is easy to drop:
the gate then reads it as `absent` and re-polls CI the reviewer already waited on.

**Checkpoint (post-review).** Before acting on the result, record it with the
*Step 1.0b* procedure — `{"phase": "merge", "current": {"phase": "merge"}}` on a
PASS, `{"phase": "fix", "current": {"phase": "fix"}}` when the fix cycles are
still running. During a parallel drain, include the same phase update for the
matching `lanes[]` entry. A resume that lands here re-enters at review on the
recorded PR — `merge` included, since `merge_floor` is not recorded (*Step 1.0*)
— rather than re-running the resolve.

**On PASS:**
```
  ✓ PR #{pr_number} review passed
    Review cycles: {review_cycles}
    Issues found/fixed: {issues_found}/{issues_fixed}
    Verification: {verification} — AC {p}/{f}/{u} pass/fail/unverified{; partial: {dims}}{; disabled: {dims}}
    Merge floor: {merge_floor}
    Discovered issues: {discovered_issues, each as #n}
```
Omit the `Discovered issues:` line when `discovered_issues` is `[]`.
Proceed to Phase 5 (Merge).

**On NEEDS_FIX (review cycles exhausted with remaining issues):**

The behavior depends on whether the issue is critical and on `autopilot.mode` (and `autopilot.merge_partial` for `aggressive`).

#### Non-critical issues: mode-gated partial-merge decision

For non-critical issues (no label in `autopilot.critical_labels`), the unresolved problems always go to a follow-up issue. The mode decides whether the PR is merged:

| Mode (effective) | `merge_partial` | Behavior | Outcome label |
|------------------|-----------------|----------|----------------|
| `conservative` | n/a (ignored) | follow-up created, PR left open | `left_open` |
| `balanced` (default) | n/a (ignored) | follow-up created, PR left open | `left_open` |
| `aggressive` | `false` (default) | follow-up created, PR left open | `left_open` |
| `aggressive` | `true` | follow-up created, PR merged once all four Step 2a gates pass | `partial_followup` |

The default install (`mode: balanced`) **never** auto-merges a PR with unresolved fixable review issues; only clean PRs are merged. Aggressive partial-merge is unreachable without setting both `mode: aggressive` and `merge_partial: true` in `.idd.yml`.

**Step 1 — Follow-up issue (always, regardless of mode):**

Normally use the reviewer's `followup` (`auto-pilot-followup`). For an answered
`merge` only, first require the count check below to pass and `reviewed_head`
and fresh `gh pr view {pr_number} --json headRefOid` to equal `{approved_head}`;
otherwise refuse (`new-findings` or `gate-identity`) without filing. Only then,
if fixes remain, send the reviewer a separate filing-only `file_remainder: yes`
request: apply Step 7 disclosure rules to that remainder alone, recheck the approved
head before writing, and return `followup` and `discoveries`. Print the rows.
Use `followup` as `{followup_number}`; on null replace tracking claims with
*Follow-up issue creation fails*.

**Step 2 — Mode-gated merge decision:**

Compute the **effective mode** per the *Resolution rules* under *Merge Modes* in SKILL.md. If the effective mode is `aggressive` AND `autopilot.merge_partial` is `true`, the PR may be merged to preserve partial progress once all four Step 2a gates pass; otherwise leave the PR open.

**Step 2a — Dependency and CI gates (before any merge):**

Whenever Step 2 would merge a PR (aggressive + `merge_partial: true`), apply Step 5.1's merge-floor check (an unmet floor is `left_open`), then run **Step 5.1b — Dependency Gate** using the originating issue `#{issue_number}`, then run the shared **Step 5.1a — CI verdict gate** against the current PR head. These checks run before **any** automated merge, including partial merges. The CI gate may accept `ci_verdict = trusted` only when the live head still equals the `passed@<sha40>` `ci_status` SHA and the same live rollup is non-empty and entirely green. Otherwise run the documented waiter/fallback for this head; accept only a settled `pass`, `none` with `none_confirmed: true`, or a successfully verified equivalent manual fallback. A stale or absent status, failed or pending checks, an unsettled terminal snapshot, an unconfirmed empty result, an unavailable or failed fallback, or any head change leaves the PR open. If either gate finds an unsatisfied dependency or non-mergeable CI, do **not** merge: print the structured alert from `references/error-messages.md`, record the iteration outcome as `blocked_by_dependency` or `left_open`, leave the PR open, add the issue to the session skip list, and **continue to the next eligible issue** (same record-and-continue semantics as Phase 5). Last, immediately before the merge, run **Step 5.1c — Merge identity gate** with `verified_head` bound to the head this CI gate checked: a moved head, a live base that is ahead of that head, or any doubt is `stale`, so do **not** merge — record `left_open`, leave the PR open, add the issue to the session skip list, and continue to the next eligible issue. Patch-id equality never stands in for a fresh verdict here either. Only when all four gates pass — merge floor, dependency, CI and merge identity — may the flow proceed to Step 2b.

**Step 2b — Merge (only when aggressive + merge_partial: true and all four gates passed):** <!-- a:ap-step2b-merge -->

Run it as **one** shell call (variables do not survive between calls),
`{verified_head}` and `{merge_floor}` being what Step 5.1c bound and the method and body
file as in *Step 5.2*. `{approved_head}` is `{verified_head}`, or for an
answered `merge` (below) the commit its entry check printed. A non-zero exit is the
merge-failed path below, `left_open`, unless Step 5.2's *merge reconciliation*
reads the PR as `MERGED`:

```bash
verified_head="{verified_head}"
read -r head_now base_ref <<<"$(gh pr view {pr_number} --json headRefOid,baseRefName --jq '"\(.headRefOid) \(.baseRefName)"')"
read -r behind_by base_tip <<<"$(gh api "repos/{owner}/{repo}/compare/${base_ref}...${verified_head}" --jq '"\(.behind_by) \(.base_commit.sha)"')"
[ '{merge_floor}' = "met@$verified_head:$base_tip" ] || verified_head=""
[ "{approved_head}" = "$verified_head" ] || verified_head=""
body_file="$(mktemp)"; gh pr view {pr_number} --json body --jq .body >"$body_file" || verified_head=""
trap 'rm -f "$body_file"' EXIT
if [ -n "$verified_head" ] && [ "$head_now" = "$verified_head" ] && [ "$behind_by" = "0" ]; then
  gh pr merge {pr_number} --{merge_method} --delete-branch --match-head-commit "$verified_head" --body-file "$body_file"
else
  echo "merge_identity=stale (head_now=$head_now behind_by=$behind_by)"; exit 1
fi
```

```
⚠ PR #{pr_number} has unresolved issues after {review_cycles} cycles

  Remaining issues:
    ● {issue_description_1}
    ● {issue_description_2}

  ✓ Created follow-up issue #{followup_number}
    "Follow-up: unresolved review issues from #{issue_number}"
  ⟶ mode: aggressive + merge_partial: true — merging partial PR...
  ✓ PR #{pr_number} merged (partial fix)
    Unresolved issues tracked in #{followup_number}
    Outcome: partial_followup
  Continuing to next issue...
```

**After a merge, including both `merged {sha}` and `merged-other` below, run *Step 1.6 — Update the triage cache after a merge* only on `update`:**

```bash
issue_state="$(gh issue view {issue_number} --json state --jq .state)" && [ "$issue_state" = CLOSED ] && echo update || echo keep
```

A stale order can leave a closed issue for *Step 1.2* to pick again next iteration.
On `keep` or any doubt, preserve the graph and its blockers; skip this issue for
the session. The failed-merge path below closed nothing and runs no update.
Every merge also gets *Step 5.3* cleanup.

If the merge command itself fails (branch protection, a head `--match-head-commit` refused, etc.):
```
  ⚠ Merge failed for PR #{pr_number} — PR left open
    Unresolved issues tracked in #{followup_number}
    Outcome: left_open
  Continuing to next issue...
```

If NOT merging (`conservative`, `balanced`, or `aggressive` + `merge_partial: false`):

```
⚠ PR #{pr_number} has unresolved issues after {review_cycles} cycles

  Remaining issues:
    ● {issue_description_1}
    ● {issue_description_2}

  ✓ Created follow-up issue #{followup_number}
    "Follow-up: unresolved review issues from #{issue_number}"
  ○ mode: {mode} — PR left open for manual merge
    Outcome: left_open
  Continuing to next issue...
```

Record the iteration outcome (`partial_followup` or `left_open`) for the final summary.

**Checkpoint (post-fix-cycle).** Record the outcome the fix cycles reached with
the *Step 1.0b* procedure before advancing —
`{"phase": "cleanup", "current": {"phase": "cleanup", "outcome": "left_open"}}` —
so a run interrupted between "the cycles are spent" and "the next issue starts"
resumes knowing the review is finished. Without it a resume re-enters review and
burns another `review_cycles` on a PR that already exhausted them. *Step 5.3*
then clears this issue's progress records as at every outcome.

#### Critical issues: ask, then continue <!-- a:ap-critical-issues -->

If the original issue has any label in `autopilot.critical_labels`, the auto-pilot creates no follow-up, merges nothing on its own and does **not** stop the loop. It puts the question on the issue and moves on:

1. Write an ask (`references/asks.md`, *Write an ask*) of kind `review-exhausted` for `#{issue_number}` and PR `#{pr_number}`.
2. Print:

```
⚠ CRITICAL issue #{issue_number} has unresolved review issues after {review_cycles} cycles

  Issue:  #{issue_number} — {issue_title}
  PR:     #{pr_number} ({pr_url})
  Labels: {labels}

  Remaining issues:
    ● {issue_description_1}
    ● {issue_description_2}

  Pre-existing: {n}
    ● {pre_existing_description_1}

  ✓ Ask written on #{issue_number} — answer there with /idd answer N
  ○ PR left open
    Outcome: left_open
  Continuing to next issue...
```

3. Record `left_open`, add the issue to the session skip list and continue to the next eligible issue, with the post-fix-cycle checkpoint above.

Omit the `Pre-existing:` lines when `pre_existing` is `[]`. When *Write an ask* posted nothing, print `○ No new ask on #{issue_number}` (an `ask_skip`) or its `⚠` line in place of the `✓ Ask written` line.

**An iteration that *Collect answers* started for a `merge` answer** (`references/asks.md`) merges one commit only: the row's `head`, or that commit brought up to date with its base, the PR's own changes unchanged. Set `{recovery_only}` to `no` only for an open, route-labelled issue from the normal collection, otherwise `yes`. Run this entry check first, as one shell call:

```bash
set -o pipefail; head="{head}"
pid() { gh api "repos/{owner}/{repo}/compare/$base...$1" -H "Accept: application/vnd.github.diff" | git patch-id --stable; }
view="$(gh pr view {pr_number} --json headRefOid,baseRefName,state,mergeCommit --jq '[.headRefOid,.baseRefName,.state,(.mergeCommit.oid // "-")] | join(" ")')" || exit 4
read -r now base state landed <<<"$view"
[ -n "$now" ] && [ -n "$base" ] && [ -n "$state" ] || exit 4
if [ "$state" = MERGED ]; then
  if [ "$now" = "$head" ]; then echo "merged $head"; exit; fi
  pa="$(gh api "repos/{owner}/{repo}/commits/$now" --jq '[.parents[].sha] | join(" ")')" && read -r p1 p2 p3 <<<"$pa" && [ -n "$p1" ] || exit 4
  if [ "$p1" != "$head" ] || [ -z "$p2" ] || [ -n "$p3" ]; then echo merged-other; exit; fi
  # The live base can contain p2 through this very PR. Check the base before it landed.
  sha_re='^[0-9a-f]{40}$'
  [[ "$landed" =~ $sha_re ]] || exit 4
  before="$(gh api "repos/{owner}/{repo}/commits/$landed" --jq '.parents[0].sha // empty')" && [[ "$before" =~ $sha_re ]] || exit 4
  on="$(gh api "repos/{owner}/{repo}/compare/$p2...$before" --jq .behind_by)" && [[ "$on" =~ ^[0-9]+$ ]] || exit 4
  base="$p2"; was="$(pid "$head")" && got="$(pid "$now")" && [ -n "$was" ] || exit 4
  [ "$on" = 0 ] && [ "$got" = "$was" ] && echo "merged $now" || echo merged-other; exit
fi
[ "$state" = OPEN ] && [ "{recovery_only}" = no ] || exit 4
behind="$(gh api "repos/{owner}/{repo}/compare/$base...$head" --jq .behind_by)" && [ -n "$base" ] || exit 4
if [ "$now" != "$head" ]; then echo head-moved
elif [ "$behind" = 0 ]; then echo "ok $head"
else
  was="$(pid "$head")" && [ -n "$was" ] || exit 4
  gh pr update-branch {pr_number} >&2 || { echo base-conflict; exit; }
  new="$(gh pr view {pr_number} --json headRefOid --jq .headRefOid)" && [ -n "$new" ] || exit 4
  [ "$new" != "$head" ] && [ "$(pid "$new")" = "$was" ] && echo "ok $new" || echo changes-differ
fi
```

No output or a non-zero exit: stop the iteration and leave the answer unrecorded, so the next run repeats it.

Neither outcome proves issue closure: apply the *Step 1.6* check above. For both merged outcomes, finish the pending answer as in `references/asks.md`.

- **`merged {sha}`**: an earlier run merged that commit and stopped before its record. Run *Step 5.3* cleanup with outcome `merged`, then record the answer with `"merged": "{sha}"`: no review, fix, merge or ask.
- **`merged-other`**: another commit landed. Run the same cleanup, record `head-moved` as `result` and write no ask.
- **`head-moved`**: record the answer with that `result` first, then run this iteration as any other from *Step 3.1*, fixer included.
- **`ok {sha}`**: `{sha}` is `{approved_head}`. Run as `aggressive` with `merge_partial: true`, and spawn *Step 3.1*'s reviewer with `{review_only}` `yes`: one pass that fixes and pushes nothing. Run `f='{found}'; [ -n "${f##*[!0-9]*}" ] && [ '{failures}' -ge "$f" ] || echo new-findings` with `{failures}` the row's (`null` is 0) and `{found}` the `failures` the pass reported: its output is the refusal; any other unresolved finding writes no ask: the answer is the decision. Follow the non-critical flow above — Step 1's follow-up issue when findings remain, the four Step 2a gates (Step 5.1c included), Step 2b's guarded merge and the *Step 1.6* update (only on `update`) and *Step 5.3* cleanup above. Step 2b's shell merges `{approved_head}` only; then record the answer with `"merged": "{approved_head}"`.
- **A refusal** — `base-conflict`, `changes-differ`, `new-findings`, `floor-unmet`, `gate-dependency`, `ci-red` (Step 5.1a), `gate-identity` (Step 5.1c or Step 2b's shell), `merge-failed`: never merge, never fix. Record the answer with it as `result` first, then run the critical step above with `"refused": "{refusal}"` and the PR's live head in its ask object. `ask_skip` `asked-before` there: this refusal of that commit was asked about before, and nothing is asked twice.

---
