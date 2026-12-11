#!/usr/bin/env bash
# test-stats-scorecard-724.sh — `/auto-pilot --stats` reports a scorecard
# (issue #724): the first-pass review PASS rate, review/fix rounds per PR,
# tokens per issue, and every metric again per label.
#
#   S1  each new metric on fixture data: rounds per PR (a PR with several
#       rounds, a PR logged twice), tokens per issue (one PR's rows count once,
#       incomplete issues left out), first-pass PASS rate from first_review
#       (a pass, a fail, a PR logged twice, rows without the field)
#   S2  n/a with a reason, never 0: a log with no qa_cycles, no tokens and no
#       first_review
#   S3  per label: every metric, old and new, again per label; the reverted
#       merge and the reopened issue of the look-back fixture land under their
#       labels; offline the breakdown is null and the text says why
#   S4  traceability: --json lists the issues/PRs behind each number, per
#       release, per outcome and skill, per label, and for the success rate;
#       keyed_by, flagged, token samples, phase runs and ceiling breaches too
#   S5  read-only: the repo is byte-identical, and gh sees only the two pages
#   S6  one source: the new collectors are byte-identical in scripts/idd-lint.py,
#       and both reports agree on `scorecard` and `by_label`
#   S7  text report: the scorecard and the per-label table within 80 columns
#   S8  edge rows: a batch PR's tokens are no issue's cost, malformed rows are
#       skipped, wide labels and huge values keep the table within 80 columns
#   S9  first-pass edge rows: the earliest recorded verdict of a PR counts,
#       a row without a PR or with a malformed value does not
#   S10 a batch PR whose issues carry different labels: its tokens are no
#       issue's cost under either label; phase runs list their rows' issues
#   D   docs: stats.md, the replay-set procedure, the changelog
#
# Hermetic: throwaway git repos and a stub `gh` on PATH. No network, no token.
#
# Usage: bash tests/test-stats-scorecard-724.sh

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LINT="$REPO_ROOT/scripts/idd-lint.py"
GS="$REPO_ROOT/src/shared/scripts/gi-stats.py"
PASS=0
FAIL=0

pass() { echo "  ✓ $1"; PASS=$((PASS + 1)); }
fail() { echo "  ✗ $1"; FAIL=$((FAIL + 1)); }

echo "◆ /auto-pilot --stats scorecard (#724)"
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# ── Fixture repo: the look-back history of tests/test-stats-573.sh ──
# Oldest first: PR 11 (tag v0.1.0), PR 13, PR 15 (tag v0.2.0), PR 17, a real
# `git revert` of PR 13, PR 19.
R="$TMP/score"
git init -q -b main "$R"
git -C "$R" config user.email t@t.co
git -C "$R" config user.name t
echo init > "$R/README.md"
git -C "$R" add README.md && git -C "$R" commit -qm "chore: init (#1)"
land() {
  echo "$1" > "$R/$1.txt"
  git -C "$R" add "$1.txt"
  git -C "$R" commit -qm "$2"
  git -C "$R" rev-parse HEAD
}
SHA11="$(land a 'feat(a): add a (#10) (#11)')"
git -C "$R" tag v0.1.0
SHA13="$(land b 'fix(b): fix b (#12) (#13)')"
SHA15="$(land c 'feat(c): add c (#14) (#15)')"
git -C "$R" tag v0.2.0
SHA17="$(land d 'fix(d): fix d (#16) (#17)')"
git -C "$R" revert --no-edit "$SHA13" >/dev/null
SHA19="$(land e 'chore(e): tune e (#18) (#19)')"

mkdir -p "$R/.idd"
# PR 11 is logged twice (resolver + auto-pilot): one loop, counted once at its
# largest value, for rounds and for tokens alike; PR 13
# took four rounds; PR 17 records neither rounds nor tokens; issue 18 has no
# tokens; issue 98 failed but recorded its tokens; issue 50 was skipped.
# first_review: PR 11 passed (on its auto-pilot row only) and PR 15 passed,
# PR 17 failed; PRs 13, 19 and 99 have no row that records it.
printf '%s\n' \
  '{"ts":"2026-03-01T12:00:00Z","issue":10,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":11,"qa_cycles":2,"tokens":1000}' \
  '{"ts":"2026-03-01T13:00:00Z","issue":10,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":11,"first_review":"pass","qa_cycles":2,"tokens":500}' \
  > "$R/.idd/runs-20260302T000000Z.jsonl"
printf '%s\n' \
  '{"ts":"2026-03-02T12:00:00Z","issue":12,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":13,"qa_cycles":4,"ceiling":5,"tokens":4000,"skill_version":"0.2.0"}' \
  '{"ts":"2026-03-03T12:00:00Z","issue":14,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":15,"first_review":"pass","qa_cycles":1,"tokens":2500}' \
  '{"ts":"2026-03-04T12:00:00Z","issue":16,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":17,"first_review":"fail"}' \
  '{"ts":"2026-03-05T12:00:00Z","issue":18,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":19,"qa_cycles":1}' \
  '{"ts":"2026-03-06T12:00:00Z","issue":98,"mode":"balanced","skill":"auto-pilot","outcome":"failed","pr":99,"tokens":700}' \
  '{"ts":"2026-03-07T12:00:00Z","issue":50,"mode":"balanced","skill":"auto-pilot","outcome":"skipped","pr":null}' \
  'not json' \
  > "$R/.idd/runs.jsonl"

FIX="$TMP/fixtures"
FAKEBIN="$TMP/bin"
mkdir -p "$FIX" "$FAKEBIN"
python3 - "$FIX" "$SHA11" "$SHA13" "$SHA15" "$SHA17" "$SHA19" <<'PY'
import json, sys
fix, s11, s13, s15, s17, s19 = sys.argv[1:]
MERGED, BEFORE, AFTER = "2026-03-01T12:00:00Z", "2026-02-01T12:00:00Z", "2026-03-09T12:00:00Z"
prs = [
    {"number": 11, "body": "Closes #10", "mergedAt": MERGED, "mergeCommit": {"oid": s11}},
    {"number": 13, "body": "Closes #12", "mergedAt": MERGED, "mergeCommit": {"oid": s13}},
    {"number": 15, "body": "Closes #14", "mergedAt": MERGED, "mergeCommit": {"oid": s15}},
    {"number": 17, "body": "Fixes #16", "mergedAt": MERGED, "mergeCommit": {"oid": s17}},
    {"number": 19, "body": "Resolves #18", "mergedAt": MERGED, "mergeCommit": {"oid": s19}},
]
def issue(number, state="CLOSED", created=BEFORE, body="", labels=(), title="t"):
    return {"number": number, "state": state, "stateReason": None, "createdAt": created,
            "body": body, "title": title, "labels": [{"name": n} for n in labels]}
issues = [
    issue(10, labels=["feature"]),
    issue(12, state="OPEN", labels=["bug", "area:core"]),   # reopened, and PR 13 reverted
    issue(14, labels=["feature", "area:core"]),
    issue(16, labels=["Bug"]),                              # followed up by #30
    issue(18),                                              # no label
    issue(98, labels=["bug"]),
    issue(30, created=AFTER, body="Broke after #17 landed", labels=["bug"]),
    issue(34, created=AFTER, body="See https://github.com/acme/s/pull/19",
          labels=["auto-pilot-followup"]),
]
json.dump(prs, open(f"{fix}/prs.json", "w"))
json.dump(issues, open(f"{fix}/issues.json", "w"))
PY
cat > "$FAKEBIN/gh" <<EOF
#!/usr/bin/env bash
printf '%s\n' "\$*" >> "\${GH_LOG:-/dev/null}"
case "\$1 \$2" in
  "pr list") cat "\${FIXDIR:-$FIX}/prs.json" ;;
  "issue list")
    case " \$* " in
      *" --state all "*) cat "\${FIXDIR:-$FIX}/issues.json" ;;
      *) echo '[]' ;;
    esac ;;
  "repo view") echo '{"nameWithOwner":"acme/s"}' ;;
  *) exit 1 ;;
esac
EOF
chmod +x "$FAKEBIN/gh"

# Display columns, not characters: a CJK or emoji character takes two.
cat > "$TMP/width.py" <<'PY'
import sys, unicodedata
def width(line):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in line)
wide = [(p, l) for p in sys.argv[1:] for l in open(p, encoding="utf-8").read().splitlines() if width(l) > 80]
assert not wide, wide
PY

snapshot() {
  python3 - "$1" <<'PY'
import hashlib, os, sys
root = sys.argv[1]
for dirpath, dirnames, filenames in os.walk(root):
    dirnames.sort()
    print("d", os.path.relpath(dirpath, root), os.lstat(dirpath).st_mtime_ns)
    for name in sorted(filenames):
        path = os.path.join(dirpath, name)
        st = os.lstat(path)
        with open(path, "rb") as fh:
            digest = hashlib.sha256(fh.read()).hexdigest()
        print("f", os.path.relpath(path, root), st.st_size, st.st_mtime_ns, digest)
PY
}

run_gs() {  # $1 = repo, $2 = log name, rest = args
  local repo="$1" log="$2"; shift 2
  : > "$TMP/$log.gh"
  set +e
  ( cd "$repo" && GH_LOG="$TMP/$log.gh" PATH="$FAKEBIN:$PATH" python3 "$GS" "$@" ) \
    >"$TMP/$log.out" 2>"$TMP/$log.err"
  echo $? > "$TMP/$log.rc"
  set -e
}

BEFORE="$(snapshot "$R")"
run_gs "$R" online --branch main --json
run_gs "$R" online_text --branch main
run_gs "$R" offline --branch main --no-github --json
run_gs "$R" offline_text --branch main --no-github
AFTER="$(snapshot "$R")"

rcs=""
for log in online online_text offline offline_text; do rcs="$rcs$(cat "$TMP/$log.rc")"; done
if [ "$rcs" = "0000" ]; then
  pass "every run exits 0"
else
  fail "a run exited non-zero ($rcs): $(cat "$TMP/online.err")"
fi

# ── S1: each new metric ──
if python3 - "$TMP/online.out" <<'PY'
import json, sys
report = json.load(open(sys.argv[1]))
sc = report["scorecard"]
rounds = sc["review_rounds"]
assert rounds["source"] == "qa_cycles", rounds
assert rounds["by_pr"] == {"11": 2, "13": 4, "15": 1, "19": 1}, rounds["by_pr"]
assert (rounds["median"], rounds["max"], rounds["reason"]) == (1.5, 4, None), rounds
assert rounds["missing"] == [17, 99], rounds
tok = sc["tokens_per_issue"]
assert tok["by_issue"] == {"10": 1000, "12": 4000, "14": 2500, "98": 700}, tok["by_issue"]
assert (tok["median"], tok["total"], tok["reason"]) == (1750.0, 8200, None), tok
assert tok["incomplete"] == [16, 18], tok
# PR 11 (logged twice, the verdict on one row) and PR 15 passed, PR 17 failed;
# PRs 13, 19 and 99 carry no first_review and are not counted.
fp = sc["first_pass"]
assert fp == {"source": "first_review", "pct": 67, "passed": 2, "reviewed": 3,
              "prs": {"passed": [11, 15], "reviewed": [11, 15, 17]}, "reason": None}, fp
PY
then
  pass "S1: rounds per PR (several rounds, a PR logged twice), tokens per issue, first-pass rate"
else
  fail "S1: a new metric is wrong"
fi

# ── S2: n/a with a reason, never 0 ──
E="$TMP/bare"
git init -q -b main "$E"
git -C "$E" -c user.email=t@t.co -c user.name=t commit -q --allow-empty -m "chore: init"
mkdir -p "$E/.idd"
printf '%s\n' \
  '{"ts":"2026-03-01T12:00:00Z","issue":1,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":2,"complexity":"low"}' \
  '{"ts":"2026-03-02T12:00:00Z","issue":3,"mode":"auto","skill":"issue-resolver","outcome":"failed","pr":null}' \
  > "$E/.idd/runs.jsonl"
run_gs "$E" bare --no-github --json
run_gs "$E" bare_text --no-github
if python3 - "$TMP/bare.out" <<'PY'
import json, sys
sc = json.load(open(sys.argv[1]))["scorecard"]
for name in ("first_pass", "review_rounds", "tokens_per_issue"):
    metric = sc[name]
    value = metric["pct"] if name == "first_pass" else metric["median"]
    assert value is None, (name, metric)
    assert isinstance(metric["reason"], str) and metric["reason"], (name, metric)
assert sc["review_rounds"]["max"] is None and sc["tokens_per_issue"]["total"] is None, sc
fp = sc["first_pass"]
assert fp["passed"] is None and fp["reviewed"] is None, fp
assert fp["prs"] == {"passed": [], "reviewed": []} and "first_review" in fp["reason"], fp
assert sc["review_rounds"]["missing"] == [2], sc
assert sc["tokens_per_issue"]["incomplete"] == [1, 3], sc
PY
then
  pass "S2: a metric with no data is null with a reason in --json"
else
  fail "S2: a metric with no data is not null with a reason"
fi
if [ "$(grep -c 'n/a — ' "$TMP/bare_text.out" || true)" -ge 3 ] \
   && grep -qE "^  ○ first-pass PASS rate +n/a — no run-log row with a PR records first_review" "$TMP/bare_text.out" \
   && ! grep -qE "(rounds|tokens per issue|PASS rate) +0\b" "$TMP/bare_text.out"; then
  pass "S2: the text prints n/a — <reason> for each, never 0"
else
  fail "S2: the text does not print n/a with a reason"
  sed 's/^/      /' "$TMP/bare_text.out"
fi

# ── S3: per label ──
if python3 - "$TMP/online.out" "$TMP/offline.out" <<'PY'
import json, sys
online, offline = (json.load(open(p)) for p in sys.argv[1:])
by = online["by_label"]
assert sorted(by) == ["(none)", "(unknown)", "area:core", "bug", "feature"], sorted(by)
for name, entry in by.items():
    assert set(entry) == {"runs", "lookback", "scorecard"}, (name, entry.keys())
bug = by["bug"]
assert bug["runs"]["issues"] == [12, 16, 98], bug["runs"]
assert (bug["runs"]["attempted"], bug["runs"]["succeeded"]) == (3, 2), bug["runs"]
lb = bug["lookback"]
assert lb["prs"]["reverted"] == [13] and lb["prs"]["reopened"] == [13], lb["prs"]
assert lb["prs"]["followed_up"] == [17] and lb["prs"]["unconfirmed"] == [99], lb["prs"]
assert (lb["total"]["merged_runs"], lb["total"]["flagged"], lb["total"]["flagged_pct"]) == (2, 2, 100), lb["total"]
assert bug["scorecard"]["review_rounds"]["by_pr"] == {"13": 4}, bug["scorecard"]
assert bug["scorecard"]["tokens_per_issue"]["by_issue"] == {"12": 4000, "98": 700}, bug["scorecard"]
assert bug["scorecard"]["tokens_per_issue"]["incomplete"] == [16], bug["scorecard"]
# Under bug only PR 17 has a recorded verdict, a fail: a measured 0%, not n/a.
bug_fp = bug["scorecard"]["first_pass"]
assert (bug_fp["pct"], bug_fp["passed"], bug_fp["reviewed"]) == (0, 0, 1), bug_fp
assert bug_fp["prs"] == {"passed": [], "reviewed": [17]} and bug_fp["reason"] is None, bug_fp
feat = by["feature"]
assert feat["runs"]["success_pct"] == 100 and feat["lookback"]["total"]["flagged"] == 0, feat
assert feat["scorecard"]["review_rounds"]["by_pr"] == {"11": 2, "15": 1}, feat["scorecard"]
assert feat["scorecard"]["tokens_per_issue"]["by_issue"] == {"10": 1000, "14": 2500}, feat["scorecard"]
feat_fp = feat["scorecard"]["first_pass"]
assert (feat_fp["pct"], feat_fp["passed"], feat_fp["reviewed"]) == (100, 2, 2), feat_fp
assert feat_fp["prs"] == {"passed": [11, 15], "reviewed": [11, 15]}, feat_fp
assert by["area:core"]["scorecard"]["first_pass"]["prs"] == {"passed": [15], "reviewed": [15]}, by["area:core"]
none_fp = by["(none)"]["scorecard"]["first_pass"]
assert none_fp["pct"] is None and none_fp["reviewed"] is None and none_fp["reason"], none_fp
assert by["area:core"]["lookback"]["prs"]["reverted"] == [13], by["area:core"]["lookback"]
none = by["(none)"]["lookback"]
assert none["total"]["planned_followups"] == 1 and none["prs"]["planned_followups"] == [19], none
assert by["(unknown)"]["runs"]["issues"] == [50], by["(unknown)"]["runs"]
assert offline["by_label"] is None, offline["by_label"]
assert offline["scorecard"] == online["scorecard"], "the scorecard does not depend on gh"
PY
then
  pass "S3: every metric per label; the revert and the reopen land under bug and area:core; null offline"
else
  fail "S3: the per-label breakdown is wrong"
fi

# ── S4: traceability ──
if python3 - "$TMP/online.out" <<'PY'
import json, sys
report = json.load(open(sys.argv[1]))
prs = report["lookback"]["prs"]
assert prs["merged"] == [11, 13, 15, 17, 19], prs
assert prs["planned_followups"] == [19], prs
success = report["scorecard"]["success"]
assert success == {"attempted": [10, 12, 14, 16, 18, 98], "succeeded": [10, 12, 14, 16, 18]}, success
assert report["runs"]["ceiling_breach_issues"] == [], report["runs"]
PY
then
  pass "S4: --json lists the PRs and issues behind every count"
else
  fail "S4: a count has no list of the PRs or issues behind it"
fi

# Each release's numbers map to PRs, and each run count to the rows' issues.
if python3 - "$TMP/online.out" "$TMP/offline.out" "$TMP/bare.out" <<'PY'
import json, sys
online, offline, bare = (json.load(open(p)) for p in sys.argv[1:])
COUNTS = {"merged": "merged_runs", "unconfirmed": "unconfirmed", "reverted": "reverted",
          "reopened": "reopened", "followed_up": "followed_up", "flagged": "flagged",
          "planned_followups": "planned_followups"}
SOURCES = ("skill_version", "history", "none")
LISTS = set(COUNTS) | {f"keyed_by_{source}" for source in SOURCES}

def check_bucket(bucket, listed, where):
    assert set(listed) == LISTS, (where, listed)
    for name, count in COUNTS.items():
        if bucket[count] is None:
            assert listed[name] is None, (where, name, listed)
        else:
            assert len(listed[name]) == bucket[count], (where, name, bucket, listed)
    if bucket["flagged"] is not None:
        flagged = set(listed["reverted"]) | set(listed["reopened"]) | set(listed["followed_up"])
        assert flagged == set(listed["flagged"]), (where, listed)
    for source in SOURCES:
        assert len(listed[f"keyed_by_{source}"]) == bucket["keyed_by"][source], (where, source, bucket, listed)
    keyed = [pr for source in SOURCES for pr in listed[f"keyed_by_{source}"]]
    assert sorted(keyed) == sorted(listed["merged"] + listed["unconfirmed"]), (where, listed)

def check_lookback(lb, where):
    check_bucket(lb["total"], lb["prs"], (where, "total"))
    union = {name: [] for name in LISTS}
    for release, bucket in lb["by_release"].items():
        check_bucket(bucket, bucket["prs"], (where, release))
        for name in LISTS:
            if bucket["prs"][name] is None or union[name] is None:
                union[name] = None
            else:
                union[name] += bucket["prs"][name]
    for name, prs in union.items():
        assert (prs if prs is None else sorted(prs)) == lb["prs"][name], (where, name, union, lb["prs"])

def check_runs(runs, success, where):
    traced = runs["row_issues"]
    assert len(traced["rows"]) == runs["runs"], (where, traced)
    assert set(traced["outcomes"]) == set(runs["outcomes"]), (where, traced)
    for outcome, count in runs["outcomes"].items():
        assert len(traced["outcomes"][outcome]) == count, (where, outcome, traced)
    assert set(traced["by_skill"]) == set(runs["by_skill"]), (where, traced)
    for skill, entry in runs["by_skill"].items():
        assert len(traced["by_skill"][skill]) == entry["runs"], (where, skill, traced)
    assert set(traced["by_complexity"]) == set(runs["by_complexity"]), (where, traced)
    for level, entry in runs["by_complexity"].items():
        assert len(traced["by_complexity"][level]) == entry["runs"], (where, level, traced)
    assert len(traced["attempted"]) == runs["attempted"], (where, traced)
    assert len(traced["succeeded"]) == runs["succeeded"], (where, traced)
    assert set(traced["token_samples"]) == set(runs["by_skill"]), (where, traced)
    for skill, entry in runs["by_skill"].items():
        assert len(traced["token_samples"][skill]) == entry["token_samples"], (where, skill, traced)
    assert set(traced["phases"]) == set(runs["phases"]), (where, traced)
    for phase, entry in runs["phases"].items():
        assert len(traced["phases"][phase]) == entry["runs"], (where, phase, traced)
    assert len(traced["unexplained_ceiling_breaches"]) == runs["unexplained_ceiling_breaches"], (where, traced)
    for name in ("attempted", "succeeded"):
        assert sorted({i for i in traced[name] if i is not None}) == success[name], (where, name)

def lists(**named):
    return {**{name: [] for name in LISTS}, **named}

rel = online["lookback"]["by_release"]
assert rel["v0.1.0"]["prs"] == lists(merged=[11], keyed_by_history=[11]), rel["v0.1.0"]
# PR 13 is keyed by its row's skill_version, PR 15 by the tag above its commit.
assert rel["v0.2.0"]["prs"] == lists(merged=[13, 15], reverted=[13], reopened=[13], flagged=[13],
                                     keyed_by_skill_version=[13], keyed_by_history=[15]), rel["v0.2.0"]
# PR 99 has no commit and no version: keyed by nothing, and unconfirmed.
assert rel["unreleased"]["prs"] == lists(merged=[17, 19], followed_up=[17], flagged=[17],
                                         planned_followups=[19], unconfirmed=[99],
                                         keyed_by_history=[17, 19], keyed_by_none=[99]), rel["unreleased"]
total = online["lookback"]
assert total["total"]["keyed_by"] == {"skill_version": 1, "history": 4, "none": 1}, total["total"]
assert total["prs"]["keyed_by_history"] == [11, 15, 17, 19] and total["prs"]["flagged"] == [13, 17], total["prs"]
off = offline["lookback"]["by_release"]
assert off["v0.2.0"]["prs"]["reverted"] == [13] and off["v0.2.0"]["prs"]["reopened"] is None, off["v0.2.0"]
assert off["v0.2.0"]["prs"]["flagged"] is None, off["v0.2.0"]
assert off["v0.2.0"]["prs"]["keyed_by_skill_version"] == [13], off["v0.2.0"]

traced = online["runs"]["row_issues"]
assert traced["rows"] == [10, 10, 12, 14, 16, 18, 98, 50], traced
assert traced["outcomes"] == {"failed": [98], "merged": [10, 14, 16, 18], "skipped": [50],
                              "success": [10, 12]}, traced
assert traced["by_skill"] == {"auto-pilot": [10, 14, 16, 18, 98, 50], "issue-resolver": [10, 12]}, traced
# 7 attempted and 6 succeeded rows: issue 10 was logged by two rows.
assert traced["attempted"] == [10, 10, 12, 14, 16, 18, 98], traced
assert traced["succeeded"] == [10, 10, 12, 14, 16, 18], traced
# Only the rows that carry tokens are samples: 2 of 2 resolver rows, 3 of 6 auto-pilot rows.
assert traced["token_samples"] == {"auto-pilot": [10, 14, 98], "issue-resolver": [10, 12]}, traced
assert online["runs"]["by_skill"]["auto-pilot"]["token_samples"] == 3, online["runs"]["by_skill"]
assert online["by_label"]["bug"]["runs"]["row_issues"]["token_samples"] == {
    "auto-pilot": [98], "issue-resolver": [12]}, online["by_label"]["bug"]["runs"]["row_issues"]
assert (online["runs"]["attempted"], online["runs"]["succeeded"]) == (7, 6), online["runs"]

assert bare["runs"]["by_complexity"] == {"low": {"runs": 1, "median_qa": None}}, bare["runs"]
assert bare["runs"]["row_issues"]["by_complexity"] == {"low": [1]}, bare["runs"]["row_issues"]
for report, name in ((online, "online"), (offline, "offline"), (bare, "bare")):
    check_lookback(report["lookback"], name)
    check_runs(report["runs"], report["scorecard"]["success"], name)
for label, entry in online["by_label"].items():
    if entry["lookback"] is not None:
        check_lookback(entry["lookback"], label)
    check_runs(entry["runs"], entry["scorecard"]["success"], label)
PY
then
  pass "S4: each release's counts list their PRs and each run count its rows' issues, per label too"
else
  fail "S4: a per-release or run count cannot be traced to its PRs or issues"
fi

# ── S5: read-only, bounded gh ──
if [ "$BEFORE" = "$AFTER" ] && [ ! -e "$R/.idd/run.lock" ] && [ ! -e "$R/.idd/cache" ]; then
  pass "S5: the repository is byte-identical after four runs"
else
  fail "S5: gi-stats changed the repository"
fi
if python3 - "$TMP/online.gh" "$TMP/offline.gh" <<'PY'
import sys
online = [l.split() for l in open(sys.argv[1]) if l.strip()]
assert online == [
    "pr list --state merged --limit 200 --json number,body,mergedAt,mergeCommit".split(),
    "issue list --state all --limit 500 --json number,body,state,stateReason,createdAt,labels,title".split(),
], online
assert not open(sys.argv[2]).read().strip()
PY
then
  pass "S5: the scorecard adds no gh call: still the two look-back pages, none offline"
else
  fail "S5: unexpected gh calls"
fi

# ── S6: one source ──
if python3 - "$LINT" "$GS" <<'PY'
import ast, sys
NAMES = """FIRST_PASS_UNRECORDED NO_LABEL UNKNOWN_LABEL _count
collect_scorecard collect_label_breakdown collect_run_stats collect_lookback_stats""".split()
def definitions(path):
    src = open(path, encoding="utf-8").read()
    out = {}
    for node in ast.parse(src).body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            name = node.name
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
        else:
            continue
        out.setdefault(name, []).append(ast.get_source_segment(src, node))
    return out
lint, stats = definitions(sys.argv[1]), definitions(sys.argv[2])
bad = [n for n in NAMES if n not in lint or n not in stats or len(stats[n]) != 1 or lint[n] != stats[n]]
assert not bad, f"mirror drift: {bad}"
PY
then
  pass "S6: the scorecard collectors are byte-identical in scripts/idd-lint.py"
else
  fail "S6: the scorecard collectors drifted from scripts/idd-lint.py"
fi
set +e
( cd "$R" && PATH="$FAKEBIN:$PATH" python3 "$LINT" stats --branch main --json ) >"$TMP/lint.out" 2>"$TMP/lint.err"
LINT_RC=$?
( cd "$R" && PATH="$FAKEBIN:$PATH" python3 "$LINT" stats --branch main ) >"$TMP/lint_text.out" 2>&1
( cd "$E" && python3 "$LINT" stats --no-github ) >"$TMP/lint_bare_text.out" 2>&1
set -e
if [ "$LINT_RC" -le 1 ] && python3 - "$TMP/lint.out" "$TMP/online.out" <<'PY'
import json, sys
lint, stats = (json.load(open(p)) for p in sys.argv[1:])
assert lint["scorecard"] == stats["scorecard"], "scorecard differs"
assert lint["by_label"] == stats["by_label"], "by_label differs"
PY
then
  pass "S6: idd-lint stats and gi-stats agree on scorecard and by_label"
else
  fail "S6: idd-lint stats (exit $LINT_RC) and gi-stats disagree"
fi
if grep -qF "Scorecard" "$TMP/lint_text.out" && grep -qF "Per label" "$TMP/lint_text.out" \
   && grep -qE "first-pass PASS rate.*67% · 2 of 3 PRs" "$TMP/lint_text.out" \
   && grep -qE "feature.*first-pass 100%" "$TMP/lint_text.out" \
   && grep -qE "first-pass PASS rate.*n/a — no run-log row with a PR records first_review" "$TMP/lint_bare_text.out"; then
  pass "S6: idd-lint stats prints the scorecard and the per-label section"
else
  fail "S6: idd-lint stats text lacks the scorecard"
fi

# ── S7: text report ──
T="$TMP/online_text.out"
if grep -qE "^  ● Scorecard" "$T" \
   && grep -qE "^  ● first-pass PASS rate +67% · 2 of 3 PRs$" "$T" \
   && grep -qE "^  ● review/fix rounds +median 1\.5 · max 4 · 4 PRs" "$T" \
   && grep -qE "^  ● tokens per issue +median 1,750 · 4 issues · 2 incomplete" "$T" \
   && grep -qE "^  ● Per label" "$T" \
   && grep -qE "^    bug +3 +67% +2 +2 \(100%\) +0% +4 +2,350" "$T" \
   && grep -qE "^    feature +3 +100% +2 +0 \(0%\) +100% +1\.5 +1,750" "$T" \
   && grep -qE "^    \(none\) +1 +100% +1 +0 \(0%\) +n/a +1 +n/a" "$T" \
   && grep -qF "○ per label — needs GitHub" "$TMP/offline_text.out" \
   && python3 "$TMP/width.py" "$T" "$TMP/offline_text.out" "$TMP/bare_text.out"; then
  pass "S7: the text report shows the scorecard and the per-label table within 80 columns"
else
  fail "S7: the text report is wrong"
  sed 's/^/      /' "$T"
fi

# ── S8: edge rows ──
# PR 7 is a batch closing issues 5 and 6 (tokens on the primary line only);
# issue 8 carries huge raw-appended values; the rest are malformed rows.
X="$TMP/edge"
git init -q -b main "$X"
git -C "$X" -c user.email=t@t.co -c user.name=t commit -q --allow-empty -m "chore: init"
mkdir -p "$X/.idd" "$TMP/fix_edge"
printf '%s\n' \
  '{"ts":"2026-03-01T12:00:00Z","issue":5,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":7,"qa_cycles":2,"tokens":9000}' \
  '{"ts":"2026-03-01T12:00:00Z","issue":6,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":7}' \
  '{"ts":"2026-03-02T12:00:00Z","issue":8,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":9,"qa_cycles":12345678,"tokens":123456789012345}' \
  '{"ts":"2026-03-03T12:00:00Z","issue":12,"mode":"auto","skill":"issue-resolver","outcome":"failed","pr":13,"qa_cycles":true,"tokens":1.5}' \
  '{"issue":true,"pr":[1],"outcome":["x"],"qa_cycles":"3","tokens":-5}' \
  '{"issue":"10","pr":"11","labels":{}}' \
  '{}' \
  > "$X/.idd/runs.jsonl"
python3 - "$TMP/fix_edge" <<'PY'
import json, sys
d = sys.argv[1]
def issue(number, labels):
    return {"number": number, "state": "CLOSED", "stateReason": None, "createdAt": "2026-02-01T12:00:00Z",
            "body": "", "title": "t", "labels": [{"name": n} for n in labels]}
json.dump([], open(f"{d}/prs.json", "w"))
json.dump([issue(5, ["批量处理标签很长的名字"]), issue(6, ["批量处理标签很长的名字"]),
           issue(8, ["area:🚀-launch-really-long"]), issue(12, [])], open(f"{d}/issues.json", "w"))
PY
for mode in edge edge_text; do
  : > "$TMP/$mode.gh"
  set +e
  args=(--json); [ "$mode" = edge_text ] && args=(--branch main)
  ( cd "$X" && FIXDIR="$TMP/fix_edge" GH_LOG="$TMP/$mode.gh" PATH="$FAKEBIN:$PATH" python3 "$GS" "${args[@]}" ) \
    >"$TMP/$mode.out" 2>"$TMP/$mode.err"
  echo $? > "$TMP/$mode.rc"
  set -e
done
if [ "$(cat "$TMP/edge.rc")$(cat "$TMP/edge_text.rc")" = "00" ] && python3 - "$TMP/edge.out" <<'PY'
import json, sys
report = json.load(open(sys.argv[1]))
sc = report["scorecard"]
tok, rounds = sc["tokens_per_issue"], sc["review_rounds"]
assert tok["by_issue"] == {"8": 123456789012345}, tok
assert tok["incomplete"] == [5, 6, 12], tok
assert rounds["by_pr"] == {"7": 2, "9": 12345678} and rounds["missing"] == [13], rounds
assert sc["success"] == {"attempted": [5, 6, 8, 12], "succeeded": [5, 6, 8]}, sc["success"]
# A row without an issue number still counts, as null: the list stays as long as the count.
assert report["runs"]["row_issues"]["rows"] == [5, 6, 8, 12, None, None, None], report["runs"]["row_issues"]
assert report["runs"]["runs"] == 7, report["runs"]
assert sorted(report["by_label"]) == ["(none)", "(unknown)", "area:🚀-launch-really-long", "批量处理标签很长的名字"], sorted(report["by_label"])
PY
then
  pass "S8: a batch PR's tokens are no issue's cost; malformed rows are skipped, never raised on"
else
  fail "S8: edge rows are miscounted or crash: $(cat "$TMP/edge.err")"
fi
ROW_RE='^    .+ +[0-9]+ +(n/a|[0-9]+%) +(n/a|[0-9]+) +(n/a|[0-9]+( \([0-9]+%\))?) +(n/a|[0-9]+%) +(n/a|[0-9.,]+[kMGT]?) +(n/a|[0-9.,]+[kMGT]?)$'
if python3 "$TMP/width.py" "$TMP/edge_text.out" \
   && [ "$(sed -n '/^    label /,$p' "$TMP/edge_text.out" | tail -n +2 | grep -cvE "$ROW_RE" || true)" = 0 ] \
   && grep -qE "^    批量处理标签很…" "$TMP/edge_text.out" \
   && grep -qE "max 12M · 2 PRs" "$TMP/edge_text.out"; then
  pass "S8: wide labels and huge values keep every column apart within 80 display columns"
else
  fail "S8: the edge text report overflows or merges columns"
  sed 's/^/      /' "$TMP/edge_text.out"
fi

# ── S9: first-pass edge rows ──
# PR 21 was reviewed twice (left open, then merged): its first verdict, fail,
# is the one that counts. PR 23 passed on its auto-pilot row. PR 25 has no
# verdict; PRs 27 and 31 carry raw-appended junk; issue 28 has no PR.
F="$TMP/first"
git init -q -b main "$F"
git -C "$F" -c user.email=t@t.co -c user.name=t commit -q --allow-empty -m "chore: init"
mkdir -p "$F/.idd"
printf '%s\n' \
  '{"ts":"2026-03-01T12:00:00Z","issue":20,"mode":"conservative","skill":"auto-pilot","outcome":"left_open","pr":21,"first_review":"fail"}' \
  '{"ts":"2026-03-02T12:00:00Z","issue":20,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":21,"first_review":"pass"}' \
  '{"ts":"2026-03-03T12:00:00Z","issue":22,"mode":"auto","skill":"issue-resolver","outcome":"success","pr":23}' \
  '{"ts":"2026-03-03T13:00:00Z","issue":22,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":23,"first_review":"pass"}' \
  '{"ts":"2026-03-04T12:00:00Z","issue":24,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":25}' \
  '{"ts":"2026-03-05T12:00:00Z","issue":26,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":27,"first_review":"maybe"}' \
  '{"ts":"2026-03-06T12:00:00Z","issue":28,"mode":"balanced","skill":"auto-pilot","outcome":"failed","pr":null,"first_review":"pass"}' \
  '{"ts":"2026-03-07T12:00:00Z","issue":30,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":31,"first_review":true}' \
  '{"ts":"2026-03-08T12:00:00Z","issue":32,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":33,"first_review":["pass"]}' \
  > "$F/.idd/runs.jsonl"
run_gs "$F" first --no-github --json
run_gs "$F" first_text --no-github
if [ "$(cat "$TMP/first.rc")$(cat "$TMP/first_text.rc")" = "00" ] && python3 - "$TMP/first.out" <<'PY'
import json, sys
fp = json.load(open(sys.argv[1]))["scorecard"]["first_pass"]
assert fp == {"source": "first_review", "pct": 50, "passed": 1, "reviewed": 2,
              "prs": {"passed": [23], "reviewed": [21, 23]}, "reason": None}, fp
PY
then
  pass "S9: a PR counts once at its earliest verdict; no PR, no field or a malformed value is not counted"
else
  fail "S9: first-pass edge rows are miscounted: $(cat "$TMP/first.err")"
fi
if grep -qE "^  ● first-pass PASS rate +50% · 1 of 2 PRs$" "$TMP/first_text.out"; then
  pass "S9: the text prints the rate with the PRs behind it"
else
  fail "S9: the first-pass text line is wrong"
  sed 's/^/      /' "$TMP/first_text.out"
fi

# ── S10: a batch PR across labels, and phase runs ──
# PR 7 closes issue 5 (bug) and issue 6 (feature), with the batch's tokens on
# issue 5's line only. Issue 12 (bug) has its own PR. Issue 6's phases are
# malformed and count for nothing.
B="$TMP/batch"
git init -q -b main "$B"
git -C "$B" -c user.email=t@t.co -c user.name=t commit -q --allow-empty -m "chore: init"
mkdir -p "$B/.idd" "$TMP/fix_batch"
printf '%s\n' \
  '{"ts":"2026-03-01T12:00:00Z","issue":5,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":7,"tokens":9000,"phases":{"qa":7}}' \
  '{"ts":"2026-03-01T12:00:00Z","issue":6,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":7,"phases":{"qa":-1,"plan":true}}' \
  '{"ts":"2026-03-02T12:00:00Z","issue":12,"mode":"balanced","skill":"auto-pilot","outcome":"merged","pr":13,"tokens":300,"phases":{"plan":2,"qa":5}}' \
  > "$B/.idd/runs.jsonl"
python3 - "$TMP/fix_batch" <<'PY'
import json, sys
d = sys.argv[1]
def issue(number, labels):
    return {"number": number, "state": "CLOSED", "stateReason": None, "createdAt": "2026-02-01T12:00:00Z",
            "body": "", "title": "t", "labels": [{"name": n} for n in labels]}
json.dump([], open(f"{d}/prs.json", "w"))
json.dump([issue(5, ["bug"]), issue(6, ["feature"]), issue(12, ["bug"])], open(f"{d}/issues.json", "w"))
PY
: > "$TMP/batch.gh"
set +e
( cd "$B" && FIXDIR="$TMP/fix_batch" GH_LOG="$TMP/batch.gh" PATH="$FAKEBIN:$PATH" python3 "$GS" --json ) \
  >"$TMP/batch.out" 2>"$TMP/batch.err"
echo $? > "$TMP/batch.rc"
( cd "$B" && FIXDIR="$TMP/fix_batch" PATH="$FAKEBIN:$PATH" python3 "$LINT" stats --json ) >"$TMP/batch_lint.out" 2>/dev/null
set -e
if [ "$(cat "$TMP/batch.rc")" = 0 ] && python3 - "$TMP/batch.out" "$TMP/batch_lint.out" <<'PY'
import json, sys
report, lint = (json.load(open(p)) for p in sys.argv[1:])
top = report["scorecard"]["tokens_per_issue"]
assert top["by_issue"] == {"12": 300} and top["incomplete"] == [5, 6], top
bug = report["by_label"]["bug"]["scorecard"]["tokens_per_issue"]
# Issue 5 is alone under bug with the batch's 9,000 tokens: still not its cost.
assert bug["by_issue"] == {"12": 300} and bug["incomplete"] == [5], bug
assert (bug["median"], bug["total"]) == (300, 300), bug
feature = report["by_label"]["feature"]["scorecard"]["tokens_per_issue"]
assert feature["by_issue"] == {} and feature["incomplete"] == [6], feature
assert feature["median"] is None and feature["total"] is None and feature["reason"], feature
assert lint["by_label"] == report["by_label"], "idd-lint and gi-stats disagree per label"
PY
then
  pass "S10: a batch PR's tokens are no issue's cost under either label"
else
  fail "S10: a label gives one issue its batch PR's whole cost: $(cat "$TMP/batch.err")"
fi
if python3 - "$TMP/batch.out" <<'PY'
import json, sys
report = json.load(open(sys.argv[1]))
runs = report["runs"]
assert {name: entry["runs"] for name, entry in runs["phases"].items()} == {"qa": 2, "plan": 1}, runs["phases"]
assert runs["row_issues"]["phases"] == {"qa": [5, 12], "plan": [12]}, runs["row_issues"]
bug, feature = (report["by_label"][name]["runs"] for name in ("bug", "feature"))
assert bug["row_issues"]["phases"] == {"qa": [5, 12], "plan": [12]}, bug["row_issues"]
assert feature["phases"] == {} and feature["row_issues"]["phases"] == {}, feature
PY
then
  pass "S10: each phase's run count lists the issues of its rows, per label too"
else
  fail "S10: a phase run count has no list of its rows' issues"
fi

# ── D: docs ──
STATS_MD="$REPO_ROOT/src/skills/auto-pilot/references/stats.md"
REPLAY="$REPO_ROOT/docs/replay-set.md"
if grep -qF "per label" "$STATS_MD" && grep -qF "first-pass" "$STATS_MD" \
   && grep -qF "n/a" "$STATS_MD"; then
  pass "D: stats.md names the scorecard, the per-label breakdown and n/a"
else
  fail "D: stats.md does not describe the scorecard"
fi
if [ -f "$REPLAY" ] \
   && grep -qF "gh issue list --state closed" "$REPLAY" \
   && grep -qF "gi-stats.py --json" "$REPLAY" \
   && grep -qF "Acceptance Criteria Verification" "$REPLAY" \
   && grep -qF "merge base" "$REPLAY" \
   && grep -qiF "not held-out" "$REPLAY" \
   && grep -qF "replay-set.md" "$REPO_ROOT/docs/DEVELOPMENT.md"; then
  pass "D: docs/replay-set.md documents picking and replaying closed issues, linked from DEVELOPMENT.md"
else
  fail "D: the replay-set procedure is missing or incomplete"
fi
# Capture the section first, then match it — never `awk … | grep -q`: grep
# exits at its first match, awk dies of SIGPIPE writing the rest of the section
# into the closed pipe, and pipefail fails the check on a match that succeeded.
UNRELEASED="$(awk '/^## \[?Unreleased/{f=1; next} /^## /{f=0} f' "$REPO_ROOT/CHANGELOG.md" || true)"
if grep -qF "scorecard" <<< "$UNRELEASED"; then
  pass "D: CHANGELOG Unreleased records the scorecard"
else
  fail "D: CHANGELOG Unreleased does not mention the scorecard"
fi

echo "  ┄"
echo "  Passed: $PASS  Failed: $FAIL"
[ "$FAIL" -eq 0 ]
