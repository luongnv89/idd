# Model-data cache — /issue-creator

Follow this file once, before Step 1, when `model_suggestion.enabled` is true.

Run once before Step 1, with `skill_dir` the absolute dirname of this SKILL.md:

```bash
python3 references/scripts/gi-model-cache.py --skill-dir "$skill_dir"
```

The user-level cache lives in `${XDG_CACHE_HOME:-$HOME/.cache}/idd/` (`IDD_CACHE_DIR` overrides), never per-repo or inside the skill folder. The bundled seed is read-only.

- Exit 0: use `state` (`fresh` | `stale` | `seeded` | `installed`), `stale`, `age_days`, `data_version`, `data_date`, `persisted`, and `bands` (effort → two models with per-task costs). Echo every `⚠ gi-model-cache:` stderr line, including `persisted: false`. Stale data warns, never fails; auto mode uses it.
- Exit 3: stop and print the validation error.
- Missing script or `templates/model-data.json`: stop with `✗ Missing bundled dependency`.
- Exit 4 (no valid cache and no readable seed), no `python3`, exit 2, or unparsable stdout: print `⚠ gi-model-cache unavailable — model suggestions disabled for this run`. Continue without suggestions, or follow the manual lifecycle in `references/model-suggestion.md`.
- `--refresh-model-data`: read `references/model-suggestion.md` and force-refresh first (WebFetch, then `--install`).
