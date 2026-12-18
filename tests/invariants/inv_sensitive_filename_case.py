#!/usr/bin/env python3
r"""INVARIANT (gi-sensitive): the tier of a path does not depend on the letter case
of a file name the tools themselves resolve case-insensitively.  On macOS and
Windows .IDD.YML IS .idd.yml, .ENV IS .env, ID_RSA IS id_rsa.

Relied on at: src/shared/scripts/gi-sensitive.py path_class, which compares the
lower-cased file name against lower-case tables (CI_FILES, the .env / id_rsa
secrets, POLICY_FILES, POLICY_PATHS, SECURITY_CONFIG_FILES, STATE_DIRS and the
later classes alike).

STATUS: FIXED (regression test).  For each documented spelling and a case
variant of it (.ENV, ID_RSA, .IDD.YML, .Gitleaks.toml, jenkinsfile, and the
state and repository-settings paths in PAIRS) this runs
the real --classify and requires the variant to be tier "sensitive" whenever
the documented spelling is.  The gi-config probe shows why it matters: on a
case-insensitive file system gi-config loads .IDD.YML as the repository's
configuration, the file that sets the gates.

Exit 0 = every case variant keeps the sensitive tier; exit 1 = one lost it.
"""

import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = os.environ.get("IDD_PROP_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "src", "shared", "scripts")


def load(name):
    """Import the real script (hyphenated file name) as a module."""
    path = os.path.join(SCRIPTS, name + ".py")
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cli(name, args, stdin=b"", cwd=None, env=None):
    """Run the real script as a subprocess; return (exit, stdout, stderr)."""
    e = dict(os.environ)
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    e.pop("IDD_AUTO_MODE", None)
    if env:
        e.update(env)
    p = subprocess.run(
        [sys.executable, "-B", os.path.join(SCRIPTS, name + ".py"), *args],
        input=stdin, capture_output=True, cwd=cwd, env=e,
    )
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def last_line(text):
    lines = text.strip().splitlines()
    return lines[-1] if lines else ""


def scratch():
    """A temp dir outside any git work tree (honours TMPDIR); callers remove it."""
    return tempfile.mkdtemp(prefix="idd-inv-")

PAIRS = ((".env", ".ENV"), ("id_rsa", "ID_RSA"), (".idd.yml", ".IDD.YML"),
         (".gitleaks.toml", ".Gitleaks.toml"), ("Jenkinsfile", "jenkinsfile"),
         (".gitleaksignore", ".GitLeaksIgnore"), (".idd/triage.json", ".IDD/triage.json"),
         (".github/settings.yml", ".GitHub/Settings.YML"),
         (".github/rulesets/main.json", ".GITHUB/RuleSets/main.json"))


def tier(path):
    rc, out, err = cli("gi-sensitive", ["--classify"], stdin=json.dumps({"labels": [], "paths": [path]}).encode())
    return json.loads(out)["tier"] if rc == 0 else "exit %d" % rc


def main():
    downgraded = []
    for documented, variant in PAIRS:
        a, b = tier(documented), tier(variant)
        print("  %-26s tier %-10s | %-26s tier %s" % (documented, a, variant, b))
        if a == "sensitive" and b != "sensitive":
            downgraded.append(variant)
    tmp = scratch()
    try:
        with open(os.path.join(tmp, ".IDD.YML"), "w") as fh:
            fh.write("review:\n  auto_merge: true\n")
        insensitive = os.path.isfile(os.path.join(tmp, ".idd.yml"))
        print("this file system is case-insensitive:", insensitive)
        if insensitive:
            rc, out, err = cli("gi-config", ["--schema", os.path.join(ROOT, "docs", "config-schema.md")], cwd=tmp)
            data = json.loads(out) if rc == 0 else {}
            print("gi-config in a directory holding only .IDD.YML -> exit %d, config_file %r, first_run %r, "
                  "review.auto_merge %r" % (rc, data.get("config_file"), data.get("first_run"),
                                            data.get("config", {}).get("review.auto_merge")))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if downgraded:
        print("COUNTEREXAMPLE: tier standard for", downgraded)
        return 1
    print("FIXED: a file name's letter case never lowers its tier")
    return 0


if __name__ == "__main__":
    sys.exit(main())
