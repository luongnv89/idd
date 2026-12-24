# CLAUDE.md — IDD Stack

## Project Overview

IDD Stack implements Issue-Driven Development (IDD): GitHub issues are the single source of truth for all development work. The product is a set of Claude Code skills that create, normalize, resolve and triage GitHub issues.

## Core Values

`docs/VALUES.md` is the checklist every skill, shared agent, shared script and runtime doc is held to: token efficiency, verification of work, simplicity, trustworthiness, and the properties that support them. Read it before changing any of those files. A change must not weaken a checked item, and the values themselves change only on the maintainer's explicit request — stop and ask instead of trading one away.

## Commands

Recorded build/test commands (verified in `docs/agent-environment.md` — see that file for toolchain requirements, environment variables, and verification notes):

- Build: `bash scripts/build.sh --out <tmp-dir> --quiet`
- Test of record: `git ls-files 'tests/*.sh' | xargs -n1 bash`

Never hand-edit `skills/` — edit sources under `src/`, then rebuild with the command above.

## Architecture

Prompt-first project: skills (SKILL.md + references/ + templates/) are prose with no app runtime; the only code is `src/shared/scripts/`, stdlib-only helpers, each optional because the calling prose documents a manual fallback. Shared agents: `src/shared/agents/`; skill sources: `src/`; all docs: top-level `docs/`.

```
src/
├── shared/
│   ├── agents/                    # Shared agent definitions (used by multiple skills)
│   │   ├── codebase-researcher.md # Deep codebase scan + solution research
│   │   ├── synthesizer.md         # Analysis + implementation options
│   │   ├── implementer.md         # Code + tests implementation
│   │   ├── code-reviewer.md       # Confidence-based code review
│   │   ├── criteria-judge.md      # Isolated per-criterion verdicts with re-runnable evidence
│   │   ├── fixer.md               # Targeted fixes for review/test/CI/AC failures
│   │   ├── duplicate-detector.md  # Issue dedup scoring
│   │   ├── issue-relationship-scanner.md  # File deps + already-fixed detection
│   │   └── ui-reviewer.md         # UI/UX + screenshot accessibility review
│   └── scripts/                   # Shared executable helpers (stdlib-only, mode 0755)
│       ├── gi-config.py           # Defaults + .idd.yml → one JSON line
│       ├── gi-runlog.py           # Validate/normalize/append a runs.jsonl record
│       ├── gi-deps.py             # Parse local dependency issue numbers
│       ├── gi-secscan.py          # Pre-commit secret/artifact scan → JSON verdict
│       ├── gi-ci-wait.py          # Poll a PR's CI checks to one JSON verdict
│       ├── gi-issue.py            # TTL-cached `gh issue view` by field set
│       ├── gi-backlog.py          # TTL-cached open-issue snapshot shared by triage + dedup
│       ├── gi-branch.py           # Derive a convention-conformant branch name
│       ├── gi-ratelimit.py        # Rate-limit verdict, chunked pause, backoff, runtime budget
│       ├── gi-plan-map.py         # Render plan-to-issues' static epic plan map
│       ├── gi-receipt.py          # Write/verify the revision receipt behind a QA handoff
│       ├── gi-sensitive.py        # Classify a sensitive change; adjudicate its probe/challenge ledger
│       ├── gi-premise.py          # Premise-reset verdict: block a fix after two shared-premise failures
│       ├── gi-sketch.py           # Design-sketch verdict: distinct designs, invalid transitions rejected
│       ├── gi-recipe.py           # Base-ref verification recipe: launch, drive, evidence, owned-only teardown
│       ├── gi-postmerge.py        # Post-merge cleanup: worktrees, merged branch, switch to updated base
│       ├── gi-progress.py         # Durable progress record so a killed resolver/reviewer run can resume
│       ├── gi-dup-score.py        # Score stdin issue items for duplicate pairs
│       ├── gi-model-cache.py      # Locate/seed/read the user-level model-data cache
│       ├── gi-stack-detect.py     # Detect repo stack, test runner, size, issue templates
│       ├── gi-state.py            # /auto-pilot resumable run state + run lock
│       ├── gi-triage-graph.py     # Triage execution order, status, staleness, priority
│       ├── gi-gh.py               # Shared subprocess boundary for GitHub CLI calls
│       ├── gi-stats.py            # Read-only run outcomes + post-merge look-back report
│       ├── gi-ready.py            # Judge whether an issue is ready for an unattended resolve
│       ├── gi-criteria.py         # Downgrade a criterion pass without re-runnable evidence
│       ├── gi-route.py            # Route mode: closed-question answers → one route; asks: render, read the answer, record, streak verdict
│       ├── gi-plan.py             # Plan and claim comments: render, freshness, approval, claim owner
│       └── gi-spinoff.py          # Discovered-in issues and issue splits: verdicts, conforming bodies, parent binding
│   └── references/                # Shared references, copied verbatim into each citing skill (issue #560)
│       ├── practice-packs.md      # Practice-pack selection (issue-resolver, issue-pr-review)
│       ├── practice-*.md          # Eight per-domain practice checklists
│       ├── static-checks.md       # Lint/format/type-check table (issue-resolver, issue-pr-review)
│       ├── run-stats.md           # Run-cost footer contract
│       ├── resume-cut-off.md      # Cut-off resume contract (issue-analysis, issue-triage, issue-creator, plan-to-issues)
│       ├── stage-file.md          # Stage-file contract (issue-analysis, issue-triage, issue-creator, plan-to-issues)
│       ├── discovered-issues.md   # Filing out-of-scope findings as Discovered-in issues (issue-resolver, issue-pr-review)
│       └── self-improve.md        # Rules behind every skill's Self-Improve section
│
├── skills/
│   ├── auto-pilot/         # /auto-pilot — triage, resolve, review, merge loop
│   │   ├── SKILL.source.md
│   │   └── references/     # → bundled: references/{agents,docs,scripts}/ at build time
│   ├── issue-analysis/     # /issue-analysis N — deep issue investigation
│   │   ├── SKILL.source.md
│   │   └── references/
│   ├── issue-creator/      # /issue-creator — create/normalize/batch issues
│   │   ├── SKILL.source.md
│   │   ├── templates/      # Issue templates (bug, feature, improvement)
│   │   └── references/
│   ├── issue-resolver/     # /issue-resolver N — 6-step resolve pipeline
│   │   ├── SKILL.source.md
│   │   └── references/
│   ├── issue-triage/       # /issue-triage — prioritize and order issues
│   │   ├── SKILL.source.md
│   │   └── references/
│   ├── issue-pr-review/    # /issue-pr-review — review, test, CI check, fix, merge
│   │   ├── SKILL.source.md
│   │   └── references/
│   ├── plan-to-issues/     # /plan-to-issues — plan or conversation → epic + issues
│   │   ├── SKILL.source.md
│   │   └── references/
│   └── init-idd/      # /init-idd — generate .idd.yml
│       ├── SKILL.source.md
│       └── references/
│
├── internal-skills/
│   └── idd-doctor/         # /idd-doctor — read-only repo health check
│       ├── SKILL.source.md
│       └── references/
│
├── variants/claude/changes.json  # Claude-only edits + guidance read; scripts/claude-variant.py applies them
│
├── plugin/
│   ├── plugin.json         # Claude Code plugin manifest source (issue #492);
│                           #   build emits skills/.claude-plugin/plugin.json
│   ├── README.md           # Plugin README (directory listing); build emits skills/README.md
│   └── icon.png            # Listing icon; build emits skills/.claude-plugin/icon.png
│
docs/                              # All documentation — single tree (issue #81)
├── config-schema.md               # ↓ Runtime docs (skills reference these via
├── run-log-schema.md              #   bare `docs/X.md` tokens; build.py
├── idd-methodology.md             #   bundles them into each skill's
├── naming-conventions.md          #   references/docs/ at build time)
├── sync-conventions.md            #
├── github-projects-sync.md        #
├── platform-github.md             #
├── shared-agent-conventions.md    #
├── agent-model-effort.md          #
├── agent-overrides.md             #
├── pre-commit-security.md         #
├── terminal-style.md              #
├── auto-mode.md                   #
├── ui-review.md                   #
├── post-merge-cleanup.md          #
├── context-threshold.md           #
├── plan-and-claim.md              # ↑
├── ARCHITECTURE.md                # ↓ Human-only project docs (not bundled
├── DEVELOPMENT.md                 #   into skills; readable on the
├── decisions/                     #   repo's main branch only)
├── experiments/                   #
└── release-notes/                 # ↑
```

### Docs placement rule

All documentation lives in top-level `docs/`. Two kinds coexist there:

1. **Runtime docs** — read by skills at execution time. A skill source file references them as bare `docs/X.md` tokens. `scripts/build.py` discovers these references via transitive-closure scan and copies the matching files into each skill's `references/docs/`. To add a runtime doc: drop the new `.md` file at `docs/<name>.md` and reference it from a **skill** — the build picks it up automatically. Today's runtime docs — all 17 bundled by the closure — are: `config-schema.md`, `run-log-schema.md`, `idd-methodology.md`, `naming-conventions.md`, `sync-conventions.md`, `github-projects-sync.md`, `platform-github.md`, `shared-agent-conventions.md`, `agent-model-effort.md`, `agent-overrides.md`, `pre-commit-security.md`, `terminal-style.md`, `auto-mode.md`, `ui-review.md`, `post-merge-cleanup.md`, `context-threshold.md`, `plan-and-claim.md`.

   Three build-time rules shape what actually lands in a skill (issue #249). **(a) Skill-reachable only** — a doc reachable only through a shared agent is validated but not bundled: emitted agent prompts render their references as absolute repo URLs (issue #245), so a bundled copy would be unreferenceable. **(b) Per-skill config excerpt** — `config-schema.md` is emitted carrying only the top-level sections a skill's own text names (plus `platform`); `/init-idd`, which renders `.idd.yml`, keeps it whole. **(c) Runtime digest** — docs in `DOC_SECTION_DIGESTS` (today: `idd-methodology.md`) are emitted as their normative sections only, plus any optional section the skill names. Both (b) and (c) are verified by the build package under `scripts/build/` (`doc_slimming.py`; `DOC_SECTION_DIGESTS` lives in `common.py`) and fail the build on a hole; a doc bundled with no runtime mention outside the index/precheck blocks prints a `⚠` warning.
2. **Project docs** — read by humans only. Architecture, changelog, dev guide, decision records, experiments, release notes. They are not referenced by any skill, so the build does not bundle them. Place new project docs at `docs/<name>.md` (top-level) or under a topical subdirectory (`docs/decisions/`, `docs/experiments/`, `docs/release-notes/`).

When in doubt: if a skill source needs to read it at runtime, it is a runtime doc and goes at the top level of `docs/`. Otherwise it is a project doc.

One deliberate exception: each skill's human-facing `README.md` lives at `src/skills/<name>/docs/README.md` (and `src/internal-skills/idd-doctor/docs/README.md`) and carries the `DO NOT READ THIS FILE` AI-skip notice. It is a source-tree file only: the build never copies a skill's `docs/` into the built skill, because an installed skill folder holds agent files only (skill-creator's *Agent Files Only* rule; `tests/test-disclosure-gates-250.sh` AC5.3). These are skill-source files, not entries in the top-level `docs/` tree.

### Scripts placement rule

Shared executable helpers are a third closure kind alongside agents and runtime docs (issue #251). They follow the same author-once / bundle-per-skill shape:

- **Source** lives at `src/shared/scripts/<name>.py`. Lowercase-hyphen names, `.py` only, committed mode `0755`, stdlib-only, and `--help` must exit 0.
- **Reference** it from skill prose as the bare token `shared/scripts/<name>.py` — never as a path that already exists on disk. `scripts/build.py` discovers the token by regex (`SHARED_SCRIPT_RE`, directory-scoped exactly like `SHARED_AGENT_RE`, because a bare `scripts/X.py` token would collide with the prose mentions of this repo's own `scripts/` directory).
- **Scripts are closure leaves.** Their contents are never scanned for further references — a deterministic tool is not a document, and scanning `.py` bodies would let a comment silently pull a doc into a bundle.
- **Agent reachability.** A script reached only through a shared agent is validated but *not* bundled, for the same reason as docs: since issue #245 an emitted agent prompt renders every reference as an absolute repo URL, so a bundled copy would be unreferenceable. An agent that needs a script must receive its path as a **spawn variable** bound by the orchestrating skill, mirroring today's `{security_convention}`.

**Fatal vs. degrade.** These are two different failures and the skills treat them differently:

- **File absent from the bundle → fatal.** The precheck list guarantees the script shipped (the build fails both ways if the list and the bundle disagree), so a missing file means a broken or partial install. Stop and print the `✗ Missing bundled dependency` block.
- **Runtime failure → degrade.** No `python3` on PATH, a non-zero exit other than 3, or unparsable stdout is an environment problem, not a broken install. Print a `⚠` line and follow the documented prose procedure the skill keeps beside every invocation. Exit 3 is the exception: it means the *user's input* is invalid (e.g. a malformed `.idd.yml`), which is a real stop, not a degrade.

The shared exit-code vocabulary is `0` ok · `2` usage error · `3` invalid input (stop) · `4` cannot complete (degrade to prose).

Code `1` is reserved for a **script-specific verdict** — an answer the script was asked for, not a failure to answer. Only `gi-secscan.py` uses it today (`1` = a real secret was found, the commit must stop). A script that claims `1` must document it in its own docstring **and** at every call site, because the default reading of a non-zero exit is "degrade", and degrading past a verdict inverts it.

### Shared references placement rule

A reference file that more than one skill needs unchanged has one authored source (issue #560):

- **Source** lives at `src/shared/references/<name>.md` — flat, lowercase-hyphen names, `.md` only. Today: `run-stats.md` and `self-improve.md` (every skill), `practice-packs.md` with the eight `practice-*.md` checklists, `static-checks.md` and `discovered-issues.md` (issue-resolver, issue-pr-review), `resume-cut-off.md` (issue-analysis, issue-triage, issue-creator, plan-to-issues) and `stage-file.md` (issue-analysis, issue-triage, issue-creator, plan-to-issues).

## Conventions

### GitHub CLI
- Data-reading `gh` calls carry `--json` with explicit fields, and their JSON is read from stdout only, never merged with stderr: forms and exceptions in `docs/platform-github.md` (driver rule 1), checked by `tests/test-agent-text-rules.sh` (T7, T9)

### Terminal Output
- Follow DESIGN.md symbol vocabulary: `✓ ✗ ● ◆ ⚡ ⚠ ○`
- Section separators: `┄` (light dash)
- Table characters: `│ ─ ┼`
- Two-space indent for content under headers
- URLs always on their own line
- Error format: `docs/terminal-style.md` → *Error Format*, checked on every fenced `✗` block under `src/` by `tests/test-agent-text-rules.sh` (T8)

### Issue Templates
- Reporter's original text preserved in `> Reporter Context` blockquote
- Confidence markers: `(high confidence)`, `(needs review)`

### Naming Conventions

Skills that create branches, commits, PRs or issues follow `docs/naming-conventions.md`; `src/shared/scripts/gi-branch.py` and `scripts/idd-lint.py` enforce the branch, commit and PR formats.

#### Commit Messages

Follow **Conventional Commits**:

| Type | Purpose | Example |
|------|---------|---------|
| `feat` | New feature | `feat(auth): implement OAuth login (#42)` |
| `fix` | Bug fix | `fix(checkout): resolve redirect loop (#15)` |
| `refactor` | No behavior change | `refactor(auth): extract middleware helper (#8)` |
| `docs` | Documentation | `docs(readme): update installation steps (#23)` |
| `test` | Tests only | `test(auth): add login flow unit tests (#31)` |
| `chore` | Maintenance | `chore(deps): update express to v5 (#50)` |

- Description in **imperative mood**, lowercase, no period

#### Pull Request Titles

Same convention as commit messages. PR titles should read as a summary of what the PR accomplishes. Include `Closes #N` on the first line of the PR body (not in the title).

Examples:
- `fix(auth): resolve mobile redirect loop (#42)`
- `feat(settings): add dark mode toggle (#15)`
- `refactor(db): extract connection pool logic (#8)`

#### Issue Titles

- Use **imperative mood** (like a command): "Fix login crash on mobile" not "Login is crashing"
- Keep titles **concise, descriptive, and actionable**
- Optional type prefix for clarity: "Bug: ...", "Feature: ...", "Enhancement: ..."
- Include context when helpful: "Bug: App crashes when clicking login on iOS"

### Configuration
- `.idd.yml` loaded ONCE at skill start, not re-read at each step

### Skills
- Each skill follows the skill-creator standard (frontmatter with name/description, progressive disclosure). Only `name`, `description`, `license` and `metadata` sit at the top level of the frontmatter; `effort`, `compatibility` and `dependencies` go under `metadata` (`tests/test-skill-frontmatter-keys-307.sh`)
- Shared agents live in `src/shared/agents/` — skills reference them by path, not by external agent types
- Shared scripts live in `src/shared/scripts/` — skills reference them by the bare `shared/scripts/<name>.py` token and run the bundled copy as `python3 references/scripts/<name>.py`, always with a documented prose fallback (see *Scripts placement rule*)
- All subagents use the default general-purpose agent (no `subagent_type` parameter)
- In auto-pilot mode, all agents/skills run autonomously without user prompts
- Static sequential output — each step prints a new line, no terminal animation

### Writing skill text

These rules cover every file a skill reads at run time: `src/skills/`, `src/internal-skills/`, `src/shared/` and the bundled runtime docs. The agent reading them sees only the current bundle, so the text has to be true and self-contained there.

- **State the rule and its reason, not its history.** The runtime agent cannot open an issue or a PR, so a ticket or acceptance-criterion number never stands in for a reason or a name: write "the traceability hard-block", not "the #36 hard-block", and drop "(issue #256)", "satisfies acceptance criterion 5" or "reduced from 10". Ticket numbers belong in commit messages, tests, `docs/decisions/` and this file.
- **Describe current behaviour as the only behaviour.** "Today's pipeline", "as before", "unchanged", "now also", "the original path", "no new config key is introduced", or calling a shipped default "legacy" all compare against a version the agent never saw, and it may go looking for the phantom alternative. Say what happens: "the full pipeline", "`false` skips the check". `legacy` stays right for the pre-rename config, marker and directory names and for `autopilot.auto_merge`: those compatibility paths still run.
- **Point to one home, and make sure the pointer resolves.** Before citing a step, section heading, config key, JSON field, script flag or numbered constraint, check that it exists under that name in the bundle the reader will have and that it belongs to this skill. Prefer a pointer to a restatement: a restated list ("the only…", "exactly three places", "these phases") goes wrong as soon as its source grows. When you rename, renumber or remove something, grep `src/` and `docs/` for the old name in the same change.
- **Check a command against its script before writing it.** Use only flags the script's `--help` lists, and never pipe a fetch into a gate without checking that the fetch succeeded: an unknown flag exits 2 with empty stdout, and an empty body reads as "nothing found", so the gate fails open.
- **A safety rule has one full statement.** Every other mention — an error-catalog entry, a quick reference, an example command — reproduces it exactly or points to it. A shortened copy is a weaker gate: fewer merge gates, a looser secret pattern, `--title` where the rule says `--from-issue`, a sync without the stash.
- **Change the examples with the contract.** Examples set the output shape more strongly than prose does. When an output block, report section, PR body section or command form changes, update every example and runtime doc that shows it in the same PR (each skill's `examples.md`, `docs/terminal-style.md`, `docs/naming-conventions.md`). An example never shows behaviour the skill forbids.
- **Keep maintainer material out of the bundle.** Eval grading criteria, CI workflow descriptions, catalog-maintenance steps and notes to a future maintainer go in `evals/`, `docs/DEVELOPMENT.md` or `tests/`; inside a skill the agent reads them on every run and may act on them.
- **Don't copy data that has a source file.** Model picks and prices live in the model-data snapshot, benchmark versions come from that data, and prose pins no tool version. A copied table is wrong after the next refresh.
- **Write paths as the built skill sees them.** The runtime file is `SKILL.md`, not `SKILL.source.md`; cite scripts as `shared/scripts/<name>.py` and docs as `docs/<name>.md` so the build rewrites them.

Several tests pin skill wording. When a rewrite drops a pinned phrase, update the test in the same commit rather than keeping the stale phrase.

### Testing
- The automated suite is `tests/*.sh` — shell scripts that assert on `src/`, `docs/`, and the built `skills/`. They need no GitHub repo, no token, and no setup. Run one with `bash tests/<name>.sh`; run them all with `git ls-files 'tests/*.sh' | xargs -n1 bash`
- `.github/workflows/dist-check.yml` is the authoritative list of the suite: one named step per script, in the order CI runs them. `tests/test-build-script.sh` (T9) fails if a tracked `tests/*.sh` is missing from it, so the list cannot silently fall behind
- A skill body may keep a step's lead and point at a per-step reference for the rest (`docs/decisions/shared-contract-pin-artifact.md`, *D3 superseded*). Move a block verbatim with its anchor, add the splice to `tests/lib/skill_flat.py` in the same commit, and have contract tests read the skill through `skill_flat` (`tests/lib/flat.bash`); a test about the SKILL file itself reads that file
- `tests/README.md`, `tests/README-sprint2.md`, and `tests/README-sprint3.md` are something else: manual, human-driven test cases that do need a scratch GitHub repo
