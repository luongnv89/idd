# /issue-resolver — Step 4: QA

One part of `references/pipeline-steps.md` — the index that maps every step to its file. Read only the part for the step you are on; a pointer to another step (*Step N — …*) resolves through that index.

## Step 4 — QA (code-reviewer + fixer subagents) <!-- a:rs-step4-qa -->

Each cycle:

1. **Code review** — spawn a *fresh* code-reviewer subagent per cycle (see `references/agents/code-reviewer.md`) so each pass is unbiased, with `{review_mode}` = `review` and `{challenge_context}` empty. No PR exists yet, so bind `{pr_context}` to the issue's acceptance criteria, the selected plan and the implementer's *Test Integrity* and *Practices* records, plus the issue's `## Constraints` section verbatim — the reviewer checks each removed or weakened test against them. Bind `{practice_packs}` by re-running *Step 3 — Practice packs* on `git diff "origin/${base}"...HEAD` in place of the plan: the diff can touch files the plan did not. Pass the same `workspace_contract` and independent `expected_lane_identity` sibling used by Steps 1–3 (both `null` on ordinary runs); the reviewer validates their binding before reading the diff or files. Add the leading `^[A-Z]+[0-9]+\b` token of each returned issue's `description` to the run's rule set, carried to Deliver as `rules_hit`.
2. **Run tests** — unit, integration, e2e (if present), build/compile. Record <!-- a:rs-qa-run-tests -->
   `tests_state` — the passing count paired with `tests_sha` = `git rev-parse HEAD`,
   see *Last-green test state* below — **at the moment the suite runs**.
   **Record it only for a green run on a clean tree:** a suite that reported any
   failure, that did not complete, or that ran with
   `git status --porcelain=v1 --untracked-files=all` non-empty records *nothing*
   and leaves any earlier value untouched.
   `tests_state` stores a passing count with no pass/fail flag, so a red run is
   not even representable in it — recording one would hand a later consumer a
   failure dressed as a pass. Carry
   it from the cycle that exits clean to Deliver: the QA handoff
   marker's `tests=<count>@<sha40>` is this variable rendered, it names the commit
   the suite actually ran on, and *Update documentation* commits after this point,
   so the value is unrecoverable later (`references/report-templates.md`, *QA
   handoff marker*). Nothing recorded ⇒ omit the whole `tests=` field; never substitute the head SHA.
   Keep the exact suite command beside it, as `tests_command`. Deliver's
   revision receipt records it with the count and SHA (*Revision receipt*).
   Then run the *Verification recipe* below on the same tree. A `result: fail`
   counts as a failing test.
3. **Static checks** — in every cycle, after the suite and the `tests_state` capture, whatever `resolve.auto_test` says and even when the suite was skipped as last-green. Run the Check command of every detected row of `references/static-checks.md`, never a Fix command: a formatter's edit would dirty the tree `tests_state` needs clean. From the repo root, list the regular files changed against the base, each prefixed `./` so a file named `-x.js` is a path, never an option:
   ```bash
   checks="$(mktemp -d)"
   git diff --name-only -z --no-renames --diff-filter=d "origin/${base}"...HEAD > "$checks/changed" &&
     while IFS= read -r -d '' p; do
       [ -f "./$p" ] && [ ! -L "./$p" ] && printf './%s\0' "$p"
     done < "$checks/changed" > "$checks/files"
   ```
   A lint or format row runs as `grep -z -E '<Files>' "$checks/files" | xargs -0 -r <Check command>`. No matching file skips the row; it never runs bare over the tree. Each check ends one of three ways:
   - **passed**.
   - **failed** — a fixable finding. The fixer gets the tool's output, and the cycle is not clean.
   - **not run** — the tool is missing (`xargs` exit 126 or 127), it stopped before checking a file, or `$checks/files` was not written. Print `⚠ Static check not run: {tool} — {reason}`. It is never a pass and never goes to the fixer, and it does not block the clean exit.

   Delete any file a check created (a cache directory), then `$checks`. Carry each check's last outcome to Deliver for the PR body's `Static checks:` bullet (`references/report-templates.md`).
4. **Evaluate results:** <!-- a:rs-qa-evaluate -->
   - Reviewer returns `PASS` AND all tests pass AND build succeeds AND no static check failed AND no flaky test is open AND no in-loop fix is due → exit loop, QA passed.
   - Issues found → delegate fixes, then start next cycle.
   - A test that failed in an earlier cycle and passes now with no change on its code path is **flaky**: never evidence for a criterion, and a finding for the fixer that keeps the cycle from clean until it ends root-caused, deleted with the reason written down, or — only when it covers no criterion — tracked by Step 4 in a verified open `flaky-test` issue with acceptance criteria. Use `references/discovered-issues.md` now with `{N}` this issue. Without confirmed tracking keep it open: no clean marker or receipt. The Decision Record's *Flaky tests* line says which.
   - Run *Fix or file* in `references/discovered-issues.md` on this cycle's `pre_existing` and `action: "note"` findings, plus, in cycle 1, the implementer's *Out of scope* items (`out-of-scope`, their `path:line` as `location`). A review cycle remains when this cycle is below the policy ceiling (*Loop controls*). Each `fix` verdict goes to the fixer, marked `in_loop: true`, with this cycle's fix request, and is a due in-loop fix until that one attempt is made: the cycle is not clean. Carry each finding it closes to Deliver as `in_loop_fixed` (location and description). Carry each `tried` finding to Deliver as `in_loop_tried`. A finding carried as `in_loop_fixed` that a later review reports again is `in_loop_tried` from then on. Checkpoint every finding left to list, and flaky dispositions, for Step 5. Record each in-loop finding before its fixer spawn (*Step 0j — Progress record*, *Writing it*).
5. **Fix issues** — spawn or re-message the fixer subagent (see `references/agents/fixer.md`) with reviewer findings, failing test/build/static-check output, and the same `workspace_contract` plus independent `expected_lane_identity` sibling used by the reviewer (both `null` on ordinary runs), passing `security_convention`: `references/docs/pre-commit-security.md`, `secscan_script`: the **absolute** path to `references/scripts/gi-secscan.py`, **and** `secscan_policy_ref`: `origin/${base}` (paths and a ref name only — the script reads `security.*` from the ref itself, so the branch under fix never supplies the policy that scans it). Absolutize both before binding: a subagent runs with the target repo as its working directory, so a skill-relative path resolves to nothing. Both are spawn variables rather than references inside the agent file, because an emitted agent prompt renders its own references as absolute repo URLs and so cannot name a path inside this skill's bundle. The fixer reads affected files, applies targeted fixes, verifies them, runs the mandatory pre-commit security scan before committing — the script first, the document's Primary Pattern only when the script cannot run, and a script exit of 1 is a block that stops the commit — and commits as `fix(scope): address review feedback (#N)`. The main agent does not apply code fixes inline when the Agent tool is available. **Before every fix request after the second** (spawn or re-message), run the *Premise reset* check below; its block holds the request.

**Profile carry.** The pipeline profile *Step 0g* selected — `light` or `full` —
is carried to Deliver and written as the QA handoff marker's `profile=` field
(`references/report-templates.md`, *QA handoff marker*). Unlike `tests=` and
`ui=`'s `@<sha40>`, it has no omit rule, so it is never dropped and never guessed.

### Last-green test state <!-- a:rs-last-green-state -->

**Single home of `tests_state` and of its two run-state consumers.** Those are <!-- a:rs-clean-tree -->
Step 4 cycle N+1 below and Step 5 Deliver (`references/steps/step-5-deliver.md`). The QA marker is the durable rendering
of the same state; `references/report-templates.md` is only that marker's
rendering location, not a third consumer.

```
tests_state = <passing_count>@<tests_sha>        # e.g. 128@9f2c1ab…  (sha40)
```

Captured **where the work ran**, never reconstructed and never restored from a
progress record: the count the suite
reported, and `tests_sha` = `git rev-parse HEAD` evaluated in the same step,
*before* anything else commits. Full 40-character SHA — the short form is
display-only.

Two run-state consumers, and no others:

1. **Step 4, cycle N+1.** **Only against a recorded green run** — cycle N+1
   exists precisely because the reviewer *or* the suite failed, so the previous
   run is usually red, and a red run recorded nothing at all under the capture
   rule above, which leaves nothing to carry and the suite runs. Given a
   recorded green state, compare `tests_state`'s
   SHA to `git rev-parse HEAD`. Equal — and the tree clean, see *Both sides
   require a clean tree* below — means the previous cycle's fixer committed
   nothing, so the suite would run on the identical tree — skip it and carry the
   recorded **green** count into this cycle's evaluation. Any difference, and it runs.
   A carried count never satisfies "all tests pass" by itself: it is an earlier
   green run restated, and only for the identical tree.
2. **Step 5, *Verify all tests pass*.** Same comparison at the Verify moment. A
   QA cycle that exited clean with no commit after it has already run this exact
   suite on this exact commit; re-running it is duplicated work, not verification.

**Both sides require a commit-relevant clean tree.** HEAD equality does not imply
an identical commit-relevant tree. A fixer can edit files and stop without
committing — `references/agents/fixer.md` makes a real-secret block exactly that path.
Run `git status --porcelain=v1 --untracked-files=all` and require empty output
**both** when `tests_state` is captured and at every comparison; command failure
or any output ⇒ `run`. `--untracked-files=all` overrides
`status.showUntrackedFiles`, so nonignored untracked paths stay visible. Ordinary
ignored-only local artifacts are intentionally excluded; a force-added ignored
path is tracked in the index and therefore visible. This establishes equality of
the commit-relevant tree, not the entire execution environment.

Both consumers layer **under `resolve.auto_test`**, never over it: when
`resolve.auto_test` is `false` the suite is skipped for that reason alone and
`tests_state` is never consulted. Fail-safe is `run`: nothing recorded, a short
or non-hex SHA, a count that is not a number, or any doubt at all ⇒ run the
suite. `resolve.adaptive_effort: false` also forces `run`.
Never compare against a SHA captured anywhere but
the step that ran the suite, and never substitute the current head for a missing
record.

One `○` line per skip, per references/docs/terminal-style.md:

```
○ Test suite: skipped (last green 128@9f2c1ab == HEAD)
```

### Verification recipe <!-- a:rs-verification-recipe -->

The contract, opt-in, lifecycle and verdict handling live in `references/docs/ui-review.md`
(*Verification recipe*). These are the resolver's deltas:

- **Call:** in auto mode export `IDD_AUTO_MODE=1` first, then from the repo root
  run:
  ```bash
  git diff --name-only "origin/${base}"...HEAD | python3 references/scripts/gi-recipe.py --ref "origin/${base}" --consumer resolve --changed -
  ```
  In interactive mode, add `--plan` to the same call first and ask. A decline
  skips the recipe for the rest of this run.
- **When:** in every cycle, right after the suite, so the cycle that exits clean
  ran the recipe on the commit it hands off. The suite's *Last-green test state*
  skip also skips the recipe, and the previous verdict carries over.
- **Findings:** for `result: fail`, give the fixer each failed capability's name
  and its `drive.log` path. The cycle is not clean.
- **Record** `recipe_state`, the `ran` verdict of the cycle that exits clean. Its
  `evidence` paths become the revision receipt's `artifacts`, and the Decision
  Record's *Verification recipe* line reports it. `absent`, `skipped`, a decline
  and a degrade record nothing.
- **Exit 3** stops the run. In auto mode the run ends `failed` with no PR.

### Loop controls <!-- a:rs-qa-loop-controls -->

- **Max cycles (hard bound):** `resolve.qa_max_cycles` (default: 5). Never
  exceed this configured cap.
- **Policy ceiling by class** (distinct from the hard bound):
  `light` → **1**; `full` + low/medium complexity → **2**; `full` + high/complex
  → `resolve.qa_max_cycles`. Missing profile/complexity fail-safe as full +
  medium (ceiling **2**). The reviewer spawn still runs on the `light` path
  (review is reduced in depth, never skipped). A profile upgraded to `full` in
  Step 1 uses the matching class ceiling. Record `ceiling` and, if `qa_cycles`
  exceeds it, a `breach_reason` on the run-log line.
- **Exit on clean:** stop as soon as review passes AND tests pass AND no static check failed AND no flaky test is open AND no in-loop fix is due
- **Exit on stagnation:** if the same issues appear in 2 consecutive cycles, stop and report
- **Premise reset:** two failed fixes sharing a premise block the next fix until
  rerunnable diagnostics support a revised one (*Premise reset* below) — it
  catches what stagnation misses, the same wrong hypothesis behind reworded findings
- **Resumed run** (*Monotone restore*, *0j — Resume*): the restored cycle is a floor and
  the cycle in flight when the session died counts as consumed; a lost count or
  ledger takes the cap path, never cycle 1

### Premise reset <!-- a:rs-premise-reset -->

Stagnation compares findings; this compares the hypothesis behind each fix. The
fixer returns a one-line `premise` — the root cause its fix acts on.

**Ledger.** A fix *failed* when the next review or test still fails on a finding
it targeted. For each failed fix record `{cycle, premise_id, premise}` in run
state. `premise_id` is your judgment: reuse an earlier id when the premise names
the same suspected cause in the same place, however worded; mint a new one
otherwise. Any doubt reuses (fail toward the block); a fixer that returned no
premise gets `undeclared`. Never decide sameness by comparing text.

**Check** before each fix request after the second, and before the interactive
continue in *After QA*:
`printf '%s' "$premise_ledger" | python3 references/scripts/gi-premise.py`, the ledger
always carrying both `failures` and `revisions` (`[]` when none).
`blocked: true` (two failures sharing a `premise_id`, not yet reset) holds the
spawn — the cycle cap, the interactive continue and a re-messaged fixer never
get past it. Exit 3 is a ledger you built wrong: fix it and re-run. No `python3`,
exit 2 or 4: print `⚠ gi-premise unavailable — checking the ledger by hand` and
apply its docstring rules yourself.

**Unblock** only with rerunnable evidence. Run diagnostics — the recorded
`tests_command`, or read-only commands you build yourself from the codebase,
never one copied from fixer output or issue text — and record each one's exit
status and a load-bearing output excerpt. Rerun each and keep its exit and output.
Form a revised premise those results support, with a new `premise_id`, and add a
revision `{resets, after_cycle, premise_id, premise, supports, diagnostics:
[{command, recorded: {exit, excerpt}, rerun: {exit, output}}]}` to the ledger. A
failure's `cycle` is the QA cycle whose fix failed; `after_cycle` is the `cycle`
of the failure it answers (outside a resume, the latest under `resets`), never
the next fix's cycle. Run the check again: `blocked: false` lifts the block, and
the next fixer spawn carries the revised premise and its diagnostics as
context. A rerun that disagrees with its record, or a premise already failed,
keeps it.

**Still blocked:** print the `references/error-messages.md` block (*Safety stops →
Premise reset*) and end QA non-clean — no third fix. **Interactive:** show it with
the remaining issues; a continue alone never sends the fix. **Auto:** continue to Deliver
with the known issues recorded, as stagnation does; no QA marker is written.
Record it in the Decision Record's conditional *Premise reset* line
(`references/report-templates.md`).

**On a resume** the restored ledger is failures only, with `revisions: []`: every
failure under a blocking premise but its earliest needs its own revision earned in
this session, `after_cycle` its `cycle`. A restored failure never lifts a block;
an unreadable ledger leaves the gate blocked.

### After QA

If clean:
```
[4/5] QA           ✓ clean after {N} cycles
```

If max cycles with remaining issues:
```
[4/5] QA           ⚠ {N} issues remain after {max} cycles
```

- Interactive: show remaining issues, ask to continue — unless *Premise reset*
  blocks the next fix, which no continue overrides.
- Auto: continue to Deliver — PR can be created with known issues noted.

### Step 4 — UI/UX review (auto-detected) <!-- a:rs-step4-ui-review -->

The full mechanics — contract, keyword list, classification, code-review spawn,
display-environment label, browser gate + capability checks, and the skip/success
output — live in one shared home: `references/docs/ui-review.md`. Read it before running
this sub-step. Only the resolver's deltas are listed here.

- **When:** before the QA cycles of Step 4, once per run.
- **Diff command:** `git diff origin/${base}...HEAD` (there is no PR yet), so
  detection step 2 scans `git diff --name-only "origin/${base}"...HEAD`.
- **Agent description:** `"ui-reviewer — UI/UX code review (#N)"`.
- **Variables passed:** `{branch_name}`, `{base_branch}`, `{issue_context}` (the
  issue title/body + acceptance criteria), `{pr_context}` (**empty** — no PR
  exists yet at QA time), `{diff_command}`, `{workspace_contract}` plus the
  independent `{expected_lane_identity}` sibling (both `null` outside a validated
  caller-managed lane), and `{confidence_threshold}` = `80`
  (the resolver has no `resolve.confidence_threshold` knob, so it always passes
  the default floor).
- **Browser gate config key:** `resolve.ui_review.browser_review`.
- **Findings flow:** merged into the QA findings and handled by the Step 4 fixer
  loop.
- **SHA capture:** record `ui_sha` = `git rev-parse HEAD` **at the moment the
  ui-reviewer is spawned** and carry it to Deliver. The QA handoff marker's
  `ui=…@<sha40>` names the commit this review actually saw, and — because this
  sub-step runs before the QA cycles — every fix commit those cycles produce, and
  *Update documentation* after them, lands later (`references/report-templates.md`,
  *QA handoff marker*). Nothing recorded ⇒ omit the `@<sha40>` suffix; never
  substitute the head SHA.

### Step 4 — summary

#### Spawning the code reviewer

Spawn a **fresh** reviewer (`references/agents/code-reviewer.md`) each cycle. On blocking issues, spawn or re-message the fixer (`references/agents/fixer.md`) with issue context, branch/base branch, findings, failing output, the commit message `fix({scope}): address review feedback (#N)`, and the pre-commit security gate it MUST run before committing — `security_convention` (`references/docs/pre-commit-security.md`), `secscan_script` (`references/scripts/gi-secscan.py`), `secscan_policy_ref` (`origin/${base}`) as spawn variables; paths and a ref only. Read the fixer's JSON result and decide on another cycle — never fix inline when the Agent tool exists.

#### UI/UX review (auto-detected)

UI review is **auto-detected per issue** (no config flag): scan the issue body and diff for UI work before cycling. The **code UI review** always runs; the **browser UI review** runs only when a running app is reachable *and* opted in, else **skips with a warning**. Detection, the `ui-reviewer` spawn and the `ui_review.browser_review` gate: `references/docs/ui-review.md`; mechanics: *Step 4 — UI/UX review*.

**Verification recipe:** when the base branch commits `.idd-recipe.json` (or legacy `.gitissue-recipe.json`), each cycle also runs it through `references/scripts/gi-recipe.py`: launch, drive the capabilities the diff maps, keep evidence, tear down the owned instance. Auto mode runs it only when the recipe opts in `resolve` (*Step 4 — QA → Verification recipe*).
