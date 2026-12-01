"""Review follow-ups #584 (fix 6425742): three script bugs left behind by epic #547.

One property per bug, each with the side that must keep working:
- gi-criteria kept a `pass` whose judge output carried a lone surrogate (unreadable
  evidence) and then crashed printing it. Property: a pass row with a surrogate
  anywhere is `unverified`, every other row keeps the status its evidence earns,
  and the CLI exits 0 with one JSON object whatever carries the surrogate.
- gi-progress refused the documented `plan.selected.number` / `plan.rejected[].number`
  (and had no `criteria_covered` / `criteria`), so a resumed run could not re-run the
  coverage gate. Property: a plan with option numbers and criteria is accepted;
  malformed ones, and `number` anywhere else, are still refused.
- gi-ready read `(needs review)` only on a criterion's first line and dropped
  criteria under a sub-heading. Property: a marker ending any line of a criterion
  makes the issue not ready (a marker mid-line does not), and every list item
  under a heading deeper than Acceptance Criteria is a criterion while items
  under the next sibling heading are not.
"""

import json
import os
import string
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from proptest import ROOT, load, prop, run, text  # noqa: E402

FIX = "6425742"
FILES = [
    "src/shared/scripts/gi-criteria.py",
    "src/shared/scripts/gi-progress.py",
    "src/shared/scripts/gi-ready.py",
]
# The gi-progress.py hunks no longer reverse-apply (later fixes touched the same
# lines), so the whole fix is undone by hand: each entry removes one behaviour
# the fix added; helpers it introduced stay behind unused.
REVERT_SUBS = [
    (  # gi-criteria: a pass with an unreadable row is downgraded
        "src/shared/scripts/gi-criteria.py",
        """            if status == "pass" and _unreadable(row):
                problems.append(f"criterion {n}: judge output carries an unencodable character")
                downgraded += 1
                out.update(status="unverified",
                           evidence="downgraded from pass: unreadable judge output",
                           downgraded=True)
            elif status not in STATUSES:""",
        """            if status not in STATUSES:""",
    ),
    (  # gi-criteria: printing never crashes on a surrogate
        "src/shared/scripts/gi-criteria.py",
        """    try:
        print(json.dumps(result, ensure_ascii=False))
    except UnicodeEncodeError:  # a surrogate in the criteria, or a narrow stdout
        print(json.dumps(result))
""",
        """    print(json.dumps(result, ensure_ascii=False))
""",
    ),
    (  # gi-progress: plan.criteria_covered / plan.criteria
        "src/shared/scripts/gi-progress.py",
        """                    "sensitive", "criteria_covered", "criteria"}, "plan")
    _criteria(value)
""",
        """                    "sensitive"}, "plan")
""",
    ),
    (  # gi-progress: an option's own number
        "src/shared/scripts/gi-progress.py",
        """                "plan.selected", allow={"number"})""",
        """                "plan.selected")""",
    ),
    (
        "src/shared/scripts/gi-progress.py",
        """f"plan.rejected[{n}]",
                allow={"number"})""",
        """f"plan.rejected[{n}]")""",
    ),
    (  # gi-ready: a deeper sub-heading stays inside Acceptance Criteria
        "src/shared/scripts/gi-ready.py",
        """        if heading == "acceptance criteria":
            level = depth
        elif not (level and depth > level):
            level = 0
        if not level:
            continue
""",
        """        if heading != "acceptance criteria":
            continue
""",
    ),
    (  # gi-ready: continuation lines join the criterion's marker text
        "src/shared/scripts/gi-ready.py",
        """                elif line.strip() and not item and last is not None:
                    bare, text, top = found[last]
                    found[last] = (f"{bare}\\n{bare_line.strip()}", text, top)
""",
        "",
    ),
    (
        "src/shared/scripts/gi-ready.py",
        """    if any(MARKER_RE.search(part) for text in texts for part in text.splitlines()):""",
        """    if any(MARKER_RE.search(text) for text in texts):""",
    ),
]

CRITERIA = "src/shared/scripts/gi-criteria.py"
criteria_mod = load(CRITERIA)
progress = load("src/shared/scripts/gi-progress.py")
ready = load("src/shared/scripts/gi-ready.py")
HEX = "0123456789abcdef"
LOWER = string.ascii_lowercase


def words(rnd, lo=1, hi=5):
    return " ".join(text(rnd, LOWER, 2, 8) for _ in range(rnd.randint(lo, hi)))


# --- gi-criteria: lone surrogates --------------------------------------------


def surrogate(rnd):
    return chr(rnd.randint(0xD800, 0xDFFF))


def spoil(rnd, value):
    cut = rnd.randint(0, len(value))
    return value[:cut] + surrogate(rnd) + value[cut:]


def reproducible_evidence(rnd, head):
    if rnd.random() < 0.5:
        return {"kind": "test", "name": "test_" + text(rnd, LOWER, 1, 10), "exit": 0, "sha": head}
    return {"kind": "command", "command": "bash tests/" + text(rnd, LOWER, 1, 8) + ".sh",
            "output": words(rnd), "sha": head}


def judged_row(rnd, n, head):
    """(row, the status it must end with). Evidence is always re-runnable at head."""
    status = rnd.choice(("pass", "pass", "pass", "fail", "unverified"))
    row = {"n": n, "status": status, "evidence": reproducible_evidence(rnd, head)}
    if rnd.random() < 0.5:
        return row, status
    evidence = row["evidence"]
    where = rnd.choice(("evidence text", "extra evidence field", "extra row field", "a key", "a nested list"))
    if where == "evidence text":
        key = "name" if evidence["kind"] == "test" else rnd.choice(("command", "output"))
        evidence[key] = spoil(rnd, evidence[key])
    elif where == "extra evidence field":
        evidence["note"] = spoil(rnd, words(rnd))
    elif where == "extra row field":
        row["reasoning"] = spoil(rnd, words(rnd))
    elif where == "a key":
        row[spoil(rnd, "note")] = words(rnd)
    else:
        row["trace"] = [words(rnd), {"line": [spoil(rnd, words(rnd))]}]
    return row, ("unverified" if status == "pass" else status)


@prop()
def a_pass_with_unreadable_judge_output_is_unverified(rnd):
    head = text(rnd, HEX, 40, 40)
    count = rnd.randint(1, 6)
    rows, expected = zip(*(judged_row(rnd, n, head) for n in range(1, count + 1)))
    verdicts = list(rows) if rnd.random() < 0.5 else {"criteria": list(rows)}
    record = {"head": head, "criteria": [words(rnd) for _ in range(count)], "deferred": [], "verdicts": verdicts}
    result = criteria_mod.decide(record)
    got = [row["status"] for row in result["rows"]]
    for n, (row, want, have) in enumerate(zip(rows, expected, got), start=1):
        assert have == want, (
            f"criterion {n}: judge row {json.dumps(row)} must end {want}, got {have} (all: {got})"
        )
    assert result["counts"]["pass"] == list(expected).count("pass"), f"pass count is off: {result['counts']}"


@prop(examples=10)
def the_criteria_cli_answers_whatever_carries_a_surrogate(rnd):
    head = text(rnd, HEX, 40, 40)
    count = rnd.randint(1, 4)
    criteria = [words(rnd) for _ in range(count)]
    rows = []
    for n in range(1, count + 1):
        status = rnd.choice(("pass", "fail", "unverified"))
        rows.append({"n": n, "status": status, "evidence": reproducible_evidence(rnd, head)})
    # At least one surrogate that reaches the printed result.
    if rnd.random() < 0.5:
        victim = rnd.randrange(count)
        criteria[victim] = spoil(rnd, criteria[victim])
    else:
        evidence = rnd.choice(rows)["evidence"]
        key = "name" if evidence["kind"] == "test" else "command"
        evidence[key] = spoil(rnd, evidence[key])
    record = {"head": head, "criteria": criteria, "deferred": [], "verdicts": rows}
    done = subprocess.run(
        [sys.executable, str(ROOT / CRITERIA)], input=json.dumps(record).encode("ascii"),
        capture_output=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
    )
    shown = f"record {json.dumps(record)}"
    assert done.returncode == 0, (
        f"gi-criteria exited {done.returncode} on {shown}: {done.stderr.decode('utf-8', 'replace').strip()[-160:]}"
    )
    printed = json.loads(done.stdout.decode("utf-8"))
    assert [row["n"] for row in printed["rows"]] == list(range(1, count + 1)), f"rows are missing for {shown}"
    assert all(a["status"] != "pass" or b["status"] == "pass" for a, b in zip(printed["rows"], rows)), (
        f"a row was turned into pass for {shown}"
    )


# --- gi-progress: plan option numbers and criteria ----------------------------


def plan_refusal(plan):
    try:
        progress.validate_patch({"plan": plan}, "issue-resolver", "write")
    except progress.InvalidInput as exc:
        return str(exc)
    return None


def a_plan(rnd):
    """A plan the step-2 progress write documents, always using a field the fix added."""
    plan = {}
    numbered = rnd.random() < 0.8
    if numbered or rnd.random() < 0.5:
        selected = {"name": words(rnd), "summary": words(rnd, 1, 12)}
        if numbered:
            selected["number"] = rnd.randint(1, 9)
        if rnd.random() < 0.5:
            selected["files_to_modify"] = ["src/" + text(rnd, LOWER, 1, 8) + ".py" for _ in range(rnd.randint(0, 3))]
        if rnd.random() < 0.5:
            selected.update(test_strategy=words(rnd), complexity="M", risk="Low")
        plan["selected"] = selected
    rejected = []
    for _ in range(rnd.randint(0, 3)):
        option = {"name": words(rnd), "rejection_reason": words(rnd)}
        if rnd.random() < 0.8:
            option["number"] = rnd.randint(1, 9)
            numbered = True
        rejected.append(option)
    if rejected:
        plan["rejected"] = rejected
    count = rnd.randint(1, 6)
    if not numbered or rnd.random() < 0.5:
        plan["criteria_covered"] = [f"AC{k}" for k in rnd.sample(range(1, count + 1), rnd.randint(0, count))]
        if rnd.random() < 0.7:
            plan["criteria"] = [{"id": f"AC{k}", "text": words(rnd)} for k in range(1, count + 1)]
    if rnd.random() < 0.5:
        plan.update(overall_complexity=rnd.choice(("XS", "S", "M", "L", "XL")),
                    overall_risk=rnd.choice(("Low", "Medium", "High")), sensitive=rnd.random() < 0.5)
    return plan


@prop()
def a_plan_with_option_numbers_and_criteria_is_accepted(rnd):
    plan = a_plan(rnd)
    why = plan_refusal(plan)
    assert why is None, f"the documented plan {plan!r} was refused: {why}"


@prop()
def malformed_plan_numbers_and_criteria_are_refused(rnd):
    plan = a_plan(rnd)
    bad_number = rnd.choice((0, -rnd.randint(1, 9), str(rnd.randint(1, 9)), 1.5, True, None, [1]))
    bad_id = rnd.choice(("AC0", "ac1", "AC", "AC12345", "1", "AC1\n", 3, None))
    kind = rnd.choice(("selected.number", "rejected.number", "criteria_covered", "criteria.id",
                       "criteria.key", "criteria.text", "plan.number", "top-level number"))
    if kind == "selected.number":
        plan.setdefault("selected", {})["number"] = bad_number
    elif kind == "rejected.number":
        plan.setdefault("rejected", []).append({"name": "other", "number": bad_number})
    elif kind == "criteria_covered":
        plan["criteria_covered"] = plan.get("criteria_covered", []) + [bad_id]
    elif kind == "criteria.id":
        plan["criteria"] = plan.get("criteria", []) + [{"id": bad_id, "text": "works"}]
    elif kind == "criteria.key":
        plan["criteria"] = [{"id": "AC1", "text": "works", rnd.choice(("number", "status", "branch")): 1}]
    elif kind == "criteria.text":
        plan["criteria"] = [{"id": "AC1", "text": rnd.choice((None, 7, ["works"], "x" * 2001))}]
    elif kind == "plan.number":
        plan["number"] = rnd.randint(1, 9)
    if kind == "top-level number":
        try:
            progress.validate_patch({"plan": plan, "number": rnd.randint(1, 99)}, "issue-resolver", "write")
        except progress.InvalidInput:
            return
        raise AssertionError(f"a patch carrying the measured top-level number was accepted (plan {plan!r})")
    assert plan_refusal(plan) is not None, f"a plan with a malformed {kind} was recorded: {plan!r}"


# --- gi-ready: wrapped markers and sub-headings ------------------------------

BULLETS = ("- ", "* ", "+ ", "1. ", "2) ", "- [ ] ", "- [x] ")
MARKERS = ("(needs review)", "(Needs Review)", "(NEEDS REVIEW)", "(needs review)  ")


def criterion_lines(rnd):
    """One list item: its first line plus 0-2 continuation lines, as [prefix, text] pairs."""
    lines = [[rnd.choice(BULLETS), words(rnd)]]
    for _ in range(rnd.randint(0, 2)):
        style = rnd.choice(("lazy", "indented", "paragraph"))
        if style == "lazy":
            lines.append(["", words(rnd)])
        elif style == "indented":
            lines.append([rnd.choice(("  ", "   ", "      ")), words(rnd)])
        else:  # a paragraph of the same item: blank line, then the content column or deeper
            lines.append(["\n    ", words(rnd)])
    return lines


def render(items):
    return "\n".join(prefix + line for item in items for prefix, line in item)


def issue_body(rnd, level, title, items):
    """A normalized issue whose sections all sit at one heading level."""
    mark = "#" * level
    return (
        f"<!-- idd:normalized v1 -->\n{mark} Type\n\nBug (high confidence)\n\n{mark} Description\n\n"
        + words(rnd, 3, 9) + f"\n\n{mark} {title}\n\n" + render(items)
        + f"\n\n{mark} Metadata\n\n- Priority: P2\n- Effort: M\n"
    )


@prop()
def a_marker_ending_any_line_of_a_criterion_counts(rnd):
    items = [criterion_lines(rnd) for _ in range(rnd.randint(1, 5))]
    placed = "nowhere"
    roll = rnd.random()
    line = rnd.choice(rnd.choice(items))
    if roll < 0.6:
        line[1] += " " + rnd.choice(MARKERS)
        placed = "the end of a line"
    elif roll < 0.8:
        line[1] = rnd.choice(MARKERS).strip() + " " + line[1]
        placed = "mid-line"
    title = rnd.choice(("Acceptance Criteria", "Acceptance Criteria:", "acceptance criteria", "ACCEPTANCE CRITERIA"))
    body = issue_body(rnd, rnd.randint(1, 4), title, items)
    reasons = ready.readiness(body)
    want = ["criteria_need_review"] if placed == "the end of a line" else []
    assert reasons == want, f"marker at {placed}: readiness is {reasons}, expected {want}, for body:\n{body}"
    assert len(ready.criteria(body)) == len(items), (
        f"{len(items)} criteria were written, {len(ready.criteria(body))} numbered, for body:\n{body}"
    )


@prop()
def items_under_a_deeper_sub_heading_are_criteria(rnd):
    level = rnd.randint(1, 4)
    block = ["#" * level + " Acceptance Criteria", ""]
    inside = []  # first-line texts of every criterion, in body order
    flagged = False

    def add_items(count, counts):
        nonlocal flagged
        for _ in range(count):
            line = words(rnd)
            if rnd.random() < 0.15:
                line += " (needs review)"
                flagged = flagged or counts
            if counts:
                inside.append(line)
            block.append(rnd.choice(("- ", "- [ ] ", "* ")) + line)
        block.append("")

    add_items(rnd.randint(0, 2), True)
    for _ in range(rnd.randint(1, 3)):
        block.append("#" * rnd.randint(level + 1, 6) + " " + words(rnd, 1, 2).title())
        block.append("")
        add_items(rnd.randint(0, 3), True)
    # A heading at the same level or shallower closes Acceptance Criteria.
    block.append("#" * rnd.randint(1, level) + " Notes")
    block.append("")
    add_items(rnd.randint(0, 2), False)
    body = "## Type\n\nFeature\n\n" + "\n".join(block)
    got = ready.criteria(body)
    assert got == inside, f"criteria are {got}, expected {inside}, for body:\n{body}"
    want = (["no_criteria"] if not inside else []) + (["criteria_need_review"] if flagged else [])
    reasons = ready.readiness(body)
    assert reasons == want, f"readiness is {reasons}, expected {want}, for body:\n{body}"


run()
