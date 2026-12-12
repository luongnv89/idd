# flat.bash — read a split skill as one document (tests/lib/skill_flat.py).
#
# Sourced by tests/*.sh; never executed as a test case (the `.bash` extension
# keeps it out of the `git ls-files 'tests/*.sh'` glob, as anchors.bash explains).
#
# skill_flat <skill-dir>
#   Prints the path of a file holding the skill's SKILL body with every block a
#   per-step reference now carries spliced back at its pointer, in reading
#   order. Use it where an assertion is about the skill's contract; read the
#   SKILL file itself where the assertion is about that file (its line cap, its
#   pointers, its frontmatter). The file lives under the ignored tests/tmp/ and
#   is named for the calling script's PID, so two test runs in one checkout
#   never share it; files older than two hours are pruned on each call.
#   Returns 1, printing nothing, when the document cannot be built.
skill_flat() {
  local dir="$1" lib out tag
  lib="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  case "$dir" in */src/*) tag=src ;; *) tag=built ;; esac
  mkdir -p "$lib/../tmp/flat" || return 1
  find "$lib/../tmp/flat" -name '*.md' -mmin +120 -delete 2>/dev/null || true
  out="$lib/../tmp/flat/$tag-$(basename "$dir").$$.md"
  python3 "$lib/skill_flat.py" "$dir" >"$out.part" || { rm -f "$out.part"; return 1; }
  mv -f "$out.part" "$out"
  printf '%s\n' "$out"
}
