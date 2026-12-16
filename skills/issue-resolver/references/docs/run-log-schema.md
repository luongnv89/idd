<!-- Generated from /docs/run-log-schema.md. Do not edit. Edit source and run ./scripts/build.sh. -->
# `.idd/runs.jsonl` — Run Log Schema

The cross-run telemetry file written by `/issue-resolver`, `/auto-pilot` and `/issue-pr-review --revert`: field
set, append rules, rotation, and the single-writer convention.

## Schema

`runs.jsonl` is an **append-only, newline-delimited JSON** file, one object per
run, deletable like the rest of `.idd/`. Its readers — `/idd-doctor`,
`scripts/idd-lint.py stats` and `corrections`, `gi-runlog.py --failure-streak` —
are **best-effort**: truncation costs only *progress toward* a quarantine, whose
durable record is the label `/auto-pilot` applies. **Rotation** bounds its size.

Full field set; *Always present* is the required minimum:

| Field | Type | Always present | Description |
|-------|------|----------------|-------------|
| `ts` | string (ISO 8601 UTC) | yes | When the run finished |
| `event_id` | string | no | Idempotency key for a parallel lane, minted at scheduling. Used only with `--append-once`; other writers omit it. |
| `issue` | integer | yes | Issue number the run processed |
| `mode` | string | yes | Resolver rows: `interactive`/`auto`. Auto-pilot rows: its merge mode (`conservative`/`balanced`/`aggressive`) |
| `skill` | string | yes | `issue-resolver`, `auto-pilot` or `issue-pr-review` — the writer |
| `outcome` | string | yes | Terminal outcome. Resolver: `success`, `already_resolved`, `failed`. Auto-pilot: `merged`, `left_open`, `partial_followup`, `blocked_by_dependency`, `failed`, `skipped`. Revert path: `revert_opened`. Standalone `/issue-pr-review` break-glass merge: `break_glass_merged` (marks the PR, not a run). |
| `pr` | integer or null | yes | PR number when a PR was created, else `null` |
| `revert_pr` | integer | no | Revert PR a `revert_opened` row opened; its `pr` is the reverted PR |
| `complexity` | string | no | Research complexity on the **3-value** run-log scale, when known. Collapse the researcher's 5-value estimate: `trivial`/`low` → `low`, `medium` → `medium`, `high`/`complex` → `high`. Never emit `trivial` or `complex`. |
| `profile` | string | no | Adaptive-effort pipeline profile: `light` (trivial fast path) or `full`. Omitted when `resolve.adaptive_effort` is `false` or the signal was unavailable. See [agent-model-effort.md](https://github.com/luongnv89/idd/blob/main/docs/agent-model-effort.md) (Complexity → profile). |
| `agent_overrides` | string | no | Whether the configured `agents.*` overrides reached the run's spawns: `applied` (all — a prompt-hint effort counts), `partial` (some), `fallback` (none: unsupported, a rejected spawn, or no Agent tool). **Omitted when no spawned role had an override configured.** |
| `qa_cycles` | integer | no | QA review-fix cycles run |
| `ceiling` | integer | no | Class QA-cycle policy ceiling: 1 for `light`, `resolve.qa_max_cycles` (default 5) for `full`+`high`, else 2. Omit unless recorded; a recorded value must be a positive integer and overrides the computed one. |
| `breach_reason` | string | no | Why `qa_cycles` exceeded `ceiling`. Required when `qa_cycles` > `ceiling`; omit otherwise; `gi-runlog` rejects an over-ceiling row without it (exit 3) and `idd-lint stats` exits 1 on such rows. |
| `first_review` | string | no | Auto-pilot rows only: the PR review's first verdict on the PR's first head. `pass` when the review returned `PASS` after one cycle with `issues_fixed` and `pre_pass_fixes` both 0, else `fail`. Omitted when no review ran, the review was resumed, or one of those fields is missing. |
| `break_glass` | boolean | no | `true` when the PR's merge floor was met through the repo's `risk.break_glass_label` (`/issue-pr-review` *Merge floor*): on an auto-pilot `merged` row whose review returned it, and on every `break_glass_merged` row. Only `true` is written; `false` is dropped, any other value is exit 3, and either value on any other row (not `merged` or `break_glass_merged`) is exit 3. |
| `verification` | string | no | `disabled` if config turned a check off, else `partial` if any criterion or dimension is not `pass` — a deferred row excluded only on a `Refs #N` PR (`/issue-pr-review` *Intentional reference*; on `Closes #N` it is `unverified`) — else `full`. Auto-pilot: from the PR review; missing counts are `partial`, never `full`. Resolver: from its PR's AC table, `partial` for an issue not ready. Omitted when nothing was reviewed. |
| `rules_hit` | array of strings | no | IDs of the review rules that produced findings, sorted and unique: ≤64 of `[A-Z][A-Z0-9_-]`, ≤32 chars. `[]` when a review ran and none fired; omitted when no review ran. |
| `duration_s` | integer | no | Wall-clock run duration in seconds |
| `phases` | object | no | Seconds per pipeline phase, `{name: int ≥ 0}` in run order; only phases that ran; need not sum to `duration_s`. ≤16 names of `[a-z][a-z0-9_-]`, ≤32 chars. |
| `tokens` | integer | no | Tokens the run consumed, ≥ 1: the count its Run Stats Footer printed. Omitted when the host reported none; never derived, estimated or `0`. |
| `agents` | integer | no | Subagents the run spawned, ≥ 0: the footer's `agents`. Omitted when that printed `n/a`. |
| `model` | string | no | Model of the session that ran it, only when the host states it. ≤64 chars, no spaces. |
| `effort` | string | no | That session's reasoning effort; same rule. |
| `skill_version` | string | no | The writer's own `metadata.version`, `X.Y.Z`. |
| `skipped_reason` | string | no | Why the issue was skipped (auto-pilot skips, any `skipped`/`already_resolved` outcome, or a `failed` run an auto-mode default No stopped): e.g. `already_resolved`, `blocked_label`, `blocked_by_dependency`, `in_skip_list`, `assigned_to_other`, `quarantined`, `needs_clarification`, `route_needs_human`, `claimed_elsewhere`, `plan_awaiting_approval`, `empty_body`, `large_scope`, `max_commits_exceeded`, `split` |

Example lines:

```jsonl
{"ts":"2026-06-26T14:31:07Z","issue":141,"mode":"auto","skill":"issue-resolver","complexity":"medium","profile":"full","qa_cycles":2,"outcome":"success","pr":150,"duration_s":372,"tokens":128400,"agents":4,"skill_version":"0.21.1"}
{"ts":"2026-06-26T15:02:41Z","issue":152,"mode":"auto","skill":"issue-resolver","complexity":"low","profile":"light","qa_cycles":1,"outcome":"success","pr":161,"duration_s":94,"phases":{"preflight":9,"research":21,"plan":6,"implement":38,"qa":14,"deliver":6}}
{"ts":"2026-06-26T14:48:12Z","issue":118,"mode":"balanced","skill":"auto-pilot","outcome":"skipped","pr":null,"skipped_reason":"blocked_by_dependency"}
```

**Footer agreement.** A row states no cost its footer did not: `tokens` and
`agents` are the values the run's Run Stats Footer printed, and `duration_s`
reads the same clock as its `elapsed`. No footer value, no field.

**Append rules:**
- Create `.idd/` with `mkdir -p` if absent, then append one line ending in a
  single `\n`. Never rewrite or reorder existing lines.
- Plain `--append` writes are **best-effort and non-fatal**. A parallel lane's
  `--append-once` failure instead leaves its durable state at `log_pending`; it
  never raw-appends, and resume retries the same event.
- **No schema migration**: optional fields may appear over time, so readers must
  tolerate missing and unknown keys. Absent optional fields are omitted, never
  written as `null` — except `pr`, which is always present.

**The `gi-runlog` helper.** A skill bundling `references/scripts/gi-runlog.py`
should pipe the record to it on stdin rather than hand-roll the append: it
enforces every rule above — required-field and `outcome` validation, the 5→3
`complexity` collapse, dropping `null` optional keys, filling an absent `ts` from
UTC, and the canonical key order (the example lines', not the table's). Its modes
are mutually exclusive. `--append` (default) creates `.idd/` and appends one
`\n`-terminated line to `--path` (default `.idd/runs.jsonl`); `--echo`
validates identically, prints the line and **writes nothing**; `--append-once`
requires `event_id`, locks its cross-process read/check/append/fsync transaction,
reuses an identical event and exits `3` on conflict. Exits: `0` ok; `2` usage;
`3` invalid/conflicting; `4` I/O failure — `--append` callers may raw-append on `4`,
parallel lanes leave `log_pending` and retry.

The one read: `--failure-streak N [--threshold F] [--log PATH]` prints
`{"mode":"failure_streak","issue":N,"streak":N,"threshold":F,"quarantine":bool}`
— that issue's latest run of consecutive `failed` records (`--threshold 0`
disables quarantine). Malformed lines are skipped. Exit `4` (log missing or unreadable) still prints the line
with `streak: 0`, so nothing is quarantined on unread evidence. Without the
script: count bottom-up, skipping other issues, stopping at the first
non-`failed` record.

**Rotation (size/age).** Before an append-mode write, `gi-runlog.py` renames it to a sibling segment
`runs-<YYYYMMDDTHHMMSSZ>.jsonl` (UTC, `-N` on a collision) once
it has reached `--rotate-max-bytes` (default 1048576) **or** sat idle past
`--rotate-max-days` (default 30); the record then starts a fresh log. Age is the
file's mtime, never a `ts`. A failed rename warns and the record still appends.
`--no-rotate` disables it; `--echo` and the raw fallback never rotate.

Readers window: the streak read, the `--append-once` dedup scan and
`scripts/idd-lint.py stats` read the newest `--tail-segments` (default
10) segments plus the active log, oldest first, as one logical log. A record past
that window is out of every reader's scope, so its `event_id` may be reused.

**Single writer under `/auto-pilot`:** `/auto-pilot` runs `/issue-resolver` as a
subagent; both appending would double-count every issue in `/idd-doctor`'s
metrics. So it passes the resolver `--no-run-log`, which **returns** its
telemetry — run `status` (the `outcome`),
`qa_cycles`, `ceiling`, `breach_reason`, `complexity`, `agent_overrides`,
`duration_s`, `phases`, `tokens`, `agents`, `model`, `effort`, `rules_hit` — and the orchestrator folds it into one enriched line. The flag is **orthogonal to
`--auto`/`IDD_AUTO_MODE`**: a standalone `/issue-resolver <N> --auto` still logs.
The rule: the outermost skill is the single writer; an inner resolver stays silent.

**Batch fan-out (one line per attempted issue).** The *Batch Resolver* path
(`/auto-pilot --issues`) **fans the one batch result out into one line per
attempted issue**, never per PR — the shared
`pr` and `complexity` on every line, the batch-scalar `qa_cycles`,
`duration_s`, `phases` and `agent_overrides` on **one line only** (`tokens` and `agents` too) so `/idd-doctor`'s medians and counts are not weighted
N-fold. At batch time only the issues in `issues_resolved` get a line. No `failed` line is written at batch time; every
unresolved attempted issue — including the batch's primary (spawn-position)
issue, whose `optimized_order` slot is already consumed — is re-queued for
individual resolution, which writes its one line: no double-count and
no inverse under-count. One carve-out: the later `already resolved in batch` skip
is display only and writes no run-log line. Authored contract:
`src/skills/auto-pilot/references/explicit-list-mode.md` (*Run-log fan-out for
the batch*).