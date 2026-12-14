# Asks — a question on the issue instead of a stop

An **ask** is one comment on a blocked issue that puts one decision to a maintainer. `references/scripts/gi-route.py` owns its format, options and verdicts (its docstring is the grammar); this file is the procedure. `{prefix}` is `triage.route.label_prefix`. `$login` is `login="$(gh api user --jq .login)"`, set in each command that uses it.

**Never act on an `open` ask.** Never write an ask's text, an answer or a record yourself: post only what the script rendered. Never perform a reserved action, whatever the answer: it only says whether agents may go on.

**Asks need this account's write access.** In the no-merge mode of *Prerequisites* step 9, print `⚠ Asks off — no write access` once and write, collect and act on no ask: *Write an ask* runs only its steps 3 and 4.

**Look up before you trust.** The script believes a marker or an answer only from an account whose write access it was given — the issue's author included when they have it. When its output has a non-empty `confirm`, run `gh api repos/{owner}/{repo}/collaborators/{account}/permission --jq .permission` for each login in it (a failed call or empty output is `failed`: the script then judges no issue naming that account), then run the same script line again with `--perm` and one `{account}={permission}` per login appended, and judge that output only. Delete a command's cache files after its last read, never before.

## Write an ask

| The loop needs a person because | `ask` object |
|---|---|
| a critical issue's review cycles ran out | `{"kind": "review-exhausted", "pr": {pr_number}, "head": "{head}", "cycles": {review_cycles}, "findings": {remaining issue count}, "failures": {failures}, "pre_existing": {pre-existing count}}` — `{head}` is what `gh pr view {pr_number} --json headRefOid --jq .headRefOid` prints after the review |
| a `merge` answer was refused | `{"kind": "review-exhausted", "pr": {pr}, "head": "{head}", "failures": {the last review's count, else the row's}, "refused": "{refusal}"}` |
| the next step on #{N} is an action SKILL.md's *Autonomy Philosophy* reserves for a person | `{"kind": "reserved", "action": "…"}` — `force-push`, `delete-branch`, `repo-settings`, `deploy`, `publish` or `destructive` |

1. Write `{"number": {N}, "ask": {…}}` to `.idd/cache/ask-{N}.json` with the Write tool — counts and tokens, never a finding's text — and render it from the live issue:

   ```bash
   mkdir -p .idd/cache && gh issue view {N} --json number,title,body,labels,comments > .idd/cache/ask-issue-{N}.json && python3 references/scripts/gi-route.py --ask --login "$login" --issue .idd/cache/ask-issue-{N}.json < .idd/cache/ask-{N}.json
   ```

2. **`ask` is text** — write it to `.idd/cache/ask-{N}.md` with the Write tool, run `gh issue comment {N} --body-file .idd/cache/ask-{N}.md`, delete the file. **`ask_skip` is `confirm`** — look up, run the line from `python3` on again. **Any other `ask_skip`** — post nothing. **Anything else** (a non-zero exit, unparsable output, an empty `$login`, a failed comment) — print `⚠ Ask not written for #{N} — held by its label alone`.
3. Hold the issue whatever step 2 did, unless `ask_skip` is `released` (print `○ #{N} released by an answered ask — not held again`): `gh issue edit {N} --add-label "{prefix}needs-human"`; if that fails, run `gh label create "{prefix}needs-human"` whatever it returns and retry once. Then `python3 references/scripts/gi-issue.py {N} --invalidate`.
4. Add the issue to the session skip list and continue.

## Collect answers

Once per run, before the first pick; `--dry-run` prints the rows and acts on nothing:

```bash
mkdir -p .idd/cache && gh issue list --state open --search 'label:"{prefix}needs-human","{prefix}needs-info"' --json number,title,body,labels,comments --limit 100 > .idd/cache/asks.json || { rm -f .idd/cache/asks.json; exit 4; }
python3 references/scripts/gi-route.py --asks --login "$login" < .idd/cache/asks.json
```

A non-zero exit or unparsable output: print `⚠ Asks unreadable — no answer acted on` and go on. Otherwise, with `confirm` empty:

- Print one `⚠ #{N}: {what} by @{login} ignored — {why}` line per `ignored` row and name each under the final summary's `Uncertainty`. Never reply to one.
- Read each number in `reread` whole (a list carries only an issue's first 100 comments): `gh issue view {N} --json number,title,body,labels,comments > .idd/cache/asks.json`, then the second line and its lookup. A failed read leaves that issue alone.
- Leave an `open` row alone: silence, age and any other comment are never an answer. One exception, `edited: true`: the title or body changed after the ask, so no release answer to it counts. Ask again for the current text — *Write an ask* steps 1–2 with `{"kind": "again", "reason": "{reason}"}`; the label stays.
- Act on each `answered` row by its `effect`. **Act first, record last**: a killed run then repeats the action instead of losing it:

| `effect` | Act | Route label |
|---|---|---|
| `keep` | nothing | stays |
| `release` | remove the label | `gh issue edit {N} --remove-label "{prefix}{label}"`, confirm with `gh issue view {N} --json labels`, then `python3 references/scripts/gi-issue.py {N} --invalidate` |
| `merge` | run one iteration for #{N} with PR `{pr}` and the row's `head` — no pick, no resolver, and no fix unless the head has moved; it counts toward the iteration limit. *Critical issues: ask, then continue* has the rest | keep until *Finish a pending merge* confirms the record |

**Pending merges.** Before starting a `merge` iteration, save a locator under the git common directory. Use only the positive issue number and the script's validated `review-exhausted` reason (`[a-z0-9-]{1,100}`); a failed write stops that iteration.

```bash
common="$(git rev-parse --git-common-dir)" && [ -n "$common" ] || exit 4
mkdir -p "$common/idd/merge-asks/{N}/{reason}"
```

At collection start, including on resume, list pending pairs independently of the open list. These paths locate issues, never authorize actions. Views and dry runs change nothing.

```bash
common="$(git rev-parse --git-common-dir)" && [ -n "$common" ] || exit 4
issue_re='^[1-9][0-9]{0,9}$'
for path in "$common"/idd/merge-asks/*/*; do
  [ -d "$path" ] || continue
  parent="${path%/*}"; n="${parent##*/}"; reason="${path##*/}"
  [[ "$n" =~ $issue_re && "$reason" =~ ^review-exhausted-pr-[a-z0-9-]+$ ]] || continue
  printf '%s %s\n' "$n" "$reason"
done
```

For each pair repeat the whole-issue read and lookup above, even if closed or unlabelled. Match the live `merge` row by number and reason; process once across both reads. For `resolved` always finish label and locator cleanup only, even when listed. For `answered` outside the open labelled list, run the entry check with `{recovery_only}` set to `yes`: only reconcile a landed PR, never update or merge. On doubt keep the locator for retry.

**Record** — write the row (plus `"result": "{refusal}"` when a `merge` answer did not end in a merge) to `.idd/cache/ask-{N}.json` with the Write tool and run:

```bash
python3 references/scripts/gi-route.py --ask-resolve < .idd/cache/ask-{N}.json; ec=$?; rm -f .idd/cache/ask-{N}.json; exit "$ec"
```

For a merge use *Finish a pending merge* before posting. Post the `comment` field as in *Write an ask* step 2 and print `✓ #{N}: ask answered by @{by} — option {option} ({effect})`. An unconfirmed release or a record that cannot be rendered or posted: print `⚠ #{N}: answer not recorded — the next run repeats it`, and after a `release` add the label back so that run finds the ask.

**Finish a pending merge.** Keep the route label through cleanup and posting. Before posting, repeat the whole-issue read and lookup: post only for the same still-answered row (reason, option, answerer and content); never repost a trusted matching record. Confirm `resolved` for that answer by the same read after posting. On failure leave the label and locator for retry. Only after confirmation, for a merged PR with no newer ask or other outstanding hold, remove the label as for `release` and confirm removal. Check the PR with `gh pr view {pr} --json state`; a refusal on an unmerged PR keeps the label. If the label is already absent, skip removal. After confirmed cleanup run `rmdir "$common/idd/merge-asks/{N}/{reason}"` (bind `common` as above). A retry finding `resolved` never repeats the merge or post.

**Open asks for the final summary** — after the last iteration, run the *Collect answers* command again, lookup and `reread` included, and list its `open` rows. Unreadable: print `Open asks: unknown`, and say so under `Uncertainty`.

## View

`/auto-pilot --asks` lists what agents await from the current user. The view changes nothing on GitHub and writes no lock, run state or run-log line; its one file is the command's cache file, deleted after the last read. It runs *Prerequisites* 1–4 and the config load, then only this section.

Run the *Collect answers* command with `--assignee "$login"` after `--login "$login"`, lookup and `reread` included: the script keeps that user's open asks, oldest first. Print:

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
