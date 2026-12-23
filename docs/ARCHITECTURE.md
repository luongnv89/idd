# Architecture

## Overview

IDD Stack is a **prompt-first** project. Almost all of it is prose: each skill is a self-contained Claude Code skill (`SKILL.md` + `references/` + `templates/`) that instructs an AI agent how to perform a task. The exception is `src/shared/scripts/` — small, stdlib-only Python helpers the skills shell out to when determinism beats prose (`src/shared/scripts/gi-config.py:3`).

The only external dependency for GitHub interaction is the GitHub CLI (`gh`).

## System Design

Nine user-invoked skills: `/issue-creator`, `/plan-to-issues` (plan → epic, batches via `/issue-creator`), `/issue-analysis N`, `/issue-triage`, `/issue-resolver N`,
`/issue-pr-review`, `/idd-doctor` (read-only), `/init-idd` (writes `.idd.yml`) and `/auto-pilot`, which loops triage → resolve → review → merge.

## Skill Anatomy

Authored skill sources live under `src/skills/`. The build publishes each
public skill as a complete, flat, installable package under top-level `skills/`
for repo-root installers such as `asm install https://github.com/luongnv89/idd`.
The same `skills/` tree is what the Claude Code plugin ships: `skills/` is the
plugin root (the build emits `skills/.claude-plugin/plugin.json` from
`src/plugin/plugin.json`), and the repo root is the marketplace
(`.claude-plugin/marketplace.json`), whose `git-subdir` source fetches only
`skills/` at the release tag. `claude plugin install idd@idd` therefore installs
the tagged release's `skills/` and nothing else from the repo, with no second
copy (issues #469, #492).
The same packages are also buildable into `dist/skills/` for CI testing and
release packaging, but `dist/` is no longer committed.

```
src/skills/<skill-name>/              # authored source of truth
├── SKILL.source.md     # Skill definition — the "source code"
├── references/
│   └── error-messages.md   # Standardized error messages
└── templates/          # (optional) Issue templates

skills/<skill-name>/                  # generated install package (committed)
├── SKILL.md
├── references/
│   ├── agents/         # duplicated bundled subagents used by this skill
│   ├── docs/           # duplicated runtime docs used by this skill
│   └── ...
└── templates/          # (optional)
```

**Decision #434 — build internal skills locally, never distribute them.**
Authored internal skills live in `src/internal-skills/` (e.g., `idd-doctor`).
The existing closure and flattened emitter produce real, self-contained packages
under repo-root `internal-skills/<name>/`, with `SKILL.md` and bundled dependencies.
This output is gitignored and excluded from public `skills/`, all of `dist/`,
plugin payloads/manifests, and supported public installs. `build.sh` stages
internal packages in system temporary storage outside `dist/`, verifies both
inventories before promoting either canonical tree, and discards the internal
stage on custom `--out` or `--no-promote-skills` builds. No source-only invocation
is supported: rebuild and load the emitted internal package. This chooses
Option 2; the source-only conditional acceptance criterion is not applicable.

The Python driver supports explicit `--internal-out` for independent inspection;
its default emits canonical `internal-skills/` only with canonical `dist/` and
root mirroring enabled. Custom output/no-root builds otherwise skip it. Unsafe
internal destinations overlapping source, public skills or distribution roots
(in either direction, resolving symlinks) fail before output cleanup. Inside
an authored checkout only the designated `internal-skills/` output is allowed;
retained inspection copies belong outside the checkout, never in `scripts/`,
`docs/`, `tests/` or Git metadata. The driver's own source and public trees
remain protected even when a different `--src` is selected.

Per issue #81, all documentation lives in a single top-level `docs/` tree: runtime docs (consumed by skills via the `docs/X.md` token; bundled into each skill's `references/docs/` by the build) and human-only project docs (architecture, changelog, development guide) coexist there.

### SKILL.md

The skill definition file. Contains:
1. **Frontmatter, steps, guards, output format** — name/description/triggers, sequential steps, pre-execution guards, terminal output per DESIGN.md
2. **Self-Improve** — the closing `## Self-Improve` section, after the final workflow step and before any appendix material: an optional, propose-only edit that fits the skill to the user, applied only on the user's explicit approval. The section holds a short pointer and the skill's own three examples; the rules live once in `src/shared/references/self-improve.md` and ship as `references/self-improve.md`, which a run opens only when a user is present to approve

### references/error-messages.md

Every skill has its own error messages file. Every `✗` block carries a `To fix:` line; `Docs:` is optional (`docs/terminal-style.md` → *Error Format*):
```
✗ What went wrong
  To fix:  <actionable command>
  Docs:    <url>
```

### templates/

Two skills ship a `templates/` directory. `issue-creator` holds the Markdown templates for bug, feature, and improvement issues, each with the `<!-- idd:normalized v1 -->` marker, plus `model-data.json`, the model-suggestion snapshot. `init-idd` holds `idd-template.yml`, the template it renders `.idd.yml` from.

## Data Flow

### Issue Creation

User input (text/screenshot) → type classification (bug/feature/improvement) → template fill (acceptance criteria) → `gh issue create --json ...`.

### Issue Resolution

`gh issue view N --json ...` → auto-normalize if not normalized (structure only) → branch `type/N-description` → research (scan codebase, trace deps) →
plan (local only, never posted) → execute (code + tests, atomic commits) → verify (run test suite) → `gh pr create` (`Closes #N`).

## Persistent State

Skills read `.idd.yml` once at start and write persistent state under `.idd/`: `triage.json`, `analysis-N.json`, `runs.jsonl`, `run-state.json` and `cache/`.

The `.idd/` directory stores persistent state generated by skills (`docs/config-schema.md:582-587`):

| File | Written by | Purpose |
|------|-----------|---------|
| `triage.json` | `/issue-triage` | Cached triage analysis — priorities, dependencies, execution order |
| `analysis-<N>.json` | `/issue-analysis` | Deep analysis of issue #N — affected files, root cause, implementation options, risk, `git_state`, `decision_record` |
| `runs.jsonl` | `/issue-resolver`, `/auto-pilot`, `/issue-pr-review` (`--revert` only) | Append-only run log, one line per processed issue (`src/shared/scripts/gi-runlog.py:2`). The optional `agent_overrides` field (`applied` / `partial` / `fallback`, omitted when no override is configured) records whether the per-role `agents.*` overrides reached the run's spawns; `/idd-doctor` summarises the counts read-only. The optional `phases` object carries seconds per pipeline step, from which `idd-lint stats` and `/idd-doctor` name the slowest phase. The optional `verification` field (`full` / `partial` / `disabled`) records what the run actually verified. The optional cost fields `tokens`, `agents`, `model`, `effort` and `skill_version` (#562) record what the run cost and what produced it; `tokens` and `agents` equal the run-stats footer's values and are omitted when it printed none, and `docs/release-costs.md` records the median per flow for each release |
| `run-state.json` | `/auto-pilot`; `/issue-resolver` (`borrowed_skills` only) | Resumable run state (`src/shared/scripts/gi-state.py:4`) |
| `run.lock` | `/auto-pilot` | Exclusive run lock (`src/shared/scripts/gi-state.py:4`) |
| `last-run-report.md` | `/auto-pilot` | Persisted final-run report (`src/shared/scripts/gi-state.py:4`) |

Three machine-local stores live under the git common dir instead, so every worktree of one clone shares them and no branch can commit them: `idd/receipts/` holds the revision receipts behind a QA handoff (`src/shared/scripts/gi-receipt.py:2`), and `idd/progress/<skill>-<N>.json` holds one progress record per in-flight `/issue-resolver` or `/issue-pr-review` run (a `--review-only` review keeps `issue-pr-review-<N>.review-only.json`), so a killed session can resume; each record is cleared at its run's terminal outcome (`src/shared/scripts/gi-progress.py:2`); and `idd/stage/` holds the stage files of an unfinished `/issue-analysis` (`analysis-<N>.json`), `/issue-triage` (`triage.json`), `/plan-to-issues` (`plan-draft.json`) or `/issue-creator` (`create-<key>.json`, `normalize-<N>.json`) run, written by the skill itself and removed at the point that skill names (`src/shared/references/stage-file.md`).

### Analysis Artifacts and Durable Memory

2. **Merge commit body** — IDD's merge passes the PR body as the body of the squash or merge commit (`review.merge_method`, default `squash`), so it lands verbatim in `git log -p` under any repo setting and a reviewer can answer "why does this change exist?" without ever opening GitHub. A `rebase` merge leaves no such commit, and a merge made by hand depends on the repo's message source (issue #295), which is why `/issue-pr-review` judges the repo against the configured method rather than assuming it.

`/issue-pr-review` enforces this dual-write rule via presence-only and per-criterion verification gates (issues #35 and #36). See [`idd-methodology.md`](idd-methodology.md) for the full rationale.

## Configuration

`.idd.yml` is loaded once at skill start. The full schema is documented in [`config-schema.md`](config-schema.md).

## Shared References

Some infrastructure procedures are shared across multiple skills as reference documents rather than code. Each skill includes the relevant reference and follows its instructions. This preserves skill isolation — there are no cross-skill imports, just shared documentation.

| Reference | Location | Used by |
|-----------|----------|---------|
| GitHub Projects sync | `docs/github-projects-sync.md` | issue-creator, issue-resolver, issue-triage |
| Naming conventions | `docs/naming-conventions.md` | issue-creator, issue-resolver, issue-pr-review, auto-pilot |
| IDD methodology + analysis-artifact rule | `docs/idd-methodology.md` | every public skill except plan-to-issues |
| Configuration schema | `docs/config-schema.md` | all eight public skills (each gets an excerpt of the sections it names; init-idd gets the whole file) |
| Run-log schema (`.idd/runs.jsonl`) | `docs/run-log-schema.md` | issue-resolver, auto-pilot, idd-doctor |

### GitHub Projects Sync

A shared utility reference that skills invoke to update issue status on a repo's GitHub Project board. It wraps the GitHub Projects v2 GraphQL API (`gh api graphql`) to discover linked projects, add issues, and update status fields (Todo, In Progress, Done). Controlled by the `projects` section in `.idd.yml`. Gracefully degrades when no project board exists or the API fails — skills continue without blocking. See `docs/github-projects-sync.md` for the full procedure reference.

## Shared references

A reference file that more than one skill needs unchanged is authored once under `src/shared/references/` (issue #560). The build copies it byte-identical to `references/<name>.md` in each skill whose authored files cite that path: no banner, no rewrite, and no closure walk. `SHARED_REFERENCE_CITE_RE` in `scripts/build/common.py` is the whole discovery rule, so `shared/references/x.md` and `references/docs/x.md` never match. The build aborts when a shared reference carries a rewritable token, breaks the flat lowercase-hyphen `.md` naming, or collides with a file a skill authors under the same name. Every skill ships `run-stats.md` (the run-cost footer contract) and `self-improve.md` (the rules behind each `## Self-Improve` section); issue-resolver and issue-pr-review also ship `practice-packs.md` (how the practice checklists are selected), the eight `practice-*.md` checklists and `discovered-issues.md` (when a finding the run leaves unfixed is only listed, and when it is filed as its own issue). issue-analysis, issue-triage, issue-creator and plan-to-issues ship `resume-cut-off.md` (the cut-off resume contract and its two output blocks) and `stage-file.md` (the stage-file contract).

## Scripts Pipeline

A handful of jobs are worse as prose than as code: restating the same config defaults in six skills, hand-normalizing a telemetry record, re-deriving a regex for dependency markers. Issue #251 gave those jobs a home. Shared scripts are a **third closure kind** in `scripts/build.py`, alongside shared agents and runtime docs, and they travel through the build the same way.

| Script | Job | Bundled into |
|--------|-----|--------------|
| `gi-config.py` | Merge documented defaults with `.idd.yml` into one JSON line (`src/shared/scripts/gi-config.py:3`) | auto-pilot, issue-analysis, issue-creator, issue-pr-review, issue-resolver, issue-triage, plan-to-issues |
| `gi-runlog.py` | Validate, normalize, and append (or `--echo`) one `.idd/runs.jsonl` record (`src/shared/scripts/gi-runlog.py:2`) | issue-resolver, auto-pilot |
| `gi-deps.py` | Extract local dependency issue numbers from an issue body, ignoring cross-repo refs (`src/shared/scripts/gi-deps.py:2`) | auto-pilot |
| `gi-secscan.py` | Apply the five pre-commit security rules to a path set and print one JSON verdict (`clean`/`warn`/`block`) (`src/shared/scripts/gi-secscan.py:2`) | issue-pr-review, issue-resolver |
| `gi-ci-wait.py` | Poll a PR's CI checks to a settled verdict inside one invocation (`src/shared/scripts/gi-ci-wait.py:2`) | auto-pilot, issue-pr-review |
| `gi-issue.py` | Serve repeat `gh issue view` reads from a TTL cache keyed by issue *and* field set (`src/shared/scripts/gi-issue.py:2`) | auto-pilot, issue-analysis, issue-creator, issue-pr-review, issue-resolver |
| `gi-backlog.py` | Serve the open-issue list from one TTL snapshot shared by triage and the duplicate scorer; stale or corrupt snapshots refetch, and every skill that creates an issue invalidates it (`src/shared/scripts/gi-backlog.py:3`) | issue-creator, issue-pr-review, issue-resolver, issue-triage |
| `gi-branch.py` | Derive a branch name from an issue number, title, and type, and self-check it against the branch grammar (`src/shared/scripts/gi-branch.py:2`) | issue-resolver, auto-pilot |
| `gi-dup-score.py` | Score proposed issues against the open backlog (`src/shared/scripts/gi-dup-score.py:3`) | issue-creator |
| `gi-gh.py` | Shared subprocess boundary for GitHub CLI calls (`src/shared/scripts/gi-gh.py:2`) | issue-analysis, issue-creator, issue-pr-review, issue-resolver, issue-triage, auto-pilot |
| `gi-model-cache.py` | Locate, seed, and age the user-level model-suggestion cache (`src/shared/scripts/gi-model-cache.py:2`) | issue-creator |
| `gi-ratelimit.py` | Rate-limit verdict, chunked pause, backoff, and runtime budget (`src/shared/scripts/gi-ratelimit.py:2`) | auto-pilot |
| `gi-stack-detect.py` | Detect repo language, framework, test runner, and size (`src/shared/scripts/gi-stack-detect.py:2`) | init-idd |
| `gi-state.py` | `/auto-pilot` resumable run state, run lock, and final report (`src/shared/scripts/gi-state.py:2`) | auto-pilot, issue-resolver |
| `gi-triage-graph.py` | Triage execution order, status, staleness, priority, and important/urgent quadrant (`src/shared/scripts/gi-triage-graph.py:2`) | auto-pilot, issue-triage |
| `gi-plan-map.py` | Render `/plan-to-issues`' static epic plan map: reads the render JSON on stdin, writes the sentinel-bounded plan-map markdown on stdout; exits `0` ok, `2` usage, `3` invalid input (`src/shared/scripts/gi-plan-map.py:2`) | plan-to-issues |
| `gi-receipt.py` | Write (resolver) or verify (reviewer) the revision receipt that backs a QA handoff marker, stored under the git common dir; exits `0` answered, `2` usage, `3` invalid input, `4` cannot complete (`src/shared/scripts/gi-receipt.py:2`) | issue-pr-review, issue-resolver |
| `gi-sensitive.py` | One risk tier and the sensitive-change gate: `--classify` labels + planned paths + an optional `<base>...<head>` diff range → `sensitive` and `tier` (`sensitive`/`standard`), plus `observed`, always present and empty because no class is report-only (`verification-config`, test-runner, lint, type-check and coverage config, is sensitive), `--adjudicate` the probe/challenge ledger → `proceed`/`replan`/`stop`; exits `0` answered, `2` usage, `3` invalid input, `4` cannot complete (`src/shared/scripts/gi-sensitive.py:2`) | issue-resolver (Step 2 gate, Deliver-time risk tier), issue-pr-review (Depth gate, Merge floor) |
| `gi-premise.py` | Step 4 premise reset: QA premise ledger → whether the next fix is blocked; exits `0` answered, `2` usage, `3` invalid input, `4` cannot complete (`src/shared/scripts/gi-premise.py:2`) | issue-resolver |
| `gi-sketch.py` | Step 2 design sketches: per-caller static-check results → whether the designs are structurally distinct, which reject every invalid transition, and `proceed`/`switch`/`unproven`; exits `0` answered, `2` usage, `3` invalid input, `4` cannot complete (`src/shared/scripts/gi-sketch.py:2`) | issue-resolver |
| `gi-recipe.py` | Step 4 verification recipe: reads `.idd-recipe.json` from the base ref only, launches an owned app instance in its own process group, drives the capabilities mapped to the changed files, keeps evidence under `<git common dir>/idd/evidence/`, tears down only the owned group; exits `0` answered, `2` usage, `3` invalid recipe, `4` cannot complete (`src/shared/scripts/gi-recipe.py:2`) | issue-pr-review, issue-resolver |
| `gi-progress.py` | Durable progress record per resolver or reviewer run, so a killed session can resume: `--start`/`--write` a closed patch (stdin) at every step boundary and before every effect, `--read` it with a live git binding verdict, `--list`, `--clear`; stored under the git common dir, never satisfies a gate; exits `0` answered, `2` usage, `3` invalid patch, `4` cannot complete (`src/shared/scripts/gi-progress.py:2`) | auto-pilot, issue-pr-review, issue-resolver |
| `gi-criteria.py` | Step 3 criteria evidence: the isolated judge's verdicts → per-criterion rows and counts, a `pass` without a test green at head or a command and its observed output downgraded to `unverified`; exits `0` answered, `2` usage, `3` invalid input, `4` cannot complete (`src/shared/scripts/gi-criteria.py:2`) | issue-pr-review |
| `gi-postmerge.py` | Post-merge cleanup: for a PR that reads `MERGED`, prunes, removes clean worktrees on its branch (forced only for a user-confirmed `--remove-worktree` holding untracked/ignored files only), switches the main checkout off the merged branch to the fast-forwarded base (stash-first), and deletes the local branch only when its tip is the merged head; exits `0` answered (`ok`/`problems`), `2` usage, `3` invalid `--pr`, `4` cannot complete (`src/shared/scripts/gi-postmerge.py:3`) | auto-pilot, issue-pr-review |
| `gi-ready.py` | Judge whether an issue is ready for an unattended resolve: an `Acceptance Criteria` heading with at least one item, and no `(needs review)` marker on the type or a criterion (`src/shared/scripts/gi-ready.py:2`) | auto-pilot, issue-analysis, issue-resolver, issue-triage |
| `gi-plan.py` | Render and read the plan and claim comments of the plan-and-claim protocol: a plan's freshness against the issue body hash, its approval, and a claim's owner (`src/shared/scripts/gi-plan.py:2`) | issue-analysis, issue-pr-review, issue-resolver |
| `gi-route.py` | Route mode's closed questions, their options and the routing table: answers → `agent-ready`/`needs-human`/`needs-info`/`duplicate`. Also the ask protocol (SPEC §7): renders an ask at most once per reason, reads the answer and every marker only from an account whose write access the caller looked up (`--perm`), ties a merge answer to one head commit and a release to the SHA-256 digest of the title and body, asks once per commit and refusal, renders the record. Judge mode never receives issue text; the ask modes print validated tokens only (`src/shared/scripts/gi-route.py:2`) | auto-pilot, issue-triage |
| `gi-stats.py` | `/auto-pilot --stats`: run outcomes, the post-merge look-back (with the discovered issues per resolved issue and the deepest `Discovered in` chain) and the scorecard (first-pass PASS rate, review/fix rounds, tokens per issue), each also per label, from `.idd/runs.jsonl`, one `git log` walk and the two look-back pages; never fetches (`src/shared/scripts/gi-stats.py:3`) | auto-pilot |
| `gi-spinoff.py` | Spin-off issues, from JSON on stdin. `inloop`: for each finding, fix it in this run or pass it on to `discovered`, by the little-effort boundary (one place or one file the branch already changes, not security or constraints, one attempt per finding, at most three per run, a review cycle left); `discovered`: for each finding a run leaves unfixed, a create / already-filed / waived / deferred verdict against the issues already filed, and the conforming body of each new issue, ending `Discovered in #N`; a finding is waived unless it states one of four impacts and its reproduction, is `existing` when an open issue it names covers it, and two limits bound the cascade (a run on an issue that is itself discovered files nothing further; an issue and the PR that closes it open at most three issues); `open`: the listing's open issues, one line each. `split gate`: split / skip / blocked for an issue at or above `resolve.split_at`; `split plan`: the sub-issue bodies, each ending `Part of #N`, with every parent criterion claimed; `split bind`: the parent body with its `## Children` checklist and `Depends on` line; `split verify`: bound / mismatch for the parent as re-read, its acceptance criteria byte for byte; exits `0` answered, `2` usage, `3` invalid input, `4` cannot complete (`src/shared/scripts/gi-spinoff.py:2`) | issue-pr-review, issue-resolver |

**Closure kind.** `SHARED_SCRIPT_RE` matches the bare token `shared/scripts/<name>.py` in a skill's own files (and in any runtime doc reachable from them). The matched name resolves against `src/shared/scripts/`; the file is copied with `shutil.copy2` so the committed `0755` mode survives into the install package. Scripts are **leaves** — the build never scans a `.py` body for further references, so a comment can't drag a document into a bundle. Discovery is regex plus filesystem, which means adding a script needs no `build.py` change. The token is directory-scoped (`shared/scripts/`, not a bare `scripts/`) because a bare form collides with the prose mentions of this repo's own `scripts/` directory that already sit inside the closure read set.

Because agent prompts render absolute URLs, a script reached **only** through a shared agent is validated but never bundled — a bundled copy would be unreferenceable weight. An agent that needs a script receives its path as a spawn variable bound by the orchestrating skill, mirroring `{security_convention}`.

**Exit-code vocabulary.** Shared across every script: `0` ok · `2` usage error · `3` invalid input, caller should stop · `4` cannot complete, caller should degrade. Code `1` is reserved for a script-specific *verdict* — an answer, not a failure. `gi-secscan.py` is the only user: `1` means a real secret was found and the commit must stop. Because the default reading of a non-zero exit is "degrade", a script claiming `1` must say so in its docstring and at every call site — degrading past a block would invert the one check the gate exists for.

**Fatal vs. degrade.** The two failure modes are deliberately not the same:

- **File absent from the bundle → fatal.** Each skill's *Bundled dependency precheck* list names every script it ships, and the build fails in both directions if that list and the real bundle disagree. A missing file therefore means a broken or partial install, not a normal condition — the skill stops with `✗ Missing bundled dependency`.
- **Runtime failure → degrade.** No `python3`, a non-zero exit other than 3, or unparsable stdout is an environment problem. The skill prints a `⚠` line and follows the prose procedure it keeps beside every invocation — the inline defaults table for `gi-config`, the `mkdir -p` + append for `gi-runlog`, the hand-applied strip/capture steps for `gi-deps`, the Primary Pattern for `gi-secscan`, the manual `gh pr checks` loop for `gi-ci-wait`, a plain `gh issue view` for `gi-issue`, the six derivation steps for `gi-branch`. Exit 3 is the exception: it reports invalid *user* input (a malformed `.idd.yml`, a malformed record), so the skill stops rather than degrading — as does `gi-secscan`'s verdict code 1.

Every script is stdlib-only and answers `--help` with exit 0, so a skill can probe for a working interpreter before committing to the fast path.

## Design Principles

1. **Skills are isolated** — no cross-skill imports or shared state (shared references are documentation, not code)
2. **`gh` CLI is the only interface** — all GitHub interaction via `gh --json` and `gh api graphql`
3. **Static sequential output** — each step prints a new line, no terminal animation
4. **Agent-agnostic** — structured issues are plain GitHub Markdown, consumable by any tool
5. **Lean issues** — issues capture human intent only; codebase analysis is performed by consumer skills (resolver, triage, analysis) at execution time against current code
6. **Durable memory in git** — every resolution dual-writes its Decision Record and AC verification into both the PR body and (via the commit IDD's merge writes — see *Analysis Artifacts and Durable Memory*, item 2) the commit body, so `git log -p` is a self-contained project history independent of `.idd/` files
7. **Balanced by default** — `/auto-pilot` auto-merges clean PRs (review passed); PRs with unresolved issues stay open. The reviewer (`/issue-pr-review`) files a discovery, ending `Discovered in #N`, only for a reproduced serious impact and within the limits of `gi-spinoff.py discovered`, and lists every other one with its reason; `/auto-pilot` creates no issue itself. Only an orchestrator can authorize a grouped review remainder. Critical issues get an ask instead; after a merge answer, a separate filing step requires a matching head and no new blockers. Review-only writes nothing. Users can opt into `conservative` (never merge) or `aggressive` modes. A critical-labeled issue with a partial fix never merges on its own: `/auto-pilot` writes an ask on the issue, leaves the PR open and continues
