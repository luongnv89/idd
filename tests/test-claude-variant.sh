#!/usr/bin/env bash
# test-claude-variant.sh — the Claude version is the built general skills plus
# the edits recorded in src/variants/claude/changes.json, and nothing else.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
PASS=0 FAIL=0
check() { if [ "$2" -eq 0 ]; then echo "  ✓ $1"; PASS=$((PASS + 1)); else echo "  ✗ $1"; FAIL=$((FAIL + 1)); fi; }
V="$ROOT/scripts/claude-variant.py"
C="$ROOT/src/variants/claude/changes.json"

python3 "$V" --out "$TMP/out" >/dev/null
check "every recorded edit applies to the built skills" $?

want="$(python3 -c 'import json,sys; print("\n".join(sorted({c["file"] for c in json.load(open(sys.argv[1]))["changes"]})))' "$C")"
got="$(cd "$ROOT/skills" && find . -type f | sort | while read -r f; do cmp -s "$f" "$TMP/out/$f" || echo "${f#./}"; done)"
[ "$got" = "$want" ]
check "only the files the record names differ from the general version" $?
[ "$(cd "$ROOT/skills" && find . -type f | sort)" = "$(cd "$TMP/out" && find . -type f | sort)" ]
check "both versions ship the same files" $?

python3 "$V" --out "$TMP/out" >/dev/null 2>&1; [ $? -eq 2 ]
check "an existing output directory is refused (exit 2)" $?

python3 - "$C" "$TMP/stale.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["changes"][0]["old"] = "text the skills do not hold"
json.dump(d, open(sys.argv[2], "w"))
PY
python3 "$V" --changes "$TMP/stale.json" --out "$TMP/stale" >/dev/null 2>&1; rc=$?
[ "$rc" -eq 3 ] && [ ! -e "$TMP/stale" ]
check "an edit whose text moved stops the build and writes nothing (exit 3)" $?

echo "  Passed: $PASS  Failed: $FAIL"
[ "$FAIL" -eq 0 ]
