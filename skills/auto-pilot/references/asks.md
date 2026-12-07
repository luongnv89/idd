# Asks — a question on the issue instead of a stop

An **ask** is one comment on a blocked issue that puts one decision to a maintainer. `references/scripts/gi-route.py` owns its format, its options and every verdict read from one (its docstring is the grammar); this file is the procedure. `{prefix}` is `triage.route.label_prefix`. `$login` is `login="$(gh api user --jq .login)"`, set again in each command that uses it.

**Never act on an `open` ask.** Never write an ask's text, an answer or a record yourself: post only what the script rendered. Never perform a reserved action, whatever the answer — a person does it, and the answer only says whether agents may go on.

## Write an ask

| The loop needs a person because | `ask` object |
|---|---|
| a critical issue's review cycles ran out | `{"kind": "review-exhausted", "pr": {pr_number}, "cycles": {review_cycles}, "findings": {remaining issue count}, "pre_existing": {pre-existing count}}` |
| the next step on #{N} is an action SKILL.md's *Autonomy Philosophy* reserves for a person | `{"kind": "reserved", "action": "…"}` — `force-push`, `delete-branch`, `repo-settings`, `deploy`, `publish` or `destructive` |

1. Write `{"number": {N}, "ask": {…}}` to `.idd/cache/ask-{N}.json` with the Write tool — counts and tokens only, never a finding's text — and render it from the live issue:

   ```bash
   mkdir -p .idd/cache && gh issue view {N} --json number,labels,comments > .idd/cache/ask-issue-{N}.json && python3 references/scripts/gi-route.py --ask --login "$login" --issue .idd/cache/ask-issue-{N}.json < .idd/cache/ask-{N}.json; ec=$?; rm -f .idd/cache/ask-issue-{N}.json .idd/cache/ask-{N}.json; exit "$ec"
   ```

2. **`ask` is text** — write it to `.idd/cache/ask-{N}.md` with the Write tool, run `gh issue comment {N} --body-file .idd/cache/ask-{N}.md`, delete the file. **`ask_skip` is set** — the question is already on the issue: post nothing. **Anything else** (a non-zero exit, unparsable output, an empty `$login`, a failed comment) — print `⚠ Ask not written for #{N} — held by its label alone`.
3. Hold the issue whatever step 2 did, unless `ask_skip` is `released` (print `○ #{N} released by an answered ask — not held again`): `gh issue edit {N} --add-label "{prefix}needs-human"`; if that fails, run `gh label create "{prefix}needs-human"` whatever it returns and retry once. Then `python3 references/scripts/gi-issue.py {N} --invalidate`. Later runs and every label-only consumer skip on this label.
4. Add the issue to the session skip list and continue with the next one.

## Collect answers

Once per run, before the first pick; `--dry-run` prints the rows and acts on nothing:

```bash
mkdir -p .idd/cache && gh issue list --state open --search 'label:"{prefix}needs-human","{prefix}needs-info"' --json number,labels,comments --limit 100 > .idd/cache/asks.json || { rm -f .idd/cache/asks.json; exit 4; }
python3 references/scripts/gi-route.py --asks --login "$login" < .idd/cache/asks.json; ec=$?; rm -f .idd/cache/asks.json; exit "$ec"
```

A non-zero exit or unparsable output: print `⚠ Asks unreadable — no answer acted on` and go on. Otherwise:

- Print one `⚠ #{N}: answer by @{login} ignored — {why}` line per `ignored` row and name each under `Uncertainty` in the final summary. Never reply to one.
- Read each number in `reread` whole, because the list carries only an issue's first 100 comments: `gh issue view {N} --json number,labels,comments > .idd/cache/asks.json`, then the command's second line. A failed read leaves that issue alone.
- Leave an `open` row alone: silence, age and any other comment are never an answer.
- An `answered` row comes from an account GitHub calls an owner, member or collaborator, which is not yet write access. Before acting, run `gh api repos/{owner}/{repo}/collaborators/{login}/permission --jq .permission` for each login in the row's `confirm`: act only when every one prints `admin`, `maintain` or `write`. Anything else, or a failed call: do not act, do not record, print `⚠ #{N}: answer by @{by} ignored — write access of @{login} not confirmed`, name it under `Uncertainty`, and read the issue again without that account: add `--deny` and the login to the command's second line, and judge the rows it then gives.
- Act on each confirmed `answered` row by its `effect`. **Act first, record last**, so a killed run repeats the action instead of losing it:

| `effect` | Act | Route label |
|---|---|---|
| `keep` | nothing | stays |
| `release` | remove the label; the pick may take the issue again | `gh issue edit {N} --remove-label "{prefix}{label}"`, confirm with `gh issue view {N} --json labels`, then `python3 references/scripts/gi-issue.py {N} --invalidate` |
| `merge` | run one iteration for #{N} that starts at *Step 3.1* with PR `{pr}` — no pick, no resolver; it counts toward the iteration limit. For it the effective mode is `aggressive` with `merge_partial: true`, and every merge gate still runs | removed as for `release` once the PR is merged; stays when it is not |

**Record** — write the row (plus `"result": "not-done"` when a `merge` answer did not end in a merge) to `.idd/cache/ask-{N}.json` with the Write tool and run:

```bash
python3 references/scripts/gi-route.py --ask-resolve < .idd/cache/ask-{N}.json; ec=$?; rm -f .idd/cache/ask-{N}.json; exit "$ec"
```

Post its `comment` field as in *Write an ask* step 2 and print `✓ #{N}: ask answered by @{by} — option {option} ({effect})`. A label removal that cannot be confirmed, or a record that cannot be rendered or posted: print `⚠ #{N}: answer not recorded — the next run repeats it`, and after a `release` add the label back so that run finds the ask.

**Open asks for the final summary** — after the last iteration, run the *Collect answers* command once more, `reread` included, and list its `open` rows. Unreadable: print `Open asks: unknown` and say so under `Uncertainty`.

## View

`/auto-pilot --asks` lists what the agents are waiting on the current user for. The view writes nothing: no lock, no run state, no label, no comment, no run-log line. It runs *Prerequisites* 1–4 and the config load, then only this section.

Run the *Collect answers* command with `--assignee "$login"` after `--login "$login"`, `reread` included: the script keeps the open asks assigned to that user, oldest first. Print each row:

```
◆ Open asks for @{login} ({n})
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  #{number} │ asked {asked_at} │ blocks {blocks}
    {question}
    1. {option 1} (recommended)
    2. {option 2}

  To answer: comment `/idd answer N` on the issue.
```

No rows: `✓ No open asks for @{login}`. A non-zero exit, unparsable output or an empty `$login`: `⚠ Asks unreadable — open the issues labelled {prefix}needs-human or {prefix}needs-info`. Then the run-stats footer (`references/run-stats.md`) with `elapsed n/a` and `agents 0`, and stop.
