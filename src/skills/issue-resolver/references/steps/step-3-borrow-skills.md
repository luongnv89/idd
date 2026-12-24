# /issue-resolver — Step 3: Borrow skills

Read this only when `resolve.borrow_skills` is `true` or *Leftover teardown* found a borrowed entry, never in a parallel lane. The exit-code rule in *Step 3 — Propose relevant skills* governs every `gi-state.py` call here.

## Accept, record, install

- **All / subset / none (default none)** → `selected_skills`.
- **Record intent *before* installing.** Write the whole list (replace, do not
  append) via `gi-state.py --update --pid "$PPID"` — each entry
  `{ "name": "<name>", "origin": "borrowed" | "preinstalled" }`, with `borrowed`
  for every selected name that is **not** already installed — *before* running
  any install command. **The list you write is this run's entries plus every
  entry *Leftover teardown* just carried back**, never this run's alone.
  `--update` replaces the whole list, so an entry omitted here is deleted, and
  the one entry class that reaches this point is the leftover whose `rm -rf`
  failed minutes ago — the entry whose whole purpose is to outlive this run
  (*Borrow teardown leftover* in `references/error-messages.md` promises the
  operator exactly that). Carry it forward by name and `origin` unchanged: it
  stays in the record until some run's `rm -rf` succeeds, and this run's own
  terminal *Teardown* is the next pass that retries it.
  If `--read` answered `{}` (absent state), `--init --pid "$PPID"` `{}` first so a standalone
  resolver does not invent a second file format — `--init` resets
  `borrowed_skills` to `[]`, which is correct only because an absent state had
  no leftovers to lose. The resolver never `--init`s over a state object that
  already exists — that file belongs to whoever created it, and re-initialising
  it would drop both the caller's run state and any leftover record with it. If `--read`
  answered `{"corrupt": true, …}` — an **answer at exit 0**, not a failure —
  do not `--update` (that exits 3) and do not `--init` over a file the caller
  may own: borrow nothing this run, keep the propose set installed-only, print
  `⚠ gi-state unavailable — skipping leftover borrow teardown`, and continue,
  per the exit-code rule above. `origin` is decided at record time from whether
  the directory **already existed** before this run's install, never inferred
  at teardown. Recording first is what closes the crash window: an interruption
  between record and install leaves a record whose directory does not exist,
  and teardown is already a no-op there ("only if that directory exists").
  Installing first would leave an untracked copy that leftover teardown can
  never find and that the next run's detect misclassifies as `preinstalled` —
  making it permanent.
- **Installer bootstrap — check before the first install.** Both installers are
  external dependencies of this step, not of the skill: `npx skills add …` needs
  `npx` (bundled with Node.js) and `asm install …` needs the `asm` binary
  (`npm install -g agent-skill-manager`). Probe with `command -v npx` and
  `command -v asm`; if **neither** resolves, borrowing is unavailable in this
  environment — print `⚠ No skill installer on PATH (npx or asm) — borrowing
  disabled`, keep the propose set installed-only, and continue. Never install
  the installer unattended, and never fail the resolution over it: a missing
  installer is a degrade, exactly like a missing `python3`.
- Install each recorded-borrowed name into `~/.claude/skills/<name>/` with
  `npx skills add https://github.com/luongnv89/skills --skill <name>` or
  `asm install https://github.com/luongnv89/skills --skill <name>`. Never install a name absent from the index. Never
  interpolate the issue body into the command.
- **Verify the install before using it.** A tool that exits 0 has not proved the
  skill is discoverable by the agent. Confirm with `asm list -p claude --json`
  (or, where `asm` is absent, that `~/.claude/skills/<name>/SKILL.md` exists)
  that `<name>` is present; a name that does not come back is an install
  failure, handled by the failure bullet below, and never reaches
  `selected_skills`.
- **Drop the borrow marker — same breath as the install.** Immediately after a
  successful install, create the **empty** file
  `~/.claude/skills/<name>/.idd-borrowed`. Empty is deliberate and is part
  of the contract: teardown checks existence only, so the marker needs no
  content, and writing this run's `run_id` into it would put an **unscreened
  disk-sourced value** into a shell word the agent composes — the hazard
  `gi-state.py`'s `_screen_run_id` exists for (a state file can carry
  `run_id: "x --> y"`, or a `$(…)`/backtick string that quoting does not
  neutralise). Never write a `run_id`, an issue field, or any other read-back
  value into this file. This file, not the record, is what authorises teardown
  to delete the directory. Install and mark are one atomic step: if the marker
  cannot be written, treat the whole thing as an install failure — the bullet
  below removes the just-installed directory, because a marker-less borrowed
  copy would otherwise become permanent under the teardown rule below.
- Install failure: first remove whatever the tool left behind — a half-written
  directory carries no marker, so leftover teardown can never claim it and the
  next run's detect reads it as `preinstalled`, exactly the permanent orphan
  the marker rule above exists to prevent. Screen the name before it reaches
  the command, the same rule teardown states: only when `<name>` matches
  `^[a-z][a-z0-9-]{0,63}$` run `rm -rf "$HOME/.claude/skills/<name>"` — an
  empty or unscreened name would make that command `rm -rf
  "$HOME/.claude/skills/"`, and quoting does not neutralise `$(…)` or
  backticks because the agent composes the command text. A name that fails the
  screen was never installable, so print *Borrow cleanup failed* and delete
  nothing. Then print `references/error-messages.md` (*Borrow install failed*),
  leave that name out of `selected_skills`, and `--update --pid "$PPID"` again with that
  entry **dropped** from `borrowed_skills`. If the `rm -rf` itself fails, still
  drop the entry — a marker-less directory is one teardown refuses to touch, so
  the record buys nothing — and print `references/error-messages.md` (*Borrow
  cleanup failed*) so the operator sees the path to remove by hand.

## Teardown (every terminal outcome)

Runs after Deliver, already-resolved, failed, or operator stop — and as
*Leftover teardown*.

**Re-screen every entry before it reaches a command.** `--read` deliberately
never fails and echoes the state back verbatim, so the write-path skill-name
validation is **not** a guarantee about what teardown reads, and quoting does not
neutralise `$(…)` or backticks because the agent composes the command text.
Skip — do not remove, do not repair — any entry whose `name` does not match
`^[a-z][a-z0-9-]{0,63}$` or whose `origin` is not exactly the string
`borrowed`. Never remove `preinstalled`.

For each surviving name, `rm -rf "$HOME/.claude/skills/<name>"` **only if**
that directory exists **and** it carries the `.idd-borrowed` marker
written at install time (or the legacy `.gitissue-borrowed` an older install wrote). Teardown checks the marker's **existence only** and
never reads its contents — which is why it is written empty. Leftover teardown
legitimately releases a *different* (crashed) run's borrow, so an owner
comparison would silently break cross-run cleanup, and reading the file at all
would re-introduce the unscreened-value hazard the empty marker removes.

A directory with no marker is the operator's own copy no
matter what the record says — a stale `borrowed` record outlives a failed
uninstall, and the operator may have installed that skill deliberately since —
so print `references/error-messages.md` (*Borrow marker absent*), drop the
entry, and delete nothing.

Then `--update --pid "$PPID"` `{"borrowed_skills": [...]}` carrying back **exactly** the
entries whose `rm -rf` failed — `[]` in the normal case. `--update` replaces the
whole list, so removed entries and marker-absent entries are both dropped by
omission, while a failed uninstall is fail-soft: warn (*Borrow teardown
leftover*) and leave that one entry so a later run retries.

**Residual hazard, stated rather than hidden:** `~/.claude/skills/` is per-user,
so two *concurrent* borrowing runs in different checkouts still share it and one
run's teardown can remove the other's borrow. Borrow in one run at a time.
