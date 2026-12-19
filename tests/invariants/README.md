# Implicit invariants

Rules the shared scripts rely on without enforcing them, each one either proved, refuted with a
concrete input, or left unresolved. Every row names a file in this directory that re-runs the
evidence against the real code.

118 invariants: 24 proved, 81 fixed, 13 unresolved (audited 2026-12-01; line numbers are as of 0f4711a, whose shared scripts are the audited ones).

## Statuses

- **PROVED** — the rule holds for every input. A `.py` proof enumerates the complete finite domain
  through the real functions and exits 0. A `.smt2` proof asserts the negation of the rule and z3
  answers `unsat`; it proves the formulas in the file, which transcribe the source lines its header
  maps them to. Read that mapping before trusting the proof after the script changes. Where a
  file prints `sat` after its `unsat` lines, those queries check that the premises can hold and that
  the bound is tight.
- **COUNTEREXAMPLE** — the rule is false. The file runs the real code on a minimal input, prints
  what came back and exits 1. Each is a defect that is still in the code.
- **FIXED** — the rule was false, and the script now enforces it. The file re-runs the
  counterexample in its row, plus any input the fix needed to pin, and exits 0 with a `FIXED:`
  line; `tests/test-invariants.sh` runs it on every change as a regression test. The
  Consequence column records what the defect did.
- **UNRESOLVED** — neither. The file runs a bounded search that found no violation and exits 0;
  that is evidence, not a proof.

## Running

```bash
python3 tests/invariants/<file>.py     # exit 0 held, exit 1 counterexample reproduced
z3 tests/invariants/<file>.smt2        # last proof line: unsat
bash tests/test-invariants.sh          # the Python proofs and the FIXED regressions, on every CI run
```

The files read the repository they sit in; `IDD_PROP_ROOT` points them at another tree. Files that
call z3 need it on `PATH`; CI has none, so `tests/test-invariants.sh` runs only the Python proofs
and names the rest. `support_smt_models_match_code.py` compares the gi-ratelimit, gi-ci-wait and
gi-backlog formulas with the real functions on a grid of inputs.
Locations are relative to `src/shared/scripts/` unless the row says otherwise.

## gi-state.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Lane walk stays in the table: `completed` is terminal and entered only via `log_pending` → `logged`; a new lane starts only at `planned`/`resolve` | 237-260, 712-746, 781-802 | PROVED | `inv_state_lane_completed_via_logged.py` | Exhaustive: 196 real `_check_transition` calls plus 156 real `merge_patch` calls | Exactly-once run-log step cannot be skipped within one lane lifetime |
| `fix`/`merge` are never reached without `review` (run, current, lane); a lane reaches `review` only after `returned` | 206-260, 805-841, 874-877 | PROVED | `inv_state_drain_requires_review.py` | Exhaustive: 242 `_check_transition` calls plus 6240 `_validate_current_phase` calls | Phase order holds as a label sequence |
| `lock_status` never retires an ownerless untimestamped lock, a not-known-dead owner within TTL, or a foreign-host lock by the dead-pid rule | 978-1014 | PROVED | `inv_state_lock_status_rules.smt2`, `inv_state_lock_status_rules_agree.py` | z3 `unsat` over unbounded age and TTL; model matches the real function on 216 grid points |  |
| `--unlock` releases only this run's lock unless `--force` | 1543-1573, 1385-1399 | FIXED | `inv_state_unlock_non_owner.py` | A refused second run's plain `--unlock` releases the live lock, then `--lock` succeeds | **Mutual exclusion fails open without `--force`** |
| Evidence for a phase belongs to the record claiming it | 903-918, 754-778 | FIXED | `inv_state_current_evidence_inherited.py` | A patch that changes `current.issue` without naming `pr` inherits the previous issue's `pr` and `outcome` | Evidence gate fails open; a resume could review or merge the wrong PR |
| Run phase `review`/`fix`/`merge` implies `current.pr` is present | 920-927 | FIXED | `inv_state_run_phase_evidence_dropped.py` | `{"current": null}` is accepted while phase is `review` | A resume gets a phase it cannot honor |
| `"lanes": []` clears only a completed batch | 886-887 | FIXED | `inv_state_lanes_clear_drops_pending.py` | `[]` deletes a `log_pending` lane with its `telemetry.run_log`; the issue can restart at `planned` | Run-log record silently dropped |
| No exit code 1; `--read` never fails | 419-421, 441-444, 329, 387-388, 1697, 1728-1736 | FIXED | `inv_state_no_exit_1.py` | Five inputs produce a traceback with exit 1 | Crash instead of exit 3/0; `--pid 4294967296` wedges every later `--lock`, including `--force` |
| `--update` has a single writer; an exit-0 checkpoint is on disk | 1298-1308 | FIXED | `inv_state_update_lost_update.py` | Two real `run_update` calls interleaved both exit 0; one entry is lost | Checkpoint silently lost |
| A run refused by `--lock` cannot mutate the live run's state | 1267-1276, 1298-1308, 683 | FIXED | `inv_state_writes_not_lock_gated.py` | The refused run's `--update` and `--init` both exit 0; `--init` wipes `processed[]` and adopts the live run's id | Lock is advisory only |
| Free text (`title`, `outcome`) is length-bounded | 34-35, 491-493, 513-517 | FIXED | `inv_state_free_text_bounded.py` | `title` is cut to 500 characters; `outcome` is stored at 1,000,000 | State file bloat; the documented bound does not exist |
| Exactly one winner among concurrent `--lock` calls | 349-372, 1085-1180, 1424-1532 | UNRESOLVED | `inv_state_lock_single_winner.py` | 120 racing processes in 12 rounds, no violation |  |

## gi-progress.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Step record is a monotone high-water-mark machine with exact `completed` bookkeeping | 183-193, 671-693 | PROVED | `inv_progress_step_machine.py` | Exhaustive reachable-state search with real `validate_patch` and `_merge`: 9364 writes |  |
| A review-only record never reaches step 6 or carries an effect | 754-759, 940-942 | PROVED | `inv_progress_review_only_no_step6.py` | Exhaustive: 408 states × 8 steps, plus 24 effect patches refused |  |
| Binding verdict `bound` only when every documented condition holds | 848-904 | UNRESOLVED | `inv_progress_binding_bound_sound.py` | Bounded: 100,800 real binding() calls with the git helpers stubbed and one value per comparison class agree with the documented rule; the domain is not complete |  |
| `cycle` and `qa.cycle` never decrease on `--write` | 697-706, 713-716 | PROVED | `inv_progress_counters_monotone.smt2` | z3 `unsat`; model matches real `_merge` on 378 grid points |  |
| `profile` only moves light → full | 589-590, 709-712 | PROVED | `inv_progress_profile_monotone.py` | Exhaustive: 18 (skill, stored, patch) writes |  |
| No forbidden key anywhere in a record outside `research` | 211-217, 551-558 | FIXED | `inv_progress_forbidden_keys_ledger.py` | A `premise_ledger` entry carrying `verdict`, `qa_clean`, `receipt`, `tests_state` is stored and reads back `ok` | "Never carries a gate fact" has a hole one level down |
| `qa.premise_ledger` only grows; stored entries never change | 702-706 | FIXED | `inv_progress_ledger_prefix_equality.py` | Prefix test uses `==`, so `cycle: 1` can be rewritten to `true` or `2` to `2.0` | Fails closed: gi-premise then exits 3 |
| `--read` never fails on record content; one bad record cannot block others | 833-837, 927-931, 1012 | FIXED | `inv_progress_read_never_fails.py` | A deeply nested record file makes `--read`, `--list` and `--start` (for any issue) exit 4 | One poisoned file disables progress records for the whole clone until `--clear` |
| A bad patch value is exit 3, never 4 | 461, 415-417, 734 | FIXED | `inv_progress_invalid_patch_exit3.py` | Unhashable `effect.kind` or a lone surrogate gives exit 4 | Misclassified as "degrade"; nothing is written |
| Every written record reads back `ok` | 765-816, 954-959 | UNRESOLVED | `inv_progress_roundtrip.py` | 10,746 accepted random writes all pass the real `screen()` |  |

## gi-premise.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Block lifts only when every block point (each failure under a shared premise but the earliest) has a clean-rerun revision at its cycle, with a new premise id; appending a failure never unblocks (C6) | 125-184 | PROVED | `inv_premise_soundness.smt2`, `inv_premise_soundness_agree.py` | z3 `unsat` for unbounded ledgers, C1-C6; model matches real `decide()` on 66,563 ledgers |  |
| Appending a failure never unblocks | 137-147, 158-178 | FIXED | `inv_premise_append_failure_monotone.py` | A pre-dated revision (`after_cycle` 3) became valid when a third failure landed on cycle 3 | Gate failed open; now block point 2 still needs its own revision |
| gi-premise never exits 1 | 190-200 | FIXED | `inv_premise_no_exit_1.py` | 200,000 nested `[` raises `RecursionError` | Traceback instead of exit 3; caller reads it as "script unavailable" |
| The ledger parser never loses a failure | 116-121, 191 | FIXED | `inv_premise_duplicate_key.py` | A repeated `"failures"` key: the last one wins | **Gate fails open on a malformed ledger** |

## gi-sketch.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Sketch verdict: `pass` needs real evidence; `proceed`/`switch` need distinct designs and a passing selection | 100-148, 151-210 | PROVED | `inv_sketch_verdict_soundness.smt2`, `inv_sketch_verdict_soundness_agree.py` | z3 `unsat`; model matches real `judge()` on 11,055 options and `decide()` on 42,360 ledgers |  |
| gi-sketch never exits 1 | 224-237 | FIXED | `inv_sketch_no_exit_1.py` | 200,000 nested `[` raises `RecursionError` | Traceback instead of exit 3 |
| The sketch parser never loses an option | 152-168, 228 | FIXED | `inv_sketch_duplicate_key.py` | A repeated `"options"` key discards the failing evidence | Verdict `proceed` instead of `switch`; no sketch verdict stops a run |

## gi-secscan.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Secret-file rule ignores letter case | 168-171, 1514 | FIXED | `inv_secscan_filename_case.py` | `server.PEM`, `prod.KEY`, `cert.PFX`, `ID_RSA`, `.ENV` holding a private key | Gate fails open: verdict clean, exit 0 |
| A `security:` block is applied or the run fails | 684-685, 712-734 | FIXED | `inv_secscan_security_block_dropped.py` | `security: # comment`, a UTF-8 BOM, or a comment after an unquoted regex | Extra secret patterns silently off; `policy_source` still names the file |
| Only keys under `security:` are read as `security.*` | 725-733 | FIXED | `inv_secscan_section_leak.py` | A valued top-level key does not end the block; a later indented `allow_pattern: "."` is taken | Whole scan skipped: clean, `scanned: 0`, over a live AWS key id |
| `policy_source: file:X` means X was read; missing `--config` is exit 3 | 760-761, 1055-1063 | FIXED | `inv_secscan_config_missing.py` | `--config nope.yml` | Exit 0, clean, `policy_source: "file:nope.yml"`; the exit-3 branch at 1060 is unreachable |
| An argv path is scanned exactly as named | 590-595, 336-349 | FIXED | `inv_secscan_argv_path_identity.py` | File named `a<LF>b.txt` or `x.txt<CR>` passed as one argument | The clean siblings are read instead; clean over a live key |
| A secret straddling the long-line cut is always found | 206-210, 1203-1215 | FIXED | `inv_secscan_long_match_straddle.py` | Operator JWT pattern, 6081-byte token starting 972 bytes before the cut | Fails open for any extra pattern whose match spans more than 4097 bytes on a line over 1 MiB |
| Verdict does not depend on where a long line is cut | 179, 1215 | FIXED | `inv_secscan_chunk_position_fp.py` | `risk-aaaa…` with `sk-` exactly at the trim point | False block (exit 1) on a harmless word; one byte later it is clean |
| Exit 1 means a block verdict and nothing else | 1409-1414, 698, 1759-1784 | FIXED | `inv_secscan_exit1_is_verdict.py` | NUL byte in a `--files-from` path; 4301-digit `max_file_size_mb` | Traceback, exit 1, empty stdout: reads as "secret found" |
| An entry counted as scanned had its content searched | 1189-1191 | FIXED | `inv_secscan_binary_sniff_silent.py` | Text file starting with one NUL, or UTF-16 | Clean, `scanned: 1`, no warning; an evasion the verdict gives no hint of |
| Every span of 4097 bytes or less lies inside one scanned window | 1189-1221 | PROVED | `inv_secscan_window_coverage.smt2` | z3, 4 unsat proof steps plus a sat tightness query | Arithmetic lemma behind "a straddling key is still matched" |
| A `--raw` record is never silently skipped | 388-409 | PROVED | `inv_secscan_raw_status_total.py` | Enumeration of all 26 status letters × 8^6 modes on the real function | "absent" only for `D` or a gitlink; unknown status is exit 4 |
| A built-in key is found at any boundary position | 1189-1222 | UNRESOLVED | `inv_secscan_builtin_straddle_sweep.py` | 195 placements swept, no miss | Bounded evidence only |

## gi-config.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Accepted integers lie in the documented range; lists hold strings | 663-679, 705-711 | FIXED | `inv_config_documented_ranges.py` | `review.confidence_threshold: 1000` and seven more | Exit 0; at 1000 no review finding can reach the threshold |
| An invalid guarded value is always exit 3; a schema-documented config resolves (for YAML the parser reads: without PyYAML, YAML the fallback parser cannot read stays exit 4, by decision) | 469-474 vs 730-790 | FIXED | `inv_config_parse_before_guard.py` | `traceability_exempt_labels: []`; bad `merge_method` plus one comment | Exit 4 (degrade to hand-read) instead of 0 or 3; guards never run |
| Each key is given once, where it appears | 272-314 | FIXED | `inv_config_duplicate_keys.py` | Duplicate key, duplicate section, child under a scalar, valueless key | Last value wins with no warning: `auto_merge: false` then `true` resolves to `true` |
| Exit status is one of 0, 2, 3, 4 | 263-264, 955-970 | FIXED | `inv_config_exit_contract.py` | 4301-digit integer | Traceback, exit 1 |
| A value passing a shape guard holds only allow-listed characters, no leading `-`, bounded length | 185-223 | PROVED | `inv_config_shape_guards.py` | Regex structure check plus enumeration of all 1,114,112 code points | Guarded values cannot break out of a command line |

## gi-receipt.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| `verified: true` only for a literal schema 1 written by this uid | 279-296 | FIXED | `inv_receipt_verify_mutations.py` | `schema: true`, `schema: 1.0`, float uid | Loose equality only; 55 other mutations refused (bounded evidence) |
| `--verify` answers only for exactly 40 hex characters | 88, 260 | FIXED | `inv_receipt_sha_fullmatch.py` | `--verify "<sha40>\n"` | Exit 0 "absent" instead of exit 3; fails closed |
| "This script never exits 1" | 193-196 | FIXED | `inv_receipt_exit_never_1.py` | 300,000 nested `[` on stdin | RecursionError, exit 1 |

## gi-criteria.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| A row is `pass` only with one readable pass row and re-runnable evidence at head | 95-115, 177-206 | PROVED | `inv_criteria_no_upgrade.smt2`, `inv_criteria_no_upgrade_modelcheck.py` | z3 on the branch structure, cross-checked by 1,290,576 real `decide()` calls | No path upgrades a row to pass |
| Never stops on judge output, never exits 1 | 74-83, 222-235 | FIXED | `inv_criteria_exit_never_1.py` | Pass row whose evidence is nested 1,500 deep | RecursionError, exit 1, no stdout |
| The evidence cell is one line | 118-131 | FIXED | `inv_criteria_evidence_one_line.py` | Command containing a newline and `\| 2 \| forged \| pass \|` | Forged-looking row in the PR table; JSON status stays `fail` |
| `head` is exactly 40 hex characters | 69, 150 | FIXED | `inv_criteria_head_fullmatch.py` | `head` with a trailing newline | Exit 0; every genuine pass downgraded with a contradictory reason |

## gi-sensitive.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Tier does not depend on file-name case | 268, 272-275, 279, 281 | FIXED | `inv_sensitive_filename_case.py` | `.ENV`, `ID_RSA`, `.IDD.YML`, `.Gitleaks.toml`, `jenkinsfile`; also pinned: `.GitLeaksIgnore`, `.IDD/triage.json`, `.GitHub/Settings.YML`, `.GITHUB/RuleSets/main.json` | Tier standard; on this file system gi-config loads `.IDD.YML` as the config |
| Two spellings of one planned path get one class | 257-267 | FIXED | `inv_sensitive_path_normalisation.py` | `.github//workflows/ci.yml`, `.github/./workflows/ci.yml`, `/repo/.circleci/config.yml` | Tier standard for the planned-`paths` input; the `diff` input is unaffected |
| A `path:line` citation names a file under the working directory | 417-423 | FIXED | `inv_sensitive_citation_confined.py` | `link/f.txt:2` where `link` is a symlinked directory | Blocker closes, verdict `proceed`, on a file outside the tree |
| "This script never exits 1" | 427-428, 555-563 | FIXED | `inv_sensitive_exit_never_1.py` | Citation `README.md:` followed by 4301 nines | ValueError, exit 1, no verdict |
| `proceed` only with a held pre probe, well-formed probes, independent challenge, all blockers closed | 431-523 | PROVED | `inv_sensitive_adjudicate_proceed.smt2`, `inv_sensitive_adjudicate_modelcheck.py` | z3 over unbounded lists, cross-checked by 682,822 real `adjudicate()` calls | No path to `proceed` skips a check |
| Every table entry classifies into its documented class | 176-223, 255-308 | PROVED | `inv_sensitive_tables_classified.py` | Enumeration of every table entry, root and nested | No entry is shadowed by first-match order |
| A path under a state directory (`STATE_DIRS`) or `.github/rulesets/` keeps its protected class | 389-394 (as of #757) | PROVED | `inv_sensitive_tables_classified.py` | Enumeration of every auth stem and every manifest, infrastructure, migration and verification entry under each directory, root and nested | No later class claims a state or ruleset path, so no `risk.standard_paths` glob relaxes it |

## gi-ready.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Ready only when no visible criterion ends with `(needs review)` | 78, 97-103 | FIXED | `inv_ready_fence_tracking.py` | A stray fence toggle hides the rest of the body | `ready: true` with a marked criterion visible on GitHub |
| `no_criteria` absent only when a criterion is visible | 79, 141-143 | FIXED | `inv_ready_phantom_criteria.py` | Section holding only an HTML-comment hint, or `- - -` | `ready: true`; `--criteria` numbers a phantom AC1 |
| A marker a person would read as present keeps the issue not ready | 82, 181 | FIXED | `inv_ready_marker_variants.py` | `(needs review).`, `*(needs review)*`, Type marker on the second line | `ready: true`; bundled templates are not affected, hand edits are |

## gi-ratelimit.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| `--verdict`: `wait` ⇒ `wait_s ≥ 1`, below floor, fits deadline; never `proceed` below floor | 224-244 | PROVED | `inv_gi-ratelimit_verdict_wait_bounds.smt2` | z3 QF_LIA, negation unsat |  |
| `--wait`: chunk bounded, conserves remaining time, never past `--until`/`--deadline`, always progresses | 269-299, 541 | PROVED | `inv_gi-ratelimit_wait_chunk_conservation.smt2` | z3 QF_LIA unsat |  |
| `--backoff`: delay ≤ 16, exhausted ⇔ attempt ≥ 5, total 30 s | 124-126, 304-311 | PROVED | `inv_gi-ratelimit_backoff_schedule.smt2` | z3 QF_LIA unsat |  |
| `--budget`: non-negative, monotone, expires exactly at the limit | 325-338 | PROVED | `inv_gi-ratelimit_budget_bounds.smt2` | z3 QF_LIA unsat |  |
| Exit codes only 0/2/3/4 | 156-160, 224, 286, 558-563 | FIXED | `inv_gi-ratelimit_exit_code_contract.py` | `--now 2026-13-01T00:00:00Z` → traceback, exit 1 | Stop-class input reads as "degrade" |

## gi-ci-wait.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Terminal verdict only when settled and inside timeout (loop exit paths) | 252-308 | PROVED | `inv_gi-ci-wait_terminal_verdict_requires_settled.smt2` | z3 QF_LIRA unsat, case analysis of the 5 `break`s |  |
| Polls ≤ ⌊timeout/interval⌋+1; no sleep ends after timeout | 270, 302-309 | PROVED | `inv_gi-ci-wait_poll_count_bounded.smt2` | z3 QF_NRA unsat (induction step) |  |
| Bucket correction is one-way (never toward `pass`) | 115-123, 196-201 | PROVED | `inv_gi-ci-wait_bucket_correction_one_way.smt2` | z3 strings unsat |  |
| Settled means ≥ 2 consecutive identical terminal polls spanning the window; `none_confirmed` rule | 276-338 | UNRESOLVED | `inv_gi-ci-wait_trace_properties.py` | 30,000 seeded traces on real `wait()`, 0 violations; loop invariant not mechanised |  |

## gi-triage-graph.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| `suggested_order` is a topological order | 697-703 | FIXED | `inv_gi-triage-graph_suggested_order_topological.py` | unclear blocker moved behind what it blocks: `[2, 1]` | "Execution order" lists blocked issue first; auto-pilot's "not blocked" filter masks it |
| No `parallel_groups` entry holds two input-linked issues | 445-450, 589-606 | FIXED | `inv_gi-triage-graph_parallel_group_independent.py` | tied undirected pair is both `co_dependent` and one parallel group | auto-pilot may fan out two related issues in parallel |
| Wrong-typed request fields → exit 3 | 284, 741, 749 | FIXED | `inv_gi-triage-graph_wrong_typed_fields.py` | `"labels":5` → exit 1; label objects → silent P3 | Crash, or a `critical` issue ranked P3 |
| Cycle break leaves a DAG; levels partition nodes | 493-564 | UNRESOLVED | `inv_gi-triage-graph_cycle_break_and_levels.py` | every digraph on 1–4 nodes (4,165) + 40,000 random on 5–8; infinite domain |  |
| Payload independent of issue/edge order and duplicate edges | 401-460, 683-703 | UNRESOLVED | `inv_gi-triage-graph_input_order_independence.py` | 16,000 reorder comparisons byte-identical |  |

## gi-dup-score.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| A leading banner never hides gh's JSON array (known) | 520-533; gi-backlog.py:115-121 | FIXED | `inv_gi-dup-score_gh_banner_hides_json.py` | `[mise] …` or blank-line-led banner → `Unavailable` | Exit 4 on a healthy backlog; same bug in gi-backlog's copy |
| Adding a stop word never raises a score | 277-292, 417-436 | FIXED | `inv_gi-dup-score_stop_word_never_raises_score.py` | weights 3/1: score 9 → 10 | Pair can move up a band; needs non-default weights |
| Output independent of item list order | 681-705 | FIXED | `inv_gi-dup-score_direction_depends_on_list_order.py` | `direction` flips forward/reverse | Low: only that label; indexes stay right |
| Score = sum of payments, no token paid twice, keyword-union invariance | 388-460, 583-588 | UNRESOLVED | `inv_gi-dup-score_payment_accounting.py` | 30,000 pairs + 300 shuffled CLI runs |  |

## gi-runlog.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| One accepted record is one line for every reader | 461, 530-534, 592 | FIXED | `inv_gi-runlog_line_separator_splits_record.py` | U+2028 in a free-text field | append-once dedup broken; streak blind; false quarantine |
| Segments are read in append order | 568-576, 627-633 | FIXED | `inv_gi-runlog_segment_order_chronological.py` | same-second `-1` segment sorts before the older one | streak 3 / quarantine true where truth is 1 |
| Rotation never loses records | 630-633, 887-897 | FIXED | `inv_gi-runlog_rotation_never_clobbers_segment.py` | exists-then-rename race, replayed deterministically | A whole segment silently overwritten |
| Streak never reported from a partial read | 588-596, 691-693 | FIXED | `inv_gi-runlog_streak_never_from_partial_read.py` | one 0xFF byte in the active log | Stale streak 3, quarantine true, exit 0 |
| Exit codes only 0/2/3/4 | 461, 467, 863, 898-903 | FIXED | `inv_gi-runlog_exit_code_contract.py` | lone surrogate escape → exit 1 | Record lost with an unclassified code |
| Validated tokens have their exact shape | 176-177, 218 | FIXED | `inv_gi-runlog_validated_tokens_exact_shape.py` | trailing `\n` and `9999-99-99T99:99:99Z` accepted | Low: two idempotency keys for one event; unparsable `ts` |
| Normalization idempotent, render round-trips | 275-461 | UNRESOLVED | `inv_gi-runlog_normalize_idempotent.py` | 60,000 random records, 15,025 accepted |  |
| `--append-once` exactly-once and no loss under concurrency | 472-557 | UNRESOLVED | `inv_gi-runlog_append_once_concurrent.py` | 5 rounds × 12 processes; flock argument not mechanised |  |

## gi-branch.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Auto prefix: branch matches grammar, ≤ max length | 262-286, 308-365 | UNRESOLVED | `inv_gi-branch_auto_prefix_valid_and_bounded.py` | 549,028 exhaustive short-title cases + 80,000 random |  |
| An exit-0 branch is a usable branch name | 330-331, 449, 463-472 | FIXED | `inv_gi-branch_custom_prefix_invalid_ref.py` | `branch_prefix: "--force-"` → exit 0 | Low: `valid:false` is set and git rejects it later |

## gi-deps.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Every local `#N` on a marker line is reported (known, plus one more) | 27-28, 38-39 | FIXED | `inv_gi-deps_local_ref_dropped_next_to_slash.py` | comma- or slash-glued refs dropped | Merge gate fails open, exit 0 |
| Never exits 1 on any body | 40 | FIXED | `inv_gi-deps_exit_code_on_any_body.py` | `#` + 4301 digits → `ValueError`, exit 1 | Whole body unparsed; attacker-controlled input |
| Parse time linear in body size | 27, 38 | FIXED | `inv_gi-deps_parse_time_superlinear.py` | `"depends on " + "a/"*n` is cubic | Unattended gate can hang on one issue body |

## gi-issue.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Cache served only for 0 ≤ age ≤ TTL | 105-109 | FIXED | `inv_gi-issue_cache_served_only_within_ttl.py` | future mtime → negative age served | Stale issue body for as long as the clock is behind |

## gi-backlog.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Snapshot answer (row count, `truncated`) equals a live fetch under rule (c) | 202, 268-281 | PROVED | `inv_gi-backlog_snapshot_answer_equals_live.smt2` | z3 QF_LIA unsat; rule (c) shown necessary |  |
| A bad snapshot is a miss, never an error or a wrong hit | 161-204, 233-298 | UNRESOLVED | `inv_gi-backlog_bad_snapshot_is_a_miss.py` | 8,000 hostile/valid files (406 served) |  |

## gi-postmerge.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Confirmed worktree removal deletes only what the user was shown | 233-254, 273-285 | FIXED | `inv_gi-postmerge_confirmation_digest_scope.py` | listed file rewritten after confirmation → removed | Late content deleted; digest covers names only |
| "This script never exits 1" | 144-150, 233 | FIXED | `inv_gi-postmerge_never_exits_1.py` | non-UTF-8 path in a worktree → `UnicodeDecodeError` | Cleanup dies with an unclassified code |
| Unmerged PR and `--dry-run` change nothing; unmerged-commit and untracked guards hold | 343-346 and each dry_run guard | UNRESOLVED | `inv_gi-postmerge_unmerged_and_dry_run_touch_nothing.py` | 5 scenarios, 28 real runs, state fingerprint compared |  |


## Hostile input, all scripts

A sweep fed every shared script deep, huge, surrogate, wrongly typed and NUL-bearing input. Each row
below guards the cases that exited 1 or hung; the file requires the exact documented exit code.

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| gi-ready: unparsable stdin is exit 4 | gi-ready.py `main` | FIXED | `inv_gi-ready_hostile_input_exit.py` | 200,000 nested `[` or a 5000-digit int on stdin | Traceback (exit 1) instead of the documented degrade |
| gi-dup-score never exits 1 | gi-dup-score.py `read_request`, `load_issue_file`, backlog load | FIXED | `inv_gi-dup-score_hostile_input_exit.py` | deep, huge or non-UTF-8 JSON; a lone surrogate in a backlog row; `number: {}` | Dedup crashed on one hostile backlog row |
| gi-plan-map: invalid input is exit 3 | gi-plan-map.py `load` | FIXED | `inv_gi-plan-map_hostile_input_exit.py` | deep or huge JSON; a lone surrogate in any rendered string | Exit 1, or a corrupt plan map under the C locale |
| gi-plan never exits 1 | gi-plan.py `_json`, check labels | FIXED | `inv_gi-plan_hostile_input_exit.py` | deep JSON; a surrogate `body`; an unhashable label | Plan or claim check crashed instead of exit 3 |
| gi-ratelimit has no exit 1 on hostile input | gi-ratelimit.py `_parse_json`, `--max-minutes` | FIXED | `inv_gi-ratelimit_hostile_input_exit.py` | deep or huge `--verdict` stdin; `--max-minutes` of 4299 nines | Traceback instead of exit 3 |
| gi-route never exits 1 | gi-route.py judge stdin | FIXED | `inv_gi-route_hostile_input_exit.py` | 200,000 nested `[` | Traceback instead of exit 3 |
| gi-issue maps hostile number, `--repo` and JSON to 3/4; a deep cache entry is a miss | gi-issue.py `main`, `cache_path`, `read_cache`, `fetch` | FIXED | `inv_gi-issue_hostile_input_exit.py` | 5000-digit number; deep or huge gh output; deep cache entry; non-UTF-8 `--repo` | Exit 1, reachable from a number gi-deps prints |
| gi-backlog: non-UTF-8 `--repo` is exit 3; a deep snapshot is no snapshot | gi-backlog.py `snapshot_path`, `read_snapshot` | FIXED | `inv_gi-backlog_hostile_input_exit.py` | non-UTF-8 `--repo`; `--status` on a 200,000-deep snapshot | Exit 1 |
| gi-gh: non-UTF-8 gh output is exit 4 in every consumer; `parse_json` is linear | gi-gh.py `run_gh`, `parse_json` | FIXED | `inv_gi-gh_hostile_input_exit.py` | non-UTF-8 bytes through five consumers; 200,000 lines starting `[` | Exit 1; a hang |
| gi-branch maps a hostile number and gh labels to 3/4 | gi-branch.py `main`, `fetch_issue` | FIXED | `inv_gi-branch_hostile_input_exit.py` | 5000-digit number; deep or huge gh output; non-list labels | Exit 1 |
| gi-ci-wait maps a huge PR number and deep gh JSON to 3/4 | gi-ci-wait.py `main`, `poll_once` | FIXED | `inv_gi-ci-wait_hostile_input_exit.py` | 5000-digit PR; deep or huge gh output | Exit 1 |
| gi-postmerge refuses unusable PR records with exit 4 | gi-postmerge.py `fetch_pr` | FIXED | `inv_gi-postmerge_hostile_input_exit.py` | deep gh output; a branch name with a lone surrogate or NUL | Exit 1 |
| gi-stats prints an exit-0 report whatever the run log or gh pages hold | gi-stats.py `load_run_rows`, `_gh_page`, medians; idd-lint.py `load_run_rows` | FIXED | `inv_gi-stats_hostile_input_exit.py` | deep or 5000-digit run-log line, object outcome, huge counters, raw U+2028, deep gh page, object `number` | Stats run degraded to a hand count |
| gi-model-cache never exits 1 on a validated document or config value | gi-model-cache.py `costs_by_name`, `_parse_scalar` | FIXED | `inv_gi-model-cache_hostile_input_exit.py` | `providers.*.models` = 1.5 or true; 5000-digit `cache_ttl_days` | Model suggestions off with no documented reason |
| gi-stack-detect: bad `--rules` is exit 3, anything else exit 0 | gi-stack-detect.py `load_rules`, `load_json`, `load_toml` | FIXED | `inv_gi-stack-detect_hostile_input_exit.py` | deep or 5000-digit `--rules`, null table, deep manifest files | /init-idd read a crash as a degrade |
| gi-recipe never exits 1; a bad recipe is exit 3 with nothing launched | gi-recipe.py `load_recipe`, `validate`, `_read_changed` | FIXED | `inv_gi-recipe_hostile_input_exit.py` | deep or non-UTF-8 recipe; NUL or surrogate in argv or URLs; non-UTF-8 `--changed` | Verification step crashed instead of stopping |
| gi-triage-graph: hostile input is exit 3, never 1 and never misread | gi-triage-graph.py `normalize_issues`, `_parse_scalar` | FIXED | `inv_gi-triage-graph_hostile_input_exit.py` | `needs_clarification` of `"true"`, `"yes"`, `1` or `null`; 5000-digit `triage.*` config value | An unclear issue ranked as ready; a bad config crashed triage |

## scripts/build

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| The agent scan accepts a definition only when its frontmatter name is the file stem | scripts/build/validation.py (_scan_dist_agents) | FIXED | `inv_build_agent_scan_name_prefix.py` | fixer.md declaring name: fixer-old (or fixer2) passes: the check is a substring test | Low: the scan only reads files the build rendered, where name equals stem |
