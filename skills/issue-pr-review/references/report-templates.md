# Summary Report Templates

Templates for the Step 7 summary report and the step completion reports; SKILL.md's *Pipeline Overview* shows the inline tracker. SKILL.md keeps the contract short; this file holds the full templates.

The Step 7 summary always shows the **five review dimensions** explicitly so reviewers can see, at a glance, that a PR is being judged on more than just tests. A PR can pass tests and still fail on `traceability` or `acceptance_criteria` — those dimensions are reported with their own status line.

The five dimensions sit under the **Spec axis** (`acceptance_criteria`, `correctness`, `safety`) and the **Standards axis** (`traceability`, `maintainability`), a presentation grouping only (`verification-checks.md` → *Two-axis grouping — Spec vs Standards*): no per-axis verdict, and every dimension keeps its own line under its axis header.

## Review contract

Apply these rules to the Step 7 summary of **every** terminal outcome — a clean
PR, remaining issues, a merge, and a stop before Step 7. They change only the
human-facing summary: the report-back fields `/auto-pilot` reads (`result`,
`ci_status`, …), PR-body markers, and exit behavior are untouched.

1. **Result first.** The first row after the header is `Result:` with one status
   and the main finding or stop reason:
   - `PASS` — the loop-exit condition held (soft or strict, per
     `review.soft_pass`) with every CI and test leg satisfied by a real pass, a
     config skip, or a `qa_handoff = trusted` test skip (listed under
     *Uncertainty*, never as `✓ pass`). Say `clean; ready to merge` only when
     every criterion is `pass` and no dimension `partial` or `disabled`;
     otherwise name that gap (`{u} criteria unverified`). When an auto-merge
     follows, its `MERGED` or `BLOCKED (manual merge required)` block supersedes
     this row; otherwise (no merge under SKILL.md *Merge rule*) it is the
     final status.
   - `MERGED` — `PASS`, and the auto-merge succeeded.
   - `PARTIAL` — the loop exited with no finding left, but a leg was not
     verified: a CI failure held non-blocking by
     `review.ignore_ci_billing_failures`, CI still pending at the stop, or a
     degraded tool that left a check unevaluated. Never merged. A `trusted` test
     skip is not on this list: Step 4's own completion report reads
     `Result: PARTIAL`, but the summary carries that gap as *Uncertainty* and
     stays `PASS`. Nor is the *Config-change finding*.
   - `WARN (manual review recommended)` / `WARN (strict pass not reached)` —
     findings remain after the cycle cap, a stagnation stop, an AC or traceability hard-block, or a
     strict-pass blocker. Never merged.
   - `BLOCKED ({reason})` — the run stopped before a verdict, or the merge
     failed: a failed prerequisite or missing bundled dependency, invalid
     config, no PR or a closed PR, a `gi-secscan` block or stop, a merge
     conflict, or `BLOCKED (manual merge required)`.
2. **Evidence.** Name the checks that actually ran, with their observed result
   and the commit they ran on: the settings source (`origin/{base} @
   {base_sha7}` or `built-in defaults`), test count and `headRefOid` short SHA,
   the `gi-ci-wait` verdict and `ci_status`, the `gi-secscan` exit and
   `policy_source`, the PR-body re-read after a `Closes` edit, the *Bug proof*. Each class in
   the *Merge floor* classify's `observed` list prints as `{class} change ({paths})` and never
   changes the floor; an empty list prints nothing. Print `✓ pass` only
   for a check that ran and passed; print `○ skipped ({reason})` for one that did
   not run. Each remaining finding keeps its `[dimension]` tag and `file:line`.
   A resumed review adds `resumed from step {k}/7, cycle {c}`.
   End with the PR URL on its own line.
3. **Uncertainty.** Label what was inferred or not executed here: tests
   inherited from a `trusted` QA marker (run by `/issue-resolver`, not by this
   review); a skipped browser UI leg; a manual CI fallback; a `light` depth
   profile; acceptance criteria marked `unverified`; `sensitivity not verified`
   rows; reviewer findings, which are
   model judgments above `review.confidence_threshold`, not executed checks.
   Print `Uncertainty: none` only when every check ran here.
4. **Decision.** Print `Decision: No approval needed.` — the merge gates are
   configuration, not a prompt, and `--auto` runs never ask. Name the remaining
   user action separately on a `Next action:` row: merge the PR yourself
   (a `PASS` the *Merge rule* did not merge), fix the listed findings and re-run, or the
   `To fix:` command of a `BLOCKED` error.

Rows that a stop before Step 7 cannot fill are omitted, never invented: a
`BLOCKED` summary carries `Result`, `Evidence` (what ran before the stop),
`Uncertainty`, `Decision`, and `Next action` only.

### Format rule

The default is the static terminal summary below: the five dimension lines plus
at most `review.max_cycles` cycles of findings fit on one screen, and project
convention forbids terminal animation. Interactive filtering is therefore not
applicable; each finding already carries its dimension, `file:line`, and
severity beside its claim. When the user asks for another format (for example a
Markdown table to paste into a PR comment), render it from the same results and
keep the `Result`, `Evidence`, `Uncertainty`, and `Decision` rows. When the host
cannot render the requested format, say so and print the terminal summary.

### Config-change finding

After the dimension lines when *Config-change comparison* triggered; a
report-level finding, non-blocking, outside the soft-pass and strict note count:

```
  ⚠ Config change — report-level finding, non-blocking
    {key} — changed by this PR; base value in force
    keys could not be compared; the base branch's values are in force
```

## Summary — Clean PR

```
◆ PR Review: #{pr_number} (pass {N} — clean or the gap)
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄

  Result:            PASS — {main finding: "clean; ready to merge", or the gap}
  Script pre-pass:   ✓ lint/format auto-fixed ({auto_fixed} files)
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Review dimensions:
    Spec axis (satisfies acceptance criteria?):
      acceptance_criteria: ✓ pass ({n_pass}/{n_total} criteria pass)
      correctness:         ✓ pass
      safety:              ✓ pass
    Standards axis (follows project conventions?):
      traceability:        ✓ pass (Closes #{N}, commit ref, Decision Record, AC block, B1/squash: body passed at merge)
      maintainability:     ⚠ partial ({note_count} note-level findings)
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Tests:             ✓ pass ({count} passed)
  CI status:         ✓ pass ({checks_count} checks passed)
  Issues fixed:      ✓ {total_fixed} total across {cycles} cycles
  Issues noted:      ○ {note_count} (medium, not blocking)
  Pre-existing:      ○ {n} not caused by this PR (not blocking)
    ● [{category}] {description} ({file}:{line})
  Discovered issues:
    ✓ fixed in this run — {title} ({location})
    ✓ filed #{n} — {title}
    ○ already filed #{n} — {title}
    ○ not filed — {title} ({location}; {reason})
    ○ deferred — {title} ({location}; {reason})
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Evidence:          settings origin/{base} @ {base_sha7}; tests {count} passed @ {sha7}; CI {ci_status}; {class} change ({paths})
  Uncertainty:       {inherited/skipped/model-judged items, or "none"}
  Decision:          No approval needed.
  Next action:       {check the gap named on Result:, then} merge PR #{pr_number} (this run does not merge)

  {pr_url}
```

The `maintainability: partial` and `Issues noted` lines above are valid only when
`review.soft_pass: true`. With `review.soft_pass: false`, use the remaining-issues
summary below instead whenever a note or partial remains.

Print the `Pre-existing:` row, one line per finding, only when the final review
cycle's `pre_existing` is non-empty (`references/review-loop-mechanics.md`,
*Pre-existing findings*). It is never part of Remaining or the strict blockers.

Print the `Discovered issues:` block only when Step 7 listed a finding
(`references/discovered-issues.md`, *Report*): one line for every finding it
listed, with its number or its reason.

When Step 4 was skipped under `qa_handoff = trusted`, its `Result: PARTIAL` is
carried here rather than dropped — the `Tests:` line reports the skip and the
commit it is inherited from, never `✓ pass`:

```
  Tests:             ○ skipped (qa handoff @ {commit_sha_short})
```

## Summary — PR With Remaining Issues

```
◆ PR Review: #{pr_number} (pass {max} — issues remain)
┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄

  Result:            WARN (manual review recommended) — {n} blocking findings remain
  Review dimensions:
    Spec axis (satisfies acceptance criteria?):
      acceptance_criteria: ✗ fail ({n_fail}/{n_total} criteria fail, {n_unverified} unverified)
      correctness:         ⚠ partial ({N} issues)
      safety:              ✓ pass
    Standards axis (follows project conventions?):
      traceability:        ✗ fail — Closes #{N} missing
      maintainability:     ✓ pass
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Tests:             ✓ pass
  CI status:         ✓ pass
  Issues fixed:      ✓ {total_fixed} total across {max} cycles
  Pre-existing:      ○ {n} not caused by this PR (not blocking)
    ● [{category}] {description} ({file}:{line})
  Discovered issues:
    ✓ filed #{n} — {title}
    ○ already filed #{n} — {title}
    ○ not filed — {title} ({location}; {reason})
    ○ deferred — {title} ({location}; {reason})

  Remaining (grouped by axis):
    Spec axis:
      ● [acceptance_criteria] criterion 2: "{text}" — fail ({evidence})
      ● [correctness] {description} ({file}:{line}; also {locations}) ↺ {reopens}
    Standards axis:
      ● [traceability] PR body missing Closes #{N}
  ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
  Evidence:          settings origin/{base} @ {base_sha7}; tests {count} passed @ {sha7}; CI {ci_status}; {max} cycles run
  Uncertainty:       {unverified criteria, model-judged findings, skipped legs}
  Decision:          No approval needed.
  Next action:       fix the Remaining findings, then re-run /issue-pr-review {pr_number}

  {pr_url}
```

Each remaining finding keeps its `[dimension]` tag; the axis sub-headers only group them — a finding's blocking behavior comes from its dimension status, not its axis. The `traceability: fail` line is the one Standards-axis case where tests can be green and the PR is still blocked from soft-pass. A missing `Closes #N` always reports a traceability failure even if tests pass.

### Summary — Strict-pass blockers

When `review.soft_pass: false`, any remaining `action: "note"` finding or
`partial` dimension is a strict blocker even though it is not a fixer input. The
`Result:` row replaces the remaining-issues summary's first row:

```
  Result:            WARN (strict pass not reached)

  Remaining strict blockers:
    ● [maintainability] {description} — note (manual remediation required)
    ● [acceptance_criteria] {description} — partial (manual verification required)
```

Do not call this result clean or auto-merge it. Step 6 still delegates only
`action: "fix"` findings, so these blockers are reported rather than retried in a
non-productive fix loop.

## Summary — Human-Authored PR (Decision Record absent)

A human-authored PR (one not produced by `/issue-resolver`) usually has no Decision Record. That is `partial` traceability, not `fail` (*Traceability checks* in `references/verification-checks.md`):

```
  Review dimensions:
    Spec axis (satisfies acceptance criteria?):
      acceptance_criteria: ✓ pass ({n_pass}/{n_total} criteria pass)
      correctness:         ✓ pass
      safety:              ✓ pass
    Standards axis (follows project conventions?):
      traceability:        ⚠ partial — PR not produced by /issue-resolver;
                             Decision Record absent
      maintainability:     ✓ pass
```

Acceptance-criteria checks still apply at full strength — they do not relax for human PRs. `Closes #{N}` checks also still apply at full strength — a human PR missing the issue link still fails traceability, **unless** the PR matches the refactor/chore exemption described below.

## Summary — Merge-Method Binding Not Allowed, Tracker-Only, or Unverified

Traceability check 4 judges the repository against `review.merge_method` (`references/verification-checks.md` → *Traceability checks*). Anything but a pass is a **repository and config** finding, not a PR defect. The pass line names the binding — `B1/squash` or `B2/merge` — and its evidence: `body passed at merge` when IDD will merge, else `{field}: PR_BODY`. Check 4's notes print under it:

```
      traceability:        ✓ pass (Closes #{N}, commit ref, Decision Record, AC block, B2/merge: body passed at merge)
                             ○ a hand merge will not carry the PR body
                             (merge_commit_message: {value})
      traceability:        ✓ pass (…, B1/squash: squash_merge_commit_message: PR_BODY)
                             ○ a hand merge by {other} will not carry the PR body
```

`{other}` is `rebase`, or the other commit method and its `({field}: {value})`; one note each.

When check 4 reports the hand-merge `partial`, print it instead: `⚠ partial — hand merge will not carry the PR body ({field}: {value})`, then `To fix:  set review.auto_merge: true in .idd.yml, or use /auto-pilot in a mode that merges`.

When the repo does not allow the configured method, the dimension reports `partial`. The fix is a config edit; IDD never changes a repo setting:

```
    Standards axis (follows project conventions?):
      traceability:        ⚠ partial — merge method not allowed
                             (review.merge_method: {method}; repo allows {allowed})
      maintainability:     ✓ pass

  To fix:  set review.merge_method in .idd.yml to one of: {allowed}
```

When `review.merge_method` is `rebase`, no commit carries the PR body, so the dimension is `partial`, never `pass`:

```
    Standards axis (follows project conventions?):
      traceability:        ⚠ partial — tracker-only, no commit binding
                             (review.merge_method: rebase)
      maintainability:     ✓ pass

  To fix:  set review.merge_method in .idd.yml to one of: {carrying}
```

`{carrying}` is `squash`, `merge` or both — only what the repo allows. When it allows neither, print `  ○ This repo allows only rebase — it stays tracker-only` in place of the `To fix:` line.

When the strategy read does not answer — no `gh`, unauthenticated, 404, insufficient permission, or the field is absent — the wording names the reason and the status is still `partial`, never `pass`:

```
      traceability:        ⚠ partial — merge-method binding unverified ({reason})
```

All four partial lines are `note` findings, never handed to the fixer; `review.soft_pass` decides whether they block (check 4).

When `review.merge_method` is `squash` or `merge` and the merge-effective keyword set (raw body, no markdown strip) diverges from the markdown-aware PR-link set, append a `note` line naming the issues that will close at merge:

```
      traceability:        ⚠ partial — merge-effective closers differ from
                             the PR-link surface; will close at merge:
                             #{extra_ids}
```

Under `rebase` do not treat code-span or blockquote keywords as merge-effective; omit this divergence line.

## Summary — Refactor/Chore Exempt PR

A PR matching `review.traceability_exempt_labels` or `review.traceability_exempt_pattern` skips check 1 only (`references/verification-checks.md` → *Refactor/chore exemption*); checks 2-4 still run. Check 4 is the exception to the rendering below: a not-allowed, hand-merge, tracker-only, or unverified binding is a repository finding, not a PR one, so it holds the dimension at `partial` rather than being appended to an exempt `pass`.

```
  Review dimensions:
    Spec axis (satisfies acceptance criteria?):
      acceptance_criteria: ○ pass — none defined; manual review recommended
      correctness:         ✓ pass
      safety:              ✓ pass
    Standards axis (follows project conventions?):
      traceability:        ○ pass — exempt (refactor/chore PR; no Closes #N required)
      maintainability:     ✓ pass
```

The `acceptance_criteria` line shows the common no-linked-issue case; a linked issue's criteria still verify normally — the exemption never relaxes AC. Check 2-3 partials are appended inline:

```
    traceability:        ○ pass — exempt (refactor/chore PR; no Closes #N required);
                           no commit references #{N}
```

Log the matching mechanism (label name or pattern). Emptying both keys disables the exemption; an intentional `Refs #N` PR (*Intentional reference*) is not an exemption and still renders `○ pass — intentional reference (Refs #{N}; {k} AC deferred)`, its deferred criteria as `○ deferred`.

## Step Completion Reports

Every step ends with a completion report — the checkable bar that separates *the
step ran* from *the step succeeded*. Emit it right after the step's `[N/7]`
tracker line:

```
  [4/7] Test         ✓ 128 passed, 0 failed
    √ Suite passed   × Build clean
    Result: FAIL
```

Rules that make the report worth reading:

- `√` — the check passed. `×` — it did not. One entry per check the step actually
  validates. Checks are **gates that could have failed**, never restatements of a
  metric the tracker line already carries (files read, counts, option number) —
  restating those would report the same fact twice.
- `Result: PASS` — every check is `√`; continue.
- `Result: PARTIAL` — only non-blocking checks are `×`; continue, and carry the
  gap into the closing summary so it is never silently dropped.
- `Result: FAIL` — a blocking check is `×`; stop, or enter that step's defined
  failure path. In auto mode follow the step's documented auto behavior instead
  of prompting.
- A step may not be reported complete without a `Result:` line. If a check could
  not be evaluated (a tool was unavailable, a gate was skipped by config), mark
  it `×` and use `PARTIAL` — never assume `√`.

`√` and `×` are the completion-report check glyphs defined in
`references/docs/terminal-style.md`; the run's own status symbols stay `✓ ✗ ⚠ ○`.

### Per-step checks

| Step | Checks |
|------|--------|
| 1 — Get PR Info | `PR fetched` · `Linked issue resolved` · `Diff readable` |
| 2 — Script Pre-pass | `Pre-pass ran` · `Findings collected` |
| 3 — Analyze & Review | `Review completed` · `Findings confidence-filtered` |
| 4 — Run Tests & Build | `Suite passed` · `Build clean` |
| 5 — Check CI Status | `CI queried` · `Required checks green` |
| 6 — Fix Issues | `Fixes applied` · `Re-review clean` |
| 7 — Summary Report | `AC verified` · `Verdict recorded` · `Merge decision stated` |

`PARTIAL` covers the documented soft paths: no CI configured (Step 5); a Step 5
CI failure held non-blocking by `review.ignore_ci_billing_failures: true`; the
fix loop exhausting `review.max_cycles` with only non-blocking findings left (Step
6); or Step 4's test + build run skipped under `qa_handoff = trusted`, which
evaluates neither of that step's checks and so renders

```
  [4/7] Test         ○ tests skipped (qa handoff @ {commit_sha_short})
    × Suite passed   × Build clean
    Result: PARTIAL
```

The ignored-CI path renders the same way, and its `×` is load-bearing: the wait
ran and the checks are red, so `Required checks green` is genuinely false. The
flag makes that non-blocking, not true.

```
  [5/7] CI Status    ⚠ {N} checks failed — not blocking (review.ignore_ci_billing_failures: true)
    √ CI queried   × Required checks green
    Result: PARTIAL
```

The closing summary carries the same gap — `CI status: ○ {N} checks failed (not blocking — review.ignore_ci_billing_failures)` and a `Result: PARTIAL` verdict, never `PASS`. The caller still receives `ci_status` as `failed@<sha40>`.

A failing test, a red required check, or an unaddressed blocking finding is
always `FAIL`.
