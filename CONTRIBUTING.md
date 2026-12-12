# Contributing to IDD Stack

Thanks for your interest in contributing! IDD Stack is a **prompt-first** project: each public skill is a self-contained SKILL.md package (`src/skills/<name>/SKILL.source.md`) that instructs an agent how to perform a task. The exception is `src/shared/scripts/` — small, stdlib-only Python helpers the skills shell out to when determinism beats prose (`src/shared/scripts/gi-config.py:3`).

## How to Contribute

### Reporting Bugs

- Use the [bug report template](https://github.com/luongnv89/idd/issues/new?template=bug_report.md)
- Include the skill name (`/issue-creator`, `/issue-resolver`, etc.)
- Paste the full terminal output (redact any sensitive info)
- Mention your `gh` CLI version (`gh --version`)

### Suggesting Features

- Use the [feature request template](https://github.com/luongnv89/idd/issues/new?template=feature_request.md)
- Describe the problem you're solving, not just the feature you want
- Check existing issues first to avoid duplicates

### Submitting Changes

Fork → branch from `main` → change → test against a real GitHub repo → commit (Conventional Commits) → PR against `main` → review → merge.

1. Fork the repository
2. Create a type-based feature branch from `main` (`docs/naming-conventions.md:16`):
   ```bash
   git checkout -b feat/15-your-change
   ```
3. Make your changes
4. Test your skill changes against a real GitHub repo (see [Development Setup](#development-setup))
5. Open a Pull Request against `main`

## Development Setup

### Prerequisites

- [GitHub CLI](https://cli.github.com) (`gh`) 2.0+ — authenticated via `gh auth login`
- [Claude Code](https://docs.anthropic.com/en/docs/claude-code) or any SKILL.md-compatible agent
- Git 2.30+

### Local pre-commit security hook

Install the repository's staged-secret gate in this checkout with one command:

```bash
bash scripts/install-hooks.sh
```

The installer requires Git and Python 3, makes `.githooks/pre-commit`
executable, and sets this checkout's worktree-specific `core.hooksPath` to
`.githooks`. Other linked worktrees are not opted in. The hook runs
`gi-secscan.py --staged` before each commit, preserving the scanner's output
and blocking the commit when it finds a secret or invalid policy. Verify the
installation with:

```bash
git config --worktree --get core.hooksPath
```

The installer is idempotent and will not replace a different hooks path. To
remove this hook configuration, run
`git config --worktree --unset core.hooksPath`. Like every local Git hook, it
can be bypassed with `--no-verify`; it protects contributors but does not
replace CI security checks. Review tracked hook changes before installing them.

### Project Structure

```
src/                        # SOURCE OF TRUTH — hand-edit here
├── skills/
│   ├── issue-creator/      # /issue-creator — create and normalize issues
│   │   ├── SKILL.source.md # Skill definition (the "code")
│   │   ├── templates/      # Issue templates (bug, feature, improvement)
│   │   └── references/     # Error messages, detailed patterns
│   ├── issue-analysis/     # /issue-analysis N — deep issue investigation
│   │   ├── SKILL.source.md
│   │   └── references/
│   ├── issue-resolver/     # /issue-resolver N — resolve issues end-to-end
│   │   ├── SKILL.source.md
│   │   └── references/
│   ├── issue-triage/       # /issue-triage — backlog analysis
│   │   ├── SKILL.source.md
│   │   └── references/
│   ├── issue-pr-review/    # /issue-pr-review — review, test, CI check, fix, merge
│   │   ├── SKILL.source.md
│   │   └── references/
│   ├── auto-pilot/         # /auto-pilot — triage, resolve, review, merge loop
│   │   ├── SKILL.source.md
│   │   └── references/
│   ├── plan-to-issues/     # /plan-to-issues — plan or conversation → epic + issues
│   │   ├── SKILL.source.md
│   │   └── references/
│   └── init-idd/      # /init-idd — config generator
│       ├── SKILL.source.md
│       └── references/
└── shared/
    ├── agents/             # Shared agent definitions used by multiple skills
    ├── scripts/            # stdlib-only Python helpers (28 × gi-*.py)
    └── references/         # Shared reference files copied into each citing skill

scripts/                    # Repo tooling (not the shared-script closure)
├── build.sh                # Thin entrypoint → calls build.py
├── build.py                # Deterministic builder (src/ + docs/ → skills/ + dist/)
├── build/                  # The build package build.py fronts (closure, emit, validation)
├── coverage-run.sh         # Coverage over shared Python script entry points
├── install-hooks.sh        # Local pre-commit security hook installer
├── idd-lint.py             # IDD Spec linter (no LLM, stdlib-only)
├── skill-budget.py         # Per-skill bundle size budgets (check / ratchet)
├── skill-budgets.json      # Recorded bundle size ceilings
├── surface-count.py        # Moving-part counts held to their record (check / ratchet)
├── surface-counts.json     # Recorded surface counts
├── idd-cost-counters.py    # Deterministic cost counters for eval runs
├── package-codex-plugin.py # Build and verify the Codex plugin submission ZIP
├── gi-model-refresh.py     # CI-only CursorBench model-data freshness gate
└── verify_flattened_skills.sh  # URL-aware self-containment check

docs/                       # Single docs tree: runtime docs bundled into skills + human-only project docs
tests/                      # Integration test scripts
```

### Build Workflow

`src/` is the single source of truth. `skills/` is the committed install surface — for `asm`, manual copies, and the Claude Code plugin (`skills/` is the plugin root; the root `.claude-plugin/marketplace.json` pins it to the release tag) alike; `dist/` is a gitignored staging area the build verifies before promoting to `skills/`.

### Testing

Each skill should be tested against a real (or test) GitHub repository:

1. Install the skill locally in Claude Code (or load this checkout's `skills/` as a plugin for one session: `claude --plugin-dir skills`)
2. Run the skill against a test repo with known issues
3. Verify the terminal output matches expected patterns from `DESIGN.md`
4. Check that the skill never parses `gh` text output

The automated suite is `tests/*.sh` and needs no test repo at all — those scripts assert on `src/`, `docs/`, and the built `skills/`. `.github/workflows/dist-check.yml` is the authoritative list of what runs and in what order; run one locally with `bash tests/<name>.sh`, or all of them with `git ls-files 'tests/*.sh' | xargs -n1 bash`. A new test is not done until it has a named step in that workflow — `tests/test-build-script.sh` (T9) fails otherwise.

## Commit Conventions

We use [Conventional Commits](https://www.conventionalcommits.org/):

| Prefix | Use |
|--------|-----|
| `feat:` | New skill capability or feature |
| `fix:` | Bug fix in a skill |
| `docs:` | Documentation changes |
| `refactor:` | Skill restructuring without behavior change |
| `test:` | Adding or updating tests |
| `chore:` | Maintenance (CI, config, dependencies) |

Examples:
```
feat(issue-creator): add batch creation mode (#12)
fix(issue-resolver): handle missing labels gracefully (#34)
docs(readme): add triage workflow example (#56)
```

## Branching Strategy

Branch from `main` (stable, releasable) as `feat/N-…`, `fix/N-…`, `docs/N-…` or `refactor/N-…` and merge back into `main`.

| Prefix | When | Example |
|--------|------|---------|
| `fix/` | bug | `fix/42-mobile-auth-redirect` |
| `feat/` | feature | `feat/15-dark-mode-toggle` |
| `refactor/` | improvement | `refactor/8-cleanup-auth-module` |
| `docs/` | documentation | `docs/23-update-api-reference` |
| `test/` | tests | `test/31-add-auth-unit-tests` |
| `chore/` | maintenance | `chore/50-update-dependencies` |

## Pull Request Process

Fill in the PR template, link the issue (`Closes #N`), get tests passing and docs updated, then request review; merge to `main` after approval.

1. Fill in the PR template completely
2. Add tests for new functionality
3. Update docs if your change affects user-facing behavior
4. One approval required before merge

## Coding Standards

Authored work is SKILL.md, references, templates, and the stdlib helpers under `src/shared/scripts/` (`src/shared/scripts/gi-config.py:3`):

- **`gh` CLI calls** — data-reading calls carry `--json` with explicit fields, and their JSON is read from stdout only, never merged with stderr (`docs/platform-github.md`, driver rule 1; checked by T7 and T9 in `tests/test-agent-text-rules.sh`)
- **Terminal output** — follow the symbol vocabulary and formatting rules in `DESIGN.md`
- **Error messages** — follow `docs/terminal-style.md` → *Error Format* (checked by T8)
- **Skills are isolated** — no cross-skill imports or shared state
- **Templates** — include the `<!-- idd:normalized v1 -->` marker

## Code of Conduct

This project follows the [Contributor Covenant Code of Conduct](CODE_OF_CONDUCT.md). By participating, you agree to uphold this code.

## Questions?

Open a [discussion](https://github.com/luongnv89/idd/discussions) or file an issue. We're happy to help!
