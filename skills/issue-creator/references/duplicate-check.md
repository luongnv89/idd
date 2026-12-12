# Step 3 — Check for Duplicates (/issue-creator)

Follow this file at Step 3. Step 6 is a SKILL.md section.

## Score deterministically

Refuse a planted `.idd/cache` symlink, create that ignored directory only
when it is a real directory, then create a unique exclusive request file
(`mktemp`, mode 0600) holding the classified `items` and once-loaded `config`.
Feed `"$dup_request"` on stdin; never put a title, keyword, body, or config
value on the command line, and never reuse a shared
`.idd/cache/dup-request.json`.

```bash
if [ -L .idd/cache ]; then
  echo "✗ .idd/cache is a symlink — refusing to write the scorer request"
  exit 1
fi
mkdir -p .idd/cache
if [ -L .idd/cache ]; then
  echo "✗ .idd/cache is a symlink — refusing to write the scorer request"
  exit 1
fi
dup_request="$(mktemp .idd/cache/dup-request.XXXXXX)"
chmod 600 "$dup_request"
```

```json
{"mode":"create","items":[{"index":1,"title":"…","keywords":["…"],"type":"bug"}],"config":{"duplicate_detection.weights.phrase":2}}
```

Arm cleanup before the invocation, so success, a classified exit, an interrupt, and an unexpected stop all remove **this run's** request. Signal handlers must exit `128 + signal` — cleanup alone suppresses cancellation and lets creation continue. Each signal exits through the single `EXIT` cleanup; the normal path cleans once, then disarms the traps:

```bash
cleanup_dup_request() { rm -f "$dup_request"; }
trap cleanup_dup_request EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM
dup_output=$(python3 references/scripts/gi-dup-score.py --snapshot < "$dup_request")
dup_status=$?
cleanup_dup_request
trap - EXIT HUP INT TERM
```

Resolve the script as the dependency precheck in SKILL.md does, and read `dup_output` only after `dup_status` is classified. Exit 0 returns `duplicates` (deterministic high band), `medium_band`, deduplicated `medium_issue_context`, `medium_judgement`, and `batch_internal_duplicates`. An empty `medium_band` skips the agent. When it is non-empty, apply `references/medium-judgement.md`: chunked duplicate-detector spawns, one tri-state verdict per candidate, and fail-safe ambiguity for any verdict that is not exactly one well-formed `rejected`. High matches are warnings too.

Exit 3 is an invalid request/config: stop with the validation error. A missing script is a broken install: stop with the dependency error. For no `python3`, exit 2/4, or unparsable stdout, print `⚠ gi-dup-score unavailable — scoring duplicates inline`; exit 4 means the backlog was unreadable, never empty. For that fallback take `backlog_limit` from the once-loaded `duplicate_detection.backlog_limit`, validate it, and run this block as written — the extra record is a truncation probe, not a record to score:

```bash
case "$backlog_limit" in
  ''|*[!0-9]*|0) echo "✗ Invalid config: duplicate_detection.backlog_limit must be a positive integer"; exit 3 ;;
esac
probe_limit=$((backlog_limit + 1))
fallback_issues="$(gh issue list --state open --json number,title,body,labels --limit "$probe_limit")" || exit 4
```

Then **read `references/dup-score-fallback.md` now** — the parse-and-truncation rule and the canonical scoring rules the script implements. Read it only on this branch; the medium-band judgement (`references/medium-judgement.md`) still applies.

## Present results

If the subagent or fallback found duplicates (`medium` or `high`):

```
⚠ Possible duplicate: #42 "Fix auth redirect loop"
  View: https://github.com/owner/repo/issues/42

  Continue creating? [Y/n]
```

If none, proceed silently.

**Auto mode (`references/docs/auto-mode.md`) — never blocks.** Do not show the `Continue creating? [Y/n]` prompt. **Proceed with creation** (the interactive default), logging one `⚠` per flagged duplicate so the override is auditable:

```
  ⚠ Auto mode: duplicate confirmation skipped — proceeding despite possible duplicate #42 "Fix auth redirect loop".
```

The Step 6 summary still reports it as `⚠ warn`, exactly as an interactive override.
