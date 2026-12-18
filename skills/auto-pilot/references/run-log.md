# Run-log monitoring contract

`/auto-pilot` appends to `.idd/runs.jsonl` — the same append-only run log
written by `/issue-resolver`. The schema and field list live in
`references/docs/run-log-schema.md`; follow it rather
than re-deriving fields. This file documents the two contracts that keep the log
accurate when auto-pilot orchestrates the resolver: the **single-writer rule**
and the **batch fan-out**.

## Run log vs. run state

They are different files with opposite lifetimes, and neither substitutes for
the other:

| | `.idd/runs.jsonl` (run log) | `.idd/run-state.json` (run state) |
|---|---|---|
| Shape | append-only, one JSON line per processed issue | one mutable JSON object, rewritten at each checkpoint |
| Scope | cross-run telemetry, grows forever | this run only; the next run overwrites it |
| Audience | `/idd-doctor` metrics, humans reading history | this loop, resuming itself after an interruption |
| Read by the loop? | yes, in one place only: `gi-runlog.py --failure-streak` counts an issue's consecutive `failed` records for *Phase 2.3*'s quarantine. Best-effort **by design** — the log is gitignored and deletable, so the streak is *progress toward* a quarantine and the durable state is the label on the issue. A missing or unreadable log reports `streak: 0` and quarantines nothing | yes, by *Step 1.0*'s resume gate |
| Lifetime | machine-local, gitignored history of what ran, kept across runs | machine-local and gitignored, alongside `run.lock` and `last-run-report.md` |

A checkpoint is **not** a run-log line: it records where the loop is, not what an
issue's run concluded. Reading the run state to reconstruct telemetry would
double-count (it holds `processed[]` for every issue this run touched), and
reading the run log to resume would be wrong (it has no phase, no branch, and no
PR-in-flight). Everything below is about the run log alone.

## Single-writer rule (per processed issue)

**Auto-pilot is the single writer per processed issue.** The resolver subagent
is invoked with `--no-run-log` (see
`references/prompts/resolver.md`), so it **does not** append its own line — only
auto-pilot writes here. Writing in both places would double-write one line per
issue and skew `/idd-doctor`'s resolve-rate and median-QA metrics. The resolver
**returns** its telemetry (`qa_cycles`, `ceiling`, `breach_reason`, `complexity`,
`profile`, `agent_overrides`, `duration_s`, `phases`, `tokens`, `agents`, `model`, `effort`, `rules_hit`) in its result; fold those into the **single line**
auto-pilot writes (enriched with that telemetry) so the per-issue QA signal
survives even though the resolver stayed silent. The resolver's run `status` informs auto-pilot's decision but is **not**
copied into the row's `outcome` — that field stays auto-pilot's own six
categorical label (set from the merge result).

## Parallel resolver lanes (`autopilot.max_parallel > 1`)

Parallelism does not change the single-writer boundary. Every resolver lane is
invoked with `--no-run-log` and may only return telemetry. After all resolvers
fan in, the main agent runs one **serialized drain** in deterministic triage
order. Each lane gets a stable `event_id` at scheduling. The append uses the same
exactly-once transition either way: persist the normalized record as
`log_pending`, call `gi-runlog.py --append-once`, checkpoint `logged`, then
continue. The helper fsyncs a new line, treats an identical existing event as
success, and rejects an event-id collision with different payload. A crash after
append but before `logged` therefore retries without a second line. The parallel
path never uses a raw fallback; helper failure leaves the lane pending while
ready siblings continue. **When the append runs depends on the outcome:**

- **Success path** — finish review and the Phase 5 outcome first, then append
  that issue's **one** line (*Step 5.3*), update the triage cache if a merge
  closed the issue, and clean up the worktree before moving to the next lane.
- **Failed-resolve path** — at *Phase 2.3* quarantine, **before**
  `gi-runlog.py --failure-streak`, so the current failure is already in the log
  when the streak is counted (counting first is off by one). The same
  `log_pending` → `--append-once` → `logged` contract applies; quarantine then
  proceeds only after `logged`. Worktree cleanup for that failed lane follows
  the ordinary failed-lane rules in `references/phases/phase-2-resolve.md`.

No two appends overlap, and a worker never appends on failure or success.

This differs from batch fan-out below: parallel lanes produce separate PRs and
separate terminal outcomes. There is no shared-result fan-out and no scalar
telemetry attribution rule; each lane contributes only its own returned values.

## Batch fan-out (Batch Resolver path)

**Batch iterations** (the *Batch Resolver* path resolves several issues in one
PR) follow the **same single-writer rule** — the Batch Resolver also runs with
`--no-run-log` and returns its telemetry — but auto-pilot must **fan its one
result out into one line per attempted issue** (keyed on the attempted set, not
`issues_resolved`), with the shared `pr`/`complexity` on every line and the
scalar `qa_cycles`/`duration_s` attributed to the primary issue's line only. The
full fan-out contract (per-attempted-issue lines, per-issue `outcome` from
`issues_resolved`, and the re-resolve double-count guard for partial/failed
batches) lives in `references/explicit-list-mode.md` (*Run-log fan-out for the
batch*), since batching only occurs in explicit-list mode.

## Fields to populate

**`blocked_by_dependency` is an `outcome`, not a `skipped_reason`, when the gate
fires.** An issue whose PR was created and then refused by the Phase 5.1b
dependency gate writes **exactly one** line, at that iteration, with
`outcome: blocked_by_dependency` (no `skipped_reason`) — and is then added to the
session skip list so the continuing loop cannot re-pick it and log a second line.
The `skipped_reason: blocked_by_dependency` value is reserved for the different
case where an issue is skipped **before** resolution starts (Phase 1's triage
graph marks it blocked, so no PR exists). One line per issue, never both.

Populate from the iteration's known values plus the resolver's returned
telemetry: `ts` (current UTC, ISO 8601), `event_id` (parallel lanes only — the
stable run/lane identifier persisted at scheduling), `issue` (the number), `mode` (the
auto-pilot merge mode — `conservative` / `balanced` / `aggressive`), `skill`
(`auto-pilot`), `outcome` (one of the six categorical labels), `pr` (the PR
number when one was created, else `null`), and — from the resolver's report-back
— `qa_cycles`, `ceiling`, `breach_reason`, `complexity`, `profile`,
`agent_overrides`, `duration_s`, `phases`, `tokens`, `agents`, `model` and `effort` when present (`profile` is the adaptive-effort profile the resolve
chose, `light` or `full`; omit it when the resolver returned none). Fold
`ceiling` / `breach_reason` / `phases` through unchanged when the resolver returned them. A
gate decline (a `failure` carrying `skipped_reason`) is a `skipped` line with that
reason, never `failed`.

**`tokens`, `agents`, `duration_s` — the row agrees with a footer.** A per-issue
row carries what that issue's resolver reported, the values its own *Run Stats
Footer* printed: fold them through unchanged. Write `tokens` only when the
resolver returned a host-reported count — never derived, estimated or `0` — and
omit `agents` when it returned none. The loop-wide footer auto-pilot prints
(`references/run-stats.md`) covers the whole loop — triage, reviews, every lane
— and is written to no row, so rows never sum to it. `model` / `effort` are the
resolver's, when it returned them. **`skill_version`** is auto-pilot's own
`metadata.version`, on every line.

**`verification`** comes from the PR review (*Step 3.2*), never the resolver.
Write it on every line whose PR was reviewed (batch: primary line only); omit
it on `failed` and `skipped`.

**`rules_hit`** is the union of the resolver's returned list and *Step 3.2*'s:
`[]` when either review ran with none; omitted when neither ran. Batch: primary
line only.

**`break_glass`** is `true` only on a `merged` or `partial_followup` line
whose review returned `break_glass: true` (*Step 3.2*): the merge floor was
met through the repo's break-glass label. Omit it otherwise.

**`agent_overrides`** records whether the configured `agents.*` overrides
reached this issue's spawns (`references/docs/run-log-schema.md`). Merge the resolver's
returned value with the tally of auto-pilot's **own** per-issue spawns that had
an override configured (the PR reviewer and any fixer): all `applied` →
`applied`; all `fallback` → `fallback`; any mix → `partial`. **Omit the field
when neither side had an override configured** — so a `skipped` line, which
spawned nothing, never carries it. Never write `null` or a fourth value:
`gi-runlog.py` rejects it (exit 3). **When the outcome is `skipped`, always include
`skipped_reason`** (e.g. `already_resolved`,
`blocked_label`, `blocked_by_dependency`, `in_skip_list`, `assigned_to_other`,
`quarantined`); a skip never ran the resolver, so it carries no resolver
telemetry.

**`quarantined` is a `skipped_reason`, never an `outcome`, and never doubles a
line.** The iteration that *applies* the quarantine label is a `failed`
iteration and writes its one `failed` line as usual — the quarantine is decided
from that line, so no second line is written for it. `skipped_reason:
quarantined` belongs to the **later** run that skips the issue because it carries
`autopilot.quarantine_label`, which is an ordinary skip before resolution
started. One line per processed issue.

**Which later run writes that line, and which writes none.** In **explicit list
mode** the user named the issue, so it gets an `[Issue {i}/{total}]` slot and its
one `skipped` line with `skipped_reason: quarantined`
(`references/explicit-list-mode.md` → *Loop behavior*). In **triage mode** the
label is a pick filter: *Step 1.2* drops the issue from the candidates, or — on a
reused cache whose labels predate the label — *Step 1.2b*'s post-pick re-check
rejects it and re-picks. Either way the issue is never processed, so it writes
**no** line at all, exactly as a `wontfix` issue does. Both are the same
rule: one line per *processed* issue, and a candidate filtered before the spawn
was not one.

## The run-log entry

Append exactly **one JSON line** to `.idd/runs.jsonl` (schema: `references/docs/run-log-schema.md`) for **every processed issue including skips**, except the in-batch `already resolved in batch` skip. Resolvers run with `--no-run-log` and return telemetry for it: `ts`, `issue`, `mode`, `skill`, `outcome`, `pr`, plus `qa_cycles` / `ceiling` / `breach_reason` / `complexity` / `profile` / `agent_overrides` / `duration_s` / `phases` when present, and `tokens` / `agents` / `model` / `effort` as the resolver's footer reported them. Auto-pilot adds its own `skill_version` and the review's `verification` (*Step 3.2*), and merges the resolver's `rules_hit` with the review's. **A `skipped` outcome always carries `skipped_reason`.** The sequential/batch write is non-fatal (no `python3`, exit 2 or 4 → raw fallback); a parallel lane persists `event_id` as `log_pending`, appends once, then checkpoints `logged`.

```bash
# Sequential/batch path:
printf '%s' "$run_json" | python3 references/scripts/gi-runlog.py --append
# Fallback when `python3` is unavailable or the script exits 4 (sequential/batch only):
# mkdir -p .idd && printf '%s\n' "$run_json" >> .idd/runs.jsonl

# Parallel lane — event_id is persisted before this call:
printf '%s' "$run_json" | python3 references/scripts/gi-runlog.py --append-once
# No raw fallback: leave the lane log_pending and retry on resume.
```

**Exit 3:** the record itself is invalid and nothing was written. This is a stop, not a degrade: never append `$run_json` raw. Correct the record and re-run, or drop the line.

Append only; never rewrite prior lines. Then loop back to Phase 1.
