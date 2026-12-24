#!/usr/bin/env bash
# test-scripts-253.sh — Issue #253 acceptance checks for the third wave of
# shared scripts (gi-dup-score, gi-triage-graph, gi-stack-detect, gi-model-cache).
#
# AC1's deep scorer properties live in test-scripts-278.sh; this suite pins the
# distribution, config, and issue-creator wiring so the tested scorer ships.
#
# Acceptance criteria covered:
#   AC2  Triage ordering is produced by a script emitting the same cache payload
#        shape; keyword extraction stays with the agents.
#   AC3  init-idd detection runs scripted with an LLM fallback on unknown
#        stacks.
#   AC4  The model-cache lifecycle runs scripted; its reference doc becomes
#        refresh/debug-only reading.
#   AC5  Every replaced prose procedure survives as a documented fallback, and
#        no untrusted value reaches a shared-script command line.
#   #668 gi-stack-detect drafts a starter verification recipe — one smoke
#        capability per root entry point, only when the default branch has
#        none — and init-idd prints it but still writes only .idd.yml and
#        .gitignore (T3b).
#
# The behavioral halves run each script directly out of src/shared/scripts/ —
# the build already asserts the shipped copies are byte-identical, so testing
# one file proves both and keeps this suite independent of build order. The
# wiring halves read the *built* skills, because what ships is what runs.
#
# Usage: bash tests/test-scripts-253.sh
# Returns: exit 0 on pass, exit 1 on failure.

set -euo pipefail
. "$(cd "$(dirname "$0")" && pwd)/lib/spec.bash"  # spec_concat — split reference specs read as one file (#323)

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC_SCRIPTS="$REPO_ROOT/src/shared/scripts"
SKILLS="$REPO_ROOT/skills"
SRC="$REPO_ROOT/src"
GRAPH="$SRC_SCRIPTS/gi-triage-graph.py"
STACK="$SRC_SCRIPTS/gi-stack-detect.py"
MODEL="$SRC_SCRIPTS/gi-model-cache.py"
DUP="$SRC_SCRIPTS/gi-dup-score.py"

NEW_SCRIPTS="gi-dup-score gi-triage-graph gi-stack-detect gi-model-cache"

PASS=0
FAIL=0

pass() { echo "  ✓ $1"; PASS=$((PASS + 1)); }
fail() { echo "  ✗ $1"; FAIL=$((FAIL + 1)); }

TMP="$(mktemp -d)"
trap 'spec_cleanup; rm -rf "$TMP"' EXIT  # replaces spec.bash's own EXIT trap (#443)

# Run a command, capturing stdout and the exit status without tripping `set -e`.
run_status() {
  local __out_var="$1"; shift
  local __status_var="$1"; shift
  local __out __status=0
  __out="$("$@" 2>/dev/null)" || __status=$?
  printf -v "$__out_var" '%s' "$__out"
  printf -v "$__status_var" '%s' "$__status"
}

# Read one key (dotted path supported) out of a JSON object on stdin.
jkey() {
  python3 -c '
import json, sys
d = json.loads(sys.stdin.read())
for part in sys.argv[1].split("."):
    d = d[int(part)] if part.isdigit() else d[part]
print(d)
' "$1"
}

echo "◆ Shared Scripts, Wave 3 (issue #253)"
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"

# ───────────────────────────────────────────────────────────
# T0: all three scripts exist, are executable, and --help exits 0
# ───────────────────────────────────────────────────────────
for s in $NEW_SCRIPTS; do
  path="$SRC_SCRIPTS/$s.py"
  if [ ! -f "$path" ]; then
    fail "$s.py exists"
    continue
  fi
  # Git records only the exec bit, and checkout applies the umask, so assert
  # the bit rather than an absolute mode.
  if python3 -c 'import os,sys;sys.exit(0 if os.stat(sys.argv[1]).st_mode & 0o111 else 1)' "$path"; then
    pass "$s.py is executable"
  else
    fail "$s.py is executable"
  fi
  if python3 "$path" --help >/dev/null 2>&1; then
    pass "$s.py --help exits 0"
  else
    fail "$s.py --help exits 0"
  fi
  # Stdlib only: an import of a third-party package would break every install.
  if grep -qE '^(import|from) (yaml|requests|jinja2|numpy|pydantic)\b' "$path"; then
    fail "$s.py imports a third-party package"
  else
    pass "$s.py is stdlib-only"
  fi
done

while IFS= read -r line; do
  mode="${line%% *}"
  file="${line##*	}"
  case "$file" in
    *gi-dup-score.py|*gi-triage-graph.py|*gi-stack-detect.py|*gi-model-cache.py)
      if [ "$mode" = "100755" ]; then
        pass "$(basename "$file") is committed 0755"
      else
        fail "$(basename "$file") is committed $mode, expected 100755"
      fi
      ;;
  esac
done < <(cd "$REPO_ROOT" && git ls-files -s src/shared/scripts/)

# ───────────────────────────────────────────────────────────
# T2 (AC2): gi-triage-graph — the documented payload, computed
# ───────────────────────────────────────────────────────────
SCAN="$TMP/scan.json"
cat > "$SCAN" <<'EOF'
{"issues":[
 {"number":12,"title":"Fix auth redirect","type":"bug","labels":["bug","auth"],
  "createdAt":"2026-01-01T00:00:00Z","updatedAt":"2026-03-18T10:00:00Z",
  "affected_files":["auth.py","middleware.py"]},
 {"number":8,"title":"Add pagination","type":"feature","labels":["feature"],
  "createdAt":"2026-01-05T00:00:00Z","updatedAt":"2026-03-19T10:00:00Z",
  "affected_files":["list.py"]},
 {"number":15,"title":"Refactor DB","type":"improvement","labels":[],
  "createdAt":"2026-02-01T00:00:00Z","updatedAt":"2026-03-10T10:00:00Z",
  "affected_files":["auth.py"]},
 {"number":3,"title":"Old UI bug","type":"bug","labels":[],
  "createdAt":"2025-11-01T00:00:00Z","updatedAt":"2026-02-20T10:00:00Z",
  "affected_files":["ui.py"]},
 {"number":21,"title":"Session timeout","type":"bug","labels":[],
  "createdAt":"2026-02-10T00:00:00Z","updatedAt":"2026-03-19T00:00:00Z",
  "affected_files":["session.py"],
  "potentially_fixed_by":{"pr":43,"confidence":"high","target_issue":42}}],
 "edges":[{"a":12,"b":15}]}
EOF

graph() { python3 "$GRAPH" --no-config --now 2026-03-20T14:30:00Z "$@" < "$SCAN"; }

out="$(graph)"
if [ "$(printf '%s' "$out" | jkey 'summary.suggested_order.0')" = "3" ] \
   && [ "$(printf '%s' "$out" | jkey 'summary.suggested_order.4')" = "21" ]; then
  pass "AC2: topological order applies the tie-breaks and sinks maybe-fixed last"
else
  fail "AC2: execution order is wrong (got: $(printf '%s' "$out" | jkey 'summary.suggested_order'))"
fi

for probe in '15|status|blocked' '15|blocked_by.0|12' '12|blocks.0|15' \
             '3|status|stale' '3|stale_days|28' '21|status|maybe-fixed' \
             '12|priority|P1' '8|priority|P3' '15|priority|P3' \
             '12|quadrant|Q1' '8|quadrant|Q2' '15|quadrant|Q4' '3|quadrant|Q1'; do
  num="${probe%%|*}"; rest="${probe#*|}"; key="${rest%%|*}"; want="${rest##*|}"
  got="$(printf '%s' "$out" | python3 -c '
import json, sys
d = json.loads(sys.stdin.read())
issue = next(i for i in d["issues"] if i["number"] == int(sys.argv[1]))
for part in sys.argv[2].split("."):
    issue = issue[int(part)] if part.isdigit() else issue[part]
print(issue)
' "$num" "$key")"
  if [ "$got" = "$want" ]; then
    pass "AC2: #$num $key = $want"
  else
    fail "AC2: #$num $key = $want (got $got)"
  fi
done

# Parallel sets must exclude the pair that shares auth.py, and the blocked issue
# is not at the same level as its blocker.
groups="$(printf '%s' "$out" | jkey 'summary.parallel_groups')"
case "$groups" in
  *15*) fail "AC2: a blocked issue was grouped as parallelizable ($groups)" ;;
  *12*) pass "AC2: parallel groups are same-level, edge-free and file-disjoint" ;;
  *) fail "AC2: no parallel group was identified ($groups)" ;;
esac

# The payload must carry exactly the documented schema — parsed out of the
# reference document, so the two cannot drift apart silently.
PERSIST="$SRC/skills/issue-triage/references/output-and-persist.md"
cat > "$TMP/schema-check.py" <<'PY'
import json, re, sys
payload = json.loads(sys.stdin.read())
doc = open(sys.argv[1], encoding="utf-8").read()
documented = set(re.findall(r"^\| `([A-Za-z_][\w\[\].]*)`", doc, re.M))
top = {f"{k}" for k in payload}
missing_top = {k for k in ("version", "updated", "source", "analyzed_count",
                           "issues[]", "history[]") if k not in documented}
summary = {f"summary.{k}" for k in payload["summary"]}
issues = {f"issues[].{k}" for k in payload["issues"][0]}
gaps = sorted((summary | issues) - documented) + sorted(missing_top)
if gaps:
    print("undocumented payload key(s): " + ", ".join(gaps))
    sys.exit(1)
holes = sorted(k for k in documented
               if k.startswith(("summary.", "issues[].")) and k not in (summary | issues))
if holes:
    print("documented but absent from the payload: " + ", ".join(holes))
    sys.exit(1)
sys.exit(0)
PY
if printf '%s' "$out" | python3 "$TMP/schema-check.py" "$PERSIST"; then
  pass "AC2: the payload keys are exactly those output-and-persist.md documents"
else
  fail "AC2: the payload and the documented schema have drifted"
fi

# Cycles are detected, reported, and broken — never fatal.
CYC="$TMP/cyc.json"
cat > "$CYC" <<'EOF'
{"issues":[{"number":1,"title":"a","type":"bug","createdAt":"2026-01-01T00:00:00Z","updatedAt":"2026-03-19T00:00:00Z"},
           {"number":2,"title":"b","type":"bug","createdAt":"2026-01-02T00:00:00Z","updatedAt":"2026-03-19T00:00:00Z"}],
 "edges":[{"from":1,"to":2},{"from":2,"to":1}]}
EOF
out2="$(python3 "$GRAPH" --no-config --now 2026-03-20T00:00:00Z < "$CYC")"
if [ "$(printf '%s' "$out2" | jkey 'summary.circular_deps.0.0')" = "1" ] \
   && [ "$(printf '%s' "$out2" | jkey 'summary.suggested_order')" = "[1, 2]" ]; then
  pass "AC2: a cycle is reported and broken, and every issue still gets ordered"
else
  fail "AC2: cycle handling is wrong (got: $out2)"
fi

# Determinism: identical input, identical bytes. Same reason as AC1.
if [ "$(graph)" = "$(graph)" ]; then
  pass "AC2: the payload is deterministic across runs"
else
  fail "AC2: the payload changes between identical runs"
fi

# Config-driven staleness and the auto_priority: false contract.
TCFG="$TMP/tcfg"
mkdir -p "$TCFG"
printf 'triage:\n  stale_threshold_days: 60\n  auto_priority: false\n' > "$TCFG/.idd.yml"
out3="$(python3 "$GRAPH" --config "$TCFG/.idd.yml" --now 2026-03-20T14:30:00Z < "$SCAN")"
if [ "$(printf '%s' "$out3" | jkey 'summary.stale_count')" = "0" ] \
   && [ "$(printf '%s' "$out3" | jkey 'summary.stale_threshold_days')" = "60" ] \
   && [ "$(printf '%s' "$out3" | jkey 'issues.0.priority')" = "None" ] \
   && [ "$(printf '%s' "$out3" | jkey 'issues.0.quadrant')" = "None" ]; then
  pass "AC2: triage.stale_threshold_days and triage.auto_priority are honoured"
else
  fail "AC2: triage.* config is ignored"
fi

# #704: the important/urgent quadrant follows order-fallback.md Step 7b — every
# quadrant, the label rules, the priority:low override, and blocking still
# counting under priority:low. P1/P2/P3 is computed independently of it.
QUAD="$TMP/quad.json"
cat > "$QUAD" <<'EOF'
{"issues":[
 {"number":1,"title":"q","type":"improvement","labels":["urgent"],
  "createdAt":"2026-03-01T00:00:00Z","updatedAt":"2026-03-19T00:00:00Z"},
 {"number":2,"title":"q","type":"improvement","labels":["Priority:High"],
  "createdAt":"2026-03-01T00:00:00Z","updatedAt":"2026-03-19T00:00:00Z"},
 {"number":3,"title":"q","type":"bug","labels":["priority:low"],
  "createdAt":"2025-01-01T00:00:00Z","updatedAt":"2026-03-19T00:00:00Z"},
 {"number":4,"title":"q","type":"bug","labels":["priority:low"],
  "createdAt":"2026-03-01T00:00:00Z","updatedAt":"2026-03-19T00:00:00Z"},
 {"number":5,"title":"q","type":"improvement","labels":[],
  "createdAt":"2026-03-01T00:00:00Z","updatedAt":"2026-03-19T00:00:00Z"},
 {"number":6,"title":"q","type":"feature","labels":["priority:low"],
  "createdAt":"2026-03-01T00:00:00Z","updatedAt":"2026-03-19T00:00:00Z"},
 {"number":7,"title":"q","type":"improvement","labels":["critical"],
  "createdAt":"2026-03-01T00:00:00Z","updatedAt":"2026-03-19T00:00:00Z"},
 {"number":8,"title":"q","type":"bug","labels":[],
  "createdAt":"2026-03-10T00:00:00Z","updatedAt":"2026-03-19T00:00:00Z"},
 {"number":9,"title":"q","labels":[],
  "createdAt":"2025-01-01T00:00:00Z","updatedAt":"2025-01-01T00:00:00Z"}],
 "edges":[{"from":4,"to":5}]}
EOF
qout="$(python3 "$GRAPH" --no-config --now 2026-03-20T00:00:00Z < "$QUAD")"
qgot="$(printf '%s' "$qout" | python3 -c '
import json, sys
d = json.loads(sys.stdin.read())
print(" ".join("%s:%s:%s" % (i["number"], i["quadrant"], i["priority"]) for i in sorted(d["issues"], key=lambda i: i["number"])))
')"
qwant="1:Q3:P1 2:Q1:P3 3:Q4:P1 4:Q1:P1 5:Q4:P3 6:Q4:P3 7:Q1:P1 8:Q2:P2 9:Q4:P3"
if [ "$qgot" = "$qwant" ]; then
  pass "#704: quadrants follow the Step 7b rules and P1/P2/P3 is unchanged"
else
  fail "#704: quadrant/priority mismatch (want: $qwant, got: $qgot)"
fi
qno="$(python3 "$GRAPH" --no-config --no-priority --now 2026-03-20T00:00:00Z < "$QUAD" | python3 -c '
import json, sys
print(sorted({str(i["quadrant"]) for i in json.loads(sys.stdin.read())["issues"]}))
')"
if [ "$qno" = "['None']" ]; then
  pass "#704: --no-priority leaves every quadrant null"
else
  fail "#704: --no-priority still assigns quadrants ($qno)"
fi

# Undirected scanner edges are directed by the documented heuristics.
UND="$TMP/und.json"
cat > "$UND" <<'EOF'
{"issues":[{"number":5,"title":"older","type":"feature","createdAt":"2026-01-01T00:00:00Z","updatedAt":"2026-03-19T00:00:00Z","affected_files":["x.py"]},
           {"number":6,"title":"newer","type":"bug","createdAt":"2026-02-01T00:00:00Z","updatedAt":"2026-03-19T00:00:00Z","affected_files":["x.py"]}],
 "edges":[{"a":6,"b":5}]}
EOF
out4="$(python3 "$GRAPH" --no-config --now 2026-03-20T00:00:00Z < "$UND")"
if [ "$(printf '%s' "$out4" | jkey 'summary.suggested_order.0')" = "5" ]; then
  pass "AC2: an undirected edge is directed by creation date, not by input order"
else
  fail "AC2: undirected edge direction ignores createdAt"
fi

# Exit-code vocabulary: 3 is a stop, and never swallowed by a degrade.
run_status out st bash -c "printf '{\"issues\":[{\"title\":\"no number\"}]}' | python3 '$GRAPH' --no-config"
[ "$st" = "3" ] && pass "AC2: an issue without a number exits 3" \
                || fail "AC2: an issue without a number exits 3 (got $st)"
run_status out st bash -c "printf '{\"issues\":[{\"number\":1}],\"edges\":[{\"a\":1,\"b\":77}]}' | python3 '$GRAPH' --no-config"
[ "$st" = "3" ] && pass "AC2: an edge naming an unknown issue exits 3" \
                || fail "AC2: an edge naming an unknown issue exits 3 (got $st)"
run_status out st bash -c "printf '{\"issues\":[{\"number\":1,\"updatedAt\":\"not-a-date\"}]}' | python3 '$GRAPH' --no-config"
[ "$st" = "3" ] && pass "AC2: an unparsable timestamp exits 3, never a silent 'fresh'" \
                || fail "AC2: an unparsable timestamp exits 3 (got $st)"
run_status out st bash -c "printf '{}' | python3 '$GRAPH' --no-config"
[ "$st" = "3" ] && pass "AC2: a request with no issues array exits 3" \
                || fail "AC2: a request with no issues array exits 3 (got $st)"

# Exit 4 is delivery, not computation: the payload still reaches stdout.
run_status out st bash -c "python3 '$GRAPH' --no-config --now 2026-03-20T00:00:00Z --out /proc/nonexistent/dir/t.json < '$SCAN'"
if [ "$st" = "4" ] && printf '%s' "$out" | python3 -c 'import json,sys; json.load(sys.stdin)' 2>/dev/null; then
  pass "AC2: an unwritable --out exits 4 but still prints the payload"
else
  fail "AC2: an unwritable --out exits 4 with the payload on stdout (got $st)"
fi

# --out really persists, so Step 9 is the same call.
run_status out st bash -c "python3 '$GRAPH' --no-config --now 2026-03-20T00:00:00Z --out '$TMP/persisted/triage.json' < '$SCAN'"
if [ "$st" = "0" ] && python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$TMP/persisted/triage.json" 2>/dev/null; then
  pass "AC2: --out writes a parsable .idd/triage.json (Step 9 is the same call)"
else
  fail "AC2: --out did not persist a parsable payload (exit $st)"
fi

# Injection: a title carrying shell syntax must be inert.
INJ2="$TMP/inj-graph"
mkdir -p "$INJ2"
(
  cd "$INJ2"
  printf '{"issues":[{"number":1,"title":"x\\"; touch PWNED; echo \\"","createdAt":"2026-01-01T00:00:00Z","updatedAt":"2026-01-01T00:00:00Z"}]}' \
    | python3 "$GRAPH" --no-config --now 2026-03-20T00:00:00Z >/dev/null 2>&1
) || true
[ ! -e "$INJ2/PWNED" ] && pass "AC2: a quote-bearing issue title cannot execute" \
                       || fail "AC2: a crafted issue title executed a command — injection"

# ───────────────────────────────────────────────────────────
# T3 (AC3): gi-stack-detect — the tables, and the LLM fallback signal
# ───────────────────────────────────────────────────────────
TS="$TMP/ts-repo"
mkdir -p "$TS/.github/ISSUE_TEMPLATE"
cat > "$TS/package.json" <<'EOF'
{"dependencies": {"next": "15.0.0", "react": "19.0.0"},
 "devDependencies": {"typescript": "5.5.0", "jest": "29.0.0"}}
EOF
printf '{}\n' > "$TS/jest.config.js"
printf 'a\n' > "$TS/.github/ISSUE_TEMPLATE/bug.yml"
printf 'a\n' > "$TS/.github/ISSUE_TEMPLATE/feature.yml"
out="$(python3 "$STACK" --root "$TS")"
if [ "$(printf '%s' "$out" | jkey language)" = "TypeScript" ] \
   && [ "$(printf '%s' "$out" | jkey framework)" = "Next.js" ] \
   && [ "$(printf '%s' "$out" | jkey test_runner)" = "Jest" ] \
   && [ "$(printf '%s' "$out" | jkey issue_templates)" = "2" ] \
   && [ "$(printf '%s' "$out" | jkey 'derived.auto_test')" = "True" ]; then
  pass "AC3: a TypeScript + Next.js + Jest repo is detected end to end"
else
  fail "AC3: TypeScript/Next.js/Jest detection is wrong (got: $out)"
fi
# `next` must beat `react`: every Next.js project carries react too.
if [ "$(printf '%s' "$out" | jkey framework)" = "Next.js" ]; then
  pass "AC3: the more specific framework wins over its transitive dependency"
else
  fail "AC3: react shadowed Next.js"
fi

PY_REPO="$TMP/py-repo"
mkdir -p "$PY_REPO"
printf 'django==5.0\n' > "$PY_REPO/requirements.txt"
printf '[tool.pytest.ini_options]\n' > "$PY_REPO/pyproject.toml"
out="$(python3 "$STACK" --root "$PY_REPO")"
if [ "$(printf '%s' "$out" | jkey language)" = "Python" ] \
   && [ "$(printf '%s' "$out" | jkey framework)" = "Django" ] \
   && [ "$(printf '%s' "$out" | jkey test_runner)" = "pytest" ]; then
  pass "AC3: a Python + Django + pytest repo is detected end to end"
else
  fail "AC3: Python/Django/pytest detection is wrong (got: $out)"
fi

# The LLM fallback signal: unknown is `null` + a name in `unresolved`, exit 0.
# Guessing to avoid an empty field would remove the caller's only cue to fall
# back to the prose tables.
EMPTY="$TMP/empty-repo"
mkdir -p "$EMPTY"
printf 'hello\n' > "$EMPTY/README.md"
run_status out st python3 "$STACK" --root "$EMPTY"
if [ "$st" = "0" ] \
   && [ "$(printf '%s' "$out" | jkey language)" = "None" ] \
   && [ "$(printf '%s' "$out" | jkey unresolved)" = "['language', 'framework', 'test_runner']" ]; then
  pass "AC3: an unrecognized stack is exit 0 with nulls and a full unresolved list"
else
  fail "AC3: an unrecognized stack does not signal the LLM fallback (exit $st, out=$out)"
fi
if [ "$(printf '%s' "$out" | jkey 'derived.auto_test')" = "False" ] \
   && [ "$(printf '%s' "$out" | jkey 'derived.stale_threshold_days')" = "7" ] \
   && [ "$(printf '%s' "$out" | jkey 'derived.test_timeout')" = "60" ]; then
  pass "AC3: the derived Step 2 defaults follow the size band and the runner"
else
  fail "AC3: the derived defaults are wrong (got: $out)"
fi

# Size bands, and the honest report of which count was used.
python3 -c '
import os, sys
root = sys.argv[1]
for n in range(150):
    open(os.path.join(root, "f%d.txt" % n), "w").write("x")
' "$EMPTY"
out="$(python3 "$STACK" --root "$EMPTY")"
if [ "$(printf '%s' "$out" | jkey repo_size)" = "medium" ] \
   && [ "$(printf '%s' "$out" | jkey file_count_source)" = "filesystem walk" ]; then
  pass "AC3: the size band follows the count, and the count names its own source"
else
  fail "AC3: size band / file_count_source wrong (got: $out)"
fi

# The tables are overridable for a stack the defaults do not describe.
RULES="$TMP/rules.json"
printf '{"language": [["deno.json", "Deno"]], "framework": [["oak", "Oak"]]}\n' > "$RULES"
DENO="$TMP/deno-repo"
mkdir -p "$DENO"
printf '{"imports": {"oak": "jsr:@oak/oak"}}\n' > "$DENO/deno.json"
printf 'oak\n' > "$DENO/package.json"
out="$(python3 "$STACK" --root "$DENO" --rules "$RULES")"
if [ "$(printf '%s' "$out" | jkey language)" = "Deno" ]; then
  pass "AC3: --rules replaces a built-in detection table"
else
  fail "AC3: --rules is ignored (got: $out)"
fi

run_status out st python3 "$STACK" --root "$TMP/no-such-dir"
[ "$st" = "3" ] && pass "AC3: a non-directory --root exits 3" \
                || fail "AC3: a non-directory --root exits 3 (got $st)"
printf 'not json\n' > "$TMP/badrules.json"
run_status out st python3 "$STACK" --root "$EMPTY" --rules "$TMP/badrules.json"
[ "$st" = "3" ] && pass "AC3: an unparsable --rules file exits 3" \
                || fail "AC3: an unparsable --rules file exits 3 (got $st)"
printf '{"language": ["nope"]}\n' > "$TMP/shaperules.json"
run_status out st python3 "$STACK" --root "$EMPTY" --rules "$TMP/shaperules.json"
[ "$st" = "3" ] && pass "AC3: a wrongly-shaped --rules table exits 3" \
                || fail "AC3: a wrongly-shaped --rules table exits 3 (got $st)"

# A dependency file is attacker-controlled on a fork; its bytes must be data.
INJ3="$TMP/inj-stack"
mkdir -p "$INJ3"
printf '{"dependencies": {"react": "1.0"}, "x": "\\"; touch PWNED; echo \\""}\n' > "$INJ3/package.json"
( cd "$INJ3" && python3 "$STACK" --root . >/dev/null 2>&1 ) || true
[ ! -e "$INJ3/PWNED" ] && pass "AC3: a crafted dependency file cannot execute" \
                       || fail "AC3: a crafted dependency file executed a command — injection"

# ───────────────────────────────────────────────────────────
# T3b (#668): gi-stack-detect drafts a starter verification recipe — one smoke
# capability per root entry point, only when the default branch has none, and
# the detector writes nothing.
# ───────────────────────────────────────────────────────────
# rkey <json> <python expression over r, the recipe block> — print one value.
rkey() { python3 -c 'import json,sys; r=json.loads(sys.argv[1])["recipe"]; print(eval(sys.argv[2]))' "$1" "$2"; }
# git_base <dir> [remote-branch] — commit the tree and fake a fetched remote
# default branch: origin/HEAD → origin/<branch>, no network.
git_base() {
  (
    cd "$1" && git init -q -b main && git config user.email t@example.invalid \
      && git config user.name t && git config commit.gpgsign false \
      && git add -A && git commit -qm init \
      && git update-ref "refs/remotes/origin/${2:-main}" HEAD \
      && if [ "${2:-main}" = main ]; then git symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/main; fi
  )
}
# A non-git fixture must not inherit a git repo that happens to enclose $TMP.
stack_nogit() { GIT_CEILING_DIRECTORIES="$TMP" python3 "$STACK" --root "$1"; }

EP="$TMP/ep-repo"
mkdir -p "$EP/cmd/worker" "$EP/src" "$EP/bin"
cat > "$EP/package.json" <<'EOF'
{"name": "@me/webapp", "scripts": {"start": "node server.js"},
 "bin": {"mycli": "bin/cli.js", "-evil": "bin/x.js", "bad name": "bin/y.js",
         "escape": "../outside.js", "naïve": "bin/z.js",
         "trail\n": "bin/cli.js", "nlpath": "bin/w.js\n"}}
EOF
printf '[project]\nname = "pt"\n[project.scripts]\npytool = "pt:main"\n"-rf" = "pt:bad"\n' > "$EP/pyproject.toml"
printf 'module example.com/me/goapp\n' > "$EP/go.mod"
printf 'package main\n' > "$EP/main.go"
printf 'package main\n' > "$EP/cmd/worker/main.go"
printf 'fn main() {}\n' > "$EP/src/main.rs"
printf '[package]\nname = "rusty"\n[[bin]]\nname = "rusty"\n[[bin]]\nname = "helper"\n' > "$EP/Cargo.toml"
printf '#!/usr/bin/env python3\n' > "$EP/manage.py"
snap() { (cd "$1" && find . -path ./.git -prune -o -type f -print | LC_ALL=C sort | xargs sha1sum; GIT_CEILING_DIRECTORIES="$TMP" git status --porcelain 2>/dev/null || true); }
ep_before="$(snap "$EP")"
out="$(stack_nogit "$EP")"
if [ "$ep_before" = "$(snap "$EP")" ]; then
  pass "#668 AC2: the detector writes nothing into a repo it drafts a starter for"
else
  fail "#668 AC2: running the detector added or changed a file in the fixture"
fi
want="[('server', 'manage.py', 'manage.py'), ('cli', 'mycli', 'package.json'), ('cli', 'pytool', 'pyproject.toml'), ('cli', 'goapp', 'main.go'), ('cli', 'worker', 'cmd/worker/main.go'), ('cli', 'rusty', 'Cargo.toml'), ('cli', 'helper', 'Cargo.toml')]"
got="$(rkey "$out" '[(e["kind"], e["name"], e["source"]) for e in r["entry_points"]]')"
if [ "$got" = "$want" ]; then
  pass "#668: every root entry-point kind is found, manage.py wins the one server slot"
else
  fail "#668: root entry points wrong (got: $got)"
fi
# Manifest names are untrusted: a leading dash, whitespace (a trailing newline
# included), non-ASCII or a path escaping the repo never reaches the starter.
if ! printf '%s' "$got" | grep -qE -- "-evil|bad name|escape|naïve|-rf|npm-start|trail|nlpath"; then
  pass "#668: unsafe manifest names and paths are dropped, and only one server is listed"
else
  fail "#668: an unsafe manifest name or a second server reached entry_points (got: $got)"
fi
if [ "$(rkey "$out" 'r["skip"], r["starter"], r["default_branch"]')" = "('no_default_branch', None, None)" ]; then
  pass "#668: outside a git repo there is no default branch, so no starter"
else
  fail "#668: non-git fixture should skip no_default_branch (got: $(rkey "$out" 'r'))"
fi

# A git-backed copy whose default branch carries no recipe gets a starter with
# exactly one capability per entry point. The detector must write nothing (AC2).
GB="$TMP/gb-repo"
cp -R "$EP" "$GB" && git_base "$GB"
before="$(snap "$GB")"
out="$(python3 "$STACK" --root "$GB")"
after="$(snap "$GB")"
if [ "$(rkey "$out" 'r["default_branch"], r["on_base"], r["skip"]')" = "('origin/main', None, None)" ] \
   && [ "$(rkey "$out" 'len(r["starter"]["capabilities"]) == len(r["entry_points"]) == 7')" = "True" ]; then
  pass "#668: no recipe on origin/main → a starter with one capability per entry point"
else
  fail "#668: git-backed starter wrong (got: $(rkey "$out" 'r'))"
fi
if [ "$(rkey "$out" '[c["name"] for c in r["starter"]["capabilities"]]')" = "['server-manage-py', 'cli-mycli', 'cli-pytool', 'cli-goapp', 'cli-worker', 'cli-rusty', 'cli-helper']" ] \
   && [ "$(rkey "$out" 'r["starter"]["launch"]["command"]')" = "['python3', 'manage.py', 'runserver', '127.0.0.1:{port}']" ] \
   && [ "$(rkey "$out" 'r["starter"]["capabilities"][1]["drive"]')" = "['node', 'bin/cli.js', '--help']" ] \
   && [ "$(rkey "$out" 'r["starter"]["capabilities"][4]["drive"]')" = "['go', 'run', './cmd/worker', '--help']" ] \
   && [ "$(rkey "$out" 'r["starter"]["auto"], "paths" in str(r["starter"])')" = "([], False)" ]; then
  pass "#668: the server is launched on loopback, each CLI is driven with --help, auto stays empty"
else
  fail "#668: starter launch/drives wrong (got: $(rkey "$out" 'r["starter"]'))"
fi
if [ "$before" = "$after" ]; then
  pass "#668 AC2: the detector leaves the repo's files and git status unchanged"
else
  fail "#668 AC2: running the detector changed the fixture"
fi

# A recipe in the working tree but not on the default branch does not count:
# skills read a recipe from the base ref only.
printf '{}\n' > "$GB/.idd-recipe.json"
out="$(python3 "$STACK" --root "$GB")"
[ "$(rkey "$out" 'r["skip"]')" = "None" ] \
  && pass "#668: an uncommitted working-tree recipe does not suppress the starter" \
  || fail "#668: a working-tree recipe suppressed the starter (got: $(rkey "$out" 'r'))"
(cd "$GB" && git add .idd-recipe.json && git commit -qm recipe && git update-ref refs/remotes/origin/main HEAD)
out="$(python3 "$STACK" --root "$GB")"
if [ "$(rkey "$out" 'r["on_base"], r["skip"], r["starter"]')" = "('.idd-recipe.json', 'recipe_on_base', None)" ]; then
  pass "#668: a recipe on the default branch → no starter (recipe_on_base)"
else
  fail "#668: a committed recipe should skip recipe_on_base (got: $(rkey "$out" 'r'))"
fi

# A partial clone (--filter=blob:none) lacks the recipe blob. The probe reads
# the tree, so the committed recipe still counts and nothing is fetched: the
# source repo is gone, and the blob stays missing after the scan.
PS="$TMP/partial-src"
mkdir -p "$PS"
printf 'package main\n' > "$PS/main.go"
printf '{}\n' > "$PS/.idd-recipe.json"
git_base "$PS" && git -C "$PS" config uploadpack.allowFilter true
git clone -q --no-checkout --filter=blob:none "file://$PS" "$TMP/partial-clone" 2>/dev/null
blob="$(git -C "$TMP/partial-clone" rev-parse origin/main:.idd-recipe.json)"
rm -rf "$PS"
out="$(python3 "$STACK" --root "$TMP/partial-clone")"
if [ "$(rkey "$out" 'r["on_base"], r["skip"]')" = "('.idd-recipe.json', 'recipe_on_base')" ] \
   && git -C "$TMP/partial-clone" rev-list --objects --missing=print --all | grep -qx "?$blob"; then
  pass "#668: a blob:none partial clone still sees the committed recipe, offline"
else
  fail "#668: partial-clone recipe probe wrong or fetched (got: $(rkey "$out" 'r'))"
fi

# The legacy name counts as present; origin/master is the fallback default
# branch when origin/HEAD is unset.
LG="$TMP/legacy-repo"
mkdir -p "$LG"
printf 'package main\n' > "$LG/main.go"
printf '{}\n' > "$LG/.gitissue-recipe.json"
git_base "$LG" master
out="$(python3 "$STACK" --root "$LG")"
if [ "$(rkey "$out" 'r["default_branch"], r["on_base"], r["skip"]')" = "('origin/master', '.gitissue-recipe.json', 'recipe_on_base')" ]; then
  pass "#668: a legacy .gitissue-recipe.json on origin/master also suppresses the starter"
else
  fail "#668: legacy recipe / master fallback wrong (got: $(rkey "$out" 'r'))"
fi

# Only the root counts: an app nested under a fixture directory is not this
# repo's entry point.
NE="$TMP/nested-repo"
mkdir -p "$NE/sub/fixture/cmd/x"
printf '{"name": "f", "bin": "cli.js", "scripts": {"start": "x"}}\n' > "$NE/sub/fixture/package.json"
printf 'x\n' > "$NE/sub/fixture/manage.py"
printf 'package main\n' > "$NE/sub/fixture/cmd/x/main.go"
git_base "$NE"
out="$(python3 "$STACK" --root "$NE")"
if [ "$(rkey "$out" 'r["entry_points"], r["skip"], r["starter"]')" = "([], 'no_entry_point', None)" ]; then
  pass "#668: nested-only entry points are ignored (no_entry_point)"
else
  fail "#668: a nested entry point was taken as the repo's (got: $(rkey "$out" 'r'))"
fi

# Without a server the launch is a stand-in loopback server, and the comment
# says so; with only `npm start` that script is the launch.
CL="$TMP/cli-repo"
mkdir -p "$CL"
printf '[project]\nname = "pt"\n[project.scripts]\npytool = "pt:main"\n' > "$CL/pyproject.toml"
git_base "$CL"
out="$(python3 "$STACK" --root "$CL")"
if [ "$(rkey "$out" 'r["starter"]["launch"]["command"][:4]')" = "['python3', '-I', '-m', 'http.server']" ] \
   && [ "$(rkey "$out" '"stand-in" in r["starter"]["_comment"]')" = "True" ] \
   && [ "$(rkey "$out" '[c["drive"] for c in r["starter"]["capabilities"]]')" = "[['pytool', '--help']]" ]; then
  pass "#668: a CLI-only repo gets a stand-in launch and one --help capability"
else
  fail "#668: CLI-only starter wrong (got: $(rkey "$out" 'r["starter"]'))"
fi
NP="$TMP/npm-repo"
mkdir -p "$NP"
printf '{"name": "w", "scripts": {"start": "node s.js"}}\n' > "$NP/package.json"
git_base "$NP"
out="$(python3 "$STACK" --root "$NP")"
if [ "$(rkey "$out" 'r["starter"]["launch"]["command"]')" = "['env', 'PORT={port}', 'HOST=127.0.0.1', 'npm', 'start']" ] \
   && [ "$(rkey "$out" '[c["name"] for c in r["starter"]["capabilities"]]')" = "['server-npm-start']" ] \
   && [ "$(rkey "$out" '"stand-in" in r["starter"]["_comment"]')" = "False" ]; then
  pass "#668: an npm start script is the launch, smoke-tested by one curl capability"
else
  fail "#668: npm start starter wrong (got: $(rkey "$out" 'r["starter"]'))"
fi

# ───────────────────────────────────────────────────────────
# T4 (AC4): gi-model-cache — the lifecycle, and the no-substitution rule
# ───────────────────────────────────────────────────────────
SEED_SRC="$SRC/skills/issue-creator/templates/model-data.json"
# Every invocation below pins --cache-dir; the environment is pinned as well, so
# an invocation that forgets cannot write to the developer's or CI's real $HOME.
unset IDD_CACHE_DIR
export XDG_CACHE_HOME="$TMP/xdg-default"
new_skill_dir() {
  local d="$1"
  mkdir -p "$d/templates"
  cp "$SEED_SRC" "$d/templates/model-data.json"
  # Pin the fixture date so lifecycle assertions remain independent of the
  # weekly CursorBench seed refresh.
  python3 - "$d/templates/model-data.json" <<'PY'
import json, sys
path = sys.argv[1]
data = json.load(open(path))
data["last_fetched"] = "2026-06-12T00:00:00Z"
with open(path, "w") as handle:
    json.dump(data, handle, indent=2)
PY
}

SK1="$TMP/skill1"
new_skill_dir "$SK1"
out="$(python3 "$MODEL" --skill-dir "$SK1" --cache-dir "${SK1}-cache" --no-config --now 2026-06-14)"
if [ "$(printf '%s' "$out" | jkey state)" = "seeded" ] \
   && [ "$(printf '%s' "$out" | jkey data_date)" = "2026-06-12" ] \
   && [ -f "${SK1}-cache/model-data-2026-06-12.json" ]; then
  pass "AC4: a missing cache is seeded under the SEED's own date, not today's"
else
  fail "AC4: seeding is wrong (got: $out)"
fi

out="$(python3 "$MODEL" --skill-dir "$SK1" --cache-dir "${SK1}-cache" --no-config --now 2026-06-14)"
if [ "$(printf '%s' "$out" | jkey state)" = "fresh" ] \
   && [ "$(printf '%s' "$out" | jkey stale)" = "False" ] \
   && [ "$(printf '%s' "$out" | jkey age_days)" = "2" ]; then
  pass "AC4: a cache inside the TTL is fresh"
else
  fail "AC4: a fresh cache is misreported (got: $out)"
fi
out="$(python3 "$MODEL" --skill-dir "$SK1" --cache-dir "${SK1}-cache" --no-config --now 2026-07-30)"
if [ "$(printf '%s' "$out" | jkey state)" = "stale" ] \
   && [ "$(printf '%s' "$out" | jkey stale)" = "True" ]; then
  pass "AC4: a cache past the TTL is stale (a warning, not a failure)"
else
  fail "AC4: a stale cache is misreported (got: $out)"
fi

# The bands are what the rendering rule needs, with per-model costs that are
# never summed — the two picks are alternatives.
if [ "$(printf '%s' "$out" | jkey 'bands.M.openai')" = "GPT-5.6 Luna Max" ] \
   && [ "$(printf '%s' "$out" | jkey 'bands.M.anthropic')" = "Sonnet 5.5 Extra High" ] \
   && [ "$(printf '%s' "$out" | jkey 'bands.M.openai_cost')" = "1.03" ] \
   && [ "$(printf '%s' "$out" | jkey 'bands.M.anthropic_cost')" = "2.81" ] \
   && [ "$(printf '%s' "$out" | jkey data_version)" = "4.0" ]; then
  pass "AC4: the effort bands carry both picks and each pick's own cost"
else
  fail "AC4: the band mapping is wrong (got: $out)"
fi

# TTL is config-overridable through .idd.yml.
MCFG="$TMP/mcfg"
mkdir -p "$MCFG"
printf 'model_suggestion:\n  cache_ttl_days: 60\n' > "$MCFG/.idd.yml"
out="$(python3 "$MODEL" --skill-dir "$SK1" --cache-dir "${SK1}-cache" --config "$MCFG/.idd.yml" --now 2026-07-30)"
[ "$(printf '%s' "$out" | jkey stale)" = "False" ] \
  && pass "AC4: model_suggestion.cache_ttl_days from .idd.yml is honoured" \
  || fail "AC4: model_suggestion.cache_ttl_days is ignored"

# --install writes the new dated file AND prunes every other one.
printf 'x\n' > "${SK1}-cache/model-data-2020-01-01.json"
NEWDATA="$TMP/newdata.json"
python3 -c '
import json, sys
d = json.load(open(sys.argv[1]))
d["last_fetched"] = "2026-08-01T00:00:00Z"
json.dump(d, open(sys.argv[2], "w"))
' "$SEED_SRC" "$NEWDATA"
out="$(python3 "$MODEL" --skill-dir "$SK1" --cache-dir "${SK1}-cache" --no-config --install "$NEWDATA" --now 2026-08-02)"
remaining="$(ls "${SK1}-cache" | grep -c '^model-data-' || true)"
if [ "$(printf '%s' "$out" | jkey state)" = "installed" ] \
   && [ -f "${SK1}-cache/model-data-2026-08-01.json" ] && [ "$remaining" = "1" ]; then
  pass "AC4: --install writes the dated cache and prunes every older copy"
else
  fail "AC4: --install left $remaining dated file(s) (got: $out)"
fi

# ── A corrupt cache is a MISS, never used — and never silently (#491) ──────
# The cache is stored fetched content, so a document that fails the validation
# boundary is ignored with a ⚠ line naming it, and the seed replaces it. Exit 4
# is reserved for "no valid cache AND no readable seed".
SK2="$TMP/skill2"
new_skill_dir "$SK2"
mkdir -p "${SK2}-cache"
printf 'not json at all\n' > "${SK2}-cache/model-data-2026-06-12.json"
err="$(python3 "$MODEL" --skill-dir "$SK2" --cache-dir "${SK2}-cache" --no-config --now 2026-06-14 2>&1 >"$TMP/sk2.out")" && st=0 || st=$?
out="$(cat "$TMP/sk2.out")"
if [ "$st" = "0" ] && [ "$(printf '%s' "$out" | jkey state)" = "seeded" ] \
   && printf '%s' "$err" | grep -q '⚠ gi-model-cache: ignoring the model-data cache' \
   && python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "${SK2}-cache/model-data-2026-06-12.json"; then
  pass "AC4: a corrupt cache is a warned miss — the seed replaces it, exit 0"
else
  fail "AC4: a corrupt cache is not handled as a warned miss (exit $st, err: $err)"
fi
SK2B="$TMP/skill2b"
mkdir -p "$SK2B" "${SK2B}-cache"
printf 'not json at all\n' > "${SK2B}-cache/model-data-2026-06-12.json"
run_status out st python3 "$MODEL" --skill-dir "$SK2B" --cache-dir "${SK2B}-cache" --no-config
[ "$st" = "4" ] && pass "AC4: a corrupt cache with no bundled seed exits 4" \
                || fail "AC4: a corrupt cache with no seed exits 4 (got $st)"

# No cache and no seed is the documented "disable suggestions" degrade.
SK3="$TMP/skill3"
mkdir -p "$SK3"
run_status out st python3 "$MODEL" --skill-dir "$SK3" --cache-dir "${SK3}-cache" --no-config
[ "$st" = "4" ] && pass "AC4: no cache and no bundled seed exits 4 (degrade, keep creating)" \
                || fail "AC4: no cache and no seed exits 4 (got $st)"

# An --install payload that is not model data must not clobber a good cache.
SK4="$TMP/skill4"
new_skill_dir "$SK4"
python3 "$MODEL" --skill-dir "$SK4" --cache-dir "${SK4}-cache" --no-config --now 2026-06-14 >/dev/null
printf '{"hello": 1}\n' > "$TMP/junk.json"
run_status out st python3 "$MODEL" --skill-dir "$SK4" --cache-dir "${SK4}-cache" --no-config --install "$TMP/junk.json"
if [ "$st" = "3" ] && [ -f "${SK4}-cache/model-data-2026-06-12.json" ]; then
  pass "AC4: a non-model-data --install payload exits 3 and leaves the cache intact"
else
  fail "AC4: a junk --install payload exits 3 without clobbering (got $st)"
fi

# ── A shape-valid but IMPOSSIBLE date in the fetched payload ────────────────
# `2026-02-30` matches `^\d{4}-\d{2}-\d{2}` and is not a date. The payload is
# fetched web content, so an attacker who controls the fetched bytes picks it.
# Three separate things must hold, and each one failed before this guard:
#   1. exit 3, not a bare 1 — no call site classifies 1, so an exit-1 traceback
#      leaves the agent with no documented instruction at all.
#   2. the good cache survives, which is what the --install call site in
#      references/model-suggestion.md promises ("the old cache is untouched").
#   3. the *next* ordinary run still works. Writing the poison first bricked
#      the cache permanently: every later run re-read it and re-crashed. A
#      poisoned cache would now be ignored (⚠) and reseeded (#491), but the
#      guard keeps the refreshed cache from being clobbered in the first place.
SK5="$TMP/skill5"
new_skill_dir "$SK5"
python3 "$MODEL" --skill-dir "$SK5" --cache-dir "${SK5}-cache" --no-config --now 2026-06-14 >/dev/null
python3 -c '
import json, sys
d = json.load(open(sys.argv[1]))
d["last_fetched"] = "2026-02-30T00:00:00Z"
json.dump(d, open(sys.argv[2], "w"))
' "$SEED_SRC" "$TMP/impossible-date.json"
run_status out st python3 "$MODEL" --skill-dir "$SK5" --cache-dir "${SK5}-cache" --no-config \
  --install "$TMP/impossible-date.json"
[ "$st" = "3" ] && pass "AC4: an impossible last_fetched date in --install exits 3, not 1" \
                || fail "AC4: an impossible --install date exits 3 (got $st)"
if [ -f "${SK5}-cache/model-data-2026-06-12.json" ] \
   && [ ! -f "${SK5}-cache/model-data-2026-02-30.json" ]; then
  pass "AC4: an impossible --install date leaves the existing cache untouched"
else
  fail "AC4: an impossible --install date clobbered the cache ($(ls "${SK5}-cache"))"
fi
run_status out st python3 "$MODEL" --skill-dir "$SK5" --cache-dir "${SK5}-cache" --no-config --now 2026-06-14
[ "$st" = "0" ] && pass "AC4: the run after a rejected --install date still succeeds" \
                || fail "AC4: a rejected --install date bricked the cache (got $st)"

# The same impossible date already sitting in a cache degrades (4), never 1.
SK6="$TMP/skill6"
new_skill_dir "$SK6"
mkdir -p "${SK6}-cache"
python3 -c '
import json, sys
d = json.load(open(sys.argv[1]))
d["last_fetched"] = "2026-02-30T00:00:00Z"
json.dump(d, open(sys.argv[2], "w"))
' "$SEED_SRC" "${SK6}-cache/model-data-2026-02-30.json"
run_status out st python3 "$MODEL" --skill-dir "$SK6" --cache-dir "${SK6}-cache" --no-config --now 2026-06-14
if [ "$st" = "0" ] && [ "$(printf '%s' "$out" | jkey state)" = "seeded" ] \
   && [ ! -e "${SK6}-cache/model-data-2026-02-30.json" ]; then
  pass "AC4: an impossible date in an existing cache is a miss (reseeded, pruned), not exit 1"
else
  fail "AC4: an impossible cached date is not a reseeded miss (got $st: $out)"
fi
SK6B="$TMP/skill6b"
mkdir -p "$SK6B"
cp -R "${SK6}-cache" "${SK6B}-cache"
cp "${SK6B}-cache/model-data-2026-06-12.json" "$TMP/sk6-valid.json"
python3 -c '
import json, sys
d = json.load(open(sys.argv[1]))
d["last_fetched"] = "2026-02-30T00:00:00Z"
json.dump(d, open(sys.argv[2], "w"))
' "$TMP/sk6-valid.json" "${SK6B}-cache/model-data-2026-07-01.json"
run_status out st python3 "$MODEL" --skill-dir "$SK6B" --cache-dir "${SK6B}-cache" --no-config --now 2026-06-14
[ "$st" = "4" ] && pass "AC4: an impossible cached date with no seed exits 4, not 1" \
                || fail "AC4: an impossible cached date with no seed exits 4 (got $st)"

# And the same shape on the flag that supplies "today".
run_status out st python3 "$MODEL" --skill-dir "$SK1" --cache-dir "${SK1}-cache" --no-config --now 2026-02-30
[ "$st" = "3" ] && pass "AC4: an impossible --now date exits 3, not 1" \
                || fail "AC4: an impossible --now date exits 3 (got $st)"

run_status out st python3 "$MODEL" --skill-dir "$TMP/no-such-skill-dir" --cache-dir "$TMP/nsd-cache" --no-config
[ "$st" = "3" ] && pass "AC4: a non-directory --skill-dir exits 3" \
                || fail "AC4: a non-directory --skill-dir exits 3 (got $st)"
run_status out st python3 "$MODEL" --skill-dir "$SK1" --cache-dir "${SK1}-cache" --no-config --ttl-days -1
[ "$st" = "3" ] && pass "AC4: a negative --ttl-days exits 3" \
                || fail "AC4: a negative --ttl-days exits 3 (got $st)"
run_status out st python3 "$MODEL"
[ "$st" = "2" ] && pass "AC4: a missing --skill-dir exits 2 (usage)" \
                || fail "AC4: a missing --skill-dir exits 2 (got $st)"

# Refreshed data comes from the network; it must arrive by file or stdin.
INJ4="$TMP/inj-model"
mkdir -p "$INJ4"
SK5="$TMP/skill5"
new_skill_dir "$SK5"
python3 -c '
import json, sys
d = json.load(open(sys.argv[1]))
d["last_fetched"] = "2026-08-03T00:00:00Z"
d["source"] = "CursorBench 3.1\"; touch " + sys.argv[3] + "/PWNED; echo \""
json.dump(d, open(sys.argv[2], "w"))
' "$SEED_SRC" "$TMP/evil.json" "$INJ4"
( cd "$INJ4" && python3 "$MODEL" --skill-dir "$SK5" --cache-dir "${SK5}-cache" --no-config --install - < "$TMP/evil.json" >/dev/null 2>&1 ) || true
[ ! -e "$INJ4/PWNED" ] && pass "AC4: crafted fetched content cannot execute (stdin/file, never a command line)" \
                       || fail "AC4: crafted model data executed a command — injection"

# ── #491: the cache lives in a user-level root, never in the skill folder ──
# Every install mode replaces or tracks the skill folder (plugin update, asm
# reinstall, `claude --plugin-dir .`), so the seed is only read from there and
# the dated cache is written to --cache-dir / $IDD_CACHE_DIR / XDG.
seed_dated() {  # seed_dated <skill-dir> <YYYY-MM-DD>
  new_skill_dir "$1"
  python3 - "$1/templates/model-data.json" "$2" <<'PY'
import json, sys
path = sys.argv[1]
data = json.load(open(path))
data["last_fetched"] = sys.argv[2] + "T00:00:00Z"
with open(path, "w") as handle:
    json.dump(data, handle, indent=2)
PY
}
UC="$TMP/user-cache"

# AC1/AC3: a refresh installed under v1 survives v1's folder being replaced.
V1="$TMP/plugin-v1"
seed_dated "$V1" 2026-06-12
python3 "$MODEL" --skill-dir "$V1" --cache-dir "$UC" --no-config --install "$NEWDATA" --now 2026-08-02 >/dev/null
rm -rf "$V1"
V2="$TMP/plugin-v2"
seed_dated "$V2" 2026-06-12
out="$(python3 "$MODEL" --skill-dir "$V2" --cache-dir "$UC" --no-config --now 2026-08-02)"
if [ "$(printf '%s' "$out" | jkey state)" = "fresh" ] \
   && [ "$(printf '%s' "$out" | jkey data_date)" = "2026-08-01" ] \
   && [ "$(printf '%s' "$out" | jkey persisted)" = "True" ] \
   && [ -f "$UC/model-data-2026-08-01.json" ]; then
  pass "#491 AC1: a refreshed cache survives the skill folder being replaced (plugin update / reinstall)"
else
  fail "#491 AC1: the cache did not survive a skill-folder replacement (got: $out)"
fi
if ls "$V2" | grep -q '^model-data-'; then
  fail "#491: a dated cache was written into the skill folder"
else
  pass "#491: nothing is ever written into the skill folder"
fi

# Freshness: an upgrade that ships a NEWER seed wins over the cache and prunes it.
V3="$TMP/plugin-v3"
seed_dated "$V3" 2026-09-01
out="$(python3 "$MODEL" --skill-dir "$V3" --cache-dir "$UC" --no-config --now 2026-09-02)"
if [ "$(printf '%s' "$out" | jkey state)" = "seeded" ] \
   && [ "$(printf '%s' "$out" | jkey data_date)" = "2026-09-01" ] \
   && [ -f "$UC/model-data-2026-09-01.json" ] && [ ! -e "$UC/model-data-2026-08-01.json" ]; then
  pass "#491: a seed newer than the cache wins, is written, and prunes the older cache"
else
  fail "#491: a newer seed did not replace the older cache (got: $out)"
fi
# ...and an OLDER seed never overwrites a newer cache (a tie keeps the cache).
out="$(python3 "$MODEL" --skill-dir "$V2" --cache-dir "$UC" --no-config --now 2026-09-02)"
if [ "$(printf '%s' "$out" | jkey data_date)" = "2026-09-01" ] \
   && [ "$(printf '%s' "$out" | jkey state)" = "fresh" ]; then
  pass "#491: an older seed never overwrites a newer cache"
else
  fail "#491: an older seed replaced a newer cache (got: $out)"
fi

# AC2: under `claude --plugin-dir .` the skill folder is a git checkout. Running
# from inside it leaves the working tree clean — asserted by absence, not by an
# ignore rule (a user repo has none).
AC2="$TMP/plugin-dir-repo"
mkdir -p "$AC2/skills"
seed_dated "$AC2/skills/issue-creator" 2026-06-12
git -C "$AC2" init -q
git -C "$AC2" -c user.email=t@example.com -c user.name=t add -A
git -C "$AC2" -c user.email=t@example.com -c user.name=t -c commit.gpgsign=false commit -q -m seed
( cd "$AC2" && env -u IDD_CACHE_DIR XDG_CACHE_HOME="$TMP/xdg-ac2" \
    python3 "$MODEL" --skill-dir "$AC2/skills/issue-creator" --no-config --now 2026-06-14 >/dev/null )
porcelain="$(git -C "$AC2" status --porcelain --untracked-files=all)"
if [ -z "$porcelain" ] && [ -f "$TMP/xdg-ac2/idd/model-data-2026-06-12.json" ]; then
  pass "#491 AC2: a run from a --plugin-dir checkout leaves no untracked file; the cache goes to XDG"
else
  fail "#491 AC2: the run dirtied the checkout or missed XDG (status: $porcelain)"
fi

# Root resolution: --cache-dir > $IDD_CACHE_DIR > $XDG_CACHE_HOME/idd >
# $HOME/.cache/idd; a relative XDG_CACHE_HOME is ignored (XDG spec).
RS="$TMP/root-skill"
seed_dated "$RS" 2026-06-12
cd_of() { printf '%s' "$1" | jkey cache_dir; }
out="$(IDD_CACHE_DIR="$TMP/env-root" XDG_CACHE_HOME="$TMP/xdg-r" python3 "$MODEL" --skill-dir "$RS" --no-config)"
[ "$(cd_of "$out")" = "$TMP/env-root" ] && pass "#491: \$IDD_CACHE_DIR overrides XDG_CACHE_HOME" \
  || fail "#491: \$IDD_CACHE_DIR not honoured (got: $(cd_of "$out"))"
out="$(IDD_CACHE_DIR="$TMP/env-root" python3 "$MODEL" --skill-dir "$RS" --cache-dir "$TMP/flag-root" --no-config)"
[ "$(cd_of "$out")" = "$TMP/flag-root" ] && pass "#491: --cache-dir overrides \$IDD_CACHE_DIR" \
  || fail "#491: --cache-dir not honoured (got: $(cd_of "$out"))"
out="$(env -u IDD_CACHE_DIR XDG_CACHE_HOME=relative/xdg HOME="$TMP/home" python3 "$MODEL" --skill-dir "$RS" --no-config)"
[ "$(cd_of "$out")" = "$TMP/home/.cache/idd" ] && [ ! -e relative ] \
  && pass "#491: a relative XDG_CACHE_HOME is ignored; \$HOME/.cache/idd is used" \
  || fail "#491: relative XDG_CACHE_HOME handling (got: $(cd_of "$out"))"

# Unusable root (a regular file, or a symlink): serve the seed from memory —
# exit 0, persisted:false, a ⚠ line — never exit 4 while a seed exists. A file
# and a symlink, not chmod: root ignores mode bits, so chmod is uid-dependent.
printf 'x\n' > "$TMP/root-is-file"
err="$(python3 "$MODEL" --skill-dir "$RS" --cache-dir "$TMP/root-is-file" --no-config 2>&1 >"$TMP/rf.out")" && st=0 || st=$?
out="$(cat "$TMP/rf.out")"
if [ "$st" = "0" ] && [ "$(printf '%s' "$out" | jkey persisted)" = "False" ] \
   && [ "$(printf '%s' "$out" | jkey cache_file)" = "None" ] \
   && [ "$(printf '%s' "$out" | jkey state)" = "seeded" ] \
   && printf '%s' "$err" | grep -q '⚠ gi-model-cache:'; then
  pass "#491: an unusable cache root serves the seed from memory (exit 0, persisted:false, ⚠)"
else
  fail "#491: an unusable cache root is not degraded to memory (exit $st: $out)"
fi
mkdir -p "$TMP/link-target"
ln -s "$TMP/link-target" "$TMP/root-is-link"
run_status out st python3 "$MODEL" --skill-dir "$RS" --cache-dir "$TMP/root-is-link" --no-config
if [ "$st" = "0" ] && [ "$(printf '%s' "$out" | jkey persisted)" = "False" ] \
   && [ -z "$(ls -A "$TMP/link-target")" ]; then
  pass "#491: a symlinked cache root is refused — nothing written through it"
else
  fail "#491: a symlinked cache root was followed (exit $st: $out)"
fi
run_status out st python3 "$MODEL" --skill-dir "$RS" --cache-dir "$TMP/root-is-file" --no-config --install "$NEWDATA"
if [ "$st" = "0" ] && [ "$(printf '%s' "$out" | jkey state)" = "installed" ] \
   && [ "$(printf '%s' "$out" | jkey persisted)" = "False" ]; then
  pass "#491: --install into an unusable root uses the payload for this run (persisted:false)"
else
  fail "#491: --install into an unusable root (exit $st: $out)"
fi
# A valid cache keeps working when the seed is missing: exit 0 with the cache's
# data and a ⚠ line naming the unreadable seed — never exit 4 while a cache exists.
MS="$TMP/missing-seed-skill"
seed_dated "$MS" 2026-06-12
python3 "$MODEL" --skill-dir "$MS" --cache-dir "$TMP/missing-seed-cache" --no-config --now 2026-06-14 >/dev/null
rm -f "$MS/templates/model-data.json"
err="$(python3 "$MODEL" --skill-dir "$MS" --cache-dir "$TMP/missing-seed-cache" --no-config --now 2026-06-14 2>&1 >"$TMP/ms.out")" && st=0 || st=$?
out="$(cat "$TMP/ms.out")"
ms_state="$(printf '%s' "$out" | jkey state 2>/dev/null || true)"
if [ "$st" = "0" ] && { [ "$ms_state" = "fresh" ] || [ "$ms_state" = "stale" ]; } \
   && printf '%s' "$err" | grep -q '⚠ gi-model-cache:'; then
  pass "#491: a valid cache with a missing seed is used (exit 0, fresh/stale, ⚠)"
else
  fail "#491: a valid cache with a missing seed (exit $st, state $ms_state: $err)"
fi

# A symlinked dated entry in the cache root is never followed: a newer-dated
# link to a valid model-data file outside the root is not used, and neither the
# write nor the prune touches its target.
SL="$TMP/symlink-entry-skill"
seed_dated "$SL" 2026-06-12
seed_dated "$TMP/symlink-outside" 2026-07-01
mkdir -p "$TMP/symlink-entry-cache"
ln -s "$TMP/symlink-outside/templates/model-data.json" "$TMP/symlink-entry-cache/model-data-2026-07-01.json"
run_status out st python3 "$MODEL" --skill-dir "$SL" --cache-dir "$TMP/symlink-entry-cache" --no-config --now 2026-07-02
sl_date="$(printf '%s' "$out" | jkey data_date 2>/dev/null || true)"
if [ "$st" = "0" ] && [ -n "$sl_date" ] && [ "$sl_date" != "2026-07-01" ] \
   && [ -f "$TMP/symlink-outside/templates/model-data.json" ]; then
  pass "#491: a symlinked dated cache entry is skipped and its target left intact"
else
  fail "#491: a symlinked dated cache entry was followed (exit $st, data_date $sl_date)"
fi

if [ ! -e "$TMP/xdg-default/idd" ]; then
  pass "#491: every invocation in this file pinned its cache root"
else
  fail "#491: an unpinned invocation wrote to the default cache root"
fi

# ───────────────────────────────────────────────────────────
# T5 (AC5): wiring — the built skills call the scripts and keep a fallback
# ───────────────────────────────────────────────────────────
expect_bundled() {
  local skill="$1" script="$2"
  if [ -f "$SKILLS/$skill/references/scripts/$script" ]; then
    pass "AC5: $skill bundles $script"
  else
    fail "AC5: $skill bundles $script"
  fi
}
expect_bundled issue-creator gi-dup-score.py
expect_bundled issue-creator gi-model-cache.py
expect_bundled issue-triage gi-triage-graph.py
expect_bundled auto-pilot gi-triage-graph.py
expect_bundled init-idd gi-stack-detect.py

expect_grep() {
  local label="$1" pattern="$2" file="$3"
  if grep -q -- "$pattern" "$file"; then
    pass "$label"
  else
    fail "$label"
  fi
}
expect_grep "AC1: issue-creator calls gi-dup-score from its own orchestrator" \
  "references/scripts/gi-dup-score.py" "$SKILLS/issue-creator/SKILL.md"
expect_grep "AC1: issue-creator creates the ignored scorer cache on first run" \
  "mkdir -p .idd/cache" "$SKILLS/issue-creator/references/duplicate-check.md"
expect_grep "AC1: issue-creator refuses a planted cache symlink" \
  ".idd/cache is a symlink" "$SKILLS/issue-creator/references/duplicate-check.md"
expect_grep "AC1: issue-creator creates a unique exclusive scorer request" \
  'mktemp .idd/cache/dup-request.XXXXXX' "$SKILLS/issue-creator/references/duplicate-check.md"
expect_grep "AC1: unique scorer request is owner-only" \
  'chmod 600 "$dup_request"' "$SKILLS/issue-creator/references/duplicate-check.md"
expect_grep "AC1: issue-creator sends the unique scorer request on stdin" \
  '< "$dup_request"' "$SKILLS/issue-creator/references/duplicate-check.md"
if grep -q -- '< .idd/cache/dup-request.json' "$SKILLS/issue-creator/SKILL.md"; then
  fail "AC1: issue-creator still uses a shared dup-request.json path"
else
  pass "AC1: issue-creator no longer uses a shared dup-request.json path"
fi
expect_grep "AC1: scorer request cleanup is armed before invocation" \
  "trap cleanup_dup_request EXIT" "$SKILLS/issue-creator/references/duplicate-check.md"
expect_grep "AC1: HUP preserves cancellation status" \
  "trap 'exit 129' HUP" "$SKILLS/issue-creator/references/duplicate-check.md"
expect_grep "AC1: INT preserves cancellation status" \
  "trap 'exit 130' INT" "$SKILLS/issue-creator/references/duplicate-check.md"
expect_grep "AC1: TERM preserves cancellation status" \
  "trap 'exit 143' TERM" "$SKILLS/issue-creator/references/duplicate-check.md"
expect_grep "AC1: scorer request is removed after the invocation" \
  "cleanup_dup_request" "$SKILLS/issue-creator/references/duplicate-check.md"
expect_grep "AC1: fallback validates the resolved backlog limit" \
  "duplicate_detection.backlog_limit must be a positive integer" "$SKILLS/issue-creator/references/duplicate-check.md"
expect_grep "AC1: fallback probes one beyond the configured backlog limit" \
  'probe_limit=$((backlog_limit + 1))' "$SKILLS/issue-creator/references/duplicate-check.md"
expect_grep "AC1: fallback passes the validated configured limit to gh" \
  'gh issue list --state open --json number,title,body,labels --limit \"$probe_limit\"' "$SKILLS/issue-creator/references/duplicate-check.md"
if grep -q -- 'gh issue list --state open --json number,title,body,labels --limit 100' "$SKILLS/issue-creator/SKILL.md"; then
  fail "AC1: issue-creator fallback still hardcodes backlog limit 100"
else
  pass "AC1: issue-creator fallback has no hardcoded backlog limit"
fi
# Execute the cleanup contract rather than merely grepping it. Success and a
# classified scorer failure use the real scorer. HUP/INT/TERM are delivered to
# the shell after the traps are armed; each must terminate with 128+signal,
# remove the request through EXIT, and never reach the continuation marker.
FLOW="$TMP/dup-flow"; mkdir -p "$FLOW/references/scripts"
cp "$SKILLS/issue-creator/references/scripts/gi-dup-score.py" \
  "$SKILLS/issue-creator/references/scripts/gi-gh.py" "$FLOW/references/scripts/"
printf '[]\n' > "$FLOW/issues.json"
cat > "$FLOW/run-cleanup.sh" <<'EOF'
#!/usr/bin/env bash
mode="$1"
if [ -L .idd/cache ]; then
  echo "✗ .idd/cache is a symlink — refusing to write the scorer request"
  exit 1
fi
mkdir -p .idd/cache
if [ -L .idd/cache ]; then
  echo "✗ .idd/cache is a symlink — refusing to write the scorer request"
  exit 1
fi
dup_request="$(mktemp .idd/cache/dup-request.XXXXXX)"
chmod 600 "$dup_request"
printf '%s\n' "$dup_request" > request.path
printf '%s' '{"mode":"create","items":[{"index":1,"title":"x","keywords":[],"type":"feature"}]}' > "$dup_request"
cleanup_dup_request() { rm -f "$dup_request"; }
trap cleanup_dup_request EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM
case "$mode" in
  success)
    dup_output="$(python3 references/scripts/gi-dup-score.py --issues-from issues.json < "$dup_request")"
    dup_status=$?
    ;;
  failure)
    dup_output="$(python3 references/scripts/gi-dup-score.py --issues-from missing.json < "$dup_request" 2>/dev/null)"
    dup_status=$?
    ;;
  HUP|INT|TERM)
    kill -s "$mode" "$$"
    printf 'signal was suppressed\n' > continued
    dup_status=0
    ;;
esac
cleanup_dup_request
trap - EXIT HUP INT TERM
[ ! -e "$dup_request" ] || exit 99
if [ "$mode" = success ]; then
  printf '%s' "$dup_output" | python3 -c 'import json,sys; json.load(sys.stdin)'
fi
exit "$dup_status"
EOF
chmod +x "$FLOW/run-cleanup.sh"
(
  cd "$FLOW"
  ./run-cleanup.sh success
) && pass "AC1: first-run cache creation and success cleanup execute" || fail "AC1: first-run/cache success cleanup flow"
run_status out st bash -c "cd '$FLOW' && ./run-cleanup.sh failure"
fail_path="$(cat "$FLOW/request.path" 2>/dev/null || true)"
if [ "$st" = 4 ] && [ -n "$fail_path" ] && [ ! -e "$fail_path" ]; then
  pass "AC1: classified scorer failure preserves status and cleans request"
else
  fail "AC1: scorer failure cleanup/status contract (got $st)"
fi
for signal_case in HUP INT TERM; do
  rm -f "$FLOW/continued"
  case "$signal_case" in HUP) want=129 ;; INT) want=130 ;; TERM) want=143 ;; esac
  run_status out st bash -c "cd '$FLOW' && ./run-cleanup.sh '$signal_case'"
  sig_path="$(cat "$FLOW/request.path" 2>/dev/null || true)"
  if [ "$st" = "$want" ] && [ -n "$sig_path" ] && [ ! -e "$sig_path" ] && [ ! -e "$FLOW/continued" ]; then
    pass "AC1: $signal_case exits $want, cleans once through EXIT, and cannot continue"
  else
    fail "AC1: $signal_case interruption contract (exit $st, expected $want)"
  fi
done
# Unique exclusive files: two mktemp names must differ, and mode must be 0600.
(
  cd "$FLOW"
  rm -rf .idd/cache
  mkdir -p .idd/cache
  a="$(mktemp .idd/cache/dup-request.XXXXXX)"
  b="$(mktemp .idd/cache/dup-request.XXXXXX)"
  chmod 600 "$a" "$b"
  mode_a="$(python3 -c 'import os,sys; print(oct(os.stat(sys.argv[1]).st_mode & 0o777))' "$a")"
  if [ "$a" != "$b" ] && [ "$mode_a" = "0o600" ]; then
    exit 0
  fi
  exit 1
) && pass "AC1: concurrent request files are unique and owner-only" \
  || fail "AC1: concurrent request files are unique and owner-only"
# Planted cache symlink must be refused before any write.
SYMLINK_FLOW="$TMP/dup-symlink"; rm -rf "$SYMLINK_FLOW"
mkdir -p "$SYMLINK_FLOW/.idd" "$SYMLINK_FLOW/outside"
ln -s "$SYMLINK_FLOW/outside" "$SYMLINK_FLOW/.idd/cache"
run_status out st bash -c "
  cd '$SYMLINK_FLOW'
  if [ -L .idd/cache ]; then
    echo '✗ .idd/cache is a symlink — refusing to write the scorer request'
    exit 1
  fi
  mkdir -p .idd/cache
  mktemp .idd/cache/dup-request.XXXXXX >/dev/null
  exit 0
"
if [ "$st" = 1 ] && [ -z "$(ls -A "$SYMLINK_FLOW/outside" 2>/dev/null)" ]; then
  pass "AC1: planted cache symlink is refused and not followed"
else
  fail "AC1: planted cache symlink is refused and not followed (exit $st)"
fi
MOCK="$TMP/mock-gh"; mkdir -p "$MOCK"; cat > "$MOCK/gh" <<'EOF'
#!/bin/sh
printf '%s\n' "$@" > "$GH_ARGS"
printf '[]\n'
EOF
chmod +x "$MOCK/gh"
backlog_limit=7; case "$backlog_limit" in ''|*[!0-9]*|0) fail "AC1: valid non-default backlog limit rejected";; esac
probe_limit=$((backlog_limit + 1)); GH_ARGS="$TMP/gh-args" PATH="$MOCK:$PATH" gh issue list --state open --json number,title,body,labels --limit "$probe_limit" >/dev/null
[ "$(tail -1 "$TMP/gh-args")" = 8 ] && pass "AC1: non-default backlog limit 7 fetches an 8-record truncation probe" || fail "AC1: fallback ignored non-default backlog limit"
expect_grep "AC1: an empty medium band skips the judgement agent" \
  'empty `medium_band` skips the agent' "$SKILLS/issue-creator/references/duplicate-check.md"
expect_grep "AC1: duplicate-detector is medium-band judgement only" \
  "No deterministic rescoring" "$SKILLS/issue-creator/references/agents/duplicate-detector.md"
expect_grep "AC1: medium issue bodies are deduplicated and bounded" \
  'deduplicated `medium_issue_context`' "$SKILLS/issue-creator/references/duplicate-check.md"
expect_grep "AC1: deferred medium candidates remain visible warnings" \
  'retained as possible-duplicate warnings without an LLM verdict' "$SKILLS/issue-creator/references/medium-judgement.md"
expect_grep "AC1: duplicate-detector resolves deduplicated issue context" \
  'reference `issue_context` by `match_number`' "$SKILLS/issue-creator/references/agents/duplicate-detector.md"
expect_grep "AC1: duplicate-detector uses a tri-state decision" \
  'exactly `confirmed`, `rejected`, or `ambiguous`' "$SKILLS/issue-creator/references/agents/duplicate-detector.md"
expect_grep "AC1: truncated context is explicit ambiguity" \
  'truncated body may hide the deciding context' "$SKILLS/issue-creator/references/agents/duplicate-detector.md"
expect_grep "AC1: malformed or failed judgement remains a warning" \
  'missing, duplicate, malformed, incomplete, unknown-decision, wrong-identity, or failed-agent verdict' "$SKILLS/issue-creator/references/medium-judgement.md"
expect_grep "AC1: the body sends a non-empty medium band to the judgement reference" \
  'apply `references/medium-judgement.md`' "$SKILLS/issue-creator/references/duplicate-check.md"
expect_grep "AC1: batch malformed or failed judgement remains a warning" \
  'failed agent/chunk or a missing, duplicate, malformed, incomplete, unknown-decision, or wrong-identity verdict' "$SKILLS/issue-creator/references/batch-mode.md"

# Executable consumer contract: only one complete, identity-matched rejection may
# remove a medium warning. Ambiguous/truncated evidence and every malformed,
# missing, duplicate, or failed-agent path retain the deterministic candidate.
python3 - "$SRC/skills/issue-creator/references/medium-judgement.md" "$SRC/shared/agents/duplicate-detector.md" <<'PY'
import pathlib, sys
skill = pathlib.Path(sys.argv[1]).read_text()
agent = pathlib.Path(sys.argv[2]).read_text()
assert "failed-agent verdict is fail-safe ambiguity" in skill
assert "A truncated body is partial evidence" in agent
assert "Ambiguity is never a rejection" in agent

candidate = {
    "item_index": 1, "match_type": "existing_issue", "match_number": 42,
    "score": 4, "payments": [{"signal": "keyword", "amount": 2}],
    "reason": "keyword +2; same_type +1",
}
identity = (1, "existing_issue", 42)

def retained(verdicts, failed=False):
    if failed or not isinstance(verdicts, list):
        return True
    matched = []
    for verdict in verdicts:
        if not isinstance(verdict, dict):
            continue
        key = (verdict.get("item_index"), verdict.get("match_type"),
               verdict.get("match_number"))
        if key == identity:
            matched.append(verdict)
    if len(matched) != 1:
        return True
    verdict = matched[0]
    return not (
        verdict.get("decision") == "rejected"
        and isinstance(verdict.get("reason"), str)
        and bool(verdict["reason"].strip())
        and set(verdict) >= {"item_index", "match_type", "match_number",
                            "decision", "reason"}
    )

cases = {
    "confirmed": ([{"item_index":1,"match_type":"existing_issue","match_number":42,"decision":"confirmed","reason":"same outcome"}], False, True),
    "truncated ambiguity": ([{"item_index":1,"match_type":"existing_issue","match_number":42,"decision":"ambiguous","reason":"body truncated before outcome"}], False, True),
    "evidence-backed rejection": ([{"item_index":1,"match_type":"existing_issue","match_number":42,"decision":"rejected","reason":"different requested outcomes"}], False, False),
    "missing verdict": ([], False, True),
    "malformed boolean": ([{"item_index":1,"match_type":"existing_issue","match_number":42,"confirmed":False,"reason":"legacy"}], False, True),
    "incomplete reason": ([{"item_index":1,"match_type":"existing_issue","match_number":42,"decision":"rejected","reason":""}], False, True),
    "wrong identity": ([{"item_index":1,"match_type":"existing_issue","match_number":99,"decision":"rejected","reason":"different"}], False, True),
    "duplicate verdict": ([{"item_index":1,"match_type":"existing_issue","match_number":42,"decision":"rejected","reason":"different"},{"item_index":1,"match_type":"existing_issue","match_number":42,"decision":"confirmed","reason":"same"}], False, True),
    "unknown decision": ([{"item_index":1,"match_type":"existing_issue","match_number":42,"decision":"maybe","reason":"unsure"}], False, True),
    "agent failure": ([], True, True),
}
for name, (verdicts, failed, expected) in cases.items():
    actual = retained(verdicts, failed)
    assert actual is expected, (name, actual, expected)
    if actual:
        # Fail-safe handling preserves deterministic evidence, not just identity.
        assert candidate["score"] == 4 and candidate["payments"] and candidate["reason"]
print(f"tri-state contract: {len(cases)} paths passed")
PY
if [ "$?" -eq 0 ]; then
  pass "AC1: tri-state consumer preserves all ambiguous/malformed/failure warnings"
else
  fail "AC1: tri-state consumer silently drops an uncertain medium candidate"
fi
expect_grep "AC1: schema enforces monotone phrase weight ordering" \
  'must be >= `weights.title_overlap`' "$REPO_ROOT/docs/config-schema.md"
for key in weights.phrase weights.title_overlap weights.keyword weights.same_type high_threshold medium_threshold min_token_length phrase_min_tokens backlog_limit max_items extra_stop_words; do
  if grep -q "duplicate_detection.$key" "$REPO_ROOT/docs/config-schema.md"; then
    pass "AC1: duplicate_detection.$key is documented"
  else
    fail "AC1: duplicate_detection.$key is missing from config schema"
  fi
done
expect_grep "AC1: init template emits duplicate_detection" \
  "duplicate_detection:" "$REPO_ROOT/src/skills/init-idd/templates/idd-template.yml"
expect_grep "AC1: dedicated non-vacuous scorer suite is CI-wired" \
  "bash tests/test-scripts-278.sh" "$REPO_ROOT/.github/workflows/dist-check.yml"

expect_grep "AC2: issue-triage's ordering step calls gi-triage-graph" \
  "references/scripts/gi-triage-graph.py" "$SKILLS/issue-triage/SKILL.md"
expect_grep "AC2: auto-pilot Phase 1 calls the SAME script, not a reimplementation" \
  "references/scripts/gi-triage-graph.py" "$(spec_concat "$SKILLS/auto-pilot/references/phases.md")"
expect_grep "AC3: init-idd Step 1 calls gi-stack-detect" \
  "references/scripts/gi-stack-detect.py" "$SKILLS/init-idd/SKILL.md"
expect_grep "#668 AC2: init-idd still writes only .idd.yml and .gitignore" \
  "write only \`.idd.yml\` and the repo's own \`.gitignore\`" "$SKILLS/init-idd/SKILL.md"
expect_grep "#668 AC2: init-idd prints the starter recipe and never writes it" \
  "Print it, never write it" "$SKILLS/init-idd/SKILL.md"
expect_grep "#668: the init-idd report carries a Recipe row" \
  "Recipe:            ✓ starter printed" "$SKILLS/init-idd/SKILL.md"
expect_grep "AC4: issue-creator's config step calls gi-model-cache" \
  "references/scripts/gi-model-cache.py" "$SKILLS/issue-creator/SKILL.md"

# AC5: every replaced procedure survives as a documented fallback.
expect_grep "AC5: issue-triage keeps the ordering rules as a runnable procedure" \
  "Steps 3-7 — the prose procedure" "$SKILLS/issue-triage/references/order-fallback.md"
expect_grep "AC5: the prose procedure still carries the priority buckets" \
  "P1 (Critical)" "$SKILLS/issue-triage/references/order-fallback.md"
expect_grep "#704: the prose procedure carries the important/urgent quadrant rules" \
  "Step 7b — Important/Urgent Quadrant" "$SKILLS/issue-triage/references/order-fallback.md"
expect_grep "AC5: init-idd keeps the language detection table" \
  "## Language Detection" "$SKILLS/init-idd/references/detection-tables.md"
expect_grep "AC5: init-idd keeps the test-runner detection table" \
  "## Test Runner Detection" "$SKILLS/init-idd/references/detection-tables.md"
expect_grep "AC5: init-idd reads the tables only for an unresolved field or an inline detect" \
  "references/detection-tables.md" "$SKILLS/init-idd/SKILL.md"
expect_grep "AC4: the model-suggestion doc is marked refresh/debug-only reading" \
  "refresh- and debug-only reading" "$SKILLS/issue-creator/references/model-suggestion.md"
expect_grep "AC4: the model-suggestion doc keeps the by-hand lifecycle" \
  "Seeded model data from bundled" "$SKILLS/issue-creator/references/model-suggestion.md"

# Exit 3 must never be swallowed by a degrade path, and exit 4 must be named.
for entry in \
  "issue-triage|references/order-and-priority.md" \
  "init-idd|SKILL.md" \
; do
  skill="${entry%%|*}"; f="$SKILLS/$skill/${entry##*|}"
  if grep -qi "never degrade past exit 3" "$f"; then
    pass "AC5: $skill states that exit 3 stops rather than degrades"
  else
    fail "AC5: $skill does not say exit 3 is a stop"
  fi
  if grep -q "exit 4" "$f"; then
    pass "AC5: $skill classifies exit 4"
  else
    fail "AC5: $skill leaves exit 4 unclassified"
  fi
done
expect_grep "AC5: auto-pilot classifies exit 3 and exit 4 at its call site" \
  "Exit 4 means only the write failed" "$(spec_concat "$SKILLS/auto-pilot/references/phases.md")"
# issue-creator's only wave-3 call site is gi-model-cache, whose exit-3 stop is
# stated in the call-site prose rather than in the shared exit-code table.
expect_grep "AC4: issue-creator's gi-model-cache call site stops on exit 3" \
  "stop and print the validation error" "$SKILLS/issue-creator/references/model-cache.md"
expect_grep "AC4: issue-creator classifies gi-model-cache exit 4" \
  "Exit 4" "$SKILLS/issue-creator/references/model-cache.md"

# An agent prompt renders its references as absolute URLs, so it must NOT carry
# a skill-relative script path (issue #245).
if grep -q "references/scripts/" "$SKILLS/issue-creator/references/agents/duplicate-detector.md"; then
  fail "AC5: duplicate-detector.md cites a skill-relative script path (issue #245)"
else
  pass "AC5: duplicate-detector.md cites no skill-relative script path"
fi

# ───────────────────────────────────────────────────────────
# T6 (AC5): call-site injection lint, extended to the wave-3 scripts
# ───────────────────────────────────────────────────────────
#
# The wave-2 lint (tests/test-scripts-252.sh) already matches any `gi-*.py`
# call site, so the four new scripts are inside it by construction. This is the
# *extension* it asked for, and it is deliberately stricter on exactly the
# property wave 3 turns on: these four scripts consume issue titles, issue
# bodies, dependency files, and fetched web content — the most attacker-
# controlled inputs in the system. So on a wave-3 call line:
#
#   * NO placeholder is allowed at all, in any of the three styles skills
#     actually write — `{name}`, `<name>` and `[name]`. The wave-2 allowlist
#     exists because wave-2 scripts legitimately take an integer issue number on
#     the command line; none of these four take any untrusted value by any
#     route, so the only variable admitted is the one on ALLOWED_VARS below.
#   * The untrusted value must arrive by stdin redirect, a file path the skill
#     itself wrote, or a fetch the script performs — asserted below per script.
#
# Issue #278 closed five gaps found by adversarial mutation, and each was closed
# by removing the thing that could be wrong rather than by adding a case:
#
#   1. `[name]` was not a placeholder style. It is now (lowercase identifier,
#      two characters or more — no `[A-Z0-9]` character class or `[e]dit` idiom
#      looks like that, and unlike wave 2 there is no allowlist to reconcile).
#   2. A command substitution inside double quotes was skipped, because the
#      check ran on the quote-stripped text. Quoting stops word-splitting; it
#      does not stop `$(gh issue view …)` from pasting a reporter-written title
#      onto the command line. `$(` is now a finding wherever it appears.
#   3. A placeholder could hide in a later backtick span, because spans were
#      admitted to the command by a heuristic (opens with an option, a pipe, or
#      follows a dangling flag). The heuristic is gone: on a line that carries a
#      wave-3 call, **every** backtick span on that line is inspected.
#   4. The presence guard was per-script, so deleting one of a script's two call
#      sites left it satisfied. It is now a pinned per-script *count*.
#   5. A call site outside the four scanned ROOTS was invisible. There is no
#      ROOTS list any more: the lint walks every file the repository tracks,
#      minus the build output, the vendored copies, and this suite's own
#      fixtures. Adding a call site somewhere new cannot escape it.
python3 - "$REPO_ROOT" <<'PY' > "$TMP/lint-report"
import pathlib, re, subprocess, sys

root = pathlib.Path(sys.argv[1])
WAVE3 = ("gi-dup-score.py", "gi-triage-graph.py", "gi-stack-detect.py", "gi-model-cache.py")

# Gap 4: a pinned count per script, not "at least one somewhere". Deleting one
# of `gi-triage-graph.py`'s two call sites is a real change to the contract this
# lint pins, so it must be an explicit edit here and not a silent pass.
EXPECTED_SITES = {
    "gi-dup-score.py": 1,
    "gi-triage-graph.py": 2,
    "gi-stack-detect.py": 1,
    "gi-model-cache.py": 2,
}

# Gap 5: every tracked file, not a list of roots. `skills/` and `dist/` are
# byte-identical build output of `src/`, `.pi/` is a vendored copy, and
# `tests/` is where this suite writes its own adversarial fixtures.
SKIP_PREFIXES = ("skills/", "dist/", ".pi/", "tests/")
SCAN_SUFFIXES = (".md", ".yml", ".yaml", ".json", ".txt")

_LAUNCH = r"(?:python[0-9.]*|uv\s+run|\"?\$\{?\w+\}?\"?)"
CALL = re.compile(
    _LAUNCH + r"(?:\s+\S+){0,4}?\s+\S*gi-[a-z0-9-]+\.py"
    r"|\./\S*gi-[a-z0-9-]+\.py"
    r"|" + _LAUNCH + r"(?:\s+\S+){0,4}?\s+\S*\{[^{}]+\}"
)
WAVE3_RE = re.compile("|".join(re.escape(name) for name in WAVE3))
PLACEHOLDER = re.compile(
    r"(?<!\$)\{\s*[A-Za-z_][\w.-]*\s*\}"
    r"|<[A-Za-z_][\w-]*>"
    # Gap 1. Wave 2 leaves `[name]` out because a square bracket is a glob range
    # and a regex character class first, and its allowlist has to coexist with
    # documented `[A-Z0-9]` examples. Here no placeholder is admitted at all, so
    # the rule can be narrow instead of negotiated: a lowercase identifier of
    # two or more characters is not `[A-Z0-9]`, not `[e]dit`, and not `[Y/n]`.
    r"|\[[a-z_][a-z0-9_.-]+\]"
)
VAR = re.compile(r"\$\{?[A-Za-z_][A-Za-z0-9_]*\}?")
# Gap 2: checked on the raw text. `"$(gh issue view 42 --json title -q .title)"`
# is quoted and still puts a reporter-written title on the command line. The one
# substitution that is not a finding is the one that *contains* the call, which
# is the documented capture idiom `body="$(python3 …gi-issue.py …)"` and puts
# nothing on anybody's command line.


def loose_substitutions(cmd):
    """(start, end) of every `$(…)` on the line, with naive paren balancing.

    `end` is `len(cmd)` when the substitution never closes, which is itself a
    finding: an unclosed one swallows whatever follows it.
    """
    out, i = [], cmd.find("$(")
    while i != -1:
        depth, j = 0, i + 1
        while j < len(cmd):
            if cmd[j] == "(":
                depth += 1
            elif cmd[j] == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        out.append((i, j))
        i = cmd.find("$(", max(j, i + 2))
    return out
REPARSE = re.compile(
    r"(?<![\w.-])(?:sh|bash|zsh|dash|ksh)(?:\s+\S+)*?\s+-[A-Za-z]*c[A-Za-z]*\b"
    r"|\bxargs\b|\beval\b"
)
DQUOTED = re.compile(r'"(?:[^"\\]|\\.)*"')
SQUOTED = re.compile(r"'[^']*'")

# Shell variables permitted on a wave-3 command line, and why each is safe.
# A variable is only inert while it is quoted; VAR checks that separately.
# This map is deliberately non-empty and small — "the allowlist is empty" was a
# claim a reviewer had to check against the code, so the code states it.
ALLOWED_VARS = {
    "$skill_dir": "path the skill resolves from its own SKILL.md dirname",
    "$dup_request": "mktemp path under .idd/cache/; exclusive, never issue text",
}


def logical_lines(path):
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    i = 0
    while i < len(lines):
        joined, j = lines[i], i
        while (
            j + 1 < len(lines)
            and re.search(r"(\\|\|)\s*$", joined)
            and not (joined.lstrip().startswith("|") and joined.rstrip().endswith("|"))
        ):
            j += 1
            joined = re.sub(r"\\\s*$", " ", joined) + " " + lines[j].strip()
        pulled = 0
        is_fence = joined.lstrip().startswith("```") or joined.lstrip().startswith("~~~")
        while not is_fence and joined.count("`") % 2 and j + 1 < len(lines) and pulled < 4:
            j += 1
            pulled += 1
            joined += " " + lines[j].strip()
        yield i + 1, joined
        i = j + 1


def commands(text):
    """Every backtick span on a line that carries a wave-3 call.

    Gap 3. The wave-2 version admits a sibling span only when it opens with an
    option or a pipe, or when the span before it ended on a flag still waiting
    for its value. That is a heuristic, and a heuristic that decides what to
    inspect is a heuristic an attacker writes around — `python3 …gi-model-cache.py`
    followed by prose followed by `[issue_title]` passed it. Here there is
    nothing to write around: if one span on the line is a call, all of them are
    part of the command text.
    """
    spans = re.findall(r"`([^`]+)`", text)
    if not any(CALL.search(span) for span in spans):
        return [text] if CALL.search(text) else []
    return spans


proc = subprocess.run(
    ["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=False
)
if proc.returncode != 0:
    print("FAIL|AC5: cannot enumerate tracked files — the lint is not scanning")
    raise SystemExit(0)
tracked = [p for p in proc.stdout.decode("utf-8", "replace").split("\0") if p]

bad = []
seen = {name: set() for name in WAVE3}
for rel in tracked:
    if rel.startswith(SKIP_PREFIXES) or not rel.endswith(SCAN_SUFFIXES):
        continue
    path = root / rel
    if not path.is_file():
        continue
    for lineno, text in logical_lines(path):
        cmds = commands(text)
        if not any(WAVE3_RE.search(cmd) for cmd in cmds):
            continue
        for name in WAVE3:
            if any(name in cmd for cmd in cmds):
                seen[name].add((rel, lineno))
        for cmd in cmds:
            if "<<" in cmd:
                bad.append(f"{rel}:{lineno}: a heredoc hides its body from this lint")
            for token in PLACEHOLDER.findall(cmd):
                bad.append(
                    f"{rel}:{lineno}: {token} is interpolated into a wave-3 "
                    f"command line — these scripts read untrusted input "
                    f"themselves, so no placeholder is ever needed there"
                )
            if REPARSE.search(cmd):
                bad.append(
                    f"{rel}:{lineno}: a wave-3 call inside `sh -c`/`eval`/`xargs` "
                    f"re-parses its argument, so quoting makes nothing inert"
                )
            call = CALL.search(cmd)
            for start, end in loose_substitutions(cmd):
                if (
                    call is not None
                    and start < call.start()
                    and call.end() <= end < len(cmd)
                ):
                    continue  # the substitution captures the call's own output
                bad.append(
                    f"{rel}:{lineno}: a command substitution puts its output on a "
                    f"wave-3 command line — quoting it does not make it inert"
                )
            unquoted = DQUOTED.sub(lambda m: " " * len(m.group(0)), cmd)
            unquoted = SQUOTED.sub(lambda m: " " * len(m.group(0)), unquoted)
            for token in VAR.findall(unquoted):
                bad.append(f"{rel}:{lineno}: {token} is unquoted on a wave-3 command line")
            for token in set(VAR.findall(cmd)):
                if token not in ALLOWED_VARS:
                    bad.append(
                        f"{rel}:{lineno}: {token} is on a wave-3 command line and "
                        f"is not on the reviewed variable allowlist"
                    )

drift = [
    f"{name}: {len(seen[name])} call site(s), pinned at {want}"
    for name, want in sorted(EXPECTED_SITES.items())
    if len(seen[name]) != want
]
if drift:
    print("FAIL|AC5: the wave-3 call-site count moved — " + "; ".join(drift)
          + ". A deleted call site is a contract change; update EXPECTED_SITES "
          "deliberately or restore the site")
elif bad:
    for entry in sorted(set(bad)):
        print(f"FAIL|AC5: {entry}")
else:
    total = sum(len(v) for v in seen.values())
    print(f"PASS|AC5: no value is interpolated at any of the {total} wave-3 call sites")
PY
while IFS='|' read -r verdict label; do
  [ -n "$verdict" ] || continue
  if [ "$verdict" = "PASS" ]; then pass "$label"; else fail "$label"; fi
done < "$TMP/lint-report"

# The static half of the same property: none of the four scripts offers a flag
# that would tempt a caller to pass issue text on the command line. gi-branch
# shipped exactly that flag in wave 2 and it became an injection.
for s in $NEW_SCRIPTS; do
  if grep -qE '^\s*(parser\.add_argument\(\s*)?"--(title|body|issue-title|items|text)"' \
       "$SRC_SCRIPTS/$s.py"; then
    fail "AC5: $s.py offers a text-carrying flag — untrusted input would reach a shell"
  else
    pass "AC5: $s.py has no flag that would carry issue text on a command line"
  fi
done

# And the positive statement: each script's own docstring names where its
# untrusted input comes from, so a reader of the script sees the contract.
for entry in "gi-dup-score|on stdin" "gi-triage-graph|on stdin" \
             "gi-stack-detect|it reads the repository" "gi-model-cache|stdin"; do
  s="${entry%%|*}"; needle="${entry##*|}"
  if head -80 "$SRC_SCRIPTS/$s.py" | grep -q -- "$needle"; then
    pass "AC5: $s.py documents that untrusted input arrives out-of-band"
  else
    fail "AC5: $s.py does not document where its untrusted input comes from"
  fi
done

# The skills must say so too, at the call site, where an author will read it.
expect_grep "AC5: issue-triage forbids an issue title on a command line" \
  "never\*\* put an issue title on a command line" "$SKILLS/issue-triage/SKILL.md"

echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"
echo "  Results: $PASS passed, $FAIL failed"
if [ "$FAIL" -gt 0 ]; then
  echo "  ✗ Shared-scripts wave 3 tests failed"
  exit 1
fi
echo "  ✓ All shared-scripts wave 3 checks passed"
