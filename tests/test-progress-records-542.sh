#!/usr/bin/env bash
# test-progress-records-542.sh — durable progress records so a killed resolver
# or reviewer session can resume (issue #542).
#
# shared/scripts/gi-progress.py keeps one record per skill + number under the git
# common dir. A record is a hint, never an authority: it saves repeated work and
# never satisfies a safety gate. This file pins:
#
#   S1   script hygiene: 0755, --help, stdlib-only, the exit-code contract;
#   S2   the store: common dir, shared by worktrees, modes 0700/0600;
#   S3   the binding verdict against live git, and the read statuses;
#   S4   closed keys, transitions and monotone counters (exit 3, nothing written);
#   S5   clear, list, usage and degrade exits; injection-shaped text stays data;
#   S6   the prose contract in the built skills, and the ADR amendment.
#
# The sensitive-change gate's test obligations are named after their probe ids
# (p4 … p16), so `grep -n 'p7-' tests/test-progress-records-542.sh` finds the
# case that discharges p7. p17 … p21 pin review findings the same way,
# p760, p765, p766 and p767 the reviewer's in-loop fix state, p763 the
# resolver's, p769 the shared rule that closes an in-loop fix, p771 a
# resolver row whose text is longer than the record keeps, and p772 a restored
# finding the resume recheck does not find.
#
# Usage: bash tests/test-progress-records-542.sh
# Returns: exit 0 if all checks pass, exit 1 on failure.

# No `set -e`: assertions report and continue.
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SCRIPT="$REPO_ROOT/src/shared/scripts/gi-progress.py"
SKILLS="$REPO_ROOT/skills"
RS="$SKILLS/issue-resolver"
RV="$SKILLS/issue-pr-review"
AP="$SKILLS/auto-pilot"
ADR="$REPO_ROOT/docs/decisions/context-threshold-durable-handoff.md"
WORKFLOW="$REPO_ROOT/.github/workflows/dist-check.yml"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# A lane environment leaking in from the caller would change every binding.
unset IDD_CALLER_WORKTREE IDD_LANE_ID IDD_EVENT_ID IDD_BASE_SHA IDD_WORKTREE_PATH \
      IDD_RESUME_LANE GIT_DIR GIT_WORK_TREE

PASS=0
FAIL=0
pass() { echo "  ✓ $1"; PASS=$((PASS + 1)); }
fail() { echo "  ✗ $1"; FAIL=$((FAIL + 1)); }
check() { if [ "$2" = "0" ]; then pass "$1"; else fail "$1"; fi; }

# shellcheck source=lib/anchors.bash
. "$REPO_ROOT/tests/lib/anchors.bash"

echo "◆ Durable progress records (#542)"
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"

# new_repo DIR [BRANCH] — a repository with one commit, on BRANCH when given.
new_repo() {
  git init -q -b main "$1"
  git -C "$1" -c user.email=t@example.invalid -c user.name=t -c commit.gpgsign=false \
    commit -q --allow-empty -m one
  [ -z "${2:-}" ] || git -C "$1" checkout -q -b "$2"
}
commit_in() {  # commit_in DIR MESSAGE — an empty commit
  git -C "$1" -c user.email=t@example.invalid -c user.name=t -c commit.gpgsign=false \
    commit -q --allow-empty -m "$2"
}
# gp DIR ARGS... — run the script from DIR, stdin passed through; sets RC/OUT.
gp() {
  local dir="$1"; shift
  RC=0
  OUT="$(cd "$dir" && python3 "$SCRIPT" "$@" 2>"$TMP/err")" || RC=$?
}
# put DIR MODE SKILL N JSON — --start/--write with a patch on stdin.
put() {
  local dir="$1" mode="$2" skill="$3" n="$4" patch="$5"
  RC=0
  OUT="$(cd "$dir" && printf '%s' "$patch" | python3 "$SCRIPT" "--$mode" --skill "$skill" --number "$n" 2>"$TMP/err")" || RC=$?
}
# js EXPR — evaluate a Python expression over the JSON in $OUT (bound to d).
js() { printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(eval(sys.argv[1]))' "$1" 2>/dev/null; }

# ─── S1: hygiene ─────────────────────────────────────────────────────────────
[ -x "$SCRIPT" ]; check "S1a gi-progress.py exists and is executable" "$?"
python3 "$SCRIPT" --help >/dev/null 2>&1; check "S1b --help exits 0" "$?"
BAD_IMPORTS="$(python3 - "$SCRIPT" <<'PY'
import ast, sys
tree = ast.parse(open(sys.argv[1], encoding="utf-8").read())
mods = set()
for node in ast.walk(tree):
    if isinstance(node, ast.Import):
        mods |= {a.name.split(".")[0] for a in node.names}
    elif isinstance(node, ast.ImportFrom) and node.module:
        mods.add(node.module.split(".")[0])
print(" ".join(sorted(m for m in mods if m not in sys.stdlib_module_names)))
PY
)"
[ -z "$BAD_IMPORTS" ]; check "S1c stdlib-only imports${BAD_IMPORTS:+ (found: $BAD_IMPORTS)}" "$?"
DOC="$(python3 -c 'import ast,sys; print(ast.get_docstring(ast.parse(open(sys.argv[1]).read())))' "$SCRIPT")"
printf '%s' "$DOC" | grep -qF 'never exits 1' \
  && printf '%s' "$DOC" | grep -qF 'A record is a hint, never an authority' \
  && printf '%s' "$DOC" | grep -qF 'Authored at src/shared/scripts/gi-progress.py' \
  && pass "S1d the docstring states the exit contract, the hint rule and the source path" \
  || fail "S1d docstring contract incomplete"

# ─── S2: the store ───────────────────────────────────────────────────────────
R="$TMP/store"; new_repo "$R" feat/7-store
put "$R" start issue-resolver 7 '{"step": 0, "base": "main"}'
COMMON="$(cd "$R" && python3 -c 'import os,subprocess; print(os.path.realpath(subprocess.check_output(["git","rev-parse","--git-common-dir"],text=True).strip()))')"
WANT="$COMMON/idd/progress/issue-resolver-7.json"
[ "$RC" = 0 ] && [ "$(js 'd["path"]')" = "$WANT" ] && [ -f "$WANT" ]
check "S2a --start writes <git common dir>/idd/progress/issue-resolver-7.json (rc=$RC)" "$?"
DMODE="$(python3 -c 'import os,sys; print(oct(os.stat(sys.argv[1]).st_mode & 0o777))' "$COMMON/idd/progress")"
FMODE="$(python3 -c 'import os,sys; print(oct(os.stat(sys.argv[1]).st_mode & 0o777))' "$WANT")"
[ "$DMODE" = "0o700" ] && [ "$FMODE" = "0o600" ]; check "S2b store dir 0700, record 0600 (got $DMODE/$FMODE)" "$?"
git -C "$R" worktree add -q "$TMP/store-wt" -b feat/8-wt 2>/dev/null
put "$TMP/store-wt" start issue-resolver 8 '{}'
[ "$RC" = 0 ] && [ "$(js 'd["path"]')" = "$COMMON/idd/progress/issue-resolver-8.json" ]
check "S2c a linked worktree writes into the same common-dir store" "$?"

# ─── p5b: a lane path given through an `ln -s` parent still binds ────────────
# The record is written with the physical spelling of the lane path and read
# back with a spelling through a symlinked parent. Only a script that realpaths
# IDD_WORKTREE_PATH on both sides sees the same lane.
mkdir -p "$TMP/real"; ln -s "$TMP/real" "$TMP/link"
L="$TMP/real/lane-repo"; new_repo "$L"
git -C "$L" worktree add -q "$TMP/real/lane-wt" -b feat/9-lane 2>/dev/null
BASE_SHA="$(git -C "$L" rev-parse HEAD)"
PHYS_WT="$(cd "$TMP/real/lane-wt" && pwd -P)"
lane_env() { IDD_CALLER_WORKTREE=1 IDD_LANE_ID=run-1:9 IDD_EVENT_ID=run-1:9 IDD_BASE_SHA="$BASE_SHA" IDD_WORKTREE_PATH="$1" "${@:2}"; }
RC=0; OUT="$(cd "$PHYS_WT" && printf '{"step": 0}' | lane_env "$PHYS_WT" python3 "$SCRIPT" --start --skill issue-resolver --number 9 2>"$TMP/err")" || RC=$?
[ "$RC" = 0 ]; st=$?; check "p5b-lane-symlink: a lane record is written under IDD_CALLER_WORKTREE=1 (rc=$RC $(cat "$TMP/err"))" "$st"
RC=0; OUT="$(cd "$TMP/link/lane-wt" && lane_env "$TMP/link/lane-wt" python3 "$SCRIPT" --read --skill issue-resolver --number 9 2>"$TMP/err")" || RC=$?
[ "$RC" = 0 ] && [ "$(js 'd["binding"]["lane_match"]')" = "True" ] \
  && [ "$(js 'd["binding"]["workspace"]')" = "here" ] && [ "$(js 'd["binding"]["verdict"]')" = "bound" ]
st=$?  # captured before the label's command substitution resets it
check "p5b-lane-symlink: IDD_WORKTREE_PATH through an ln -s parent yields lane_match, here, bound (got $(js 'd["binding"]'))" "$st"
RC=0; OUT="$(cd "$TMP/link/lane-wt" && IDD_CALLER_WORKTREE=1 IDD_LANE_ID=run-2:9 IDD_EVENT_ID=run-1:9 IDD_BASE_SHA="$BASE_SHA" \
  IDD_WORKTREE_PATH="$TMP/link/lane-wt" python3 "$SCRIPT" --read --skill issue-resolver --number 9 2>"$TMP/err")" || RC=$?
[ "$(js 'd["binding"]["lane_match"]')" = "False" ] && [ "$(js 'd["binding"]["verdict"]')" = "stale" ]
check "p5b-lane-symlink: control — another lane id is lane_match false, stale" "$?"
# The same symlinked parent for the workspace verdicts (B6): `here` from the
# worktree, `elsewhere` from the main checkout, both reached through the link.
RC=0; OUT="$(cd "$TMP/link/lane-wt" && printf '{"step": 0}' | python3 "$SCRIPT" --start --skill issue-resolver --number 10 2>"$TMP/err")" || RC=$?
gp "$TMP/link/lane-wt" --read --skill issue-resolver --number 10
[ "$(js 'd["binding"]["workspace"]')" = "here" ]; check "p5b-lane-symlink: here from the worktree through the link" "$?"
gp "$TMP/link/lane-repo" --read --skill issue-resolver --number 10
[ "$(js 'd["binding"]["workspace"]')" = "elsewhere" ] && [ "$(js 'd["binding"]["worktree_path"]')" = "$PHYS_WT" ]
check "p5b-lane-symlink: elsewhere from the main checkout, reported as the physical path" "$?"

# ─── p10: workspace verdicts for an in-place run that switched away ──────────
W="$TMP/ws"; new_repo "$W" feat/11-ws
printf 'x\n' > "$W/tracked.txt"
git -C "$W" add tracked.txt && commit_in "$W" tracked
put "$W" start issue-resolver 11 '{"step": 3}'
git -C "$W" checkout -q main
gp "$W" --read --skill issue-resolver --number 11
[ "$(js 'd["binding"]["workspace"]')" = "branch_only" ] && [ "$(js 'd["binding"]["dirty"]')" = "False" ] \
  && [ "$(js 'd["binding"]["verdict"]')" = "bound" ]
st=$?  # captured before the label's command substitution resets it
check "p10-workspace-verdicts: S2 in place, switched to main, clean → branch_only, resumable (got $(js 'd["binding"]'))" "$st"
printf 'dirty\n' > "$W/untracked-host.txt"
gp "$W" --read --skill issue-resolver --number 11
[ "$(js 'd["binding"]["workspace"]')" = "branch_only" ] && [ "$(js 'd["binding"]["dirty"]')" = "True" ] \
  && [ "$(js 'd["binding"]["verdict"]')" = "stale" ] && [ "$(js '"dirty" in d["binding"]["reasons"]')" = "True" ]
check "p10-workspace-verdicts: S3 branch switched, dirty host → branch_only + dirty → stale" "$?"
rm -f "$W/untracked-host.txt"
git -C "$W" branch -q -D feat/11-ws
gp "$W" --read --skill issue-resolver --number 11
[ "$RC" = 0 ] && [ "$(js 'd["binding"]["workspace"]')" = "missing" ] && [ "$(js 'd["binding"]["verdict"]')" = "stale" ]
check "p10-workspace-verdicts: a deleted branch is missing → stale (rc=$RC)" "$?"

# ─── p14: machine-local .idd/ and legacy .gitissue/ never make it dirty ─────
D="$TMP/dirty"; new_repo "$D" feat/12-dirty
printf 'a\n' > "$D/tracked.txt"; mkdir -p "$D/.idd"; printf '{}\n' > "$D/.idd/config-note.json"
git -C "$D" add tracked.txt .idd/config-note.json && commit_in "$D" tracked
put "$D" start issue-resolver 12 '{"step": 1}'
mkdir -p "$D/.idd/cache" "$D/.gitissue"
printf 'lock\n' > "$D/.idd/run.lock"; printf '{}\n' > "$D/.idd/run-state.json"
printf 'x\n' > "$D/.idd/cache/x"; printf 'lock\n' > "$D/.gitissue/run.lock"
gp "$D" --read --skill issue-resolver --number 12
[ ! -e "$D/.gitignore" ] && [ "$(js 'd["binding"]["dirty"]')" = "False" ] && [ "$(js 'd["binding"]["verdict"]')" = "bound" ]
check "p14-idd-untracked-ignored: untracked .idd/ and .gitissue/ entries leave dirty false (no .gitignore)" "$?"
printf 'b\n' > "$D/tracked.txt"
gp "$D" --read --skill issue-resolver --number 12
[ "$(js 'd["binding"]["dirty"]')" = "True" ] && [ "$(js 'd["binding"]["verdict"]')" = "stale" ]
check "p14-idd-untracked-ignored: a tracked edit is dirty (stale at step 1)" "$?"
git -C "$D" checkout -q -- tracked.txt; printf '{"x": 1}\n' > "$D/.idd/config-note.json"
gp "$D" --read --skill issue-resolver --number 12
[ "$(js 'd["binding"]["dirty"]')" = "True" ]
check "p14-idd-untracked-ignored: a tracked file under .idd/ still counts as dirty" "$?"

# ─── S3: binding against live git, and the read statuses ─────────────────────
B="$TMP/bind"; new_repo "$B" feat/13-bind
put "$B" start issue-resolver 13 '{"step": 1}'
commit_in "$B" ahead
gp "$B" --read --skill issue-resolver --number 13
[ "$(js 'd["binding"]["head_relation"]')" = "descendant" ] && [ "$(js 'd["binding"]["verdict"]')" = "stale" ] \
  && [ "$(js '"moved" in d["binding"]["reasons"]')" = "True" ]
check "S3a a descendant HEAD at a step that does not commit (1) is stale" "$?"
put "$B" start issue-resolver 13 '{"step": 3}'
commit_in "$B" ahead-again
gp "$B" --read --skill issue-resolver --number 13
[ "$(js 'd["binding"]["head_relation"]')" = "descendant" ] && [ "$(js 'd["binding"]["verdict"]')" = "bound" ]
check "S3b a descendant HEAD while Step 3 was in flight is bound" "$?"
git -C "$B" checkout -q --orphan unrelated && commit_in "$B" orphan && git -C "$B" branch -q -f feat/13-bind HEAD \
  && git -C "$B" checkout -q feat/13-bind
gp "$B" --read --skill issue-resolver --number 13
[ "$(js 'd["binding"]["head_relation"]')" = "other" ] && [ "$(js 'd["binding"]["verdict"]')" = "stale" ]
check "S3c an unrelated HEAD is other → stale" "$?"
put "$B" start issue-resolver 13 '{"step": 2}'
REC="$(js 'd["path"]')"
python3 - "$REC" <<'PY'
import json, sys
p = sys.argv[1]; r = json.load(open(p)); r["executor"]["host"] = "elsewhere.invalid"; json.dump(r, open(p, "w"))
PY
gp "$B" --read --skill issue-resolver --number 13
[ "$RC" = 0 ] && [ "$(js 'd["binding"]["executor_match"]')" = "False" ] && [ "$(js 'd["binding"]["verdict"]')" = "stale" ]
check "S3d a record written on another host is stale" "$?"
python3 - "$REC" <<'PY'
import json, sys
p = sys.argv[1]; r = json.load(open(p)); r["updated_at"] = "2001-01-01T00:00:00Z"; json.dump(r, open(p, "w"))
PY
gp "$B" --read --skill issue-resolver --number 13
[ "$RC" = 0 ] && [ "$(js 'd["status"]')" = "expired" ] && [ "$(js 'd["record"]')" = "None" ]
check "S3e a record not written for seven days is expired, with no record" "$?"
printf 'not json' > "$REC"
gp "$B" --read --skill issue-resolver --number 13
[ "$RC" = 0 ] && [ "$(js 'd["status"]')" = "corrupt" ]; check "S3f garbage is corrupt, exit 0" "$?"
rm -f "$REC"; ln -s /etc/hosts "$REC"
gp "$B" --read --skill issue-resolver --number 13
[ "$RC" = 0 ] && [ "$(js 'd["status"]')" = "corrupt" ]; check "S3g a symlinked record is corrupt, never followed" "$?"
rm -f "$REC"
gp "$B" --read --skill issue-resolver --number 13
[ "$RC" = 0 ] && [ "$(js 'd["status"]')" = "absent" ] && [ "$(js 'd["binding"]')" = "None" ]
check "S3h no record is absent, exit 0" "$?"
put "$B" start issue-resolver 13 '{"step": 2, "plan": {"overall_risk": "High"}}'
python3 - "$(js 'd["path"]')" <<'PY'
import json, sys
p = sys.argv[1]; r = json.load(open(p)); r["qa_handoff"] = "trusted"; json.dump(r, open(p, "w"))
PY
gp "$B" --read --skill issue-resolver --number 13
[ "$(js 'd["status"]')" = "corrupt" ]; check "S3i a hand-added forbidden key makes the record corrupt" "$?"

# ─── p6: every forbidden key is refused, and nothing is written ──────────────
FORBIDDEN="$(python3 -c 'import json,runpy,sys; print(" ".join(sorted(runpy.run_path(sys.argv[1])["FORBIDDEN_KEYS"])))' "$SCRIPT")"
MISSING_FLOOR=""
for key in tests_state tests qa_handoff review receipt marker qa_clean verdict ci_sha verified_head \
           head branch toplevel executor lane completed; do
  case " $FORBIDDEN " in *" $key "*) ;; *) MISSING_FLOOR="$MISSING_FLOOR $key" ;; esac
done
[ -n "$FORBIDDEN" ] && [ -z "$MISSING_FLOOR" ]
check "p6-forbidden-keys: FORBIDDEN_KEYS holds the 16-key floor${MISSING_FLOOR:+ (missing:$MISSING_FLOOR)}" "$?"
F="$TMP/forbid"; new_repo "$F" feat/14-forbid
ACCEPTED=""
for key in $FORBIDDEN; do
  put "$F" start issue-resolver 14 "{\"$key\": \"x\"}"
  [ "$RC" = 3 ] && [ ! -e "$F/.git/idd/progress/issue-resolver-14.json" ] || ACCEPTED="$ACCEPTED start:$key(rc=$RC)"
done
put "$F" start issue-resolver 15 '{"step": 0}'
BEFORE="$(cat "$F/.git/idd/progress/issue-resolver-15.json")"
for key in $FORBIDDEN; do
  put "$F" write issue-resolver 15 "{\"$key\": \"x\"}"
  [ "$RC" = 3 ] && [ "$(cat "$F/.git/idd/progress/issue-resolver-15.json")" = "$BEFORE" ] || ACCEPTED="$ACCEPTED write:$key(rc=$RC)"
  put "$F" start issue-pr-review 15 "{\"$key\": \"x\"}"
  [ "$RC" = 3 ] && [ ! -e "$F/.git/idd/progress/issue-pr-review-15.json" ] || ACCEPTED="$ACCEPTED reviewer:$key(rc=$RC)"
done
[ -z "$ACCEPTED" ]
st=$?  # captured before the label's command substitution resets it
check "p6-forbidden-keys: each of $(printf '%s' "$FORBIDDEN" | wc -w | tr -d ' ') keys exits 3 and writes nothing${ACCEPTED:+ —$ACCEPTED}" "$st"
put "$F" write issue-resolver 15 '{"qa": {"cycle": 1, "tests_state": "3@x"}}'
[ "$RC" = 3 ] && [ "$(cat "$F/.git/idd/progress/issue-resolver-15.json")" = "$BEFORE" ]
check "p6-forbidden-keys: a forbidden key nested in qa is refused too" "$?"

# ─── S4: closed keys, transitions, counters ──────────────────────────────────
refused() {  # refused LABEL SKILL N PATCH — exit 3 and a byte-identical record
  local before; before="$(cat "$F/.git/idd/progress/$2-$3.json" 2>/dev/null)"
  put "$F" write "$2" "$3" "$4"
  [ "$RC" = 3 ] && [ "$(cat "$F/.git/idd/progress/$2-$3.json" 2>/dev/null)" = "$before" ]
  check "S4 $1 → exit 3, nothing written (rc=$RC)" "$?"
}
put "$F" write issue-resolver 15 '{"step": 1, "profile": "full"}'
refused "an unknown key" issue-resolver 15 '{"step_name": "x"}'
refused "a reviewer key on a resolver record" issue-resolver 15 '{"findings": {"open": []}}'
refused "an illegal forward jump (1 → 3)" issue-resolver 15 '{"step": 3}'
refused "profile full → light" issue-resolver 15 '{"profile": "light"}'
refused "a branch with shell metacharacters" issue-resolver 15 '{"effect": {"kind": "pr_create", "state": "intent", "key": {"branch": "feat/1-$(touch x)"}}}'
# The refusal must come from the branch-name screen, not from treating
# key.branch as a forbidden key — otherwise the case passes for the wrong reason.
grep -q 'effect.key.branch is not a branch name' "$TMP/err"
check "S4 the metacharacter branch is refused by the branch-name screen" "$?"
refused "an unknown effect kind" issue-resolver 15 '{"effect": {"kind": "label", "state": "intent", "key": {}}}'
refused "a malformed SHA" issue-resolver 15 '{"effect": {"kind": "push", "state": "intent", "key": {"sha": "abc"}}}'
# The claim label effect (#648): its key carries the label and the direction.
refused "a label_edit label with shell metacharacters" issue-resolver 15 '{"effect": {"kind": "label_edit", "state": "intent", "key": {"label": "agent:working;id", "op": "add"}}}'
refused "a label_edit op other than add/remove" issue-resolver 15 '{"effect": {"kind": "label_edit", "state": "intent", "key": {"label": "agent:working", "op": "toggle"}}}'
refused "a label_edit on a reviewer record" issue-pr-review 15 '{"effect": {"kind": "label_edit", "state": "intent", "key": {"label": "agent:working", "op": "add"}}}'
put "$F" write issue-resolver 15 '{"effect": {"kind": "label_edit", "state": "intent", "key": {"label": "agent:working", "op": "add"}}}'
[ "$RC" = 0 ]; check "S4 a resolver label_edit intent {label, op: add} is accepted (rc=$RC)" "$?"
refused "resume that is not a boolean" issue-resolver 15 '{"resume": "yes"}'
BIG="$(python3 -c 'import json; print(json.dumps({"research": {"blob": "x" * 70000}}))')"
refused "research over 64 KiB" issue-resolver 15 "$BIG"
refused "a non-object patch" issue-resolver 15 '[1, 2]'
put "$F" start issue-resolver 16 '{"resume": true}'
[ "$RC" = 3 ]; check "S4 resume on --start → exit 3" "$?"

# ─── discoveries: resolver-only durable disposition rows ─────────────────────
DI="$TMP/discoveries"; new_repo "$DI" feat/45-discoveries
DISC='{"step": 4, "discoveries": [{"kind": "note", "title": "Track the flaky parser test", "location": "tests/test_parser.py:9", "observation": "passes only on retry", "reason": "covers no criterion", "file": true, "cycle": 2, "confidence": null}]}'
put "$DI" start issue-resolver 45 "$DISC"; RC1=$RC
gp "$DI" --read --skill issue-resolver --number 45
[ "$RC1" = 0 ] && [ "$RC" = 0 ] && [ "$(js 'd["record"]["discoveries"][0]["kind"]')" = "note" ] \
  && [ "$(js 'd["record"]["discoveries"][0]["title"]')" = "Track the flaky parser test" ] \
  && [ "$(js 'd["record"]["discoveries"][0]["location"]')" = "tests/test_parser.py:9" ] \
  && [ "$(js 'd["record"]["discoveries"][0]["observation"]')" = "passes only on retry" ] \
  && [ "$(js 'd["record"]["discoveries"][0]["reason"]')" = "covers no criterion" ] \
  && [ "$(js 'd["record"]["discoveries"][0]["file"]')" = "True" ] \
  && [ "$(js 'd["record"]["discoveries"][0]["cycle"]')" = "2" ]
st=$?
check "S4 discoveries round-trip with scalar kind/title/location/observation/reason fields (rc=$RC1)" "$st"
DREC="$DI/.git/idd/progress/issue-resolver-45.json"
BEFORE="$(cat "$DREC")"
LONG="$(python3 -c 'print("x" * 501)')"
for label_patch in \
  'oversized-row|{"discoveries": [{"kind": "note", "observation": "'"$LONG"'"}]}' \
  'forbidden-field|{"discoveries": [{"kind": "note", "verdict": "clean"}]}' \
  'non-scalar-field|{"discoveries": [{"kind": "note", "observation": {"text": "x"}}]}'; do
  patch="${label_patch#*|}"
  put "$DI" write issue-resolver 45 "$patch"
  [ "$RC" = 3 ] && [ "$(cat "$DREC")" = "$BEFORE" ]
  check "S4 discoveries ${label_patch%%|*} exits 3 and writes nothing (rc=$RC)" "$?"
done
ROWS="$(python3 -c 'import json; print(json.dumps({"discoveries": [{"kind":"note"} for _ in range(51)]}))')"
put "$DI" write issue-resolver 45 "$ROWS"
[ "$RC" = 3 ] && [ "$(cat "$DREC")" = "$BEFORE" ]
check "S4 more than 50 discoveries exits 3 and writes nothing (rc=$RC)" "$?"
put "$DI" start issue-pr-review 45 "$DISC"
[ "$RC" = 3 ] && [ ! -e "$DI/.git/idd/progress/issue-pr-review-45.json" ]
check "S4 discoveries on a reviewer record is resolver-only and refused (rc=$RC)" "$?"
# A finding a filing limit held back (issue #784) is a row like any other: its
# status and reason survive the write, so a resumed run reports it again.
put "$DI" write issue-resolver 45 '{"discoveries": [{"kind": "pre-existing", "title": "Reject a negative page size", "location": "src/pager.py:12", "status": "deferred", "reason": "generation"}]}'
RC1=$RC
gp "$DI" --read --skill issue-resolver --number 45
[ "$RC1" = 0 ] && [ "$RC" = 0 ] && [ "$(js '[(r["status"], r["reason"], r["location"]) for r in d["record"]["discoveries"]]')" = "[('deferred', 'generation', 'src/pager.py:12')]" ]
check "S4 a deferred discoveries row keeps its status, reason and location (rc=$RC1)" "$?"

# ─── p7: the resume re-walk is legal end to end; counters only grow ──────────
K="$TMP/rewalk"; new_repo "$K" feat/17-rewalk
walk() {  # walk SKILL N PATCH... — every write must exit 0
  local skill="$1" n="$2" bad=""; shift 2
  for p in "$@"; do put "$K" write "$skill" "$n" "$p"; [ "$RC" = 0 ] || bad="$bad $p(rc=$RC $(cat "$TMP/err"))"; done
  printf '%s' "$bad"
}
put "$K" start issue-resolver 17 '{"step": 0}'
BAD="$(walk issue-resolver 17 '{"step": 1}' '{"step": 2}' '{"step": 3}')"
BAD="$BAD$(walk issue-resolver 17 '{"resume": true}' '{"step": 1}' '{"step": 3}' '{"step": 4}' '{"step": 5}' '{"step": "closing", "outcome": "success"}')"
[ -z "$BAD" ]; check "p7-rewalk-kill-twice: resolver resumed at step 3 writes exit 0 end to end${BAD:+ —$BAD}" "$?"
put "$K" start issue-resolver 18 '{"step": 0}'
BAD="$(walk issue-resolver 18 '{"step": 1}' '{"step": 2}' '{"step": 3}' '{"step": 4, "qa": {"cycle": 1}}')"
BAD="$BAD$(walk issue-resolver 18 '{"resume": true}' '{"step": 1}' '{"step": 2}' '{"step": 3}' '{"step": 4, "qa": {"cycle": 2}}' '{"step": 5}' '{"step": "closing"}')"
[ -z "$BAD" ]; check "p7-rewalk-kill-twice: resolver resumed at step 4 writes exit 0 end to end${BAD:+ —$BAD}" "$?"
put "$K" start issue-pr-review 19 '{"step": 1}'
BAD="$(walk issue-pr-review 19 '{"step": 2}' '{"step": 3, "cycle": 1}' '{"step": 4}' '{"step": 5}')"
BAD="$BAD$(walk issue-pr-review 19 '{"resume": true}' '{"step": 1}' '{"step": 3, "cycle": 2}' '{"step": 4}' '{"step": 5}' '{"step": 6}' '{"step": 3, "cycle": 3}' '{"step": 4}' '{"step": 5}' '{"step": 6}' '{"step": 7}' '{"step": "closing", "outcome": "PASS"}')"
[ -z "$BAD" ]; check "p7-rewalk-kill-twice: reviewer resumed at step 5 (with a 6 → 3 loop) writes exit 0 end to end${BAD:+ —$BAD}" "$?"
put "$K" start issue-pr-review 20 '{"step": 1}'
BAD="$(walk issue-pr-review 20 '{"step": 2}' '{"step": 3, "cycle": 1}' '{"step": 4}' '{"step": 5}' '{"step": 6}' '{"step": 7}')"
BAD="$BAD$(walk issue-pr-review 20 '{"resume": true}' '{"step": 1}' '{"step": 3, "cycle": 2}' '{"step": 4}' '{"step": 5}' '{"step": 7}' '{"step": "closing", "outcome": "MERGED"}')"
[ -z "$BAD" ]; check "p7-rewalk-kill-twice: reviewer resumed at step 7 writes exit 0 end to end${BAD:+ —$BAD}" "$?"
# Kill twice: each resumed session keeps growing the cycle and the ledger.
E1='{"kind": "failure", "cycle": 1, "premise_id": "p1", "premise": "cache key"}'
E2='{"kind": "failure", "cycle": 2, "premise_id": "p1", "premise": "cache key again"}'
put "$K" start issue-resolver 21 '{"step": 0}'
BAD="$(walk issue-resolver 21 '{"step": 1}' '{"step": 2}' '{"step": 3}' '{"step": 4, "qa": {"cycle": 1}}' "{\"qa\": {\"cycle\": 2, \"premise_ledger\": [$E1]}}")"
BAD="$BAD$(walk issue-resolver 21 '{"resume": true}' '{"step": 1}' '{"step": 2}' '{"step": 3}' '{"step": 4}' "{\"qa\": {\"cycle\": 3, \"premise_ledger\": [$E1, $E2]}}")"
BAD="$BAD$(walk issue-resolver 21 '{"resume": true}' '{"step": 1}')"
gp "$K" --read --skill issue-resolver --number 21
[ -z "$BAD" ] && [ "$(js 'd["record"]["qa"]["cycle"]')" = 3 ] && [ "$(js 'len(d["record"]["qa"]["premise_ledger"])')" = 2 ] \
  && [ "$(js 'd["record"]["step"]')" = 4 ] && [ "$(js 'd["record"]["resumed"]')" = 2 ]
check "p7-rewalk-kill-twice: after two kills --read shows cycle 3, a ledger of 2, high-water step 4, resumed 2${BAD:+ —$BAD}" "$?"
BEFORE="$(cat "$K/.git/idd/progress/issue-resolver-21.json")"
put "$K" write issue-resolver 21 '{"qa": {"cycle": 2}}'
RC1=$RC
put "$K" write issue-resolver 21 "{\"qa\": {\"premise_ledger\": [$E2]}}"
[ "$RC1" = 3 ] && [ "$RC" = 3 ] && [ "$(cat "$K/.git/idd/progress/issue-resolver-21.json")" = "$BEFORE" ]
check "p7-rewalk-kill-twice: lowering the cycle or shrinking the ledger exits 3 and writes nothing" "$?"
put "$K" write issue-pr-review 19 '{"cycle": 1}'
[ "$RC" = 3 ]; check "p7-rewalk-kill-twice: the reviewer cycle cannot decrease either" "$?"
# Kill twice with a dirty tree: the moved/dirty rule reads the high-water mark
# `step`, so the re-walk write a resumed session makes (which lowers `current`)
# cannot turn the second resume stale.
KD="$TMP/rewalk-dirty"; new_repo "$KD" feat/25-dirty
BAD=""
put "$KD" start issue-resolver 25 '{"step": 0}'
for p in '{"step": 1}' '{"step": 2}' '{"step": 3}'; do
  put "$KD" write issue-resolver 25 "$p"; [ "$RC" = 0 ] || BAD="$BAD $p(rc=$RC)"
done
printf 'half-done edit\n' > "$KD/uncommitted.txt"
gp "$KD" --read --skill issue-resolver --number 25
FIRST="$(js 'd["binding"]["verdict"]')"
for p in '{"resume": true}' '{"step": 1}'; do
  put "$KD" write issue-resolver 25 "$p"; [ "$RC" = 0 ] || BAD="$BAD $p(rc=$RC)"
done
gp "$KD" --read --skill issue-resolver --number 25
[ -z "$BAD" ] && [ "$FIRST" = "bound" ] && [ "$(js 'd["record"]["step"]')" = 3 ] \
  && [ "$(js 'd["record"]["current"]')" = 1 ] && [ "$(js 'd["binding"]["dirty"]')" = "True" ] \
  && [ "$(js 'd["binding"]["verdict"]')" = "bound" ]
st=$?  # captured before the label's command substitution resets it
check "p7-rewalk-kill-twice: dirty at step 3, then resume:true and a step-1 re-walk write, killed again → still bound on the high-water mark (first $FIRST, got $(js 'd["binding"]')${BAD:+ —$BAD})" "$st"

# ─── p16: a premise revision is never recorded, so never restored ────────────
# A revision lifts the premise-reset block. Restored from a dead session it would
# lift the block with no diagnostics rerun in this one (AC3), so the ledger holds
# failures only: every write refuses a revision, and one planted on disk makes
# the record corrupt.
V="$TMP/revision"; new_repo "$V" feat/26-rev
VREC="$V/.git/idd/progress/issue-resolver-26.json"
F1='{"kind": "failure", "cycle": 1, "premise_id": "p1", "premise": "cache key"}'
F2='{"kind": "failure", "cycle": 2, "premise_id": "p1", "premise": "cache key again"}'
REV='{"kind": "revision", "resets": "p1", "after_cycle": 2, "premise_id": "p2", "premise": "stale index", "supports": "the rerun shows it", "diagnostics": [{"command": "make test", "recorded": {"exit": 1, "excerpt": "stale index"}, "rerun": {"exit": 1, "output": "stale index"}}]}'
put "$V" start issue-resolver 26 "{\"step\": 0, \"qa\": {\"premise_ledger\": [$REV]}}"
[ "$RC" = 3 ] && [ ! -e "$VREC" ]
check "p16-premise-revisions-never-restored: --start with a revision exits 3 and writes nothing (rc=$RC)" "$?"
put "$V" start issue-resolver 26 '{"step": 0}'
put "$V" write issue-resolver 26 "{\"qa\": {\"cycle\": 2, \"premise_ledger\": [$F1, $F2]}}"
[ "$RC" = 0 ]; check "p16-premise-revisions-never-restored: control — a failures-only ledger is written (rc=$RC)" "$?"
BEFORE="$(cat "$VREC")"
put "$V" write issue-resolver 26 "{\"qa\": {\"cycle\": 3, \"premise_ledger\": [$F1, $F2, $REV]}}"
[ "$RC" = 3 ] && [ "$(cat "$VREC")" = "$BEFORE" ]
check "p16-premise-revisions-never-restored: --write appending a revision exits 3, the record byte-identical (rc=$RC)" "$?"
python3 - "$VREC" "$REV" <<'PY'
import json, sys
p = sys.argv[1]; r = json.load(open(p)); r["qa"]["premise_ledger"].append(json.loads(sys.argv[2])); json.dump(r, open(p, "w"))
PY
gp "$V" --read --skill issue-resolver --number 26
[ "$RC" = 0 ] && [ "$(js 'd["status"]')" = "corrupt" ] && [ "$(js 'd["record"]')" = "None" ]
st=$?  # captured before the label's command substitution resets it
check "p16-premise-revisions-never-restored: a revision planted in a stored record reads corrupt, so nothing restores it (got $(js 'd["status"]'))" "$st"

# ─── p17: the research pin holds the issue as the session left it ───────────
# 0c's --start carries 0a's pre-0d updatedAt, and 0d's backup comment and body
# edit bump it. research_pin is measured from the merged record on the write that
# carries `research`, so issue_updated_at re-sent in that same patch is pinned.
Q="$TMP/pin"; new_repo "$Q" feat/27-pin
put "$Q" start issue-resolver 27 '{"step": 0, "issue_updated_at": "2026-10-01T00:00:00Z"}'
put "$Q" write issue-resolver 27 '{"step": 1}'
put "$Q" write issue-resolver 27 '{"step": 2, "research": {"summary": "x"}}'
gp "$Q" --read --skill issue-resolver --number 27
PIN0="$(js 'd["record"]["research_pin"]["issue_updated_at"]')"
put "$Q" write issue-resolver 27 '{"step": 2, "research": {"summary": "x"}, "issue_updated_at": "2026-10-01T00:05:00Z"}'
gp "$Q" --read --skill issue-resolver --number 27
[ "$PIN0" = "2026-10-01T00:00:00Z" ] && [ "$RC" = 0 ] \
  && [ "$(js 'd["record"]["research_pin"]["issue_updated_at"]')" = "2026-10-01T00:05:00Z" ]
st=$?  # captured before the label's command substitution resets it
check "p17-research-pin-post-normalize: issue_updated_at sent with research is the pinned value; without it the pre-0d start value is (got $PIN0 → $(js 'd["record"]["research_pin"]["issue_updated_at"]'))" "$st"

# ─── p20: a planted research_pin is screened on read ─────────────────────────
# Step 0j's k = 2 row feeds the pin's base_sha to git, so the read screen admits
# only null or exactly {base_sha: 40 lowercase hex | null, issue_updated_at:
# timestamp | null}. Anything else reads corrupt, and nothing restores it.
PS="$TMP/pin-screen"; new_repo "$PS" feat/29-pin
git -C "$PS" update-ref refs/remotes/origin/main HEAD
PSREC="$PS/.git/idd/progress/issue-resolver-29.json"
put "$PS" start issue-resolver 29 '{"step": 0, "base": "main", "issue_updated_at": "2026-10-01T00:00:00Z"}'
put "$PS" write issue-resolver 29 '{"step": 1}'
put "$PS" write issue-resolver 29 '{"step": 2, "research": {"summary": "x"}}'
gp "$PS" --read --skill issue-resolver --number 29
[ "$RC" = 0 ] && [ "$(js 'd["status"]')" = "ok" ] \
  && [ "$(js 'd["record"]["research_pin"]["base_sha"]')" = "$(git -C "$PS" rev-parse HEAD)" ]
st=$?  # captured before the label's command substitution resets it
check "p20-research-pin-screened: control — a measured pin carrying a full base SHA reads ok (got $(js 'd["status"]'))" "$st"
PSCLEAN="$(cat "$PSREC")"
for variant in sha ts extra shape; do
  printf '%s' "$PSCLEAN" > "$PSREC"
  python3 - "$PSREC" "$variant" <<'PY'
import json, sys
p, v = sys.argv[1], sys.argv[2]; r = json.load(open(p))
if v == "sha":
    r["research_pin"]["base_sha"] = "$(touch PWNED)"
elif v == "ts":
    r["research_pin"]["issue_updated_at"] = "`id`"
elif v == "extra":
    r["research_pin"]["cmd"] = "x"
else:
    r["research_pin"] = "$(touch PWNED)"
json.dump(r, open(p, "w"))
PY
  gp "$PS" --read --skill issue-resolver --number 29
  [ "$RC" = 0 ] && [ "$(js 'd["status"]')" = "corrupt" ] && [ "$(js 'd["record"]')" = "None" ] && [ ! -e "$PS/PWNED" ]
  st=$?  # captured before the label's command substitution resets it
  check "p20-research-pin-screened: a planted research_pin ($variant) reads corrupt, with no record (got $(js 'd["status"]'))" "$st"
done

# ─── p8: --list on an absent store; numbers are integers ─────────────────────
LS="$TMP/list"; new_repo "$LS"
gp "$LS" --list
[ "$RC" = 0 ] && [ "$OUT" = '{"records": []}' ] && [ ! -e "$LS/.git/idd" ]
check "p8-list-absent: an absent store prints {\"records\": []}, exit 0, and creates nothing (got '$OUT')" "$?"
put "$LS" start issue-resolver 22 '{}'
put "$LS" start issue-pr-review 87 '{}'
printf 'junk' > "$LS/.git/idd/progress/issue-resolver-x.json"
gp "$LS" --list
[ "$RC" = 0 ] && [ "$(js 'all(type(r["number"]) is int for r in d["records"])')" = "True" ] \
  && [ "$(js 'sorted((r["skill"], r["number"]) for r in d["records"])')" = "[('issue-pr-review', 87), ('issue-resolver', 22)]" ]
check "p8-list-absent: --list rows carry integer numbers and skip names outside the grammar" "$?"

# ─── p15 / p15b: caller_run_id is screened, stored, listed — and restamped ───
C="$TMP/runid"; new_repo "$C" feat/23-runid
put "$C" start issue-resolver 23 '{"caller_run_id": "bad id; rm -rf /"}'
[ "$RC" = 3 ] && [ ! -e "$C/.git/idd/progress/issue-resolver-23.json" ]
check "p15-caller-run-id: a malformed caller_run_id exits 3, nothing written" "$?"
put "$C" start issue-resolver 23 '{"caller_run_id": "20261021T120000Z-4242"}'
gp "$C" --read --skill issue-resolver --number 23
R1="$(js 'd["record"]["caller_run_id"]')"
gp "$C" --list
[ "$R1" = "20261021T120000Z-4242" ] && [ "$(js 'd["records"][0]["caller_run_id"]')" = "20261021T120000Z-4242" ]
check "p15-caller-run-id: caller_run_id round-trips through --read and --list" "$?"
put "$C" write issue-resolver 23 '{"step": 1, "caller_run_id": "20261021T120000Z-9999"}'
[ "$RC" = 3 ]; check "p15-caller-run-id: an ordinary write cannot change the stamp" "$?"
put "$C" write issue-resolver 23 '{"resume": true}'
gp "$C" --list
[ "$(js 'd["records"][0]["caller_run_id"]')" = "None" ]
check "p15b-restamp-on-resume: a resume:true write without caller_run_id nulls the stamp" "$?"
put "$C" write issue-resolver 23 '{"resume": true, "caller_run_id": "20261022T000000Z-7"}'
gp "$C" --list
[ "$(js 'd["records"][0]["caller_run_id"]')" = "20261022T000000Z-7" ]
check "p15b-restamp-on-resume: a resume:true write with caller_run_id takes the new holder's stamp" "$?"

# ─── p584: the plan records its criteria mapping, and a resume can re-check it ─
# Issue #584: plan.criteria_covered and plan.criteria let a resumed run re-run
# the Criteria coverage gate against the live body. Both are optional (an older
# record still loads), malformed values are exit 3, and an option's own
# `number` is plan data — the documented plan.selected.number is recordable.
K="$TMP/plan584"; new_repo "$K" feat/40-plan
READY="$REPO_ROOT/src/shared/scripts/gi-ready.py"
PLAN584='{"step": 2, "plan": {"selected": {"number": 2, "name": "Balanced"}, "rejected": [{"number": 1, "name": "Minimal", "rejection_reason": "x"}], "criteria_covered": ["AC1", "AC2"], "criteria": [{"id": "AC1", "text": "Login works"}, {"id": "AC2", "text": "Logout works"}]}}'
put "$K" start issue-resolver 40 "$PLAN584"; RC1=$RC
gp "$K" --read --skill issue-resolver --number 40
[ "$RC1" = 0 ] && [ "$(js 'd["status"]')" = "ok" ] \
  && [ "$(js 'd["record"]["plan"]["selected"]["number"]')" = "2" ] \
  && [ "$(js 'd["record"]["plan"]["rejected"][0]["number"]')" = "1" ] \
  && [ "$(js '",".join(d["record"]["plan"]["criteria_covered"])')" = "AC1,AC2" ] \
  && [ "$(js 'd["record"]["plan"]["criteria"][1]["text"]')" = "Logout works" ]
check "p584a-plan-criteria: criteria_covered, criteria and plan.selected/rejected[].number are recorded and read back (rc=$RC1)" "$?"
BEFORE="$(cat "$K/.git/idd/progress/issue-resolver-40.json")"
BADP=""
for bad in '{"criteria_covered": ["X1"]}' '{"criteria_covered": "AC1"}' '{"criteria_covered": [1]}' \
           '{"criteria": [{"id": "AC1"}]}' '{"criteria": [{"id": "1", "text": "t"}]}' \
           '{"criteria": [{"id": "AC1", "text": "t", "extra": 1}]}' '{"criteria": {"AC1": "t"}}' \
           '{"selected": {"number": 0}}' '{"selected": {"number": "2"}}' '{"rejected": [{"number": 1.5}]}' '{"criteria_covered": ['"$(python3 -c 'print(",".join(["\"AC1\""] * 101))')"']}'; do
  put "$K" write issue-resolver 40 "{\"step\": 2, \"plan\": $bad}"
  [ "$RC" = 3 ] && [ "$(cat "$K/.git/idd/progress/issue-resolver-40.json")" = "$BEFORE" ] || BADP="$BADP $bad(rc=$RC)"
done
[ -z "$BADP" ]; check "p584b-plan-criteria-malformed: malformed criteria fields exit 3 and write nothing${BADP:+ (accepted:$BADP)}" "$?"
put "$K" start issue-resolver 41 '{"step": 2, "plan": {"selected": {"name": "Old"}, "overall_risk": "Low"}}'; RC1=$RC
gp "$K" --read --skill issue-resolver --number 41
[ "$RC1" = 0 ] && [ "$(js 'd["status"]')" = "ok" ] && [ "$(js '"criteria" in d["record"]["plan"]')" = "False" ]
check "p584c-old-plan-loads: a plan recorded without the criteria fields still loads" "$?"
put "$K" start issue-resolver 42 '{"step": 2, "number": 5}'
[ "$RC" = 3 ]; check "p584d-top-number-forbidden: a top-level number stays forbidden (rc=$RC)" "$?"

# ─── p613: a pr_create intent records its key.branch ─────────────────────────
# effect.key.branch names the PR head the intent creates — effect data, not
# the record's measured `branch` — so step-0j's documented patch is accepted.
put "$K" start issue-resolver 43 '{"step": 0}'
put "$K" write issue-resolver 43 '{"effect": {"kind": "pr_create", "state": "intent", "key": {"branch": "feat/43-pr-create"}}}'; RC1=$RC
gp "$K" --read --skill issue-resolver --number 43
[ "$RC1" = 0 ] && [ "$(js 'd["record"]["effect"]["key"]["branch"]')" = "feat/43-pr-create" ] \
  && [ "$(js 'd["record"]["effect"]["kind"]')" = "pr_create" ]
check "p613a-pr-create-branch: a pr_create intent with key.branch is recorded and read back (rc=$RC1)" "$?"
put "$K" start issue-resolver 44 '{"step": 2, "branch": "feat/44-x"}'
[ "$RC" = 3 ] && grep -q '^✗ gi-progress: branch is never recorded' "$TMP/err"
check "p613b-top-branch-forbidden: a top-level branch stays forbidden (rc=$RC)" "$?"
BEFORE="$(cat "$K/.git/idd/progress/issue-resolver-43.json")"
BADB=""
for bad in '"Feat/43 Bad"' '42' '""' '"feat/43-x;rm"'; do
  put "$K" write issue-resolver 43 "{\"effect\": {\"kind\": \"pr_create\", \"state\": \"intent\", \"key\": {\"branch\": $bad}}}"
  { [ "$RC" = 3 ] && grep -q 'effect.key.branch is not a branch name' "$TMP/err" \
    && [ "$(cat "$K/.git/idd/progress/issue-resolver-43.json")" = "$BEFORE" ]; } || BADB="$BADB $bad(rc=$RC)"
done
[ -z "$BADB" ]; check "p613c-pr-create-branch-malformed: an invalid key.branch exits 3 and writes nothing${BADB:+ (accepted:$BADB)}" "$?"

# The resumed gate: the recorded criteria against a body whose AC2 was edited
# between sessions. Same count, same IDs — only the renumber check catches it.
gp "$K" --read --skill issue-resolver --number 40
COV="$(printf '%s' "$OUT" | python3 -c '
import json, sys
plan = json.load(sys.stdin)["record"]["plan"]
body = "## Acceptance Criteria\n- [ ] Login works\n- [ ] Logout works on every device\n"
print(json.dumps({"issue": {"number": 40, "body": body},
                  "options": [{"number": plan["selected"]["number"],
                               "criteria_covered": plan["criteria_covered"]}],
                  "selected": plan["selected"]["number"], "criteria": plan["criteria"]}))')"
V1="$(printf '%s' "$COV" | python3 "$READY" --coverage | python3 -c 'import json,sys; print(json.load(sys.stdin)["verdict"])')"
V2="$(printf '%s' "$COV" | sed 's/ on every device//' | python3 "$READY" --coverage | python3 -c 'import json,sys; print(json.load(sys.stdin)["verdict"])')"
[ "$V1" = "renumbered" ] && [ "$V2" = "covered" ]
check "p584e-resume-coverage: a criterion edited between sessions is not covered (got $V1; unedited $V2)" "$?"

# ─── p683: every patch shape the skill docs show is one the script accepts ───
# Each replay below sends, in order, the patches of a *Writing it* table: the
# resolver's step-0j-progress-record.md (with its `plan` paragraph) and the
# reviewer's progress-record-mechanics.md. A doc that shows a key at the wrong
# level makes the skill lose its record at exit 3, so every write must exit 0.
K="$TMP/shapes683"; new_repo "$K" fix/83-shapes
SHA683="$(git -C "$K" rev-parse HEAD)"
PLAN683='{"step": 3, "plan": {"selected": {"number": 2, "name": "Balanced", "summary": "Nest the \"plan\" & qa shapes — naïve <b>", "files_to_modify": ["src/a.md"], "files_to_create": ["tests/b.sh"], "test_strategy": "replay", "complexity": "S", "risk": "Low"}, "rejected": [{"number": 1, "name": "Minimal", "rejection_reason": "no test"}], "overall_complexity": "S", "overall_risk": "Low", "sensitive": false, "criteria_covered": ["AC1", "AC2"], "criteria": [{"id": "AC1", "text": "one"}, {"id": "AC2", "text": "two"}]}}'
FAIL683='{"kind": "failure", "premise": "the cache is warm"}'
put "$K" start issue-resolver 83 '{"step": 0, "base": "main", "issue_updated_at": "2026-01-02T03:04:05Z", "worktree": false, "caller_run_id": "run-683"}'; RC1=$RC
BAD="$(walk issue-resolver 83 \
  '{"effect": {"kind": "issue_edit", "state": "intent", "key": {}}}' \
  '{"step": 1, "profile": "full", "analysis_reuse": "absent"}' \
  '{"effect": {"kind": "issue_comment", "state": "intent", "key": {}}}' \
  '{"effect": {"kind": "label_edit", "state": "intent", "key": {"label": "agent:working", "op": "add"}}}' \
  '{"step": 2, "research": {"affected_files": ["src/a.md"]}, "issue_updated_at": "2026-01-02T03:04:06Z"}' \
  "$PLAN683" \
  '{"step": 4, "repro": {"status": "red", "test": "tests/b.sh"}}' \
  '{"qa": {"cycle": 1, "ceiling": 3}}' \
  "{\"qa\": {\"premise_ledger\": [$FAIL683], \"open_findings\": [\"a.md:3 stale pointer\"]}}" \
  '{"qa": {"cycle": 2, "ceiling": 3}}' \
  "{\"qa\": {\"premise_ledger\": [$FAIL683, $FAIL683], \"open_findings\": []}}" \
  '{"step": 5}' \
  "{\"effect\": {\"kind\": \"push\", \"state\": \"intent\", \"key\": {\"sha\": \"$SHA683\"}}}" \
  '{"effect": {"kind": "pr_create", "state": "intent", "key": {"branch": "fix/83-shapes"}}}' \
  '{"pr": 84}' \
  '{"effect": {"kind": "label_edit", "state": "intent", "key": {"label": "agent:working", "op": "remove"}}}' \
  '{"step": "closing", "outcome": "success", "effect": {"kind": "run_log", "state": "intent", "key": {}}}')"
[ "$RC1" = 0 ] && [ -z "$BAD" ]
check "p683a-resolver-shapes: every step-0j patch, start to closing, exits 0 (start rc=$RC1)${BAD:+ —$BAD}" "$?"
gp "$K" --read --skill issue-resolver --number 83
[ "$(js 'd["record"]["plan"]["selected"]["summary"]')" = 'Nest the "plan" & qa shapes — naïve <b>' ] \
  && [ "$(js 'd["record"]["plan"]["selected"]["files_to_create"][0]')" = "tests/b.sh" ] \
  && [ "$(js 'd["record"]["plan"]["rejected"][0]["rejection_reason"]')" = "no test" ] \
  && [ "$(js 'd["record"]["plan"]["criteria_covered"][1]')" = "AC2" ] \
  && [ "$(js 'len(d["record"]["qa"]["premise_ledger"])')" = "2" ] \
  && [ "$(js 'd["record"]["qa"]["open_findings"]')" = "[]" ] \
  && [ "$(js 'd["record"]["qa"]["ceiling"]')" = "3" ] && [ "$(js 'd["record"]["qa"]["cycle"]')" = "2" ] \
  && [ "$(js 'd["record"]["repro"]["status"]')" = "red" ] \
  && [ "$(js 'd["record"]["pr"]')" = "84" ] && [ "$(js 'd["record"]["step"]')" = "closing" ]
check "p683a-resolver-shapes: plan.selected, the plan-level keys and the qa lists read back as sent" "$?"

# The flat shapes stay refused, each by the screen that names the misplaced key.
put "$K" start issue-resolver 85 '{"step": 2}'
BEFORE="$(cat "$K/.git/idd/progress/issue-resolver-85.json")"
BADF=""
while IFS='|' read -r patch want; do
  put "$K" write issue-resolver 85 "$patch"
  { [ "$RC" = 3 ] && grep -qF "$want" "$TMP/err" \
    && [ "$(cat "$K/.git/idd/progress/issue-resolver-85.json")" = "$BEFORE" ]; } || BADF="$BADF $patch(rc=$RC)"
done <<'EOF'
{"step": 3, "plan": {"name": "x", "summary": "s"}}|plan.name is not a known key
{"step": 3, "plan": {"number": 1, "name": "x"}}|plan.number is never recorded
{"step": 3, "plan": {"selected": {"name": "x", "criteria_covered": ["AC1"]}}}|plan.selected.criteria_covered is not a known key
{"open_findings": []}|open_findings is not a known issue-resolver key
{"premise_ledger": []}|premise_ledger is not a known issue-resolver key
EOF
[ -z "$BADF" ]; check "p683b-flat-shapes-refused: a selected-option field at the plan level, criteria_covered under selected, and a qa list at the top level exit 3 and write nothing${BADF:+ (accepted:$BADF)}" "$?"

put "$K" start issue-pr-review 86 '{"step": 1, "linked_issue": 83, "profile": "light", "caller_run_id": "run-683"}'; RC1=$RC
BAD="$(walk issue-pr-review 86 \
  '{"step": 2}' \
  "{\"effect\": {\"kind\": \"push\", \"state\": \"intent\", \"key\": {\"sha\": \"$SHA683\"}}}" \
  "{\"step\": 3, \"prepass_head\": \"$SHA683\", \"cycle\": 1}" \
  '{"step": 4}' '{"step": 5}' '{"step": 6}' \
  '{"effect": {"kind": "body_edit", "state": "intent", "key": {}}}' \
  '{"findings": {"open": ["a.md:3 stale pointer"], "noted": [{"file": "b.sh", "line": 7, "text": "nit"}]}, "history": [["a.md:3 stale pointer"]]}' \
  '{"step": 3, "cycle": 2}' \
  '{"step": 4}' '{"step": 5}' '{"step": 6}' \
  '{"findings": {"open": [], "noted": []}, "history": [["a.md:3 stale pointer"], []]}' \
  '{"step": 7}' \
  "{\"effect\": {\"kind\": \"merge\", \"state\": \"intent\", \"key\": {\"sha\": \"$SHA683\"}}}" \
  '{"step": "closing", "outcome": "MERGED"}')"
put "$K" start issue-pr-review 87 '{"step": 1, "linked_issue": null, "profile": "full"}'
[ "$RC1" = 0 ] && [ "$RC" = 0 ] && [ -z "$BAD" ]
check "p683c-reviewer-shapes: every progress-record-mechanics patch, start to closing, exits 0 (start rc=$RC1/$RC)${BAD:+ —$BAD}" "$?"
gp "$K" --read --skill issue-pr-review --number 86
[ "$(js 'd["record"]["cycle"]')" = "2" ] && [ "$(js 'd["record"]["prepass_head"]')" = "$SHA683" ] \
  && [ "$(js 'len(d["record"]["history"])')" = "2" ] && [ "$(js 'd["record"]["outcome"]')" = "MERGED" ]
check "p683c-reviewer-shapes: cycle, prepass_head, history and the outcome read back as sent" "$?"

# ─── p690: the reviewer's review-only record is its own, and never claims a fix ─
# A --review-only run keeps a record in a separate file stamped mode
# "review-only"; a fix-mode record is stamped "fix" (no key also means fix).
# Neither mode reads, replaces or clears the other's record, and a review-only
# patch that carries an effect or enters step 6 is refused.
M="$TMP/modes"; new_repo "$M" feat/90-modes
put "$M" start issue-pr-review 90 '{"step": 1, "profile": "full"}'; RCF=$RC
put "$M" write issue-pr-review 90 '{"step": 3, "cycle": 2}'
RO_START() { RC=0; OUT="$(cd "$M" && printf '%s' "$1" | python3 "$SCRIPT" --"${2:-start}" --skill issue-pr-review --number 90 --mode review-only 2>"$TMP/err")" || RC=$?; }
RO_START '{"step": 1, "profile": "light"}'; RCR=$RC; RO_PATH="$(js 'd["path"]')"
[ "$RCF" = 0 ] && [ "$RCR" = 0 ] && [ "${RO_PATH##*/}" = "issue-pr-review-90.review-only.json" ]
check "p690a-separate-file: a review-only --start writes its own file (rc=$RCF/$RCR)" "$?"
gp "$M" --read --skill issue-pr-review --number 90
[ "$(js 'd["status"]')" = ok ] && [ "$(js 'd["record"]["mode"]')" = fix ] && [ "$(js 'd["record"]["cycle"]')" = 2 ]
check "p690b-fix-kept: the fix-mode record survives a review-only --start" "$?"
gp "$M" --read --skill issue-pr-review --number 90 --mode review-only
[ "$(js 'd["record"]["mode"]')" = review-only ] && [ "$(js 'd["record"]["profile"]')" = light ]
check "p690c-ro-read: --mode review-only reads only the review-only record" "$?"
BEFORE="$(cat "$RO_PATH")"
RO_START '{"effect": {"kind": "push", "state": "intent", "key": {"sha": "'"$(printf 'a%.0s' $(seq 40))"'"}}}' write; RCE=$RC
RO_START '{"step": 6}' write; RCS=$RC
[ "$RCE" = 3 ] && [ "$RCS" = 3 ] && [ "$(cat "$RO_PATH")" = "$BEFORE" ]
check "p690d-ro-no-effect: a review-only effect or step 6 exits 3 and writes nothing (rc=$RCE/$RCS)" "$?"
RO_START '{"step": 2}' write; RC2=$RC; RO_START '{"step": 3}' write; RC3=$RC
RO_START '{"step": 4}' write; RC4=$RC; RO_START '{"step": 5}' write; RC5=$RC; RO_START '{"step": 7}' write; RC7=$RC
[ "$RC2$RC3$RC4$RC5$RC7" = 00000 ]; check "p690e-ro-steps: a review-only record walks 1-5 and its report (rc=$RC2$RC3$RC4$RC5$RC7)" "$?"
gp "$M" --list
[ "$(js 'sorted((r["number"], r["mode"]) for r in d["records"])')" = "[(90, 'fix'), (90, 'review-only')]" ]
check "p690f-list-mode: --list names each reviewer record's mode" "$?"
gp "$M" --clear --skill issue-pr-review --number 90 --mode review-only
gp "$M" --read --skill issue-pr-review --number 90
[ ! -e "$RO_PATH" ] && [ "$(js 'd["status"]')" = ok ]
check "p690g-clear-own: clearing the review-only record leaves the fix record" "$?"
FIX_PATH="${RO_PATH%.review-only.json}.json"
python3 - "$FIX_PATH" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p)); d.pop("mode"); json.dump(d, open(p, "w"))
PY
gp "$M" --read --skill issue-pr-review --number 90
[ "$(js 'd["status"]')" = ok ]; check "p690h-no-key-is-fix: a record without mode reads as fix" "$?"
python3 - "$FIX_PATH" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p)); d["mode"] = "review-only"; json.dump(d, open(p, "w"))
PY
gp "$M" --read --skill issue-pr-review --number 90
[ "$(js 'd["status"]')" = absent ]; check "p690i-mismatch-absent: a record of the other mode reads absent" "$?"
gp "$M" --read --skill issue-resolver --number 90 --mode fix
[ "$RC" = 2 ]; check "p690j-mode-reviewer-only: --mode with the resolver is a usage error (rc=$RC)" "$?"

# ─── p760: the reviewer's in-loop fix state survives a kill ──────────────────
# Fix or file spends one attempt per finding, three per run. A resumed review
# restores the findings already tried (their count is the attempts spent) and
# the fixed rows, so it reports and budgets as an uninterrupted run would.
L="$TMP/inloop"; new_repo "$L" feat/91-inloop
put "$L" start issue-pr-review 91 '{"step": 1, "profile": "full"}'; RCS=$RC
T1='{"kind": "pre-existing", "title": "Fix stale pointer", "location": "a.md:3", "observation": "points at a removed step", "description": "the pointer names a step that no longer exists"}'
T2='{"kind": "note", "title": "Name the flag", "location": "b.sh:7", "observation": "flag is unnamed", "description": "name the flag"}'
BAD="$(K="$L" walk issue-pr-review 91 '{"step": 3, "cycle": 1}' '{"step": 4}' '{"step": 5}' '{"step": 6}' \
  "{\"in_loop\": {\"tried\": [$T1]}}" \
  "{\"findings\": {\"open\": [], \"noted\": []}, \"in_loop\": {\"fixed\": [$T1]}}" \
  '{"step": 3, "cycle": 2}' '{"step": 4}' '{"step": 5}' '{"step": 6}' \
  "{\"in_loop\": {\"tried\": [$T1, $T2]}}")"
gp "$L" --read --skill issue-pr-review --number 91
[ "$RCS" = 0 ] && [ -z "$BAD" ] && [ "$(js 'd["status"]')" = ok ] \
  && [ "$(js 'len(d["record"]["in_loop"]["tried"])')" = 2 ] \
  && [ "$(js 'd["record"]["in_loop"]["fixed"][0]["location"]')" = "a.md:3" ]
check "p760a-restored: tried and fixed read back as sent; a tried-only write keeps fixed${BAD:+ —$BAD}" "$?"
INL="$L/.git/idd/progress/issue-pr-review-91.json"; BEFORE="$(cat "$INL")"
put "$L" write issue-pr-review 91 "{\"in_loop\": {\"tried\": [$T1]}}"; RCD=$RC
put "$L" write issue-pr-review 91 "{\"in_loop\": {\"tried\": [$T2, $T1]}}"; RCO=$RC
put "$L" write issue-pr-review 91 '{"in_loop": {"tried": []}}'; RCE=$RC
[ "$RCD$RCO$RCE" = 333 ] && [ "$(cat "$INL")" = "$BEFORE" ]
check "p760b-attempts-never-return: a tried list that drops, reorders or empties stored entries exits 3 and writes nothing (rc=$RCD$RCO$RCE)" "$?"
put "$L" write issue-pr-review 91 "{\"step\": 3, \"cycle\": 3, \"in_loop\": {\"fixed\": []}}"; RCF=$RC
gp "$L" --read --skill issue-pr-review --number 91
[ "$RCF" = 0 ] && [ "$(js 'd["record"]["in_loop"]["fixed"]')" = "[]" ] && [ "$(js 'len(d["record"]["in_loop"]["tried"])')" = 2 ]
check "p760c-fixed-replaced: a later review that reports a fix again drops it from fixed; tried stays (rc=$RCF)" "$?"
BEFORE="$(cat "$INL")"
put "$L" write issue-pr-review 91 '{"in_loop": {"attempted": 1}}'; RCK=$RC
put "$L" write issue-pr-review 91 '{"in_loop": {"tried": ["x"], "verdict": "fix"}}'; RCV=$RC
[ "$RCK$RCV" = 33 ] && [ "$(cat "$INL")" = "$BEFORE" ]
check "p760d-closed-keys: an unknown or forbidden in_loop key exits 3 and writes nothing (rc=$RCK$RCV)" "$?"
put "$L" start issue-resolver 91 '{"step": 0}'
put "$L" write issue-resolver 91 '{"in_loop": {"tried": []}}'; RCR=$RC
(cd "$L" && printf '%s' '{"step": 1, "profile": "full"}' | python3 "$SCRIPT" --start --skill issue-pr-review --number 91 --mode review-only >/dev/null 2>&1)
RC=0; (cd "$L" && printf '%s' '{"in_loop": {"tried": []}}' | python3 "$SCRIPT" --write --skill issue-pr-review --number 91 --mode review-only >/dev/null 2>&1) || RC=$?
[ "$RCR" = 3 ] && [ "$RC" = 3 ]
check "p760e-reviewer-fix-only: in_loop is refused on a resolver record and a review-only record (rc=$RCR/$RC)" "$?"
SHA760="$(git -C "$L" rev-parse HEAD)"
put "$L" write issue-pr-review 91 "{\"effect\": {\"kind\": \"push\", \"state\": \"intent\", \"key\": {\"sha\": \"$SHA760\"}}, \"in_loop\": {\"fixed\": [$T1]}}"; RCP=$RC
gp "$L" --read --skill issue-pr-review --number 91
[ "$RCP" = 0 ] && [ "$(js 'd["record"]["in_loop"]["fixed"][0]["location"]')" = "a.md:3" ] && [ "$(js 'd["record"]["effect"]["kind"]')" = push ]
check "p760l-fixed-with-push-intent: in_loop.fixed rides in the push-intent patch, so a kill after the fixer returns keeps it (rc=$RCP)" "$?"
ROW760="$(grep -E '^\| Step 6, before the fixer spawn \| `in_loop\.tried`' "$RV/references/progress-record-mechanics.md")"
[ -n "$ROW760" ]; check "p760f the patch table writes in_loop.tried before the fixer spawn" "$?"
printf '%s' "$ROW760" | grep -qF 'the push intent carries `in_loop.fixed`'
check "p760j the fixer's fixes ride in the push-intent patch, so a kill after the fixer returns keeps them (AC1)" "$?"
anchor_check_flat "$RV" rvm-progress-resume 'Every resume restores .in_loop. first' "p760k every resume restores the in-loop state"
anchor_check_flat "$RV" rvm-progress-resume '.attempted. is the length of .tried.' "p760g a resume restores the attempts spent (AC2)"
anchor_check_flat "$RV" rvm-progress-resume 'a finding with a .tried. entry.s .kind. and .location. gets .tried: true.' "p760h a resume never attempts a tried finding again (AC3)"
anchor_check_flat "$RV" rvm-progress-resume 'a .fixed. entry is a .fixed. row unless reported again' "p760i a resume reports the restored fixed rows (AC1)"

# ─── p765 / p766 / p767: the in-loop row prescribes what the script accepts ──
# The patch table is the only text that tells the reviewer what to send, and
# the script decides what is kept. `tried` is the stored list plus this cycle's
# findings, so a second fix cycle still writes (#766). `fixed` is the fixes no
# review since has reported again: the first step start after a re-reporting
# review sends it without that fix and no later push intent re-adds it, so a
# resume restores the finding as tried only and files it (#765, #767).
printf '%s' "$ROW760" | grep -qF 'the stored list unchanged, then each `in_loop: true` finding sent, in order'
check "p766a the row sends in_loop.tried as the stored list plus this cycle's findings, never this cycle's alone" "$?"
grep -E '^\| Each `\[N/7\]` start \|' "$RV/references/progress-record-mechanics.md" \
  | grep -qF 'at the first start after a review reports an `in_loop.fixed` entry again, also `in_loop.fixed` without it'
check "p765a the first step start after a review reports a fix again sends in_loop.fixed without it" "$?"
MEANING767='no review since has reported again'
printf '%s' "$DOC" | tr -s ' \n' ' ' | grep -qF "$MEANING767" \
  && printf '%s' "$ROW760" | grep -qF "the push intent carries \`in_loop.fixed\`, the fixes $MEANING767" \
  && ! printf '%s' "$ROW760" | grep -qF 'all the fixer has fixed'
check "p767a the script's docstring and the push-intent row give in_loop.fixed one meaning: the fixes $MEANING767" "$?"
# p769a: the shared Fix or file rule, which an uninterrupted run follows, closes
# a fix by the same constant as the record a resumed run restores. A fix a
# later review reports again so ends both runs the same way: tried, and filed.
FIXFILE769="$REPO_ROOT/src/shared/references/discovered-issues.md"
tr -s ' \n' ' ' < "$FIXFILE769" | grep -F "A finding the fixer lists under \`fixed\` that $MEANING767 is closed" >/dev/null
check "p769a the shared Fix or file rule closes an in-loop fix by the record's meaning: a fix $MEANING767 (AC2)" "$?"

# p766b: the row's shapes, replayed over three cycles. Cycle 2 sends the stored
# entry and then its own; cycle 3 has no in-loop finding and re-sends the list.
W="$TMP/inloop766"; new_repo "$W" fix/92-tried
SHA766="$(git -C "$W" rev-parse HEAD)"
PUSH766="\"effect\": {\"kind\": \"push\", \"state\": \"intent\", \"key\": {\"sha\": \"$SHA766\"}}"
put "$W" start issue-pr-review 92 '{"step": 1, "profile": "full"}'; RCS=$RC
BAD="$(K="$W" walk issue-pr-review 92 '{"step": 3, "cycle": 1}' '{"step": 4}' '{"step": 5}' '{"step": 6}' \
  "{\"in_loop\": {\"tried\": [$T1]}}" "{$PUSH766, \"in_loop\": {\"fixed\": [$T1]}}" \
  '{"step": 3, "cycle": 2}' '{"step": 4}' '{"step": 5}' '{"step": 6}')"
REC766="$W/.git/idd/progress/issue-pr-review-92.json"; BEFORE="$(cat "$REC766")"
put "$W" write issue-pr-review 92 "{\"in_loop\": {\"tried\": [$T2]}}"; RCC=$RC
[ "$RCC" = 3 ] && [ "$(cat "$REC766")" = "$BEFORE" ]
check "p766c-cycle-only-refused: a second-cycle tried list holding only that cycle's finding exits 3 and writes nothing (rc=$RCC)" "$?"
BAD="$BAD$(K="$W" walk issue-pr-review 92 "{\"in_loop\": {\"tried\": [$T1, $T2]}}" \
  "{$PUSH766, \"in_loop\": {\"fixed\": [$T1, $T2]}}" \
  '{"step": 3, "cycle": 3}' '{"step": 4}' '{"step": 5}' '{"step": 6}' \
  "{\"in_loop\": {\"tried\": [$T1, $T2]}}")"
gp "$W" --read --skill issue-pr-review --number 92
[ "$RCS" = 0 ] && [ -z "$BAD" ] && [ "$(js 'd["status"]')" = ok ] && [ "$(js 'd["record"]["cycle"]')" = 3 ] \
  && [ "$(js '[t["location"] for t in d["record"]["in_loop"]["tried"]]')" = "['a.md:3', 'b.sh:7']" ]
check "p766b-two-cycles: every in_loop write the row documents exits 0 across three cycles and the record still reads back (AC1)${BAD:+ —$BAD}" "$?"

# p765b: a fix, a review that reports it again, the pruned write, a later push
# intent. The resumed read must not hold the re-reported fix under fixed.
W="$TMP/inloop765"; new_repo "$W" fix/93-fixed
SHA765="$(git -C "$W" rev-parse HEAD)"
PUSH765="\"effect\": {\"kind\": \"push\", \"state\": \"intent\", \"key\": {\"sha\": \"$SHA765\"}}"
put "$W" start issue-pr-review 93 '{"step": 1, "profile": "full"}'; RCS=$RC
BAD="$(K="$W" walk issue-pr-review 93 '{"step": 3, "cycle": 1}' '{"step": 4}' '{"step": 5}' '{"step": 6}' \
  "{\"in_loop\": {\"tried\": [$T1]}}" "{$PUSH765, \"in_loop\": {\"fixed\": [$T1]}}" \
  '{"step": 3, "cycle": 2}' '{"step": 4, "in_loop": {"fixed": []}}')"
gp "$W" --read --skill issue-pr-review --number 93
[ "$RCS" = 0 ] && [ -z "$BAD" ] && [ "$(js 'd["record"]["in_loop"]["fixed"]')" = "[]" ] \
  && [ "$(js 'd["record"]["in_loop"]["tried"][0]["location"]')" = "a.md:3" ]
check "p765b-pruned-on-next-write: the first step start after the re-reporting review drops the fix from fixed; a kill there restores it as tried only${BAD:+ —$BAD}" "$?"
BAD="$(K="$W" walk issue-pr-review 93 '{"step": 5}' '{"step": 6}' \
  "{\"in_loop\": {\"tried\": [$T1, $T2]}}" "{$PUSH765, \"in_loop\": {\"fixed\": [$T2]}}")"
gp "$W" --read --skill issue-pr-review --number 93
[ -z "$BAD" ] && [ "$(js '[f["location"] for f in d["record"]["in_loop"]["fixed"]]')" = "['b.sh:7']" ] \
  && [ "$(js '[t["location"] for t in d["record"]["in_loop"]["tried"]]')" = "['a.md:3', 'b.sh:7']" ]
check "p765c-not-re-added: a later push intent carries only the fixes no review since reported again, so the resumed record keeps the re-reported finding in tried and out of fixed${BAD:+ —$BAD}" "$?"
BAD="$(K="$W" walk issue-pr-review 93 '{"step": 3, "cycle": 3}' '{"step": 7, "in_loop": {"fixed": []}}')"
gp "$W" --read --skill issue-pr-review --number 93
[ -z "$BAD" ] && [ "$(js 'd["record"]["in_loop"]["fixed"]')" = "[]" ] && [ "$(js 'len(d["record"]["in_loop"]["tried"])')" = 2 ] \
  && [ "$(js 'd["record"]["current"]')" = 7 ]
check "p765d-pruned-at-step-7: a review that reports a fix again and goes straight to Step 7 prunes in that patch${BAD:+ —$BAD}" "$?"

# ─── p763: the resolver's in-loop fix state survives a kill ──────────────────
# The resolver record has no `in_loop` key (p760e): its Fix or file state is
# rows of `discoveries`, which the script replaces whole on every write. So
# the patch table has to write a `tried` row before the fixer spawn and resend
# it on every later write, and the resume file has to say what a restored row
# means. Without both, a resumed resolve neither files a tried finding (AC1)
# nor reports a fixed one (AC2).
ROW763="$(grep -E '^\| On each producer return[^|]*\| `discoveries`' "$RS/references/steps/step-0j-progress-record.md")"
FIELDS763="$(printf '%s' "$ROW763" | sed -nE 's/.*\(`([a-z_,]+)` as applicable\).*/\1/p')"
MISSING763=""
for f in producer kind title observation location description file reason status; do
  case ",$FIELDS763," in *",$f,"*) ;; *) MISSING763="$MISSING763 $f" ;; esac
done
[ -z "$MISSING763" ]
check "p763a-row-fields: the discoveries row lists what the filing step needs from an in-loop row, description and status included (AC1)${MISSING763:+ — lacks:$MISSING763}" "$?"
# row763 STATUS LOCATION — one row carrying every field the patch-table row
# lists, so the replay below sends what the doc tells an agent to send.
row763() {
  python3 - "$FIELDS763" "$1" "$2" <<'PY'
import json, sys
fields, status, location = sys.argv[1].split(","), sys.argv[2], sys.argv[3]
known = {"producer": "code-reviewer", "kind": "pre-existing", "title": 'Fix the "stale" pointer — naïve <b>',
         "observation": "points at a removed step; $(rm -rf x) stays text", "location": location,
         "description": "the pointer names a step that no longer exists", "file": True,
         "reason": "one attempt spent", "status": status}
print(json.dumps({f: known.get(f, 1) for f in fields if f}, ensure_ascii=False))
PY
}
# same763 INDEX JSON — the read-back row at INDEX equals the row sent.
same763() {
  printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if d["record"]["discoveries"][int(sys.argv[1])] == json.loads(sys.argv[2]) else 1)' "$1" "$2" 2>/dev/null
}
V="$TMP/inloop763"; new_repo "$V" fix/94-resolver-tried
REC763="$V/.git/idd/progress/issue-resolver-94.json"
OOS763='{"producer": "implementer", "kind": "out-of-scope", "title": "Name the flag", "location": "b.sh:7", "observation": "flag is unnamed", "file": true}'
A_TRIED="$(row763 tried a.md:3)"; A_FIXED="$(row763 fixed a.md:3)"; B_TRIED="$(row763 tried c.md:9)"
put "$V" start issue-resolver 94 '{"step": 0}'; RCS=$RC
# Cycle 1: the implementer's out-of-scope row, then the tried row before the fixer spawn.
BAD="$(K="$V" walk issue-resolver 94 '{"step": 1}' '{"step": 2}' '{"step": 3}' '{"step": 4}' '{"qa": {"cycle": 1, "ceiling": 3}}' \
  "{\"discoveries\": [$OOS763]}" "{\"discoveries\": [$OOS763, $A_TRIED]}")"
gp "$V" --read --skill issue-resolver --number 94
[ "$RCS" = 0 ] && [ -z "$BAD" ] && [ "$(js 'd["status"]')" = ok ] && [ "$(js 'd["record"]["discoveries"][1]["status"]')" = tried ] \
  && same763 1 "$A_TRIED"
check "p763b-tried-before-spawn: a tried row carrying every field the row lists exits 0 and reads back as sent, so a kill after the fixer spawn keeps the attempt (AC1)${BAD:+ —$BAD}" "$?"
# Cycle 2: the review closed the first finding, and a second goes to the fixer.
# The writes a killed run makes afterwards carry no discoveries key and keep the rows.
BAD="$(K="$V" walk issue-resolver 94 '{"qa": {"cycle": 2, "ceiling": 3}}' "{\"discoveries\": [$OOS763, $A_FIXED, $B_TRIED]}" \
  '{"qa": {"premise_ledger": [], "open_findings": []}}' '{"step": 5}' '{"resume": true}')"
gp "$V" --read --skill issue-resolver --number 94
[ -z "$BAD" ] && [ "$(js '[(r["location"], r.get("status")) for r in d["record"]["discoveries"]]')" = "[('b.sh:7', None), ('a.md:3', 'fixed'), ('c.md:9', 'tried')]" ] \
  && same763 1 "$A_FIXED" && same763 2 "$B_TRIED"
check "p763c-resent: a later write that resends the stored rows keeps the fixed row and both attempts beside the out-of-scope row, through the step-5 and resume writes that follow (AC1, AC2)${BAD:+ —$BAD}" "$?"
BEFORE="$(cat "$REC763")"
put "$V" write issue-resolver 94 '{"discoveries": [{"kind": "note", "title": "Track the parser test", "status": "filed", "number": 95}]}'
[ "$RC" = 3 ] && [ "$(cat "$REC763")" = "$BEFORE" ] && case ",$FIELDS763," in *,number,*) false ;; esac
check "p763d-number-never-listed: a row carrying number exits 3 and writes nothing, and the row's field list names none (rc=$RC)" "$?"
put "$V" write issue-resolver 94 "{\"discoveries\": [$OOS763]}"; RCO=$RC
gp "$V" --read --skill issue-resolver --number 94
[ "$RCO" = 0 ] && [ "$(js 'len(d["record"]["discoveries"])')" = 1 ] && [ "$(js 'd["record"]["discoveries"][0]["kind"]')" = out-of-scope ]
check "p763e-replaced-on-write: a write that leaves the stored tried and fixed rows out drops them, so only resending keeps them (rc=$RCO)" "$?"
printf '%s' "$ROW763" | grep -qE '^\| [^|]*before each fixer spawn that carries `in_loop: true` findings \|'
check "p763f the patch table writes discoveries before each fixer spawn that carries in-loop findings (AC1)" "$?"
printf '%s' "$ROW763" | grep -qF 'Before that spawn, add each `in_loop: true` finding as a `status: tried` row with its `kind`, `title`, `location`, `observation` and `description`'
check "p763g the row adds each in-loop finding as a tried row, with what the filing step needs, before the spawn (AC1)" "$?"
printf '%s' "$ROW763" | grep -qF 'its `status` is `fixed` while Step 4 carries the finding as `in_loop_fixed`'
check "p763h a row's status is fixed only while Step 4 carries the finding as in_loop_fixed (AC2)" "$?"
printf '%s' "$ROW763" | grep -qF 'Every write resends the stored `tried` and `fixed` rows'
check "p763i every write resends the stored tried and fixed rows (AC1, AC2)" "$?"
anchor_check_flat "$RS" rs-0j-resume-table '.tried. and .fixed. rows are the \*Fix or file\* state.*.attempted. is their count' \
  "p763j a resume restores the attempts spent from the tried and fixed rows (AC1)"
anchor_check_flat "$RS" rs-0j-resume-table 'a finding with one.s .kind. and .location. gets .tried: true.' \
  "p763k a resume never attempts a recorded finding again (AC1)"
anchor_check_flat "$RS" rs-0j-resume-table 'A .tried. row is .in_loop_tried.: Step 5 lists it even when no review in this session reports it' \
  "p763l a resume lists each restored tried row (AC1)"
anchor_check_flat "$RS" rs-0j-resume-table 'A .fixed. row is .in_loop_fixed.[^.]*.Fixed in loop:. line[^.]*only while[^.]*no review reports it again; otherwise it is .in_loop_tried.' \
  "p763m a resume reports a restored fixed row as fixed only while nothing refutes it, else files it (AC2)"
grep -qF -- '- **Fixed in loop:**' "$RS/references/report-templates.md"
check "p763n the PR body line the resume rule names exists in the report templates (AC2)" "$?"
anchor_check_flat "$RS" rs-qa-evaluate 'Record each in-loop finding before its fixer spawn \(\*Step 0j — Progress record\*, \*Writing it\*\)' \
  "p763o Step 4 points at the progress-record write before the fixer spawn (AC1)"

# ─── p772: a restored finding the resume recheck does not find ───────────────
# A resume rechecks every restored row before it files or reports it, so the
# rule has to name the one outcome of a row whose observation is gone, with its
# reason: without it two resumed runs end differently. The row is reported
# directly and never sent through the *File* request, which holds verified
# observations only. A `fixed` row keeps its own rule (p763m).
anchor_check_flat "$RS" rs-0j-resume-table 'reported as a .waived. row carrying its .title., .location. and .reason: not found on resume.: an issue is filed from a verified observation, never from the record.s text alone\.' \
  "p772a a restored row the recheck does not find is a waived row with the reason not found on resume, and the rule says why (AC1)"
anchor_check_flat "$RS" rs-0j-resume-table 'A restored row whose observation the recheck does not find, a .tried. row included and a .fixed. row excepted \(below\), is left out of the \*File\* request of .references/discovered-issues\.md.' \
  "p772b the outcome covers every restored row but a fixed one, a tried row included, and the row is left out of the File request (AC1)"
anchor_check_flat "$RS" rs-0j-resume-table 'Step 5 lists it even when no review in this session reports it, while the recheck finds its observation\.' \
  "p772c a restored tried row is listed only while the recheck finds its observation, so both paragraphs give one answer (AC1)"
anchor_check_flat "$RS" rs-0j-resume-table 'A recorded .file., .reason. or .status. never stands in for the recheck\.' \
  "p772d no recorded field of a row stands in for the recheck (AC1)"
grep -qE '^## File$' "$RS/references/discovered-issues.md" \
  && grep -qF '{status: fixed|filed|existing|waived|deferred|failed|withheld, title, number?, location?, reason?}' "$RS/references/discovered-issues.md" \
  && grep -qF 'a `waived` row without one as `○ not filed — {title} ({location}; {reason})`' "$RS/references/discovered-issues.md"
check "p772e the File request, the waived report row and the not-filed line the resume rule names exist in the resolver bundle (AC1)" "$?"

# ─── p771: a finding with a long observation stays in the resolver record ────
# The script refuses a row string over TEXT_MAX (S4 oversized-row), and after
# one failed retry the run stops writing its record. So the patch-table row
# has to state the cap and the shape a longer string is written in: cut to the
# cap, with its row marked incomplete, which a resume answers by repeating the
# producers' finding checks. The replay cuts to the number the row states.
CAP771="$(printf '%s' "$ROW763" | sed -nE 's/.*A row string holds at most ([0-9]+) characters: cut a longer one to fit and add `incomplete: true` to its row\..*/\1/p')"
TEXT_MAX771="$(sed -nE 's/^TEXT_MAX = ([0-9]+)$/\1/p' "$SCRIPT")"
[ -n "$CAP771" ] && [ "$CAP771" = "$TEXT_MAX771" ]
check "p771a-cap-stated: the discoveries row states the script's per-string cap and the shape a longer string is written in (AC1; row ${CAP771:-none}, script ${TEXT_MAX771:-none})" "$?"
# row771 FIELD — a tried row carrying every field the patch-table row lists,
# for a finding whose observation and description run past the stated cap.
# With FIELD empty it is the shape the row documents: both cut to the cap and
# the row marked. Named, FIELD is left one character over and nothing is marked.
row771() {
  python3 - "$FIELDS763" "${CAP771:-0}" "$1" <<'PY'
import json, sys
fields, cap, over = sys.argv[1].split(","), int(sys.argv[2]), sys.argv[3]
text = 'naïve “stale” pointer — <b> $(rm -rf x) stays text; ' * 40
known = {"producer": "code-reviewer", "kind": "pre-existing", "title": "Fix the stale pointer",
         "observation": text[:cap + (over == "observation")], "location": "a.md:3",
         "description": text[::-1][:cap + (over == "description")], "file": True,
         "reason": "one attempt spent", "status": "tried"}
row = {f: known.get(f, 1) for f in fields if f}
if not over:
    row["incomplete"] = True
print(json.dumps(row, ensure_ascii=False))
PY
}
L="$TMP/long771"; new_repo "$L" fix/95-long-row
REC771="$L/.git/idd/progress/issue-resolver-95.json"
put "$L" start issue-resolver 95 '{"step": 0}'; RCS=$RC
BAD="$(K="$L" walk issue-resolver 95 '{"step": 1}' '{"step": 2}' '{"step": 3}' '{"step": 4}' '{"qa": {"cycle": 1, "ceiling": 3}}' \
  "{\"discoveries\": [$OOS763]}")"
BEFORE="$(cat "$REC771")"
for field in observation description; do
  put "$L" write issue-resolver 95 "{\"discoveries\": [$OOS763, $(row771 "$field")]}"
  [ "$RCS" = 0 ] && [ -z "$BAD" ] && [ -n "$CAP771" ] && [ "$RC" = 3 ] && [ "$(cat "$REC771")" = "$BEFORE" ]
  check "p771b-over-refused: a tried row whose $field is one character over the stated cap exits 3 and writes nothing (rc=$RC)${BAD:+ —$BAD}" "$?"
done
CUT771="$(row771 "")"
put "$L" write issue-resolver 95 "{\"discoveries\": [$OOS763, $CUT771]}"; RCC=$RC
gp "$L" --read --skill issue-resolver --number 95
[ -n "$CAP771" ] && [ "$RCC" = 0 ] && [ "$(js 'd["status"]')" = ok ] && same763 1 "$CUT771" \
  && [ "$(js '[len(d["record"]["discoveries"][1][k]) for k in ("observation", "description")]')" = "[$CAP771, $CAP771]" ] \
  && [ "$(js 'd["record"]["discoveries"][1]["incomplete"]')" = True ]
check "p771c-cut-kept: the same finding with both strings cut to the stated cap and its row marked incomplete exits 0 and reads back as sent, beside the out-of-scope row (AC1; rc=$RCC)" "$?"

# ─── S5: clear, usage and degrade exits; text stays data ─────────────────────
gp "$C" --clear --skill issue-resolver --number 23
FIRST="$(js 'd["cleared"]')"
gp "$C" --clear --skill issue-resolver --number 23
[ "$FIRST" = "True" ] && [ "$(js 'd["cleared"]')" = "False" ] && [ "$RC" = 0 ]
check "S5a --clear removes the record and is idempotent" "$?"
put "$C" write issue-resolver 23 '{"step": 1}'
[ "$RC" = 4 ]; check "S5b --write with no record exits 4" "$?"
mkdir -p "$TMP/norepo"
gp "$TMP/norepo" --read --skill issue-resolver --number 1
[ "$RC" = 4 ]; check "S5c outside a git repository exits 4" "$?"
gp "$C" --read --skill issue-analysis --number 1; RC1=$RC
gp "$C" --read --skill issue-resolver --number 0; RC2=$RC
gp "$C" --read --skill issue-resolver; RC3=$RC
gp "$C" --list --skill issue-resolver --number 1
[ "$RC1" = 2 ] && [ "$RC2" = 2 ] && [ "$RC3" = 2 ] && [ "$RC" = 2 ]
check "S5d a bad --skill, --number 0, a missing --number, or --list with a key exit 2" "$?"
INJ='{"step": 0, "plan": {"selected": {"name": "x", "summary": "$(touch pwned) `touch pwned2`; rm -rf ~"}}}'
put "$C" start issue-resolver 24 "$INJ"
gp "$C" --read --skill issue-resolver --number 24
[ "$(js 'd["record"]["plan"]["selected"]["summary"]')" = '$(touch pwned) `touch pwned2`; rm -rf ~' ] \
  && [ ! -e "$C/pwned" ] && [ ! -e "$C/pwned2" ]
check "S5e a summary carrying \$(…) and backticks is stored verbatim and runs nothing" "$?"
for i in 1 2 3 4 5 6 7 8; do
  (cd "$C" && printf '{"step": 0, "qa": {"cycle": %s}}' "$i" | python3 "$SCRIPT" --write --skill issue-resolver --number 24 >/dev/null 2>&1) &
done
wait
gp "$C" --read --skill issue-resolver --number 24
[ "$(js 'd["status"]')" = "ok" ]; check "S5f concurrent writers leave a parseable record" "$?"

# ─── p19: the store flock serializes a writer behind a lock holder ───────────
# A helper process holds LOCK_EX on <store>/.lock. A --write started meanwhile
# must still be running, its record untouched, after a window in which an
# unlocked writer finishes; it completes once the helper lets go.
L="$TMP/flock"; new_repo "$L" feat/28-flock
LREC="$L/.git/idd/progress/issue-resolver-28.json"
put "$L" start issue-resolver 28 '{"step": 0}'
LBEFORE="$(cat "$LREC")"
python3 -c '
import fcntl, os, sys, time
fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT, 0o600)
fcntl.flock(fd, fcntl.LOCK_EX)
open(sys.argv[2], "w").close()
deadline = time.monotonic() + 30
while not os.path.exists(sys.argv[3]) and time.monotonic() < deadline:
    time.sleep(0.05)
' "$L/.git/idd/progress/.lock" "$TMP/p19-ready" "$TMP/p19-release" &
HOLDER=$!
python3 -c '
import os, sys, time
deadline = time.monotonic() + 10
while not os.path.exists(sys.argv[1]) and time.monotonic() < deadline:
    time.sleep(0.05)
sys.exit(0 if os.path.exists(sys.argv[1]) else 1)
' "$TMP/p19-ready"
READY=$?
(cd "$L" && printf '{"step": 1}' | python3 "$SCRIPT" --write --skill issue-resolver --number 28 \
  >/dev/null 2>"$TMP/p19-err"; echo "$?" > "$TMP/p19-rc") &
WRITER=$!
python3 -c 'import time; time.sleep(2)'
kill -0 "$WRITER" 2>/dev/null && [ ! -e "$TMP/p19-rc" ] && [ "$(cat "$LREC")" = "$LBEFORE" ] && [ "$READY" = 0 ]
check "p19-flock-serializes: a --write does not complete while another process holds the store lock" "$?"
touch "$TMP/p19-release"
wait "$WRITER"; wait "$HOLDER"
gp "$L" --read --skill issue-resolver --number 28
[ "$(cat "$TMP/p19-rc" 2>/dev/null)" = 0 ] && [ "$(js 'd["record"]["current"]')" = 1 ]
st=$?  # captured before the label's command substitution resets it
check "p19-flock-serializes: the --write completes once the lock is released (rc=$(cat "$TMP/p19-rc" 2>/dev/null))" "$st"

# ─── S6: the prose contract in the built skills ──────────────────────────────
# p4: the CI step is one plain name/run pair (the gate's CI-shape obligation).
if python3 - "$WORKFLOW" <<'PY'
import sys
lines = open(sys.argv[1], encoding="utf-8").read().splitlines()
hits = [i for i, l in enumerate(lines) if l.strip() == "- name: test-progress-records-542"]
runs = [l for l in lines if "tests/test-progress-records-542.sh" in l]
build = [i for i, l in enumerate(lines) if l.strip() == "run: ./scripts/build.sh"]
if len(hits) != 1 or len(runs) != 1 or not build or hits[0] < build[0]:
    sys.exit(1)
start = hits[0]
indent = len(lines[start]) - len(lines[start].lstrip())
block = [lines[start]]
for line in lines[start + 1:]:
    if line.strip() and len(line) - len(line.lstrip()) <= indent:
        break
    block.append(line)
keys = [l.strip().split(":", 1)[0] for l in block if l.strip()]
sys.exit(0 if keys == ["- name", "run"] and block[1].strip() == "run: bash tests/test-progress-records-542.sh" else 1)
PY
then pass "p4-ci-step-only-runs-suite: dist-check.yml runs the suite as one plain name/run step, no env/secrets/with"
else fail "p4-ci-step-only-runs-suite: the step is missing, duplicated, misplaced, or carries extra keys"
fi

# p9: a cross-repository PR is never this run's own.
anchor_check_flat "$RS" rs-0j-reconcile 'isCrossRepository' "p9-cross-repo: the resolver reconcile reads isCrossRepository"
anchor_check_flat "$RS" rs-0j-reconcile 'this run.s own only when [^.]*isCrossRepository: false.*Anything else.*returns .pr_in_progress.' \
  "p9-cross-repo: 0b ownership needs isCrossRepository false; anything else stays pr_in_progress"
anchor_check_flat "$RS" rs-0j-reconcile '[Cc]ross-repository PR.*returns .pr_in_progress.' \
  "p9-cross-repo: a cross-repository PR returns pr_in_progress"
anchor_check_flat "$RV" rvm-progress-reconcile 'isCrossRepository: false' \
  "p9-cross-repo: the reviewer's push and merge reconcile require isCrossRepository false"

# p11: a sensitive restored plan never resumes past Step 3.
anchor_check_flat "$RS" rs-0j-sensitive '\*\*A restored plan that classifies as sensitive never resumes past Step 3\.\*\*' \
  "p11-sensitive-clamp: a sensitive restored plan never resumes past Step 3"
anchor_check_flat "$RS" rs-0j-sensitive 'min\(recorded, 3\)' "p11-sensitive-clamp: the resume point is min(recorded, 3)"
anchor_check_flat "$RS" rs-0j-sensitive 're-derived at read time' "p11-sensitive-clamp: the clamp is re-derived at read time"
anchor_check_flat "$RS" rs-0j-sensitive 'fail closed' "p11-sensitive-clamp: a classifier that cannot run fails closed"

# p12: every write call removes its patch file on the same line, every exit path.
P12="$(python3 - "$RS" "$RV" <<'PY'
import pathlib, sys
calls, bad = 0, []
for pkg in sys.argv[1:]:
    root = pathlib.Path(pkg)
    for f in [root / "SKILL.md", *sorted((root / "references").rglob("*.md"))]:
        if "/references/docs/" in str(f) or "/references/agents/" in str(f):
            continue
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if "gi-progress.py --write" in line or "gi-progress.py --start" in line:
                if "python3 " not in line:
                    continue
                calls += 1
                if "< .idd/cache/progress-patch.json" not in line \
                        or "rm -f .idd/cache/progress-patch.json" not in line \
                        or line.index("rm -f") < line.index("gi-progress.py"):
                    bad.append(f"{f.name}:{n}")
print(calls, " ".join(bad))
PY
)"
P12_CALLS="${P12%% *}"; P12_BAD="${P12#* }"
[ "${P12_CALLS:-0}" -ge 4 ] && [ -z "$P12_BAD" ]
check "p12-patch-cleanup: all $P12_CALLS --write/--start call lines read stdin from the patch and rm -f it after${P12_BAD:+ — bad: $P12_BAD}" "$?"
anchor_check_flat "$RS" rs-0j-writes 'every exit path' "p12-patch-cleanup: the resolver says the rm -f runs on every exit path"

# p13: the reviewer's resume scan takes its policy from the default branch.
anchor_region "$RV" rvm-progress-secscan > "$TMP/secscan-region.txt" 2>/dev/null || true
P13="$(python3 - "$TMP/secscan-region.txt" <<'PY'
import re, sys
lines = open(sys.argv[1], encoding="utf-8").read().splitlines()
# The build renders the source token shared/scripts/ as references/scripts/.
want = re.compile(r'python3 (shared|references)/scripts/gi-secscan\.py --range "\$head_oid" --policy-ref "origin/\$\{base\}"')
scan = [i for i, l in enumerate(lines) if want.fullmatch(l.strip())]
if len(scan) != 1:
    print("scan line"); sys.exit()
before = lines[:scan[0]]
binds = [l.strip() for l in before if re.match(r"\s*base=", l)]
if binds != ['base="$(gh repo view --json defaultBranchRef --jq .defaultBranchRef.name)"']:
    print("base binding"); sys.exit()
if any("baseRefName" in l for l in before if re.match(r"\s*\w+=", l)):
    print("baseRefName bound"); sys.exit()
if not any("head_oid" in l and "^[0-9a-f]{40}$" in l for l in before):
    print("head_oid check"); sys.exit()
print("ok")
PY
)"
[ "$P13" = "ok" ]
check "p13-default-branch-policy: base binds from defaultBranchRef, head_oid is checked, then the exact scan line (${P13:-no region})" "$?"
anchor_check_flat "$RV" rvm-progress-secscan 'never the PR.s .baseRefName.' "p13-default-branch-policy: prose refuses baseRefName"

# p15: auto-pilot binds a resume only on an equal caller_run_id.
P0="$AP/references/phases/phase-0-lock-resume.md"
anchor_check_flat "$P0" ap-step10-skill-resume 'gi-progress\.py --list' "p15-caller-run-id: Step 1.0 lists the records"
anchor_check_flat "$P0" ap-step10-skill-resume '.caller_run_id. equals the .run_id.' \
  "p15-caller-run-id: Step 1.0 binds only records whose caller_run_id equals this run's run_id"
anchor_check_flat "$P0" ap-step10-skill-resume 'null or different .caller_run_id.* stays unbound' \
  "p15-caller-run-id: a null or different stamp stays unbound"
anchor_check_flat "$P0" ap-step10-skill-resume 'whatever .compaction\.enabled. says' \
  "p15-caller-run-id: the listing does not depend on compaction.enabled"
# #611: one prompt file per spawn, so each file is that spawn's whole prompt.
RES_PROMPT="$(cat "$AP/references/prompts/resolver.md" 2>/dev/null || true)"
REV_PROMPT="$(cat "$AP/references/prompts/reviewer.md" 2>/dev/null || true)"
for which in RES_PROMPT REV_PROMPT; do
  block="${!which}"
  printf '%s\n' "$block" | grep -qF 'resume: {resume}' && printf '%s\n' "$block" | grep -qF 'run_id: {run_id}' \
    && printf '%s\n' "$block" | grep -qE 'pass --resume only when' \
    && pass "p15-caller-run-id: the ${which%_PROMPT} spawn prompt carries resume: {resume} and run_id: {run_id}" \
    || fail "p15-caller-run-id: the ${which%_PROMPT} spawn prompt lacks resume/run_id lines"
done
anchor_check_flat "$RS" rs-0j-restore 'nulls the stamp' "p15b-restamp-on-resume: the resolver states the restamp rule"
anchor_check_flat "$RV" rvm-progress-resume 'nulls the stamp' "p15b-restamp-on-resume: the reviewer states the restamp rule"

# p16: the prose restores the premise ledger as failures only.
anchor_check_flat "$RS" rs-0j-writes 'revision is never written' \
  "p16-premise-revisions-never-restored: step 0j writes the ledger's failures, never a revision"
anchor_check_flat "$RS" rs-0j-monotone 'failures only.*revisions: \[\]' \
  "p16-premise-revisions-never-restored: step 0j restores failures only, revisions: []"
anchor_check_flat "$RS" rs-premise-reset 'failures only, with .revisions: \[\]' \
  "p16-premise-revisions-never-restored: step 4's resume paragraph restores failures only, revisions: []"

# p17: the write that pins research re-sends the post-0d updatedAt in the same
# cell — never 0c's pre-0d value, which a resume's live 0a can never match.
anchor_region "$RS" rs-0j-writes > "$TMP/writes-region.txt" 2>/dev/null || true
P17="$(python3 - "$TMP/writes-region.txt" <<'PY'
import sys
rows = [l for l in open(sys.argv[1], encoding="utf-8").read().splitlines() if l.startswith("|")]
cells = [c for r in rows for c in r.split("|") if "`research`" in c]
if len(cells) != 1:
    print(f"{len(cells)} research cells"); sys.exit()
cell = cells[0]
if '"issue_updated_at": "<updatedAt after 0d>"' not in cell:
    print("no post-0d issue_updated_at"); sys.exit()
if "0a's updatedAt" in cell:
    print("pins 0a's pre-0d updatedAt"); sys.exit()
print("ok")
PY
)"
[ "$P17" = "ok" ]
check "p17-research-pin-post-normalize: the research write carries issue_updated_at after 0d (${P17:-no region})" "$?"
anchor_check_flat "$RS" rs-0j-writes 'same patch.*0d.s re-fetch' \
  "p17-research-pin-post-normalize: the value is 0d's re-fetch, sent in the same patch as research"

# p683: the plan paragraph and the Step 4 row show the nesting the script takes.
anchor_check_flat "$RS" rs-0j-writes '`plan\.selected` carries the selected option.s `number`, `name`, `summary`[^.]*`files_to_modify`[^.]*`files_to_create`[^.]*`test_strategy`, `complexity` and `risk`\.' \
  "p683d-doc-nesting: the selected option's fields are members of plan.selected"
anchor_check_flat "$RS" rs-0j-writes '`risk`\. At the `plan` level: [^.]*`rejected`[^.]*`overall_complexity`[^.]*`overall_risk`[^.]*`sensitive`[^.]*`criteria_covered`[^.]*`criteria` list' \
  "p683d-doc-nesting: rejected, the overall fields, sensitive and both criteria fields sit at the plan level"
P683="$(python3 - "$TMP/writes-region.txt" <<'PY'
import re, sys
rows = [l for l in open(sys.argv[1], encoding="utf-8").read().splitlines() if l.startswith("|")]
cells = [c for r in rows for c in r.split("|") if "premise_ledger" in c or "open_findings" in c]
if len(cells) != 1:
    print(f"{len(cells)} cells name the qa lists"); sys.exit()
if not re.search(r'`\{"qa": \{[^`]*"premise_ledger": \[\{"kind": "failure"[^`]*"open_findings"[^`]*\}\}`', cells[0]):
    print("premise_ledger and open_findings are not inside one qa object"); sys.exit()
print("ok")
PY
)"
[ "$P683" = "ok" ]
check "p683e-doc-nesting: the Step 4 row shows premise_ledger and open_findings inside qa (${P683:-no region})" "$?"

# p18: a k = 4 resume skips Step 3, the only producer of the provenance records.
anchor_check_flat "$RS" rs-0j-gates '.k. = 4.*no \*Test Integrity\* record.*commit messages' \
  "p18-k4-provenance: at k = 4 the reviewer gets no Test Integrity record and checks the plan and commit messages"
anchor_check_flat "$RS" rs-0j-gates 'not restored \(resumed at QA\).*.unverified.' \
  "p18-k4-provenance: the PR body reads not restored (resumed at QA), its criteria unverified"
anchor_check_flat "$RS" rs-0j-gates 'not restored \(resumed at Deliver\)' \
  "p18-k4-provenance: k = 5 still reads not restored (resumed at Deliver)"

# p20: the k = 2 row re-screens the pin's base_sha as a full SHA (0h condition 2).
anchor_check_flat "$RS" rs-0j-resume-table "conditions 2-5 hold for its .research_pin." \
  "p20-research-pin-screened: the k = 2 row requires 0h's conditions 2-5 for the research_pin"

# p21: a review killed before its cycle's Step 6 started re-runs that cycle, so a
# capped depth (trusted/light: min(1, cap)) can still finish; only a started
# Step 6 re-enters at cycle + 1. The mark stays 6 after any Step 6, so current
# picks the row.
anchor_region "$RV" rvm-progress-table > "$TMP/rv-table.txt" 2>/dev/null || true
P21="$(python3 - "$TMP/rv-table.txt" <<'PY'
import sys
text = open(sys.argv[1], encoding="utf-8").read()
rows = {}
for line in text.splitlines():
    if line.startswith("|"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        rows[cells[0]] = " ".join(cells[1:])
if "3-6" in rows:
    print("a 3-6 row re-enters every loop step at one cycle"); sys.exit()
if "3-5" not in rows or "6" not in rows:
    print("no separate 3-5 and 6 rows"); sys.exit()
if "cycle + 1" in rows["3-5"]:
    print("the 3-5 row re-enters at cycle + 1"); sys.exit()
if "restored `cycle`" not in rows["3-5"]:
    print("the 3-5 row does not re-run the restored cycle"); sys.exit()
if "cycle + 1" not in rows["6"] or "max-cycles path" not in rows["6"]:
    print("the 6 row lacks cycle + 1 and the max-cycles path"); sys.exit()
if "`current`" not in text:
    print("the table does not name current as the discriminator"); sys.exit()
print("ok")
PY
)"
[ "$P21" = "ok" ]
check "p21-reviewer-resume-cap: steps 3-5 re-run the restored cycle, only step 6 re-enters at cycle + 1 (${P21:-no region})" "$?"

# The rest of the contract (AC1-AC5).
anchor_check_flat "$RS" rs-progress '[Nn]ever satisfies or skips a safety gate' "S6a resolver SKILL: a record never satisfies or skips a safety gate"
anchor_check_flat "$RV" rv-progress '[Nn]ever satisfies or skips a safety gate' "S6b reviewer SKILL: a record never satisfies or skips a safety gate"
anchor_check_flat "$RV" rv-progress '.--review-only. keeps a separate record of its own' "S6c reviewer SKILL: --review-only keeps a separate record"
anchor_check_flat "$RV" rvm-progress 'A .--review-only. run keeps a record of its own' "S6c2 reviewer mechanics: the review-only record"
anchor_check_flat "$RV" rvm-progress-review-only 'add .--mode review-only. to every .gi-progress\.py. call.*never reads, replaces or clears a fix-mode record.*never edits, commits, pushes or merges.*always runs live' "S6c3 reviewer mechanics: the review-only record's own file and limits"
anchor_check_flat "$RS" rs-0j-resume-entry 'resume only when the record is the owner.s and idle.*equals the spawn prompt.s .run_id. under ./auto-pilot.,.*is null with no .run_id.; and .age_s. is over 600' "S6c4 resolver: the owner-bound auto default"
anchor_check_flat "$RS" rs-0j-resume-entry '.--no-resume.:\*\* never resume. Run .--clear., then a fresh run' "S6c5 resolver: --no-resume"
anchor_check_flat "$RS" rs-0j-resume-entry 'The auto default below never applies in a lane' "S6c6 resolver: a lane keeps its stricter rule"
anchor_check_flat "$RV" rvm-progress-resume 'resume only when the record is the owner.s and idle.*age_s. is over 600.*Otherwise the record is ignored' "S6c7 reviewer: the owner-bound auto default"
# The skill is split across its SKILL body and per-step references; assert on
# the package in reading order (tests/lib/flat.bash).
. "$(cd "$(dirname "$0")" && pwd)/lib/flat.bash"
grep -qE '^\| `/issue-resolver <N> --no-resume` \|' "$(skill_flat "$RS")" && grep -qE '^\| `/issue-pr-review <N> --no-resume` \|' "$RV/SKILL.md"
check "S6c8 both Invocation tables list --no-resume" "$?"
anchor_check_flat "$RS" rs-0j-gates '.tests_state. \*\*is never restored\*\*' "S6d tests_state is never restored"
anchor_check_flat "$RS" rs-0j-gates 'only when QA exited clean in this session' "S6e the marker and receipt only after a clean QA in this session"
grep -qF '**only when QA exited clean** in this session' "$(skill_flat "$RS")"
check "S6f resolver Step 5 keeps 'only when QA exited clean' and adds 'in this session'" "$?"
for effect in 'issue_edit' 'issue_comment' 'label_edit' '`push`' '`pr_create`' 'run_log'; do
  anchor_check "$RS" rs-0j-reconcile "$effect" "S6g resolver reconciles $effect"
done
anchor_check "$RS" rs-0j-reconcile 'gh pr list --head "\$branch_name" --state all --json' "S6h the PR-create reconcile is a live --json read"
anchor_check "$RS" rs-0j-reconcile 'backup comment' "S6i the comment effect is reconciled against 0a's comments"
for effect in '`push`' '`body_edit`' '`merge`'; do
  anchor_check "$RV" rvm-progress-reconcile "$effect" "S6j reviewer reconciles $effect"
done
anchor_check "$RV" rvm-progress-reconcile 'gh pr view \{N\} --json state,headRefOid' "S6k the merge reconcile is a live --json read"
anchor_check_flat "$RS" rs-0j-reconcile 'Every label edit in this skill is the .label_edit. row above; a new one must record an intent the same way' \
  "S6l resolver: the label rule — the claim's label_edit has its reconcile row (AC4 names label; #648)"
anchor_check_flat "$RV" rvm-progress-reconcile '[Nn]o label edit exists in this skill today; a future one must add an intent row here' \
  "S6m reviewer: the label rule"
anchor_check_flat "$RS" rs-0j-validate '[Nn]ever .cd. into it' "S6n a recorded worktree path never reaches cd"
anchor_check_flat "$RS" rs-0j-validate 'pwd -P' "S6o the worktree comparison is physical (pwd -P)"
anchor_check_flat "$RS" rs-0j-restore 'Resuming issue #\{N\} from step \{k\}/5' "S6p AC2: the resolver prints what it restored"
anchor_check_flat "$RV" rvm-progress-resume 'Resuming PR #\{N\} from step \{k\}/7' "S6q AC2: the reviewer prints what it restored"
anchor_check_flat "$RS" rs-0j-cleanup 'every terminal outcome' "S6r AC5: the resolver clears at every terminal outcome"
anchor_check_flat "$RV" rvm-progress-cleanup 'every Result' "S6s AC5: the reviewer clears at every Result"
grep -qE '^\| `/issue-resolver <N> --resume` \|' "$(skill_flat "$RS")"; check "S6t resolver Invocation lists --resume" "$?"
grep -qE '^\| `/issue-pr-review <N> --resume` \|' "$RV/SKILL.md"; check "S6u reviewer Invocation lists --resume" "$?"
for pair in "$RS/SKILL.md:references/steps/step-0j-progress-record.md" "$RS/SKILL.md:references/steps/step-0j-resume.md" \
            "$RS/SKILL.md:references/scripts/gi-progress.py" \
            "$RV/SKILL.md:references/progress-record-mechanics.md" "$RV/SKILL.md:references/scripts/gi-progress.py" \
            "$AP/SKILL.md:references/scripts/gi-progress.py"; do
  f="${pair%%:*}"; want="${pair#*:}"
  grep -qE "^(- \`)?${want//./\\.}(\`.*)?$" "$f" && [ -f "$(dirname "$f")/$want" ]
  st=$?  # captured before the label's command substitution resets it
  check "S6v $(basename "$(dirname "$f")") prechecks and bundles $want" "$st"
done
grep -qE '^\| `/auto-pilot --resume` \|.*progress record' "$AP/SKILL.md"
check "S6w auto-pilot --resume also resumes the in-flight skill from its progress record" "$?"
STEP53="$(anchor_span "$AP/references/phases/phase-5-merge.md" ap-step53-cleanup ap-step16-cache-update || true)"
printf '%s\n' "$STEP53" | grep -qE 'gi-progress\.py --clear --skill issue-resolver --number \{issue_number\}'
check "S6x auto-pilot's Step 5.3 clears the resolver record at the issue's terminal outcome" "$?"
printf '%s\n' "$STEP53" | grep -qE 'gi-progress\.py --clear --skill issue-pr-review --number \{pr_number\}'
check "S6y auto-pilot's Step 5.3 clears the reviewer record too" "$?"
NEWCTX="$(grep -rhoE '<!-- a:ctx-[a-z0-9-]+ -->' "$RS/references/steps/step-0j-progress-record.md" "$RS/references/steps/step-0j-resume.md" "$RV/references/progress-record-mechanics.md" 2>/dev/null || true)"
[ -z "$NEWCTX" ]; check "S6z the new files add no ctx- anchor" "$?"
# #559: step 0j is split. The file every run reads holds the write contract and
# the --read probe; everything a resume alone needs lives in step-0j-resume.md,
# which SKILL.md never tells a fresh run to read.
RS0J_RUN="$RS/references/steps/step-0j-progress-record.md"; RS0J_RESUME="$RS/references/steps/step-0j-resume.md"
for a in rs-0j-progress rs-0j-writes rs-0j-resume-entry rs-0j-cleanup; do
  grep -qF "<!-- a:$a -->" "$RS0J_RUN"; check "S6z1 the every-run 0j file keeps $a" "$?"
done
for a in rs-0j-validate rs-0j-restore rs-0j-resume-table rs-0j-coverage rs-0j-sensitive rs-0j-gates rs-0j-monotone rs-0j-reconcile rs-0j-trust; do
  grep -qF "<!-- a:$a -->" "$RS0J_RESUME" && ! grep -qF "<!-- a:$a -->" "$RS0J_RUN"
  check "S6z2 $a lives in step-0j-resume.md only" "$?"
done
grep -qF 'references/steps/step-0j-resume.md' "$RS0J_RUN"; check "S6z3 the every-run 0j file points a resuming run at step-0j-resume.md" "$?"
! grep -E 'step-0j-resume\.md' "$(skill_flat "$RS")" | grep -qiE 'step-0j-resume\.md[^.]*read it now|read `?references/steps/step-0j-resume\.md`? (now|first)'
check "S6z4 SKILL.md never tells a fresh run to read step-0j-resume.md" "$?"
[ "$(wc -c < "$RS0J_RUN")" -lt 8192 ]; check "S6z5 the every-run 0j file stays under 8 KB" "$?"

# The ADR records the reversal and answers each hazard (AC6).
grep -qE '^## Amendment — durable progress records \(#542\)$' "$ADR"; check "S7a ADR carries the #542 amendment section" "$?"
AMEND="$(awk '/^## Amendment — durable progress records/{on=1; next} on && /^## /{exit} on' "$ADR")"
for hazard in 'Stale records' 'Working directory' 'Worktrees' 'Read-back trust'; do
  printf '%s\n' "$AMEND" | grep -qE "^\| \*\*$hazard\*\* \|" \
    && pass "S7b the amendment's hazard table answers: $hazard" || fail "S7b the amendment's hazard table lacks: $hazard"
done
grep -qF '**An on-disk handoff record**' "$ADR" && grep -qiE 'reversed by #542' "$ADR"
check "S7c the rejected alternative is marked reversed by #542, its hazard text kept" "$?"
grep -qF 'gi-progress.py' "$ADR"; check "S7d the ADR names gi-progress.py" "$?"

echo ""
echo "  Passed: $PASS  Failed: $FAIL"
[ "$FAIL" -eq 0 ]
