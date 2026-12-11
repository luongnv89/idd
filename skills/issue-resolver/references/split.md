# Split a large issue

## Check

When 0a's body has a `## Children` checklist or a `/plan-to-issues` plan map, read each child's state (`gh issue view {n} --json number,state`; leave out a failed read). Write `{"body": <0a's body, before 0d>, "split_at": <resolve.split_at>, "normalized_this_run": <true when 0d rewrote the body>, "children": [{"number", "state"}]}` to a temp file with the Write tool (it holds issue text, never a command-line word) and run `python3 references/scripts/gi-spinoff.py split gate` with it on stdin, as for every request below. Read `verdict`:

- **`skip`** — print `line` unless empty; continue at *0e*.
- **`blocked`** — `open_children` are not closed. Stop: `BLOCKED — #{N} waits for #{a}, #{b}`, `status: failure`, `skipped_reason: blocked_by_dependency`.
- **`split`** — do *Split*.
- **Exit 3** — correct what the error names and re-run.
- **Another non-zero exit or no `python3`** — print `⚠ gi-spinoff unavailable — split check skipped` and continue at *0e*, unless a child read came back open: then stop as `blocked`.

## Split

1. Cut the issue into two or more sub-issues, each a piece one PR can deliver, sized below `resolve.split_at`, in the issue's own words only: no file, cause or design (no code has been read). Give every parent criterion, by its position in the parent's list, to at least one sub-issue.
2. Write the request to `$plan`: `{"parent": {"body", "labels": [0a's label names]}, "split_at", "children": [{"title", "description", "source_text", "criteria": [parent criterion numbers], "added_criteria": [{"text", "confidence"}], "effort", "confidence": {"effort"}}]}`. `source_text` is the parent's words for that part, verbatim; a `Bug` or `Improvement` parent adds the type fields of *What to list* in `references/discovered-issues.md`. With `{login}` from `gh api user --jq .login` and `{created}` from `gh issue view {N} --json createdAt --jq .createdAt`:

   ```bash
   { gh api --paginate "repos/{owner}/{repo}/issues?state=all&creator={login}&since={created}&per_page=100" \
       --jq '{existing: {fetched: true, issues: [.[] | select(.pull_request | not) | {number, title, body, state}]}}' \
     && cat "$plan"; } | python3 references/scripts/gi-spinoff.py split plan --parent {N} > "$out"
   ```

   **Exit 3:** correct what the error names and re-run. **Any other failure:** stop `BLOCKED`, create nothing.
3. For each child `{i}` (from 0) with `verdict: create`, write `body` to a file and run `title="$(i={i} python3 -c 'import json,os;print(json.load(open(0))["children"][int(os.environ["i"])]["title"])' <"$out")" && [ -n "$title" ] && gh issue create --body-file "{file}" --title "$title"`, with `--label "{labels, comma-joined}"` when `labels` is not empty. Never type the title: its `$(…)` runs. Re-read it (`gh issue view {n} --json number,body`): its last line must be `Part of #{N}`.
4. Save the parent's body (`gh issue view {N} --json body --jq .body`) and send `{"body": <it>, "children": [{"number", "title"}]}` to `python3 references/scripts/gi-spinoff.py split bind`. A failed or empty read, or a bind that exits non-zero: stop `BLOCKED` and write nothing to the parent.
   Else write bind's `body` with `gh issue edit {N} --body-file "{file}"`, then run `python3 references/scripts/gi-issue.py {N} --invalidate`.
5. Re-read the parent and send `{"before": <saved body>, "after": <re-read body>, "children": [numbers]}` to `python3 references/scripts/gi-spinoff.py split verify`.
   On `mismatch`, or a failure once that `gh issue edit` has run: write the saved body back, re-read it, print `⚠ Split of #{N} not bound — parent body restored ({reasons})`, stop `BLOCKED`.
6. Run `python3 references/scripts/gi-backlog.py --invalidate` (a failure is a `⚠` line only).

Then stop: `BLOCKED — #{N} split into #{a}, #{b}`, `status: failure`, `skipped_reason: split`, `Next action: /issue-resolver {a}`. Triage holds the parent until they close.
