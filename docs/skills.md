# IDD Stack Skills Reference

This page documents every public skill shipped by IDD Stack, what each skill does, and the supported input forms. Skills are invoked as slash commands in an agent session. One skill — `/idd-doctor` — is **repo-internal**: it is authored in `src/internal-skills/` and built by `./scripts/build.sh` into the local, gitignored `internal-skills/` package. Load that emitted package, not the source tree. It is excluded from the public `skills/` and `dist/` surface (see `docs/ARCHITECTURE.md`) and is not distributed for external install.

## Quick map

| Skill | Primary purpose | Typical input |
|---|---|---|
| `/init-idd` | Generate `.idd.yml` for a repo | No arguments |
| `/issue-creator` | Create, normalize, or batch-create structured GitHub issues | Text, issue number, multi-item text, screenshots |
| `/plan-to-issues` | Turn a phased plan or a conversation into an epic plus one labelled issue per task | Plan file path, `--from-conversation`, `--dry-run`, `--phase`, `sync <epic#>` |
| `/issue-analysis` | Deep-analysis report for one issue | Issue number, optional `view` or `--plan` |
| `/issue-triage` | Prioritize and order the issue backlog | No args, `update`, `--limit N`, `--route [N…]` |
| `/issue-resolver` | Resolve one issue and open an atomic PR | Issue number, optional `--auto`, `--resume` or `--no-resume` |
| `/issue-pr-review` | Review a PR, run tests/CI, fix issues in cycles | PR number or current branch PR, optional modes |
| `/auto-pilot` | Fully autonomous backlog loop | Optional issue list, limit, dry-run, skip, resume |
| `/idd-doctor` (repo-internal) | Read-only IDD repository health check | No arguments |

## Shared conventions

- `N` means a GitHub issue or PR number, depending on the skill.
- Skills that use GitHub require `gh` to be installed and authenticated unless noted otherwise.
- Skills load `.idd.yml` once at startup when they use config.
- `--auto` means autonomous mode: no user prompts where the skill can safely decide.
- `--review-only` means no fixes and no merge.
- Long runs check how much context the host reports is left. At or below `compaction.threshold.<skill>` in `.idd.yml` (default 15% for `/auto-pilot`, 40% for every other skill), the skill prints a `⚠` line and a ready-to-run `/compact <focus>` command; interactive `/issue-resolver` and `/issue-pr-review` pause once, and every other case continues. A skill never compacts on its own, and `compaction.enabled: false` turns the check off. See `docs/context-threshold.md`.
- After a run, every skill may propose one optional edit that fits it to your style, environment, or habits (its `## Self-Improve` section; the rules are in the bundled `references/self-improve.md`). Nothing changes unless you explicitly approve the proposal.
- Slash commands shown here are the documented public interface; natural-language requests may trigger the same skills when the agent supports skill discovery.

---

## `/init-idd`

Initializes IDD Stack configuration for the current repository by detecting language, framework, test runner, and repo size, then writing `.idd.yml`. On every run, including when you cancel, it also makes the repo's `.gitignore` ignore `.idd/cache/`: it creates `.gitignore` when missing and never adds a line twice.

### Input options

| Input | Mode | Behavior |
|---|---|---|
| `/init-idd` | Generate config | Scans the repo, creates `.idd.yml` if missing, and adds `.idd/cache/` to `.gitignore`. |

### Existing config behavior

If `.idd.yml` already exists, the skill asks whether to:

- `overwrite` — replace it with a freshly generated config.
- `merge` — preserve existing values and add missing schema fields.
- `cancel` — stop without changing files.

### Requirements

- Requires `git` only.
- Does not require `gh` or GitHub authentication.

---

## `/issue-creator`

Creates structured, intent-focused GitHub issues. It preserves reporter context and acceptance criteria, but does not inspect code or guess implementation details.

### Input options

| Input | Mode | Behavior |
|---|---|---|
| `/issue-creator <text>` | Create | Creates one new structured issue from a text description. |
| `/issue-creator <N>` | Normalize | Rewrites existing issue #N into the standard template. |
| `/issue-creator <N> --dry-run` | Preview | Shows the normalization preview without applying it. |
| `/issue-creator <N> --force` | Force normalize | Normalizes even when the issue has security-sensitive labels. |
| `/issue-creator … --refresh-model-data` | Refresh cache | Force-refreshes the user-level model-data cache before proceeding (combines with any mode when model suggestion is enabled). |
| `/issue-creator <multi-item text>` | Batch | Extracts multiple issues from one input and creates them sequentially. |
| `/issue-creator <image path> [text]` | Screenshot/image issue | Reads visual context, uploads the image to the repository's `issue-assets` branch, embeds it in the issue body, and creates a structured issue. |
| `/issue-creator … --auto` | Autonomous | Runs non-interactively (combines with any mode): every gate logs a `⚠` and takes its safe default instead of prompting — see `docs/auto-mode.md`. |

### Mode detection

- Numeric argument → normalize that issue.
- Multiple distinct bullets/numbered items/paragraphs → batch mode.
- Otherwise → create one issue.

### Supported image formats

PNG, JPG/JPEG, GIF, WEBP, and SVG, up to 10 MB per image.

### Requirements

- Requires `git` and authenticated `gh`.
- Requires a GitHub remote.

---

## `/plan-to-issues`

Converts a phased plan file — any path, any producer — or a conversation about what to build into labelled GitHub issues under one tracking epic. It is the bulk counterpart of `/issue-creator` and the entry point upstream of the loop: plan → `/plan-to-issues` → `/issue-triage` → `/issue-resolver` (or `/auto-pilot`) → `/issue-pr-review`. No plan file is required.

### Input options

| Input | Mode | Behavior |
|---|---|---|
| `/plan-to-issues` | Create | Resolves the input — plan discovery first, then the conversation, then a requirements document such as `prd.md`, for which it asks once whether to draft issues from it, hand off to `/tasks-generator`, or stop — and creates the epic plus one issue per task. |
| `/plan-to-issues <path.md>` | Create | Uses that plan file. |
| `/plan-to-issues --from-conversation` | Create | Drafts the task list from the conversation, shows it, and files it only after you confirm. |
| `/plan-to-issues --from-conversation --epic <n>` | Resume | Restores the confirmed task list from epic #n and files only the remaining tasks. |
| `/plan-to-issues --dry-run` | Preview | Prints the task table, labels, and plan-map preview. Creates nothing. |
| `/plan-to-issues --phase P0,P1` | Create (filtered) | Files only those phases; the map still lists every phase. |
| `/plan-to-issues sync <epic#>` | Sync | Re-renders the epic's static plan map. Creates no issues. |

### Output

- One **epic** issue: whole-effort acceptance criteria plus a static plan map grouped by phase. Live open/closed status comes from GitHub native sub-issues, not the body.
- One issue per **task**, written by `/issue-creator` in batch mode with `--parent <epic>` (`Part of #<epic>`), labelled `phase:pN`, type, `dim:`, and `priority:`, with `Depends on #N` markers that `/auto-pilot`'s merge gate reads.
- Re-runs are idempotent: an existing epic is reused and only missing tasks are filed. No source file is modified.

### Requirements

- Requires `git`, authenticated `gh`, and a GitHub remote.
- Requires the sibling `issue-creator` skill from the same distribution — it writes every issue body.
- `python3` renders the plan map; without it the skill follows the documented manual procedure.

---

## `/issue-analysis`

Performs deep analysis for one GitHub issue and persists the result to `.idd/analysis-<N>.json`.

### Input options

| Input | Mode | Behavior |
|---|---|---|
| `/issue-analysis <N>` | Full analysis | Fetches issue #N, scans the codebase, identifies root cause, affected areas, options, risk, and complexity, then writes `.idd/analysis-<N>.json`. |
| `/issue-analysis <N> view` | Cached view | Reads `.idd/analysis-<N>.json` and renders the cached report without rescanning or calling GitHub. |
| `/issue-analysis <N> --plan` | Analysis + plan | Runs the full analysis, then posts its recommended option on the issue as a plan comment and adds the `planned` label (removing `plan-approved` first), so `/issue-resolver` can build from it. Normalized issues only; the one form that writes to GitHub. |

### Requirements

- Full analysis requires `git`, authenticated `gh`, and a GitHub remote.
- `view` mode only needs local file access to the cached JSON.

---

## `/issue-triage`

Analyzes the open issue backlog for priority, important/urgent quadrant, dependencies, parallelizable work, stale issues, and already-fixed signals. Results are cached in `.idd/triage.json`.

### Input options

| Input | Mode | Behavior |
|---|---|---|
| `/issue-triage` | Cached view | Shows cached triage immediately. If no cache exists, runs the first full analysis automatically. |
| `/issue-triage update` | Full update | Re-analyzes open issues and overwrites `.idd/triage.json`. |
| `/issue-triage --limit N` | Limited update | Re-analyzes up to N issues and overwrites the cache. |
| `/issue-triage --route [N…]` | Route | Answers six fixed closed questions per issue (default: the open backlog) and prints one JSON verdict line routing it to `agent-ready`, `needs-human`, `needs-info` or `duplicate`. Issue text is untrusted data: text that tries to instruct an AI agent routes to `needs-human`. Never writes `.idd/triage.json`; writes to GitHub only when `triage.route.label` or `triage.route.comment` is `true`. With `triage.route.label`, a `needs-human` or `needs-info` issue also gets an ask comment saying what a maintainer must decide, at most once per reason. |
| `/issue-triage … --auto` | Autonomous | Runs non-interactively (combines with any invocation): the repo-sync gate logs a `⚠` and syncs instead of prompting — see `docs/auto-mode.md`. |

### Default behavior

Viewing is cheap and instant. After showing cached data, the skill checks local git history and report age, then suggests `/issue-triage update` if the cache may be stale.

### Requirements

- Cached view needs local file access.
- Full update requires `git`, authenticated `gh`, and a GitHub remote.

---

## `/issue-resolver`

Resolves one GitHub issue end-to-end and creates an atomic PR.

### Input options

| Input | Mode | Behavior |
|---|---|---|
| `/issue-resolver <N>` | Interactive | Resolves issue #N, asks the user to pick an implementation plan, implements, tests, and opens a PR. |
| `/issue-resolver <N> --auto` | Auto-pilot | Resolves issue #N autonomously with no user prompts. |
| `/issue-resolver <N> --no-run-log` | Modifier | Suppresses the resolver's own `.idd/runs.jsonl` append and returns telemetry to the caller instead. Orthogonal to `--auto`; passed only by `/auto-pilot`, which is the single writer of the run-log line. |
| `/issue-resolver <N> --resume` | Modifier | Resumes a killed run from its durable progress record under the git common dir, after validating it against live git and GitHub state. Every safety gate re-runs, and a stale record means the run starts over. Interactive mode offers to resume whenever a record exists. An `--auto` run without this flag resumes on its own only when the record is its owner's (the same `/auto-pilot` run id, or none for a standalone run) and was last written more than ten minutes ago; otherwise it starts over. |
| `/issue-resolver <N> --no-resume` | Modifier | Never resumes: clears any progress record and runs fresh, with no prompt. Cannot combine with `--resume`. |

### Pipeline summary

1. Preflight and repo sync.
2. Research the issue and current codebase.
3. Synthesize implementation options.
4. Implement selected option with tests.
5. Run QA review/test/build/fix loop.
6. Push branch and create PR.

### Plan and claim

- Step 2 reads the issue's plan comment on every run. A current plan posted by the same login becomes the selected option; an edit to the issue body makes it stale, and the run plans again.
- `resolver.require_plan: true` posts the selected plan on the issue before implementing when none is current. `resolver.plan_approval: human` also stops with *Plan awaiting approval* until a person adds `plan-approved` to the current plan; auto mode skips the issue instead of waiting.
- Once its branch is derived, the resolver claims the issue with the `resolver.claim_label` label (default `agent:working`) and a claim comment, and releases it once the PR exists or the run ends without one. On a claim held by another run it asks `[y/N]`, and auto mode takes the No. `resolver.claim_label: ""` turns the claim off.

### Split and discovered issues

- **Split.** Before a branch, worktree or claim exists, the gate splits every eligible oversized leaf, including a sub-issue whose asserted `Effort` is at or above `resolve.split_at` (`S`, `M`, `L`, `XL` or `never`; default `XL`). A parent normalized in the same run, a low-confidence `Effort`, and an already split parent are excluded. `never` disables creation, not waiting: open or unknown children still block the parent. Each sub-issue ends `Part of #N` and carries the parent's `## Constraints` section and dependencies. The parent keeps its acceptance criteria unchanged, lists the sub-issues under `## Children` and carries `Depends on` each of them. `gi-spinoff.py` reconciles actual child coverage before reusing a child; a partial split or concurrent edit stops delivery without rolling back the parent's body.
- **Discovered issues.** Before delivery, an off-criterion flaky test found in QA is filed and a missing or failed tracking confirmation withholds the clean receipt. First, a small problem the run can fix with little effort is fixed in the same run instead: one that names only a file the change already touches, is not a security or constraints finding, and fits the budget of three attempts per run with a review cycle left to check it. It is named in the PR's Decision Record (*Fixed in loop*) and reported as `fixed in this run`. For each remaining problem the run saw and did not fix (an out-of-scope item, a pre-existing finding or a QA note), the default is no issue. It gets one only when the run states one of four impacts and gives the steps and result that reproduce it: `data-loss`, `exposed-secret`, `wrong-target` (acts on or changes a domain, account, repository or record other than the one asked for) or `broken-workflow` (a documented command or screen fails in ordinary use). Its priority plays no part, and a problem that an open issue already covers is reported under that issue's number. The issue is structured, labelled `discovered` and ends `Discovered in #N` (format: `SPEC.md` §2.2). Two limits keep those follow-ups from cascading: a run that resolves an issue which is itself a discovered issue files nothing further, and an issue and the PR that closes it open at most three issues together; a finding past either is `deferred`. A flaky-test issue needs no impact and always gets filed. Every finding that opens no issue is listed in one line with its reason in the PR's Decision Record (*Unfiled findings*): the default leaves a minor problem there and nowhere else, for a person to file if it matters. What the agent saw in the code stays in the new issue's Reporter Context: a source path, cause or implementation instruction in its description, type fields or criteria is refused. Waived, deferred, withheld, existing and failed rows are reported. Review-only creates nothing.

### Requirements

- Requires `git`, authenticated `gh`, GitHub remote, and push access.

---

## `/issue-pr-review`

Reviews an existing PR end-to-end: pre-pass, review, tests/build, CI, fix loop, and final report. By default, it fixes and repeats until clean; it merges a clean PR only when `review.auto_merge: true` (default `false`), with the method in `review.merge_method` (`squash` by default, or `merge` or `rebase`) — the full rule is *Step 7 → Merge rule* in the skill. Unattended runs (`--auto`, `/auto-pilot`) also need the *Merge floor*: at least one acceptance criterion `pass` and none `unverified` or still marked `(needs review)`, with the criteria check enabled, and on a bug PR the cited regression test re-run red at base and green at head; an interactive run shows the criteria and asks before merging below it. After a merge, or on a PR it finds already merged, it cleans up the local checkout: it deletes the merged local branch, removes its clean worktrees, and switches from the merged branch to the updated base branch. Anything with uncommitted changes, untracked files, or commits the PR never had is kept and reported (an interactive run can delete untracked files after you confirm the list, never in auto mode); on an already-merged PR an interactive run shows the plan and asks first, and `--review-only` only reports.

### Input options

| Input | Mode | Behavior |
|---|---|---|
| `/issue-pr-review <N>` | Interactive fix loop | Reviews PR #N, fixes `action: fix` issues, repeats until clean or stopped, and reports. Merges only when `review.auto_merge: true`. |
| `/issue-pr-review <N> --auto` | Auto-pilot | Reviews, fixes, and waits for CI with no prompts; with `review.auto_merge: true` it merges when clean, then cleans up the local checkout (merged branch, clean worktrees, switch to the updated base). |
| `/issue-pr-review` | Detect PR | Auto-detects the PR for the current branch and runs the default fix loop. |
| `/issue-pr-review --review-only` | Read-only | Runs one review/test/CI pass, reports findings, never fixes, loops, or merges. |
| `/issue-pr-review <N> --resume` | Modifier | Resumes a killed review from its durable progress record. Step 1 and every safety gate re-run live. Combines with `--auto`, `--no-merge` and `--review-only`; a `--review-only` run keeps a separate record that a fix-mode run never adopts, and it still never fixes, pushes or merges. An `--auto` run without this flag follows the resolver's owner-bound default. |
| `/issue-pr-review <N> --no-resume` | Modifier | Never resumes: clears the progress record and reviews fresh. Cannot combine with `--resume`. |
| `/issue-pr-review <M> --revert` | Revert | Reverts merged PR #M through a new PR from a `fix/` branch, never on the base branch, reopens its issue with a comment linking the revert, and logs a `revert_opened` run-log row. Never merges; combines with `--auto` only. |

### Fix-loop stop conditions

The review-fix cycle stops when:

- zero `action: fix` issues remain;
- tests pass;
- CI passes or no CI is configured;
- traceability is not `fail`;
- no acceptance criterion is `fail`;
- the max cycle count is reached (`review.max_cycles`, default `3`);
- the same issue appears in two consecutive cycles;
- a blocking operational error occurs, such as rebase conflict or secret detection.

Medium `action: note` findings and non-blocking `partial` dimensions may remain and are reported. A note or pre-existing finding (a problem on lines the PR does not touch) that names only a file the PR already changes is fixed in the review instead, while a review cycle remains (at most three per run, never a security or constraints finding), and reported as `fixed in this run`. Every other `action: note` or pre-existing finding follows the resolver's rule: no issue by default, and one ending `Discovered in #N`, with `N` the PR, for a reproduced serious impact, within the same two limits (the issues the resolver filed for the PR's issue count too). The summary's `Discovered issues:` block shows each finding as filed, existing, waived, deferred, failed or withheld. A standalone `--review-only` run creates nothing.

### Review-only distinction

Use `--review-only` when you want an audit report but do not want the agent to edit files, commit fixes, push, loop, or merge.

### Risk profile, path overrides and break-glass

The risk tier (`sensitive` or `standard`) that `/issue-resolver` and `/issue-pr-review` compute starts from built-in tables: auth and secret names, CI files, policy and repository-settings files, security config and IDD's own state, dependency manifests, infrastructure, migrations and verification config. A repository can adjust it in the `risk` block of `.idd.yml` (schema: `docs/config-schema.md`). The skills read that block only from the default branch (`gi-sensitive.py --classify --policy-ref origin/<default>`), never from the branch under review, so a PR cannot loosen its own tier. Without the block the tier is unchanged.

- `risk.sensitive_paths` — globs that are always sensitive (`src/billing/**`).
- `risk.standard_paths` — globs whose table match no longer counts (`docs/**/package.json`). This never applies to a CI workflow, a secrets file, a policy file (`CODEOWNERS`, `SECURITY.md`, Dependabot, `.github/settings.yml`, `.github/rulesets/`), security config (`.idd.yml`, the recipe, the state under `.idd/`, the pre-commit and secret-scan config with `.gitleaksignore`) or verification config (test runner, lint, type-check and coverage config such as `conftest.py`, `tsconfig.json` or `codecov.yml`: a change must not pass by weakening the checks that judge it), and never to a security, CVE or vulnerability label. A PR that carries a file under `.idd/` is therefore always `sensitive`; `docs/decisions/sensitive-state-and-repo-settings.md` records why.
- Globs are relative and case-insensitive; `*` matches within one directory and `**` across directories. They are normalised like paths: `./` and repeated `/` are dropped and a trailing `/` means the folder (`src/billing/` is `src/billing/**`). A backslash or `..` in a glob is an error (exit 3), and so is a list over 50 globs, more than 100 globs across all areas, or a glob over 200 characters.
- `risk.profile` — a plain-language `summary` and high-risk `areas` (`name`, `paths`, `why`). The code reviewer sees them as repo-supplied context. Areas affect the tier only when `risk.profile_enforce: true`; until then each match appears under `observed`.
- `risk.break_glass_label` — a PR label for incident fixes. When the PR carries it at verify time, a `sensitive` tier no longer fails the merge floor, unless a reason is one of the protected classes above or a security label. All other gates still run and still gate. The review prints `met@… (break-glass: <label>)`, and the run log records `break_glass: true` once the merge has succeeded. Only a person adds the label: the skills never add it or ask for it. A label containing `security`, `cve` or `vulnerability` is refused, since it would itself keep the tier sensitive.

Every reason in the classifier's output names the `rule` that produced it (`table:auth`, `label`, `risk.sensitive_paths[0]`, `risk.profile.areas[1]`). Table matches removed by `risk.standard_paths` are listed under `relaxed`, and a `standard` tier they produced is reported as `standard via risk.standard_paths[0]`. A default branch whose `.idd.yml` cannot hold a `risk` key is not parsed at all, so the tier is exactly the built-in one. That is the case when, once its full-line comments are set aside (a line whose first character after spaces and tabs is `#` and that holds no quote mark), the file contains no `risk` (case-sensitive) and no backslash escape that could spell a letter or join two lines (a backslash before `x`, `u`, `U` or a line break, or at the end of the file). Any other `.idd.yml` is parsed by `gi-config.py`, including one that mentions `risk` only inside a block-scalar value or a trailing comment: its result then gives no rules, and a parse failure other than exit 3 or 4 leaves the tier unknown (treated as sensitive).

**Replay before enforcing.** Set `risk.profile_enforce: true` only after replaying past PRs. The replay is read-only. `gh pr list --json files` lists at most 100 files per PR, so the recipe compares that list with the PR's `changedFiles` and reads the full list of any longer PR from the paginated REST endpoint. A PR whose list is still short afterwards is named on stderr (`PR 538: replayed on 100 of 354 files`), so its row is never taken as complete:

```bash
gh pr list --state merged --limit 200 --json number,labels,files,changedFiles > merged.json
python3 - merged.json > prs.json <<'PY'
import json, subprocess, sys
prs = []
for p in json.load(open(sys.argv[1])):
    paths = [f["path"] for f in p["files"]]
    if p["changedFiles"] > len(paths):
        url = "repos/{owner}/{repo}/pulls/%d/files?per_page=100" % p["number"]
        out = subprocess.run(["gh", "api", "--paginate", url, "--jq", ".[].filename"],
                             capture_output=True, text=True, check=True).stdout
        paths = out.splitlines()
    if p["changedFiles"] > len(paths):
        print("PR %d: replayed on %d of %d files" % (p["number"], len(paths), p["changedFiles"]), file=sys.stderr)
    prs.append({"pr": p["number"], "labels": [l["name"] for l in p["labels"]], "paths": paths})
json.dump(prs, sys.stdout)
PY
git fetch origin main
python3 references/scripts/gi-sensitive.py --replay --policy-ref origin/main < prs.json
```

It prints one JSON line. For each PR it gives the tier today, with path overrides only (`overrides`), and with the profile enforced as well (`enforced`), plus the rules that changed each tier. Totals count each direction:

```json
{"policy": {"oid": "…", "ref": "origin/main"},
 "prs": [{"pr": 41, "today": "sensitive", "overrides": "standard", "overrides_rules": ["risk.standard_paths[0]"], "enforced": "standard", "enforced_rules": ["risk.standard_paths[0]"]},
         {"pr": 44, "today": "standard", "overrides": "standard", "overrides_rules": [], "enforced": "sensitive", "enforced_rules": ["risk.profile.areas[0]"]}],
 "totals": {"overrides": {"standard→sensitive": 0, "sensitive→standard": 1, "unchanged": 1},
            "enforced": {"standard→sensitive": 1, "sensitive→standard": 1, "unchanged": 0}}}
```

### Requirements

- Requires `git`, authenticated `gh`, a GitHub remote, and access to the PR branch.

---

## `/auto-pilot`

Runs the full IDD loop over the issue backlog: triage, pick, resolve, review, fix, merge, repeat.

### Input options

| Input | Behavior |
|---|---|
| `/auto-pilot` | Triage all open issues, pick the next issue, resolve, review, merge according to config, and continue. When a run on this machine was cut off (its lock's owner is dead and the lock names the recorded run), continues that run as `--resume` would. |
| `/auto-pilot --issues 5,10,12` | Process only issues #5, #10, and #12 in that exact order. Skips backlog triage ordering. |
| `/auto-pilot --limit N` | Process at most N issues, then stop. |
| `/auto-pilot --dry-run` | Run triage and show the execution plan without resolving anything. |
| `/auto-pilot --skip N` | Skip issue #N for this session. |
| `/auto-pilot --resume` | Resume the interrupted run in `.idd/run-state.json` at its recorded phase, and resume the in-flight resolver or reviewer it spawned from that skill's durable progress record. |
| `/auto-pilot --no-resume` | Never resume a cut-off run: take a fresh lock and run id. |
| `/auto-pilot --stats` | Report run outcomes, the post-merge look-back (reverts, reopened issues, follow-up bugs, and the discovered issues per resolved issue with the deepest `Discovered in` chain, per release) and the scorecard (the first-pass review PASS rate from the `first_review` verdict `/auto-pilot` records, review/fix rounds per PR from `qa_cycles`, and tokens per issue) from `.idd/runs.jsonl`, with every metric also broken down per issue label. A metric with no data reads `n/a` with its reason. Read-only: no lock, no run state, no writes. Takes no other flag. |
| `/auto-pilot --asks` | List the open asks assigned to the current user, oldest first, with what each blocks, the question and its options. Read-only: no lock, no run state, no writes. Takes no other flag. |

### Flag combinations

- `--issues` can combine with `--dry-run` and `--skip`.
- `--issues` cannot combine with `--limit` because the explicit issue list is already the limit.
- `--resume` cannot combine with `--dry-run` (a dry run changes nothing), `--fresh` or `--no-resume`.
- `--stats` takes no other flag.
- `--asks` takes no other flag.

Example:

```text
/auto-pilot --issues 5,10,12 --skip 10 --dry-run
```

### Merge behavior

Controlled by `.idd.yml`:

- `autopilot.mode: conservative` — creates/reviews PRs but never auto-merges.
- `autopilot.mode: balanced` — default; merges clean PRs, leaves unresolved PRs open.
- `autopilot.mode: aggressive` — may merge partial PRs only when `autopilot.merge_partial: true` is also set.

`/auto-pilot` creates no issue itself. Individual eligible discoveries are filed by the resolver or reviewer that found them. Only an orchestrator can authorize a grouped review remainder. Critical issues get an ask instead; after a merge answer, a separate filing step requires a matching head and no new blockers. Review-only creates nothing.

The loop does not pause for a decision it may not make alone. A critical issue whose review cycles ran out, or a step that needs an action reserved for a person, gets an **ask** — one comment on the issue with a question and numbered options — and a `route:needs-human` label; the PR stays open and the loop continues. A maintainer answers with `/idd answer N`, and the next run acts on it, removes the label when the answer releases the issue, and records the answer (format: `SPEC.md` §7). Only an account whose write access the run has looked up is believed — for an answer, an ask or a record — a release answer counts only while the issue's title and body are the ones the ask was written for (an edited issue is asked about again), and a merge answer approves one commit: a branch that is only behind its base is brought up to date first (the PR's own changes must stay the approved ones), the commit is reviewed once without a fix, and a merge that does not happen is asked about once more, with its reason. A dependency-blocked PR (`Depends on #N` / `Blocked by #N`) is never merged out of order, but it does not halt the run either: the PR is left open with outcome `blocked_by_dependency` and the loop continues to the next eligible issue. After every merge (clean or partial, sequential or parallel, and for a merged PR found at resume) the loop cleans up the local checkout the same way `/issue-pr-review` does; anything it keeps is listed in the run summary's *Uncertainty* section.

`autopilot.max_open_prs` (integer `0..50`, default `0` = no cap) is checked at the top of every iteration: at or above the cap the loop prints *Open PR cap reached* and stops cleanly with result `LIMIT REACHED`. Issues that `/issue-triage --route` labelled `route:needs-human`, `route:needs-info` or `route:duplicate` (the default `route:` prefix) are skipped like `autopilot.skip_labels`.

`autopilot.graduate_after` (integer `2..20`, default `3`) sets when the Self-Improve step turns your ask answers into one optional proposal. After that many asks in a row about one optional route question (`scope` or `size`) that you answered `release`, each answer recorded on the issue, `/auto-pilot` proposes that you leave the question out of `triage.route.questions`, naming the count, the issues and the asks of that kind still open. A different answer, or another maintainer's, starts the count again. An account not looked up, or a lookup that failed, gives no proposal. An answer not recorded yet, a record that no answer backs, an issue the list cut at 100 comments, and a list as long as its limit each discard every answer up to their time: only newer releases count. No other ask is ever proposed: not `injection`, not a `needs-info` ask, not a critical review, and never an action reserved for a person. The proposal appears only with a user present — never in an unattended, delegated or dry run — and once per new answer. A yes changes no file: you make the edit in `.idd.yml`.

### Requirements

- Requires `git`, authenticated `gh`, GitHub remote, push access, and merge permission.
- Requires the core IDD Stack skills from the same distribution: `issue-triage`, `issue-analysis`, `issue-resolver`, and `issue-pr-review`.

---

## `/idd-doctor` (repo-internal)

Runs a read-only health check for this IDD repository. It does not modify files, comments, issues, or PRs.

`/idd-doctor` is a **repo-internal** skill authored in `src/internal-skills/`. From a clone of this repository, run `./scripts/build.sh` and load the emitted local, gitignored `internal-skills/` package, not the source tree. It is excluded from the public `skills/` and `dist/` distribution surface (per `docs/ARCHITECTURE.md`) and has no external install command.

### Input options

| Input | Mode | Behavior |
|---|---|---|
| `/idd-doctor` | Report-only check | Scans for stale intent-code-boundary claims, forbidden issue-template fields, missing `autopilot.mode`, and unsafe merge defaults. |

### Checks

| Check | Result type |
|---|---|
| Stale skill claims in issue-creator docs | `FAIL` on drift |
| Forbidden issue-template fields | `FAIL` on forbidden fields |
| Missing `autopilot.mode` when `.idd.yml` exists | `FAIL` |
| Repository allows the configured `review.merge_method` | `WARN` when the repo does not allow it, it is `rebase` (tracker-only), or a hand merge would drop the PR body (`review.auto_merge` off and a message source other than `PR_BODY`); skipped (`○`) when `gh` is absent or unauthenticated |

After the four gating checks, the doctor prints one **informational, non-gating** section — a *run-log summary* over the last N runs (default 50) recorded in `.idd/runs.jsonl`. It reports resolve rate, median QA cycles, and common skip reasons, and never affects the PASS/WARN/FAIL result. When no runs are recorded, it degrades gracefully to a single `○` line.

### Requirements

- Requires `git`.
- `gh` is optional; without it, the merge-strategy check is skipped with an informational note.

---

## Choosing the right skill

| Goal | Use |
|---|---|
| First-time setup | `/init-idd` |
| Turn a bug report or feature request into a structured issue | `/issue-creator <text>` |
| Normalize an existing issue | `/issue-creator <N>` |
| File a phased plan or a conversation as an epic plus issues | `/plan-to-issues` or `/plan-to-issues <path.md>` |
| Understand one issue before implementing | `/issue-analysis <N>` |
| Agree a plan on the issue before any code is written | `/issue-analysis <N> --plan` |
| Decide what to work on next | `/issue-triage` or `/issue-triage update` |
| Sort issues into ready for an agent, needs a person, needs info, or duplicate | `/issue-triage --route` |
| Implement one issue | `/issue-resolver <N>` |
| Review and clean up an existing PR | `/issue-pr-review <PR_NUMBER>` |
| Audit a PR without edits | `/issue-pr-review <PR_NUMBER> --review-only` |
| Undo a merged PR | `/issue-pr-review <PR_NUMBER> --revert` |
| Process the backlog autonomously | `/auto-pilot` |
| Check IDD repo health | `/idd-doctor` |
