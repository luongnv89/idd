# Platform Driver: GitHub

IDD skills reach the issue tracker through this **GitHub driver**, built on the [GitHub CLI](https://cli.github.com) (`gh`) and the only platform driver implemented; `.idd.yml` selects it with `platform: github`. Skills inline these commands; this catalog is their contract.

## Driver rules

1. **Data retrieval always uses `--json` with explicit field selection** — `gh issue|pr|repo|run|label|release view|list` and `gh pr checks`, error hints included. Never parse `gh` text output — it is unstable across versions and locales. Exempt: write verbs, `gh api … --jq`, `gh pr diff`, `gh run view --log-failed`. The field lists below are supersets; a skill selects only what it needs. Read JSON from stdout only, as stderr carries notices (`gh pr view`'s `hint:` block): never merge the streams (`2>&1`, `&>`, `|&`), and when the shell tool does, add `2>file` and read that file only on a non-zero exit.
2. **Mutations are verified by re-reading.** Confirm an edit/create with the matching read, never the exit code alone.
3. **Auth failures produce rich errors.** When `gh` is missing or unauthenticated: state what failed, then `To fix:  gh auth login`, then the docs link.
4. **Check the rate budget before batch loops** (triage, auto-pilot): `gh api rate_limit --jq '{remaining: .rate.remaining, reset: .rate.reset}'` — one call, both fields; `reset` is what an unattended loop pauses until.
5. **Retry only transient failures, on bounded exponential backoff.** Recoverable: 5xx, connection reset or timeout, a *secondary* rate-limit 403 (honour `Retry-After`). Not recoverable: 401, 404, *primary* rate-limit exhaustion — rule 4's pause path, never backoff. `gi-ratelimit.py --backoff` computes the schedule; the loop lives with the caller.

## Operation catalog

### Preflight

| Operation | Canonical command |
|-----------|-------------------|
| Verify authentication | `gh auth status` |
| Remaining API budget | `gh api rate_limit --jq '{remaining: .rate.remaining, reset: .rate.reset}'` |
| Repo merge strategy | `gh repo view --json mergeCommitAllowed,squashMergeAllowed,rebaseMergeAllowed` |
| Hand-merge message source | `gh api repos/{owner}/{repo} --jq '{squash_merge_commit_message, merge_commit_message}'` |
| Caller's permission | `gh repo view --json viewerPermission` |
| Auth · default repo | `gh auth login` · `gh auth refresh` · `gh auth switch` · `gh repo set-default` |

REST, not `--json`: whether a merge made by hand carries the PR body (`PR_BODY`); IDD's own merge passes it (*Merge + clean up*). IDD never changes a repo setting: it prints the fix.

### Issues

| Operation | Canonical command |
|-----------|-------------------|
| Read one issue | `gh issue view {N} --json number,title,body,labels,assignees,state,comments,createdAt,updatedAt,author` |
| Resolution links | `gh issue view {N} --json number,state,closedByPullRequestsReferences` |
| List open issues | `gh issue list --state open --json number,title,body,labels,assignees,state,updatedAt --limit 100` |
| List closed issues | `gh issue list --state closed --json number,title,labels,closedAt --limit 50` |
| Create issue | `gh issue create --title "{title}" --body "{body}" --label "{labels}"` |
| Rewrite body (normalize) | `gh issue edit {N} --body "{normalized_body}"` |
| Add labels | `gh issue edit {N} --add-label "{label1},{label2}"` |
| Repo labels | `gh label list --json name` · `gh label create` |
| Comment (backup, notice) | `gh issue comment {N} --body "{text}"` |
| Close with comment | `gh issue close {N} -c "{reason}"` |
| Reopen | `gh issue reopen {N}` |

### Pull requests

| Operation | Canonical command |
|-----------|-------------------|
| Create PR | `gh pr create --title "{pr_title}" --body "{pr_body}"` |
| Read one PR | `gh pr view {N} --json number,title,body,baseRefName,headRefName,headRefOid,state,url,labels,reviews,statusCheckRollup,files` |
| Merge readiness | `gh pr view {N} --json mergeable,reviewDecision,statusCheckRollup,headRefOid` |
| List merged PRs | `gh pr list --state merged --json number,title,body,mergeCommit,headRefName --limit 50` |
| List open PRs | `gh pr list --state open --json number,title,body,headRefName --limit 20` |
| Diff / changed files | `gh pr diff {N}` · `gh pr diff {N} --name-only` |
| Checkout PR head branch | `gh pr checkout {N}` |
| CI check status | `gh pr checks {N} --json name,state,bucket,link` |
| CI log · sync head | `gh run list --json databaseId,status,conclusion,headSha` · `gh run view {run_id} --log-failed` · `gh pr update-branch {N}` |
| Read PR body (before edit) | `gh pr view {N} --json body` |
| Update PR body | `gh pr edit {N} --body "{body}"` — read-modify-write only: fetch the body, apply the minimal change (e.g. prepend `Closes #N`), write back, verify per rule 2 |
| Merge identity (live base ancestry) | `gh api repos/{owner}/{repo}/compare/{base_ref}...{verified_head} --jq .behind_by` — merge on `0`, same `headRefOid`, floor base tip |
| Merge + clean up | `gh pr merge {N} --{merge_method} --delete-branch --match-head-commit {verified_head} --body-file {f}` — `{merge_method}` is `review.merge_method`; `{f}` is a file holding the PR body (`--json body`), never a shell word, so the commit carries it under any repo setting. `rebase`: no `--body-file`, tracker-only |
| Find PR for an issue | `gh search prs "is:open" "Closes #{N}" --json number,state,url --limit 5` |

**Merges bind a head and a base**: `{verified_head}` is the SHA the CI verdict covers; compare the base **branch name** (its live tip), never `baseRefOid` (the base at the PR's last sync). Patch-id equality never replaces fresh integration checks.

### Raw API (escape hatch)

With no first-class `gh` subcommand (uploading issue assets, say), call `gh api` and note the endpoint inline (`gh api repos/{owner}/{repo}/contents/.github/issue-assets/{filename} ...`); prefer a catalog operation when one exists.

## Adding a driver

Porting IDD to another tracker (GitLab, Gitea, …) is deliberately scoped: write the equivalent driver document — `docs/platform-<name>.md` mapping every operation in this catalog to the new tool (e.g. `glab issue view`), then update the inlined commands in the skills to match it. The catalog above defines exactly which operations must exist — the build fails when a `gh` form in `src/` has no row in it (`gh` + group + verb); anything the new tool cannot express is a documented gap, not a silent one. Until that second document exists, the preamble's "only platform driver implemented" is also the only valid `platform` value.
