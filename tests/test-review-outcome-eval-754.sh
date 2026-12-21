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
#   B6  follow-up forms: each form a real idd or asm follow-up used (title or
#       body, `bug` / `regression` / `auto-pilot-followup`) makes its PR an
#       entry; a generic negation in another sentence does not reach it, an
#       explicit cause negation ("not a defect in #N") anywhere does;
#       negations (`neither` too) in the same sentence, quotes, fenced and
#       inline code, HTML comments, a parenthetical or `Fixed since`, recovery
#       wording up to two words before `since` (`Works again since`, a dotted
#       word such as `Fixed in v2.1 since` too, but never a failure word,
#       nor a negated or stopped work word: `Not working on Windows since`
#       and `Stopped working since` name a cause), a bare
#       `Follows`, `Issue #N added to`, `#N added to the release notes` or a
#       scope, a cross-repo ref, a `since` without a bug label and an issue
#       filed before the merge do not;
#       found_in_review is true only when every follow-up says the PR's own
#       review found the defect (label, numbered or bare form), never when
#       its clause says the review missed it, nor when a past-tense miss
#       (`missed`, `did not flag`, `nobody noticed`) stands anywhere in its
#       sentence: every word of that list is pinned, and the same words in the
#       present tense or in the next sentence stay tagged
#   B7  reverts and reapplies: the undo chain is walked to its end (a revert of
#       the reapply is an entry again); a revert undone by a revert or a
#       `Reapply` is not a signal and is named on stderr; a Reapply with a
#       footer matches only what the footer names, one without only by a
#       unique subject; a reapplied PR reverted again is named as counted; a
#       same-subject re-land stays an entry with `reapplied_by` evidence, a
#       generic subject (27 commits) never counts; a revert PR is never
#       reverted;
#       `Reverts OWNER/NAME#N` counts for this repo only; a subject ending
#       with an issue number is not a PR; a negated closing keyword charges
#       nothing; the reopen comment comes from its window
#   B8  a shallow history, or one holding no PR merge commit, exits 3 and
#       names `git fetch --unshallow`
#   B9  wrong types and unparseable times exit 3 with one line, never a
#       traceback and never a silently disabled check
#   S1  score rules: caught only on a `same` judgement of a candidate; overlap
#       with `different` is missed; overlap without a judgement is unclear;
#       `same` on a non-candidate is ignored, also beside a `different`
#       candidate; the first `same` is cited; no defect text and no review
#       are unclear; locations count; the counts, catch rate and unclear list;
#       the outcome-only rate leaves out found_in_review entries
#   S2  catch rate null at 0/0
#   S3  reviewer commit: required, 40 hex, echoed
#   S4  score bad input: exit 3, never a dropped entry
#   R   no writes: the script runs neither gh nor git; every gh call in the
#       doc (any fence, inline code, plain text) is a read: list/view, `gh pr
#       diff` / `checks` / `status`, an api GET (with fields only under an
#       explicit GET, never with a header that names a method, such as
#       X-HTTP-Method-Override), or a GraphQL query shown in the doc
#       and never a mutation; the check itself refuses each writing form, a
#       quote-spliced `g''h` too
#   D   docs: the procedure's key sentences (no writes, the unshallow step,
#       the default-branch history command, run in a clone whose default is
#       not main, the blind case repository, the blind judge, the
#       hand-written defect, found_in_review and the two rates, the undo
#       chain, step 3's edit check, the limits), replay-set and DEVELOPMENT.md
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
hist_txt() {  # hist_txt <history.json> <out.txt> [noparents]
  python3 - "$@" <<'PY'
import json, sys
with open(sys.argv[2], "w") as fh:
    for c in json.load(open(sys.argv[1])):
        parents = "" if len(sys.argv) > 3 else " " + " ".join(c["parents"])
        fh.write(f"{c['sha']}{parents}\n{c['message']}\0")
PY
}
hist_txt "$FIX/history.json" "$TMP/history.txt"
hist_txt "$FIX/history.json" "$TMP/history-noparents.txt" noparents
hist_txt "$FIX/followups/history.json" "$TMP/followups-history.txt"
hist_txt "$FIX/adv/history.json" "$TMP/adv-history.txt"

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
                      "defect", "defect_source", "defect_files", "found_in_review"}, e
    assert e["evidence"] and all(set(v) == {"kind", "ref", "url"} for v in e["evidence"]), e
    assert e["found_in_review"] is False, e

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

# ── B6: follow-up forms ──
if python3 "$SCRIPT" build --repo o/r --merged "$FIX/followups/merged.json" \
     --issues "$FIX/followups/issues.json" --history "$TMP/followups-history.txt" \
     > "$TMP/fu.json" 2> "$TMP/fu.err" \
   && [ ! -s "$TMP/fu.err" ] && python3 - "$TMP/fu.json" <<'PY'
import json, sys
entries = {e["pr"]: e for e in json.load(open(sys.argv[1]))}
# 201 title "(#201 regression)" (idd #156), 202 "Follows the … (#250/#202)" (idd #147),
# 203 "PR #203 (issue #251) introduced" (idd #296), 204 "came in with #252" (idd #679),
# 205 title "(follow-up to #205)" (idd #732), 206 "Follow-up from PR #206" (asm #327),
# 207 "#253 (closed — introduced …)" (asm #772), 208 "Since #208, … fails" (asm #839),
# 209 "been there since #209" (asm #967), 210 auto-pilot-followup "Review of PR #210
# (#254) noted" and title "(from #254)" (asm #935), 211 `regression` label
# "Broken by #211", 212 "introduced in PR #212", 213 "Caused by #213", 214 an
# auto-pilot-followup whose title alone says "(from #256)", 215 "Since #215" beside a
# "can't … the #215 skip rules" line in another sentence (asm #891), 216 "Follow-up from
# PR #216" beside "(Not in #216's Decision Record.)" (idd #606), 217 "#259 added (PR
# #217 …)" (asm #963), 218 "since 1777b0a (#218, …)" (asm #965), 219 "spotted during
# review" (asm #327), 240 "Found by the independent review of PR #240 … introduced by
# #240" (asm #972), 241 one follow-up from its review and one from production, 242 "It
# was not spotted during review", 263 "wasn't the cause" in another sentence, 270-276
# a bug report whose review sentence says the review missed it (did not catch, should
# have been caught, review (#299) of an unrelated change, QA passed, about something
# else, reviewing again, review (#299)), 277 "found during review (#277)", 282 "found in
# the review of #282" (idd #731), 283 "the independent re-review of #283" (asm #891),
# 284 "found during the QA tail of #284 but were never committed" (idd #296), 280 "The
# regex #280 added", 266 "Regression from #266" beside "Not a defect in #299" (an
# explicit negation of another PR); 285-295 a review find whose defect text holds a
# miss word after a `:`, `;`, em dash or sentence end ("Found in the review of #285:
# the parser fails to handle CRLF"); 296-298 and 246-248 a review that missed it in
# other words (overlooked, slipped through, let it through, escaped review, despite
# the review, nothing in the review … caught); 267 "The retry #267 added in the
# client", 268 "#268 added to the scanner", 281 "#281 added on startup", 269
# "crashes on Windows since #269"; 401 a miss word in an earlier sentence ("the old
# loader missed BOM input. Found in the review of #401, …"); 402-405 a past-tense miss
# beyond a clause cut of the review's own sentence ("The review of #402 — which missed
# it — approved the PR", "Review of #403: missed.", "QA of #404; nobody noticed.",
# "Found in the review of #405: did not flag it."), 406 past-tense defect text there
# ("Found in the review of #406: the cache missed invalidation."), 407 the same text in
# the next sentence; 410 "#410 added to the scanner. The backlog grew …" (the sentence
# ends before the tracking word), 414 "It worked before but fails since #414" (three
# words between the fix word and `since`); 415 "CI missed it; the review of #415 caught
# it" (a miss before the review phrase is another actor's); 417 "Fixed in release v2.1
# since #417" (three words, one of them dotted); broken wording before `since`: 418 "Not
# working on Windows since #418", 419 "Stopped working on Windows since #419", 420
# "Passing null crashes since #420" (a failure word is never recovery), 421 "No longer
# works since #421"
assert sorted(entries) == [*range(201, 220), 240, 241, 242, 246, 247, 248, 263, 266, 267, 268,
                           269, *range(270, 278), 280, 281, *range(282, 299), *range(401, 408),
                           410, 414, 415, *range(417, 422)], sorted(entries)
for n, e in entries.items():
    assert e["signal"] == ["followed_up"], e
    refs = {241: ["#341", "#342"], 242: ["#343"]}.get(n, [f"#{n + 100}"])
    assert e["evidence"] == [{"kind": "follow_up_issue", "ref": r,
                              "url": f"https://github.com/o/r/issues/{r[1:]}"} for r in refs], e
    assert e["defect_source"] == "follow_up_issue" and e["defect"], e
assert entries[205]["defect"].startswith("fix(auto-pilot): full-length digest (follow-up to #205)")
# found in the PR's own review: the label (210, 214, 216), a numbered review of that PR
# (240, 277, 282, 283, 284, 285-295 and 401: the miss word is in the defect's clause, not
# the review's; 407: the past-tense miss is in the next sentence; 415: it is before the
# review phrase), a bare "spotted during
# review" (219). 204's issue names the review of another PR (#299); 241 also has a
# production follow-up; 242's review form is negated; 270-276, 296-298 and 246-248 say
# the review missed it or name another PR's review; 402-406 hold a past-tense miss in
# the review's own sentence, beyond a `—`, `:` or `;` (406 is the rule's known cost:
# that "missed" is the defect's, and a person re-tags it when reading the entries).
review = {n for n, e in entries.items() if e["found_in_review"]}
assert review == {210, 214, 216, 219, 240, 277, 282, 283, 284, *range(285, 296), 401,
                  407, 415}, sorted(review)
PY
then
  pass "B6: every follow-up form from real idd and asm issues (title, body, bug/regression/auto-pilot-followup) makes its PR an entry, and found_in_review marks the review-reported ones, never one whose sentence holds a past-tense miss beyond a clause cut"
else
  fail "B6: a follow-up form was missed, found_in_review is wrong, or the run warned: $(head -c 300 "$TMP/fu.err")"
fi
# 220-222 negated (not directly / never / a line break), 223 quoted, 224 fenced code,
# 225 "not a defect in #225" in the next sentence, 226 `since` on an
# auto-pilot-followup only, 227 parenthetical `since`, 228 filed before the merge, 229-230
# bare "Follows", 231 other/repo#231, 232 "Isn't a regression from", 233 cites #255, which
# PR 233 says it "does not fix", 234 "not really a follow-up from PR #234", 235 is the PR
# a later sentence calls "not a defect in #235" after "Follow-up to #257", the issue 235
# closed, 236 is the PR whose body
# closes the follow-up itself, 237 "Neither problem is introduced by PR #237" (asm #973),
# 238 `Caused by #238` in inline code, 239 "Regression from #239" in an HTML comment,
# 299 "follow-up from the review of"; an explicit cause negation anywhere in the issue:
# 260 "Not a regression from #260" after "Follow-up to #260.", 261 "not a defect in #261"
# in the next paragraph, 262 in the next list item, 264 "#264 is not the cause", 265 "not
# caused by #265" in the next sentence; 278 "Issue #278 added to the project board", 244
# "#244 added to the release milestone", 245 "PR #245 added as a blocker", 249 "Issue
# #249 added to the v2.1 scope", 200 "Pull request #200 added as a dependency", 279
# "Fixed since 1234567 (#279) landed"; 408 "#408 added to the release notes", 409
# "Linked #409 added to the v2.1 scope"; recovery wording before `since`: 411 "Fixed on
# main since #411", 412 "Works again since #412", 413 "It has been working fine since
# #413", 416 "Fixed in v2.1 since #416" (a dotted word is one word), 422 "Fixed the
# crash since #422" (a failure word after a fix word is what was fixed), 423 "It has not
# stopped working since #423" (a negated stop), 424 "Works without errors since #424"
if python3 - "$TMP/fu.json" <<'PY'
import json, sys
prs = {e["pr"] for e in json.load(open(sys.argv[1]))}
bad = {*range(220, 240), 299, 260, 261, 262, 264, 265, 278, 279, 244, 245, 249, 200, 408, 409,
       411, 412, 413, 416, 422, 423, 424}
assert not prs & bad, sorted(prs & bad)
PY
then
  pass "B6: negated (in the same sentence, or an explicit cause negation anywhere), quoted, fenced, inline-code, commented, parenthetical, cross-repo, bare-Follows, wrong-label, earlier, board-added (release notes and a scope too) and fixed-since (\"Fixed on main since\", \"Works again since\", \"Fixed in v2.1 since\", \"Fixed the crash since\", \"has not stopped working since\") issues are not entries"
else
  fail "B6: a negative follow-up case became an entry"
fi
if ! grep -qE '"pr": (238|239),' "$TMP/fu.json"; then
  pass "B6: a cause form in inline code (\`Caused by #238\`) or an HTML comment (<!-- Regression from #239 -->) is not read"
else
  fail "B6: inline code or an HTML comment was read as a cause"
fi
# The sentence-wide list, word by word: one generated follow-up per alternative of the
# past-tense miss list (`missed`, `overlooked`, each verb after `did not`, `didn't` and
# `didn’t`, each verb after `nobody`, `no one` and `nothing`), each beyond the `:` of
# "Found in the review of #N", so only that list can untag it. The last two are the
# list's cost in ordinary defect wording, which a person re-tags when reading the
# entries. The same words in the present tense, or in the next sentence, stay tagged.
python3 - "$TMP/miss-merged.json" "$TMP/miss-issues.json" "$TMP/miss-history.txt" \
  "$TMP/miss-want.json" <<'PY'
import json, sys
VERBS = [("catch", "caught"), ("spot", "spotted"), ("find", "found"), ("flag", "flagged"),
         ("notice", "noticed"), ("report", "reported"), ("raise", "raised"), ("see", "saw"),
         ("mention", "mentioned")]
untagged = [": missed it.", ": overlooked it."]
untagged += [f": {did} {base} it." for did in ("did not", "didn't", "didn’t") for base, _ in VERBS]
untagged += [f": {who} {past} it." for who in ("nobody", "no one", "nothing") for _, past in VERBS]
untagged += [": the function did not find the config file.",
             ": nothing reported the failure to the user."]
tagged = [": the cache misses invalidation.", ": the linter overlooks unused imports.",
          ": nobody notices the failure.", ": nothing reports the failure to the user.",
          ". The function did not find the config file.",
          ". Nothing reported the failure to the user."]
tagged += [f": the check does not {base} the failure." for base, _ in VERBS]
merged, issues, history, want = [], [], [], {}
for k, tail in enumerate(untagged + tagged):
    n = 601 + k
    merged.append({"number": n, "title": f"feat: change {n}", "body": "",
                   "headRefOid": f"{n}a" * 10, "mergeCommit": {"oid": f"{n}f" * 10},
                   "mergedAt": "2026-03-01T12:00:00Z", "files": [{"path": "src/a.py"}],
                   "closingIssuesReferences": []})
    issues.append({"number": n + 1000, "title": f"issue {n + 1000}",
                   "body": f"Caused by #{n}. Found in the review of #{n}{tail}",
                   "labels": [{"name": "bug"}], "state": "CLOSED", "stateReason": "COMPLETED",
                   "createdAt": "2026-04-01T00:00:00Z"})
    history.insert(0, f"{f'{n}f' * 10} {f'{n}e' * 10}\nfeat: change {n} (#{n})\n\0")
    want[n] = [k >= len(untagged), tail]
json.dump(merged, open(sys.argv[1], "w")); json.dump(issues, open(sys.argv[2], "w"))
open(sys.argv[3], "w").write("".join(history)); json.dump(want, open(sys.argv[4], "w"))
PY
if python3 "$SCRIPT" build --repo o/r --merged "$TMP/miss-merged.json" \
     --issues "$TMP/miss-issues.json" --history "$TMP/miss-history.txt" \
     > "$TMP/miss.json" 2> "$TMP/miss.err" \
   && [ ! -s "$TMP/miss.err" ] && python3 - "$TMP/miss.json" "$TMP/miss-want.json" <<'PY'
import json, sys
got = {e["pr"]: e["found_in_review"] for e in json.load(open(sys.argv[1]))}
want = json.load(open(sys.argv[2]))
assert len(want) == 73, len(want)
wrong = [(n, tail) for n, (tagged, tail) in want.items() if got.get(int(n)) is not tagged]
assert not wrong, wrong
PY
then
  pass "B6: every word of the past-tense miss list (missed, overlooked, did not / didn't + 9 verbs, nobody / no one / nothing + 9 verbs) untags a review find beyond a clause cut, ordinary defect wording too (the cost); the present tense and the next sentence stay tagged"
else
  fail "B6: a word of the past-tense miss list is not pinned, or a present-tense or next-sentence case lost its tag: $(head -c 300 "$TMP/miss.err")"
fi

# ── B7: reverts, reapplies and reopens ──
if python3 "$SCRIPT" build --repo O/R --merged "$FIX/adv/merged.json" \
     --issues "$FIX/adv/issues.json" --history "$TMP/adv-history.txt" \
     --timeline "$FIX/adv/timeline" > "$TMP/adv.json" 2> "$TMP/adv.err" \
   && python3 - "$TMP/adv.json" <<'PY'
import json, sys
entries = {e["pr"]: e for e in json.load(open(sys.argv[1]))}
# 110 reverted then the revert reverted, 120 reverted then `Reapply "…"`: neither counts.
# 125 reverted then re-landed by PR 126 under its own subject: an entry, with the re-land
# as evidence. 150 revert → revert of the revert → revert again (PR merges); 155 the same
# with git's own `Revert` / `Reapply` / `Revert "Reapply …"`: both are entries. 160's
# subject occurs 27 times: a later commit with it is no re-land. 157 reverted, reapplied
# by the `Reapply "…"` PR 158, then 158 reverted: charged to 157, never to 158.
# 111/112/132/151-153 are revert PRs. 113 is reverted in other/repo. 116 "does not close
# #215". 117 closes #216 by a body keyword only: a reopen is charged through
# closingIssuesReferences, never a keyword. #300's closing commit ends `(#300)`, an
# issue: the reopen goes to 301. A `Reapply "…"` with a footer matches by the footer
# only: 170 "Update README.md" stays reverted when the Reapply's footer names 171's
# revert, 172 when it names an unrelated commit; a footer-less Reapply matches by subject
# only when the subject is unique, so 173 "chore: bump deps" (also 174's subject) stays.
# 175 is reverted, reapplied and its original commit reverted again: an entry.
assert sorted(entries) == [125, 130, 131, 140, 141, 150, 155, 157, 160, 170, 172, 173, 175,
                           301], sorted(entries)
url = "https://github.com/O/R/commit/"
def ev(*items): return [{"kind": k, "ref": s * 20, "url": url + s * 20} for k, s in items]
e = entries[130]
assert e["signal"] == ["reverted"] and e["defect"] == "w broke login for SSO users.", e
assert e["evidence"][0]["ref"] == "f2" * 20, e
e = entries[131]  # `Reverts O/R#131` only, no footer
assert e["signal"] == ["reverted"] and e["evidence"][0]["ref"] == "f4" * 20, e
assert e["defect_source"] == "revert_subject" and e["defect_files"] == ["src/v.py"], e
e = entries[125]
assert e["signal"] == ["reverted"], e
assert e["evidence"] == ev(("revert_commit", "e2"), ("reapplied_by", "e3")), e
e = entries[150]
assert [v["kind"] for v in e["evidence"]] == ["revert_commit", "reapplied_by", "revert_commit"], e
assert [v["ref"][:4] for v in e["evidence"]] == ["151f", "152f", "153f"], e
assert e["defect"] == "q corrupts the index on Windows." and e["defect_source"] == "revert_body", e
assert e["defect_files"] == ["src/q.py"], e
e = entries[155]
assert [(v["kind"], v["ref"][:4]) for v in e["evidence"]] == [
    ("revert_commit", "155b"), ("reapplied_by", "155c"), ("revert_commit", "155d")], e
assert e["defect"] == "p still drops the cache on restart.", e
e = entries[157]
assert [(v["kind"], v["ref"][:4]) for v in e["evidence"]] == [
    ("revert_commit", "157b"), ("reapplied_by", "158f"), ("revert_commit", "158b")], e
assert e["defect"] == "o still loses writes under load." and e["defect_files"] == [], e
e = entries[160]
assert [(v["kind"], v["ref"][:4]) for v in e["evidence"]] == [("revert_commit", "160b")], e
assert e["defect"] == "The refresh dropped every bundled skill.", e
e = entries[170]
assert e["evidence"][0]["ref"][:4] == "17a0" and e["defect"].startswith("The README change"), e
assert all(v["ref"][:4] != "17c0" for v in e["evidence"]), e   # never 171's Reapply
assert [v["ref"][:4] for v in entries[172]["evidence"]] == ["17d0"], entries[172]
assert [v["ref"][:4] for v in entries[173]["evidence"]] == ["18a0"], entries[173]
e = entries[175]
assert [(v["kind"], v["ref"][:4]) for v in e["evidence"]] == [("revert_commit", "18e0")], e
assert e["defect"] == "m still drops the queue on restart.", e
assert entries[301]["signal"] == ["reopened"], entries[301]
assert entries[140]["defect"] == "Still broken: the cache key ignores case.", entries[140]
assert entries[141]["defect"] is None and entries[141]["defect_source"] == "missing", entries[141]
assert not any(e["found_in_review"] for e in entries.values())
PY
then
  pass "B7: the undo chain is walked to its end; reapplied reverts, revert PRs, other-repo reverts and a negated Closes are not entries; a re-land is reapplied_by evidence, never a generic subject; Reverts OWNER/NAME#N and the reopen window hold"
else
  fail "B7: the revert, reapply or reopen rules are wrong"
fi
if [ "$(grep -c 'not counted as reverted' "$TMP/adv.err")" -eq 3 ] \
   && grep -q "PR #110 was reverted.*not counted" "$TMP/adv.err" \
   && grep -q "PR #120 was reverted.*not counted" "$TMP/adv.err" \
   && grep -q "PR #171 was reverted.*not counted" "$TMP/adv.err" \
   && grep -q "PR #175 was reverted (18c0.*), reapplied (18d0.*) and reverted by 18e0.*; counted as reverted$" "$TMP/adv.err" \
   && [ "$(wc -l < "$TMP/adv.err")" -eq 4 ]; then
  pass "B7: each PR whose revert was undone for good is named on stderr, and a reapplied PR reverted again is named as counted"
else
  fail "B7: reapplied PRs were not named, or stderr contradicts the set: $(cat "$TMP/adv.err")"
fi

# ── B8: shallow history ──
python3 - "$TMP/history.txt" "$TMP/shallow.txt" <<'PY'
import sys
records = [r for r in open(sys.argv[1]).read().split("\0") if r.strip()]
open(sys.argv[2], "w").write("".join(r + "\0" for r in records[:-1]))  # the oldest commit is cut
PY
expect_exit 3 "B8: a history cut short (shallow clone) exits 3 and names git fetch --unshallow" \
  "^✗ review-outcome-eval: history: .*shallow.*git fetch --unshallow" -- \
  python3 "$SCRIPT" build --repo o/r --merged "$FIX/merged.json" --issues "$FIX/issues.json" \
  --history "$TMP/shallow.txt" --timeline "$FIX/timeline"
# one direct-push commit and no PR merge commit at all: no revert is detectable
printf '%s\nchore: direct push\n\0' "$(printf 'd0%.0s' $(seq 20))" > "$TMP/no-merges.txt"
expect_exit 3 "B8: a history holding no PR merge commit exits 3 and names git fetch --unshallow" \
  "^✗ review-outcome-eval: history: holds none of the merged PRs' merge commits.*git fetch --unshallow" -- \
  python3 "$SCRIPT" build --repo o/r --merged "$FIX/merged.json" --issues "$FIX/issues.json" \
  --history "$TMP/no-merges.txt" --timeline "$FIX/timeline"

# ── B9: wrong types and bad times ──
bad_build() {  # bad_build <label> <stderr pattern> <case>
  python3 - "$FIX/merged.json" "$FIX/issues.json" "$TMP/b9m.json" "$TMP/b9i.json" "$3" <<'PY'
import json, sys
m, i = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
case = sys.argv[5]
if case == "body-int": m[0]["body"] = 5
elif case == "merge-str": m[0]["mergeCommit"] = "abc"
elif case == "closing-int": m[0]["closingIssuesReferences"] = 7
elif case == "merged-at": m[0]["mergedAt"] = "yesterday"
elif case == "no-created": [x.pop("createdAt") for x in i if x["number"] == 30]
elif case == "label-none": i[0]["labels"] = [{"name": None}]
elif case == "dup-pr": m.append(dict(m[0]))
else: raise SystemExit(f"unknown case {case}")
json.dump(m, open(sys.argv[3], "w")); json.dump(i, open(sys.argv[4], "w"))
PY
  expect_exit 3 "B9: $1 exits 3" "^✗ review-outcome-eval: $2" -- \
    python3 "$SCRIPT" build --repo o/r --merged "$TMP/b9m.json" --issues "$TMP/b9i.json" \
    --history "$TMP/history.txt" --timeline "$FIX/timeline"
}
bad_build "an integer PR body" "merged: PR #11: .body. is not a string" body-int
bad_build "a string mergeCommit" "merged: PR #11: .mergeCommit. is not an object" merge-str
bad_build "an integer closingIssuesReferences" "merged: PR #11: .closingIssuesReferences. is not an array" closing-int
bad_build "an unparseable mergedAt" "merged: PR #11: .mergedAt. is not an ISO-8601 time" merged-at
bad_build "a missing createdAt" "issues: #30: .createdAt. is missing" no-created
bad_build "a label with no name" "issues: #10: a label has no string name" label-none
bad_build "a PR listed twice" "merged: #11 appears twice" dup-pr
python3 - "$FIX/issues.json" "$TMP/issues-1000.json" <<'PY'
import json, sys
issues = json.load(open(sys.argv[1]))
issues += [{"number": 5000 + k, "title": "t", "body": "", "labels": [], "state": "OPEN",
            "stateReason": "", "createdAt": "2026-01-01T00:00:00Z"} for k in range(1000 - len(issues))]
json.dump(issues, open(sys.argv[2], "w"))
PY
if python3 "$SCRIPT" build --repo o/r --merged "$FIX/merged.json" --issues "$TMP/issues-1000.json" \
     --history "$TMP/history.txt" --timeline "$FIX/timeline" > /dev/null 2> "$TMP/1000.err" \
   && grep -q "issues has exactly 1000 items" "$TMP/1000.err"; then
  pass "B9: a list of exactly 1000 items (the --limit) is named on stderr"
else
  fail "B9: a list cut at --limit 1000 was not named"
fi
echo '{"lookback": {"prs": {"reverted": ["19"]}}}' > "$TMP/bad-stats.json"
expect_exit 3 "B9: a non-integer gi-stats PR exits 3" "^✗ review-outcome-eval: stats: lookback.prs.reverted" -- \
  build --stats "$TMP/bad-stats.json"
echo '{"lookback": null}' > "$TMP/null-stats.json"
if build --stats "$TMP/null-stats.json" > "$TMP/null-stats-set.json" 2>/dev/null \
   && cmp -s "$TMP/set.json" "$TMP/null-stats-set.json"; then
  pass "B9: gi-stats with no run log (lookback null) adds nothing"
else
  fail "B9: lookback null changed the set or failed"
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
    110: ("missed", None),  # different on the candidate, same on a non-candidate beside it
    111: ("caught", 0),     # two candidates judged same: the first is cited
    112: ("unclear", None), # null defect: never caught, whatever the judge said
    113: ("unclear", None), # blank defect
}
assert {p: (e["verdict"], e["finding"]) for p, e in by.items()} == expect, by
assert by[105]["reason"] == "no review", by[105]
assert by[112]["reason"] == by[113]["reason"] == "no defect text", (by[112], by[113])
assert all(set(e) == {"pr", "verdict", "finding", "reason", "found_in_review"} for e in out["entries"])
assert (out["caught"], out["missed"], out["unclear"]) == (4, 4, 5), out
assert out["catch_rate"] == 0.5, out
# 101, 103 and 107 are found_in_review; 113 has no tag and counts as outcome-only
assert [e["pr"] for e in out["entries"] if e["found_in_review"]] == [101, 103, 107], out
assert out["found_in_review"] == 3, out
assert out["outcome_only"] == {"entries": 10, "caught": 2, "missed": 4, "unclear": 4,
                               "catch_rate": 0.3333}, out["outcome_only"]
assert [u["pr"] for u in out["unclear_list"]] == [103, 105, 106, 112, 113], out["unclear_list"]
assert all(u["evidence"] for u in out["unclear_list"]), out["unclear_list"]
assert all(u["defect"] for u in out["unclear_list"] if u["pr"] < 112), out["unclear_list"]
assert out["reviewer_commit"] == sys.argv[2], out
PY
then
  pass "S1: caught only on a same judgement of a candidate (the first cited); missed and unclear by rule; no defect text is unclear; counts 4/4/5, catch rate 0.5; outcome-only 2/4/4, 0.3333, without the 3 found_in_review entries"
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
write unreviewed.json '[{"pr":105,"finding_index":0,"verdict":"same","reason":"x"}]'
expect_exit 3 "S4: a judgement for a PR with no review exits 3" "^✗ .*PR #105 has no reviewed finding" -- \
  score --judgements "$TMP/unreviewed.json" --reviewer-commit "$COMMIT"
write locations-int.json '[{"pr":101,"review":{"issues":[{"file":"src/z.py","locations":5}]}}]'
expect_exit 3 "S4: a finding whose locations is not an array exits 3" "^✗ .*locations. is not an array" -- \
  python3 "$SCRIPT" score --set "$FIX/set.json" --reviews "$TMP/locations-int.json" --reviewer-commit "$COMMIT"
bad_set() {  # bad_set <label> <stderr pattern> <case>
  python3 - "$FIX/set.json" "$TMP/bad-set.json" "$3" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))
case = sys.argv[3]
if case == "dup": s.append(dict(s[0]))
elif case == "empty-path": s[0]["defect_files"] = [""]
elif case == "evidence-str": s[0]["evidence"] = "https://github.com/o/r/commit/101"
elif case == "defect-int": s[0]["defect"] = 7
elif case == "fir-str": s[0]["found_in_review"] = "yes"
else: raise SystemExit(f"unknown case {case}")
json.dump(s, open(sys.argv[2], "w"))
PY
  expect_exit 3 "S4: $1 exits 3" "^✗ review-outcome-eval: $2" -- \
    python3 "$SCRIPT" score --set "$TMP/bad-set.json" --reviews "$FIX/reviews.json" \
    --judgements "$FIX/judgements.json" --reviewer-commit "$COMMIT"
}
bad_set "a PR twice in the set" "set: PR #101 appears twice" dup
bad_set "an empty defect_files path" "set: PR #101: defect_files is not a list of paths" empty-path
bad_set "evidence that is a string" "set: PR #101: evidence is not a list of objects" evidence-str
bad_set "a defect that is not a string" "set: PR #101: .defect. is not a string" defect-int
bad_set "a found_in_review that is not a boolean" "set: PR #101: found_in_review is not true or false" fir-str

# ── R: no writes ──
if ! grep -nE '^\s*(import|from)\s+(subprocess|socket|urllib|http)\b|os\.system|os\.popen' "$SCRIPT" \
   && [ "$(cd "$REPO_ROOT" && git ls-files -s scripts/review-outcome-eval.py | awk '{print $1}')" = "100755" ] \
   && python3 "$SCRIPT" --help > /dev/null; then
  pass "R: the script imports no subprocess or network module, is mode 0755, and --help exits 0"
else
  fail "R: the script can run commands or reach the network, or is not executable"
fi
# The doc's gh calls are reads. Every `gh <word>` anywhere in the doc counts: any fenced
# block (bash, sh, text, graphql, …), inline code and plain-text lines, and a `gh` the
# shell would put together from quotes or backslashes ("gh", g''h, g\h, 'g'h) too. The
# word after `gh` must be on a read allowlist: `list` or `view` of a known command
# group, `gh pr diff`, `gh pr checks`, `gh pr status`, `gh search`, `gh status`, or
# `gh api`; any other word (an alias, an extension, a new command) is refused. `gh api` is parsed as gh parses it,
# short-flag clusters included (-iXDELETE is -i -X DELETE): it must stay a GET (every
# -X/--method is GET) and take no --input. A REST call takes a field only under an
# explicit GET, where gh sends it in the query string; without one a field makes the
# call a POST. Every header must read as `Name: value`, and no header name may hold
# `method` in any case (X-HTTP-Method-Override, X-HTTP-Method, X-Method-Override): such
# a header asks the server for another method. A GraphQL call uses
# its LAST query= field, as gh does: an inline literal, or an @file the doc writes from
# exactly one heredoc to that exact name, never `mutation`. No fenced block holds a
# mutation.
cat > "$TMP/rcheck.py" <<'PY'
import re, shlex, sys
text = open(sys.argv[1]).read().replace("\\\n", " ")
LIST_VIEW = {"issue", "pr", "repo", "release", "label", "workflow", "run", "gist", "secret",
             "variable", "cache", "project", "ruleset", "codespace", "extension", "alias",
             "config", "org", "ssh-key", "gpg-key", "…", "..."}   # `gh … list` in prose
READ_GROUPS = {"search", "status"}
READ_COMMANDS = {("pr", "diff"), ("pr", "checks"), ("pr", "status")}
# A word the shell reads as `gh`: quotes and backslashes may stand anywhere in it.
GH_WORD_RE = re.compile(r"(?<![\w/.-])['\"\\]*g['\"\\]*h['\"\\]*[ \t]+(?=\S)")
SHORT_VALUE, SHORT_BOOL = set("FHXfpqt"), set("i")
LONG_VALUE = {"--method", "--field", "--raw-field", "--header", "--input", "--jq",
              "--template", "--preview", "--hostname", "--cache"}
LONG_BOOL = {"--paginate", "--slurp", "--silent", "--include", "--verbose"}
HEREDOC_RE = re.compile(r"^[^\n]*?>[ \t]*(['\"]?)([^\s'\"<>;|&]+)\1[ \t]*<<-?[ \t]*(['\"]?)(\w+)\3"
                        r"[^\n]*\n(.*?)^[ \t]*\4[ \t]*$", re.S | re.M)
REDIRECT_RE = re.compile(r">>?[ \t]*(['\"]?)([^\s'\"<>;|&]+)\1")


def extent(start):
    """The command from `start`: up to a newline, backtick, `)`, `|`, `;` or `&`
    outside quotes (a quoted query may span lines)."""
    quote, i = None, start
    while i < len(text) and i - start < 2000:
        ch = text[i]
        if quote:
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch in "\n`)|;&":
            break
        i += 1
    return text[start:i]


def shown_file(name):
    """The body of the one heredoc the doc writes to exactly `name`, or None when
    there is none, or another redirection writes to that name too."""
    bodies = [m.group(5) for m in HEREDOC_RE.finditer(text) if m.group(2) == name]
    writes = [m for m in REDIRECT_RE.finditer(text) if m.group(2) == name]
    return bodies[0] if len(bodies) == 1 and len(writes) == 1 else None


def api_args(args):
    """(methods, fields, headers, positionals, --input given) as gh reads `gh api`
    args. A redirection and its target count as positionals: bash still passes
    every flag after them to gh."""
    methods, fields, headers, positional, has_input, i = [], [], [], [], False, 0
    while i < len(args):
        a = args[i]
        i += 1
        if a.startswith("--"):
            name, eq, value = a.partition("=")
            if name in LONG_BOOL:
                continue
            assert name in LONG_VALUE, f"an unknown gh api flag: {a}"
            if not eq:
                assert i < len(args), f"{name} without a value"
                value, i = args[i], i + 1
            if name == "--method":
                methods.append(value)
            elif name in ("--field", "--raw-field"):
                fields.append(value)
            elif name == "--header":
                headers.append(value)
            elif name == "--input":
                has_input = True
            continue
        if a.startswith("-") and len(a) > 1:
            letters = a[1:]
            while letters[:1] and letters[:1] in SHORT_BOOL:   # -i, -ii, then a value flag
                letters = letters[1:]
            if not letters:
                continue
            flag, value = letters[0], letters[1:]
            assert flag in SHORT_VALUE, f"an unknown gh api flag: {a}"
            if value:
                value = value[1:] if value.startswith("=") else value
            else:
                assert i < len(args), f"-{flag} without a value"
                value, i = args[i], i + 1
            if flag == "X":
                methods.append(value)
            elif flag in "fF":
                fields.append(value)
            elif flag == "H":
                headers.append(value)
            continue
        positional.append(a)
    return methods, fields, headers, positional, has_input


fences = [m.group(2) for m in re.finditer(r"^[ \t]*(`{3,}|~{3,})[^\n]*\n(.*?)^[ \t]*\1[ \t]*$",
                                          text, re.S | re.M)]
assert not any(re.search(r"\bmutation\b", f) for f in fences), "a GraphQL mutation in a fence"
cmds = [extent(m.start()) for m in GH_WORD_RE.finditer(text)]
groups = []
for cmd in cmds:
    try:
        toks = shlex.split(cmd)
    except ValueError:
        raise AssertionError(f"a gh command that cannot be read: {cmd}")
    assert len(toks) > 1 and toks[0] == "gh", cmd
    group, rest = toks[1], toks[2:]
    groups.append(group)
    if group != "api":
        assert (group in READ_GROUPS or (group, *rest[:1]) in READ_COMMANDS
                or (group in LIST_VIEW and rest[:1] in (["list"], ["view"]))), cmd
        continue
    methods, fields, headers, positional, has_input = api_args(rest)
    assert all(m.upper() == "GET" for m in methods), cmd
    assert not has_input, cmd
    for header in headers:
        name, colon, _ = header.partition(":")
        assert colon and re.fullmatch(r"[\w-]+", name.strip()), f"a header that cannot be read: {cmd}"
        assert "method" not in name.lower(), cmd   # any method-override header
    if positional[:1] != ["graphql"]:
        assert methods or not fields, cmd   # a field without an explicit GET makes a POST
        continue
    queries = [f[len("query="):] for f in fields if f.startswith("query=")]
    assert queries, f"a GraphQL call without a shown query: {cmd}"
    value = queries[-1]   # gh keeps the last
    body = shown_file(value[1:]) if value.startswith("@") else value
    assert body is not None, f"the GraphQL query is not shown: {cmd}"
    assert body.lstrip().startswith(("query", "{")) and not re.search(r"\bmutation\b", body), cmd
assert "api" in groups and any(g != "api" for g in groups), "no gh command found"
PY
if python3 "$TMP/rcheck.py" "$DOC"; then
  pass "R: every gh call in the doc (any fence, inline code, plain text) is a list, view, api GET or a shown GraphQL query (never a mutation)"
else
  fail "R: the doc shows a gh call that can write"
fi
# The check itself: each writing form, wherever the doc shows it, is refused; a GET and
# a shown query file pass.
r_variant() {  # r_variant <expect pass|fail> <label> <text appended to the doc>
  { cat "$DOC"; printf '\n%s\n' "$3"; } > "$TMP/rvar.md"
  local got=fail
  python3 "$TMP/rcheck.py" "$TMP/rvar.md" 2>/dev/null && got=pass
  [ "$got" = "$1" ] || R_BAD="$R_BAD $2"
}
R_BAD=""
fence() { printf '```%s\n%s\n```' "$1" "$2"; }
r_variant fail gql-file "$(fence bash 'gh api graphql -F query=@close.graphql -f id=x')"
r_variant fail gql-var "$(fence bash 'gh api graphql -f query="$q" -f id=x')"
r_variant fail gql-inline-mutation "$(fence bash "gh api graphql -f query='mutation { closeIssue(input:{issueId:\"x\"}) { clientMutationId } }'")"
r_variant fail graphql-fence "$(fence bash 'gh api graphql -f query='"'"'{ viewer { login } }'"'"'')
$(fence graphql 'mutation { closeIssue(input:{issueId:"x"}) { clientMutationId } }')"
r_variant fail gql-file-mutation "$(fence bash "cat > q.graphql <<'EOF'
mutation { closeIssue(input:{issueId:\"x\"}) { clientMutationId } }
EOF
gh api graphql -F query=@q.graphql")"
r_variant fail gql-X-POST "$(fence bash "gh api graphql -X POST -f query='{ viewer { login } }'")"
r_variant fail rest-XDELETE "$(fence bash 'gh api -XDELETE repos/o/r/issues/comments/1')"
r_variant fail rest-method-eq "$(fence sh 'gh api --method=PATCH repos/o/r/issues/1')"
r_variant fail rest-glued-field "$(fence bash 'gh api repos/o/r/issues/1/labels -finput=x')"
r_variant fail release-delete "$(fence bash 'gh release delete v1 --yes')"
r_variant fail label-create "$(fence text 'gh label create x')"
r_variant fail workflow-run "$(fence bash 'gh workflow run ci.yml')"
r_variant fail plain-line 'gh issue close 5'
r_variant fail inline-code 'Then run `gh pr merge 5 --squash` to finish.'
r_variant fail tilde-fence "$(printf '~~~\ngh issue comment 5 -b x\n~~~')"
r_variant fail cluster-iX "$(fence bash 'gh api -iX DELETE repos/o/r/issues/comments/1')"
r_variant fail cluster-iXglued "$(fence bash 'gh api -iXDELETE repos/o/r/issues/comments/1')"
r_variant fail cluster-iF "$(fence bash 'gh api repos/o/r/issues/1 -iFstate=closed')"
r_variant fail gql-last-query-file "$(fence bash "gh api graphql -f query='{ viewer { login } }' -F query=@close.graphql")"
r_variant fail gql-last-query-var "$(fence bash "gh api graphql -f query='{ viewer { login } }' -f query=\"\$q\"")"
r_variant fail gql-herestring "$(fence bash "gh api graphql -F query=@- <<< \"\$Q\"")"
r_variant fail quoted-gh '"gh" issue close 5'
r_variant fail alias-use "$(fence bash 'gh c 5')"
r_variant fail other-command "$(fence bash 'gh agent-task create "fix it"')"
r_variant fail extension "$(fence bash 'gh my-ext delete')"
r_variant fail extension-list "$(fence bash 'gh my-ext list')"
r_variant fail after-redirect "$(fence bash 'gh api repos/o/r/issues/1 < /dev/null -X DELETE')"
r_variant fail rest-input "$(fence bash 'gh api repos/o/r/issues/1 --input body.json')"
r_variant fail unknown-long-flag "$(fence bash 'gh api --nope repos/o/r/issues/1')"
r_variant fail unknown-short-flag "$(fence bash 'gh api -Z x repos/o/r/issues/1')"
r_variant fail gql-file-other-name "$(fence bash "cat > xq.graphql <<'EOF'
query { viewer { login } }
EOF
printf 'mut%sation { closeIssue(input:{issueId:\"x\"}) { clientMutationId } }' > q.graphql
gh api graphql -F query=@q.graphql")"
r_variant fail gql-file-rewritten "$(fence bash "cat > q.graphql <<'EOF'
query { viewer { login } }
EOF
printf 'mut%sation { closeIssue(input:{issueId:\"x\"}) { clientMutationId } }' > q.graphql
gh api graphql -F query=@q.graphql")"
r_variant fail spliced-gh-single 'g'"''"'h issue close 5'
r_variant fail spliced-gh-double 'g""h issue close 5'
r_variant fail spliced-gh-backslash 'g\h issue close 5'
r_variant fail spliced-gh-lead "'g'h issue close 5"
r_variant fail backslash-gh '\gh issue close 5'
r_variant fail command-gh 'command gh issue close 5'
r_variant fail override-H "$(fence bash "gh api repos/o/r/issues/1 -H 'X-HTTP-Method-Override: DELETE'")"
r_variant fail override-header "$(fence bash 'gh api repos/o/r/issues/1 --header X-HTTP-Method-Override:PATCH')"
r_variant fail override-header-eq "$(fence bash 'gh api repos/o/r/issues/1 --header=x-http-method-override:DELETE')"
r_variant fail override-H-glued "$(fence bash 'gh api repos/o/r/issues/1 -HX-HTTP-Method-Override:DELETE')"
r_variant fail override-http-method "$(fence bash "gh api repos/o/r/issues/1 -H 'X-HTTP-Method: DELETE'")"
r_variant fail override-method-override "$(fence bash 'gh api repos/o/r/issues/1 --header X-Method-Override:PATCH')"
r_variant fail override-method-override-eq "$(fence bash 'gh api repos/o/r/issues/1 --header=x-method-override:DELETE')"
r_variant fail override-http-method-glued "$(fence bash 'gh api repos/o/r/issues/1 -HX-HTTP-METHOD:DELETE')"
r_variant fail override-underscore "$(fence bash "gh api repos/o/r/issues/1 -H 'X_HTTP_Method_Override: DELETE'")"
r_variant fail header-unread "$(fence bash 'gh api repos/o/r/issues/1 -H "$h"')"
r_variant fail rest-field-no-GET "$(fence bash 'gh api search/issues -f q=x')"
r_variant fail rest-GET-input "$(fence bash 'gh api -X GET repos/o/r/issues/1 --input body.json')"
r_variant fail pr-merge "$(fence bash 'gh pr merge 5')"
r_variant fail pr-checkout "$(fence bash 'gh pr checkout 5')"
r_variant fail pr-close "$(fence bash 'gh pr close 5')"
r_variant pass pr-diff "$(fence bash 'gh pr diff 5')"
r_variant pass pr-checks "$(fence bash 'gh pr checks 5')"
r_variant pass pr-checks-inline 'Then read `gh pr checks 5 --json name,state` for the result.'
r_variant pass pr-status "$(fence bash 'gh pr status')"
r_variant pass rest-GET-field "$(fence bash 'gh api -X GET search/issues -f q=repo:o/r+is:pr')"
r_variant pass rest-method-GET-field "$(fence bash 'gh api --method GET search/issues -f q=x')"
r_variant pass spliced-gh-read 'g'"''"'h issue list --limit 5'
r_variant pass accept-header "$(fence bash "gh api repos/o/r/issues/1 -H 'Accept: application/vnd.github+json'")"
r_variant pass version-header "$(fence bash "gh api repos/o/r/issues/1 -H 'X-GitHub-Api-Version: 2022-11-28'")"
r_variant pass rest-get "$(fence bash 'gh api -X GET repos/o/r/issues/1 --jq .title')"
r_variant pass cluster-iXGET "$(fence bash 'gh api -iXGET repos/o/r/issues/1')"
r_variant pass cluster-iX-GET "$(fence bash 'gh api -iX GET repos/o/r/issues/1')"
r_variant pass X-eq-GET "$(fence bash 'gh api -X=GET repos/o/r/issues/1')"
r_variant pass quoted-gh-read '"gh" issue list --limit 5'
r_variant pass gql-last-query-shown "$(fence bash "gh api graphql -F query=@close.graphql -f query='{ viewer { login } }'")"
r_variant pass gql-file-shown "$(fence bash "cat > q.graphql <<'EOF'
query { viewer { login } }
EOF
gh api graphql -F query=@q.graphql")"
if [ -z "$R_BAD" ]; then
  pass "R: the check refuses an unshown or mutating GraphQL query (file, variable, any fence, a last query= field, a file of another name or written twice), -X other than GET (-XDELETE, --method=PATCH, -iX DELETE), REST fields without an explicit GET (-iFx=1), a method-override header in every spelling (X-HTTP-Method-Override, X-HTTP-Method, X-Method-Override) and a header it cannot read, any gh word off the read allowlist (alias, extension, other command, gh pr checkout, quoted \"gh\", a quote- or backslash-spliced g''h), and release/label/workflow writes in any fence, inline code or plain text; a GET (-iXGET too, with -f fields), gh pr diff, gh pr checks, gh pr status, an Accept or API-version header and a shown query file pass"
else
  fail "R: the read-only check misjudged:$R_BAD"
fi

# ── D: docs ──
# Match across line wraps: collapse the doc's whitespace once.
DOC_FLAT="$TMP/doc-flat.txt"
tr -s ' \n' '  ' < "$DOC" > "$DOC_FLAT"
doc_has() { grep -qF -- "$1" "$DOC_FLAT"; }
if doc_has "Nothing here writes to GitHub" \
   && doc_has 'never runs `gh` or `git`' \
   && doc_has "never point the reviewer at the original PR" \
   && doc_has "Never pass the PR body" \
   && doc_has 'git diff base...candidate' \
   && doc_has "src/shared/agents/code-reviewer.md" \
   && doc_has "sees only the defect paragraph and that one finding" \
   && doc_has "A finding is never \`caught\` without a \`same\` judgement"; then
  pass "D: the doc pins no writes, the blind review, the blind judge and the caught rule"
else
  fail "D: the doc lost a no-write, blind-review or caught-rule sentence"
fi
# The case repository: two commits under neutral names, outside $work, no gh auth.
if doc_has 'git init -q "$case_dir/repo"' \
   && doc_has '"<base>:refs/heads/base" "<pre_merge_head>:refs/heads/candidate"' \
   && doc_has '--no-tags --no-write-fetch-head' \
   && doc_has 'Bind `{branch_name}` to `candidate`, `{base_branch}` to `base`' \
   && doc_has '`set.json`, the inputs and `$work` are never inside or above `$case_dir`' \
   && doc_has 'env -u GH_TOKEN -u GITHUB_TOKEN GH_CONFIG_DIR="$case_dir/no-gh"' \
   && doc_has 'give the reviewer no URL, PR number or network instruction' \
   && doc_has '`{pr_context}` to the `## Constraints` and `## Acceptance Criteria` sections' \
   && ! doc_has 'git worktree add'; then
  pass "D: the review runs in a two-commit case repository (base, candidate) outside \$work, with no gh auth, binding the issue's Constraints and ACs"
else
  fail "D: the blind case repository, its neutral names, the gh-less run or the pr_context binding is missing"
fi
if doc_has 'git rev-parse --is-shallow-repository' && doc_has 'git fetch --unshallow origin' \
   && doc_has 'set `defect_source` to `hand`' \
   && doc_has '`defect_source` is `revert_subject`' \
   && doc_has '`auto-pilot-followup`' \
   && doc_has 'no defect text (`defect` null or blank) → `unclear`'; then
  pass "D: the doc unshallows first, has the hand-written defect step, the follow-up label and the no-defect rule"
else
  fail "D: the unshallow step, the hand-written defect step or the no-defect rule is missing"
fi
# The history command reads the repository's default branch, whatever its name
# (#790): pin the doc's two lines, then run them, taken from the doc, in a clone
# whose only branch is `trunk`, with a stub gh that names it.
db_bind="$(grep -F 'default_branch="$(gh repo view --json defaultBranchRef --jq .defaultBranchRef.name)"' "$DOC" | head -n1 || true)"
db_log="$(grep -F "git log --format='%H %P%n%B%x00' \"origin/\$default_branch\" > \"\$work/history.txt\"" "$DOC" | head -n1 || true)"
DB="$TMP/default-branch"
mkdir -p "$DB/bin" "$DB/work"
git init -q "$DB/seed"
git -C "$DB/seed" checkout -q -b trunk
git -C "$DB/seed" -c user.name=t -c user.email=t@example.com commit -q --allow-empty -m "first on trunk"
git clone -q --bare "$DB/seed" "$DB/origin.git"
git clone -q "$DB/origin.git" "$DB/clone"
printf '#!/bin/sh\necho trunk\n' > "$DB/bin/gh"; chmod +x "$DB/bin/gh"
trunk_sha="$(git -C "$DB/seed" rev-parse trunk)"
db_ran=0
if [ -n "$db_bind" ] && [ -n "$db_log" ] \
   && (cd "$DB/clone" && work="$DB/work" PATH="$DB/bin:$PATH" bash -c "$db_bind
$db_log") \
   && grep -qF "$trunk_sha" "$DB/work/history.txt"; then
  db_ran=1
fi
if [ "$db_ran" -eq 1 ] && ! grep -qE 'git log [^`]*origin/main' "$DOC"; then
  pass "D: the history command binds the default branch and, run in a clone whose default is trunk, logs trunk's history"
else
  fail "D: the history command does not read the repository's default branch"
fi
if doc_has "**The set is small.**" \
   && doc_has "**The history is public.**" \
   && doc_has "**Defects that never produced a revert, reopen or follow-up are missing.**" \
   && doc_has '**`defect_files` comes from the fix commits.**' \
   && doc_has "**The judge is a model.**" \
   && doc_has "**The reviewer runs with less context than in production.**" \
   && doc_has "**the issue body may have been edited after the merge**" \
   && doc_has "**The case is blind by construction, not by sandbox.**" \
   && doc_has "the network needs no credentials" \
   && doc_has 'an unauthenticated `git ls-remote` or `git fetch` of `https://github.com/<repo>`'; then
  pass "D: the doc states the limits, the network way out of the blind case among them"
else
  fail "D: a limit is missing from the doc"
fi
# found_in_review: two rates, the outcome-only one is the headline, never pruned as polish
if doc_has '**`found_in_review`: reported, not surfaced later.**' \
   && doc_has '`outcome_only.catch_rate` is the headline' \
   && doc_has 'builds its evaluation from outcomes, not from review comments' \
   && doc_has 'tagged `found_in_review`, not dropped' \
   && ! doc_has 'polish' \
   && doc_has 'the revert was a process slip and the change was re-landed unchanged' \
   && doc_has 'walks the undo chain to its end' \
   && doc_has 'only when the subject occurs exactly once outside the PR' \
   && doc_has 'An explicit cause negation refuses `#N` anywhere in the issue' \
   && doc_has 'a negation in another sentence never reaches it' \
   && doc_has 'spot-check every entry tagged `found_in_review` before you publish a rate' \
   && doc_has 'A review phrase never counts when its clause says the review did not report the defect' \
   && doc_has 'The clause ends at a `:`, `;`, em dash or sentence end' \
   && doc_has 'matches only the revert its footer names' \
   && doc_has 'stderr says it is counted'; then
  pass "D: the doc explains found_in_review, its miss rule and spot-check, which rate answers which question, the undo chain, the re-land and Reapply rules and the negation scope"
else
  fail "D: found_in_review, the two rates, the undo chain, the re-land rule or the negation scope is missing from the doc"
fi
# step 3: the edit-after-merge check and a PR that closes several issues
if doc_has 'userContentEdits(first: 100) { nodes { editedAt diff } }' \
   && doc_has 'select(.editedAt > "<mergedAt>")' \
   && doc_has "concatenate each one's two sections in issue-number order" \
   && doc_has 'Step 3 checks the edit history against the merge date'; then
  pass "D: step 3 checks issue edits after the merge (read-only GraphQL) and joins several closed issues"
else
  fail "D: step 3 lacks the edit-after-merge check or the several-issues rule"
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
