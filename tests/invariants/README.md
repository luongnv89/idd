# Implicit invariants

Rules the shared scripts rely on without enforcing them, each one either proved, refuted with a
concrete input, or left unresolved. Every row names a file in this directory that re-runs the
evidence against the real code.

23 invariants: 23 proved (audited at 3732b4c, 2026-12-01; line numbers are as of that commit).

## Statuses

- **PROVED** — the rule holds for every input. A `.py` proof enumerates the complete finite domain
  through the real functions and exits 0. A `.smt2` proof asserts the negation of the rule and z3
  answers `unsat`; it proves the formulas in the file, which transcribe the source lines its header
  maps them to. Read that mapping before trusting the proof after the script changes. Where a
  file prints `sat` after its `unsat` lines, those queries check that the premises can hold and that
  the bound is tight.
- **COUNTEREXAMPLE** — the rule is false. The file runs the real code on a minimal input, prints
  what came back and exits 1. Each is a defect that is still in the code.
- **UNRESOLVED** — neither. The file runs a bounded search that found no violation and exits 0;
  that is evidence, not a proof.

## Running

```bash
python3 tests/invariants/<file>.py     # exit 0 held, exit 1 counterexample reproduced
z3 tests/invariants/<file>.smt2        # last proof line: unsat
bash tests/test-invariants.sh          # the proofs that need only Python, on every CI run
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

## gi-progress.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Step record is a monotone high-water-mark machine with exact `completed` bookkeeping | 183-193, 671-693 | PROVED | `inv_progress_step_machine.py` | Exhaustive reachable-state search with real `validate_patch` and `_merge`: 9364 writes |  |
| A review-only record never reaches step 6 or carries an effect | 754-759, 940-942 | PROVED | `inv_progress_review_only_no_step6.py` | Exhaustive: 408 states × 8 steps, plus 24 effect patches refused |  |
| `cycle` and `qa.cycle` never decrease on `--write` | 697-706, 713-716 | PROVED | `inv_progress_counters_monotone.smt2` | z3 `unsat`; model matches real `_merge` on 378 grid points |  |
| `profile` only moves light → full | 589-590, 709-712 | PROVED | `inv_progress_profile_monotone.py` | Exhaustive: 18 (skill, stored, patch) writes |  |

## gi-premise.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Block lifts only on a clean-rerun revision at the latest failure cycle, with a new premise id | 113-173 | PROVED | `inv_premise_soundness.smt2`, `inv_premise_soundness_agree.py` | z3 `unsat` for unbounded ledgers; model matches real `decide()` on 66,563 ledgers |  |

## gi-sketch.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Sketch verdict: `pass` needs real evidence; `proceed`/`switch` need distinct designs and a passing selection | 100-148, 151-210 | PROVED | `inv_sketch_verdict_soundness.smt2`, `inv_sketch_verdict_soundness_agree.py` | z3 `unsat`; model matches real `judge()` on 11,055 options and `decide()` on 42,360 ledgers |  |

## gi-secscan.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Every span of 4097 bytes or less lies inside one scanned window | 1189-1221 | PROVED | `inv_secscan_window_coverage.smt2` | z3, 4 unsat proof steps plus a sat tightness query | Arithmetic lemma behind "a straddling key is still matched" |
| A `--raw` record is never silently skipped | 388-409 | PROVED | `inv_secscan_raw_status_total.py` | Enumeration of all 26 status letters × 8^6 modes on the real function | "absent" only for `D` or a gitlink; unknown status is exit 4 |

## gi-config.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| A value passing a shape guard holds only allow-listed characters, no leading `-`, bounded length | 185-223 | PROVED | `inv_config_shape_guards.py` | Regex structure check plus enumeration of all 1,114,112 code points | Guarded values cannot break out of a command line |

## gi-criteria.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| A row is `pass` only with one readable pass row and re-runnable evidence at head | 95-115, 177-206 | PROVED | `inv_criteria_no_upgrade.smt2`, `inv_criteria_no_upgrade_modelcheck.py` | z3 on the branch structure, cross-checked by 1,290,576 real `decide()` calls | No path upgrades a row to pass |

## gi-sensitive.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| `proceed` only with a held pre probe, well-formed probes, independent challenge, all blockers closed | 431-523 | PROVED | `inv_sensitive_adjudicate_proceed.smt2`, `inv_sensitive_adjudicate_modelcheck.py` | z3 over unbounded lists, cross-checked by 682,822 real `adjudicate()` calls | No path to `proceed` skips a check |
| Every table entry classifies into its documented class | 176-223, 255-308 | PROVED | `inv_sensitive_tables_classified.py` | Enumeration of every table entry, root and nested | No entry is shadowed by first-match order |

## gi-ratelimit.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| `--verdict`: `wait` ⇒ `wait_s ≥ 1`, below floor, fits deadline; never `proceed` below floor | 224-244 | PROVED | `inv_gi-ratelimit_verdict_wait_bounds.smt2` | z3 QF_LIA, negation unsat |  |
| `--wait`: chunk bounded, conserves remaining time, never past `--until`/`--deadline`, always progresses | 269-299, 541 | PROVED | `inv_gi-ratelimit_wait_chunk_conservation.smt2` | z3 QF_LIA unsat |  |
| `--backoff`: delay ≤ 16, exhausted ⇔ attempt ≥ 5, total 30 s | 124-126, 304-311 | PROVED | `inv_gi-ratelimit_backoff_schedule.smt2` | z3 QF_LIA unsat |  |
| `--budget`: non-negative, monotone, expires exactly at the limit | 325-338 | PROVED | `inv_gi-ratelimit_budget_bounds.smt2` | z3 QF_LIA unsat |  |

## gi-ci-wait.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Terminal verdict only when settled and inside timeout (loop exit paths) | 252-308 | PROVED | `inv_gi-ci-wait_terminal_verdict_requires_settled.smt2` | z3 QF_LIRA unsat, case analysis of the 5 `break`s |  |
| Polls ≤ ⌊timeout/interval⌋+1; no sleep ends after timeout | 270, 302-309 | PROVED | `inv_gi-ci-wait_poll_count_bounded.smt2` | z3 QF_NRA unsat (induction step) |  |
| Bucket correction is one-way (never toward `pass`) | 115-123, 196-201 | PROVED | `inv_gi-ci-wait_bucket_correction_one_way.smt2` | z3 strings unsat |  |

## gi-backlog.py

| Invariant | Location | Status | Artifact | Proof or counterexample | Consequence |
|---|---|---|---|---|---|
| Snapshot answer (row count, `truncated`) equals a live fetch under rule (c) | 202, 268-281 | PROVED | `inv_gi-backlog_snapshot_answer_equals_live.smt2` | z3 QF_LIA unsat; rule (c) shown necessary |  |
