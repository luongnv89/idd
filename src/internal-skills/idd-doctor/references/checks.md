# The four checks — /idd-doctor

Every run reads this file before Check 1. Each check prints its outcome line,
findings and fix hint exactly as `references/error-messages.md` gives them under
that check's heading; the sections below define *when* each outcome applies.

## Check 1 — Stale skill claims

Scan the `/issue-creator` skill's `README.md` and `SKILL.md` for claims that the creator inspects the codebase. The intent-only contract (SPEC.md §1.2 intent–code boundary) forbids such claims.

### What to scan

```
src/skills/issue-creator/docs/README.md
src/skills/issue-creator/SKILL.source.md
```

These two are the only files in scope. Other skills (`/issue-analysis`, `/init-idd`, `/auto-pilot`, etc.) legitimately scan code, so flagging them would be a false positive. Do **not** scan `references/`, `templates/`, any file under `docs/` other than the `docs/README.md` above, the top-level `README.md`, or another skill's files.

### Forbidden patterns (case-insensitive substring match, with surrounding negation)

A line **fails** if it contains any pattern below **and** no negation marker as a whole word (`no`, `not`, `never`, `does not`, `doesn't`, `without`, `cannot`, `won't`); the `no` inside "notes" is not a marker.

| Pattern | Why it's forbidden |
|---------|-------------------|
| `scans the codebase` / `scan the codebase` | `/issue-creator` does not scan code |
| `predicts affected files` / `predict affected files` / `predicted affected files` | `/issue-creator` does not predict file paths |
| `generates implementation notes` / `generate implementation notes` / `generated implementation notes` / `generates technical notes` / `generated technical notes` | `/issue-creator` does not produce implementation guidance |
| `generates root cause` / `provides root cause` | Bug root-cause analysis is the resolver's job |
| `generates implementation hints` / `provides implementation hints` | Implementation hints belong in the resolver |

The negation guard exists so a line like *"the issue-creator skill **does not** scan the codebase"* is not flagged as drift — that file is correctly stating the contract.

### Pattern match algorithm

1. Read each file in scope.
2. For each line, lowercase-compare against each forbidden pattern.
3. If a pattern matches, scan the same line for any negation marker (case-insensitive).
4. If no negation marker is present on that line, record a finding `{file, line_number, pattern, snippet}`.

The negation check is **per-line**: a negation in a separate paragraph does not absolve a later positive claim.

### Outcome

- **Pass** — no finding in either file.
- **Fail** — at least one finding. Print the fail line, one per-finding block (`{path}:{line_number}`, `pattern:`, `line:`) per finding, then the fix hint once. A file in scope that does not exist is one finding: `{path} not found`.

---

## Check 2 — Issue-template fields

Scan issue-template files for field labels asking the reporter (or normalizer) for content the IDD methodology forbids: predicted affected files, generated technical notes, root cause, or implementation hints.

### What to scan

```
src/skills/issue-creator/templates/*.md
.github/ISSUE_TEMPLATE/*.md     # only if the directory exists
.github/ISSUE_TEMPLATE/*.yml    # GitHub form templates
.github/ISSUE_TEMPLATE/*.yaml
```

### Forbidden field labels (case-insensitive substring match)

| Pattern | Why it's forbidden |
|---------|-------------------|
| `affected files` | predicting them is the resolver's job |
| `predicted affected files` | same |
| `technical notes` (also matches a `## Technical Notes` header) | generated technical notes belong in the resolver, not the issue |
| `root cause` | root-cause analysis is the resolver's job |
| `implementation hints` | they belong in the resolver |
| `implementation notes` | same |
| `architecture constraints` | they belong in analysis/resolver output, not a template |

The match is **substring**, case-insensitive; a literal `Affected Files:` in a template body counts. Do **not** apply Check 1's negation guard here — templates carry field labels, not prose, so a field named "Affected Files" is unambiguous drift whatever surrounds it.

### Match algorithm

Check 1's *Pattern match algorithm* without its negation steps: every matching line records a finding `{file, line_number, pattern, snippet}`.

### Outcome

- **Pass (no templates)** — no file matches any glob above. Nothing was scanned, so `Evidence` reports `0 templates`.
- **Pass** — every scanned template is clean.
- **Fail** — at least one finding. Print the fail line, one per-finding block per finding (Check 1's format), then the fix hint once.

---

## Check 3 — Autopilot mode

Verify that `.idd.yml`, when present, sets `autopilot.mode`. Without it, an explicit legacy `autopilot.auto_merge` key decides the merge mode instead of the `balanced` default, and `auto_merge: true` means `aggressive` with partial merges. The mapping is in `docs/config-schema.md` under `autopilot.auto_merge`.

### Procedure

1. Check whether `.idd.yml` exists in the repo root, else legacy `.gitissue.yml` (print `⚠ legacy .gitissue.yml found — rename to .idd.yml`). If neither, skip with `○ [3/4] Autopilot mode        skipped — no .idd.yml`.
2. Read the file as text — no YAML parser required; a regex check suffices and adds no dependency. If the file exists but cannot be read, print the *Fail (unreadable)* line and go to Check 4.
3. Look for a line matching `^[[:space:]]+mode:[[:space:]]*[^#[:space:]]+` inside an `autopilot:` block. Any non-empty value matches; the value is not validated. Equivalent shell heuristic:

   ```bash
   cfg=.idd.yml; [ -f "$cfg" ] || cfg=.gitissue.yml
   awk '/^autopilot:/{f=1;next} /^[^[:space:]#]/{f=0} f' "$cfg" | grep -E '^[[:space:]]+mode:[[:space:]]*[^#[:space:]]+'
   ```

4. If a line matches, the check passes; capture the value for the pass line.
5. If no line matches, the check fails; print the fail line and its fix hint.

---

## Check 4 — Merge method

Verify that the repository allows the merge method IDD is configured to use. IDD's own merge passes the PR body as the commit body (`squash` → SPEC §4.3 **B1**, `merge` → **B2**), so the binding needs no repository setting — only a method the repo allows and a merge IDD performs. For a merge made by hand the repo's message source decides (SPEC §4.3). `rebase` lands the PR's own commits and none carries the PR body: it is tracker-only and never passes. SPEC §4.3 forbids reporting the binding satisfied when the configuration cannot be read. The doctor never changes a repository setting; every fix it prints is a `.idd.yml` edit.

### Procedure

1. Read `{method}`: the `merge_method:` value inside the `review:` block of `.idd.yml` (else legacy `.gitissue.yml`), read as text the way Check 3 reads `autopilot.mode`. No file, no `review:` block or no such line means the default, `squash`. A value other than `squash`, `merge` or `rebase` is invalid config: print the *Warn — invalid method* line and stop the check. Read `auto_merge:` from the same block the same way; anything but `true` means IDD's review leaves the merge to a human.
2. Confirm `gh` is on `PATH` and authenticated.
   - If `gh` is missing: skip with `○ [4/4] Merge method           skipped — gh not installed`.
   - If `gh auth status` fails: skip with `○ [4/4] Merge method           skipped — gh not authenticated`.
3. Read the **strategy**:

   ```bash
   gh repo view --json mergeCommitAllowed,squashMergeAllowed,rebaseMergeAllowed
   ```

   If this call fails (for example, no GitHub remote), skip with `○ [4/4] Merge method           skipped — repo settings unreadable` and stop the check; nothing was read, so nothing is claimed.
4. Read the **hand-merge message source** — a second, separate call. It is not a `gh repo view` field, so read the REST API:

   ```bash
   gh api repos/{owner}/{repo} --jq '{squash_merge_commit_message, merge_commit_message}'
   ```

5. Classify:

   ```
   method == "rebase"                               → WARN  (tracker-only)
   method == "squash" AND squashMergeAllowed == true → PASS
   method == "merge"  AND mergeCommitAllowed == true → PASS
   otherwise                                        → WARN  (method not allowed)
   ```

   What else the repo allows does not change the answer.
6. On a pass, look at that method's message source (`squash_merge_commit_message` for `squash`, `merge_commit_message` for `merge`). When it is not `PR_BODY`, or step 4 did not answer, `review.auto_merge` decides:
   - `true` → print the *hand-merge note* under the pass line. The note is `○`, never a warn: IDD's own merge carries the body whatever the setting says.
   - anything else → the check is a WARN, not a pass: print *Warn — hand merge*. The merge is made by hand and will not carry the PR body, so the binding is not reported satisfied on the strategy alone.

   When it is `PR_BODY` and `review.auto_merge` is not `true`, the pass rests on that setting: print *Pass* in its `{field}: PR_BODY` form, plus an *other-method note* for each other allowed method that would drop the body — rebase, or the other commit method if its source is not `PR_BODY`. The note is `○`, never a warn.
7. On a warn, print `⚠ [4/4]` and the `.idd.yml` fix hint from `references/error-messages.md`. Never print a command that changes a repository setting.
