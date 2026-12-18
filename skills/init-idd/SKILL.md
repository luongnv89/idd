---
name: init-idd
description: "Generate a .idd.yml by auto-detecting a repo's stack, test runner, and size. Use to init, setup, or configure IDD Stack, or set up IDD. Don't use for editing an existing .idd.yml, creating issues (use /issue-creator), or plain git/npm init."
license: MIT
metadata:
  version: 0.8.0
  author: "Luong NGUYEN <luongnv89@gmail.com>"
  effort: low
  compatibility: "Requires git. No GitHub CLI or authentication needed — generates a local config file only."
---

# /init-idd

Initialize IDD Stack for the current repository. Scans the codebase to detect language, framework, test runner, and repo size, then generates a `.idd.yml` config file with project-specific defaults.

**Invocation**: `/init-idd` — interactive. `/init-idd --auto` (or `IDD_AUTO_MODE=1`) — no prompts; an existing `.idd.yml` is kept.

## When to Use

- **Do** run this skill the first time a repository starts using IDD Stack, or when the existing `.idd.yml` is outdated after a stack migration.
- **Do** treat it as idempotent for the "already exists" path — merge or overwrite based on user confirmation.
- **Avoid** running it every session — it is a one-time setup skill.
- **Never** modify or delete files outside the repo root, and never commit anything (leave that to the user). Inside it, write only `.idd.yml` and the repo's own `.gitignore` (*Ignore Rule*).

## Instructions

1. Verify prerequisites (git repo present).
2. Make `.gitignore` ignore `.idd/cache/` (*Ignore Rule* — every path).
3. Check for an existing `.idd.yml` (or legacy `.gitissue.yml`) and follow the merge path if found.
4. Scan the repository to detect language, framework, test runner, and size.
5. Suggest defaults based on detection.
6. Write `.idd.yml` to the repo root.
7. Print a report of detected values and next-step suggestions.

## Prerequisites

Before any operation, verify the environment. On failure, output the exact error from `references/error-messages.md` and stop.

1. Confirm git repository: `git rev-parse --git-dir`

That is the only prerequisite: no `gh`, GitHub authentication or remote is needed.

## Repo Sync

This skill runs **without** a repo sync: it writes only `.idd.yml` and `.gitignore` in the working tree, commits nothing, and needs no remote, so a `git pull --rebase` protects nothing here.

### Bundled dependency precheck

Verify that this skill's bundled template and reference files are present. If any are missing,
stop immediately and print:

```text
✗ Missing bundled dependency: {missing_file}

  To fix:  asm install https://github.com/luongnv89/idd --skill init-idd
           (or reinstall the full distribution)
  Plugin:  claude plugin marketplace add luongnv89/idd
           claude plugin install idd@idd
           (or: claude plugin update idd@idd)

  Then restart the agent session and re-run /init-idd.
```

Check these files relative to the skill's directory (the dirname of this SKILL.md):

- `templates/idd-template.yml` — canonical config template with all schema fields
- `references/error-messages.md` — complete error catalog with triggers and exact output
- `references/self-improve.md`
- `references/examples.md` — worked example runs
- `references/run-stats.md` — run-stats footer contract (shape, fields, unavailable marker)
- `references/review-contract.md` — report statuses, evidence, uncertainty, decision, format rule
- `references/merge-strategy-check.md` — optional post-write merge-settings check
- `references/detection-tables.md` — detection and derived-default tables for an unresolved field or an inline detect
- `references/existing-config.md` — existing or legacy config: prompt, merge rules, auto-mode default
- `references/docs/config-schema.md` — full configuration schema
- `references/docs/idd-methodology.md` — IDD methodology reference
- `references/docs/platform-github.md` — GitHub platform driver reference
- `references/docs/terminal-style.md` — terminal output style contract (symbols, output structure, table/error formats)
- `references/docs/context-threshold.md` — context-threshold check contract
- `references/scripts/gi-stack-detect.py` — language, framework, test-runner, and size detection

## Ignore Rule

Runs once the prerequisites pass, before the *Configuration Check*, so **every** later outcome — create, overwrite, merge, cancel, auto-mode cancel, and each `BLOCKED` stop — has run it. It creates `.gitignore` when absent, mirrors each legacy `.gitissue[/<x>]` line as `.idd[/<x>]`, then adds `.idd/cache/`; a line already present is never added twice. "Present" is a literal match against this repo's own `.gitignore` (trimmed, one leading `/` ignored; `.idd/` also covers the cache) — **never** `git check-ignore`: a global or `.git/info/exclude` rule must not stand in for the committed one. Run it exactly, with `sh`, from `git rev-parse --show-toplevel`: <!-- a:init-gitignore -->

```sh
# idd-gitignore
f=.gitignore; if [ ! -f "$f" ]; then : > "$f" && echo "created $f"; fi
has() { awk -v t="$1" 'function n(s) { gsub(/^[ \t]+|[ \t\r]+$/, "", s); sub(/^\//, "", s); return s }
  BEGIN { t = n(t); a = t; if (!sub(/\/$/, "", a)) a = a "/" }
  { l = n($0) } l == t || l == a || (l == ".idd/" && t !~ /^!/) { h = 1 } END { exit !h }' "$f"; }
add() { has "$1" && return 0
  [ -s "$f" ] && [ -n "$(tail -c 1 "$f")" ] && printf '\n' >> "$f"
  printf '%s\n' "$1" >> "$f" && echo "added $1"; }
m=$(awk '{ gsub(/^[ \t]+|[ \t\r]+$/, "") } /^!?\/?\.gitissue(\/|$)/ { sub(/\.gitissue/, ".idd"); print }' "$f")
printf '%s\n' "$m" | while IFS= read -r x; do [ -z "$x" ] || add "$x"; done
add .idd/cache/
```

Each `created` / `added` line is a change; none means `○ already ignored`. Any error output means the write failed: print *Could not update .gitignore* (`references/error-messages.md`) and continue — the config result stands. It feeds the `.gitignore:` report row.

## Configuration Check

This skill writes the config rather than loading it at start; it reads an existing file only for the context threshold below and the merge path. Check if `.idd.yml` already exists in the repo root before proceeding. **Capture the run clock in that same check:** chain the first shell as `…; ec=$?; date +%s >&2; exit "$ec"` and keep the stderr epoch as `run_started_epoch` — the check's exit stays intact, it costs no extra round trip, and it is what the *Run Stats Footer* (`references/run-stats.md`) measures `elapsed` from.

**Context threshold.** <!-- a:ctx-check --> Only when `compaction.enabled` is true (`references/docs/context-threshold.md`). This skill loads no config, so read `compaction.enabled` (default `true`) and `compaction.threshold.init-idd` (default `40`) from an existing `.idd.yml` when there is one, else use those defaults. Once, right after this check, compare the remaining-context figure the host placed in your context (none: skip silently, never estimate) with that threshold. At or below it, print the `⚠` line and a `/compact <focus>` line (skill and step only), then continue — no pause; auto mode prints only the `⚠` line.

### File does NOT exist — always create

When the file is missing (and no legacy `.gitissue.yml` stands in for it — *Legacy names*), create it without prompting, including when another skill invokes this one non-interactively.

```
○ No .idd.yml found — generating config...
```

Proceed directly to **Step 1 — Scan Repository**.

### File exists, or only a legacy `.gitissue.yml`

A legacy `.gitissue.yml` with no `.idd.yml` beside it **is** the existing config — **never** create a fresh file over either. Follow `references/existing-config.md`: the legacy-name rules, the overwrite / merge / cancel prompt, and auto mode's default (cancel).

---

## Step 1 — Scan Repository

Detect project characteristics by checking for specific files and directories.
That is file-existence and dependency-name lookup, not reasoning, so run
`references/scripts/gi-stack-detect.py` from the repo root (resolve the script path
relative to this SKILL.md exactly as the *Bundled dependency precheck* resolves
its list):

```bash
python3 references/scripts/gi-stack-detect.py --root .
```

Exit 0 prints one JSON object: `language`, `framework`, `test_runner` (each with
its `_source` file), `repo_size`, `file_count`, `file_count_source`,
`issue_templates`, a `derived` block carrying the Step 2 values
(`auto_test`, `test_timeout`, `stale_threshold_days`), `unresolved`, and the
`recipe` block that *Starter recipe* reads.

**`unresolved` is the LLM fallback trigger, and the only one.** It names the
fields nothing in the table matched. A `null` there is a real answer ("no marker
file is present"), not a failure — the script never guesses. For each field it
names, and *only* those, work it out yourself from `references/detection-tables.md`; leave every
resolved field exactly as the script reported it. `file_count_source` says
whether the count came from `git ls-files` or a filesystem walk; report the
count as given rather than re-deriving it.

Classify **every** outcome:

| Outcome | Meaning | Do |
|---------|---------|----|
| exit 0 | detected | use the output; resolve `unresolved` fields from `references/detection-tables.md` |
| exit 3 | invalid input — a bad `--root` or `--rules` file | **stop**; print the error from `references/error-messages.md` (*Stack detection failed*). Never degrade past exit 3 |
| script file absent | broken install, not a runtime problem | stop with the `✗ Missing bundled dependency` block above |
| no `python3`, exit 2, exit 4, unparsable stdout | environment problem | print `⚠ gi-stack-detect unavailable — detecting inline` and run the whole of `references/detection-tables.md` by hand |

---

## Step 2 — Suggest Defaults

The script's `derived` block already carries `resolve.test_timeout`,
`resolve.auto_test` and `triage.stale_threshold_days`. Only when Step 1 degraded,
compute them by hand from *Derived defaults* in `references/detection-tables.md`.
Everything else is customized from the base schema (see `references/docs/config-schema.md`):

### Framework-Specific Suggestions

Add inline `#` comments in the generated YAML when a framework is detected:

- **Next.js / Nuxt.js**: comment suggesting `resolve.test_timeout` may need increase for E2E tests
- **Django / Rails / Spring**: comment noting integration test suites may be slow
- **React / Vue / Angular**: comment about component test patterns

These are comments only — they do not change default values.

---

## Step 3 — Write Config

Write `.idd.yml` to the repo root. The file must include:

1. A header comment with detection results
2. Every field from the full schema (`references/docs/config-schema.md`)
3. Inline `#` comments explaining each setting
4. Framework-specific comments where applicable
5. Values customized per Step 2 logic
6. When Step 1 found `.github/ISSUE_TEMPLATE/`, this comment above `template:`:

```yaml
  # Note: .github/ISSUE_TEMPLATE/ found ({N} templates)
  # Set template to ".github/ISSUE_TEMPLATE" to use your existing templates
  template: default
```

### Template

Use the canonical template at `templates/idd-template.yml` — it contains every field from `references/docs/config-schema.md` with inline comments. At write time, substitute the placeholder tokens (`{language}`, `{framework}`, `{test_runner}`, `{repo_size}`, `{file_count}`, `{true_or_false}`, `{timeout_value}`, `{stale_value}`) with the Step 1 detection results and the Step 2 defaults. Read `templates/idd-template.yml` to see the exact field layout.

In **merge** mode, write the existing file's values plus the missing fields, per the *File exists* rules.

If the file write fails, output the error from `references/error-messages.md` and stop:
```
✗ Could not write .idd.yml

  To fix:  check file permissions in the repo root
  Check:   do you have write access? ls -la .
```

### Validate the written config (mandatory)

A write that succeeded is not a config that works. Before reporting success,
re-read the file just written and verify three things:

1. **It parses as YAML.** `python3 -c "import yaml,sys; yaml.safe_load(open('.idd.yml'))"` — or, when PyYAML is unavailable, `ruby -ryaml -e "YAML.load_file('.idd.yml')"`. If neither parser is available, print `○ Config validation skipped — no YAML parser available` and treat the validation check as `PARTIAL`, never `PASS`.
2. **No placeholder token survived substitution.** `grep -nE '\{(language|framework|test_runner|repo_size|file_count|true_or_false|timeout_value|stale_value)\}' .idd.yml` must return nothing. Any hit means Step 3 substitution missed a token.
3. **The `platform` key is present** — it is the driver selector every skill resolves on load, so a config without it is unusable.

On a parse error, a surviving placeholder, or a missing `platform` key, do **not**
report success. Print the matching error from `references/error-messages.md` (*Generated config failed
validation*), leave the file in place for inspection, and stop with `Result: BLOCKED`.

### Merge strategy check (optional)

After a validated write, run the two read-only repository-settings reads in
`references/merge-strategy-check.md`. That file defines when the check is
skipped, how `review.merge_method` is judged, and the `Merge settings:` report
row. The check never changes a repository setting and never changes `Result`.

### Starter recipe (optional)

After a validated write, read Step 1's `recipe` (absent after an inline
detect). When `starter` is non-null, print it as a fenced `json` block, then:

```
○ Review this starter, then commit it to {default_branch} as .idd-recipe.json.
  Skills read a recipe from the base ref only.
```

Print it, never write it (*When to Use*). A set `skip` (a recipe, or the
legacy `.gitissue-recipe.json`, already on the base ref; no root entry point;
no default branch) prints nothing. The `Recipe:` row is in
`references/review-contract.md`; it never changes `Result`.

---

## Step 4 — Report

Print the report below. `references/review-contract.md` defines each `Result`
status (`DONE`, `PARTIAL`, `BLOCKED`, `CANCELLED`) and what the `Evidence`,
`Uncertainty`, `Decision`, and `Next action` rows must carry. Print `✓` only for
a check that ran and passed.

**Then the run-stats footer.** Close with the *Run Stats Footer* — `references/run-stats.md` — `elapsed`, `tokens` only where the host reported a count (otherwise left out), `agents`, run cost only, `n/a` for anything else undetermined. It is the last thing printed at **every** terminal outcome, including a run that wrote no config — a failed prerequisite, a declined overwrite, or a scan that could not complete. This skill spawns no subagents, so `agents 0` is the determined value here, not `n/a`.

```
◆ Init IDD — setup complete
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄

  Result:            DONE — .idd.yml generated and validated
  Git repo:          ✓ pass
  Language:          ✓ {language} (from {file})
  Framework:         ✓ {framework} (from {file})
  Test runner:       ✓ {test_runner} (from {file})
  Templates:         ✓ {template_status}
  Repo size:         ✓ {size} ({count} files, via {file_count_source})
  Config:            ✓ generated .idd.yml
  Validation:        ✓ parses as YAML, no placeholders left, platform set
  Merge settings:    ✓ squash allowed
  Recipe:            ✓ starter printed (capabilities: {n})
  .gitignore:        ✓ added .idd/cache/
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Evidence:          gi-stack-detect exit 0; re-read with {parser}
  Uncertainty:       values from marker files; no test command run
  Decision:          No approval needed.

  Config: .idd.yml
  Next action: review and commit .idd.yml, then /issue-creator
```

A row whose check was skipped, warned, or ran in merge or overwrite mode prints its variant from *Row variations* in `references/review-contract.md`.

---

## Self-Improve

Optional, propose-only. With no user present to approve (a subagent, unattended, or test run), skip it: print nothing, open nothing. Otherwise, once the result is delivered, follow `references/self-improve.md`. Examples of a lasting mismatch here:

- **Style** — the user reworded the report rows or reshaped the generated `.idd.yml` comments or layout.
- **Environment** — `python3`, a YAML parser, or a stack marker the scan assumed was missing or different, and a workaround worked.
- **Behavior** — the user always changes the same generated value (e.g. `resolve.test_timeout`) right after the write.

---

## Example Runs

Full example outputs live in `references/examples.md` — read that file when debugging detection or merge behavior.

---

## Output Conventions

Terminal output follows the `references/docs/terminal-style.md` contract — symbols `● ✓ ✗ ◆ ⚡ ⚠ ○`, two-space indent, `┄` separators, URLs on their own line, ≤80 chars, one blank line between sections, static sequential output (no animation). Errors use the rich format from `references/error-messages.md`: `✗ what failed`, then `To fix:  <command>`, then a docs link when applicable.

## Expected Output

After a successful run the repo root contains a validated `.idd.yml`, a
`.gitignore` that ignores `.idd/cache/`, and the terminal prints the *Step 4 —
Report* block above — the `Validation:` row is the checkable bar: the run only reports `DONE` after the written file parsed as YAML
with no placeholder tokens left and a `platform` key.

## Edge Cases

Existing or legacy config, unrecognized language, empty repo, not a git repository: *Edge cases* in `references/review-contract.md`.
