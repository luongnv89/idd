#!/usr/bin/env python3
r"""INVARIANT: a branch name that gi-branch prints with exit 0 is usable as a branch:
git accepts it as a ref name, and it follows docs/naming-conventions.md
(lowercase, hyphens, no spaces). The script's reason to exist is that the
branch is then handed to git unattended by /auto-pilot.

RELIED ON AT: src/shared/scripts/gi-branch.py:330-331 -- a configured
resolve.branch_prefix other than "auto" is used verbatim ("prefix =
branch_prefix") with no validation, and line 449 reads it from .idd.yml, which
the docstring itself calls attacker-controlled ("arrives with a pull request's
branch", lines 32-36). main() prints the result and returns 0 (lines 463-472);
the only signal is "valid": false plus a stderr warning worded "(custom prefix)".

STATUS: COUNTEREXAMPLE.
Minimal input: a config file containing
    resolve:
      branch_prefix: "--force-"
and: gi-branch.py 42 --title "Add dark mode" --config <that file>
Observed: exit 0, {"branch": "--force-42-add-dark-mode", ..., "valid": false};
          git check-ref-format --branch rejects it (it would parse as an option).
Also exit 0 for branch_prefix "a b;" -> "a b;42-add-dark-mode" (space and ";")
and for "Issue-" -> "Issue-42-add-dark-mode" (uppercase; git accepts it, the
naming convention does not).
Expected: exit 3 for a prefix that cannot start a branch name.

CONSEQUENCE: low to moderate. The JSON carries valid: false, and the callers
pass the name to git as one quoted argument after "-b", so git rejects it and
the lane fails rather than running anything; but a consumer that reads only
".branch" and the exit code gets a name that is not a branch, from a config
value the script documents as untrusted. Reachability: one line in .idd.yml.

Exit 0 = every emitted branch is a valid ref; exit 1 = counterexample reproduced.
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
        for prefix in ("--force-", "a b;", "Issue-"):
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
    if violations:
        print(f"COUNTEREXAMPLE: {violations} of 3 prefixes produced exit 0 with a name that is "
              "not a valid/conventional branch (expected exit 3)")
        return 1
    print("holds for these probes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
