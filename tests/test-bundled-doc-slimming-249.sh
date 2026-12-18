#!/usr/bin/env bash
# test-bundled-doc-slimming-249.sh — Bundled-doc slimming contract (issue #249)
#
# Acceptance criteria:
#  - AC1: no skill bundles a doc its runtime instructions never reference
#  - AC2: a resolver run no longer needs the full config schema to write a
#         run-log line (the run-log schema is its own runtime doc)
#  - AC3: total bundled-doc bytes across the built skills stay within budget
#  - AC4: init-template/config-schema parity + precheck drift guards still pass
#         (enforced by ./scripts/build.sh, which this test's fixtures assume ran)
#
# Usage: bash tests/test-bundled-doc-slimming-249.sh

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PASS=0
FAIL=0

# Measured after the issue #249 build: 467,132 bytes across the 7 built skills,
# down from 780,400 before. AC3 asked for a >=300KB drop, i.e. <=480,400 bytes.
#
# Raised to 500,000 in issue #252, which added ~16KB: the pre-commit security
# document and the naming-conventions document each gained the runtime contract
# for a shipped script (exit codes, degrade path, invocation), and those two
# docs are bundled into 2 and 5 skills respectively. That is content the skills
# execute, not content they merely carry.
#
# Raised to 506,000 in issue #255, which added the QA handoff marker: +610 bytes
# to idd-methodology.md (the marker as a durable-memory field, inside the
# digested *Analysis Artifacts* section), +228 to terminal-style.md (one line of
# marker vocabulary beside `idd:normalized`), +11 to platform-github.md
# (`headRefOid` in the canonical `gh pr view` field list). All three are bundled
# into 7 skills, so 849 authored bytes cost 5,943 here — and 5,943 is what the
# raise is for, measured, not estimated. Two things paid for part of it first:
# the marker prose deliberately names no `resolve.*` key inside
# /issue-pr-review (one mention would have pulled that whole config-schema
# section into its per-skill excerpt: +4,298 bytes, five times the change
# itself), and the *Analysis Artifacts* paragraph that restated #254's
# freshness predicate — a predicate it points at as living in one place — was
# compressed to the pointer.
#
# The raise deliberately restores the headroom that existed before, ~2.1KB, and
# does not widen it: this line is a ratchet, and the next addition should have
# to justify itself exactly as hard as this one did.
#
# Raised to 508,900 in issue #256, which added the *Caller-supplied context
# payloads* section to shared-agent-conventions.md — the single home of the rule
# that a caller-supplied payload field may gate duplicated work but never a
# safety gate, plus that document's exclusion list. Measured, not estimated:
# 1,960 authored bytes, which land as 1,971 in each bundled copy — the section
# cites docs/terminal-style.md once and the build rewrites that token to
# references/docs/…, +11 — bundled into 2 skills (auto-pilot, issue-resolver)
# = +3,942. Two smaller rows ride along: +11 to platform-github.md, bundled into
# 7 skills = +77; and +123 to config-schema.md — the adaptive_effort row (+96,
# carried by 3 excerpts) and the adaptive_depth row (+27, carried by 3) now
# disclosing the four #256 behaviours they switch off — = +369.
# Total +4,388 measured, from 504,224 to 508,612. That is content
# the skills execute: every #256 injection site points at the conventions
# section instead of restating the rule, so the alternative was the same
# paragraph duplicated across five files and drifting.
#
# One trap paid for part of it first, in the same shape #255 documented: the
# resolver's new triage prose originally spelled the artifact path
# `.idd/triage.json`, and _config_sections_used in scripts/build.py reads
# `triage.json` as a `triage.<key>` config reference — pulling the entire
# `triage` config section into the resolver's per-skill excerpt for +1,194
# bytes, none of which the resolver reads. The prose now names the triage graph
# without its filename; the researcher agent, which performs the read, still
# carries the exact path.
#
# The raise leaves 288 bytes of headroom, against the 1,776 that existed on main
# under the 506,000 line — this ratchet is tighter than the one it replaces, not
# a restored margin. The next addition does not fit without compressing
# something first, which is the whole point of the line.
#
# What the guard is actually for is unchanged and still has a wide margin:
# reinstating one whole document across the skills that excerpt it costs on the
# order of 165KB (config-schema.md is 27.5KB x 6 non-init skills), so a
# regression of that shape fails this assertion by more than 3x the headroom.
# Raised to 512,029 in issue #257, which documents three new `.idd/`
# artifacts — `run-state.json`, `run.lock`, `last-run-report.md` — and the
# carve-out saying they are machine-local and gitignored, contradicting the
# blanket "the directory should be committed" line directly above them. Measured,
# not estimated: config-schema.md is the only bundled doc that grew, by 447
# authored bytes, and it ships to 7 skills = +3,129 measured across the bundle,
# 508,612 -> 511,741 (excerpts differ, so this is the measured total, not
# 447 x 7). It is the only raise in the change: the run
# lock, the resume gate and the checkpoints are all documented in auto-pilot's
# own references/, which this budget does not cover.
#
# Compression paid for most of it first, in this same document, exactly as the
# failure message below asks. The first draft cost +1,556 authored bytes
# (+10,604 here) with one table row per artifact and a nine-line carve-out; it
# now costs 447, because the three artifacts share **one** row that points at
# `references/preflight.md` and `references/phases.md` for the lock mechanics
# rather than restating the TTL, the pid rule and the O_EXCL create in a
# document 7 skills carry. Four neighbours were compressed to the same standard
# on the way past: the `runs.jsonl` row (which restated the single-writer rule
# its own subsection already owns), that subsection, the model-suggestion
# blockquote, and the section intro. The budget holds the 288 bytes of headroom
# that preceded it, byte for byte — 511,741 + 288 — so the ratchet is not
# widened and the next addition still has to compress something first.
#
# Issue #258 merged into that line without moving it. Both branches had
# compressed the SAME prose in this document to pay for their own additions, so
# the merge kept one payment and both sets of additions — #258's two
# `autopilot.*` keys plus its `/auto-pilot` writer note on `triage.json`, +2,140
# measured across the bundle against 288 bytes of headroom. The overrun was paid
# the way this message asks, by compressing the `.idd/` section again rather
# than by raising the line: 512,222 -> 512,012, and the ratchet still holds.
# Issue #309's review fixes moved it again without raising it. Two additions to
# the `.idd/` section: the `run-state.json` row now names `/issue-resolver`
# as a writer (`borrowed_skills` only), and the carve-out bullet regained the
# `commit the directory (project state, not secrets)` rule that 34b56a0's own
# compression had deleted. Both were paid for inside the same section — the
# carve-out bullet dropped the repeated `src/shared/scripts/` path and the row
# dropped the `Machine-local` the bullet already states: 512,100 -> 512,023.
# The line does not move; six bytes of headroom remain.
#
# Issue #454 is the second raise, and again a measured one. It adds a whole new
# top-level `agents` section: 24 keys (2 knobs x 11 roles + `default`) that the
# Full Schema fence must list one per line, because gi-config derives its
# defaults — and its unknown-role rejection — from that fence. The section is
# named by no skill yet, so only /init-idd (which keeps the schema whole)
# carries it: the cost is paid once, not 7 times. The first draft measured
# +1,921; compressing its own comment block, map labels and Defaults Table rows
# brought it to +1,396, of which the bare key lines alone are ~700. Nothing
# else in the bundle grew. The line moves by exactly that — 512,023 + 1,402 =
# 513,425 measured — and keeps the same six bytes of headroom, so the ratchet
# is not widened.
#
# Issue #455 is the third raise, and its acceptance criteria are the cost. It
# requires (a) a new runtime doc, agent-overrides.md, bundled into each of the
# six spawning skills, and (b) each of those skills to name the `agents`
# section, so the excerpt #454 paid for once is now carried six more times.
# Neither can be excerpted away: (a) is one rule with one home, read whole at
# every spawn; (b) is the key list gi-config derives its defaults from.
# Measured: 6 x 2,273 (the doc, compressed from a 3,020-byte first draft)
# + 6 x 1,377 (the `agents` excerpt) + 1,152 (the two URL pointers in
# shared-agent-conventions.md and agent-model-effort.md, across 6 bundled
# copies) = 23,052 itemised, +23,058 in total (six bytes were not itemised).
# The delta is taken on the measured total, not on the old BUDGET line:
# 513,425 + 23,058 = 536,483 measured; the line keeps the same six bytes of
# headroom, so the ratchet is not widened. (Issue #462 corrected this
# arithmetic; BUDGET itself was right and did not move.)
#
# Issue #467 is the fourth raise. Its first AC needs a new optional run-log
# field, `phases`, documented in run-log-schema.md, which ships to 2 skills
# (auto-pilot, issue-resolver). The field row, a `phases` example on one
# example line and the two telemetry lists cost +293 per copy; compressing the
# doc's intro and rotation prose paid back 101, leaving +192 per copy. Measured
# 536,471 before (536,489 was 18 over the measured total, not six) + 2 x 192
# = 536,855; the line keeps six bytes of headroom, so the ratchet is not widened.
#
# Issue #502 is the fifth raise: a new public skill, /plan-to-issues, moved in
# from luongnv89/skills. Its closure is the floor every skill pays —
# config-schema.md (required by gi-config.py's `gi-requires`; excerpted to
# `platform`), platform-github.md (pulled in by that excerpt) and
# terminal-style.md. idd-methodology.md was deliberately left unbundled (an
# absolute URL instead), saving ~11 KB. Measured 536,855 + 14,657 = 551,512;
# the line keeps six bytes of headroom, so the ratchet is not widened.
#
# Issue #516 is the sixth raise. The GitHub driver catalog must name the merge
# identity operation and the guarded squash-merge every merge site now runs
# (`--match-head-commit`, live base ancestry, never `baseRefOid`). platform-
# github.md ships to all 8 skills, so its +469 bytes cost 8 x 469 = 3,752 —
# measured 551,512 + 3,750 = 555,262. Issue #515, in the same PR, adds one
# clause to idd-methodology.md's digested QA-handoff sentence (the marker is
# trusted only beside a revision receipt): +700 across its bundled copies, so
# 555,262 + 700 = 555,962; the line keeps six bytes of headroom, so the
# ratchet is not widened.
#
# Issue #523 is the seventh raise. Its AC needs the verification-recipe
# contract (base-ref source, per-consumer auto opt-in, owned-only lifecycle,
# evidence store, verdict handling) in its one shared home, ui-review.md, which
# ships to 2 skills (issue-resolver, issue-pr-review). The schema itself lives
# in gi-recipe.py's docstring, not here. A 3,560-byte first draft was cut to
# 2,066, and the browser leg's duplicated report-only paragraphs paid back 694
# more, leaving +1,372 per copy: measured 555,962 + 2,744 = 558,706; the line
# keeps six bytes of headroom, so the ratchet is not widened.
#
# Issue #524 is the eighth raise. Its AC needs the correction-to-enforcement
# gate (detect recurring corrections, deduplicated proposals, human approval
# before any skill edit, reproducing negative + guard at landing) in its one
# shared home, shared-agent-conventions.md, which ships to 2 skills
# (auto-pilot, issue-resolver). The procedure and ledger schema live in the
# unbundled project doc docs/correction-guards.md, not here. A 1,303-byte
# first draft was cut to 1,047: +1,047 x 2 = +2,094; the reader-list clause in
# run-log-schema.md adds +14 x 2 = +28. Measured 558,706 + 2,122 = 560,828;
# the line keeps six bytes of headroom, so the ratchet is not widened.
#
# The ninth raise is post-merge cleanup: after a merge, remove the merged
# branch and its clean worktrees and switch to the updated base. Its contract
# (the gi-postmerge answer table, the no-force guarantees, and the manual
# procedure every script call degrades to) lives in one new runtime doc,
# post-merge-cleanup.md, shipped only to the 2 skills that merge (auto-pilot,
# issue-pr-review). A first draft in sync-conventions.md would have shipped to
# 6 skills, so it was moved out. An adversarial review then added the safety
# rules a manual run must keep too (only this run's stash is popped, ignored
# files and mid-operation checkouts are kept, fork heads match by SHA), so the
# doc ends at +4,061 per copy: measured 560,828 + 8,122 = 568,950. Review of
# that draft (issue #535) made the manual path keep the script's promises:
# untracked files found even under status.showUntrackedFiles=no and deleted
# only on the user's yes (never in auto mode), locked and mid-operation
# worktrees skipped, a conflicting stash pop named. +1,063 per copy: measured
# 568,950 + 2,126 = 571,076; the line keeps six bytes of headroom, so the
# ratchet is not widened. The same review grows the two merging skills'
# bundles (auto-pilot +1,594, issue-pr-review +1,720 in scripts/skill-budgets.json:
# this doc, the reconciled `--delete-remote` command forms, the confirm prompt).
# auto-pilot then grows +424 more (to 422,586): its parallel-lane Step 5.3
# removes a lane worktree only when `status --porcelain --untracked-files=all
# --ignored` is empty, else keeps it as blocked_dirty. No bundled doc changes.
# A last review round bound the user's yes to the file list shown (a digest
# passed back as `--remove-worktree PATH=DIGEST`; the manual path re-lists
# before removing), names nested git repos, and puts the lane's lock and
# in-progress checks in code: the doc +272 per copy, measured 571,076 + 544 =
# 571,620; auto-pilot +596 (to 423,182), issue-pr-review +583 (to 285,652).
# The line keeps six bytes of headroom, so the ratchet is not widened.
#
# Issue #540 is the tenth raise (2026-10-21): context-threshold compaction.
# Every skill needs the contract (signal rule, actions by mode, the /compact
# composition rule, the disabled clause), so its one runtime doc,
# context-threshold.md, ships to all 8 skills. A 3,587-byte first draft was cut
# to 3,201, so it costs 3,306 per copy with the generated header: +26,448. The
# `compaction` section rides in all 8 config-schema.md copies (fence block,
# three Defaults rows, one Validation line; terser comments cut it from ~1,150
# to 969 per excerpt, 1,053 in init-idd's full copy with the Section Map):
# +7,836. Main measured 571,052 (the #537 rename had shrunk it from 571,620
# without moving the line), so 571,052 + 26,448 + 7,836 = 605,336; the line
# keeps six bytes of headroom, so the ratchet is not widened.
#
# Issue #549 is the eleventh raise (2026-11-12): auto mode takes the printed
# default. auto-mode.md gains the one exception table every auto gate is held
# to, the never-closes-an-issue rule (scoped: a merged PR's `Closes #N` still
# closes; dependents stay blocked) and the gate-marker rule; a first draft of
# +1,724 per copy was cut to +817, shipped to its 3 skills: +2,451.
# run-log-schema.md's `skipped_reason` row names the resolver's default-No
# stops (+104 in 2 copies) and pre-commit-security.md's digest +6 in 2 copies:
# +220. Main measured 604,532, so 604,532 + 2,671 = 607,203; the line keeps six
# bytes of headroom, so the ratchet is not widened.
#
# Issue #553 is the twelfth raise (2026-11-12): a readiness gate before an
# unattended resolve. idd-methodology.md gains *Issue Readiness*, the one home
# of the rule triage, the auto-pilot pick and the resolver all apply. It is an
# optional digest section, so only the 3 skills that name it pay for it: a
# 1,089-byte first draft was cut to 893 per copy, +2,679. run-log-schema.md
# names `needs_clarification` and the resolver's `partial` for an issue not
# ready, +57 in 2 copies: +114. Main measured 607,144, so 607,144 + 2,793 =
# 609,937; the line keeps six bytes of headroom, so the ratchet is not widened.
#
# Issue #584 is the thirteenth raise (2026-11-12): the epic #547 review
# follow-ups. run-log-schema.md scopes the deferred-row exclusion to `Refs #N`
# PRs (+121 in 2 copies); idd-methodology.md's *Issue Readiness* states the
# triage order and the wrapped/sub-heading marker rule (+132 in 3 copies);
# shared-agent-conventions.md's confidence scale exempts constraint findings
# (+150 in 2 copies); config-schema.md names the exemption and the any-mode
# merge gate (+130 in 3 copies): +1,328. Main measured 609,939, so 609,939 +
# 1,328 = 611,267; the line keeps six bytes of headroom, so the ratchet is not
# widened.
#
# Issue #562 is the fourteenth raise (2026-11-12): the run log records what a
# run cost and what produced it. run-log-schema.md gains five field rows
# (`tokens`, `agents`, `model`, `effort`, `skill_version`), the cost fields on
# one example line, the *Footer agreement* rule and the fields in the
# single-writer and batch fan-out lists: +902 per copy, shipped to its 2
# skills (auto-pilot, issue-resolver): +1,804. Main measured 611,252, so
# 611,252 + 1,804 = 613,056; the line keeps six bytes of headroom, so the
# ratchet is not widened.
#
# Issue #566 is the fifteenth raise (2026-11-13): the build now fails on a
# `gh` form in src/ with no row in the Operation catalog, so the catalog gains
# three rows for the nine forms the skills already used (auth, default repo,
# labels, CI run log, update-branch): +284 per digest copy, shipped to all 8
# skills: +2,272. Main measured 613,056, so 613,056 + 2,272 = 615,328; the
# line keeps its six bytes of headroom, so the ratchet is not widened.
#
# Issue #648 is the sixteenth raise (2026-11-19): the plan-and-claim protocol
# adds one runtime doc, docs/plan-and-claim.md (7,037 bytes per copy, shipped to
# its 2 skills: issue-analysis, issue-resolver), and the new `resolver` config
# section in each config-schema excerpt that names it. HEAD measured 602,490;
# the measured total is now 620,864 (+18,374), and the line keeps its six bytes
# of headroom, so the ratchet is not widened. Its QA fixes (released claims,
# non-writer markers, an unreadable login) grow that doc by 2,312 bytes per
# copy: 620,864 + 4,624 = 625,488, again with six bytes of headroom. The
# second QA cycle (superseded plans, a killed release, the symmetric
# tie-break) adds 409 bytes per copy: 625,488 + 818 = 626,306, six to spare.
# The third (closing a dead run's marker before its label goes, release on
# an adopted PR) adds 460 per copy: 626,306 + 920 = 627,226, six to spare.
#
# Issue #539 is the seventeenth raise (2026-11-20): the secret-value rule's
# `sk-` alternative gains a token boundary, so both ERE copies in
# docs/pre-commit-security.md grow and one Behavior Notes bullet says why:
# +237 bytes per digest copy, shipped to its 2 skills (issue-pr-review,
# issue-resolver): +474. HEAD measured 627,222, so 627,222 + 474 = 627,696;
# the line keeps its six bytes of headroom, so the ratchet is not widened.
#
# Issue #667 is the eighteenth raise (2026-11-22): every resolver PR body
# carries one Verification line, so docs/idd-methodology.md's durable-memory
# digest section gains one sentence (+151 bytes, shipped to 7 skills: +1,057)
# and docs/naming-conventions.md's PR body example gains the bullet (+82
# bytes, shipped to 4 skills: +328). HEAD measured 627,694, so
# 627,694 + 1,385 = 629,079; six bytes of headroom keep the ratchet as tight.
#
# Issue #666 is the nineteenth raise (2026-11-23): a real problem on an
# untouched line is reported as pre-existing instead of being scored 0, so
# docs/shared-agent-conventions.md's *Confidence scale* drops "pre-existing"
# from score 0 and gains a sentence deferring to the reviewer's own
# *Pre-existing* rule, plus one keeping a problem the diff causes on an
# untouched line an ordinary finding (+301 bytes, shipped to 2 skills: +602).
# HEAD measured 629,681; six bytes of headroom keep the ratchet as tight.
#
# Issue #659 is the twentieth raise (2026-11-23): /issue-pr-review now reads
# its gates from the default branch through `gi-config.py --ref`, and
# config-schema.md says so in a two-line comment on the `review` section,
# where the excerpt carries it only to the 3 bundles that name `review.*`
# (auto-pilot, init-idd, issue-pr-review) rather than all 8 through Config
# Loading Flow: +151 bytes per copy, +453. HEAD measured 629,681, so
# 629,681 + 453 = 630,134; six bytes of headroom keep the ratchet as tight.
#
# Issue #670 is the twenty-first raise (2026-11-24): the run log records which
# review rules produced findings, so run-log-schema.md gains the `rules_hit`
# field row and names it in the single-writer list: +230 bytes per copy,
# shipped to its 2 skills (auto-pilot, issue-resolver): +460. HEAD measured
# 630,134, so 630,134 + 460 = 630,594; six bytes of headroom keep the ratchet
# as tight.
#
# Issues #708 and #709 are the twenty-second raise (2026-12-05):
# platform-github.md driver rule 1 now names the data-reading gh forms that
# must carry --json and the exempt ones, and terminal-style.md's Error Format
# says To fix: is required and Docs: optional. Both docs ship to every skill.
# HEAD measured 628,746 and this change measures 630,792 (+2,046); six bytes
# of headroom keep the ratchet as tight.
#
# Issue #723 is the twenty-third raise (2026-12-07): config-schema.md's
# `triage.route.label` row says the key also writes the route's ask, 16 bytes
# in each of the 6 copies that keep the row. HEAD measured 630,792 and this
# change measures 630,888 (+96); six bytes of headroom keep the ratchet as
# tight.
#
# Issue #724 is the twenty-fourth raise (2026-12-08): the run log records the
# PR review's first verdict for the first-pass rate, so run-log-schema.md gains
# the `first_review` field row: +315 bytes per copy, shipped to its 2 skills
# (auto-pilot, issue-resolver): +630. HEAD measured 630,888, so
# 630,888 + 630 = 631,518; six bytes of headroom keep the ratchet as tight.
#
# Issue #725 is the twenty-fifth raise (2026-12-11): the split size is a new
# config key, `resolve.split_at`. Its schema entry, Defaults Table row and
# section-map node cost 294 bytes per copy, shipped to the 3 skills whose
# excerpt keeps the `resolve` section (auto-pilot, init-idd, issue-resolver):
# +882. run-log-schema.md names the new `skipped_reason` value `split`,
# 9 bytes in each of its 2 copies: +18. HEAD measured 631,518, so
# 631,518 + 900 = 632,418; six bytes of headroom keep the ratchet as tight.
#
# Issue #726 is the twenty-sixth raise (2026-12-13): the graduation threshold
# is a new config key, `autopilot.graduate_after`. Its schema entry and
# Defaults Table row cost 324 bytes per copy, shipped to the 2 skills whose
# excerpt keeps the `autopilot` section (auto-pilot, init-idd): +648. HEAD
# measured 632,299, so 632,299 + 648 = 632,947; six bytes of headroom keep
# the ratchet as tight.
#
# Issue #755 is the twenty-seventh raise (2026-12-16): the repo's own risk
# rules are a new config section, `risk`. Its schema block ships to the 3
# skills whose excerpt keeps the `risk` section (init-idd, issue-pr-review,
# issue-resolver), its Defaults Table row and Section Map entry to init-idd,
# and run-log-schema.md's `break_glass` row and `break_glass_merged` outcome
# to its 2 copies. This tree measures 636,559; six bytes of headroom keep the
# ratchet as tight. Fix round 1 of #755 adds to the same blocks: the glob
# normalisation, the area-glob total, the verification-config protection, the
# label-word rule and break_glass's merge-rows-only rule (+516), so this tree
# measures 637,075 and the budget is 637,081. Merging main brings it to
# 637,055. To fit the 2% release cap, the `risk` block's glob syntax and limits
# moved to docs/skills.md, leaving a pointer (-207 in each of the 3 copies):
# this tree measures 636,434, and the budget is lowered to 636,440.
BUDGET=636440

pass() { echo "  ✓ $1"; PASS=$((PASS + 1)); }
fail() { echo "  ✗ $1"; FAIL=$((FAIL + 1)); }

echo "◆ Bundled-doc slimming tests (issue #249)"
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"

# ── AC1: no bundled doc without a runtime reference ──────────────────────────
# The build prints a ⚠ for every bundled doc a skill mentions only in its
# *Additional Resources* index or *Bundled dependency precheck* fence. A clean
# build is the assertion.
BUILD_LOG="$(mktemp)"
trap 'rm -f "$BUILD_LOG"' EXIT
if python3 "$REPO_ROOT/scripts/build.py" --out "$(mktemp -d)" --no-root-skills \
    >"$BUILD_LOG" 2>&1; then
  pass "AC1: build succeeds (closure, parity, and precheck-drift guards pass)"
else
  fail "AC1: build failed"
  sed 's/^/    /' "$BUILD_LOG" | head -10
fi
if grep -q "but no runtime instruction references it" "$BUILD_LOG"; then
  fail "AC1: a skill bundles a doc no runtime instruction references"
  grep "but no runtime instruction references it" "$BUILD_LOG" | sed 's/^/    /'
else
  pass "AC1: every bundled doc is referenced by a runtime instruction"
fi

# A doc reachable only through a shared agent must not be bundled: emitted agent
# prompts render their references as absolute repo URLs (issue #245), so the
# bundled copy would be unreferenceable.
if [ -f "$REPO_ROOT/skills/issue-triage/references/docs/shared-agent-conventions.md" ]; then
  fail "AC1: issue-triage bundles an agent-only doc (shared-agent-conventions.md)"
else
  pass "AC1: agent-only docs are not bundled into skills that never cite them"
fi

# ── AC2: run-log schema is its own runtime doc ───────────────────────────────
RUNLOG="$REPO_ROOT/docs/run-log-schema.md"
if [ -f "$RUNLOG" ]; then
  pass "AC2: docs/run-log-schema.md exists"
else
  fail "AC2: docs/run-log-schema.md missing"
fi
for skill in issue-resolver auto-pilot; do
  if [ -f "$REPO_ROOT/skills/$skill/references/docs/run-log-schema.md" ]; then
    pass "AC2: $skill bundles the run-log schema"
  else
    fail "AC2: $skill does not bundle the run-log schema"
  fi
done
# The resolver's run-log instructions must point at the small doc, not the schema.
REPORTS="$REPO_ROOT/src/skills/issue-resolver/references/run-log-fields.md"
if grep -q 'docs/run-log-schema.md' "$REPORTS" && \
   ! grep -q 'docs/config-schema.md' "$REPORTS"; then
  pass "AC2: resolver run-log fields derive from run-log-schema.md, not config-schema.md"
else
  fail "AC2: resolver still routes run-log field derivation through config-schema.md"
fi

# ── AC3: bundled-doc byte budget ─────────────────────────────────────────────
TOTAL=0
while IFS= read -r f; do
  size=$(wc -c < "$f" | tr -d ' ')
  TOTAL=$((TOTAL + size))
done < <(find "$REPO_ROOT/skills" -path '*/references/docs/*.md')
if [ "$TOTAL" -le "$BUDGET" ]; then
  pass "AC3: bundled-doc bytes within budget ($TOTAL ≤ $BUDGET)"
else
  fail "AC3: bundled-doc bytes over budget ($TOTAL > $BUDGET) — a doc is being bundled whole again"
  echo "    Every byte added to a doc under docs/ is paid once per skill that"
  echo "    bundles it: config-schema.md ships to 7, naming-conventions.md to 5."
  echo "    One added line is therefore 5-7 added lines here. Raising BUDGET is"
  echo "    not the fix — issue #249's AC3 asked for a >=300,000-byte cumulative"
  echo "    reduction, and the line has already moved once (480,000 -> 500,000 in"
  echo "    #252). Compress prose in the doc you grew, or excerpt it per skill."
fi

# ── Per-skill config excerpts ────────────────────────────────────────────────
# /init-idd renders .idd.yml and keeps the whole schema; every other
# skill gets only the sections it names.
INIT_SCHEMA="$REPO_ROOT/skills/init-idd/references/docs/config-schema.md"
TRIAGE_SCHEMA="$REPO_ROOT/skills/issue-triage/references/docs/config-schema.md"
if grep -q '^autopilot:' "$INIT_SCHEMA"; then
  pass "excerpt: init-idd keeps the complete schema"
else
  fail "excerpt: init-idd lost a schema section it needs to render .idd.yml"
fi
if grep -q '^triage:' "$TRIAGE_SCHEMA" && ! grep -q '^autopilot:' "$TRIAGE_SCHEMA"; then
  pass "excerpt: issue-triage carries triage but not autopilot"
else
  fail "excerpt: issue-triage config excerpt is not scoped to the sections it reads"
fi
if grep -qF 'Per-skill excerpt (generated)' "$TRIAGE_SCHEMA"; then
  pass "excerpt: the excerpt links back to the complete schema"
else
  fail "excerpt: the excerpt does not tell the reader where the full schema is"
fi

# ── Methodology runtime digest ───────────────────────────────────────────────
DIGEST="$REPO_ROOT/skills/issue-resolver/references/docs/idd-methodology.md"
if grep -q '^## Analysis Artifacts and Durable Memory' "$DIGEST" && \
   ! grep -q '^## IDD vs Other Methodologies' "$DIGEST"; then
  pass "digest: idd-methodology keeps its normative sections and drops the narrative"
else
  fail "digest: idd-methodology digest content is wrong"
fi
# The authored documents are untouched — humans still read them whole.
if grep -q '^## IDD vs Other Methodologies' "$REPO_ROOT/docs/idd-methodology.md"; then
  pass "digest: the authored docs/idd-methodology.md is unchanged"
else
  fail "digest: the authored document lost content — only the bundled copy may be slimmed"
fi

echo ""
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"
echo "  Passed: $PASS"
echo "  Failed: $FAIL"

if [ "$FAIL" -gt 0 ]; then
  echo "  ✗ Bundled-doc slimming tests failed"
  exit 1
fi
echo "  ✓ Bundled-doc slimming contract holds"
exit 0
