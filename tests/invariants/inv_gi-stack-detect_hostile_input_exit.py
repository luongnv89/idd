#!/usr/bin/env python3
"""INVARIANT (gi-stack-detect.py): exit 0 detects (an all-null answer included), exit 3
  refuses a `--rules` file that is not a JSON object of the documented shape; neither the
  rules file nor a tracked dependency file ends the run at exit 1.
RULE: load_rules catches RecursionError and ValueError (a 5000-digit integer) as invalid
  JSON, and reads a `null` table as absent, so the built-in table applies; load_json and
  load_toml read a tracked package.json, pyproject.toml or Cargo.toml that blows the
  parser's stack or holds a 5000-digit integer as empty.
STATUS: FIXED (regression test).
INPUTS: `--rules` nested 200,000 deep, or holding a 5000-digit integer; `--rules` with
  `language`, `framework` or `test_runner` set to null; a tracked package.json nested
  200,000 deep; tracked pyproject.toml and Cargo.toml nested 200,000 and 3000 deep or
  holding a 5000-digit integer. A `language` of [] is checked too: it still replaces the
  built-in table.
CHECKS: each `--rules` parse failure exits exactly 3 with one `✗ gi-stack-detect:` line;
  every other probe exits exactly 0 with the expected language; no traceback.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = os.environ.get("IDD_PROP_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "src", "shared", "scripts")
SURROGATE = chr(92) + "ud800"  # a JSON escape for a lone surrogate
DEEP = b"[" * 200000
BIG = "9" * 5000


def cli(script, args, stdin=b"", cwd=None, env=None, timeout=60):
    """Run the real CLI; returns (exit code, stdout, stderr)."""
    e = dict(env or {k: v for k, v in os.environ.items() if not k.startswith("IDD_")})
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        p = subprocess.run([sys.executable, "-B", os.path.join(SCRIPTS, script)] + list(args),
                           input=stdin, capture_output=True, cwd=cwd, env=e, timeout=timeout)
    except subprocess.TimeoutExpired:
        return "timeout", "", ""
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def git_repo(path, files=None):
    """A one-commit repository on main holding `files` (name -> bytes); returns its env."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("IDD_", "GIT_"))}
    env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_NOSYSTEM="1", HOME=path)
    os.makedirs(path, exist_ok=True)
    for name, data in (files or {}).items():
        os.makedirs(os.path.dirname(os.path.join(path, name)), exist_ok=True)
        with open(os.path.join(path, name), "wb") as fh:
            fh.write(data)
    for cmd in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "--allow-empty", "-m", "init"]):
        subprocess.run(["git", "-c", "commit.gpgsign=false", *cmd], cwd=path, env=env, check=True)
    return env


def last_line(text):
    lines = [line for line in text.strip().splitlines() if line.strip()]
    return lines[-1][:120] if lines else ""


def main():
    rules_probes = [
        ("--rules nested 200000 deep", DEEP, 3, None),
        ("--rules holding a 5000-digit integer", ('{"language": ' + BIG + "}").encode(), 3, None),
        ("--rules language null", b'{"language": null}', 0, "Python"),
        ("--rules framework null", b'{"framework": null}', 0, "Python"),
        ("--rules test_runner null", b'{"test_runner": null}', 0, "Python"),
        ("--rules language [] still replaces the table", b'{"language": []}', 0, None),
    ]
    tree_probes = [
        ("tracked package.json nested 200000 deep", {"package.json": DEEP}, "JavaScript"),
        ("tracked pyproject.toml nested 200000 deep", {"pyproject.toml": b"a=" + DEEP}, "Python"),
        ("tracked pyproject.toml nested 3000 deep",
         {"pyproject.toml": b"a=" + b"[" * 3000 + b"]" * 3000}, "Python"),
        ("tracked pyproject.toml holding a 5000-digit integer",
         {"pyproject.toml": b"[project]\nname = 'x'\nv = " + BIG.encode()}, "Python"),
        ("tracked Cargo.toml nested 200000 deep",
         {"Cargo.toml": b"a=" + DEEP, "src/main.rs": b"fn main() {}"}, "Rust"),
    ]
    hits = []
    total = len(rules_probes) + len(tree_probes)
    tmp = tempfile.mkdtemp(prefix="inv-gi-stack-detect-")
    try:
        repo = os.path.join(tmp, "repo")
        env = git_repo(repo, {"requirements.txt": b"x\n"})
        rules = os.path.join(tmp, "rules.json")
        for label, data, want, language in rules_probes:
            with open(rules, "wb") as fh:
                fh.write(data)
            code, out, err = cli("gi-stack-detect.py", ["--root", repo, "--rules", rules], cwd=repo, env=env)
            ok = code == want and "Traceback" not in err
            if ok and want == 3:
                ok = not out.strip() and last_line(err).startswith("✗ gi-stack-detect:")
            if ok and want == 0:
                try:
                    ok = json.loads(out)["language"] == language
                except (ValueError, KeyError, TypeError):
                    ok = False
            print(f"{'ok' if ok else 'VIOLATION'}: {label}: exit {code} (want {want}); {last_line(err)}")
            if not ok:
                hits.append(label)
        for label, files, language in tree_probes:
            tree = os.path.join(tmp, "tree-%d" % len(os.listdir(tmp)))
            env = git_repo(tree, files)
            code, out, err = cli("gi-stack-detect.py", ["--root", tree], cwd=tree, env=env)
            try:
                ok = code == 0 and json.loads(out)["language"] == language
            except (ValueError, KeyError, TypeError):
                ok = False
            print(f"{'ok' if ok else 'VIOLATION'}: {label}: exit {code} (want 0); {last_line(err)}")
            if not ok:
                hits.append(label)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if hits:
        print(f"COUNTEREXAMPLE: {len(hits)} of {total} inputs missed their documented exit:", "; ".join(hits))
        return 1
    print(f"FIXED: all {total} hostile rules and dependency files exit 0 or 3 as documented")
    return 0


if __name__ == "__main__":
    sys.exit(main())
