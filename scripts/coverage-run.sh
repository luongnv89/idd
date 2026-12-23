#!/usr/bin/env bash
# Coverage over the shared Python script entry points (issue #333 / F-TEST-001).
#
# Hermetic and offline: every invocation below is one the shell test suite
# itself exercises, with payloads copied from tests/. Some error-path
# invocations exit non-zero on purpose — that is data for the measurement,
# not a runner failure. The --fail-under floor lives in .coveragerc
# ([report] fail_under) and is enforced by `coverage report` at the end.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PY="${COVERAGE_PYTHON:-python3}"
RC=.coveragerc

if ! "$PY" -m coverage --version >/dev/null 2>&1; then
  echo "✗ coverage.py is not installed for $PY" >&2
  echo "To fix:  $PY -m pip install coverage" >&2
  echo "Docs:    https://coverage.readthedocs.io/" >&2
  exit 2
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
SCRIPTS=src/shared/scripts

"$PY" -m coverage erase --rcfile="$RC" 2>/dev/null || rm -f .coverage .coverage.*

# run <args...> — one traced invocation; its exit status is not asserted.
run() { "$PY" -m coverage run -a --rcfile="$RC" "$@" >/dev/null 2>&1 || true; }

# Every entry point: the argparse surface (--help) the shell suite checks.
for s in "$SCRIPTS"/*.py; do
  run "$s" --help
done

# Network-bound entry points get --help only (they shell out to gh): gi-issue,
# gi-ci-wait, gi-secscan. The import-only gi-gh helper is also named here so
# the wiring check can verify every tracked shared script remains measured.
run "$SCRIPTS/gi-gh.py" --help
run "$SCRIPTS/gi-issue.py" --help
run "$SCRIPTS/gi-ci-wait.py" --help
run "$SCRIPTS/gi-secscan.py" --help
# gi-postmerge — offline surface only: an invalid --pr (the git/gh paths are
# exercised against a fixture repository by tests/test-postmerge-cleanup.sh).
run "$SCRIPTS/gi-postmerge.py" --pr 0

# gi-backlog — offline surface only: snapshot status, invalidation, bad input.
run "$SCRIPTS/gi-backlog.py" --status --cache-dir "$TMP/backlog"
run "$SCRIPTS/gi-backlog.py" --invalidate --cache-dir "$TMP/backlog"
run "$SCRIPTS/gi-backlog.py" --fields bogus --cache-dir "$TMP/backlog"

# gi-config — merge defaults with this repo's real config, then a dotted key.
run "$SCRIPTS/gi-config.py"
run "$SCRIPTS/gi-config.py" --key resolve.qa_max_cycles
# --ref reads the committed config at a commit; the compare side may be absent
# in a shallow checkout, which exercises the compare_error path instead.
run "$SCRIPTS/gi-config.py" --ref HEAD --schema docs/config-schema.md --compare-ref HEAD~1

# gi-deps — local dependency numbers out of an issue body on stdin.
printf '%s' 'Depends on #12, blocked by #8. Cross-repo org/repo#77 is ignored.' | \
  run "$SCRIPTS/gi-deps.py"

# gi-ready — a gi-backlog envelope on stdin (issue #553).
printf '%s' '{"issues":[{"number":1,"body":"## Type\n\nbug (needs review)\n\n## Acceptance Criteria\n\n- [ ] works (needs review)\n"},{"number":2,"body":null}]}' | \
  run "$SCRIPTS/gi-ready.py"
# gi-ready --criteria / --coverage — plan-to-criteria mapping (issue #554).
COVER_BODY='## Acceptance Criteria\n\n- [ ] one\n  - detail\n- [ ] two\n'
printf '%s' "{\"issue\":{\"number\":1,\"body\":\"$COVER_BODY\"}}" | run "$SCRIPTS/gi-ready.py" --criteria
for plan in \
  '{"options":[{"number":1,"criteria_covered":["AC1"]}],"selected":1}' \
  '{"options":[{"number":1,"criteria_covered":["ac1","AC2","AC9"]}],"selected":1}' \
  '{"options":[{"number":1}],"selected":1}' \
  '{"options":[{"number":1,"criteria_covered":[]},{"number":1,"criteria_covered":[]}],"selected":1}' \
  '{"options":[{"number":1,"criteria_covered":[]}],"selected":2}' \
  '{"options":[],"selected":1}' \
  '{"options":[{"number":1,"criteria_covered":["AC1"]}],"selected":1,"criteria":[{"id":"AC1","text":"one"},{"id":"AC2","text":"two"}]}' \
  '{"options":[{"number":1,"criteria_covered":["AC1"]}],"selected":1,"criteria":"AC1"}' \
  '{"options":[{"number":1,"criteria_covered":[]}],"selected":[1]}'; do
  printf '%s' "{\"issue\":{\"body\":\"$COVER_BODY\"},${plan#\{}" | run "$SCRIPTS/gi-ready.py" --coverage
done
printf '%s' '{"issue":{"body":""},"options":[{"number":1,"criteria_covered":[]}],"selected":1}' | run "$SCRIPTS/gi-ready.py" --coverage
printf '%s' '{"options":[]}' | run "$SCRIPTS/gi-ready.py" --coverage

# gi-criteria — the criteria judge's verdicts held to re-runnable evidence (issue #555).
CRIT_HEAD="$(printf 'a%.0s' $(seq 40))"
for verdicts in \
  "[{\"n\":1,\"status\":\"pass\",\"evidence\":{\"kind\":\"test\",\"name\":\"t\",\"exit\":0,\"sha\":\"$CRIT_HEAD\"}},{\"n\":2,\"status\":\"pass\",\"evidence\":{\"kind\":\"command\",\"command\":\"c\",\"output\":\"o\",\"sha\":\"$CRIT_HEAD\"}},{\"n\":3,\"status\":\"pass\",\"evidence\":{\"kind\":\"note\",\"text\":\"x\"}}]" \
  '{"criteria":[{"n":1,"status":"fail","evidence":{"kind":"note","text":"x"}},{"n":1,"status":"pass"},{"n":9},{"n":2,"status":"maybe"},"x"]}' \
  '"unreadable"'; do
  printf '%s' "{\"head\":\"$CRIT_HEAD\",\"criteria\":[\"a\",\"b\",\"c\",\"d\"],\"deferred\":[4],\"verdicts\":$verdicts}" | run "$SCRIPTS/gi-criteria.py"
done
printf '%s' '{"head":"x","criteria":[],"deferred":[],"verdicts":[]}' | run "$SCRIPTS/gi-criteria.py"
printf '%s' 'not json' | run "$SCRIPTS/gi-criteria.py"

# gi-dup-score — scorer request on stdin, existing issues from a file.
printf '%s' '{"mode":"create","items":[{"index":1,"title":"login broken","keywords":[],"type":"bug"}]}' > "$TMP/dup-request.json"
printf '[]\n' > "$TMP/dup-issues.json"
run "$SCRIPTS/gi-dup-score.py" --issues-from "$TMP/dup-issues.json" < "$TMP/dup-request.json"

# gi-runlog — validate-and-echo one record; count a failure streak from a log.
printf '%s' '{"ts":"2026-08-23T00:00:00Z","issue":333,"mode":"resolve","skill":"issue-resolver","outcome":"success","pr":1,"qa_cycles":1,"ceiling":2}' | \
  run "$SCRIPTS/gi-runlog.py" --echo
printf '%s' '{"ts":"2026-08-23T00:01:00Z","issue":61,"mode":"resolve","skill":"issue-resolver","outcome":"failed"}' >> "$TMP/runs.jsonl"
run "$SCRIPTS/gi-runlog.py" --failure-streak 61 --path "$TMP/runs.jsonl"

# gi-stack-detect — scan this repository.
run "$SCRIPTS/gi-stack-detect.py" --root .

# gi-state — init, read, and report run state in a temp dir.
mkdir -p "$TMP/state"
printf '%s' '{"run_id":"cov-run-0001","mode":"balanced","invocation":"/auto-pilot","queue":[333],"limit":1}' | \
  run "$SCRIPTS/gi-state.py" --init --dir "$TMP/state"
run "$SCRIPTS/gi-state.py" --read --dir "$TMP/state"
# A legal review checkpoint, then an illegal edge and an evidence-free lane (#522).
printf '%s' '{"phase":"review","current":{"issue":333,"branch":"fix/333-a","pr":9,"phase":"review"}}' | \
  run "$SCRIPTS/gi-state.py" --update --dir "$TMP/state"
printf '%s' '{"phase":"init"}' | run "$SCRIPTS/gi-state.py" --update --dir "$TMP/state"
printf '%s' '{"lanes":[{"issue":334,"phase":"planned"}]}' | \
  run "$SCRIPTS/gi-state.py" --update --dir "$TMP/state"
printf '%s' '{"run_id":"cov-run-0001","markdown":"## done"}' | \
  run "$SCRIPTS/gi-state.py" --report --dir "$TMP/state"

# gi-triage-graph — documented payload, computed offline (fixed --now clock).
cat > "$TMP/graph-scan.json" <<'EOF'
{"issues":[
 {"number":12,"title":"Fix auth redirect","type":"bug","labels":["bug","auth"],
  "createdAt":"2026-01-01T00:00:00Z","updatedAt":"2026-03-18T10:00:00Z",
  "affected_files":["auth.py","middleware.py"]},
 {"number":15,"title":"Refactor DB","type":"improvement","labels":[],
  "createdAt":"2026-02-01T00:00:00Z","updatedAt":"2026-03-10T10:00:00Z",
  "affected_files":["auth.py"]}],
 "edges":[{"a":12,"b":15}]}
EOF
run "$SCRIPTS/gi-triage-graph.py" --no-config --now 2026-03-20T14:30:00Z < "$TMP/graph-scan.json"

# gi-model-cache — lifecycle against an empty installed-skill folder.
mkdir -p "$TMP/skill"
run "$SCRIPTS/gi-model-cache.py" --skill-dir "$TMP/skill" --cache-dir "$TMP/model-cache" --no-seed

# gi-ratelimit — pure arithmetic over fixed instants, no network.
run "$SCRIPTS/gi-ratelimit.py" --backoff --attempt 2 --now 2026-08-23T00:00:00Z
run "$SCRIPTS/gi-ratelimit.py" --budget --max-minutes 30 --started-at 2026-08-23T00:00:00Z --now 2026-08-23T00:10:00Z
printf '%s' '{"rate":{"remaining":4000,"limit":5000,"reset":1755902400}}' | \
  run "$SCRIPTS/gi-ratelimit.py" --verdict --now 2026-08-23T00:00:00Z

# gi-plan-map — render the fixture map, then the invalid-input exits.
run "$SCRIPTS/gi-plan-map.py" < tests/fixtures/plan-map/input.json
printf '%s' 'not json' | run "$SCRIPTS/gi-plan-map.py"
printf '%s' '{"plan_path":"p.md","synced":"d","epic":"1","phases":[]}' | run "$SCRIPTS/gi-plan-map.py"
printf '\xff' | run "$SCRIPTS/gi-plan-map.py"

# gi-receipt — write, verify, absent and invalid paths against a throwaway repo.
# GIT_DIR / GIT_WORK_TREE point the script's git calls there while coverage
# keeps running from the repo root, so .coveragerc and .coverage resolve here.
RCPT="$TMP/receipt-repo"
git init -q -b main "$RCPT" && git -C "$RCPT" -c user.email=c@example.invalid -c user.name=cov \
  commit -q --allow-empty -m one
RCPT_SHA="$(git -C "$RCPT" rev-parse HEAD)"
rcpt() { GIT_DIR="$RCPT/.git" GIT_WORK_TREE="$RCPT" "$PY" -m coverage run -a --rcfile="$RC" "$@" >/dev/null 2>&1 || true; }
printf '{"tool":"issue-resolver","profile":"full","cycles":1,"review":"clean","tests":{"count":3,"sha":"%s","command":"bash t.sh"}}' "$RCPT_SHA" | \
  rcpt "$SCRIPTS/gi-receipt.py" --write
rcpt "$SCRIPTS/gi-receipt.py" --verify "$RCPT_SHA"
rcpt "$SCRIPTS/gi-receipt.py" --verify 0123456789abcdef0123456789abcdef01234567
rcpt "$SCRIPTS/gi-receipt.py" --verify not-a-sha
printf '%s' '{"tool":"issue-resolver","profile":"full","cycles":1,"review":"noted"}' | \
  rcpt "$SCRIPTS/gi-receipt.py" --write

# gi-progress — start, write, resume, read, list and clear against a throwaway
# repo, plus a refused forbidden key and an illegal transition (behaviour is
# pinned by tests/test-progress-records-542.sh).
PROG="$TMP/progress-repo"
git init -q -b main "$PROG" && git -C "$PROG" -c user.email=c@example.invalid -c user.name=cov \
  commit -q --allow-empty -m one
prog() { GIT_DIR="$PROG/.git" GIT_WORK_TREE="$PROG" "$PY" -m coverage run -a --rcfile="$RC" "$SCRIPTS/gi-progress.py" "$@" >/dev/null 2>&1 || true; }
printf '%s' '{"step":0,"base":"main","plan":{"selected":{"name":"x","files_to_modify":["a.py"]},"overall_risk":"Low"}}' | \
  prog --start --skill issue-resolver --number 1
printf '%s' '{"step":1,"qa":{"cycle":1,"premise_ledger":[{"kind":"failure","cycle":1}]}}' | \
  prog --write --skill issue-resolver --number 1
printf '%s' '{"resume":true,"effect":{"kind":"push","state":"intent","key":{"sha":"0123456789abcdef0123456789abcdef01234567"}}}' | \
  prog --write --skill issue-resolver --number 1
printf '%s' '{"tests_state":"1@x"}' | prog --write --skill issue-resolver --number 1
printf '%s' '{"step":3}' | prog --write --skill issue-resolver --number 1
printf '%s' '{"step":1,"cycle":1,"findings":{"open":[{"file":"a.py","description":"x"}]},"history":[["a"]]}' | \
  prog --start --skill issue-pr-review --number 2
prog --read --skill issue-resolver --number 1
prog --list
prog --clear --skill issue-resolver --number 1
prog --read --skill issue-resolver --number 1

# gi-sensitive — classify (hit, miss, malformed) and adjudicate the gate ledger.
printf '%s' '{"labels":["Security"],"paths":[".github/workflows/ci.yml","src/auth/login.py",".env.local","CODEOWNERS",".idd.yml","README.md"]}' | \
  run "$SCRIPTS/gi-sensitive.py" --classify
printf '%s' '[]' | run "$SCRIPTS/gi-sensitive.py" --classify
printf '%s' '{"labels":"x","paths":[]}' | run "$SCRIPTS/gi-sensitive.py" --classify
printf '%s' '{"labels":[],"files":[]}' | run "$SCRIPTS/gi-sensitive.py" --classify
printf '%s' '{"labels":[],"paths":[],"path":[]}' | run "$SCRIPTS/gi-sensitive.py" --classify
# #569: the new path classes, the `diff` range (an empty range in this checkout,
# a malformed range → 3, an unknown ref → 4) and a refused Effort key.
printf '%s' '{"labels":[],"paths":["package.json","app.gemspec","requirements-dev.txt","Dockerfile.prod","compose.yml","main.tf","infra/x.go","db/migrate/1.rb",".coveragerc","tsconfig.build.json","README.md"]}' | \
  run "$SCRIPTS/gi-sensitive.py" --classify
printf '%s' '{"labels":[],"paths":[],"diff":"HEAD...HEAD"}' | run "$SCRIPTS/gi-sensitive.py" --classify
printf '%s' '{"labels":[],"paths":[],"diff":"-p...HEAD"}' | run "$SCRIPTS/gi-sensitive.py" --classify
printf '%s' '{"labels":[],"paths":[],"diff":1}' | run "$SCRIPTS/gi-sensitive.py" --classify
printf '%s' '{"labels":[],"paths":[],"diff":"no-such-ref-569...HEAD"}' | run "$SCRIPTS/gi-sensitive.py" --classify
printf '%s' '{"labels":[],"paths":[],"effort":"XS"}' | run "$SCRIPTS/gi-sensitive.py" --classify
for f in tests/fixtures/sensitive-gate/*.json; do
  run "$SCRIPTS/gi-sensitive.py" --adjudicate < "$f"
done
printf '%s' '{"probes":{},"replanned":false}' | run "$SCRIPTS/gi-sensitive.py" --adjudicate
printf '%s' '{"probes":[]}' | run "$SCRIPTS/gi-sensitive.py" --adjudicate
printf '%s' '{"probes":[],"replanned":false,"challange":null}' | run "$SCRIPTS/gi-sensitive.py" --adjudicate
printf '%s' '{"probes":[],"replanned":"no"}' | run "$SCRIPTS/gi-sensitive.py" --adjudicate
printf '%s' '{"probes":[],"replanned":false,"challenge":[]}' | run "$SCRIPTS/gi-sensitive.py" --adjudicate
printf '%s' '{"probes":[],"replanned":false,"challenge":{"independent":true}}' | run "$SCRIPTS/gi-sensitive.py" --adjudicate
printf '%s' '{"probes":[],"replanned":false,"challenge":{"independent":"yes","blockers":[]}}' | run "$SCRIPTS/gi-sensitive.py" --adjudicate
printf '%s' '{"probes":[],"replanned":false,"challenge":{"independent":true,"blockers":{}}}' | run "$SCRIPTS/gi-sensitive.py" --adjudicate
printf '%s' '{"probes":[],"replanned":false,"challenge":{"independent":true,"blockers":[{"id":"B1"}]}}' | run "$SCRIPTS/gi-sensitive.py" --adjudicate
printf '\xff' | run "$SCRIPTS/gi-sensitive.py" --adjudicate

# gi-premise — blocked, unblocked, rejected revisions and malformed ledgers.
for f in tests/fixtures/premise-reset/*.json; do
  run "$SCRIPTS/gi-premise.py" < "$f"
done
printf '%s' '{"failures":[{"cycle":"1"}],"revisions":[]}' | run "$SCRIPTS/gi-premise.py"
printf '%s' '{"failures":[]}' | run "$SCRIPTS/gi-premise.py"
printf '%s' '{"failures":[],"revisions":[],"revision":[]}' | run "$SCRIPTS/gi-premise.py"
printf '%s' '{"failures":{},"revisions":[]}' | run "$SCRIPTS/gi-premise.py"
printf '%s' 'not json' | run "$SCRIPTS/gi-premise.py"

# gi-sketch — every verdict, every option status and malformed ledgers.
for f in tests/fixtures/design-sketch/*.json; do
  run "$SCRIPTS/gi-sketch.py" < "$f"
done
printf '%s' '{"options":[]}' | run "$SCRIPTS/gi-sketch.py"
printf '%s' '{"recommended":1,"options":[],"extra":1}' | run "$SCRIPTS/gi-sketch.py"
printf '%s' '{"recommended":1,"options":[]}' | run "$SCRIPTS/gi-sketch.py"
printf '%s' '{"recommended":1,"options":[{"number":1},{"number":1}]}' | run "$SCRIPTS/gi-sketch.py"
printf '%s' '{"recommended":2,"options":[{"number":1}]}' | run "$SCRIPTS/gi-sketch.py"
printf '%s' '[]' | run "$SCRIPTS/gi-sketch.py"
printf '\xff' | run "$SCRIPTS/gi-sketch.py"

# gi-recipe — absent, plan, auto skip, a passing and a failing run, a launch
# that never becomes ready, and an invalid recipe, against a throwaway repo.
RCP="$TMP/recipe-repo"
git init -q -b main "$RCP"
rcp_commit() { git -C "$RCP" add -A && git -C "$RCP" -c user.email=c@example.invalid -c user.name=cov commit -q -m "$1"; }
rcp() { printf 'index.html\n' | GIT_DIR="$RCP/.git" GIT_WORK_TREE="$RCP" "$PY" -m coverage run -a --rcfile="$RC" \
  "$SCRIPTS/gi-recipe.py" --ref main --consumer resolve --changed - "$@" >/dev/null 2>&1 || true; }
printf '<h1>cov</h1>\n' > "$RCP/index.html" && rcp_commit init
rcp
cat > "$RCP/.idd-recipe.json" <<'EOF'
{"version": 1, "auto": ["review"],
 "launch": {"command": ["python3", "-m", "http.server", "{port}", "--bind", "127.0.0.1"],
            "ready": {"url": "/index.html", "timeout_s": 20}},
 "capabilities": [{"name": "page", "paths": ["*.html"], "drive": ["true"]},
                  {"name": "broken", "drive": ["sh", "-c", "exit 3"]},
                  {"name": "other", "paths": ["src/*"], "drive": ["true"]}],
 "cleanup": [["true"]]}
EOF
rcp_commit recipe
rcp --plan
rcp --auto
rcp
printf '%s' '{"version":1,"launch":{"command":["sleep","5"],"ready":{"url":"/","timeout_s":1}},"capabilities":[{"name":"x","drive":["true"]}]}' > "$RCP/.idd-recipe.json"
rcp_commit unready
rcp
printf '%s' '{"version":1,"app_url":"http://example.com","launch":{"command":["true"],"ready":{"url":"/"}},"capabilities":[]}' > "$RCP/.idd-recipe.json"
rcp_commit invalid
rcp
printf '{' > "$RCP/.idd-recipe.json" && rcp_commit malformed
rcp
GIT_DIR="$RCP/.git" GIT_WORK_TREE="$RCP" "$PY" -m coverage run -a --rcfile="$RC" \
  "$SCRIPTS/gi-recipe.py" --ref nope --consumer review --changed /dev/null >/dev/null 2>&1 || true

# gi-stats — the read-only --stats report (issue #573) against a throwaway repo:
# offline JSON and text, the online join through a stub gh, a failing gh, and a
# --branch that does not resolve (behaviour is pinned by tests/test-stats-573.sh).
ST="$TMP/stats-repo"
git init -q -b main "$ST"
st_land() { echo "$1" > "$ST/$1.txt" && git -C "$ST" add -A && git -C "$ST" -c user.email=c@example.invalid -c user.name=cov commit -q -m "$2"; }
st_land a 'feat(a): add a (#10) (#11)'
git -C "$ST" tag v0.1.0
st_land b 'feat(b): add b (#12) (#13)'
git -C "$ST" -c user.email=c@example.invalid -c user.name=cov revert --no-edit HEAD >/dev/null
mkdir -p "$ST/.idd" "$TMP/stats-bin" "$TMP/stats-bad"
printf '%s\n' \
  '{"ts":"2026-03-01T12:00:00Z","issue":10,"mode":"auto","skill":"auto-pilot","outcome":"merged","pr":11,"qa_cycles":3,"phases":{"qa":60}}' \
  '{"ts":"2026-03-02T12:00:00Z","issue":12,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":13,"skill_version":"0.2.0"}' \
  '{"ts":"2026-03-03T12:00:00Z","issue":50,"mode":"auto","skill":"auto-pilot","outcome":"skipped","pr":null}' \
  > "$ST/.idd/runs.jsonl"
cat > "$TMP/stats-bin/gh" <<'EOF'
#!/usr/bin/env bash
case "$1 $2" in
  "pr list") echo '[{"number":13,"body":"Closes #12","mergedAt":"2026-03-02T12:00:00Z","mergeCommit":{"oid":"0123456789abcdef0123456789abcdef01234567"}}]' ;;
  "issue list") echo '[{"number":12,"state":"OPEN","stateReason":null,"createdAt":"2026-02-01T00:00:00Z","body":"","title":"t","labels":[]},{"number":30,"state":"OPEN","stateReason":null,"createdAt":"2026-03-09T00:00:00Z","body":"after #11","title":"Bug: x","labels":[]}]' ;;
  *) exit 1 ;;
esac
EOF
printf '#!/usr/bin/env bash\nexit 1\n' > "$TMP/stats-bad/gh"
chmod +x "$TMP/stats-bin/gh" "$TMP/stats-bad/gh"
st() { GIT_DIR="$ST/.git" GIT_WORK_TREE="$ST" "$PY" -m coverage run -a --rcfile="$RC" "$SCRIPTS/gi-stats.py" "$@" >/dev/null 2>&1 || true; }
st --no-github --json
st --no-github
PATH="$TMP/stats-bin:$PATH" st --json
PATH="$TMP/stats-bin:$PATH" st
PATH="$TMP/stats-bad:$PATH" st
st --no-github --branch no-such-ref

# gi-route — the question set, then judge and comment modes (issue #647).
run "$SCRIPTS/gi-route.py" --questions --enabled scope clarity criteria duplicate size injection
run "$SCRIPTS/gi-route.py" --questions --enabled clarity criteria
for answers in \
  '{"number":5,"answers":{"scope":"yes","clarity":"yes","criteria":"yes","duplicate":"no","size":"S","injection":"yes"}}' \
  '{"number":5,"answers":{"scope":"yes","clarity":"yes","criteria":"yes","duplicate":"yes:#3","size":"S","injection":"no"}}' \
  '{"number":5,"answers":{"scope":"yes","clarity":"partly","criteria":"yes","duplicate":"no","size":"M","injection":"no"}}' \
  '{"number":5,"answers":{"scope":"yes","clarity":"yes","criteria":"yes","duplicate":"yes:#5","size":"S","injection":"no"}}'; do
  printf '%s' "$answers" | run "$SCRIPTS/gi-route.py" --comment
done
# gi-route asks — render one, skip a repeat, read an answer, record it (issue #723).
ASK_IN='{"number":5,"ask":{"kind":"review-exhausted","pr":9,"head":"0123456789abcdef0123456789abcdef01234567","cycles":3,"findings":2,"failures":0,"pre_existing":0}}'
printf '{"number":5,"title":"t","body":"b","labels":[],"comments":[]}' > "$TMP/ask-issue.json"
printf '%s' "$ASK_IN" | run "$SCRIPTS/gi-route.py" --ask --login octocat --issue "$TMP/ask-issue.json"
printf '%s' "$ASK_IN" | "$PY" "$SCRIPTS/gi-route.py" --ask --login octocat --issue "$TMP/ask-issue.json" 2>/dev/null \
  | "$PY" -c 'import json,sys; a=json.load(sys.stdin)["ask"]; m={"authorAssociation":"OWNER"}
c=[dict(m,author={"login":"octocat"},body=a,createdAt="2026-01-01T00:00:00Z"),
   dict(m,author={"login":"octocat"},body="/idd answer 2",createdAt="2026-01-02T00:00:00Z"),
   {"authorAssociation":"NONE","author":{"login":"drive-by"},"body":"/idd answer 1","createdAt":"2026-01-03T00:00:00Z"}]
json.dump({"number":5,"title":"t","body":"b","labels":[{"name":"route:needs-human"}],"comments":c}, sys.stdout)' > "$TMP/ask-asked.json"
printf '%s' "$ASK_IN" | run "$SCRIPTS/gi-route.py" --ask --login octocat --issue "$TMP/ask-asked.json"
printf '%s' "$ASK_IN" | run "$SCRIPTS/gi-route.py" --ask --login octocat --perm octocat=admin --issue "$TMP/ask-asked.json"
"$PY" -c 'import json,sys; print(json.dumps([json.load(open(sys.argv[1]))]))' "$TMP/ask-asked.json" > "$TMP/asks.json"
# The first read names the account to look up; the second, given its permission, is final.
run "$SCRIPTS/gi-route.py" --asks --login octocat < "$TMP/asks.json"
run "$SCRIPTS/gi-route.py" --asks --login octocat --perm octocat=admin < "$TMP/asks.json"
run "$SCRIPTS/gi-route.py" --asks --login octocat --perm octocat=read --assignee octocat < "$TMP/asks.json"
"$PY" "$SCRIPTS/gi-route.py" --asks --login octocat --perm octocat=admin < "$TMP/asks.json" 2>/dev/null \
  | "$PY" -c 'import json,sys; print(json.dumps(json.load(sys.stdin)["asks"][0]))' > "$TMP/ask-row.json" || true
run "$SCRIPTS/gi-route.py" --ask-resolve < "$TMP/ask-row.json"
# gi-route streak — releases recorded in a row: the proposal, each reading that gives none, the auto-mode skip
# and a refused threshold (issue #726). AUTO=1 is the delegated-run signal; every other line runs without it.
"$PY" -c 'import json
def c(body, at): return {"author": {"login": "octocat"}, "authorAssociation": "OWNER", "body": body, "createdAt": at}
def one(n, option):
    day = f"2026-01-{n:02d}T"
    reason = "reason=route-needs-human-scope"
    return {"number": n, "title": "t", "body": "b", "labels": [], "updatedAt": day + "12:00:00Z", "comments": [
        c(f"<!-- idd:ask v1 {reason} assignee=octocat -->", day + "10:00:00Z"), c(f"/idd answer {option}", day + "11:00:00Z"),
        c(f"<!-- idd:ask-resolved v1 {reason} option={option} by=octocat -->", day + "12:00:00Z")]}
print(json.dumps([one(4, 2), one(3, 2), one(2, 2), one(1, 1)]))' > "$TMP/streak.json"
streak() {
  IDD_AUTO_MODE="${AUTO:-0}" run "$SCRIPTS/gi-route.py" --ask-streak --login octocat --since 2026-01-01T00:00:00Z \
    --enabled scope clarity criteria duplicate size injection "$@" < "$TMP/streak.json"
}
streak --threshold 3 --limit 200 --perm octocat=admin
streak --threshold 3 --limit 200
streak --threshold 3 --limit 200 --perm octocat=failed
streak --threshold 4 --limit 200 --perm octocat=admin
streak --threshold 3 --limit 4 --perm octocat=admin
streak --threshold 3 --limit 200 --perm octocat=admin --enabled clarity criteria injection
AUTO=1 streak --threshold 3 --limit 200
streak --threshold 1 --limit 200
# An issue edited after the answer: the release does not count, `again` renders
# the ask for the current text, and a failed lookup leaves the issue unjudged.
ROUTE_IN='{"number":5,"answers":{"scope":"yes","clarity":"yes","criteria":"yes","duplicate":"no","size":"S","injection":"yes"}}'
AGAIN_IN='{"number":5,"ask":{"kind":"again","reason":"route-needs-human-injection"}}'
printf '%s' "$ROUTE_IN" | "$PY" "$SCRIPTS/gi-route.py" --ask --login octocat --issue "$TMP/ask-issue.json" 2>/dev/null \
  | "$PY" -c 'import json,sys; a=json.load(sys.stdin)["ask"]
c=[{"authorAssociation":"OWNER","author":{"login":"octocat"},"body":a,"createdAt":"2026-01-01T00:00:00Z"},
   {"authorAssociation":"OWNER","author":{"login":"octocat"},"body":"/idd answer 2","createdAt":"2026-01-02T00:00:00Z"},
   {"authorAssociation":"MEMBER","author":{"login":"flaky"},"body":"/idd answer 1","createdAt":"2026-01-03T00:00:00Z"}]
json.dump({"number":5,"title":"t","body":"b, edited","labels":[],"comments":c}, sys.stdout)' > "$TMP/ask-edited.json"
run "$SCRIPTS/gi-route.py" --asks --login octocat --perm octocat=admin flaky=read < "$TMP/ask-edited.json"
run "$SCRIPTS/gi-route.py" --asks --login octocat --perm octocat=admin flaky=failed < "$TMP/ask-edited.json"
printf '%s' "$AGAIN_IN" | run "$SCRIPTS/gi-route.py" --ask --login octocat --perm octocat=admin flaky=read --issue "$TMP/ask-edited.json"
printf '%s' "$AGAIN_IN" | run "$SCRIPTS/gi-route.py" --ask --login octocat --perm octocat=admin flaky=failed --issue "$TMP/ask-edited.json"
printf '%s' "$AGAIN_IN" | run "$SCRIPTS/gi-route.py" --ask --login octocat --issue "$TMP/ask-issue.json"
printf '{"number":5,"ask":{"kind":"again","reason":"nope"}}' | run "$SCRIPTS/gi-route.py" --ask --login octocat --issue "$TMP/ask-edited.json"

# gi-plan — render a plan, read it back (current, then stale), the claim rule,
# conform, and the rejected inputs (issue #648).
PLAN_IN='{"body":"## Acceptance Criteria\n- [ ] a\n","criteria":[{"id":"AC1","text":"a"}],"option":{"name":"Minimal","summary":"s","files_to_modify":[{"path":"src/a.py","changes":"c"}],"files_to_create":["tests/t.sh"],"criteria_covered":["AC1"],"test_strategy":"t","risk_details":"r"}}'
printf '%s' "$PLAN_IN" | "$PY" "$SCRIPTS/gi-plan.py" render-plan > "$TMP/plan.md" 2>/dev/null
printf '%s' "$PLAN_IN" | run "$SCRIPTS/gi-plan.py" render-plan
"$PY" - "$TMP/plan.md" "$TMP/issue.json" <<'PY'
import json, sys
plan = open(sys.argv[1]).read()
claim = "<!-- idd:claim v1 run=r1 branch=feat/1-x -->\nClaimed."
other = "<!-- idd:claim v1 run=r0 branch=feat/1-y -->\nClaimed."
json.dump({"body": "## Acceptance Criteria\n- [ ] a\n",
           "labels": [{"name": "plan-approved"}, {"name": "agent:working"}],
           "comments": [{"author": {"login": "me"}, "body": plan, "createdAt": "2026-11-19T10:00:00Z"},
                        {"author": {"login": "you"}, "body": other, "createdAt": "2026-11-19T10:00:30Z"},
                        {"author": {"login": "me"}, "body": claim, "createdAt": "2026-11-19T10:01:00Z"}]},
          open(sys.argv[2], "w"))
PY
run "$SCRIPTS/gi-plan.py" check --login me --run r1 < "$TMP/issue.json"
run "$SCRIPTS/gi-plan.py" check --login me --run r1 --race-window 0 < "$TMP/issue.json"
run "$SCRIPTS/gi-plan.py" check --login me --branch feat/1-x --claim-label "" < "$TMP/issue.json"
printf '%s' '{"issue":{"body":"edited","labels":["agent:working"],"comments":[]}}' | run "$SCRIPTS/gi-plan.py" check --login me --run r1
printf '%s' '{"files_to_modify":["a"],"files_to_create":[],"tasks":[{"task":"t","files":["a"]},{"task":"u","files":["b"]}],"changed":["a","c"]}' | \
  run "$SCRIPTS/gi-plan.py" conform
run "$SCRIPTS/gi-plan.py" render-claim --run r1 --branch feat/1-x
run "$SCRIPTS/gi-plan.py" render-claim --run 'r;1' --branch feat/1-x
run "$SCRIPTS/gi-plan.py" render-release --run r1 --branch feat/1-x
printf '%s' '{"body":"x","labels":["agent:working"],"comments":[{"author":{"login":"me"},"body":"<!-- idd:claim v1 run=r0 branch=feat/1-x -->","createdAt":"2026-11-19T10:00:00Z"},{"author":{"login":"me"},"body":"<!-- idd:claim-released v1 run=r0 branch=feat/1-x -->","createdAt":"2026-11-19T10:01:00Z"},{"author":{"login":"you"},"authorAssociation":"NONE","body":"<!-- idd:claim v1 run=r2 branch=feat/1-y -->","createdAt":"2026-11-19T10:01:30Z"},{"author":{"login":"me"},"body":"<!-- idd:claim v1 run=r1 branch=feat/1-x -->","createdAt":"2026-11-19T10:02:00Z"}]}' | \
  run "$SCRIPTS/gi-plan.py" check --login me --run r1 --branch feat/1-x
run "$SCRIPTS/gi-plan.py" check --login "" --run r1 < "$TMP/issue.json"
printf '%s' '{"body":"x","labels":["agent:working"],"comments":[{"author":{"login":"me"},"body":"<!-- idd:claim v1 run=r0 branch=feat/1-x -->","createdAt":"2026-11-19T10:00:00Z"},{"author":{"login":"me"},"body":"<!-- idd:claim-released v1 run=r0 branch=feat/1-x -->","createdAt":"2026-11-19T10:01:00Z"}]}' | \
  run "$SCRIPTS/gi-plan.py" check --login me --run r1 --branch feat/1-x
run "$SCRIPTS/gi-plan.py" check --login you --run r0 < "$TMP/issue.json"
printf '' | run "$SCRIPTS/gi-plan.py" check --login me
printf '%s' '{"option":{"name":"","files_to_modify":[]}}' | run "$SCRIPTS/gi-plan.py" render-plan

# gi-spinoff — discovered verdicts and every split step, each answered once and
# refused once (exit 3 for a bad request, exit 4 for a listing that was not read).
SPIN_LISTING='{"existing":{"fetched":true,"issues":[]}}'
SPIN_FINDING='{"kind":"note","title":"Name the retry limit","type":"Improvement","description":"The retry limit has one name.","current":"The limit is a bare number.","proposed":"The limit is a named setting.","criteria":[{"text":"The limit is read from one named setting","confidence":"high"}],"priority":"P3","effort":"XS","observation":"3 is repeated in two modules","location":"src/a.py:4","impact":"broken-workflow","reproduction":"set the limit, ran a sync: it retried three times","file":true}'
SPIN_PARENT='<!-- idd:normalized v1 -->\n## Type\nFeature\n\n## Description\nBig.\n\n## Acceptance Criteria\n- [ ] one\n- [ ] two\n\n## Metadata\n**Priority:** P2\n**Effort:** XL\n**Labels:** feature\n'
SPIN_CHILDREN='[{"title":"Part one","description":"First half.","source_text":"Big.","criteria":[1],"effort":"M"},{"title":"Part two","description":"Second half.","source_text":"Big.","criteria":[2],"effort":"S"}]'
SPIN_BOUND="$SPIN_PARENT"'\n## Children\n\n- [ ] #8 — Part one\n- [ ] #9 — Part two\n\nDepends on #8, #9\n'
printf '%s {"findings":[%s,%s]}' "$SPIN_LISTING" "$SPIN_FINDING" "$SPIN_FINDING" | run "$SCRIPTS/gi-spinoff.py" discovered --source 87
SPIN_EXISTING_ISSUE='{"existing":{"fetched":true,"issues":[{"number":5,"title":"name the retry limit","body":"> **Reporter Context**\n> 3 is repeated in two modules\n> Location: `src/a.py:4`\n\nDiscovered in #87","state":"closed"}]}}'
printf '%s {"findings":[%s,{"kind":"note","title":"Rename x","file":false,"reason":"style only"}]}' "$SPIN_EXISTING_ISSUE" "$SPIN_FINDING" | \
  run "$SCRIPTS/gi-spinoff.py" discovered --source 87
printf '%s {"findings":[{"kind":"note","title":"Rename x","observation":"x is vague","file":true},{"kind":"note","title":"Rename y","covered_by":5}]}' '{"existing":{"fetched":true,"issues":[{"number":5,"title":"Rename","body":"Part of #2","state":"open"}]}}' | \
  run "$SCRIPTS/gi-spinoff.py" discovered --source 87
printf '%s' "$SPIN_LISTING" | run "$SCRIPTS/gi-spinoff.py" open
printf '%s {"findings":[{"kind":"note","title":"Rename x","file":false}]}' "$SPIN_LISTING" | run "$SCRIPTS/gi-spinoff.py" discovered --source 87
printf '{"findings":[%s]}' "$SPIN_FINDING" | run "$SCRIPTS/gi-spinoff.py" discovered --source 87
printf '%s {"findings":[{"kind":"note","title":"Name it","type":"Feature","description":"The limit in src/a.py:4 has a name.","criteria":["The limit has one name"],"priority":"P3","effort":"XS","observation":"3 is repeated","impact":"data-loss","reproduction":"ran it","file":true}]}' "$SPIN_LISTING" | \
  run "$SCRIPTS/gi-spinoff.py" discovered --source 87
printf '{"existing":{"fetched":false,"issues":[]}} {"findings":[]}' | run "$SCRIPTS/gi-spinoff.py" discovered --source 87
printf '{"body":"%s","split_at":"XL","normalized_this_run":false}' "$SPIN_PARENT" | run "$SCRIPTS/gi-spinoff.py" split gate
printf '{"body":"%s","split_at":"XL","normalized_this_run":false,"children":[{"number":8,"state":"closed"}]}' "$SPIN_BOUND" | run "$SCRIPTS/gi-spinoff.py" split gate
printf '{"body":"%s\\n<!-- plan-dashboard:start -->\\n- #8 Part one\\n<!-- plan-dashboard:end -->\\n","split_at":"XL","normalized_this_run":false}' "$SPIN_PARENT" | run "$SCRIPTS/gi-spinoff.py" split gate
printf '{"body":"%s","split_at":"off","normalized_this_run":false}' "$SPIN_PARENT" | run "$SCRIPTS/gi-spinoff.py" split gate
printf '%s {"parent":{"body":"%s","labels":["feature"]},"split_at":"XL","children":%s}' "$SPIN_LISTING" "$SPIN_PARENT" "$SPIN_CHILDREN" | \
  run "$SCRIPTS/gi-spinoff.py" split plan --parent 7
printf '%s {"parent":{"body":"%s"},"split_at":"XL","children":[{"title":"Part one","description":"First half.","source_text":"Big.","criteria":[1],"effort":"M"},{"title":"Part two","description":"Second half.","source_text":"Big.","criteria":[1],"effort":"S"}]}' "$SPIN_LISTING" "$SPIN_PARENT" | \
  run "$SCRIPTS/gi-spinoff.py" split plan --parent 7
printf '{"parent":{"body":"%s"},"split_at":"XL","children":%s}' "$SPIN_PARENT" "$SPIN_CHILDREN" | run "$SCRIPTS/gi-spinoff.py" split plan --parent 7
printf '%s {"parent":{"body":"<!-- idd:normalized v1 -->\\n## Type\\nFeature\\n\\n## Acceptance Criteria\\n- [ ] one\\n- [ ] two\\n\\n## Constraints\\n- **Invariant:** The API keeps its shape\\n\\n## Metadata\\n**Priority:** P2\\n**Effort:** XL\\n\\nDepends on #3\\n"},"split_at":"XL","children":%s}' "$SPIN_LISTING" "$SPIN_CHILDREN" | \
  run "$SCRIPTS/gi-spinoff.py" split plan --parent 7
printf '{"existing":{"fetched":true,"issues":[{"number":5,"title":"Part one","body":null,"state":"open"},{"number":6,"title":"Part two","body":6,"state":"open"}]}} {"parent":{"body":"%s"},"split_at":"XL","children":%s}' "$SPIN_PARENT" "$SPIN_CHILDREN" | \
  run "$SCRIPTS/gi-spinoff.py" split plan --parent 7
printf '%s {"parent":{"body":"%s"},"split_at":"XL","children":[{"title":"Part one blocked by #3","description":"First half.","source_text":"Big.","criteria":[1,2],"effort":"M"},{"title":"Part two","description":"Second half.","source_text":"Big.","criteria":[2],"effort":"S"}]}' "$SPIN_LISTING" "$SPIN_PARENT" | \
  run "$SCRIPTS/gi-spinoff.py" split plan --parent 7
printf '{"body":"%s","children":[{"number":8,"title":"Part one"},{"number":9,"title":"Part two"}],"planned":["Part one","Part two"]}' "$SPIN_PARENT" | run "$SCRIPTS/gi-spinoff.py" split bind
printf '{"body":"no criteria here","children":[{"number":8,"title":"Part one"}]}' | run "$SCRIPTS/gi-spinoff.py" split bind
printf '{"before":"%s","after":"%s","children":[8,9],"planned":["Part one","Part two"]}' "$SPIN_PARENT" "$SPIN_BOUND" | run "$SCRIPTS/gi-spinoff.py" split verify
printf '{"before":"%s","after":"%s","children":[8,9,10],"planned":["Part one","Part two"]}' "$SPIN_PARENT" "$SPIN_BOUND" | run "$SCRIPTS/gi-spinoff.py" split verify
printf '{"before":"no criteria here","after":"x","children":[8]}' | run "$SCRIPTS/gi-spinoff.py" split verify
printf '\xff' | run "$SCRIPTS/gi-spinoff.py" split gate
printf '{"changed":["a.py"],"cycle_left":true,"attempted":0,"findings":[{"kind":"note","location":"a.py:1"},{"kind":"note","category":"security","location":"a.py:2"},{"kind":"flaky-test"},{"kind":"note","location":"b.py:1"}]}' | run "$SCRIPTS/gi-spinoff.py" inloop
printf '{"changed":["a.py"],"findings":[]}' | run "$SCRIPTS/gi-spinoff.py" inloop

# gi-branch — derive a name locally (never --from-issue here: that needs gh).
run "$SCRIPTS/gi-branch.py" 42 --title "Fix login crash on mobile" --type bug --no-config

# Report: enforce the pinned floor, publish text + XML + HTML artifacts.
REPORT_DIR=coverage-report
mkdir -p "$REPORT_DIR"
"$PY" -m coverage report --rcfile="$RC" -m | tee "$REPORT_DIR/coverage.txt"
STATUS=${PIPESTATUS[0]}
"$PY" -m coverage xml --rcfile="$RC" -o "$REPORT_DIR/coverage.xml" >/dev/null 2>&1 || true
"$PY" -m coverage html --rcfile="$RC" -d "$REPORT_DIR/htmlcov" >/dev/null 2>&1 || true
exit "$STATUS"
