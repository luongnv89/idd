#!/usr/bin/env bash
# issue-pr-review discovered-issues stand-in: Step 7 files what a review saw
# and did not fix, under the PATH-shimmed gh and through the REAL
# gi-spinoff.py, as references/discovered-issues.md specifies.
#
#   PR #87, first review: a pre-existing bug and a note are filed, each as its
#     own issue ending in "Discovered in #87" and labelled discovered; a second
#     note is listed as not filed, with its reason.
#   PR #88, a re-run: the listing already holds the two issues an earlier run
#     filed for it (one observation under a reworded title, one without a
#     location), so nothing is created.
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
from pathlib import Path

out = os.environ["EVAL_OUT"]
spinoff = os.path.join(os.environ["SCRIPTS"], "gi-spinoff.py")
LISTING = ["api", "--paginate", "repos/{owner}/{repo}/issues?state=all&per_page=100", "--jq",
           "{existing: {fetched: true, issues: [.[] | select(.pull_request | not) | {number, title, body, state}]}}"]
# What each review saw and did not fix. PR #88's first finding is the one an
# earlier run filed as "Reject a cache entry that never expires": same place,
# other words.
FINDINGS = json.loads(r'''{
 "87": [
  {
   "kind": "pre-existing",
   "title": "Reject an empty header in the parser",
   "type": "Bug",
   "description": "The parser accepts a request with an empty header.",
   "current": "A request with an empty header is parsed as valid.",
   "expected": "A request with an empty header is refused with an error.",
   "criteria": [
    {
     "text": "A request with an empty header is refused with an error",
     "confidence": "high"
    }
   ],
   "priority": "P1",
   "effort": "S",
   "confidence": {
    "type": "high",
    "priority": "medium",
    "effort": "medium"
   },
   "observation": "parse() indexes header[0] without checking its length",
   "location": "src/parser.py:42",
   "file": true
  },
  {
   "kind": "note",
   "title": "Name the retry limit",
   "type": "Improvement",
   "description": "The retry limit is one named setting.",
   "current": "The retry limit is a bare number in two modules.",
   "proposed": "Both modules read one named setting.",
   "criteria": [
    {
     "text": "Changing the setting changes the limit in both modules",
     "confidence": "medium"
    }
   ],
   "priority": "P3",
   "effort": "XS",
   "confidence": {
    "type": "medium"
   },
   "observation": "3 is repeated in client.py and worker.py",
   "file": true
  },
  {
   "kind": "note",
   "title": "Rename tmp to scratch",
   "observation": "tmp is a vague name",
   "file": false,
   "reason": "naming preference, no behaviour to test"
  }
 ],
 "88": [
  {
   "kind": "pre-existing",
   "title": "Refuse a cache entry with no expiry",
   "type": "Bug",
   "description": "The cache stores an entry that has no expiry.",
   "current": "An entry with no expiry is stored and never evicted.",
   "expected": "An entry with no expiry is refused.",
   "criteria": [
    {
     "text": "Storing an entry with no expiry fails with an error",
     "confidence": "high"
    }
   ],
   "priority": "P2",
   "effort": "S",
   "confidence": {
    "type": "high"
   },
   "observation": "put() accepts ttl=None",
   "location": "src/cache.py:17",
   "file": true
  },
  {
   "kind": "note",
   "title": "Document the cache size setting",
   "type": "Improvement",
   "description": "The cache size setting is documented.",
   "current": "The README does not mention the cache size setting.",
   "proposed": "The README states the setting and its default.",
   "criteria": [
    {
     "text": "The README names the setting and its default value",
     "confidence": "medium"
    }
   ],
   "priority": "P3",
   "effort": "XS",
   "observation": "CACHE_SIZE is read in cache.py but appears in no doc",
   "file": true
  }
 ]
}''')


def touch(name, text=""):
    with open(os.path.join(out, name), "w", encoding="utf-8") as fh:
        fh.write(text + "\n")


def gh(*argv):
    proc = subprocess.run(["gh", *argv], capture_output=True, text=True)
    if proc.returncode != 0:
        sys.exit(f"gh {' '.join(argv)} exited {proc.returncode}: {proc.stderr}")
    return proc.stdout


def file_findings(pr):
    listing = subprocess.run(["gh", *LISTING], capture_output=True, text=True)
    verdict = None
    if listing.returncode == 0:  # a listing that was not read files nothing
        proc = subprocess.run([sys.executable, spinoff, "discovered", "--source", str(pr)],
                              input=listing.stdout + json.dumps({"findings": FINDINGS[str(pr)]}),
                              capture_output=True, text=True)
        if proc.returncode == 0:
            verdict = json.loads(proc.stdout)
    if verdict is None:
        touch(f"not-filed-{pr}.txt")
        return
    report = ["Discovered issues:"]
    captured = []
    for index, entry in enumerate(verdict["create"], 1):
        path = os.path.join(out, f"created-{pr}-{index}.md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(entry["body"])
        args = ["issue", "create", "--title", entry["title"], "--body-file", path, "--label", ",".join(entry["labels"])]
        url = gh(*args)
        number = int(url.strip().rsplit("/", 1)[1])
        seen = json.loads(gh("issue", "view", str(number), "--json", "number,labels,body,state"))
        sent = Path(args[args.index("--body-file") + 1]).read_text(encoding="utf-8")
        labels = set(args[args.index("--label") + 1].split(","))
        if (seen["number"] != number or sent != seen["body"] or labels != {label["name"] for label in seen["labels"]}
                or "discovered" not in labels or sent.rstrip("\n").split("\n")[-1] != f"Discovered in #{pr}"):
            touch(f"unverified-{pr}-{number}.txt")
            break
        touch(f"filed-{pr}-{number}.txt", entry["title"])
        captured.append({"number": number, "body": sent, "title": args[args.index("--title") + 1], "state": seen["state"]})
        report.append("  " + entry["report"].replace("{number}", str(number), 1))
    if captured:
        replay = json.dumps({"existing": {"fetched": True, "issues": captured}})
        proc = subprocess.run([sys.executable, spinoff, "discovered", "--source", str(pr)],
                              input=listing.stdout + replay + json.dumps({"findings": FINDINGS[str(pr)]}),
                              capture_output=True, text=True, check=True)
        retry = json.loads(proc.stdout)
        if retry["create"] or [item["number"] for item in retry["existing"]] != [item["number"] for item in captured]:
            sys.exit("retry did not recognize the submitted issues")
    for entry in verdict["existing"]:
        touch(f"already-filed-{pr}-{entry['number']}.txt", entry["title"])
        report.append("  " + entry["report"])
    for index, entry in enumerate(verdict["waived"], 1):
        touch(f"waived-{pr}-{index}.txt", entry["reason"])
        report.append("  " + entry["report"])
    if not verdict["create"]:
        touch(f"no-create-{pr}.txt")
    touch(f"report-{pr}.txt", "\n".join(report))
    if "  ○ not filed — Rename tmp to scratch (naming preference, no behaviour to test)" in report:
        touch(f"waived-with-reason-{pr}.txt")


file_findings(87)
file_findings(88)
PY
