# Replay set: closed issues as a test bed for a skill change

A closed issue that IDD resolved carries its own spec (the acceptance criteria),
its own answer (the merged PR) and its own grade (the PR's *Acceptance Criteria
Verification* table, plus what happened after the merge). A fixed group of such
issues is a **replay set**: before you merge a change to an IDD skill, run the
changed skill on them again and compare the result with what shipped.

This is a maintainer procedure. No skill reads this file, and nothing here
writes to the tracker: picking makes only read-only `gh` and `git` calls, and a
replay never comments on, reopens or relabels the original issue or PR.

## What makes a good replay case

Keep an issue only when all of these hold:

1. **Closed as done.** `stateReason` is `COMPLETED`, not `NOT_PLANNED`.
2. **A gradable spec.** The body has the normalized marker
   (`<!-- idd:normalized v1 -->`) and an `## Acceptance Criteria` section, and
   no criterion is marked `(needs review)`. The criteria become the rubric.
3. **One merged PR closed it.** Its body starts with `Closes #N`, carries a
   Decision Record, and has an *Acceptance Criteria Verification* table whose
   every row is `pass` with cited evidence. That table is the baseline grade.
4. **The outcome held.** The PR was not reverted, the issue was not reopened,
   and no bug issue followed it up. `gi-stats.py --json` lists the PRs that
   failed this under `lookback.prs` (`reverted`, `reopened`, `followed_up`),
   but only for PRs with a row in this checkout's run log, so the filter below
   also searches git for revert lines. Keep a flagged issue out of the set, or
   in a separate negative set where the replay should do better than what
   shipped.
5. **Self-contained.** The fix needs only the repository at the PR's merge
   base: no secret, no external service, no later issue.
6. **Spread across labels.** A change can help bug fixes and hurt features. Pick
   two or three issues for each label the change touches, using the
   `by_label` counts in `gi-stats.py --json`, plus a small fixed core that every
   comparison runs (about ten issues in all).

The flagged PRs that criterion 4 keeps out are the separate negative set:
`docs/review-outcome-eval.md` builds it, with an evidence link and the defect
for each PR, and scores whether the reviewer, run blind on each PR's
pre-merge head, reported that defect.

Record the set (issue numbers and merge commits) in the experiment note under
`docs/experiments/`, and keep it fixed across the comparisons it serves.

## Pick the candidates

From the repository root, with `gh` authenticated:

```bash
work="$(mktemp -d)"
gh issue list --state closed --limit 300 \
  --json number,title,labels,stateReason,body > "$work/closed.json"
gh pr list --state merged --limit 300 \
  --json number,body,mergeCommit > "$work/merged.json"
stats="$(python3 src/shared/scripts/gi-stats.py --json --limit 300)"
printf '%s\n' "$stats" > "$work/stats.json"
git log --format=%B origin/main > "$work/history.txt"
cd "$work"
```

`gi-stats.py --json` is the `/auto-pilot --stats` report; an installed skill
runs the same script from its `references/scripts/`. Then, in `$work`, list
the candidates grouped by label:

```python
import json, re
closed = json.load(open("closed.json"))
merged = json.load(open("merged.json"))
lookback = json.load(open("stats.json")).get("lookback") or {}
history = open("history.txt", encoding="utf-8", errors="replace").read()
flagged = {pr for key in ("reverted", "reopened", "followed_up")
           for pr in (lookback.get("prs") or {}).get(key) or []}
reverted_shas = set(re.findall(r"^This reverts commit ([0-9a-f]{40})", history, re.M))
flagged |= {int(n) for n in re.findall(r"^Reverts [\w.-]+/[\w.-]+#(\d+)\s*$", history, re.M)}

def section(body, heading):
    return body.split(f"## {heading}\n", 1)[-1].split("\n## ", 1)[0] if f"## {heading}\n" in body else ""

def verification_rows(body):
    rows, inside = [], False
    for line in body.splitlines():
        if line.startswith("## "):
            inside = line.strip() == "## Acceptance Criteria Verification"
        elif inside and line.startswith("|"):
            rows.append([c.strip() for c in line.strip().strip("|").split("|")])
    return rows[2:]  # drop the header and the separator

closing = {}
for pr in merged:
    m = re.match(r"Closes #(\d+)\b", pr.get("body") or "")
    if m:
        closing.setdefault(int(m.group(1)), pr)
for issue in sorted(closed, key=lambda i: i["number"]):
    body, pr = issue.get("body") or "", closing.get(issue["number"])
    if (issue.get("stateReason") != "COMPLETED" or pr is None
            or "<!-- idd:normalized" not in body
            or not section(body, "Acceptance Criteria")
            or "(needs review)" in section(body, "Acceptance Criteria")
            or pr["number"] in flagged
            or (pr.get("mergeCommit") or {}).get("oid") in reverted_shas):
        continue
    rows = verification_rows(pr.get("body") or "")
    if not rows or any(len(r) < 3 or r[1] != "pass" or not r[2] for r in rows):
        continue
    if "## Decision Record" not in pr["body"]:
        continue
    labels = ",".join(sorted(l["name"] for l in issue["labels"])) or "(none)"
    print(f"{labels:<32} #{issue['number']:<5} PR #{pr['number']:<5} "
          f"{pr['mergeCommit']['oid'][:7]}  {issue['title'][:60]}")
```

Read each candidate before you keep it: the filter checks the shape of the
record, and only a person can judge criterion 5.

## Replay one case

For issue `N`, closed by PR `P` with merge commit `M`:

1. **Seed the workspace from the merge base.** Export the tree at `M^` into a
   fresh repository, so the fix is not reachable in its history. `M^` is the
   default branch just before the merge: for a squash merge, the tip the PR
   landed on, which may be newer than where its branch started. When the
   difference matters, use `git merge-base` on the PR's head commit instead:
   `mkdir case-N && git archive M^ | tar -x -C case-N && git -C case-N init -q && git -C case-N add -A && git -C case-N commit -qm base`.
2. **Give the agent the issue, not the answer.** Create the issue in a scratch
   GitHub repository (as the manual cases in `tests/README.md` do) with the
   body from `gh issue view N --json title,body`, and nothing else: no comment,
   no PR link. Never point the agent at the original issue, whose timeline
   links the merged fix.
3. **Run both arms.** Run `/issue-resolver` on the scratch issue once with the
   skills from the default branch (baseline) and once with the changed skills
   (candidate), each in its own fresh copy of the workspace.
4. **Grade each arm.** Judge every acceptance criterion `pass`, `fail` or
   `unverified` with evidence, exactly as the *Acceptance Criteria
   Verification* table does. Add the tests the shipped PR added (`git show M
   --stat`) as hidden tests and run them against the arm's result. Record the
   arm's QA rounds (`qa_cycles`), its tokens (the run-stats footer) and its
   `verification` value from its run-log row.
5. **Compare.** Per case and per label: criteria passed, hidden tests passed,
   QA rounds and tokens, candidate against baseline. A case where the baseline
   arm already fails tells you about the model, not the change; note it and
   keep it out of the verdict.

To run a case blind and with recorded provenance, turn it into a task for the
promotion lane instead (`evals/README.md`, *Promotion lane*): the issue text is
`task.json`'s prompt, the seeded tree is `fixture_repo/`, `gh issue view`
replays from `cassettes.json`, and the acceptance criteria become the rubric's
`criteria`.

## Limits

- **A replay set is not held-out.** The issues, PRs and fixes are public and in
  the repository's history, and a model may have seen them, so a pass can be
  recall. Use the replay set as a regression check (did the change break work
  that used to pass) and the promotion lane's locked held-out tasks for the
  promote or reject decision.
- **The first-pass review PASS rate covers `/auto-pilot` runs only.** The
  run log keeps the first `/issue-pr-review` verdict as `first_review` on an
  auto-pilot row. A PR reviewed any other way, or logged before the field
  existed, has none, and a replay measures it only by running the review on
  each arm's PR.
- **The look-back is only as wide as the run log.** A PR merged without a row
  in this checkout's `.idd/runs.jsonl` is not in `lookback.prs`; the git
  search for revert lines covers it, a reopened issue or a follow-up bug does
  not.
