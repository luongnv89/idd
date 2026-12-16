<!-- Generated from /docs/config-schema.md. Do not edit. Edit source and run ./scripts/build.sh. -->
# `.idd.yml` Configuration Schema

> **Per-skill excerpt (generated).** Only the configuration sections this skill reads are reproduced here: `agents`, `compaction`, `issue`, `platform`, `projects`, `resolve`, `resolver`, `risk`, `security`, `triage`. The complete schema — every section and the full defaults table — is at [config-schema.md](https://github.com/luongnv89/idd/blob/main/docs/config-schema.md).

IDD Stack works with zero configuration — every setting has a default. With no `.idd.yml`, the first-run hint is shown:

```
○ First run — using default config. Run /init-idd to customize.
```

Place `.idd.yml` at the repo root to customize behavior.

### Config Loading Flow

Loaded **once** at skill start. Valid file → use it. Invalid → stop with the
line-numbered *Validation* errors. Absent → defaults + first-run hint above.
`.idd.yml` is config; `.idd/` is runtime state; built-ins are fallback.

## Core Fields

Everyday knobs: `platform`, `issue.auto_normalize`, `resolve.branch_prefix`, `resolve.auto_test`, `resolve.test_timeout`, `triage.stale_threshold_days`, `autopilot.mode`, `autopilot.review_cycles`, `autopilot.skip_labels`, `review.require_acceptance_criteria_check`. Below is the advanced reference.

## Full Schema (advanced reference)

```yaml
# Tracker platform driver
# Type: string
# Values: "github" — the only implemented driver (see references/docs/platform-github.md);
#         a new driver becomes valid here once its docs/platform-<name>.md exists
# Default: "github"
platform: github

# Issue creation and normalization settings
issue:
  # Auto-normalize issues (structure-only, no codebase scan) in /issue-resolver before resolution
  # Type: boolean
  # Default: true
  auto_normalize: true

  # Issue template source
  # Type: string
  # Values: "default" | path to custom template directory
  # Default: "default"
  # When "default", uses built-in templates (bug.md, feature.md, improvement.md)
  # When a path, looks for bug.md, feature.md, improvement.md in that directory
  template: default

  # Auto-suggest labels based on issue content and type
  # Type: boolean
  # Default: true
  labels_auto_suggest: true

  # Post a comment when normalizing an issue
  # Type: boolean
  # Default: true
  normalize_comment: true

# Resolution pipeline settings
resolve:
  # Approval gate for the plan phase
  # Type: string
  # Values: "auto" | "comment-and-wait"
  # Default: "auto"
  # "auto": proceed immediately after planning
  # "comment-and-wait": show plan and wait for user approval
  # Note: with resolve.adaptive_effort: true (default), a light-profile (trivial
  #   XS/S) issue proceeds on a direct minimal plan without the option prompt —
  #   it produces no 3-option comparison to wait on. Set adaptive_effort: false
  #   to force the approval wait on every issue regardless of complexity.
  approval_gate: auto

  # Branch naming prefix
  # Type: string
  # Default: "auto"
  # "auto" uses type-based prefixes: fix/, feat/, refactor/, docs/, test/, chore/
  # Branch format: {type}/{issue_number}-{short-description}
  # Examples: fix/42-mobile-auth-redirect, feat/15-add-dark-mode
  # Set a custom string (e.g., "issue-") to override type-based naming: lowercase
  # letters and digits joined by single - or /, optionally ending in one
  branch_prefix: "auto"

  # Run tests before creating PR
  # Type: boolean
  # Default: true
  auto_test: true

  # Abort verify phase after N seconds
  # Type: integer
  # Default: 300 (5 minutes)
  # Minimum: 30
  # Maximum: 3600
  test_timeout: 300

  # (Removed) pr_auto_link — deprecated. SPEC §5.1 requires the PR body to open with
  # `Closes #N`; issue-resolver always includes that line unconditionally.

  # Warn if resolve produces more than N commits
  # Type: integer
  # Default: 10
  # Minimum: 1
  max_commits: 10

  # Max QA review-fix cycles during resolve Step 4
  # Type: integer
  # Default: 5
  # Minimum: 1
  # Maximum: 10
  qa_max_cycles: 5

  # Scale the resolve pipeline to each issue's complexity (adaptive effort).
  # Type: boolean
  # Default: true
  # When true, trivial issues (pre-work Effort band XS/S, asserted) take a
  # lighter, faster, lower-token path: a lighter Research step (the
  # already-resolved safety check still runs), the 3-option synthesis in Plan is
  # skipped for a direct minimal plan, the propose-relevant-skills sub-step is
  # skipped, and QA is capped at 1 cycle. The Decision Record and Acceptance
  # Criteria Verification table are always emitted regardless. Complex or
  # ambiguous issues (M/L/XL, low-confidence, or no band) keep the full pipeline.
  # When false, every issue gets the full pipeline — the profile is
  # pinned to "full". The chosen profile is surfaced on the [0/5] tracker line
  # and in the run log's `profile` field. See
  # https://github.com/luongnv89/idd/blob/main/docs/agent-model-effort.md
  # (Complexity → pipeline profile).
  adaptive_effort: true

  # Split an issue of this asserted Effort or larger into sub-issues:
  # S | M | L | XL | never (off). Any other value is invalid config: stop.
  split_at: XL

  # Borrow catalogued-but-not-installed skills for one task.
  # Type: boolean. Default: false (installed-only). true installs selected
  # missing skills, records {name, origin} in run-state, uninstalls only
  # origin: borrowed; auto never installs unless this key is true.
  borrow_skills: false

  # UI/UX review settings (Step 4 — QA)
  # Code-level UI review is auto-detected per issue and always runs when UI
  # work is present; it needs no flag and runs in any environment (including
  # headless servers with no display). Only the optional browser (screenshot)
  # review is gated here.
  ui_review:
    # Browser (screenshot) review mode
    # Type: string enum
    # Values: "false" (never) | "ask" (prompt interactive, skip in auto) | "true" (always attempt)
    # Default: "ask"
    # Note: when enabled it still skips (fail-soft to code-only) if no app is
    #       running/reachable or capture is unsafe — it never blocks code review.
    browser_review: "ask"

# Visible issue-side protocol of /issue-resolver: a plan comment before code and
# a claim label while it works. `resolve.approval_gate` is a local prompt that
# posts nothing; these keys write to the issue. Protocol:
# https://github.com/luongnv89/idd/blob/main/docs/plan-and-claim.md
resolver:
  # Require a current plan comment before implementing; the resolver posts one
  # when none is current. Type: boolean. Default: false
  require_plan: false
  # Who approves a posted plan. Values: "auto" (no wait) | "human" (the
  # `plan-approved` label on a current plan). Type: string. Default: "auto"
  plan_approval: auto
  # Label that claims an issue while a resolver works on it; "" turns the claim
  # off. Must be "" or fullmatch [A-Za-z0-9][A-Za-z0-9._:-]{0,49}.
  # Type: string. Default: "agent:working"
  claim_label: "agent:working"

# Triage settings
triage:
  # Flag issues with no activity beyond this threshold (days)
  # Type: integer
  # Default: 14
  # Minimum: 1
  stale_threshold_days: 14

  # Suggest priorities and quadrants from labels, type, age, and dependencies
  # Type: boolean
  # Default: true
  auto_priority: true

  # Include recently closed issues in triage analysis
  # Type: boolean
  # Default: false
  include_closed: false

  # Max seconds to scan codebase per issue for file dependencies
  # Type: integer
  # Default: 30
  # Minimum: 5
  # Maximum: 300
  scan_timeout_per_issue: 30

  # Route mode (/issue-triage --route); both writes are opt-in
  route:
    # One comment rendered from the answers. Type: boolean. Default: false
    comment: false
    # Add the route label (add-only). Type: boolean. Default: false
    label: false
    # Route label prefix. Type: string. Default: "route:"
    label_prefix: "route:"
    # Questions; injection, clarity, criteria always asked.
    # Type: array of strings. Default: all six
    questions:
      - scope
      - clarity
      - criteria
      - duplicate
      - size
      - injection

# GitHub Projects board sync
# See https://github.com/luongnv89/idd/blob/main/docs/github-projects-sync.md
projects:
  # Type: boolean. Default: false. When false, sync is silently skipped.
  sync_enabled: false
  # Type: integer or null. Default: null (first linked project).
  project_number: null
  # Type: string. Default: "Status". Must match the board field (case-sensitive).
  status_field: "Status"
  # Internal key → board option name (must match an option in status_field).
  status_map:
    # Defaults: Todo / In Progress / Done (new issue / work started / PR created)
    todo: "Todo"
    in_progress: "In Progress"
    done: "Done"

# Pre-commit scan extensions (built-ins always apply; no key disables a rule).
# Rules live in the pre-commit security conventions reference.
security:
  # Type: string (Python regex; "" = built-ins only). Default: ""
  # Example: "(^|/)service-account\\.json$"
  extra_secret_file_pattern: ""
  # Type: string (Python regex; "" = built-ins only). Default: ""
  # Prefer prefix+length. Example: "acme_live_[A-Za-z0-9]{24,}"
  extra_secret_value_pattern: ""
  # Type: string (Python regex; "" = scan all). Default: "". Keep narrow.
  # Example: "^tests/fixtures/"
  # Suppresses SCANNING, not findings: a matching path reaches no rule at all.
  # This file is repo-controlled, so a skill reviewing a branch it does not
  # control passes --policy-ref to read security.* from a trusted ref, and then
  # ignores this value. That protection is opt-in and travels with the call
  # site: a review that asserts policy_source cannot be weakened by editing
  # this key, while any caller that omits --policy-ref still honours it.
  allow_pattern: ""
  # Type: integer. Default: 10. Minimum: 1. Warn (never block) above this MB.
  max_file_size_mb: 10

# Repo risk rules, read from the default branch only (gi-sensitive.py
# --policy-ref). Globs: relative, case-insensitive, `*` in one directory, `**`
# across, normalised like paths; ≤50 per list (≤100 in all areas), ≤200
# chars, no `..` or `\` (else exit 3). Never relaxes CI, secrets, policy-file,
# security-config or verification-config paths.
risk:
  # Type: list of strings. Default: []. Always sensitive.
  sensitive_paths: []
  # Type: list of strings. Default: []. Drop a path's table hit.
  standard_paths: []
  # Shown to the reviewer as repo-supplied data.
  profile:
    summary: ""
    # [{name, paths, why}] high-risk areas.
    areas: []
  # true: areas set the tier. Only after gi-sensitive.py --replay.
  profile_enforce: false
  # PR label waiving a sensitive tier at the merge floor; "" = off. No
  # security/cve/vulnerability in it.
  break_glass_label: ""

# Context-threshold check + re-entry rules. Contract:
# https://github.com/luongnv89/idd/blob/main/docs/context-threshold.md
compaction:
  # Type: boolean. Default: true. false = all rules off.
  enabled: true
  # Type: integer 1-99 per skill, % of context remaining (else exit 3).
  # Default: as listed (auto-pilot 15, every other skill 40).
  threshold:
    auto-pilot: 15
    issue-resolver: 40
    issue-pr-review: 40
    issue-analysis: 40
    issue-creator: 40
    issue-triage: 40
    plan-to-issues: 40
    init-idd: 40

# Per-role subagent overrides. null = inherit main agent. Values: opaque
# harness strings, ^[A-Za-z0-9][A-Za-z0-9._:/\[\]-]{0,63}$ (else exit 3: they
# reach a spawn call and a prompt); quote one with [ or ]: "opus[1m]".
# gi-config fills a null role from its `default`; without it the section is
# ignored. autopilot-resolver covers the batch resolver too.
agents:
  # Type: string or null. Default: null.
  model:
    default: null
    codebase-researcher: null
    synthesizer: null
    implementer: null
    code-reviewer: null
    ui-reviewer: null
    fixer: null
    duplicate-detector: null
    issue-relationship-scanner: null
    autopilot-resolver: null
    autopilot-reviewer: null
    autopilot-analyzer: null
  effort:
    default: null
    codebase-researcher: null
    synthesizer: null
    implementer: null
    code-reviewer: null
    ui-reviewer: null
    fixer: null
    duplicate-detector: null
    issue-relationship-scanner: null
    autopilot-resolver: null
    autopilot-reviewer: null
    autopilot-analyzer: null
```

## `.idd/` Directory

Repo-root state beside `.idd.yml`, created on first use.

| File | Written by | Description |
|------|-----------|-------------|
| `.idd/triage.json` | `/issue-triage`, `/auto-pilot` | Cached triage: priorities, deps, order, history |
| `.idd/analysis-<N>.json` | `/issue-analysis` | Deep analysis of issue #N |
| `.idd/runs.jsonl` | `/issue-resolver`, `/auto-pilot`, `/issue-pr-review` | Append-only run log |
| `.idd/run-state.json`, `run.lock`, `last-run-report.md` | `/auto-pilot`; `/issue-resolver` (`borrowed_skills` only) | Resume state, lock, report |

> **Not in `.idd/`:** the model-suggestion cache is **user-level** (`~/.cache/idd/`, all repos).

**Conventions:**
- Create via `mkdir -p`
- Re-triage overwrites `triage.json`; `/auto-pilot` updates after a merge
- `runs.jsonl` is **append-only**; absence non-fatal
- **Carve-out** — commit the directory (project state, not secrets), never the three machine-local files: gitignored, `gi-state.py` the only writer, `--dry-run` mutates nothing

### `.idd/runs.jsonl` — run log

Field set, append rules, and the single-writer / `--no-run-log` convention in [run-log-schema.md](https://github.com/luongnv89/idd/blob/main/docs/run-log-schema.md).

## Validation

Config is validated at every skill start; errors include line numbers:

```
✗ Invalid config: .idd.yml

  Line 8: issue.template must be "default" or a valid directory path
  Line 15: resolve.test_timeout must be between 30 and 3600

  To fix:  edit .idd.yml and correct the values above
  Docs:    https://github.com/luongnv89/idd/blob/main/docs/config-schema.md
```

Each `compaction.threshold.<skill>` must be an integer from 1 to 99 and `compaction.enabled` a boolean.
An integer outside its comment's range (`Minimum`/`Maximum`, `integer A..B`, `integers >= N`), a non-string item in a string list, and a repeated key are invalid config (exit 3).

## Defaults Table

| Setting | Default | Description |
|---------|---------|-------------|
| `platform` | `github` | Tracker platform driver — `github` is the only implemented driver (references/docs/platform-github.md) |
| `issue.auto_normalize` | `true` | Auto-normalize in /issue-resolver |
| `issue.template` | `default` | Built-in templates |
| `issue.labels_auto_suggest` | `true` | Suggest labels from content |
| `issue.normalize_comment` | `true` | Comment on normalization |
| `resolve.approval_gate` | `auto` | No approval wait |
| `resolve.branch_prefix` | `auto` | Type-based branch prefix (fix/, feat/, etc.) |
| `resolve.auto_test` | `true` | Run tests before PR |
| `resolve.test_timeout` | `300` | 5 minute test timeout |
| *(removed)* `resolve.pr_auto_link` | — | Deprecated; `Closes #N` is unconditional per SPEC §5.1 |
| `resolve.max_commits` | `10` | Max commits warning |
| `resolve.qa_max_cycles` | `5` | Max QA review-fix cycles during resolve Step 4 |
| `resolve.adaptive_effort` | `true` | Scale the resolve pipeline to issue complexity — trivial issues (Effort XS/S) take a lighter path (lighter Research, skip 3-option Plan, skip propose-skills, QA capped at 1 cycle); `false` pins every issue to the full pipeline, and turns off caller-context reuse: the payload gate, `triage_context`, last-green test reuse ([agent-model-effort.md](https://github.com/luongnv89/idd/blob/main/docs/agent-model-effort.md)) |
| `resolve.split_at` | `XL` | Split an issue of this asserted Effort or larger into sub-issues; `never` turns it off |
| `resolve.borrow_skills` | `false` | Off by default. true: install selected missing skills, record {name, origin} in run-state, uninstall only `origin: borrowed`; auto never installs unless true |
| `resolve.ui_review.browser_review` | `"ask"` | Browser (screenshot) UI review mode; code UI review is auto-detected and always runs |
| `resolver.require_plan` | `false` | Require a current plan comment before implementing; the resolver posts one when none is current |
| `resolver.plan_approval` | `auto` | `auto` or `human`; `human` waits for the `plan-approved` label on a current plan |
| `resolver.claim_label` | `"agent:working"` | Claim label while a resolver works; `""` turns the claim off; must fullmatch `[A-Za-z0-9][A-Za-z0-9._:-]{0,49}` |
| `triage.stale_threshold_days` | `14` | Stale issue threshold |
| `triage.auto_priority` | `true` | Auto-suggest priorities and quadrants |
| `triage.include_closed` | `false` | Exclude closed from triage |
| `triage.scan_timeout_per_issue` | `30` | Max seconds per issue scan |
| `triage.route.comment` | `false` | Route mode posts one comment |
| `triage.route.label` | `false` | Route mode adds its label — the only route signal `/auto-pilot` and `/issue-resolver` read — and its ask |
| `triage.route.label_prefix` | `"route:"` | Route label prefix; must fullmatch `[A-Za-z0-9][A-Za-z0-9._:-]{0,38}` |
| `triage.route.questions` | all six | Route questions; a non-empty list of distinct ids, each fullmatching `[a-z]+` |
| `projects.sync_enabled` | `false` | Enable project board sync |
| `projects.project_number` | `null` | Explicit project number (null = auto-detect) |
| `projects.status_field` | `"Status"` | Name of the Status field on the board |
| `projects.status_map.todo` | `"Todo"` | Status for new issues |
| `projects.status_map.in_progress` | `"In Progress"` | Status when work starts |
| `projects.status_map.done` | `"Done"` | Status when PR is created |
| `security.extra_secret_file_pattern` | `""` | Extra regex ORed onto the built-in secret-bearing filename pattern |
| `security.extra_secret_value_pattern` | `""` | Extra regex ORed onto the built-in real-API-key value pattern |
| `security.allow_pattern` | `""` | Matching paths skip every rule — an exclusion is a path no rule can block. Repo-controlled, so reviews of branches you don't control read it from a trusted ref (`--policy-ref`) instead |
| `security.max_file_size_mb` | `10` | Warn (never block) above this file size without Git LFS |
| `risk` keys | empty, `false` | Repo risk rules for the tier; see the `risk` block |
| `agents.model.default` | `null` | Model for every subagent role; `null` = inherit the main agent |
| `agents.model` per-role keys | `null` | Overrides `default`; a `null` role resolves to it |
| `agents.effort.default` | `null` | Thinking effort, same rules |
| `agents.effort` per-role keys | `null` | As `agents.model` |
| `compaction.enabled` | `true` | Context-threshold check and re-entry rules; `false` = all off |
| `compaction.threshold` · `auto-pilot` | `15` | % of context remaining (1-99) at or below which the skill prompts compaction |
| `compaction.threshold` · every other skill | `40` | Same, one key per skill |
