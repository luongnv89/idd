# Break-glass at the merge floor

Read when the loaded config sets `risk.break_glass_label` and the floor's
classify returned `tier: sensitive`. The label waives the tier's part of the
*Merge floor* for an incident fix, and only when all three hold:

1. `risk.break_glass_label`, from the config loaded from the default branch,
   is non-empty.
2. The PR carries exactly that label, read from the PR at verify time:
   `gh pr view {N} --json labels --jq '[.labels[].name]'`. Never the issue's
   labels or an earlier read; a failed read is no label.
3. The classify output has `"break_glass_eligible": true`. It is `false` when
   a reason is a label (security, CVE, vulnerability) or a CI-workflow,
   secrets, access-policy or security-config path: the floor stays `unmet`.

Nothing else changes: the *Depth gate* keeps `profile = full`, and the
security scan, secret scan, CI wait, acceptance-criteria check and bug proof
still run and still gate. `--auto` never merges `unmet`.

Print `Merge floor: met@{verified_head}:{floor_base} (break-glass: {label})`
under `Evidence`. The returned `merge_floor` stays `met@…:…` exactly; return
`break_glass: true` beside it.

**Run log.** Only when this skill itself merges (never under `--no-merge`;
`/auto-pilot` writes `break_glass: true` on its own row), append
`{"issue":L,"mode":"interactive|auto","skill":"issue-pr-review","outcome":"break_glass_merged","pr":N,"break_glass":true}`
(`L` the linked issue) with `python3 references/scripts/gi-runlog.py --append`.
Exit 3: fix the record, never raw-append it; any other failure is non-fatal.
