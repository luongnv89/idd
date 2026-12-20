#!/usr/bin/env bash
# test-idd-lint.sh — Validate scripts/idd-lint.py against SPEC.md conformance
# fixtures (review R3: enforcement that needs no agent).
#
# Covers: issue L1 checks, PR L2/L3 checks, commit and branch grammar (§3),
# level relaxation (--level L2), and the git-based repo mode.
#
# Usage: bash tests/test-idd-lint.sh
# Returns: exit 0 if all tests pass, exit 1 on failure

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LINT="$REPO_ROOT/scripts/idd-lint.py"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

PASS=0
FAIL=0

pass() { echo "  ✓ $1"; PASS=$((PASS + 1)); }
fail() { echo "  ✗ $1"; FAIL=$((FAIL + 1)); }
# judged <output> — print, under a failed check, the output that check judged
judged() { printf '%s\n' "$1" | sed 's/^/      /'; }

# expect <0|1> <label> <args...>  — run idd-lint, compare exit code
expect() {
  local want="$1" label="$2"
  shift 2
  local got=0
  python3 "$LINT" "$@" >/dev/null 2>&1 || got=$?
  if [ "$got" -eq "$want" ]; then
    pass "$label"
  else
    fail "$label (want exit $want, got $got)"
  fi
}

echo "◆ idd-lint Conformance Tests (review R3)"
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"

# ───────────────────────────────────────────────────────────
# Fixtures
# ───────────────────────────────────────────────────────────
cat > "$TMP/issue-good.md" <<'EOF'
<!-- idd:normalized v1 -->

## Type

Bug

## Description

**Current behavior:**
Mobile users hit a redirect loop.

**Expected behavior:**
Login completes.

> **Reporter Context**
> the login is broken on mobile.

## Acceptance Criteria

- [ ] Mobile login completes without a redirect loop
- [ ] Desktop login continues to work

## Metadata

**Priority:** P1
**Effort:** S
**Labels:** bug, auth
EOF

sed '1d' "$TMP/issue-good.md" > "$TMP/issue-no-marker.md"
sed 's/^- \[ \] .*$//' "$TMP/issue-good.md" > "$TMP/issue-no-checkboxes.md"
sed 's/\*\*Current behavior:\*\*//' "$TMP/issue-good.md" > "$TMP/issue-bug-no-fields.md"

cat > "$TMP/issue-feature.md" <<'EOF'
<!-- idd:normalized v1 -->

## Type

Feature (high confidence)

## Description

Add a dark mode toggle to settings.

> **Reporter Context**
> we need dark mode

## Acceptance Criteria

- [ ] Toggle appears in settings

## Metadata

**Priority:** P2
**Effort:** M
**Labels:** feature
EOF

cat > "$TMP/pr-good.md" <<'EOF'
Closes #42

## Summary

Fix the mobile redirect loop.

## Decision Record

- **Root cause:** session cookie rejected on cross-origin SSO redirects.
- **Options considered:** Option 1 — proxy; Option 2 — SameSite=None
- **Options rejected:** Option 1 — heavier infra change
- **Selected option:** Option 2 — SameSite=None
- **Residual risk:** none identified
- **Reproduction:** `npm test` confirmed red → regression test `tests/redirect.spec.ts`

Analyzed at: `fix/42-mobile-auth @ abc1234` (2026-07-08)

## Acceptance Criteria Verification

| Criterion | Status | Evidence |
|-----------|--------|----------|
| Mobile login completes | pass | tests/redirect.spec.ts |
| Desktop login unchanged | unverified | manual review needed |
EOF

sed 's/^Closes #42$/This PR fixes things./' "$TMP/pr-good.md" > "$TMP/pr-no-closes.md"
sed 's/^## Decision Record$/## Notes/' "$TMP/pr-good.md" > "$TMP/pr-no-dr.md"
sed 's/- \*\*Reproduction:.*$//' "$TMP/pr-good.md" > "$TMP/pr-no-repro.md"

# ───────────────────────────────────────────────────────────
# T1–T5: issue linting (L1, §1)
# ───────────────────────────────────────────────────────────
expect 0 "T1: conforming bug issue passes" issue "$TMP/issue-good.md"
expect 1 "T2: issue without normalization marker fails" issue "$TMP/issue-no-marker.md"
expect 1 "T3: issue without acceptance checkboxes fails" issue "$TMP/issue-no-checkboxes.md"
expect 1 "T4: bug issue without Current/Expected behavior fails" issue "$TMP/issue-bug-no-fields.md"
expect 0 "T5: feature issue (no type-specific fields, confidence marker) passes" issue "$TMP/issue-feature.md"

# stdin variant
if python3 "$LINT" issue - < "$TMP/issue-good.md" >/dev/null 2>&1; then
  pass "T6: issue linting reads from stdin"
else
  fail "T6: issue linting reads from stdin"
fi

# ───────────────────────────────────────────────────────────
# T7–T11: PR linting (L2 §5, L3 §4)
# ───────────────────────────────────────────────────────────
expect 0 "T7: conforming PR passes at L3" pr "$TMP/pr-good.md" --title "fix(auth): resolve mobile redirect loop (#42)"
expect 1 "T8: PR without 'Closes #N' first line fails" pr "$TMP/pr-no-closes.md"
expect 1 "T9: PR without Decision Record fails at L3" pr "$TMP/pr-no-dr.md"
expect 0 "T10: PR without Decision Record passes at --level L2" --level L2 pr "$TMP/pr-no-dr.md"
expect 1 "T11: fix-typed PR without Reproduction fails at L3" pr "$TMP/pr-no-repro.md" --title "fix(auth): resolve mobile redirect loop (#42)"

# ───────────────────────────────────────────────────────────
# T12–T15: commit grammar (L2, §3.2)
# ───────────────────────────────────────────────────────────
expect 0 "T12: conventional commit with issue ref passes" commit "fix(auth): resolve redirect loop (#42)"
expect 1 "T13: commit without issue ref fails" commit "fix(auth): resolve redirect loop"
expect 1 "T14: commit with uppercase description fails" commit "feat(auth): Add OAuth login (#42)"
expect 0 "T15: merge commits are skipped" commit "Merge pull request #50 from fork/branch"

# ───────────────────────────────────────────────────────────
# T16–T18: branch grammar (L2, §3.1)
# ───────────────────────────────────────────────────────────
expect 0 "T16: 'fix/42-mobile-auth-redirect' passes" branch "fix/42-mobile-auth-redirect"
expect 1 "T17: 'Fix/42_bad' fails (case + underscore)" branch "Fix/42_bad"
expect 0 "T18: 'release/v1.2.0' exempt from issue number" branch "release/v1.2.0"

# ───────────────────────────────────────────────────────────
# T19: repo mode against a synthetic git repo
# ───────────────────────────────────────────────────────────
SYN="$TMP/repo"
mkdir -p "$SYN"
(
  cd "$SYN"
  git init -q -b main
  git -c user.name=t -c user.email=t@t config user.name t
  git config user.email t@t
  echo a > a.txt && git add a.txt && git commit -qm "chore(init): scaffold repo (#1)"
  git checkout -qb fix/2-broken-thing
  echo b > b.txt && git add b.txt && git commit -qm "fix(core): repair broken thing (#2)"
)
if (cd "$SYN" && python3 "$LINT" repo --base main >/dev/null 2>&1); then
  pass "T19: repo mode passes on conforming branch + commits"
else
  fail "T19: repo mode passes on conforming branch + commits"
fi
(
  cd "$SYN"
  echo c > c.txt && git add c.txt && git commit -qm "did some stuff"
)
if (cd "$SYN" && python3 "$LINT" repo --base main >/dev/null 2>&1); then
  fail "T20: repo mode fails on non-conforming commit"
else
  pass "T20: repo mode fails on non-conforming commit"
fi

# T20b: repo mode tolerates a detached HEAD — actions/checkout leaves HEAD
# detached on pull_request events, where there is no branch name to check.
(
  cd "$SYN"
  git checkout -q --detach main
  echo d > d.txt && git add d.txt && git commit -qm "feat(ui): add thing (#4)"
)
if (cd "$SYN" && python3 "$LINT" repo --base main >/dev/null 2>&1); then
  pass "T20b: repo mode passes on detached HEAD (CI PR checkout)"
else
  fail "T20b: repo mode passes on detached HEAD (CI PR checkout)"
fi

# ───────────────────────────────────────────────────────────
# T22–T25: stats mode (review R4 — evidence loop)
# ───────────────────────────────────────────────────────────
(
  cd "$SYN"
  git checkout -q main
  git commit -q --allow-empty \
    -m "feat(core): add widget (#3)" \
    -m "Closes #3" \
    -m "## Decision Record

- **Root cause:** widget was missing.
- **Options considered:** Option 1 — build it
- **Options rejected:** none
- **Selected option:** Option 1
- **Residual risk:** none identified"
  mkdir -p .idd
  printf '%s\n%s\n' \
    '{"ts":"2026-07-09T00:00:00Z","issue":3,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":4,"complexity":"low","qa_cycles":1}' \
    '{"ts":"2026-07-09T00:01:00Z","issue":9,"mode":"auto","skill":"issue-resolver","outcome":"failed","pr":null,"complexity":"high","qa_cycles":3}' \
    > .idd/runs.jsonl
)
STATS_OUT="$(cd "$SYN" && python3 "$LINT" stats --no-github 2>&1)" && STATS_EXIT=0 || STATS_EXIT=$?
if [ "$STATS_EXIT" -eq 0 ]; then
  pass "T22: stats mode exits 0 on synthetic repo"
else
  fail "T22: stats mode exits 0 on synthetic repo (got $STATS_EXIT)"
fi
if printf '%s' "$STATS_OUT" | grep -qE "trace completeness.*100%.*2/2" \
   && printf '%s' "$STATS_OUT" | grep -qE "DR coverage \(local proxy\).*50%.*1/2"; then
  pass "T23: stats reports trace completeness and DR coverage from git"
else
  fail "T23: stats reports trace completeness and DR coverage from git"
fi
if printf '%s' "$STATS_OUT" | grep -qE "success rate.*50%.*1/2" \
   && printf '%s' "$STATS_OUT" | grep -qE "median QA cycles +2"; then
  pass "T24: stats aggregates runs.jsonl outcomes and QA cycles"
else
  fail "T24: stats aggregates runs.jsonl outcomes and QA cycles"
fi
if (cd "$SYN" && python3 "$LINT" stats --no-github --json) | python3 -c "
import json, sys
d = json.load(sys.stdin)
assert d['git']['commits'] == 2, d['git']
# Both commits are PR-derived (both subjects carry a (#N) ref); only one of
# them carries a Decision Record. Asserting 100 here is what let the broken
# Closes-#N-only denominator survive — the misses were not in the sample.
assert d['git']['pr_derived_commits'] == 2, d['git']
assert d['git']['dr_pct'] == 50, d['git']
assert d['runs']['runs'] == 2 and d['runs']['success_pct'] == 50
assert d['github'] is None
" 2>/dev/null; then
  pass "T25: stats --json emits valid machine-readable metrics"
else
  fail "T25: stats --json emits valid machine-readable metrics"
fi

# ───────────────────────────────────────────────────────────
# T26: class QA-cycle ceiling (#308)
# ───────────────────────────────────────────────────────────
# High-class qa_cycles=5 without breach_reason stays inside the high ceiling.
# Medium qa_cycles=3 without reason is an unexplained breach (exit 1).
# High qa_cycles=7 without reason exceeds default qa_max (5) → fail.
# Medium qa_cycles=3 with breach_reason → pass.
(
  cd "$SYN"
  mkdir -p .idd
  printf '%s\n' \
    '{"ts":"2026-07-09T00:00:00Z","issue":260,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":1,"complexity":"high","qa_cycles":5}' \
    '{"ts":"2026-07-09T00:01:00Z","issue":253,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":2,"complexity":"high","qa_cycles":5}' \
    '{"ts":"2026-07-09T00:02:00Z","issue":295,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":3,"complexity":"medium","qa_cycles":3}' \
    > .idd/runs.jsonl
)
if (cd "$SYN" && python3 "$LINT" stats --no-github >/dev/null 2>&1); then
  fail "T26: unexplained medium>2 must fail stats"
else
  pass "T26: unexplained medium>2 fails stats (exit 1)"
fi
(
  cd "$SYN"
  printf '%s\n' \
    '{"ts":"2026-07-09T00:00:00Z","issue":260,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":1,"complexity":"high","qa_cycles":5}' \
    '{"ts":"2026-07-09T00:01:00Z","issue":273,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":2,"complexity":"high","qa_cycles":7}' \
    > .idd/runs.jsonl
)
if (cd "$SYN" && python3 "$LINT" stats --no-github >/dev/null 2>&1); then
  fail "T26b: high qa_cycles=7 without reason must fail"
else
  pass "T26b: high qa_cycles=7 without reason fails (exceeds default 5)"
fi
(
  cd "$SYN"
  printf '%s\n' \
    '{"ts":"2026-07-09T00:00:00Z","issue":260,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":1,"complexity":"high","qa_cycles":5}' \
    '{"ts":"2026-07-09T00:01:00Z","issue":273,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":2,"complexity":"high","qa_cycles":7,"breach_reason":"stagnation plus CI flake"}' \
    '{"ts":"2026-07-09T00:02:00Z","issue":295,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":3,"complexity":"medium","qa_cycles":3,"breach_reason":"reviewer loop on squash-binding"}' \
    > .idd/runs.jsonl
)
if (cd "$SYN" && python3 "$LINT" stats --no-github >/dev/null 2>&1); then
  pass "T26c: explained over-ceiling rows do not fail stats"
else
  fail "T26c: explained over-ceiling rows should pass"
fi
(
  cd "$SYN"
  printf '%s\n' \
    '{"ts":"2026-07-09T00:00:00Z","issue":3,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":4,"complexity":"low","qa_cycles":1}' \
    '{"ts":"2026-07-09T00:01:00Z","issue":9,"mode":"auto","skill":"issue-resolver","outcome":"failed","pr":null,"complexity":"high","qa_cycles":3}' \
    > .idd/runs.jsonl
)
# Light profile qa_cycles=2 without reason is an unexplained breach
# (light ceiling is 1) → exit 1.
(
  cd "$SYN"
  printf '%s\n' \
    '{"ts":"2026-07-09T00:00:00Z","issue":260,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":1,"profile":"light","qa_cycles":2}' \
    > .idd/runs.jsonl
)
if (cd "$SYN" && python3 "$LINT" stats --no-github >/dev/null 2>&1); then
  fail "T26d: unexplained light-profile qa_cycles=2 must fail stats"
else
  pass "T26d: light ceiling is 1; qa_cycles=2 without reason fails (exit 1)"
fi
# A recorded ceiling override wins over the computed policy ceiling: a high
# row with ceiling=7 sits at qa_cycles=6, inside the recorded ceiling → pass.
(
  cd "$SYN"
  printf '%s\n' \
    '{"ts":"2026-07-09T00:00:00Z","issue":260,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":1,"complexity":"high","ceiling":7,"qa_cycles":6}' \
    > .idd/runs.jsonl
)
if (cd "$SYN" && python3 "$LINT" stats --no-github >/dev/null 2>&1); then
  pass "T26e: recorded ceiling=7 allows qa_cycles=6 without breach_reason"
else
  fail "T26e: recorded ceiling override should pass stats (exit 0)"
fi

# ───────────────────────────────────────────────────────────
# T28: per-phase durations — the slowest phase across runs (#467)
# ───────────────────────────────────────────────────────────
# Median per phase name across rows carrying `phases`; auto-pilot rows carry the
# resolver's phases, so they pool with resolver rows. Malformed phases (a
# raw-appended row bypasses gi-runlog) are skipped, never fatal.
cp "$SYN/.idd/runs.jsonl" "$SYN/.idd/runs.jsonl.t28" 2>/dev/null || true
printf '%s\n' \
  '{"ts":"2026-07-09T00:00:00Z","issue":11,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":1,"phases":{"preflight":10,"research":60,"qa":200}}' \
  '{"ts":"2026-07-09T00:01:00Z","issue":12,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":2,"phases":{"preflight":12,"research":300,"qa":100}}' \
  '{"ts":"2026-07-09T00:02:00Z","issue":13,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":3,"phases":"garbage"}' \
  '{"ts":"2026-07-09T00:03:00Z","issue":14,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":4,"phases":{"qa":-5,"plan":true,"implement":"9","deliver":null}}' \
  '{"ts":"2026-07-09T00:04:00Z","issue":15,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":5}' \
  > "$SYN/.idd/runs.jsonl"
T28_OUT="$(cd "$SYN" && python3 "$LINT" stats --no-github 2>&1)" && T28_EXIT=0 || T28_EXIT=$?
if [ "$T28_EXIT" -eq 0 ] && printf '%s' "$T28_OUT" | grep -qE "slowest phase +research \(median 180s · 2 runs\)"; then
  pass "T28a: stats names the slowest phase (highest median) and tolerates malformed phases"
else
  fail "T28a: stats slowest-phase line missing or wrong (exit $T28_EXIT)"
fi
if (cd "$SYN" && python3 "$LINT" stats --no-github --json) | python3 -c "
import json, sys
r = json.load(sys.stdin)['runs']
assert r['slowest_phase'] == 'research', r
p = r['phases']
assert set(p) == {'preflight', 'research', 'qa'}, p
assert p['research'] == {'runs': 2, 'median_s': 180, 'total_s': 360}, p
assert p['qa']['median_s'] == 150 and p['preflight']['runs'] == 2, p
" 2>/dev/null; then
  pass "T28b: stats --json carries per-phase medians and slowest_phase"
else
  fail "T28b: stats --json per-phase aggregate is wrong"
fi
# Rows without phases: no slowest-phase line, slowest_phase null, still exit 0.
printf '%s\n' \
  '{"ts":"2026-07-09T00:00:00Z","issue":11,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":1}' \
  > "$SYN/.idd/runs.jsonl"
T28_OUT="$(cd "$SYN" && python3 "$LINT" stats --no-github 2>&1)" && T28_EXIT=0 || T28_EXIT=$?
T28_JSON="$(cd "$SYN" && python3 "$LINT" stats --no-github --json 2>/dev/null \
  | python3 -c "import json,sys; r=json.load(sys.stdin)['runs']; print(r['slowest_phase'], r['phases'])" 2>/dev/null)"
if [ "$T28_EXIT" -eq 0 ] && ! printf '%s' "$T28_OUT" | grep -q "slowest phase" \
   && [ "$T28_JSON" = "None {}" ]; then
  pass "T28c: a log without phases prints no slowest-phase line (pre-#467 rows unaffected)"
else
  fail "T28c: pre-#467 rows changed the report (exit $T28_EXIT, json '$T28_JSON')"
fi
mv "$SYN/.idd/runs.jsonl.t28" "$SYN/.idd/runs.jsonl" 2>/dev/null || true

# ───────────────────────────────────────────────────────────
# T30: per-skill token median — the per-release cost record (#562)
# ───────────────────────────────────────────────────────────
# Only a row carrying a host-reported `tokens` count is a sample. A skill with
# no sample reports "no data" (null in --json), never 0. Malformed values (a
# raw-appended row bypasses gi-runlog) are skipped, never fatal.
cp "$SYN/.idd/runs.jsonl" "$SYN/.idd/runs.jsonl.t30" 2>/dev/null || true
printf '%s\n' \
  '{"ts":"2026-07-09T00:00:00Z","issue":21,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":1,"tokens":100000}' \
  '{"ts":"2026-07-09T00:01:00Z","issue":22,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":2,"tokens":300000}' \
  '{"ts":"2026-07-09T00:02:00Z","issue":23,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":3,"tokens":1400000}' \
  '{"ts":"2026-07-09T00:03:00Z","issue":24,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":4}' \
  '{"ts":"2026-07-09T00:04:00Z","issue":25,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":5,"tokens":0}' \
  '{"ts":"2026-07-09T00:05:00Z","issue":26,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":6,"tokens":"900"}' \
  '{"ts":"2026-07-09T00:06:00Z","issue":27,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":7,"tokens":true}' \
  '{"ts":"2026-07-09T00:07:00Z","issue":28,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":8}' \
  '{"ts":"2026-07-09T00:08:00Z","issue":29,"mode":"balanced","skill":"auto-pilot","outcome":"skipped","pr":null,"skipped_reason":"blocked_label"}' \
  > "$SYN/.idd/runs.jsonl"
T30_OUT="$(cd "$SYN" && python3 "$LINT" stats --no-github 2>&1)" && T30_EXIT=0 || T30_EXIT=$?
if [ "$T30_EXIT" -eq 0 ] \
   && printf '%s' "$T30_OUT" | grep -qE "tokens issue-resolver +median 300,000 \(3 of 7 runs reported\)"; then
  pass "T30a: stats prints the per-skill median over the rows that reported tokens"
else
  fail "T30a: per-skill token median line missing or wrong (exit $T30_EXIT)"
fi
if printf '%s' "$T30_OUT" | grep -qE "tokens auto-pilot +no data \(0 of 2 runs reported\)" \
   && ! printf '%s' "$T30_OUT" | grep -qE "tokens auto-pilot +median"; then
  pass "T30b: a skill with no token sample reports no data, not 0"
else
  fail "T30b: a skill with no token sample must print no data"
fi
if (cd "$SYN" && python3 "$LINT" stats --no-github --json) | python3 -c "
import json, sys
b = json.load(sys.stdin)['runs']['by_skill']
assert b['issue-resolver'] == {'runs': 7, 'token_samples': 3, 'median_tokens': 300000}, b
assert b['auto-pilot'] == {'runs': 2, 'token_samples': 0, 'median_tokens': None}, b
assert list(b) == ['auto-pilot', 'issue-resolver'], b
" 2>/dev/null; then
  pass "T30c: stats --json carries by_skill with a null median where no row reported tokens"
else
  fail "T30c: stats --json by_skill aggregate is wrong"
fi
mv "$SYN/.idd/runs.jsonl.t30" "$SYN/.idd/runs.jsonl" 2>/dev/null || true

# ───────────────────────────────────────────────────────────
# T25b: bucket identity — the union is a real union (#180)
# ───────────────────────────────────────────────────────────
# subject_ref + closes_body - both == pr_derived. If this drifts, the
# DR denominator is counting some commits twice or dropping them.
if (cd "$SYN" && python3 "$LINT" stats --no-github --json) | python3 -c "
import json, sys
g = json.load(sys.stdin)['git']
assert g['subject_ref_commits'] + g['closes_body_commits'] \
       - g['subject_and_closes_commits'] == g['pr_derived_commits'], g
assert g['subject_ref_commits'] == 2 and g['closes_body_commits'] == 1, g
assert g['subject_and_closes_commits'] == 1 and g['pr_derived_commits'] == 2, g
assert g['dr_pct'] == round(100 * g['decision_records'] / g['pr_derived_commits']), g
" 2>/dev/null; then
  pass "T25b: DR denominator buckets satisfy the union identity"
else
  fail "T25b: DR denominator buckets violate the union identity"
fi

# ───────────────────────────────────────────────────────────
# T25c: --no-github never reaches the GitHub join (#180)
# ───────────────────────────────────────────────────────────
# The per-PR B1 join lives in collect_github_stats, so offline mode must
# emit no dr_binding key anywhere in the document.
OFFLINE_JSON="$(cd "$SYN" && python3 "$LINT" stats --no-github --json 2>/dev/null)"
if printf '%s' "$OFFLINE_JSON" | python3 -c "
import json, sys
raw = sys.stdin.read()
d = json.loads(raw)
assert d['github'] is None, d['github']
assert 'dr_binding' not in raw, 'dr_binding leaked into offline output'
" 2>/dev/null; then
  pass "T25c: --no-github emits github: null and no dr_binding"
else
  fail "T25c: --no-github leaked GitHub-only metrics"
fi

# ───────────────────────────────────────────────────────────
# T25d: --since normalization — a bare date means midnight (#180)
# ───────────────────────────────────────────────────────────
# git approxidate fills an unstated time of day from the current wall clock,
# so `--since 2026-08-15` used to mean "2026-08-15 at whatever o'clock it is
# now" and the same command returned different windows through the day.
#
# The fixture is what makes this a test rather than a tautology: it needs a
# commit *earlier today* than the moment the test runs. A repo whose commits are
# all made at `now` gives the same count either way, so the assertion would hold
# with `normalize_since` reverted to `return since`. Dates are all local — git
# reads both GIT_COMMITTER_DATE and `--since` in the local zone, so `date -u`
# here would misplace the commit relative to the window near midnight.
#
# 00:00:01, not 00:30:00: the backdated commit only exercises the bug while the
# unnormalized bare date resolves *later in the day* than it. At 00:30 the test
# tautologized for the first half-hour of every local day.
#
# The clock is pinned rather than read (F-TEST-006, issue #356). Backdating to
# 00:00:01 narrowed the blind spot to one second but did not close it: for the
# second after local midnight the fixture commit is not earlier than "now", so
# the assertion below holds whatever normalize_since does, and the suite's
# meaning depended on what time it happened to run. Nothing here needs the
# machine's real zone, so the block runs in a synthetic fixed-offset one chosen
# to put local now at 12:xx. `date -u '+%H'` is the UTC hour; a POSIX TZ offset
# states what to ADD TO LOCAL to reach UTC, so the sign inverts and `hour - 12`
# names exactly the zone whose local noon is now. git reads TZ for both
# GIT_COMMITTER_DATE and --since, so fixture and window stay in one frame, and
# TZ is restored afterwards so no later test inherits the pin.
SINCE_TZ_WAS="${TZ+set}"
SINCE_TZ_OLD="${TZ-}"
# One clock read, and everything below derives from it: no hour boundary can
# fall between two reads and leave them disagreeing about what was pinned.
SINCE_UTC_H=$(( 10#$(date -u '+%H') ))
export TZ="IDD$(( SINCE_UTC_H - 12 ))"
# The guard is the pin's own regression test: a wrong sign, or a zone string
# this libc rejects, falls back to UTC silently and the blind spot returns
# unseen. It checks the resulting *offset*, not the resulting hour. An hour is
# the weaker claim — a UTC fallback still reads 02..22 for twenty-one hours of
# the day, so a range over hours would miss the very failure this exists to
# catch. The offset is a property of TZ alone, so it is both exact and immune
# to the clock moving underneath the check.
SINCE_WANT_OFF="$(printf '%+03d00' "$(( 12 - SINCE_UTC_H ))")"
SINCE_GOT_OFF="$(date '+%z')"
if [ "$SINCE_GOT_OFF" = "$SINCE_WANT_OFF" ]; then
  pass "T25d.0: clock pinned — TZ=$TZ gives offset $SINCE_GOT_OFF, local noon not midnight"
else
  fail "T25d.0: clock pin not applied — TZ=$TZ gave offset $SINCE_GOT_OFF, want $SINCE_WANT_OFF"
fi
SINCE_REPO="$TMP/since"
mkdir -p "$SINCE_REPO"
TODAY="$(date '+%Y-%m-%d')"
(
  cd "$SINCE_REPO"
  git init -q -b main
  git config user.email t@t
  git config user.name t
  GIT_COMMITTER_DATE="$TODAY 00:00:01" GIT_AUTHOR_DATE="$TODAY 00:00:01" \
    git commit -q --allow-empty -m "chore(init): scaffold repo (#1)"
  git commit -q --allow-empty -m "fix(core): repair broken thing (#2)"
)
BARE="$( (cd "$SINCE_REPO" && python3 "$LINT" stats --no-github --since "$TODAY" --json) \
         | python3 -c "import json,sys; print(json.load(sys.stdin)['git']['commits'])" )"
EXPLICIT="$( (cd "$SINCE_REPO" && python3 "$LINT" stats --no-github --since "$TODAY 00:00:00" --json) \
         | python3 -c "import json,sys; print(json.load(sys.stdin)['git']['commits'])" )"
# The counts alone stopped being able to see this regression once an
# unresolvable window began degrading to lifetime: a *today* bare date always
# resolves to within a second of now, so with `normalize_since` reverted the
# now-detection in `_since_epoch` reads it as a typo, drops the window, and
# reports the same lifetime 2 the correct midnight window reports. The window
# error is the signal that survives — so compare the two forms on that too.
#
# Compared, not asserted absent: within the ±2s now-band the normalized
# `$TODAY 00:00:00` itself trips the now-detection and both forms warn. The pin
# above puts local now at 12:xx, so that band is unreachable here — the
# comparison stays because equality, not absence, is the real claim: a bare date
# must behave like explicit midnight.
BARE_TEXT="$( cd "$SINCE_REPO" && python3 "$LINT" stats --no-github --since "$TODAY" )"
EXPLICIT_TEXT="$( cd "$SINCE_REPO" && python3 "$LINT" stats --no-github --since "$TODAY 00:00:00" )"
BARE_WARN="$( printf '%s\n' "$BARE_TEXT" | grep -cF "⚠ --since" || true )"
EXPLICIT_WARN="$( printf '%s\n' "$EXPLICIT_TEXT" | grep -cF "⚠ --since" || true )"
# 2, not just "equal": the 00:00:01 commit is the one an unnormalized bare date
# drops, so an equal-but-short pair is the regression, not a pass.
if [ "$BARE" = "$EXPLICIT" ] && [ "$BARE" = "2" ] \
   && [ "$BARE_WARN" = "$EXPLICIT_WARN" ]; then
  pass "T25d: bare --since $TODAY matches '$TODAY 00:00:00' ($BARE commits)"
else
  fail "T25d: bare --since gave $BARE commits, explicit midnight gave $EXPLICIT (want 2/2)"
  echo "      window warnings — bare $BARE_WARN, explicit midnight $EXPLICIT_WARN"
  printf '%s\n' "$BARE_TEXT" | grep -F "⚠ --since" | sed 's/^/      /' || true
fi
# Drop the pin — every check after this one reads the machine's real zone.
if [ -n "$SINCE_TZ_WAS" ]; then export TZ="$SINCE_TZ_OLD"; else unset TZ; fi

# ───────────────────────────────────────────────────────────
# T25e: merge-commit join predicate (#180)
# ───────────────────────────────────────────────────────────
# The full join needs GitHub; these tests run with no repo and no token. What
# is testable offline is the half that decides the verdict: given a merge
# commit oid, did the Decision Record actually land in git?
JOIN="$TMP/join"
mkdir -p "$JOIN"
(
  cd "$JOIN"
  git init -q
  git config user.email t@t
  git config user.name t
  git commit -q --allow-empty \
    -m "feat(core): landed (#10)" \
    -m "Closes #10" \
    -m "## Decision Record

- **Root cause:** none."
  git commit -q --allow-empty \
    -m "feat(core): lost (#11) (#12)" \
    -m "* feat(core): lost (#11)
* fix(core): review note (#11)"
)
LANDED_OID="$(git -C "$JOIN" rev-list --max-parents=0 HEAD)"
LOST_OID="$(git -C "$JOIN" rev-parse HEAD)"
if (cd "$JOIN" && python3 -c "
import importlib.util, sys
spec = importlib.util.spec_from_file_location('idd_lint', '$LINT')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
assert m.classify_merge_commit('$LANDED_OID') == 'landed'
assert m.classify_merge_commit('$LOST_OID') == 'lost'
assert m.classify_merge_commit(None) == 'no_sha'
assert m.classify_merge_commit('') == 'no_sha'
assert m.classify_merge_commit('0' * 40) == 'not_in_clone'
") 2>/dev/null; then
  pass "T25e: classify_merge_commit sorts landed/lost/no_sha/not_in_clone"
else
  fail "T25e: classify_merge_commit misclassified a merge commit"
fi

# ───────────────────────────────────────────────────────────
# T25f: the per-PR B1 join — buckets, window, denominator (#180)
# ───────────────────────────────────────────────────────────
# T25e pins the verdict for a single oid; this pins what collect_dr_binding
# does with a whole page of them. It runs inside $JOIN because the window
# resolves its --since through `git rev-parse`, which needs a repository —
# outside one the window would never apply and the assertions below would
# quietly test nothing.
T25F_ERR="$TMP/t25f.err"
if (cd "$JOIN" && python3 - <<PY
import importlib.util
spec = importlib.util.spec_from_file_location('idd_lint', '$LINT')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

DR = "## Decision Record\n\n- **Root cause:** none."
# mergedAt values sit months apart at midday UTC, so no local-timezone offset
# on the \`git rev-parse --since\` side can move a PR across the boundary. The
# two unresolvable PRs (3: no sha, 4: not in this clone) sit in *different*
# quarters on purpose — a window that catches only one of them is what makes
# the rendered caveat differ between the window and lifetime populations.
merged = [
    {"number": 1, "body": DR, "mergedAt": "2026-01-10T12:00:00Z",
     "mergeCommit": {"oid": "$LANDED_OID"}},
    {"number": 2, "body": DR, "mergedAt": "2026-01-11T12:00:00Z",
     "mergeCommit": {"oid": "$LOST_OID"}},
    {"number": 3, "body": DR, "mergedAt": "2026-06-10T12:00:00Z",
     "mergeCommit": None},
    {"number": 4, "body": DR, "mergedAt": "2026-09-11T12:00:00Z",
     "mergeCommit": {"oid": "0" * 40}},
    {"number": 5, "body": "no decision record here",
     "mergedAt": "2026-06-12T12:00:00Z", "mergeCommit": {"oid": "$LANDED_OID"}},
]

b = m.collect_dr_binding(merged, 200, None)
assert b["prs_with_dr"] == 4, b
assert (b["dr_landed"], b["dr_lost"]) == (1, 1), b
assert b["merge_commit_resolved"] == 2, b
assert (b["unresolved_no_sha"], b["unresolved_not_in_clone"]) == (1, 1), b
assert b["landed_pct"] == 50, b
assert b["truncated"] is False, b
# Both window keys are present on every binding: a consumer subscripting
# b["window_error"] must not raise on the success path while b["window"] is safe.
assert b["window"] is None, b
assert "window_error" in b and b["window_error"] is None, b
assert m.collect_dr_binding(merged, 5, None)["truncated"] is True

# A window holding only unresolvable PRs. The denominator is landed+lost, so it
# is 0 — "unknown" — and _ratio_row renders a dim dash. Using prs_with_dr would
# print a red 0% built from data nobody has: in a shallow clone every oid is
# not_in_clone, so that is the CI default, not a corner case.
b6 = m.collect_dr_binding(merged, 200, m.resolve_since("2026-06-01 00:00:00"))
w = b6["window"]
assert w is not None, "window did not resolve — is this a git repo?"
assert w["prs_with_dr"] == 2, w
assert w["merge_commit_resolved"] == 0, w
assert (w["dr_landed"], w["dr_lost"]) == (0, 0), w
assert (w["unresolved_no_sha"], w["unresolved_not_in_clone"]) == (1, 1), w
head = m._render_dr_binding(b6)[0]
assert "✗" not in head and "0%" not in head, head

# A wider window holds every PR, so it must mirror the lifetime numbers.
w2 = m.collect_dr_binding(merged, 200, m.resolve_since("2026-01-01 00:00:00"))["window"]
assert (w2["prs_with_dr"], w2["merge_commit_resolved"]) == (4, 2), w2
assert (w2["dr_landed"], w2["dr_lost"]) == (1, 1), w2

# The unresolved caveat must count the population the row above counted. This
# window holds PR 4 alone, so its caveat reads 0 no-sha / 1 not-in-clone against
# a lifetime of 1 / 1 — reading the lifetime numbers here would describe a
# different set of PRs than the ratio directly above them.
b7 = m.collect_dr_binding(merged, 200, m.resolve_since("2026-08-01 00:00:00"))
assert b7["window"]["prs_with_dr"] == 1, b7["window"]
assert (b7["window"]["unresolved_no_sha"],
        b7["window"]["unresolved_not_in_clone"]) == (0, 1), b7["window"]
win_lines = "\n".join(m._render_dr_binding(b7))
assert "1 unresolved (0 no merge sha, 1 not in this clone)" in win_lines, win_lines
assert "2 unresolved" not in win_lines, win_lines
assert "excluded from the ratio, not counted as misses" in win_lines, win_lines

# An unparsable --since resolves to *now* in git's approxidate, which would
# otherwise report an empty-and-therefore-clean window to a JSON consumer.
bad = m.collect_dr_binding(merged, 200, m.resolve_since("garbage-typo"))
assert bad["window"] is None, bad
assert bad["window_error"]["since"] == "garbage-typo", bad

# The lifetime row must not then print the "run with --since" hint: the reader
# just did that. The ⚠ itself lives at the top of the report (T25h), not here.
bad_lines = "\n".join(m._render_dr_binding(bad))
assert "window not applied — see the note at the top" in bad_lines, bad_lines
assert "run with --since" not in bad_lines, bad_lines
assert "⚠" not in bad_lines, bad_lines
PY
) 2>"$T25F_ERR"; then
  pass "T25f: collect_dr_binding buckets, windows, and excludes unresolved PRs"
else
  fail "T25f: collect_dr_binding mis-bucketed or mis-windowed the B1 join"
  # Print what actually broke. Swallowing this made an unset LANDED_OID or a
  # missing python3 indistinguishable from a real mis-bucketing.
  sed 's/^/      /' "$T25F_ERR"
fi

# ───────────────────────────────────────────────────────────
# T25g: dr_binding is wired into collect_github_stats (#180)
# ───────────────────────────────────────────────────────────
# Deleting the `"dr_binding": collect_dr_binding(...)` line left the whole
# suite green, because every other B1 test called the collector directly.
# Stubbing the gh boundary is what makes the wiring itself assertable.
T25G_ERR="$TMP/t25g.err"
if (cd "$JOIN" && python3 - <<PY
import importlib.util, pathlib
spec = importlib.util.spec_from_file_location('idd_lint', '$LINT')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

DR = "## Decision Record\n\n- **Root cause:** none."
def fake_gh(*args):
    if args[0] == "issue":
        return [{"number": 1, "body": "<!-- idd:normalized v1 -->"}]
    return [{"number": 9, "body": "Closes #9\n\n" + DR,
             "mergedAt": "2026-01-10T12:00:00Z",
             "mergeCommit": {"oid": "$LANDED_OID"}}]
m._gh_json = fake_gh

r = m.collect_github_stats(200, pathlib.Path("no-such-runs.jsonl"))
assert r is not None and "dr_binding" in r, r
assert r["dr_binding"]["dr_landed"] == 1, r["dr_binding"]
assert r["dr_binding"]["merge_commit_resolved"] == 1, r["dr_binding"]
PY
) 2>"$T25G_ERR"; then
  pass "T25g: collect_github_stats carries dr_binding into the report"
else
  fail "T25g: collect_github_stats dropped the dr_binding join"
  sed 's/^/      /' "$T25G_ERR"
fi

# ───────────────────────────────────────────────────────────
# T25h: an unresolvable --since degrades both sections (#180)
# ───────────────────────────────────────────────────────────
# `--since` feeds two consumers: the local git history and the PR-side B1 join.
# Validating it for the join alone left git's approxidate to read the same
# string as *now*, so the report showed "0 non-merge commits" — a window that
# WAS applied — directly above a warning saying the window was not applied.
# One resolution, one verdict: both sections fall back to lifetime, and the ⚠
# is printed once, at the top, where it also covers --no-github (which has no
# dr_binding row to carry it).
LIFETIME="$( (cd "$SINCE_REPO" && python3 "$LINT" stats --no-github --json) \
             | python3 -c "import json,sys; print(json.load(sys.stdin)['git']['commits'])" )"
BAD_SINCE="$( (cd "$SINCE_REPO" && python3 "$LINT" stats --no-github --since garbage-typo --json) \
             | python3 -c "import json,sys; print(json.load(sys.stdin)['git']['commits'])" )"
BAD_TEXT="$( cd "$SINCE_REPO" && python3 "$LINT" stats --no-github --since garbage-typo )"
BAD_EXIT=0
(cd "$SINCE_REPO" && python3 "$LINT" stats --no-github --since garbage-typo >/dev/null) || BAD_EXIT=$?
if [ "$BAD_SINCE" = "$LIFETIME" ] && [ "$LIFETIME" != "0" ] \
   && printf '%s\n' "$BAD_TEXT" | grep -qF "⚠ --since 'garbage-typo' did not parse as a date" \
   && printf '%s\n' "$BAD_TEXT" | grep -qF "window not applied — every section below is lifetime" \
   && [ "$BAD_EXIT" -eq 0 ]; then
  pass "T25h: unresolvable --since degrades to lifetime with one ⚠ (exit 0)"
else
  fail "T25h: unresolvable --since gave $BAD_SINCE commits (lifetime $LIFETIME), exit $BAD_EXIT"
  printf '%s\n' "$BAD_TEXT" | sed 's/^/      /'
fi

# stats degrades gracefully outside a git repo
mkdir -p "$TMP/plain"
if (cd "$TMP/plain" && python3 "$LINT" stats --no-github 2>&1 | grep -q "not a git repository"); then
  pass "T26: stats degrades gracefully outside a git repo"
else
  fail "T26: stats degrades gracefully outside a git repo"
fi

# ───────────────────────────────────────────────────────────
# T27: hierarchy marker Part of #N is reported (spec §2.1)
# ───────────────────────────────────────────────────────────
printf '%s\n\nPart of #7\n' "$(cat "$TMP/issue-good.md")" > "$TMP/issue-child.md"
if python3 "$LINT" issue "$TMP/issue-child.md" 2>&1 | grep -q "Part of #7"; then
  pass "T27: 'Part of #N' hierarchy marker reported (§2.1)"
else
  fail "T27: 'Part of #N' hierarchy marker reported (§2.1)"
fi

# ───────────────────────────────────────────────────────────
# T27b: provenance marker Discovered in #N is reported as info (spec §2.2)
# ───────────────────────────────────────────────────────────
printf '%s\n\ndiscovered in #9\n' "$(cat "$TMP/issue-good.md")" > "$TMP/issue-found.md"
found_rc=0
found_out="$(python3 "$LINT" issue "$TMP/issue-found.md" 2>&1)" || found_rc=$?
if [ "$found_rc" -eq 0 ] && grep -qF '○ [I11] provenance marker: Discovered in #9 (§2.2)' <<<"$found_out"; then
  pass "T27b: 'Discovered in #N' is an info finding and the issue still passes (§2.2)"
else
  fail "T27b: 'Discovered in #N' not reported as I11, or it failed the issue (exit $found_rc)"
fi
printf '%s\n\nDiscovered in acme/lib#9\n' "$(cat "$TMP/issue-good.md")" > "$TMP/issue-found-elsewhere.md"
# Capture each report first, then match it: under pipefail a `… | grep -q`
# that matches can still come back false when the writer takes SIGPIPE, and
# here a false pipeline reads as "no I11" — the failure this check exists for.
good_rc=0
good_out="$(python3 "$LINT" issue "$TMP/issue-good.md" 2>&1)" || good_rc=$?
elsewhere_rc=0
elsewhere_out="$(python3 "$LINT" issue "$TMP/issue-found-elsewhere.md" 2>&1)" || elsewhere_rc=$?
if [ "$good_rc" -eq 0 ] && [ "$elsewhere_rc" -eq 0 ] && ! grep -qF '[I11]' <<<"$good_out" && ! grep -qF '[I11]' <<<"$elsewhere_out"; then
  pass "T27b: no marker, or a cross-repo one, reports no provenance finding and still exits 0"
else
  fail "T27b: I11 reported with no local 'Discovered in #N' marker, or the negative case did not exit 0"
fi

# Clause-aware marker grammar: on a mixed line each marker owns only the
# numbers before the next marker, in either order; slash runs stay one run.
printf '%s\n\nDepends on #12; Discovered in #34\n' "$(cat "$TMP/issue-good.md")" > "$TMP/issue-mixed-dep-first.md"
printf '%s\n\nDiscovered in #34; Depends on #12\n' "$(cat "$TMP/issue-good.md")" > "$TMP/issue-mixed-dep-second.md"
for file in "$TMP/issue-mixed-dep-first.md" "$TMP/issue-mixed-dep-second.md"; do
  mixed_rc=0
  mixed_out="$(python3 "$LINT" issue "$file" 2>&1)" || mixed_rc=$?
  if [ "$mixed_rc" -eq 0 ] && grep -qF '[I08] dependency markers found: #12 (§2)' <<<"$mixed_out" \
    && grep -qF '[I11] provenance marker: Discovered in #34 (§2.2)' <<<"$mixed_out"; then
    pass "T27c: $(basename "$file") assigns each mixed-clause number to its own marker"
  else
    fail "T27c: $(basename "$file") mixed clauses misread (exit $mixed_rc)"
  fi
done
printf '%s\n\nDepends on #7/#8\n' "$(cat "$TMP/issue-good.md")" > "$TMP/issue-slash.md"
slash_rc=0
slash_out="$(python3 "$LINT" issue "$TMP/issue-slash.md" 2>&1)" || slash_rc=$?
if [ "$slash_rc" -eq 0 ] && grep -qF '[I08] dependency markers found: #7, #8 (§2)' <<<"$slash_out"; then
  pass "T27c: a slash run reports every local dependency"
else
  fail "T27c: a slash run did not report #7 and #8 (exit $slash_rc)"
fi
printf '%s\n\nBlocked by acme/lib#15,#7\n' "$(cat "$TMP/issue-good.md")" > "$TMP/issue-crossrepo.md"
cross_rc=0
cross_out="$(python3 "$LINT" issue "$TMP/issue-crossrepo.md" 2>&1)" || cross_rc=$?
if [ "$cross_rc" -eq 0 ] && grep -qF '[I08] dependency markers found: #7 (§2)' <<<"$cross_out" \
  && ! grep -qF '#15' <<<"$cross_out"; then
  pass "T27c: a cross-repo reference is excluded without hiding its local neighbour"
else
  fail "T27c: cross-repo exclusion misread (exit $cross_rc)"
fi

# ───────────────────────────────────────────────────────────
# T21: the repo's own sample issue passes L1 (docs/sample-normalized-issue.md)
# ───────────────────────────────────────────────────────────
# Strip the doc's explanatory header (everything before the marker line).
awk '/<!-- idd:normalized/{found=1} found' "$REPO_ROOT/docs/sample-normalized-issue.md" > "$TMP/sample.md"
expect 0 "T21: docs/sample-normalized-issue.md body passes L1" issue "$TMP/sample.md"

# ───────────────────────────────────────────────────────────
# T29: optional Constraints section (spec 1.2, issue #557) — accepted after the
# criteria; the v1 bodies above, which lack it, keep passing (T1, T5, T21).
# ───────────────────────────────────────────────────────────
sed 's/^## Metadata$/## Constraints\
\
- **Invariant:** Desktop login behavior does not change\
\
## Metadata/' "$TMP/issue-good.md" > "$TMP/issue-constraints.md"
expect 0 "T29: issue with a Constraints section passes" issue "$TMP/issue-constraints.md"
if python3 "$LINT" issue "$TMP/issue-constraints.md" | grep -qF "[I10] constraints present (1 item)"; then
  pass "T29b: Constraints section reported (I10)"
else
  fail "T29b: Constraints section reported (I10)"
fi

# ───────────────────────────────────────────────────────────
# T31: Produced by provenance line (issue #567). The line is read from the
# authored PR Body Template and its slots filled, so the lint, the template
# and the trailer check all test the line that ships.
# ───────────────────────────────────────────────────────────
RT="$REPO_ROOT/src/skills/issue-resolver/references/report-templates.md"
PRODUCED="$(grep -m1 '^- \*\*Produced by:\*\*' "$RT" || true)"
PRODUCED="$(printf '%s' "$PRODUCED" | sed -e 's/{[^}]*}/claude-x/' -e 's/{[^}]*}/high/' \
  -e 's/{[^}]*}/0.21.1/' -e 's/{[^}]*}/unknown/')"
for rt in "$RT" "$REPO_ROOT/skills/issue-resolver/references/report-templates.md"; do
  rel="${rt#"$REPO_ROOT"/}"
  if sed -n '/^## Decision Record$/,/^Analyzed at:/p' "$rt" | grep -q '^- \*\*Produced by:\*\* model {'; then
    pass "T31a: $rel puts the Produced by bullet in the Decision Record"
  else
    fail "T31a: $rel puts the Produced by bullet in the Decision Record"
  fi
  if grep '^<!-- idd:qa v1' "$rt" | grep -q 'Produced\|model='; then
    fail "T31b: $rel QA marker carries provenance"
  else
    pass "T31b: $rel QA marker carries no provenance"
  fi
done

awk -v l="$PRODUCED" '{print} /^- \*\*Reproduction:/{print l}' "$TMP/pr-good.md" > "$TMP/pr-produced.md"
sed 's/locally modified unknown/locally modified no/' "$TMP/pr-produced.md" > "$TMP/pr-produced-bad.md"
r="$(python3 "$LINT" pr "$TMP/pr-produced.md" --title "fix(auth): resolve mobile redirect loop (#42)" 2>&1; echo "|$?")"
case "$r" in *"✓ [P07]"*"|0") pass "T31c: filled template line passes P07" ;;
  *) fail "T31c: filled template line passes P07"; judged "$r" ;; esac
for f in pr-good pr-produced-bad; do
  r="$(python3 "$LINT" pr "$TMP/$f.md" --title "fix(auth): resolve mobile redirect loop (#42)" 2>&1; echo "|$?")"
  case "$r" in *"⚠ [P07]"*"Errors: 0"*"|0") pass "T31d: $f warns (P07) without failing" ;;
    *) fail "T31d: $f warns (P07) without failing"; judged "$r" ;; esac
done

# AC2: the line, as the last paragraph of a commit message, is never a trailer.
# The control proves the detector sees a real trailer in the same position.
TR="$TMP/trailers"
mkdir -p "$TR"
trailers_of() {
  git -C "$TR" commit -q --allow-empty -m "feat(core): x (#1)" -m "Closes #1" -m "$1"
  git -C "$TR" log -1 --format='%(trailers:only)'
  git -C "$TR" log -1 --format=%B | git -C "$TR" interpret-trailers --parse
}
git -C "$TR" init -q && git -C "$TR" config user.email t@t && git -C "$TR" config user.name t \
  && git -C "$TR" config commit.gpgsign false && git -C "$TR" config core.hooksPath /dev/null
if [ -n "$PRODUCED" ] && [ -z "$(trailers_of "$PRODUCED" | tr -d '[:space:]')" ] \
  && [ -n "$(trailers_of "Produced-by: claude-x" | tr -d '[:space:]')" ]; then
  pass "T31e: the Produced by line is never parsed as a commit trailer"
else
  fail "T31e: the Produced by line is never parsed as a commit trailer"
fi

# ───────────────────────────────────────────────────────────
# T32: Verification line (issue #667). Like T31, the line is read from the
# authored PR Body Template and its slots filled, so every check below tests
# the line that ships.
# ───────────────────────────────────────────────────────────
# shellcheck source=lib/anchors.bash
. "$REPO_ROOT/tests/lib/anchors.bash"
VLINE_RE='^- \*\*Verification:\*\* tests {tests} · recipe {recipe} · criteria {criteria} · review {review}$'
for rt in "$RT" "$REPO_ROOT/skills/issue-resolver/references/report-templates.md"; do
  rel="${rt#"$REPO_ROOT"/}"
  in_results="$(sed -n '/^## Test Results$/,/^## Acceptance Criteria Verification$/p' "$rt" | grep -c "$VLINE_RE" || true)"
  v_at="$(grep -n "$VLINE_RE" "$rt" | head -1 | cut -d: -f1 || true)"
  qa_at="$(grep -n '^<!-- idd:qa v1' "$rt" | head -1 | cut -d: -f1 || true)"
  if [ "$in_results" = "1" ] && [ "$(grep -c '^- \*\*Verification:\*\*' "$rt")" = "1" ] \
    && [ -n "$v_at" ] && [ -n "$qa_at" ] && [ "$v_at" -lt "$qa_at" ]; then
    pass "T32a: $rel writes one four-part Verification line in Test Results, above the QA marker"
  else
    fail "T32a: $rel writes one four-part Verification line in Test Results, above the QA marker"
  fi
  region="$(anchor_region "$rt" rt-verification-line || true)"
  missing=""
  for part in tests recipe criteria review; do
    printf '%s\n' "$region" | grep -E "^\| $part \|" | grep -qF '`none`' || missing="$missing $part"
  done
  if [ -n "$region" ] && [ -z "$missing" ]; then
    pass "T32b: $rel fill rules give every part a 'none' value"
  else
    fail "T32b: $rel fill rules give every part a 'none' value (missing:${missing:- region})"
  fi
done

VTPL="$(grep -m1 '^- \*\*Verification:\*\*' "$RT" || true)"
fill_verification() {  # tests recipe criteria review
  printf '%s' "$VTPL" | sed -e "s/{tests}/$1/" -e "s|{recipe}|$2|" -e "s/{criteria}/$3/" -e "s/{review}/$4/"
}
VCLEAN="$(fill_verification '12@9f2c1ab' 'pass 2/2' '2 pass, 0 unverified, 0 fail' 'clean (1 cycles)')"
VNONE="$(fill_verification none none none none)"
add_results() {  # file verification-line... — a Test Results section before the AC table
  local f="$1"; shift
  # The lines go through ENVIRON, not -v: BSD awk rejects a newline in a -v value.
  lines="$(printf '%s\n' "$@")" awk '
    /^## Acceptance Criteria Verification$/ { print "## Test Results\n"; print ENVIRON["lines"]; print "- QA cycles: 1\n" }
    { print }' "$TMP/pr-good.md" > "$TMP/$f.md"
}
add_results pr-verif-clean "$VCLEAN"
add_results pr-verif-none "$VNONE"
add_results pr-verif-dup "$VCLEAN" "$VNONE"
add_results pr-verif-bad "$(printf '%s' "$VCLEAN" | sed 's/ · review .*$//')"
lint_r() { python3 "$LINT" pr "$TMP/$1.md" --title "fix(auth): resolve mobile redirect loop (#42)" 2>&1; echo "|$?"; }
for f in pr-verif-clean pr-verif-none; do
  r="$(lint_r "$f")"
  case "$r" in *"✓ [P08]"*"|0") pass "T32c: $f passes P08" ;;
    *) fail "T32c: $f passes P08"; judged "$r" ;; esac
done
for pair in "pr-good:no '" "pr-verif-dup:appears 2 times" "pr-verif-bad:malformed"; do
  f="${pair%%:*}" why="${pair#*:}"
  r="$(lint_r "$f")"
  case "$r" in *"⚠ [P08] "*"$why"*"Errors: 0"*"|0") pass "T32d: $f warns (P08: $why) without failing" ;;
    *) fail "T32d: $f warns (P08: $why) without failing"; judged "$r" ;; esac
done

# Trailer safety: with the QA marker dropped, Test Results can sit at the end
# of a message; neither the line alone nor its section is ever a trailer. The
# control shows the same words without the bullet are one.
if [ -n "$VTPL" ] && [ -z "$(trailers_of "$VNONE" | tr -d '[:space:]')" ] \
  && [ -z "$(trailers_of "$(printf '%s\n- Unit tests: 3 passed\n- QA cycles: 1' "$VNONE")" | tr -d '[:space:]')" ] \
  && [ -n "$(trailers_of "Verification: tests none" | tr -d '[:space:]')" ]; then
  pass "T32e: the Verification line is never parsed as a commit trailer"
else
  fail "T32e: the Verification line is never parsed as a commit trailer"
fi

# AC3: the line survives a squash merge that takes the PR body as the commit
# body (what `gh pr merge --squash --body-file` does), and git log finds it.
SQ="$TMP/squash"
mkdir -p "$SQ"
git -C "$SQ" init -q -b main && git -C "$SQ" config user.email t@t && git -C "$SQ" config user.name t \
  && git -C "$SQ" config commit.gpgsign false && git -C "$SQ" config core.hooksPath /dev/null
git -C "$SQ" commit -q --allow-empty -m "chore: init"
git -C "$SQ" checkout -q -b fix/42-mobile-auth
echo fix > "$SQ/auth.txt" && git -C "$SQ" add auth.txt && git -C "$SQ" commit -q -m "fix(auth): resolve mobile redirect loop (#42)"
git -C "$SQ" checkout -q main
{ printf 'fix(auth): resolve mobile redirect loop (#42)\n\n'; cat "$TMP/pr-verif-none.md"; } > "$TMP/squash-body.txt"
git -C "$SQ" merge -q --squash fix/42-mobile-auth >/dev/null && git -C "$SQ" commit -q -F "$TMP/squash-body.txt"
head_sha="$(git -C "$SQ" rev-parse HEAD)"
if [ -n "$VTPL" ] && [ "$(git -C "$SQ" log --format=%H --grep "Verification:")" = "$head_sha" ] \
  && [ "$(git -C "$SQ" log --format=%H --grep "review none")" = "$head_sha" ] \
  && [ -z "$(git -C "$SQ" log --format=%H --grep "review none" fix/42-mobile-auth)" ]; then
  pass "T32f: git log --grep finds the Verification line on the squash merge commit"
else
  fail "T32f: git log --grep finds the Verification line on the squash merge commit"
fi

# ───────────────────────────────────────────────────────────
# T33: which review rules fired — pruning candidates (#670)
# ───────────────────────────────────────────────────────────
# A row with `rules_hit` is a reviewed run, `[]` included; a row without it is
# not in the denominator. Zero-hit IDs are the practice-pack rules beside the
# script with no hit; a hit ID no pack defines is listed apart.
RH="$TMP/rule-hits"
mkdir -p "$RH/.idd"
git -C "$RH" init -q
git -C "$RH" -c user.email=t@t -c user.name=t commit -q --allow-empty -m "chore: init"
printf '%s\n' \
  '{"ts":"2026-07-09T00:00:00Z","issue":1,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":1}' \
  '{"ts":"2026-07-09T00:01:00Z","issue":2,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":2,"rules_hit":[]}' \
  '{"ts":"2026-07-09T00:02:00Z","issue":3,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":3,"rules_hit":["T1","C2"]}' \
  '{"ts":"2026-07-09T00:03:00Z","issue":4,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":4,"rules_hit":["T1","ZZ9"]}' \
  '{"ts":"2026-07-09T00:04:00Z","issue":5,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":5,"rules_hit":"T1"}' \
  > "$RH/.idd/runs.jsonl"
KNOWN="$(grep -hoE '^- \*\*[A-Z]+[0-9]+ ' "$REPO_ROOT"/src/shared/references/practice-*.md | sed -E 's/^- \*\*//; s/ $//' | sort)"
RH_OUT="$(cd "$RH" && python3 "$LINT" stats --no-github 2>&1)" && RH_EXIT=0 || RH_EXIT=$?
if [ "$RH_EXIT" -eq 0 ] \
   && printf '%s' "$RH_OUT" | grep -qE '^  Rule hits — 3 reviewed runs$' \
   && printf '%s' "$RH_OUT" | grep -qE '^ +hits +C2 1 · T1 2 · ZZ9 1$' \
   && printf '%s' "$RH_OUT" | grep -qE '^ +outside packs +ZZ9$'; then
  pass "T33a: stats counts reviewed runs, hits per rule and IDs outside the packs"
else
  fail "T33a: Rule hits section missing or wrong (exit $RH_EXIT)"
fi
if (cd "$RH" && python3 "$LINT" stats --no-github --json) | KNOWN="$KNOWN" python3 -c "
import json, os, sys
d = json.load(sys.stdin)
rh = d['rule_hits']
known = set(os.environ['KNOWN'].split())
assert len(known) >= 40 and {'T1', 'C2'} <= known, sorted(known)
assert rh['reviewed'] == 3, rh
assert rh['hits'] == {'C2': 1, 'T1': 2, 'ZZ9': 1}, rh['hits']
assert set(rh['zero_hit']) == known - {'T1', 'C2'}, rh['zero_hit']
assert rh['unknown'] == ['ZZ9'], rh['unknown']
assert 'rule_hits' not in d['runs'], 'rule_hits must stay out of runs'
" 2>/dev/null; then
  pass "T33b: stats --json rule_hits: zero-hit IDs are every pack rule with no hit"
else
  fail "T33b: stats --json rule_hits aggregate is wrong"
fi
mkdir -p "$TMP/lone/scripts" && cp "$LINT" "$TMP/lone/scripts/idd-lint.py"
LONE_OUT="$(cd "$RH" && python3 "$TMP/lone/scripts/idd-lint.py" stats --no-github 2>&1)" || true
LONE_JSON="$(cd "$RH" && python3 "$TMP/lone/scripts/idd-lint.py" stats --no-github --json 2>/dev/null)" || true
if printf '%s' "$LONE_OUT" | grep -qF 'zero hits — skipped: no practice pack found' \
   && printf '%s' "$LONE_JSON" | python3 -c "
import json, sys
rh = json.load(sys.stdin)['rule_hits']
assert rh['zero_hit'] is None and rh['unknown'] == [] and rh['reviewed'] == 3, rh
" 2>/dev/null; then
  pass "T33c: with no practice pack beside the script the zero-hit list is skipped"
else
  fail "T33c: a lone idd-lint.py must skip the zero-hit list"
fi
head -1 "$RH/.idd/runs.jsonl" > "$RH/.idd/runs.jsonl.old" && mv "$RH/.idd/runs.jsonl.old" "$RH/.idd/runs.jsonl"
if (cd "$RH" && python3 "$LINT" stats --no-github 2>&1) | grep -qF 'rule hits — skipped: no run-log row records rules_hit'; then
  pass "T33d: a log with no rules_hit row reports the section skipped"
else
  fail "T33d: a log with no rules_hit row must skip the Rule hits section"
fi

# ── T34–T35: one reading shared with the scripts (gi-deps, gi-runlog) ──
if python3 - "$LINT" "$REPO_ROOT/src/shared/scripts/gi-deps.py" <<'PY'
import importlib.util, sys, time
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
lint, deps = load("idd_lint", sys.argv[1]), load("gi_deps", sys.argv[2])
def i08(body):
    found = lint._check_issue_dependencies(lint.IssueLintContext(body))
    return found[0].message if found else ""
long_ref = "9" * 5000
bodies = ["Depends on #7/#8", "Blocked by acme/lib#15,#7", "Depends  on #007 and #" + long_ref,
          "depends on x/y#3 #4", "no marker #5"]
for body in bodies:
    refs = deps.dependency_refs(body)
    want = f"dependency markers found: {', '.join('#' + r for r in refs)} (§2)" if refs else ""
    assert i08(body) == want, (body[:40], i08(body)[:80], want[:80])
start = time.monotonic()
i08("Depends on " + "a" * 20000 + "/" + "b" * 20000)
assert time.monotonic() - start < 2, "I08 parse is not linear"
PY
then
  pass "T34: I08 reports the dependency refs gi-deps.py parses (glued /#M, long numbers, linear)"
else
  fail "T34: I08 drifted from gi-deps.py's dependency parsing"
fi
SEG="$TMP/segments/.idd"
mkdir -p "$SEG"
printf '{"issue": 0}\n' > "$SEG/runs-20260101T000000Z.jsonl"
for n in 1 2 3 4 5 6 7 8 9 10; do
  printf '{"issue": %s}\n' "$n" > "$SEG/runs-20260101T000000Z-$n.jsonl"
done
printf '{"issue": 11, "note": "a\342\200\250b"}\n' > "$SEG/runs.jsonl"
if python3 - "$LINT" "$SEG/runs.jsonl" <<'PY'
import importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("idd_lint", sys.argv[1])
lint = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lint)
rows = lint.load_run_rows(Path(sys.argv[2]))
assert [r["issue"] for r in rows] == list(range(1, 12)), [r["issue"] for r in rows]
PY
then
  pass "T35: run-log rows follow gi-runlog's segment order (stamp, then -N) and split on \\n only"
else
  fail "T35: run-log segments mis-ordered, or a U+2028 inside a record split it"
fi

# ───────────────────────────────────────────────────────────
# Summary
# ───────────────────────────────────────────────────────────
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"
echo "  Passed: $PASS"
echo "  Failed: $FAIL"

if [ "$FAIL" -gt 0 ]; then
  echo "  ✗ idd-lint conformance tests failed"
  exit 1
fi

echo "  ✓ idd-lint validates SPEC.md conformance from plain data"
exit 0
