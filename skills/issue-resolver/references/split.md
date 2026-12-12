# Split a large issue

## Check

For each child in 0a's `## Children` checklist or plan map read `gh issue view {n} --json number,state`; omit failed reads. Write `{"body": <0a body>, "split_at": <resolve.split_at>, "normalized_this_run": <0d rewrote>, "children": [{"number", "state"}]}` to a temp file with the Write tool (it holds issue text, never a command-line word) and run `python3 references/scripts/gi-spinoff.py split gate` with it on stdin, as for every request below. Read `verdict`:

- **`skip`** — print `line` unless empty; continue at *0e*.
- **`blocked`** — `open_children` are not closed. Stop: `BLOCKED — #{N} waits for #{a}, #{b}`, `status: failure`, `skipped_reason: blocked_by_dependency`.
- **`split`** — check disclosure policy first. For sensitive content or `security`, `CVE` or `vulnerability` labels (case-insensitive), even on normalized issues, require explicit operator consent to copy content and edit the parent. Auto, decline, forbidden disclosure or doubt: stop `BLOCKED` before any write. Otherwise do *Split*.
- **Exit 3** — correct what the error names and re-run.
- **Unavailable or invalid output:** require every listed child confirmed `CLOSED`, else `blocked`. Continue only if already split, disabled, newly normalized or clearly below threshold; otherwise stop `BLOCKED`.

## Split

1. Divide intent into at least two PR-sized parts below `resolve.split_at`. Assign every criterion by position. Never infer files, causes or design.
2. Save `$plan` before creating: `{"parent":{"body","labels":[names]},"split_at","children":[{"title","description","source_text","criteria":[positions],"added_criteria":[{"text","confidence"}],"effort","confidence":{"effort"}}]}`. Quote parent words in `source_text`; add type fields per `references/discovered-issues.md`. Reconcile all authors on retry:

   ```bash
   { gh api --paginate "repos/{owner}/{repo}/issues?state=all&per_page=100" \
       --jq '{existing: {fetched: true, issues: [.[] | select(.pull_request | not) | {number, title, body, state}]}}' \
     && cat "$plan"; } | python3 references/scripts/gi-spinoff.py split plan --parent {N} > "$out"
   ```

   Stop `BLOCKED` on error. Keep `planned` = all returned titles in order, not just successes. Retain the private plan and each creation result for retries. After an ambiguous write reconcile live state before any retry; never blindly repeat it.
3. For each `create` child `{i}` (zero-based), save `body` and run `title="$(i={i} python3 -c 'import json,os;print(json.load(open(0))["children"][int(os.environ["i"])]["title"])' <"$out")" && [ -n "$title" ] && gh issue create --body-file "{file}" --title "$title"`, adding `--label "{labels, comma-joined}"` for nonempty labels. Check each body (`gh issue view {n} --json number,body`) against the plan, including final `Part of #{N}`. Any failure or uncertainty: report partial numbers, stop `BLOCKED` without binding.
4. Save the parent and child IDs from planning. Repeat step 2's read with the same plan; require zero creates and exactly the expected IDs and titles. Then send `{"body","planned","children":[{"number","title"}]}` to `python3 references/scripts/gi-spinoff.py split bind`. Immediately before writing, require `gh issue view {N} --json body,labels,state` still open with unchanged body and labels. On doubt or error stop `BLOCKED` and write nothing to the parent.
   Write bind's `body` with `gh issue edit {N} --body-file "{file}"`; invalidate even on error: `python3 references/scripts/gi-issue.py {N} --invalidate`. A failed edit stops `BLOCKED`; reconcile before retrying.
5. Re-read the parent and send `{"before","after","planned","children":[numbers]}` to `python3 references/scripts/gi-spinoff.py split verify`. Unless `bound` and the submitted body matches, keep the backup, report conflict and stop `BLOCKED`. Never restore over a concurrent edit or unreadable state.
6. After any write attempt, even on early exit: `python3 references/scripts/gi-backlog.py --invalidate` (warn on failure).

Then stop: `BLOCKED — #{N} split into #{a}, #{b}`, `status: failure`, `skipped_reason: split`, `Next action: /issue-resolver {a}`. Triage holds the parent until they close.
