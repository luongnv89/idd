#!/usr/bin/env python3
r"""INVARIANT: a branch name that gi-branch prints with exit 0 is usable as a branch:
git accepts it as a ref name, and it follows docs/naming-conventions.md
(lowercase, hyphens, no spaces). The script's reason to exist is that the
branch is then handed to git unattended by /auto-pilot.

ENFORCED IN: src/shared/scripts/gi-branch.py derive() -- a configured
resolve.branch_prefix other than "auto" must fullmatch _CUSTOM_PREFIX_RE
(empty, or lowercase letters and digits joined by single "-" or "/", optionally
ending in one), else exit 3. The prefix is read from .idd.yml, which the
docstring calls attacker-controlled ("arrives with a pull request's branch"),
and /auto-pilot hands the branch to git unattended.

WHAT THE TEST CHECKS: with a config file containing
    resolve:
      branch_prefix: "--force-"
and: gi-branch.py 42 --title "Add dark mode" --config <that file>
the script must not exit 0 (it parsed as an option to git). The same holds for
"a b;" (space and ";") and "Issue-" (uppercase; git accepts it, the naming
convention does not). The sibling prefixes "issue-" and "team/" pin the other
side: they must still exit 0 with a name git accepts.

Exit 0 = every emitted branch is a valid ref and the valid prefixes still
work; exit 1 = a counterexample.
"""

import importlib.util
import os
import subprocess
import sys

sys.dont_write_bytecode = True
ROOT = os.environ.get("IDD_PROP_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "src", "shared", "scripts")


def load(name):
    """Import the real script by path (no model of it is re-typed here)."""
    spec = importlib.util.spec_from_file_location(
        name.replace("-", "_"), os.path.join(SCRIPTS, name + ".py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def cli(name, args, stdin=b"", cwd=None, timeout=60, env=None):
    """Run the real script as its documented CLI; returns (exit, stdout, stderr)."""
    full_env = dict(os.environ if env is None else env)
    full_env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", os.path.join(SCRIPTS, name + ".py"), *args],
        input=stdin, capture_output=True, cwd=cwd, timeout=timeout, env=full_env,
    )
    return (
        proc.returncode,
        proc.stdout.decode("utf-8", "replace"),
        proc.stderr.decode("utf-8", "replace"),
    )


def last_line(text):
    lines = [line for line in text.strip().splitlines() if line.strip()]
    return lines[-1] if lines else ""

import json
import tempfile


def main():
    violations = 0
    with tempfile.TemporaryDirectory(prefix="inv-branch-") as workdir:
        for prefix in ("--force-", "a b;", "Issue-", "issue-", "team/"):
            config = os.path.join(workdir, "idd.yml")
            with open(config, "w", encoding="utf-8") as handle:
                handle.write("resolve:\n  branch_prefix: " + json.dumps(prefix) + "\n")
            code, out, err = cli("gi-branch", ["42", "--title", "Add dark mode", "--config", config],
                                 cwd=workdir)
            branch = json.loads(out)["branch"] if code == 0 else None
            git_ok = branch is not None and subprocess.run(
                ["git", "check-ref-format", "--branch", branch], capture_output=True, cwd=workdir
            ).returncode == 0
            conventional = branch is not None and branch == branch.lower() and " " not in branch
            print(f"branch_prefix {prefix!r}: exit={code} stdout={out.strip()}")
            print(f"    git check-ref-format --branch accepts it: {git_ok}; lowercase/no-space: {conventional}")
            if code == 0 and not (git_ok and conventional):
                violations += 1
            if prefix in ("issue-", "team/") and not (code == 0 and git_ok and conventional):
                print(f"    a valid custom prefix was refused or produced an unusable name")
                violations += 1
    if violations:
        print(f"COUNTEREXAMPLE: {violations} of 5 prefixes broke the rule (an invalid prefix "
              "exited 0, or a valid one did not)")
        return 1
    print("FIXED: an exit-0 branch from a custom prefix is a lowercase name git accepts; "
          "invalid prefixes are exit 3")
    return 0


if __name__ == "__main__":
    sys.exit(main())
