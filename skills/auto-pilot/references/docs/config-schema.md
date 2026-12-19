<!-- Generated from /docs/config-schema.md. Do not edit. Edit source and run ./scripts/build.sh. -->
# `.idd.yml` Configuration Schema

> **Per-skill excerpt (generated).** Only the configuration sections this skill reads are reproduced here: `agents`, `autopilot`, `compaction`, `platform`, `resolve`, `resolver`, `review`, `triage`. The complete schema — every section and the full defaults table — is at [config-schema.md](https://github.com/luongnv89/idd/blob/main/docs/config-schema.md).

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

# PR review settings (used by /issue-pr-review and /auto-pilot)
# /issue-pr-review reads them from the default branch (gi-config.py --ref,
# reporting config_source), never the PR; --compare-ref lists changed_keys.
review:
  # Max review-fix cycles before stopping
  # Type: integer
  # Default: 3
  # Minimum: 1
  # Maximum: 10
  max_cycles: 3

  # Scale review depth to each PR's complexity (adaptive depth).
  # Type: boolean
  # Default: true
  # True: a trivial PR caps the review-fix loop at 1 cycle and skips optional
  # passes; the AC and traceability hard-blocks still run at full strength.
  # False: profile pinned to "full", and the QA handoff gate is disabled too.
  # Signal selection and the XS…XL scale:
  # https://github.com/luongnv89/idd/blob/main/docs/agent-model-effort.md
  # (Complexity → pipeline profile).
  adaptive_depth: true

  # When /issue-pr-review merges: its Step 7 Merge rule
  # Type: boolean
  # Default: false
  auto_merge: false

  # Merge method: squash | merge | rebase (tracker-only: no commit carries
  # the PR body). Any other value is invalid config: stop.
  merge_method: "squash"

  # Only report issues at or above this confidence level (0-100); a stated-
  # constraint finding is reported at any confidence
  # Type: integer
  # Default: 80
  # Minimum: 50
  # Maximum: 100
  confidence_threshold: 80

  # Run tests as part of the review pipeline
  # Type: boolean
  # Default: true
  run_tests: true

  # Check CI status as part of the review pipeline
  # Type: boolean
  # Default: true
  check_ci: true

  # Treat a terminal CI failure as non-blocking during PR review (opt-in).
  # Type: boolean
  # Default: false
  # No GitHub API field identifies a billing-related CI failure, so when true
  # this ignores ANY terminal CI failure. CI is still polled and reported
  # (unlike check_ci: false); only the review gate stops blocking. Merge by
  # hand: no merge gate is relaxed (/issue-pr-review in any mode, /auto-pilot).
  ignore_ci_billing_failures: false

  # Seconds between CI status polls
  # Type: integer
  # Default: 30
  # Minimum: 10
  # Maximum: 120
  ci_poll_interval: 30

  # Abort CI polling after N seconds
  # Type: integer
  # Default: 600 (10 minutes)
  # Minimum: 60
  # Maximum: 3600
  ci_timeout: 600

  # Abort test suite after N seconds
  # Type: integer
  # Default: 300 (5 minutes)
  # Minimum: 30
  # Maximum: 3600
  test_timeout: 300

  # Allow note findings and partial dimensions after all fixables are resolved.
  # Type: boolean
  # Default: true
  # When false, require every enabled review dimension to pass with no notes;
  # partial/note findings remain blockers for a clean result and auto-merge.
  soft_pass: true

  # Run per-criterion acceptance-criteria verification against the linked issue.
  # Type: boolean
  # Default: true
  # True: each linked-issue criterion is reported pass/fail/unverified; any
  # `fail` blocks soft-pass. False: the dimension reports `disabled` (never
  # `pass`), never blocks, and fails the Merge floor.
  require_acceptance_criteria_check: true

  # Run the four traceability checks against the PR body and commit history.
  # Type: boolean
  # Default: true
  # True: verifies `Closes #N`, commit references, Decision Record, and the
  # Acceptance Criteria Verification block; a missing `Closes #N` blocks
  # soft-pass even on green tests/CI — unless line 1 is `Refs #N` on a partial
  # PR whose AC table defers the open criteria (status `unverified`, evidence
  # `deferred`). Not an exemption, always on. False: the dimension reports
  # `disabled` (never `pass`) and never blocks.
  require_traceability_check: true

  # PR labels that exempt a PR from the `Closes #N` hard-fail (check 1 only).
  # Type: list of strings (label names — exact, case-sensitive match)
  # Default: ["refactor", "chore"]
  # When the PR carries any label in this list, /issue-pr-review skips the
  # `Closes #N` check and reports `traceability: pass — exempt`. The other
  # three checks still run. Set to [] to disable label-based exemption.
  # Quote an item that holds ": " (PyYAML reads `type: refactor` as a mapping: exit 3).
  traceability_exempt_labels:
    - refactor
    - chore

  # PR-body pattern that exempts a PR from the `Closes #N` hard-fail (check 1 only).
  # Type: string (regex, multiline-anchored, case-insensitive)
  # Default: "^\\s*Type:\\s*(refactor|chore)\\s*$"
  # A matching PR-body line grants the same exemption as the labels above.
  # Set to "" to disable pattern-based exemption.
  traceability_exempt_pattern: "^\\s*Type:\\s*(refactor|chore)\\s*$"

  # UI/UX review settings (Step 3 — Review)
  # Code-level UI review is auto-detected per PR and always runs when UI work is
  # present; it needs no flag and runs in any environment (including headless
  # servers with no display). Only the optional browser (screenshot) review is
  # gated here.
  ui_review:
    # Browser (screenshot) review mode
    # Type: string enum
    # Values: "false" (never) | "ask" (prompt interactive, skip in auto) | "true" (always attempt)
    # Default: "ask"
    # Note: when enabled it still skips (fail-soft to code-only) if no app is
    #       running/reachable or capture is unsafe — it never blocks code review.
    browser_review: "ask"

# Auto-pilot settings (used by /auto-pilot)
autopilot:
  # Merge mode — when /auto-pilot may merge PRs. Type: string. Default: "balanced".
  # Values: "conservative" | "balanced" | "aggressive"
  # "balanced": auto-merge clean PRs only; unresolved issues get a follow-up and
  # the PR stays open (recommended). "conservative": run review-fix cycles, leave
  # the PR open, never auto-merge. "aggressive": also merge partial PRs with a
  # follow-up when merge_partial=true; documented as risky, opt-in only.
  # When set, this field is authoritative — autopilot.auto_merge is ignored.
  mode: balanced

  # Allow merging PRs that still have unresolved fixable review issues.
  # Type: boolean. Default: false. Only honored when mode is "aggressive"; ignored otherwise. Both keys must be
  # set explicitly to reach partial-merge behavior — there is no casual opt-in.
  merge_partial: false

  # Max iterations (issues to process) before stopping. Type: integer 1..50. Default: 10.
  max_iterations: 10

  # Resolver concurrency, integer 1..8 (default 1). Only independent resolves
  # overlap; review, merge and shared writes remain serialized.
  max_parallel: 1

  # Max review-fix cycles per PR (overrides review.max_cycles in subagent prompt).
  # Type: integer 1..10. Default: 3.
  review_cycles: 3

  # Auto-merge PRs after review passes. Type: boolean. Default: true.
  # LEGACY: kept for backwards compatibility. Ignored when autopilot.mode is set.
  # When mode is unset and auto_merge is not explicitly present in the file, effective mode is balanced.
  # When mode is unset but auto_merge is explicitly present, legacy interpretation applies:
  #   auto_merge: true  ≈ mode: aggressive + merge_partial: true
  #   auto_merge: false ≈ mode: conservative
  auto_merge: true

  # Pause loop on failure instead of skipping to next issue. Type: boolean.
  # Default: false (skip failed issues and continue; set true to halt the loop on failure)
  pause_on_failure: false

  # Labels that cause an issue to be skipped. Type: array of strings.
  # Default: ["wontfix", "blocked", "do-not-merge"]
  skip_labels:
    - wontfix
    - blocked
    - do-not-merge

  # Labels that mark an issue as critical (processed first). Type: array of strings.
  # Default: ["critical", "priority:critical"]
  critical_labels:
    - critical
    - priority:critical

  # Respect "Depends on #N" / "Blocked by #N" markers in issue bodies (see
  # https://github.com/luongnv89/idd/blob/main/docs/idd-methodology.md,
  # Issue Dependencies, for the syntax): never merge a PR whose dependencies
  # are unmerged. The run is not paused; disabling skips the merge gate.
  # Type: boolean. Default: true.
  respect_dependencies: true

  # Reuse .idd/triage.json when it is younger than this many minutes AND
  # no commit landed since. Type: integer. Default: 60. 0 disables reuse.
  triage_cache_max_age_minutes: 60
  # Force a full re-triage every Nth iteration (1-based i % N == 0); a pick
  # miss forces one regardless. Type: integer. Default: 0 (never).
  retriage_every: 0

  # Quarantine an issue after this many consecutive failed runs by applying
  # quarantine_label, which the effective skip_labels set then skips until a
  # human removes it. Type: integer. Default: 3. 0 disables.
  quarantine_after: 3
  quarantine_label: "auto-pilot-quarantined"
  # Wall-clock budget for one run, from the run state's started_at; it also
  # caps a rate-limit pause. Type: integer minutes. Default: 0 (unbounded).
  max_runtime_minutes: 0
  # Stop before new work at this many open IDD-convention PRs (a custom
  # branch_prefix is not counted). Integer 0..50. Default: 0 (no cap).
  max_open_prs: 0
  # Releases in a row of one optional route question's asks before /auto-pilot
  # proposes leaving it out (never applied). Integer 2..20. Default: 3.
  graduate_after: 3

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
| `review.max_cycles` | `3` | Max review-fix cycles |
| `review.adaptive_depth` | `true` | Scale review depth to PR complexity — a trivial PR caps the review-fix loop at 1 cycle and skips optional passes (AC + traceability hard-blocks still run); `false` pins every PR to full depth and disables the QA handoff gate and auto-pilot's CI verdict gate too ([agent-model-effort.md](https://github.com/luongnv89/idd/blob/main/docs/agent-model-effort.md)) |
| `review.auto_merge` | `false` | Merge clean PRs (*Merge rule*) |
| `review.merge_method` | `"squash"` | Merge method: `squash`, `merge` or `rebase` (tracker-only) |
| `review.confidence_threshold` | `80` | Min confidence level for issues (a `constraints` finding is reported at any confidence) |
| `review.run_tests` | `true` | Run tests during review |
| `review.check_ci` | `true` | Check CI status during review |
| `review.ignore_ci_billing_failures` | `false` | Opt-in: review gate ignores **any** terminal CI failure; no merge gate is relaxed (/issue-pr-review in any mode, /auto-pilot) — merge by hand |
| `review.ci_poll_interval` | `30` | Seconds between CI polls |
| `review.ci_timeout` | `600` | CI polling timeout |
| `review.test_timeout` | `300` | Review test timeout |
| `review.soft_pass` | `true` | Allow note findings and partial dimensions after fixables resolve; `false` requires no notes and all enabled dimensions pass |
| `review.require_acceptance_criteria_check` | `true` | Run per-criterion acceptance-criteria verification; `fail` blocks soft-pass |
| `review.require_traceability_check` | `true` | Run the four traceability checks; missing `Closes #N` blocks soft-pass unless line 1 is a valid intentional `Refs #N` |
| `review.traceability_exempt_labels` | `["refactor", "chore"]` | PR labels that exempt a PR from the `Closes #N` hard-fail (check 1 only; other three checks still run) |
| `review.traceability_exempt_pattern` | `"^\\s*Type:\\s*(refactor\|chore)\\s*$"` | Regex (multiline, case-insensitive) matched against PR body for exemption from check 1 |
| `review.ui_review.browser_review` | `"ask"` | Browser (screenshot) UI review mode; code UI review is auto-detected and always runs |
| `autopilot.mode` | `balanced` | Merge mode: `balanced` auto-merges clean PRs, `conservative` never merges, `aggressive` also merges partials (`merge_partial: true`) |
| `autopilot.merge_partial` | `false` | Allow merging PRs with unresolved review issues. Only honored at `mode: aggressive` |
| `autopilot.max_iterations` | `10` | Max issues to process |
| `autopilot.max_parallel` | `1` | Resolver concurrency `1..8`; only independent resolves overlap, and `1` preserves the sequential path |
| `autopilot.review_cycles` | `3` | Max review-fix cycles per PR |
| `autopilot.auto_merge` | `true` | LEGACY — auto-merge PRs after review. Ignored when `autopilot.mode` is set |
| `autopilot.pause_on_failure` | `false` | Skip failed issues and continue (`true` pauses the loop) |
| `autopilot.skip_labels` | `["wontfix", "blocked", "do-not-merge"]` | Labels that skip issues |
| `autopilot.critical_labels` | `["critical", "priority:critical"]` | Labels that prioritize issues |
| `autopilot.respect_dependencies` | `true` | Honor `Depends on #N`/`Blocked by #N` markers — never merge a PR whose dependencies are unmerged; it stays open (`blocked_by_dependency`) |
| `autopilot.triage_cache_max_age_minutes` | `60` | Max age of a reusable `triage.json` (also needs no commit since); `0` disables |
| `autopilot.retriage_every` | `0` | Force a full re-triage every Nth iteration (`0` = never) |
| `autopilot.quarantine_after` | `3` | Consecutive failed runs before labelling + skipping until human removal (`0` disables) |
| `autopilot.quarantine_label` | `"auto-pilot-quarantined"` | The quarantine label; honored through the effective `skip_labels` set |
| `autopilot.max_runtime_minutes` | `0` | Wall-clock run budget in minutes, from run state's `started_at`; loop stops cleanly at the budget (`0` = unbounded) |
| `autopilot.max_open_prs` | `0` | Open IDD PRs that stop the loop before new work (`0..50`; `0` = no cap) |
| `autopilot.graduate_after` | `3` | Releases in a row of one optional route question's asks before a proposal to leave it out (`2..20`; propose-only) |
| `triage.stale_threshold_days` | `14` | Stale issue threshold |
| `triage.auto_priority` | `true` | Auto-suggest priorities and quadrants |
| `triage.include_closed` | `false` | Exclude closed from triage |
| `triage.scan_timeout_per_issue` | `30` | Max seconds per issue scan |
| `triage.route.comment` | `false` | Route mode posts one comment |
| `triage.route.label` | `false` | Route mode adds its label — the only route signal `/auto-pilot` and `/issue-resolver` read — and its ask |
| `triage.route.label_prefix` | `"route:"` | Route label prefix; must fullmatch `[A-Za-z0-9][A-Za-z0-9._:-]{0,38}` |
| `triage.route.questions` | all six | Route questions; a non-empty list of distinct ids, each fullmatching `[a-z]+` |
| `agents.model.default` | `null` | Model for every subagent role; `null` = inherit the main agent |
| `agents.model` per-role keys | `null` | Overrides `default`; a `null` role resolves to it |
| `agents.effort.default` | `null` | Thinking effort, same rules |
| `agents.effort` per-role keys | `null` | As `agents.model` |
| `compaction.enabled` | `true` | Context-threshold check and re-entry rules; `false` = all off |
| `compaction.threshold` · `auto-pilot` | `15` | % of context remaining (1-99) at or below which the skill prompts compaction |
| `compaction.threshold` · every other skill | `40` | Same, one key per skill |
