#!/usr/bin/env bash
# test-agent-text-rules.sh — rules that CLAUDE.md, AGENTS.md and docs/DEVELOPMENT.md
# used to state as prose, now decided by a check (agent text audit).
#
#   T1  no skill invokes a bundled script as ./references/scripts/<name>.py;
#   T2  every skill has its own references/error-messages.md;
#   T3  the marketplace entry never sets "strict": false;
#   T4  issue-creator templates: marker, standard sections, Reporter Context,
#       no codebase-analysis sections;
#   T5  Python is stdlib-only and the repo has no third-party package manifest;
#   T6  every skill whose sources cite gi-config.py prints the exact first-run
#       hint in its SKILL.source.md.
#
# Usage: bash tests/test-agent-text-rules.sh
# Returns: exit 0 if all checks pass, exit 1 on failure
set -uo pipefail

ROOT="${IDD_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
PASS=0
FAIL=0
pass() { echo "  ✓ $1"; PASS=$((PASS + 1)); }
fail() { echo "  ✗ $1"; FAIL=$((FAIL + 1)); }

# ── T1: python3 references/scripts/<name>.py, never ./references/scripts/ ──
# Zip and tar installs (and some npx-style copies) drop the exec bit; the
# committed 0755 is a human convenience, not a runtime guarantee.
hits="$(grep -rnF -- './references/scripts/' "$ROOT/src" "$ROOT/skills" 2>/dev/null || true)"
if [ -z "$hits" ]; then
  pass "T1: no ./references/scripts/ invocation in src/ or skills/"
else
  fail "T1: invoke bundled scripts as python3 references/scripts/<name>.py (installs drop the exec bit):"
  echo "$hits" | sed 's/^/      /'
fi

# ── T2: each skill owns references/error-messages.md ──────────────────────
n=0
for d in "$ROOT"/src/skills/*/ "$ROOT"/src/internal-skills/*/; do
  [ -d "$d" ] || continue
  n=$((n + 1))
  rel="${d#"$ROOT"/}"
  if [ -f "$d/references/error-messages.md" ]; then
    pass "T2: ${rel}references/error-messages.md exists"
  else
    fail "T2: ${rel} has no references/error-messages.md (each skill keeps its own error catalog)"
  fi
done
[ "$n" -gt 0 ] || fail "T2: no skill directories found under src/"

# ── T3: marketplace entry never sets "strict": false ──────────────────────
# With a plugin manifest present, "strict": false makes the plugin fail to load.
for m in "$ROOT/.claude-plugin/marketplace.json"; do
  if python3 - "$m" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
bad = [p.get("name") for p in d.get("plugins", []) if p.get("strict") is False]
sys.exit(1 if bad else 0)
PY
  then pass "T3: ${m#"$ROOT"/} sets no \"strict\": false"
  else fail "T3: ${m#"$ROOT"/} sets \"strict\": false — the plugin then fails to load"
  fi
done

# ── T4: issue-creator templates ───────────────────────────────────────────
# /issue-creator is intent-only: consumer skills (resolver, triage, analysis)
# scan the codebase fresh at execution time, so no template carries analysis.
for t in bug feature improvement; do
  f="$ROOT/src/skills/issue-creator/templates/$t.md"
  if [ ! -f "$f" ]; then fail "T4: templates/$t.md missing"; continue; fi
  [ "$(head -1 "$f")" = '<!-- idd:normalized v1 -->' ] \
    && pass "T4: $t.md starts with the normalization marker" \
    || fail "T4: $t.md must start with <!-- idd:normalized v1 -->"
  for h in Type Description Screenshots 'Acceptance Criteria' Metadata; do
    grep -qx "## $h" "$f" && pass "T4: $t.md has ## $h" || fail "T4: $t.md lacks the standard section ## $h"
  done
  grep -q '^> \*\*Reporter Context\*\*' "$f" \
    && pass "T4: $t.md preserves the Reporter Context blockquote" \
    || fail "T4: $t.md lacks the > **Reporter Context** blockquote"
  bad="$(grep -nE '^#+ *(Affected Files|Technical Notes|Architecture Constraints|Implementation Hints)' "$f" || true)"
  [ -z "$bad" ] && pass "T4: $t.md has no codebase-analysis section" \
    || fail "T4: $t.md carries a codebase-analysis section (issue-creator is intent-only): $bad"
done

# ── T5: stdlib-only Python, no package manifest ───────────────────────────
# An import guarded by try/except ImportError is optional (gi-config.py may use
# PyYAML when present) and is allowed.
out="$(cd "$ROOT" && python3 - <<'PY'
import ast, glob, sys
files = sorted(set(glob.glob("src/shared/scripts/*.py") + glob.glob("scripts/**/*.py", recursive=True)
                   + glob.glob("tests/**/*.py", recursive=True)))
local = {f.rsplit("/", 1)[-1][:-3] for f in files}
# Deprecated stdlib aliases that newer interpreters drop from stdlib_module_names.
STDLIB_ALIASES = {"sre_parse", "sre_constants", "sre_compile"}
bad = []
for f in files:
    tree = ast.parse(open(f, encoding="utf-8").read(), f)
    guarded = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Try) and any(
            isinstance(h.type, ast.Name) and h.type.id in ("ImportError", "ModuleNotFoundError")
            or isinstance(h.type, ast.Tuple) and any(getattr(e, "id", "") in ("ImportError", "ModuleNotFoundError") for e in h.type.elts)
            for h in n.handlers):
            for s in n.body:
                for m in ast.walk(s):
                    guarded.add(id(m))
    for n in ast.walk(tree):
        if id(n) in guarded:
            continue
        mods = []
        if isinstance(n, ast.Import):
            mods = [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            mods = [n.module]
        for m in mods:
            top = m.split(".")[0]
            if top not in sys.stdlib_module_names and top not in local and top not in STDLIB_ALIASES:
                bad.append(f"{f}:{n.lineno}: import {m}")
print(len(files))
print("\n".join(bad))
PY
)"
count="$(echo "$out" | head -1)"
bad="$(echo "$out" | tail -n +2)"
if [ -z "$bad" ] && [ "${count:-0}" -gt 0 ]; then
  pass "T5: $count Python files import only the standard library"
else
  fail "T5: third-party import (keep build, tests and shared scripts stdlib-only):"
  echo "$bad" | sed 's/^/      /'
fi
for mf in package.json requirements.txt pyproject.toml setup.py setup.cfg Pipfile Pipfile.lock poetry.lock package-lock.json yarn.lock pnpm-lock.yaml uv.lock; do
  [ -e "$ROOT/$mf" ] && fail "T5: third-party package manifest $mf at the repo root"
done
pass "T5: manifest scan done"

# ── T6: a skill that loads config prints the exact first-run hint ──────────
# A skill that finds no .idd.yml tells the user how to customize; /init-idd,
# which writes the file, cites no gi-config.py and is not held to it.
hint='○ First run — using default config. Run /init-idd to customize.'
n=0
for d in "$ROOT"/src/skills/*/ "$ROOT"/src/internal-skills/*/; do
  [ -d "$d" ] || continue
  grep -rqF -- 'gi-config.py' "$d" || continue
  n=$((n + 1))
  rel="${d#"$ROOT"/}"
  if grep -qF -- "$hint" "$d/SKILL.source.md" 2>/dev/null; then
    pass "T6: ${rel}SKILL.source.md prints the first-run hint"
  else
    fail "T6: ${rel} loads config via gi-config.py but its SKILL.source.md lacks the exact hint: $hint"
  fi
done
[ "$n" -gt 0 ] || fail "T6: no skill citing gi-config.py found under src/"

echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"
echo "  Passed: $PASS"
echo "  Failed: $FAIL"
[ "$FAIL" -eq 0 ] || { echo "  ✗ agent-text rule checks failed"; exit 1; }
echo "  ✓ agent-text rules hold"
exit 0
