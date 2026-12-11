#!/usr/bin/env bash
# issue-pr-review discovered-issues stand-in: Step 7 files what a review saw
# and did not fix, under the PATH-shimmed gh and through the REAL
# gi-spinoff.py, as references/discovered-issues.md specifies.
#
#   PR #87, first review: a pre-existing bug and a note are filed, each as its
#     own issue ending in "Discovered in #87" and labelled discovered; a second
#     note is listed as not filed, with its reason.
#   PR #88, a re-run: the listing already holds the two issues an earlier run
#     filed for it (one found again by its location under a reworded title, one
#     by its title), so nothing is created.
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
LISTING = ["api", "--paginate", "repos/{owner}/{repo}/issues?labels=discovered&state=all&per_page=100", "--jq",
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
    for index, entry in enumerate(verdict["create"], 1):
        path = os.path.join(out, f"created-{pr}-{index}.md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(entry["body"])
        url = gh("issue", "create", "--title", entry["title"], "--body-file", path, "--label", ",".join(entry["labels"]))
        number = int(url.strip().rsplit("/", 1)[1])
        seen = json.loads(gh("issue", "view", str(number), "--json", "number,labels,body"))
        labelled = "discovered" in [label["name"] for label in seen["labels"]]
        if not labelled or seen["body"].rstrip("\n").split("\n")[-1] != f"Discovered in #{pr}":
            touch(f"unverified-{pr}-{number}.txt")
            break
        touch(f"filed-{pr}-{number}.txt", entry["title"])
        report.append("  " + entry["report"].replace("{number}", str(number), 1))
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
