# Break-glass at the merge floor

Read when the config sets `risk.break_glass_label` and the floor's
classify returned `tier: sensitive`. The label waives the tier's part of the
*Merge floor* for an incident fix, and only when all three hold:

1. `risk.break_glass_label`, from the config loaded from the default branch,
   is non-empty.
2. The PR carries exactly that label in the read the floor classified on:
   `gh pr view {N} --json labels --jq '[.labels[].name]'`. Never the issue's
   labels or an earlier read; a failed read is no label.
3. The classify output has `"break_glass_eligible": true`. It is `false` when
   a reason is a label (security, CVE, vulnerability) or a CI-workflow,
   secrets, access-policy, security-config or verification-config path: the
   floor stays `unmet`.

**Only a person adds the label**: this skill and `/auto-pilot` never add it
or ask for it.

Nothing else changes: the *Depth gate* keeps `profile = full`, and the
security scan, secret scan, CI wait, acceptance-criteria check and bug proof
still run and still gate. `--auto` never merges `unmet`.

Print `Merge floor: met@{verified_head}:{floor_base} (break-glass: {label})`
under `Evidence`. The returned `merge_floor` stays `met@…:…` exactly; return
`break_glass: true` beside it and set `break_glass_used`. The run-log row is
written only after the merge succeeds (`references/report-templates.md`,
*Auto-Merge*).
