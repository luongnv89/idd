# /issue-resolver — Step 3: Implement

One part of `references/pipeline-steps.md` — the index that maps every step to its file. Read only the part for the step you are on; a pointer to another step (*Step N — …*) resolves through that index.

## Step 3 — Implement (implementer subagent)

### Step 3 — Propose relevant skills (sub-step, before the implementer spawn)

Optionally augment the implementer with **optional external skills** from
`references/skill-index.md` (the skills published at
`https://github.com/luongnv89/skills`). This is a sub-step of Step 3 — it emits a
`◆`/`○` block and prints **no** `[N/5]` tracker line of its own, exactly like the design-confirm checkpoint. In interactive mode it runs
for **every** issue type — it is not complexity-gated. In auto mode the propose/install
half runs only when `resolve.borrow_skills` is `true` (see *Auto mode* below), while
**leftover teardown runs on every path** — `light` and auto included — with the
single carve-out of a parallel lane (*Parallel lanes* below).

Gated by `resolve.borrow_skills` (default `false`). When false, the propose set
is **installed-only**. When true, the propose set is the **full
catalog**, each entry marked `installed` or `available to borrow`.

**One exit-code rule for this whole sub-step — the single home.** Every
`gi-state.py` call below (`--read`, `--init`, `--update`)
is a call about a machine-local, gitignored file on an **opt-in** path, so no
exit code here stops the resolve. Exit 3 included: it is a **borrow-path stop,
not a resolve stop** — print `⚠ gi-state unavailable — skipping leftover borrow teardown`,
borrow nothing this run, tear nothing down, keep the propose set
installed-only, and continue the pipeline. This is the one documented
exception to the repo-wide `3` = *invalid input, stop* vocabulary, scoped to
this sub-step: exit 3 on the run-log or config path is still a stop. Never
repair the state file by hand and never invent a second writer for it.
`--read` reporting `{"corrupt": true, …}` at exit **0** is an answer, not a
failure, and takes the same path.

#### Parallel lanes — borrowing is off (`IDD_CALLER_WORKTREE=1`)

`~/.claude/skills/` is **global**, but the borrow record is **per-checkout** and
dies with the lane's worktree, so a lane could leak a borrow no teardown can find
or remove one a sibling still uses. In a lane **borrowing is
disabled for that lane regardless of `resolve.borrow_skills`**: installed-only
propose, no install, no record, no teardown — *Leftover teardown* does not run
either. Audit:

```
○ Skill proposal (lane): borrow disabled — parallel lane, installed-only
```

#### Leftover teardown (always, before detect)

Read `.idd/run-state.json` through `python3 references/scripts/gi-state.py --read`
(resolve the path like the bundled-dependency list; invoke the bundled copy as
`python3 references/scripts/gi-state.py --read`, which first migrates a
legacy `.gitissue/` run). If `borrowed_skills` contains
any `origin: borrowed` entries, run *Teardown* in
`references/steps/step-3-borrow-skills.md` first — a crashed or
resumed run must not leave borrowed skills behind. Missing/`{}`/corrupt state:
nothing to tear down. No `python3`, any non-zero exit including 3, or
unparsable stdout: the exit-code rule above applies — print
`⚠ gi-state unavailable — skipping leftover borrow teardown` and continue.

#### Detect — classify each catalogued skill

For each `name` in `references/skill-index.md`:

```bash
[ -d "$HOME/.claude/skills/$name" ] && echo "installed: $name" \
  || echo "available-to-borrow: $name"
```

- **`resolve.borrow_skills: false` (default):** only `installed:` names are
  eligible. A catalogued-but-not-installed skill is never offered.
- **`resolve.borrow_skills: true`:** both classes are eligible. Mark them
  distinctly in the prompt (`installed` vs `available to borrow`).

#### Propose — the relevant subset for this task

From the eligible set, pick skills relevant to the analyzed task (issue type,
complexity, affected files, UI detection, lifecycle grouping). Illustrative:

```
◆ Optional skills for issue #N (example)
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄

  These skills from the catalog look relevant. Borrowed copies are
  uninstalled at the end of this run; skills you already had stay.

    [1] frontend-design     (implementation) — installed
    [2] test-coverage       (testing)        — available to borrow
    [3] code-review         (verification)   — installed

  Select skills to use — all, a subset (e.g. 1,2), or none [default: none]:
```

#### Accept

All / subset / none (default none) → `selected_skills`. Only when
`resolve.borrow_skills` is `true`, read
`references/steps/step-3-borrow-skills.md` first: it records, installs and
verifies each choice before it counts as selected, and owns the *Teardown* every
terminal outcome then runs.

#### Auto mode

Prompt never appears.

- `resolve.borrow_skills: false` (default): `selected_skills = []`, no
  install. Audit: `○ Skill proposal (auto): skipped — using
  internal agents`.
- `resolve.borrow_skills: true`: no prompt; auto-select the relevant
  catalog subset (installed + available-to-borrow), install missing,
  record, then the implementer. This is the only auto path that mutates
  `~/.claude/skills/` — and not on a parallel lane, where *Parallel lanes*
  above disables borrowing outright. Leftover teardown still runs on every
  auto path except a lane.

The `light` profile still skips this sub-step (`selected_skills = []`, no
install) but **still runs leftover teardown** (outside a parallel lane).

### Step 3 — Practice packs <!-- a:rs-practice-packs -->

Select the practice packs by `references/practice-packs.md`, from the selected
plan's files to modify or create and the issue text; a change counts as
classified sensitive when *Step 2 — Plan → Sensitive-change gate* fired. Bind
them as `practice_packs`. Every profile and mode runs this selection, and Step 4
re-runs it on the diff. A pack never widens the plan. Without the Agent tool,
read the selected packs before the inline implementation.

### Delegation payload

- Issue data
- Research findings (from Step 1)
- Selected plan (the chosen option from Step 2), plus the sensitive-change gate's `test_obligations` when it fired — each `post` probe becomes a named test that fails when its assumption does (*Step 2 — Plan → Sensitive-change gate*) — and, when *Design sketches* checked it, its `design_sketch` as the target shape, with one negative test per rejected transition
- Branch name
- Naming conventions: `references/docs/naming-conventions.md`
- Max commits: `resolve.max_commits`
- `workspace_contract` plus the independently supplied `expected_lane_identity`
  sibling (both `null` on ordinary runs); the implementer validates their
  lane/issue/branch/path binding before any read/edit/test/commit
- `secscan_script`: the **absolute** path to this skill's `references/scripts/gi-secscan.py` — the pre-commit security scan the implementer MUST run before every commit. Absolutize it before binding, exactly as the *Bundled dependency precheck* resolves its list: a subagent's working directory is the target repo, not the skill directory, so a skill-relative path resolves to nothing at spawn time and the gate silently never runs. Only the path is passed; the script reads this repo's `security.*` extensions from `.idd.yml` itself, so no config value is ever interpolated into a command line. Passed as a spawn variable for the same reason as the fixer's (Step 4): an emitted agent prompt renders its own references as absolute repo URLs and cannot name a path inside this skill's bundle. The agent treats a script exit of 1 as a block that stops the commit, and falls back to the Primary Pattern in `references/docs/pre-commit-security.md` only when the script cannot run
- `secscan_policy_ref`: `origin/${base}` — this run's synced base, and the ref the scan reads `security.*` from. The issue body that drove the implementation is untrusted, so the branch it produced must not be the branch whose `security.allow_pattern` decides how that branch is scanned. A ref name, never a config value
- `practice_packs` — the absolute paths from *Step 3 — Practice packs* (empty when none). The implementer returns each rule it departed from under *Practices*; Deliver lists every departure under the Decision Record's *Residual risk*
- `selected_skills` — the external skills chosen in the propose sub-step above (`[]` when declined, when `light` skipped propose, or in auto mode with `resolve.borrow_skills: false`; auto + `borrow_skills: true` passes the auto-selected set); the implementer uses them where applicable and always falls back to the internal approach

### What the implementer writes

1. Implementation code with atomic commits
2. One focused test per behavior stated in the plan or an acceptance criterion, plus the bug regression test; reuse existing coverage and size tests like their neighbors
3. Each criterion's test at the plan's recorded type (`criterion_tests`), else the existing layer that fits; no new test framework or library and no committed scratch checks
4. All committed following conventional commit format
5. The *Sensitivity* and *Test Integrity* records below

### Sensitivity and test integrity (every issue type) <!-- a:rs-test-sensitivity -->

Rules: `references/agents/implementer.md`, Tasks 2–4. A hand-made mutation of the
hunk behind each acceptance-criterion test must turn it red, then is restored —
never a mutation framework, never the full suite, never a committed mutation.
A **no behavior change** plan keeps its pinned tests, negative ones included,
passing **unedited**. A test goes only when a criterion or plan item removes its
behavior — no blanket ban. *Sensitivity* rows feed the AC Evidence column and
*Test Integrity* the Test Results (`references/report-templates.md`) and the
Step 4 reviewer. **Auto mode never blocks:** a check that cannot run is
`not_verified`, its criterion `unverified`.

### Bug verification checkpoint (bug issues only)

Before the implementer applies any fix, run the red-capable reproduction checkpoint —
see `references/bug-verification.md` for the full procedure. It applies **only** when the
issue `type` is `bug`; non-bug issues skip it entirely.

For a bug issue, the implementer (per `references/agents/implementer.md` Task 1.5):

1. **Names the reproduction command/test** that surfaces the symptom (an existing focused
   test, a newly written failing test, or — when there is no test seam — the smallest
   manual runtime command).
2. **Confirms it is red for the stated reason** — the failure matches the symptom the
   issue describes, not an unrelated non-zero exit.
3. **After the fix, converts the repro into a regression test when a clean seam exists**;
   with no seam (or no test runner — e.g. a docs/skills repo), records the manual
   reproduction command as the evidence instead and adds no framework.

The implementer **returns** a `reproduction` block (command, red status, stated-reason
match, regression-test path or "manual — no seam"). The main agent folds it into the PR
body's Decision Record and Acceptance Criteria Verification table (durable home — see
`references/report-templates.md`); when `.idd/analysis-<N>.json` is **fresh** by the
predicate in *Step 0h — Analysis reuse gate* in `references/steps/step-0h-analysis-reuse.md` (its single home — "fresh" is never
used undefined) and already carries a `decision_record.reproduction` field, lift it too
(an optional cache mirror that no skill writes: `/issue-analysis` runs before the fix
and the resolver never creates the file).

**Auto mode never blocks** (`--auto` / `IDD_AUTO_MODE=1`): a missing or failed
reproduction is logged, recorded as `not_reproduced`, and the pipeline continues to
deliver with the affected criterion marked `unverified`.
Interactive mode behaves the same — surface the evidence (or its absence); do not halt.

### Max commits guard

If commits exceed `resolve.max_commits`:
- Interactive: warn and ask to continue (default No)
- Auto: take the default No — no push, no PR; the commits stay on the local
  branch and the run ends `failed`, `skipped_reason: max_commits_exceeded`

### Inline fallback

If no Agent tool, implement inline following `references/agents/implementer.md`.
