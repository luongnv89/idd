#!/usr/bin/env bash
# test-runs-jsonl.sh — Validate the .idd/runs.jsonl run-log + idd-doctor
# run-log summary documentation (issue #141 / weakness W3).
#
# This is a documentation/contract test in the same style as
# tests/test-projects-sync.sh: it asserts that the run-log behavior is
# specified in the canonical schema doc, wired into the two writer skills, and
# summarized by /idd-doctor — in both the authored src/ sources and the
# generated skills/ install surface.
#
# Usage: bash tests/test-runs-jsonl.sh
# Returns: exit 0 if all tests pass, exit 1 on first failure summary.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
. "$REPO_ROOT/tests/lib/spec.bash"  # spec_concat — the split auto-pilot spawn prompts read as one file (#611)
PASS=0
FAIL=0

pass() {
  echo "  ✓ $1"
  PASS=$((PASS + 1))
}

fail() {
  echo "  ✗ $1"
  FAIL=$((FAIL + 1))
}

# grep helper: assert a pattern (fixed string) exists in a file.
has() {
  # $1 = file, $2 = pattern, $3 = label
  # -e guards patterns that begin with '-' (e.g. flag names like --no-run-log)
  # from being parsed as grep options.
  if grep -qiF -e "$2" "$1" 2>/dev/null; then
    pass "$3"
  else
    fail "$3 (missing: '$2' in ${1#$REPO_ROOT/})"
  fi
}

# Like has(), but searches a skill's SKILL.source.md AND its references/ tree.
# Run-log prose may live in either the main prompt or an extracted reference
# (progressive disclosure), so contract phrases are asserted across the bundle.
has_skill() {
  # $1 = skill dir, $2 = pattern, $3 = label
  if grep -rqiF -e "$2" "$1/SKILL.source.md" "$1/references" 2>/dev/null; then
    pass "$3"
  else
    fail "$3 (missing: '$2' in ${1#$REPO_ROOT/} bundle)"
  fi
}

echo "◆ Run-log (.idd/runs.jsonl) Tests"
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"

CONFIG="$REPO_ROOT/docs/config-schema.md"
# Issue #249: the runs.jsonl schema now has its own runtime doc so a skill that
# only appends a telemetry line never reads the full configuration schema.
RUNLOG="$REPO_ROOT/docs/run-log-schema.md"
# The skill is split across its SKILL body and per-step references; assert on
# the package in reading order (tests/lib/flat.bash).
. "$(cd "$(dirname "$0")" && pwd)/lib/flat.bash"
RESOLVER="$(skill_flat "$(dirname "$REPO_ROOT/src/skills/issue-resolver/SKILL.source.md")")"
AUTOPILOT="$REPO_ROOT/src/skills/auto-pilot/SKILL.source.md"
AUTOPILOT_DIR="$REPO_ROOT/src/skills/auto-pilot"
DOCTOR="$REPO_ROOT/src/internal-skills/idd-doctor/SKILL.source.md"
DOCTOR_RUNLOG="$REPO_ROOT/src/internal-skills/idd-doctor/references/run-log-summary.md"

# --- T1: canonical schema in run-log-schema.md -------------------------------
has "$RUNLOG" ".idd/runs.jsonl" "T1: run-log-schema documents .idd/runs.jsonl"
has "$RUNLOG" "append-only" "T1: run-log-schema documents append-only nature"
has "$RUNLOG" "non-fatal" "T1: run-log-schema documents non-fatal write"
for field in "skipped_reason" "qa_cycles" "ceiling" "breach_reason" "duration_s" "complexity" "outcome"; do
  has "$RUNLOG" "$field" "T1: run-log-schema documents field '$field'"
done
# minimum required fields called out
for required in "ts" "issue" "mode" "outcome"; do
  has "$RUNLOG" "\`$required\`" "T1: run-log-schema lists required field '$required'"
done
# an example jsonl line is present
if grep -q '"skill":"issue-resolver"' "$RUNLOG" 2>/dev/null; then
  pass "T1: run-log-schema includes an example runs.jsonl line"
else
  fail "T1: run-log-schema missing example runs.jsonl line"
fi

# --- T2: issue-resolver writes one line per run -----------------------------
has "$RESOLVER" "runs.jsonl" "T2: issue-resolver source references runs.jsonl"
has "$RESOLVER" "one JSON line" "T2: issue-resolver appends one JSON line"
has "$RESOLVER" "already_resolved" "T2: issue-resolver logs already_resolved outcome"
has "$RESOLVER" "non-fatal" "T2: issue-resolver documents non-fatal write"
if grep -qi "mkdir -p .idd" "$RESOLVER" 2>/dev/null; then
  pass "T2: issue-resolver creates .idd dir before append"
else
  fail "T2: issue-resolver missing mkdir -p .idd"
fi

# --- T3: auto-pilot writes one line per processed issue incl. skips ---------
has "$AUTOPILOT" "runs.jsonl" "T3: auto-pilot source references runs.jsonl"
has "$AUTOPILOT" "every processed issue including skips" "T3: auto-pilot logs skipped issues too"
has "$REPO_ROOT/src/skills/auto-pilot/references/run-log.md" "skipped_reason" "T3: auto-pilot records skipped_reason on skips"
has "$REPO_ROOT/src/skills/auto-pilot/references/run-log.md" "non-fatal" "T3: auto-pilot documents non-fatal write"

# --- T4: idd-doctor run-log summary -----------------------------------------
has "$DOCTOR" "Run-log summary" "T4: idd-doctor has a Run-log summary section"
has "$DOCTOR" "non-gating" "T4: idd-doctor summary is informational/non-gating"
has "$DOCTOR" "runs.jsonl" "T4: idd-doctor reads runs.jsonl"
has "$DOCTOR_RUNLOG" "Resolve rate" "T4: idd-doctor reports resolve rate"
has "$DOCTOR_RUNLOG" "Median QA cycles" "T4: idd-doctor reports median QA cycles"
has "$DOCTOR_RUNLOG" "skip reason" "T4: idd-doctor reports common skip reasons"
has "$DOCTOR" "no runs recorded yet" "T4: idd-doctor degrades gracefully when file absent"
# read-only guarantee still asserted near the summary
has "$DOCTOR" "read-only" "T4: idd-doctor summary preserves read-only guarantee"

# --- T6: single-writer under auto-pilot (issue #156 — double-write fix) ------
# Under /auto-pilot the resolver runs as a subagent in --auto mode. Without a
# suppression contract, BOTH the resolver and auto-pilot append to runs.jsonl —
# two lines per processed issue, corrupting idd-doctor's resolve-rate and
# median-QA metrics (which count over all lines). The fix: auto-pilot passes a
# dedicated --no-run-log flag (independent of --auto, so standalone
# `/issue-resolver N --auto` still logs); the suppressed resolver returns its
# telemetry instead, and auto-pilot writes the single enriched line.
SUBAGENT="$(spec_concat "$REPO_ROOT/src/skills/auto-pilot/references/spawning.md")"

# Resolver documents the suppression flag and that it returns (not appends)
# telemetry when suppressed.
has "$RESOLVER" "--no-run-log" "T6: resolver documents the --no-run-log suppression flag"
has "$RESOLVER" "single writer" "T6: resolver explains the single-writer-under-auto-pilot rule"
# The flag must NOT be gated on --auto / IDD_AUTO_MODE — standalone --auto logs.
has "$RESOLVER" "standalone" "T6: resolver clarifies standalone --auto still logs (flag != --auto)"

# Auto-pilot passes --no-run-log to the (single-issue) resolver subagent and
# expects telemetry back so it can write the one enriched line.
has "$SUBAGENT" "--no-run-log" "T6: auto-pilot subagent prompt passes --no-run-log to the resolver"
has "$SUBAGENT" "complexity" "T6: auto-pilot subagent prompt collects complexity for the enriched line"
has "$SUBAGENT" "duration_s" "T6: auto-pilot subagent prompt collects duration_s for the enriched line"

# Auto-pilot SKILL documents that it is the single writer and enriches its line.
has "$REPO_ROOT/src/skills/auto-pilot/references/run-log.md" "--no-run-log" "T6: auto-pilot documents suppressing the resolver via --no-run-log"
has_skill "$AUTOPILOT_DIR" "single line" "T6: auto-pilot documents writing the single enriched line per issue"
has "$AUTOPILOT_DIR/references/run-log.md" "Parallel resolver lanes" \
  "T6 (#260): run-log contract has a parallel-lane section"
has "$AUTOPILOT_DIR/references/run-log.md" "worker never appends on failure or success" \
  "T6 (#260): parallel resolver workers never append"
has "$AUTOPILOT_DIR/references/run-log.md" "serialized drain" \
  "T6 (#260): parallel lane records append only in the serialized drain"

# --no-run-log now applies to BOTH the single-issue Resolver Subagent AND the Batch
# Resolver Subagent (#158 made auto-pilot the single writer on the batch path too).
# So it must appear exactly TWICE in the subagent prompts — one per resolver.
# (Was exactly 1 before #158; the #156 tripwire here intentionally flipped.)
if [ "$(grep -ciF -e '--no-run-log' "$SUBAGENT")" -eq 2 ]; then
  pass "T6: --no-run-log appears twice — single-issue AND batch resolver both suppressed"
else
  fail "T6: --no-run-log should appear exactly twice (single-issue + batch resolver)"
fi

# run-log-schema documents the single-writer / suppression convention.
has "$RUNLOG" "--no-run-log" "T6: run-log-schema documents the --no-run-log suppression convention"
has "$RUNLOG" "single writer" "T6: run-log-schema documents the single-writer rule under auto-pilot"
# The configuration schema must hand off to it rather than re-document it — the
# point of the split is that appending a line costs no config-schema read.
has "$CONFIG" "run-log-schema.md" "T6: config-schema points at the run-log schema doc"

# --- T7: batch-resolver run-log fan-out (issue #158) ------------------------
# A batch resolves N issues in ONE PR. The single-writer contract is one line per
# PROCESSED (attempted) issue, not per PR — so auto-pilot must fan the batch's one
# result into N lines. This is unverifiable instruction prose, so pin the contract
# concretely: per-attempted-issue count, failed-batch coverage, telemetry attributed
# once. The authoritative spec lives in explicit-list-mode.md (batching only happens
# in explicit-list mode); config-schema mirrors the convention; the Batch Resolver
# prompt carries --no-run-log + returns the telemetry.
EXPLICIT="$REPO_ROOT/src/skills/auto-pilot/references/explicit-list-mode.md"

# (a) The Batch Resolver prompt is suppressed AND located in the batch section.
#     Assert --no-run-log lives specifically inside the Batch Resolver Subagent
#     section (not just somewhere in the file) so the count check above can't pass
#     on the single-issue occurrence alone.
#     Capture the section first, then match it — never `awk … | grep -q`. The
#     range expression above kept awk reading to EOF, so `grep -q` exiting on the
#     first match left awk writing into a closed pipe: under `set -o pipefail`
#     that SIGPIPE failed the assertion on a match that had *succeeded*. The
#     window scales with the tail after the section, so issue #258 lengthening
#     subagent-prompts.md turned it from latent into an intermittent CI failure.
#     Bounding awk with `{exit}` and feeding grep a here-string removes both the
#     unbounded read and the pipe.
batch_block="$(awk '/^## Batch Resolver Subagent/{f=1; next} f && /^## Template Variables/{exit} f' "$SUBAGENT")"
if grep -qiF -e '--no-run-log' <<< "$batch_block"; then
  pass "T7: Batch Resolver prompt passes --no-run-log (suppressed like single-issue)"
else
  fail "T7: Batch Resolver prompt missing --no-run-log in its section"
fi
# Batch Resolver returns the telemetry auto-pilot needs to enrich the lines.
has "$SUBAGENT" "complexity" "T7: Batch Resolver returns complexity for the fanned-out lines"
has "$SUBAGENT" "duration_s" "T7: Batch Resolver returns duration_s (attributed once)"

# (b) Per-attempted-issue contract: one line per ATTEMPTED issue, keyed on the
#     attempted set — NOT issues_resolved (success-only).
has "$EXPLICIT" "one line per attempted issue" "T7: spec writes one line per attempted issue"
has "$EXPLICIT" "attempted set" "T7: spec keys the fan-out on the attempted set"
has "$EXPLICIT" "Run-log fan-out for the batch" "T7: explicit-list-mode has the fan-out section"

# (c) Per-issue outcome derives from issues_resolved (success vs failed).
has "$EXPLICIT" "issues_resolved" "T7: per-issue outcome derives from issues_resolved"

# (d) Failed/partial batch coverage: no inverse under-count, no re-resolve
#     double-count. The unresolved issues are re-resolved individually and logged
#     there — not double-logged as a batch 'failed' line.
has "$EXPLICIT" "double-count this invariant forbids" "T7: spec guards the re-resolve double-count"
has "$EXPLICIT" "individual" "T7: failed/partial batch issues re-resolved (and logged) individually"
has "$RUNLOG"   "no inverse under-count" "T7: run-log-schema documents no inverse under-count"
# (d.0) Discriminates the batch-TIME write rule: an unresolved attempted issue is
#       NEVER written a 'failed' line at batch time (it is re-queued and logged at
#       its retry). Without this, prose that says "iterate the attempted set, absent
#       -> failed" at batch time would reintroduce the exact per-issue double-count
#       this fix removes — and the looser greps above would still pass.
has "$EXPLICIT" "ever written a \`failed\` line at batch time" "T7: spec forbids a 'failed' batch-time line for unresolved issues"
has "$RUNLOG"   "No \`failed\` line is written at batch" "T7: run-log-schema forbids a 'failed' batch-time line"
# (d.1) The spawn-position (primary) unresolved issue MUST be re-queued, else it is
#       dropped (zero lines) — the inverse under-count criterion 5 forbids. This is
#       the subtle hole: the primary's optimized_order slot is already consumed.
has "$EXPLICIT" "re-queue the primary too" "T7: full-failure path re-queues the primary too"
has "$EXPLICIT" "Re-queuing the primary is" "T7: fan-out spec mandates re-queuing the primary"
has "$RUNLOG"   "including the batch's primary" "T7: run-log-schema mandates re-queuing the primary"
# (d.2) An in-batch 'already resolved in batch' skip writes NO run-log line (the
#       member was already logged at batch time) — else the resolved members get two
#       lines. The one exception to 'log every processed issue including skips'.
has "$EXPLICIT" "writes no run-log line" "T7: in-batch skip writes no run-log line (no double-count)"
has "$RUNLOG"   "writes no run-log line" "T7: run-log-schema notes the in-batch skip writes no line"

# (e) Scalar telemetry attributed ONCE (primary line), shared fields on every line.
has "$EXPLICIT" "one line only" "T7: qa_cycles/duration_s attributed to one line only"
has "$SUBAGENT" "primary issue's run-log line only" "T7: subagent prompt notes once-only attribution"

# (f) The auto-pilot SKILL points to the authoritative fan-out spec.
has "$AUTOPILOT" "fan" "T7: auto-pilot SKILL describes fanning the batch result out"
has "$AUTOPILOT" "explicit-list-mode" "T7: auto-pilot SKILL points to the explicit-list-mode spec"

# --- T8: the gi-runlog helper (issue #251) ----------------------------------
# The hand-rolled `mkdir -p .idd && printf … >>` append (asserted at T2) is
# now the *fallback*: the primary path pipes the record to the shipped script,
# which centralizes required-field validation, the 5→3 complexity collapse, and
# the canonical key order. `--echo` is the machine form of the `--no-run-log`
# contract — identical validation and normalization, but nothing is written.
has "$RUNLOG" "shared/scripts/gi-runlog.py" "T8: run-log-schema names the shipped gi-runlog script"
has "$RUNLOG" "--append" "T8: run-log-schema documents the --append mode"
has "$RUNLOG" "--echo" "T8: run-log-schema documents the --echo mode"
has "$RUNLOG" "writes nothing" "T8: run-log-schema documents the --echo no-write contract"

# Skill sources cite the authoring-time `shared/scripts/…` token; the build
# rewrites it to the shipped `references/scripts/…` path. Assert each tree in
# its own form so a half-applied rewrite cannot pass both ways.
has "$RESOLVER" "shared/scripts/gi-runlog.py" "T8: issue-resolver source cites the gi-runlog script"
has "$RESOLVER" "gi-runlog.py --echo" "T8: issue-resolver uses --echo on the --no-run-log path"
has "$(dirname "$AUTOPILOT")/references/run-log.md" "shared/scripts/gi-runlog.py" "T8: auto-pilot source cites the gi-runlog script"

# --- T5: generated install surface carries the behavior through -------------
GEN_RESOLVER="$(skill_flat "$(dirname "$REPO_ROOT/skills/issue-resolver/SKILL.md")")"
GEN_AUTOPILOT="$REPO_ROOT/skills/auto-pilot/SKILL.md"
GEN_CONFIG="$REPO_ROOT/skills/issue-resolver/references/docs/run-log-schema.md"

if [ -f "$GEN_RESOLVER" ]; then
  has "$GEN_RESOLVER" "runs.jsonl" "T5: generated issue-resolver SKILL.md has runs.jsonl"
else
  fail "T5: generated skills/issue-resolver/SKILL.md not found — run scripts/build.py"
fi
if [ -f "$GEN_AUTOPILOT" ]; then
  has "$GEN_AUTOPILOT" "runs.jsonl" "T5: generated auto-pilot SKILL.md has runs.jsonl"
  has "$(dirname "$GEN_AUTOPILOT")/references/run-log.md" "--no-run-log" "T5: generated auto-pilot run-log reference carries the --no-run-log suppression"
else
  fail "T5: generated skills/auto-pilot/SKILL.md not found — run scripts/build.py"
fi
GEN_SUBAGENT="$(spec_concat "$REPO_ROOT/skills/auto-pilot/references/spawning.md" || true)"
if [ -f "$GEN_SUBAGENT" ]; then
  has "$GEN_SUBAGENT" "--no-run-log" "T5: generated auto-pilot subagent prompt passes --no-run-log"
  # #158: the batch fan-out must survive the build into the generated mirror too.
  if [ "$(grep -ciF -e '--no-run-log' "$GEN_SUBAGENT")" -eq 2 ]; then
    pass "T5: generated subagent prompt carries --no-run-log twice (single-issue + batch)"
  else
    fail "T5: generated subagent prompt should carry --no-run-log twice — run scripts/build.py"
  fi
fi
GEN_EXPLICIT="$REPO_ROOT/skills/auto-pilot/references/explicit-list-mode.md"
if [ -f "$GEN_EXPLICIT" ]; then
  has "$GEN_EXPLICIT" "Run-log fan-out for the batch" "T5: generated explicit-list-mode carries the batch fan-out spec"
  has "$GEN_EXPLICIT" "one line per attempted issue" "T5: generated explicit-list-mode keeps the per-attempted-issue contract"
fi
if [ -f "$GEN_RESOLVER" ]; then
  has "$GEN_RESOLVER" "--no-run-log" "T5: generated issue-resolver SKILL.md documents --no-run-log"
fi
if [ -f "$GEN_CONFIG" ]; then
  has "$GEN_CONFIG" ".idd/runs.jsonl" "T5: bundled run-log-schema carries the runs.jsonl schema"
  has "$GEN_CONFIG" "references/scripts/gi-runlog.py" "T5: bundled run-log-schema names the shipped gi-runlog script"
  has "$GEN_CONFIG" "writes nothing" "T5: bundled run-log-schema keeps the --echo no-write contract"
else
  fail "T5: bundled run-log-schema.md not found in generated resolver references"
fi

# Both writers cite the shipped path in the install surface, and both still ship
# the script itself — a citation with no bundled file is a dead instruction.
for writer in issue-resolver auto-pilot; do
  gen_skill="$REPO_ROOT/skills/$writer/SKILL.md"
  gen_script="$REPO_ROOT/skills/$writer/references/scripts/gi-runlog.py"
  if [ -f "$gen_skill" ]; then
    has "$gen_skill" "references/scripts/gi-runlog.py" \
      "T5: generated $writer SKILL.md cites the shipped gi-runlog script"
  else
    fail "T5: skills/$writer/SKILL.md does not exist — the citation check is vacuous"
  fi
  if [ -f "$gen_script" ]; then
    pass "T5: skills/$writer bundles references/scripts/gi-runlog.py"
  else
    fail "T5: skills/$writer does not bundle references/scripts/gi-runlog.py"
  fi
done

# --- T9: parallel-lane append is crash-safe and idempotent (issue #260) -----
TMP_RUNLOG="$(mktemp -d)"
trap 'spec_cleanup; rm -rf "$TMP_RUNLOG"' EXIT  # replaces spec.bash's own EXIT trap (#443)
HELPER="$REPO_ROOT/src/shared/scripts/gi-runlog.py"
record='{"ts":"2026-01-01T00:00:00Z","event_id":"run-260:42","issue":42,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":87}'
printf '%s' "$record" | python3 "$HELPER" --append-once --path "$TMP_RUNLOG/runs.jsonl" >/dev/null
# Simulate a crash before the lane checkpoint, then retry the same pending event.
printf '%s' "$record" | python3 "$HELPER" --append-once --path "$TMP_RUNLOG/runs.jsonl" >/dev/null
if [ "$(wc -l < "$TMP_RUNLOG/runs.jsonl" | tr -d ' ')" = 1 ]; then
  pass "T9: append-once retry after crash keeps exactly one line"
else
  fail "T9: append-once duplicated an event"
fi
conflict='{"ts":"2026-01-01T00:00:00Z","event_id":"run-260:42","issue":42,"mode":"balanced","skill":"auto-pilot","outcome":"failed","pr":87}'
if printf '%s' "$conflict" | python3 "$HELPER" --append-once --path "$TMP_RUNLOG/runs.jsonl" >/dev/null 2>&1; then
  fail "T9: append-once accepted a conflicting payload"
else
  [ "$?" = 3 ] && pass "T9: append-once rejects event-id payload conflicts" \
               || fail "T9: append-once conflict returned the wrong exit"
fi

# --- T10: class ceiling + required breach_reason (issue #308) ---------------
over='{"ts":"2026-01-01T00:00:00Z","issue":42,"mode":"auto","skill":"issue-resolver","complexity":"medium","profile":"full","qa_cycles":3,"outcome":"success","pr":1}'
if printf '%s' "$over" | python3 "$HELPER" --echo >/dev/null 2>&1; then
  fail "T10: gi-runlog accepted medium qa_cycles=3 without breach_reason"
else
  pass "T10: gi-runlog rejects unexplained over-ceiling qa_cycles"
fi
ok_high='{"ts":"2026-01-01T00:00:00Z","issue":260,"mode":"auto","skill":"issue-resolver","complexity":"high","profile":"full","qa_cycles":5,"outcome":"success","pr":1}'
if printf '%s' "$ok_high" | python3 "$HELPER" --echo >/dev/null 2>&1; then
  pass "T10b: high-class qa_cycles=5 within default ceiling is valid"
else
  fail "T10b: high-class qa_cycles=5 should be valid without breach_reason"
fi
explained='{"ts":"2026-01-01T00:00:00Z","issue":273,"mode":"auto","skill":"issue-resolver","complexity":"high","profile":"full","qa_cycles":7,"ceiling":5,"breach_reason":"CI flake after stagnation","outcome":"success","pr":1}'
if printf '%s' "$explained" | python3 "$HELPER" --echo >/dev/null 2>&1; then
  pass "T10c: over-ceiling with breach_reason is valid"
else
  fail "T10c: explained over-ceiling should be valid"
fi
light_over='{"ts":"2026-01-01T00:00:00Z","issue":300,"mode":"auto","skill":"issue-resolver","profile":"light","qa_cycles":2,"outcome":"success","pr":1}'
if printf '%s' "$light_over" | python3 "$HELPER" --echo >/dev/null 2>&1; then
  fail "T10d: gi-runlog accepted light qa_cycles=2 without breach_reason"
else
  pass "T10d: gi-runlog rejects unexplained light-profile over-ceiling qa_cycles"
fi
recorded_ok='{"ts":"2026-01-01T00:00:00Z","issue":301,"mode":"auto","skill":"issue-resolver","complexity":"high","ceiling":7,"qa_cycles":6,"outcome":"success","pr":1}'
if printf '%s' "$recorded_ok" | python3 "$HELPER" --echo >/dev/null 2>&1; then
  pass "T10e: recorded ceiling=7 allows qa_cycles=6 without breach_reason"
else
  fail "T10e: recorded ceiling override should be valid"
fi

# --- T11: agent_overrides outcome field (issue #456) ------------------------
ao_rec() { # $1 = raw JSON value for agent_overrides
  printf '{"ts":"2026-01-01T00:00:00Z","issue":456,"mode":"auto","skill":"issue-resolver","profile":"full","agent_overrides":%s,"qa_cycles":1,"outcome":"success","pr":9}' "$1"
}
for v in applied partial fallback; do
  rc=0; out="$(ao_rec "\"$v\"" | python3 "$HELPER" --echo 2>/dev/null)" || rc=$?
  if [ "$rc" = 0 ] && printf '%s' "$out" | grep -qF "\"agent_overrides\":\"$v\""; then
    pass "T11a: gi-runlog accepts agent_overrides=$v"
  else
    fail "T11a: gi-runlog should accept agent_overrides=$v (exit $rc)"
  fi
done
for bad in '"inherited"' '"APPLIED"' '""' 'true' '["applied"]'; do
  rc=0; ao_rec "$bad" | python3 "$HELPER" --echo >/dev/null 2>&1 || rc=$?
  if [ "$rc" = 3 ]; then
    pass "T11b: gi-runlog rejects agent_overrides=$bad with exit 3"
  else
    fail "T11b: agent_overrides=$bad returned exit $rc, expected 3"
  fi
done
rc=0; out="$(ao_rec null | python3 "$HELPER" --echo 2>/dev/null)" || rc=$?
if [ "$rc" = 0 ] && ! printf '%s' "$out" | grep -qF "agent_overrides"; then
  pass "T11c: a null agent_overrides is omitted, never written"
else
  fail "T11c: null agent_overrides should be dropped (exit $rc): $out"
fi
out="$(printf '{"ts":"2026-01-01T00:00:00Z","issue":456,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":9}' | python3 "$HELPER" --echo 2>/dev/null)" || true
if ! printf '%s' "$out" | grep -qF "agent_overrides"; then
  pass "T11c: an absent agent_overrides stays absent"
else
  fail "T11c: gi-runlog invented an agent_overrides key"
fi
# Canonical order: right after profile, whatever order the writer used.
out="$(printf '{"agent_overrides":"partial","pr":9,"outcome":"merged","skill":"auto-pilot","mode":"balanced","issue":456,"profile":"full","qa_cycles":1,"ts":"2026-01-01T00:00:00Z"}' | python3 "$HELPER" --echo 2>/dev/null)" || true
if printf '%s' "$out" | grep -qF '"profile":"full","agent_overrides":"partial","qa_cycles":1'; then
  pass "T11d: agent_overrides is emitted in canonical order (after profile)"
else
  fail "T11d: agent_overrides out of canonical order: $out"
fi
# A rejected value must not reach the log.
ao_rec '"nope"' | python3 "$HELPER" --append --path "$TMP_RUNLOG/ao.jsonl" >/dev/null 2>&1 || true
if [ ! -s "$TMP_RUNLOG/ao.jsonl" ]; then
  pass "T11e: a rejected agent_overrides writes nothing"
else
  fail "T11e: an invalid agent_overrides record was appended"
fi

has "$RUNLOG" '| `agent_overrides` |' "T11f: run-log schema documents agent_overrides"
for v in applied partial fallback; do
  has "$RUNLOG" "\`$v\`" "T11f: run-log schema documents the '$v' value"
done
has "$RUNLOG" "Omitted when no spawned role had an override configured" \
  "T11f: run-log schema documents the omit rule"
has_skill "$REPO_ROOT/src/skills/issue-resolver" "**\`agent_overrides\`**" \
  "T11g: resolver run-log step derives agent_overrides"
has_skill "$REPO_ROOT/src/skills/issue-resolver" "Omit the field when no spawned role had an" \
  "T11g: resolver omits agent_overrides when nothing is configured"
has "$REPO_ROOT/src/skills/auto-pilot/references/run-log.md" "agent_overrides" "T11g: auto-pilot run-log entry lists agent_overrides"
has "$REPO_ROOT/src/skills/auto-pilot/references/run-log.md" "Omit the field" \
  "T11g: auto-pilot omits agent_overrides when nothing is configured"
has "$SUBAGENT" "- agent_overrides:" \
  "T11g: resolver subagent returns agent_overrides to the single writer"
has "$DOCTOR_RUNLOG" "Agent overrides:" "T11h: idd-doctor prints the agent-overrides line"
has "$DOCTOR_RUNLOG" "{applied} applied · {partial} partial · {fallback} fallback" \
  "T11h: idd-doctor reports applied versus fallback counts"
has "$DOCTOR_RUNLOG" "none configured" "T11h: idd-doctor degrades when no run carries the field"

# --- T12: per-phase durations (issue #467) ----------------------------------
ph_rec() { # $1 = raw JSON value for phases
  printf '{"ts":"2026-01-01T00:00:00Z","issue":467,"mode":"auto","skill":"issue-resolver","qa_cycles":1,"outcome":"success","pr":9,"duration_s":94,"phases":%s,"skipped_reason":"x"}' "$1"
}
good='{"preflight":9,"research":21,"plan":6,"implement":38,"qa":14,"deliver":0}'
rc=0; out="$(ph_rec "$good" | python3 "$HELPER" --echo 2>/dev/null)" || rc=$?
if [ "$rc" -eq 0 ] && printf '%s' "$out" | grep -qF "\"phases\":$good"; then
  pass "T12a: gi-runlog accepts a phases object and keeps its run order"
else
  fail "T12a: phases object rejected or reordered (exit $rc): $out"
fi
if printf '%s' "$out" | grep -qF '"duration_s":94,"phases":{' \
   && printf '%s' "$out" | grep -qF '},"skipped_reason":"x"}'; then
  pass "T12b: phases is emitted in canonical order (after duration_s)"
else
  fail "T12b: phases out of canonical order: $out"
fi
for bad in '[1,2]' '"slow"' '7' '{"Research":1}' '{"1qa":1}' '{"qa":-1}' '{"qa":1.5}' '{"qa":true}' '{"qa":"12"}' '{"qa":null}' \
  '{"a":1,"b":1,"c":1,"d":1,"e":1,"f":1,"g":1,"h":1,"i":1,"j":1,"k":1,"l":1,"m":1,"n":1,"o":1,"p":1,"q":1}'; do
  rc=0; ph_rec "$bad" | python3 "$HELPER" --echo >/dev/null 2>&1 || rc=$?
  if [ "$rc" -eq 3 ]; then
    pass "T12c: gi-runlog rejects phases=$bad with exit 3"
  else
    fail "T12c: phases=$bad returned exit $rc, expected 3"
  fi
done
for empty in 'null' '{}'; do
  rc=0; out="$(ph_rec "$empty" | python3 "$HELPER" --echo 2>/dev/null)" || rc=$?
  if [ "$rc" -eq 0 ] && ! printf '%s' "$out" | grep -q '"phases"'; then
    pass "T12d: phases=$empty is omitted, never written"
  else
    fail "T12d: phases=$empty should be dropped (exit $rc): $out"
  fi
done
T12_LOG="$TMP_RUNLOG/t12-runs.jsonl"
rm -f "$T12_LOG"
ph_rec '{"qa":-1}' | python3 "$HELPER" --append --path "$T12_LOG" >/dev/null 2>&1 || true
if [ ! -s "$T12_LOG" ]; then
  pass "T12e: a rejected phases record writes nothing"
else
  fail "T12e: an invalid phases record was appended"
fi
# AC1: an existing reader keeps working on rows that carry phases — including a
# raw-appended malformed one that bypassed the validator.
T12_STREAK="$TMP_RUNLOG/t12-streak.jsonl"
printf '%s\n' \
  '{"ts":"2026-01-01T00:00:00Z","issue":467,"mode":"auto","skill":"issue-resolver","outcome":"failed","pr":null,"phases":{"preflight":3,"research":40}}' \
  '{"ts":"2026-01-02T00:00:00Z","issue":467,"mode":"auto","skill":"issue-resolver","outcome":"failed","pr":null,"phases":"garbage"}' \
  > "$T12_STREAK"
streak="$(python3 "$HELPER" --failure-streak 467 --log "$T12_STREAK" 2>/dev/null \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["streak"])' 2>/dev/null)"
if [ "$streak" = "2" ]; then
  pass "T12j: --failure-streak reads rows carrying phases (streak 2)"
else
  fail "T12j: --failure-streak on phases rows returned '${streak:-?}', expected 2"
fi
has "$RUNLOG" '| `phases` |' "T12f: run-log schema documents phases"
has "$RUNLOG" 'need not sum to `duration_s`' "T12f: run-log schema states phases need not sum to duration_s"
has "$RUNLOG" '`duration_s`, `phases` and `agent_overrides` on **one line only**' \
  "T12f: batch fan-out attributes phases to one line only"
has_skill "$REPO_ROOT/src/skills/issue-resolver" '**`phases`**' \
  "T12g: resolver run-log step derives phases"
has_skill "$REPO_ROOT/src/skills/issue-resolver" 'step that never started' \
  "T12g: resolver omits phases that never started"
has "$RESOLVER" 'as each `[N/5]` step starts' "T12g: resolver captures a clock at each step boundary"
has "$REPO_ROOT/src/skills/issue-resolver/references/run-log-fields.md" '`duration_s`, `phases`) in the' \
  "T12g: resolver returns phases under --no-run-log"
has "$REPO_ROOT/src/skills/auto-pilot/references/run-log.md" '`duration_s` / `phases` when present' "T12h: auto-pilot folds phases into its line"
has "$REPO_ROOT/src/skills/auto-pilot/references/run-log.md" '`breach_reason` / `phases` through unchanged' \
  "T12h: auto-pilot folds resolver phases through unchanged"
has "$SUBAGENT" "- phases:" \
  "T12h: resolver subagent returns phases to the single writer"
has "$REPO_ROOT/src/skills/auto-pilot/references/explicit-list-mode.md" '`qa_cycles`, `duration_s`, `phases` and' \
  "T12h: batch fan-out attributes phases once"
has "$DOCTOR_RUNLOG" "Slowest phase:" "T12i: idd-doctor prints the slowest-phase line"
has "$DOCTOR_RUNLOG" 'skip a non-object `phases`' "T12i: idd-doctor skips malformed phase entries"
has "$DOCTOR_RUNLOG" '`n/a` when no run carries the field' "T12i: idd-doctor degrades when no run carries phases"

# --- T13: verification field — honest verdicts (issue #551) -----------------
vr_rec() { # $1 = raw JSON value for verification
  printf '{"ts":"2026-01-01T00:00:00Z","issue":551,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":9,"duration_s":5,"verification":%s}' "$1"
}
for v in full partial disabled; do
  rc=0; out="$(vr_rec "\"$v\"" | python3 "$HELPER" --echo 2>/dev/null)" || rc=$?
  if [ "$rc" = 0 ] && printf '%s' "$out" | grep -qF "\"verification\":\"$v\""; then
    pass "T13a: gi-runlog accepts verification=$v"
  else
    fail "T13a: gi-runlog should accept verification=$v (exit $rc)"
  fi
done
for bad in '"clean"' '"FULL"' '""' 'true' '["full"]'; do
  rc=0; vr_rec "$bad" | python3 "$HELPER" --echo >/dev/null 2>&1 || rc=$?
  if [ "$rc" = 3 ]; then
    pass "T13b: gi-runlog rejects verification=$bad with exit 3"
  else
    fail "T13b: verification=$bad returned exit $rc, expected 3"
  fi
done
rc=0; out="$(vr_rec null | python3 "$HELPER" --echo 2>/dev/null)" || rc=$?
if [ "$rc" = 0 ] && ! printf '%s' "$out" | grep -qF "verification"; then
  pass "T13c: a null verification is omitted, never written"
else
  fail "T13c: null verification should be dropped (exit $rc): $out"
fi
# A legacy line without the field stays valid and gains no key.
rc=0; out="$(printf '{"ts":"2026-01-01T00:00:00Z","issue":551,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":9}' | python3 "$HELPER" --echo 2>/dev/null)" || rc=$?
if [ "$rc" = 0 ] && ! printf '%s' "$out" | grep -qF "verification"; then
  pass "T13d: a legacy line without verification stays valid"
else
  fail "T13d: legacy line rejected or altered (exit $rc): $out"
fi
# Canonical position: right after pr, whatever order the writer used.
out="$(printf '{"verification":"partial","pr":9,"outcome":"success","skill":"issue-resolver","mode":"auto","issue":551,"duration_s":5,"ts":"2026-01-01T00:00:00Z"}' | python3 "$HELPER" --echo 2>/dev/null)" || true
if printf '%s' "$out" | grep -qF '"pr":9,"verification":"partial","duration_s":5'; then
  pass "T13e: verification is emitted right after pr"
else
  fail "T13e: verification out of canonical order: $out"
fi
has "$RUNLOG" '| `verification` | string | no |' "T13f: run-log schema documents verification"
has "$RUNLOG" 'missing counts are `partial`, never `full`' "T13f: a review without counts is never logged full"
has "$REPO_ROOT/src/skills/issue-resolver/references/run-log-fields.md" 'applied to the PR'"'"'s AC table: any row not `pass` → `partial`' \
  "T13g: a resolver PR with an unverified criterion is logged partial, not clean"
has "$REPO_ROOT/src/skills/auto-pilot/references/phases/phase-3-4-review.md" 'field is `partial`' \
  "T13g: a reviewer report-back without counts is partial, never full"
has "$REPO_ROOT/src/skills/auto-pilot/references/explicit-list-mode.md" '`verification` on the primary line only' \
  "T13g: batch fan-out never stamps unreviewed issues as verified"
has "$SUBAGENT" '- criteria: {"pass": n, "fail": n, "unverified": n}' \
  "T13h: the PR reviewer returns the criteria counts"
has "$SUBAGENT" '- disabled_dimensions:' \
  "T13h: the PR reviewer returns disabled dimensions"
has "$REPO_ROOT/src/skills/auto-pilot/references/summary-format.md" '→ PR #{pr1} · AC {p}/{f}/{u} pass/fail/unverified' \
  "T13i: the merged row prints the criteria counts"
has "$REPO_ROOT/src/skills/auto-pilot/references/summary-format.md" 'ended `merged` with `verification:' \
  "T13i: complete requires full verification on every merged PR"
has "$REPO_ROOT/src/skills/auto-pilot/references/run-log.md" '**`verification`** comes from the PR review' \
  "T13j: auto-pilot logs the review's verification"
# A disabled check reads as disabled, never pass.
# #584 widened this: the older `○ acceptance_criteria: pass` + `verification
# disabled (…)` form counts too, on one line in either order.
disabled_as_pass_re='pass — verification disabled|[a-z_]+: pass`?.*verification disabled|verification disabled.*: pass'
if git -C "$REPO_ROOT" grep -qE "$disabled_as_pass_re" -- src docs ':!docs/experiments' ':!docs/release-notes'; then
  fail "T13k: a disabled dimension is still reported as pass somewhere in src/ or docs/"
else
  pass "T13k: no disabled dimension is reported as pass"
fi
if printf '%s\n' 'Report `○ acceptance_criteria: pass` with the explicit note `verification disabled (review.require_acceptance_criteria_check: false)`.' \
   | grep -qE "$disabled_as_pass_re"; then
  pass "T13k: the guard catches the older pass + verification disabled (…) form"
else
  fail "T13k: the guard misses the older pass + verification disabled (…) form"
fi
has "$REPO_ROOT/src/skills/issue-pr-review/references/verification-checks.md" '`○ acceptance_criteria: disabled (review.require_acceptance_criteria_check: false)`' \
  "T13k: a disabled acceptance-criteria check prints disabled"
has "$REPO_ROOT/src/skills/issue-pr-review/references/verification-checks.md" '`○ traceability: disabled (review.require_traceability_check: false)`' \
  "T13k: a disabled traceability check prints disabled"
has "$REPO_ROOT/src/skills/issue-pr-review/references/report-templates.md" 'Say `clean; ready to merge` only when' \
  "T13l: PASS says ready to merge only with every criterion pass"

# --- T14: cost and provenance fields (issue #562) ---------------------------
# AC1: gi-runlog accepts and validates tokens, agents, model, effort and
# skill_version. AC2: the row and the Run Stats Footer agree — the rule lives
# beside both writers and in the schema, never in run-stats.md.
cost_rec() { # $1 = raw JSON members for the cost/provenance keys
  printf '{"ts":"2026-01-01T00:00:00Z","issue":562,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":9,"skipped_reason":"x",%s,"phases":{"qa":1},"duration_s":94}' "$1"
}
all='"skill_version":"0.21.1","effort":"high","model":"claude-opus-4-1[1m]","agents":4,"tokens":128400'
rc=0; out="$(cost_rec "$all" | python3 "$HELPER" --echo 2>/dev/null)" || rc=$?
if [ "$rc" -eq 0 ] && printf '%s' "$out" | grep -qF \
  '"duration_s":94,"phases":{"qa":1},"tokens":128400,"agents":4,"model":"claude-opus-4-1[1m]","effort":"high","skill_version":"0.21.1","skipped_reason":"x"}'; then
  pass "T14a: gi-runlog accepts the five cost fields in canonical order (after phases)"
else
  fail "T14a: cost fields rejected or out of canonical order (exit $rc): $out"
fi
rc=0; out="$(cost_rec '"agents":0' | python3 "$HELPER" --echo 2>/dev/null)" || rc=$?
if [ "$rc" -eq 0 ] && printf '%s' "$out" | grep -qF '"agents":0'; then
  pass "T14b: agents=0 is a determined value and is written"
else
  fail "T14b: agents=0 was rejected or dropped (exit $rc): $out"
fi
for bad in '"tokens":-1' '"tokens":0' '"tokens":true' '"tokens":"128400"' '"tokens":1.5' \
  '"agents":-1' '"agents":false' '"agents":"4"' '"agents":[4]' \
  '"model":""' '"model":7' '"model":"two words"' '"model":"line\nbreak"' \
  '"model":"0123456789012345678901234567890123456789012345678901234567890123456789"' \
  '"effort":""' '"effort":true' '"effort":"very high"' \
  '"skill_version":""' '"skill_version":"1.2"' '"skill_version":"v1.2.3"' '"skill_version":"1.2.3-rc1"' \
  '"skill_version":"1.02.3"' '"skill_version":"1.2.3\n"' '"skill_version":123'; do
  rc=0; cost_rec "$bad" | python3 "$HELPER" --echo >/dev/null 2>&1 || rc=$?
  if [ "$rc" -eq 3 ]; then
    pass "T14c: gi-runlog rejects $bad with exit 3"
  else
    fail "T14c: $bad returned exit $rc, expected 3"
  fi
done
rc=0; out="$(cost_rec '"tokens":null,"agents":null,"model":null,"effort":null,"skill_version":null' \
  | python3 "$HELPER" --echo 2>/dev/null)" || rc=$?
if [ "$rc" -eq 0 ] && ! printf '%s' "$out" | grep -qE '"(tokens|agents|model|effort|skill_version)"'; then
  pass "T14d: null cost fields are omitted, never written"
else
  fail "T14d: null cost fields should be dropped (exit $rc): $out"
fi
T14_LOG="$TMP_RUNLOG/t14-runs.jsonl"
rm -f "$T14_LOG"
cost_rec '"tokens":0' | python3 "$HELPER" --append --path "$T14_LOG" >/dev/null 2>&1 || true
if [ ! -s "$T14_LOG" ]; then
  pass "T14e: a rejected cost record writes nothing"
else
  fail "T14e: an invalid cost record was appended"
fi
cost_rec "$all" | python3 "$HELPER" --append --path "$T14_LOG" >/dev/null 2>&1 || true
streak="$(python3 "$HELPER" --failure-streak 562 --log "$T14_LOG" 2>/dev/null \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["streak"])' 2>/dev/null)"
if [ "$(grep -c '"tokens":128400' "$T14_LOG" 2>/dev/null)" = "1" ] && [ "$streak" = "0" ]; then
  pass "T14f: a valid cost record appends one line an existing reader still reads"
else
  fail "T14f: cost record not appended once, or --failure-streak failed on it (streak '${streak:-?}')"
fi
for field in tokens agents model effort skill_version; do
  has "$RUNLOG" "| \`$field\` |" "T14g: run-log schema documents $field"
done
has "$RUNLOG" 'never derived, estimated or `0`' "T14g: schema says tokens is never derived, estimated or zero-filled"
has "$RUNLOG" "The writer's own \`metadata.version\`" "T14g: schema says skill_version is the writer's own version"
has "$RUNLOG" '"tokens":128400,"agents":4,"skill_version":"0.21.1"}' "T14g: a schema example line carries the cost fields"
if grep -F '"tokens":128400' "$RUNLOG" | python3 "$HELPER" --echo >/dev/null 2>&1; then
  pass "T14g: the schema's cost example line validates"
else
  fail "T14g: the schema's cost example line is rejected by gi-runlog"
fi
# AC2 — the agreement rule, in the schema and beside each writer.
RESOLVER_RUNLOG="$REPO_ROOT/src/skills/issue-resolver/references/run-log-fields.md"
AP_RUNLOG_REF="$AUTOPILOT_DIR/references/run-log.md"
has "$RUNLOG" '**Footer agreement.**' "T14h: schema states the footer-agreement rule"
has "$RUNLOG" "are the values the run's Run Stats Footer printed" "T14h: schema ties tokens and agents to the footer's values"
has "$RUNLOG" 'reads the same clock as its `elapsed`' "T14h: schema ties duration_s to the footer's elapsed clock"
has "$RUNLOG" 'No footer value, no field.' "T14h: schema omits a field the footer did not state"
has "$RESOLVER_RUNLOG" '(`references/run-stats.md`) agree' "T14i: resolver says the row and the footer agree"
has "$RESOLVER_RUNLOG" '`tokens` is the count the footer prints' "T14i: resolver writes the footer's token count"
has "$RESOLVER_RUNLOG" 'write it only when the host reported one, never derived, estimated or `0`' \
  "T14i: resolver writes tokens only when the host reported a count"
has "$RESOLVER_RUNLOG" "\`agents\` is the footer's spawn count; omit it when the footer prints \`n/a\`" \
  "T14i: resolver writes the footer's agents count, omitted on n/a"
has "$RESOLVER_RUNLOG" "footer's \`elapsed\` reads." "T14i: resolver measures duration_s on the footer's clock"
has "$RESOLVER_RUNLOG" "this skill's own \`metadata.version\`" "T14i: resolver writes its own skill_version"
has "$RESOLVER_RUNLOG" 'the host states them; never guessed from a tier or a config default' "T14i: resolver writes model and effort only when the host states them"
has "$RESOLVER_RUNLOG" '`agents`, `model` and `effort` by the same rules' \
  "T14i: resolver returns the cost fields under --no-run-log"
has "$AP_RUNLOG_REF" 'the row agrees with a footer' "T14j: auto-pilot says the row agrees with a footer"
has "$AP_RUNLOG_REF" 'fold them through unchanged' "T14j: auto-pilot folds the resolver's footer values through unchanged"
has "$AP_RUNLOG_REF" 'never derived, estimated or `0`' "T14j: auto-pilot never derives or zero-fills tokens"
has "$AP_RUNLOG_REF" 'is written to no row, so rows never sum to it' \
  "T14j: auto-pilot's loop-wide footer is written to no row"
has "$AP_RUNLOG_REF" "is auto-pilot's own" "T14j: auto-pilot writes its own skill_version"
has "$REPO_ROOT/src/skills/auto-pilot/references/run-log.md" "\`tokens\` / \`agents\` / \`model\` / \`effort\` as the resolver's footer reported them" \
  "T14j: auto-pilot run-log entry lists the cost fields"
has "$SUBAGENT" "- tokens: the token count your Run Stats Footer printed" \
  "T14k: resolver subagent returns its footer's token count"
has "$SUBAGENT" "- agents: the agents count your Run Stats Footer printed" \
  "T14k: resolver subagent returns its footer's agents count"
has "$SUBAGENT" "- model, effort:" \
  "T14k: resolver subagent returns model and effort"
if [ "$(grep -cF -e '- tokens: the token count your Run Stats Footer printed' \
        "$SUBAGENT")" = "2" ]; then
  pass "T14k: both the Resolver and the Batch Resolver return tokens"
else
  fail "T14k: tokens is not in both resolver report-back lists"
fi
has "$AUTOPILOT_DIR/references/explicit-list-mode.md" 'plus the cost scalars' \
  "T14l: batch fan-out attributes tokens and agents once"
has "$RUNLOG" 'on **one line only** (`tokens` and `agents` too)' \
  "T14l: schema puts batch tokens and agents on one line only"
# The rule stays out of the footer contract: run-stats.md has one authored
# source (#560) and names no run-log field.
RUN_STATS_SRC="$REPO_ROOT/src/shared/references/run-stats.md"
if [ ! -f "$RUN_STATS_SRC" ]; then
  fail "T14m: src/shared/references/run-stats.md missing"
elif grep -qE 'skill_version|runs\.jsonl' "$RUN_STATS_SRC"; then
  fail "T14m: run-stats.md carries run-log wording"
else
  pass "T14m: the agreement rule is not written into run-stats.md"
fi

# --- T15: the revert path's row (issue #571) --------------------------------
# `/issue-pr-review <M> --revert` writes one `revert_opened` row: `pr` is the
# reverted PR M, `revert_pr` the new PR, emitted right after `pr`; no other
# row may carry `revert_pr`.
rv_rec() { # $1 = outcome, $2 = raw JSON members after outcome
  printf '{"ts":"2026-01-01T00:00:00Z","issue":7,"mode":"auto","skill":"issue-pr-review","outcome":"%s",%s}' "$1" "$2"
}
rc=0; out="$(rv_rec revert_opened '"revert_pr":13,"pr":12' | python3 "$HELPER" --echo 2>/dev/null)" || rc=$?
if [ "$rc" -eq 0 ] && printf '%s' "$out" | grep -qF '"outcome":"revert_opened","pr":12,"revert_pr":13}'; then
  pass "T15a: gi-runlog accepts the revert_opened row, revert_pr right after pr"
else
  fail "T15a: revert_opened row rejected or out of order (exit $rc): $out"
fi
for bad in 'success|"pr":12' \
  'revert_opened|"pr":12' 'revert_opened|"pr":12,"revert_pr":null' 'revert_opened|"pr":null,"revert_pr":13' \
  'revert_opened|"pr":12,"revert_pr":"13"' 'revert_opened|"pr":12,"revert_pr":true' 'revert_opened|"pr":12,"revert_pr":0'; do
  rc=0; rv_rec "${bad%%|*}" "${bad#*|}" | python3 "$HELPER" --echo >/dev/null 2>&1 || rc=$?
  if [ "$rc" -eq 3 ]; then
    pass "T15b: gi-runlog rejects issue-pr-review $bad with exit 3"
  else
    fail "T15b: issue-pr-review $bad returned exit $rc, expected 3"
  fi
done
rv_ok='{"ts":"2026-01-01T00:00:00Z","issue":7,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":12'
rc=0; printf '%s}' "$rv_ok" | python3 "$HELPER" --echo >/dev/null 2>&1 || rc=$?
rc2=0; printf '%s,"revert_pr":13}' "$rv_ok" | python3 "$HELPER" --echo >/dev/null 2>&1 || rc2=$?
if [ "$rc" -eq 0 ] && [ "$rc2" -eq 3 ]; then
  pass "T15b: gi-runlog rejects revert_pr on an otherwise legal resolver row"
else
  fail "T15b: resolver row exit $rc, with revert_pr exit $rc2 (want 0, 3)"
fi
has "$RUNLOG" '| `revert_pr` |' "T15c: run-log schema documents revert_pr"
has "$RUNLOG" 'Revert path: `revert_opened`' "T15c: run-log schema lists the revert_opened outcome"

# --- T16: review-fix scopes that recur become rule candidates (issue #669) ---
# The reviewer reports the scopes of its review-fix commits; the summary lists
# a scope seen in at least two distinct PRs as a candidate, information only:
# no approval gate, and nothing in the loop writes a rule from it.
flat() { tr '\n' ' ' < "$1" | tr -s ' '; }
for t16 in "$REPO_ROOT/src/skills/auto-pilot" "$REPO_ROOT/skills/auto-pilot"; do
  t16l="${t16#$REPO_ROOT/}"
  sf="$t16/references/summary-format.md"
  has "$t16/references/prompts/reviewer.md" '- fix_scopes: the scope of each `fix(<scope>): address review feedback` commit' \
    "T16a: $t16l reviewer reports its review-fix scopes"
  flat "$t16/references/phases/phase-3-4-review.md" | grep -qF '`ci_status`, `fix_scopes` (missing reads `[]`' \
    && pass "T16b: $t16l Step 3.2 extracts fix_scopes, missing reads []" \
    || fail "T16b: $t16l Step 3.2 does not extract fix_scopes"
  if grep -A2 -F '  Uncertainty:             {' "$sf" | sed -n 2p | grep -qxF '  Rule candidates:         {review-fix:{scope} (PRs #{a}, #{b}); …}' \
     && grep -qxF '  Decision:                No approval needed.' "$sf"; then
    pass "T16c: $t16l template has the Rule candidates row after Uncertainty; Decision row unchanged"
  else
    fail "T16c: $t16l Rule candidates row missing or misplaced, or Decision row changed"
  fi
  sfx="$(flat "$sf")"
  for p in 'only when a scope (compared lowercase) is in the `fix_scopes` of at least two distinct PRs this run' \
    'The row only informs: never on `Decision:` or `Next action:`, it adds no approval gate' \
    'nothing in the loop writes a rule, test, recipe or proposal from it' \
    'shared-agent-conventions.md` (*Correction-to-enforcement*)' \
    'Never add an approval gate the loop does not already have.'; do
    grep -qF -- "$p" <<<"$sfx" && pass "T16d: $t16l summary contract: $p" \
      || fail "T16d: $t16l summary contract lacks: $p"
  done
  if grep -qE 'improvement-proposals|src/' "$sf"; then
    fail "T16e: $t16l summary-format.md names a proposal file or src/ to write"
  else
    pass "T16e: $t16l summary-format.md writes no proposal and edits no source"
  fi
done
grep -qx '## Correction-to-enforcement' "$REPO_ROOT/skills/auto-pilot/references/docs/shared-agent-conventions.md" \
  && pass "T16f: auto-pilot bundles the Correction-to-enforcement section the summary cites" \
  || fail "T16f: the cited Correction-to-enforcement section is not in auto-pilot's bundle"

# --- T17: which review rules fired (issue #670) ------------------------------
# AC1: the run log records the IDs of the rules that produced findings. `[]`
# is a review with no rule hit and is kept; absent means no review ran.
rh_rec() { # $1 = raw JSON value for rules_hit
  printf '{"ts":"2026-01-01T00:00:00Z","issue":670,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":9,"verification":"full","duration_s":5,"rules_hit":%s}' "$1"
}
rc=0; out="$(rh_rec '[]' | python3 "$HELPER" --echo 2>/dev/null)" || rc=$?
if [ "$rc" = 0 ] && printf '%s' "$out" | grep -qF '"verification":"full","rules_hit":[],"duration_s":5'; then
  pass "T17a: an empty rules_hit is kept, right after verification"
else
  fail "T17a: empty rules_hit dropped or out of canonical order (exit $rc): $out"
fi
rc=0; out="$(rh_rec '["T1","C2","T1","SEC-2"]' | python3 "$HELPER" --echo 2>/dev/null)" || rc=$?
if [ "$rc" = 0 ] && printf '%s' "$out" | grep -qF '"rules_hit":["C2","SEC-2","T1"]'; then
  pass "T17b: rules_hit is sorted and deduplicated; a non-pack ID shape passes"
else
  fail "T17b: rules_hit not normalized (exit $rc): $out"
fi
max64="$(python3 -c 'import json; print(json.dumps(["T%d" % i for i in range(64)]))')"
rc=0; rh_rec "$max64" | python3 "$HELPER" --echo >/dev/null 2>&1 || rc=$?
if [ "$rc" = 0 ]; then
  pass "T17c: 64 entries are accepted"
else
  fail "T17c: 64 entries rejected (exit $rc)"
fi
over64="$(python3 -c 'import json; print(json.dumps(["T%d" % i for i in range(65)]))')"
for bad in '["t1"]' '"T1"' '[1]' '[true]' '{"T1":1}' '["T1\n"]' '[""]' '["1T"]' \
  '["A123456789012345678901234567890123"]' "$over64"; do
  rc=0; rh_rec "$bad" | python3 "$HELPER" --echo >/dev/null 2>&1 || rc=$?
  if [ "$rc" = 3 ]; then
    pass "T17d: gi-runlog rejects rules_hit=${bad:0:40} with exit 3"
  else
    fail "T17d: rules_hit=${bad:0:40} returned exit $rc, expected 3"
  fi
done
for absent in null none; do
  if [ "$absent" = null ]; then rec="$(rh_rec null)"; else
    rec='{"ts":"2026-01-01T00:00:00Z","issue":670,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":9}'; fi
  rc=0; out="$(printf '%s' "$rec" | python3 "$HELPER" --echo 2>/dev/null)" || rc=$?
  if [ "$rc" = 0 ] && ! printf '%s' "$out" | grep -qF rules_hit; then
    pass "T17e: a $absent rules_hit stays absent"
  else
    fail "T17e: a $absent rules_hit was written or rejected (exit $rc): $out"
  fi
done
has "$RUNLOG" '| `rules_hit` | array of strings | no |' "T17f: run-log schema documents rules_hit"
has "$RUNLOG" '`effort`, `rules_hit` — and the orchestrator' "T17f: schema lists rules_hit in the returned telemetry"
has "$REPO_ROOT/src/skills/issue-resolver/references/steps/step-4-qa.md" \
  'Add the leading `^[A-Z]+[0-9]+\b` token of each returned issue'"'"'s `description` to the run'"'"'s rule set, carried to Deliver as `rules_hit`.' \
  "T17g: resolver Step 4 gathers the rule ID of each review issue"
has "$RESOLVER_RUNLOG" '`[]` when QA ran and no issue carried a rule ID; omitted when Step 4 never ran.' \
  "T17g: resolver derives rules_hit: [] with no hit, omitted without QA"
has "$RESOLVER_RUNLOG" 'by the same rules, and `rules_hit`' "T17g: resolver returns rules_hit under --no-run-log"
for t17 in "$REPO_ROOT/src/skills/auto-pilot" "$REPO_ROOT/skills/auto-pilot"; do
  t17l="${t17#$REPO_ROOT/}"
  has "$t17/references/prompts/reviewer.md" '- rules_hit: the leading `^[A-Z]+[0-9]+\b` token of every issue description' \
    "T17h: $t17l reviewer reports the rule IDs of its findings"
  flat "$t17/references/phases/phase-3-4-review.md" | grep -qF '`rules_hit` (missing reads `[]`; for the run-log line only)' \
    && pass "T17i: $t17l Step 3.2 extracts rules_hit, missing reads []" \
    || fail "T17i: $t17l Step 3.2 does not extract rules_hit"
  flat "$t17/references/run-log.md" | grep -qF "**\`rules_hit\`** is the union of the resolver's returned list and *Step 3.2*'s: \`[]\` when either review ran with none; omitted when neither ran. Batch: primary line only." \
    && pass "T17j: $t17l run-log folds the resolver's and the review's rules_hit" \
    || fail "T17j: $t17l run-log lacks the rules_hit fold rule"
  has "$t17/references/explicit-list-mode.md" "primary issue's criteria; \`rules_hit\` likewise." \
    "T17k: $t17l batch writes rules_hit on the primary line only"
done
if [ "$(grep -cF -e '- rules_hit: your run-log rules_hit' "$SUBAGENT")" = "2" ]; then
  pass "T17l: both the Resolver and the Batch Resolver return rules_hit"
else
  fail "T17l: rules_hit is not in both resolver report-back lists"
fi
has "$REPO_ROOT/src/skills/auto-pilot/references/run-log.md" "merges the resolver's \`rules_hit\` with the review's" "T17m: auto-pilot run-log entry names rules_hit"

# --- T18: the first review verdict (issue #724) ------------------------------
# `first_review` is `pass` or `fail`, on an auto-pilot row that names its PR.
# Absent means no verdict was recorded; it is never written as null.
fr_rec() { # $1 = raw JSON value for first_review, $2 = skill, $3 = outcome, $4 = raw pr
  printf '{"ts":"2026-01-01T00:00:00Z","issue":724,"mode":"balanced","skill":"%s","outcome":"%s","pr":%s,"verification":"full","first_review":%s}' \
    "${2:-auto-pilot}" "${3:-merged}" "${4:-9}" "$1"
}
for good in pass fail; do
  rc=0; out="$(fr_rec "\"$good\"" | python3 "$HELPER" --echo 2>/dev/null)" || rc=$?
  if [ "$rc" = 0 ] && printf '%s' "$out" | grep -qF "\"pr\":9,\"first_review\":\"$good\",\"verification\":\"full\""; then
    pass "T18a: first_review=$good is kept, between pr and verification"
  else
    fail "T18a: first_review=$good dropped or out of canonical order (exit $rc): $out"
  fi
done
for bad in '"PASS"' '"passed"' '""' 'true' '1' '["pass"]'; do
  rc=0; fr_rec "$bad" | python3 "$HELPER" --echo >/dev/null 2>&1 || rc=$?
  if [ "$rc" = 3 ]; then
    pass "T18b: gi-runlog rejects first_review=$bad with exit 3"
  else
    fail "T18b: first_review=$bad returned exit $rc, expected 3"
  fi
done
rc=0; fr_rec '"pass"' issue-resolver success | python3 "$HELPER" --echo >/dev/null 2>&1 || rc=$?
[ "$rc" = 3 ] && pass "T18c: a resolver row may not carry first_review" \
  || fail "T18c: first_review on a resolver row returned exit $rc, expected 3"
rc=0; fr_rec '"pass"' auto-pilot failed null | python3 "$HELPER" --echo >/dev/null 2>&1 || rc=$?
[ "$rc" = 3 ] && pass "T18c: a row without a pr may not carry first_review" \
  || fail "T18c: first_review with pr null returned exit $rc, expected 3"
rc=0; out="$(fr_rec null issue-resolver success | python3 "$HELPER" --echo 2>/dev/null)" || rc=$?
if [ "$rc" = 0 ] && ! printf '%s' "$out" | grep -qF first_review; then
  pass "T18d: a null first_review stays absent, on any row"
else
  fail "T18d: a null first_review was written or rejected (exit $rc): $out"
fi
has "$RUNLOG" '| `first_review` | string | no | Auto-pilot rows only: the PR review'"'"'s first verdict on the PR'"'"'s first head.' \
  "T18e: run-log schema documents first_review"
has "$RUNLOG" '`pass` when the review returned `PASS` after one cycle with `issues_fixed` and `pre_pass_fixes` both 0, else `fail`.' \
  "T18e: the schema states the one meaning of pass"
for t18 in "$REPO_ROOT/src/skills/auto-pilot" "$REPO_ROOT/skills/auto-pilot"; do
  flat "$t18/references/phases/phase-3-4-review.md" | grep -qF 'Derive `first_review` by ' \
    && pass "T18f: ${t18#$REPO_ROOT/} Step 3.2 derives first_review for the run-log line" \
    || fail "T18f: ${t18#$REPO_ROOT/} Step 3.2 does not derive first_review"
done

echo ""
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"
echo "  Results: $PASS passed, $FAIL failed"

if [ "$FAIL" -gt 0 ]; then
  exit 1
else
  echo "  ✓ All tests passed"
  exit 0
fi
