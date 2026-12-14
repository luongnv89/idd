# IDD Specification

**Issue-Driven Development (IDD)** — a tool-neutral contract for turning an issue tracker and git history into executable project memory.

- **Spec version:** 1.4
- **Marker version:** `v1`
- **Status:** Stable

The key words MUST, MUST NOT, SHOULD, SHOULD NOT, and MAY are to be interpreted as described in [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119).

This document defines the *contract* only. It requires no specific AI agent, editor, CLI, or hosting platform. Any tool — or a human with a text editor — can implement it. [IDD Stack](README.md) is a reference implementation of this spec for Claude Code + GitHub.

## Terminology

| Term | Meaning |
|------|---------|
| **Tracker** | Any issue system with markdown bodies and `#N` cross-references (GitHub, GitLab, Gitea, …) |
| **Issue** | A tracker work item capturing intent |
| **Resolver** | Whoever implements the change — human or agent |
| **Normalization** | Restructuring an existing issue body to conform to §1 |
| **Default branch** | The branch a merged change lands on (`main`, `master`, …) |
| **Ask** | A tracker-native request for one human decision that blocks an issue (§7) |

---

## 1. Issue Contract

### 1.1 Structure

A conforming issue body consists of, in order:

1. **Normalization marker** — first line: `<!-- idd:normalized v1 -->`. Invisible when rendered, detectable by tools. Writers emit `<!-- idd:normalized v1 -->`; readers also accept the legacy `<!-- gitissue:normalized v1 -->` on deployed issues. The trailing `v1` tracks this spec's major version.
2. **`## Type`** — one of `Bug`, `Feature`, `Improvement`. Implementations MAY define additional types.
3. **`## Description`** — the intent, with type-specific fields:
   - `Bug` MUST include `**Current behavior:**` and `**Expected behavior:**`
   - `Improvement` MUST include `**Current state:**` and `**Proposed change:**`
   - `Feature` has no required sub-fields
   - Any type MAY include `**Related issues:**` and `**Related components:**`
4. **Reporter Context** — inside the Description, a blockquote beginning `> **Reporter Context**` preserving the reporter's original text **verbatim**. Required when normalizing an existing issue. When an issue is authored in structured form from the start, the author's raw input SHOULD still be preserved here.
5. **`## Screenshots`** — optional; omit when empty.
6. **`## Acceptance Criteria`** — one or more markdown checkboxes (`- [ ] …`). Each criterion MUST be a testable condition, not an implementation step.
7. **`## Constraints`** — optional; omit when the reporter stated none. The issue's boundaries, as plain list items (`- …`, never checkboxes — a constraint is not an acceptance criterion), each SHOULD begin with one label: `**Non-goal:**` (out of scope), `**Invariant:**` (behavior or interface that MUST NOT change) or `**Limit:**` (a non-functional limit — performance, size, compatibility). Every item is reporter testimony (§1.2). A reviewer SHOULD report a change that touches a stated invariant.
8. **`## Metadata`** — bold-label lines: `**Priority:**`, `**Effort:**`, `**Labels:**`. Value scales (e.g. `P0–P3`, `XS–XL`) are project-defined. Implementations MAY add advisory fields; consumers MUST ignore fields they do not recognize.

### 1.2 The intent–code boundary

An issue owns **intent**: problem, expected outcome, acceptance criteria, priority. It MUST NOT contain generated or guessed code-level claims — predicted affected files, inferred root cause, or assumed architecture constraints. Code changes; frozen guesses go stale and mislead the next resolver.

File paths or constraints **explicitly stated by the reporter** MAY appear (they are reporter testimony, not tool inference); stated constraints belong in `## Constraints` (§1.1). A tool MUST NOT add a constraint the reporter did not state. All code-level analysis belongs in resolution-time artifacts (§4), produced by scanning the codebase **as it exists when work begins**.

### 1.3 Confidence vocabulary

Inferred fields (Type, individual acceptance criteria, Constraints items, Metadata values) MAY carry a trailing confidence marker:

| Marker | Meaning |
|--------|---------|
| `(high confidence)` | Explicit signal in the source text |
| `(medium confidence)` | Inferred from context or tone |
| `(needs review)` | Ambiguous; defaulted — a human should verify |

An unmarked field is asserted by its human author. Tools that infer a value MUST mark it.

### 1.4 Data safety

Normalization mutates a human's words. Before rewriting an existing issue body, an implementation MUST preserve the prior body (e.g. as an issue comment) and MUST carry the original text into the Reporter Context blockquote. Issues labeled as security-sensitive MUST NOT be rewritten without explicit operator confirmation.

## 2. Dependency Markers

A merge-order dependency between issues is recorded in plain prose in the issue body:

```
Depends on #N
Blocked by #N
```

- The two forms are synonymous. Matching is case-insensitive.
- Multiple references on one line are allowed: `Depends on #12, #15`.
- On a line with several markers, each marker owns the references up to the next marker. In `Depends on #7/#8; Discovered in #87`, only #7 and #8 gate the merge.
- The marker may appear in any list or sentence shape (`- Depends on #12`, `Depends on: #12`, `This depends on #12`), anywhere in the body — typically under `## Metadata` or a `## Dependencies` section.
- Cross-repo references (`org/repo#N`) are out of scope for v1 and MUST be ignored.

Semantics: the referenced issue (or its PR) must be merged before the dependent issue's PR is merged. Tools that automate merging MUST check these markers and pause rather than merge a PR whose dependencies are open.

### 2.1 Hierarchy marker

A parent/child (epic) relationship is recorded with a third marker in the child issue's body:

```
Part of #N
```

- Same matching rules as the dependency markers: case-insensitive, any list or sentence shape, anywhere in the body; cross-repo references are out of scope and MUST be ignored.
- Semantics: **scope, not order**. `Part of #N` says this issue contributes to parent issue N's outcome; it does NOT imply merge order — use `Depends on #N` for that.
- The parent (epic) is an ordinary conforming issue (§1) whose acceptance criteria describe the outcome of the whole effort. It SHOULD list its children as a markdown checklist (`- [ ] #12 — <title>`) so trackers with task-list references or native sub-issues track completion automatically.
- The parent SHOULD close only when all of its children are closed.

### 2.2 Provenance marker

Work found while resolving or reviewing another issue is recorded with a fourth marker in the new issue's body:

```
Discovered in #N
```

- `N` is the issue or pull request where the finding was made.
- Same matching rules as the dependency markers: case-insensitive, any list or sentence shape, anywhere in the body; cross-repo references are out of scope and MUST be ignored.
- Semantics: **provenance, not order**. `Discovered in #N` says where the work was found. It does NOT block the issue, gate a merge or make issue N a parent — use `Depends on #N` or `Part of #N` for those — and tools MUST NOT read it as a dependency.
- The new issue is an ordinary conforming issue (§1). The §1.2 boundary applies: what the finder saw in the code is its testimony and belongs in the Reporter Context blockquote, not in the Description or the acceptance criteria.
- A tool that files such issues SHOULD file each finding once: before creating one it reads the issues that already carry the marker.

## 3. Naming Conventions

### 3.1 Branches

**Grammar:** `<type>/<issue-number>-<short-description>`

Lowercase; words separated by hyphens; total length SHOULD stay under 50 characters. The issue number is REQUIRED (exception: `release/` and `hotfix/` branches, which are workflow-driven). The short description derives from the issue title: lowercase, spaces → hyphens, non-alphanumerics removed, truncated.

| Issue type | Prefix | Example |
|------------|--------|---------|
| bug | `fix/` | `fix/42-mobile-auth-redirect` |
| feature | `feat/` | `feat/15-dark-mode-toggle` |
| improvement | `refactor/` | `refactor/8-cleanup-auth-module` |
| documentation | `docs/` | `docs/23-update-api-reference` |
| test | `test/` | `test/31-add-auth-unit-tests` |
| maintenance | `chore/` | `chore/50-update-dependencies` |

### 3.2 Commits

**Grammar:** `<type>(<scope>): <description> (#<issue-number>)` — [Conventional Commits](https://www.conventionalcommits.org/) plus a REQUIRED trailing issue reference.

Types: `feat`, `fix`, `refactor`, `docs`, `test`, `chore`, `style`, `perf`. Scope is optional but recommended (module, not filename). Description in imperative mood, lowercase, no trailing period; first line under 72 characters. One logical change per commit.

### 3.3 Pull request titles

Same grammar as commits: `<type>(<scope>): <description> (#<issue-number>)`. Use the dominant type when a PR spans several. `Closes #N` goes on the **first line of the PR body**, never in the title — or `Refs #N` for an intentional partial delivery (§5.1).

### 3.4 Issue titles

Imperative mood ("Fix login crash on mobile", not "Login is crashing"); concise and actionable; under 70 characters; optional `Bug:`/`Feature:` prefix.

## 4. Decision Record

The Decision Record is the durable analysis payload: the reasoning that would otherwise die in a chat log or a local cache file.

### 4.1 Fields

A `## Decision Record` section is a bold-label bullet list. Field labels are string-matched by conformance checkers and MUST NOT be renamed:

| Field | Content | Required |
|-------|---------|----------|
| **Root cause** | One-paragraph diagnosis against the code as analyzed | Always |
| **Options considered** | The implementation options that were on the table | Always |
| **Options rejected** | Which were rejected, each with a one-line reason | Always |
| **Selected option** | The chosen approach | Always |
| **Residual risk** | What remains uncertain or accepted, or `none identified` | Always |
| **Reproduction** | The command confirmed failing for the stated reason before the fix, and the regression test proving the red → green transition | Bug issues only |

A trailing line SHOULD record what the analysis ran against: `` Analyzed at: `<branch> @ <short-sha>` (<date>) ``. Implementations MAY add fields; consumers MUST ignore fields they do not recognize.

### 4.2 The dual-write rule

Any analysis signal worth preserving MUST be written to **both**:

1. the **PR body** — where reviewers see it, and
2. a **git-history artifact** on the default branch — so `git log` answers "why does this code exist?" with the tracker offline.

Intermediate analysis files (e.g. a local `analysis-N.json` cache) are disposable and MUST NOT be the sole home of the reasoning.

### 4.3 Durable-memory bindings

The git-history half of the dual write is satisfied by exactly one **declared binding**:

| Binding | Mechanism | Notes |
|---------|-----------|-------|
| **B1 — Squash-merge body** | The platform copies the PR body verbatim into the squash commit that lands on the default branch — **only where the platform is configured to use the PR body as the squash commit message** | Zero extra tooling; requires squash-merge as the repo's merge strategy **and** that message source, unless the merging tool passes the PR body itself (below). On GitHub the setting is `squash_merge_commit_message`, whose default (`COMMIT_MESSAGES`) defeats the binding while leaving the strategy intact |
| **B2 — Merge-commit body** | The Decision Record is appended to the merge commit message (body or trailer block) at merge time | Works with true merge commits; needs merge automation or discipline |
| **B3 — Git notes** | The Decision Record is attached to the landing commit under a documented notes ref (e.g. `refs/notes/idd`) | Merge-strategy-independent; notes must be explicitly pushed/fetched |

A repo claiming L3 conformance (§6) MUST declare which binding it uses. Tooling SHOULD warn when the repo's merge configuration silently defeats the declared binding — both at the **strategy** level (e.g. B1 declared, merge-commit strategy configured) and at the narrower **message-source** level (e.g. B1 declared, squash strategy configured, but the squash commit message taken from the commit subjects rather than the PR body). A tool that itself passes the PR body as the commit body at merge time satisfies B1 (squash) or B2 (merge commit) without the message-source setting. For a merge the tool does not perform (e.g. a hand merge in the platform UI) the message source decides: tooling MUST NOT report the binding as satisfied on the strength of the strategy alone. Tooling MUST NOT report it satisfied when the configuration cannot be read. A rebase merge lands the PR's own commits and has no commit binding.

## 5. Traceability

### 5.1 The chain

Every change MUST leave an unbroken reference chain:

```
Issue #N → branch <type>/N-… → commits …(#N) → PR title …(#N) + body "Closes #N" → merge → issue closes
```

Concretely: the branch name carries the issue number (§3.1); every commit references it (§3.2); the PR title references it and the PR body's first line is `Closes #N` (§3.3), so the tracker links and auto-closes the issue on merge. From any point — a `git blame` line, a commit, a PR, an issue — the rest of the chain is reachable.

**Intentional partial delivery.** A PR that delivers part of an issue that MUST stay open after merge MAY open with `Refs #N` instead of `Closes #N`. The chain is then intact but does not close the issue, so the form is valid only when: the first body line is exactly `Refs #N` for the issue the PR title names; no closing keyword (`close[sd]?`, `fix(e[sd])?`, `resolve[sd]?`) names `#N` anywhere in the body; and the §5.2 table marks each criterion left open as a *deferred row* — Status `unverified`, Evidence containing `deferred` — while at least one row is not deferred. Tooling MUST treat a `Refs #N` PR that misses any condition as missing `Closes #N`, and MUST NOT rewrite it to `Closes #N` automatically.

### 5.2 Acceptance criteria verification

The PR body MUST verify the issue's acceptance criteria in a table:

```markdown
## Acceptance Criteria Verification

| Criterion | Status | Evidence |
|-----------|--------|----------|
| <criterion text from the issue> | pass | <file/line, test name, or manual check> |
```

Status is `pass`, `fail`, or `unverified`; every row MUST cite evidence. For bug issues the evidence for the fixed symptom MUST cite the reproduction (§4.1), not just a checkmark. If the issue defines no criteria, the table is replaced by an explicit note recommending manual review.

## 6. Conformance Levels

Conformance is claimed per level, e.g. *"IDD L2 (spec v1.0)"*. Each level includes all lower levels. L1 is deliberately adoptable by a human-only team with zero tooling installed.

| Level | Name | Requires |
|-------|------|----------|
| **L1** | Structured Issues | §1 issue contract + §2 dependency markers |
| **L2** | Traceable Delivery | L1 + §3 naming conventions + §5 traceability chain and AC verification |
| **L3** | Durable Memory | L2 + §4 Decision Records dual-written via one declared binding |

## 7. Asks

An **ask** is a request for one human decision, written where the work is tracked. A tool that cannot continue an issue without a person — it cannot route the issue, it may not make the decision alone, or the next action is reserved for a person — writes an ask, leaves that issue, and continues with other work. It does not wait in a session.

Asks are optional: they are not required at any conformance level (§6), and L1–L3 are unchanged. A tool that writes or reads an ask MUST follow this section.

### 7.1 Structure

An ask is one comment on the issue it blocks. Its first line is the marker, where `<reason>` is a short lowercase key (letters, digits and hyphens, starting with a letter or digit, at most 100 characters) naming the blocking reason and `<handle>` is the tracker handle of the person asked. The trailing `v1` tracks this spec's major version:

```
<!-- idd:ask v1 reason=<reason> assignee=<handle>[ content=<digest>] -->
```

`content` is 64 lowercase hex digits: the SHA-256 digest of the issue's title and body as the tool read them when it wrote the ask, taken over the UTF-8 bytes of the JSON array `[title, body]` written with every non-ASCII character escaped as `\uXXXX` and no whitespace between tokens, so that the boundary between title and body is part of what is hashed. It names the text the ask is about. A tool MUST NOT shorten it, and MUST read a `content` of any other length as no digest: such an ask or record matches no text. A tool that offers an option releasing the issue MUST write it; an ask without it can keep a hold but never release one (§7.3).

The body carries these bold-label fields, in order. The labels are string-matched and MUST NOT be renamed:

| Field | Content |
|-------|---------|
| `**Question:**` | Exactly one question |
| `**Options:**` | Two to four numbered options (`1.`, `2.`, …), the recommended one first |
| `**Blocks:**` | The issue the ask blocks, `#N`, and the pull request when one waits on the answer |
| `**Evidence:**` | What the tool observed that made it ask |
| `**Assignee:**` | The person asked — the same handle as the marker |

- An ask MUST NOT contain a secret, token or credential. Evidence SHOULD point to where the detail lives (a review, a log) instead of copying text into the ask.
- A tool MUST write at most one ask per issue, reason and text: it reads the issue's comments first and does not repeat a reason that was already asked, answered or not. The one exception is §7.3's: the issue's title or body changed after the ask. An ask written again replaces the earlier one for that reason, and an answer to the earlier one does not answer it. The ask that follows a merge answer that was not carried out has its own reason (§7.3). A tool SHOULD NOT write a second ask on an issue while an ask for another reason is unanswered.
- An ask whose option merges a pull request MUST name the commit it asks about, in the reason and in the option's text. An answer approves that commit only (§7.3).
- A hold that label-only consumers read (for example a `route:needs-human` label) stays on the issue while the ask is open. The ask explains the hold; it does not replace it.

### 7.2 Answer

An answer is a later comment on the same issue whose first line, from its first character, is exactly:

```
/idd answer <n>
```

`<n>` is the number of one listed option; matching is case-insensitive, and the rest of the comment is free text for people. An indented, quoted or later line is never an answer. It answers the newest ask on the issue that has no record yet (§7.3).

- **Allowed answerers.** An answer counts only from an account with write access to the repository — the tool's own account included. On GitHub a tool first requires the comment's author association to be `OWNER`, `MEMBER` or `COLLABORATOR`, and then, because an association alone does not prove write access, confirms the author's repository permission (`admin`, `maintain` or `write`) before it reads the answer. This one rule covers every account: a bot or an app answers only when it passes both checks. When the tracker does not report the author's role, the answer does not count.
- **A lookup that fails decides nothing.** When a tool cannot read the permission of an account that wrote an answer or a marker on an issue, it MUST NOT treat that account as having no write access, because an older answer would then win over a maintainer's newer one. It acts on no answer on that issue in that run, and SHOULD report the issue as not judged. A tool MUST NOT act on any answer on an issue while the permission of another account that answered or wrote a marker there is still unknown.
- **The issue's author** answers like anyone else: an author with write access may answer an ask on their own issue, and an author without it may not. Writing the issue or the ask gives no right to answer it.
- An answer in a comment the tracker marks as hidden (GitHub: minimized) does not count.
- A tool MUST ignore an answer from anyone else, or one naming an option the ask does not list, and SHOULD report it.
- When several allowed answers exist, the newest one counts.
- A tool MUST NOT act on an ask that has no answer, and MUST NOT read silence, a timeout or any other comment as an answer.
- A tool MUST NOT act on an ask whose reason it does not recognise, and an answer never makes a tool perform an action that is reserved for a person.

### 7.3 Record

A tool that reads an allowed answer acts on the chosen option, then records it in a comment on the same issue whose first line is:

```
<!-- idd:ask-resolved v1 reason=<reason> option=<n> by=<handle>[ content=<digest>] -->
```

followed by who answered, the option's text and what the tool did. `content` is optional: the digest the answered ask carries (§7.1), copied unchanged. A tool MUST NOT compute it from the issue as it reads when the answer is recorded: that would release whatever the issue says by then. The record marks the ask resolved; an ask without one is open. The tool acts first and records last, so an interrupted run repeats the action instead of losing it. When the chosen option releases the issue, the tool removes the hold it placed for the ask; when the option keeps the issue with a person, the hold stays.

- **Trusted markers.** An ask marker or a record marker counts only when the tool's own account wrote the comment, or when its author's write access is confirmed as in §7.2. A tool MUST NOT let any other marker suppress, resolve or release an ask, and SHOULD report it. A tool whose own account has no write access writes and reads no ask.
- **A release is for the text the ask was written for.** An answer that releases the issue counts only while the digest of the issue's current title and body equals the ask's `content`. When they differ, or the ask carries none, a tool MUST NOT release the issue on that answer: it leaves the hold and writes the ask again for the current text, with the new digest. The tool cannot know which text the person read, so an edit made before the answer costs one more answer.
- **A recorded route `keep` holds for the text of the ask.** The hold stays in place. A tool MUST NOT repeat the question while the current title and body match the ask's `content`. If they differ or the ask has no valid digest, the next route run MUST ask again for the current text when the same reason still applies (§7.1). An edit never releases the issue.
- **A release holds for that text.** A tool treats an issue as released for a reason only on a trusted record whose `content` equals the digest of the issue's current title and body. After an edit to either, or for a record without `content`, the tool evaluates the issue again, and when the reason still applies it writes a new ask and restores the hold. A whitespace-only edit is an edit.
- **A merge answer holds for one commit.** A tool merges on an answer only while the pull request's head is the commit the ask names. Acting on the answer, it MUST NOT push to that pull request: it checks the commit without changing it, and every merge gate still applies. After any push it MUST NOT merge on that answer.
- **One exception: the tool may bring that commit up to date with its base.** When the only thing in the way is that the branch is behind its base, the tool MAY merge the base into it — never a rebase, never a change to the pull request's own commits — and merge the resulting commit on the same answer, on three conditions. The pull request's own changes MUST be the approved ones: the patch of the updated head against its merge base with the base branch equals the patch of the approved commit against its own (for example by `git patch-id`). The updated head MUST get its own check results, its own review and every merge gate; none carries over from the approved commit. And the merge MUST be bound to the updated head, so that a later push is never merged. An update that conflicts or fails is not retried and nothing is merged.
- **A merge that does not happen is recorded with its reason, and asked about once.** The record names a reason token: the head moved, the base update conflicted, the changes differ after it, a named gate refused, the checks are red, the merge failed. The tool then writes one new ask for the pull request's current head whose reason carries that token and whose evidence names it. It MUST NOT write that ask a second time for the same commit and token: a situation that has not changed is not asked about again, and the issue stays with a person. A pull request that is already merged gets no new ask: a merge of the approved commit, or of that commit with its base merged in, is recorded as done, and a merge of any other commit is recorded with the reason that the head moved.

## Versioning

This spec follows semantic versioning. Additive, backward-compatible clarifications bump the minor version; any change that invalidates a previously conforming artifact bumps the major version and the normalization marker (`v1` → `v2`). Issues normalized under an older major version remain valid instances of that version.

Changes: **1.4** — added the `Discovered in #N` provenance marker (§2.2); optional, so existing artifacts remain conforming. **1.3** — added asks (§7): the `<!-- idd:ask v1 … -->` and `<!-- idd:ask-resolved v1 … -->` comment markers and the `/idd answer <n>` reply; optional at every level, so existing artifacts remain conforming. **1.2** — added the optional `## Constraints` section (§1.1); the marker stays `v1` and issues without it remain conforming. **1.1** — added the `Part of #N` hierarchy marker (§2.1). **1.0** — initial release.

---

*Non-normative: the rationale behind this contract — the intent–code boundary, executable project memory, and the compounding value of structured history — is elaborated in [docs/idd-methodology.md](docs/idd-methodology.md). A rendered example of a conforming issue is at [docs/sample-normalized-issue.md](docs/sample-normalized-issue.md). A dependency-free conformance checker for §1–§5 ships as [scripts/idd-lint.py](scripts/idd-lint.py) — it validates issue bodies, PR bodies, commit messages, and branch names from plain data, mapped to the levels above.*
