# Review contract — /init-idd

The rules for the *Step 4 — Report* block in SKILL.md. Apply them at every
terminal outcome: a generated, merged, or replaced config, a cancel, and an early
stop. The run-stats footer still prints last (`references/run-stats.md`).

## Result first

The first row after the header is `Result:`, with one status and the main
finding or stop reason:

| Status | Condition |
|---|---|
| `DONE` | `.idd.yml` was written, re-read, and passed all three checks in *Validate the written config* (parses as YAML, no placeholder left, `platform` present). |
| `PARTIAL` | `.idd.yml` was written, but no YAML parser was available, so the parse check did not run. |
| `BLOCKED` | The run stopped before a validated config existed: failed prerequisite, missing bundled dependency, `gi-stack-detect` exit 3, an existing file that does not parse in merge mode, a failed write, or a failed validation. Name the error block that stopped it. |
| `CANCELLED` | `.idd.yml` (or a legacy-only `.gitissue.yml`) already existed and was kept unchanged — the user chose `cancel`, or auto mode took the safe default. |

A merge-strategy warning or skip does not change the status: it is a repository
setting, not part of the generated config. Neither does the starter recipe: it
is printed, never written.

The header names the outcome: `◆ Init IDD — setup complete` for `DONE` and
`PARTIAL`, `— stopped` for `BLOCKED`, `— cancelled` for `CANCELLED`. On `BLOCKED`
and `CANCELLED`, print only `Result`, `.gitignore`, `Evidence`, `Uncertainty`,
`Decision`, and `Next action` — no detection rows for a scan that did not run.
The *Ignore Rule* runs before every later outcome, so its row is always real;
it is `○ skip (not reached)` only after a prerequisite or precheck stop.

## Evidence

Name the checks that actually ran and what they returned:

- `gi-stack-detect` exit code, or `inline` when Step 1 degraded to the tables.
- The marker file behind each detected value (`language_source`,
  `test_runner_source`) and `file_count_source` (`git ls-files` or a walk).
- The path written and the parser that re-read it (`PyYAML` or `ruby`).
- The merge-strategy reads that ran (see `references/merge-strategy-check.md`).

The `Recipe:` row (SKILL.md *Starter recipe*) is `✓ starter printed
(capabilities: {n})` or `○ skip ({reason})`: `recipe on {default_branch}`,
`no entry point`, `no default branch`, or `detection inline`.

Print `✓` only for a check that ran and passed. Print `○ skip` for a check that
did not run and `⚠ warn` for one that ran with a finding. The `Validation:` row
establishes only that the file parses, has no placeholder token, and names a
`platform` — not that each value suits the project.

## Uncertainty

Label inferences separately from observed checks:

- Language, framework, and test runner come from marker files and dependency
  names. No build or test command ran, so `resolve.auto_test: true` assumes the
  detected runner works.
- A field the agent resolved by hand (named in `unresolved`, or every field after
  an inline degrade) is an inference; say which fields.
- A skipped validation or merge-strategy read leaves that property unknown.
- In merge mode, preserved values were not re-checked against the new scan.

Print `Uncertainty: none beyond marker-file detection` when nothing else applies.

## Decision

Print `Decision: No approval needed.` This skill writes `.idd.yml` and the
`.gitignore` entry, and commits nothing. The overwrite/merge/cancel prompt is the only gate, and it is
answered before the report (auto mode answers it with cancel). Name the remaining user actions separately on the
`Next action:` row:

- `DONE` / `PARTIAL`: review and commit `.idd.yml` (and `.gitignore` when it
  changed), then `/issue-creator`.
  After a legacy merge or overwrite, also `git rm .gitissue.yml`.
  Add each merge-strategy `To fix:` command, the parse check on `PARTIAL`,
  and committing a printed starter recipe.
- `BLOCKED`: the `To fix:` command of the error that stopped the run.
- `CANCELLED`: re-run `/init-idd` and choose `merge` or `overwrite` to change
  the file; for a legacy-only `.gitissue.yml`, `git mv .gitissue.yml .idd.yml`.

## Format rule

The default format is the static terminal block in SKILL.md *Step 4 — Report*.
If the user asks for another format (for example a Markdown table or a diff against
the previous file), produce it from the same values and keep the `Result`,
`Evidence`, `Uncertainty`, and `Decision` rows. If the host cannot render the
requested format, say so and print the terminal block.

## Row variations

The *Step 4 — Report* block in SKILL.md shows every row passing. Replace a row
with its variant below when its condition holds.

**No framework detected** — show:
```
  Framework:         ○ skip (not detected)
```

**No language detected** — show:
```
  Language:          ⚠ warn (unknown — using generic defaults)
```
And earlier in the flow, print:
```
○ Could not detect project language. Using generic defaults.
  Tip: add a package.json, requirements.txt, or go.mod to help detection.
```

**No test runner detected** — show:
```
  Test runner:       ⚠ warn (none — auto_test disabled)
```
And earlier in the flow, print:
```
○ Could not detect test runner. Setting resolve.auto_test: false.
  Tip: configure your test command in .idd.yml after setup.
```

**Validation could not run** — no YAML parser available; show:
```
  Validation:        ⚠ warn (skipped — no YAML parser available)
```
and set `Result: PARTIAL — config written; parse check skipped`.

**No issue templates** — show:
```
  Templates:         ○ skip (none found)
```

**Existing issue templates** — show:
```
  Templates:         ✓ .github/ISSUE_TEMPLATE/ ({N} templates)
```

**Merge mode** — change Config line:
```
  Config:            ✓ merged into existing .idd.yml ({N} new, {M} preserved)
```

**Overwrite mode** — change Config line:
```
  Config:            ✓ replaced .idd.yml with new config
```

**Ignore rule** — `○ already ignored` when nothing was added; `⚠ warn (write failed)` after *Could not update .gitignore*.

## Edge cases

- **Config already exists** (or only legacy `.gitissue.yml`) — interactive runs show an overwrite / merge / cancel prompt; auto mode skips it, takes cancel, and prints the `⚠ Auto mode:` line. Neither prints a diff of detected vs current values, and neither skips the *Ignore Rule*.
- **Unrecognized language** — writes the full template with generic defaults; the Language row prints its `⚠ warn` variant.
- **Not a git repository** — prints the exact error from `references/error-messages.md` and stops; no file is written.
- **Empty repo (no source files)** — writes the full template with the small-repo defaults; the Language and Test runner rows print their `⚠ warn` variants.
