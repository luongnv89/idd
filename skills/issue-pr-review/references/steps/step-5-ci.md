## Step 5 — Check CI Status [5/7] <!-- a:rv-step5-ci -->

When `review.check_ci` is false, report `○ CI skipped (review.check_ci: false)`; the leg is satisfied. Otherwise:

1. Run `python3 references/scripts/gi-ci-wait.py {N} --interval {review.ci_poll_interval} --timeout {review.ci_timeout}` and read `verdict` (`pass` / `fail` / `pending` / `none`; `none` is clean only when `none_confirmed` is `true`).
2. On exit 3, stop. On exit 4 or no `python3`, use the **merge-safe manual fallback** — never a filtered `gh pr checks` list.
3. On `fail`, run `gh run view {run_id} --log-failed`.
4. Record `ci_sha` = the `headRefOid` the wait ran against; report `ci_status` as `passed@` or `failed@` plus that 40-character SHA (`no_ci` and a degraded wait stay bare).

Settle window, fallback loop, binding: `references/prepass-tests-ci-mechanics.md` (*Step 5*) — **read it now.**

**`review.ignore_ci_billing_failures: true`** makes a terminal `fail` **non-blocking at this gate only**: CI is still polled, Step 6 raises **no** CI fixable, and the soft-pass conjunction treats the CI leg as satisfied. `ci_status` stays `failed@{sha40}`, never `passed@`; the result is `PARTIAL`; the merge is still refused, and `/auto-pilot` refuses the same red checks. Invariants: `references/prepass-tests-ci-mechanics.md` (*Ignoring terminal CI failures*).

```
[5/7] CI Status    ✓ all checks passed
[5/7] CI Status    ✗ {N} checks failed — {check_name}: {bucket}/{state}
[5/7] CI Status    ⚠ {N} checks failed — not blocking (review.ignore_ci_billing_failures: true)
[5/7] CI Status    ⚠ checks still running after {timeout}s
[5/7] CI Status    ○ no CI checks configured
```

Pending CI is **not clean** and is never merged. Interactive: ask whether to wait another `review.ci_timeout`; on no, report without merging. Auto: re-run the wait once; if still pending, stop with the pending checks under Remaining.
