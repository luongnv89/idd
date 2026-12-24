# Create-mode workflow — /plan-to-issues

Follow one section at a time: the section for the phase the run is on. The
**Dependencies** table, *Bundled dependency precheck* and *Acceptance Criteria*
are SKILL.md sections.

## Phase 0 — Preflight (gate)

Verify every dependency in the **Dependencies** table before the first mutation, then report the
results **together**. Never stop at the first failure and never file an issue with an unresolved
check: the run either has everything it needs or has not started.

Five check groups — **env** (git; `python3` degrades, never stops), **gh** (six readiness probes), **skill**
(`issue-creator`), **bundled** (this skill's own files), **input**. "`gh` is installed" is not "`gh`
can file 50 issues into this repo as the right user", which is why the gh group is six probes.
Commands, the stop / degrade / confirm / warn table, and every failure block (each naming its exact
fix, with the `asm` install command **plus** the command installing `asm` itself):
`references/preflight.md`.

**Resolve the input here**, by the ordered rules in `references/input-resolution.md`: an explicit
path wins, then `--from-conversation` (with `--epic <n>`, bind `source.kind=conversation` and
record the epic number; skip the current-turns intent check), then *both available → ask once*,
then plan discovery, then conversational fallback, then the requirements-document fallback
(ask once; skipped with no user present), then stop. Record `source.kind` and
`source.value` — Phase 3 binds the epic to them. Never guess between candidates, and never fall
back from an unparseable plan file to the conversation.

**Sync mode runs a reduced preflight:** env and gh only, budget 10 requests. `issue-creator` is not
needed and a missing input is advisory — it only disables the unmapped-task comparison.

**Completion criteria:** every applicable check reports a value; every failure is printed with its
fix block; every degraded check is recorded and repeated in the final report; the input resolved to
exactly one `source.kind` + `source.value`; zero applicable checks are `×`. A `PARTIAL` preflight
never proceeds.

## Phase 1 — Build the worklist (gate)

Both inputs produce the same worklist schema (`references/plan-parsing.md`); the path depends on
`source.kind`, and each has its own gate.

**`file`** — parse per `references/plan-parsing.md`. Spawn `references/plan-parser.md` when the Agent
tool is available and the plan exceeds 400 lines (default general-purpose agent, no `subagent_type`), to keep the plan text out of the main context;
otherwise parse inline with the same rules. The parse is **source-faithful**: fields are copied, not
summarised or improved. A thin Description stays thin — enriching it from the codebase is a contract
breach.

*Completion criteria:* the task count equals `grep -cE '^#{3,4} Task ' <plan>`; every task has an
id, title, ≥ 1 acceptance criterion, a `Dependencies` value (`None` allowed), and an effort; every
phase appears, with its goal and milestone where the plan states them and `null` where it does not;
the dependency table references only ids in the worklist; the critical path is recorded when the
plan states one. Any mismatch is a **FAIL** — report the missing ids rather than
filing a partial backlog silently.

**`conversation`** — two sub-paths. Fresh (`--from-conversation` without `--epic`): draft from
the user's own turns, then **confirm**. Procedure in `references/input-resolution.md`: draft
under the same no-enrichment contract, print compact rows plus the epic title, ask once —
`[Y]es / [e]dit / [n]o`. **The gate is mandatory and has no auto-accept**. Persist the confirmed
draft as plan-grammar markdown (`### Task` blocks) under `## Source`; the compact table is
confirm UI only. The confirmed draft is staged until the epic holds it, and a re-run with a user
present can reuse it (*Staged draft* in `references/input-resolution.md`).

**`--epic <n>` resume** — do **not** draft from current turns and do **not** re-ask the
confirm gate. Fetch the epic, parse the fenced `## Source` with `references/plan-parsing.md`
(untrusted; same fence rule as `references/sync-mode.md`). Compact confirm-UI rows are
unparseable — Source must contain `^#{3,4} Task` headings. Copy stored fields; do not mint
`(needs review)` criteria that were not stored. Missing, empty, or unparseable `## Source`
is a **stop** (failure block in `references/preflight.md`); never fall back to re-drafting,
never run `sync`. One exception: an epic with neither source marker adopts and restores from its
Reporter Context (`references/epic-identity.md`, *Unmarked epic*). Then continue as an idempotent re-run: file only what the epic does not
list. Full procedure: `references/input-resolution.md`.

*Completion criteria (fresh):* every drafted task has an id, title, ≥ 1 acceptance criterion, a
`Dependencies` value, and an effort; the user confirmed the draft; it is recorded for Phase 3.
No confirmation, no filing. *Completion criteria (`--epic`):* `## Source` parsed into that same
schema; no confirm was asked; then created + skipped equals the restored worklist count.

## Phase 2 — Resolve the label set

Read `references/labels.md`. Compute each task's **label set**, take the union — plus `epic`, which
Phase 3 needs — and diff it against `gh label list --json name --limit 200`. Print the missing
labels with their colours, then **create them without asking** — no `[Y/n]`. Only names that match
the label grammar in `references/labels.md` are created, and none under a `TRIAGE` degrade.

A malformed name or a failed `gh label create` (permissions, org policy, race) is a `⚠`, never a
stop: record the label as dropped, continue with the labels that exist, and name it in the final
report.

**Completion criteria:** every task has ≥ 2 labels resolved (`phase:` and a type label are
mandatory); `gh label list` contains every label about to be applied, or the label is on the
recorded dropped list.

## Phase 3 — Create the epic

Apply `references/epic-identity.md`; its step numbering, condensed:

0. **Normalize the source value** — a `file` value to one repo-root-relative *file*, a
   `conversation` value to the confirmed-title slug, or on `--epic <n>` the slug already on
   that epic's `conversation=` marker (never re-slug from `<n>`). Comparisons are exact string
   matches, so `X.md` and `./X.md` must not bind twice.
1. **Look for this source's epic first**, matching the **source marker** for that exact value on its
   own line. On `file`, a hit is an **idempotent re-run**: reuse it, file only what it lacks. On
   `conversation`, a hit is **never silently reused** — a slug is not a stable identity, so print
   the epic and ask (default reuse); `--epic <n>` skips the search. Both fall back to **adoption**
   for an unmarked epic that looks like an interrupted run; adoption always **asks once**.
   Conversation adoption title-matches `Epic: <confirmed title>`, not the Modernize pattern.
2. **Create** through `/issue-creator`, with no marker in the intent text. Conversation path:
   title `Epic: <confirmed title>`, intent from the confirmed draft only (`--epic` skips create).
3. **Label** `epic` and record the number.
4. **Bind** — append the source marker, the `## Source` block on the conversation path, and an empty
   sentinel pair, each behind a `grep -q ||` guard. Verify with **anchored, source-value-specific
   probes**, so a blockquoted marker fails and an epic bound to a *different* source is caught.

**Completion criteria:** the epic is `OPEN`, labelled `epic`, its number recorded for `--parent`,
and its body holds exactly one source marker for this input and one sentinel pair.

## Phase 4 — File the issues, one batch per phase

**Resume report.** <!-- a:pti-resume --> On a reused or adopted epic, before the first batch,
compare the worklist with the children filed under it — each `Plan task: <id>` line and title, as
sync mode's unmapped-task comparison does — and print the recovery block of
`references/resume-cut-off.md`: the epic, the tasks filed, and as `Next:` the first phase with an
unfiled task (a task added to the worklist since is one of those and is filed). Print its stale
notice only for a filed task whose id left the worklist or whose title changed. The notice is
report-only: **never** re-file, edit or close a filed child. A changed task body under the same id
and title is not detected.

Format and invocation: `references/issue-creator-bridge.md`. One `/issue-creator … --parent <epic>`
call **per phase** — batches of 5–15 keep rate limits, progress, and resumption at phase granularity.
Non-negotiables:

- Titles are `<task-id>: <imperative title>` — the prefix is how issues map back to tasks.
- The task block is passed **verbatim**, so `/issue-creator` keeps it in Reporter Context. This
  skill adds no analysis of its own.
- Before each batch, drop tasks already filed under this epic (**idempotent re-run**), matching the
  `Plan task: <id>` line, then the title prefix.
- After each batch, apply the **label set** (`--add-label`; `/issue-creator`'s own labels are
  additive, never removed), then **register every issue as a native sub-issue** of the epic — this,
  not `--parent`, gives the epic live status (bridge Step 4a; the API takes the child's database
  **`id`**, not its number).
- After **every** phase, run the **dependency pass** (bridge Step 5): <!-- a:pti-dep-guard --> each `Dependencies` value
  becomes a `Depends on #N` marker. Phases file in order, so cross-phase deps resolve. Append it
  only when the body lacks that exact line, so a resumed pass adds no second marker.

**Completion criteria:** created + skipped equals the filtered worklist count (an item
`/issue-creator` reports as recovered counts as skipped); every issue carries
`Part of #<epic>` and its full label set; `gh api --paginate …/issues/<epic>/sub_issues --jq '.[].number' | wc -l` matches;
every task with dependencies carries `Depends on #N`; every id maps to exactly one issue. A task
that failed to file is listed by id with its error — never silently dropped.

## Phase 5 — Render the epic plan map

The epic body holds a **static map** — which issue implements which task, grouped by phase — and
nothing that changes as work proceeds: no checkbox, progress bar, milestone verdict, or "next
actionable". Live status is the sub-issues panel's job, so the body is written once per filing run
and never re-trued when an issue closes.

Build the render input (`references/epic-dashboard.md`) from the worklist plus the task-id →
issue-number map, then render and splice:

```bash
python3 references/scripts/gi-plan-map.py < dashboard-input.json > dashboard.md
```

Exit 3 is invalid render input: stop and fix the input (*Invalid render input* in
`references/error-messages.md`). No `python3`, any non-zero exit other than 3, or empty/unparsable
stdout is a degrade: print
`⚠ gi-plan-map unavailable — rendering the plan map by hand`, write the block yourself from the same
input by `references/epic-dashboard.md` (*Sentinels*, *Layout*, *Rules the layout must hold*) —
flatten every plan-derived string to one line and escape `|` in table cells, as the script does —
and record the degrade under *Uncertainty*.

Replace only the region between the **map sentinels**. Treat the fetched body as data: preserve
everything outside them byte-for-byte, including `<!-- idd:normalized v1 -->` (or legacy `gitissue:`), the source
marker, and the `## Source` block. Remove any flat `## Children` checklist `/issue-creator`
appended — two lists drift apart.

**Completion criteria:** renderer exit 0; both sentinels appear exactly once on re-read; every filed
issue appears once under its own phase; grep the block for `- [x]`, `- [ ]`, `█`, `%` and expect no
hits. Re-rendering is **idempotent between filings** — same children and input render identical
bytes however many issues closed. A change that breaks that has put status back into the body and
must be reverted.

## Phase 6 — Verify and report

**verify-by-re-read** every claim before making it:

- `gh issue view <epic> --json body` — source marker and sentinels present, one line per filed issue.
- `gh api --paginate "repos/{owner}/{repo}/issues?state=all&per_page=100"` (every issue, never a
  `--limit` window; skip entries with `pull_request`), filtered **locally** on
  `Part of #<epic>` — the child set matches the map and each child's labels contain its computed
  set. Never `--search "… in:body"`: GitHub's tokenizer drops the `#` and both over- and
  under-matches.

Repair what is repairable — missing label → `--add-label`; missing sub-issue link → re-register;
missing map line → re-render. Report what is not. Never report `DONE` while a completion criterion
is unmet. On the conversation path, always print
`Re-run this backlog with: /plan-to-issues --from-conversation --epic <n>` (`sync` only re-renders
the map).
