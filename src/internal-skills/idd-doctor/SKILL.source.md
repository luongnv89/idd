---
name: idd-doctor
description: "Scan an IDD repo for doc drift, missing autopilot mode, and unsafe merge defaults. Use when running idd-doctor or checking the IDD setup. Read-only. Don't use for fixing issues, normalizing issues (use /issue-creator), or non-IDD health checks."
license: MIT
metadata:
  version: 0.5.0
  author: "Luong NGUYEN <luongnv89@gmail.com>"
  effort: low
  compatibility: "Requires git. GitHub CLI (gh) is optional — used only for the merge-strategy check; skipped when gh is absent."
---

# /idd-doctor

Run a report-only health check on an IDD repository, surfacing doc drift on the intent-code boundary, unsafe configuration, and merge defaults that conflict with IDD conventions.

**Invocation:** `/idd-doctor` — no arguments.

## When to Use

- **Do** run it before landing a change to `src/skills/issue-creator/` README/SKILL text or the issue templates.
- **Do** run it after `/init-idd`, to confirm the generated config sets `autopilot.mode`.
- **Do** wire it into pre-merge or pre-release checks.
- **Avoid** running it as a fix tool — it is **report-only**: no file modified, no issue commented on, no PR created.
- **Never** treat its output as a substitute for code review; it catches only the four classes of drift below.

## Scope

The doctor performs exactly four **gating checks** (each PASS / WARN / FAIL), then
one **informational, non-gating** section — the *run-log summary* — reporting
`.idd/runs.jsonl` telemetry that never affects the result. Anything beyond
those is **out of scope**:

| # | Check | What it verifies | Failure mode |
|---|-------|-----------------|--------------|
| 1 | Stale skill claims | The `/issue-creator` README and SKILL text make no claim that the skill inspects code (Check 1 lists the files and the forbidden phrases). | `FAIL` |
| 2 | Issue-template fields | No issue template asks the reporter for resolver-owned content (Check 2 lists the directories and the forbidden labels). | `FAIL` |
| 3 | Autopilot mode set | `.idd.yml`, if present in the repo root, carries an `autopilot.mode` key. | `FAIL` (only when `.idd.yml` exists) |
| 4 | Merge method | The repository allows the configured `review.merge_method` (`squash` or `merge`), so IDD's merge carries the PR body into git history (SPEC §4.3 B1/B2). `rebase` is tracker-only; so is a hand merge whose message source is not `PR_BODY`. | `WARN` |

### Out of scope

`gh` authentication checks; full schema validation of `.idd.yml`; stale-triage detection; PR-format checks; commit-message linting; README link validation; and autofix of any kind.

## Prerequisites

Before any check, verify the environment. On failure, print the exact error from `references/error-messages.md` and stop.

1. Confirm git repository: `git rev-parse --git-dir`. On a non-zero exit, print *Not a git repository*.
2. Confirm the repo root is readable: `ls -a .`. On a non-zero exit, print *Could not read repo root*.

`gh` is **optional**: Check 4 needs it plus authentication, and skips with an `○` note rather than failing the run when either is absent.

### Bundled dependency precheck

Verify this skill's bundled reference files are present. If any is missing, stop immediately and print:

```text
✗ Missing bundled dependency: {missing_file}

  /idd-doctor is a repo-internal skill (not installed via asm/npx — see README).
  To fix:  from a clone of https://github.com/luongnv89/idd, run
           ./scripts/build.sh to regenerate the bundled references,
           then load internal-skills/idd-doctor/ and run /idd-doctor.

  Then restart the agent session and re-run /idd-doctor.
```

That stop is a terminal outcome: print the block, then the *Run Stats Footer* (`references/run-stats.md`), then stop. It runs before the clock capture in *Pipeline*, so there is no `run_started_epoch` and `elapsed` prints the literal `n/a`, with `agents 0`. If `references/run-stats.md` is itself the missing file, print a `┄` separator line, then `  Run stats   elapsed n/a · agents 0`.

Check these, relative to this SKILL.md's directory:

- `references/error-messages.md`
- `references/checks.md`
- `references/self-improve.md`
- `references/review-contract.md`
- `references/run-log-summary.md`
- `references/run-stats.md`

## Configuration

This skill **reads** three `.idd.yml` keys, all documented in `docs/config-schema.md`: `autopilot.mode` (Check 3), and `review.merge_method` and `review.auto_merge` (Check 4). It has no `doctor:` section and no per-check toggles.

If `.idd.yml` does **not** exist, Check 3 skips rather than fails (`references/checks.md`, *Check 3*) — a repo that has not yet run `/init-idd` is not punished for it.

---

## Pipeline

The doctor executes the four checks in order — one line each, then a summary footer, then the informational *Run-log summary*. Checks never short-circuit: every one runs even after a `FAIL`, so the operator sees the full picture in one pass. Each check prints its outcome line, findings, and fix hint exactly as `references/error-messages.md` gives them under that check's heading; `references/checks.md` defines *when* each outcome applies.

**Capture the run clock before Check 1** — one `date +%s`, kept as `run_started_epoch`; the *Run Stats Footer* (`references/run-stats.md`) measures `elapsed` from it. Reading a clock is not a repo mutation, so it stays inside the *Read-only guarantee*.

Expected output, for example on a clean repo:

```
  ◆ /idd-doctor — health check
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄

    ● [1/4] Stale skill claims...
    ✓ [1/4] Stale skill claims    no stale language in /issue-creator

    ● [2/4] Issue-template fields...
    ✓ [2/4] Issue-template fields no forbidden fields in M templates

    ● [3/4] Autopilot mode...
    ✓ [3/4] Autopilot mode        autopilot.mode = conservative

    ● [4/4] Merge method...
    ✓ [4/4] Merge method           squash allowed · squash_merge_commit_message: PR_BODY

    ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
    Result: PASS  (4 checks, 0 failed, 0 warned)
    Evidence:    ran 1 2 3 4 · scanned 2 skill files, M templates
    Uncertainty: checks 1-3 are text heuristics
    Decision:    No approval needed — report-only, nothing changed. Next: none
```

The run-log summary and the run-stats footer follow that block.

**Exit codes** (when invoked from a script wrapper):

| Result | Exit | When |
|--------|------|------|
| `PASS` | 0 | No `FAIL` and no `WARN`; a skipped check counts as neither |
| `WARN` | 0 | At least one `WARN`, no `FAIL` |
| `FAIL` | 1 | At least one `FAIL` |

The skill runs inside an agent, so there is no real exit code. A wrapper script greps the `Result:` line instead, so that line MUST carry `PASS`, `WARN`, or `FAIL` as the first word after `Result:`. Lines printed after it never carry a status word in that position.

---

## Checks

**Read `references/checks.md` now**, before Check 1: it holds each check's scan scope, forbidden patterns, match algorithm, procedure steps and outcome rules. This table is the overview of what each check decides.

| Check | Verifies | Outcomes |
|-------|----------|----------|
| 1 — Stale skill claims | `/issue-creator`'s README and SKILL source claim no codebase inspection | pass, or fail with one finding per matching line (a missing file in scope is a finding) |
| 2 — Issue-template fields | no issue template asks for content the methodology forbids | pass, pass (no templates), or fail |
| 3 — Autopilot mode | `.idd.yml`, when present, sets `autopilot.mode` | pass, fail, fail (unreadable), or skip when there is no config |
| 4 — Merge method | the repository allows the configured `review.merge_method` | pass (with `○` notes), warn, or skip when `gh` or the repo settings cannot be read |

The doctor never changes a repository setting; every fix it prints is a `.idd.yml` edit.

---

## Summary footer

After all four checks, print the separator, then `Result: {RESULT}  ({total} checks, {failed} failed, {warned} warned)` — `{RESULT}` per the exit-code table, `{total}` always 4. Then print the `Evidence`, `Uncertainty`, and `Decision` rows from `references/review-contract.md`, which also holds the format rule for a requested Markdown or JSON report. The exact layouts are under *Summary footer* in `references/error-messages.md`.

---

## Run-log summary (informational, non-gating)

After the summary footer, print a short **run-log summary** over the last N runs
in `.idd/runs.jsonl` — the cross-run `monitoring` signal (resolve rate, QA
effort, recurring skip reasons) the per-run output otherwise forgets. It is
**informational only**: it never changes the PASS/WARN/FAIL result, has no exit
code, and (like every part of this skill) is strictly **read-only** — it reads
`runs.jsonl` and writes nothing.

The schema is `docs/run-log-schema.md` (*`.idd/runs.jsonl` — run log*): one
JSON object per line.

### Procedure

1. If `.idd/runs.jsonl` does **not** exist or is empty, **degrade gracefully**
   — print `○ Run-log summary           no runs recorded yet (.idd/runs.jsonl)`
   and stop the section. Absence is never a failure.
2. Otherwise take the **last N** lines (default `N = 50`). That cap bounds the
   agent's context budget — never load a long-lived repo's whole log into the
   context window. Tolerate malformed lines: skip any that is not valid JSON
   rather than aborting the summary, and count them as `{m}`.
3. Compute the five metrics — resolve rate, median QA cycles, common skip
   reasons, agent overrides, slowest phase — and print the section, both
   exactly as `references/run-log-summary.md` defines them. When a
   `.idd/improvement-proposals.jsonl` ledger exists, that reference's
   optional *Skill improvements* line also reports pending correction-guard
   proposals — still informational, still read-only.

---

## Run stats footer

After the run-log summary, close with the *Run Stats Footer* — `references/run-stats.md` — `elapsed`, `tokens` only where the host reported a count (otherwise left out), `agents`, run cost only, `n/a` for anything else undetermined. It is the last thing printed at **every** terminal outcome, including a run that never reached Check 1: not a git repository, an unreadable repo root, or a missing bundled dependency. A missing `/issue-creator` or an unreadable `.idd.yml` is a check finding, not a stop. The doctor spawns no subagents, so `agents 0` is the determined value here, not `n/a`. It reports the run's own cost and never a metric a check already printed.

---

## Self-Improve

Optional, propose-only. With no user present to approve (a subagent, unattended, or test run), skip it: print nothing, open nothing. Otherwise, once the result is delivered, follow `references/self-improve.md`. Examples of a lasting mismatch here:

- **Style** — the user reworded the per-check lines, regrouped the findings, or asked for shorter fix hints.
- **Environment** — an assumed scan path, config file name, or `gh` query failed and a workaround worked.
- **Behavior** — the user always asks for the same follow-up, such as one check's findings only or a different run-log window N.

---

## Read-only guarantee

The skill MUST NOT modify any file in the repo, create branches, commits, tags, or PRs, edit issue bodies or post comments, or mutate `.idd.yml` or any config file.

It reads files (via `Read` / `cat`) and runs read-only `gh` queries (`gh repo view --json …`, `gh api repos/{owner}/{repo}`, `gh auth status`).

---

## Output Conventions

Terminal output follows the `DESIGN.md` contract (repo root): its symbols, indent, separators and static sequential output. Per-check line: `{symbol} [N/4] {Check name} {detail}`, with the check name padded exactly as in `references/error-messages.md`; per-finding indent 8 spaces (4 + 4). Errors use the rich format from `references/error-messages.md`: `✗ what failed`, `To fix:  <command>`, then a docs link when applicable. This terminal layout is the default; a requested Markdown or JSON report follows the *Format rule* in `references/review-contract.md`.

## Edge Cases

A missing `autopilot:` section, a non-canonical `autopilot.mode`, a forbidden pattern inside a code block, a GitHub Enterprise repo without `gh` auth, and a missing `/issue-creator` each have a defined outcome: *Edge cases* in `references/review-contract.md`.
