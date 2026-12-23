# /issue-resolver — Step 5: Deliver

One part of `references/pipeline-steps.md` — the index that maps every step to its file. Read only the part for the step you are on; a pointer to another step (*Step N — …*) resolves through that index.

## Step 5 — Deliver <!-- a:rs-step5-deliver -->

### Verify all tests pass

With `resolve.auto_test` true (default), run the full suite once more after QA; false skips. **Under `auto_test`, not over it:** when `tests_state`'s SHA equals `git rev-parse HEAD` **and `git status --porcelain=v1 --untracked-files=all` is empty**, a clean QA cycle already ran this suite on this tree — skip it, print `○ Test suite: skipped (last green {count}@{sha_short} == HEAD)`. Nothing recorded, or any doubt, runs it (*Step 4 — QA → Last-green test state*, the variable's single home). <!-- a:rs-deliver-clean-tree -->

A failure prints `✗ Final test run failed — PR not created` and stops, even in auto.

### Update documentation

Update every passage in `README*`, `docs/`, `CHANGELOG*` and the changed files' docstrings that describes a user-visible name the diff changes (a command, flag, config key, public function or output string), by the rules in `references/practice-docs.md`, and add a `CHANGELOG` entry if that file exists. With nothing to update, record `docs: none found` in the Evidence row.

### Push branch and create PR

**Risk tier first:** classify the delivered diff, and gate it before the push when Step 2 did not gate every sensitive path it touches (*Deliver-time risk tier* below). Then run the branch-diff scan: export `IDD_AUTO_MODE=1` in auto mode, then from the repo root run `python3 references/scripts/gi-secscan.py --range "origin/${base}" --policy-ref "origin/${base}"`. It reads `security.*` from `.idd.yml` (else legacy `.gitissue.yml`) **at the base ref**: never pass a config *value* on the command line, never let the scanned branch supply its policy (*Pre-push secret scan*).

- **Pass** needs all four: exit 0, `policy_source` equal to the requested `ref:origin/…`, `verdict` not `block`, `scanned` not 0 while `skipped` is above 0.
- **Exit 1 is the block verdict** — stop, do not push, report `blocking[]`. **Exit 3** (uncompilable `security.*`) also stops.
- **No `python3`, exit 2, exit 4, or exit 0 with `scanned` 0 while `skipped` > 0** — degrade: print `⚠ gi-secscan unavailable — running the documented scan` and run the **Primary Pattern** in `references/docs/pre-commit-security.md` over `git diff --name-only "origin/${base}"...HEAD`. Exit 1 without JSON is a crash — treat as exit 2.

Never read a non-zero exit as a pass. Only after it passes:

```bash
# gated by the gi-secscan.py pass above — see references/docs/pre-commit-security.md
git push -u origin {branch_name}
gh pr create --title "{pr_title}" --body "{pr_body}"
```

Once the PR is created or adopted, run the claim's *Release* (`references/docs/plan-and-claim.md`).

**File discovered issues.** Then list what the run saw and did not fix, by `references/discovered-issues.md` with `{N}` this issue: the implementer's *Out of scope* items (`out-of-scope`), final QA `pre_existing` (`pre-existing`) and `action: "note"` findings (`note`), and Step 4's `in_loop_tried` findings. A finding Step 4 closed under *Fix or file* (`in_loop_fixed`) is never filed: it is a `fixed` row. Report failures without failing delivery. Include Step 4's `flaky-test` results; never file those twice. Run its *File* step 1 before `gh pr create`: every finding that opens no issue goes on the PR body's **Unfiled findings** line.

**PR title:** `{type}({scope}): {description} (#{issue_number})` (`references/docs/naming-conventions.md`)

**PR body:** fill *PR Body Template* in `references/report-templates.md`; never omit its **Decision Record**, Test Results with its one **Verification** line, or **Acceptance Criteria Verification** (`references/docs/idd-methodology.md`). Its **last line** is the QA handoff marker: fill it **only when QA exited clean** in this session, else drop it — never append a second copy (*QA handoff marker* owns each field's rules, `head=` included).

Copy that line out of the template **character-for-character** and substitute **only** the `{braced}` tokens; never re-word or recall a field name:

```
<!-- idd:qa v1 head={head_sha} profile={profile} cycles={qa_cycles} review=clean tests={test_count}@{tests_sha} ui={ui_legs}:{ui_result}@{ui_sha} -->
```

`review=clean` has **no synonym**: `verdict=`, `status=` or `result=` make the marker `stale` (*QA handoff marker* explains why).

### Revision receipt <!-- a:rs-revision-receipt -->

The marker alone is not evidence, because whoever opened the PR can write it. **Whenever the marker is filled**, record its receipt while `HEAD` is still the marker's `head=` and `git status --porcelain=v1 --untracked-files=all` is empty. Without a receipt, `/issue-pr-review` reads the marker as `stale`. The JSON record carries `profile`, `cycles`, `review: "clean"`, `ui` (the marker's `ui=` value), and `tests`: the `tests=` count and SHA plus the command that ran, or `null` when the marker omits `tests=`, plus `artifacts`: the `recipe_state` evidence paths when a recipe ran (*Revision receipt* in `references/report-templates.md`). The script prints the `sha` it recorded, which must equal the marker's `head=`.

```bash
printf '%s' "$receipt_json" | python3 references/scripts/gi-receipt.py --write
```

- **Exit 0**: written.
- **Exit 3**: invalid record, nothing written. Fix it and retry once, or ship without a receipt.
- **Exit 4, or no `python3`**: print `⚠ No revision receipt — the reviewer will run its full pipeline`. Ship without a receipt and **never hand-write one**, because the script's clean-tree and `HEAD` checks are what a receipt attests.

### Project board sync

With `projects.sync_enabled` true, set `status_map.done` (`references/docs/github-projects-sync.md`), then print `[5/5] Deliver`.

### Run-log entry (monitoring)

At **every terminal outcome** — `success`, `already_resolved`, `failed` — append exactly **one JSON line** to `.idd/runs.jsonl`, **unless invoked with `--no-run-log`**, which appends **nothing** and returns telemetry. That is the **single writer** rule under `/auto-pilot`, independent of `--auto`: a standalone `/issue-resolver <N> --auto` still writes. Derivation: `references/run-log-fields.md` (*Run-log entry — field derivation and suppression*), per `references/docs/run-log-schema.md`.

```bash
# Exactly one runs. --echo validates the telemetry you return and writes nothing.
if [ -n "$no_run_log" ]; then printf '%s' "$run_json" | python3 references/scripts/gi-runlog.py --echo; else printf '%s' "$run_json" | python3 references/scripts/gi-runlog.py --append; fi
# Fallback when `python3` is unavailable or the script exits 4: mkdir -p .idd && printf '%s\n' "$run_json" >> .idd/runs.jsonl
```

**Exit 3:** the record is invalid and nothing was written — a stop, not a degrade: never append `$run_json` raw. Correct the record and re-run, or drop the line. Every other write failure is **non-fatal** — use the fallback append, never block the result. Only append; never rewrite or reorder lines.

### Deliver-time risk tier <!-- a:rs-deliver-tier -->

Step 2 classified the *planned* files; the delivered diff can differ. After
*Update documentation* commits and immediately before the pre-push secret scan, on
the `HEAD` the QA marker's `head=` names, run from the repo root
`printf '%s' "$sensitive_json" | python3 references/scripts/gi-sensitive.py --classify --policy-ref "origin/${policy_base}"`
with `{"labels": [the issue's labels], "paths": [], "diff": "origin/${base}...HEAD"}`,
`policy_base` bound and fetched as in Step 2's trigger (the default branch, never
this branch).
Any non-zero exit, unparsable output, or no `python3` is `tier: sensitive` (fail closed).

If `tier` is `sensitive` and Step 2's classification was not, or the classify could
not run, or its `reasons` name any path Step 2's classify did not mark sensitive (a
Step 2 that could not classify marked every planned path), run Step 2's
*Sensitive-change gate* (steps 2–5) once on the diff's paths before pushing.
Every probe is `phase: pre`, run on the delivered tree. Only `proceed` with empty
`test_obligations` and no `amended` blocker delivers; `replan`, `stop` or an
amendment is that gate's `stop`, before the push — **Auto:** the run ends `failed`
at Step 5, no PR. Record it in the Decision Record's *Sensitive-change gate* line,
marked "at deliver".

### Pre-push secret scan

Full rationale for SKILL.md *Step 5 — Deliver → Push branch and create PR*, which owns
the invocation, the pass condition and every exit code. Why no config value reaches
the command line, why `--policy-ref` names the base, and why `scanned: 0` with
`skipped > 0` is not a pass: `references/docs/pre-commit-security.md` (*Script Path* and rule 5).

**Why exit 1 never degrades.** Every other non-zero exit from a bundled script means the
script could not answer. Exit 1 here means it *did* answer, and the answer was `block`.
Reading it as a degrade inverts the verdict and pushes the secret. The one exception is
exit 1 with no parsable JSON on stdout — that is a crash, not a verdict, and is handled
as exit 2.

### Claim release

Right after the PR exists — `gh pr create` just succeeded, or a resume's
`pr_create` reconcile adopted the open PR and skipped it — release the claim
(*Release* in `references/docs/plan-and-claim.md`): only a claim that reads `own` is
removed, and a failed release is a `⚠` that never changes the outcome.

### Progress record at Deliver

Write each effect's intent to the progress record **before** the effect — the push,
`gh pr create`, then the `closing` step before the run-log write — so a killed
session's successor reconciles it live instead of repeating it (*Reconciling
effects*, `references/steps/step-0j-resume.md`). A run that resumed past
Step 4 did not see QA exit clean in this session: it drops the QA marker and writes
no receipt, and the reviewer runs its full pipeline. It still writes the PR body's
**Verification** line, with `review none` (*Verification line* in
`references/report-templates.md`).
