#!/usr/bin/env bash
# test-invariants.sh — implicit invariants of the shared scripts, proved.
#
# tests/invariants/ holds one file per rule the scripts rely on without
# enforcing it; tests/invariants/README.md is the index. This test runs the
# proofs that need only Python on every change, so a script edit that breaks a
# proved rule fails here. The .smt2 proofs and the Python files that call z3
# are run by hand (CI has no z3); Z3_PROOFS below names them so none is
# forgotten.
#
#   T1  every Python proof runs to completion: exit 0 and a PROVED line;
#   T1b every FIXED row's file, which re-runs the counterexample that once
#       refuted its rule, exits 0 with a FIXED line: a regression test;
#   T2  the index and the directory agree: every indexed file exists, every
#       inv_* file is indexed, every PROVED row is run here or listed as
#       needing z3, and no COUNTEREXAMPLE row is left;
#   T3  the CI step exists.
#
# Usage: bash tests/test-invariants.sh
# Returns: exit 0 if all checks pass, exit 1 on failure
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
INV="$ROOT/tests/invariants"
INDEX="$INV/README.md"
WORKFLOW="$ROOT/.github/workflows/dist-check.yml"

PASS=0
FAIL=0
pass() { echo "  ✓ $1"; PASS=$((PASS + 1)); }
fail() { echo "  ✗ $1"; FAIL=$((FAIL + 1)); }

# Exhaustive proofs, and the checks that compare an SMT model with the real
# function, that run on the Python standard library alone.
PY_PROOFS="inv_state_lane_completed_via_logged.py
inv_state_drain_requires_review.py
inv_progress_step_machine.py
inv_progress_review_only_no_step6.py
inv_secscan_raw_status_total.py
inv_config_shape_guards.py
inv_sensitive_tables_classified.py
inv_criteria_no_upgrade_modelcheck.py
inv_sensitive_adjudicate_modelcheck.py"

# Proofs that need z3 on PATH: run them by hand after changing the script
# they cover (see the index).
Z3_PROOFS="inv_state_lock_status_rules.smt2
inv_state_lock_status_rules_agree.py
inv_progress_counters_monotone.smt2
inv_progress_profile_monotone.py
inv_premise_soundness.smt2
inv_premise_soundness_agree.py
inv_sketch_verdict_soundness.smt2
inv_sketch_verdict_soundness_agree.py
inv_secscan_window_coverage.smt2
inv_criteria_no_upgrade.smt2
inv_sensitive_adjudicate_proceed.smt2
inv_gi-ratelimit_verdict_wait_bounds.smt2
inv_gi-ratelimit_wait_chunk_conservation.smt2
inv_gi-ratelimit_backoff_schedule.smt2
inv_gi-ratelimit_budget_bounds.smt2
inv_gi-ci-wait_terminal_verdict_requires_settled.smt2
inv_gi-ci-wait_poll_count_bounded.smt2
inv_gi-ci-wait_bucket_correction_one_way.smt2
inv_gi-backlog_snapshot_answer_equals_live.smt2"

echo "◆ Implicit invariants"
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"

[ -f "$INDEX" ] || { echo "  ✗ missing $INDEX"; exit 1; }

# ── T1: the Python proofs ────────────────────────────────────────
for name in $PY_PROOFS; do
  if [ ! -f "$INV/$name" ]; then
    fail "T1: $name exists"
    continue
  fi
  set +e
  OUT="$(env -u IDD_PROP_ROOT python3 -B "$INV/$name" 2>&1)"
  RC=$?
  set -e
  if [ "$RC" -eq 0 ] && printf '%s\n' "$OUT" | grep -q 'PROVED'; then
    pass "T1: $name — $(printf '%s\n' "$OUT" | grep 'PROVED' | tail -1 | cut -c1-110)"
  else
    fail "T1: $name proves its rule (exit $RC)"
    printf '%s\n' "$OUT" | tail -5 | sed 's/^/      /'
  fi
done

# ── T1b: the FIXED rows, as regression tests ─────────────────────
FIXED_FILES="$(grep -E '^\|.*\| FIXED \|' "$INDEX" | grep -oE 'inv_[A-Za-z0-9_.-]+\.py' | sort -u)"
for name in $FIXED_FILES; do
  set +e
  OUT="$(env -u IDD_PROP_ROOT python3 -B "$INV/$name" 2>&1)"
  RC=$?
  set -e
  if [ "$RC" -eq 0 ] && printf '%s\n' "$OUT" | grep -q '^FIXED'; then
    pass "T1b: $name"
  else
    fail "T1b: $name — the counterexample is back (exit $RC)"
    printf '%s\n' "$OUT" | tail -5 | sed 's/^/      /'
  fi
done

# ── T2: index and directory agree ────────────────────────────────
INDEXED="$(grep -oE 'inv_[A-Za-z0-9_.-]+\.(py|smt2)' "$INDEX" | sort -u)"
ON_DISK="$(cd "$INV" && ls inv_* | sort -u)"
if [ "$INDEXED" = "$ON_DISK" ]; then
  pass "T2: the index names exactly the $(printf '%s\n' "$ON_DISK" | wc -l | tr -d ' ') inv_* files in the directory"
else
  fail "T2: the index and the directory differ"
  diff <(printf '%s\n' "$INDEXED") <(printf '%s\n' "$ON_DISK") | head -6 | sed 's/^/      /' || true
fi

PROVED_FILES="$(grep -E '^\|.*\| PROVED \|' "$INDEX" | grep -oE 'inv_[A-Za-z0-9_.-]+\.(py|smt2)' | sort -u)"
COVERED="$(printf '%s\n%s\n' "$PY_PROOFS" "$Z3_PROOFS" | sort -u)"
if [ -n "$PROVED_FILES" ] && [ "$PROVED_FILES" = "$COVERED" ]; then
  pass "T2: every PROVED row is run here or listed as needing z3"
else
  fail "T2: every PROVED row is run here or listed as needing z3"
  diff <(printf '%s\n' "$PROVED_FILES") <(printf '%s\n' "$COVERED") | head -6 | sed 's/^/      /' || true
fi

OPEN="$(grep -cE '^\|.*\| COUNTEREXAMPLE \|' "$INDEX" || true)"
[ "$OPEN" -eq 0 ] \
  && pass "T2: no COUNTEREXAMPLE row is left open" \
  || fail "T2: $OPEN COUNTEREXAMPLE rows are still open"

ROWS="$(grep -cE '^\|.*\| (PROVED|FIXED|COUNTEREXAMPLE|UNRESOLVED) \|' "$INDEX" || true)"
if grep -qE "^$ROWS invariants: " "$INDEX"; then
  pass "T2: the index's total matches its $ROWS rows"
else
  fail "T2: the index's total does not match its $ROWS rows"
fi

# ── T3: CI wiring ────────────────────────────────────────────────
STEP="$(grep -A1 -- '- name: test-invariants$' "$WORKFLOW" | tail -1 | sed 's/^ *//' || true)"
[ "$STEP" = "run: bash tests/test-invariants.sh" ] \
  && pass "T3: dist-check.yml runs this test as one plain name/run step" \
  || fail "T3: dist-check.yml runs this test as one plain name/run step"

echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"
echo "  Passed: $PASS"
echo "  Failed: $FAIL"
[ "$FAIL" -eq 0 ] || exit 1
exit 0
