# ADR — IDD State Files and Repository Security Settings Are Sensitive

**Status:** Accepted (2026-12-18).
**Issue:** [#757](https://github.com/luongnv89/idd/issues/757).
**Related:** [#755](https://github.com/luongnv89/idd/issues/755) (repo risk
profile and overrides), [#518](https://github.com/luongnv89/idd/issues/518)
(sensitive-change gate), [#569](https://github.com/luongnv89/idd/issues/569)
(one risk tier).

## Context

The risk tier (`gi-sensitive.py --classify`) sets the review depth and the
merge floor. The independent review of #755 (round 1, finding N8) found four
kinds of file that steer IDD's own gates or the repository's security settings
and matched no class in the script's tables. A PR that changed only them was
`standard`: it took the light path and could meet the merge floor.

#755 kept the tables as they were and protected the classes they already
marked, so the gap was not a regression of it. This record decides each kind:
sensitive or not, and whether `risk.standard_paths` may relax it.

## Decision

**All four kinds are sensitive, each in a class that is already protected.**

| Kind | Example path | Decision | Class | Matched as | Reason |
|------|--------------|----------|-------|------------|--------|
| `.idd/**` | `.idd/triage.json` | sensitive | `security-config` | A path part named `.idd`, at any depth, and the directory named alone. | The files are inputs IDD reads back: the cached triage (priorities, dependencies, order), the analysis of an issue, the run log and the resume state. `docs/config-schema.md` tells a repository to commit the directory, so a state file can be part of a PR diff. |
| `.gitissue/**` | `.gitissue/triage.json` | sensitive | `security-config` | As `.idd/**`. | The legacy state directory is still read as a fallback, so it is the same input under its old name. |
| `.gitleaksignore` | `.gitleaksignore` | sensitive | `security-config` | The file name, at any depth. | It is the allow-list of the secret scan whose `.gitleaks.toml` is already in this class: a line added to it hides a finding. |
| `.github/settings.yml` | `.github/settings.yaml` | sensitive | `access-policy` | A path ending in `.github/settings.yml` or `.github/settings.yaml`, the form of the Dependabot rule. | Repository settings as code, such as branch protection and collaborators. The bare name `settings.yml` is generic, so it stays `standard` anywhere else. |
| `.github/rulesets/**` | `.github/rulesets/main.json` | sensitive | `access-policy` | The directory `.github/rulesets`, at any depth, and the directory named alone. | Exported repository rulesets define who may push and merge. Ruleset files have no fixed path outside `.github/`, so a bare `rulesets/` directory stays `standard`. |

- **No class is added.** `PROTECTED_CLASSES` already holds `access-policy` and
  `security-config`, so no `risk.standard_paths` glob can drop one of these
  hits and `break_glass_eligible` is false for each, with no further code.
- **The checks sit after `ci-workflow` and `secrets` and before `auth`.** A
  path under one of these directories that also carries an auth word
  (`.idd/token-cache.json`, `.github/rulesets/auth.json`) reports the protected
  class, so every spelling is protected. A workflow or a secrets file found
  there keeps its own class, which is protected too.
- **Names match case-insensitively**, as every table entry does:
  `.IDD/triage.json` and `.GitHub/Settings.YML` get the same class.

## Consequences

- A repository that commits `.idd/` gets the `sensitive` tier on every PR that
  carries a state file, and neither `risk.standard_paths` nor a break-glass
  label lowers it. A PR meant for the light path leaves the state files out.
- A path under `.idd/`, `.gitissue/` or `.github/rulesets/` that was already
  sensitive through a later class (`auth`, `dependency-manifest`,
  `infrastructure`, `migration`, `verification-config`) changes its class
  label. Its tier is unchanged, and `risk.standard_paths` can no longer relax
  it.
- The settings rule matches a path suffix, as the Dependabot rule does, so a
  directory whose name only ends in `.github` is covered too. The gate fails
  closed.
- Every other path keeps its tier. `settings.yml`, `config/settings.yml`,
  `rulesets/main.json`, `.github/branch-protection.yml` and
  `.githooks/pre-commit` are `standard`, as they were.
- The tests: `tests/test-sensitive-gate-518.sh` (G2, G9) pins each class and
  checks this table against the classifier; `tests/test-risk-profile-755.sh`
  (R3, D3) runs the script under `standard_paths: ["**"]` and compares it with
  the frozen copy in `tests/fixtures/risk-profile-755/` on generated paths;
  `tests/invariants/inv_sensitive_tables_classified.py` and
  `inv_sensitive_filename_case.py` cover table membership, first-match order
  and letter case.
