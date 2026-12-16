<!-- Generated from /docs/config-schema.md. Do not edit. Edit source and run ./scripts/build.sh. -->
# `.idd.yml` Configuration Schema

> **Per-skill excerpt (generated).** Only the configuration sections this skill reads are reproduced here: `agents`, `compaction`, `platform`, `review`, `risk`, `security`. The complete schema — every section and the full defaults table — is at [config-schema.md](https://github.com/luongnv89/idd/blob/main/docs/config-schema.md).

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
  traceability_exempt_labels:
    - refactor
    - chore

  # PR-body pattern that exempts a PR from the `Closes #N` hard-fail (check 1 only).
  # Type: string (regex, multiline-anchored, case-insensitive)
  # Default: "^\\s*Type:\\s*(refactor|chore)\\s*$"
  # A matching PR-body line grants the same exemption as the labels above.
  # Set to "" to disable pattern-based exemption. Setting both this and
  # traceability_exempt_labels to empty disables both exemptions.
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
