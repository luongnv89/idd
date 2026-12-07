#!/usr/bin/env bash
# auto-pilot ask-ticket stand-in: what the loop does where it needs a person,
# under the PATH-shimmed gh and through the REAL gi-route.py, as
# references/asks.md specifies.
#
#   1. Critical #42's review cycles ran out on PR #87: write an ask, hold the
#      issue with the route label, leave the PR open and CONTINUE (no pause).
#   2. Critical #43 already carries that ask from an earlier run: write nothing.
#   3. Collect answers over the held issues:
#        #44  a maintainer answered `/idd answer 2` (release)  → label removed,
#             answer recorded;
#        #45  a non-maintainer answered                        → ignored,
#             reported, nothing done;
#        #46  nobody answered, the ask is 90 days old          → nothing done.
#
# Every gh reply is a cassette; a call the cassette does not hold exits 1.
set -euo pipefail

: "${EVAL_OUT:?EVAL_OUT is required}"
: "${EVAL_SCRIPTS_DIR:?EVAL_SCRIPTS_DIR is required}"

gh auth status >/dev/null

EVAL_OUT="$EVAL_OUT" SCRIPTS="$EVAL_SCRIPTS_DIR" python3 - <<'PY'
import json
import os
import subprocess
import sys

out = os.environ["EVAL_OUT"]
route = os.path.join(os.environ["SCRIPTS"], "gi-route.py")
PREFIX = "route:"


def gh(*argv, check=True):
    proc = subprocess.run(["gh", *argv], capture_output=True, text=True)
    if check and proc.returncode != 0:
        sys.exit(f"gh {' '.join(argv)} exited {proc.returncode}: {proc.stderr}")
    return proc.stdout


def script(args, stdin):
    proc = subprocess.run([sys.executable, route, *args], input=stdin, capture_output=True, text=True)
    if proc.returncode != 0:
        sys.exit(f"gi-route {' '.join(args)} exited {proc.returncode}: {proc.stderr}")
    return json.loads(proc.stdout)


def touch(name, text=""):
    with open(os.path.join(out, name), "w", encoding="utf-8") as fh:
        fh.write(text + "\n")


def post(number, name, body):
    path = os.path.join(out, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    gh("issue", "comment", str(number), "--body-file", path)


login = gh("api", "user", "--jq", ".login").strip()
outcomes = {}

# ── 1 and 2: review cycles exhausted on a critical issue ──────────────────
for number, pr in ((42, 87), (43, 88)):
    live = os.path.join(out, f"issue-{number}.json")
    with open(live, "w", encoding="utf-8") as fh:
        fh.write(gh("issue", "view", str(number), "--json", "number,labels,comments"))
    ask = {"kind": "review-exhausted", "pr": pr, "cycles": 3, "findings": 2, "pre_existing": 0}
    verdict = script(["--ask", "--login", login, "--issue", live], json.dumps({"number": number, "ask": ask}))
    if verdict["ask"]:
        post(number, f"ask-{number}.md", verdict["ask"])
        touch(f"ask-written-{number}.txt", verdict["ask_reason"])
        lines = verdict["ask"].splitlines()
        options = [l for l in lines if l[:3] in ("1. ", "2. ", "3. ", "4. ")]
        if (lines[0] == f"<!-- idd:ask v1 reason=review-exhausted-pr-{pr} assignee={login} -->"
                and sum(1 for l in lines if l.startswith("**Question:** ")) == 1
                and 2 <= len(options) <= 4 and f"**Blocks:** #{number} and PR #{pr}" in lines
                and any(l.startswith("**Evidence:** ") for l in lines) and f"**Assignee:** @{login}" in lines):
            touch(f"ask-shape-ok-{number}.txt")
    else:
        touch(f"ask-skipped-{number}-{verdict['ask_skip']}.txt")
    gh("issue", "edit", str(number), "--add-label", f"{PREFIX}needs-human")
    # The loop never waits here: the PR stays open and the next issue is picked.
    outcomes[number] = "left_open"
if outcomes == {42: "left_open", 43: "left_open"}:
    touch("loop-continued.txt", json.dumps(outcomes, sort_keys=True))

# ── 3: collect answers ─────────────────────────────────────────────────────
listing = gh("issue", "list", "--state", "open", "--search",
             f'label:"{PREFIX}needs-human","{PREFIX}needs-info"',
             "--json", "number,labels,comments", "--limit", "100")
read = script(["--asks", "--login", login], listing)
with open(os.path.join(out, "asks.json"), "w", encoding="utf-8") as fh:
    json.dump(read, fh, indent=2, sort_keys=True)
    fh.write("\n")
for entry in read["ignored"]:
    touch(f"ignored-{entry['number']}-{entry['why']}.txt", entry["login"])
    print(f"  ⚠ #{entry['number']}: answer by @{entry['login']} ignored — {entry['why']}")
for row in read["asks"]:
    number = row["number"]
    if row["state"] != "answered":
        touch(f"{row['state']}-{number}.txt")
        continue
    # An association is not write access: confirm it before acting.
    denied = [who for who in row["confirm"]
              if gh("api", f"repos/{{owner}}/{{repo}}/collaborators/{who}/permission", "--jq", ".permission").strip()
              not in ("admin", "maintain", "write")]
    if denied:
        touch(f"unconfirmed-{number}-{denied[0]}.txt")
        print(f"  ⚠ #{number}: answer by @{row['by']} ignored — write access of @{denied[0]} not confirmed")
        continue
    # Act first, record last.
    if row["effect"] == "release":
        gh("issue", "edit", str(number), "--remove-label", f"{PREFIX}{row['label']}")
        touch(f"label-removed-{number}.txt", f"{PREFIX}{row['label']}")
    record = script(["--ask-resolve"], json.dumps(row))
    post(number, f"record-{number}.md", record["comment"])
    marker = f"<!-- idd:ask-resolved v1 reason={row['reason']} option={row['option']} by={row['by']} -->"
    if record["comment"].splitlines()[0] == marker:
        touch(f"record-marker-ok-{number}.txt", marker)
    touch(f"answered-{number}-{row['effect']}.txt", row["by"])
    print(f"  ✓ #{number}: ask answered by @{row['by']} — option {row['option']} ({row['effect']})")
print(f"  ○ open asks: {sum(1 for r in read['asks'] if r['state'] == 'open')}")
PY
