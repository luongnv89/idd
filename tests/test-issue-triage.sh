#!/usr/bin/env bash
# test-issue-triage.sh — Validate the /issue-triage persisted triage.json schema
# and view-mode contract (issue #200, epic #182 Phase 2).
#
# This is a documentation/contract test in the same style as
# tests/test-runs-jsonl.sh and tests/test-projects-sync.sh: it greps the
# authored src/ sources (SKILL.source.md + references/) and asserts the skill's
# documented triage.json schema is internally consistent — the persisted JSON
# keys and the status enum must agree across the SKILL source, its
# output-and-persist reference, and the field-reference table. It does NOT call
# the GitHub API or run the skill (no network).
#
# The review (#200 AC1) flagged a schema-contradiction; #205 corrected the
# triage.json `summary` key and the status enum. These assertions pin the
# CORRECTED, internally-consistent contract so a future divergence fails here.
#
# Usage: bash tests/test-issue-triage.sh
# Returns: exit 0 if all tests pass, exit 1 on any failure.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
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

has_near() {
  # Proximity assertion: $3 must appear within $4 lines AFTER the first
  # occurrence of anchor $2. Used for the #244 sync-gate carve-out — a plain
  # whole-file grep would pass on a doc that mentions auto mode somewhere else
  # entirely, which is exactly the bug (a gate with no defined auto behavior).
  # $1 = file, $2 = anchor, $3 = needle, $4 = window (lines), $5 = label
  local f="$1" anchor="$2" needle="$3" win="$4" label="$5" ln
  # `|| true` is required: under `set -euo pipefail` a missing anchor makes
  # grep exit 1, which would kill the whole suite before the check below runs.
  ln="$(grep -nF -e "$anchor" "$f" 2>/dev/null | head -1 | cut -d: -f1 || true)"
  if [ -z "$ln" ]; then
    fail "$label (anchor not found: '$anchor' in ${f#$REPO_ROOT/})"
    return
  fi
  if sed -n "${ln},$((ln + win))p" "$f" | grep -qF -e "$needle"; then
    pass "$label"
  else
    fail "$label (no '$needle' within $win lines of '$anchor' in ${f#$REPO_ROOT/})"
  fi
}

# grep helper: assert a fixed-string pattern exists in a file.
# -e guards patterns that begin with '-' from being parsed as grep options.
has() {
  # $1 = file, $2 = pattern, $3 = label
  if grep -qF -e "$2" "$1" 2>/dev/null; then
    pass "$3"
  else
    fail "$3 (missing: '$2' in ${1#$REPO_ROOT/})"
  fi
}

# assert a pattern is ABSENT from a file.
lacks() {
  # $1 = file, $2 = pattern, $3 = label
  if grep -qF -e "$2" "$1" 2>/dev/null; then
    fail "$3 (unexpected: '$2' in ${1#$REPO_ROOT/})"
  else
    pass "$3"
  fi
}

echo "◆ /issue-triage triage.json schema Tests (issue #200)"
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"

SKILL="$REPO_ROOT/src/skills/issue-triage/SKILL.source.md"
PERSIST="$REPO_ROOT/src/skills/issue-triage/references/output-and-persist.md"
# Steps 3-7 (the scripted run and the payload it persists) live in the step
# reference the body points to at Step 3.
ORDER="$REPO_ROOT/src/skills/issue-triage/references/order-and-priority.md"

# --- T1: both sources exist -------------------------------------------------
if [ -f "$SKILL" ]; then
  pass "T1: issue-triage SKILL.source.md exists"
else
  fail "T1: issue-triage SKILL.source.md missing"
fi
if [ -f "$PERSIST" ]; then
  pass "T1: output-and-persist.md reference exists"
else
  fail "T1: output-and-persist.md reference missing"
fi

# --- T2: canonical persistence target -------------------------------------
# Both the SKILL and its persist reference name the same output file.
has "$SKILL"   ".idd/triage.json" "T2: SKILL persists to .idd/triage.json"
has "$PERSIST" ".idd/triage.json" "T2: persist reference names .idd/triage.json"

# --- T3: top-level keys consistent between SKILL and schema ----------------
# The SKILL Step 9 line enumerates the top-level keys; the persist reference
# defines the JSON body + field-reference table. Assert the SAME key set is
# named in BOTH places, so a future divergence fails here (not a
# word-appears-somewhere pass).
has "$SKILL" "references/order-and-priority.md" "T3: SKILL points Step 3 at the scripted-run reference"
for key in version updated source analyzed_count issues summary history; do
  has "$ORDER"   "$key" "T3: SKILL names top-level key '$key'"
  has "$PERSIST" "$key" "T3: schema names top-level key '$key'"
done

# --- T4: summary sub-keys consistent (#205 corrected the `summary` key) -----
# These are the persisted `summary.*` fields. Grep the unquoted tokens — they
# appear both in the SKILL Step 9 summary-key list and in the schema body +
# field table. Assert the same sub-key set in both sources.
for subkey in parallel_groups stale_count stale_threshold_days \
              potentially_fixed_count suggested_order circular_deps; do
  has "$ORDER"   "$subkey" "T4: SKILL names summary sub-key '$subkey'"
  has "$PERSIST" "$subkey" "T4: schema names summary sub-key '$subkey'"
done

# --- T5: per-issue keys defined in the schema -------------------------------
# issues[] entry keys — these live in the schema body + field-reference table.
for ikey in number title type priority blocks blocked_by status \
            stale_days labels affected_files updated_at potentially_fixed_by; do
  has "$PERSIST" "$ikey" "T5: schema defines issues[].$ikey"
done

# --- T6: status enum internally consistent ----------------------------------
# The AUTHORITATIVE quoted status enum lives in the schema field-reference
# table (issues[].status). Assert all four states are named there as quoted
# JSON values. The SKILL Step 5 writes DISPLAY forms (e.g. `blocked #N`,
# `stale (Nd)`), so assert the SKILL names the SAME four bare state words —
# never grep the quoted "stale" against the SKILL (it isn't there).
for state in ready blocked stale maybe-fixed; do
  has "$PERSIST" "\"$state\"" "T6: schema status enum includes quoted \"$state\""
  has "$ORDER"   "$state"     "T6: SKILL Step 5 status list names '$state'"
done

# --- T7: single consistent `summary` key (no drift back to a renamed key) ---
# #205 corrected the persisted key to `summary`. Guard against a regression to
# a differently-named container (e.g. `stats`/`summary_block`) by asserting the
# schema body carries the `"summary"` object key exactly.
has "$PERSIST" "\"summary\"" "T7: schema body uses the corrected \"summary\" object key"

# --- T8: view-mode / cache contract -----------------------------------------
# Default view mode renders the cached JSON; full re-analysis only on
# `/issue-triage update`. This is the documented read/write boundary.
has "$SKILL" "view mode"           "T8: SKILL documents default view mode"
has "$SKILL" "/issue-triage update" "T8: SKILL documents update-only re-analysis"

# --- T9: overwrite semantics (history is one entry per run) -----------------
has "$PERSIST" "overwrites the entire file" "T9: full re-triage overwrites the file"

# --- T10: auto-mode carve-out at the repo-sync gate (#244) ------------------
# `Sync now? [Y/n]` was the only gate in this skill, and it had no defined
# non-interactive behavior — which made /issue-triage unusable unattended. The
# carve-out must sit AT the gate and cite the single authoritative convention
# doc; the interactive prompt must stay unchanged.
AUTOMODE="$REPO_ROOT/docs/auto-mode.md"

if [ -f "$AUTOMODE" ]; then
  pass "T10: docs/auto-mode.md (single authoritative convention) exists"
else
  fail "T10: docs/auto-mode.md missing"
fi
has "$AUTOMODE" '`--auto` flag'          "T10: auto-mode doc defines the --auto signal"
has "$AUTOMODE" "IDD_AUTO_MODE=1"         "T10: auto-mode doc defines the IDD_AUTO_MODE=1 signal"
has "$AUTOMODE" "caller provenance"       "T10: doc rules on caller-provenance detection"

has "$SKILL" "--auto"                       "T10: SKILL documents the --auto modifier"
has "$SKILL" "docs/auto-mode.md"            "T10: SKILL cites the authoritative auto-mode doc"
has "$SKILL" "references/docs/auto-mode.md" "T10: auto-mode doc is in the precheck list"

# The sync procedure runs only before an update, so it lives in the repo-sync
# reference the body points to.
SYNC_REF="$REPO_ROOT/src/skills/issue-triage/references/repo-sync.md"
has "$SKILL" "references/repo-sync.md" "T10: SKILL points the update sync at its reference"
has_near "$SYNC_REF" "Sync now? [Y/n]" "Auto mode" 40 \
  "T10: repo-sync gate has an auto-mode carve-out"
has_near "$SYNC_REF" "Sync now? [Y/n]" \
  "⚠ Auto mode: sync confirmation skipped" 40 \
  "T10: sync carve-out logs a ⚠ instead of prompting"
has_near "$SYNC_REF" "Sync now? [Y/n]" "stash-first sync immediately" 40 \
  "T10: auto mode syncs without asking (interactive default is Y)"

# Interactive behavior unchanged (#244 AC4). Anchor on the prompt BLOCK, not on
# the prompt string: `Sync now? [Y/n]` now also appears quoted inside the
# carve-out ("Do not show the `Sync now? [Y/n]` prompt"), so a bare whole-file
# grep would stay green even if the interactive gate were deleted.
has_near "$SYNC_REF" "Your branch may be behind the remote" "Sync now? [Y/n]" 10 \
  "T10: interactive sync prompt still in its recommendation block"
has "$SYNC_REF" "If the user declines the prompt, proceed without syncing." \
  "T10: interactive decline path unchanged"

# --- T11: examples show the current report shape (#631) ----------------------
# Examples set the output shape more strongly than prose: every run shows (or
# points to) the Final Report and the run-stats footer, the cached view fires
# the >24 hours age line, and a blocked issue is never shown `ready`.
EXAMPLES="$REPO_ROOT/src/skills/issue-triage/references/examples.md"
has "$EXAMPLES" "◆ Issue Triage — 4 issues analyzed" "T11: first-run example prints the Final Report"
has "$EXAMPLES" "◆ Issue Triage — cached" "T11: cached-view example prints the cached Final Report"
has "$EXAMPLES" "○ Report is 3d 2h old (>24 hours)." "T11: cached-view example fires the >24 hours age line"
has "$EXAMPLES" "Run stats   elapsed" "T11: examples end with the run-stats footer"
lacks "$EXAMPLES" "Issues may have changed." "T11: no update-suggestion wording outside the contract"
# A maybe-fixed issue still counts as stale (#3 is 28d old), so the
# explicit-update example must print the Stale line; a whole-file grep would
# pass on the first-run example alone.
update_ex="$(awk '/^## Example: Explicit update/{f=1;next} /^## Example:/{f=0} f' "$EXAMPLES")"
if grep -qF -e "  ⚠  Stale: 1 issue (>14 days inactive)" <<<"$update_ex"; then
  pass "T11: explicit-update example prints the Stale line beside Maybe fixed"
else
  fail "T11: explicit-update example omits the Stale line while #3 is stale"
fi
# The issue column is the first one after the row number; #9 also appears in
# #5's Blocks column, which must not count as #9's own row.
row9="$(grep -E '^ *[0-9]+ +│ #9 ' "$EXAMPLES" || true)"
if [ -n "$row9" ] && ! grep -qv "blocked #5" <<<"$row9"; then
  pass "T11: #9 is shown blocked by #5 in the circular-dependency example"
else
  fail "T11: #9 row is not 'blocked #5' while #5 blocks it: $row9"
fi

echo ""
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"
echo "  Results: $PASS passed, $FAIL failed"

if [ "$FAIL" -gt 0 ]; then
  exit 1
else
  echo "  ✓ All tests passed"
  exit 0
fi
