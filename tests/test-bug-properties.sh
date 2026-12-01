#!/usr/bin/env bash
# test-bug-properties.sh — property tests for bugs this repo has already fixed.
#
# A regression test pins the one input a bug was reported with. Each file under
# tests/properties/ states the general rule that bug broke and checks it on
# seeded random inputs, so a second input of the same kind is caught too. A file
# names the fix it guards (FIX, a commit) and the files that fix changed (FILES).
#
#   T1  the harness tells a held property (exit 0) from a falsified one (exit 1)
#       and from one that could not be evaluated (exit 2), and draws the same
#       inputs on every run;
#   T2  every property file names its fix and existing files;
#   T3  every property holds on the current tree;
#   T4  the CI step exists.
#
# tests/properties/verify_revert.py is the other half: it undoes each fix in a
# copy of the tree and checks that the property then fails. It needs the full
# git history, so run it by hand after adding or changing a property:
#   python3 tests/properties/verify_revert.py tests/properties/prop_*.py
#
# Usage: bash tests/test-bug-properties.sh
# Returns: exit 0 if all checks pass, exit 1 on failure
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PROPS="$ROOT/tests/properties"
LIB="$ROOT/tests/lib"
WORKFLOW="$ROOT/.github/workflows/dist-check.yml"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

PASS=0
FAIL=0
pass() { echo "  ✓ $1"; PASS=$((PASS + 1)); }
fail() { echo "  ✗ $1"; FAIL=$((FAIL + 1)); }

echo "◆ Property tests for fixed bugs"
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"

# ── T1: the harness itself ───────────────────────────────────────
# probe <name> <body> — run a one-property file against the harness.
probe() {
  local file="$TMP/$1.py"
  {
    printf 'import sys\nsys.path.insert(0, %s)\n' "'$LIB'"
    printf 'from proptest import prop, run, text\n%s\nrun()\n' "$2"
  } >"$file"
  set +e
  OUT="$(python3 "$file" 2>&1)"
  RC=$?
  set -e
}

probe held '@prop(examples=50)
def holds(rnd):
    assert rnd.randint(0, 9) < 10'
[ "$RC" -eq 0 ] && pass "T1: a property that holds exits 0" || fail "T1: a property that holds exits 0 (got $RC)"

probe falsified '@prop(examples=50)
def breaks_on_some_input(rnd):
    n = rnd.randint(0, 9)
    assert n != 7, f"n={n}"'
[ "$RC" -eq 1 ] && pass "T1: a falsified property exits 1" || fail "T1: a falsified property exits 1 (got $RC)"
case "$OUT" in
  *"falsified at case"*"n=7"*) pass "T1: the counterexample and its seed are printed" ;;
  *) fail "T1: the counterexample and its seed are printed" ;;
esac

probe errored '@prop(examples=5)
def cannot_run(rnd):
    raise KeyError("missing")'
[ "$RC" -eq 2 ] && pass "T1: a property that raises another error exits 2, not 1" \
  || fail "T1: a property that raises another error exits 2, not 1 (got $RC)"

probe empty ''
[ "$RC" -eq 2 ] && pass "T1: a file with no property exits 2, not 0" \
  || fail "T1: a file with no property exits 2, not 0 (got $RC)"

probe drawn '@prop(examples=3)
def shows_its_draws(rnd):
    print(text(rnd, "abcdef", 4, 8), rnd.random())'
FIRST="$OUT"
probe drawn '@prop(examples=3)
def shows_its_draws(rnd):
    print(text(rnd, "abcdef", 4, 8), rnd.random())'
[ "$RC" -eq 0 ] && [ "$OUT" = "$FIRST" ] && pass "T1: two runs draw the same inputs" \
  || fail "T1: two runs draw the same inputs"

# ── T2 and T3: every property file ───────────────────────────────
COUNT=0
for file in "$PROPS"/prop_*.py; do
  [ -f "$file" ] || continue
  COUNT=$((COUNT + 1))
  name="$(basename "$file")"

  if python3 - "$file" "$ROOT" <<'PY'
import ast
import re
import sys
from pathlib import Path

path, root = Path(sys.argv[1]), Path(sys.argv[2])
found = {}
for node in ast.parse(path.read_text(encoding="utf-8")).body:
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        if node.targets[0].id in {"FIX", "FILES"}:
            found[node.targets[0].id] = ast.literal_eval(node.value)
fix, files = found.get("FIX"), found.get("FILES")
ok = (
    isinstance(fix, str)
    and re.fullmatch(r"[0-9a-f]{7,40}", fix) is not None
    and path.name.startswith(f"prop_{fix[:7]}_")
    and isinstance(files, list)
    and bool(files)
    and all(isinstance(f, str) and (root / f).is_file() and not f.startswith("skills/") for f in files)
)
sys.exit(0 if ok else 1)
PY
  then
    pass "T2: $name names its fix and files that exist"
  else
    fail "T2: $name names its fix and files that exist"
  fi

  set +e
  OUT="$(python3 "$file" 2>&1)"
  RC=$?
  set -e
  if [ "$RC" -eq 0 ]; then
    pass "T3: $name holds ($(printf '%s\n' "$OUT" | grep -c '✓') properties)"
  else
    fail "T3: $name holds (exit $RC)"
    printf '%s\n' "$OUT" | tail -6 | sed 's/^/      /'
  fi
done
[ "$COUNT" -ge 19 ] && pass "T3: $COUNT property files ran" || fail "T3: only $COUNT property files found (expected at least 19)"

# ── T4: CI wiring ────────────────────────────────────────────────
STEP="$(grep -A1 -- '- name: test-bug-properties$' "$WORKFLOW" | tail -1 | sed 's/^ *//' || true)"
[ "$STEP" = "run: bash tests/test-bug-properties.sh" ] \
  && pass "T4: dist-check.yml runs this test as one plain name/run step" \
  || fail "T4: dist-check.yml runs this test as one plain name/run step"

echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"
echo "  Passed: $PASS"
echo "  Failed: $FAIL"
[ "$FAIL" -eq 0 ] || exit 1
exit 0
