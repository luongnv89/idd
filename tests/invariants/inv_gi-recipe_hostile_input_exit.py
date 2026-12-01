#!/usr/bin/env python3
"""INVARIANT (gi-recipe.py): "This script never exits 1." A base-ref recipe that is not
  valid UTF-8 JSON of the documented shape is exit 3 with nothing launched, and a
  `--changed` list is read whatever its bytes.
RULE: load_recipe reads the recipe inside the parse guard, so a recipe that is not UTF-8,
  or that blows the parser's stack, is exit 3; validate() refuses a NUL or a lone
  surrogate in any argv string, and also a space or a control byte in `app_url` or
  `launch.ready.url`, none of which argv, the environment or a request line can carry; _read_changed decodes bytes the way the
  file system does (surrogateescape), so a non-UTF-8 path is matched, not a crash.
STATUS: FIXED (regression test).
INPUTS: a committed .idd-recipe.json nested 200,000 deep, or holding a 0xff byte; a recipe
  whose launch.command, cleanup argv, app_url or launch.ready.url holds U+D800, U+DC80 or
  U+0000, or whose launch.ready.url holds a space; `--changed` naming a file, and `--changed -` on stdin, holding a 0xff byte.
CHECKS: each recipe probe exits exactly 3 with one `✗ gi-recipe:` line and nothing on
  stdout; each `--changed` probe exits exactly 0 with status `planned`; no traceback.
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

NUL = chr(92) + "u0000"
LOW = chr(92) + "udc80"
SLEEP = [sys.executable, "-c", "import time; time.sleep(30)"]


def recipe(app_url="http://127.0.0.1:{port}", ready="/", command=None, cleanup=None):
    """A valid recipe as JSON text; `raw` fields are spliced in unescaped."""
    data = {"version": 1, "app_url": "@APP@", "launch": {"command": command or SLEEP,
            "ready": {"url": "@READY@", "timeout_s": 2}},
            "capabilities": [{"name": "c", "drive": ["true"]}], "cleanup": cleanup or []}
    return json.dumps(data).replace('"@APP@"', '"' + app_url + '"').replace('"@READY@"', '"' + ready + '"')


RECIPE_PROBES = [
    ("recipe nested 200000 deep", DEEP),
    ("recipe holding a 0xff byte", b'{"version": 1, "_note": "\xff"}'),
    ("launch.command[0] is a lone surrogate", recipe(command=["@S@"]).replace("@S@", SURROGATE).encode()),
    ("launch.command[1] holds a NUL", recipe(command=["true", "@S@"]).replace("@S@", "a" + NUL).encode()),
    ("cleanup argv holds a low surrogate", recipe(cleanup=[["echo", "@S@"]]).replace("@S@", "a" + LOW).encode()),
    ("cleanup argv holds a NUL", recipe(cleanup=[["echo", "@S@"]]).replace("@S@", NUL).encode()),
    ("app_url holds a lone surrogate", recipe(app_url="http://127.0.0.1:{port}/" + SURROGATE).encode()),
    ("app_url holds a NUL", recipe(app_url="http://127.0.0.1:{port}/" + NUL).encode()),
    ("launch.ready.url holds a NUL", recipe(ready="/" + NUL).encode()),
    ("launch.ready.url holds a space", recipe(ready="/a b").encode()),
]


def main():
    hits = []
    total = len(RECIPE_PROBES) + 2
    tmp = tempfile.mkdtemp(prefix="inv-gi-recipe-")
    try:
        for n, (label, data) in enumerate(RECIPE_PROBES):
            repo = os.path.join(tmp, "repo-%d" % n)
            env = git_repo(repo, {".idd-recipe.json": data})
            code, out, err = cli("gi-recipe.py", ["--ref", "HEAD", "--consumer", "resolve", "--changed", "-"],
                                 b"README.md\n", cwd=repo, env=env)
            ok = (code == 3 and not out.strip() and "Traceback" not in err
                  and last_line(err).startswith("✗ gi-recipe:"))
            print(f"{'ok' if ok else 'VIOLATION'}: {label}: exit {code} (want 3); {last_line(err)}")
            if not ok:
                hits.append(label)
        repo = os.path.join(tmp, "repo-changed")
        env = git_repo(repo, {".idd-recipe.json": recipe().encode()})
        changed = os.path.join(tmp, "changed.txt")
        with open(changed, "wb") as fh:
            fh.write(b"\xff\xfe.txt\n")
        for label, source, stdin in (("--changed file holding a 0xff byte", changed, b""),
                                     ("--changed - with a 0xff byte on stdin", "-", b"\xff\xfe.txt\n")):
            code, out, err = cli("gi-recipe.py", ["--ref", "HEAD", "--consumer", "resolve", "--changed", source,
                                                  "--plan"], stdin, cwd=repo, env=env)
            try:
                ok = code == 0 and json.loads(out)["status"] == "planned"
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
    print(f"FIXED: all {total} hostile recipes and changed-path lists exit 3 or 0 as documented")
    return 0


if __name__ == "__main__":
    sys.exit(main())
