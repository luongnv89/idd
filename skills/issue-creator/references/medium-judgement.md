# Medium-band duplicate judgement — /issue-creator

Read this file only when `gi-dup-score.py` (or its inline fallback) returned a
non-empty `medium_band`. A run with no medium candidate spawns no agent and
never reads it.

Take the first `medium_judgement.selected_count` candidates in script order and spawn the duplicate-detector in chunks of `medium_judgement.batch_size` with `{mode, items, candidates: chunk, issue_context: only the medium_issue_context rows referenced by that chunk}`. It returns one tri-state `decision` (`confirmed` | `rejected` | `ambiguous`) per candidate, without fetching or rescoring. Match verdicts by complete identity (`item_index`, `match_type`, and `match_number` or `match_index`), never by array position. A candidate leaves the warnings **only** on exactly one well-formed `rejected` verdict carrying that identity and a non-empty evidence-based reason. Keep `confirmed` and `ambiguous` as warnings, marking `ambiguous` `(needs review)`. A missing, duplicate, malformed, incomplete, unknown-decision, wrong-identity, or failed-agent verdict is fail-safe ambiguity: retain the candidate with its `score`, `payments`, and `reason` as a `(needs review)` warning, and never treat a failed chunk's output as authority. Leftover `medium_judgement.deferred_count` candidates are **retained as possible-duplicate warnings without an LLM verdict**.
