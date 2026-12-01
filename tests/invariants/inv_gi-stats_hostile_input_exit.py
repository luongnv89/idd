#!/usr/bin/env python3
"""INVARIANT (gi-stats.py): a report is printed with exit 0 whatever the run log or the
  gh pages hold; exit 4 is only "not inside a git repository". A hostile line is a skipped
  line, and a gh page that does not parse or has the wrong shape is `github_skipped`.
RULE: load_run_rows splits on "\n" only and catches RecursionError and ValueError per line;
  an integer past 16 characters reads as absent, so no median or total overflows; a
  non-string outcome is compared as text; _gh_page catches RecursionError and ValueError
  and refuses a page whose fields have the wrong JSON type; the text report escapes a
  lone surrogate.
STATUS: FIXED (regression test).
INPUTS: run-log lines nested 200,000 deep, a 5000-digit integer, an object or array as
  `outcome`, 4300-digit `qa_cycles`, `duration_s`, `tokens` and `phases` values beside a
  normal row, a record holding a raw U+2028, a lone-surrogate outcome in the text report;
  gh pages nested 200,000 deep, holding a 5000-digit integer, or a PR whose `number` or
  `labels` has the wrong type.
CHECKS: every probe exits exactly 0 with the expected `runs` row count or
  `github_skipped` reason, never a traceback.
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

ROW = {"ts": "2026-01-01T00:00:00Z", "issue": 1, "mode": "fix", "skill": "issue-resolver",
       "outcome": "merged", "pr": 5, "qa_cycles": 1, "duration_s": 5, "phases": {"a": 1}, "tokens": 10}
GOOD = json.dumps(ROW)
HUGE = "9" * 4300
SEP = chr(0x2028)


def row(**fields):
    return json.dumps(dict(ROW, **fields), ensure_ascii=False)


def raw_number(field, digits):
    """GOOD with one top-level number field written as `digits`."""
    return GOOD.replace('"%s": %s' % (field, ROW[field]), '"%s": %s' % (field, digits), 1)


BIG_PHASE = GOOD.replace('"a": 1', '"a": ' + HUGE)
LOG_PROBES = [
    # (label, run-log text, extra args, expected runs.runs, or None for the text report)
    ("line nested 200000 deep", GOOD + "\n" + "[" * 200000 + "\n", ["--json"], 1),
    ("bare 5000-digit integer", GOOD + "\n" + BIG + "\n", ["--json"], 1),
    ("5000-digit integer inside a row", GOOD + "\n" + raw_number("qa_cycles", BIG) + "\n", ["--json"], 2),
    ("outcome is an object", GOOD + "\n" + row(outcome={"a": 1}) + "\n", ["--json"], 2),
    ("outcome is an array", GOOD + "\n" + row(outcome=["skipped"]) + "\n", ["--json"], 2),
    ("4300-digit qa_cycles", GOOD + "\n" + raw_number("qa_cycles", HUGE) + "\n", ["--json"], 2),
    ("4300-digit duration_s", GOOD + "\n" + raw_number("duration_s", HUGE) + "\n", ["--json"], 2),
    ("4300-digit tokens", GOOD + "\n" + raw_number("tokens", HUGE) + "\n", ["--json"], 2),
    ("two 4300-digit phase values", GOOD + "\n" + BIG_PHASE + "\n" + BIG_PHASE + "\n", ["--json"], 3),
    ("two 4300-digit phase values, text report", GOOD + "\n" + BIG_PHASE + "\n" + BIG_PHASE + "\n", [], None),
    ("raw U+2028 inside a record", GOOD + "\n" + row(skill="a" + SEP + "b") + "\n", ["--json"], 2),
    ("lone-surrogate outcome, text report",
     GOOD + "\n" + row(outcome="x").replace('"x"', '"' + SURROGATE + '"') + "\n", [], None),
]
PAGE = {"number": 5, "body": "Closes #1", "mergedAt": "2026-01-01T00:00:00Z",
        "mergeCommit": {"oid": "a" * 40}, "state": "CLOSED", "stateReason": "COMPLETED",
        "createdAt": "2026-01-01T00:00:00Z", "labels": [{"name": "bug"}], "title": "t"}
UNPARSABLE, SHAPE = "gh printed unparsable JSON", "gh printed an unexpected JSON shape"
GH_PROBES = [
    ("gh page nested 200000 deep", DEEP, UNPARSABLE),
    ("gh page holding a 5000-digit integer", ('[{"number": ' + BIG + "}]").encode(), UNPARSABLE),
    ("gh PR number is an object", json.dumps([dict(PAGE, number={"a": 1})]).encode(), SHAPE),
    ("gh PR number is an array", json.dumps([dict(PAGE, number=[5])]).encode(), SHAPE),
    ("gh follow-up issue's labels is a number", json.dumps([PAGE, dict(
        PAGE, number=2, body="see #5", createdAt="2026-01-03T00:00:00Z", labels=7)]).encode(), SHAPE),
]


def main():
    hits = []
    tmp = tempfile.mkdtemp(prefix="inv-gi-stats-")
    try:
        repo = os.path.join(tmp, "repo")
        env = git_repo(repo)
        os.makedirs(os.path.join(repo, ".idd"))
        log_path = os.path.join(repo, ".idd", "runs.jsonl")
        for label, text, extra, want_rows in LOG_PROBES:
            with open(log_path, "w", encoding="utf-8") as fh:
                fh.write(text)
            code, out, err = cli("gi-stats.py", ["--no-github", "--branch", "main", *extra], cwd=repo, env=env)
            ok = code == 0 and "Traceback" not in err
            if ok and want_rows is not None:
                try:
                    ok = json.loads(out)["runs"]["runs"] == want_rows
                except (ValueError, KeyError, TypeError):
                    ok = False
            print(f"{'ok' if ok else 'VIOLATION'}: {label}: exit {code}; {last_line(err) or last_line(out)}")
            if not ok:
                hits.append(label)
        with open(log_path, "w", encoding="utf-8") as fh:
            fh.write(GOOD + "\n")
        bindir = os.path.join(tmp, "bin")
        os.makedirs(bindir)
        page_path = os.path.join(tmp, "page.json")
        with open(os.path.join(bindir, "gh"), "w") as fh:
            fh.write('#!/bin/sh\ncat "$FAKE_GH_PAGE"\n')
        os.chmod(os.path.join(bindir, "gh"), 0o755)
        gh_env = dict(env, PATH=bindir + os.pathsep + os.environ.get("PATH", ""), FAKE_GH_PAGE=page_path)
        for label, page, reason in GH_PROBES:
            with open(page_path, "wb") as fh:
                fh.write(page)
            code, out, err = cli("gi-stats.py", ["--json", "--branch", "main"], cwd=repo, env=gh_env)
            try:
                seen = json.loads(out)["github_skipped"]
            except (ValueError, KeyError, TypeError):
                seen = None
            ok = code == 0 and seen == reason
            print(f"{'ok' if ok else 'VIOLATION'}: {label}: exit {code}; {last_line(err) or seen}")
            if not ok:
                hits.append(label)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    total = len(LOG_PROBES) + len(GH_PROBES)
    if hits:
        print(f"COUNTEREXAMPLE: {len(hits)} of {total} inputs broke the exit-0 report:", "; ".join(hits))
        return 1
    print(f"FIXED: all {total} hostile run-log lines and gh pages give an exit-0 report")
    return 0


if __name__ == "__main__":
    sys.exit(main())
