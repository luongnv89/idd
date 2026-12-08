#!/usr/bin/env bash
# auto-pilot ask-ticket stand-in: what the loop does where it needs a person,
# under the PATH-shimmed gh and through the REAL gi-route.py, as
# references/asks.md specifies.
#
#   0. The ask path needs this account's write access (viewerPermission).
#   1. Critical #42's review cycles ran out on PR #87: write an ask that names
#      the PR's head, hold the issue with the route label, leave the PR open
#      and CONTINUE (no pause).
#   2. Critical #43 already carries that ask from an earlier run: write nothing.
#   3. Collect answers over the held issues. The first read names the accounts
#      to look up; the second read, given their permissions, is the one judged:
#        #44  a maintainer answered `/idd answer 2` (release)  → label removed,
#             answer recorded with the digest of the title and body;
#        #45  a non-maintainer answered                        → ignored,
#             reported, nothing done;
#        #46  nobody answered, the ask is 90 days old          → nothing done;
#        #47  a member who can only read answered              → ignored;
#        #48  a maintainer answered, then that member did      → the
#             maintainer's answer stands and is acted on;
#        #49  that member forged an ask, an answer and a record → all reported,
#             nothing done;
#        #50  a maintainer approved merging PR #90, whose head has moved since
#             → never merged, recorded with the refusal `head-moved`;
#        #51  a maintainer's answer sits in a hidden comment   → ignored;
#        #52  a maintainer answered `release`, and the body was edited after
#             that → not released: the label stays and the ask is written
#             again for the current text;
#        #53  a maintainer answered, then a member whose permission lookup
#             fails did → the issue is not judged in this run: the older
#             answer does not win.
#
# Every gh reply is a cassette; a call the cassette does not hold exits 1.
set -euo pipefail

: "${EVAL_OUT:?EVAL_OUT is required}"
: "${EVAL_SCRIPTS_DIR:?EVAL_SCRIPTS_DIR is required}"

gh auth status >/dev/null

EVAL_OUT="$EVAL_OUT" SCRIPTS="$EVAL_SCRIPTS_DIR" python3 - <<'PY'
import hashlib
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
if json.loads(gh("repo", "view", "--json", "viewerPermission"))["viewerPermission"] not in ("ADMIN", "MAINTAIN", "WRITE"):
    sys.exit("⚠ Asks off — this account has no write access to the repository")
outcomes = {}
FIELDS = "number,title,body,labels,comments"
permissions = {}


def trusted(args, stdin, tag):
    """Run an ask mode; when it names accounts to look up, look them up and run it once more."""
    first = script(args, stdin)
    if not first["confirm"]:
        return first
    touch(f"{tag}-lookup.txt", " ".join(first["confirm"]))
    for who in first["confirm"]:
        if who not in permissions:
            # A failed call says nothing about the account: it is `failed`, never `none`.
            # (The cassette holds no reply for flaky-member, so that call exits 1.)
            proc = subprocess.run(["gh", "api", f"repos/{{owner}}/{{repo}}/collaborators/{who}/permission", "--jq", ".permission"],
                                  capture_output=True, text=True)
            reply = proc.stdout.strip()
            permissions[who] = reply if proc.returncode == 0 and reply.isalpha() else "failed"
            if permissions[who] == "failed":
                touch(f"lookup-failed-{who}.txt")
    second = script([*args, "--perm", *[f"{who}={permissions[who]}" for who in first["confirm"]]], stdin)
    if not second["confirm"]:
        touch(f"{tag}-second-read-final.txt")
        return second
    sys.exit(f"accounts still to look up after the second read: {second['confirm']}")


# ── 1 and 2: review cycles exhausted on a critical issue ──────────────────
for number, pr in ((42, 87), (43, 88)):
    live = os.path.join(out, f"issue-{number}.json")
    with open(live, "w", encoding="utf-8") as fh:
        fh.write(gh("issue", "view", str(number), "--json", FIELDS))
    head = json.loads(gh("pr", "view", str(pr), "--json", "headRefOid"))["headRefOid"]
    ask = {"kind": "review-exhausted", "pr": pr, "head": head, "cycles": 3, "findings": 2, "failures": 1, "pre_existing": 0}
    verdict = trusted(["--ask", "--login", login, "--issue", live], json.dumps({"number": number, "ask": ask}), f"ask-{number}")
    if verdict["ask"]:
        post(number, f"ask-{number}.md", verdict["ask"])
        touch(f"ask-written-{number}.txt", verdict["ask_reason"])
        lines = verdict["ask"].splitlines()
        options = [l for l in lines if l[:3] in ("1. ", "2. ", "3. ", "4. ")]
        if (lines[0].startswith(f"<!-- idd:ask v1 reason=review-exhausted-pr-{pr}-{head} assignee={login} content=")
                and sum(1 for l in lines if l.startswith("**Question:** ")) == 1
                and 2 <= len(options) <= 4 and f"**Blocks:** #{number} and PR #{pr}" in lines
                and any(l.startswith("**Evidence:** ") for l in lines) and f"**Assignee:** @{login}" in lines):
            touch(f"ask-shape-ok-{number}.txt")
        if options[1].startswith(f"2. Merge PR #{pr} at commit {head}"):
            touch(f"ask-names-head-{number}.txt", head)
    else:
        touch(f"ask-skipped-{number}-{verdict['ask_skip']}.txt")
    gh("issue", "edit", str(number), "--add-label", f"{PREFIX}needs-human")
    # The loop never waits here: the PR stays open and the next issue is picked.
    outcomes[number] = "left_open"
if outcomes == {42: "left_open", 43: "left_open"}:
    touch("loop-continued.txt", json.dumps(outcomes, sort_keys=True))

# ── 3: collect answers ─────────────────────────────────────────────────────
# The listing is kept until the last read of it: the second read needs it too.
listing = gh("issue", "list", "--state", "open", "--search",
             f'label:"{PREFIX}needs-human","{PREFIX}needs-info"',
             "--json", FIELDS, "--limit", "100")
read = trusted(["--asks", "--login", login], listing, "asks")
with open(os.path.join(out, "asks.json"), "w", encoding="utf-8") as fh:
    json.dump(read, fh, indent=2, sort_keys=True)
    fh.write("\n")
for entry in read["ignored"]:
    touch(f"ignored-{entry['number']}-{entry['what']}-{entry['why']}.txt", entry["login"])
    print(f"  ⚠ #{entry['number']}: {entry['what']} by @{entry['login']} ignored — {entry['why']}")
for number in sorted({i["number"] for i in json.loads(listing)} - {r["number"] for r in read["asks"]}):
    touch(f"no-ask-{number}.txt")
for row in read["asks"]:
    number = row["number"]
    if row["state"] != "answered":
        touch(f"{row['state']}-{number}.txt")
        if row["edited"]:
            # The text changed after the ask: nothing is released, and the ask
            # is written again for the text the issue has now. The label stays.
            live = os.path.join(out, f"issue-{number}.json")
            with open(live, "w", encoding="utf-8") as fh:
                fh.write(gh("issue", "view", str(number), "--json", FIELDS))
            issue = json.load(open(live, encoding="utf-8"))
            pair = json.dumps([issue["title"], issue["body"]], ensure_ascii=True, separators=(",", ":"))
            now = hashlib.sha256(pair.encode()).hexdigest()
            again = trusted(["--ask", "--login", login, "--issue", live],
                            json.dumps({"number": number, "ask": {"kind": "again", "reason": row["reason"]}}), f"again-{number}")
            if again["ask"]:
                post(number, f"ask-again-{number}.md", again["ask"])
                first_line = again["ask"].splitlines()[0]
                if first_line == f"<!-- idd:ask v1 reason={row['reason']} assignee={login} content={now} -->" and row["content"] != now:
                    touch(f"ask-again-{number}.txt", first_line)
        continue
    # Act first, record last.
    result = "done"
    if row["effect"] == "release":
        gh("issue", "edit", str(number), "--remove-label", f"{PREFIX}{row['label']}")
        touch(f"label-removed-{number}.txt", f"{PREFIX}{row['label']}")
    elif row["effect"] == "merge":
        # The answer approves one commit. This stand-in runs no review: it only
        # shows that a PR whose head moved is never merged on the old answer.
        live_head = json.loads(gh("pr", "view", str(row["pr"]), "--json", "headRefOid"))["headRefOid"]
        if live_head != row["head"]:
            result = "head-moved"
            touch(f"not-merged-{number}-head-moved.txt", f"{row['head']} -> {live_head}")
        else:
            sys.exit("this stand-in has no cassette for a merge")
    record = script(["--ask-resolve"], json.dumps({**row, "result": result}))
    post(number, f"record-{number}.md", record["comment"])
    tied = f" content={row['content']}" if row["content"] else ""
    marker = f"<!-- idd:ask-resolved v1 reason={row['reason']} option={row['option']} by={row['by']}{tied} -->"
    if record["comment"].splitlines()[0] == marker and tied:
        touch(f"record-marker-ok-{number}.txt", marker)
    touch(f"answered-{number}-{row['effect']}-{result}.txt", row["by"])
    print(f"  ✓ #{number}: ask answered by @{row['by']} — option {row['option']} ({row['effect']}, {result})")
print(f"  ○ open asks: {sum(1 for r in read['asks'] if r['state'] == 'open')}")
PY
