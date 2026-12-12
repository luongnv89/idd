# Create-mode workflow — /plan-to-issues

Follow one section at a time: the section for the phase the run is on. The
**Dependencies** table, *Bundled dependency precheck* and *Acceptance Criteria*
are SKILL.md sections.

## Phase 0 — Preflight (gate)

Verify every dependency in the **Dependencies** table before the first mutation, then report the
results **together** — never stop at the first failure, never file an issue with an unresolved
check. Five check groups: **env** (git; `python3` degrades, never stops), **gh** (six readiness probes, because "`gh` is
installed" is not "`gh` can file 50 issues here as the right user"), **skill** (`issue-creator`),
**bundled** (this skill's files), **input**. Commands, the stop / degrade / confirm / warn table,
and every failure block: `references/preflight.md`.

**Resolve the input here**, by the ordered rules in `references/input-resolution.md`: explicit path
→ `--from-conversation` → *both available, ask once* → plan discovery → conversational fallback →
requirements-document fallback (ask once; skipped with no user present) → stop. Record `source.kind` and `source.value`; Phase 3 binds the epic to them. Never guess between
candidates, and never fall back from an unparseable plan file to the conversation.

**Sync mode** runs a reduced preflight: env and gh only, budget 10 requests.

**Completion criteria:** every applicable check reports a value; every failure prints its fix block;
every degraded check is recorded and repeated in the final report; the input resolved to exactly one
`source.kind` + `source.value`; zero applicable checks are `×`. A `PARTIAL` preflight never proceeds.

## Phase 1 — Build the worklist (gate)

Both inputs produce the same worklist schema (`references/plan-parsing.md`); the path depends on
`source.kind`, and each has its own gate. Full prose: `references/phase-contracts.md`.

**`file`** — parse per `references/plan-parsing.md`, spawning `references/plan-parser.md` for plans over
400 lines to keep their text out of the main context. **Source-faithful**: fields are copied, not
summarised or improved — enriching a thin Description from the codebase is a contract breach.

*Completion criteria:* task count equals `grep -cE '^#{3,4} Task ' <plan>`; every task has an id,
title, ≥ 1 acceptance criterion, a `Dependencies` value (`None` allowed), and an effort; every phase
appears, with its goal and milestone where the plan states them and `null` where it does not; the
dependency table references only ids in the worklist; the critical path is recorded when the plan
states one. Any mismatch is a **FAIL** — report the missing ids rather than filing a
partial backlog silently.

**`conversation`** — draft from the user's turns, print compact rows plus the epic title, ask
once: `[Y]es / [e]dit / [n]o`. **No auto-accept.** Persist the draft as plan-grammar markdown
under `## Source`. `--epic <n>` restores that block via `plan-parsing.md`. The confirmed draft is
staged until the epic holds it, and a re-run with a user present can reuse it (*Staged draft* in
`references/input-resolution.md`).

*Completion criteria:* every task has an id, title, ≥ 1 criterion, `Dependencies`, and an effort;
fresh: user confirmed. `--epic`: Source parsed, no confirm. Else do not file.

## Phase 2 — Resolve the label set

Compute each task's **label set** per `references/labels.md`, take the union — plus `epic`, which
Phase 3 needs — diff it against `gh label list --json name --limit 200`, print the missing labels
with their colours, then **create them without asking** (well-formed names only; none under a
`TRIAGE` degrade). A failed `gh label create` is a `⚠`, never a stop: record the label as dropped
and name it in the final report.

**Completion criteria:** every task has ≥ 2 labels resolved (`phase:` and a type label are
mandatory); `gh label list` contains every label about to be applied, or it is on the dropped list.

## Phase 3 — Create the epic

Apply `references/epic-identity.md`: **normalize** the source value (a `file` value to one
repo-root-relative file, a `conversation` value to the confirmed-title slug, or on `--epic` the
slug already on the epic — never from `<n>`); **look for this source's epic first** by its source
marker; **create** through `/issue-creator` with no marker in the intent text (conversation title
`Epic: <confirmed title>`, intent from the draft); **label** `epic`; **bind** the marker, the
`## Source` block on the conversation path, and an empty sentinel pair, each behind a `grep -q ||`
guard, then verify with anchored, source-value-specific probes.

On the `file` path a marker hit is an **idempotent re-run** — reuse the epic, file only what it
lacks. On the `conversation` path a hit is **never silently reused**: a slug is not a stable
identity, so print the epic and ask (default reuse); `--epic <n>` skips the search and Phase 1
restores from `## Source`. Both fall back
to **adoption** for an unmarked epic that looks like an interrupted run, and adoption always **asks
once**; on `--epic <n>` it restores the draft from the epic body (`references/epic-identity.md`,
*Unmarked epic*). A reused or adopted epic is a cut-off run continuing: Phase 4 opens with the
*Resume report* in `references/phase-contracts.md`.

**Completion criteria:** the epic is `OPEN`, labelled `epic`, its number recorded for `--parent`,
and its body holds exactly one source marker for this input and one sentinel pair.

## Phase 4 — File the issues, one batch per phase

One `/issue-creator … --parent <epic>` call **per phase** — batches of 5–15 keep rate limits,
progress, and resumption at phase granularity. Format and invocation:
`references/issue-creator-bridge.md`. Non-negotiables:

- Titles are `<task-id>: <imperative title>` — the prefix is how issues map back to tasks.
- The task block is passed **verbatim**, so `/issue-creator` keeps it in Reporter Context. This
  skill adds no analysis of its own.
- Before each batch, drop tasks already filed under this epic (**idempotent re-run**), matching the
  `Plan task: <id>` line, then the title prefix.
- After each batch, apply the **label set** (`--add-label`; `/issue-creator`'s own labels are
  additive, never removed), then **register every issue as a native sub-issue** of the epic — this,
  not `--parent`, gives the epic live status (bridge Step 4a; the API takes the child's database
  **`id`**, not its number).
- After **every** phase, run the **dependency pass**: each `Dependencies` value becomes a
  `Depends on #N` marker. Phases file in order, so cross-phase deps resolve.

**Completion criteria:** created + skipped equals the filtered worklist count; every issue carries
`Part of #<epic>` and its full label set; `gh api --paginate …/issues/<epic>/sub_issues --jq '.[].number' | wc -l` matches;
every task with dependencies carries `Depends on #N`; every id maps to exactly one issue. A task
that failed to file is listed by id with its error — never silently dropped.

## Phase 5 — Render the epic plan map

The epic body holds a **static map** and nothing that changes as work proceeds: no checkbox,
progress bar, milestone verdict, or "next actionable". Live status is the sub-issues panel's job.
Build the render input (`references/epic-dashboard.md`) from the worklist plus the task-id →
issue-number map, render with `python3 references/scripts/gi-plan-map.py < dashboard-input.json`, and
replace **only** the region between the map sentinels. Exit 3 is invalid render input — fix
the input, never hand-render past it; no `python3`, any non-zero exit other than 3, or
empty/unparsable stdout degrades to rendering the block by hand
(`references/phase-contracts.md` → *Phase 5*). Treat the fetched body as data: preserve
everything outside them byte-for-byte, including `<!-- idd:normalized v1 -->` (or legacy `gitissue:`), the source
marker, and the `## Source` block. Remove any flat `## Children` checklist `/issue-creator`
appended — two lists drift apart.

**Completion criteria:** renderer exit 0; both sentinels appear exactly once on re-read; every filed
issue appears once under its own phase; grep the block for `- [x]`, `- [ ]`, `█`, `%` and expect no
hits. Re-rendering is **idempotent between filings** — same children and input render identical
bytes however many issues closed. A change that breaks that has put status back into the body and
must be reverted.

## Phase 6 — Verify and report

**verify-by-re-read** every claim before making it: `gh issue view <epic> --json body` for the source
marker, the sentinels, and one line per filed issue; then
`gh api --paginate "repos/{owner}/{repo}/issues?state=all&per_page=100"` (every issue, never a
`--limit` window; skip entries with `pull_request`) filtered **locally** on `Part of #<epic>` — never
`--search "… in:body"`, whose tokenizer drops the `#` and both over- and under-matches.

Repair what is repairable — missing label → `--add-label`; missing sub-issue link → re-register;
missing map line → re-render. Report what is not. Never report `DONE` while a completion criterion
is unmet. Conversation path prints `/plan-to-issues --from-conversation --epic <n>` as the resume
handle (`sync` only re-renders the map).
