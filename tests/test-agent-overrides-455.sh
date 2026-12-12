#!/usr/bin/env bash
# test-agent-overrides-455.sh — per-role spawn overrides wired into every
# spawn site (issue #455).
#
# docs/agent-overrides.md is the single home of the rule that applies
# `agents.model.<role>` / `agents.effort.<role>` when a skill spawns a
# subagent. Asserts:
#   1. the doc states the per-spawn rule, the fallback ladder, the
#      "spawn failure only" rule, the gate-untouched rule and the precedence
#      over the advisory tier;
#   2. each spawning skill bundles the doc, lists it in its precheck, and its
#      bundled config excerpt carries the `agents` section;
#   3. every listed spawn site cites the rule and names its real role(s) —
#      including the parallel-lane and ui-reviewer sites (#462) — auto-pilot's
#      four spawn blocks are keyed to the three autopilot-* roles, and every
#      role cited anywhere in src/ or docs/ is one of the schema's 11 roles;
#   4. with no `agents` section the bundled resolver yields null for every
#      role and no documented spawn call carries a `model` argument;
#   5. the "never set subagent_type" prohibition text is unchanged.
#
# Usage: bash tests/test-agent-overrides-455.sh
# Returns: exit 0 if all checks pass, exit 1 on failure
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DOC="$ROOT/docs/agent-overrides.md"
WORKFLOW="$ROOT/.github/workflows/dist-check.yml"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

PASS=0
FAIL=0
pass() { echo "  ✓ $1"; PASS=$((PASS + 1)); }
fail() { echo "  ✗ $1"; FAIL=$((FAIL + 1)); }
# has <label> <file> <fixed-string>
has() { if grep -qF -- "$3" "$2"; then pass "$1"; else fail "$1 — missing: $3"; fi; }

echo "◆ per-role agent overrides at every spawn site (#455)"
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"

[ -f "$DOC" ] || { echo "  ✗ missing $DOC"; exit 1; }

BUILD="$TMP/build"
if bash "$ROOT/scripts/build.sh" --out "$BUILD" --quiet >"$TMP/build.log" 2>&1; then
  pass "T0 build passes"
else
  fail "T0 build failed: $(tail -5 "$TMP/build.log")"
  echo ""; echo "  Passed: $PASS  Failed: $FAIL"; exit 1
fi
OUT="$BUILD/skills"

# ─── T1: the doc states every rule ──────────────────────────────────────────
has "T1a per-spawn rule: null passes nothing"   "$DOC" 'Pass nothing'
has "T1b per-spawn rule: verbatim value"        "$DOC" '**verbatim**'
has "T1c model unsupported line"                "$DOC" '○ {role}: model override not supported here — inheriting'
has "T1d effort prompt line"                    "$DOC" 'Thinking effort: {value}'
has "T1e fallback ladder: rejected spawn"       "$DOC" "⚠ {role}: spawn with model '{x}' failed — retrying with main agent config"
has "T1f fallback ladder: no Agent tool"        "$DOC" '○ agents: no subagent tool — overrides ignored'
has "T1g spawn failure only"                    "$DOC" '**Spawn failure only.**'
has "T1h never on output quality"               "$DOC" 'never on output quality'
has "T1i safety gates untouched"                "$DOC" '**Safety gates.**'
has "T1j precedence over the advisory tier"     "$DOC" 'A configured model **wins** over the advisory'
has "T1k tracker line"                          "$DOC" '· model: {x} → inherited'
# doc→doc references are full URLs: a bare token would add a bundling edge.
if grep -E '(^|[^/A-Za-z0-9_-])docs/[a-z-]+\.md' "$DOC" >/dev/null; then
  fail "T1l bare docs/X.md token in agent-overrides.md"
else
  pass "T1l no bare docs/X.md token (no extra bundling edge)"
fi

# ─── T2: bundling, precheck and config excerpt ──────────────────────────────
SKILLS="issue-resolver issue-pr-review issue-analysis issue-triage issue-creator auto-pilot"
for s in $SKILLS; do
  d="$OUT/$s"
  if grep -qF '## Fallback ladder' "$d/references/docs/agent-overrides.md" 2>/dev/null; then
    pass "T2a $s bundles agent-overrides.md"
  else
    fail "T2a $s does not bundle agent-overrides.md"
  fi
  has "T2b $s precheck lists the doc" "$d/SKILL.md" 'references/docs/agent-overrides.md'
  if grep -q '^agents:' "$d/references/docs/config-schema.md"; then
    pass "T2c $s config excerpt carries agents"
  else
    fail "T2c $s config excerpt lacks the agents section"
  fi
  if cmp -s "$d/references/docs/agent-overrides.md" "$ROOT/skills/$s/references/docs/agent-overrides.md"; then
    pass "T2d $s committed skills/ copy matches a fresh build"
  else
    fail "T2d $s committed skills/ copy is stale or missing"
  fi
done

# ─── T3: every spawn site cites the rule for its role ───────────────────────
# site <label> <built file> <role>...
site() {
  local label="$1" file="$2"; shift 2
  has "$label cites the rule" "$file" 'references/docs/agent-overrides.md'
  for role in "$@"; do
    has "$label names agents.model.$role" "$file" "agents.model.$role"
  done
}
# named <label> <built file> <role>...: a site that cites the rule through the
# `<role>` placeholder must still spell out, in backticks, each real role it
# spawns — the placeholder alone would pass with the role list deleted (#462).
named() {
  local label="$1" file="$2"; shift 2
  site "$label" "$file" '<role>'
  for role in "$@"; do
    has "$label names role $role" "$file" "\`$role\`"
  done
}
RESOLVER_ROLES="codebase-researcher synthesizer implementer code-reviewer ui-reviewer fixer"
# shellcheck disable=SC2086
named "T3a resolver SKILL.md"        "$OUT/issue-resolver/references/pipeline-steps.md" $RESOLVER_ROLES
# shellcheck disable=SC2086
named "T3b resolver pipeline-steps"  "$OUT/issue-resolver/references/pipeline-steps.md" $RESOLVER_ROLES
named "T3c pr-review SKILL.md"       "$OUT/issue-pr-review/references/steps/step-3-analyze.md" code-reviewer fixer ui-reviewer
site "T3d pr-review loop mechanics" "$OUT/issue-pr-review/references/review-loop-mechanics.md" code-reviewer fixer
site "T3e analysis subagent-steps"  "$OUT/issue-analysis/references/subagent-steps.md" codebase-researcher synthesizer
site "T3f triage detection"         "$OUT/issue-triage/references/detection.md" issue-relationship-scanner
site "T3g creator SKILL.md"         "$OUT/issue-creator/SKILL.md" duplicate-detector
# #462: the spawn sites that had no local pointer to the rule.
site "T3h auto-pilot parallel lanes" "$OUT/auto-pilot/references/phases/phase-2-resolve.md" autopilot-resolver
site "T3n pr-review ui mechanics"    "$OUT/issue-pr-review/references/ui-review-mechanics.md" ui-reviewer
# ui-review.md is a runtime doc: it names the role's keys but must not cite the
# rule's doc by bare token (that would add a doc→doc bundling edge).
UIDOC="$ROOT/docs/ui-review.md"
has "T3o ui-review.md names agents.model.ui-reviewer"  "$UIDOC" 'agents.model.ui-reviewer'
has "T3o ui-review.md names agents.effort.ui-reviewer" "$UIDOC" 'agents.effort.ui-reviewer'
if grep -qF 'agent-overrides.md' "$UIDOC"; then
  fail "T3o ui-review.md cites agent-overrides.md (a doc→doc bundling edge)"
else
  pass "T3o ui-review.md adds no doc→doc bundling edge"
fi

# #611: the role of each spawn lives in one table in spawning.md, one row per
# prompt file, instead of a parameter block repeated in every prompt.
AP="$OUT/auto-pilot/references/spawning.md"
has "T3i auto-pilot spawns cite the rule" "$AP" 'references/docs/agent-overrides.md'
role_of() { grep -F "| \`references/prompts/$1.md\` |" "$AP" | grep -oE '`autopilot-[a-z]+`' | head -1; }
[ "$(role_of resolver)" = '`autopilot-resolver`' ] && [ "$(role_of batch-resolver)" = '`autopilot-resolver`' ] \
  && pass "T3j resolver + batch resolver keyed to autopilot-resolver" \
  || fail "T3j resolver/batch resolver roles: $(role_of resolver) / $(role_of batch-resolver)"
[ "$(role_of reviewer)" = '`autopilot-reviewer`' ] \
  && pass "T3k reviewer keyed to autopilot-reviewer" || fail "T3k reviewer role: $(role_of reviewer)"
[ "$(role_of analyzer)" = '`autopilot-analyzer`' ] \
  && pass "T3l analyzer keyed to autopilot-analyzer" || fail "T3l analyzer role: $(role_of analyzer)"
n_files="$(ls "$OUT/auto-pilot/references/prompts/"*.md 2>/dev/null | wc -l | tr -d ' ')"
n_rows="$(grep -cE '^\| [^|]+ \| `references/prompts/[a-z-]+\.md` \|.*`autopilot-[a-z]+`' "$AP" || true)"
[ "$n_files" -gt 0 ] && [ "$n_rows" -eq "$n_files" ] \
  && pass "T3m every spawn prompt file has a role row" || fail "T3m $n_rows role rows for $n_files prompt files"

# ─── T4: nothing configured → the same call as before ───────────────────────
mkdir -p "$TMP/repo"
for s in $SKILLS; do
  if (cd "$TMP/repo" && python3 "$OUT/$s/references/scripts/gi-config.py") >"$TMP/cfg.json" 2>"$TMP/cfg.err" \
     && python3 - "$TMP/cfg.json" <<'PY'
import json, sys
cfg = json.load(open(sys.argv[1]))["config"]
keys = [k for k in cfg if k.startswith("agents.")]
sys.exit(0 if len(keys) == 24 and all(cfg[k] is None for k in keys) else 1)
PY
  then pass "T4a $s bundled resolver: all 24 agents.* keys null by default"
  else fail "T4a $s bundled resolver did not yield 24 null agents.* keys: $(head -3 "$TMP/cfg.err")"
  fi
done
# No documented spawn call passes a model: the override is prose beside it.
# docs/ and the shared agents document spawn calls too (e.g. docs/ui-review.md).
if grep -rnE '^\s*(model|effort)\s*=' "$ROOT/src/skills" "$ROOT/src/internal-skills" \
     "$ROOT/src/shared/agents" "$ROOT/docs" --include='*.md' >"$TMP/modelargs" 2>/dev/null; then
  fail "T4b a documented Agent() call carries a model/effort argument: $(head -2 "$TMP/modelargs")"
else
  pass "T4b no documented Agent() call carries a model/effort argument"
fi
has "T4c doc: null is byte-for-byte today's call" "$DOC" 'byte-for-byte'

# ─── T4d: every cited role is a schema role (#462) ──────────────────────────
# The schema's roles are whatever the resolver emits; a role cited at a spawn
# site but absent from the schema would resolve to nothing, silently.
python3 - "$TMP/cfg.json" > "$TMP/schema-roles" <<'PY'
import json, sys
cfg = json.load(open(sys.argv[1]))["config"]
print("\n".join(sorted({k.split(".", 2)[2] for k in cfg if k.startswith("agents.")} - {"default"})))
PY
[ "$(wc -l < "$TMP/schema-roles" | tr -d ' ')" -eq 11 ] \
  && pass "T4d schema declares 11 roles" || fail "T4d schema role count: $(wc -l < "$TMP/schema-roles")"
{
  grep -rhoE 'agents\.(model|effort)\.[a-z][a-z0-9-]*' "$ROOT/src" "$ROOT/docs"/*.md \
    --include='*.md' --include='*.yml' | sed -E 's/^agents\.(model|effort)\.//'
  grep -rhoE 'effort: role `[a-z][a-z0-9-]*`' "$ROOT/src/skills" --include='*.md' \
    | sed -E 's/.*`([^`]*)`/\1/'
} | sort -u | grep -vx 'default' > "$TMP/cited-roles" || true
[ -s "$TMP/cited-roles" ] && pass "T4d spawn sites cite at least one role" || fail "T4d no cited roles found"
STRAY="$(grep -vxFf "$TMP/schema-roles" "$TMP/cited-roles" || true)"
if [ -z "$STRAY" ]; then
  pass "T4d every cited role is a schema role ($(wc -l < "$TMP/cited-roles" | tr -d ' ') cited)"
else
  fail "T4d cited role(s) not in the schema: $(echo "$STRAY" | tr '\n' ' ')"
fi

# ─── T5: the subagent_type prohibition text is unchanged ────────────────────
has "T5a resolver prohibition"       "$OUT/issue-resolver/references/pipeline-steps.md" 'Role, description and prompt file change per step. **Do NOT set `subagent_type`**:'
has "T5b resolver call comment"      "$OUT/issue-resolver/references/pipeline-steps.md" '  # never subagent_type — the default general-purpose agent, not "code-reviewer"'
has "T5c pr-review prohibition"      "$OUT/issue-pr-review/references/steps/step-3-analyze.md" 'both spawn with the default general-purpose agent (do NOT set `subagent_type`)'
RLM="$OUT/issue-pr-review/references/review-loop-mechanics.md"
[ "$(grep -cF -- '# do NOT set subagent_type — default general-purpose agent, not a custom "code-reviewer" type' "$RLM")" -eq 2 ] \
  && pass "T5d loop mechanics: both reviewer comments" || fail "T5d reviewer prohibition comments changed"
has "T5e loop mechanics: fixer comment" "$RLM" '# do NOT set subagent_type — default general-purpose agent, not a custom "fixer" type'
has "T5f auto-pilot prohibition paragraph" "$AP" '**Never set `subagent_type`.** Every subagent below is spawned with the default general-purpose agent, so pass no `subagent_type` parameter to the Agent tool.'
# #611: the four prompt files carry no Agent-tool parameters at all, so none can set one.
n_prompts="$(ls "$OUT/auto-pilot/references/prompts/"*.md 2>/dev/null | wc -l | tr -d ' ')"
[ "$n_prompts" -eq 4 ] && ! grep -qF 'subagent_type' "$OUT/auto-pilot/references/prompts/"*.md \
  && pass "T5g auto-pilot: four prompt files, none sets subagent_type" || fail "T5g auto-pilot prompt files changed"
has "T5h phase-2 prohibition" "$OUT/auto-pilot/references/phases/phase-2-resolve.md" 'do NOT set `subagent_type`'
has "T5i conventions prohibition" "$ROOT/docs/shared-agent-conventions.md" '**Do NOT set `subagent_type`** — always use the default general-purpose agent.'

# ─── T6: registration and doc count ─────────────────────────────────────────
has "T6a registered in dist-check.yml" "$WORKFLOW" 'bash tests/test-agent-overrides-455.sh'
has "T6b CLAUDE.md counts 17 runtime docs" "$ROOT/CLAUDE.md" 'all 17 bundled by the closure'
has "T6c CLAUDE.md lists the doc" "$ROOT/CLAUDE.md" '`agent-overrides.md`'

echo ""
echo "  Passed: $PASS  Failed: $FAIL"
[ "$FAIL" -eq 0 ]
