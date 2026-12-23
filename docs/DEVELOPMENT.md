# Development Guide

## Prerequisites

- [GitHub CLI](https://cli.github.com) (`gh`) 2.0+ — authenticated via `gh auth login`
- [Claude Code](https://docs.anthropic.com/en/docs/claude-code) or any SKILL.md-compatible agent
- Git 2.30+

## Dependencies

Stdlib-only Python and no third-party package manifest are enforced by `tests/test-agent-text-rules.sh` (T5).
`gi-config.py` may import PyYAML if the interpreter already has it; that is optional and undeclared — the vendored restricted YAML
parser is the always-available path.

Reconfirmed at epic #363 close; `MODERNIZATION_PLAN.md` and `MODERNIZATION_REPORT.md` were never committed.

## Local Setup

1. Clone the repository: `git clone https://github.com/luongnv89/idd.git && cd idd`

2. Install skills locally: `asm install https://github.com/luongnv89/idd` (recommended; add `--skill issue-resolver` for one skill), the Claude Code plugin
   `claude --plugin-dir skills` (this checkout, one session, no install), or the manual-copy fallback `cp -r skills/issue-resolver ~/.claude/skills/`.
   Each top-level `skills/<name>/` package is a self-contained SKILL.md tree with the shared agents bundled inside it (`references/agents/`), so it runs on any SKILL.md-compatible tool — for tools other than Claude Code, copy into that tool's skills directory (e.g. `~/.codex/skills/`). No build step is needed since `skills/` is committed. Optional Claude Code extra: `./scripts/build.sh && cp dist/agents/*.md ~/.claude/agents/` registers the shared subagents natively; other tools use the bundled copies. See [README → Install](../README.md#install).

   **Pi (pi-subagents):** `./scripts/build.sh` also regenerates committed `.pi/agents/*.md` from `src/shared/agents/` (role-only `display_name`, no persona labels). Enable `npm:@tintinweb/pi-subagents` in Pi settings, then either work from this repo (project agents) or copy to your global agent dir:
   `cp .pi/agents/*.md ~/.pi/agent/agents/`
   Restart the Pi session after updating agent files. Skills still recommend spawning reviewers with `description` + prompt only (no `subagent_type`); if you use `subagent_type: code-reviewer`, the UI shows `.pi/agents/` `display_name`.

3. Verify setup: `gh auth status` (must be authenticated) and `gh --version` (must be 2.0+).

## Build Flow

`src/` is the single source of truth. Top-level `skills/` is the committed install surface; `dist/` is a gitignored staging area (`dist/skills/` is verified then promoted to `skills/`; `dist/agents/` holds the optional standalone Claude Code subagent definitions).

```mermaid
graph LR
    SRC["src/<br/>(authored)"] -->|"./scripts/build.sh"| DSK["dist/skills/<br/>(gitignored, verified)"]
    DSK -->|"promote on verify pass"| RSK["skills/<br/>(committed root install index)"]
    SRC -->|"./scripts/build.sh"| DAG["dist/agents/<br/>(gitignored, optional)"]
    SRC -->|"./scripts/build.sh"| PAG[".pi/agents/<br/>(committed, Pi)"]

    style SRC fill:#4CAF50,color:#fff
    style RSK fill:#2196F3,color:#fff
```

The same build emits local-only flattened packages in gitignored
`internal-skills/` from `src/internal-skills/`. Load `internal-skills/idd-doctor/`
to run the doctor; do not load the authored source. Both public and internal
stages must pass verification before either canonical tree is promoted.
For a retained inspection copy use the driver: `python3 scripts/build.py --out /tmp/idd-public --no-root-skills --internal-out /tmp/idd-internal`.

Public installs use remote ASM, the tagged plugin, or local `skills/` only; a recursive scanner over the whole built checkout also sees
internal packages, since gitignore is not a discovery filter.

### Skill bundle size budgets (issue #466)

Every emitted bundle under `skills/<name>/` has a byte budget, and CI enforces it. Budgets and the current measurement of each bundle live in one committed file, `scripts/skill-budgets.json`, and `scripts/skill-budget.py` checks and ratchets them.

- **What is measured** — the bundle's prompt surface: every regular file under `skills/<name>/`, summed in bytes, except `docs/README.md` (never auto-loaded), `references/scripts/**` (executed, not read), `*.json` data files (script-read; issue-creator's `model-data.json` is rewritten weekly by the model-data refresh bot), and dotfile or `__pycache__` paths. Symlinks are not counted. `idd-doctor` builds into local-only `internal-skills/`, outside this public-surface budget.
- **The headroom rule** — a budget is at most `measured + headroom_bytes` (1024 today). CI fails when a bundle grows past its budget, when a recorded `measured` is not the current size, and when a bundle shrank by more than the headroom without its budget being lowered.
- **After any change that touches `skills/`**, rebuild and ratchet, then commit both `skills/` and `scripts/skill-budgets.json`:

  ```bash
  ./scripts/build.sh && python3 scripts/skill-budget.py --ratchet
  ```

  `--ratchet` refreshes every `measured`, lowers each budget to `min(budget, measured + headroom)`, adds new skills, and drops removed ones. It **never raises** a budget: a bundle over its ceiling stays over, and `--ratchet` exits 1.
- **Raising a budget is a deliberate hand edit.** Set that skill's `budget` to a value at or above its measured size, run the ratchet command above (it clamps the budget back to `measured + headroom`), commit both files, and justify the growth in the PR.
- **Check locally** with `python3 scripts/skill-budget.py` (`--check` is the default; `--json` prints the table as JSON). The CI step is `tests/test-skill-bundle-budget-466.sh`.

Issue #558 adds two more budgets per skill and a cap on growth between releases. All three are checked by the same script and the same CI step.

- **SKILL.md ceiling** — `skills.<name>.skill_md` records the bytes of the built `skills/<name>/SKILL.md` (`measured`) and its ceiling (`budget`). SKILL.md is the one file every run of a skill loads in full, so it has its own ceiling inside the bundle budget.
- **Always-read budget** — `skills.<name>.always_read` records the files SKILL.md tells the agent to read unconditionally (`files`, sorted), their summed bytes (`measured`) and the ceiling (`budget`). A line of the built SKILL.md points at a file when it says "read `references/x.md` now", "… first" or "… once" (a parenthesis may sit between the path and that word); or names a `references/….md` path and later on the same line says "read it now", "read it first" or "read it once", where the nearest path before those words is the one meant; or says "read the *Section* in `references/x.md`" (an emphasised section name, then the path). The first and last forms may list several paths joined by commas or "and" ("read `references/a.md` and `references/b.md` now"), and every listed file counts. Matching ignores case. A plain "Read `references/x.md`", "First read …", "now reads" and "Sync now?" are not pointers. Matching is per line and on the wording only, so the figure can err both ways: a pointer inside a conditional sentence still counts (high), and an unconditional read worded any other way is not counted (low) — for example a plain "Read `references/x.md`", such as the agent-prompt pointers in issue-pr-review and issue-analysis, or a pointer split across two lines. Each file counts once per skill. A skill with no pointer records `files: []` and `measured: 0`.
- **Same rules, same headroom.** Both figures follow the bundle rules with the same `headroom_bytes`: over budget fails, slack beyond the headroom fails, a stale `measured` fails, and `--ratchet` lowers a ceiling but never raises one. Raise one by hand the same way: set `skill_md.budget` or `always_read.budget`, then ratchet. Two more failures apply to `always_read`: a pointer to a file that is not in the bundle, and a detected file set that differs from the recorded `files` (the ratchet rewrites it). An entry that lacks either field fails `--check` and names the ratchet command.
- **Growth cap** — a bundle more than 2% larger than its `measured` at the last release tag fails, unless the change log exempts it. Exactly +2% passes, and a skill the tagged file does not name is new and uncapped. The script does not run git, so the caller extracts the tagged budgets file:

  ```bash
  tag="$(git tag --list 'v[0-9]*.[0-9]*.[0-9]*' --sort=-v:refname | head -1)"
  git show "${tag}:scripts/skill-budgets.json" > /tmp/tag-budgets.json
  python3 scripts/skill-budget.py --baseline /tmp/tag-budgets.json --baseline-tag "$tag"
  ```

  Only `skills.<name>.measured` is read from the baseline, so a tagged file older than #558 still loads.
- **Change-log row** — the exemption is a table row in the `## Change log` section of `docs/VALUES.md` (`--changelog FILE` reads another file). The section runs from that heading to the next heading of the same or a higher level. A row exempts a skill for a tag when it holds both the skill name and the tag as whole words, in any column:

  ```markdown
  ## Change log

  | Date | Item | Change | Requested by |
  |------|------|--------|--------------|
  | 2026-11-12 | issue-pr-review | Growth-cap exemption against v0.27.0: … | maintainer |
  ```

  `issue-pr-review-x` does not name `issue-pr-review`, and `v0.27.01` does not name `v0.27.0`. A row outside the section, a row for another tag and a row for another skill exempt nothing. An absent or unreadable `docs/VALUES.md`, or one with no `## Change log` section, means no exemption. `docs/VALUES.md` changes only on the maintainer's request, so ask before adding a row.
- **In CI** the `drift` job fetches the release tags before the budget step and sets `IDD_REQUIRE_RELEASE_TAG=1`, so a checkout where no tag resolves fails. The fetch is forced (`+refs/tags/v*:refs/tags/v*`): on a release-tag push the checkout step writes that tag as a lightweight one, and an unforced fetch refuses to replace it. Without the variable (a local clone with no tags, or the model-data refresh workflow) the test prints a `⚠` line and skips the growth case.
- **Exemptions for v0.27.0.** `issue-pr-review`, `issue-resolver` and `auto-pilot` grew past 2% on `main` between `v0.27.0` and the cap's introduction in #558; `auto-pilot` crossed the line when #588 merged on 2026-11-12, before the cap landed. `docs/VALUES.md` carries one change-log row for each, approved by the maintainer on 2026-11-12. The test supplies no row of its own: it reads the committed `docs/VALUES.md` and nothing else, so removing any of the three rows turns the growth case red. The rows stop mattering at the next release tag, which resets the baseline.

### Surface counts (issue #563)

Seven counts of the authored tree are recorded in one committed file, `scripts/surface-counts.json`, and `scripts/surface-count.py` compares the tree with it. CI fails when a count differs from its record.

- **What is counted** — every walk is sorted, skips dotfile and `__pycache__` paths, and ignores symlinks.
  - `skills` — directories directly under `src/skills/` and `src/internal-skills/` that hold a `SKILL.source.md`.
  - `scripts` — `src/shared/scripts/*.py`.
  - `script_lines` — the newline characters in those files, summed (`wc -l`).
  - `config_keys` — the leaf keys of the Full Schema block of `docs/config-schema.md`, as dotted keys. The block is parsed by `load_schema()` of `src/shared/scripts/gi-config.py`, the parser the skills use.
  - `flags` — for each skill, the distinct `--flag` tokens in the inline-code spans of its `SKILL.source.md` that start with that skill's own slash command, such as `` `/issue-triage --limit N` `` in issue-triage's file. The per-skill numbers are summed, so one flag name on two skills counts twice. A flag in prose, or in a span that starts with anything else, is not counted.
  - `gate_headings` — Markdown headings (`#` to `######`) outside fenced code blocks, in every `.md` file under `src/`, whose text holds the whole word `gate` or `gates` in any case. `Gated` does not count.
  - `gh_call_files` — files under `src/` that carry at least one `gh` call, as the build's catalog lint defines one (*Tracker calls and the catalog*, below). `scripts/surface-count.py` loads that definition from `scripts/build/gh_catalog.py`, so the count and the lint cannot disagree.
- **A rise needs a hand edit.** When a count is above its record, set that number in `scripts/surface-counts.json` to the new count by hand, commit it in the same PR, and say in the PR what the new part replaces or which step it removes (`docs/VALUES.md`, SI8). `--ratchet` **never raises** a record: it reports the rise and exits 1.
- **A drop is one command.** When a count is below its record, lower the record and commit the file:

  ```bash
  python3 scripts/surface-count.py --ratchet
  ```

  `--ratchet` lowers every record above its count, adds a count that has no record, and drops a record for a count the script no longer measures.
- **Check locally** with `python3 scripts/surface-count.py` (`--check` is the default; `--json` prints the result as JSON; `--root DIR` measures another tree). The script reads the working tree and the counts file and nothing else: it does not run git and needs no base ref. The CI step is `test-surface-counts-563`, which runs `tests/test-surface-counts-563.sh`. The same test fails when `CLAUDE.md` or `AGENTS.md` does not list a shared script in its `src/shared/scripts/` tree.

### Tracker calls and the catalog (issue #566)

The `gh` catalog lint is `scripts/build/gh_catalog.py`, run by `scripts/build.sh` against the *Operation catalog* of `docs/platform-github.md`.

- **When the build fails**, it lists every `file:line` and form with no row. Add the form to the closest table in the catalog, keeping the row terse: the catalog's runtime digest ships in every public skill, so each added byte moves the `platform-github.md` pin in `scripts/build/common.py` (`DOC_DIGEST_EXPECTED_BYTES`), the per-skill budgets in `scripts/skill-budgets.json`, and the bundled-doc budget in `tests/test-bundled-doc-slimming-249.sh`.
- **The count of files with calls is ratcheted** as `gh_call_files` in `scripts/surface-counts.json` (*Surface counts*, above). A new file with a `gh` call raises it, which is a hand edit; a file that stops calling `gh` lowers it with `--ratchet`.

### Codex plugin (issue #489)

The build derives `skills/.codex-plugin/plugin.json` from the canonical release
identity in `src/plugin/plugin.json` and presentation-only `src/plugin/codex.json`.
The overlay has no independent version. Both providers share the eight built skill
folders and `.claude-plugin/icon.png`. The Codex compatibility manifest uses
an explicit `skills` array listing each built skill directory. Codex 0.160.0
loads these as `idd:<skill>`; a root `"./"` entry installs but discovers no skills.

Update the existing
release metadata together, then run `bash scripts/build.sh` and commit both the
skills and generated catalog. Never edit a second pin manually. Custom `--out`
builds emit their catalog under that output and do not promote it; the standard
build promotes both outputs after verification. Direct `build.py` promotion also
copies the catalog. CI checks tracked changes and untracked generated files.

Run `bash tests/test-codex-plugin-489.sh` for manifest, release parity, fresh build, contained assets and deterministic ZIP checks.
Build a submission artifact with `python3 scripts/package-codex-plugin.py --output /tmp/idd-codex-plugin.zip`.
See [Codex plugin submission](codex-plugin-submission.md) for local preview, release timing and the owner’s remaining portal steps.
The packaging command creates no tag; v0.25.0 is the first tag that contains Codex support.

### Claude Code plugin (issues #469, #492)

The repo root is the marketplace; the plugin is the committed `skills/` tree. `.claude-plugin/marketplace.json` lists one plugin, `idd`, with a `git-subdir` source: this repo, `"path": "skills"`, at the release tag (`"ref": "vX.Y.Z"`). An install therefore fetches only the tagged release's `skills/` folder (about 4.2 MiB at v0.35.0), never `src/`, `tests/`, `docs/`, the website or whatever `main` holds. Users install with `claude plugin marketplace add luongnv89/idd` and `claude plugin install idd@idd` (see [README → Install](../README.md#install)).

- **The marketplace entry also says `"skills": "./"`.** It lets a tag whose `skills/` has no manifest (v0.22.0 and earlier) load every skill, and it is harmless once the tag carries one.
- **Try it locally** with `claude --plugin-dir skills`, which loads this checkout's `skills/` as the `idd` plugin for one session, and `claude --plugin-dir skills plugin details idd`, which lists the components the plugin ships.
- **Plugin README.** `src/plugin/README.md` is emitted byte-identical to `skills/README.md`, the plugin folder's README. The [Claude plugin directory](https://claude.com/docs/plugins/pre-submission-checklist) blocks a plugin without a README of at least 40 words in the plugin folder and shows it as the listing description, so it must disclose everything the plugin runs, sends, or stores. Update it whenever a skill gains a new network call, write location, or destructive action. `tests/test-plugin-manifest-469.sh` (S11) checks the copy and the word count. `src/plugin/icon.png` is emitted to `skills/.claude-plugin/icon.png`, the listing icon (S12: square PNG, 512–2048 px, under 2 MB). The directory reads the icon only on the first save or submission, so replacing the file later does not change the listing.
- **Release checklist.** The release commit bumps five version strings together: the first `## vX.Y.Z` heading in `CHANGELOG.md`, the README version badge, `version` in `src/plugin/plugin.json` (then rebuild, so `skills/.claude-plugin/plugin.json` follows), the marketplace entry's `version`, and the entry's `ref` (`vX.Y.Z`). `tests/test-plugin-manifest-469.sh` fails when any of them disagree. Record what a run cost in the same commit: run `python3 scripts/idd-lint.py stats --no-github`, then add a `## vX.Y.Z` section to [`release-costs.md`](release-costs.md) with the median `tokens` it prints for each flow (`issue-resolver`, `auto-pilot`), or `no data` where no run reported a count; the same test (S13) fails without that section. In the same commit, record which review rules fired: from the *Rule hits* section of that `stats` run, add a `## vX.Y.Z` section to [`rule-hits.md`](rule-hits.md) with the reviewed runs and the zero-hit IDs. A rule with zero hits in each of the last three sections that had reviewed runs is a pruning candidate, and a human decides each one (keep, reword or prune) in that section's table; "no hits" means never reported at or above the reviewer's confidence threshold. Standalone `/issue-pr-review` writes no run-log row, so its reviews are not counted. Push the tag and the commit together, `git push --atomic origin main vX.Y.Z`, so the marketplace on `main` never names a tag that does not exist yet. Existing installs move to the slimmer layout on the first `claude plugin update idd@idd` after that release. The Claude plugin directory listing tracks a pinned tag, so after pushing the tag, change the tracked tag to `vX.Y.Z` on the plugin's page at https://claude.ai/directory/manage.
- **CI** runs the same test with a pinned `claude` CLI (`IDD_PLUGIN_REQUIRE_CLI=1`). It checks `claude plugin validate` on both manifests, `plugin details` against `src/skills/`, and an end-to-end install: a throwaway repo holding this `skills/` tree plus decoy root files, installed through the real marketplace entry, must leave only the skills and the manifest in the plugin cache. Without `claude` on `PATH`, the test skips the CLI checks locally and prints a `○` line.

## Making Changes

Clone the repo and install skills → edit the skill → update `error-messages.md` (if new errors) → test against a real GitHub repo → verify terminal output matches `DESIGN.md` → submit a PR.

### Editing a Skill

Skills live in `src/skills/<name>/SKILL.source.md` (internal-only skills under `src/internal-skills/<name>/`). Hand edits go in `src/` only — never edit `skills/` directly. When editing:

1. Read the existing SKILL.md fully before making changes
2. Follow the terminal output patterns in `DESIGN.md`
3. Data-reading `gh` commands carry `--json`, and their JSON is read from stdout only (`docs/platform-github.md`, driver rule 1)
4. Update `references/error-messages.md` if adding new error cases
5. Test against a real GitHub repository

### Shared references

A reference that every skill ships unchanged is authored once at `src/shared/references/<name>.md`. Today these are `run-stats.md` and `self-improve.md`, which every skill ships, and `practice-packs.md` with the eight `practice-*.md` checklists, `static-checks.md` and `discovered-issues.md`, which issue-resolver and issue-pr-review ship, and `resume-cut-off.md` and `stage-file.md`, which issue-analysis, issue-triage, issue-creator and plan-to-issues ship.

- **Add** one by dropping a flat, lowercase-hyphen `.md` file there, citing it as `references/<name>.md` from each skill that needs it, and adding that path to the skill's *Bundled dependency precheck* list. No build change is needed.

### Adding Error Messages

Each skill has `references/error-messages.md`. Every `✗` block carries a `To fix:` line; `Docs:` is optional (`docs/terminal-style.md` → *Error Format*, checked by T8 in `tests/test-agent-text-rules.sh`):

```
✗ Short error description

  To fix:  <actionable command>
  Docs:    <url to relevant documentation>
```

### Modifying Templates

Issue templates are in `src/skills/issue-creator/templates/`. Each template must:
- Include the `<!-- idd:normalized v1 -->` marker
- Use intent-only sections: Type, Description, Screenshots, Acceptance Criteria, the optional Constraints (reporter-stated non-goals, invariants and limits only), Metadata

## Testing

The automated suite is `tests/*.sh` — shell scripts that assert on `src/`, `docs/`, and the built `skills/`. They need no GitHub repo and no setup.

`.github/workflows/dist-check.yml` is the authoritative list of what runs and in what order: one named step per script, source-level checks first, then `./scripts/build.sh` and the drift gate, then the checks that read the build output. `tests/test-build-script.sh` (T9) fails if any `tests/*.sh` is missing from that workflow, so a new test is not "done" until it has a step there.

Run one test with `bash tests/test-build-script.sh`; run all with `git ls-files 'tests/*.sh' | xargs -n1 bash`.

`tests/README.md`, `tests/README-sprint2.md`, and `tests/README-sprint3.md` are something else: manual, human-driven test cases that do need a scratch GitHub repo.

### Property tests for fixed bugs

A regression test pins the one input a bug was reported with. `tests/properties/prop_<fix>_<slug>.py` states the general rule that bug broke and checks it on seeded random inputs, using the stdlib harness `tests/lib/proptest.py`. `tests/test-bug-properties.sh` runs every file.

Each file declares `FIX` (the fix's commit on `main`) and `FILES` (the files that commit changed and the property exercises), loads code only through `load()` or `proptest.ROOT`, and has a property for each side of the fix: the bad input is refused, the good input is still accepted. A property fails only through `assert`, so the harness can tell a falsified rule (exit 1) from a property that could not run (exit 2).

After adding or changing one, check that it fails without the fix: `python3 tests/properties/verify_revert.py tests/properties/prop_<fix>_<slug>.py`.

The tool undoes the fix in a temp copy of the tree and expects exit 1 there. It reverse-applies the commit's diff; where the code has been refactored since, the file's `REVERT_SUBS` undoes the fix by hand. It needs the full git history, so CI does not run it. A fix that is still in review has no commit on `main` yet: the review's red-at-base check covers it, and its property file follows once the fix is merged.

### Anchor markers (assert on contracts, not on sentences)

The anchor convention (regions, spans, helpers, polarity-bearing stems) is defined in the header of `tests/lib/anchors.bash`. A skill split across its body and per-step references is read back in reading order with `tests/lib/flat.bash` (`skill_flat`); `tests/lib/skill_flat.py` holds the splice map and changes in the same commit as a move (`docs/decisions/shared-contract-pin-artifact.md`, *D3 superseded*).

Migrated onto `tests/lib/anchors.bash` (heading extracts are `anchor_span` /
`anchor_region`; remaining assertions are machine tokens, polarity-bearing
stems, or behavioral checks):

- `tests/test-followup-context-285.sh` and `tests/test-subagent-context-256.sh` (#358 / PR #395)
- `tests/test-autopilot-triage-cache-258.sh`
- `tests/test-qa-handoff-255.sh`
- `tests/test-analysis-reuse-254.sh`

Remaining `tests/*.sh` files that still grep skill markdown without `anchors.bash` are **deferred**, not forgotten:

- Structural/build suites (`test-build-script.sh` and kin) assert install/build shape, not wording; script/schema suites (`test-scripts-*.sh`, `test-config-schema-38.sh`) already pin tokens.
- Sibling feature suites (remaining `test-autopilot-*.sh`, `test-issue-*.sh` and similar) are true prose-coupling: migrate one named cluster per PR, not the whole inventory.

Open a new tracker when the next cluster is picked; do not retarget this paragraph at a closed issue.

### The governed artifact is the skill package (issue #426)

The anchor must be unique across the whole package, so a contract that moves
between files keeps its assertion and a contract duplicated into two files still
fails. Bundled `references/agents/`, `references/docs/` and `references/scripts/`
are **outside** the package: they are copies of sources under `src/shared/` and
`docs/`, and a copy is not a second contract site. `/idd-doctor` is governed
by `src/internal-skills/idd-doctor/` and its local-only built counterpart
`internal-skills/idd-doctor/` (decision #434), not by a synthesized rename.

Keep the **file** form where the contract's subject genuinely is placement —
ordering, adjacency, or a gate that must be restated at each site that applies
it. `tests/test-qa-handoff-255.sh` T20 is the worked example: the `tests=` skip
is decided independently at Step 2 and at Step 4, so each site must carry the
whole three-part AND, and the assertion stays file-scoped on purpose.

Relocation is bounded. Prose may leave a SKILL body — taking its anchor and its
assertions with it — only when the material is **conditional at run time**.
Material the body gates with *read it now* is loaded on every run, so moving it
shrinks `wc -w` and shrinks nothing else. See
[`docs/decisions/shared-contract-pin-artifact.md`](decisions/shared-contract-pin-artifact.md)
for the rule, the per-skill measurement behind it, and the recorded exception.

### Behavioral eval harness

`evals/` is a hermetic, network-free behavioral suite for skill *outcomes* (issue bodies, PR bodies, branch/commit names, `runs.jsonl` records). Cases run a deterministic subject under a PATH-fronted `gh` record/replay shim (`evals/harness/gh_shim.py`), then grade artifacts with `scripts/idd-lint.py` and `src/shared/scripts/gi-runlog.py` — not prose greps of skill source.

Run one case with `bash evals/harness/run_eval.sh evals/cases/issue-creator/basic`; the suite is `tests/test-eval-harness.sh`, `test-eval-creator.sh`,
`test-eval-resolver.sh`, `test-eval-pr-review.sh`, `test-eval-plan-to-issues.sh` and `test-eval-promotion-517.sh`.

No `gh` auth and no network. `EVAL_RECORD=1` is for local cassette capture only and is fail-closed in `run_eval.sh` / CI. How to add cases, cassette format, and grading: [evals/README.md](../evals/README.md).

Real-agent behavior is measured outside this hermetic suite, in the opt-in promotion lane (`evals/harness/agent_eval.py`, never run in CI): held-out tasks, private rubrics, leak checks, blind grading and recorded provenance — see [evals/README.md → Promotion lane](../evals/README.md#promotion-lane-real-agent-opt-in).

To check a skill change against work IDD already shipped, replay closed issues: [replay-set.md](replay-set.md) picks them (closed as done, acceptance criteria, a merged PR whose verification table is all `pass`, not flagged by the `/auto-pilot --stats` look-back, spread across labels) and replays each from its merge base. It is a regression check, not a held-out one.

To measure the reviewer against real outcomes, use the PRs the look-back flags: [review-outcome-eval.md](review-outcome-eval.md) builds a set from PRs that were reverted, had their issue reopened or needed a follow-up bug fix, reviews each pre-merge head blind, and reports the catch rate for one reviewer commit (`scripts/review-outcome-eval.py`).

When testing manually, run the modified skill against a test repository, check that terminal output matches `DESIGN.md` and that GitHub issues/PRs are created correctly.

## Key Conventions

- **`gh` CLI** — data-reading calls carry `--json` with explicit fields, and their JSON is read from stdout only, never merged with stderr (`docs/platform-github.md`, driver rule 1; checked by T7 and T9 in `tests/test-agent-text-rules.sh`)
- **Terminal symbols** — `✓ ✗ ● ◆ ⚡ ⚠ ○` per `DESIGN.md`
- **No cross-skill state** — skills are fully isolated
- **Config loaded once** — `.idd.yml` is read at skill start, not per-step
- **Backup before edit** — always post a backup comment before modifying an issue

## Maintaining the issue-resolver skill catalog

`src/skills/issue-resolver/references/skill-index.md` is hand-maintained, and
SKILL.md reads it at Step 3, so never inline the catalog back into SKILL.md.
The file is the swappable candidate list (re-pointing it is a contents swap, not a step-logic change). Refresh it from the upstream skill list:
`gh api 'repos/luongnv89/skills/git/trees/HEAD?recursive=1' --jq '.tree[] | select(.path | test("/SKILL\\.md$")) | .path'`

Then re-group the upstream skills by lifecycle phase from each `skills/<name>/SKILL.md` frontmatter `name:` + `description:`.
Skill names are the runtime-detection contract, so keep them exactly matching the upstream directory names.

## Measuring auto-pilot's body-snapshot budget

Measure `/auto-pilot`'s body-returning `gh` reads by issue and by boundary/reason (resolution, mutation, review), never by total `gh` calls:
the resolver's non-body `state,comments,updatedAt` probe preserves its 0a stops and 0h freshness check and is not a body read.

## File Reference

`CLAUDE.md` points to `DESIGN.md`, `docs/config-schema.md` (which defines `.idd.yml`) and `docs/ARCHITECTURE.md`, which leads to
`src/skills/*/SKILL.source.md`, with error messages in `src/skills/*/references/` and issue templates in `src/skills/*/templates/`.

| File | Purpose |
|------|---------|
| `CLAUDE.md` | Project conventions for AI agents |
| `DESIGN.md` | Terminal output style guide |
| `docs/run-log-schema.md` | `.idd/runs.jsonl` run-log schema (fields, append rules, single-writer) |
| `docs/naming-conventions.md` | Branch / commit / PR / issue naming |
| `docs/sample-normalized-issue.md` | Example normalized issue (intent-only) |
| `docs/ARCHITECTURE.md` | System design, data flow, durable-memory model |
| `docs/migrating-from-gitissue.md` | Upgrade path from the legacy `gitissue` names to `idd` — project doc, not bundled |
| `CHANGELOG.md` | Per-release notes |
| `.claude-plugin/marketplace.json`, `src/plugin/plugin.json` | Self-hosted Claude Code marketplace (git-subdir source `skills/`, pinned to the release tag) and the plugin manifest source the build emits to `skills/.claude-plugin/plugin.json` (issues #469, #492) |
| `src/internal-skills/idd-doctor/SKILL.source.md` | Read-only health check — run before submitting a PR |
