#!/usr/bin/env bash
# test-agent-text-rules.sh — rules that CLAUDE.md, AGENTS.md and docs/DEVELOPMENT.md
# used to state as prose, now decided by a check (agent text audit).
#
#   T1  no skill invokes a bundled script as ./references/scripts/<name>.py;
#   T2  every skill has its own references/error-messages.md;
#   T3  the marketplace entry never sets "strict": false;
#   T4  issue-creator templates: marker, standard sections, Reporter Context,
#       no codebase-analysis sections;
#   T5  Python is stdlib-only and the repo has no third-party package manifest;
#   T6  every skill whose sources cite gi-config.py prints the exact first-run
#       hint in its SKILL.source.md;
#   T7  every data-reading gh call in a fenced block under src/ carries --json;
#   T8  every fenced ✗ block under src/ carries a To fix: line (inline ✗ rows
#       inside a fence whose first non-blank line does not start with ✗ are exempt);
#   T9  no gh … --json command in skill text (src/, runtime docs) merges stderr
#       into the output it parses (2>&1, &>, |&, >& file).
#
# Usage: bash tests/test-agent-text-rules.sh
# Returns: exit 0 if all checks pass, exit 1 on failure
set -uo pipefail

ROOT="${IDD_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
PASS=0
FAIL=0
pass() { echo "  ✓ $1"; PASS=$((PASS + 1)); }
fail() { echo "  ✗ $1"; FAIL=$((FAIL + 1)); }

# ── T1: python3 references/scripts/<name>.py, never ./references/scripts/ ──
# Zip and tar installs (and some npx-style copies) drop the exec bit; the
# committed 0755 is a human convenience, not a runtime guarantee.
hits="$(grep -rnF -- './references/scripts/' "$ROOT/src" "$ROOT/skills" 2>/dev/null || true)"
if [ -z "$hits" ]; then
  pass "T1: no ./references/scripts/ invocation in src/ or skills/"
else
  fail "T1: invoke bundled scripts as python3 references/scripts/<name>.py (installs drop the exec bit):"
  echo "$hits" | sed 's/^/      /'
fi

# ── T2: each skill owns references/error-messages.md ──────────────────────
n=0
for d in "$ROOT"/src/skills/*/ "$ROOT"/src/internal-skills/*/; do
  [ -d "$d" ] || continue
  n=$((n + 1))
  rel="${d#"$ROOT"/}"
  if [ -f "$d/references/error-messages.md" ]; then
    pass "T2: ${rel}references/error-messages.md exists"
  else
    fail "T2: ${rel} has no references/error-messages.md (each skill keeps its own error catalog)"
  fi
done
[ "$n" -gt 0 ] || fail "T2: no skill directories found under src/"

# ── T3: marketplace entry never sets "strict": false ──────────────────────
# With a plugin manifest present, "strict": false makes the plugin fail to load.
for m in "$ROOT/.claude-plugin/marketplace.json"; do
  if python3 - "$m" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
bad = [p.get("name") for p in d.get("plugins", []) if p.get("strict") is False]
sys.exit(1 if bad else 0)
PY
  then pass "T3: ${m#"$ROOT"/} sets no \"strict\": false"
  else fail "T3: ${m#"$ROOT"/} sets \"strict\": false — the plugin then fails to load"
  fi
done

# ── T4: issue-creator templates ───────────────────────────────────────────
# /issue-creator is intent-only: consumer skills (resolver, triage, analysis)
# scan the codebase fresh at execution time, so no template carries analysis.
for t in bug feature improvement; do
  f="$ROOT/src/skills/issue-creator/templates/$t.md"
  if [ ! -f "$f" ]; then fail "T4: templates/$t.md missing"; continue; fi
  [ "$(head -1 "$f")" = '<!-- idd:normalized v1 -->' ] \
    && pass "T4: $t.md starts with the normalization marker" \
    || fail "T4: $t.md must start with <!-- idd:normalized v1 -->"
  for h in Type Description Screenshots 'Acceptance Criteria' Metadata; do
    grep -qx "## $h" "$f" && pass "T4: $t.md has ## $h" || fail "T4: $t.md lacks the standard section ## $h"
  done
  grep -q '^> \*\*Reporter Context\*\*' "$f" \
    && pass "T4: $t.md preserves the Reporter Context blockquote" \
    || fail "T4: $t.md lacks the > **Reporter Context** blockquote"
  bad="$(grep -nE '^#+ *(Affected Files|Technical Notes|Architecture Constraints|Implementation Hints)' "$f" || true)"
  [ -z "$bad" ] && pass "T4: $t.md has no codebase-analysis section" \
    || fail "T4: $t.md carries a codebase-analysis section (issue-creator is intent-only): $bad"
done

# ── T5: stdlib-only Python, no package manifest ───────────────────────────
# An import guarded by try/except ImportError is optional (gi-config.py may use
# PyYAML when present) and is allowed.
out="$(cd "$ROOT" && python3 - <<'PY'
import ast, glob, sys
files = sorted(set(glob.glob("src/shared/scripts/*.py") + glob.glob("scripts/**/*.py", recursive=True)
                   + glob.glob("tests/**/*.py", recursive=True)))
local = {f.rsplit("/", 1)[-1][:-3] for f in files}
# Deprecated stdlib aliases that newer interpreters drop from stdlib_module_names.
STDLIB_ALIASES = {"sre_parse", "sre_constants", "sre_compile"}
bad = []
for f in files:
    tree = ast.parse(open(f, encoding="utf-8").read(), f)
    guarded = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Try) and any(
            isinstance(h.type, ast.Name) and h.type.id in ("ImportError", "ModuleNotFoundError")
            or isinstance(h.type, ast.Tuple) and any(getattr(e, "id", "") in ("ImportError", "ModuleNotFoundError") for e in h.type.elts)
            for h in n.handlers):
            for s in n.body:
                for m in ast.walk(s):
                    guarded.add(id(m))
    for n in ast.walk(tree):
        if id(n) in guarded:
            continue
        mods = []
        if isinstance(n, ast.Import):
            mods = [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            mods = [n.module]
        for m in mods:
            top = m.split(".")[0]
            if top not in sys.stdlib_module_names and top not in local and top not in STDLIB_ALIASES:
                bad.append(f"{f}:{n.lineno}: import {m}")
print(len(files))
print("\n".join(bad))
PY
)"
count="$(echo "$out" | head -1)"
bad="$(echo "$out" | tail -n +2)"
if [ -z "$bad" ] && [ "${count:-0}" -gt 0 ]; then
  pass "T5: $count Python files import only the standard library"
else
  fail "T5: third-party import (keep build, tests and shared scripts stdlib-only):"
  echo "$bad" | sed 's/^/      /'
fi
for mf in package.json requirements.txt pyproject.toml setup.py setup.cfg Pipfile Pipfile.lock poetry.lock package-lock.json yarn.lock pnpm-lock.yaml uv.lock; do
  [ -e "$ROOT/$mf" ] && fail "T5: third-party package manifest $mf at the repo root"
done
pass "T5: manifest scan done"

# ── T6: a skill that loads config prints the exact first-run hint ──────────
# A skill that finds no .idd.yml tells the user how to customize; /init-idd,
# which writes the file, cites no gi-config.py and is not held to it.
hint='○ First run — using default config. Run /init-idd to customize.'
n=0
for d in "$ROOT"/src/skills/*/ "$ROOT"/src/internal-skills/*/; do
  [ -d "$d" ] || continue
  grep -rqF -- 'gi-config.py' "$d" || continue
  n=$((n + 1))
  rel="${d#"$ROOT"/}"
  if grep -qF -- "$hint" "$d/SKILL.source.md" 2>/dev/null; then
    pass "T6: ${rel}SKILL.source.md prints the first-run hint"
  else
    fail "T6: ${rel} loads config via gi-config.py but its SKILL.source.md lacks the exact hint: $hint"
  fi
done
[ "$n" -gt 0 ] || fail "T6: no skill citing gi-config.py found under src/"

# ── T7: data-reading gh calls in fenced blocks carry --json ───────────────
# The forms that read tracker data (gh issue|pr|repo|run|label|release
# view|list, gh pr checks) carry --json with explicit fields, so no step
# parses gh's text output. Text-output forms are exempt by design: gh pr diff,
# gh run view --log-failed. Write verbs return no data. Only fenced blocks are
# scanned: a command an agent runs or a hint it prints lives in one, while a
# **Trigger:** line names a command as prose.
out="$(python3 - "$ROOT" <<'PY'
import glob, re, sys
root = sys.argv[1]
READ = re.compile(r"(?<![\w./-])gh[ \t]+(?:(?:issue|pr|repo|run|label|release)[ \t]+(?:view|list)|pr[ \t]+checks)(?![\w-])")
FENCE = re.compile(r"\s*(```+|~~~+)")
CLOSE = re.compile(r"\s*(```+|~~~+)\s*$")
files = sorted(glob.glob(root + "/src/**/*.md", recursive=True))
bad = []
for f in files:
    fence = None
    lines = open(f, encoding="utf-8").read().split("\n")
    i = 0
    while i < len(lines):
        line, n = lines[i], i + 1
        m = FENCE.match(line)
        if m:
            tok = m.group(1)
            if fence is None:
                fence = tok
            elif CLOSE.match(line) and tok[0] == fence[0] and len(tok) >= len(fence):
                fence = None
            i += 1
            continue
        if fence is not None:
            while line.endswith("\\") and i + 1 < len(lines):
                i += 1
                line = line[:-1] + " " + lines[i]
            for c in READ.finditer(line):
                cmd = re.split(r"\|\||&&|[|;]|\$\(|\)", line[c.start():])[0]
                if re.search(r"--json(?![\w-])", cmd) or re.match(r"gh[ \t]+run[ \t]+view\b.*--log-failed", cmd):
                    continue
                bad.append(f"{f[len(root) + 1:]}:{n}: {cmd.strip()}")
        i += 1
print(len(files))
print("\n".join(bad))
PY
)"
count="$(echo "$out" | head -1)"
bad="$(echo "$out" | tail -n +2)"
if [ -z "$bad" ] && [ "${count:-0}" -gt 0 ]; then
  pass "T7: every data-reading gh call in a fenced block of $count src/ files carries --json"
else
  fail "T7: data-reading gh call without --json (docs/platform-github.md, driver rule 1):"
  echo "$bad" | sed 's/^/      /'
fi

# ── T8: every fenced ✗ block under src/ carries a To fix: line ────────────
# docs/terminal-style.md (Error Format): a ✗ block states what went wrong and
# a To fix: line; a Docs: line is optional and appears only when a page
# explains the error. A block is a fenced block whose first non-blank line
# starts with ✗. Per-line ✗ rows inside another fence (e.g. a validation list
# or batch summary starting with ●, ◆, or ⚠) are exempt by this rule.
out="$(python3 - "$ROOT" <<'PY'
import glob, re, sys
root = sys.argv[1]
FENCE = re.compile(r"\s*(```+|~~~+)")
CLOSE = re.compile(r"\s*(```+|~~~+)\s*$")
files = sorted(glob.glob(root + "/src/**/*.md", recursive=True))
blocks, bad = 0, []
for f in files:
    fence, start, body = None, 0, []
    for n, line in enumerate(open(f, encoding="utf-8").read().split("\n"), 1):
        m = FENCE.match(line)
        if m and fence is None:
            fence, start, body = m.group(1), n, []
        elif m and CLOSE.match(line) and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
            fence = None
            text = [l for l in body if l.strip()]
            if text and text[0].lstrip().startswith("✗"):
                blocks += 1
                if not any(re.match(r"\s*To fix:", l) for l in text):
                    bad.append(f"{f[len(root) + 1:]}:{start}: {text[0].strip()}")
        elif fence is not None:
            body.append(line)
print(blocks)
print("\n".join(bad))
PY
)"
count="$(echo "$out" | head -1)"
bad="$(echo "$out" | tail -n +2)"
if [ -z "$bad" ] && [ "${count:-0}" -gt 0 ]; then
  pass "T8: all $count fenced ✗ blocks under src/ carry a To fix: line"
else
  fail "T8: ✗ block without a To fix: line (docs/terminal-style.md, Error Format):"
  echo "$bad" | sed 's/^/      /'
fi

# ── T9: JSON from a gh call is read from stdout only ──────────────────────
# gh writes notices on stderr (gh pr view prints a multi-line hint: block), so
# text that merges the two streams no longer starts with JSON and the parse
# fails. No gh … --json command in skill text (src/ and the runtime docs,
# fenced or inline) may merge stderr into its output: 2>&1, &>, |& or >& file.
# Discarding stdout (>/dev/null 2>&1) is not a parse and is allowed. The scan
# joins backslash-continued lines, cuts a command at a backtick, blanks its
# quoted spans, then cuts it at ) ; && ||.
t9_scan() {
  python3 - "$1" <<'PY'
import glob, re, sys
root = sys.argv[1]
GH = re.compile(r"(?<![\w./-])gh[ \t]+")
MERGE = re.compile(r"2>&1|&>|\|&|(?<![0-9<])>&(?![0-9-])")
DISCARD = re.compile(r"(?<![0-9&])>\s*/dev/null\s+2>&1")
QUOTED = re.compile(r"'[^'\n]*'|\"(?:[^\"\\\n]|\\.)*\"")
files = sorted(glob.glob(root + "/src/**/*.md", recursive=True) + glob.glob(root + "/docs/*.md"))
bad = []
for f in files:
    lines = open(f, encoding="utf-8").read().split("\n")
    i = 0
    while i < len(lines):
        n, line = i + 1, lines[i]
        while line.endswith("\\") and i + 1 < len(lines):
            i += 1
            line = line[:-1] + " " + lines[i]
        i += 1
        for g in GH.finditer(line):
            cmd = line[g.start():].split("\x60")[0]
            cmd = QUOTED.sub(lambda q: q.group(0)[0] + " " * (len(q.group(0)) - 2) + q.group(0)[0], cmd)
            cmd = re.split(r"&&|\|\||;|\)", cmd)[0]
            if not re.search(r"--json(?![\w-])", cmd):
                continue
            if MERGE.search(DISCARD.sub(" ", cmd)):
                bad.append(f"{f[len(root) + 1:]}:{n}: {cmd.strip()}")
print(len(files))
print("\n".join(bad))
PY
}
out="$(t9_scan "$ROOT")"
count="$(echo "$out" | head -1)"
bad="$(echo "$out" | tail -n +2)"
if [ -z "$bad" ] && [ "${count:-0}" -gt 0 ]; then
  pass "T9: no gh --json command in $count skill/runtime-doc files merges stderr into its output"
else
  fail "T9: gh --json command merges stderr into parsed output (docs/platform-github.md, driver rule 1):"
  echo "$bad" | sed 's/^/      /'
fi
# The scan must catch what it guards: plant each merge form (tagged MERGE),
# plus forms it must leave alone (tagged KEEP), in a scratch tree.
fx="$(mktemp -d)"
mkdir -p "$fx/src/x" "$fx/docs"
cat > "$fx/src/x/a.md" <<'MD'
~~~bash
gh pr view 1 --json number 2>&1 | jq .  # MERGE1
~~~
Run `gh pr checks 1 --json name |& jq . # MERGE2`, then:
`x="$(gh pr view 1 --json body &> /tmp/o)" # MERGE3`.
~~~bash
gh pr view 1 --json title >& /tmp/o  # MERGE4
x="$(gh pr view 1 --json body --jq '(.body)' 2>&1)"  # MERGE5
gh pr view 1 --json number,title \
  --jq .title 2>&1  # MERGE6
gh pr view 1 --json state 2>&1 | jq . >/dev/null 2>&1  # MERGE7
gh issue view 1 --json state >/dev/null 2>&1 || echo gone  # KEEP1
gh pr view 1 --json body 2>"$err"  # KEEP2
gh pr view 1 --json body --jq '"2>&1 " + .body' \
  2>"$err"  # KEEP3
~~~
MD
fx_bad="$(t9_scan "$fx" | tail -n +2)"
# A planted command's first line must be reported: its tag can fall past the
# cut, or sit on a continuation line.
t9_line() {
  n="$(grep -n "$1" "$fx/src/x/a.md" | cut -d: -f1)"
  while [ "$n" -gt 1 ] && sed -n "$((n - 1))p" "$fx/src/x/a.md" | grep -q '\\$'; do n=$((n - 1)); done
  echo "$n"
}
fx_missed="" fx_kept=""
for k in 1 2 3 4 5 6 7; do
  printf '%s\n' "$fx_bad" | grep -q "^src/x/a.md:$(t9_line "MERGE$k"):" || fx_missed="$fx_missed MERGE$k"
done
for k in 1 2 3; do
  printf '%s\n' "$fx_bad" | grep -q "^src/x/a.md:$(t9_line "KEEP$k"):" && fx_kept="$fx_kept KEEP$k"
done
rm -rf "$fx"
fx_hits="$(printf '%s\n' "$fx_bad" | grep -c 'src/x/a.md:' || true)"
if [ -z "$fx_missed$fx_kept" ] && [ "$fx_hits" -eq 7 ]; then
  pass "T9: the scan flags 2>&1, |&, &>, >& file, a quoted jq filter, a continued line and a merge before >/dev/null 2>&1, and spares >/dev/null 2>&1 and 2>\"\$err\""
else
  fail "T9: the scan missed a planted merge (${fx_missed:- none}) or flagged an allowed form (${fx_kept:- none}):"
  printf '%s\n' "$fx_bad" | sed 's/^/      /'
fi

echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"
echo "  Passed: $PASS"
echo "  Failed: $FAIL"
[ "$FAIL" -eq 0 ] || { echo "  ✗ agent-text rule checks failed"; exit 1; }
echo "  ✓ agent-text rules hold"
exit 0
