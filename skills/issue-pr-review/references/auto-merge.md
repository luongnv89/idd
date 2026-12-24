# Auto-Merge — /issue-pr-review

Read this only when `review.auto_merge` is `true` without `--no-merge` or `--review-only`, or when the PR is already merged.

When SKILL.md *Step 7 → Merge rule* allows the merge, run the
merge identity check, then merge with the expected-head guard:

```bash
verified_head="{ci_sha}"   # Step 5's ci_sha; with none, the headRefOid the final review cycle read
read -r head_now base_ref <<<"$(gh pr view {N} --json headRefOid,baseRefName --jq '"\(.headRefOid) \(.baseRefName)"')"
read -r behind_by base_tip <<<"$(gh api "repos/{owner}/{repo}/compare/${base_ref}...${verified_head}" --jq '"\(.behind_by) \(.base_commit.sha)"')"
[ "{floor_base}" = "$base_tip" ] || verified_head=""
body_file="$(mktemp)"; gh pr view {N} --json body --jq .body >"$body_file" || verified_head=""
trap 'rm -f "$body_file"' EXIT
if [ -n "$verified_head" ] && [ "$head_now" = "$verified_head" ] && [ "$behind_by" = "0" ]; then
  gh pr merge {N} --{merge_method} --delete-branch --match-head-commit "$verified_head" --body-file "$body_file"
else
  echo "BLOCKED (stale merge authorization)"   # never merged; report it and stop
fi
```

`{merge_method}` is `review.merge_method` (default `squash`). The body file makes the commit body
the PR body under any repo setting (`references/docs/platform-github.md`, *Merge + clean
up*); a failed body read empties `verified_head`, so the guard refuses the
merge. For `rebase`, drop the `body_file` and `trap` lines and the `--body-file` flag.

`{floor_base}` is the base tip the *Merge floor* classified,
`git rev-parse --verify "refs/remotes/origin/${base_ref}"` after its fetch: a
retarget or a moved base has another live tip and blocks the merge.

The check is the subset of `/auto-pilot`'s *Step 5.1c — Merge identity gate*
that a standalone review needs. `behind_by` `0` means the live base tip is an
ancestor of the checked head, so the merge lands exactly the tree CI ran on.
Compare the branch name, never `baseRefOid` (the base at the PR's last sync).
`--match-head-commit` makes GitHub refuse the merge when the head moved after
the check. Anything else (a moved head, a base that moved ahead, a failed read
or compare, an empty or non-integer answer) is **not** a merge. Report
`BLOCKED (stale merge authorization)` and stop. Never re-wait and never update
the branch here. **Patch-id equality never replaces fresh integration checks.**
A rebased or cherry-picked twin of a checked commit needs its own CI on its
own SHA. One residual stays open: a base that advances in the seconds between
the compare and the merge. Branch protection's *Require branches to be up to
date before merging* closes it on the server.

**A non-zero exit is not proof the merge failed.** gh merges on the server
before its local cleanup, which can fail (a dirty tree, a branch held by a
worktree). On a non-zero exit from `gh pr merge` itself, re-read `gh pr view {N} --json state --jq .state`:
`MERGED` is a merge (`Merge: ✓ pass (reconciled)`; set `reconciled`, since gh
stopped before deleting the remote branch); anything else is the merge failure
below.

**Break-glass row.** After a merge (exit 0, or `MERGED` above) whose
floor set `break_glass_used`, append
`{"issue":L,"mode":"interactive|auto","skill":"issue-pr-review","outcome":"break_glass_merged","pr":N,"break_glass":true}`
(`L` the linked issue) with `python3 references/scripts/gi-runlog.py --append`;
never on `BLOCKED` or a failed merge. Exit 3: fix the record, never
raw-append it; other failures are non-fatal.

**Post-merge cleanup** <!-- a:rv-post-merge-cleanup --> runs after every merge
this skill makes (`references/docs/post-merge-cleanup.md`):

```bash
python3 references/scripts/gi-postmerge.py --pr {N}                   # gh pr merge exited 0
python3 references/scripts/gi-postmerge.py --pr {N} --delete-remote   # reconciled
```

`merged: false` touched nothing: report its `problems[0]`, never a cleanup.
Otherwise `ok: false` prints `⚠ Cleanup incomplete` (`references/error-messages.md`)
and does **not** change `Result: MERGED`. Exit 4 or no `python3` runs that doc's
manual procedure. When `cwd_removed` is true, `cd` to `main_worktree`.

**Untracked files are never deleted unasked.** For a worktree kept for
`untracked_files` or `ignored_files`, an interactive run lists its `path` and
`files` and asks `Delete these {n} untracked/ignored files and remove worktree {path}? [y/N]`
({n} = `file_count`), adding `(includes nested git repo {repo} and its history)`
for each `nested_repos` entry. Only an explicit yes re-runs, binding `digest`
from that same answer so a file added or rewritten later is never deleted unseen:
`python3 references/scripts/gi-postmerge.py --pr {N} --remove-worktree "$wt=$digest"`.
A refusal (the list or a file changed) means show the new list and ask again.
`--auto` and `--review-only` never pass the flag: the worktree stays, reported. <!-- auto:no -->

The merge runs after the summary prints, so close with a merge block whose first
row supersedes the summary's `Result:`. On success:

```
  Result:            MERGED — PR #{N} merged ({merge_method}), branch {branch_name} deleted
  Merge:             ✓ pass (gh pr merge exit 0)
  Cleanup:           ✓ on {base} @ {base_sha7}; removed {branch_name}{, worktree {path}}
  Decision:          No approval needed.
```

`Cleanup:` drops `on {base} @ …` unless `checkout.action` is `switched` or
`already`, reads `⚠ partial — {n} kept (see below)` when `ok` is false, and
`○ manual procedure (gi-postmerge unavailable)` on the degrade path.

**Already merged.** Step 1 found the PR already `MERGED` (merged on GitHub, or
by an earlier run). No review runs. `--review-only` reports only. Interactive
runs `--dry-run` first, prints the plan, and asks
`Clean up local branch and switch to {base}{ (stashing local changes)}? [Y/n]`,
the suffix shown when the plan's `stash` is `planned`. `--auto` runs the cleanup
directly unless `--no-merge` is set, because the caller then owns cleanup.

```
  Result:            PASS — PR #{N} already merged; local checkout cleaned up
  Cleanup:           ✓ on {base} @ {base_sha7}; removed {branch_name}
  Decision:          No approval needed.
```

On merge failure:

```
  Result:            BLOCKED (manual merge required) — {reason}
  Merge:             ✗ fail ({reason})
  Decision:          No approval needed.
  Next action:       resolve {reason}, then re-run /issue-pr-review {N} --auto
```

On an unmet *Merge floor* (nothing was merged):

```
  Result:            PASS — PR #{N} left open; merge floor unmet ({reason})
  Merge:             ○ not attempted
  Decision:          No approval needed.
  Next action:       verify the criteria, then merge PR #{N} yourself
```

On a stale merge identity (nothing was merged):

```
  Result:            BLOCKED (stale merge authorization) — {reason}
  Merge:             ✗ not attempted (head {verified_head_short} vs base {base_ref}: {reason})
  Decision:          No approval needed.
  Next action:       gh pr update-branch {N}, then re-run /issue-pr-review {N} --auto
```

Auto-merge is gated on the configured loop-exit pass condition **plus exclusions the loop exit does not apply**: pending CI is never clean, and a terminal CI failure held non-blocking by `review.ignore_ci_billing_failures: true` is never clean either — that key satisfies the loop's CI leg so the fix loop can stop and report `PARTIAL`, and it never satisfies this gate. The shared part includes `traceability != fail` and zero `acceptance_criteria: fail`. With `review.soft_pass: false`, it additionally requires zero notes and no partial dimensions. A PR that passes tests and CI but fails traceability or acceptance criteria — or has a strict-pass blocker — is **not** auto-merged.

When the PR is not clean, skip the merge step and report status only.
