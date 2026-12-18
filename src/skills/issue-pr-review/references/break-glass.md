# Break-glass at the merge floor

Read when `risk.break_glass_label` is set and the floor's classify returned
`tier: sensitive`. The label waives the tier's part of the *Merge floor* only
when all three hold:

1. `risk.break_glass_label`, in the default branch's config, is non-empty.
2. The PR carries exactly that label in the read the floor classified on
   (`gh pr view {N} --json labels --jq '[.labels[].name]'`). Never the issue's
   labels or an earlier read; a failed read is no label.
3. The classify output has `"break_glass_eligible": true` (`false` for a
   security, CVE or vulnerability label or a CI-workflow,
   secrets, access-policy, security-config or verification-config path).

**Only a person adds the label**: this skill and `/auto-pilot` never add it
or ask for it. The *Depth gate* keeps `profile = full`; the
security scan, secret scan, CI wait, acceptance-criteria check and bug proof
still gate. `--auto` never merges `unmet`.

Print `Merge floor: met@{verified_head}:{floor_base} (break-glass: {label})`
under `Evidence`. The returned `merge_floor` stays `met@…:…` exactly; return
`break_glass: true` beside it and set `break_glass_used`. The run-log row is
written only after the merge succeeds (`references/report-templates.md` →
*Break-glass row*).
