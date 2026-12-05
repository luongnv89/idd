# Error Messages — /idd-doctor

All errors follow the rich error format: what went wrong + fix command (+ docs link when useful).

**A block here that stops the run is followed by the run-stats footer** — see `references/run-stats.md`. A stop is a terminal outcome like any other, so the error block never ends the run without the footer. A stop that happens before the run clock was captured prints `elapsed n/a`. A `⚠` block that warns and continues is not a terminal outcome and prints no footer of its own.

## Setup

### Not a git repository
```
✗ Not a git repository

  To fix:  cd into a git repository, or run `git init` first
  Docs:    https://github.com/luongnv89/idd/blob/main/docs/platform-github.md
```
**Trigger:** `git rev-parse --git-dir` exits non-zero.

### Could not read repo root
```
✗ Could not read repo root

  To fix:  ensure the working directory is the repo root and is readable
  Check:   ls -la .
  Docs:    https://github.com/luongnv89/idd/blob/main/docs/platform-github.md
```
**Trigger:** The repo root is unreadable (rare — typically a permission misconfiguration on a shared mount).

---

## Check 1 — Stale skill claims

### Pass
```
  ✓ [1/4] Stale skill claims    no stale language in /issue-creator
```
**Trigger:** `src/skills/issue-creator/docs/README.md` and `src/skills/issue-creator/SKILL.source.md` are both clean.

### Fail
```
  ✗ [1/4] Stale skill claims    {K} drifted line(s) in {J} file(s)
        {path}:{line_number}
        pattern: {matched_pattern}
        line:    {trimmed_line_text}
        ...
        To fix: rewrite the offending lines to remove claims that
                /issue-creator scans the codebase, predicts affected files,
                or generates implementation notes. See SPEC.md §1.2
                (intent–code boundary) for the intent-only contract.
```
**Trigger:** At least one line in `src/skills/issue-creator/docs/README.md` or `src/skills/issue-creator/SKILL.source.md` matches a forbidden pattern without a negation marker on the same line. The `To fix:` hint prints once, after the last per-finding block.

---

## Check 2 — Issue-template fields

### Pass
```
  ✓ [2/4] Issue-template fields no forbidden fields in {N} template(s)
```
**Trigger:** All scanned template files are clean.

### Pass (no templates)
```
  ✓ [2/4] Issue-template fields no template files found — nothing to check
```
**Trigger:** Neither `src/skills/issue-creator/templates/` nor `.github/ISSUE_TEMPLATE/` contain any files.

### Fail
```
  ✗ [2/4] Issue-template fields {K} forbidden field(s) in {J} template(s)
        {path}:{line_number}
        pattern: {matched_pattern}
        line:    {trimmed_line_text}
        ...
        To fix: remove fields like "Affected Files", "Technical Notes",
                "Root Cause", or "Implementation Hints" from the template.
                These belong to /issue-resolver, not the issue body.
```
**Trigger:** At least one line in a scanned template file matches a forbidden pattern. The `To fix:` hint prints once, after the last per-finding block.

---

## Check 3 — Autopilot mode

### Skip (no config)
```
  ○ [3/4] Autopilot mode        skipped — no .idd.yml
```
**Trigger:** `.idd.yml` does not exist in the repo root.

### Pass
```
  ✓ [3/4] Autopilot mode        autopilot.mode = {value}
```
**Trigger:** `.idd.yml` exists and contains an `autopilot.mode` line with a non-empty value.

### Fail
```
  ✗ [3/4] Autopilot mode        .idd.yml has no autopilot.mode
        To fix: add to .idd.yml under `autopilot:`
          mode: conservative
```
**Trigger:** `.idd.yml` exists but does not contain a recognizable `autopilot.mode` line.

### Fail (unreadable)
```
  ✗ [3/4] Autopilot mode        .idd.yml unreadable
        To fix: check the file's permissions:  ls -l .idd.yml
```
**Trigger:** `.idd.yml` exists but cannot be read. The check fails rather than stopping the run; Check 4 still runs.

---

## Check 4 — Merge method

`{method}` is `review.merge_method` from `.idd.yml`, or `squash` when the key is absent.

### Skip (no gh)
```
  ○ [4/4] Merge method           skipped — gh not installed
```
**Trigger:** `which gh` returns empty.

### Skip (gh unauthenticated)
```
  ○ [4/4] Merge method           skipped — gh not authenticated
```
**Trigger:** `gh auth status` exits non-zero.

### Skip (repo settings unreadable)
```
  ○ [4/4] Merge method           skipped — repo settings unreadable
```
**Trigger:** `gh` is authenticated but `gh repo view --json mergeCommitAllowed,squashMergeAllowed,rebaseMergeAllowed` fails — for example, the repo has no GitHub remote. Nothing was read, so the binding is neither passed nor warned.

### Pass
```
  ✓ [4/4] Merge method           {method} allowed · IDD's merge carries the PR body
  ✓ [4/4] Merge method           {method} allowed · {field}: PR_BODY
```
**Trigger:** `{method}` is `squash` and `squashMergeAllowed=true`, or `{method}` is `merge` and `mergeCommitAllowed=true`, and either `review.auto_merge` is `true` or `{field}` is `PR_BODY`. With `review.auto_merge: true`, print the first form: IDD's merge passes the PR body as the commit body, so other allowed methods do not matter. Otherwise print the second: the pass rests on the repo's message source, so add the *Other-method note*.

### Other-method note (under a pass)
```
        ○ a hand merge by {other} will not carry the PR body
```
**Trigger:** the second *Pass* form, once for each other allowed method that would drop the body: `{other}` is `rebase` when `rebaseMergeAllowed=true`, or the other commit method and its `({field}: {value})` when that method is allowed and its source is not `PR_BODY` (`unread` included). No `To fix:` line; the note never changes the result.

### Hand-merge note (under a pass)
```
        ○ a hand merge in the GitHub UI will not carry the PR body ({field}: {value})
```
**Trigger:** the check passed and `{field}` — `squash_merge_commit_message` for `squash`, `merge_commit_message` for `merge` — is not `PR_BODY`, and `review.auto_merge` is `true`. When `gh api repos/{owner}/{repo}` did not answer, `{value}` is `unread`. The note never changes the result.

### Warn — hand merge
```
  ⚠ [4/4] Merge method           {method} allowed · a hand merge will not carry the PR body ({field}: {value})
        To fix: set review.auto_merge: true in .idd.yml, or use /auto-pilot in a mode that merges
```
**Trigger:** the same message-source condition, with `review.auto_merge` not `true`: the merge is made by hand, so the message source decides (SPEC §4.3). `/auto-pilot` merges with the PR body itself, except in `conservative` mode, which leaves the PR open.

### Warn — method not allowed
```
  ⚠ [4/4] Merge method           {method} is not allowed by this repo ({summary})
        To fix: set review.merge_method in .idd.yml to one of: {allowed}
```
**Trigger:** `{method}` is `squash` or `merge` and the repo does not allow it. The fix is a config edit. The doctor never prints a repository-settings command.

### Warn — rebase
```
  ⚠ [4/4] Merge method           rebase is tracker-only — no commit carries the PR body
        To fix: set review.merge_method in .idd.yml to one of: {carrying}
```
**Trigger:** `{method}` is `rebase`, whatever the repo allows. A rebase lands the PR's own commits, so neither B1 nor B2 holds. `{carrying}` is `squash`, `merge` or both — only what the repo allows. When it allows neither, print `        ○ this repo allows only rebase — it stays tracker-only` in place of the `To fix:` line.

### Warn — invalid method
```
  ⚠ [4/4] Merge method           review.merge_method: {value} is not squash, merge or rebase
        To fix: set review.merge_method in .idd.yml to squash, merge or rebase
```
**Trigger:** the `merge_method:` line carries any other value. Nothing else is read.

### `{summary}` enumeration

`{summary}` names what the strategy read returned; `{allowed}` lists the same methods as config values (`squash`, `merge`, `rebase`).

| Strategy state | `{summary}` |
|-------|---------|
| All three allowed | `squash + merge-commit + rebase enabled` |
| Squash + merge-commit | `squash + merge-commit enabled` |
| Squash + rebase | `squash + rebase enabled` |
| Merge-commit + rebase | `merge-commit + rebase enabled` |
| Squash only | `squash-only` |
| Only merge-commit | `merge-commit only` |
| Only rebase | `rebase only` |
| Nothing allowed | `no merge strategies enabled` |

A repo that sets no `review.merge_method` (so the method is `squash`), allows squash only with `squash_merge_commit_message: PR_BODY` and leaves `review.auto_merge` unset reads `squash allowed · squash_merge_commit_message: PR_BODY`; with `review.auto_merge: true` it reads `squash allowed · IDD's merge carries the PR body`.

---

## Summary footer

After all four checks, print the separator, one `Result:` line, then the three contract rows defined in `references/review-contract.md`:

```
    ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
    Result: PASS  ({total} checks, 0 failed, 0 warned)
    Result: WARN  ({total} checks, 0 failed, {W} warned)
    Result: FAIL  ({total} checks, {F} failed, {W} warned)
    Evidence:    ran {checks} · skipped {N} ({reason}) · scanned {a} skill files, {b} templates
    Uncertainty: {items, separated by "; "}
    Decision:    No approval needed — report-only, nothing changed. Next: {fix hints to apply, then re-run /idd-doctor | none}
```

Print exactly one of the three `Result:` lines. `{total}` is always 4. Omit the `skipped …` clause when no check skipped.
