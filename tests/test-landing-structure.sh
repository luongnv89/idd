#!/usr/bin/env bash
# test-landing-structure.sh — landing.html is a five-slide simulation (#745).
#
# The page shows four skills in use, after the install, each as one slide: a
# simulated terminal, the command, and a prompt to give an agent. Everything
# else lives in docs.html and changelog.html.
#
#   S1   exactly five slides, in order: install, /issue-creator,
#        /issue-resolver, /issue-pr-review, /auto-pilot
#   S2   every slide carries a terminal with an aria-label, a step caption,
#        a group/title/blurb, a command box and an "Ask your agent" box whose
#        copy buttons copy exactly the text they sit beside
#   S3   the install slide uses the README's install commands (asm, plugin)
#   S4   the page names the eight skills and never "nine"
#   S5   /issue-creator's preview has no Files row (finding 1 of #745)
#   S6   /issue-resolver prints [0/5]…[5/5] in order
#   S7   /issue-pr-review prints [1/7]…[7/7] in order and merges nothing:
#        it stops at ready to merge and names review.auto_merge (finding 5)
#   S8   /auto-pilot runs two lanes only with autopilot.max_parallel: 2, and
#        reviews and merges #88 before it reviews #89
#   S9   no screenshots and no proof counts on the page
#   S10  every timed row and step falls inside its slide's duration, and the
#        steps run in order
#   S11  the landing JSON-LD parses and holds no FAQPage; docs.html's FAQPage
#        mirrors its visible #faq questions
#   S12  docs.html carries the moved How-it-works and FAQ sections, and no
#        page links an anchor the landing page no longer has
#   B1-B6 node DOM shim driving the page's real inline script: the clock
#        reveals rows and types commands; autoplay moves on; pause and a
#        hidden tab stop the clock; manual navigation turns autoplay off;
#        reduced motion shows the final frame and stays; ?slide=&t= seeks.
#        Every scenario also asserts WCAG 2.5.3: each slide tab's accessible
#        name contains its visible .dot-label text
#
# Usage: bash tests/test-landing-structure.sh
# Returns: exit 0 if all tests pass, exit 1 on any failure.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LANDING="$REPO_ROOT/landing.html"
DOCS="$REPO_ROOT/docs.html"
CHANGELOG="$REPO_ROOT/changelog.html"

PASS=0
FAIL=0
pass() { echo "  ✓ $1"; PASS=$((PASS + 1)); }
fail() { echo "  ✗ $1"; FAIL=$((FAIL + 1)); }

echo "◆ Landing page: five-slide simulation"
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

python3 - "$LANDING" "$DOCS" "$CHANGELOG" >"$TMP/static.txt" 2>"$TMP/static.err" <<'PY' || true
import html as H, io, json, re, sys

landing_path, docs_path, changelog_path = sys.argv[1:4]
src = io.open(landing_path, encoding='utf-8').read()
docs = io.open(docs_path, encoding='utf-8').read()
changelog = io.open(changelog_path, encoding='utf-8').read()
out = []
def emit(ok, label): out.append(('PASS' if ok else 'FAIL', label))
def text(s): return H.unescape(re.sub(r'<[^>]+>', '', s))

ORDER = ['install', 'issue-creator', 'issue-resolver', 'issue-pr-review', 'auto-pilot']
slides = re.findall(r'<article class="slide[^"]*" id="slide-([\w-]+)" data-duration="(\d+)"[^>]*>(.*?)</article>', src, re.S)
ids = [s[0] for s in slides]
emit(ids == ORDER, 'S1: five slides in order %s (got %s)' % (ORDER, ids))
by = {i: (int(d), body) for i, d, body in slides}

def rows(body):
    """Timed terminal rows: (at, until, text)."""
    res = []
    for m in re.finditer(r'<span class="ln[^"]*" data-at="(\d+)"(?: data-until="(\d+)")?>(.*?)</span>(?=<span class="ln|</pre>)', body, re.S):
        res.append((int(m.group(1)), int(m.group(2)) if m.group(2) else None, text(m.group(3))))
    return res

for sid, (dur, body) in by.items():
    probs = []
    if not re.search(r'<div class="terminal" role="img" aria-label="[^"]{20,}"', body):
        probs.append('terminal lacks role=img with a real aria-label')
    if len(re.findall(r'<li data-at=', body)) < 2:
        probs.append('fewer than two step captions')
    for cls in ('group', 'title', 'blurb'):
        if not re.search(r'class="%s"' % cls, body):
            probs.append('no .%s' % cls)
    cmd = re.search(r'<section class="box cmd"[^>]*>.*?data-copy="([^"]*)".*?<pre class="copy-src">(.*?)</pre>', body, re.S)
    if not cmd:
        probs.append('no command box with a copy button')
    else:
        lines = [text(re.sub(r'<span class="ps"[^>]*>\$ </span>', '', l)) for l in re.findall(r'<span class="line">(.*?</span>.*?)</span>', cmd.group(2))]
        if H.unescape(cmd.group(1)) != '\n'.join(lines):
            probs.append('command copy text %r differs from the shown %r' % (H.unescape(cmd.group(1)), lines))
    ask = re.search(r'<section class="box ask"[^>]*>.*?data-copy="([^"]*)".*?<p class="copy-src">(.*?)</p>', body, re.S)
    if not ask or H.unescape(ask.group(1)) != text(ask.group(2)):
        probs.append('prompt box missing or its copy text differs from the shown prompt')
    emit(not probs, 'S2: %s slide is complete%s' % (sid, (' — ' + '; '.join(probs)) if probs else ''))

inst = by.get('install', (0, ''))[1]
need = ['asm install https://github.com/luongnv89/idd', 'npm install -g agent-skill-manager',
        'claude plugin marketplace add luongnv89/idd', 'claude plugin install idd@idd']
miss = [n for n in need if n not in H.unescape(inst)]
emit(not miss, 'S3: install slide uses the README install commands%s' % ((' — missing ' + ', '.join(miss)) if miss else ''))

page_text = text(re.sub(r'<(script|style)[^>]*>.*?</\1>', '', src, flags=re.S))
skills = ['init-idd', 'issue-creator', 'plan-to-issues', 'issue-analysis', 'issue-triage',
          'issue-resolver', 'issue-pr-review', 'auto-pilot']
emit(all(s in page_text for s in skills) and 'eight skills' in page_text
     and not re.search(r'nine (terminal )?(commands|skills)', page_text, re.I),
     'S4: names all eight skills, says "eight skills", never "nine"')

cre = '\n'.join(r[2] for r in rows(by.get('issue-creator', (0, ''))[1]))
emit(all(k in cre for k in ('Type:', 'Title:', 'Labels:', 'Criteria:')) and 'Files:' not in cre,
     'S5: /issue-creator preview has Type/Title/Labels/Criteria and no Files row')

def in_order(t, tags):
    pos = [t.find(x) for x in tags]
    return all(p >= 0 for p in pos) and pos == sorted(pos)

res_t = '\n'.join(r[2] for r in rows(by.get('issue-resolver', (0, ''))[1]))
emit(in_order(res_t, ['[%d/5]' % i for i in range(6)]) and '[6/' not in res_t,
     'S6: /issue-resolver prints [0/5]…[5/5] in order')

rev_rows = rows(by.get('issue-pr-review', (0, ''))[1])
rev_t = '\n'.join(r[2] for r in rev_rows)
emit(in_order(rev_t, ['[%d/7]' % i for i in range(1, 8)]) and not re.search(r'merged (PR|#)', rev_t, re.I)
     and 'ready to merge' in rev_t and 'not merged' in rev_t and 'review.auto_merge' in rev_t,
     'S7: /issue-pr-review prints [1/7]…[7/7], merges nothing, names review.auto_merge')

ap_rows = rows(by.get('auto-pilot', (0, ''))[1])
ap_t = '\n'.join(r[2] for r in ap_rows)
def at_of(needle):
    for at, until, t in ap_rows:
        if needle in t:
            return at
    return None
seq = [at_of('/issue-pr-review 88'), at_of('merged PR #88'), at_of('/issue-pr-review 89'), at_of('merged PR #89')]
emit('autopilot.max_parallel: 2' in ap_t and 'lane 2' in ap_t and None not in seq and seq == sorted(seq) and len(set(seq)) == 4,
     'S8: /auto-pilot uses two lanes under autopilot.max_parallel: 2 and reviews/merges #88 before #89 (%s)' % seq)

emit('<img' not in src and 'assets/screenshots' not in src and not re.search(r'\d+\+ (issues|PRs|releases)', page_text),
     'S9: no screenshots and no proof counts on the page')

bad = []
for sid, (dur, body) in by.items():
    for at, until, t in rows(body):
        if at >= dur or (until is not None and (until <= at or until > dur)):
            bad.append('%s row at %d (until %s) vs duration %d' % (sid, at, until, dur))
    steps = [int(a) for a in re.findall(r'<li data-at="(\d+)"', body)]
    if steps != sorted(steps) or (steps and steps[-1] >= dur):
        bad.append('%s steps %s out of order or past %d' % (sid, steps, dur))
emit(not bad, 'S10: timed rows and steps fit their slide%s' % ((' — ' + '; '.join(bad[:4])) if bad else ''))

lds, ok_ld = [], True
for blk in re.findall(r'<script type="application/ld\+json">(.*?)</script>', src, re.S):
    try:
        lds.append(json.loads(blk))
    except ValueError:
        ok_ld = False
emit(ok_ld and lds and not any(d.get('@type') == 'FAQPage' for d in lds),
     'S11: landing JSON-LD parses and holds no FAQPage')
faq_ld = None
for blk in re.findall(r'<script type="application/ld\+json">(.*?)</script>', docs, re.S):
    try:
        d = json.loads(blk)
    except ValueError:
        continue
    if d.get('@type') == 'FAQPage':
        faq_ld = d
faq_sec = re.search(r'<section class="doc" id="faq">(.*?)</section>', docs, re.S)
visible = [text(q) for q in re.findall(r'<h3>(.*?)</h3>', faq_sec.group(1))] if faq_sec else []
ld_q = [q.get('name') for q in (faq_ld or {}).get('mainEntity', [])]
emit(bool(visible) and visible == ld_q, 'S11: docs.html FAQPage mirrors its visible #faq questions (%d)' % len(visible))

dead = re.findall(r'href="\./#[\w-]+"', docs + changelog + src)
emit('id="how"' in docs and 'href="#how"' in docs and 'href="#faq"' in docs and not dead,
     'S12: docs.html has #how and #faq in its contents; no page links a removed landing anchor%s'
     % ((' — ' + ', '.join(sorted(set(dead)))) if dead else ''))

for status, label in out:
    sys.stdout.write('%s\t%s\n' % (status, label))
PY

if [ ! -s "$TMP/static.txt" ]; then
  fail "S0: the static scanner produced no output"
  sed 's/^/      /' "$TMP/static.err" || true
else
  while IFS="$(printf '\t')" read -r status label; do
    if [ "$status" = "PASS" ]; then pass "$label"; else fail "$label"; fi
  done <"$TMP/static.txt"
fi

echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"
echo "Behavior (node DOM shim over the page's real inline script)"
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"

if ! command -v node >/dev/null 2>&1; then
  fail "B0: node is required for the behavior section but was not found"
  echo "Result: $PASS passed, $FAIL failed"
  exit 1
fi

cat >"$TMP/sim.cjs" <<'JS'
'use strict';
// Builds a minimal DOM from the page's own slide markup, runs the page's last
// inline <script> against it, and drives requestAnimationFrame by hand.
const fs = require('node:fs');
const vm = require('node:vm');
const html = fs.readFileSync(process.argv[2], 'utf8');
const scenario = process.argv[3];
const end = html.lastIndexOf('</script>');
const code = html.slice(html.lastIndexOf('<script>', end) + 8, end);
const unesc = (s) => s.replace(/<[^>]+>/g, '').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&amp;/g, '&');

class Node_ {}
class El extends Node_ {
  constructor(tag, cls) {
    super();
    this.tagName = tag.toUpperCase(); this.cls = new Set((cls || '').split(/\s+/).filter(Boolean));
    this.dataset = {}; this.attrs = {}; this.children = []; this.hidden = false; this.textContent = '';
    this.listeners = {}; this.style = {}; this.scrollTop = 0; this.scrollHeight = 100; this.tabIndex = -1; this.q = {};
    const self = this;
    this.classList = {
      add(c) { self.cls.add(c); }, remove(c) { self.cls.delete(c); }, contains(c) { return self.cls.has(c); },
      toggle(c, f) { const on = f === undefined ? !self.cls.has(c) : f; if (on) self.cls.add(c); else self.cls.delete(c); return on; },
    };
  }
  setAttribute(k, v) { this.attrs[k] = String(v); } getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  removeAttribute(k) { delete this.attrs[k]; }
  addEventListener(t, fn) { (this.listeners[t] = this.listeners[t] || []).push(fn); }
  fire(t, ev) { (this.listeners[t] || []).forEach((fn) => fn(Object.assign({ target: this }, ev || {}))); }
  appendChild(c) { this.children.push(c); c.parent = this; return c; }
  querySelector(s) { const r = this.q[s]; return Array.isArray(r) ? (r[0] || null) : (r || null); }
  querySelectorAll(s) { const r = this.q[s]; return Array.isArray(r) ? r : (r ? [r] : []); }
  contains(n) { while (n) { if (n === this) return true; n = n.parent; } return false; }
  closest() { return null; } matches() { return false; } focus() { doc.activeElement = this; }
}

const slides = [];
const artRe = /<article class="slide[^"]*" id="slide-([\w-]+)" data-duration="(\d+)" data-label="([^"]*)"[^>]*>([\s\S]*?)<\/article>/g;
let m;
while ((m = artRe.exec(html))) {
  const node = new El('article', 'slide'); node.dataset.duration = m[2]; node.dataset.label = m[3]; node.id = m[1];
  const body = new El('pre', 'term-body');
  const lines = [];
  const lnRe = /<span class="ln([^"]*)" data-at="(\d+)"(?: data-until="(\d+)")?>([\s\S]*?)<\/span>(?=<span class="ln|<\/pre>)/g;
  let l;
  while ((l = lnRe.exec(m[4]))) {
    const ln = new El('span', 'ln' + l[1]); ln.dataset.at = l[2]; if (l[3]) ln.dataset.until = l[3];
    const t = /<span class="typed" data-type="([\d:]+)">([\s\S]*?)<\/span>/.exec(l[4]);
    if (t) { const ty = new El('span', 'typed'); ty.dataset.type = t[1]; ty.textContent = unesc(t[2]); ln.q['.typed[data-type]'] = ty; ln.full = ty.textContent; }
    ln.parent = body; lines.push(ln);
  }
  const steps = [];
  const stRe = /<li data-at="(\d+)" data-until="(\d*)">/g;
  let s;
  while ((s = stRe.exec(m[4]))) { const li = new El('li'); li.dataset.at = s[1]; li.dataset.until = s[2]; steps.push(li); }
  const title = new El('h2', 'title'); title.textContent = unesc(/<h2 class="title">([\s\S]*?)<\/h2>/.exec(m[4])[1]);
  node.q = { '.term-body': body, '.ln': lines, '.steps li': steps, '.title': title };
  slides.push({ node, lines, steps, duration: Number(m[2]) });
}
if (slides.length !== 5) { console.error('harness: expected 5 slides, parsed ' + slides.length); process.exit(2); }

const stage = new El('main', 'stage'); stage.q['.slide'] = slides.map((s) => s.node);
slides.forEach((s) => { s.node.parent = stage; });
const ids = {}; ['dots', 'progress', 'autoplay', 'announce', 'current', 'total', 'prev', 'next'].forEach((id) => { ids[id] = new El('div'); });
ids.stage = stage; ids.credits = new El('details'); ids.credits.open = false;
const doc = {
  hidden: false, activeElement: null, body: new El('body'), listeners: {},
  getElementById: (id) => ids[id] || null,
  querySelectorAll: () => [],
  createElement: (t) => new El(t),
  addEventListener(t, fn) { (this.listeners[t] = this.listeners[t] || []).push(fn); },
  fire(t, ev) { (this.listeners[t] || []).forEach((fn) => fn(ev || {})); },
};
let reduce = scenario === 'reduced';
const mq = { get matches() { return reduce; }, addEventListener() {} };
let rafCb = null;
const search = scenario === 'seek' ? '?slide=4&t=9000' : '';
const ctx = {
  document: doc, window: { matchMedia: () => mq, getSelection: () => null },
  requestAnimationFrame: (cb) => { rafCb = cb; }, performance: { now: () => 0 },
  location: { search }, URLSearchParams, Element: El, Node: Node_, console, setTimeout, clearTimeout, navigator: {},
};
vm.createContext(ctx);
vm.runInContext(code, ctx, { filename: 'landing-inline.js' });

let now = 1000;
function run(ms) { const stop = now + ms; while (now < stop) { now += 50; const cb = rafCb; rafCb = null; cb(now); } }
const cur = () => slides.findIndex((s) => s.node.cls.has('is-current'));
const die = (msg) => { console.error(scenario + ': ' + msg); process.exit(1); };
// WCAG 2.5.3 Label in Name: every slide tab's accessible name must contain
// the visible .dot-label text, so voice control can target the tab as shown.
const dotProblems = [];
ids.dots.children.forEach((d, i) => {
  const visible = d.children.length ? d.children[0].textContent : '';
  const name = d.getAttribute('aria-label') || '';
  if (!visible || name.indexOf(visible) === -1) {
    dotProblems.push('tab ' + (i + 1) + ' accessible name ' + JSON.stringify(name) +
      ' lacks its visible label ' + JSON.stringify(visible));
  }
});
if (dotProblems.length) die('slide tabs violate Label in Name: ' + dotProblems.join('; '));
function frameAt(i, t) {
  // Every row shows exactly when at <= t < until; a typed command shows its
  // first floor((t - typeAt) / speed) characters.
  for (const ln of slides[i].lines) {
    const at = Number(ln.dataset.at); const until = ln.dataset.until ? Number(ln.dataset.until) : Infinity;
    const want = !(t >= at && t < until);
    if (ln.hidden !== want) return 'row at ' + at + ' hidden=' + ln.hidden + ' at t=' + t;
    const ty = ln.q['.typed[data-type]'];
    if (ty) {
      const [ta, sp] = ty.dataset.type.split(':').map(Number);
      const n = Math.max(0, Math.min(ln.full.length, Math.floor((t - ta) / sp)));
      if (ty.textContent !== ln.full.slice(0, n)) return 'typed text at t=' + t + ' is ' + JSON.stringify(ty.textContent);
    }
  }
  return null;
}

if (scenario === 'clock') {
  if (cur() !== 0) die('slide 1 is not current at start');
  rafCb(now);              // the first frame only binds the clock
  run(1500);
  const e = frameAt(0, 1500); if (e) die(e);
  run(2500);
  const e2 = frameAt(0, 4000); if (e2) die(e2);
  run(slides[0].duration);
  if (cur() !== 1) die('autoplay did not move to slide 2 (current ' + cur() + ')');
} else if (scenario === 'pause') {
  rafCb(now); run(2000);
  ids.autoplay.fire('click');
  if (ids.autoplay.getAttribute('aria-pressed') !== 'false') die('pause did not clear aria-pressed');
  run(slides[0].duration * 2);
  if (cur() !== 0) die('a paused show moved on');
  const e = frameAt(0, 2000); if (e) die('paused frame changed: ' + e);
} else if (scenario === 'hidden') {
  rafCb(now); run(2000);
  doc.hidden = true; doc.fire('visibilitychange');
  run(slides[0].duration * 2);
  if (cur() !== 0) die('a hidden tab moved on');
  const e = frameAt(0, 2000); if (e) die('hidden-tab frame changed: ' + e);
} else if (scenario === 'manual') {
  rafCb(now); run(500);
  ids.next.fire('click');
  if (cur() !== 1) die('next did not go to slide 2');
  if (!/Slide 2 of 5/.test(ids.announce.textContent)) die('manual navigation was not announced');
  run(slides[1].duration + 3000);
  if (cur() !== 1) die('autoplay stayed on after manual navigation');
  const e = frameAt(1, slides[1].duration); if (e) die('slide 2 did not play to its end: ' + e);
} else if (scenario === 'reduced') {
  const e = frameAt(0, slides[0].duration); if (e) die('reduced motion did not open on the final frame: ' + e);
  rafCb(now); run(slides[0].duration * 2);
  if (cur() !== 0) die('reduced motion moved on by itself');
} else if (scenario === 'seek') {
  if (cur() !== 3) die('?slide=4 did not open slide 4');
  const e = frameAt(3, 9000); if (e) die(e);
  rafCb(now); run(5000);
  const e2 = frameAt(3, 9000); if (e2) die('a seeked frame kept playing: ' + e2);
}
process.stdout.write('ok\n');
JS

for scenario in clock pause hidden manual reduced seek; do
  case "$scenario" in
    clock)   label="B1: the clock reveals rows and types commands on time; autoplay moves to the next slide" ;;
    pause)   label="B2: pause freezes the frame and the show" ;;
    hidden)  label="B3: a hidden tab stops the clock" ;;
    manual)  label="B4: next plays the new slide once and turns autoplay off, with an announcement" ;;
    reduced) label="B5: reduced motion opens on the final frame and never moves on by itself" ;;
    seek)    label="B6: ?slide=4&t=9000 opens slide 4 paused at 9000 ms" ;;
  esac
  if node "$TMP/sim.cjs" "$LANDING" "$scenario" >"$TMP/b-$scenario.txt" 2>&1; then
    pass "$label"
  else
    fail "$label"
    sed 's/^/      /' "$TMP/b-$scenario.txt"
  fi
done

echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"
echo "Result: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
