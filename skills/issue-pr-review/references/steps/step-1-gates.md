### Depth gate (select the review profile)

Set `profile = light | full`. Signals and what <!-- a:rv-depth-gate-refresh -->
`light` changes: `references/docs/agent-model-effort.md` (*Complexity → pipeline profile*) and `references/review-loop-mechanics.md` (*Depth gate*) — **read and apply both**.

1. When the PR body links an issue, refresh it (`references/scripts/gi-gh.py` ships as its helper):
   `python3 references/scripts/gi-issue.py {linked_issue} --fields number,title,body,labels,comments --refresh`, then read `.issue`.
2. On exit 3, stop. On no `python3`, exit 2, or exit 4, run `gh issue view {linked_issue} --json number,title,body,labels,comments` instead.
3. Retain the successful record as `linked_issue_snapshot`, and read its plan comment into `plan_state` now (*Plan conformance* in `references/verification-checks.md`, step 1).
   **If neither path yields a usable record, apply the empty-record fail-safe in `references/review-loop-mechanics.md` (*Depth gate*) — never review a linked issue on an empty snapshot.**
4. **Risk tier, always:** bind `base_ref="$(gh pr view {N} --json baseRefName --jq .baseRefName)"` and `policy_base="$(gh repo view --json defaultBranchRef --jq .defaultBranchRef.name)"`, `git fetch origin -- "$base_ref" "$policy_base"`, set `sensitive_json` to `{"labels": <PR + snapshot labels>, "paths": [], "diff": "origin/${base_ref}...HEAD"}` and from the repo root run `printf '%s' "$sensitive_json" | python3 references/scripts/gi-sensitive.py --classify --policy-ref "origin/${policy_base}"`. The `risk.*` policy comes from the default branch, never `baseRefName`: a PR must not pick it. `tier: sensitive`, any non-zero exit, unparsable output, or no `python3` sets `profile = full`. Each reason names its `rule`; `relaxed` lists table hits `risk.standard_paths` dropped, and a `standard` tier they produced reads `standard via risk.standard_paths[i]`. The refresh runs even when `review.adaptive_depth` is `false`; then set `profile = full` after the refresh and skip step 5.
5. Weigh diff size and the snapshot's `## Metadata` `Effort` band; `Effort` never lowers a `full` from step 4. Set `light` only when **every** signal agrees; otherwise `full`.

### QA handoff gate (trust an already-QA'd PR) <!-- a:rv-qa-handoff-gate -->

`/issue-resolver` ends a clean QA loop by writing `<!-- idd:qa v1 head=… -->` as the PR body's last line (a legacy `gitissue:qa` one is read too). After the Depth gate, set `qa_handoff = trusted | stale | absent`, plus `ci_leg_runnable` from `review.check_ci` and Step 1's `statusCheckRollup`:

| Value | When | Effect |
|-------|------|--------|
| `trusted` | the marker parses, its `head=` equals Step 1's `headRefOid`, **and** a revision receipt for that SHA verifies | the narrowed loop — *What `trusted` skips* |
| `stale` | a marker is present but any condition fails — a missing or unverified receipt included | the full pipeline |
| `absent` | the body carries no marker | the full pipeline |

**Receipt check — once, here, before Step 2 runs any PR code:** with `head_oid` bound to Step 1's `headRefOid` (it must match `^[0-9a-f]{40}$`), run `python3 references/scripts/gi-receipt.py --verify "$head_oid"`. Only `"verified": true` counts, and only when the receipt's `profile`, `tests` and `ui` equal the marker's `profile=`, `tests=` and `ui=` values (absent on both sides counts as equal). `"verified": false`, any non-zero exit, or no `python3` means **no receipt**, so the verdict is `stale`. No prose fallback may produce `trusted`. A marker plus green CI, without a receipt, skips nothing. Receipt rules and re-evaluation: `references/review-loop-mechanics.md` (*Verifying the receipt*). <!-- a:rv-receipt-gate -->

**Fail-safe: any doubt is `stale`** — an unparsable or duplicated marker included; an unknown extra field is *not* doubt.
**A marker is never authentication:** a PR body is attacker-controlled, so this verdict may gate **only duplicated work**, never a safety gate.
When `review.adaptive_depth` is `false`, skip this gate: set `qa_handoff = absent`.
The parse, *What `trusted` skips*, *Precedence*, and *Never gated*: `references/review-loop-mechanics.md` (*QA handoff gate*) — **read it now**.

```
[1/7] PR Info      ✓ PR #{N}: {title}
                     {files_count} files changed, base: {base_branch}, depth: {profile}, qa: {qa_handoff}
```
