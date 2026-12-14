#!/usr/bin/env bash
# test-landing-structure.sh — Validate landing.html structure for the batched
# landing-page fixes (issues #147, #148, #149, #150) plus the PAS rewrite
# guardrails:
#
# Asserts:
#   #147 — hero terminal is compact; redundant second eyebrow pill removed
#   #148 — .feat-grid is explicitly closed before .model-highlight so the
#          idd-lint panel is full-width (balanced <div> count)
#   #149 — screenshots render as a single slideshow (track + 5 slides + nav/dots)
#   #150 — install section shows only the full-pack commands; the multi-tab
#          UI and partial/source/first-run commands are gone
#   T10 — the page says "Eight commands" and never "nine commands"/"9 commands"
#   T11 — the install block defines asm via `npm install -g agent-skill-manager`
#   T12 — /idd-doctor is not mentioned (maintainer-only, not shipped by either
#          install path)
#   T13 — both JSON-LD blocks parse, and the FAQPage JSON-LD mirrors the
#          visible .faq items pairwise (question + answer text)
#   T14 — hero terminal carries id="hero-term", a labelled pause control, the
#          static transcript, and a reduced-motion check in the final script
#   T15 — the hero section carries the autonomous band (/plan-to-issues,
#          /auto-pilot, --resume)
#   T16 — the idd-lint panel has a copyable curl -O command
#   T17 — the site is agent-neutral: no fixed agent list, "any coding agent"
#   T18 — section#methodology explains both Issue- and Intention-Driven
#
# This is a static HTML page — there is no JS test runner — so this test does
# structural string + tag-balance checks only.
#
# Usage: bash tests/test-landing-structure.sh
# Returns: exit 0 on pass, exit 1 on failure.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LANDING="$REPO_ROOT/landing.html"

PASS=0
FAIL=0

pass() { echo "  ✓ $1"; PASS=$((PASS + 1)); }
fail() { echo "  ✗ $1"; FAIL=$((FAIL + 1)); }

echo "◆ Landing Structure Tests (issues #147 #148 #149 #150)"
echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"

# T0: file exists
if [ -f "$LANDING" ]; then
  pass "T0: landing.html exists"
else
  fail "T0: landing.html missing"
  echo "Result: $PASS passed, $FAIL failed"
  exit 1
fi

# ── Tag balance (overall integrity; #148 root cause was an unclosed grid) ──
opens=$(grep -o '<div\b' "$LANDING" | wc -l | tr -d ' ')
closes=$(grep -o '</div>' "$LANDING" | wc -l | tr -d ' ')
if [ "$opens" = "$closes" ]; then
  pass "T1: <div> tags balanced ($opens open / $closes close)"
else
  fail "T1: <div> imbalance — $opens open vs $closes close"
fi

# ── #147: hero terminal compact + single eyebrow ──
if grep -q 'class="terminal compact reveal"' "$LANDING"; then
  pass "T2 (#147): hero terminal uses compact sizing"
else
  fail "T2 (#147): hero terminal not marked compact"
fi
eyebrows=$(grep -c 'class="eyebrow' "$LANDING" || true)
if [ "$eyebrows" -le 1 ]; then
  pass "T3 (#147): redundant hero eyebrow pill removed ($eyebrows remaining)"
else
  fail "T3 (#147): expected <=1 hero eyebrow, found $eyebrows"
fi

# ── #148: model-highlight sits OUTSIDE feat-grid ──
# .feat-grid must fully close before .model-highlight opens. Track <div> depth
# from the feat-grid opener; if depth has returned to 0 by the time we reach
# .model-highlight, it is a sibling (correct), not nested. Uses awk rather than
# `grep -P` so the test is portable to BSD grep (macOS), matching the repo's
# portability standard.
mh_nesting=$(awk '
  /<div class="model-highlight/ { print (depth<=0 ? "SIBLING" : "NESTED"); found=1; exit }
  /<div class="feat-grid"/ { infg=1 }
  infg {
    n=gsub(/<div/,"&"); depth+=n
    m=gsub(/<\/div>/,"&"); depth-=m
  }
  END { if(!found) print "NOTFOUND" }
' "$LANDING")
if [ "$mh_nesting" = "SIBLING" ]; then
  pass "T4 (#148): .model-highlight is a sibling of .feat-grid (panel full-width)"
else
  fail "T4 (#148): .model-highlight still nested inside .feat-grid ($mh_nesting)"
fi

# ── #149: slideshow markup present ──
if grep -q 'id="shots-track"' "$LANDING" \
   && grep -q 'id="shots-prev"' "$LANDING" \
   && grep -q 'id="shots-next"' "$LANDING" \
   && grep -q 'id="shots-dots"' "$LANDING"; then
  pass "T5 (#149): slideshow track + prev/next + dots present"
else
  fail "T5 (#149): slideshow controls missing"
fi
slides=$(grep -c 'aria-roledescription="slide"' "$LANDING" || true)
if [ "$slides" = "5" ]; then
  pass "T6 (#149): all 5 screenshots preserved as slides"
else
  fail "T6 (#149): expected 5 slides, found $slides"
fi
if ! grep -q 'class="shot wide' "$LANDING"; then
  pass "T7 (#149): old static grid layout removed (no .shot.wide)"
else
  fail "T7 (#149): leftover static grid markup (.shot.wide)"
fi

# ── #150: single full-pack install command only ──
if grep -q 'asm install https://github.com/luongnv89/idd' "$LANDING"; then
  pass "T8 (#150): full-pack install command present"
else
  fail "T8 (#150): full-pack install command missing"
fi
if ! grep -q 'install-tabs' "$LANDING" \
   && ! grep -q 'install-pane' "$LANDING" \
   && ! grep -q '#main:skills/issue-resolver' "$LANDING" \
   && ! grep -q './scripts/install.sh' "$LANDING"; then
  pass "T9 (#150): tabs + partial/source/first-run install commands removed"
else
  fail "T9 (#150): leftover partial install commands or tab UI"
fi

# ── PAS rewrite: the pack is eight commands, never nine ──
if ! grep -qiE 'nine (terminal )?(commands|skills)' "$LANDING" \
   && ! grep -qiE '(^|[^0-9])9 (commands|skills)' "$LANDING" \
   && grep -q 'Eight commands' "$LANDING"; then
  pass "T10: \"Eight commands\" stated, no nine-command phrasing remains"
else
  fail "T10: stale nine-command phrasing, or \"Eight commands\" missing"
fi

# ── PAS rewrite: asm is defined where it is used ──
if grep -q 'npm install -g agent-skill-manager' "$LANDING"; then
  pass "T11: install block defines asm (npm install -g agent-skill-manager)"
else
  fail "T11: install block never explains where the asm command comes from"
fi

# ── PAS rewrite: /idd-doctor is maintainer tooling, not shipped ──
if ! grep -q 'idd-doctor' "$LANDING"; then
  pass "T12: /idd-doctor not mentioned on the landing page"
else
  fail "T12: /idd-doctor still appears (it is not shipped by either install path)"
fi

# ── PAS rewrite: the FAQPage JSON-LD mirrors the visible FAQ ──
if python3 - "$LANDING" <<'PY'
import io, json, re, sys
from html import unescape

src = io.open(sys.argv[1], encoding='utf-8').read()

blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', src, re.S)
if len(blocks) != 2:
    print('  expected 2 JSON-LD blocks, found %d' % len(blocks), file=sys.stderr)
    sys.exit(1)
try:
    docs = [json.loads(b) for b in blocks]
except ValueError as e:
    print('  JSON-LD does not parse: %s' % e, file=sys.stderr)
    sys.exit(1)
faq = next((d for d in docs if d.get('@type') == 'FAQPage'), None)
if not faq or not isinstance(faq.get('mainEntity'), list):
    print('  no FAQPage JSON-LD with a mainEntity list', file=sys.stderr)
    sys.exit(1)


def norm(html):
    html = re.sub(r'<span class="q-ico">.*?</span>', '', html, flags=re.S)
    return ' '.join(unescape(re.sub(r'<[^>]+>', '', html)).split())


items = re.findall(r'<details>\s*<summary>(.*?)</summary>\s*<div class="a">(.*?)</div>', src, re.S)
visible = [(norm(q), norm(a)) for q, a in items]
ld = faq['mainEntity']
problems = []
if len(visible) != len(ld):
    problems.append('visible FAQ has %d items, JSON-LD has %d' % (len(visible), len(ld)))
if not (5 <= len(visible) <= 7):
    problems.append('visible FAQ count %d outside 5..7' % len(visible))
for i, ((vq, va), q) in enumerate(zip(visible, ld)):
    if q.get('name') != vq:
        problems.append('Q%d differs: page %r vs JSON-LD %r' % (i + 1, vq, q.get('name')))
    if q.get('acceptedAnswer', {}).get('text') != va:
        problems.append('A%d differs: page %r vs JSON-LD %r' % (i + 1, va, q.get('acceptedAnswer', {}).get('text')))
if problems:
    for p in problems:
        print('  ' + p, file=sys.stderr)
    sys.exit(1)
sys.exit(0)
PY
then
  pass "T13: both JSON-LD blocks parse; FAQPage mirrors the visible FAQ"
else
  fail "T13: JSON-LD malformed or FAQPage does not mirror the visible FAQ"
fi

# ── v2: the hero terminal is an eight-scene animated simulation ──
if python3 - "$LANDING" <<'PY'
import io, re, sys
from html import unescape

src = io.open(sys.argv[1], encoding='utf-8').read()
problems = []

m = re.search(r'<div class="terminal compact reveal" id="hero-term">', src)
if not m:
    problems.append('id="hero-term" is not on the "terminal compact reveal" element')
    term_seg = ''
else:
    term_end = src.find('<!-- Autonomous band -->', m.start())
    term_seg = src[m.start():term_end]

if 'Simulation' not in term_seg or 'hero-term-counter' not in term_seg or '01 / 08' not in term_seg:
    problems.append('title bar lacks the Simulation label or 01 / 08 counter')

for bid, label in (('hero-term-pause', 'Pause animation'),
                   ('hero-term-prev', 'Previous simulation stage'),
                   ('hero-term-next', 'Next simulation stage')):
    pm = re.search(r'<button[^>]*id="' + bid + r'"[^>]*>', src)
    if not pm or ('aria-label="' + label + '"') not in pm.group(0):
        problems.append('#%s button missing or mislabelled' % bid)

scene_names = ['init', 'plan', 'create', 'triage', 'analysis', 'resolve', 'review', 'auto-pilot']
scenes = re.findall(r'<section class="scene" data-scene="([^"]+)" aria-label="[^"]+">', term_seg)
if scenes != scene_names:
    problems.append('scene order is %r, not %r' % (scenes, scene_names))

text = ' '.join(unescape(re.sub(r'<[^>]+>', ' ', term_seg)).split())
for needle in (
    '/init-idd', '[1/4] Scan', '[4/4] Report',
    'User edits .idd.yml and commits setup', 'review.auto_merge: true', 'autopilot.max_parallel: 2',
    '/plan-to-issues plan.md', '[0/6] Preflight', '[1/6] Worklist',
    '[3/6] Create tracking epic #41', '[4/6] Delegate batch to /issue-creator',
    '/issue-creator --parent 41', '[1/6] Detect 3 items', '[5/6] File with acceptance criteria',
    '#42 Fix login loop', '#43 Restore CSV row', '#44 Repair docs link',
    'Back to /plan-to-issues', '[4/6] Link children', '[6/6] Verify by re-read',
    '/issue-triage update', '[1b] Check commits', '[4/9] Order', '[5/9] Parallel candidates', '[9/9] Save .idd/triage.json',
    '/issue-analysis 42', '[1/8] Fetch #42', '[6/8] Root cause', '[8/8] Report', '.idd/analysis-42.json',
    '/issue-resolver 42', '[0/5] Preflight', 'Fresh analysis', '[3/5] Implement', '[5/5] Deliver',
    'Opened PR #87 · Closes #42',
    '/issue-pr-review 87 --auto', '[1/7] Load PR #87', '[3/7] Review', '[7/7] Report · PASS',
    'Merged PR #87 · issue #42 closed',
    '/auto-pilot', '[0] Lock', '[1] Triage', '[2] Resolve in worktrees',
    '● Resolving', 'PR #88 opened', 'PR #89 opened',
    '/issue-pr-review 88 --auto --no-merge', 'Review PASS · criteria', 'merged #88 · closed #43',
    '/issue-pr-review 89 --auto --no-merge', 'merged #89 · closed #44',
    'Logged · cleaned · 3 of 3 tasks closed'):
    if needle not in text:
        problems.append('static transcript missing %r' % needle)

if re.search(r'data-beat="[1-9]"[^>]*hidden', term_seg):
    problems.append('static transcript rows carry hidden before JavaScript runs')

rail = re.search(r'<div class="term-rail"[^>]*>(.*?)</div>\s*</div>\s*\n\s*<div class="hero-copy">', term_seg, re.S)
if not rail:
    problems.append('bottom stage rail missing')
else:
    names = re.findall(r'<button[^>]*class="stage-btn[^"]*"[^>]*>([^<]+)</button>', rail.group(1))
    expected = ['Init', 'Plan', 'Create', 'Triage', 'Analyze', 'Resolve', 'Review', 'Auto-pilot']
    if [n.strip() for n in names] != expected:
        problems.append('stage rail buttons are %r' % names)
    if 'aria-current="step"' not in rail.group(1):
        problems.append('current stage lacks aria-current="step"')

if 'grid-template-columns: repeat(4, minmax(0, 1fr))' not in src:
    problems.append('stage rail is not a four-column grid')
if 'width: 12.5%' not in src:
    problems.append('initial rail progress is not 12.5%')
if term_seg.count('class="lane-grid"') != 1 or term_seg.count('class="lane"') != 2:
    problems.append('auto-pilot scene lacks exactly two concurrent lanes')
if 'data-transient' not in term_seg:
    problems.append('running rows are not marked transient for completion cleanup')

final = src[src.rfind('<script>'):]
hm = re.search(r"\(function \(\) \{\s*var term = document\.getElementById\('hero-term'\);[\s\S]*?\}\(\)\);", final)
if not hm:
    problems.append('hero animation script missing')
else:
    hero = hm.group(0)
    if 'prefers-reduced-motion' not in hero:
        problems.append('hero script never checks prefers-reduced-motion')
    if 'createElement' in hero or 'appendChild' in hero:
        problems.append('hero script injects transcript nodes instead of using static rows')
    if 'document.hidden' not in hero or 'IntersectionObserver' not in hero:
        problems.append('hero script lacks hidden-tab or offscreen gating')
    if 'scenes.length' not in hero or '3400 : 800' not in hero:
        problems.append('hero script lacks dynamic scene count or 800ms beat timing')

for prob in problems:
    print('  ' + prob, file=sys.stderr)
sys.exit(1 if problems else 0)
PY
then
  pass "T14: eight static scenes, controls, lanes, transcript, reduced-motion and no-injection guards"
else
  fail "T14: hero terminal simulation requirements unmet"
fi

if ! command -v node >/dev/null 2>&1; then
  fail "T14 behavior: node is required to exercise the hero simulation"
elif node - "$LANDING" <<'JS'
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const src = fs.readFileSync(process.argv[2], 'utf8');
const hero = src.match(/\(function \(\) \{\s*var term = document\.getElementById\('hero-term'\);[\s\S]*?\}\(\)\);/);
assert(hero, 'hero animation script missing');

class Element {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.parentNode = null;
    this.style = {};
    this.attrs = {};
    this.listeners = {};
    this.hidden = false;
    this.text = '';
    const classes = new Set();
    this.classes = classes;
    this.classList = {
      add: c => classes.add(c),
      remove: c => classes.delete(c),
      toggle: (c, on) => on ? classes.add(c) : classes.delete(c),
      contains: c => classes.has(c)
    };
  }
  appendChild(el) { el.parentNode = this; this.children.push(el); return el; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; }
  removeAttribute(k) { delete this.attrs[k]; }
  addEventListener(k, fn) { this.listeners[k] = fn; }
  click() { assert(this.listeners.click, this.tagName + ' has no click listener'); this.listeners.click(); }
  get textContent() { return this.text + this.children.map(el => el.textContent).join(''); }
  set textContent(text) { this.text = text; this.children = []; }
  walk(out) {
    out.push(this);
    this.children.forEach(el => el.walk(out));
    return out;
  }
  matches(sel) {
    if (sel === '[data-scene]') { return this.getAttribute('data-scene') !== null; }
    if (sel === '[data-beat]') { return this.getAttribute('data-beat') !== null; }
    if (sel === '[data-stage-button]') { return this.getAttribute('data-stage-button') !== null; }
    if (sel === '.term-body') { return this.classes.has('term-body'); }
    return false;
  }
  querySelectorAll(sel) { return this.walk([]).filter(el => el !== this && el.matches(sel)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}

function line(text, beat, transient) {
  const el = new Element('div');
  el.classes.add('ln');
  el.text = text;
  if (beat) { el.setAttribute('data-beat', beat); }
  if (transient) { el.setAttribute('data-transient', ''); }
  return el;
}
function scene(name, rows) {
  const el = new Element('section');
  el.setAttribute('data-scene', name);
  rows.forEach(row => el.appendChild(row));
  return el;
}

function makeDom(reduced) {
  const term = new Element('div');
  const body = new Element('div');
  body.classes.add('term-body');
  Object.defineProperty(body, 'scrollHeight', { get: () => 320 });
  term.appendChild(body);

  const scenes = [...src.matchAll(/<section class="scene" data-scene="([^"]+)"[^>]*>([\s\S]*?)<\/section>/g)]
    .map(([, name, html]) => scene(name, [...html.matchAll(/<div class="ln[^"]*"([^>]*)>(.*?)<\/div>/g)]
      .map(([, attrs, content]) => line(
        content.replace(/<[^>]*>/g, ''),
        /data-beat="(\d+)"/.exec(attrs)?.[1],
        attrs.includes('data-transient')
      ))));
  const sceneNames = ['init', 'plan', 'create', 'triage', 'analysis', 'resolve', 'review', 'auto-pilot'];
  assert.deepEqual(scenes.map(sc => sc.getAttribute('data-scene')), sceneNames, 'actual transcript scenes missing or out of order');
  const [init, plan, create, triage, analysis, resolve, review, auto] = scenes;
  scenes.forEach(el => body.appendChild(el));

  const controls = {};
  ['hero-term-pause', 'hero-term-prev', 'hero-term-next', 'hero-term-counter', 'hero-term-progress'].forEach(id => {
    controls[id] = new Element(id.includes('counter') || id.includes('progress') ? 'span' : 'button');
    controls[id].hidden = true;
  });
  const stageLabels = [...src.matchAll(/<button[^>]*class="stage-btn[^"]*"[^>]*>([^<]+)<\/button>/g)]
    .map(([, label]) => label.trim());
  assert.deepEqual(stageLabels, ['Init', 'Plan', 'Create', 'Triage', 'Analyze', 'Resolve', 'Review', 'Auto-pilot'], 'stage labels missing or out of order');
  const stages = stageLabels.map((name, i) => {
    const btn = new Element('button');
    btn.text = name;
    btn.setAttribute('data-stage-button', i);
    term.appendChild(btn);
    return btn;
  });

  const document = {
    hidden: false,
    listeners: {},
    getElementById: id => id === 'hero-term' ? term : controls[id] || null,
    addEventListener(k, fn) { this.listeners[k] = fn; }
  };
  let now = 0;
  let nextId = 0;
  const timers = new Map();
  let intersection;
  const sandbox = {
    document,
    IntersectionObserver: function (callback) { intersection = callback; this.observe = () => {}; },
    matchMedia: query => ({ matches: reduced && query.includes('prefers-reduced-motion') }),
    setTimeout(fn, delay) { const id = ++nextId; timers.set(id, { fn, at: now + delay }); return id; },
    clearTimeout(id) { timers.delete(id); }
  };
  vm.runInNewContext(hero[0], sandbox);

  function advance(ms) {
    const end = now + ms;
    for (let n = 0; n < 10000; n++) {
      const next = [...timers].sort((a, b) => a[1].at - b[1].at)[0];
      if (!next || next[1].at > end) { now = end; return; }
      now = next[1].at;
      timers.delete(next[0]);
      next[1].fn();
    }
    assert.fail('hero timers did not settle');
  }
  function until(check, label) {
    for (let n = 0; n < 1200 && !check(); n++) { advance(100); }
    assert(check(), label);
  }
  function visibleText() {
    return scenes.filter(sc => !sc.hidden).map(sc =>
      sc.walk([]).filter(el => el.classes && el.classes.has('ln') && !el.hidden).map(el => el.textContent).join('\n')
    ).join('\n');
  }
  function sceneVisible(sc) { return !sc.hidden; }
  return {
    term, body, init, plan, create, triage, analysis, resolve, review, auto, stages, controls, document, timers,
    intersection: cb => { if (cb) { intersection = cb; } return intersection; },
    advance, until, visibleText, sceneVisible,
    pauseBtn: controls['hero-term-pause'], prevBtn: controls['hero-term-prev'],
    nextBtn: controls['hero-term-next'], counter: controls['hero-term-counter']
  };
}

const env = makeDom(false);
assert.equal(env.pauseBtn.hidden, false, 'pause control was not enabled');
assert.equal(env.prevBtn.hidden, false, 'previous control was not enabled');
assert.equal(env.nextBtn.hidden, false, 'next control was not enabled');
assert(env.sceneVisible(env.init), 'init is not the initial scene');
assert(env.visibleText().includes('/init-idd'), 'initial command is not visible immediately');
assert(env.visibleText().includes('[1/4] Scan'), 'initial scan step is not visible immediately');
assert(!env.visibleText().includes('autopilot.max_parallel: 2'), 'initial scene starts completed');
assert.equal(env.counter.textContent, '01 / 08');

env.intersection()([{ isIntersecting: false }]);
const offscreenText = env.visibleText();
env.document.hidden = true;
env.document.listeners.visibilitychange();
env.document.hidden = false;
env.document.listeners.visibilitychange();
env.advance(10000);
assert.equal(env.visibleText(), offscreenText, 'visible tab resumed an offscreen hero');
assert.equal(env.timers.size, 0, 'offscreen hero kept a pending timer');
env.document.hidden = true;
env.document.listeners.visibilitychange();
env.intersection()([{ isIntersecting: true }]);
assert.equal(env.timers.size, 0, 'intersection resumed a hidden-tab hero');
env.document.hidden = false;
env.document.listeners.visibilitychange();
assert.equal(env.timers.size, 1, 'visible intersecting hero did not resume');
env.pauseBtn.click();
assert.equal(env.pauseBtn.attrs['aria-label'], 'Play animation');
const pausedText = env.visibleText();
env.intersection()([{ isIntersecting: false }]);
env.document.hidden = true;
env.document.listeners.visibilitychange();
env.intersection()([{ isIntersecting: true }]);
env.document.hidden = false;
env.document.listeners.visibilitychange();
env.advance(10000);
assert.equal(env.visibleText(), pausedText, 'paused hero text changed');
assert.equal(env.timers.size, 0, 'paused hero kept a pending timer');
env.pauseBtn.click();
assert.equal(env.pauseBtn.attrs['aria-label'], 'Pause animation');

env.nextBtn.click();
assert(env.sceneVisible(env.plan), 'next did not select plan');
assert(env.visibleText().includes('Delegate batch to /issue-creator'), 'direct next did not render the full plan stage');
assert.equal(env.counter.textContent, '02 / 08');
assert.equal(env.timers.size, 0, 'direct navigation left a timer running');
assert.equal(env.stages[1].attrs['aria-current'], 'step', 'plan stage lacks aria-current');
env.stages[7].click();
assert(env.sceneVisible(env.auto), 'stage rail did not select auto-pilot');
assert(env.visibleText().includes('3 of 3 tasks closed'), 'stage rail jump did not render the final result');
assert(!env.visibleText().includes('● Resolving'), 'completed auto-pilot still shows a running state');
assert.equal(env.stages[7].attrs['aria-current'], 'step', 'auto-pilot stage lacks aria-current');

env.pauseBtn.click();
assert.equal(env.pauseBtn.attrs['aria-label'], 'Pause animation');
for (let loop = 1; loop <= 3; loop++) {
  env.until(() => env.sceneVisible(env.init) && env.visibleText().includes('autopilot.max_parallel: 2'), 'loop ' + loop + ' init never completes');
  env.until(() => env.sceneVisible(env.plan) && env.visibleText().includes('Delegate batch to /issue-creator'), 'loop ' + loop + ' plan never delegates the batch');
  env.until(() => env.sceneVisible(env.create) && env.visibleText().includes('Verify by re-read'), 'loop ' + loop + ' create never returns through the parent plan');
  env.until(() => env.sceneVisible(env.triage) && env.visibleText().includes('.idd/triage.json'), 'loop ' + loop + ' triage never completes');
  env.until(() => env.sceneVisible(env.analysis) && env.visibleText().includes('.idd/analysis-42.json'), 'loop ' + loop + ' analysis never completes');
  env.until(() => env.sceneVisible(env.resolve) && env.visibleText().includes('Opened PR #87'), 'loop ' + loop + ' resolve never completes');
  env.until(() => env.sceneVisible(env.review) && env.visibleText().includes('issue #42 closed'), 'loop ' + loop + ' review never completes');
  env.until(() => env.sceneVisible(env.auto) && env.visibleText().includes('● Resolving'), 'loop ' + loop + ' auto-pilot lanes never run');
  env.until(() => env.visibleText().includes('PR #88 opened') && env.visibleText().includes('PR #89 opened'), 'loop ' + loop + ' concurrent PR results missing');
  assert(!env.visibleText().includes('● Resolving'), 'loop ' + loop + ' still shows Resolving after both PRs opened');
  env.until(() => env.sceneVisible(env.auto) && env.visibleText().includes('3 of 3 tasks closed'), 'loop ' + loop + ' final result missing');
  const text = env.visibleText();
  const review88 = text.indexOf('/issue-pr-review 88');
  const pass88 = text.indexOf('Review PASS · criteria', review88);
  const merge88 = text.indexOf('merged #88', pass88);
  const review89 = text.indexOf('/issue-pr-review 89', merge88);
  const pass89 = text.indexOf('Review PASS · criteria', review89);
  const merge89 = text.indexOf('merged #89', pass89);
  assert(review88 >= 0 && pass88 > review88 && merge88 > pass88, 'loop ' + loop + ' PR #88 is not reviewed PASS before merge');
  assert(review89 > merge88 && pass89 > review89 && merge89 > pass89, 'loop ' + loop + ' PR #89 review/merge order is wrong');
  assert(!env.visibleText().includes('● Resolving'), 'loop ' + loop + ' leaves a running state at completion');
  if (loop < 3) {
    env.until(() => env.sceneVisible(env.init) && !env.visibleText().includes('[4/4] Report'), 'loop ' + loop + ' never restarts at init');
  }
}

const rm = makeDom(true);
assert.equal(rm.timers.size, 0, 'reduced-motion hero auto-started a timer');
assert.equal(rm.pauseBtn.hidden, false, 'reduced-motion playback control missing');
assert(rm.sceneVisible(rm.init), 'reduced-motion initial scene is not init');
assert(rm.visibleText().includes('autopilot.max_parallel: 2'), 'reduced-motion initial stage is not complete');
rm.nextBtn.click();
assert(rm.sceneVisible(rm.plan), 'reduced-motion next control did not navigate');
assert(rm.visibleText().includes('Delegate batch to /issue-creator'), 'reduced-motion selected stage is not complete');
assert.equal(rm.timers.size, 0, 'reduced-motion navigation started a timer');
rm.stages[7].click();
assert(rm.visibleText().includes('3 of 3 tasks closed'), 'reduced-motion rail jump failed');
assert(!rm.visibleText().includes('● Resolving'), 'reduced-motion final stage shows a running state');
JS
then
  pass "T14 behavior: eight ordered scenes over three loops, sticky pause, visibility gating, manual jump, reduced motion"
else
  fail "T14 behavior: hero simulation regression (see above)"
fi

# ── v2: the autonomous band lives inside the hero section ──
hero_seg=$(sed -n '/<section class="hero"/,/id="problem"/p' "$LANDING")
if printf '%s' "$hero_seg" | grep -q '/plan-to-issues' \
   && printf '%s' "$hero_seg" | grep -q '/auto-pilot' \
   && printf '%s' "$hero_seg" | grep -q -- '--resume'; then
  pass "T15: autonomous band in hero (/plan-to-issues → /auto-pilot, --resume)"
else
  fail "T15: hero section lacks the autonomous band content"
fi

# ── v2: the idd-lint get-block is copyable ──
if grep -q 'data-copy="curl -O https://raw.githubusercontent.com/luongnv89/idd/main/scripts/idd-lint.py' "$LANDING"; then
  pass "T16: idd-lint curl command is on a .copy-btn"
else
  fail "T16: no copy button carries the idd-lint curl -O command"
fi

# ── v2: agent-neutral messaging ──
if ! grep -q 'Claude Code · Codex CLI · Gemini CLI' "$LANDING" \
   && grep -q 'Works with any coding agent' "$LANDING"; then
  pass "T17: agent-neutral copy (no fixed agent list; \"any coding agent\" stated)"
else
  fail "T17: fixed agent list remains or \"Works with any coding agent\" missing"
fi

# ── v2: the What-is-IDD rewrite names both readings ──
meth_seg=$(sed -n '/<section id="methodology">/,/<\/section>/p' "$LANDING")
if printf '%s' "$meth_seg" | grep -q 'Issue-Driven Development' \
   && printf '%s' "$meth_seg" | grep -q 'Intention-Driven Development'; then
  pass "T18: methodology explains Issue- and Intention-Driven Development"
else
  fail "T18: methodology section lacks the dual Issue/Intention framing"
fi

echo "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"
echo "Result: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
