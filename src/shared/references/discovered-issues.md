# Discovered issues

Before saving or publishing anything, screen each finding, including grouped remainders. Withhold vulnerabilities, secrets and uncertain disclosures. Follow repository policy; never put details in a public issue, ask, log or return. For sensitive source labels require explicit consent before any write; unattended, decline or doubt: `withheld — private review required`. Never claim a withheld remainder is tracked.

## Fix or file

A finding that takes little effort is fixed in this run instead of becoming an issue. "Little effort" means a fix confined to one file this change already touches, checked by a later review cycle. A finding is fixed in the run when all of these hold, else it is filed:

1. It is a `pre-existing`, `note` or `out-of-scope` finding. A flaky test and a review remainder are always filed.
2. Its category is neither `security` (the screen above governs it) nor `constraints` (a stated constraint stays the reporter's call).
3. It names at least one place, and every place it names is in one file.
4. That file is in `git diff --name-only "origin/${base}"...HEAD`.
5. It has not had its fix attempt in this run. Each finding gets one attempt.
6. A review cycle remains after the fix to check it.
7. Fewer than three fix attempts are spent in this run, taken in the order the reviewer reported the findings.

Write `{"changed": [paths from rule 4], "cycle_left": <rule 6>, "attempted": <attempts spent>, "findings": [{"kind", "category", "location", "locations", "tried"}]}` (`location` as `path:line`; `locations` as the reviewer returned them) to a temp file with the Write tool and run `python3 references/scripts/gi-spinoff.py inloop` with it on stdin, from the repo root. It returns one verdict per finding, `fix` or `file` with the rule that failed as `reason`. Exit 3: correct the request and retry. No `python3`, another exit or unparsable output: apply the seven rules by hand, in order.

Send each `fix` finding to the fixer with the cycle's fix request, marked `in_loop: true`; a cycle that is otherwise clean still sends that request. A finding the fixer lists under `fixed` that no review since has reported again is closed: return it as a `fixed` row (*Report*) and name it in the run's report. Every other attempted finding is `tried` from then on, so it is filed; so is every `file` verdict, by *What to list* below. A `tried` finding is filed even when the final review cycle does not report it again: carry its `kind`, `location`, `observation` and description to the filing step, listed once. Every attempted finding so ends the run as a row in *Report*. In-loop findings never enter the premise ledger or the stagnation comparison.

## What to list

One per problem: `kind`, `title` (imperative, under 70 characters), `observation` (stable evidence; preserve on retry), optional `location` (`path:line`) and `file`:

- **`file: true`** adds `type` (`Bug` with `current` and `expected`, `Improvement` with `current` and `proposed`, or `Feature`), `description`, `criteria`, `priority` (`P0`-`P3`) and `effort` (`XS`-`XL`). They state intent only: the behaviour wanted, never a path, a line or a cause. Code-level detail stays in `observation` and `location`, kept as the issue's Reporter Context.
- **`file: false`** adds a `reason`. Only a `note` or `out-of-scope` finding may go unfiled, and only when no criterion about observable behaviour can be written for it (a naming or style preference).

`confidence` is `{"type", "priority", "effort"}` and a criterion is `{"text", "confidence"}`: `high` or `medium` for a value you can state from what you saw. Without one the value renders `(needs review)`.

## Limits

A filed finding's own run finds more, so without a bound the follow-ups of one issue never end. After the screen above and *Fix or file*, the script in *File* holds what a run would create to two limits. A `flaky-test` and a `review-remainder` always get their own issue. A withheld finding is never listed: it takes no slot and enters no group.

1. **One generation.** A worked issue whose body carries a `Discovered in` marker is itself a follow-up: its run closes the topic and files nothing further. Each finding is `deferred`, reason `generation`.
2. **Three new issues per `{N}`**, counting those already filed from it, flaky and remainder issues first. Past three, the free slots but one stay single issues in the order listed, and the rest share one grouped issue: a `create` entry with `members`, labelled `discovered` only. `{N}` gets one grouped issue: a finding with no slot left is `deferred`, reason `run-limit`.

A `deferred` finding is filed nowhere. It stays in *Report* with its reason, and a person files it if it still matters. Only the script applies the limits: when it cannot run, *File* creates nothing.

## File

Script paths resolve against the skill's directory; run from the repo root.

1. Write `{"findings": [...]}` to a temp file `$findings` with the Write tool (it holds code text, never a command-line word), then:

   ```bash
   { gh api --paginate "repos/{owner}/{repo}/issues?state=all&per_page=100" \
       --jq '{existing: {fetched: true, issues: [.[] | select(.pull_request | not) | {number, title, body, state}]}}' \
     && cat "$findings"; } | python3 references/scripts/gi-spinoff.py discovered --source {N} > "$out"
   ```

   When `{N}` is a PR, add `"issue"`: the number of the issue it closes. The listing holds no PR, so *Limits* rule 1 reads that issue. The read lists every issue already filed, so a re-run files nothing twice. Match by evidence even after label loss. Exit 3: correct and retry. Other errors, missing Python or invalid JSON: report each failure and create nothing. Never file from a listing that was not read.
2. For each `create` entry `{i}` (from 0), write `body` to a file and run `title="$(i={i} python3 -c 'import json,os;print(json.load(open(0))["create"][int(os.environ["i"])]["title"])' <"$out")" && [ -n "$title" ] && gh issue create --body-file "{file}" --label "{labels, comma-joined}" --title "$title"`. Never type the title: its `$(…)` runs. If a label is missing, run `gh label create {label} --description "Found while working on another issue"` for each of its `labels` the repo lacks and retry once.
3. Verify `gh issue view {n} --json number,labels,body,state` matches the submitted body ending `Discovered in #{N}` and all requested labels. Require `OPEN` for flaky tracking and remainders. If a label is missing on a confirmed create, add it to that number and recheck once. On uncertainty stop creating; report failures and reconcile before retrying.
4. After any write attempt run `python3 references/scripts/gi-backlog.py --invalidate`; warn on failure.

## Report

Print `Discovered issues:` only for findings. Return `discoveries` rows `{status: fixed|filed|existing|waived|deferred|failed|withheld, title, number?, location?, reason?}`; a `fixed` row carries the finding's `location` and no number, and a `deferred` row its `location` and `reason` and no number. A grouped entry's `report` has one line per member: each is a `filed` row with the group's number and the member's `reason`. Print each `fixed` row as `✓ fixed in this run — {title} ({location})`, and each `report` with its verified number or non-filing reason. Use numbers here only, never in a PR body or a commit message (triage treats them as fixed).
