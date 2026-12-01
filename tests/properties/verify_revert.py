#!/usr/bin/env python3
"""Check that each property file fails once the bug fix it encodes is reverted.

usage: verify_revert.py PROPERTY_FILE [...]

Each property file declares, as module-level literals:
  FIX    the commit that fixed the bug (short or full sha)
  FILES  repo-relative paths that commit changed and the property exercises
  REVERT_SUBS (optional)  [(path, current_text, pre_fix_text), ...] applied by
         hand when the historical diff no longer reverse-applies to the
         refactored code

For each file the tool copies the tracked working tree to a temp dir, undoes the
fix there, and runs the property with IDD_PROP_ROOT pointing at the copy.
Verdict "yes" needs exit 0 on the current tree and exit 1 (falsified) on the
reverted one; exit 2 there means the property broke for another reason.
Prints one JSON line per property file. Exit 0 when every verdict is "yes".
"""

from __future__ import annotations

import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def repo_root() -> Path:
    out = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True)
    return Path(out.stdout.strip())


def literals(path: Path) -> dict:
    found = {}
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id in {"FIX", "FILES", "REVERT_SUBS"}:
                found[node.targets[0].id] = ast.literal_eval(node.value)
    return found


def copy_tree(root: Path, dest: Path) -> None:
    names = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True).stdout
    tar = subprocess.run(["tar", "--null", "-T", "-", "-cf", "-"], cwd=root, input=names, capture_output=True, check=True)
    subprocess.run(["tar", "-xf", "-", "-C", str(dest)], input=tar.stdout, check=True)


def revert(root: Path, tree: Path, meta: dict) -> str:
    fix, files = meta["FIX"], meta["FILES"]
    diff = subprocess.run(["git", "diff", f"{fix}^", fix, "--", *files], cwd=root, capture_output=True, check=True).stdout
    if diff.strip():
        applied = subprocess.run(["git", "apply", "-R", "--whitespace=nowarn", "-"], cwd=tree, input=diff, capture_output=True)
        if applied.returncode == 0:
            return "reverse-patch"
    subs = meta.get("REVERT_SUBS")
    if subs:
        for rel, current, old in subs:
            target = tree / rel
            body = target.read_text(encoding="utf-8")
            if body.count(current) != 1:
                return f"hand-revert-failed ({rel}: anchor found {body.count(current)} times)"
            target.write_text(body.replace(current, old), encoding="utf-8")
        return "hand-revert"
    for rel in files:
        old = subprocess.run(["git", "show", f"{fix}^:{rel}"], cwd=root, capture_output=True)
        target = tree / rel
        if old.returncode == 0:
            target.write_bytes(old.stdout)
        elif target.exists():
            target.unlink()
    return "pre-fix-file"


def run(prop: Path, tree: Path) -> tuple[int, str]:
    env = dict(os.environ)
    env["IDD_PROP_ROOT"] = str(tree)
    out = subprocess.run([sys.executable, str(prop)], capture_output=True, text=True, env=env, timeout=300)
    return out.returncode, (out.stdout + out.stderr).strip()


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] in {"-h", "--help"}:
        print(__doc__)
        return 0 if len(sys.argv) > 1 else 2
    root = repo_root()
    all_yes = True
    for arg in sys.argv[1:]:
        prop = Path(arg).resolve()
        meta = literals(prop)
        row = {"property": prop.name, "fix": meta.get("FIX")}
        if "FIX" not in meta or "FILES" not in meta:
            row["verdict"] = "no (FIX or FILES missing)"
            all_yes = False
            print(json.dumps(row, ensure_ascii=False))
            continue
        now_rc, now_out = run(prop, root)
        tmp = Path(tempfile.mkdtemp(prefix="idd-prop-revert-"))
        try:
            copy_tree(root, tmp)
            row["revert"] = revert(root, tmp, meta)
            old_rc, old_out = run(prop, tmp)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        row["current_exit"], row["reverted_exit"] = now_rc, old_rc
        ok = now_rc == 0 and old_rc == 1 and not row["revert"].startswith("hand-revert-failed")
        row["verdict"] = "yes" if ok else "no"
        row["reverted_output"] = old_out[-400:]
        if now_rc != 0:
            row["current_output"] = now_out[-400:]
        all_yes = all_yes and ok
        print(json.dumps(row, ensure_ascii=False))
    return 0 if all_yes else 1


if __name__ == "__main__":
    sys.exit(main())
