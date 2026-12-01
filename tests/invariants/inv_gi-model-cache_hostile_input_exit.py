#!/usr/bin/env python3
"""INVARIANT (gi-model-cache.py): exit 0 serves model data, 3 refuses caller input, 4 means
  no usable data; a model-data document or a config value never ends the run at exit 1.
RULE: costs_by_name reads `providers.*.models` only when it is an array, so a validated
  document whose `models` is a number or a boolean serves its bands with no costs; the
  config reader takes an integer of at most 18 digits, so a longer one stays text and
  `cache_ttl_days` refuses it at exit 3 instead of raising past CPython's 4300-digit limit.
STATUS: FIXED (regression test).
INPUTS: `providers.openai.models` and `providers.anthropic.models` set to 1.5 and to true,
  each in the `--install` payload, the bundled seed and the cache file;
  `model_suggestion.cache_ttl_days` and `model_suggestion.enabled` of 5000 digits in
  `--config`.
CHECKS: each document probe exits exactly 0 with its bands; the 5000-digit
  `cache_ttl_days` exits exactly 3 with one `✗ gi-model-cache:` line; the unused
  `enabled` key exits 0. No probe prints a traceback.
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

# The state that proves the hostile document itself was served.
STATE = {"--install payload": "installed", "bundled seed": "seeded", "cache file": "fresh"}
SEED_PATH = os.path.join(ROOT, "src", "skills", "issue-creator", "templates", "model-data.json")


def document(provider, value):
    with open(SEED_PATH, encoding="utf-8") as fh:
        data = json.load(fh)
    data["providers"][provider]["models"] = value
    return json.dumps(data).encode()


def main():
    with open(SEED_PATH, encoding="utf-8") as fh:
        seed = fh.read().encode()
    date = json.loads(seed)["last_fetched"][:10]
    probes = []
    for provider in ("openai", "anthropic"):
        for value in (1.5, True):
            doc = document(provider, value)
            for where in ("--install payload", "bundled seed", "cache file"):
                probes.append((f"{provider}.models = {json.dumps(value)} in the {where}", where, doc, 0))
    for key, want in (("cache_ttl_days", 3), ("enabled", 0)):
        probes.append((f"model_suggestion.{key} of 5000 digits", "config",
                       f"model_suggestion:\n  {key}: {BIG}\n".encode(), want))
    hits = []
    for label, where, data, want in probes:
        tmp = tempfile.mkdtemp(prefix="inv-gi-model-cache-")
        try:
            skill = os.path.join(tmp, "skill")
            cache = os.path.join(tmp, "cache")
            os.makedirs(os.path.join(skill, "templates"))
            os.makedirs(cache)
            with open(os.path.join(skill, "templates", "model-data.json"), "wb") as fh:
                fh.write(data if where == "bundled seed" else seed)
            args = ["--skill-dir", skill, "--cache-dir", cache, "--now", date]
            stdin = b""
            if where == "--install payload":
                args += ["--install", "-", "--no-config"]
                stdin = data
            elif where == "cache file":
                with open(os.path.join(cache, f"model-data-{date}.json"), "wb") as fh:
                    fh.write(data)
                args.append("--no-config")
            elif where == "config":
                config = os.path.join(tmp, ".idd.yml")
                with open(config, "wb") as fh:
                    fh.write(data)
                args += ["--config", config]
            else:
                args.append("--no-config")
            code, out, err = cli("gi-model-cache.py", args, stdin, cwd=tmp)
            ok = code == want and "Traceback" not in err
            if ok and want == 0:
                try:
                    report = json.loads(out)
                    ok = bool(report["bands"]) and report["state"] == STATE.get(where, report["state"])
                except (ValueError, KeyError, TypeError):
                    ok = False
            if ok and want == 3:
                ok = not out.strip() and last_line(err).startswith("✗ gi-model-cache:")
            print(f"{'ok' if ok else 'VIOLATION'}: {label}: exit {code} (want {want}); {last_line(err)}")
            if not ok:
                hits.append(label)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    if hits:
        print(f"COUNTEREXAMPLE: {len(hits)} of {len(probes)} inputs missed their documented exit:", "; ".join(hits))
        return 1
    print(f"FIXED: all {len(probes)} hostile documents and config values exit 0 or 3 as documented")
    return 0


if __name__ == "__main__":
    sys.exit(main())
