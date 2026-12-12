# Startup checks, run lock and branch sync — /auto-pilot

Follow this file once, before the loop starts. The *Stop rule* and *Dependency
Preflight* are SKILL.md sections.

## Combining flags

`--issues` combines with `--dry-run` and `--skip`, not with `--limit` (the list is the limit). `--resume` cannot combine with `--dry-run` (a dry run mutates nothing), `--fresh` or `--no-resume`. The resume entry gate, the run lock, and the checkpoints live in `references/phases/phase-0-lock-resume.md` (*Step 1.0*) and `references/preflight.md` (*Run lock*).

## Startup checks

Run these checks in order:

1. Git repository: `git rev-parse --git-dir`
2. `gh` installed: `which gh`
3. Authenticated: `gh auth status`
4. GitHub remote: `git remote -v`
5. Required skills installed (*Dependency Preflight*)
6. Working tree state: `git status --porcelain` (dirty → auto-stash, below)
7. Current branch: `git rev-parse --abbrev-ref HEAD` (not default → auto-switch, below)
8. **Check the rate budget** (driver rule 4, `references/docs/platform-github.md`): `gh api rate_limit --jq '{remaining: .rate.remaining, reset: .rate.reset}'`. Below 500, read `references/preflight.md` (*Rate-limit pause*) first.
   - 500 or more: proceed. 200–499: print the `⚠` variant and continue.
   - Below 200, `reset` inside `autopilot.max_runtime_minutes`: pause until `reset`, then re-probe. The fit is measured from the clock here, and that clock is read **once**, at the first probe, so every consecutive pause shares one deadline instead of pushing it forward. There is **no run lock yet**.
   - Below 200, `reset` past the budget or unknown: stop with `✗ Insufficient GitHub API rate budget for auto-pilot` (`Result: RATE LIMITED`).
9. **Confirm merge permission**: `gh repo view --json viewerPermission`. `ADMIN`, `MAINTAIN` or `WRITE`: proceed. `READ`, `TRIAGE` or `NONE`: print `⚠ Insufficient merge permission — running in no-merge mode`, skip Phase 5, and leave every PR open.

## Run lock and branch sync

**Acquire the run lock before the first mutation** (owner-pid and TTL rules: `references/preflight.md` → *Run lock*):

1. From the repo root, run `python3 references/scripts/gi-state.py --lock --pid "$PPID"`. Add `--resume` under `/auto-pilot --resume` or an *Implicit resume* (`references/preflight.md`), and `--dry-run` under `--dry-run` (reports the holder, acquires nothing).
2. Exit 0 (`acquired`, `reclaimed`, `reacquired`): this run holds the lock — evidence about the lock, never the run state.
3. Exit 3: another run holds it. Apply the stop rule with `✗ Another /auto-pilot run is in progress`.
4. No `python3`, exit 2, or exit 4: print `⚠ gi-state unavailable` and run the fallback in `references/preflight.md` → *Run lock*: an `.idd/run.lock` younger than an hour is a live holder, so apply the stop rule as in 3; otherwise continue unlocked and un-resumable.

Then auto-stash a dirty tree and switch/rebase onto the default branch without confirmation (`references/preflight.md` → *Auto-stash and branch sync*); `git stash pop` after the run.
