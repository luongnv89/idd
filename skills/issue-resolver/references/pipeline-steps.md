# Pipeline Step Details

Detailed procedures for each subagent delegation in the resolve pipeline. SKILL.md keeps the contract short; this file is the index — the orchestration shapes, the *Step files* table, the auto-mode table and the edge cases — and each step's full input/output spec and inline fallback lives in its own file under `references/steps/`.

## Subagent Architecture Diagram

Full shape of the orchestrator → subagent delegation described in SKILL.md
(*Subagent Architecture*):

```
Main Agent (orchestrator)
├── Step 0: Preflight (lightweight — stays in main)
│
├── Spawn: Codebase Researcher subagent (Step 1)
│   Verifies not already fixed, scans codebase, assesses complexity
│   Returns: structured findings (JSON or markdown)
│
├── Spawn: Synthesizer subagent (Step 2)
│   Proposes 3 implementation options from research
│   Returns: analysis + ranked options
│   Then (domain changes): orchestrator type-checks design sketches; gi-sketch.py adjudicates
│
├── Spawn: Implementer subagent (Step 3)
│   Writes code + all tests based on selected plan
│   Returns: files changed, tests written, commits
│
├── Step 4: QA (main agent orchestrates review-fix loop)
│   Spawns Code Reviewer subagent per cycle
│   Spawns/reuses Fixer subagent for blocking findings
│   Runs tests/build and static checks each cycle
│   Policy ceiling by class (≤ resolve.qa_max_cycles)
│
└── Step 5: Deliver (main agent — push + create PR + report)
```

## Orchestrating the agents

### Spawning a subagent (canonical pattern)

Role, description and prompt file change per step. **Do NOT set `subagent_type`**:

```python
Agent(
  description="{role} — {action} issue #N",
  prompt=<{agent-file}.md prompt with {variables} replaced>,
  # never subagent_type — the default general-purpose agent, not "code-reviewer"
)
```

**Per-role overrides:** at every spawn apply `references/docs/agent-overrides.md` — the resolved `agents.model.<role>` / `agents.effort.<role>` for the spawned role (`codebase-researcher`, `synthesizer`, `implementer`, `code-reviewer`, `ui-reviewer`, `fixer`); `null` (the default) passes nothing.

### Orchestrating the agents

Name the role in `description`, size model/effort per `references/docs/agent-model-effort.md`, and read each return before advancing: a missing or blocking return stops (interactive) or takes the auto behavior.

**Required return shape, checked before the next step starts.** A step that advances on
a malformed return carries the damage forward silently, so treat the shape as the
step's completion criterion:

| Agent | Must return |
|-------|-------------|
| `codebase-researcher` | `status` and `complexity` |
| `synthesizer` | exactly one `recommended` option |
| `implementer` | commits, tests, and a reproduction for bug issues |
| `code-reviewer` / `fixer` | `result` plus the finding counts |

A missing or blocking return is the signal to stop (interactive) or to follow the step's
documented auto behavior — never to guess the missing field.

**Model/effort sizing** comes from `references/docs/agent-model-effort.md`, read from the
most-recent complexity signal and falling back to the agent's default tier. It is
advisory: a tier that cannot be honoured never blocks the step.

**Per-role overrides** come from `references/docs/agent-overrides.md`, applied at each of the
spawns in the diagram above (`codebase-researcher`, `synthesizer`, `implementer`,
then Step 4's `code-reviewer`, `ui-reviewer` and `fixer`).
A configured `agents.model.<role>` wins over the advisory tier for that role, which
stays as the prompt hint; `agents.effort.<role>` follows the same rule. Both `null` —
the default — leaves every spawn exactly as the step file writes it. A rejected spawn
retries once with no overrides and never blocks the step; the `[N/5]` tracker line
gains `· model: {x}` (or `· model: {x} → inherited`) only when a model was configured.

**Audited per step:** `complexity`, `qa_cycles`, `outcome` and `duration_s` — fields
of the run-log line — plus the `[N/5]` tracker line the user
sees.

## Step files

Each step's full procedure lives in its own file so a run reads only the step it
is on — never the whole pipeline. Every `(*Step N — …*)` pointer in
SKILL.md or another reference resolves here:

| Step | File | Read when |
|------|------|-----------|
| Configuration load · 0a–0g | `references/steps/step-0-preflight.md` | Every run, at Step 0 |
| 0e — Workspace, in full | `references/steps/step-0e-workspace.md` | Interactive worktree accepted, or `IDD_CALLER_WORKTREE=1` |
| 0h — Analysis reuse gate | `references/steps/step-0h-analysis-reuse.md` | Step 0h, unless `resolve.adaptive_effort: false` |
| 0i — Caller payload gate | `references/steps/step-0i-caller-payload.md` | Step 0i, when a caller payload is present |
| 0j — Progress record | `references/steps/step-0j-progress-record.md` | Every run, after the precheck: it reads the record and owns every write |
| 0j — Resume | `references/steps/step-0j-resume.md` | When a record may resume |
| 1 — Research | `references/steps/step-1-research.md` | Before spawning the researcher |
| 2 — Plan | `references/steps/step-2-plan.md` | Before spawning the synthesizer |
| 3 — Implement | `references/steps/step-3-implement.md` | Before spawning the implementer |
| 3 — Borrow, record, teardown | `references/steps/step-3-borrow-skills.md` | `resolve.borrow_skills: true`, or a leftover borrow |
| 4 — QA | `references/steps/step-4-qa.md` | Before the first review cycle |
| 5 — Deliver | `references/steps/step-5-deliver.md` | Before creating the PR |

The cross-step material — the orchestration shapes above, the auto-mode table
and the edge cases below — stays in this file.

## Auto-Pilot Mode

With `--auto` (or under `/auto-pilot`) no step prompts. Invariants:

- **Environment:** export `IDD_AUTO_MODE=1` before any shell snippet consulting it (`references/docs/pre-commit-security.md`).
- **Workspace:** in-place is the default resolution path. Skip Step 0e and allow no `git worktree add` on the default resolution path; run mandatory Repo Sync, then *0f*. With `max_parallel > 1` a resolver may receive `IDD_CALLER_WORKTREE=1` and use that workspace, never creating or cleaning it up.
- **Never blocks:** every decision point has an auto behavior (*Auto-mode behavior by step*); every terminal outcome runs borrow teardown. No `[y/N]`, `Choose:` or `Continue?` prompts: a default-No gate takes No and records its `skipped_reason`.
- **Never closes an issue:** an already-resolved issue gets a close recommendation comment and `already_resolved`.
- **Deliver:** create the PR; never merge (`/auto-pilot`'s or `/issue-pr-review`'s job). Under `/auto-pilot` the `profile` is **returned** in telemetry; a standalone `--auto` run writes it.

## Auto-mode behavior by step

The per-step half of SKILL.md *Auto-Pilot Mode*, which owns the cross-cutting
invariants (environment, workspace, deliver, no prompts). Under `--auto` /
`IDD_AUTO_MODE=1` no step ever waits for a person:

| Step | Auto behavior |
|------|---------------|
| *0c* — Guards | Take each guard's printed default, No: assigned elsewhere, a blocking label, a `route:needs-human` label, a foreign claim or a body not ready stops the run `failed` with `skipped_reason` `assigned_to_other` / `blocked_label` / `route_needs_human` / `claimed_elsewhere` / `needs_clarification`. The *Claim write* after *0f* takes the same No on a foreign claim. |
| *0j* — Progress record | Never prompt: `--resume`, or the owner-bound default for an idle record, resumes (*Resume entry* in the 0j file). |
| *0d* — Auto-normalize | A security-labelled issue prints the skip warning and continues **without** rewriting the body — no operator confirmation is sought. |
| *0e* — Workspace | The offer never appears. |
| *0g* — Complexity gate | Still runs: it reads the pre-work `Effort` band, which needs no prompt. |
| *Step 1* — Research | An already-resolved issue gets one comment recommending the close — **never a close** — and the run exits `already_resolved`. An empty body or 20+ estimated files takes the gate's default No: stop `failed`, `skipped_reason` `empty_body` / `large_scope`. |
| *Step 2* — Plan | A `human` plan without approval takes the default No: stop `failed`, `skipped_reason: plan_awaiting_approval`. Auto-select the recommended option (when design sketches ran, the sketch's `selected` one under any verdict; `unproven` never stops); the design-confirm checkpoint never fires. The sensitive-change gate still runs when triggered; its `stop` verdict is a safety stop — the run ends `failed`, no PR. |
| *Step 3* — Implement | The max-commits guard takes its default No: no push, no PR, the commits kept on the local branch, `failed` with `skipped_reason: max_commits_exceeded`. Never prompt for skills: internal agents only, unless `resolve.borrow_skills` is `true`, in which case the auto-selected set is borrowed without asking. |
| *Step 4* — QA | Run the cycles autonomously; on stagnation, deliver with the known issues recorded rather than stopping. A premise reset that rerunnable diagnostics cannot lift sends no further fix and takes the same deliver-with-known-issues path, with no QA marker. The verification recipe runs only when the base-ref recipe's `auto` list names `resolve`. |
| *Step 5* — Deliver | Create the PR; never merge. |

Every terminal outcome — success, `already_resolved`, or `failed` — still runs the
borrow teardown in *Step 3 — Propose relevant skills*.

## Edge Cases <!-- a:rs-edge-cases -->

Full behavior for the edge cases named in SKILL.md.

### No acceptance criteria
PR body notes: `> **Note:** No acceptance criteria defined — manual review recommended.` The body is not ready, so the run ends `PARTIAL` (SKILL.md *0c*).

### Issue body is empty
- Interactive: warn and ask to continue (default No)
- Auto: take the default No — stop, `skipped_reason: empty_body`

### Large issues (20+ files estimated)
- Interactive: warn and ask (default No)
- Auto: take the default No — stop, `skipped_reason: large_scope`

### Tests fail or timeout
- PR is not created. Step 5 — Deliver stops with the failing test output and a resume hint.

### Branch already exists
- Interactive: `continue` or `fresh` prompt.
- Auto: resume from the existing branch.

### Resumed run (a killed session's progress record)
- The run-log line is written once: `duration_s` and `phases` cover this session only; `qa_cycles` is the restored count plus this session's.
- A resume past Step 4 delivers without the QA marker, so the reviewer runs its full pipeline (*0j — Resume*).
