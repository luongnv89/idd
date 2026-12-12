# Steps 3-7 — the scripted run (/issue-triage update)

Follow this file at Step 3, once every scanner batch has returned.

Write the merged scan to `.idd/cache/triage-scan.json` with the Write tool
— **never** put an issue title on a command line; titles are reporter-written
text and this skill runs unattended under `/auto-pilot`.

```json
{"issues": [{"number": 12, "title": "…", "type": "bug", "labels": ["bug"],
             "createdAt": "…", "updatedAt": "…",
             "affected_files": ["auth.py"], "potentially_fixed_by": null}],
 "edges": [{"a": 12, "b": 15}]}
```

Add `"needs_clarification": true` to each issue in Step 1's `not_ready`. `edges` are the scanner's undirected pairs (`a`/`b`), which the script directs by
its documented heuristics; pass an already-directed pair as `from`/`to`. Then,
from the repo root (script path resolved as the precheck resolves its list):

```bash
python3 references/scripts/gi-triage-graph.py --source /issue-triage --out .idd/triage.json < .idd/cache/triage-scan.json
```

Exit 0 prints — and `--out` persists — the whole `.idd/triage.json` payload,
which is Step 9 done — top-level `version`, `updated`, `source`, `analyzed_count`,
`issues[]`, `summary` (`parallel_groups`, `stale_count`, `stale_threshold_days`,
`potentially_fixed_count`, `suggested_order`, `circular_deps`, `co_dependent`)
and `history[]`. Each `issues[]` entry has a `status` of `ready`, `blocked`,
`stale`, `unclear` or `maybe-fixed` — precedence `maybe-fixed`, `unclear`,
`blocked`, `stale` — rendered as `ready`, `blocked #N`, `stale (Nd)`, `unclear` and `maybe-fixed`. Delete the scan file
afterwards. Classify **every** outcome:

| Outcome | Meaning | Do |
|---------|---------|----|
| exit 0 | computed and persisted | render Step 8 from the payload |
| exit 3 | invalid input — an issue without a number, a wrongly typed `labels`, an edge naming an unknown issue, an unparsable or out-of-range timestamp, an out-of-range `triage.*` value | **stop**; print the validation error from `references/error-messages.md`. Never degrade past exit 3 |
| script file absent | broken install, not a runtime problem | stop with the `✗ Missing bundled dependency` block in SKILL.md |
| exit 4 | payload computed, `--out` unwritable | it is still on stdout — warn per `references/error-messages.md` (*triage.json write failure*) and continue to Step 8 |
| no `python3`, exit 2, unparsable stdout | environment problem | print `⚠ gi-triage-graph unavailable — computing the order inline`, run the prose procedure in `references/detection.md` (*Steps 3-7 — the prose procedure*), then persist per `references/output-and-persist.md` |

That prose procedure is the authoritative statement of the script's rules.

If `triage.auto_priority` is false every `priority` and `quadrant` comes back
`null`: omit the Pri and Quad columns and the matrix block, and skip priority
suggestions.
