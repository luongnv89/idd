## Step 3 — Analyze & Review [3/7] <!-- a:rv-step3-analyze -->

**Reviewer.** Read `references/agents/code-reviewer.md` and `references/agents/fixer.md`; both spawn with the default general-purpose agent (do NOT set `subagent_type`), applying `references/docs/agent-overrides.md` (`agents.model.<role>` / `agents.effort.<role>`) for the `code-reviewer`, `fixer` and `ui-reviewer` roles, with `review.confidence_threshold` (default 80). Cycles 2+ re-message the same reviewer via `SendMessage`; once the fixer reports zero fixable issues, one **fresh** confirmation reviewer does the final check (new issues go back to the fixer and count as a cycle). Under `qa_handoff = trusted` the cycle-1 reviewer is **collapsed into** that fresh confirmation pass, so the PR still receives exactly one independent, full-strength review, and the cap drops to `min(1, configured_cap)`. The collapse **saves no reviewer spawn** — the confirmation pass is itself fix-conditional. Spawn calls: `references/review-loop-mechanics.md` (*Why reuse the reviewer*).

**UI review** is auto-detected per PR — no config flag. The **code** leg runs on any host, including a no-GUI host; the optional **browser** leg skips with a warning. When `ui: detected`, apply `references/docs/ui-review.md` and `references/ui-review-mechanics.md`. Under `qa_handoff = trusted` the **code** UI review is skipped only when the marker's `ui=` leg ran (`ui=code…` or `ui=code+browser…`) **and** carries an `@<sha40>` equal to `head` — never on `ui=none`, never on an unsuffixed `ui=`, never for the browser leg.

Then judge each criterion of `linked_issue_snapshot` **in isolation**; do not call `gi-issue.py` or `gh` again for the issue. Spawn `references/agents/criteria-judge.md` (`code-reviewer` role overrides) with the issue, `gh pr diff {N}` and `headRefOid` only — **never the PR title, body or comments** — and pipe its JSON through `references/scripts/gi-criteria.py`, which downgrades a `pass` without a test green at head or a command and its observed output to `unverified`. Re-judge whenever the head moves (*Acceptance-criteria verification*). A PR with **no** linked issue is a different state, not a fail-safe case: `acceptance_criteria` reports `○ pass — none defined; manual review recommended`. <!-- a:rv-step3-ac-snapshot -->

**Dimensions:** `correctness`, `acceptance_criteria`, `traceability`, `maintainability`, `safety` — each `pass`, `partial`, `fail` or `disabled`, grouped under a **Spec axis** and a **Standards axis**; UI findings fold into `maintainability`. Mapping: `references/verification-checks.md` — **read it now.**

```
[3/7] Review       ✓ spec[ac:pass correctness:pass safety:pass]
                     standards[trace:pass maint:partial]
                     {fixable_count} fixable, {note_count} noted
```

### Verification gates <!-- a:rv-verify-gates -->

This skill produces `acceptance_criteria` and `traceability` itself, per `references/verification-checks.md`. Gating rules: <!-- a:rv-traceability-outcomes -->

- `review.require_acceptance_criteria_check` / `review.require_traceability_check` (default `true`): when `false`, that dimension reports `disabled` — never `pass` — and never blocks.
- **Any `acceptance_criteria: fail`** → Step 6 fixable (`category: acceptance_criteria`); **hard-blocks** soft-pass.
- **`Closes #{linked_issue}` absent** (unless refactor/chore-exempt or a valid intentional `Refs`) → `traceability: fail`, Step 6 fixable "Add `Closes #{linked_issue}` to the PR body."; **hard-blocks** soft-pass, even with green tests. A failing `Refs #{linked_issue}` line 1 hard-blocks as `action: note`, **never** auto-fixed.
- Other traceability gaps (missing commit ref; a human-authored PR with the Decision Record absent) report `traceability: partial` and do **not** block.
