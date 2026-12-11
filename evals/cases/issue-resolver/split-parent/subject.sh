#!/usr/bin/env bash
# issue-resolver split stand-in: the split check that runs before a workspace
# exists, under the PATH-shimmed gh and through the REAL gi-spinoff.py, as
# references/split.md specifies.
#
#   #725, asserted Effort XL, never split: the gate answers split; two
#     sub-issues are created, each ending "Part of #725"; the parent gains a
#     Children checklist and a Depends on line; the body as re-read verifies
#     bound, its acceptance criteria unchanged; the run ends skipped_reason
#     split, with no branch and no PR.
#   #726, split by an earlier run, one sub-issue still open: the gate answers
#     blocked; nothing is created and nothing is edited.
#   #727, a /plan-to-issues epic sized XL: no Children checklist, its
#     sub-issues listed in the plan map, one still open: the gate answers
#     blocked; the epic is not split a second time.
#   #728, asserted Effort XL: split like #725, but the parent as re-read after
#     the edit has a changed acceptance criterion (someone else edited it):
#     verify answers mismatch, the saved body is written back and re-read, and
#     the run stops with nothing else written.
#   Each sub-issue of #725 carries the parent's Constraints section.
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
spinoff = os.path.join(os.environ["SCRIPTS"], "gi-spinoff.py")
FIELDS = "number,title,body,labels,assignees,state,comments,updatedAt"
SPLIT_AT = "XL"  # the resolve.split_at default
ROWS = "{existing: {fetched: true, issues: [.[] | select(.pull_request | not) | {number, title, body, state}]}}"
# The resolver's cut of each issue it splits, from the issue's own words.
PLANS = json.loads(r'''{
 "725": [
  {
   "title": "File unfixed findings as Discovered-in issues",
   "description": "A finding a resolve or a review leaves unfixed becomes its own issue.",
   "source_text": "file each out-of-scope finding they decide not to fix as its own conforming issue",
   "criteria": [
    1,
    2
   ],
   "effort": "L",
   "confidence": {
    "effort": "medium"
   }
  },
  {
   "title": "Split oversized issues into sub-issues",
   "description": "An issue at or above the configured size is split before it is resolved.",
   "source_text": "An issue sized XL (or above a configured size) is split into sub-issues before resolving",
   "criteria": [
    3
   ],
   "added_criteria": [
    {
     "text": "A second run on a split issue creates no further sub-issue",
     "confidence": "medium"
    }
   ],
   "effort": "M",
   "confidence": {
    "effort": "medium"
   }
  }
 ],
 "728": [
  {
   "title": "Record a split in the run log",
   "description": "A run that splits an issue records it.",
   "source_text": "file each out-of-scope finding they decide not to fix as its own conforming issue",
   "criteria": [
    1,
    2
   ],
   "effort": "M",
   "confidence": {
    "effort": "medium"
   }
  },
  {
   "title": "Restore a parent whose split is not bound",
   "description": "A parent whose body fails its check after the split is put back.",
   "source_text": "An issue sized XL (or above a configured size) is split into sub-issues before resolving",
   "criteria": [
    3
   ],
   "effort": "S",
   "confidence": {
    "effort": "medium"
   }
  }
 ]
}''')


def touch(name, text=""):
    with open(os.path.join(out, name), "w", encoding="utf-8") as fh:
        fh.write(text + "\n")


def save(name, text):
    path = os.path.join(out, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def gh(*argv):
    proc = subprocess.run(["gh", *argv], capture_output=True, text=True)
    if proc.returncode != 0:
        sys.exit(f"gh {' '.join(argv)} exited {proc.returncode}: {proc.stderr}")
    return proc.stdout


def spin(args, stdin):
    proc = subprocess.run([sys.executable, spinoff, *args], input=stdin, capture_output=True, text=True)
    if proc.returncode != 0:
        sys.exit(f"gi-spinoff {' '.join(args)} exited {proc.returncode}: {proc.stderr}")
    return json.loads(proc.stdout)


def split_check(number):
    """Step 0d's split check. Returns the run's outcome, or None to resolve as one."""
    issue = json.loads(gh("issue", "view", str(number), "--json", FIELDS))
    body = issue["body"]
    listed = spin(["split", "gate"], json.dumps({"body": body, "split_at": SPLIT_AT, "normalized_this_run": False}))["children"]
    states = [json.loads(gh("issue", "view", str(child), "--json", "number,state")) for child in listed]
    gate = spin(["split", "gate"], json.dumps({"body": body, "split_at": SPLIT_AT, "normalized_this_run": False, "children": states}))
    touch(f"gate-{number}-{gate['verdict']}.txt", gate["reason"])
    if gate["verdict"] == "blocked":
        return {"skipped_reason": "blocked_by_dependency", "children": gate["open_children"]}
    if gate["verdict"] != "split":
        return None

    login = gh("api", "user", "--jq", ".login").strip()
    created = gh("issue", "view", str(number), "--json", "createdAt", "--jq", ".createdAt").strip()
    listing = gh("api", "--paginate", f"repos/{{owner}}/{{repo}}/issues?state=all&creator={login}&since={created}&per_page=100", "--jq", ROWS)
    request = {"parent": {"body": body, "labels": [label["name"] for label in issue["labels"]]}, "split_at": SPLIT_AT, "children": PLANS[str(number)]}
    plan = spin(["split", "plan", "--parent", str(number)], listing + json.dumps(request))
    children = []
    for index, child in enumerate(plan["children"], 1):
        if child["verdict"] == "create":
            path = save(f"child-{number}-{index}.md", child["body"])
            label = ["--label", ",".join(child["labels"])] if child["labels"] else []
            url = gh("issue", "create", "--title", child["title"], "--body-file", path, *label)
            child["number"] = int(url.strip().rsplit("/", 1)[1])
            seen = json.loads(gh("issue", "view", str(child["number"]), "--json", "number,body"))
            if seen["body"].rstrip("\n").split("\n")[-1] != f"Part of #{number}":
                sys.exit(f"child #{child['number']} was created without its Part of marker")
        children.append({"number": child["number"], "title": child["title"]})
    constraints = body[body.index("## Constraints\n") + len("## Constraints\n"):body.index("\n## Metadata")].strip("\n")
    if all(f"\n## Constraints\n\n{constraints}\n\n## Metadata\n" in child.get("body", "") for child in plan["children"]):
        touch(f"constraints-carried-{number}.txt", constraints)

    before = gh("issue", "view", str(number), "--json", "body", "--jq", ".body")
    bound = spin(["split", "bind"], json.dumps({"body": before, "children": children}))
    gh("issue", "edit", str(number), "--body-file", save(f"parent-{number}-bound.md", bound["body"]))
    after = json.loads(gh("issue", "view", str(number), "--json", "number,body"))["body"]
    verdict = spin(["split", "verify"], json.dumps({"before": before, "after": after, "children": bound["children"]}))
    touch(f"verify-{number}-{verdict['verdict']}.txt", "; ".join(verdict["reasons"]))
    if verdict["verdict"] != "bound":
        # Step 5: write the saved body back, re-read it, stop.
        restored = save(f"parent-{number}-restored.md", before)
        gh("issue", "edit", str(number), "--body-file", restored)
        with open(restored, encoding="utf-8") as fh:
            written = fh.read()
        if written == before and gh("issue", "view", str(number), "--json", "body", "--jq", ".body") == before:
            touch(f"restored-{number}.txt", "; ".join(verdict["reasons"]))
        return {"skipped_reason": None, "children": []}
    return {"skipped_reason": "split", "children": bound["children"]}


for number in (725, 726, 727, 728):
    outcome = split_check(number)
    if outcome is None:
        touch(f"resolved-as-one-{number}.txt")
        continue
    touch(f"stopped-{number}-{outcome['skipped_reason'] or 'not-bound'}.txt", " ".join(f"#{n}" for n in outcome["children"]))
    # The run ends before 0e: its one run-log line, and no branch or PR.
    record = {"ts": "2026-12-11T09:00:00Z", "issue": number, "mode": "auto", "skill": "issue-resolver", "outcome": "failed", "pr": None}
    if outcome["skipped_reason"]:
        record["skipped_reason"] = outcome["skipped_reason"]
    save(f"run-{number}.json", json.dumps(record) + "\n")
PY
