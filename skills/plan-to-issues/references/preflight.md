# Preflight — dependency detection and failure blocks

Everything Phase 0 needs: how to probe `gh` for real readiness, how to detect each dependency, and the exact block to print when one is
missing. Read this at the start of Phase 0, and before sync mode's reduced preflight.

**One report, not one stop per failure.** Run every check in all five groups — **env**, **gh**,
**skill**, **bundled**, **input** — collect the failures, then print every failure block together and
stop. A user with no `gh`, no `asm`, and no `issue-creator` should learn all three
in one pass instead of three re-runs.

## gh readiness

`command -v gh` proves a binary exists. It does not prove `gh` can file 50 issues into *this* repo as
the *intended* user. These six probes do.

### The probes — G1–G6

```bash
gh --version                                              # G1 — recorded in the report
gh label list --limit 1 --json name >/dev/null            # G1 — capability probe for --json
gh auth status                                            # G2 — active account
                                                          # G3 — Token scopes line
gh repo view --json nameWithOwner,hasIssuesEnabled,isArchived,viewerPermission,isPrivate
                                                          # G4 — the repo's own verdict
git remote | wc -l                                        # G5 — >1 means the target is ambiguous
gh repo set-default --view                                # G5 — only when the above is >1
gh api rate_limit --jq '.resources.core.remaining'        # G6 — budget headroom
gh api graphql -F owner='{owner}' -F name='{repo}' \
  -f query='query($owner:String!,$name:String!){repository(owner:$owner,name:$name){issues{totalCount} pullRequests{totalCount}}}' \
  --jq '.data.repository | .issues.totalCount + .pullRequests.totalCount'   # G6 — items
```

G6's second probe (one GraphQL call) sizes the lookups; gh fills `{owner}`/`{repo}` from the
G4/G5 target. `items` counts PRs: the REST `issues?state=all` lookups page over both.

G1 is a **capability probe, not a version floor**: rather than asserting a minimum `gh` version,
run the `--json` form this skill depends on and read the error. `unknown flag: --json` means the
installed `gh` is too old; the fix is an upgrade regardless of which version introduced the flag.

G5 counts `git remote`, not `git remote -v` — the verbose form prints two lines per remote, so
a single-remote repo looks like two.

### Decision table

| Probe | Observation | Verdict |
|---|---|---|
| G1 | `gh` absent | **stop** — *Missing tool* block |
| G1 | `--json` rejected | **stop** — *gh too old* block |
| G2 | not logged in | **stop** — *Not authenticated* block |
| G2 | exactly one account | pass — record it |
| G2 | **more than one account** | **confirm** — name the `Active account: true` one and ask before filing |
| G3 | `Token scopes:` includes `repo` | pass |
| G3 | no `repo` scope | **stop** — *Insufficient token scope* block |
| G4 | command errors / repo not found | **stop** — *No GitHub remote* block |
| G4 | `hasIssuesEnabled: false` | **stop** — nothing to file into |
| G4 | `isArchived: true` | **stop** — the repo is read-only |
| G4 | `viewerPermission` `ADMIN`/`MAINTAIN`/`WRITE` | pass |
| G4 | `viewerPermission` `TRIAGE` | **degrade** — file and label with *existing* labels; label creation off |
| G4 | `viewerPermission` `READ`/`NONE` | **stop** — no labels, no epic edits; offer `--dry-run` |
| G5 | one remote | pass |
| G5 | >1 remote, default set | pass — record which repo is the target |
| G5 | >1 remote, no default | **stop** — *Ambiguous target repo* block |
| G6 | `remaining` ≥ `4 × tasks + 20 + (phases + 2) × ceil(items / 100)` | pass |
| G6 | `remaining` < that | **stop** — *API budget* block, with the reset time |
| G6 | items probe fails | **warn** — drop the lookup term, check `4 × tasks + 20`; a re-run resumes |
| G6 | more than 80 tasks | **warn** — secondary content-creation limits; recommend `--phase` runs |

A **degrade** verdict continues the run and is repeated in the final report — a silently reduced run
that looks like a clean one is the failure this rule exists to prevent. A **confirm** verdict pauses
for the user and nothing else.

The `4 × tasks + 20` estimate: per task, one create, one label edit, one verification read, and a
share of the dependency pass; plus the epic, the label diff, and the dashboard write. The primary
limit is 5,000/hour, so this rarely binds. What does bind on large plans is GitHub's **secondary**
content-creation limit, which no endpoint reports — hence the warn at 80.

The lookup term: a run makes `phases + 2` full-list lookups (the epic lookup, one child check per
phase batch, the Phase 6 verify) at `ceil(items / 100)` pages each.

### gh failure blocks

#### gh too old

```text
✗ Your gh does not support `--json` ({version})

  This skill reads the tracker as structured JSON — parsed text output is not a
  supported fallback.

  To fix:  brew upgrade gh   ·   sudo apt update && sudo apt install --only-upgrade gh
  Check:   gh --version && gh label list --limit 1 --json name
```

#### Insufficient token scope

```text
✗ Your gh token is missing the `repo` scope

  Scopes found: {scopes}

  Creating issues and labels needs `repo`.

  To fix:  gh auth refresh -h github.com -s repo
  Check:   gh auth status
```

#### Multiple accounts (confirm, not a failure)

```text
⚠ Two gh accounts are logged in to github.com

  Active:  {active_account}  ← issues will be authored by this account
  Other:   {other_account}

  Switch with:  gh auth switch --user {other_account}

  File {n} issues as {active_account}? [Y/n]
```

#### Issues disabled / repo archived

```text
✗ {nameWithOwner} cannot accept issues ({reason})

  To fix:  reason = "issues are disabled" → enable them: Settings → General → Features → Issues
           reason = "the repository is archived" → unarchive it: Settings → General → Danger Zone

  Nothing was created.
```

#### Insufficient repository permission

```text
✗ Your permission on {nameWithOwner} is {viewerPermission}

  Filing this plan needs WRITE (or TRIAGE, with label creation disabled): the run
  applies labels to every issue and rewrites the epic body.

  To fix:  ask for write access, or fork the repo and run there.

  What still works:  /plan-to-issues --dry-run
```

#### Ambiguous target repo

```text
✗ This repo has {n} remotes and no default is set

  gh would prompt for a target mid-run, which stalls a batch of {n_tasks} issues.

  To fix:  gh repo set-default
  Check:   gh repo set-default --view
```

#### API budget

```text
✗ Not enough GitHub API budget for this run

  Needed:    ~{estimate} requests ({n_tasks} tasks + {lookups} lookups × {pages} pages)
  Remaining: {remaining} of {limit}, resets at {reset_time}

  To fix:  wait for the reset, or file one phase at a time:
           /plan-to-issues --phase P0
```

## Detecting an installed skill

`issue-creator` ships in the same idd distribution as this skill, so it is a **sibling**: the
asm, `npx skills` and Claude Code plugin installs all lay skills side by side. Check the sibling
directory first, then `asm` (the same rule `/auto-pilot` uses), with `SKILL_DIR` bound to this
SKILL.md's dirname:

```bash
[ -f "$SKILL_DIR/../issue-creator/SKILL.md" ] \
  || asm list -p claude --json 2>/dev/null | grep -q '"issue-creator"' \
  || echo "MISSING: issue-creator"
```

Both probes failing means `issue-creator` is missing — stop with the missing-skill block.

## Skill dependency table

| Skill | Required | Source repo | Install |
|---|---|---|---|
| `issue-creator` | **yes** | `luongnv89/idd` | `asm install https://github.com/luongnv89/idd --skill issue-creator` |
| `codebase-modernizer` | optional | `luongnv89/skills` | `asm install github:luongnv89/skills:skills/codebase-modernizer` |
| `tasks-generator` | optional | `luongnv89/skills` | `asm install github:luongnv89/skills:skills/tasks-generator` |

## Failure blocks

Print these verbatim, substituting the bracketed values. Every skill block leads with the `asm`
install line **and** the line that installs `asm` itself — assume the user has neither.

### Missing required skill — `issue-creator`

Print the *Missing required skill — `issue-creator`* block from `references/error-messages.md`
(asm and `Plugin:` install lines), then stop.

### No plan file found

Printed only when the user **passed an explicit path that does not exist**. A discovery miss is
not this error: it continues to the next rule in `references/input-resolution.md`, ending at *No
input to convert*.

```text
✗ No plan file found

  /plan-to-issues was given {path}, which does not exist in this repo.

  To fix:  pass a path that exists, or omit the path to use discovery and
           conversation fallback.

       /plan-to-issues path/to/plan.md
       /plan-to-issues --from-conversation
```

### Plan file is unparseable

A file that exists but has no `### Task` / `#### Task` heading is not a plan. **Stop** with this
block — never fall through to the conversation, and never reuse the *No plan file found* block
(that path does exist).

```text
✗ Plan file has no task headings

  {path} exists but has no `### Task` or `#### Task` heading, so it is not a
  plan this skill can convert.

  To fix:  add task headings in the supported grammar (references/plan-parsing.md),
           or pass a different file. A requirements document (PRD) needs a plan first.

       /plan-to-issues path/to/real-plan.md
       /tasks-generator {path}
```

**The input check resolves to exactly one of two kinds** — a plan **file**, or **conversational
intent** (`references/input-resolution.md`). The rules below govern the file kind. The conversation
kind passes when Phase 0 identified actionable intent in the user's own turns; it has no filesystem
probe, so its `×` is only the *no input at all* case below. Never let a failing **explicit-path**
file check fall through to the conversation kind: a missing or unparseable explicit path is a stop,
not a downgrade. A **discovery** miss is not a failing file check — it is the next rule in the
resolution order.

**No input at all** — no plan file resolves, the conversation carries no actionable intent, and no
requirements document was picked (rule 6 of `references/input-resolution.md`) — is a `×` on the
**input** group:

```text
✗ No input to convert

  No plan file was found, and this conversation does not describe work to file.

To fix:  give a plan file      /plan-to-issues path/to/plan.md
         or describe the work, then re-run with --from-conversation
         or generate a plan    /codebase-modernizer
                               /tasks-generator path/to/prd.md   (from a PRD)

  docs: references/input-resolution.md
```

### Cannot restore worklist from epic Source

Printed when `--from-conversation --epic <n>` cannot restore a worklist. This is a **stop** —
not a degrade, not a fall-through to re-drafting, and not `sync`.

```text
✗ Cannot restore worklist from epic #<n>

  --from-conversation --epic <n> resumes by parsing the fenced ## Source block.
  That block is missing, empty, or has no parseable task rows.

  To fix:  restore ## Source on the epic body and re-run the same command.
           Starting without --epic is a new confirm, not a resume.

  Do not run /plan-to-issues sync <n> — sync creates no issues.

  docs: references/input-resolution.md
```

**The file-kind check resolves the plan to a single file inside the repo: passing it means `[ -f "$plan" ]`
holds *and* that `references/epic-identity.md` step 0 will accept the path.**
A `tasks/` directory hit is resolved here — `tasks/tasks.md`, else the single `*.md` inside it, else
list them and ask which (`references/input-resolution.md` → *Plan discovery candidates*).
Resolve it in Phase 0, not later: `references/epic-identity.md` step 0 refuses anything that is not one file, and by Phase 3
this run has already created labels. A directory that resolves to nothing, or to several files the
user will not choose between, is a `×` on the **input** group — the same failure as no plan at all:

```text
✗ Plan directory does not resolve to a single file

  tasks/ contains 4 *.md files and no tasks.md:
    tasks/01-setup.md · tasks/02-api.md · tasks/03-ui.md · tasks/04-ship.md

  To fix:  pass the one that holds the Sprint Overview table:

       /plan-to-issues tasks/01-setup.md
```

An **explicit** path needs the same treatment: `/plan-to-issues ../outside_PLAN.md` passes
`[ -f "$plan" ]` and would then die in Phase 3, after Phase 2 created labels. Run step 0's
normalization here — it is read-only — and treat any path it would reject (outside the repo, or
holding a newline, `"` or `\`) as a `×` on the **input** group:

```text
✗ Plan is outside the repository

  ../outside_PLAN.md resolves to /home/me/outside_PLAN.md, which is not under
  /home/me/project. The epic's plan-binding marker would be a machine-specific
  absolute path, so another clone would miss it and file a second epic.

  To fix:  put the plan inside the repo, then re-run:

       cp ../outside_PLAN.md ./MODERNIZATION_PLAN.md
       /plan-to-issues MODERNIZATION_PLAN.md
```

### Sub-issues unavailable (degrade, never block)

Phase 4 registers every child as a native sub-issue so the epic shows live status. Probe the
endpoint once during the `gh` group — it is a read, and it costs one call:

```bash
repo="$(gh repo view --json nameWithOwner --jq .nameWithOwner)"
gh api "repos/$repo/issues/1/sub_issues" >/dev/null 2>&1 && echo ok
```

A failure is a **degrade, not a stop** — the backlog is still worth filing:

```text
⚠ Sub-issues unavailable on this host

  The epic will list its children, but GitHub will not show their
  open/closed status or a progress bar. Open a child to see its state.

  This is expected on older GitHub Enterprise Server.
```

Report it in the degraded-checks line of the final report. Never respond by writing checkboxes into
the plan map instead: the map asserts no status by design, and a checkbox would go stale on the next
close (`references/epic-dashboard.md` -> *Rules the layout must hold*).

### Missing bundled file

Print the *Missing bundled dependency* block from `references/error-messages.md` and stop. The
authoritative list is SKILL.md → *Bundled dependency precheck*: it must name **every** bundled file
the skill loads at runtime, including the ones only one mode reaches (`sync-mode.md` for `sync`,
`edge-cases.md` for the degraded paths). The build fails if the list and the bundle disagree.

### Missing tool

```text
✗ {tool} is not installed

  To fix:  {fix}
```

| Tool | `{fix}` |
|---|---|
| `gh` | `brew install gh` · `sudo apt install gh` · https://cli.github.com |

`python3` is **not** on this stop list. It runs the shared scripts (`gi-config.py`, `gi-plan-map.py`),
and every one of them has a prose fallback beside its invocation — a missing `python3` is a degrade:
print `⚠ python3 not found — config and plan map degrade to their prose procedures`
(`brew install python3` · `sudo apt install python3`), record it, and repeat it in the final report.

### Not authenticated

```text
✗ GitHub CLI is not authenticated

  To fix:  gh auth login
  Check:   gh auth status
```

### Not a git repository / no GitHub remote

```text
✗ No GitHub remote found

  To fix:  git remote add origin git@github.com:<owner>/<repo>.git
  Check:   git remote -v

  gh is the only tracker driver this skill supports — a GitLab or Bitbucket
  remote is out of scope.
```

## Preflight report

On success, one line per check, then continue:

```text
◆ Preflight (phase 0 of 7 — dependencies)
··································································
  Tools present:      √ pass (git, gh {version}, python3)
  gh ready:           √ pass (luongnv89 · scopes include repo · --json ok)
  Repo writable:      √ pass (luongnv89/skills · issues on · ADMIN)
  API budget:         √ pass (4905 remaining, ~324 needed · 1240 items)
  Skills installed:   √ pass (issue-creator 0.8.0)
  Bundled files:      √ pass (24/24)
  Input resolved:     √ pass (file MODERNIZATION_PLAN.md — 50 tasks, 6 phases)
  ____________________________
  Result:             PASS
```

A degraded check shows `⚠` with what was reduced (`⚠ TRIAGE — label creation disabled`) and is
repeated in the final report. On failure the same report shows `×` rows, the failure blocks follow, and the run stops. Never print
`Result: PASS` with a `×` row above it, and never continue to Phase 1 on `PARTIAL`.
