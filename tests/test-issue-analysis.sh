#!/usr/bin/env bash
# test-issue-analysis.sh — Validate the /issue-analysis persisted JSON schema
# and view-mode contract (issue #200, epic #182 Phase 2).
#
# This is a documentation/contract test in the same style as
# tests/test-runs-jsonl.sh: it greps the authored src/ sources
# (SKILL.source.md + references/output-and-persist.md) and asserts the
# documented `.idd/analysis-<N>.json` schema is internally consistent and
# that the view-mode prerequisites match the corrected contract (#207
# corrected the analysis JSON `summary` key placement and the view-mode
# prerequisites). It does NOT call the GitHub API or run the skill (no network).
#
# Usage: bash tests/test-issue-analysis.sh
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

has() {
  # $1 = file, $2 = pattern, $3 = label
  if grep -qF -e "$2" "$1" 2>/dev/null; then
    pass "$3"
  else
    fail "$3 (missing: '$2' in ${1#$REPO_ROOT/})"
  fi
}

echo "◆ /issue-analysis analysis-<N>.json Tests (issue #200)"
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"

SKILL="$REPO_ROOT/src/skills/issue-analysis/SKILL.source.md"
PERSIST="$REPO_ROOT/src/skills/issue-analysis/references/output-and-persist.md"
# View mode and the edge cases are conditional at run time, so their detail
# lives in references the body points to.
VIEW="$REPO_ROOT/src/skills/issue-analysis/references/view-mode.md"
EDGE="$REPO_ROOT/src/skills/issue-analysis/references/edge-cases.md"

# --- T1: both sources exist -------------------------------------------------
if [ -f "$SKILL" ]; then
  pass "T1: issue-analysis SKILL.source.md exists"
else
  fail "T1: issue-analysis SKILL.source.md missing"
fi
if [ -f "$PERSIST" ]; then
  pass "T1: output-and-persist.md reference exists"
else
  fail "T1: output-and-persist.md reference missing"
fi

# --- T2: canonical persistence target (per-issue filename) ------------------
# Both the SKILL and its persist reference name the same per-issue output file.
has "$SKILL"   ".idd/analysis-" "T2: SKILL persists to .idd/analysis-<N>.json"
has "$PERSIST" ".idd/analysis-" "T2: persist reference names .idd/analysis-<N>.json"

# --- T3: top-level schema keys ----------------------------------------------
# These live in the schema body + field-reference table (stable contract; not
# illustrative values, so #201 example churn does not touch them).
for key in version timestamp source issue research_status extraction \
           affected_files analysis options recommended_option \
           overall_complexity overall_risk history cross_references \
           scan_stats git_state decision_record; do
  has "$PERSIST" "$key" "T3: schema names top-level key '$key'"
done

# --- T4: analysis.summary key (#207 corrected the summary key) --------------
# The one-paragraph analysis summary lives under `analysis.summary`. Assert
# both the SKILL (which lifts analysis.summary into the decision record) and
# the schema field table define it, so the corrected key placement is pinned.
has "$PERSIST" "analysis.summary" "T4: schema field table defines analysis.summary"
has "$PERSIST" "One-paragraph analysis summary" "T4: schema documents the analysis.summary field"
# The SKILL owns the decision-record lift that reads analysis.summary; the
# field itself is defined in the persist reference (#207 corrected its
# placement there). Assert the SKILL names the `analysis` structure and the
# `root_cause` field it lifts FROM analysis.summary — the stable cross-skill
# contract — rather than re-stating the dotted field path.
has "$SKILL"   "root_cause"       "T4: SKILL documents the root_cause lift (from analysis.summary)"
has "$SKILL"   "\`analysis\`"      "T4: SKILL names the analysis result structure"

# --- T5: decision_record contract (stable five labels) ----------------------
# The five core decision-record fields are string-matched downstream, so their
# names are a stable cross-skill contract. Assert all five in both sources.
for dr in root_cause options_considered options_rejected \
          selected_option residual_risk; do
  has "$PERSIST" "$dr" "T5: schema defines decision_record.$dr"
  has "$SKILL"   "$dr" "T5: SKILL names decision_record field '$dr'"
done

# --- T6: git_state pins the analysis to a commit ----------------------------
for gs in branch commit_sha commit_sha_short captured_at; do
  has "$PERSIST" "$gs" "T6: schema defines git_state.$gs"
done
has "$SKILL" "git_state" "T6: SKILL documents git_state pinning"

# --- T7: view-mode prerequisites (#207 corrected the view-mode contract) ----
# View mode reads ONLY the local cached JSON — no gh, no API calls, no writes.
# These are the corrected prerequisites the test must pin.
has "$SKILL" "view"                  "T7: SKILL documents view mode"
has "$SKILL" "no gh required"        "T7: view mode needs only local file access (no gh)"
has "$SKILL" "instead of Steps 1-9" "T7: view mode skips the analysis pipeline"
has "$SKILL" "references/view-mode.md" "T7: SKILL points view mode at its reference"
has "$VIEW" "replaces the analysis pipeline" "T7: the view-mode reference replaces the pipeline"
has "$SKILL" "never writes"          "T7: view mode never writes to the file"
has "$SKILL" "makes API calls"       "T7: view mode makes no API calls"
# View mode re-reads the cached per-issue JSON.
has "$SKILL" "cached analysis"       "T7: view mode renders the cached analysis"

# --- T8: full analysis overwrites the cache silently ------------------------
has "$EDGE" "overwrite it silently" "T8: a fresh full analysis overwrites the cache silently"

# --- T9: the documented JSON example satisfies its consumer relationships ---
if python3 - "$PERSIST" <<'PY'
import copy
import json
import re
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text()
schema = text.split("### JSON Schema", 1)[1]
data = json.loads(schema.split("```json\n", 1)[1].split("\n```", 1)[0])

def coherent(value):
    options = value["options"]
    numbers = [option["number"] for option in options]
    selected = value["recommended_option"]
    record = value["decision_record"]
    if numbers != list(range(1, len(options) + 1)) or selected not in numbers:
        return False
    option = options[selected - 1]
    return (
        record["options_considered"] == [
            {"number": item["number"], "name": item["name"]} for item in options
        ]
        and record["selected_option"] == {
            key: option[key] for key in ("number", "name", "summary")
        }
        and sorted(item["number"] for item in record["options_rejected"])
        == [number for number in numbers if number != selected]
        and value["overall_complexity"] == option["complexity"]
        and value["overall_risk"] == option["risk"]
        and value["timestamp"] == value["git_state"]["captured_at"]
    )

assert coherent(data), "schema example contradicts its options or timestamps"
assert re.fullmatch(r"[0-9a-f]{40}", data["git_state"]["commit_sha"])
assert data["git_state"]["commit_sha_short"] == data["git_state"]["commit_sha"][:7]
assert "reproduction" not in data["decision_record"], "analysis must not invent resolver evidence"
invalid = copy.deepcopy(data)
invalid["decision_record"]["selected_option"]["number"] = 99
assert not coherent(invalid), "check must reject selection of a missing option"
PY
then
  pass "T9: schema example has coherent option selection and provenance"
else
  fail "T9: schema example contradicts its consumer contract"
fi

# --- T10: report and cache validation rules remain part of the skill --------
# Report-understanding grading is maintainer material: it lives in
# evals/report-understanding.md, not in the runtime reference (#630).
EVAL_RU="$REPO_ROOT/evals/report-understanding.md"
has "$EVAL_RU" "## issue-analysis" "T10: the eval grading guide has an issue-analysis section"
for criterion in "Result is findable" "Facts and assumptions are separate" \
                 "Claims are traceable" "Next decision is clear"; do
  has "$EVAL_RU" "$criterion" "T10: eval grading guide covers $criterion"
done
has "$EVAL_RU" "unconfirmed" "T10: absent human feedback does not imply understanding"
if grep -qF "Evaluate report understanding" "$PERSIST"; then
  fail "T10: output-and-persist.md still carries eval-grading criteria"
else
  pass "T10: output-and-persist.md carries no eval-grading criteria"
fi
has "$PERSIST" "Atomically replace" "T10: new analysis replaces cache only after validation"
has "$PERSIST" 'Do not print `Saved:`' "T10: failed persistence cannot claim a saved result"
has "$VIEW" "Validate analysis data" "T10: view mode validates cached data before rendering"

# --- T11: examples show the current report shape (#631) ----------------------
# Examples set the output shape more strongly than prose, so the full-flow
# example must carry the Decision Record and every example run the footer.
EXAMPLES="$REPO_ROOT/src/skills/issue-analysis/references/examples.md"
has "$EXAMPLES" "◆ Decision Record" "T11: full-flow example renders the Decision Record"
has "$EXAMPLES" "Analyzed at:        main @ " "T11: example pins the analysis to a commit"
has "$EXAMPLES" "Run stats   elapsed" "T11: examples end with the run-stats footer"
if grep -qF "extracted from SKILL.md" "$EXAMPLES"; then
  fail "T11: examples.md still narrates its history"
else
  pass "T11: examples.md carries no history phrase"
fi

echo ""
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"
echo "  Results: $PASS passed, $FAIL failed"

if [ "$FAIL" -gt 0 ]; then
  exit 1
else
  echo "  ✓ All tests passed"
  exit 0
fi
