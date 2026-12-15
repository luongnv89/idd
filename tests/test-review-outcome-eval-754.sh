#!/usr/bin/env bash
# test-review-outcome-eval-754.sh — the reviewer evaluation set built from PRs
# that went wrong, and its catch rate (issue #754).
#
#   B1  build: a reverted PR, a reopened issue (by date and by the closing
#       commit), a follow-up bug naming the PR and one naming its issue become
#       entries with evidence links, the verbatim defect and defect_files; a
#       clean PR, a follow-up that names its PR only in prose, a negated
#       cause, a non-bug follow-up and one filed before the merge do not
#   B2  --stats: a gi-stats flag with an evidence link becomes an entry, one
#       without is named on stderr and left out
#   B3  build bad input: exit 3 with one stderr line, never a dropped entry;
#       usage errors exit 2
#   B4  a history without parents leaves base null with a warning
#   B5  determinism: the same files give the same bytes
#   S1  score rules: caught only on a `same` judgement of a candidate; overlap
#       with `different` is missed; overlap without a judgement is unclear;
#       `same` on a non-candidate is ignored; no review is unclear; locations
#       count; the counts, catch rate and unclear list
#   S2  catch rate null at 0/0
#   S3  reviewer commit: required, 40 hex, echoed
#   S4  score bad input: exit 3, never a dropped entry
#   R   no writes: the script runs neither gh nor git, the doc's gh calls are
#       reads only
#   D   docs: the procedure's key sentences, replay-set and DEVELOPMENT.md
#       pointers, the changelog
#
# Hermetic: fixtures under tests/fixtures/review-outcome-eval/, no network.
#
# Usage: bash tests/test-review-outcome-eval-754.sh

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SCRIPT="$REPO_ROOT/scripts/review-outcome-eval.py"
FIX="$REPO_ROOT/tests/fixtures/review-outcome-eval"
DOC="$REPO_ROOT/docs/review-outcome-eval.md"
PASS=0
FAIL=0

pass() { echo "  ✓ $1"; PASS=$((PASS + 1)); }
fail() { echo "  ✗ $1"; FAIL=$((FAIL + 1)); }

echo "◆ review outcome eval (#754)"
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# history.json → the `git log --format='%H %P%n%B%x00'` text the doc produces
python3 - "$FIX/history.json" "$TMP/history.txt" "$TMP/history-noparents.txt" <<'PY'
import json, sys
commits = json.load(open(sys.argv[1]))
with open(sys.argv[2], "w") as fh:
    for c in commits:
        fh.write(f"{c['sha']} {' '.join(c['parents'])}\n{c['message']}\0")
with open(sys.argv[3], "w") as fh:
    for c in commits:
        fh.write(f"{c['sha']}\n{c['message']}\0")
PY

build() {
  python3 "$SCRIPT" build --repo o/r --merged "$FIX/merged.json" \
    --issues "$FIX/issues.json" --history "$TMP/history.txt" \
    --timeline "$FIX/timeline" "$@"
}

# ── B1: build ──
if build > "$TMP/set.json" 2> "$TMP/set.err" && python3 - "$TMP/set.json" <<'PY'
import json, sys
entries = {e["pr"]: e for e in json.load(open(sys.argv[1]))}
assert sorted(entries) == [11, 13, 15, 17, 25], sorted(entries)
for e in entries.values():
    assert set(e) == {"pr", "pre_merge_head", "merge_commit", "base", "signal", "evidence",
                      "defect", "defect_source", "defect_files"}, e
    assert e["evidence"] and all(set(v) == {"kind", "ref", "url"} for v in e["evidence"]), e

e = entries[11]
assert e["signal"] == ["reverted"], e
assert e["pre_merge_head"] == "1" * 40 and e["merge_commit"] == "a1" * 20 and e["base"] == "e1" * 20, e
assert e["evidence"] == [{"kind": "revert_commit", "ref": "b0" * 20,
                          "url": "https://github.com/o/r/commit/" + "b0" * 20}], e
assert e["defect"] == "Login broke for SSO users: the token check was dropped.", e
assert e["defect_source"] == "revert_body" and e["defect_files"] == ["src/a.py"], e

e = entries[13]
assert e["signal"] == ["reopened"], e
assert e["evidence"] == [{"kind": "reopen_event", "ref": "#12 reopened 2026-03-05T00:00:00Z by m",
                          "url": "https://github.com/o/r/issues/12#event-4"}], e
assert e["defect"] == "Still crashes on empty input after the fix.", e
assert e["defect_source"] == "reopen_comment" and e["defect_files"] == [], e

e = entries[15]
assert e["signal"] == ["followed_up"], e
assert [v["kind"] for v in e["evidence"]] == ["follow_up_issue", "fix_pr"], e
assert e["evidence"][0]["url"] == "https://github.com/o/r/issues/30", e
assert e["evidence"][1]["url"] == "https://github.com/o/r/pull/31", e
assert e["defect"] == ("Bug: parser drops the last line\n\nThe parser drops the last line of input "
                       "when it has no trailing newline. Follow-up to #15."), e
assert e["defect_source"] == "follow_up_issue" and e["defect_files"] == ["src/parser.py"], e

e = entries[17]  # `regression from #16` names the issue PR 17 fixed
assert e["signal"] == ["followed_up"] and e["evidence"][0]["ref"] == "#34", e
assert e["defect"].startswith("y returns None on empty input\n\ny() returns None"), e
assert e["defect_files"] == [], e

e = entries[25]  # charged by the closing commit, not closingIssuesReferences
assert e["signal"] == ["reopened"] and e["evidence"][0]["ref"].startswith("#28 reopened"), e
assert e["defect"].startswith("Reopening: the merge of #25"), e
PY
then
  pass "B1: reverted, reopened (by date and by closing commit) and followed-up PRs are entries with evidence, verbatim defect and defect_files"
else
  fail "B1: build entries are wrong"
fi
if ! grep -q '"pr": 19' "$TMP/set.json" && ! grep -q '"pr": 21' "$TMP/set.json"; then
  pass "B1: a clean PR, a negated cause and a PR named only in prose (or by a non-bug or earlier issue) are not entries"
else
  fail "B1: a clean or prose-only PR became an entry"
fi
if [ ! -s "$TMP/set.err" ]; then
  pass "B1: no warning on complete input"
else
  fail "B1: unexpected stderr: $(cat "$TMP/set.err")"
fi

# ── B2: --stats ──
if build --stats "$FIX/stats.json" > "$TMP/stats-set.json" 2> "$TMP/stats.err" \
   && python3 - "$TMP/stats-set.json" <<'PY'
import json, sys
entries = {e["pr"]: e for e in json.load(open(sys.argv[1]))}
assert sorted(entries) == [11, 13, 15, 17, 21, 25], sorted(entries)
e = entries[21]
assert e["signal"] == ["followed_up"] and e["evidence"][0]["ref"] == "#44", e
assert e["defect"].startswith("w crashes on load"), e
PY
then
  pass "B2: a gi-stats followed_up flag with a linked bug issue becomes an entry"
else
  fail "B2: --stats did not add the flagged PR with its evidence"
fi
if grep -qF "#19 (reverted)" "$TMP/stats.err" && ! grep -q '"pr": 19' "$TMP/stats-set.json"; then
  pass "B2: a gi-stats flag with no evidence link is named on stderr, not an entry"
else
  fail "B2: an unevidenced gi-stats flag was dropped silently or kept"
fi

# ── B3: build bad input ──
python3 - "$FIX/merged.json" "$TMP/bad-head.json" <<'PY'
import json, sys
merged = json.load(open(sys.argv[1]))
for pr in merged:
    if pr["number"] == 15:
        pr["headRefOid"] = "abc123"
json.dump(merged, open(sys.argv[2], "w"))
PY
expect_exit() {  # expect_exit <code> <label> <stderr-pattern> -- cmd...
  local code="$1" label="$2" pattern="$3"; shift 4
  local rc=0
  "$@" > "$TMP/out" 2> "$TMP/err" || rc=$?
  if [ "$rc" -eq "$code" ] && grep -qE "$pattern" "$TMP/err" \
     && { [ "$code" -ne 3 ] || [ "$(wc -l < "$TMP/err")" -eq 1 ]; }; then
    pass "$label"
  else
    fail "$label (exit $rc: $(head -c 200 "$TMP/err"))"
  fi
}
expect_exit 3 "B3: a flagged PR with a bad headRefOid exits 3" "^✗ review-outcome-eval: PR #15: headRefOid" -- \
  python3 "$SCRIPT" build --repo o/r --merged "$TMP/bad-head.json" --issues "$FIX/issues.json" \
  --history "$TMP/history.txt" --timeline "$FIX/timeline"
echo '{"not": "a list"}' > "$TMP/obj.json"
expect_exit 3 "B3: a merged page that is not an array exits 3" "^✗ .*merged: expected a JSON array" -- \
  python3 "$SCRIPT" build --repo o/r --merged "$TMP/obj.json" --issues "$FIX/issues.json" \
  --history "$TMP/history.txt"
printf 'not-a-sha\nmessage\0' > "$TMP/bad-history.txt"
expect_exit 3 "B3: a history record without a sha exits 3" "^✗ .*history: record" -- \
  python3 "$SCRIPT" build --repo o/r --merged "$FIX/merged.json" --issues "$FIX/issues.json" \
  --history "$TMP/bad-history.txt"
expect_exit 3 "B3: a missing input file exits 3" "^✗ .*cannot read" -- \
  python3 "$SCRIPT" build --repo o/r --merged "$TMP/nope.json" --issues "$FIX/issues.json" \
  --history "$TMP/history.txt"
expect_exit 3 "B3: --repo that is not OWNER/NAME exits 3" "^✗ .*--repo" -- \
  python3 "$SCRIPT" build --repo nope --merged "$FIX/merged.json" --issues "$FIX/issues.json" \
  --history "$TMP/history.txt"
expect_exit 2 "B3: a missing required flag is a usage error (exit 2)" "required" -- \
  python3 "$SCRIPT" build --repo o/r --merged "$FIX/merged.json"

# ── B4: no parents in the history ──
if python3 "$SCRIPT" build --repo o/r --merged "$FIX/merged.json" --issues "$FIX/issues.json" \
     --history "$TMP/history-noparents.txt" --timeline "$FIX/timeline" > "$TMP/np.json" 2> "$TMP/np.err" \
   && python3 -c 'import json,sys; e=json.load(open(sys.argv[1])); assert len(e)==5 and all(x["base"] is None for x in e)' "$TMP/np.json" \
   && grep -q "base is null" "$TMP/np.err"; then
  pass "B4: a history without parents keeps every entry with base null and warns"
else
  fail "B4: a history without parents dropped an entry or did not warn"
fi

# ── B5: determinism ──
if build > "$TMP/again.json" 2>/dev/null && cmp -s "$TMP/set.json" "$TMP/again.json"; then
  pass "B5: the same input files give byte-identical output"
else
  fail "B5: build output is not deterministic"
fi

# ── S1: score rules ──
COMMIT="$(printf 'c%.0s' $(seq 40))"
score() {
  python3 "$SCRIPT" score --set "$FIX/set.json" --reviews "$FIX/reviews.json" "$@"
}
if score --judgements "$FIX/judgements.json" --reviewer-commit "$COMMIT" > "$TMP/score.json" \
   && python3 - "$TMP/score.json" "$COMMIT" <<'PY'
import json, sys
out = json.load(open(sys.argv[1]))
by = {e["pr"]: e for e in out["entries"]}
expect = {
    101: ("caught", 0),     # overlap + same
    102: ("missed", None),  # overlap + different
    103: ("unclear", None), # overlap, no judgement (./ path normalised)
    104: ("missed", None),  # same on a non-candidate is ignored
    105: ("unclear", None), # no review
    106: ("unclear", None), # empty defect_files: all candidates; different + unsure
    107: ("caught", 0),     # a pattern finding whose locations reach the defect file
    108: ("missed", None),  # PASS with no findings
    109: ("caught", 1),     # different on one candidate, same on the other
}
assert {p: (e["verdict"], e["finding"]) for p, e in by.items()} == expect, by
assert by[105]["reason"] == "no review", by[105]
assert all(set(e) == {"pr", "verdict", "finding", "reason"} for e in out["entries"])
assert (out["caught"], out["missed"], out["unclear"]) == (3, 3, 3), out
assert out["catch_rate"] == 0.5, out
assert [u["pr"] for u in out["unclear_list"]] == [103, 105, 106], out["unclear_list"]
assert all(u["defect"] and u["evidence"] for u in out["unclear_list"]), out["unclear_list"]
assert out["reviewer_commit"] == sys.argv[2], out
PY
then
  pass "S1: caught only on a same judgement of a candidate; missed and unclear by rule; counts 3/3/3, catch rate 0.5"
else
  fail "S1: score verdicts are wrong"
fi
if score --reviewer-commit "$COMMIT" > "$TMP/nojudge.json" && python3 - "$TMP/nojudge.json" <<'PY'
import json, sys
out = json.load(open(sys.argv[1]))
assert out["caught"] == 0, out  # file overlap alone never catches
by = {e["pr"]: e["verdict"] for e in out["entries"]}
assert by[101] == by[107] == by[109] == "unclear" and by[104] == by[108] == "missed", by
PY
then
  pass "S1: without judgements nothing is caught, however the files overlap"
else
  fail "S1: a finding was caught on file overlap alone"
fi

# ── S2: 0/0 ──
python3 -c 'import json,sys; s=json.load(open(sys.argv[1])); json.dump([x for x in s if x["pr"]==105], open(sys.argv[2],"w"))' \
  "$FIX/set.json" "$TMP/one.json"
echo '[]' > "$TMP/no-reviews.json"
if python3 "$SCRIPT" score --set "$TMP/one.json" --reviews "$TMP/no-reviews.json" \
     --reviewer-commit "$COMMIT" > "$TMP/zero.json" \
   && python3 -c 'import json,sys; o=json.load(open(sys.argv[1])); assert o["catch_rate"] is None and o["unclear"]==1, o' "$TMP/zero.json"; then
  pass "S2: catch rate is null when nothing is caught or missed"
else
  fail "S2: catch rate at 0/0 is not null"
fi

# ── S3: reviewer commit ──
expect_exit 3 "S3: a short reviewer commit exits 3" "^✗ .*--reviewer-commit" -- \
  score --judgements "$FIX/judgements.json" --reviewer-commit abc1234
expect_exit 2 "S3: a missing reviewer commit is a usage error (exit 2)" "reviewer-commit" -- \
  score --judgements "$FIX/judgements.json"

# ── S4: score bad input ──
write() { printf '%s\n' "$2" > "$TMP/$1"; }
write bad-verdict.json '[{"pr":101,"finding_index":0,"verdict":"maybe","reason":"x"}]'
expect_exit 3 "S4: a verdict other than same/different/unsure exits 3" "^✗ .*verdict" -- \
  score --judgements "$TMP/bad-verdict.json" --reviewer-commit "$COMMIT"
write bad-index.json '[{"pr":101,"finding_index":5,"verdict":"same","reason":"x"}]'
expect_exit 3 "S4: a judgement on a finding the review does not have exits 3" "^✗ .*no reviewed finding" -- \
  score --judgements "$TMP/bad-index.json" --reviewer-commit "$COMMIT"
write twice.json '[{"pr":101,"finding_index":0,"verdict":"same","reason":"x"},{"pr":101,"finding_index":0,"verdict":"different","reason":"y"}]'
expect_exit 3 "S4: a finding judged twice exits 3" "^✗ .*judged twice" -- \
  score --judgements "$TMP/twice.json" --reviewer-commit "$COMMIT"
write dup-review.json '[{"pr":101,"review":{"issues":[]}},{"pr":101,"review":{"issues":[]}}]'
expect_exit 3 "S4: two reviews for one PR exit 3" "^✗ .*two reviews" -- \
  python3 "$SCRIPT" score --set "$FIX/set.json" --reviews "$TMP/dup-review.json" --reviewer-commit "$COMMIT"
write stray-review.json '[{"pr":999,"review":{"issues":[]}}]'
expect_exit 3 "S4: a review for a PR outside the set exits 3" "^✗ .*not in the set" -- \
  python3 "$SCRIPT" score --set "$FIX/set.json" --reviews "$TMP/stray-review.json" --reviewer-commit "$COMMIT"
write shapeless.json '[{"pr":101,"review":{"result":"PASS"}}]'
expect_exit 3 "S4: a review without an issues array exits 3" "^✗ .*issues" -- \
  python3 "$SCRIPT" score --set "$FIX/set.json" --reviews "$TMP/shapeless.json" --reviewer-commit "$COMMIT"

# ── R: no writes ──
if ! grep -nE '^\s*(import|from)\s+(subprocess|socket|urllib|http)\b|os\.system|os\.popen' "$SCRIPT" \
   && [ "$(cd "$REPO_ROOT" && git ls-files -s scripts/review-outcome-eval.py | awk '{print $1}')" = "100755" ] \
   && python3 "$SCRIPT" --help > /dev/null; then
  pass "R: the script imports no subprocess or network module, is mode 0755, and --help exits 0"
else
  fail "R: the script can run commands or reach the network, or is not executable"
fi
if python3 - "$DOC" <<'PY'
import re, sys
text = open(sys.argv[1]).read()
blocks = re.findall(r"```bash\n(.*?)```", text, re.S)
gh = [l.strip() for b in blocks for l in b.replace("\\\n", " ").splitlines()
      if re.search(r"\bgh\s+(issue|pr|api|repo)\b", l)]
assert gh, "no gh command found"
for line in gh:
    for m in re.finditer(r"\bgh\s+(\w+)\s+(\S+)", line):
        group, verb = m.groups()
        if group == "api":
            assert not re.search(r"(-X|--method|-f|-F|--field|--raw-field|--input)\b", line), line
        else:
            assert verb in ("list", "view"), line
PY
then
  pass "R: every gh call in the doc is a list, view or api GET"
else
  fail "R: the doc shows a gh call that can write"
fi

# ── D: docs ──
# Match across line wraps: collapse the doc's whitespace once.
DOC_FLAT="$TMP/doc-flat.txt"
tr -s ' \n' '  ' < "$DOC" > "$DOC_FLAT"
doc_has() { grep -qF "$1" "$DOC_FLAT"; }
if doc_has "Nothing here writes to GitHub" \
   && doc_has 'never runs `gh` or `git`' \
   && doc_has "never point the reviewer at the original PR" \
   && doc_has "Never pass the PR body" \
   && doc_has 'git diff <base>...<pre_merge_head>' \
   && doc_has "src/shared/agents/code-reviewer.md" \
   && doc_has "sees only the defect paragraph and that one finding" \
   && doc_has "A finding is never \`caught\` without a \`same\` judgement"; then
  pass "D: the doc pins no writes, the blind review, the blind judge and the caught rule"
else
  fail "D: the doc lost a no-write, blind-review or caught-rule sentence"
fi
if doc_has "**The set is small.**" \
   && doc_has "**The history is public.**" \
   && doc_has "**Defects that never produced a revert, reopen or follow-up are missing.**" \
   && doc_has '**`defect_files` comes from the fix commits.**' \
   && doc_has "**The judge is a model.**"; then
  pass "D: the doc states the limits"
else
  fail "D: a limit is missing from the doc"
fi
if grep -qF "docs/review-outcome-eval.md" "$REPO_ROOT/docs/replay-set.md" \
   && grep -qF "review-outcome-eval.md" "$REPO_ROOT/docs/DEVELOPMENT.md"; then
  pass "D: replay-set.md and DEVELOPMENT.md point at the procedure"
else
  fail "D: the procedure is not linked from replay-set.md and DEVELOPMENT.md"
fi
# The entry moves from Unreleased to a versioned section at release.
if awk '
  /^## / { section = ($2 == "[Unreleased]" || $2 == "Unreleased" || $2 ~ /^v[0-9]+\.[0-9]+\.[0-9]+$/); next }
  section && /^- / && /review-outcome-eval/ && /#754\)/ { found = 1 }
  END { exit !found }
' "$REPO_ROOT/CHANGELOG.md"; then
  pass "D: CHANGELOG records the review outcome eval"
else
  fail "D: CHANGELOG lacks the review outcome eval entry"
fi

echo "  ┄"
echo "  Passed: $PASS  Failed: $FAIL"
[ "$FAIL" -eq 0 ]
