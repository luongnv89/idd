#!/usr/bin/env python3
r"""INVARIANT (gi-sensitive): every file name, directory, suffix and stem listed in
the classifier's own tables is classified into its documented class when it
appears in a path -- none is shadowed into None or into the observe-only class
by an earlier rule, at the repository root or nested -- and the tier is then
"sensitive".  The docstring's class table (src/shared/scripts/gi-sensitive.py:
52-105) and the constants at lines 176-223 are two statements of one rule;
path_class (lines 255-308) is a first-match chain, so ordering could break it.
The same chain keeps a path under a state or ruleset directory in its
protected class, whatever a later class would call it.

STATUS: PROVED by exhaustive enumeration of the complete finite domain: every
entry of LABEL_WORDS, CI_FILES, CI_DIRS, SECRET_SUFFIXES, SECRET_STEMS,
POLICY_FILES, POLICY_PATHS, SECURITY_CONFIG_FILES, STATE_DIRS, AUTH_STEMS,
DEPENDENCY_FILES, DEPENDENCY_SUFFIXES, INFRA_FILES, INFRA_SUFFIXES, INFRA_DIRS,
MIGRATION_DIRS, VERIFICATION_FILES and VERIFICATION_PREFIXES, read from the real module, each
in a root and a nested placement, through the real path_class and classify;
and every auth stem, manifest, infrastructure, migration and verification
entry placed under each state directory and under .github/rulesets.

NOT covered: paths that are not table entries (see the two counterexample
files for letter case and path spelling); whether the tables are the right
tables (encrypt.py, userauth.py and private_key.py are class None by the
documented prefix rule).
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

def main():
    sen = load("gi-sensitive")
    cases = []          # (path, expected class)

    def both(rel, cls):
        cases.append((rel, cls))
        cases.append(("pkg/sub/" + rel, cls))

    for name in sorted(sen.CI_FILES):
        both(name, "ci-workflow")
    for d in sen.CI_DIRS:
        both(d + "build.yml", "ci-workflow")
    cases.append((".circleci/config.yml", "ci-workflow"))
    for suffix in sen.SECRET_SUFFIXES:
        both("server" + suffix, "secrets")
        both("server" + suffix.upper(), "secrets")
    for stem in sen.SECRET_STEMS:
        both(stem + "s.txt", "secrets")
        both("my_" + stem + "_store.py", "secrets")
    for name in (".env", ".envrc", ".env.production", "id_rsa", "id_rsa.pub", "id_ed25519"):
        both(name, "secrets")
    for name in sorted(sen.POLICY_FILES):
        both(name, "access-policy")
    for name in sen.POLICY_PATHS:
        both(name, "access-policy")
    for name in (".github/rulesets", ".github/rulesets/main.json"):
        both(name, "access-policy")
    for name in sorted(sen.SECURITY_CONFIG_FILES):
        both(name, "security-config")
    both("tools/gi-secscan.py", "security-config")
    for d in sorted(sen.STATE_DIRS):
        both(d, "security-config")
        both(d + "/triage.json", "security-config")
    # First-match order: a later class must not claim a state or ruleset path,
    # or risk.standard_paths could relax it.
    later = (["src/" + stem + ".py" for stem in sen.AUTH_STEMS] + sorted(sen.DEPENDENCY_FILES)
             + sorted(sen.INFRA_FILES) + [d + "/0001.sql" for d in sorted(sen.INFRA_DIRS | sen.MIGRATION_DIRS)]
             + sorted(sen.VERIFICATION_FILES))
    for tail in later:
        for d in sorted(sen.STATE_DIRS):
            both(d + "/" + tail, "security-config")
        both(".github/rulesets/" + tail, "access-policy")
    for stem in sen.AUTH_STEMS:
        both("src/" + stem + ".py", "auth")
        both("src/" + stem.capitalize() + "Service.ts", "auth")
        both("src/my_" + stem + "_helper.go", "auth")
    for name in sorted(sen.DEPENDENCY_FILES):
        both(name, "dependency-manifest")
        both(name.capitalize(), "dependency-manifest")
    for suffix in sen.DEPENDENCY_SUFFIXES:
        both("thing" + suffix, "dependency-manifest")
    both("requirements-dev.txt", "dependency-manifest")
    for name in sorted(sen.INFRA_FILES):
        both(name, "infrastructure")
        both(name.capitalize(), "infrastructure")
    for suffix in sen.INFRA_SUFFIXES:
        both("main" + suffix, "infrastructure")
    for name in ("Dockerfile.prod", "docker-compose.override.yml"):
        both(name, "infrastructure")
    for d in sorted(sen.INFRA_DIRS):
        both(d + "/main.txt", "infrastructure")
    for d in sorted(sen.MIGRATION_DIRS):
        both(d + "/0001_init.sql", "migration")
    for name in sorted(sen.VERIFICATION_FILES):
        both(name, "verification-config")
    for prefix in sen.VERIFICATION_PREFIXES:
        both(prefix + "js", "verification-config")
    both("tsconfig.base.json", "verification-config")

    failures = []
    for path, want in cases:
        got = sen.path_class(path)
        result = sen.classify({"labels": [], "paths": [path]})
        want_sensitive = want not in sen.OBSERVE_ONLY
        if got != want or result["sensitive"] != want_sensitive or (
                result["tier"] == "sensitive") != want_sensitive:
            failures.append((path, want, got, result["tier"]))
    labels = 0
    for word in sen.LABEL_WORDS:
        for label in (word, word.upper(), "type:" + word + "-fix"):
            labels += 1
            if sen.classify({"labels": [label], "paths": []})["tier"] != "sensitive":
                failures.append((label, "label", None, "standard"))
    for item in failures[:20]:
        print("COUNTEREXAMPLE: %r expected %s, got class %r tier %s" % item)
    if failures:
        return 1
    print("PROVED: %d table-derived paths and %d labels all classified as documented"
          % (len(cases), labels))
    return 0


if __name__ == "__main__":
    sys.exit(main())
