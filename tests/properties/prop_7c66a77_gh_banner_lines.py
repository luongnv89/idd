"""Bug #374 (fix 7c66a77): a banner line before gh's JSON made the duplicate scorer unusable.

Shells that decorate command output (mise prints "mise ~/.config/mise/config.toml
tools: gh@2.97.0") put a non-JSON line in front of the issue list. The scorer
fed the whole capture to json.loads, failed, and exited 4 on every run.

Properties:
- any leading banner lines followed by a JSON issue array give exactly the
  issues the array alone gives, whatever the banner text, line endings and
  JSON layout;
- output that carries no issue array at all (banner only, empty, or a JSON
  object) is still reported as unavailable, i.e. exit 4, never as a backlog;
- the same holds end to end through the CLI with a gh stub on PATH.

Banner lines here do not begin with "[" or "{" and no blank line precedes
them: the fix looks for the first line that starts with one of those.
"""

import json
import os
import shutil
import string
import subprocess
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import proptest  # noqa: E402
from proptest import load, prop, run, text  # noqa: E402

FIX = "7c66a77"
FILES = ["src/shared/scripts/gi-dup-score.py"]

SCRIPT = "src/shared/scripts/gi-dup-score.py"
dup = load(SCRIPT)

WORDS = string.ascii_letters + string.digits + " .,:;/~@=-_()[]{}\"'#!"
PROSE = WORDS + "\n\t\\éñ日本✓"
BANNERS = [
    "mise ~/.config/mise/config.toml tools: gh@2.97.0",
    "direnv: loading ~/work/.envrc",
    "Warning: a new release of gh is available [2.97.0 -> 2.98.1]",
    "asdf: using {gh 2.97.0}",
    "DEPRECATED: set GH_PAGER=cat",
]


def banner_line(rnd):
    line = rnd.choice(BANNERS + [text(rnd, WORDS, 1, 40)]) + text(rnd, WORDS, 0, 10)
    line = line.lstrip().lstrip("[{").lstrip()
    return rnd.choice(["", "  ", "\t"]) + (line or "banner")


def banner(rnd):
    newline = rnd.choice(["\n", "\n", "\r\n"])
    lines = [banner_line(rnd) for _ in range(rnd.randint(1, 3))]
    # A blank line may separate the banner from the payload.
    return newline.join(lines) + newline + rnd.choice(["", "", newline])


def issues(rnd):
    return [
        {
            "number": rnd.randint(1, 9999),
            "title": text(rnd, PROSE, 1, 30),
            "body": text(rnd, PROSE, 0, 80),
            "labels": [{"name": text(rnd, string.ascii_lowercase + "-: ", 1, 10)} for _ in range(rnd.randint(0, 3))],
        }
        for _ in range(rnd.randint(0, 5))
    ]


def render(rnd, value):
    payload = json.dumps(value, indent=rnd.choice([None, None, 2, 4]), ensure_ascii=rnd.choice([True, False]))
    return payload + rnd.choice(["", "\n", "\n\n"])


def gh_prints(stdout):
    dup._RUN_GH = lambda command, unavailable: types.SimpleNamespace(returncode=0, stdout=stdout, stderr="")


def issue_list(stdout):
    """What the scorer makes of gh's stdout: the issue list, or the Unavailable it raised."""
    gh_prints(stdout)
    try:
        return dup._gh_issue_list(100, None, "number,title,body,labels")
    except dup.Unavailable as exc:
        return exc


@prop()
def leading_banner_lines_do_not_hide_the_issue_list(rnd):
    backlog = issues(rnd)
    stdout = banner(rnd) + render(rnd, backlog)
    got = issue_list(stdout)
    assert got == backlog, f"gh stdout {stdout!r} gave {got!r}, want the {len(backlog)} issues after the banner"


@prop()
def a_plain_issue_list_is_read_as_is(rnd):
    backlog = issues(rnd)
    stdout = rnd.choice(["", "\n", "  "]) + render(rnd, backlog)
    got = issue_list(stdout)
    assert got == backlog, f"gh stdout {stdout!r} gave {got!r}, want its {len(backlog)} issues"


@prop()
def output_without_an_issue_array_is_unavailable(rnd):
    shape = rnd.choice(["banner only", "empty", "blank", "banner then object", "object"])
    stdout = {
        "banner only": banner(rnd),
        "empty": "",
        "blank": rnd.choice([" ", "\n", "\n\n", "\t\n"]),
        "banner then object": banner(rnd) + render(rnd, {"message": text(rnd, WORDS, 0, 20)}),
        "object": render(rnd, {"message": text(rnd, WORDS, 0, 20)}),
    }[shape]
    got = issue_list(stdout)
    assert isinstance(got, dup.Unavailable), f"gh stdout {stdout!r} ({shape}) was accepted as a backlog: {got!r}"


def score_via_cli(stdout, workdir):
    """Run the real CLI against a gh stub that prints stdout verbatim."""
    bindir = workdir / "bin"
    bindir.mkdir(exist_ok=True)
    (workdir / "gh.out").write_bytes(stdout.encode("utf-8"))
    stub = bindir / "gh"
    stub.write_text('#!/bin/sh\nexec cat "$(dirname "$0")/../gh.out"\n', encoding="utf-8")
    stub.chmod(0o755)
    env = dict(os.environ, PATH=str(bindir) + os.pathsep + os.environ.get("PATH", ""))
    request = {"mode": "create", "items": [{"index": 1, "title": "Ship duplicate scorer", "keywords": [], "type": "feature"}]}
    return subprocess.run(
        [sys.executable, str(proptest.ROOT / SCRIPT)],
        input=json.dumps(request), capture_output=True, text=True, cwd=workdir, env=env, timeout=60,
    )


@prop(examples=8)
def the_cli_scores_through_a_banner_and_still_exits_4_without_json(rnd):
    backlog = issues(rnd)
    workdir = Path(tempfile.mkdtemp(prefix="idd-prop-banner-"))
    try:
        stdout = banner(rnd) + render(rnd, backlog)
        done = score_via_cli(stdout, workdir)
        assert done.returncode == 0, f"exit {done.returncode} ({done.stderr.strip()!r}) for gh stdout {stdout!r}"
        report = json.loads(done.stdout)
        assert report["issue_source"] == "gh" and report["open_issue_count"] == len(backlog), \
            f"scored {report['open_issue_count']} issues from {report['issue_source']!r}, want {len(backlog)} from gh: {stdout!r}"
        only_banner = banner(rnd)
        done = score_via_cli(only_banner, workdir)
        assert done.returncode == 4 and "gi-dup-score" in done.stderr, \
            f"exit {done.returncode} ({done.stderr.strip()!r}) for gh stdout without JSON {only_banner!r}, want 4"
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


run()
