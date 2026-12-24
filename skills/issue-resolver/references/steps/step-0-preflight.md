# /issue-resolver — Step 0: Configuration load and 0a–0g

One part of `references/pipeline-steps.md` — the index that maps every step to its file. Read only the part for the step you are on; a pointer to another step (*Step N — …*) resolves through that index.

## Configuration load

Run SKILL.md's *Configuration* command from the repo root, using the absolute
path to `gi-config.py` under the installed skill. A wrong working directory
can silently return `first_run: true` instead of loading `.idd.yml`. Use the
returned `config` on exit 0; read manually only on the documented fallback.

**Why the clock is chained onto this call.** `run_started_epoch` has to be taken
before any pipeline work, and this is the first command the skill runs. Chaining
`; ec=$?; date +%s >&2; exit "$ec"` keeps stdout clean for the JSON parse and
preserves the script's own exit code for the branches above, so the measurement
costs no extra round trip. `elapsed` in the *Run Stats Footer*
(`references/run-stats.md`) is measured from it, at every terminal outcome — so a
run that never captures it reports `elapsed: n/a` rather than a wrong number.

## Step 0 — 0a–0g

### 0a — Fetch issue

GitHub reads share the boundary in `references/scripts/gi-gh.py`. Classify any framed caller payload first (`/auto-pilot` captured it in mode-neutral *Step 1.2b*); *Step 0i — Caller payload gate* in `references/steps/step-0i-caller-payload.md` is its single home — `issue_payload = supplied | partial | absent`, the mandatory live `gh issue view N --json state,comments,updatedAt` under `supplied`, the exact match between retained and live `updatedAt` before 0d, discard-and-refresh on mismatch (identical for individual, array, and keyed-map payloads), never a gate. Then run `python3 references/scripts/gi-issue.py {N} --fields number,title,body,labels,assignees,state,comments,updatedAt`, reading `.issue` unless the gate substitutes a payload. **Capture `updatedAt` here** — 0d's `gh issue edit` bumps it, so *0h* uses this pre-normalization value. Exit 3 stops; anything else degrades to `gh issue view {N} --json number,title,body,labels,assignees,state,comments,updatedAt`. **0d rewrites the body, so it MUST end with `python3 references/scripts/gi-issue.py {N} --invalidate`.** <!-- a:rs-0a-payload-concurrency -->

**Not found:** error, stop. **Closed:** warning, stop.

### 0b — Check for existing work

1. List branches: `git branch -a | grep -i "{N}"`.
2. List open PRs: `gh pr list --state open --json number,title,body,headRefName --limit 20`. A PR targets the issue when its body has `Closes #N`, `Fixes #N` or `Resolves #N`.
3. If an **open** PR targets it: print the `⚠ PR already targets issue` block from `references/error-messages.md` (*Guards*), stop, return `status: pr_in_progress` with its `pr_number` and `branch_name`, and **never close the issue** (*Early exit*) — unless a resume's ownership check (*Progress record*) proves the PR is this run's own.

Only a **merged** PR or a closing commit on the default branch is `already_resolved`.

### 0c — Guards

Warn and ask if assigned elsewhere, on `wontfix`/`blocked`/`do-not-merge` labels, on the `route:needs-human` label (`triage.route.label_prefix` + `needs-human`, default prefix `route:`), on a claim that reads `foreign` (bind `$login` and this run's `$claim_run`, then *Reading the issue* in `references/docs/plan-and-claim.md`), or when a non-empty body is not ready — each `[y/N]`. **Auto** never waits but takes the printed No: stop at Step 0, `status: failure`, `skipped_reason` `assigned_to_other`, `blocked_label`, `route_needs_human`, `claimed_elsewhere` or `needs_clarification`. Every `[y/N]` gate in this skill does the same ([auto mode](https://github.com/luongnv89/idd/blob/main/docs/auto-mode.md), *The gate rule*).

**Readiness** (`references/docs/idd-methodology.md`, *Issue Readiness*) is judged on 0a's body, before 0d: pipe 0a's `gi-issue.py` command (a cache hit) into `python3 references/scripts/gi-ready.py`; a non-zero exit judges by that section. An empty body is Step 1's gate. A body not ready, or any criterion 0d writes, prints `×` on Step 0's `Criteria confirmed`, so the run ends `PARTIAL`.

### 0d — Auto-normalize

If `issue.auto_normalize` is true and the body lacks a `<!-- idd:normalized v1 -->` marker (a legacy `gitissue:normalized` one counts):

1. **Security label check** — normalization rewrites the reporter's words, so a security-labelled issue is never rewritten without explicit operator confirmation. Before any rewrite scan labels for `security`, `CVE`, `vulnerability` (case-insensitive). On a match:
   - **Auto mode (`--auto` / `IDD_AUTO_MODE=1`):** print the `⚠ … Skipping auto-normalization` warning (`references/error-messages.md` → *Security-labeled issue (skip)*), first matching label as `{label}`, continue **without** rewriting.
   - **Interactive mode:** same warning, then ask for explicit operator confirmation; default **no**, a decline continuing without normalization.

2. **Normalize inline** — otherwise, structure-only as `/issue-creator` Normalize mode (the resolver does **not** invoke `/issue-creator` as a subprocess):
   1. Classify the type and generate the body with the marker; each criterion the original body did not state ends with `(needs review)`.
   2. Back up the original body in a comment.
   3. Run `gh issue edit`, then `python3 references/scripts/gi-issue.py {N} --invalidate`, then re-fetch.
   4. On any failure, **warn** and continue with the original body (`references/error-messages.md` → *Auto-normalization failed*).

**Split check (every run).** Run *Check* in `references/split.md` before *0e*, even with `resolve.split_at: never`. `split` and `blocked` end the run `BLOCKED` before workspace setup or claim.

### 0e — Workspace (interactive only)

Before Step 0e or 0f selects a workspace, derive `branch_name` exactly once —
`python3 references/scripts/gi-branch.py {N} --from-issue --type {type}`,
reading `.branch` from its JSON. Do not re-derive or replace this value on
either path.

`--from-issue` is mandatory rather than stylistic: it makes the script read the
issue title and `resolve.branch_prefix` for itself. Both are attacker-controlled
— anyone can file an issue on a public repository — and a value interpolated
into a shell word can close its quote and append a command that `/auto-pilot`
then runs unattended. `{type}` is one of the six literals the skill classified,
never free text; without it the script infers the type from the issue labels.

The script also reports `truncated` (the title did not fit under 50 characters)
and `valid` (its own output checked against the repository's branch grammar).
`valid: false` is expected and harmless with a custom `resolve.branch_prefix` —
a configured prefix is outside the six-prefix grammar by definition.

Exit 3 means the input was unusable — a non-numeric issue number, an issue
type with no mapping (extend it with `--type-map 'spike=chore'`), or a custom
`resolve.branch_prefix` that is not lowercase letters and digits joined by
single `-` or `/`. That is a stop, not a degrade. Only a missing `python3` or exit 4 degrades: apply the
rules in `references/docs/naming-conventions.md` by hand — `"auto"` gives
`{type}/{N}-{short-description}`, and any other `resolve.branch_prefix` is used
verbatim as `{configured-prefix}{N}-{short-description}`.

**Auto mode (`--auto` / `IDD_AUTO_MODE=1`): skip this offer entirely.** A set `IDD_CALLER_WORKTREE=1` runs *Caller-managed parallel worktree* in `references/steps/step-0e-workspace.md`; otherwise go to *0f*.

**Interactive mode:** offer a git *worktree*, so work never touches the user's tree:

```
◆ Workspace for issue #N
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄

    Branch:    {branch_name}
    Worktree:  ../{repo}-worktrees/{branch_name with / → -}
    Setup:     copies your gitignored local config (.env*, and similar),
               then runs this project's detected install/bootstrap.

  Accepting keeps your current working tree untouched. Declining uses the current working tree with the existing sync and branch behavior.

  Resolve in a new worktree? [Y/n]
```

Accept replaces *0f — Create branch* and the mandatory Repo Sync; decline runs mandatory Repo Sync then *0f*. On accept, read `references/steps/step-0e-workspace.md`: creation, setup, cleanup.

### 0f — Create branch

The **in-place path**; worktree paths already checked out the branch. Reuse the derived `{branch_name}` (*0e — Workspace*, `references/docs/naming-conventions.md`). **If it exists:** interactive asks `continue` or `fresh`, auto takes `continue`.

**Claim, every path:** with `{branch_name}` checked out, run the *Claim write* in `references/docs/plan-and-claim.md` before *0g*, unless its *Claim* section skips it. From here on, every terminal outcome without a PR runs its *Release*.

### 0g — Complexity gate (select the pipeline profile)

Decide **before Step 1** how much pipeline this issue earns; the `XS … XL` scale and safety rules: `references/docs/agent-model-effort.md` (*Complexity → pipeline profile*). `resolve.adaptive_effort: false` pins `full`; else read the **pre-work `Effort` band** in `## Metadata`, never later agent output:

- `XS`/`S` asserted (not `(needs review)`) → `light`; `M`/`L`/`XL` → `full`
- `XS`/`S` low-confidence, **or** absent/unparseable → `full` (ambiguous → fuller)

**What `light` collapses — the single home for this rule.** Mechanics: the *`light` profile* subsection of `references/steps/step-1-research.md` and `references/steps/step-2-plan.md`.

| Step | `light` behavior |
|------|------------------|
| 1 — Research | Lighter pass; the already-resolved check still runs. |
| 2 — Plan | Do **not** spawn the synthesizer; derive a minimal plan inline, no design-confirm checkpoint; the sensitive-change gate **still runs**. **Unless *0h* set `analysis_reuse = fresh`**: *Step 2 — Plan → `reuse`* governs, options are **lifted**, and the design-confirm checkpoint **does** apply. |
| 3 — Propose relevant skills | Skip propose/install; `selected_skills = []`. **Leftover teardown still runs** (*Step 3*), except in a parallel lane (`IDD_CALLER_WORKTREE=1`). |
| 4 — QA | Cap the loop at **1** cycle; one reviewer spawn still runs. |
| 5 — Deliver | **Unchanged**. |

Revise **upward** only. `{workspace_note}` is ` (worktree)` in a worktree, else empty; `effort: full` prints even under `resolve.adaptive_effort: false`:
```
[0/5] Preflight    ✓ issue #N open, branch: {branch_name}{workspace_note}, effort: {profile}
```
