# Discovered issues

A problem this run saw and will not fix becomes its own issue, so the next triage finds it. It carries the label `discovered` and ends with `Discovered in #{N}`, `{N}` being the issue or PR this run works on. The marker says where the problem was found; it is not a dependency and never blocks a merge.

## What to list

One finding per problem, of the kinds the calling step names. Each has `kind`, `title` (imperative, under 70 characters), `observation` (what you saw, in your own words), an optional `location` (`path:line`) and `file`:

- **`file: true`** adds `type` (`Bug` with `current` and `expected`, `Improvement` with `current` and `proposed`, or `Feature`), `description`, `criteria`, `priority` (`P0`-`P3`) and `effort` (`XS`-`XL`). They state intent only: the behaviour wanted, never a path, a line or a cause. Code-level detail stays in `observation` and `location`, kept as the issue's Reporter Context.
- **`file: false`** adds a `reason`. Only a `note` or `out-of-scope` finding may go unfiled, and only when no criterion about observable behaviour can be written for it (a naming or style preference).

`confidence` is `{"type", "priority", "effort"}` and a criterion is `{"text", "confidence"}`: `high` or `medium` for a value you can state from what you saw. Without one the value renders `(needs review)`.

## File

Script paths resolve against the skill's directory; run from the repo root.

1. Write `{"findings": [...]}` to a temp file `$findings` with the Write tool (it holds code text, never a command-line word), then:

   ```bash
   { gh api --paginate "repos/{owner}/{repo}/issues?labels=discovered&state=all&per_page=100" \
       --jq '{existing: {fetched: true, issues: [.[] | select(.pull_request | not) | {number, title, body, state}]}}' \
     && cat "$findings"; } | python3 references/scripts/gi-spinoff.py discovered --source {N} > "$out"
   ```

   The read lists every issue already filed, so a re-run files nothing twice. **Exit 3:** correct the finding it names and re-run. **Any other non-zero exit, no `python3`, or output that is not JSON:** print `⚠ Discovered issues not filed — {reason}`, create nothing, and report each finding as `○ not filed — {title} (filing unavailable)`. Never file from a listing that was not read.
2. For each `create` entry `{i}` (from 0), write `body` to a file and run `title="$(i={i} python3 -c 'import json,os;print(json.load(open(0))["create"][int(os.environ["i"])]["title"])' <"$out")" && [ -n "$title" ] && gh issue create --body-file "{file}" --label "{labels, comma-joined}" --title "$title"`. Never type the title: its `$(…)` runs. If a label is missing, run `gh label create {label} --description "Found while working on another issue"` for each of its `labels` the repo lacks and retry once.
3. Re-read it: `gh issue view {n} --json number,labels,body`. Without the `discovered` label or the last line `Discovered in #{N}`, print `⚠ #{n} filed without its label or marker` and create no more.
4. After the last create run `python3 references/scripts/gi-backlog.py --invalidate`; a failure is a `⚠` line only.

## Report

Print `Discovered issues:`, then each entry's `report` line: `create` first (`{number}` replaced by the new number, or `✗ not filed — {title} (create failed)`), then `existing`, then `waived`. With no finding print nothing. The numbers go in this report and in return fields only, never in a PR body or a commit message, where triage reads an issue number as already fixed.
