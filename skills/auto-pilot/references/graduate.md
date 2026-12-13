# Graduation — propose leaving out a route question the user always releases

**No user present to approve (a subagent, unattended, or test run): print nothing and run nothing in this file.** The same goes for a dry run, for a run with asks off (`references/asks.md`), and for a run whose own `--init` in *Step 1.0* printed no `started_at` (a `gi-state` degrade or a resumed run): never take that time from a state file, which another run may have left.

This is the run's one Self-Improve proposal and follows `references/self-improve.md`, with one difference: **a yes changes no file** — not `.idd.yml`, not this skill's SKILL.md or `references/`, and no version is bumped. You print the lines; the maintainer edits `.idd.yml`.

## What can graduate

One thing: leaving `scope` or `size` out of `triage.route.questions`, after this user answered `release` to `autopilot.graduate_after` asks of that kind in a row. `/issue-triage --route` then stops asking that question, and every other question still routes the issue. No other ask graduates: not `injection`, not a `needs-info` ask, not a critical review, and never an action reserved for a person.

`references/scripts/gi-route.py` decides (its docstring, *Streak*): it counts only answers recorded on the tracker, a different answer or another person's answer starts the count again, and any doubt about what it read gives no proposal. There is no count by hand.

## Verdict

`$login` is set as in `references/asks.md`. `{run_state.started_at}` is the `started_at` that `--init` printed; substitute it only when it reads `YYYY-MM-DDTHH:MM:SSZ`. `--enabled` takes the ids of `triage.route.questions` as separate words — the default list shown — and only when each id fullmatches `[a-z]+`: otherwise print nothing. Both `--limit` values are the same number.

```bash
mkdir -p .idd/cache && gh issue list --state all --search "sort:updated-desc" --limit 200 --json number,title,body,labels,comments,updatedAt > .idd/cache/streak.json || { rm -f .idd/cache/streak.json; exit 4; }
perm="$(gh api "repos/{owner}/{repo}/collaborators/$login/permission" --jq .permission)"; [ -n "$perm" ] || perm=failed
python3 references/scripts/gi-route.py --ask-streak --login "$login" --threshold {autopilot.graduate_after} --since "{run_state.started_at}" --limit 200 --enabled scope clarity criteria duplicate size injection --perm "$login=$perm" < .idd/cache/streak.json
```

- **`confirm` is not empty** — look each login up as *Look up before you trust* in `references/asks.md` gives it, run the last line again with one `{account}={permission}` per login appended, and judge that output only.
- **`verdict` is `none` or `skip`** — print nothing.
- **A non-zero exit, unparsable output, no `python3`, an empty `$login`** — print `⚠ Graduation check unavailable — nothing proposed` and propose nothing.
- **`verdict` is `propose`** — print the block below, filled only from the script's line.

Delete `.idd/cache/streak.json` after the last read, never before.

## Proposal

```
○ Optional: you released the last {count} `{question}` asks ({reason}): #{issues}.
  {n} asks of this kind are still unanswered among the issues read: #{open}.
  To stop asking this question, set in .idd.yml:

    triage:
      route:
        questions: [{questions}]

  Nothing changes unless you make that edit. Held issues keep their label and ask.
```

`{issues}` and `{open}` are the script's numbers, comma-separated, each after a `#`; `{n}` is how many `open` holds; `{questions}` is its `questions` ids, comma-separated. With `open` empty the second line reads `0 asks of this kind are still unanswered among the issues read.` Only the user's explicit reply to this block is an answer to it. On a yes, say that the edit is theirs to make and change nothing; on a no, or with no reply, change nothing either. Never answer, release or record an ask because of this proposal.
