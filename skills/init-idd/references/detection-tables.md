# Detection tables — /init-idd

The tables `references/scripts/gi-stack-detect.py` applies. Read this file only for a
field Step 1's `unresolved` names, or after Step 1 printed
`⚠ gi-stack-detect unavailable — detecting inline`. A run the script resolved in
full needs none of it.

## Language Detection

Check for these files anywhere in the repository:

| File | Language |
|------|----------|
| `package.json` | JavaScript, or TypeScript when the file mentions `typescript` anywhere |
| `requirements.txt`, `pyproject.toml`, `setup.py`, `Pipfile` | Python |
| `go.mod` | Go |
| `Cargo.toml` | Rust |
| `pom.xml`, `build.gradle`, `build.gradle.kts` | Java |
| `Gemfile` | Ruby |
| `*.csproj`, `*.sln` | C# |

If several language markers exist, use the shallowest one; at equal depth, the row that comes first in this table. If none is detected, use empty state.

## Framework Detection

Parse dependency files to identify frameworks. Test the rows in order and take the first match: `next` and `nuxt` come before `react` and `vue` because every Next.js or Nuxt project also depends on those.

| Dependency name | Framework |
|-----------------|-----------|
| `next` | Next.js |
| `nuxt` | Nuxt.js |
| `angular`, `@angular/core` | Angular |
| `react`, `react-dom` | React |
| `vue` | Vue.js |
| `express` | Express |
| `fastify` | Fastify |
| `django` | Django |
| `fastapi` | FastAPI |
| `flask` | Flask |
| `rails`, `railties` | Rails |
| `spring-boot`, `spring-core` | Spring |
| `gin-gonic/gin` | Gin |
| `actix-web` | Actix |
| `ASP.NET`, `Microsoft.AspNetCore` | ASP.NET |

Check `package.json` dependencies/devDependencies, `requirements.txt` lines, `pyproject.toml` dependencies, `Gemfile` gems, `go.mod` require blocks, `Cargo.toml` dependencies, `pom.xml`/`build.gradle` dependencies.

If no framework is detected, print the `○ skip` Framework row (not an error).

## Test Runner Detection

Look for these files and patterns:

| Marker | Test runner |
|--------|-------------|
| `jest.config.js`, `jest.config.ts`, `jest.config.mjs`, `"jest"` in `package.json` | Jest |
| `vitest.config.js`, `vitest.config.ts`, `"vitest"` in `package.json` | Vitest |
| `.mocharc.yml`, `.mocharc.js`, `"mocha"` in `package.json` | Mocha |
| `karma.conf.js` | Karma |
| `pytest.ini`, `pyproject.toml` with `[tool.pytest]`, `setup.cfg` with `[tool:pytest]`, `conftest.py` | pytest |
| `unittest` imports in test files | unittest |
| `_test.go` files | Go test |
| `#[cfg(test)]` in `.rs` files | Cargo test |
| `src/test/` directory (Java) | JUnit |
| `spec/` directory with `Gemfile` containing `rspec` | RSpec |
| `*.test.js`, `*.spec.js`, `*.test.ts`, `*.spec.ts` files | (infer from config) |

If no test runner detected, use empty state.

## Existing Issue Templates

Check for `.github/ISSUE_TEMPLATE/` directory. If it exists, count the number of template files inside.

## Repo Size

Count files in the repository (excluding `.git/`, `node_modules/`, `vendor/`, `__pycache__/`, `.venv/`, `venv/`, `dist/`, `build/`, `.next/`, `target/`):

| Count | Size |
|-------|------|
| < 100 | small |
| 100 – 999 | medium |
| 1000 or more | large |

Use `git ls-files` for an efficient count (only tracked files), or fall back to a find command excluding common vendor directories.

## Custom rules

Pass `--rules FILE` to replace a built-in table for a repository the defaults do
not describe — a JSON object of `{"language": [[glob, name]], "framework":
[[dependency, name]], "test_runner": [[kind, pattern, name]]}`, where each key
replaces the matching table outright.

## Derived defaults

The script's `derived` block carries these three values. Apply the tables by
hand only when Step 1 degraded.

### Test Timeout (`resolve.test_timeout`)

| Repo size | Timeout |
|-----------|---------|
| small | 60 |
| medium | 300 |
| large | 600 |

### Auto Test (`resolve.auto_test`)

- If a test runner was detected: `true`
- If no test runner detected: `false`

### Stale Threshold (`triage.stale_threshold_days`)

| Repo size | Threshold |
|-----------|-----------|
| small | 7 |
| medium | 14 |
| large | 30 |
