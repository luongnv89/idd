# Stop conditions — /auto-pilot

The loop stops on any row except those marked *loop continues* (outcome recorded, next issue picked):

| Condition | Output |
|-----------|--------|
| No open issues | `✓ All issues resolved!` |
| Iteration limit or open PR cap (`autopilot.max_open_prs`) reached | `○ Limit reached ({max} iterations)` · `○ Open PR cap reached ({count}/{max}) — stopping cleanly` |
| Explicit list exhausted | `✓ All requested issues resolved!` |
| No eligible issues (all blocked/skipped) | `⚠ No eligible issues to pick` |
| Resolution failure (pause_on_failure: true) | `⚠ Auto-pilot paused` |
| Review exhausted (non-critical, mode-dependent) | Follow-up issue created; `partial_followup` or `left_open` per *Merge Modes* (*loop continues*) |
| Review exhausted (critical issue) | `⚠ CRITICAL — ask written on #{issue_number}, PR #{pr_number} left open` (`left_open`, *loop continues*) |
| Merge blocked (CI/conflicts) or merge floor unmet | `⚠ PR #{pr_number} is not mergeable — PR left open, continuing` (`left_open`, *loop continues*) |
| Mode forbids merge (clean PR in `conservative`) | `○ PR #{pr_number} ready for manual merge (mode: conservative)` (`left_open`, *loop continues*) |
| PR blocked by an unmerged dependency | `⚠ BLOCKED — PR #{pr_number} cannot merge until PR #{dep_pr_1} (closing #{dep_n1}) is merged` (`blocked_by_dependency`, *loop continues*) |
| Run lock held by a live run | `✗ Another /auto-pilot run is in progress` (nothing mutated) |
| Runtime budget reached (`autopilot.max_runtime_minutes`) | `○ Runtime budget reached ({max} min) — stopping cleanly` (*Runtime budget check*); the final summary is persisted with `--report`, and the lock is released |
| API rate budget too low to wait out | `✗ Insufficient GitHub API rate budget for auto-pilot`; the summary is persisted with `--report` and reports `Result: RATE LIMITED` |
| User cancellation | `○ Auto-pilot stopped by user` |
