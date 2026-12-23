#!/usr/bin/env bash
# issue-pr-review discovered-issues stand-in: Step 7 files what a review saw
# and did not fix, under the PATH-shimmed gh and through the REAL
# gi-spinoff.py, as references/discovered-issues.md specifies.
#
#   PR #87, first review: a pre-existing bug that breaks a documented command,
#     reproduced, is filed as its own issue ending in "Discovered in #87" and
#     labelled discovered; a note with no serious impact and a naming
#     preference are listed as not filed, each with its reason.
#   PR #88, a re-run: the listing already holds the two issues an earlier run
#     filed for it (one observation under a reworded title, one without a
#     location), so nothing is created.
#   PR #89, past the limit: five reproduced findings open three issues, and
#     the other two are listed as deferred, each with its reason.
#
# Each request names the issue its PR closes (#78, #79, #80), as the filing
# procedure asks of a review.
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
CLOSES = {87: 78, 88: 79, 89: 80}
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
   "impact": "broken-workflow",
   "reproduction": "sent the README's example request with X-Tag left empty\nthe server answered 200 and stored the row",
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
 ],
 "89": [
  {
   "kind": "pre-existing",
   "title": "Reject a negative page size",
   "type": "Bug",
   "description": "The pager accepts a negative page size.",
   "current": "A negative page size returns an empty page.",
   "expected": "A negative page size is refused with an error.",
   "criteria": [
    {
     "text": "A negative page size is refused with an error",
     "confidence": "high"
    }
   ],
   "priority": "P2",
   "effort": "S",
   "confidence": {
    "type": "high"
   },
   "observation": "page() never checks size for a negative value",
   "location": "src/pager.py:12",
   "impact": "broken-workflow",
   "reproduction": "opened the documented list page with size=-1\nit showed an empty page and no error",
   "file": true
  },
  {
   "kind": "pre-existing",
   "title": "Close the file after a parse error",
   "type": "Bug",
   "description": "The loader leaves a file open when parsing fails.",
   "current": "A parse error leaves the file open.",
   "expected": "The file is closed after a parse error.",
   "criteria": [
    {
     "text": "No file stays open after a parse error",
     "confidence": "high"
    }
   ],
   "priority": "P1",
   "effort": "S",
   "confidence": {
    "type": "high",
    "priority": "medium"
   },
   "observation": "load() returns from the except branch before close()",
   "location": "src/loader.py:30",
   "impact": "broken-workflow",
   "reproduction": "ran the documented import on 300 files, one of them malformed\nit stopped with 'too many open files'",
   "file": true
  },
  {
   "kind": "pre-existing",
   "title": "Answer 404 for an unknown export",
   "type": "Bug",
   "description": "An unknown export id is answered as a server error.",
   "current": "An unknown export id answers 500.",
   "expected": "An unknown export id answers 404.",
   "criteria": [
    {
     "text": "An unknown export id answers 404",
     "confidence": "high"
    }
   ],
   "priority": "P2",
   "effort": "XS",
   "confidence": {
    "type": "high"
   },
   "observation": "get_export() indexes the store without a membership check",
   "location": "src/export.py:55",
   "impact": "broken-workflow",
   "reproduction": "asked for a deleted export as the README shows\nthe server answered 500",
   "file": true
  },
  {
   "kind": "pre-existing",
   "title": "Escape the delimiter in exported rows",
   "type": "Bug",
   "description": "An exported value that holds the delimiter breaks its row.",
   "current": "A value holding a comma is written unquoted.",
   "expected": "A value holding a comma is written quoted.",
   "criteria": [
    {
     "text": "A value holding a comma round-trips through an export",
     "confidence": "medium"
    }
   ],
   "priority": "P1",
   "effort": "M",
   "confidence": {
    "type": "high",
    "priority": "high"
   },
   "observation": "write_row() joins the values with a comma and quotes none",
   "location": "src/export.py:71",
   "impact": "data-loss",
   "reproduction": "exported a report whose title holds a comma and read it back\nthe last column was gone",
   "file": true
  },
  {
   "kind": "pre-existing",
   "title": "Bound the upload retry delay",
   "type": "Improvement",
   "description": "The delay between upload retries has an upper bound.",
   "current": "The retry delay doubles without limit.",
   "proposed": "The retry delay stops growing at a stated maximum.",
   "criteria": [
    {
     "text": "No retry waits longer than the stated maximum",
     "confidence": "medium"
    }
   ],
   "priority": "P3",
   "effort": "XS",
   "observation": "backoff() doubles delay on every attempt with no cap",
   "location": "src/upload.py:18",
   "impact": "broken-workflow",
   "reproduction": "ran the documented upload with the network off for an hour\nit did not retry for 68 minutes after the network came back",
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
    request = json.dumps({"issue": CLOSES[pr], "findings": FINDINGS[str(pr)]})
    verdict = None
    if listing.returncode == 0:  # a listing that was not read files nothing
        proc = subprocess.run([sys.executable, spinoff, "discovered", "--source", str(pr)],
                              input=listing.stdout + request, capture_output=True, text=True)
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
                              input=listing.stdout + replay + request, capture_output=True, text=True, check=True)
        retry = json.loads(proc.stdout)
        answered = list(dict.fromkeys(item["number"] for item in retry["existing"]))
        if retry["create"] or retry["deferred"] != verdict["deferred"] or answered != [item["number"] for item in captured]:
            sys.exit("retry did not recognize the submitted issues")
    for entry in verdict["existing"]:
        touch(f"already-filed-{pr}-{entry['number']}.txt", entry["title"])
        report.append("  " + entry["report"])
    for index, entry in enumerate(verdict["waived"], 1):
        touch(f"waived-{pr}-{index}.txt", entry["reason"])
        report.append("  " + entry["report"])
    for index, entry in enumerate(verdict["deferred"], 1):
        touch(f"deferred-{pr}-{index}.txt", entry["reason"])
        report.append("  " + entry["report"])
    if not verdict["create"]:
        touch(f"no-create-{pr}.txt")
    touch(f"report-{pr}.txt", "\n".join(report))
    for name, line in (("waived-with-reason", "○ not filed — Rename tmp to scratch (naming preference, no behaviour to test)"),
                       ("no-impact", "○ not filed — Name the retry limit (no serious impact stated)"),
                       ("deferred-with-reason", "○ deferred — Bound the upload retry delay (src/upload.py:18; past the limit of 3 new issues per task)")):
        if "  " + line in report:
            touch(f"{name}-{pr}.txt")


file_findings(87)
file_findings(88)
file_findings(89)
PY
