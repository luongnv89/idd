# Plan comment — /issue-analysis <N> --plan

Read this file only on a `--plan` run, after Step 9 persisted the analysis.

After the persist succeeds, post the analysis's recommended option as the issue's plan comment, so `/issue-resolver` can build from it (`references/docs/plan-and-claim.md`, *Posting a plan*; format: `references/scripts/gi-plan.py`):

1. **Normalized issues only.** The plan's hash binds it to the body, and the resolver rewrites an un-normalized body before reading the plan. A body without `<!-- idd:normalized v1 -->` (a legacy `gitissue:normalized` one counts) prints *Plan refused — issue not normalized* and posts nothing.
2. Post with `options[recommended_option - 1]` as the option and the analysis's `criteria` list, in the order *Posting a plan* gives: `plan-approved` removed and confirmed gone first, then the comment, then `planned`. A removal that cannot be confirmed prints *Plan approval label not removed* and posts nothing; a failed post prints *Plan comment not posted*. Either way the saved analysis stands: the run ends `PARTIAL`, never `BLOCKED`.

**Resumed run.** <!-- a:ia-plan-resume --> Only when the stage file read after Step 1 carried `plan: "pending"`, pin broken or not, first read the issue as *Reading the issue* in `references/docs/plan-and-claim.md` does (`--claim-label ""`, no `--run`). `plan: current`: the comment is posted — skip step 2, leave `plan-approved` alone, add `planned`, report `✓ posted (recovered)`. Otherwise, and on every run with no such stage, post.

Report the outcome as the `Plan comment:` row of the *Final Report* block in SKILL.md.
