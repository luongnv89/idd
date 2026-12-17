## Review Loop

After Step 6, return to Step 3. Mechanics: `references/review-loop-mechanics.md` — **read it now.**

- **Max cycles:** `review.max_cycles` (default 3). `light` and `qa_handoff = trusted` each cap it at `min(1, configured_cap)`. The `light` profile also skips the optional browser UI review; `trusted` never does. Neither relaxes the hard-block conditions.
- **Hard-block conditions:** `traceability: fail` (a missing `Closes #N`) and any `acceptance_criteria: fail` block even with green tests.
- **Re-evaluate `qa_handoff` after any push this skill makes** — Step 2's auto-fix commit as much as every fixer push: re-read `headRefOid` and recompute. The loop re-enters at Step 3.
- **Soft pass (`review.soft_pass: true`, default):** stop when zero `action: "fix"` issues remain, no finding waits for its *Fix or file* attempt (Step 6), tests pass (or are skipped by config), CI passes (or is absent, disabled, or held non-blocking by `review.ignore_ci_billing_failures: true` — loop exit only, **never clean at the auto-merge gate**), and traceability is not `fail`.
- **Strict pass (`review.soft_pass: false`):** strict mode keeps the same test/CI legs (`review.ignore_ci_billing_failures` included, still **never clean at the auto-merge gate**) and adds zero remaining `action: "note"` findings and `pass` on every enabled dimension; any `partial` dimension is a strict blocker — stop, report it under Remaining, never merge.
- **Stagnation:** the same findings (dimension + file + description) in 2 consecutive cycles → stop and report.
- **Resumed review:** cycles restored from the progress record count toward `review.max_cycles`; a cycle killed before its Step 6 started is re-run, and only a new fix cycle is the restored one plus one (*Progress record*).
