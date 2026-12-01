#!/usr/bin/env python3
r"""INVARIANT (gi-receipt): verified is true only when the stored file "is a
regular file (not a symlink) that parses, carries schema 1, names this SHA,
records a clean tree and review: clean, was written by this user on this
host" (src/shared/scripts/gi-receipt.py:51-56).  /issue-pr-review skips its own
QA on the strength of that answer.

Relied on at: gi-receipt.py:279-296 -- the checks use ==, so JSON true and 1.0
equal the integer 1, and a float uid equals the integer uid.

STATUS: COUNTEREXAMPLE (low severity) for the literal reading: a receipt whose
schema is true or 1.0, or whose executor.uid is a float, still verifies.  The
rest of the grid -- 40+ single-field mutations (wrong sha, another commit's
receipt copied under this name, dirty tree, other user/host, malformed tests,
a symlink in place of the file, each required key deleted) -- is refused.  That
part is bounded evidence, not a proof: "no forged field verifies" stays
UNRESOLVED beyond this grid.  The store is writable only by the same user, so
the loose equality opens no new write surface.  Exit 1 = a mutation verified.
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

def git(*args, cwd):
    return subprocess.run(
        ["git", "-c", "user.name=inv", "-c", "user.email=inv@example.invalid",
         "-c", "commit.gpgsign=false", "-c", "init.defaultBranch=work", *args],
        cwd=cwd, capture_output=True, text=True,
    )


def make_repo(tmp):
    repo = os.path.join(tmp, "repo")
    os.makedirs(repo)
    git("init", "-q", cwd=repo)
    with open(os.path.join(repo, "a.txt"), "w") as fh:
        fh.write("x\n")
    git("add", "-A", cwd=repo)
    if git("commit", "-q", "-m", "init", cwd=repo).returncode != 0:
        raise SystemExit(2)
    return repo, git("rev-parse", "HEAD", cwd=repo).stdout.strip()


def main():
    tmp = scratch()
    try:
        repo, sha = make_repo(tmp)
        record = {"tool": "issue-resolver", "profile": "full", "cycles": 1, "review": "clean",
                  "tests": {"count": 3, "sha": sha, "command": "pytest"}, "ui": "skipped"}
        rc, out, err = cli("gi-receipt", ["--write"], stdin=json.dumps(record).encode(), cwd=repo)
        if rc != 0:
            print("setup failed:", last_line(err))
            return 2
        path = json.loads(out)["path"]
        with open(path) as fh:
            good = json.load(fh)

        def verdict():
            data = json.loads(cli("gi-receipt", ["--verify", sha], cwd=repo)[1])
            return data["verified"], data["reason"]

        if verdict() != (True, "ok"):
            print("setup failed: the untouched receipt does not verify")
            return 2
        ex = good["executor"]
        other = "f" * 40 if sha != "f" * 40 else "e" * 40
        grid = [("delete " + k, {x: v for x, v in good.items() if x != k})
                for k in ("schema", "sha", "clean_tree", "review", "profile", "cycles", "executor", "artifacts")]
        def put(key, value):
            grid.append(("%s = %r" % (key, value), dict(good, **{key: value})))
        for v in (0, 2, "1", None, [1], True, 1.0):
            put("schema", v)
        for v in (other, sha.upper(), sha + "\n", sha[:39], None, 5):
            put("sha", v)
        for v in (False, 1, "true", None):
            put("clean_tree", v)
        for v in ("dirty", "Clean", None, True):
            put("review", v)
        for v in ("fast", "FULL", None, ["full"]):
            put("profile", v)
        for v in (-1, True, "1", 1.5, None):
            put("cycles", v)
        for label, v in (("None", None), ("{}", {}), ("uid + 1", dict(ex, uid=(ex["uid"] or 0) + 1)),
                         ("other host", dict(ex, host="elsewhere")), ("other user", dict(ex, user="mallory")),
                         ("uid as string", dict(ex, uid=str(ex["uid"]))),
                         ("uid as float", dict(ex, uid=float(ex["uid"] or 0)))):
            grid.append(("executor " + label, dict(good, executor=v)))
        for v in (None, {}, [5], [{"path": 1, "sha256": "x"}]):
            put("artifacts", v)
        for v in (5, {}, {"count": -1, "sha": sha, "command": "t"}, {"count": 1, "sha": "zz", "command": "t"},
                  {"count": 1, "sha": sha, "command": " "}):
            put("tests", v)
        for v in (5, ["x"]):
            put("ui", v)

        verified, refused = [], 0
        for label, mutated in grid:
            with open(path, "w") as fh:
                json.dump(mutated, fh)
            ok, reason = verdict()
            if ok:
                verified.append(label)
            else:
                refused += 1
        # the receipt of another commit copied under this commit's name
        with open(path, "w") as fh:
            json.dump(dict(good, sha=other), fh)
        refused += 0 if verdict()[0] else 1
        # a symlink in place of the regular file
        side = os.path.join(tmp, "side.json")
        with open(side, "w") as fh:
            json.dump(good, fh)
        os.unlink(path)
        os.symlink(side, path)
        ok, reason = verdict()
        if ok:
            verified.append("symlink to a valid receipt")
        else:
            refused += 1
        print("mutations refused: %d   mutations that still verify: %r" % (refused, verified))
        if verified:
            print("COUNTEREXAMPLE: verified: true for a receipt that is not literally "
                  "schema 1 / this uid:", verified)
            return 1
        print("claim held on this grid of %d mutations" % refused)
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
