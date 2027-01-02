'use strict'; /* an assignment to an undeclared name throws, instead of making a global the parallel cases would share */
/* Simulated-Messenger tests for the helper (installed and injected paths).
   Run from the repo root: npm test (tests/run.js serves the mock and sets MOCK_URL).
   Or by hand: cd tests && python3 -m http.server 8765 &  then  node sim.js

   The cases run in parallel: each sim('name', async b => {...}) below is one case, run on the shared browser b in its
   own browser context (so its own localStorage, sessionStorage and clock), up to SIM_JOBS at a time (default: three
   times the CPU count, at least 4: the cases mostly wait on the helper's timers; SIM_JOBS=1 runs them one by one).
   A case's PASS/FAIL lines are held and printed together under a "--- name (seconds)" header when it ends; a case
   that throws prints FAIL "name crashed" and the rest go on.
   SIM_ONLY=E (or EF, AG...) runs the cases whose name starts with those letters; SIM_ONLY=people,stall runs the cases
   whose name contains one of those words (and any case they wait for).
   To add a case, put this anywhere above the runner at the end of the file:
     sim('X: what it checks', async b => {
       const { ctx, p, capOf } = await fresh(b);
       ...
       await ctx.close();
     });
   Start it from a known state (mode(p, {...}), or seedStorage), never from what another case left behind. A case that
   needs another's result waits for it, sim('name', { after: ['other'] }, async b => ...), and reads it from SHARED.
   Pass { s: seconds } when it takes more than about 10 s, so the longest cases start first. Keep the options before
   the function: that keeps the case body at the file's indent, so cases stay easy to merge.
   The clipboard is one per browser process, shared by every context in it (checked: a writeText in one context is
   read by another context of the same browser, not by another browser). A case that copies and pastes (the page's
   COPY CAPTURE button, Ctrl/Cmd+V, navigator.clipboard) takes { own: true }: the runner gives it a browser of its own,
   so no other case's copy can land between its copy and its paste. Without it the case shares b with the rest. */
const { chromium } = require('playwright');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { AsyncLocalStorage } = require('async_hooks');
const D = path.join(__dirname, '..') + '/';
fs.mkdirSync(D + 'tests/out', { recursive: true });
const URL = process.env.MOCK_URL || 'http://localhost:8765/mock/messenger.html';
const HELPER = fs.readFileSync(D + 'plugin/skills/refresh/assets/helper.user.js', 'utf8');
const HV = HELPER.match(/@version\s+(\S+)/)[1];
/* a newer helper than this one, with one-digit minors as the release rules keep them (5.1 → 5.2, 9.9 → 10.0) */
const HV1 = (([a, b]) => (b >= 9 ? a + 1 + '.0' : a + '.' + (b + 1)))(HV.split('.').map(Number));

/* Each case's lines go to its own buffer (printed when the case ends), found through the async context it runs in */
const LINES = new AsyncLocalStorage();
const say = line => (LINES.getStore() ? LINES.getStore().push(line) : console.log(line));
const ok = (c, msg) => {
  say((c ? 'PASS ' : 'FAIL ') + msg);
  if (!c) process.exitCode = 1;
};
const CASES = [];
/* sim(name, fn) or sim(name, { s, after, own }, fn): s = rough seconds (longest start first), after = cases to wait for,
   own = the case gets a browser of its own (its own clipboard) */
const sim = (name, o, fn) =>
  CASES.push(Object.assign({ name, s: 10, after: [], own: false }, fn ? o : {}, { fn: fn || o }));
/* Results one case hands to another, and the files written once every case is done (see main) */
const SHARED = {};
const bridge = async (p, cmd, args) =>
  p.evaluate(
    async ([cmd, args]) => {
      const id = 'x' + Date.now() + Math.random();
      document.dispatchEvent(new CustomEvent('mc-cmd', { detail: JSON.stringify({ id, cmd, args }) }));
      let r;
      for (let k = 0; k < 240; k++) {
        await new Promise(z => setTimeout(z, 250));
        r = JSON.parse(sessionStorage.getItem('mc_res_' + id) || 'null');
        if (r && !r.running) break;
      }
      return r;
    },
    [cmd, args],
  );
/* Waits until the helper has started on the loaded page (it sets data-mc-helper as it runs; v, when given, must be the
   version there), instead of a fixed wait after a load: a wait that was long enough on a quiet machine, and a bridge
   command sent before the helper listened waits out its whole 60 s. Throws when it never starts. */
const helperUp = (p, v) =>
  p.waitForFunction(
    v => {
      const h = document.documentElement.dataset.mcHelper;
      return v ? h === v : !!h;
    },
    v || null,
    { timeout: 10000 },
  );
/* Waits until a condition holds on the page (10 s at most); the case's own assert follows and names what failed */
const waitFor = (p, fn, arg) => p.waitForFunction(fn, arg, { timeout: 10000 }).catch(() => null);
const pollResult = async p => {
  for (let k = 0; k < 240; k++) {
    await p.waitForTimeout(250);
    const r = await p.evaluate(() => sessionStorage.getItem('mc_result')).catch(() => null);
    if (r) return JSON.parse(r);
  }
  return null;
};
function checkCap(cap, base, mockFrom, n, label) {
  ok(
    cap.kind === 'mc-capture' && cap.count === n,
    label + ': kind mc-capture, ' + n + ' messages (got ' + cap.count + ')',
  );
  ok(
    cap.msgs.every((m, k) => m.i === base + 1 + k && m.m === 'mid.$mock' + (mockFrom + k)),
    label + ': numbering #' + (base + 1) + '.. and ids match mock ' + mockFrom + '..' + (mockFrom + n - 1),
  );
  const names = ['Ana', 'Ben', 'You', 'Cy', 'Dee'];
  const shown = i => (i === 108 ? 'Captain Cy' : names[i % 5]);
  const full = i =>
    i === 101 ? 'Ben Ortiz' : { Ana: 'Ana Alvarez', Ben: 'Ben Brooks', Cy: 'Cy Chen', Dee: 'Dee Diaz' }[names[i % 5]];
  ok(
    cap.msgs.every((m, k) => m.f === shown(mockFrom + k)),
    label + ': senders right, incl. "You" and a nickname',
  );
  ok(
    cap.msgs.every((m, k) => (m.f === 'You' ? m.fn === undefined : m.fn === full(mockFrom + k))),
    label + ': full names read from the avatars (fn), none on your own messages',
  );
  return cap;
}
/* Every context starts at 12:00 today, local time (time flows on from there): the mock's time-only labels (9:25-11:20 AM)
   mean "today", so they must be in the past, as they always are in Messenger. The captures stay dated today, which the
   page suite (tests/page.test.js) expects. */
const NOW = (d => new Date(d.getFullYear(), d.getMonth(), d.getDate(), 12, 0))(new Date());
const ymdOf = d =>
  d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
/* helper 'sandbox' (B68, #93): the helper runs as in Tampermonkey's sandbox with a @grant, where `window` is a proxy
   (an event's view refuses it), with methods bound to the real window as the sandbox does */
const SANDBOX =
  'const __w = new Proxy(window, { get: (t, k) => { const v = Reflect.get(t, k); return typeof v === "function" && !/^[A-Z]/.test(String(k)) ? v.bind(t) : v; }, set: (t, k, v) => Reflect.set(t, k, v) });';
/* SIM_HELPER_DELAY=ms (a diagnostic, off by default) starts the installed helper that long after the page loads, so a
   case that acts before waiting for the helper fails every time instead of on a busy machine */
const HELPER_DELAY = +process.env.SIM_HELPER_DELAY || 0;
const later = src => (HELPER_DELAY ? 'setTimeout(function(){' + src + '\n},' + HELPER_DELAY + ');' : src);
const newCtx = async (b, helper) => {
  const c = await b.newContext({ viewport: { width: 900, height: 800 } });
  await c.clock.install({ time: NOW });
  if (helper === 'sandbox')
    await c.addInitScript(
      'document.addEventListener("DOMContentLoaded",function(){' +
        SANDBOX +
        later('(function(window){' + HELPER + '\n})(__w);') +
        '});',
    );
  else if (helper)
    await c.addInitScript('document.addEventListener("DOMContentLoaded",function(){' + later(HELPER) + '\n});');
  return c;
};
/* A new context (helper installed unless helper is false) and page; capOf() reads the page's last capture */
const fresh = async (b, helper = true) => {
  const ctx = await newCtx(b, helper);
  const p = await ctx.newPage();
  const capOf = async () => JSON.parse((await p.evaluate(() => window.__capText)) || '{"msgs":[]}');
  return { ctx, p, capOf };
};
/* Load the mock with this localStorage (and sessionStorage), then reload so the page starts from it */
const seedStorage = async (p, local, session = {}) => {
  await p.goto(URL);
  await p.evaluate(
    ([l, s]) => {
      localStorage.clear();
      sessionStorage.clear();
      for (const [k, v] of Object.entries(l)) localStorage.setItem(k, v);
      for (const [k, v] of Object.entries(s)) sessionStorage.setItem(k, v);
    },
    [local, session],
  );
};
// ---------- A: helper installed (userscript manager emulated with an init script) ----------
sim('A1, A2: first run, incremental', { s: 42 }, async b => {
  const ctxA = await newCtx(b, true);
  const p = await ctxA.newPage();
  await p.goto(URL);
  await p.evaluate(() => {
    localStorage.clear();
    sessionStorage.clear();
    localStorage.setItem('mock_total', '120');
  });
  await p.reload();
  await helperUp(p, HV);
  ok(
    await p.evaluate(v => document.documentElement.dataset.mcHelper === v, HV),
    'A: helper running (data-mc-helper=' + HV + ')',
  );
  ok((await bridge(p, 'ping', {})).v === HV, 'A: bridge ping reports ' + HV);
  // date labels, with "now" pinned so the year boundary is tested whatever day this runs (B6)
  const DATES = [
    ['2026-11-06', '9:15 AM', '2026-11-06'],
    ['2026-11-06', 'Yesterday 9:15 AM', '2026-11-05'],
    ['2026-11-06', 'Monday 9:15 AM', '2026-11-02'],
    ['2026-11-06', 'Mon 9:15 AM', '2026-11-02'],
    ['2026-11-06', 'Thurs 9:15 AM', '2026-11-05'],
    ['2026-11-06', 'Friday 9:15 AM', '2026-10-30'],
    ['2026-11-06', 'November 3, 2026 9:15 AM', '2026-11-03'],
    ['2026-11-06', 'Nov 3, 2026 9:15 AM', '2026-11-03'],
    ['2026-11-06', 'Nov 3 9:15 AM', '2026-11-03'],
    ['2026-11-06', 'Sept 9, 2025 9:15 AM', '2025-09-09'],
    ['2026-11-06', 'Oct. 12, 2025 at 9:00 AM', '2025-10-12'],
    ['2027-01-04', 'December 28 9:15 AM', '2026-12-28'],
    ['2027-01-04', 'Dec 31 9:15 AM', '2026-12-31'],
    ['2027-01-04', 'Jan 3 9:15 AM', '2027-01-03'],
    ['2027-01-04', 'Sunday 9:15 AM', '2027-01-03'],
    ['2026-03-01', 'Feb 28 9:15 AM', '2026-02-28'],
    ['2026-03-01', 'Saturday 9:15 AM', '2026-02-28'],
    ['2026-11-06', 'Someday 9:15 AM', null],
    ['2026-11-06', '', null],
    ['2026-11-06', 'Mont 3 9:15 AM', null],
    ['2026-11-06', '17:52', '2026-11-06'],
    ['2026-11-06', 'Yesterday 17:52', '2026-11-05'],
    ['2026-11-06', '3 Nov 2026 17:52', '2026-11-03'],
    ['2026-11-06', '12 October 2025 09:05', '2025-10-12'],
    ['2027-01-04', '28 Dec 17:52', '2026-12-28'],
  ];
  const got = await p.evaluate(rows => rows.map(([now, l]) => window.__mcDate(l, new Date(now + 'T12:00:00'))), DATES);
  const bad = DATES.filter((r, k) => got[k] !== r[2]).map(
    (r, k) => r[1] + ' @' + r[0] + ' -> ' + got[DATES.indexOf(r)],
  );
  ok(
    !bad.length,
    'B6: ' +
      DATES.length +
      ' date labels parse as expected (incl. short names, New Year, unreadable -> null)' +
      (bad.length ? ' BAD ' + bad.join('; ') : ''),
  );
  let r = await bridge(p, 'full', { first: { count: 50 }, base: -1 });
  ok(
    r.stage === 'reloading' && r.scan.win === 50,
    'A1 first run: scan found 50, reloading (scan ' +
      JSON.stringify({
        win: r.scan.win,
        reps: r.scan.reps,
        qm: r.scan.qm,
        photoReplies: r.scan.photoReplies,
        perr: r.scan.perr,
      }) +
      ')',
  );
  await p.waitForLoadState('load');
  let res = await pollResult(p);
  ok(
    res && res.stage === 'captured' && res.verify.ok && res.verify.extra === 0,
    'A1: verify after reload ok, captured',
  );
  ok(
    res && Array.isArray(res.warn) && !res.warn.length && res.scan.top === false && res.scan.scroller === 'message',
    'A1: the normal mock gives no warnings (mc_result.warn ' +
      JSON.stringify(res && res.warn) +
      '), top false, scroller "message"',
  );
  const cap1 = checkCap(JSON.parse(await p.evaluate(() => window.__capText)), -1, 70, 50, 'A1');
  const byM = Object.fromEntries(cap1.msgs.map(m => [m.m, m]));
  const rep = [77, 84, 91, 98, 105, 112, 119].every(i => {
    const m = byM['mid.$mock' + i];
    return m && m.pi === i - 3 - 70 && m.pq === 1;
  });
  ok(rep, 'A1: 7 text replies matched to the right parent by quote');
  const r70 = byM['mid.$mock70'];
  ok(
    r70.pmid === 'mid.$mock67' && !('pi' in r70),
    'A1: reply to a message before the window kept as Messenger id (pmid)',
  );
  const pr = byM['mid.$mock103'];
  ok(pr.pi === 30 && !pr.pq, 'A1: photo reply resolved by clicking "Go to replied message" -> #30');
  ok(
    byM['mid.$mock100'].p === '9100100' && cap1.photos.length === 1 && cap1.photos[0].i === 30,
    'A1: photo message + photo bytes captured',
  );
  // incremental: 5 new, plus 2 more arrive between scan and verify
  await p.goto(URL);
  await helperUp(p);
  await p.evaluate(() => {
    sessionStorage.removeItem('mc_result');
    window.addMsgs(5);
  });
  const stops = cap1.msgs
    .slice(-3)
    .map(m => m.m)
    .reverse();
  r = await bridge(p, 'full', { stops, base: 49 });
  ok(r.stage === 'reloading' && r.scan.win === 5, 'A2 incremental: scan found 5 new');
  await p.evaluate(() => localStorage.setItem('mock_total', String(+localStorage.getItem('mock_total') + 2)));
  await p.waitForLoadState('load');
  res = await pollResult(p);
  ok(
    res && res.stage === 'captured' && res.verify.extra === 2,
    'A2: 2 messages arrived mid-run: verify extra=2 accepted (prefix identical)',
  );
  const cap2 = checkCap(JSON.parse(await p.evaluate(() => window.__capText)), 49, 120, 5, 'A2');
  SHARED.cap1 = cap1;
  SHARED.cap2 = cap2;
  /* A3 goes on from this tab's storage (A2's captured result, 127 messages) */
  SHARED.afterA2 = await p.evaluate(() => [Object.assign({}, localStorage), Object.assign({}, sessionStorage)]);
  await ctxA.close();
});
/* The mock as A2 leaves it: 127 messages */
const MOCK127 = { mock_total: '127' };
sim('A: jump link, selfcheck', { s: 14 }, async b => {
  const { ctx, p } = await fresh(b);
  await seedStorage(p, MOCK127);
  // jump
  await p.goto('about:blank');
  await p.goto(URL + '#mcjump=' + encodeURIComponent('mid.$mock80') + '&noreply');
  let jumped = false;
  for (let k = 0; k < 20 && !jumped; k++) {
    await p.waitForTimeout(500);
    jumped = await p.evaluate(() => {
      const e = document.querySelector('[data-message-id="mid.$mock80"]');
      return !!e && e.style.outline.includes('3px');
    });
  }
  ok(jumped, 'A: jump link scrolled back and highlighted #mock80');
  // selfcheck: every hook the reader relies on is present on the mock; then break them one at a time
  await p.goto(URL);
  await helperUp(p);
  let sck = await bridge(p, 'selfcheck', {});
  ok(
    sck && sck.ok && !sck.missing.length && !sck.warn.length && sck.counts.messages > 10 && sck.counts.named > 0,
    'A: selfcheck passes on the mock (' + JSON.stringify(sck && sck.counts) + ')',
  );
  const broken = async (label, mutate, want) => {
    await p.goto(URL);
    await helperUp(p);
    await p.evaluate(mutate);
    const r = await bridge(p, 'selfcheck', {});
    ok(
      r && !r.ok === !want.warn && (want.warn ? r.warn : r.missing).some(x => x.includes(want.has)),
      'A: selfcheck names ' + label + ' (' + JSON.stringify(r && (want.warn ? r.warn : r.missing)) + ')',
    );
  };
  await broken(
    'changed message labels',
    () => document.querySelectorAll('[data-message-id]').forEach(e => e.setAttribute('aria-label', 'Message')),
    { has: 'message labels' },
  );
  await broken(
    'missing reply links',
    () => document.querySelectorAll('[aria-label="Go to replied message"]').forEach(e => e.remove()),
    { has: 'Go to replied message' },
  );
  await broken(
    'missing avatars (a warning)',
    () => document.querySelectorAll('[data-message-id] img[alt]').forEach(e => e.remove()),
    { has: 'sender avatars', warn: true },
  );
  await broken('a missing chat log', () => document.querySelector('[role="log"]').setAttribute('role', 'region'), {
    has: 'chat log',
  });
  await ctx.close();
});
sim('A: people scan', { s: 40 }, async b => {
  const { ctx, p } = await fresh(b);
  await seedStorage(p, MOCK127);
  // people: read-only scroll back reading avatars (the one-time name backfill)
  await p.goto(URL);
  await helperUp(p);
  const pp = await bridge(p, 'people', { count: 1000 });
  const pairs = new Set(((pp && pp.people) || []).map(([s, f]) => s + '=' + f));
  ok(
    pp &&
      !pp.err &&
      pp.top &&
      pp.seen > 100 &&
      ['Ana=Ana Alvarez', 'Ben=Ben Brooks', 'Ben=Ben Ortiz', 'Cy=Cy Chen', 'Captain Cy=Cy Chen', 'Dee=Dee Diaz'].every(
        x => pairs.has(x),
      ) &&
      ![...pairs].some(x => x.startsWith('You=')),
    'A: people scans back to the top and maps shown names to full names (' + [...pairs].join(', ') + ')',
  );
  await ctx.close();
});
sim('A: an emoji is not a name', { s: 40 }, async b => {
  const { ctx, p } = await fresh(b);
  // B60: an emoji-only message draws its emoji as an avatar-sized image at the left edge; its alt is no full name
  await mode(p, { emojiav: '1' }, 120);
  const pp = await bridge(p, 'people', { count: 1000 });
  const pairs = ((pp && pp.people) || []).map(([s, f]) => s + '=' + f);
  ok(
    pp && !pp.err && pairs.length > 0 && !pairs.some(x => !/\p{L}/u.test(x.split('=')[1])),
    'A: people never takes an emoji for a full name (' + pairs.join(', ') + ')',
  );
  await ctx.close();
});
/* F1 review 6: the chat is the thread id in the address, so a reload that only changes the path (/t/<id> to
   /e2ee/t/<id>, or a query) is still the same chat; another id isn't */
sim('HP1: the chat check compares thread ids', { s: 12 }, async b => {
  const { ctx, p } = await fresh(b);
  const base = URL.replace(/messenger\.html$/, '');
  const resume = async (pipeAt, thread, to) => {
    await p.goto(base + pipeAt);
    await p.evaluate(
      x => {
        sessionStorage.removeItem('mc_result');
        sessionStorage.setItem('mc_pipe', JSON.stringify(x));
      },
      { base: 56, run: 'runT', scan: { win: 1, warn: [] }, t0: Date.now(), at: '/mock/' + pipeAt, thread },
    );
    await p.goto(base + to);
    return pollResult(p);
  };
  let res = await resume('t/111', '111', 'e2ee/t/111');
  ok(
    res && res.stage !== 'wrong-thread' && res.thread === '111',
    'HP1: /t/111 reloaded as /e2ee/t/111 is the same chat (' + (res && res.stage) + ')',
  );
  res = await resume('t/111', '111', 't/222');
  const left = await p.evaluate(() => [sessionStorage.getItem('mc_pipe'), sessionStorage.getItem('__mcsave')]);
  ok(
    res &&
      res.stage === 'wrong-thread' &&
      res.err === 'wrong-thread' &&
      res.thread === '222' &&
      !res.verify &&
      !res.capture &&
      left.every(x => x === null),
    'HP1: thread 111 resumed on thread 222 is refused: no verify or capture, the scan state cleared (' +
      (res && res.stage) +
      ')',
  );
  await ctx.close();
});
/* v1.35.1: Claude injects the current helper when the installed one is too old (an added chat takes only captures
   that name it). An older copy already on the page gives way to the injected one; an equal or newer one keeps it. */
const OLD_HELPER = `(function () {
  if (window.__mcHelper || document.documentElement.hasAttribute('data-mc-helper')) return;
  window.__mcHelper = '2.1';
  document.documentElement.setAttribute('data-mc-helper', '2.1');
  document.addEventListener('mc-cmd', async function (e) {
    const d = JSON.parse(e.detail);
    window.__oldHeard = (window.__oldHeard || 0) + 1;
    sessionStorage.setItem('mc_res_' + d.id, JSON.stringify({ running: true }));
    await new Promise(r => setTimeout(r, 300));
    sessionStorage.setItem('mc_res_' + d.id, JSON.stringify({ v: '2.1' }));
  });
})();`;
/* counts what a copy registers while it's injected, and every bridge answer written */
const countRegs = p =>
  p.evaluate(() => {
    window.__regs = [];
    window.__resWrites = 0;
    const add = EventTarget.prototype.addEventListener;
    EventTarget.prototype.addEventListener = function (t, ...a) {
      if (t === 'mc-cmd' || t === 'hashchange') window.__regs.push(t);
      return add.call(this, t, ...a);
    };
    const si = window.setInterval;
    window.setInterval = function (...a) {
      window.__regs.push('interval');
      return si.apply(this, a);
    };
    const set = Storage.prototype.setItem;
    Storage.prototype.setItem = function (k, v) {
      if (/^mc_res_/.test(k)) window.__resWrites++;
      return set.call(this, k, v);
    };
  });
sim('HP2: an injected helper takes over from an older one', { s: 12 }, async b => {
  // a 2.1-style copy installed, the current file injected: the current one answers, the old one never runs
  let ctx = await b.newContext({ viewport: { width: 900, height: 800 } });
  await ctx.clock.install({ time: NOW });
  await ctx.addInitScript('document.addEventListener("DOMContentLoaded",function(){' + OLD_HELPER + '\n});');
  let p = await ctx.newPage();
  await p.goto(URL);
  await helperUp(p, '2.1');
  ok((await p.evaluate(() => document.documentElement.dataset.mcHelper)) === '2.1', 'HP2: the old helper is running');
  await p.evaluate(HELPER);
  let r = await bridge(p, 'ping', {});
  await p.waitForTimeout(700);
  const after = await p.evaluate(() => [
    document.documentElement.dataset.mcHelper,
    window.__mcHelper,
    window.__oldHeard || 0,
    Object.keys(sessionStorage)
      .filter(k => /^mc_res_/.test(k))
      .map(k => JSON.parse(sessionStorage.getItem(k)).v),
  ]);
  ok(
    r && r.v === HV && after[0] === HV && after[1] === HV && after[2] === 0 && after[3].join() === HV,
    'HP2: injected ' + HV + ' over 2.1 answers the bridge alone (' + JSON.stringify([r, after]) + ')',
  );
  r = await bridge(p, 'selfcheck', {});
  ok(r && r.ok === true, 'HP2: the injected copy runs commands (selfcheck ok: ' + (r && r.ok) + ')');
  await ctx.close();
  // the current file installed and injected again: nothing registers twice, one answer per command
  ({ ctx, p } = await fresh(b));
  await p.goto(URL);
  await helperUp(p);
  await countRegs(p);
  await p.evaluate(HELPER);
  r = await bridge(p, 'ping', {});
  await p.waitForTimeout(300);
  let st = await p.evaluate(() => [window.__regs, window.__resWrites, document.documentElement.dataset.mcHelper]);
  ok(
    r && r.v === HV && st[0].length === 0 && st[1] === 2 && st[2] === HV,
    'HP2: ' + HV + ' injected over ' + HV + ' installs nothing (' + JSON.stringify([r, st]) + ')',
  );
  // a newer copy injected over this one (as this one is over 2.1): the newer answers, this one gives way
  const NEXT = HELPER.replace(/@version\s+\S+/, '@version ' + HV1)
    .split("'" + HV + "'")
    .join("'" + HV1 + "'");
  await p.evaluate(NEXT);
  r = await bridge(p, 'ping', {});
  await p.waitForTimeout(300);
  st = await p.evaluate(() => [window.__resWrites, document.documentElement.dataset.mcHelper]);
  ok(
    r && r.v === HV1 && st[0] === 4 && st[1] === HV1,
    'HP2: a newer copy injected over ' + HV + ' answers alone (' + JSON.stringify([r, st]) + ')',
  );
  await ctx.close();
  // PR #61 review 4: data-mc-helper removed or rewritten (not to a newer version) doesn't silence this copy
  ({ ctx, p } = await fresh(b));
  await p.goto(URL);
  await helperUp(p);
  const pings = [];
  for (const v of [null, 'x', '1.0']) {
    await p.evaluate(v => {
      if (v === null) document.documentElement.removeAttribute('data-mc-helper');
      else document.documentElement.setAttribute('data-mc-helper', v);
    }, v);
    pings.push(((await bridge(p, 'ping', {})) || {}).v);
  }
  ok(
    pings.every(v => v === HV),
    'HP2: with data-mc-helper removed, garbled or older, ' + HV + ' still answers (' + JSON.stringify(pings) + ')',
  );
  await ctx.close();
  // PR #61 review 3: a jump marked on <html> by another copy (another JS world) isn't started twice, and post waits
  ({ ctx, p } = await fresh(b));
  await p.goto(URL);
  await helperUp(p);
  await p.evaluate(() => {
    window.__mcJumpRes = undefined;
    document.documentElement.setAttribute('data-mc-jumping', 'mid.$mock110 ' + Date.now());
    location.hash = 'mcjump=' + encodeURIComponent('mid.$mock110') + '&noreply';
  });
  await p.waitForTimeout(1500);
  const jr = await p.evaluate(() => [window.__mcJumpRes === undefined, window.__mcJumping || null]);
  const pr = await bridge(p, 'post', { mid: 'mid.$mock111', to: 'Ben', text: 'Hi', snip: 'x', helperPost: true });
  ok(
    jr[0] && jr[1] === null && pr && pr.err === 'jump-running',
    'HP2: a jump marked by another copy is not started again, and post refuses (' + JSON.stringify([jr, pr]) + ')',
  );
  await p.evaluate(() => {
    document.documentElement.removeAttribute('data-mc-jumping');
    history.replaceState(null, '', location.pathname);
    location.hash = 'mcjump=' + encodeURIComponent('mid.$mock110') + '&noreply';
  });
  const marked = await p.evaluate(async () => {
    for (let k = 0; k < 20; k++) {
      const v = document.documentElement.getAttribute('data-mc-jumping');
      if (v) return v.split(' ')[0];
      await new Promise(r => setTimeout(r, 100));
    }
    return null;
  });
  ok(marked === 'mid.$mock110', 'HP2: a jump this copy starts is marked on <html> (' + marked + ')');
  await ctx.close();
  // a newer copy already there: injecting this one changes nothing
  ({ ctx, p } = await fresh(b, false));
  await p.goto(URL);
  await waitFor(p, () => !!document.querySelector('[data-message-id]'));
  await p.evaluate(v => document.documentElement.setAttribute('data-mc-helper', v), HV1);
  await countRegs(p);
  await p.evaluate(HELPER);
  st = await p.evaluate(() => [window.__regs, document.documentElement.dataset.mcHelper, window.__mcHelper || null]);
  ok(
    st[0].length === 0 && st[1] === HV1 && st[2] === null,
    'HP2: ' + HV + ' injected under a newer copy stays out (' + JSON.stringify(st) + ')',
  );
  await ctx.close();
});
sim('A3, A5: stale result, message deleted mid-run', { s: 20, after: ['A1, A2: first run, incremental'] }, async b => {
  const { ctx, p } = await fresh(b);
  await seedStorage(p, ...SHARED.afterA2);
  let r, res;
  // stale result guard: a new full() clears the old mc_result and tags the new one with its run id
  await p.goto(URL);
  await helperUp(p);
  const stale = await p.evaluate(() => JSON.parse(sessionStorage.getItem('mc_result') || 'null'));
  r = await bridge(p, 'full', { stops: ['mid.$mock126', 'mid.$mock125', 'mid.$mock124'], base: 56, run: 'runZ' });
  ok(
    stale && stale.stage === 'captured' && r.stage === 'scan' && r.win === 0 && !r.err,
    'A3: old captured result present; full() with nothing new reports stage scan, win 0 (nothing new), not the old capture',
  );
  const after = await p.evaluate(() => JSON.parse(sessionStorage.getItem('mc_result') || 'null'));
  ok(
    after && after.run === 'runZ' && after.stage === 'scan',
    'A3: mc_result now belongs to runZ (' + (after && after.stage) + ')',
  );
  // window changes between scan and verify (a message deleted mid-run): the two passes disagree, nothing is captured
  await p.evaluate(() => window.addMsgs(3));
  r = await bridge(p, 'full', { stops: ['mid.$mock126', 'mid.$mock125', 'mid.$mock124'], base: 56, run: 'runD' });
  ok(r.stage === 'reloading' && r.scan.win === 3, 'A5: scan found 3 new');
  await p.evaluate(() => localStorage.setItem('mock_skip', '[128]'));
  await p.waitForLoadState('load');
  res = await pollResult(p);
  ok(
    res &&
      res.run === 'runD' &&
      res.stage === 'verify-failed' &&
      !res.capture &&
      res.verify &&
      !res.verify.prefixSame &&
      res.verify.mode === 'slow',
    'A5: message gone after the scan: verify-failed after the slow retry, no capture (' + (res && res.stage) + ')',
  );
  await ctx.close();
});
sim('A4: short chat', { s: 70 }, async b => {
  const { ctx, p } = await fresh(b);
  let r, res;
  // short chat: 30 messages total, first run asks for 50 -> all 30, none dropped; old label forms parse
  await p.goto(URL);
  await p.evaluate(() => {
    localStorage.clear();
    sessionStorage.clear();
    localStorage.setItem('mock_total', '30');
  });
  await p.goto('about:blank');
  await p.goto(URL);
  await helperUp(p);
  r = await bridge(p, 'full', { first: { count: 50 }, base: -1, run: 'runS' });
  ok(
    r.stage === 'reloading' && r.scan.win === 30 && r.scan.top === true,
    'A4 short chat: scan took all 30 (anchor = top of chat, top:true)',
  );
  await p.waitForLoadState('load');
  res = await pollResult(p);
  ok(res && res.stage === 'captured' && res.run === 'runS', 'A4: verify to the top ok, captured');
  const cap4 = checkCap(JSON.parse(await p.evaluate(() => window.__capText)), -1, 0, 30, 'A4');
  const m0 = cap4.msgs[0],
    m12 = cap4.msgs[12],
    m22 = cap4.msgs[22],
    m27 = cap4.msgs[27];
  ok(
    m0.d === '2025-10-12' && m0.t === 'Sun 9:00 AM',
    'A4: full-date label -> d=2025-10-12, t="Sun 9:00 AM" (got ' + m0.d + ' / ' + m0.t + ')',
  );
  const now = NOW,
    dec28 = new Date(now.getFullYear(), 11, 28),
    yr = (dec28 - now > 864e5 ? now.getFullYear() - 1 : now.getFullYear()) + '-12-28';
  ok(
    cap4.msgs[5].d === '2025-10-13' && cap4.msgs[6].d === '2025-10-13',
    'A4: short-month label "Oct 13, 2025" -> 2025-10-13',
  );
  ok(cap4.msgs[8].d === yr, 'A4: year-less "December 28" -> ' + yr + ' (got ' + cap4.msgs[8].d + ')');
  ok(
    cap4.msgs[9].d === cap4.msgs[8].d && /DATES-GUESSED 9$/.test(res.capture),
    'A4: unreadable label borrows the previous date and is reported (' + res.capture.split(' you ')[1] + ')',
  );
  ok(cap4.msgs[15].d === cap4.msgs[12].d && /^Thu /.test(cap4.msgs[15].t), 'A4: short weekday "Thu" = "Thursday"');
  const f26 = cap4.msgs[26],
    f29 = cap4.msgs[29];
  ok(
    f26.f === 'Ben' && f26.b === 'Mike replied to my email yesterday' && !f26.r,
    'A4: follow-on text "Mike replied to…" stays Ben\'s message, not a fake reply (' +
      JSON.stringify([f26.f, f26.b, f26.r]) +
      ')',
  );
  ok(
    cap4.msgs[27].f === 'You' && cap4.msgs[27].b === 'who deleted a message lol?',
    'A4: a message that says "deleted a message" keeps its text (B24) (' + cap4.msgs[27].b + ')',
  );
  ok(
    cap4.msgs[24].f === 'Dee' && cap4.msgs[24].b === '(deleted a message)',
    'A4: Messenger\'s "Dee unsent a message" line is recorded as deleted (' +
      JSON.stringify([cap4.msgs[24].f, cap4.msgs[24].b]) +
      ')',
  );
  ok(
    f29.f === 'Dee' && f29.b === 'You sent the wrong link btw',
    'A4: follow-on text "You sent…" stays Dee\'s message, not yours (' + JSON.stringify([f29.f, f29.b]) + ')',
  );
  ok(/^Thu \d/.test(m12.t) && /^\d{4}-\d\d-\d\d$/.test(m12.d), 'A4: weekday label -> ' + m12.t + ' ' + m12.d);
  ok(
    /^\w{3} \d/.test(m22.t) && m22.d !== m27.d,
    'A4: "Yesterday" label -> ' + m22.t + ' ' + m22.d + ' (today ' + m27.d + ')',
  );
  fs.writeFileSync(D + 'tests/out/sim_cap4.json', JSON.stringify(cap4));
  await ctx.close();
});
// ---------- B: no helper; Claude injects the file on each step ----------
sim('B: helper injected', async b => {
  let r;
  const ctxB = await newCtx(b, false);
  const q = await ctxB.newPage();
  await q.goto(URL);
  await q.evaluate(() => {
    localStorage.clear();
    sessionStorage.clear();
    localStorage.setItem('mock_total', '127');
  });
  await q.reload();
  await q.waitForTimeout(600);
  ok(await q.evaluate(() => !document.documentElement.dataset.mcHelper), 'B: no helper present');
  await q.evaluate(HELPER);
  const stopsB = ['mid.$mock124', 'mid.$mock123', 'mid.$mock122'];
  r = await bridge(q, 'scan', { stops: stopsB });
  ok(r && r.win === 2 && !r.err, 'B: injected scan found the 2 newer messages');
  await q.reload();
  await q.waitForTimeout(800);
  ok(
    await q.evaluate(() => !document.documentElement.dataset.mcHelper),
    'B: injected code gone after reload (as expected)',
  );
  await q.evaluate(HELPER);
  const v = await bridge(q, 'verify', {});
  ok(v.ok && v.gap === 0 && v.prefixSame, 'B: re-injected verify ok');
  const c = await bridge(q, 'capture', { base: 54 });
  ok(/^count 2 /.test(c), 'B: capture ' + c);
  const cap3 = checkCap(JSON.parse(await q.evaluate(() => window.__capText)), 54, 125, 2, 'B');
  SHARED.cap3 = cap3; /* main writes tests/out/sim_caps.json [cap1, cap2, cap3] */
  await ctxB.close();
});
/* B138 (#269, #274): a run injects the shipped helper over an older installed one (catchup.py helper-check says when). The
   installed copy here is the real 5.2 file of v1.80.0, the one a Chrome that never updated kept running: the injected
   copy must take over the bridge, answer every command alone (one answer each) and run a scan, and the steps run as
   references/helper.md › Injecting has them (a reload brings the installed 5.2 back, so each step injects again). */
sim('B138: the shipped helper injected over the real 5.2 installed', { s: 15 }, async b => {
  let old;
  try {
    old = require('child_process').execFileSync(
      'git',
      ['show', 'v1.80.0:plugin/skills/refresh/assets/helper.user.js'],
      { cwd: D, encoding: 'utf8', maxBuffer: 1 << 26 },
    );
  } catch (e) {
    old = '';
  }
  ok(/@version\s+5\.2\b/.test(old), 'B138: the 5.2 file of v1.80.0 is readable (git tag v1.80.0; CI fetches the tags)');
  if (!old) return;
  const ctx = await b.newContext({ viewport: { width: 900, height: 800 } });
  await ctx.clock.install({ time: NOW });
  await ctx.addInitScript('document.addEventListener("DOMContentLoaded",function(){' + old + '\n});');
  const p = await ctx.newPage();
  await p.goto(URL);
  await p.evaluate(() => {
    localStorage.clear();
    sessionStorage.clear();
    localStorage.setItem('mock_total', '127');
  });
  await p.reload();
  await p.waitForFunction(() => document.documentElement.dataset.mcHelper === '5.2', null, { timeout: 10000 });
  const installed = await p.evaluate(() => document.documentElement.dataset.mcHelper);
  ok(installed === '5.2', 'B138: the installed copy reports 5.2');
  /* the run's decision: catchup.py helper-check says inject (and the report line), a same-version helper is used */
  const hcheck = v =>
    JSON.parse(
      require('child_process').execFileSync(
        'python3',
        [D + 'plugin/skills/refresh/scripts/catchup.py', 'helper-check', v],
        { cwd: D, encoding: 'utf8' },
      ),
    );
  let hc = hcheck(installed);
  ok(
    hc.action === 'inject' && hc.line === 'injected helper ' + HV + ' over installed 5.2',
    'B138: helper-check 5.2 says inject, with the report line (' + JSON.stringify(hc) + ')',
  );
  const same = hcheck(HV);
  ok(
    same.action === 'use' && !('line' in same),
    'B138: helper-check ' + HV + ' says use, no line (' + JSON.stringify(same) + ')',
  );
  await countRegs(p);
  if (hc.action === 'inject') await p.evaluate(HELPER);
  let r = await bridge(p, 'ping', {});
  await p.waitForTimeout(300);
  let st = await p.evaluate(() => [window.__resWrites, document.documentElement.dataset.mcHelper]);
  ok(
    r && r.v === HV && st[0] === 2 && st[1] === HV,
    'B138: ' + HV + ' injected over 5.2 answers ping alone, one answer (' + JSON.stringify([r, st]) + ')',
  );
  r = await bridge(p, 'selfcheck', {});
  await p.waitForTimeout(300);
  st = await p.evaluate(() => window.__resWrites);
  ok(r && r.ok === true && st === 4, 'B138: selfcheck answers once, ok (' + JSON.stringify([r && r.ok, st]) + ')');
  r = await bridge(p, 'scan', { stops: ['mid.$mock124', 'mid.$mock123', 'mid.$mock122'] });
  ok(
    r && r.win === 2 && !r.err,
    'B138: the injected scan over 5.2 found the 2 newer messages (' + JSON.stringify(r) + ')',
  );
  await p.reload();
  await p.waitForFunction(() => document.documentElement.dataset.mcHelper === '5.2', null, { timeout: 10000 });
  ok(
    (await p.evaluate(() => document.documentElement.dataset.mcHelper)) === '5.2',
    'B138: after a reload the installed 5.2 is back (each injected step injects again)',
  );
  hc = hcheck('5.2');
  if (hc.action === 'inject') await p.evaluate(HELPER);
  const v = await bridge(p, 'verify', {});
  ok(v && v.ok && v.gap === 0 && v.prefixSame, 'B138: verify through the re-injected copy is ok');
  const c = await bridge(p, 'capture', { base: 54 });
  ok(/^count 2 /.test(c), 'B138: capture ' + c);
  await ctx.close();
});
// ---------- D: photo replies whose parents are far up the chat (not loaded; Messenger takes seconds to bring them) ----------
sim('D: far-up photo-reply parents', { s: 30 }, async b => {
  const ctxD = await newCtx(b, true);
  const dp = await ctxD.newPage();
  await dp.goto(URL);
  await dp.evaluate(() => {
    localStorage.setItem('mock_total', '140');
    localStorage.removeItem('mock_skip');
  });
  await dp.goto(URL);
  await helperUp(dp);
  const t0 = Date.now();
  const ds = await bridge(dp, 'scan', { stops: ['mid.$mock127', 'mid.$mock126', 'mid.$mock125'] });
  const saved = await dp.evaluate(() => JSON.parse(sessionStorage.getItem('__mcsave') || 'null'));
  const par = id => ((saved && saved.parents[id]) || {}).p || ((saved && saved.parents[id]) || {}).err;
  ok(
    ds &&
      !ds.err &&
      ds.win === 12 &&
      ds.photoReplies === 2 &&
      ds.perr === 0 &&
      par('mid.$mock130') === 'mid.$mock20' &&
      par('mid.$mock136') === 'mid.$mock23',
    'D: both far-up photo-reply parents found by clicking (#130 -> ' +
      par('mid.$mock130') +
      ', #136 -> ' +
      par('mid.$mock136') +
      '; ' +
      Math.round((Date.now() - t0) / 1000) +
      ' s)',
  );
  // a parent slower than the 10 s wait: its late focus lands while the next reply is clicked; never a wrong link
  await dp.evaluate(() => localStorage.setItem('mock_parent_delay', '12000'));
  await dp.goto(URL);
  await helperUp(dp);
  const ds2 = await bridge(dp, 'scan', { stops: ['mid.$mock127', 'mid.$mock126', 'mid.$mock125'] });
  const saved2 = await dp.evaluate(() => JSON.parse(sessionStorage.getItem('__mcsave') || 'null'));
  const p2 = id => (saved2 && saved2.parents[id]) || {};
  ok(
    ds2 &&
      !ds2.err &&
      !p2('mid.$mock130').p &&
      !p2('mid.$mock136').p &&
      p2('mid.$mock130').err &&
      p2('mid.$mock136').err === 'nofocus',
    'D: a parent that loads too late is an error to check, never a wrong link (' +
      JSON.stringify([p2('mid.$mock130'), p2('mid.$mock136')]) +
      ')',
  );
  await dp.evaluate(() => localStorage.removeItem('mock_parent_delay'));
  await ctxD.close();
});
/* #146: a photo backfill's window starts with messages the page already stores (old): the scan clicks no photo reply
   among them, and the clicks it does make stop at repMax (or repMs), so a long window can't run for half an hour */
sim('#146: backfill scan skips stored messages, caps photo-reply clicks', { s: 40 }, async b => {
  const { ctx, p } = await fresh(b);
  await p.goto(URL);
  await p.evaluate(() => {
    localStorage.setItem('mock_total', '140');
    localStorage.removeItem('mock_skip');
  });
  const STOPS = ['mid.$mock127', 'mid.$mock126', 'mid.$mock125'];
  const scan = async args => {
    await p.goto(URL);
    await helperUp(p);
    const r = await bridge(p, 'scan', Object.assign({ stops: STOPS, base: 127 }, args));
    const saved = await p.evaluate(() => JSON.parse(sessionStorage.getItem('__mcsave') || 'null'));
    return [r, id => (saved && saved.parents['mid.$mock' + id]) || null];
  };
  // #128-#132 stored (old 5): the photo reply #130 among them isn't clicked; #136 is
  let [r, par] = await scan({ old: 5 });
  ok(
    r &&
      !r.err &&
      r.win === 12 &&
      r.photoReplies === 1 &&
      JSON.stringify(r.clicks) === '{"want":1,"n":1,"cap":false}' &&
      !par(130) &&
      (par(136) || {}).p === 'mid.$mock23',
    '#146: old 5: no click for the stored photo reply #130, #136 still found (' +
      JSON.stringify([r && r.win, r && r.clicks, par(130), par(136)]) +
      ')',
  );
  // no old: both are photo replies, but repMax 1 clicks only the newest (#136); #130 keeps no parent
  [r, par] = await scan({ repMax: 1 });
  ok(
    r &&
      !r.err &&
      JSON.stringify(r.clicks) === '{"want":2,"n":1,"cap":true}' &&
      (par(136) || {}).p === 'mid.$mock23' &&
      !par(130),
    '#146: repMax 1: one click, then cap; the rest keep no parent (' +
      JSON.stringify([r && r.clicks, par(130), par(136)]) +
      ')',
  );
  await ctx.close();
});
// ---------- C: the page's jump bookmarklet, run as a browser runs a javascript: URL (no helper) ----------
sim('C: jump bookmarklet', async b => {
  const PAGE = fs.readFileSync(D + 'plugin/skills/refresh/assets/page.html', 'utf8');
  const bm = PAGE.match(/<textarea id="jump-bm"[^>]*>([^<]*)<\/textarea>/)[1]
    .replace(/&quot;/g, '"')
    .replace(/&#x27;/g, "'")
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&amp;/g, '&');
  const ctxC = await newCtx(b, false);
  const w = await ctxC.newPage();
  await w.goto(URL + '#mcjump=' + encodeURIComponent('mid.$mock80') + '&noreply');
  await w.waitForTimeout(600);
  ok(bm.startsWith('javascript:'), 'C: the page carries a javascript: bookmarklet');
  await w.evaluate(decodeURIComponent(bm.slice('javascript:'.length)));
  let bmJumped = false;
  for (let k = 0; k < 30 && !bmJumped; k++) {
    await w.waitForTimeout(500);
    bmJumped = await w.evaluate(() => {
      const e = document.querySelector('[data-message-id="mid.$mock80"]');
      return !!e && e.style.outline.includes('3px');
    });
  }
  ok(bmJumped, 'C: the bookmarklet scrolled back and highlighted #mock80');
  await ctxC.close();
});

/* ---------- G: photos (R2): the next run's backfill scan, and messages with several photos ----------
   A photo the page couldn't store is "owed" (meta/chat.photosOwed); the next refresh scans from just before it
   (references/photos.md › Backfill: STOPS = the three messages before it, BASE = the one before it). Writes
   tests/out/sim_cap_photos.json {first, backfill, multi} for the page suite (P18). */
sim('G: photo backfill scan', { s: 45 }, async b => {
  const c = await newCtx(b, true);
  const p = await c.newPage();
  await mode(p, {}, 120);
  let r = await bridge(p, 'full', { first: { count: 50 }, base: -1, run: 'g1' });
  await p.waitForLoadState('load');
  let res = await pollResult(p);
  const first = JSON.parse(await p.evaluate(() => window.__capText));
  ok(
    res && res.stage === 'captured' && first.count === 50 && first.photos.length === 1 && first.photos[0].i === 30,
    'G: first run of 50 with a photo on #30 (' + (res && res.capture) + ')',
  );
  /* B63: photo base64 goes in lines of 76 (a run inside plain base64 can trip a paste filter); the lines join back to
     the same bytes */
  const lines = first.photos[0].b64.split('\n');
  ok(
    lines.length > 1 &&
      lines.slice(0, -1).every(l => l.length === 76) &&
      lines[lines.length - 1].length <= 76 &&
      /^[A-Za-z0-9+/=]+$/.test(lines.join('')),
    'B63: photo base64 broken into lines of 76 (' + lines.length + ' lines)',
  );
  const stops = first.msgs
    .slice(27, 30)
    .map(m => m.m)
    .reverse();
  await p.goto(URL);
  await helperUp(p);
  await p.evaluate(() => {
    sessionStorage.removeItem('mc_result');
    window.addMsgs(5);
  });
  r = await bridge(p, 'full', { stops, base: 29, run: 'g2' });
  ok(
    r && r.stage === 'reloading' && r.scan.win === 25,
    'G: backfill scan with STOPS = #29, #28, #27 and BASE 29: a window from #30, 25 messages (win ' +
      (r && r.scan && r.scan.win) +
      ')',
  );
  await p.waitForLoadState('load');
  res = await pollResult(p);
  const backfill = JSON.parse(await p.evaluate(() => window.__capText));
  ok(
    res &&
      res.stage === 'captured' &&
      res.verify.ok &&
      backfill.msgs[0].i === 30 &&
      backfill.msgs.slice(0, 20).every((m, k) => m.m === first.msgs[30 + k].m && m.i === 30 + k) &&
      backfill.msgs[24].i === 54 &&
      backfill.photos.length === 1 &&
      backfill.photos[0].i === 30,
    'G: backfill capture #30-#54: its ids line up with the stored ones, the owed photo #30 is in it, verify ok',
  );
  SHARED.first = first;
  SHARED.backfill = backfill;
  await c.close();
});
sim('G: several photos per message', { s: 32 }, async b => {
  const { ctx, p } = await fresh(b);
  let r, res;
  // mock_photos=4: every 4th message carries 1-3 photos (a caption too)
  await mode(p, { photos: '4' }, 120);
  r = await bridge(p, 'full', { first: { count: 30 }, base: -1, run: 'g3' });
  await p.waitForLoadState('load');
  res = await pollResult(p);
  const multi = JSON.parse(await p.evaluate(() => window.__capText));
  const want = [];
  for (let k = 0; k < 30; k++) {
    const mi = 90 + k;
    const n = mi === 100 ? 1 : mi % 4 === 0 ? 1 + ((mi / 4) % 3) : 0;
    for (let j = 0; j < n; j++) want.push(k + '.' + j);
  }
  ok(
    res &&
      res.stage === 'captured' &&
      multi.photos.map(ph => ph.i + '.' + ph.k).join() === want.join() &&
      new RegExp(' photos ' + want.length + ' ').test(res.capture),
    'G: messages with several photos: ' +
      want.length +
      ' photos, each in its slot k, the summary counts them (' +
      (res && res.capture) +
      ')',
  );
  SHARED.multi = multi; /* main writes tests/out/sim_cap_photos.json {first, backfill, multi} */
  await ctx.close();
});

/* ---------- H: helper 2.1: photo slots by tile and attachment id (R16), the skip list, failures listed (R15), topMs ----------
   mock_photos=4: #104 and #116 carry 3 photos, #112 two, #108 one, #100 one (attachment ids 92<i><j>, 9100100). The
   window is #100-#119 (STOPS99, BASE 99), as in a backfill scan. Writes tests/out/sim_cap_keys.json {loaded, lazy} for
   the page suite. */
/* capture(m, args): a backfill-style scan of #100-#119 in mock mode m; at(cap, i): message i's photos as "k:aid" */
const photoKeysOn = p => ({
  capture: async (m, args) => {
    await mode(p, m, 120);
    await bridge(p, 'full', Object.assign({ stops: STOPS99, base: 99, run: 'h' }, args));
    await p.waitForLoadState('load');
    const res = await pollResult(p);
    const cap = JSON.parse((await p.evaluate(() => window.__capText)) || 'null');
    return { res, cap: cap || { photos: [] } };
  },
  at: (cap, i) => cap.photos.filter(ph => ph.i === i).map(ph => ph.k + ':' + ph.aid),
});
sim('H1-H4, H6: photo ids and slots, the skip list, failures listed, run id', { s: 56 }, async b => {
  const { ctx, p } = await fresh(b);
  const { capture, at } = photoKeysOn(p);
  // H1: every photo loaded: slots 0.. in page order, each with its attachment id; nothing failed or skipped
  const L = await capture({ photos: '4' });
  ok(
    L.res &&
      L.res.stage === 'captured' &&
      at(L.cap, 104).join() === '0:921040,1:921041,2:921042' &&
      at(L.cap, 100).join() === '0:9100100' &&
      JSON.stringify(L.cap.phfail) === '[]' &&
      !/FAILED|skipped/.test(L.res.capture),
    'H1: photos carry their attachment id (aid) and slot k in page order; phfail empty (' +
      JSON.stringify(at(L.cap, 104)) +
      ')',
  );
  // H2: a lazy image that never loaded (#104's first): the others keep their slots, and it is listed as unloaded
  const Z = await capture({ photos: '4', lazy: '104-0' });
  ok(
    Z.res &&
      Z.res.stage === 'captured' &&
      at(Z.cap, 104).join() === '1:921041,2:921042' &&
      /^\d+x\d+$/.test((Z.cap.phfail[0] || {}).sz) &&
      JSON.stringify(Z.cap.phfail.map(f => Object.assign({}, f, { sz: undefined }))) ===
        '[{"i":104,"k":0,"aid":"921040","e":"unloaded","why":"no-img"}]' &&
      / FAILED #104 \(no-img\) /.test(Z.res.capture),
    'H2: an image that never loaded doesn’t shift the slots after it (#104: 1, 2) and is listed in phfail (' +
      JSON.stringify([at(Z.cap, 104), Z.cap.phfail, Z.res && Z.res.capture]) +
      ')',
  );
  // H3: the skip list (by attachment id, or by slot for slots stored without one): those are never fetched
  const fetched = [];
  const onReq = q => q.resourceType() === 'fetch' && /fbcdn/.test(q.url()) && fetched.push(q.url().split('m=')[1]);
  p.on('request', onReq);
  const S = await capture({ photos: '4' }, { skip: { 104: ['921041', 0], 112: [1] } });
  p.off('request', onReq);
  ok(
    S.res &&
      S.res.stage === 'captured' &&
      at(S.cap, 104).join() === '2:921042' &&
      at(S.cap, 112).join() === '0:921120' &&
      (S.cap.phskip || []).length === 3 &&
      / skipped 3 /.test(S.res.capture) &&
      !fetched.some(f => /^(104-0|104-1|112-1)$/.test(f)) &&
      fetched.includes('104-2'),
    'H3: skip {104: ["921041", 0], 112: [1]}: those 3 photos aren’t fetched or sent, the rest are (fetched ' +
      JSON.stringify(fetched) +
      ', ' +
      (S.res && S.res.capture) +
      ')',
  );
  // H4: a photo whose fetch fails is listed (R15), not just counted
  const R112 = /p100\.jpg\?m=112-0$/;
  await p.route(R112, r => (r.request().resourceType() === 'fetch' ? r.abort() : r.continue()));
  const F = await capture({ photos: '4' });
  await p.unroute(R112);
  ok(
    F.res &&
      F.res.stage === 'captured' &&
      at(F.cap, 112).join() === '1:921121' &&
      JSON.stringify(F.cap.phfail) === '[{"i":112,"k":0,"aid":"921120","e":"fetch","why":"fetch error"}]' &&
      / FAILED #112 \(fetch error\) /.test(F.res.capture),
    'H4: a fetch that fails is listed in phfail {i, k, aid, e:"fetch", why:"fetch error"} (' +
      (F.res && F.res.capture) +
      ')',
  );
  fs.writeFileSync(D + 'tests/out/sim_cap_keys.json', JSON.stringify({ loaded: L.cap, lazy: Z.cap }));
  // H6: the capture carries the run id of `full`, so the page counts a failed photo once per run
  ok(L.cap.run === 'h' && Z.cap.run === 'h', 'H6: the capture carries full’s run id (' + L.cap.run + ')');
  await ctx.close();
});
/* F39: a GIF-only message (an img "GIF Image" from cdn.fbsbx.com, no photo link). With Tampermonkey's download
   (stubbed here with fetch, as GM_xmlhttpRequest answers) the capture stores the GIF in slot 0 of its message, up to
   3 MB. #134: one that isn't stored goes in phfail with why, and the summary lists it: an HTTP status, a download
   error, a wrong type, too large, no https address read (the img had no src yet). Without the download (an injected
   copy) every GIF is "no-download". */
sim('H10: GIFs stored with Tampermonkey’s download; each one not stored listed with why', { s: 30 }, async b => {
  const { ctx, p } = await fresh(b);
  const jpg = fs.readFileSync(path.join(__dirname, 'mock', 'fbcdn', 'p100.jpg'));
  await ctx.route('https://cdn.fbsbx.com/**', r => {
    const u = r.request().url();
    if (/g108/.test(u)) return r.fulfill({ status: 404, contentType: 'text/plain', body: 'gone' });
    if (/g110/.test(u)) return r.abort();
    if (/g113/.test(u)) return r.fulfill({ contentType: 'text/html', body: '<p>not a gif</p>' });
    if (/g115/.test(u)) return r.fulfill({ contentType: 'image/webp', body: Buffer.alloc(4404019) });
    return r.fulfill({ contentType: 'image/webp', body: jpg });
  });
  const { capture } = photoKeysOn(p);
  const GIFS = [105, 108, 110, 113, 115, 118];
  const without = await capture({ gif: GIFS.join(), lazy: '118-0' });
  await ctx.addInitScript(() => {
    window.GM_xmlhttpRequest = o =>
      fetch(o.url).then(
        async r =>
          o.onload({
            status: r.status,
            responseHeaders: 'content-type: ' + r.headers.get('content-type') + '\r\n',
            response: await r.arrayBuffer(),
          }),
        () => o.onerror(),
      );
  });
  const withGm = await capture({ gif: GIFS.join(), lazy: '118-0' });
  const g = withGm.cap.photos.filter(ph => GIFS.includes(ph.i));
  const fails = c => (c.phfail || []).map(f => f.i + ':' + f.k + ':' + f.e).join('|');
  ok(
    without.res &&
      without.res.stage === 'captured' &&
      JSON.stringify(without.cap.gifs) === JSON.stringify(GIFS) &&
      !without.cap.photos.some(ph => GIFS.includes(ph.i)) &&
      fails(without.cap) ===
        '105:0:gif: no-download|108:0:gif: no-download|110:0:gif: no-download|113:0:gif: no-download|' +
          '115:0:gif: no-download|118:0:gif: no-url' &&
      / FAILED #105 \(gif: no-download\), #108 .* #118 \(gif: no-url\) /.test(without.res.capture),
    'H10: without the download every GIF is in phfail as "no-download" (and #118, with no address, "no-url"), ' +
      'listed in the summary (' +
      JSON.stringify([fails(without.cap), without.res && without.res.capture]) +
      ')',
  );
  ok(
    withGm.res &&
      withGm.res.stage === 'captured' &&
      JSON.stringify(withGm.cap.gifs) === JSON.stringify(GIFS) &&
      g.length === 1 &&
      g[0].i === 105 &&
      g[0].k === 0 &&
      g[0].type === 'image/webp' &&
      /\n/.test(g[0].b64) &&
      fails(withGm.cap) ===
        '108:0:gif: HTTP 404|110:0:gif: error|113:0:gif: type text/html|115:0:gif: too-large 4.2 MB|' +
          '118:0:gif: no-url' &&
      new RegExp(
        ' \\(stored 1\\) FAILED #108 \\(gif: HTTP 404\\), #110 \\(gif: error\\), #113 \\(gif: type text/html\\), ' +
          '#115 \\(gif: too-large 4\\.2 MB\\), #118 \\(gif: no-url\\) ',
      ).test(withGm.res.capture),
    'H10: with the download, #105’s GIF is stored in slot 0 (webp, lined base64); each one not stored is in phfail ' +
      'with why (HTTP 404, error, type, too-large 4.2 MB, no-url) and in the summary (' +
      JSON.stringify([g.map(x => [x.i, x.k, x.type]), fails(withGm.cap), withGm.res && withGm.res.capture]) +
      ')',
  );
  // #134: a GIF slot the page already holds (in the skip list) is neither fetched nor listed, even with no address
  const sk = await capture({ gif: GIFS.join(), lazy: '118-0' }, { skip: { 105: [0], 118: [0] } });
  ok(
    sk.res &&
      sk.res.stage === 'captured' &&
      !sk.cap.photos.some(ph => ph.i === 105) &&
      !/105|118/.test(fails(sk.cap)) &&
      /108/.test(fails(sk.cap)),
    'H10: GIF slots in the skip list are neither fetched nor listed as failed (' + fails(sk.cap) + ')',
  );
  // #172: a GIF picked from Messenger's GIF search has its title as alt text and a GIPHY image beside it: stored
  await ctx.route('https://static.xx.fbcdn.net/**', r =>
    r.fulfill({
      contentType: 'image/svg+xml',
      body: '<svg xmlns="http://www.w3.org/2000/svg" width="216" height="108"><rect width="216" height="108"/></svg>',
    }),
  );
  const gs = await capture({ gifsearch: '114' });
  const g120 = gs.cap.photos.filter(ph => ph.i === 114);
  ok(
    gs.res &&
      gs.res.stage === 'captured' &&
      (gs.cap.gifs || []).includes(114) &&
      g120.length === 1 &&
      g120[0].k === 0 &&
      g120[0].type === 'image/webp' &&
      !/114/.test(fails(gs.cap)),
    '#172: a GIF picked from search (title as alt, GIPHY image beside it) is stored in slot 0, not "no-url" (' +
      JSON.stringify([g120.map(x => [x.i, x.k, x.type]), fails(gs.cap), gs.cap.gifs]) +
      ')',
  );
  await ctx.close();
});
sim('H7, H8: photos sharing an id, placeholder boxes', { s: 28 }, async b => {
  const { ctx, p } = await fresh(b);
  const { capture, at } = photoKeysOn(p);
  // H7: photos of one message that share an attachment id: none is lost; ids dropped, matched by position, a warning
  const SH = await capture({ photos: '4', sharedaid: '1' });
  ok(
    SH.res &&
      SH.res.stage === 'captured' &&
      at(SH.cap, 104).join() === '0:undefined,1:undefined,2:undefined' &&
      at(SH.cap, 112).join() === '0:undefined,1:undefined' &&
      at(SH.cap, 108).join() === '0:92108' &&
      has(SH.res.warn, 'share one Messenger id'),
    'H7: photos sharing one id keep all their slots (no id), others keep theirs, and the scan warns (' +
      JSON.stringify([at(SH.cap, 104), SH.res && SH.res.warn]) +
      ')',
  );
  // H8: a photo link with no image yet (a placeholder box) is an unloaded photo: it keeps its slot and is listed
  const SK = await capture({ photos: '4', skeleton: '104-0' });
  ok(
    SK.res &&
      at(SK.cap, 104).join() === '1:921041,2:921042' &&
      JSON.stringify(SK.cap.phfail.map(f => Object.assign({}, f, { sz: undefined }))) ===
        '[{"i":104,"k":0,"aid":"921040","e":"unloaded","why":"no-img"}]',
    'H8: a photo link holding only a placeholder keeps its slot and is listed as unloaded (' +
      JSON.stringify([at(SK.cap, 104), SK.cap.phfail]) +
      ')',
  );
  await ctx.close();
});
/* H11 (B112, helper 5.6): before giving up on a photo that hadn't loaded, the capture scrolls it into view and reads it
   again (up to 4 s); each photo it still can't get carries why, and full's warn says which instead of the scan's. */
sim('H11: a photo that loads late is looked at again, and each failure says why (B112)', { s: 85 }, async b => {
  const { ctx, p } = await fresh(b);
  const { capture, at } = photoKeysOn(p);
  const look = () => p.evaluate(() => window.__mcLook || null);
  // H11a: #100's image loads only after 2 s in view: the scan read it unloaded, the second look stores it
  const A = await capture({ photos: '4', slowimg: '100-0' });
  const LA = await look();
  ok(
    A.res &&
      A.res.stage === 'captured' &&
      has(A.res.scan && A.res.scan.warn, 'photo link(s) with no Facebook image') &&
      at(A.cap, 100).join() === '0:9100100' &&
      JSON.stringify(A.cap.phfail) === '[]' &&
      !has(A.res.warn, 'no Facebook image') &&
      !has(A.res.warn, 'not captured') &&
      / looked again 1 \(got 1\)/.test(A.res.capture) &&
      LA &&
      LA.pre === 0,
    'H11a: a photo that loads only once in view is looked at again and stored, and the scan’s no-image warning is gone (' +
      JSON.stringify([A.res && A.res.capture, A.res && A.res.warn, A.res && A.res.scan && A.res.scan.warn, LA]) +
      ')',
  );
  // H11b: the list is put back where it was
  ok(LA && LA.top1 === LA.top0, 'H11b: the second look puts the list back (' + JSON.stringify(LA) + ')');
  // H11c: a photo that never loads: why "no-img", and full's warn names it instead of the scan's warning
  const C = await capture({ photos: '4', lazy: '104-0' });
  ok(
    C.res &&
      (C.cap.phfail[0] || {}).why === 'no-img' &&
      has(C.res.warn, '1 photo(s) not captured: #104 (no-img)') &&
      !has(C.res.warn, 'no Facebook image'),
    'H11c: a photo that never loads says no-img, in phfail and in full’s warn (' +
      JSON.stringify([C.cap.phfail, C.res && C.res.warn]) +
      ')',
  );
  // H11d: only a data: placeholder image
  const D0 = await capture({ noimg: '1' });
  const d100 = D0.cap.phfail.find(f => f.i === 100) || {};
  ok(
    d100.e === 'unloaded' && d100.why === 'data',
    'H11d: a data: placeholder says why "data" (' + JSON.stringify(D0.cap.phfail) + ')',
  );
  // H11e: a blob: image (never fetched): #104's other photos keep their slots
  const E = await capture({ photos: '4', blobimg: '104-1' });
  const e104 = E.cap.phfail.find(f => f.i === 104) || {};
  ok(
    e104.k === 1 &&
      e104.aid === '921041' &&
      e104.e === 'unloaded' &&
      e104.why === 'blob' &&
      /#104\/1 \(blob\)/.test(E.res && E.res.capture) &&
      at(E.cap, 104).join() === '0:921040,2:921042',
    'H11e: a blob: image says why "blob" and keeps the slots around it (' +
      JSON.stringify([E.cap.phfail, at(E.cap, 104), E.res && E.res.capture]) +
      ')',
  );
  // H11f: an HTTP error on the download
  const R112 = /p100\.jpg\?m=112-0$/;
  await p.route(R112, r =>
    r.request().resourceType() === 'fetch' ? r.fulfill({ status: 403, body: 'no' }) : r.continue(),
  );
  const F = await capture({ photos: '4' });
  await p.unroute(R112);
  const f112 = F.cap.phfail.find(f => f.i === 112) || {};
  ok(
    f112.e === 'fetch' && f112.why === 'fetch 403' && /#112 \(fetch 403\)/.test(F.res && F.res.capture),
    'H11f: an HTTP error says why "fetch 403" (' + JSON.stringify([F.cap.phfail, F.res && F.res.capture]) + ')',
  );
  await ctx.close();
});
sim('H9: two reads of a message merged tile by tile', async b => {
  const { ctx, p } = await fresh(b);
  // H9: merging two reads of a message, tile by tile (window.__mcPh: the scan's own functions)
  await mode(p, {}, 120);
  const mg = await p.evaluate(() => {
    const P = window.__mcPh;
    if (!P) return null;
    const ph = (raw, gif = false) => ({ srcs: raw.filter(x => x.u).map(x => x.u), raw, gif });
    const T = (kind, aid = '', u = '') => ({ u: kind === 'photo' ? u || 'u' + aid : '', aid, kind });
    const show = r => r.tiles.map(t => (t.u || '-') + '/' + t.aid).join() + (r.gif ? ' gif' : '');
    const out = {};
    // an image loaded in the first read, not in a later one (by id, and by place without ids): the URL is kept
    out.fillId = show(P.mergePh(ph([T('photo', 'A'), T('photo', 'B')]), ph([T('unloaded', 'A'), T('photo', 'B')])));
    out.fillPlace = show(P.mergePh(ph([T('photo', '', 'x'), T('unloaded')]), ph([T('unloaded'), T('photo', '', 'y')])));
    // a GIF read before its still loaded, then recognised: a GIF, no phantom unloaded photo
    out.gif = show(P.mergePh(ph([T('unloaded', '5')]), ph([T('gif', '5')], true)));
    // one loaded photo against two unloaded tiles that don't line up: the loaded read wins
    out.known = show(P.mergePh(ph([T('photo', '', 'x')]), ph([T('unloaded'), T('unloaded')])));
    // a message with a placeholder box in its first photo link
    const d = document.createElement('div');
    d.innerHTML =
      '<a href="https://www.facebook.com/messenger_media/?attachment_id=71"><div style="width:9px;height:9px"></div></a>' +
      '<a href="https://www.facebook.com/messenger_media/?attachment_id=72"><img src="/mock/fbcdn/p100.jpg?m=t"></a>';
    out.skeleton = show(P.photoInfo(d));
    return out;
  });
  ok(
    mg &&
      mg.fillId === 'uA/A,uB/B' &&
      mg.fillPlace === 'x/,y/' &&
      mg.gif === ' gif' &&
      mg.known === 'x/' &&
      /^-\/71,.*p100\.jpg\?m=t\/72$/.test(mg.skeleton),
    'H9: reads merge tile by tile: a URL seen once is kept, a recognised GIF beats an unloaded tile, a loaded read ' +
      'beats unloaded tiles that don’t line up, and a placeholder is an unloaded photo (' +
      JSON.stringify(mg) +
      ')',
  );
  await ctx.close();
});
sim('H5: topMs shortens the top-of-chat wait', { s: 38 }, async b => {
  const { ctx, p } = await fresh(b);
  // H5: topMs shortens the top-of-chat wait in the scan, verify and full (a 30-message chat, a first run of 50)
  await mode(p, {}, 30);
  await bridge(p, 'full', { first: { count: 50 }, base: -1, run: 'htop', topMs: 1500 });
  await p.waitForLoadState('load');
  const T = await pollResult(p);
  ok(
    T && T.stage === 'captured' && T.scan.top && T.scan.win === 30 && T.verify.ok && T.scan.ms < 26000 && T.ms < 22500,
    'H5: full with topMs 1500 on a 30-message chat: the top is confirmed (after one nudge, B53) in ' +
      (T && T.scan && T.scan.ms) +
      ' ms (about 37 s by default), the reload, verify and capture in ' +
      (T && T.ms) +
      ' ms (about 27 s)',
  );
  await ctx.close();
});

/* ---------- E: helper 2.0: silent failures become warnings (R3), the scroller, the stall timeout, full names (B41) ---------- */
const STOPS99 = ['mid.$mock99', 'mid.$mock98', 'mid.$mock97']; /* window #100-#119 (base 99) of the 120-message mock */
async function mode(p, m, total) {
  await p.goto(URL);
  await p.evaluate(
    ([m, total]) => {
      localStorage.clear();
      sessionStorage.clear();
      localStorage.setItem('mock_total', String(total || 120));
      for (const [k, v] of Object.entries(m)) localStorage.setItem('mock_' + k, v);
    },
    [m, total],
  );
  await p.goto(URL);
  await helperUp(p);
}
const has = (list, s) => (list || []).some(x => x.includes(s));
const short = r => JSON.stringify(r && { err: r.err, win: r.win, top: r.top, scroller: r.scroller, warn: r.warn });
sim('E: normal mock: no warnings', async b => {
  const ctx = await newCtx(b, true);
  const p = await ctx.newPage();
  // the normal mock: selfcheck and the scan stay quiet, and report the scroller they used
  await mode(p, {});
  let sck = await bridge(p, 'selfcheck', {});
  ok(
    sck && sck.ok && !sck.warn.length && sck.counts.scroller === 'message' && sck.lang === 'en',
    'E: selfcheck on the normal mock: ok, no warnings, scroller found from a message (' +
      JSON.stringify([sck.warn, sck.counts]) +
      ')',
  );
  let r = await bridge(p, 'scan', { stops: STOPS99, base: 99 });
  ok(
    r &&
      !r.err &&
      r.win === 20 &&
      Array.isArray(r.warn) &&
      !r.warn.length &&
      r.top === false &&
      r.stalled === false &&
      r.scroller === 'message',
    'E: scan on the normal mock: 20 new, no warnings (two Bens and a nickname are normal), top false, scroller "message" (' +
      short(r) +
      ')',
  );
  await ctx.close();
});
sim('E: page language not English', async b => {
  const { ctx, p } = await fresh(b);
  let sck, r;
  // the page language isn't English: warn and keep reading
  await mode(p, { lang: 'de' });
  sck = await bridge(p, 'selfcheck', {});
  r = await bridge(p, 'scan', { stops: STOPS99, base: 99 });
  ok(
    sck &&
      sck.ok &&
      has(sck.warn, 'page language is "de"') &&
      r &&
      !r.err &&
      r.win === 20 &&
      has(r.warn, 'page language is "de"'),
    'E: lang="de": selfcheck and the scan warn and name it, and the scan still reads all 20 (' +
      JSON.stringify(sck.warn) +
      ')',
  );
  await ctx.close();
});
sim('E: 24-hour clock', async b => {
  const { ctx, p } = await fresh(b);
  let sck, r;
  // a 24-hour clock: its own warning, not "Messenger changed", and the times are read
  await mode(p, { h24: '1' });
  sck = await bridge(p, 'selfcheck', {});
  ok(
    sck.ok && !sck.missing.length && has(sck.warn, '24-hour clock'),
    'E: 24-hour labels: selfcheck ok with a 24-hour-clock warning, nothing missing (' +
      JSON.stringify([sck.missing, sck.warn]) +
      ')',
  );
  r = await bridge(p, 'scan', { stops: STOPS99, base: 99 });
  await bridge(p, 'capture', { base: 99 });
  const capOf = async () => JSON.parse((await p.evaluate(() => window.__capText)) || '{"msgs":[]}');
  let cap = await capOf();
  const m110 = cap.msgs.find(m => m.m === 'mid.$mock110') || {};
  ok(
    !r.err &&
      has(r.warn, '24-hour clock') &&
      m110.t === ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][NOW.getDay()] + ' 10:50 AM' &&
      m110.d === ymdOf(NOW) &&
      m110.f === 'Ana' &&
      m110.b === 'Message number 110 about trail shoes and packs',
    'E: 24-hour labels: "10:50" captured as ' + JSON.stringify([m110.t, m110.d, m110.f, m110.b]),
  );
  await ctx.close();
});
sim('E: time labels across midnight', async b => {
  const { ctx, p } = await fresh(b);
  let sck, r;
  // time-only labels across midnight: dates in the future and times going backwards
  await mode(p, { midnight: '1' });
  sck = await bridge(p, 'selfcheck', {});
  r = await bridge(p, 'scan', { stops: STOPS99, base: 99 });
  ok(
    has(r.warn, 'dated in the future') && has(r.warn, 'go backwards') && has(sck.warn, 'go backwards'),
    'E: time-only labels across midnight: the scan and selfcheck warn (' + JSON.stringify(r.warn) + ')',
  );
  await ctx.close();
});
sim('E: photo link with no image', async b => {
  const { ctx, p } = await fresh(b);
  let sck, r;
  // a photo link with no Facebook image
  await mode(p, { noimg: '1' });
  sck = await bridge(p, 'selfcheck', {});
  r = await bridge(p, 'scan', { stops: STOPS99, base: 99 });
  ok(
    has(sck.warn, 'photo link') && has(r.warn, 'photo link(s) with no Facebook image (#100)'),
    'E: a photo link with no image: selfcheck and the scan warn, naming #100 (' + JSON.stringify(r.warn) + ')',
  );
  await ctx.close();
});
sim('E: reworded reply lines', async b => {
  const { ctx, p, capOf } = await fresh(b);
  let sck, r, cap;
  // "X replied to Y" reworded: a warning, and a photo reply whose reply line can't be read is never linked (perr)
  await mode(p, { reword: '1' });
  sck = await bridge(p, 'selfcheck', {});
  r = await bridge(p, 'scan', { stops: STOPS99, base: 99 });
  const saved = await p.evaluate(() => JSON.parse(sessionStorage.getItem('__mcsave') || 'null'));
  const p103 = (saved && saved.parents['mid.$mock103']) || {};
  ok(
    sck.ok && has(sck.warn, 'without an "X replied to Y" line') && has(r.warn, 'without an "X replied to Y" line'),
    'E: reworded reply lines: selfcheck and the scan warn (' + JSON.stringify(sck.warn) + ')',
  );
  await bridge(p, 'capture', { base: 99 });
  cap = await capOf();
  const c103 = cap.msgs.find(m => m.m === 'mid.$mock103') || {};
  ok(
    p103.err === 'noreplyline' && !p103.p && c103.perr === 'noreplyline' && !('pi' in c103) && !('pmid' in c103),
    'E: a photo reply with no readable reply line gets perr "noreplyline", never a link (' +
      JSON.stringify([p103, c103.perr, c103.pi]) +
      ')',
  );
  await ctx.close();
});
/* B91 (#171): replies to a photo or GIF carry no "Original message:" quote. With replies on screen and no quote,
   selfcheck looks up to 2 screens further before reporting the quote missing, and puts the list back. B137 (#268, helper
   5.8): each reply is judged by its own "Go to replied message" link: one that holds only a picture is a photo reply and
   isn't expected to carry a quote, so the quote is looked for only when text replies show none. */
sim('E: selfcheck looks further for a quote (B91, B137)', { s: 20 }, async b => {
  const { ctx, p } = await fresh(b);
  /* what the chat holds now: reply links, quotes, messages loaded, and the list's distance from its bottom */
  const dom = () =>
    p.evaluate(() => {
      const sc = document.getElementById('sc');
      const ms = Array.from(document.querySelectorAll('[data-message-id]'));
      return {
        n: ms.length,
        replies: ms.filter(e => e.querySelector('[aria-label="Go to replied message"]')).length,
        quotes: ms.filter(e => e.innerText.includes('Original message:')).length,
        fromBottom: Math.round(sc.scrollHeight - sc.scrollTop),
      };
    });
  /* the mock's list is 600 px and a message about 74 px: 12 loaded messages reach the top of what has loaded in one
     screen, 19 in two; each request loads 20 older messages */
  const run = async (m, label, want) => {
    await mode(p, m);
    const d0 = await dom();
    const r = await bridge(p, 'selfcheck', {});
    const d1 = await dom();
    const quoteMissing = has(r && r.missing, '"Original message:" quotes');
    ok(
      d0.replies > 0 &&
        d0.quotes === 0 &&
        r &&
        r.ok === want.ok &&
        quoteMissing === !want.ok &&
        r.counts.further === want.further &&
        (want.further ? d1.n > d0.n : d1.n === d0.n) &&
        r.counts.photoReplies === (want.photo === 'all' ? d0.replies : want.photo) &&
        Math.abs(d1.fromBottom - d0.fromBottom) <= 2,
      'E: ' +
        label +
        ' (on screen: ' +
        JSON.stringify(d0) +
        '; after: ' +
        JSON.stringify(d1) +
        '; selfcheck: ' +
        JSON.stringify(r && [r.ok, r.missing, r.counts]) +
        ')',
    );
  };
  await run(
    { first: '12', mediareply: '100' },
    'every reply on screen replies to a photo or GIF: selfcheck ok, nothing scrolled (a quoted reply one screen up is not needed)',
    { ok: true, further: 0, photo: 'all' },
  );
  await run(
    { first: '19', mediareply: '100' },
    'photo replies on screen, a quoted reply two screens up: selfcheck ok, nothing scrolled',
    { ok: true, further: 0, photo: 'all' },
  );
  await run(
    { first: '12', mediareply: '0' },
    'every reply is a photo reply and no quote anywhere: selfcheck ok, nothing scrolled',
    { ok: true, further: 0, photo: 'all' },
  );
  await run(
    { first: '12', mediareply: '88' },
    'the nearest quote further than 2 screens up, every reply on screen a photo reply: selfcheck ok (the false stop of #268)',
    { ok: true, further: 0, photo: 'all' },
  );
  await run(
    { first: '12', mediareply: '0', mediatext: '1' },
    'text replies that lost their quote: selfcheck still reports the quotes missing after 2 screens, scrolled back',
    { ok: false, further: 2, photo: 0 },
  );
  await ctx.close();
});
sim('E: one shown name, two people', async b => {
  const { ctx, p } = await fresh(b);
  let r;
  // one shown name with full names that don't share a first name (the wrong avatar)
  await mode(p, { wrongav: '1' });
  r = await bridge(p, 'scan', { stops: STOPS99, base: 99 });
  ok(
    has(r.warn, '"Ben" shows as') && has(r.warn, 'Dee Diaz'),
    'E: one shown name mapping to two people warns (' + JSON.stringify(r.warn) + ')',
  );
  await ctx.close();
});
sim('E: runs with one avatar (B41)', async b => {
  const { ctx, p, capOf } = await fresh(b);
  let r, cap;
  // B41: runs of messages with one avatar: every message in the run gets the run's full name
  await mode(p, { group: '1' });
  r = await bridge(p, 'scan', { stops: STOPS99, base: 99 });
  await bridge(p, 'capture', { base: 99 });
  cap = await capOf();
  const names = ['Ana', 'Ben', 'You', 'Cy', 'Dee'];
  const FULL = { Ana: 'Ana Alvarez', Ben: 'Ben Brooks', Cy: 'Cy Chen', Dee: 'Dee Diaz' };
  const wrongFn = cap.msgs.filter((m, k) => {
    const who = names[Math.floor((100 + k) / 3) % 5];
    return m.f !== who || (who === 'You' ? m.fn !== undefined : m.fn !== FULL[who]);
  });
  ok(
    !r.err && cap.count === 20 && !wrongFn.length && !has(r.warn, 'no full names'),
    'E: grouped runs with one avatar each: all ' +
      cap.msgs.filter(m => m.f !== 'You').length +
      " messages from others carry the run's fn (wrong: " +
      JSON.stringify(wrongFn.map(m => [m.i, m.f, m.fn])) +
      ')',
  );
  await ctx.close();
});
sim('E: two Bens back to back', async b => {
  const { ctx, p, capOf } = await fresh(b);
  let r, cap;
  // review #7: two people shown as "Ben" post back to back: each group takes its own avatar's name, never the other's
  await mode(p, { group: '1', twobens: '1' });
  r = await bridge(p, 'scan', { stops: STOPS99, base: 99 });
  await bridge(p, 'capture', { base: 99 });
  cap = await capOf();
  const bens = [105, 106, 107, 108, 109, 110].map(i => (cap.msgs.find(m => m.m === 'mid.$mock' + i) || {}).fn);
  ok(
    JSON.stringify(bens) ===
      JSON.stringify(['Ben Brooks', 'Ben Brooks', 'Ben Brooks', 'Ben Ortiz', 'Ben Ortiz', 'Ben Ortiz']),
    'E: two people shown as "Ben" back to back: each group gets its own avatar\'s full name (' +
      JSON.stringify(bens) +
      ')',
  );
  await ctx.close();
});
sim('E: nested scrolling box', { s: 20 }, async b => {
  const { ctx, p } = await fresh(b);
  let sck, r;
  // review #4: a message inside its own small scrolling box is not the list: a first run still reads all it asked for
  await mode(p, { nested: '1' }, 120);
  sck = await bridge(p, 'selfcheck', {});
  r = await bridge(p, 'scan', { first: { count: 100 } });
  ok(
    sck.counts.scroller === 'message' && r && !r.err && r.win === 100 && r.top === false && r.scroller === 'message',
    'E: the first message in its own scrolling box: the scroller is the list, a first run of 100 reads 100 (' +
      short(r) +
      ')',
  );
  await ctx.close();
});
sim('F34: a first scan by days', { s: 32 }, async b => {
  const { ctx, p } = await fresh(b);
  let r;
  // the clock is noon today: #20-24 are labelled Yesterday (9:20-9:24 AM), #25 on time-only (today), older ones dated
  await mode(p, {}, 120);
  r = await bridge(p, 'scan', { first: { days: 1 } });
  ok(
    r && !r.err && r.anchor === 'mid.$mock24' && r.win === 95,
    'F34: first:{days:1} stops at the newest message older than a day and reads the 95 after it (' + short(r) + ')',
  );
  await mode(p, {}, 120);
  r = await bridge(p, 'scan', { first: { days: 1, count: 50 } });
  ok(
    r && !r.err && r.win === 50,
    'F34: a count given with days caps the scan, should no time label read (' + short(r) + ')',
  );
  await ctx.close();
});
sim('E: progress bars inside messages', { s: 25 }, async b => {
  const { ctx, p } = await fresh(b);
  let r;
  // review #2: a progress bar inside a message (a poll, a voice clip), or a hidden one, isn't a loading spinner
  await mode(p, { msgbar: '1' }, 30);
  let t0 = Date.now();
  r = await bridge(p, 'scan', { first: { count: 50 } });
  ok(
    r && !r.err && r.win === 30 && r.top === true && r.anchor === '__top__',
    'E: progress bars inside message 0 and hidden at the top: the top of a 30-message chat is still found in ' +
      Math.round((Date.now() - t0) / 1000) +
      ' s (' +
      short(r) +
      ')',
  );
  await ctx.close();
});
sim('E: inner scrollable bar', async b => {
  const { ctx, p } = await fresh(b);
  let sck, r;
  // a scrollable pinned bar before the message list: the scroller is found from a message, not the first scrollable div
  await mode(p, { inner: '1' });
  sck = await bridge(p, 'selfcheck', {});
  r = await bridge(p, 'scan', { stops: ['mid.$mock79', 'mid.$mock78', 'mid.$mock77'], base: 79 });
  ok(
    sck.ok && sck.counts.scroller === 'message' && r && !r.err && r.win === 40 && r.scroller === 'message',
    'E: an inner scrollable bar before the list: selfcheck and the scan use the list (scroller "message"), 40 read (' +
      short(r) +
      ')',
  );
  await ctx.close();
});
sim('E: stalled scan, no spinner', async b => {
  const { ctx, p } = await fresh(b);
  let r, t0;
  // a scan that stops growing: an error instead of hanging (stops) or calling it the top of the chat (first run).
  // Without a spinner (the list keeps snapping back to the bottom): "stalled".
  await mode(p, { stall: 'stuck' });
  t0 = Date.now();
  r = await bridge(p, 'scan', { stops: ['mid.$mock3', 'mid.$mock2', 'mid.$mock1'], stallMs: 4000 });
  ok(
    r && r.err === 'stalled' && r.stalled && !r.top && Date.now() - t0 < 20000,
    'E: a list that never scrolls back (no spinner): the scan returns err "stalled" in ' +
      Math.round((Date.now() - t0) / 1000) +
      ' s (' +
      short(r) +
      ')',
  );
  await ctx.close();
});
/* B140 (#272): a chat whose history answers only the mouse wheel. mock_stall=wheel: at the top, scrolling by script asks
   for nothing (no spinner); a wheel turn up does. The scan, the verify after the reload, people and jumps turn the wheel. */
const B140_SCAN = {
  stops: ['mid.$mock40', 'mid.$mock39', 'mid.$mock38'],
  base: 40,
  rxBack: 20,
  topMs: 2000,
  stallMs: 10000,
};
sim('B140: a scan reaches its stops over a top that answers only the wheel, rechecks included', { s: 30 }, async b => {
  const { ctx, p } = await fresh(b);
  await mode(p, { stall: 'wheel' });
  const r = await bridge(p, 'scan', B140_SCAN);
  ok(
    r &&
      !r.err &&
      r.anchor === 'mid.$mock40' &&
      r.win === 79 &&
      r.gap === 0 &&
      r.wheel &&
      r.wheel.on === true &&
      r.wheel.turns > 0 &&
      r.rx &&
      r.rx.read === 20 &&
      r.rx.cap === '',
    'B140: the scan over a wheel-only top finds its anchor, 79 new, gap 0, turned the wheel, rechecked 20 (' +
      JSON.stringify(
        r && { err: r.err, anchor: r.anchor, win: r.win, gap: r.gap, wheel: r.wheel, rx: r.rx, nudges: r.nudges },
      ) +
      ')',
  );
  await ctx.close();
});
sim('B140: the verify after the reload turns the wheel too', { s: 40 }, async b => {
  const { ctx, p } = await fresh(b);
  await mode(p, {}, 80);
  const r = await bridge(p, 'scan', { first: { count: 60 } });
  await p.evaluate(() => localStorage.setItem('mock_stall', 'wheel'));
  await p.reload();
  await p.waitForFunction(() => document.documentElement.dataset.mcHelper);
  const vr = await bridge(p, 'verify', { stallMs: 6000 });
  ok(
    r &&
      !r.err &&
      r.win === 60 &&
      vr &&
      vr.ok &&
      !vr.err &&
      vr.win === 60 &&
      vr.gap === 0 &&
      vr.prefixSame &&
      vr.wheel &&
      vr.wheel.on === true,
    'B140: a verify over a wheel-only top passes with the same 60, gap 0, wheel on (' +
      JSON.stringify(
        vr && {
          ok: vr.ok,
          err: vr.err,
          win: vr.win,
          gap: vr.gap,
          prefixSame: vr.prefixSame,
          mode: vr.mode,
          wheel: vr.wheel,
        },
      ) +
      ')',
  );
  await ctx.close();
});
sim('B140: full through scan, reload, verify and capture on a wheel-only chat, a window of 173', { s: 80 }, async b => {
  const { ctx, p, capOf } = await fresh(b);
  await mode(p, { stall: 'wheel' }, 180);
  const r = await bridge(p, 'full', {
    stops: ['mid.$mock6', 'mid.$mock5', 'mid.$mock4'],
    base: 6,
    run: 'b140',
    topMs: 2000,
    stallMs: 10000,
  });
  await p.waitForLoadState('load');
  await p.waitForFunction(() => sessionStorage.getItem('mc_result'), null, { timeout: 120000 }).catch(() => null);
  const res = await p.evaluate(() => JSON.parse(sessionStorage.getItem('mc_result') || 'null'));
  ok(
    r &&
      res &&
      res.stage === 'captured' &&
      res.scan &&
      res.scan.win === 173 &&
      res.scan.wheel &&
      res.scan.wheel.on &&
      res.verify &&
      res.verify.ok &&
      res.verify.gap === 0 &&
      res.verify.wheel &&
      res.verify.wheel.on,
    'B140: full over a wheel-only chat reaches stage captured with 173 messages, verify gap 0, the wheel on in both (' +
      JSON.stringify({
        first: r && [r.stage, r.err],
        stage: res && res.stage,
        err: res && res.err,
        win: res && res.scan && res.scan.win,
        scan: res && res.scan && res.scan.wheel,
        verify: res && res.verify && { ok: res.verify.ok, gap: res.verify.gap, wheel: res.verify.wheel },
      }) +
      ')',
  );
  if (res && res.stage === 'captured') checkCap(await capOf(), 6, 7, 173, 'B140 full');
  await ctx.close();
});
sim('B140: people and a jump go up a wheel-only chat', { s: 40 }, async b => {
  const { ctx, p } = await fresh(b, 'sandbox');
  await mode(p, { stall: 'wheel' });
  const pp = await bridge(p, 'people', { count: 100, stallMs: 10000 });
  ok(
    pp && pp.seen >= 100 && !pp.stalled && pp.wheel && pp.wheel.on,
    'B140: people reads 100 or more over a wheel-only top, in the sandbox (' +
      JSON.stringify(pp && { seen: pp.seen, stalled: pp.stalled, top: pp.top, wheel: pp.wheel }) +
      ')',
  );
  await mode(p, { stall: 'wheel' });
  await bridge(p, 'jump', { mid: 'mid.$mock40', reply: false });
  await p.waitForFunction(() => window.__mcJumpRes && window.__mcJumpRes.state !== 'running', null, { timeout: 60000 });
  const jr = await p.evaluate(() => window.__mcJumpRes);
  ok(jr && jr.state === 'found', 'B140: a jump up a wheel-only chat finds #40 (' + JSON.stringify(jr) + ')');
  await ctx.close();
});
sim('B140: a chat whose top loads by scrolling never turns wheel mode on', { s: 20 }, async b => {
  const { ctx, p } = await fresh(b);
  await mode(p, {});
  const r = await bridge(p, 'scan', B140_SCAN);
  ok(
    r && !r.err && r.win === 79 && r.wheel && r.wheel.on === false,
    'B140: a normal chat scans 79 new and the wheel mode stays off (' +
      JSON.stringify(r && { err: r.err, win: r.win, wheel: r.wheel }) +
      ')',
  );
  await ctx.close();
});
sim('E: spinner that stays: scan and first run', { s: 18 }, async b => {
  const { ctx, p } = await fresh(b);
  let r, t0;
  // With a loading spinner that stays at the top: "top-spinner", for a stop scan and for a first run
  await mode(p, { stall: '1' });
  t0 = Date.now();
  r = await bridge(p, 'scan', { stops: ['mid.$mock3', 'mid.$mock2', 'mid.$mock1'], stallMs: 4000 });
  ok(
    r && r.err === 'top-spinner' && r.stalled && !r.top && Date.now() - t0 < 20000,
    'E: history stops loading under a spinner: the scan returns err "top-spinner" in ' +
      Math.round((Date.now() - t0) / 1000) +
      ' s (' +
      short(r) +
      ')',
  );
  await mode(p, { stall: '1' });
  r = await bridge(p, 'full', { first: { count: 100 }, base: -1, run: 'runStall', stallMs: 4000 });
  ok(
    r && r.stage === 'scan' && r.err === 'top-spinner' && r.top === false && r.run === 'runStall',
    'E: a first run under a spinner that stays is "top-spinner", not a truncated "top of the chat" (' +
      JSON.stringify(r && [r.stage, r.err, r.top, r.win, r.anchor]) +
      ')',
  );
  await ctx.close();
});
sim('E: people scan under a spinner', async b => {
  const { ctx, p } = await fresh(b);
  let t0;
  // the people scan and verify don't hang on that spinner either
  await mode(p, { stall: '1' });
  t0 = Date.now();
  const pp = await bridge(p, 'people', { count: 1000, stallMs: 4000 });
  ok(
    pp && pp.stalled && pp.spinner && !pp.top && Date.now() - t0 < 25000,
    'E: the people scan under a spinner stops in ' +
      Math.round((Date.now() - t0) / 1000) +
      ' s with stalled and spinner (' +
      JSON.stringify(pp && { seen: pp.seen, top: pp.top, stalled: pp.stalled, spinner: pp.spinner }) +
      ')',
  );
  await ctx.close();
});
sim('E: verify under a spinner', { s: 48 }, async b => {
  const { ctx, p } = await fresh(b);
  let r, t0;
  await mode(p, {}, 30);
  r = await bridge(p, 'scan', { first: { count: 50 } });
  await p.evaluate(() => localStorage.setItem('mock_stall', '1'));
  await p.reload();
  await helperUp(p);
  t0 = Date.now();
  const vr = await bridge(p, 'verify', { stallMs: 4000 });
  ok(
    r && r.top && vr && !vr.ok && vr.err === 'top-spinner' && vr.mode === 'retry' && Date.now() - t0 < 45000,
    'E: verify under a spinner that stays retries once, then ends with err "top-spinner" in ' +
      Math.round((Date.now() - t0) / 1000) +
      ' s (' +
      JSON.stringify(vr) +
      ')',
  );
  await ctx.close();
});
/* B65 (#81): on a busy chat the verify after the reload stalled on its first try and a whole new run passed. The
   mock loses the first request for older messages until the list is scrolled back down; the helper retries a stalled
   verify itself (finds the list again, lets it settle, scrolls from the bottom), and reports what each pass saw. */
sim('E: verify retries a stall itself', { s: 40 }, async b => {
  const { ctx, p } = await fresh(b);
  await mode(p, {}, 80);
  const r = await bridge(p, 'scan', { first: { count: 60 } });
  await p.evaluate(() => localStorage.setItem('mock_stall', 'lost'));
  await p.reload();
  await helperUp(p);
  const t0 = Date.now();
  const vr = await bridge(p, 'verify', { stallMs: 4000 });
  ok(
    r &&
      !r.err &&
      r.win === 60 &&
      vr &&
      vr.ok &&
      !vr.err &&
      vr.win === 60 &&
      vr.mode === 'retry' &&
      Array.isArray(vr.seen) &&
      vr.seen.length === 2 &&
      vr.seen[0] < vr.seen[1] &&
      Date.now() - t0 < 45000,
    'E: a verify whose first pass stalls retries itself and passes in ' +
      Math.round((Date.now() - t0) / 1000) +
      ' s (' +
      JSON.stringify(vr) +
      ')',
  );
  await ctx.close();
});
sim('E: top of a short chat, anchors gone', { s: 80 }, async b => {
  const { ctx, p } = await fresh(b);
  let r, t0;
  // the top of a short chat is reported (top:true), and a stop scan that reaches the top ends with a clear error
  await mode(p, {}, 30);
  r = await bridge(p, 'scan', { first: { count: 50 } });
  ok(
    r && !r.err && r.anchor === '__top__' && r.win === 30 && r.top === true && r.nudges === 1,
    'E: a 30-message chat, first run of 50: top:true after one nudge, anchor __top__, all 30 (' +
      short(r) +
      ', nudges ' +
      (r && r.nudges) +
      ')',
  );
  t0 = Date.now();
  // B84: a later scan nudges up to 3 times before taking the top, and says how far back it got
  r = await bridge(p, 'scan', { stops: ['mid.$gone1', 'mid.$gone2'], topMs: 3000 });
  ok(
    r &&
      r.top === true &&
      /None of the stored anchor messages was found.*top of the chat/.test(r.err || '') &&
      r.nudges === 3 &&
      r.loaded === 30,
    'E: anchors that are gone: the scan stops at the top of the chat with a clear error after 3 nudges, all 30 loaded, in ' +
      Math.round((Date.now() - t0) / 1000) +
      ' s (' +
      (r && [r.err, r.nudges, r.loaded, r.oldest].join(' | ')) +
      ')',
  );
  await ctx.close();
});

/* B53: a first scan with a count took a quiet pause at the top for the chat's start and returned top:true with 90 of
   400 messages. The mock pauses its third request for older messages (no spinner) for longer than the top-of-chat
   wait (topMs 2000 here); the helper nudges the list before taking the top, and reads the whole count. */
sim('E: a pause at the top is not the top', { s: 20 }, async b => {
  const { ctx, p } = await fresh(b);
  await mode(p, { toppause: '8000' }, 100);
  const t0 = Date.now();
  const r = await bridge(p, 'scan', { first: { count: 80 }, topMs: 2000 });
  ok(
    r &&
      !r.err &&
      r.win === 80 &&
      r.top === false &&
      r.anchor !== '__top__' &&
      r.nudges === 1 &&
      Date.now() - t0 < 50000,
    'E: a first scan of 80 past a quiet pause at the top nudges once and reads all 80, not top:true, in ' +
      Math.round((Date.now() - t0) / 1000) +
      ' s (' +
      short(r) +
      ', nudges ' +
      (r && r.nudges) +
      ')',
  );
  await ctx.close();
});

/* B84 (#148): a later scan's stops 100 back, past a pause at the top that one nudge doesn't clear (Messenger asked
   again only the second time): page 4.8 took the top after one nudge and failed; a later scan nudges up to 3 times */
sim('E: a later scan outlasts a pause one nudge does not clear', { s: 30 }, async b => {
  const { ctx, p } = await fresh(b);
  await mode(p, { toppause: '60000', topnudges: '2' }, 140);
  const ids = await p.evaluate(() => [...document.querySelectorAll('[data-message-id]')].map(e => e.dataset.messageId));
  const stops = ['mid.$mock37', 'mid.$mock36', 'mid.$mock35'];
  const t0 = Date.now();
  const r = await bridge(p, 'scan', { stops, base: 37, topMs: 2000 });
  ok(
    r && !r.err && r.top === false && r.nudges === 2 && r.win === 102,
    'E: a later scan past a pause that needs 2 nudges finds its stops 100 back and reads the 102 after them in ' +
      Math.round((Date.now() - t0) / 1000) +
      ' s (' +
      short(r) +
      ', nudges ' +
      (r && r.nudges) +
      ', loaded ' +
      (r && r.loaded) +
      ', ' +
      ids.length +
      ' on screen at first)',
  );
  await ctx.close();
});

/* B86 (#155): a backfill's stops 100 back, past a request that hangs with a loading spinner at the top until the list
   is nudged: helper 4.9 nudged only with no spinner, so it waited out the stall and failed; it now nudges whenever
   nothing new loads for topMs before the anchor, spinner or not */
sim('E: a backfill outlasts a request that hangs with a spinner until nudged', { s: 30 }, async b => {
  const { ctx, p } = await fresh(b);
  await mode(p, { spinpause: '60000' }, 140);
  const stops = ['mid.$mock37', 'mid.$mock36', 'mid.$mock35'];
  const t0 = Date.now();
  const r = await bridge(p, 'scan', { stops, base: 37, old: 50, topMs: 2000, stallMs: 8000 });
  ok(
    r && !r.err && r.nudges >= 1 && r.win === 102,
    'E: a backfill past a request that hangs with a spinner nudges and finds its stops 100 back in ' +
      Math.round((Date.now() - t0) / 1000) +
      ' s (' +
      short(r) +
      ', nudges ' +
      (r && r.nudges) +
      ')',
  );
  await ctx.close();
});

/* ---------- F: Reply on photo-only messages (More actions) and the opt-in post command ---------- */
/* fresh() plus the composer's state, waitTip() (the state once the jump's tip is done) and the reply the cases post */
const freshF = async b => {
  const { ctx, p } = await fresh(b);
  const state = () =>
    p.evaluate(() => ({
      sent: window.mockSent.slice(),
      box: document.querySelector('#box').innerText.trim(),
      bar: document.querySelector('#replybar').hidden ? '' : document.querySelector('#replybar').innerText,
      hash: location.hash,
      tip: (document.getElementById('mcjump-tip') || {}).textContent || '',
      res: window.__mcJumpRes || null,
    }));
  const waitTip = async () => {
    for (let k = 0; k < 60; k++) {
      await p.waitForTimeout(250);
      const s = await state();
      if (s.res && s.res.state !== 'running') return s;
    }
    return state();
  };
  const row = { mid: 'mid.$mock110', to: 'Ana', snip: 'Message number 110 about trail shoes', text: 'Sounds good' };
  return { ctx, p, state, waitTip, row };
};
sim('F: jump{reply} through More actions or the Reply button', async b => {
  const { ctx, p, state, waitTip } = await freshF(b);
  // jump{reply} on a photo-only message: its toolbar has no Reply button, so it goes through More actions -> Reply
  await mode(p, {});
  await bridge(p, 'jump', { mid: 'mid.$mock100', reply: true });
  let s = await waitTip();
  ok(
    /reply box is ready/.test(s.tip) && (s.res || {}).via === 'menu' && /^Replying to Ana\nPhoto/.test(s.bar),
    'F: jump{reply} on a photo-only message opens Reply through More actions (' + JSON.stringify([s.tip, s.bar]) + ')',
  );
  await mode(p, {});
  await bridge(p, 'jump', { mid: 'mid.$mock110', reply: true });
  s = await waitTip();
  ok(
    /reply box is ready/.test(s.tip) &&
      (s.res || {}).via === 'button' &&
      /^Replying to Ana\nMessage number 110/.test(s.bar),
    'F: jump{reply} on a text message still uses its Reply button (' + JSON.stringify([s.tip, (s.res || {}).via]) + ')',
  );
  await ctx.close();
});
sim('F: More actions menus without Reply, or left open', async b => {
  const { ctx, p, state, waitTip, row } = await freshF(b);
  let s;
  // review #5: a More actions menu without Reply is closed again, and a menu left open elsewhere is never used
  await mode(p, { noreplymenu: '1' });
  await bridge(p, 'jump', { mid: 'mid.$mock100', reply: true });
  s = await waitTip();
  let menus = await p.evaluate(() => document.querySelectorAll('[role="menu"]').length);
  ok(
    /found it/.test(s.tip) && !menus && !s.bar,
    'F: a More actions menu with no Reply: jump says "found it" and closes the menu (' +
      JSON.stringify([s.tip, menus]) +
      ')',
  );
  await mode(p, { stalemenu: '1' });
  await p.evaluate(() => {
    const e = document.querySelector('[data-message-id="mid.$mock110"]');
    e.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
    e.querySelector('[aria-label="More actions"]').click(); /* #110's menu, with Reply, left open */
  });
  await bridge(p, 'jump', { mid: 'mid.$mock100', reply: true });
  s = await waitTip();
  ok(
    /reply box is ready/.test(s.tip) && /^Replying to Ana\nPhoto/.test(s.bar),
    "F: with another message's menu still open, jump uses the menu it opened (" + JSON.stringify(s.bar) + ')',
  );
  await ctx.close();
});
sim('F: post not opted in', async b => {
  const { ctx, p, state, waitTip, row } = await freshF(b);
  let s;
  // not opted in: refused before anything happens
  await mode(p, {});
  let r = await bridge(p, 'post', row);
  s = await state();
  ok(
    r && r.sent === false && r.err === 'not-opted-in' && !r.entered && !s.sent.length && !s.bar && !s.box,
    'F: post without helperPost:true is refused; no Reply opened, nothing typed or sent (' + JSON.stringify(r) + ')',
  );
  r = await bridge(p, 'post', Object.assign({}, row, { helperPost: 'true' }));
  ok(r && r.err === 'not-opted-in', 'F: post with helperPost:"true" (not the boolean) is refused too');
  await ctx.close();
});
sim('F: post: bar names someone else', async b => {
  const { ctx, p, state, waitTip, row } = await freshF(b);
  let s, r;
  // the "Replying to" bar names someone else: refused, nothing typed or sent
  await mode(p, {});
  r = await bridge(p, 'post', Object.assign({}, row, { to: 'Ben', helperPost: true }));
  s = await state();
  ok(
    r && r.err === 'wrong-reply-target' && !r.entered && r.barClosed && !s.bar && !s.sent.length && !s.box,
    'F: post refuses when "Replying to" names someone else; nothing typed or sent, the reply bar closed (' +
      JSON.stringify([r, s.bar]) +
      ')',
  );
  await ctx.close();
});
sim('F: post: bar shows another message', async b => {
  const { ctx, p, state, waitTip, row } = await freshF(b);
  let s, r;
  // the right person but a different message (snip doesn't match)
  await mode(p, {});
  r = await bridge(p, 'post', Object.assign({}, row, { snip: 'Message number 105 about', helperPost: true }));
  s = await state();
  ok(
    r && r.err === 'wrong-reply-target' && r.barClosed && !s.bar && !s.sent.length,
    'F: post refuses when the reply bar shows a different message, and closes the bar (' +
      JSON.stringify(r && r.detail) +
      ')',
  );
  await ctx.close();
});
sim('F: post: box already has text', async b => {
  const { ctx, p, state, waitTip, row } = await freshF(b);
  let s, r;
  // a box that already holds text
  await mode(p, {});
  await p.evaluate(async () => {
    document.querySelector('#box').focus();
    await new Promise(z => setTimeout(z, 120));
    document.execCommand('insertText', false, 'draft');
  });
  r = await bridge(p, 'post', Object.assign({}, row, { helperPost: true }));
  s = await state();
  ok(
    r && r.err === 'box-not-empty' && !s.sent.length && s.box === 'draft' && !s.bar,
    "F: post refuses when the box already has text (the user's draft), leaves it and opens no Reply (" +
      JSON.stringify(r) +
      ')',
  );
  await ctx.close();
});
sim('F: post: shift+Enter taken as Enter', async b => {
  const { ctx, p, state, waitTip, row } = await freshF(b);
  let s, r;
  // review #1: Messenger reads a scripted shift+Enter as Enter: the first line goes out. Never "nothing sent".
  await mode(p, { shiftsends: '1' });
  r = await bridge(p, 'post', Object.assign({}, row, { text: 'First line\nSecond line', helperPost: true }));
  await waitFor(p, () => window.mockSent.length > 0);
  s = await state();
  ok(
    r &&
      r.sent === false &&
      r.err === 'unconfirmed' &&
      r.entered === true &&
      r.partial === true &&
      s.sent.length === 1 &&
      s.sent[0].text === 'First line',
    'F: a shift+Enter taken as Enter sent the first line: post says "unconfirmed" with entered, never a retryable error (' +
      JSON.stringify([r, s.sent]) +
      ')',
  );
  await ctx.close();
});
sim('F: post: bar moves while typing', async b => {
  const { ctx, p, state, waitTip, row } = await freshF(b);
  let s, r;
  // review #6: the reply bar moves to another message while typing: caught before Enter, nothing sent, all tidied
  await mode(p, { retarget: '1' });
  r = await bridge(p, 'post', Object.assign({}, row, { helperPost: true }));
  s = await state();
  ok(
    r && r.err === 'wrong-reply-target' && r.stage === 'enter' && r.cleared && r.barClosed && !s.sent.length && !s.box,
    'F: a reply bar that moves while typing is caught just before Enter; nothing sent, box cleared, bar closed (' +
      JSON.stringify(r) +
      ')',
  );
  await ctx.close();
});
/* B103 (#202, helper 5.5): a photo reply's bar. Live it reads "Replying to <name>" and "Image", with no thumbnail, and a
   1x1 px screen-reader live region can keep a stale "Replying to <name>" after the bar is gone. The row's snip is
   "[photo]" or Messenger's own attachment text; the check is the name and an attachment word, and the same bar text
   at the first check and right before Enter. */
sim('B103: post replies to a photo-only message whatever its snip says', { s: 30 }, async b => {
  const { ctx, p, state, row } = await freshF(b);
  const photoRow = Object.assign({}, row, { mid: 'mid.$mock100', to: 'Ana', text: 'Looks great', helperPost: true });
  for (const snip of [
    'One image attached',
    '3 images attached',
    'One image attached, titled Happy Dance GIF',
    'One image attached, titled Happy Dance GIF that goes on and on past the cut the page makes at 120 charac…',
    '[photo]',
  ]) {
    await mode(p, { barimage: '1' });
    const r = await bridge(p, 'post', Object.assign({}, photoRow, { snip }));
    const s = await state();
    ok(
      r &&
        r.sent === true &&
        s.sent.length === 1 &&
        s.sent[0].to === 'mid.$mock100' &&
        s.sent[0].text === 'Looks great',
      'B103: snip "' + snip.slice(0, 40) + '": posted as a reply to #100 (' + JSON.stringify([r, s.sent]) + ')',
    );
  }
  /* a text snip that isn't in a photo's bar is still refused, and nothing is sent */
  await mode(p, { barimage: '1' });
  const rT = await bridge(p, 'post', Object.assign({}, photoRow, { snip: 'Is the blue tent still available?' }));
  const sT = await state();
  ok(
    rT && rT.err === 'wrong-reply-target' && rT.stage === 'check' && !sT.sent.length && rT.barClosed,
    'B103: a text snip that is not in the bar is refused at the first check (' + JSON.stringify(rT) + ')',
  );
  /* the bar of a text message never passes for a photo row: the first line after the name must be an attachment word */
  await mode(p, { barimage: '1' });
  const rX = await bridge(p, 'post', Object.assign({}, row, { snip: 'One image attached', helperPost: true }));
  const sX = await state();
  ok(
    rX &&
      rX.err === 'wrong-reply-target' &&
      rX.stage === 'check' &&
      /Message number 110/.test(rX.detail) &&
      !sX.sent.length,
    'B103: a photo row aimed at a text message is refused, and the detail quotes the bar (' + JSON.stringify(rX) + ')',
  );
  await ctx.close();
});
sim('B103: a bar that moves while a photo reply is typed is caught before Enter', async b => {
  const { ctx, p, state, row } = await freshF(b);
  /* the bar moves from photo-only #100 to Ana's text message #105 while typing: the name is still Ana's */
  await mode(p, { barimage: '1', retarget: '1' });
  const r = await bridge(
    p,
    'post',
    Object.assign({}, row, { mid: 'mid.$mock100', snip: '[photo]', text: 'Looks great', helperPost: true }),
  );
  const s = await state();
  ok(
    r && r.err === 'wrong-reply-target' && r.stage === 'enter' && r.cleared && r.barClosed && !s.sent.length && !s.box,
    'B103: the bar moved to another message by the same person: refused at stage enter, box cleared, nothing sent (' +
      JSON.stringify([r, s.sent]) +
      ')',
  );
  await ctx.close();
});
sim('B103: a stale copy of the bar in the page never counts', async b => {
  const { ctx, p, state, row } = await freshF(b);
  /* the bar closes on the first keystroke, as Cancel does; a 1x1 px live region still says "Replying to Ana" */
  await mode(p, { barimage: '1', srbar: '1', retarget: 'close' });
  const r = await bridge(
    p,
    'post',
    Object.assign({}, row, { mid: 'mid.$mock100', snip: '[photo]', text: 'Looks great', helperPost: true }),
  );
  const s = await state();
  const stale = await p.evaluate(() => (document.getElementById('srlive') || {}).textContent || '');
  ok(
    stale === 'Replying to Ana' &&
      r &&
      r.err === 'wrong-reply-target' &&
      !s.sent.length &&
      r.barClosed === true &&
      !s.box,
    'B103: the live region still says "Replying to Ana", the bar is gone: refused, nothing sent, box cleared (' +
      JSON.stringify([r, s.sent, stale]) +
      ')',
  );
  /* the same for a text row */
  await mode(p, { srbar: '1', retarget: 'close' });
  const rT = await bridge(p, 'post', Object.assign({}, row, { helperPost: true }));
  const sT = await state();
  ok(
    rT && rT.err === 'wrong-reply-target' && !sT.sent.length,
    'B103: a text row with only the stale copy left is refused too (' + JSON.stringify([rT, sT.sent]) + ')',
  );
  await ctx.close();
});
sim('F: post while a Reply link jumps', async b => {
  const { ctx, p, state, waitTip, row } = await freshF(b);
  let s, r;
  // review #6: a jump from a page Reply link is running: post refuses instead of racing it
  await mode(p, {});
  await p.evaluate(() => {
    location.hash = '#mcjump=' + encodeURIComponent('mid.$mock40');
  });
  await waitFor(p, () => !!document.documentElement.getAttribute('data-mc-jumping')); /* the jump has started */
  r = await bridge(p, 'post', Object.assign({}, row, { helperPost: true }));
  await p.waitForTimeout(500);
  s = await state();
  ok(
    r && r.err === 'jump-running' && !r.entered && !s.sent.length && !s.box,
    'F: a page Reply link still jumping: post refuses with "jump-running", nothing typed (' + JSON.stringify(r) + ')',
  );
  await ctx.close();
});
sim('F: a second post while one runs', { s: 18 }, async b => {
  const { ctx, p, state, waitTip, row } = await freshF(b);
  let s;
  // review #3: a second post while one runs: "post-running", never a second send; the first records its stage
  await mode(p, { trusted: '1' });
  const firstPost = p.evaluate(
    async args => {
      const id = 'firstpost';
      document.dispatchEvent(new CustomEvent('mc-cmd', { detail: JSON.stringify({ id, cmd: 'post', args }) }));
      let stages = [],
        r;
      for (let k = 0; k < 160; k++) {
        await new Promise(z => setTimeout(z, 150));
        r = JSON.parse(sessionStorage.getItem('mc_res_' + id) || 'null');
        if (r && r.running && r.stage && stages[stages.length - 1] !== r.stage) stages.push(r.stage);
        if (r && !r.running) break;
      }
      return { r, stages, post: JSON.parse(sessionStorage.getItem('mc_post') || 'null') };
    },
    Object.assign({}, row, { helperPost: true }),
  );
  await waitFor(p, () => !!sessionStorage.getItem('mc_res_firstpost')); /* the first post is running */
  const second = await bridge(p, 'post', Object.assign({}, row, { helperPost: true }));
  const fp = await firstPost;
  s = await state();
  ok(
    second && second.err === 'post-running' && !second.entered && !s.sent.length,
    'F: a second post while one is running is refused with "post-running" (' + JSON.stringify(second) + ')',
  );
  ok(
    fp.stages.join(',') === 'jump,enter' &&
      fp.post &&
      fp.post.stage === 'enter' &&
      fp.r &&
      fp.r.err === 'enter-not-accepted',
    'F: post records its stage in its result and in mc_post before each key (' +
      JSON.stringify([fp.stages, fp.post && fp.post.stage, fp.r && fp.r.err]) +
      ')',
  );
  await ctx.close();
});
sim('F: post a multi-line reply', async b => {
  const { ctx, p, state, waitTip, row } = await freshF(b);
  let s, r;
  // multi-line: paragraphs with shift+Enter between them, then Enter; returns sent and the new message id
  await mode(p, {});
  const text = 'First line\nSecond line\n\nFourth line, after a blank one';
  r = await bridge(p, 'post', Object.assign({}, row, { text, helperPost: true }));
  s = await state();
  const posted = await p.evaluate(id => {
    const e = document.querySelector('[data-message-id="' + CSS.escape(id || '') + '"]');
    return e ? e.innerText : null;
  }, r && r.mid);
  ok(
    r &&
      r.sent === true &&
      /^mid\.\$sent/.test(r.mid) &&
      s.sent.length === 1 &&
      s.sent[0].text === text &&
      s.sent[0].to === 'mid.$mock110' &&
      !s.box &&
      /^You replied to Ana\n/.test(posted || ''),
    'F: post types a multi-line reply (Lexical line breaks), sends it once as a reply to #110, returns sent + mid (' +
      JSON.stringify([r, s.sent]) +
      ')',
  );
  await ctx.close();
});
sim('F: post to a photo-only message', async b => {
  const { ctx, p, state, waitTip, row } = await freshF(b);
  let s, r;
  // a photo-only message: post goes through More actions as well
  await mode(p, {});
  r = await bridge(p, 'post', { mid: 'mid.$mock100', to: 'Ana', snip: '[photo]', text: 'Nice pack', helperPost: true });
  s = await state();
  ok(
    r && r.sent === true && r.via === 'menu' && s.sent.length === 1 && s.sent[0].to === 'mid.$mock100',
    'F: post replies to a photo-only message through More actions (' + JSON.stringify(r) + ')',
  );
  await ctx.close();
});
sim('F35: post tags people', { s: 15 }, async b => {
  const { ctx, p, state, row } = await freshF(b);
  let s, r;
  // two mentions, the second one picked with ArrowDown (Ben Brooks comes first in the list), sent as real mentions
  await mode(p, {});
  const text = 'Thanks @Ana Alvarez and @Ben Ortiz!';
  r = await bridge(
    p,
    'post',
    Object.assign({}, row, { text, mentions: ['Ben Ortiz', 'Ana Alvarez'], helperPost: true }),
  );
  s = await state();
  ok(
    r &&
      r.sent === true &&
      s.sent.length === 1 &&
      s.sent[0].text === text &&
      JSON.stringify(s.sent[0].tags) === '["@Ana Alvarez","@Ben Ortiz"]' &&
      JSON.stringify(r.tagged) === '["Ana Alvarez","Ben Ortiz"]' &&
      !r.missed.length,
    'F35: post types "@" and the name, picks the person in the mention list (ArrowDown when needed), Tab; both sent as mentions (' +
      JSON.stringify([r, s.sent]) +
      ')',
  );
  await mode(p, {});
  r = await bridge(
    p,
    'post',
    Object.assign({}, row, { text: 'Hi @Zed Zulu', mentions: ['Zed Zulu'], helperPost: true }),
  );
  s = await state();
  ok(
    r &&
      r.sent === true &&
      s.sent.length === 1 &&
      s.sent[0].text === 'Hi @Zed Zulu' &&
      !s.sent[0].tags.length &&
      JSON.stringify(r.missed) === '["Zed Zulu"]',
    'F35: a name the list does not offer goes out as plain "@Name", listed in missed (' +
      JSON.stringify([r, s.sent]) +
      ')',
  );
  await mode(p, {});
  r = await bridge(p, 'post', Object.assign({}, row, { text: 'Hey @Ben', mentions: ['Ben'], helperPost: true }));
  s = await state();
  ok(
    r && r.sent === false && r.err === 'mention-list-open' && r.cleared && !s.sent.length && !s.box && r.barClosed,
    'F35: the mention list still open before Enter (no exact match): refused, the box cleared, nothing sent (' +
      JSON.stringify([r, s]) +
      ')',
  );
  await ctx.close();
});
/* ---------- G1 (F25): Facebook groups, read only, on tests/mock/group.html and notifications.html ---------- */
const GROUP = '1000000000000001';
const gUrl = (path, q) => URL.replace(/messenger\.html$/, 'groups/' + GROUP + '/' + (path || '') + (q || ''));
const gOpen = async (p, path, q, modes = {}) => {
  await p.goto(gUrl(path, q));
  await p.evaluate(m => {
    localStorage.clear();
    for (const [k, v] of Object.entries(m)) localStorage.setItem('mock_' + k, v);
  }, modes);
  await p.goto(gUrl(path, q));
  await helperUp(p);
};
/* B68 (#93): helper 3.7 added a @grant (GIFs), so Tampermonkey runs it in its sandbox, where `window` is a proxy that
   an event's view refuses; every synthetic click and hover threw ("Failed to convert value to 'Window'"), blocking
   group reads and the reply and react menus. Here the helper runs the same way. */
sim('B68: the helper in Tampermonkey’s sandbox clicks and hovers', { s: 30 }, async b => {
  const { ctx, p } = await fresh(b, 'sandbox');
  await mode(p, {});
  await bridge(p, 'jump', { mid: 'mid.$mock100', reply: true });
  let res = null;
  for (let k = 0; k < 60; k++) {
    await p.waitForTimeout(250);
    res = await p.evaluate(() => window.__mcJumpRes || null);
    if (res && res.state !== 'running') break;
  }
  const bar = await p.evaluate(() =>
    document.querySelector('#replybar').hidden ? '' : document.querySelector('#replybar').innerText,
  );
  await gOpen(p, '', '?sorting_setting=CHRONOLOGICAL', { g_posts: '24' });
  const r = await bridge(p, 'groupFeed', { cap: 100 });
  ok(
    res &&
      res.via === 'menu' &&
      /^Replying to Ana/.test(bar) &&
      r &&
      !r.err &&
      r.stop === 'end' &&
      r.posts.length === 24,
    'B68: in the sandbox, jump{reply} opens Reply through More actions and groupFeed reads all 24 posts (' +
      JSON.stringify([
        res && { state: res.state, via: res.via, err: res.err },
        bar.slice(0, 30),
        r && { err: r.err, stop: r.stop, n: (r.posts || []).length },
      ]) +
      ')',
  );
  await ctx.close();
});
sim('G1: groupFeed', { s: 40 }, async b => {
  const { ctx, p } = await fresh(b);
  let r;
  // New posts, nothing known: every card read while on screen (virtualized), newest first, to the end; no click
  await gOpen(p, '', '?sorting_setting=CHRONOLOGICAL', { g_posts: '24' });
  r = await bridge(p, 'groupFeed', { cap: 100 });
  const want = await p.evaluate(() => window.mockPosts.map(x => [x.pid, x.count, x.photos.length, x.who]));
  const votes = await p.evaluate(() => window.mockVotes.length);
  ok(
    r &&
      r.sort === 'new' &&
      r.stop === 'end' &&
      r.group === GROUP &&
      JSON.stringify(r.posts.map(x => [x.pid, x.count, x.photos.length, x.who])) === JSON.stringify(want) &&
      r.posts.every(x => /ago$/.test(x.age) && /^Post \d+ about/.test(x.text)) &&
      r.changed.length === 24 &&
      !votes,
    'G1: groupFeed by New posts reads all 24 cards in order (ids by comment link, photo pcb or the time link after a pointer), counts, photos, authors, ages; no click in a post (polls untouched) (' +
      JSON.stringify(r && { n: r.posts.length, stop: r.stop, first: r.posts[0], votes }) +
      ')',
  );
  // New posts: stops at the first known post
  r = await bridge(p, 'groupFeed', { known: { [want[5][0]]: want[5][1] } });
  ok(
    r && r.stop === 'known' && r.posts.length === 6 && r.changed.length === 5,
    'G1: by New posts it stops at the first known post (' +
      JSON.stringify(r && [r.stop, r.posts.length, r.changed.length]) +
      ')',
  );
  // Recent activity: a post with 3 new comments comes first; 2 cards past the first unchanged known post it stops
  await gOpen(p, '', '?sorting_setting=RECENT_ACTIVITY', { g_posts: '24', g_bump: '9:3' });
  const all = await p.evaluate(() => window.mockPosts.map(x => [x.pid, x.count]));
  const known = Object.fromEntries(all.map(([pid, n]) => [pid, n]));
  known[all[9][0]] -= 3;
  r = await bridge(p, 'groupFeed', { known });
  ok(
    r &&
      r.sort === 'activity' &&
      r.stop === 'known' &&
      r.posts[0].pid === all[9][0] &&
      r.posts.length === 4 &&
      JSON.stringify(r.changed) === JSON.stringify([all[9][0]]),
    'G1: by Recent activity the bumped post comes first and is the only change; it stops 2 cards after the first unchanged one (' +
      JSON.stringify(r && [r.stop, r.posts.length, r.changed]) +
      ')',
  );
  // a first read of 1 day: posts are 1, 4, 7 … hours old, so it keeps the 8 posts of the last 24 hours
  await gOpen(p, '', '?sorting_setting=CHRONOLOGICAL', { g_posts: '24' });
  r = await bridge(p, 'groupFeed', { maxDays: 1, cap: 300 });
  ok(
    r && r.stop === 'age' && r.posts.length === 8,
    'G1: a first read with maxDays 1 stops at the first post older than a day, keeping 8 (' +
      JSON.stringify(r && [r.stop, r.posts.length]) +
      ')',
  );
  // catching up: known posts don't stop it or count toward the cap
  r = await bridge(p, 'groupFeed', {
    known: Object.fromEntries(want.slice(0, 6).map(x => [x[0], x[1]])),
    through: true,
    maxDays: 1,
    cap: 300,
  });
  ok(
    r && r.stop === 'age' && r.posts.length === 8 && r.changed.length === 2,
    'G1: through: true reads past the known posts to the age stop; only the 2 unknown ones are changes (' +
      JSON.stringify(r && [r.stop, r.posts.length, r.changed.length]) +
      ')',
  );
  r = await bridge(p, 'groupFeed', { cap: 5 });
  ok(
    r && r.stop === 'cap' && r.changed.length === 5,
    'G1: the cap stops it after 5 changed posts (' + JSON.stringify(r && r.stop) + ')',
  );
  await ctx.close();
});
sim('G1: groupPost', { s: 20 }, async b => {
  const { ctx, p } = await fresh(b);
  // post 4 has 6 comments (two with 2 replies) and 12 new ones: 18 top-level comments load 10 at a time
  await gOpen(p, 'posts/2000000000000004/', '', { g_posts: '10', g_bump: '4:12' });
  const r = await bridge(p, 'groupPost', {});
  const top = (r && r.comments.filter(c => !c.rid)) || [];
  const reps = (r && r.comments.filter(c => c.rid)) || [];
  const votes = await p.evaluate(() => window.mockVotes.length);
  const m4 = await p.evaluate(() => window.mockPosts[4]);
  const po = (r && r.post) || {};
  ok(
    po.pid === m4.pid &&
      po.who === m4.who &&
      po.uid === m4.uid &&
      po.text === m4.text &&
      po.age === '13 hours ago' &&
      po.more === false &&
      po.photos.length === 0 &&
      po.count === m4.count &&
      !votes,
    "B77: groupPost reads the open post's own author, uid, text, age (a pointer over its bare time link), photos (not a comment's) and count; the poll is untouched (" +
      JSON.stringify(r && r.post) +
      ')',
  );
  ok(
    r &&
      r.pid === '2000000000000004' &&
      r.sorted === 'newest' &&
      top.length === 18 &&
      reps.length === 4 &&
      reps.every(c => c.parent === c.cid && /^Reply \d to comment \d on post 4$/.test(c.text)) &&
      top.every(c => c.cid && c.who && /^Comment \d+ on post 4$/.test(c.text) && c.age) &&
      !votes,
    'G1: groupPost sorts Newest, loads all 18 comments by scrolling the dialog, opens "View 2 replies", and gives each reply its parent (' +
      JSON.stringify(r && { top: top.length, reps: reps.length, sorted: r.sorted, rep0: reps[0] }) +
      ')',
  );
  await ctx.close();
});
/* B96 (#184): with stored comments known, groupPost used to stop at the first one on screen, so a reply under an older
   comment, and older comments an earlier read missed, weren't read. It reads to the end of the comments whatever is
   stored (A), and with want (the notification's comment and reply ids) checks it read them, answering missing (C). */
sim('B96: groupPost reads past stored comments and checks the ids it was sent for', { s: 45 }, async b => {
  const { ctx, p } = await fresh(b);
  const M = { g_posts: '10', g_bump: '4:12' };
  await gOpen(p, 'posts/2000000000000004/', '', M);
  const all = await bridge(p, 'groupPost', {});
  const cs = (all && all.comments) || [];
  const tops = cs.filter(c => !c.rid).map(c => c.cid);
  const target = '5000000000004001'; /* reply 1 to comment 0, the oldest top-level comment */
  ok(
    cs.length === 22 && cs.some(c => c.rid === target),
    'B96 control: a read with nothing known has all 22, the reply under the oldest comment among them (' +
      cs.length +
      ')',
  );
  await gOpen(p, 'posts/2000000000000004/', '', M);
  let r = await bridge(p, 'groupPost', { known: tops });
  let got = (r && r.comments) || [];
  ok(
    got.length === 22 && got.some(c => c.rid === target),
    'B96: every top-level comment stored, the reply under the oldest is still read (read ' + got.length + ')',
  );
  await gOpen(p, 'posts/2000000000000004/', '', M);
  r = await bridge(p, 'groupPost', { known: [tops[0]] });
  got = (r && r.comments) || [];
  ok(
    got.length === 22,
    'B96: only the newest comment stored (an earlier partial read): all 22 read (read ' + got.length + ')',
  );
  const none = '5999999999999999';
  await gOpen(p, 'posts/2000000000000004/', '', M);
  r = await bridge(p, 'groupPost', { want: ['4000000000000400', target, none] });
  ok(
    r && JSON.stringify(r.missing) === JSON.stringify([none]) && r.comments.length === 22,
    'B96: want with the oldest comment, a reply under it and an id not on the post answers missing: only the last (' +
      JSON.stringify(r && r.missing) +
      ')',
  );
  await gOpen(p, 'posts/2000000000000004/', '', M);
  r = await bridge(p, 'groupPost', { run: 'b96', want: [target] });
  ok(
    r && JSON.stringify(r.missing) === '[]' && r.read === 22,
    'B96: with run, the summary answer carries missing too (' + JSON.stringify(r && [r.read, r.missing]) + ')',
  );
  /* comments that load slowly (1.6 s after the scroll): want keeps it going until the oldest comment is read */
  await gOpen(p, 'posts/2000000000000004/', '', Object.assign({ g_slow: '1600' }, M));
  r = await bridge(p, 'groupPost', { want: ['4000000000000400'] });
  ok(
    r && JSON.stringify(r.missing) === '[]' && r.comments.some(c => c.cid === '4000000000000400' && !c.rid),
    'B96: comments that load slowly: want keeps scrolling until the oldest comment it was sent for is read (' +
      JSON.stringify(r && [r.comments.length, r.missing]) +
      ')',
  );
  await ctx.close();
});
/* B77 (#128): a post known only from its comments or a notification is stored without author or text; opening it with
   groupPost fills it. The capture carries the open post's body (from the dialog's title when the profile_name marker
   isn't there), and a card this run's feed pass read wins over the dialog's read. */
sim('B77: groupPost puts the open post in the run buffer', { s: 25 }, async b => {
  const { ctx, p } = await fresh(b);
  const run = 'run' + Date.now();
  await gOpen(p, '', '?sorting_setting=CHRONOLOGICAL', { g_posts: '10', g_bump: '7:3', g_dlg_noname: '1' });
  const f = await bridge(p, 'groupFeed', { run, cap: 3 });
  const m = await p.evaluate(() => window.mockPosts);
  await p.goto(gUrl('posts/' + m[7].pid + '/'));
  await helperUp(p);
  const g7 = await bridge(p, 'groupPost', { run });
  await p.goto(gUrl('posts/' + m[1].pid + '/'));
  await helperUp(p);
  const g1 = await bridge(p, 'groupPost', { run });
  await p.goto(gUrl(''));
  await helperUp(p);
  await bridge(p, 'groupCapture', { run, group: GROUP });
  const cap = JSON.parse((await p.evaluate(() => window.__capText)) || 'null');
  const c7 = cap && cap.posts.find(x => x.pid === m[7].pid);
  const c1 = cap && cap.posts.find(x => x.pid === m[1].pid);
  ok(
    f &&
      f.read === 3 &&
      g7 &&
      g7.body === true &&
      g7.post === undefined &&
      g7.read === 3 &&
      g1 &&
      g1.body === true &&
      cap &&
      cap.posts.length === 4 &&
      c7 &&
      c7.who === m[7].who &&
      c7.uid === null &&
      c7.text === m[7].text &&
      /ago$/.test(c7.age) &&
      JSON.stringify(c7.photos) === JSON.stringify(m[7].photos) &&
      c7.count === m[7].count &&
      cap.comments[m[7].pid].length === 3 &&
      c1 &&
      c1.known === false &&
      c1.uid === m[1].uid,
    "B77: a post the feed didn't read reaches the capture with its author (from the dialog's title), text, age, its 2 photos and count; a card the feed read stays the feed's (" +
      JSON.stringify([f && f.read, g7 && g7.body, cap && cap.posts.length, c7, c1 && c1.known]) +
      ')',
  );
  await ctx.close();
});
/* B82 (#142): a post opened by its own address shows the group in its profile_name marker, the author's link beside it,
   and "<name>'s Post" as the dialog's title */
sim('B82: groupPost reads the author of a post opened by its address', { s: 15 }, async b => {
  const { ctx, p } = await fresh(b);
  await gOpen(p, 'posts/2000000000000004/', '', { g_posts: '10', g_dlg_group: '1' });
  let r = await bridge(p, 'groupPost', {});
  const m4 = await p.evaluate(() => window.mockPosts[4]);
  let po = (r && r.post) || {};
  ok(
    po.who === m4.who && po.uid === m4.uid && po.text === m4.text,
    "B82: the author is the post's own /user/ link outside the comments, not the group in profile_name (" +
      JSON.stringify(r && r.post) +
      ')',
  );
  await gOpen(p, 'posts/2000000000000004/', '', { g_posts: '10', g_dlg_group: '1', g_dlg_nouser: '1' });
  r = await bridge(p, 'groupPost', {});
  po = (r && r.post) || {};
  ok(
    po.who === m4.who && po.uid === null && po.text === m4.text,
    'B82: with no author link, the dialog\'s title "<name>\'s Post" gives the author, whatever its case (' +
      JSON.stringify(r && r.post) +
      ')',
  );
  await ctx.close();
});
/* G3a (F25, #131): groupComment posts an approved comment on a group's post, or a reply to a comment, on the mock's
   Lexical comment boxes. Post 4 (10 posts) has comments c0-c5 (4000000000000400-405); c0 has two replies, Cy Chen's
   (5000000000004000) and Dee Diaz's (5000000000004001), behind "View 2 replies"; c1 is Cy Chen's. */
const G3_PID = '2000000000000004';
const g3Args = o => Object.assign({ group: GROUP, pid: G3_PID, me: ['Sam Stone'], helperPost: true }, o);
const g3State = p =>
  p.evaluate(() => ({
    posted: window.mockComments.slice(),
    box: document.querySelector('[aria-label="Write a comment…"]').innerText.trim(),
    rboxes: [...document.querySelectorAll('.rbox')].map(b => [b.getAttribute('aria-label'), b.innerText.trim()]),
  }));
sim('G3-02, G3-05: groupComment posts a comment on a post and replies to comments', { s: 35 }, async b => {
  const { ctx, p } = await fresh(b);
  await gOpen(p, 'posts/' + G3_PID + '/', '', { g_posts: '10' });
  // G3-02: a comment on the post, through the post's own box; the group may be given as a list (its id or name)
  const r1 = await bridge(p, 'groupComment', g3Args({ group: ['gear.swap', GROUP], text: 'Is the stove still here?' }));
  let s = await g3State(p);
  ok(
    r1 &&
      r1.sent === true &&
      r1.rid === null &&
      r1.id === r1.cid &&
      r1.who === 'Sam Stone' &&
      s.posted.length === 1 &&
      s.posted[0].cid === r1.cid &&
      s.posted[0].rid === null &&
      s.posted[0].text === 'Is the stove still here?' &&
      !s.box,
    'G3-02: a comment on the post is typed in the post\'s "Write a comment…" box, posted with Enter, and confirmed by its new comment_id, by the user (' +
      JSON.stringify([r1, s]) +
      ')',
  );
  // G3-05: a reply to Cy Chen's comment: the reply box names Cy Chen, the reply goes under c1
  const r2 = await bridge(
    p,
    'groupComment',
    g3Args({ cid: '4000000000000401', to: 'Cy Chen', text: 'Thanks, sounds good' }),
  );
  s = await g3State(p);
  ok(
    r2 &&
      r2.sent === true &&
      r2.cid === '4000000000000401' &&
      /^59/.test(r2.rid) &&
      r2.id === r2.rid &&
      s.posted.length === 2 &&
      s.posted[1].to === 'Cy Chen' &&
      s.posted[1].cid === '4000000000000401' &&
      s.posted[1].text === 'Cy Chen Thanks, sounds good',
    "G3-05: a reply to a comment opens that comment's Reply, the box names Cy Chen (Facebook's mention, then the text), and the reply is confirmed by its reply_comment_id (" +
      JSON.stringify([r2, s.posted[1]]) +
      ')',
  );
  // G3-05: a reply to a reply behind "View 2 replies" (Dee Diaz's), two lines
  const r3 = await bridge(
    p,
    'groupComment',
    g3Args({ cid: '4000000000000400', rid: '5000000000004001', to: 'Dee Diaz', text: 'Two of them\nboth unused' }),
  );
  s = await g3State(p);
  ok(
    r3 &&
      r3.sent === true &&
      r3.cid === '4000000000000400' &&
      s.posted.length === 3 &&
      s.posted[2].to === 'Dee Diaz' &&
      s.posted[2].text === 'Dee Diaz Two of them\nboth unused',
    'G3-05: a reply to a reply is found by its reply_comment_id after "View 2 replies", names Dee Diaz, and keeps its line break (' +
      JSON.stringify([r3, s.posted[2]]) +
      ')',
  );
  // what groupPost reads next: the user's comments, by their name (the page marks them byYou)
  const g = await bridge(p, 'groupPost', {});
  const mine = ((g && g.comments) || []).filter(c => c.who === 'Sam Stone');
  ok(
    mine.length === 3 &&
      mine.some(c => c.cid === r1.cid && !c.rid && c.text === 'Is the stove still here?') &&
      mine.some(c => c.rid === r2.rid && c.parent === '4000000000000401'),
    "G3-02: the next groupPost reads the user's 3 new comments with their ids and text, so a refresh can settle them (" +
      JSON.stringify(mine) +
      ')',
  );
  await ctx.close();
});
sim('G3-03: groupComment never types on another post or group, or in a wrong box', { s: 30 }, async b => {
  const { ctx, p } = await fresh(b);
  await gOpen(p, 'posts/' + G3_PID + '/', '', { g_posts: '10' });
  const r = {};
  r.post = await bridge(p, 'groupComment', g3Args({ pid: '2000000000000005', text: 'Wrong post' }));
  r.group = await bridge(p, 'groupComment', g3Args({ group: '1000000000000009', text: 'Wrong group' }));
  r.optin = await bridge(p, 'groupComment', g3Args({ helperPost: undefined, text: 'Not opted in' }));
  r.args = await bridge(p, 'groupComment', g3Args({ cid: '4000000000000401', text: 'No to' }));
  r.gone = await bridge(p, 'groupComment', g3Args({ cid: '4000000000000499', to: 'Ana Alvarez', text: 'No such' }));
  let s = await g3State(p);
  ok(
    r.post.err === 'wrong-post' &&
      r.group.err === 'wrong-group' &&
      r.optin.err === 'not-opted-in' &&
      r.args.err === 'bad-args' &&
      r.gone.err === 'comment-not-found' &&
      Object.values(r).every(x => x.sent === false && x.entered === false) &&
      !s.posted.length &&
      !s.box &&
      !s.rboxes.length,
    'G3-03: another post (wrong-post), another group (wrong-group), no opt-in, no `to` for a reply, a comment not on the post: refused before anything is typed, nothing posted (' +
      JSON.stringify([Object.fromEntries(Object.entries(r).map(([k, v]) => [k, v.err])), s]) +
      ')',
  );
  // the user's own draft in the post's box is left as it is
  await p.evaluate(async () => {
    const box = document.querySelector('[aria-label="Write a comment…"]');
    box.focus();
    await new Promise(z => setTimeout(z, 150));
    document.execCommand('insertText', false, 'my draft');
  });
  const d = await bridge(p, 'groupComment', g3Args({ text: 'Over a draft' }));
  s = await g3State(p);
  ok(
    d.err === 'box-not-empty' && s.box === 'my draft' && !s.posted.length,
    "G3-03: a draft in the post's box: refused, the draft left as it is, nothing posted (" +
      JSON.stringify([d.err, s]) +
      ')',
  );
  // a reply box that names someone else: refused, nothing typed in it
  await gOpen(p, 'posts/' + G3_PID + '/', '', { g_posts: '10', g_wrongname: '1' });
  const w = await bridge(p, 'groupComment', g3Args({ cid: '4000000000000401', to: 'Cy Chen', text: 'To Cy' }));
  s = await g3State(p);
  ok(
    w.err === 'wrong-reply-target' &&
      !s.posted.length &&
      s.rboxes.length === 1 &&
      s.rboxes[0][0] === 'Reply to Dee Diaz' &&
      s.rboxes[0][1] === 'Dee Diaz',
    'G3-05: a reply box that names another person (Dee Diaz, not Cy Chen) is refused before typing; nothing posted (' +
      JSON.stringify([w, s]) +
      ')',
  );
  await ctx.close();
});
/* B72 (#103): something on facebook.com wiped the run buffer's localStorage key between a group read's commands. An
   installed helper (Tampermonkey storage, stubbed here over sessionStorage so it survives page loads) keeps the buffer
   when localStorage is cleared between groupFeed and groupPost; every command answers with the buffer's counts. */
sim('B72: the group run buffer survives localStorage being cleared', { s: 20 }, async b => {
  const { ctx, p } = await fresh(b);
  await ctx.addInitScript(() => {
    window.GM_getValue = (k, d) => sessionStorage.getItem('__gm_' + k) ?? d;
    window.GM_setValue = (k, v) => sessionStorage.setItem('__gm_' + k, v);
    window.GM_deleteValue = k => sessionStorage.removeItem('__gm_' + k);
  });
  const run = 'run' + Date.now();
  await gOpen(p, '', '?sorting_setting=CHRONOLOGICAL', { g_posts: '8' });
  const f = await bridge(p, 'groupFeed', { run });
  await p.evaluate(() => localStorage.clear());
  await p.goto(gUrl('posts/2000000000000004/'));
  await helperUp(p);
  const g = await bridge(p, 'groupPost', { run });
  await p.goto(gUrl(''));
  await helperUp(p);
  await bridge(p, 'groupCapture', { run, group: GROUP });
  const cap = JSON.parse((await p.evaluate(() => window.__capText)) || 'null');
  const left = await p.evaluate(r => sessionStorage.getItem('__gm_mc_g_' + r), run);
  ok(
    f &&
      f.buf &&
      f.buf.store === 'gm' &&
      f.buf.posts === 8 &&
      g &&
      g.buf.posts === 8 &&
      g.buf.comments === g.read &&
      cap &&
      cap.posts.length === 8 &&
      cap.comments['2000000000000004'].length === g.read &&
      left === null,
    'B72: with Tampermonkey storage the buffer keeps all 8 posts after localStorage is cleared, each answer carries the counts, and groupCapture empties it (' +
      JSON.stringify([f && f.buf, g && g.buf, cap && cap.posts.length, left]) +
      ')',
  );
  await ctx.close();
});
sim('G1: a run buffer and groupCapture', { s: 25 }, async b => {
  const { ctx, p } = await fresh(b);
  const run = 'run' + Date.now();
  await gOpen(p, '', '?sorting_setting=CHRONOLOGICAL', { g_posts: '8' });
  const f = await bridge(p, 'groupFeed', { run });
  await p.goto(gUrl('posts/2000000000000004/'));
  await helperUp(p);
  const g = await bridge(p, 'groupPost', { run });
  await p.goto(URL.replace(/messenger\.html$/, 'notifications/'));
  await helperUp(p);
  const n = await bridge(p, 'notifs', { run });
  await p.goto(gUrl(''));
  await helperUp(p);
  const c = await bridge(p, 'groupCapture', { run, group: GROUP });
  const cap = JSON.parse((await p.evaluate(() => window.__capText)) || 'null');
  const shaOk = await p.evaluate(async cp => {
    const body = JSON.stringify({ posts: cp.posts, comments: cp.comments, notifs: cp.notifs });
    const d = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(body));
    return [...new Uint8Array(d)].map(x => x.toString(16).padStart(2, '0')).join('') === cp.sha;
  }, cap);
  const left = await p.evaluate(r => localStorage.getItem('mc_g_' + r), run);
  ok(
    f &&
      !f.posts &&
      f.read === 8 &&
      Object.keys(f.counts).length === 8 &&
      g &&
      !g.comments &&
      g.read > 0 &&
      n &&
      !n.items &&
      n.read === 6 &&
      JSON.stringify(n.groups.sort()) === JSON.stringify(['1000000000000001', '1000000000000002']) &&
      cap &&
      cap.kind === 'mc-gcapture' &&
      cap.group === GROUP &&
      cap.posts.length === 8 &&
      cap.comments['2000000000000004'].length === g.read &&
      cap.notifs.length > 0 &&
      cap.notifs.every(x => x.group === GROUP) &&
      shaOk &&
      c.posts === 8 &&
      left === null &&
      (await p.$('#__copy')) !== null,
    "G1: with run, the commands answer with summaries only and keep the text in a buffer; groupCapture makes one checked capture (this group's notifications) behind COPY CAPTURE and clears the buffer (" +
      JSON.stringify({ f: f && [f.read, f.stop], g: g && g.read, n: n && n.groups, c }) +
      ')',
  );
  await ctx.close();
});
sim('G1: notifs', { s: 12 }, async b => {
  const { ctx, p } = await fresh(b);
  await p.goto(URL.replace(/messenger\.html$/, 'notifications/'));
  await helperUp(p);
  let r = await bridge(p, 'notifs', {});
  ok(
    r &&
      r.items.length === 6 &&
      r.items[0].kind === 'group_comment_mention' &&
      r.items[0].group === GROUP &&
      r.items[0].post === '2000000000000000' &&
      r.items[0].unread === true &&
      r.items[2].reply === '5000000000000002' &&
      r.items[3].group === null &&
      r.items[5].group === '1000000000000002',
    'G1: notifs reads the first six: kind (notif_t), group, post (post_id), comment and reply ids, unread (' +
      JSON.stringify(r && r.items.slice(0, 3)) +
      ')',
  );
  r = await bridge(p, 'notifs', { since: '6999999999999991', more: 3 });
  const opened = await p.evaluate(() => window.mockOpened.length);
  ok(
    r && r.reachedSince && r.items.length === 9 && !opened,
    'G1: notifs presses "See previous notifications" until the last one seen (9 newer), and never opens an item (' +
      JSON.stringify(r && [r.items.length, r.reachedSince, opened]) +
      ')',
  );
  await ctx.close();
});
/* B97 (#185): Facebook moves an updated, aggregated notification back to the top with its old notif_id, so one cursor
   (`since`) flipped between items, re-read old ones and cut off new ones under a re-topped cursor. notifs keeps a set
   of seen keys (the id and the text without "Unread" and the age): an item is new when its key isn't in the set. */
sim('B97: notifs keeps a set of seen keys', { s: 20 }, async b => {
  const { ctx, p } = await fresh(b);
  const NU = URL.replace(/messenger\.html$/, 'notifications/');
  await p.goto(NU);
  await helperUp(p);
  const id = n => String(7000000000000000 - n);
  /* a re-top: the item moves to the top of the list, keeping its notif_id (and, with text, saying something new) */
  const retop = (n, text) =>
    p.evaluate(
      ([i, text]) => {
        const li = Array.from(document.querySelectorAll('[role="listitem"]')).find(x =>
          x.innerHTML.includes('notif_id=' + i + '&'),
        );
        if (text) Array.from(li.querySelector('a').childNodes).find(x => x.nodeType === 3).textContent = text + ' ';
        li.parentNode.prepend(li);
      },
      [id(n), text || ''],
    );
  /* a brand-new notification arrives on top */
  const arrive = (nid, text) =>
    p.evaluate(
      ([nid, text]) => {
        const li = document.createElement('div');
        li.setAttribute('role', 'listitem');
        const a = document.createElement('a');
        a.setAttribute(
          'href',
          '/groups/1000000000000001/?post_id=2000000000000099&comment_id=4000000000009900&notif_id=' +
            nid +
            '&notif_t=group_post_comment&ref=notif',
        );
        a.append(document.createTextNode(text + ' '));
        const t = document.createElement('span');
        t.textContent = '1m';
        a.append(t);
        li.append(a);
        document.getElementById('list').prepend(li);
      },
      [nid, text],
    );
  const ids = r => ((r && r.items) || []).map(x => x.id.slice(-2)).join(',');
  /* the first run after the update: no set yet, no since: all six are new, and the answer seeds the set */
  const r1 = await bridge(p, 'notifs', { more: 0 });
  ok(
    r1 && r1.items.length === 6 && Array.isArray(r1.seen) && r1.seen.length === 6 && r1.seen[0].startsWith(id(0) + ':'),
    'B97: with no seen set, notifs reads as before and answers the keys it read as seen (' +
      JSON.stringify(r1 && [r1.items.length, r1.seen]) +
      ')',
  );
  let seen = r1.seen;
  const run = async () => {
    const r = await bridge(p, 'notifs', { seen, more: 3 });
    if (r && r.seen) seen = r.seen;
    return r;
  };
  await retop(4);
  const r2 = await run();
  await retop(2);
  const r3 = await run();
  await retop(4);
  const r4 = await run();
  ok(
    r2 && r3 && r4 && !r2.items.length && !r3.items.length && !r4.items.length && r4.reachedSince === true,
    'B97: an item already read and re-topped with the same text is never new again (the live flip) (' +
      [ids(r2), ids(r3), ids(r4)].join(' / ') +
      ')',
  );
  await arrive(id(-1), 'Ana Alvarez commented on a post in Gear Swap.');
  await retop(4);
  const r5 = await run();
  ok(
    r5 && ids(r5) === '01' && r5.seen.some(k => k.startsWith(id(-1) + ':')) && seen.length === 7,
    'B97: a new item under a re-topped one is read, and joins the set (' + ids(r5) + ', ' + seen.length + ')',
  );
  /* B: a re-top that says something new ("and 2 others") is new; reading it (Unread gone) changes nothing */
  await retop(3, 'Dee Diaz and 2 others sent you a friend request.');
  const r6 = await run();
  await p.evaluate(() =>
    document.querySelectorAll('[role="listitem"] a span').forEach(s => s.textContent === 'Unread' && s.remove()),
  );
  const r7 = await run();
  ok(
    r6 && ids(r6) === '97' && /and 2 others/.test(r6.items[0].text) && r7 && !r7.items.length,
    'B97: an item re-topped with new text is new once; the same items read (no "Unread") are not (' +
      [ids(r6), ids(r7)].join(' / ') +
      ')',
  );
  /* paging: keeps pressing "See previous notifications" while the last item loaded isn't in the set */
  await p.goto(NU);
  await helperUp(p);
  const full = await bridge(p, 'notifs', { more: 2 });
  await p.goto(NU);
  await helperUp(p);
  const r8 = await bridge(p, 'notifs', { seen: full.seen.slice(6), more: 3 });
  const shown = await p.evaluate(() => document.querySelectorAll('[role="listitem"]').length);
  ok(
    full &&
      full.items.length === 18 &&
      r8 &&
      r8.items.length === 6 &&
      shown === 12 &&
      r8.reachedSince === true &&
      r8.seen.length === 18,
    'B97: with the first six unseen, notifs pages once to reach a seen item, answers the six, and keeps the old keys (' +
      JSON.stringify(r8 && [r8.items.length, shown, r8.seen.length]) +
      ')',
  );
  /* the set keeps the newest 50: this read's keys first */
  const old = Array.from({ length: 60 }, (_, k) => '1' + k + ':x');
  await p.goto(NU);
  await helperUp(p);
  const r9 = await bridge(p, 'notifs', { seen: old.concat(full.seen), more: 0, run: 'b97' });
  ok(
    r9 && r9.read === 0 && r9.seen.length === 50 && r9.seen[0] === full.seen[0] && r9.seen[6] === old[0],
    'B97: the set answered keeps 50 keys, this read first (' + JSON.stringify(r9 && [r9.read, r9.seen.length]) + ')',
  );
  /* seeding from since (the first run after the update, with notifSeenTo stored): since cuts as before, every key
     read seeds the set; with run, want lists each post's comment and reply ids */
  await p.goto(NU);
  await helperUp(p);
  const r10 = await bridge(p, 'notifs', { since: id(3), more: 3, run: 'b97b' });
  ok(
    r10 &&
      r10.read === 3 &&
      r10.reachedSince === true &&
      r10.seen.length === 6 &&
      JSON.stringify(r10.want['2000000000000002']) === JSON.stringify(['4000000000000002', '5000000000000002']),
    'B97: since still cuts when there is no set, and seeds it with every key read; want gives the ids per post (' +
      JSON.stringify(r10 && [r10.read, r10.seen.length, r10.want]) +
      ')',
  );
  await ctx.close();
});
sim('F36: post with photos', { s: 20 }, async b => {
  const { ctx, p, state, row } = await freshF(b);
  let s, r;
  /* Claude attaches the photos while post waits at stage "attach" (Chrome's file upload in real runs) */
  const attachWhenAsked = async files => {
    for (let k = 0; k < 80; k++) {
      await p.waitForTimeout(250);
      const st = await p.evaluate(() => JSON.parse(sessionStorage.getItem('mc_post') || 'null'));
      if (st && st.stage === 'attach') break;
    }
    await p.setInputFiles(
      '#attach',
      files.map(n => ({ name: n, mimeType: 'image/jpeg', buffer: Buffer.from('jpeg ' + n) })),
    );
  };
  await mode(p, {});
  let run = bridge(p, 'post', Object.assign({}, row, { text: 'Here it is', photos: 2, helperPost: true }));
  await attachWhenAsked(['a.jpg', 'b.jpg']);
  r = await run;
  s = await state();
  ok(
    r && r.sent === true && s.sent.length === 1 && s.sent[0].photos === 2 && s.sent[0].text === 'Here it is' && !s.box,
    'F36: post waits at "attach" until both photos show, then types and sends them with the text (' +
      JSON.stringify([r, s.sent]) +
      ')',
  );
  await mode(p, {});
  run = bridge(p, 'post', Object.assign({}, row, { text: '', photos: 1, helperPost: true }));
  await attachWhenAsked(['c.jpg']);
  r = await run;
  s = await state();
  ok(
    r && r.sent === true && s.sent.length === 1 && s.sent[0].photos === 1 && s.sent[0].text === '',
    'F36: a photo with no text is a reply too (' + JSON.stringify([r, s.sent]) + ')',
  );
  await mode(p, {});
  r = await bridge(p, 'post', Object.assign({}, row, { text: 'x', photos: 1, attachMs: 1500, helperPost: true }));
  s = await state();
  ok(
    r && r.sent === false && r.err === 'photos-not-attached' && !r.entered && r.barClosed && !s.sent.length && !s.box,
    'F36: photos that never show: refused, nothing typed or sent, the reply bar closed (' + JSON.stringify(r) + ')',
  );
  await ctx.close();
});
sim('F37: react', { s: 45 }, async b => {
  const { ctx, p } = await freshF(b);
  const mid = 'mid.$mock110';
  const lab = () =>
    p.evaluate(m => {
      const e = document.querySelector('[data-message-id="' + CSS.escape(m) + '"] .rx');
      return {
        label: e ? e.getAttribute('aria-label') : '',
        mine: window.mockMyRx[m] || null,
        open: document.querySelectorAll('[role="menu"],[role="dialog"]').length,
      };
    }, mid);
  let r, s;
  await mode(p, { rx: '110:❤️' });
  r = await bridge(p, 'react', { mid, emoji: '👍' });
  s = await lab();
  ok(
    r && r.err === 'not-approved' && !s.mine,
    'F37: react without approved:true is refused, nothing clicked (' + JSON.stringify(r) + ')',
  );
  r = await bridge(p, 'react', { mid, emoji: '👍', approved: true });
  s = await lab();
  ok(
    r &&
      r.done === true &&
      r.via === 'menu' &&
      s.mine === '👍' &&
      /^2 reactions with ❤️ and 👍/.test(s.label) &&
      !s.open,
    'F37: react picks 👍 in the reactions menu and checks the message shows it (' + JSON.stringify([r, s]) + ')',
  );
  r = await bridge(p, 'react', { mid, emoji: '👍', approved: true });
  s = await lab();
  ok(
    r && r.done === true && r.already === true && s.mine === '👍' && !s.open,
    'F37: your reaction is already 👍: nothing clicked (a second click would remove it), menu closed (' +
      JSON.stringify([r, s]) +
      ')',
  );
  r = await bridge(p, 'react', { mid, emoji: '🔥', search: 'fire', approved: true });
  s = await lab();
  ok(
    r && r.done === true && r.via === 'search' && r.replaced === '👍' && s.mine === '🔥' && !s.open,
    'F37: an emoji outside the menu and the picker is found by its search word, replacing yours (' +
      JSON.stringify([r, s]) +
      ')',
  );
  r = await bridge(p, 'react', { mid, emoji: '🙏', approved: true });
  s = await lab();
  ok(
    r && r.done === true && r.via === 'picker' && s.mine === '🙏',
    'F37: an emoji in the picker grid (' + JSON.stringify([r, s]) + ')',
  );
  r = await bridge(p, 'react', { mid, emoji: '🦄', search: 'unicorn', approved: true });
  s = await lab();
  ok(
    r && r.done === false && r.err === 'emoji-not-found' && s.mine === '🙏' && !s.open,
    'F37: an emoji Messenger does not offer: refused, nothing clicked, the picker closed (' +
      JSON.stringify([r, s]) +
      ')',
  );
  r = await bridge(p, 'react', { mid, emoji: '🙏', remove: true, approved: true });
  s = await lab();
  ok(
    r && r.done === false && r.err === 'not-in-menu' && s.mine === '🙏' && !s.open,
    "F38: removing an emoji that isn't in the reaction menu (Messenger marks yours only there): refused, nothing clicked (" +
      JSON.stringify([r, s]) +
      ')',
  );
  r = await bridge(p, 'react', { mid, emoji: '💙', approved: true });
  r = await bridge(p, 'react', { mid, emoji: '💙', remove: true, approved: true });
  s = await lab();
  ok(
    r && r.done === true && r.removed === true && !s.mine && /^1 reaction with ❤️;/.test(s.label) && !s.open,
    'F38: remove:true clicks your 💙 again, and the message drops it (' + JSON.stringify([r, s]) + ')',
  );
  r = await bridge(p, 'react', { mid, emoji: '💙', remove: true, approved: true });
  s = await lab();
  ok(
    r && r.done === true && r.already === true && !r.removed && !s.mine && !s.open,
    'F38: removing a reaction that is not yours (any more) clicks nothing (' + JSON.stringify([r, s]) + ')',
  );
  /* B79: the picker's emoji ignore a bare .click(); the count is checked, then who reacted */
  const at = m =>
    p.evaluate(m => {
      const e = document.querySelector('[data-message-id="' + CSS.escape(m) + '"] .rx');
      return { label: e ? e.getAttribute('aria-label') : '', mine: window.mockMyRx[m] || null };
    }, m);
  await mode(p, { rx: '112:❤️', pickptr: '1' });
  r = await bridge(p, 'react', { mid: 'mid.$mock112', emoji: '❤️', search: 'heart', approved: true });
  s = await at('mid.$mock112');
  ok(
    r && r.done === true && r.via === 'search' && s.mine === '❤️' && /^2 reactions with ❤️;/.test(s.label),
    'B79: an emoji found by search in the picker gets a real click (pointer and mouse events), and it lands (' +
      JSON.stringify([r, s]) +
      ')',
  );
  await mode(p, { rx: '112:❤️', picknone: '1' });
  r = await bridge(p, 'react', { mid: 'mid.$mock112', emoji: '😍', approved: true });
  s = await at('mid.$mock112');
  ok(
    r && r.done === false && r.err === 'not-added' && !s.mine && /^1 reaction with ❤️;/.test(s.label),
    'B79: a click that did nothing: the who-reacted list holds every reaction and none is yours, so not-added (' +
      JSON.stringify([r, s]) +
      ')',
  );
  r = await bridge(p, 'react', { mid: 'mid.$mock114', emoji: '😍', approved: true });
  s = await at('mid.$mock114');
  ok(
    r && r.err === 'not-added' && !s.mine && !s.label,
    'B79: a message with no reactions at all after the click: not-added (' + JSON.stringify([r, s]) + ')',
  );
  await mode(p, { rx: '112:❤️', picknone: '1', rxnodlg: '1' });
  r = await bridge(p, 'react', { mid: 'mid.$mock112', emoji: '😍', approved: true });
  ok(
    r && r.err === 'unconfirmed',
    'B79: the who-reacted list does not open: it stays unconfirmed (' + JSON.stringify(r) + ')',
  );
  await ctx.close();
});
/* B67: who reacted. In the window #100-#119: #105 replies to you (Ben Brooks 👍, you 👍🏽), #111 asks a question (Cy
   Chen 😂, you 👍), #117 names you ("Sam", passed as me), #113 has a ❤️ but none of those, so only its count is kept */
const RXW_MODE = {
  rx: '105:👍,111:😂,113:❤️,117:👍',
  rxwho: JSON.stringify({ 105: 'Ben Brooks' }),
  myrx: '105:👍🏽,111:👍',
  ask: JSON.stringify({ 111: 'Is the trailhead lot open?', 117: 'Sam can bring the map' }),
  rxdecoy: '1',
  rxmore: '1',
};
const rxState = p =>
  p.evaluate(() => ({
    opened: window.__rxOpened,
    inside: window.__rxInside,
    open: document.querySelectorAll('.who').length,
    mine: Object.assign({}, window.mockMyRx),
  }));
sim('B67: who reacted', { s: 20 }, async b => {
  const { ctx, p, capOf } = await fresh(b);
  await mode(p, RXW_MODE);
  const r = await bridge(p, 'scan', { stops: STOPS99, base: 99, me: ['Sam'] });
  const s = await rxState(p);
  ok(
    r &&
      !r.err &&
      r.win === 20 &&
      JSON.stringify(r.rxw) === JSON.stringify({ want: 3, read: 3, noopen: 0, empty: 0, cap: false, stuck: false }) &&
      !r.warn.length,
    'B67: the scan reads who reacted on the three messages that reply to you, ask, or name you, with no warnings (' +
      JSON.stringify(r && [r.err, r.rxw, r.warn]) +
      ')',
  );
  ok(
    s.opened === 3 &&
      s.inside === 0 &&
      s.open === 0 &&
      s.mine['mid.$mock105'] === '👍🏽' &&
      s.mine['mid.$mock111'] === '👍',
    'B67: three "Message reactions" lists opened, each closed with Escape, nothing inside clicked, your reactions still there (' +
      JSON.stringify(s) +
      ')',
  );
  await bridge(p, 'capture', { base: 99 });
  const cap = await capOf();
  const at = i => cap.msgs.find(m => m.i === i) || {};
  ok(
    JSON.stringify(at(105).xw) ===
      JSON.stringify([
        ['Ben Brooks', '👍'],
        ['You', '👍🏽'],
      ]) &&
      JSON.stringify(at(111).xw) ===
        JSON.stringify([
          ['Cy Chen', '😂'],
          ['You', '👍'],
        ]) &&
      JSON.stringify(at(117).xw) === JSON.stringify([['Cy Chen', '👍']]),
    'B67: the capture carries who reacted (xw), your own row ("Click to remove") as You (' +
      JSON.stringify([105, 111, 117].map(i => at(i).xw)) +
      ')',
  );
  ok(
    at(113).x === '1 ❤️' && !at(113).xw && at(105).x === '2 👍 and 👍🏽' && cap.msgs.filter(m => m.xw).length === 3,
    'B67: a message with reactions that asks nothing of you keeps only its count (x) (' + JSON.stringify(at(113)) + ')',
  );
  ok(
    !/Dee Diaz|Ana Alvarez|😮|❤️/.test(JSON.stringify(cap.msgs.map(m => m.xw || []))),
    'B67: the hidden Notifications dialog (Dee Diaz 😮, Ana Alvarez ❤️) is never read',
  );
  await ctx.close();
});
/* B67 under Tampermonkey's sandbox (B68's mode): the list opens, is read and closes with Escape there too */
sim('B67: who reacted in Tampermonkey’s sandbox', { s: 20 }, async b => {
  const { ctx, p, capOf } = await fresh(b, 'sandbox');
  await mode(p, RXW_MODE);
  const r = await bridge(p, 'scan', { stops: STOPS99, base: 99, me: ['Sam'] });
  const s = await rxState(p);
  await bridge(p, 'capture', { base: 99 });
  const cap = await capOf();
  const at = i => cap.msgs.find(m => m.i === i) || {};
  ok(
    r &&
      !r.err &&
      r.rxw &&
      r.rxw.read === 3 &&
      !r.rxw.stuck &&
      s.opened === 3 &&
      s.inside === 0 &&
      s.open === 0 &&
      JSON.stringify(at(105).xw) ===
        JSON.stringify([
          ['Ben Brooks', '👍'],
          ['You', '👍🏽'],
        ]),
    'B67: in the sandbox the scan reads who reacted on all three, closes each list with Escape and clicks nothing inside (' +
      JSON.stringify([r && [r.err, r.rxw], s, at(105).xw]) +
      ')',
  );
  await ctx.close();
});
sim('B67: who reacted: the cap, a list that stays open, a list that never opens', { s: 30 }, async b => {
  const { ctx, p } = await fresh(b);
  await mode(p, RXW_MODE);
  let r = await bridge(p, 'scan', { stops: STOPS99, base: 99, me: ['Sam'], rxw: 2 });
  let s = await rxState(p);
  let info = await p.evaluate(
    () => Object.values(JSON.parse(sessionStorage.getItem('__mcsave')).info).filter(m => m.xw).length,
  );
  ok(
    r && !r.err && r.rxw.read === 2 && r.rxw.cap === true && s.opened === 2 && info === 2 && !r.warn.length,
    'B67: rxw caps the lists opened in a run (2 of 3, newest first) (' + JSON.stringify([r && r.rxw, s, info]) + ')',
  );
  r = await bridge(p, 'scan', { stops: STOPS99, base: 99, me: ['Sam'], rxw: 0 });
  s = await rxState(p);
  ok(
    r && !r.err && r.rxw.read === 0 && s.opened === 2,
    'B67: rxw 0 opens none (' + JSON.stringify([r && r.rxw, s]) + ')',
  );
  await mode(p, Object.assign({ rxstuck: '1' }, RXW_MODE));
  r = await bridge(p, 'scan', { stops: STOPS99, base: 99, me: ['Sam'] });
  s = await rxState(p);
  ok(
    r &&
      !r.err &&
      r.rxw.stuck === true &&
      r.rxw.read === 1 &&
      s.opened === 1 &&
      s.inside === 0 &&
      has(r.warn, "didn't close with Escape"),
    'B67: a list Escape does not close: the helper reads no more, clicks nothing inside, and warns (' +
      JSON.stringify([r && r.rxw, s, r && r.warn]) +
      ')',
  );
  await mode(p, Object.assign({ rxnodlg: '1' }, RXW_MODE));
  r = await bridge(p, 'scan', { stops: STOPS99, base: 99, me: ['Sam'] });
  s = await rxState(p);
  ok(
    r &&
      !r.err &&
      r.rxw.noopen === 3 &&
      r.rxw.read === 0 &&
      s.opened === 0 &&
      has(r.warn, "didn't open for 3 message(s)"),
    'B67: no list opens: the scan goes on, keeps the counts and warns (' +
      JSON.stringify([r && r.rxw, r && r.warn]) +
      ')',
  );
  await ctx.close();
});
/* B69: reactions added after a message was stored. The first run stored #0-#99; a refresh reads the window #100-#119
   and, with rxBack, the stored messages back to the catch-up marker again, newest first, carrying their reactions by
   Messenger id (rx) with the helper's digest of them (rxsum); rxIds are read by id, with who reacted. */
const STOPS119 = ['mid.$mock119', 'mid.$mock118', 'mid.$mock117']; /* nothing new in the 120-message mock */
const rxOf = (cap, i) => (cap.rx || []).find(e => e.m === 'mid.$mock' + i);
const rxIds = cap => (cap.rx || []).map(e => +e.m.replace('mid.$mock', ''));
const range = (a, b) => Array.from({ length: b - a + 1 }, (_, k) => a + k);
sim('B69: a late reaction on a stored message', { s: 30 }, async b => {
  const { ctx, p, capOf } = await fresh(b);
  await mode(p, {});
  let r = await bridge(p, 'scan', { stops: STOPS99, base: 99, rxBack: 30 });
  await bridge(p, 'capture', { base: 99 });
  let cap = await capOf();
  const sum0 = r && r.rx && r.rx.sum;
  ok(
    r &&
      !r.err &&
      r.win === 20 &&
      r.rx.back === 30 &&
      r.rx.read === 30 &&
      r.rx.cap === '' &&
      r.rx.n === 30 &&
      r.rx.same === false &&
      /^50:[0-9a-f]{16}$/.test(sum0) /* B95: #70-#99 read again and the 20 new: the next run reads all 50 again */ &&
      JSON.stringify(rxIds(cap)) === JSON.stringify(range(70, 99)) &&
      cap.rx.every(e => !e.x && !e.xw) &&
      cap.rxsum === sum0 &&
      cap.count === 20,
    'B69: rxBack 30 reads #70-#99 again (the anchor counts), oldest first, none with reactions yet, beside the 20 new (' +
      JSON.stringify(r && [r.err, r.win, r.rx]) +
      ')',
  );
  // #146: the same refresh as a photo backfill from #90 (base 89, #90-#99 stored: old 10) reads the same #70-#99 again,
  // from the window, and gets the same digest
  await mode(p, {});
  const rb = await bridge(p, 'scan', {
    stops: ['mid.$mock89', 'mid.$mock88', 'mid.$mock87'],
    base: 89,
    old: 10,
    rxBack: 30,
  });
  await bridge(p, 'capture', { base: 89 });
  const capB = await capOf();
  ok(
    rb &&
      !rb.err &&
      rb.win === 30 &&
      rb.rx.read === 30 &&
      rb.rx.sum === sum0 &&
      JSON.stringify(rxIds(capB)) === JSON.stringify(range(70, 99)) &&
      capB.count === 30,
    '#146: a backfill with old 10 reads #70-#99 again from its window, same digest (' +
      JSON.stringify(rb && [rb.err, rb.win, rb.rx]) +
      ')',
  );
  // later the owner gives #90 a 👍 and Ben reacts to #95: the next run's recheck carries both
  await mode(p, { myrx: '90:👍', rx: '95:😂' });
  r = await bridge(p, 'scan', { stops: STOPS99, base: 99, rxBack: 30, rxSum: sum0 });
  await bridge(p, 'capture', { base: 99 });
  cap = await capOf();
  const sum1 = r && r.rx && r.rx.sum;
  ok(
    r &&
      !r.err &&
      r.rx.same === false &&
      sum1 !== sum0 &&
      rxOf(cap, 90).x === '1 👍' &&
      rxOf(cap, 95).x === '1 😂' &&
      cap.rx.filter(e => e.x).length === 2 &&
      !cap.rx.some(e => e.xw) &&
      cap.msgs.every(m => m.i >= 100),
    'B69: a reaction added after #90 and #95 were stored is in the next capture’s rx, by id (' +
      JSON.stringify([rxOf(cap, 90), rxOf(cap, 95), r && r.rx]) +
      ')',
  );
  await mode(p, { myrx: '90:👍', rx: '95:😂' }); /* the capture blanked the page */
  // B95: the next run (#100-#119 now stored, rxBack 50 back to the same marker) reads the same 50 again
  r = await bridge(p, 'scan', { stops: STOPS119, base: 119, rxBack: 50, rxSum: sum1 });
  ok(
    r && !r.err && r.rx.same === true,
    'B69: the same reactions on the next run: same:true (' + JSON.stringify(r && r.rx) + ')',
  );
  // nothing new: with reactions that differ from the last stored ones, full captures them at once (no reload)
  await mode(p, { myrx: '110:👍' });
  r = await bridge(p, 'full', { stops: STOPS119, base: 119, rxBack: 30, rxSum: sum0, run: 'b69a' });
  cap = await capOf();
  ok(
    r &&
      r.stage === 'captured' &&
      r.rxOnly === true &&
      r.run === 'b69a' &&
      r.scan.win === 0 &&
      /^count 0 /.test(r.capture || '') &&
      cap.count === 0 &&
      JSON.stringify(rxIds(cap)) === JSON.stringify(range(90, 119)) &&
      rxOf(cap, 110).x === '1 👍',
    'B69: nothing new but a reaction changed: full captures the rx alone, with no reload or verify (' +
      JSON.stringify(r && [r.stage, r.rxOnly, r.capture, r.scan && r.scan.rx]) +
      ')',
  );
  const sum2 = r && r.scan && r.scan.rx.sum;
  await mode(p, { myrx: '110:👍' });
  r = await bridge(p, 'full', { stops: STOPS119, base: 119, rxBack: 30, rxSum: sum2, run: 'b69b' });
  ok(
    r && r.stage === 'scan' && !r.err && r.win === 0 && r.rx.same === true && !(await capOf()).rx,
    'B69: nothing new and the same reactions as last stored: no capture (' + JSON.stringify(r && [r.stage, r.rx]) + ')',
  );
  // a first run reads nothing again: nothing is stored
  await mode(p, {});
  r = await bridge(p, 'scan', { first: { count: 50 }, base: -1, rxBack: 30, rxIds: ['mid.$mock10'] });
  ok(
    r && !r.err && r.rx.read === 0 && r.rx.n === 0 && r.rx.ids.want === 1 && r.rx.ids.read === 0,
    'B69: a first scan rechecks nothing (' + JSON.stringify(r && r.rx) + ')',
  );
  await ctx.close();
});
sim('B69: the recheck’s cap keeps the newest', { s: 30 }, async b => {
  const { ctx, p, capOf } = await fresh(b);
  await mode(p, { rx: '50:👍,98:👍' });
  let r = await bridge(p, 'scan', { stops: STOPS99, base: 99, rxBack: 90, rxMax: 25 });
  await bridge(p, 'capture', { base: 99 });
  let cap = await capOf();
  ok(
    r &&
      !r.err &&
      r.rx.back === 90 &&
      r.rx.read === 25 &&
      r.rx.cap === 'max' &&
      JSON.stringify(rxIds(cap)) === JSON.stringify(range(75, 99)) &&
      rxOf(cap, 98).x === '1 👍' &&
      !rxOf(cap, 50),
    'B69: rxMax 25 of 90 asked: the newest 25 (#75-#99), cap "max" (' + JSON.stringify(r && r.rx) + ')',
  );
  await mode(p, { rx: '50:👍,98:👍' });
  r = await bridge(p, 'scan', { stops: STOPS99, base: 99, rxBack: 90, rxMs: 1 });
  await bridge(p, 'capture', { base: 99 });
  cap = await capOf();
  const ids = rxIds(cap);
  ok(
    r &&
      !r.err &&
      r.rx.cap === 'time' &&
      r.rx.read < 90 &&
      r.rx.read === ids.length &&
      ids[ids.length - 1] === 99 &&
      JSON.stringify(ids) === JSON.stringify(range(100 - ids.length, 99)),
    'B69: out of time: what loaded, newest first (#' + ids[0] + '-#99), cap "time" (' + JSON.stringify(r && r.rx) + ')',
  );
  await mode(p, { rx: '50:👍,98:👍' });
  r = await bridge(p, 'scan', { stops: STOPS99, base: 99, rxBack: 500, topMs: 600 });
  ok(
    r && !r.err && r.rx.read === 100 && r.rx.cap === 'top',
    'B69: rxBack past the start of the chat: all 100 stored, cap "top" (' + JSON.stringify(r && r.rx) + ')',
  );
  await ctx.close();
});
/* a recheck cut short by time: its digest covers the newest N it read ("N:hex"), so a later quiet run that reads at
   least N compares those and captures nothing, whatever the cap did; a change in the newest N still captures */
sim('B69: a time-capped recheck doesn’t capture on quiet runs', { s: 30 }, async b => {
  const { ctx, p } = await fresh(b);
  const M = { rx: '50:👍,98:👍' };
  await mode(p, M);
  let r = await bridge(p, 'scan', { stops: STOPS119, base: 119, rxBack: 90, rxMs: 1 });
  const sumT = r && r.rx && r.rx.sum;
  const n = sumT ? +sumT.split(':')[0] : 0;
  ok(
    r && !r.err && r.rx.cap === 'time' && n === r.rx.read && n > 0 && n < 90,
    'B69: the capped run’s digest names how many it read (' + JSON.stringify(r && r.rx) + ')',
  );
  await mode(p, M);
  r = await bridge(p, 'scan', { stops: STOPS119, base: 119, rxBack: 90, rxSum: sumT });
  ok(
    r && !r.err && r.rx.read === 90 && r.rx.same === true,
    'B69: a later run that reads more compares the newest ' +
      n +
      ': same, nothing to capture (' +
      JSON.stringify(r && r.rx) +
      ')',
  );
  await mode(p, M);
  r = await bridge(p, 'scan', { stops: STOPS119, base: 119, rxBack: 90, rxMs: 1, rxSum: sumT });
  ok(
    r && !r.err && (r.rx.read >= n ? r.rx.same === true : r.rx.same === false),
    'B69: capped again: same when it read at least ' + n + ', else it captures (' + JSON.stringify(r && r.rx) + ')',
  );
  await mode(p, Object.assign({ myrx: '119:👍' }, M));
  r = await bridge(p, 'scan', { stops: STOPS119, base: 119, rxBack: 90, rxSum: sumT });
  ok(
    r && !r.err && r.rx.same === false,
    'B69: a reaction in the newest ' + n + ' still captures (' + JSON.stringify(r && r.rx) + ')',
  );
  const older = 119 - n; /* just older than the newest n, inside the 90 asked for */
  await mode(p, { rx: '50:👍,98:👍,' + older + ':😂' });
  r = await bridge(p, 'scan', { stops: STOPS119, base: 119, rxBack: 90, rxSum: sumT });
  ok(
    r && !r.err && r.rx.same === true,
    'B69: a change older than the newest ' +
      n +
      ' (#' +
      older +
      ') waits for a run with new messages (' +
      JSON.stringify(r && r.rx) +
      ')',
  );
  await ctx.close();
});
/* by id: #60 (an open question: Cy 👍 and you 👍) and #20 (no reactions) are older than the range (#90-#99) and not
   loaded when the scan ends; #105 is new (read as part of the window, never by id) */
const RXID_MODE = { rx: '60:👍', myrx: '60:👍', ask: JSON.stringify({ 60: 'Can anyone bring the stove?' }) };
const rxIdCase = helper => async b => {
  const { ctx, p, capOf } = await fresh(b, helper);
  await mode(p, RXID_MODE);
  const r = await bridge(p, 'scan', {
    stops: STOPS99,
    base: 99,
    rxBack: 10,
    rxIds: ['mid.$mock60', 'mid.$mock20', 'mid.$mock105', 'mid.$nosuch'],
    rxIdMs: 30000,
  });
  const s = await rxState(p);
  await bridge(p, 'capture', { base: 99 });
  const cap = await capOf();
  ok(
    r &&
      !r.err &&
      JSON.stringify(r.rx.ids) ===
        JSON.stringify({
          want: 3,
          read: 1,
          none: 1,
          noopen: 0,
          empty: 0,
          notfound: 1,
          cap: false,
          changed: 0,
          unknown: 2 /* no rxHave given: each read differs (B95) */,
        }) &&
      JSON.stringify(rxIds(cap)) === JSON.stringify(range(90, 99).concat([20, 60])) &&
      JSON.stringify(rxOf(cap, 60)) ===
        JSON.stringify({
          m: 'mid.$mock60',
          x: '2 👍',
          xw: [
            ['Cy Chen', '👍'],
            ['You', '👍'],
          ],
        }) &&
      JSON.stringify(rxOf(cap, 20)) === JSON.stringify({ m: 'mid.$mock20' }) &&
      !r.warn.length,
    'B69' +
      (helper === 'sandbox' ? ' (sandbox)' : '') +
      ': rxIds found by id far up the chat: #60 read with who reacted, #20 has none, a new one skipped, one not found (' +
      JSON.stringify(r && [r.err, r.rx, r.warn, rxOf(cap, 60)]) +
      ')',
  );
  ok(
    s.opened === 1 && s.inside === 0 && s.open === 0 && s.mine['mid.$mock60'] === '👍',
    'B69' +
      (helper === 'sandbox' ? ' (sandbox)' : '') +
      ': one list opened and closed with Escape, nothing clicked inside, your reaction still there (' +
      JSON.stringify(s) +
      ')',
  );
  await ctx.close();
};
sim('B69: rechecks by id read who reacted', { s: 30 }, rxIdCase(true));
sim('B69: rechecks by id in Tampermonkey’s sandbox', { s: 30 }, rxIdCase('sandbox'));
/* B95 (#183): a quiet chat pasted a reactions-only capture on every run. Three triggers, each a run where nothing
   changed: 1, the messages read by id varied from run to run (a time cap, rxIds changing) and were in the digest;
   2, after Mark caught up (rxBack 0) the stored digest named more messages than were read; 3, the run after one with
   new messages: the digest left them out, so the next run's newest N were other messages (with a marker), or the
   next run read only them (without one). */
const STORED60 = {
  'mid.$mock60': {
    x: '2 👍',
    xw: [
      ['Cy Chen', '👍'],
      ['You', '👍'],
    ],
  },
  'mid.$mock20': {},
};
sim('B95: messages read by id are compared one by one', { s: 40 }, async b => {
  const { ctx, p } = await fresh(b);
  const Q = { stops: STOPS119, base: 119, rxBack: 10, rxIdMs: 30000, rxHave: STORED60 };
  const IDS2 = ['mid.$mock60', 'mid.$mock20'];
  await mode(p, RXID_MODE);
  let r = await bridge(p, 'scan', Object.assign({ rxIds: IDS2 }, Q));
  const sum = r && r.rx && r.rx.sum;
  ok(
    r && !r.err && r.rx.ids.read === 1 && r.rx.ids.none === 1 && r.rx.ids.changed === 0 && r.rx.ids.unknown === 0,
    'B95: #60 and #20 read by id match what’s stored (' + JSON.stringify(r && r.rx) + ')',
  );
  const quiet = [
    ['both read again', { rxIds: IDS2 }],
    ['one of the two read (a cap)', { rxIds: IDS2, rxIdMax: 1 }],
    ['#20 no longer asked for', { rxIds: ['mid.$mock60'] }],
  ];
  for (const [what, o] of quiet) {
    await mode(p, RXID_MODE);
    r = await bridge(p, 'scan', Object.assign({ rxSum: sum, rxIds: IDS2 }, Q, o));
    ok(
      r && !r.err && r.rx.same === true,
      'B95: ' + what + ': same, nothing to paste (' + JSON.stringify(r && r.rx) + ')',
    );
  }
  await mode(p, RXID_MODE);
  const before = { 'mid.$mock60': { x: '1 👍', xw: [['Cy Chen', '👍']] } };
  r = await bridge(p, 'scan', Object.assign({ rxSum: sum, rxIds: IDS2 }, Q, { rxHave: before }));
  ok(
    r && !r.err && r.rx.same === false && r.rx.ids.changed === 1 && r.rx.ids.unknown === 1,
    'B95: your 👍 on #60 since it was stored differs; #20 with nothing stored given differs too (' +
      JSON.stringify(r && r.rx) +
      ')',
  );
  await mode(p, RXID_MODE);
  r = await bridge(p, 'scan', Object.assign({ rxSum: sum, rxIds: IDS2 }, Q, { rxHave: { 'mid.$mock20': {} } }));
  ok(
    r && !r.err && r.rx.same === false && r.rx.ids.unknown === 1,
    'B95: #60 in rxWant (your reaction not confirmed: no stored value given) always captures (' +
      JSON.stringify(r && r.rx) +
      ')',
  );
  await ctx.close();
});
sim('B95: the run after Mark caught up pastes nothing', { s: 30 }, async b => {
  const { ctx, p, capOf } = await fresh(b);
  await mode(p, RXID_MODE);
  const r = await bridge(p, 'full', {
    stops: STOPS119,
    base: 119,
    rxBack: 0,
    rxSum: '104:0123456789abcdef',
    rxIds: ['mid.$mock60'],
    rxHave: STORED60,
    rxIdMs: 30000,
    run: 'b95c',
  });
  ok(
    r && r.stage === 'scan' && !r.err && r.win === 0 && r.rx.read === 0 && r.rx.same === true && !(await capOf()).rx,
    'B95: rxBack 0 with a stored digest of 104: no range to compare, #60 matches, no capture (' +
      JSON.stringify(r && [r.stage, r.rx]) +
      ')',
  );
  // the next run with new messages: nothing back, none by id, but the capture still carries the digest of the new ones
  await mode(p, {});
  const s = await bridge(p, 'scan', { stops: STOPS99, base: 99, rxBack: 0 });
  await bridge(p, 'capture', { base: 99 });
  const cap = await capOf();
  ok(
    s && !s.err && s.win === 20 && Array.isArray(cap.rx) && !cap.rx.length && /^20:[0-9a-f]{16}$/.test(cap.rxsum),
    'B95: new messages after Mark caught up: rx [] and the digest of the 20 new (' +
      JSON.stringify([s && s.rx, cap.rxsum]) +
      ')',
  );
  await ctx.close();
});
sim('B95: the quiet run after new messages pastes nothing', { s: 40 }, async b => {
  const { ctx, p } = await fresh(b);
  const M = { rx: '50:👍,98:👍,105:❤' };
  for (const [what, from, back, next] of [
    ['with a catch-up marker', undefined, 30, 50],
    ['without one (rxFrom "last")', 'last', 30, 20],
  ]) {
    await mode(p, M);
    let r = await bridge(p, 'scan', { stops: STOPS99, base: 99, rxBack: back, rxFrom: from });
    const sum = r && r.rx && r.rx.sum;
    ok(
      r && !r.err && r.win === 20 && sum && +sum.split(':')[0] === next,
      'B95 ' + what + ': the digest covers what the next run reads again, ' + next + ' (' + sum + ')',
    );
    await mode(p, M);
    r = await bridge(p, 'scan', { stops: STOPS119, base: 119, rxBack: next, rxFrom: from, rxSum: sum });
    ok(
      r && !r.err && r.win === 0 && r.rx.same === true && r.rx.sum === sum,
      'B95 ' +
        what +
        ': the next quiet run reads #' +
        (120 - next) +
        '-#119 and matches (' +
        JSON.stringify(r && r.rx) +
        ')',
    );
    await mode(p, Object.assign({ myrx: '110:👍' }, M));
    r = await bridge(p, 'scan', { stops: STOPS119, base: 119, rxBack: next, rxFrom: from, rxSum: sum });
    ok(
      r && !r.err && r.rx.same === false,
      'B95 ' + what + ': a 👍 since on #110, new last run, still captures (' + JSON.stringify(r && r.rx) + ')',
    );
  }
  await ctx.close();
});
/* B104 (#207, helper 5.5): Messenger writes "One image attached" (and "3 images attached", "…, titled <GIF title>") as a
   photo-only message's label. It isn't what the person wrote, so the reader stores no text for it; a caption in the
   body is still stored. */
sim('B104: an attachment label is not stored as the message text', async b => {
  const { ctx, p, capOf } = await fresh(b);
  await mode(p, {
    photolabel: JSON.stringify({
      100: 'One image attached',
      110: '3 images attached',
      114: 'One image attached, titled Happy Dance GIF',
      102: 'One image attached',
      108: '3 photos attached',
    }),
    labeltext: '108' /* #108 is plain text whose body is the label: a sender who typed it, no photo */,
    photos: '17' /* #102 has one photo with its caption (a "You" message), #119 two */,
  });
  const r = await bridge(p, 'scan', { stops: STOPS99, base: 99 });
  await bridge(p, 'capture', { base: 99 });
  const cap = await capOf();
  const by = Object.fromEntries(cap.msgs.map(m => [m.m, m]));
  const at = i => by['mid.$mock' + i] || {};
  ok(
    !r.err &&
      [100, 110, 114].every(i => at(i).b === '' && at(i).p) &&
      JSON.stringify(cap).indexOf('images attached') < 0 &&
      JSON.stringify(cap).indexOf('One image attached') < 0,
    'B104: #100 "One image attached", #110 "3 images attached", #114 "…, titled Happy Dance GIF": no text stored, the photo kept (' +
      JSON.stringify([100, 110, 114].map(i => [at(i).i, at(i).b, at(i).p])) +
      ')',
  );
  ok(
    at(102).b === 'Message number 102 about trail shoes and packs' && at(102).p,
    'B104: #102 has the label and a caption: the caption is stored, the label is not (' +
      JSON.stringify(at(102).b) +
      ')',
  );
  ok(
    at(106).b === 'Message number 106 about trail shoes and packs' &&
      at(101).b === 'Message number 101 about trail shoes and packs',
    'B104: ordinary text messages are untouched (' + JSON.stringify([at(101).b, at(106).b]) + ')',
  );
  ok(
    at(108).b === '3 photos attached' && !at(108).p && !at(108).a,
    'B104: #108 has no photo and its label and body are "3 photos attached" (a sender typed it): stored as written (' +
      JSON.stringify([at(108).b, at(108).p]) +
      ')',
  );
  await ctx.close();
});
/* B129 (#254, helper 5.7): Messenger writes a photo group as "<Name> sent 4 photos". It's no text either, but only when
   the name is the message's own sender: a text-only message that reads so stays, and so does one naming someone else. */
sim('B129: "<Name> sent N photos" is not stored as the message text', async b => {
  const { ctx, p, capOf } = await fresh(b);
  /* the mock's senders for the messages used below, read from a plain capture first */
  await mode(p, {});
  await bridge(p, 'scan', { stops: STOPS99, base: 99 });
  await bridge(p, 'capture', { base: 99 });
  const cap0 = await capOf();
  const f = i => (cap0.msgs.find(m => m.m === 'mid.$mock' + i) || {}).f;
  const [f100, f101, f106] = [f(100), f(101), f(106)];
  await mode(p, {
    photoonly: '101' /* #100 and #101 are photo-only messages (a photo, no caption) */,
    photolabel: JSON.stringify({
      100: f100 + ' sent 4 photos',
      101: f100 + ' sent 4 photos' /* a photo group whose label names someone else */,
      106: f106 + ' sent 4 photos',
    }),
    labeltext: '106' /* #106 is plain text whose body is the label: no photo */,
  });
  await bridge(p, 'scan', { stops: STOPS99, base: 99 });
  await bridge(p, 'capture', { base: 99 });
  const cap = await capOf();
  const at = i => cap.msgs.find(m => m.m === 'mid.$mock' + i) || {};
  ok(f100 !== f101, "B129: the mock's #100 and #101 have different senders (" + f100 + ', ' + f101 + ')');
  ok(
    at(100).b === '' && at(100).p && at(100).f === f100,
    'B129: #100 (' +
      f100 +
      ', a photo) "' +
      f100 +
      ' sent 4 photos": no text stored, the photo kept (' +
      JSON.stringify([at(100).b, at(100).p]) +
      ')',
  );
  ok(
    at(106).b === f106 + ' sent 4 photos' && !at(106).p,
    'B129: #106 is text only and reads the same: stored as written (' + JSON.stringify([at(106).b, at(106).p]) + ')',
  );
  ok(
    at(101).p && at(101).b === f100 + ' sent 4 photos',
    'B129: #101 has a photo but the label names someone else (' +
      f100 +
      ', not ' +
      f101 +
      '): stored as written (' +
      JSON.stringify([at(101).b, at(101).p]) +
      ')',
  );
  await ctx.close();
});
/* B130 (#255, helper 5.7): the capture page checks what it copied by a paste on the same page, and a capture longer than
   partMax is handed over in parts (part 1 every message, the later parts their photos and just their messages). */
const capPartsCase = async (p, pm) => {
  await mode(p, { photos: '4' }, 120);
  await bridge(p, 'scan', { stops: STOPS99, base: 99 });
  const whole = await bridge(p, 'capture', { base: 99 });
  const cap = JSON.parse(await p.evaluate(() => window.__capText));
  const text = JSON.stringify(cap);
  const split = await bridge(p, 'capture', { base: 99, partMax: pm });
  return { whole, cap, text, split };
};
sim('B130: a capture over partMax is built in parts that carry everything once', { s: 30 }, async b => {
  const { ctx, p } = await fresh(b);
  await mode(p, { photos: '4' }, 120);
  await bridge(p, 'scan', { stops: STOPS99, base: 99 });
  const whole = await bridge(p, 'capture', { base: 99 });
  const cap = JSON.parse(await p.evaluate(() => window.__capText));
  const text = JSON.stringify(cap);
  const per = (text.length - JSON.stringify(Object.assign({}, cap, { photos: [] })).length) / cap.photos.length;
  const base = JSON.stringify(Object.assign({}, cap, { photos: [] })).length;
  const pm = Math.max(1000, Math.floor(base + per * 3.4 + cap.photos.length * 40));
  ok(
    cap.photos.length >= 8 && text.length > pm,
    'H-P1: the unsplit capture has ' +
      cap.photos.length +
      ' photos and ' +
      text.length +
      ' characters, over partMax ' +
      pm,
  );
  ok(
    !/ parts \d/.test(whole) && !('part' in cap) && !('phlater' in cap),
    'H-P2: without partMax: no part or phlater key, no "parts n" in the summary (' + whole.slice(-60) + ')',
  );
  ok(
    (await p.evaluate(() => document.getElementById('__copy').textContent)) === 'COPY CAPTURE',
    'H-P2: the button reads COPY CAPTURE without partMax',
  );
  const sum = await bridge(p, 'capture', { base: 99, partMax: pm });
  const P = await p.evaluate(() => ({
    texts: window.__capParts.texts,
    btn: document.getElementById('__copy').textContent,
    whole: window.__capText,
  }));
  const parts = P.texts.map(t => JSON.parse(t));
  const n = parts.length;
  ok(n >= 3, 'H-P1: ' + n + ' parts (at least 3)');
  ok(
    P.btn === 'COPY PART 1 of ' + n && new RegExp(' parts ' + n + '$').test(sum) && P.whole === text,
    'H-P1: the button reads "COPY PART 1 of ' +
      n +
      '", the summary ends " parts ' +
      n +
      '", __capText is the whole capture (' +
      P.btn +
      ')',
  );
  const sha = async t =>
    p.evaluate(async t => {
      const dg = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(t));
      return [...new Uint8Array(dg)].map(x => x.toString(16).padStart(2, '0')).join('');
    }, t);
  const p1 = parts[0];
  const slot = x => x.i + '.' + x.k;
  const later = parts.slice(1).flatMap(q => q.photos.map(slot));
  ok(
    JSON.stringify(p1.msgs) === JSON.stringify(cap.msgs) &&
      p1.sha === cap.sha &&
      p1.phsha === (await sha(JSON.stringify(p1.photos))) &&
      JSON.stringify(p1.part) === '[1,' + n + ']' &&
      JSON.stringify((p1.phlater || []).map(slot)) === JSON.stringify(later) &&
      'rxsum' in cap === 'rxsum' in p1 &&
      p1.run === cap.run,
    "H-P1: part 1 has every message and its own checksums, and phlater lists exactly the later parts' photos (" +
      later.length +
      ')',
  );
  let msgsOk = true,
    shaOk = true,
    phOk = true,
    sizeOk = true,
    rxOk = true;
  parts.slice(1).forEach((q, k) => {
    const is = q.photos.map(x => x.i);
    const lo = Math.min(...is),
      hi = Math.max(...is);
    msgsOk =
      msgsOk &&
      q.msgs.length === hi - lo + 1 &&
      q.msgs[0].i === lo &&
      q.msgs.every((m, j) => m.i === lo + j) &&
      q.part[0] === k + 2 &&
      q.count === q.msgs.length;
    rxOk = rxOk && !('rx' in q) && !('rxsum' in q) && !('phlater' in q) && q.kind === 'mc-capture';
  });
  for (const q of parts.slice(1)) {
    shaOk = shaOk && q.sha === (await sha(JSON.stringify(q.msgs)));
    phOk = phOk && q.phsha === (await sha(JSON.stringify(q.photos)));
  }
  parts.forEach((q, k) => (sizeOk = sizeOk && (P.texts[k].length <= pm || q.photos.length <= 1)));
  ok(msgsOk && rxOk, 'H-P1: each later part has consecutive messages covering its photos, no reactions and no phlater');
  ok(shaOk && phOk, "H-P1: each later part's sha and phsha match its own messages and photos");
  ok(
    sizeOk,
    'H-P1: every part is at most partMax unless it holds one photo (' + P.texts.map(t => t.length) + ' of ' + pm + ')',
  );
  ok(
    JSON.stringify(parts.flatMap(q => q.photos)) === JSON.stringify(cap.photos),
    "H-P1: together the parts hold exactly the unsplit capture's photos, in order",
  );
  await ctx.close();
});
sim('B130: the capture page checks its copy by a paste (CHECKED, COPY FAILED)', { s: 30, own: true }, async b => {
  const { ctx, p } = await fresh(b);
  await ctx.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: new globalThis.URL(URL).origin });
  await mode(p, { photos: '4' }, 120);
  await bridge(p, 'scan', { stops: STOPS99, base: 99 });
  await bridge(p, 'capture', { base: 99 });
  const st = () => p.evaluate(() => document.getElementById('__copyst').textContent);
  /* no timers: the click's copy has landed once the status says COPIED; a paste's check has landed once the status is
     the text it names */
  const copy = async () => {
    await p.click('#__copy');
    await p.waitForFunction(() => /^(COPIED|COPY FAILED: [^t])/.test(document.getElementById('__copyst').textContent));
  };
  const paste = async re => {
    await p.keyboard.press('ControlOrMeta+V');
    await p.waitForFunction(r => new RegExp(r).test(document.getElementById('__copyst').textContent), re.source);
    return st();
  };
  const len = await p.evaluate(() => window.__capText.length);
  /* a real click on the one button, a real paste */
  await copy();
  ok(
    (await st()) === 'COPIED ' + len + ' chars: paste here to check',
    'H-P3: COPIED n chars: paste here to check (' + (await st()) + ')',
  );
  ok(
    (await paste(/^CHECKED /)) === 'CHECKED ' + len + ' chars',
    'H-P3: a paste of what was copied reads CHECKED n chars (' + (await st()) + ')',
  );
  await copy();
  await p.evaluate(() => navigator.clipboard.writeText('x'));
  ok(
    (await paste(/^COPY FAILED: the paste check/)) === 'COPY FAILED: the paste check got 1 of ' + len + ' chars',
    'H-P3: a clipboard that changed after the copy reads COPY FAILED: the paste check got 1 of n chars (' +
      (await st()) +
      ')',
  );
  await p.evaluate(() => navigator.clipboard.writeText('y'.repeat(window.__capText.length)));
  ok(
    (await paste(/different text/)) === 'COPY FAILED: the paste check got different text of the same length',
    'H-P3: the same length, other text: "got different text of the same length" (' + (await st()) + ')',
  );
  await copy();
  ok((await paste(/^CHECKED /)).startsWith('CHECKED '), 'H-P3: CHECKED again after the button is clicked again');
  /* nothing is waiting for a paste now: it is left alone (a later listener sees it, the status stays) */
  const before = await st();
  await p.evaluate(() => {
    window.__seen = false;
    document.addEventListener('paste', () => (window.__seen = true));
  });
  await p.keyboard.press('ControlOrMeta+V');
  await p.waitForFunction(() => window.__seen === true);
  ok((await st()) === before, 'H-P3: a paste with no copy waiting changes nothing (' + (await st()) + ')');
  /* parts: CHECKED on part 1 relabels the button for part 2 */
  await mode(p, { photos: '4' }, 120);
  await bridge(p, 'scan', { stops: STOPS99, base: 99 });
  await bridge(p, 'capture', { base: 99 });
  const L = await p.evaluate(() => window.__capText.length);
  const nph = await p.evaluate(() => JSON.parse(window.__capText).photos.length);
  const noPh = await p.evaluate(
    () => JSON.stringify(Object.assign(JSON.parse(window.__capText), { photos: [] })).length,
  );
  const pm = Math.max(1000, Math.floor(noPh + ((L - noPh) / nph) * 3.4 + nph * 40));
  await bridge(p, 'capture', { base: 99, partMax: pm });
  const n = await p.evaluate(() => window.__capParts.texts.length);
  await copy();
  const c1 = await st();
  const l1 = await p.evaluate(() => window.__capParts.texts[0].length);
  ok(
    c1 === 'COPIED ' + l1 + ' chars (part 1 of ' + n + '): paste here to check',
    'H-P3: COPIED … (part 1 of ' + n + '): paste here to check (' + c1 + ')',
  );
  const k1 = await paste(/^CHECKED /);
  ok(
    k1 === 'CHECKED ' + l1 + ' chars (part 1 of ' + n + '): paste it on the page, then click COPY PART 2 of ' + n &&
      (await p.evaluate(() => document.getElementById('__copy').textContent)) === 'COPY PART 2 of ' + n,
    'H-P3: CHECKED on part 1 relabels the button COPY PART 2 of ' + n + ' (' + k1 + ')',
  );
  let last = '';
  for (let k = 2; k <= n; k++) {
    await copy();
    if (k === 2)
      ok(
        /^COPIED \d+ chars \(part 2 of \d+\): paste here to check$/.test(await st()),
        'H-P3: COPIED … (part 2 of n): paste here to check (' + (await st()) + ')',
      );
    last = await paste(/^CHECKED /);
  }
  ok(
    last.endsWith('(part ' + n + ' of ' + n + ', the last)') &&
      (await p.evaluate(() => document.getElementById('__copy').textContent)) === 'COPY PART ' + n + ' of ' + n,
    'H-P3: the last part reads "(part n of n, the last)" and the button stays on the last part (' + last + ')',
  );
  await ctx.close();
});
sim('B130: parts command: split, skip, point back, state', { s: 25 }, async b => {
  const { ctx, p } = await fresh(b);
  await mode(p, { photos: '4' }, 120);
  await bridge(p, 'scan', { stops: STOPS99, base: 99 });
  await bridge(p, 'capture', { base: 99 });
  const whole = await p.evaluate(() => window.__capText);
  const cap = JSON.parse(whole);
  const nph = cap.photos.length;
  let r = await bridge(p, 'parts', {});
  ok(
    r && r.part === 1 && r.n === 1 && r.parts[0].photos.length === nph,
    'H-P4: {} returns the state: one part holding ' + nph + ' photos (' + JSON.stringify(r).slice(0, 120) + ')',
  );
  r = await bridge(p, 'parts', { split: true });
  const half = Math.ceil(nph / 2);
  ok(
    r &&
      r.n === 3 &&
      r.parts[0].photos.length === 0 &&
      r.parts[1].photos.length === half &&
      r.parts[2].photos.length === nph - half &&
      r.part === 1,
    'H-P4: split on a one-part capture gives 3 parts: part 1 has no photos, then the halves (' +
      (r && r.parts && r.parts.map(x => x.photos.length)) +
      ')',
  );
  const P = await p.evaluate(() => window.__capParts.texts.map(t => JSON.parse(t)));
  ok(
    P[0].photos.length === 0 &&
      P[0].phlater.length === nph &&
      JSON.stringify(P[0].msgs) === JSON.stringify(cap.msgs) &&
      P[1].photos.length === half &&
      P[2].photos.length === nph - half &&
      JSON.stringify(P.flatMap(q => q.photos)) === JSON.stringify(cap.photos),
    'H-P4: part 1 keeps the messages and lists every photo in phlater; the parts hold the photos once',
  );
  ok(
    (await p.evaluate(() => document.getElementById('__copyst').textContent)) === 'SPLIT: 3 parts; copy part 1' &&
      (await p.evaluate(() => document.getElementById('__copy').textContent)) === 'COPY PART 1 of 3',
    'H-P4: the status reads SPLIT: 3 parts; copy part 1',
  );
  r = await bridge(p, 'parts', { split: true });
  ok(
    r && r.err === 'single' && /part 1 holds no photos/.test(r.detail),
    'H-P4: split on part 1 with no photos is err single (' + JSON.stringify(r) + ')',
  );
  r = await bridge(p, 'parts', { part: 2, split: true });
  ok(
    r && r.n === 4 && r.part === 2 && r.parts[1].photos.length + r.parts[2].photos.length === half,
    'H-P4: part 2 split in two halves (' + JSON.stringify(r && r.parts.map(x => x.photos.length)) + ')',
  );
  r = await bridge(p, 'parts', { part: 4 });
  ok(r && r.part === 4 && r.parts[3].photos.length === nph - half, 'H-P4: {part:4} points the button at part 4');
  /* make a one-photo part: keep splitting the last one until it holds one */
  for (let g = 0; g < 8 && r.parts[r.part - 1].photos.length > 1; g++) r = await bridge(p, 'parts', { split: true });
  const k = r.part;
  ok(
    r.parts[k - 1].photos.length === 1 || r.parts.some(x => x.photos.length === 1),
    'H-P4: a part with one photo exists',
  );
  const one = r.parts.findIndex((x, j) => j > 0 && x.photos.length === 1);
  r = await bridge(p, 'parts', { part: one + 1 });
  const e = await bridge(p, 'parts', { split: true });
  ok(
    e && e.err === 'single' && /holds one photo: skip it/.test(e.detail),
    'H-P4: split on a one-photo part is err single, skip it (' + JSON.stringify(e) + ')',
  );
  const sk = await bridge(p, 'parts', { skip: true });
  ok(
    sk && /^#\d+\/\d+$/.test(sk.skipped || '') && sk.part === Math.min(one + 2, sk.n),
    'H-P4: skip on it advances and names the photo (' +
      JSON.stringify({ part: sk && sk.part, skipped: sk && sk.skipped }) +
      ')',
  );
  const bad = await bridge(p, 'parts', { part: 1, skip: true });
  ok(bad && bad.err === 'bad-args', 'H-P4: skip on part 1 is bad-args (' + JSON.stringify(bad) + ')');
  await ctx.close();
});
sim('B130: a group capture is checked too, and has no parts to split', { s: 25, own: true }, async b => {
  const { ctx, p } = await fresh(b);
  await ctx.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: new globalThis.URL(URL).origin });
  const run = 'run' + Date.now();
  await gOpen(p, '', '?sorting_setting=CHRONOLOGICAL', { g_posts: '10' });
  const no = await bridge(p, 'parts', {});
  ok(no && no.err === 'no-capture', 'H-P5: parts with no capture page is err no-capture (' + JSON.stringify(no) + ')');
  await bridge(p, 'groupFeed', { run, cap: 3 });
  const c = await bridge(p, 'groupCapture', { run, group: GROUP });
  ok(c && !c.err && c.len > 0, 'H-P5: the group capture was made (' + JSON.stringify(c) + ')');
  await p.click('#__copy');
  await p.waitForFunction(() => /^COPIED/.test(document.getElementById('__copyst').textContent));
  await p.keyboard.press('ControlOrMeta+V');
  await p.waitForFunction(() => /^CHECKED/.test(document.getElementById('__copyst').textContent));
  const st = await p.evaluate(() => document.getElementById('__copyst').textContent);
  ok(st === 'CHECKED ' + c.len + ' chars', 'H-P5: a group capture reads CHECKED n chars after its paste (' + st + ')');
  const r = await bridge(p, 'parts', { split: true });
  ok(
    r && r.err === 'single' && /part 1 holds no photos/.test(r.detail),
    'H-P5: split on a group capture is err single (' + JSON.stringify(r) + ')',
  );
  await ctx.close();
});
/* B105 (#208, helper 5.5): a shown name can hold ": " ("Cy: Night Owl"). The reader cut it at the first ": " when a
   message had no name line of its own, storing f "Cy" and a b starting "Night Owl: ". It now matches the known names
   longest first: the name lines and reply lines it saw, the previous sender, and the page's `names` (from scan-args). */
sim('B105: a shown name that holds ": " is read whole', { s: 20 }, async b => {
  const { ctx, p, capOf } = await fresh(b);
  const NICK = 'Cy: Night Owl';
  const txt = i => 'Message number ' + i + ' about trail shoes and packs';
  /* #84 is Cy's reply and starts the run; #85 and #86 have no name line of their own */
  await mode(p, { group: '1', colonnick: '1' }, 87);
  let r = await bridge(p, 'scan', { stops: ['mid.$mock83', 'mid.$mock82', 'mid.$mock81'], base: 83 });
  await bridge(p, 'capture', { base: 83 });
  let cap = await capOf();
  ok(
    !r.err &&
      cap.count === 3 &&
      cap.msgs.every(m => m.f === NICK) &&
      cap.msgs[1].b === txt(85) &&
      cap.msgs[2].b === txt(86),
    'B105: a run that starts with a reply: all three messages are "' +
      NICK +
      '", and #85 and #86 keep their whole text (' +
      JSON.stringify(cap.msgs.map(m => [m.f, m.b.slice(0, 22)])) +
      ')',
  );
  /* a window that starts mid-run holds no name line and no reply line: only the page's names can tell, and they
     travel through full's reload */
  await mode(p, { group: '1', colonnick: '1' }, 87);
  r = await bridge(p, 'full', { stops: ['mid.$mock84', 'mid.$mock83', 'mid.$mock82'], base: 84, names: [NICK, 'Ana'] });
  await p.waitForLoadState('load');
  const res = await pollResult(p);
  cap = JSON.parse((await p.evaluate(() => window.__capText)) || '{"msgs":[]}');
  ok(
    r &&
      r.stage === 'reloading' &&
      res &&
      res.stage === 'captured' &&
      cap.count === 2 &&
      cap.msgs.every(m => m.f === NICK) &&
      cap.msgs[0].b === txt(85) &&
      cap.msgs[1].b === txt(86),
    'B105: a window that starts mid-run, with names ["' +
      NICK +
      '"] passed to full: both read right after the reload (' +
      JSON.stringify([res && res.stage, cap.msgs.map(m => [m.f, m.b.slice(0, 22)])]) +
      ')',
  );
  await ctx.close();
});
sim('B105: a photo reply to a shown name that holds ": " links to its parent', { s: 25 }, async b => {
  const { ctx, p, capOf } = await fresh(b);
  /* #103 (Dee) replies to #100, a photo by "Cy: Night Owl": the focused parent's sender is read against that name */
  await mode(p, { group: '1', colonnick: '1' });
  const r = await bridge(p, 'scan', { stops: STOPS99, base: 99 });
  await bridge(p, 'capture', { base: 99 });
  const cap = await capOf();
  const m103 = cap.msgs.find(m => m.m === 'mid.$mock103') || {};
  ok(
    !r.err && m103.pi === 100 && !JSON.stringify(r.perr || {}).includes('wrongfocus'),
    'B105: the photo reply links to #100 (pi ' + m103.pi + '), not "wrongfocus" (' + JSON.stringify(r.perr) + ')',
  );
  await ctx.close();
});
sim('B105: people lists a shown name that holds ": " whole', { s: 25 }, async b => {
  const { ctx, p } = await fresh(b);
  await mode(p, { group: '1', colonnick: '1' });
  const pp = await bridge(p, 'people', { count: 1000 });
  const rows = (pp && pp.people) || [];
  ok(
    rows.some(x => x[0] === 'Cy: Night Owl' && x[1] === 'Cy Chen' && x[2] > 0) && !rows.some(x => x[0] === 'Cy'),
    'B105: people has ["Cy: Night Owl", "Cy Chen", n] and no "Cy" row (' + JSON.stringify(rows) + ')',
  );
  await ctx.close();
});
/* B106 (#209, helper 5.5): the digest alternated when one odd element with no reactions sat among the newest messages
   on every other load, so a quiet chat pasted twice. The helper's digest (rxv 2) leaves messages without reactions out,
   and the page keeps its own, computed from what it stores the same way: here the test does that, with Node's crypto. */
sim('B106: an odd element in the recheck range doesn’t change the digest', { s: 40 }, async b => {
  const { ctx, p } = await fresh(b);
  const crypto = require('crypto');
  const pageSum = (n, list) =>
    n + ':' + crypto.createHash('sha256').update(JSON.stringify(list)).digest('hex').slice(0, 16);
  const stored = [{ m: 'mid.$mock112', x: '1 👍' }]; /* what the page stores: the messages with reactions, {m, x} */
  const Q = { stops: STOPS119, base: 119, rxBack: 50, rxMax: 30 };
  let sum = null;
  const seen = [];
  for (let k = 0; k < 5; k++) {
    await mode(p, { rx: '112:👍', rxextra: '1' });
    await p.evaluate(n => localStorage.setItem('mock_rxextra_n', String(n)), k % 2); /* odd: the extra element */
    await p.reload();
    await helperUp(p);
    const extra = await p.evaluate(() => !!document.querySelector('[data-message-id="mid.$extra"]'));
    const r = await bridge(p, 'scan', Object.assign({}, Q, sum ? { rxSum: sum } : {}));
    seen.push([extra, r && r.rx && r.rx.same, r && r.rx && r.rx.sum]);
    if (!sum) sum = pageSum(+r.rx.sum.split(':')[0], stored);
  }
  ok(
    seen.some(x => x[0]) &&
      seen.some(x => !x[0]) &&
      seen.slice(1).every(x => x[1] === true) &&
      seen.every(x => x[2] === sum),
    'B106: five quiet runs, the extra element there on some: every run after the first is same:true, and the helper’s digest is the page’s (' +
      sum +
      '): ' +
      JSON.stringify(seen),
  );
  await ctx.close();
});
/* B108 (#211, helper 5.5): a reaction notification's text is its count, so every new reaction re-topped it as new. */
sim('B108: a re-topped reaction notification is never new again', { s: 20 }, async b => {
  const { ctx, p } = await fresh(b);
  const NU = URL.replace(/messenger\.html$/, 'notifications/');
  await p.goto(NU);
  await helperUp(p);
  const id = n => String(7000000000000000 - n);
  const retop = (n, text) =>
    p.evaluate(
      ([i, text]) => {
        const li = Array.from(document.querySelectorAll('[role="listitem"]')).find(x =>
          x.innerHTML.includes('notif_id=' + i + '&'),
        );
        Array.from(li.querySelector('a').childNodes).find(x => x.nodeType === 3).textContent = text + ' ';
        li.parentNode.prepend(li);
      },
      [id(n), text],
    );
  const ids = r => ((r && r.items) || []).map(x => x.id.slice(-2)).join(',');
  const r1 = await bridge(p, 'notifs', { more: 0 });
  ok(
    r1 && r1.items.length === 6 && r1.seen.includes(id(1) + ':r') && ids(r1) === '00,99,98,97,96,95',
    'B108: the first read is all six, and the reaction (n=1) is keyed by its id alone, "id:r" (' +
      JSON.stringify(r1 && r1.seen) +
      ')',
  );
  let seen = r1.seen;
  await retop(1, 'Ben Brooks and 3 others like your comment.');
  const r2 = await bridge(p, 'notifs', { seen, more: 3, run: 'b108' });
  ok(
    r2 && r2.read === 0 && !Object.keys(r2.byGroup).length && !Object.keys(r2.want).length,
    'B108: the reaction re-topped with a new count is not read: no item, no post to open (' +
      JSON.stringify(r2 && [r2.read, r2.byGroup, r2.want]) +
      ')',
  );
  seen = r2.seen;
  await retop(0, 'Ana Alvarez and 2 others mentioned you in a comment in Gear Swap.');
  const r3 = await bridge(p, 'notifs', { seen, more: 3 });
  ok(
    r3 && ids(r3) === '00' && /and 2 others/.test(r3.items[0].text),
    'B108: a mention re-topped with new text is still new once (B97) (' + ids(r3) + ')',
  );
  /* a 5.4 run's seen holds the reaction as id and a digest of its text: still seen, so the update opens nothing */
  await p.goto(NU);
  await helperUp(p);
  const old = r1.seen.map(k => (k.startsWith(id(1) + ':') ? id(1) + ':0123456789ab' : k));
  const r4 = await bridge(p, 'notifs', { seen: old, more: 0 });
  ok(
    r4 && !r4.items.length && r4.reachedSince === true,
    'B108: a reaction seen under a 5.4 key (id and text digest) counts as seen (' +
      JSON.stringify(r4 && [ids(r4), r4.reachedSince]) +
      ')',
  );
  /* a brand-new reaction notification is read once, and keyed by its id */
  await ctx.close();
});
sim('F: Enter or line breaks not accepted', { s: 25 }, async b => {
  const { ctx, p, state, waitTip, row } = await freshF(b);
  let s, r;
  // Messenger ignores the helper's Enter (synthetic keys refused): nothing is sent, the text stays for a real Enter
  await mode(p, { trusted: '1' });
  r = await bridge(p, 'post', Object.assign({}, row, { helperPost: true }));
  s = await state();
  ok(
    r &&
      r.sent === false &&
      r.err === 'enter-not-accepted' &&
      r.entered &&
      r.held &&
      !s.sent.length &&
      s.box === 'Sounds good',
    'F: when Enter is not accepted: err enter-not-accepted, nothing sent, the text left in the box (' +
      JSON.stringify(r) +
      ')',
  );
  await p.keyboard.press('Enter'); /* what Claude does next with the computer tool */
  await waitFor(p, () => window.mockSent.length > 0);
  s = await state();
  ok(
    s.sent.length === 1 && s.sent[0].text === 'Sounds good' && s.sent[0].to === 'mid.$mock110',
    'F: ...and a real Enter then posts it as the reply (' + JSON.stringify(s.sent) + ')',
  );
  await mode(p, { trusted: '1' });
  r = await bridge(p, 'post', Object.assign({}, row, { text: 'One\nTwo', helperPost: true }));
  s = await state();
  ok(
    r &&
      r.err === 'linebreak-not-accepted' &&
      r.entered &&
      r.cleared &&
      r.barClosed &&
      !s.box &&
      !s.bar &&
      !s.sent.length,
    'F: line breaks not accepted: refused before Enter (entered: a shift+Enter was pressed), box cleared, bar closed, nothing sent (' +
      JSON.stringify(r) +
      ')',
  );
  await ctx.close();
});
sim('F: outbox.md call 1, composer not focused', async b => {
  const { ctx, p, state, waitTip, row } = await freshF(b);
  let s, r;
  // (c) outbox.md's call 1 when the composer isn't focused yet: Lexical needs a moment after focus before it takes text
  const call1 = [
    ...fs.readFileSync(D + 'plugin/skills/refresh/references/outbox.md', 'utf8').matchAll(/```js\n([\s\S]*?)```/g),
  ][0][1]
    .replace(/^await /, '')
    .replace('ROW', JSON.stringify(row));
  await mode(p, { nofocus: '1' });
  r = await p.evaluate(call1);
  s = await state();
  ok(
    r && r.typed === true && s.box === 'Sounds good',
    "F: outbox.md's call 1 types the first line even when Reply leaves the composer unfocused (" +
      JSON.stringify([r, s.box]) +
      ')',
  );
  await ctx.close();
});
sim('F: a URL hash never posts', { s: 13 }, async b => {
  const { ctx, p, state, waitTip, row } = await freshF(b);
  let s;
  // nothing but the bridge command can post: not a link or URL hash, which only ever opens Reply
  await mode(p, {});
  await p.goto(URL + '#mcjump=' + encodeURIComponent('mid.$mock110') + '&post=1&text=hi&helperPost=true');
  /* the link's jump opens Reply on #110 (wait for the bar), then nothing more happens: a post would have started by now */
  await waitFor(
    p,
    () =>
      !document.querySelector('#replybar').hidden &&
      /Replying to Ana/.test(document.querySelector('#replybar').innerText),
  );
  await p.waitForTimeout(1500);
  const opened = await state();
  for (const h of ['#mcpost=', '#post=', '#mcjump=']) {
    await p.goto(URL + h + encodeURIComponent('mid.$mock110') + '&cmd=post&text=hi&helperPost=true&to=Ana');
    await p.waitForTimeout(2500);
  }
  s = await state();
  ok(
    /^Replying to Ana\nMessage number 110/.test(opened.bar) && !opened.sent.length && !s.sent.length && !s.box,
    'F: a URL hash with every post field only opens Reply (it did: ' +
      JSON.stringify(opened.bar) +
      '); nothing is typed or sent (' +
      JSON.stringify(s.sent) +
      ')',
  );
  await ctx.close();
});

/* ---------- S: send replies (the replies skill) and replies first in a refresh (F30) ----------
   A scripted Claude runs plugin/skills/replies/SKILL.md › Send replies step by step, in the order the file lists them (a
   step it has no code for fails the case), with the literals the file gives (the lock, its release, the 20 minutes), the
   bridge from its › Helper, and the code blocks of its copy of references/outbox.md word for word. Its tools are a
   stand-in for ArtifactData (get, query, batch: a write to an existing document must be pinned, a stale pin refuses the
   whole batch) and Claude in Chrome on the mock with the helper. Every call goes to one log, so a case checks what was
   read, what was written, in what order, and whether the Messenger tab was touched at all. */
const RS = fs.readFileSync(D + 'plugin/skills/replies/SKILL.md', 'utf8');
const RS_OUTBOX = fs.readFileSync(D + 'plugin/skills/replies/references/outbox.md', 'utf8');
const RF = fs.readFileSync(D + 'plugin/skills/refresh/SKILL.md', 'utf8');
const OB = [...RS_OUTBOX.matchAll(/```js\n([\s\S]*?)```/g)].map(m => m[1]);
const obCode = (k, row, start = true) =>
  OB[k]
    .replace(/^await /, '')
    .replace('ROW', JSON.stringify(row))
    .replace('START = true', 'START = ' + start);
const RS_STEPS = [
  ...RS.split(/^## /m)
    .find(x => x.startsWith('Send replies'))
    .matchAll(/^\d+\. \*\*(.+?)\.?\*\*.*$/gm),
].map(m => ({ label: m[1], text: m[0] }));
const stepText = label => (RS_STEPS.find(s => s.label === label) || { text: '' }).text;
/* a literal from the file, such as {state:"running",startedAt,step:"replies",by:"send replies"}: bare names filled in */
const lit = (src, fill) =>
  Object.fromEntries(
    src
      .slice(1, -1)
      .split(',')
      .map(kv => {
        const [k, v] = kv.split(/:(.*)/s);
        return [k.trim(), v === undefined ? fill[k.trim()] : JSON.parse(v)];
      }),
  );
const litIn = (text, state) => (text.match(new RegExp('`(\\{state:"' + state + '"[^`]*\\})`')) || [])[1];
const LOCK = litIn(stepText('Take the run lock'), 'running');
const ERR = litIn(stepText('Take the run lock'), 'error');
const DONE = litIn(stepText('Release and report'), 'done');
const WINDOW = +(stepText('Take the run lock').match(/less than (\d+) minutes/) || [])[1];
const BR = RS.split(/^## Helper/m)[1]
  .match(/```js\n([\s\S]*?)```/)[1]
  .split('\n')
  .filter(l => l && !l.startsWith('//'));
const vcmp = (a, b) => {
  const pa = String(a).split('.').map(Number);
  const pb = String(b).split('.').map(Number);
  for (let k = 0; k < Math.max(pa.length, pb.length); k++)
    if ((pa[k] || 0) !== (pb[k] || 0)) return (pa[k] || 0) - (pb[k] || 0);
  return 0;
};
const sq = s => (s || '').replace(/\s+/g, ' ').trim();
const clone = o => JSON.parse(JSON.stringify(o));
/* ArtifactData, as far as these runs use it. ourSending: the most rows this run held in sending at once */
function fakeDB(docs, log) {
  const d = {};
  for (const [k, v] of Object.entries(docs)) d[k] = { v: clone(v), ver: 1 };
  const out = x => x && { data: clone(x.v), version: x.ver };
  const before = new Set(Object.keys(d).filter(k => d[k].v.state === 'sending'));
  const db = { d, ourSending: 0 };
  db.get = path => (log.push('get ' + path), out(d[path]));
  db.query = (coll, states) => (
    log.push('query ' + coll),
    Object.keys(d)
      .filter(k => k.startsWith(coll + '/') && states.includes(d[k].v.state))
      .map(k => Object.assign({ id: k }, out(d[k])))
  );
  db.batch = writes => {
    log.push('batch ' + writes.map(w => w.op + ' ' + w.path + (w.v.state ? ' ' + w.v.state : '')).join(', '));
    for (const w of writes) {
      if (d[w.path] && w.if_version === undefined) throw new Error('unpinned write to ' + w.path);
      if (d[w.path] && w.if_version !== d[w.path].ver) return { refused: w.path };
    }
    const versions = {};
    for (const w of writes) {
      const x = d[w.path];
      d[w.path] = { v: w.op === 'update' && x ? Object.assign(x.v, w.v) : clone(w.v), ver: (x ? x.ver : 0) + 1 };
      versions[w.path] = d[w.path].ver;
    }
    const ours = Object.keys(d).filter(k => k.startsWith('outbox/') && d[k].v.state === 'sending' && !before.has(k));
    db.ourSending = Math.max(db.ourSending, ours.length);
    return { ok: true, versions };
  };
  return db;
}
/* Claude in Chrome on the mock's tab */
function fakeChrome(p, log) {
  return {
    tabs: async () => (log.push('tabs_context_mcp'), [{ url: p.url() }]),
    navigate: async url => {
      log.push('navigate');
      await p.goto(url);
      await helperUp(p);
    },
    js: async code => (log.push('javascript_tool'), p.evaluate(code)),
    key: async k => (log.push('key ' + k), p.keyboard.press(k)),
  };
}
/* a helper command through the file's bridge: start, then poll in separate calls until it's no longer running */
async function cmd(chrome, log, name, args) {
  log.push('cmd ' + name);
  const id = 's' + Math.random().toString(36).slice(2, 9);
  await chrome.js(
    BR[0]
      .replace("'ID'", JSON.stringify(id))
      .replace("'CMD'", JSON.stringify(name))
      .replace('ARGS', JSON.stringify(args)),
  );
  const poll =
    '(async () => {' +
    BR[1]
      .replace("'mc_res_ID'", JSON.stringify('mc_res_' + id))
      .replace(/JSON\.stringify\(r\)$/, 'return JSON.stringify(r)') +
    '})()';
  for (let k = 0; k < 12; k++) {
    const r = JSON.parse(await chrome.js(poll));
    if (r && !r.running) return r;
  }
  return null;
}
/* outbox.md › Posting (posting-with-helper.md's post when helperPost is on and the helper is 2.0+): oldest first, one row
   at a time, the pending outcomes carried in each batch, a {pending} stops posting */
async function postRows(R, db, chrome, log, rows) {
  const helperPost = R.meta.helperPost === true && vcmp(R.hv, '2.0') >= 0;
  let pending = [];
  for (const row of rows.slice().sort((a, b) => a.data.queuedAt.localeCompare(b.data.queuedAt))) {
    const r = row.data;
    const args = { mid: r.mid, to: r.to, snip: r.snip, text: r.text };
    const upd = (v, ver) => ({ op: 'update', path: row.id, v, if_version: ver });
    if (!r.mid) {
      pending.push(upd({ state: 'failed', error: 'no Messenger id' }, row.version));
      continue;
    }
    if (!helperPost) {
      let c1 = await chrome.js(obCode(0, args));
      for (let k = 0; c1 && c1.wait !== undefined && k < 5; k++) c1 = await chrome.js(obCode(0, args, false));
      if (!c1 || !c1.typed) {
        pending.push(upd({ state: 'failed', error: (c1 && c1.fail) || 'call 1 never finished' }, row.version));
        continue;
      }
    }
    const b = db.batch(pending.concat([upd({ state: 'sending' }, row.version)]));
    if (b.refused) throw new Error('refused ' + b.refused + ' (a Cancel on the page: not modeled here)');
    pending = [];
    const ver = b.versions[row.id];
    let res;
    if (helperPost) {
      const x = await cmd(chrome, log, 'post', Object.assign({}, args, { helperPost: true }));
      res = x && x.sent ? x : !x || x.err === 'unconfirmed' ? { pending: true } : { fail: x.err };
    } else {
      for (const line of r.text.split('\n').slice(1)) {
        await chrome.key('Shift+Enter');
        if (line) await chrome.js("document.execCommand('insertText',false," + JSON.stringify(line) + ')');
      }
      let threw = false;
      try {
        await chrome.js(obCode(1, args));
      } catch (e) {
        threw = true; /* the browser_batch stops at the throw, so Return never reaches the box */
      }
      if (!threw) await chrome.key('Enter');
      res = threw ? { abort: 'the reply box did not match the reply' } : await chrome.js(obCode(2, args));
    }
    if (res.sent) pending.push(upd({ state: 'sent', sentAt: res.at, sentMid: res.mid }, ver));
    else if (res.pending) break;
    else pending.push(upd({ state: 'failed', error: res.abort || res.fail || "Messenger didn't send it" }, ver));
  }
  if (pending.length) db.batch(pending);
}
const STOP = 'stop';
/* the replies skill's run; yes: the texts the user said yes to in chat (the answer to step 2's listing) */
async function sendReplies({ db, chrome, log, yes = [] }) {
  const R = { said: [] };
  const say = s => (R.said.push(s), log.push('say ' + s), STOP);
  const fresh = s => s && s.data.state === 'running' && (Date.now() - Date.parse(s.data.startedAt)) / 60000 < WINDOW;
  let held;
  const fail = message => {
    db.batch([{ op: 'update', path: 'refresh/status', v: lit(ERR, { message }), if_version: held }]);
    return say(message);
  };
  const DO = {
    'Read the outbox': async () => {
      const rows = db.query('outbox', ['queued', 'sending']);
      if (!rows.length) return say('no replies waiting');
      R.queued = rows.filter(r => r.data.state === 'queued');
      if (!R.queued.length) return say('being confirmed; the next refresh settles them');
    },
    'Check approval': async () => {
      R.meta = db.get('meta/chat').data;
      if (R.meta.outboxAuto === true) R.approved = R.queued;
      else if (!yes.length)
        return say('list ' + JSON.stringify(R.queued.map(r => [r.data.to, r.data.snip, r.data.text])));
      else R.approved = R.queued.filter(r => yes.includes(r.data.text));
      if (!R.approved.length) return say('none approved');
    },
    'Take the run lock': async () => {
      const st = db.get('refresh/status');
      if (fresh(st)) return say('a refresh is running and posts approved replies before it ends');
      const w = db.batch([
        {
          op: 'set',
          path: 'refresh/status',
          v: lit(LOCK, { startedAt: new Date().toISOString() }),
          if_version: st && st.version,
        },
      ]);
      if (w.refused) return fresh(db.get('refresh/status')) ? say('another run took the lock') : say('lock refused');
      held = w.versions['refresh/status'];
    },
    'Find the Messenger tab': async () => {
      const [tab] = await chrome.tabs();
      if (!tab || !tab.url.startsWith(R.meta.chatUrl)) return fail('Messenger tab is on another chat');
      await chrome.navigate(R.meta.chatUrl);
      if ((await chrome.js('document.visibilityState')) !== 'visible')
        return fail('computer asleep or Messenger tab hidden');
      R.hv = await chrome.js('document.documentElement.dataset.mcHelper');
      const sck = await cmd(chrome, log, 'selfcheck', {});
      if (!sck || !sck.ok) return fail('Messenger changed: ' + ((sck && sck.missing) || []).join(', '));
    },
    Post: async () => postRows(R, db, chrome, log, R.approved),
    'Release and report': async () => {
      held = db.batch([
        {
          op: 'update',
          path: 'refresh/status',
          v: lit(DONE, { finishedAt: new Date().toISOString() }),
          if_version: held,
        },
      ]).versions['refresh/status'];
      say('reported');
    },
  };
  for (const s of RS_STEPS) {
    if (!DO[s.label]) throw new Error('no code for the step "' + s.label + '"');
    if ((await DO[s.label]()) === STOP) break;
  }
  return R;
}
/* outbox.md's settle check, on the saved messages (here: this run's capture, which its import would store) */
const capTime = m => {
  const [h, mi, ap] = m.t.match(/(\d+):(\d+) ([AP]M)$/).slice(1);
  const [y, mo, da] = m.d.split('-').map(Number);
  return new Date(y, mo - 1, da, (+h % 12) + (ap === 'PM' ? 12 : 0), +mi);
};
/* a sent mention may show without its "@" (F35): the settle check ignores the "@" before a name in mentions */
const noAt = (s, r) => (r.mentions || []).reduce((t, n) => t.split('@' + n).join(n), s || '');
const settleFind = (r, msgs) =>
  msgs.find(
    m =>
      m.f === 'You' &&
      ((n, t) => !!n && (n === t || n.startsWith(t) || t.startsWith(n)))(m.r, r.to === 'You' ? 'yourself' : r.to) &&
      sq(noAt(m.b, r)) === sq(noAt(r.text, r)) &&
      capTime(m).getTime() >= Math.floor(Date.parse(r.queuedAt) / 60000) * 60000,
  );
/* the refresh steps that deal with replies, run in the order refresh/SKILL.md gives them (each found by its marker):
   the lock, the tab, Replies first, the scan (scan + capture: the steps full runs; the capture stands in for what the
   import stores) and step 8's settle check. order() may reorder them (a control case). */
async function refreshRun({ db, chrome, log, order = x => x }) {
  const R = { said: [] };
  R.meta = db.get('meta/chat').data;
  let held = db.get('refresh/status').version;
  const parts = [
    [
      '1. Set `refresh/status`',
      async () => {
        const w = db.batch([
          {
            op: 'set',
            path: 'refresh/status',
            v: { state: 'running', startedAt: new Date().toISOString(), step: 'scan', by: 'refresh 1' },
            if_version: held,
          },
        ]);
        held = w.versions['refresh/status'];
      },
    ],
    [
      '2. **The Chrome:**',
      async () => {
        await chrome.tabs();
        await chrome.navigate(R.meta.chatUrl);
        R.hv = await chrome.js('document.documentElement.dataset.mcHelper');
        await cmd(chrome, log, 'selfcheck', {});
      },
    ],
    [
      '**Replies first**',
      async () => {
        const rows = db.query('outbox', ['queued', 'sending']);
        const approved = R.meta.outboxAuto === true ? rows.filter(r => r.data.state === 'queued') : [];
        if (approved.length) {
          await postRows(R, db, chrome, log, approved);
          await chrome.navigate(R.meta.chatUrl);
        }
      },
    ],
    [
      '3. Scan with',
      async () => {
        const stops = R.meta.anchorMids.slice().reverse();
        await cmd(chrome, log, 'scan', { stops, base: R.meta.lastI });
        await cmd(chrome, log, 'capture', { base: R.meta.lastI });
        R.cap = JSON.parse((await chrome.js('window.__capText')) || '{"msgs":[]}');
      },
    ],
    [
      '8. Handle the outbox',
      async () => {
        const w = [];
        for (const row of db.query('outbox', ['sending'])) {
          const m = settleFind(row.data, R.cap.msgs);
          if (m)
            w.push({
              op: 'update',
              path: row.id,
              v: { state: 'sent', sentMid: m.m, sentAt: capTime(m).toISOString() },
              if_version: row.version,
            });
        }
        if (w.length) db.batch(w);
        db.batch([
          {
            op: 'update',
            path: 'refresh/status',
            v: { state: 'done', finishedAt: new Date().toISOString() },
            if_version: held,
          },
        ]);
      },
    ],
  ].map(([m, fn]) => ({ m, at: RF.indexOf(m), fn }));
  for (const x of parts)
    if (x.at < 0 || RF.indexOf(x.m, x.at + 1) >= 0) throw new Error('refresh SKILL.md: no single "' + x.m + '"');
  for (const x of order(parts.sort((a, b) => a.at - b.at))) await x.fn();
  return R;
}
const iso = (base, minutes) => new Date(base.getTime() + minutes * 60000).toISOString();
const row = (to, i, text, queuedAt, state = 'queued') => ({
  i,
  mid: 'mid.$mock' + i,
  to,
  snip: 'Message number ' + i + ' about trail shoes and packs',
  text,
  state,
  queuedAt,
});
const SMETA = {
  kind: 'messenger-catchup',
  chatUrl: URL,
  outboxAuto: true,
  helperPost: false,
  lastI: 99,
  anchorMids: ['mid.$mock97', 'mid.$mock98', 'mid.$mock99'],
  tz: 'UTC',
};
const MULTI = 'Yes, still here.\n\nPick it up Friday?';
/* one case's database, Chrome and log, on a fresh mock */
const freshS = async (b, docs, m = {}) => {
  const { ctx, p } = await fresh(b);
  await mode(p, m);
  const log = [];
  const db = fakeDB(docs, log);
  const chrome = fakeChrome(p, log);
  const sent = () => p.evaluate(() => window.mockSent.slice());
  return { ctx, p, log, db, chrome, sent };
};
const browserCalls = log => log.filter(x => /^(tabs_context_mcp|navigate|javascript_tool|key |cmd )/.test(x));
sim('S: send replies: the file gives what the sims run', async b => {
  // the steps, literals and code the S cases take from the replies skill's files
  ok(
    JSON.stringify(RS_STEPS.map(s => s.label)) ===
      JSON.stringify([
        'Read the outbox',
        'Check approval',
        'Take the run lock',
        'Find the Messenger tab',
        'Post',
        'Release and report',
      ]),
    'S: the replies skill lists its six steps (' + RS_STEPS.map(s => s.label).join(' | ') + ')',
  );
  ok(
    !!LOCK && !!ERR && !!DONE && WINDOW === 20 && BR.length === 2 && OB.length === 3,
    "S: the lock, its error and release, the 20 minutes, the two bridge lines and outbox.md's three code blocks are all found (" +
      JSON.stringify([LOCK, ERR, DONE, WINDOW]) +
      ')',
  );
  ok(
    /only \*\*after this refresh's import\*\*/.test(RS_OUTBOX) &&
      RS_OUTBOX.includes('`f:"You"`, `r` matching the row\'s `to`') &&
      RS_OUTBOX.includes(
        '`b` equal to the row\'s `text` (ignoring whitespace, and the "@" before a name in `mentions`: a sent mention may show without it), dated after `queuedAt`',
      ),
    'S: outbox.md\'s settle check, as settleFind runs it: after the import, f You, r matching to, b equal to text ("@" aside), after queuedAt',
  );
});
sim('S: send replies: nothing queued', async b => {
  // nothing queued: one read, then a line; only rows in sending: the same, and they stay for the next refresh
  let s = await freshS(b, {
    'meta/chat': SMETA,
    'refresh/status': { state: 'idle' },
    'outbox/r1': row('Ana', 110, 'Sounds good', iso(NOW, -90), 'sent'),
    'outbox/r2': row('Ben', 111, 'Maybe', iso(NOW, -80), 'cancelled'),
  });
  let R = await sendReplies(s);
  ok(
    JSON.stringify(s.log) === JSON.stringify(['query outbox', 'say no replies waiting']),
    'S: nothing queued: one read (query outbox), one line, no other call (' + JSON.stringify(s.log) + ')',
  );
  await s.ctx.close();
  s = await freshS(b, {
    'meta/chat': SMETA,
    'refresh/status': { state: 'idle' },
    'outbox/r1': row('Ana', 110, 'Sounds good', iso(NOW, -30), 'sending'),
  });
  R = await sendReplies(s);
  ok(
    s.log.length === 2 &&
      s.log[0] === 'query outbox' &&
      /next refresh settles/.test(R.said[0]) &&
      s.db.d['outbox/r1'].ver === 1,
    'S: only a row in sending: one read, a line saying the next refresh settles it, the row untouched (' +
      JSON.stringify(s.log) +
      ')',
  );
  await s.ctx.close();
});
/* the reply-check skill (F30 option C): meta/chat, then each active chat's outbox (an added chat's KEY_outbox), with
   the state and limit its SKILL.md gives, then a stop or the replies skill's run (modeled here for the first chat only) */
const RC = fs.readFileSync(D + 'plugin/skills/reply-check/SKILL.md', 'utf8');
async function replyCheck(s) {
  const where = JSON.parse((RC.match(/`where` `(\[[^`]+\])`/) || [])[1]);
  const limit = +(RC.match(/`limit` (\d+)/) || [])[1];
  if (where[0] !== 'state' || where[1] !== '==' || limit !== 1) throw new Error('reply-check: no state query, limit 1');
  const two = (RC.match(/^2\. .*$/m) || [''])[0];
  const active = (two.match(/whose `state` is `(\w+)`/) || [])[1];
  if (!two.includes('`ArtifactData get meta/chat`') || !active || !two.includes('`KEY_outbox`'))
    throw new Error('reply-check: no per-chat reads');
  const meta = s.db.get('meta/chat').data;
  const chats = meta.chats ? Object.entries(meta.chats).filter(([, c]) => c.state === active) : [['', { home: true }]];
  const found = chats
    .filter(([key, c]) => s.db.query(c.home ? 'outbox' : key + '_outbox', [where[2]]).slice(0, limit).length)
    .map(([key]) => key);
  if (!found.length) return s.log.push('say No replies waiting.'), null;
  s.log.push('hand over to replies' + (meta.chats ? ' for ' + found.join(',') : ''));
  if (meta.chats) return found;
  return sendReplies(s);
}
sim('S: reply check', { s: 15 }, async b => {
  // nothing queued (rows in sending, sent or cancelled only): meta/chat and one query, then stop; a queued row: the
  // replies skill posts it
  let s = await freshS(b, {
    'meta/chat': SMETA,
    'refresh/status': { state: 'idle' },
    'outbox/r0': row('Dee', 114, 'On my way', iso(NOW, -30), 'sending'),
    'outbox/r1': row('Ana', 110, 'Sounds good', iso(NOW, -90), 'sent'),
    'outbox/r2': row('Ben', 111, 'Maybe', iso(NOW, -80), 'cancelled'),
  });
  await replyCheck(s);
  ok(
    JSON.stringify(s.log) === JSON.stringify(['get meta/chat', 'query outbox', 'say No replies waiting.']),
    'S: reply check, nothing queued: meta/chat and one query, one line, no other call (' + JSON.stringify(s.log) + ')',
  );
  await s.ctx.close();
  s = await freshS(b, {
    'meta/chat': SMETA,
    'refresh/status': { state: 'idle' },
    'outbox/r1': row('Ana', 110, 'Still have the stove?', iso(NOW, -2)),
  });
  await replyCheck(s);
  const sent = await s.sent();
  ok(
    s.log[0] === 'get meta/chat' &&
      s.log[1] === 'query outbox' &&
      s.log[2] === 'hand over to replies' &&
      s.log[3] === 'query outbox' &&
      sent.length === 1 &&
      sent[0].text === 'Still have the stove?' &&
      s.db.d['outbox/r1'].v.state === 'sent' &&
      s.db.d['refresh/status'].v.state === 'done',
    'S: reply check, a queued row: handed to the replies skill, which posts it and releases the lock (' +
      JSON.stringify(s.log.slice(0, 5)) +
      ', ' +
      JSON.stringify(sent) +
      ')',
  );
  await s.ctx.close();
  // several chats: only active ones are read (paused, pending, hidden and deleted skipped), and only those with a
  // queued row are handed over; an active group's KEY_outbox (its queued comments, G3a) is read like a chat's
  const CHATS = {
    home: { home: true, state: 'active' },
    book: { state: 'active' },
    chess: { state: 'paused' },
    pend: { state: 'pending' },
    old: { state: 'hidden' },
    gone: { state: 'deleted' },
    gear: { kind: 'group', state: 'active', group: '1000000000000001' },
  };
  const comment = (text, state) => ({
    kind: 'comment',
    pid: '2000000000000004',
    n: 4,
    c: null,
    cid: null,
    rid: null,
    to: 'Ana Alvarez',
    snip: 'Post 4 about trail packs and stoves',
    text,
    state,
    queuedAt: iso(NOW, -3),
  });
  const skipped = {
    'chess_outbox/r1': row('Cy', 112, 'Paused chat', iso(NOW, -5)),
    'pend_outbox/r1': row('Cy', 112, 'Pending chat', iso(NOW, -5)),
    'old_outbox/r1': row('Cy', 112, 'Hidden chat', iso(NOW, -5)),
    'gone_outbox/r1': row('Cy', 112, 'Deleted chat', iso(NOW, -5)),
  };
  s = await freshS(
    b,
    Object.assign(
      {
        'meta/chat': Object.assign({}, SMETA, { chats: CHATS }),
        'refresh/status': { state: 'idle' },
        'book_outbox/r1': row('Ben', 111, 'Still have the book?', iso(NOW, -2)),
        'gear_outbox/r1': comment('Is the stove still here?', 'queued'),
      },
      skipped,
    ),
  );
  let found = await replyCheck(s);
  ok(
    JSON.stringify(s.log) ===
      JSON.stringify([
        'get meta/chat',
        'query outbox',
        'query book_outbox',
        'query gear_outbox',
        'hand over to replies for book,gear',
      ]) && JSON.stringify(found) === '["book","gear"]',
    "S: reply check, several chats and a group: meta/chat, then each active chat's and group's outbox (1 + 3 reads); an added chat's queued reply and the group's queued comment are handed over for those only; paused, pending, hidden and deleted chats are never read (" +
      JSON.stringify(s.log) +
      ')',
  );
  await s.ctx.close();
  s = await freshS(
    b,
    Object.assign(
      {
        'meta/chat': Object.assign({}, SMETA, { chats: CHATS }),
        'refresh/status': { state: 'idle' },
        'book_outbox/r1': row('Ben', 111, 'On its way', iso(NOW, -30), 'sending'),
        'gear_outbox/r1': comment('Is the stove still here?', 'sending'),
      },
      skipped,
    ),
  );
  found = await replyCheck(s);
  ok(
    JSON.stringify(s.log) ===
      JSON.stringify([
        'get meta/chat',
        'query outbox',
        'query book_outbox',
        'query gear_outbox',
        'say No replies waiting.',
      ]) && found === null,
    'S: reply check, several chats and a group, nothing queued in an active chat or group (a comment still sending): one line and stop (' +
      JSON.stringify(s.log) +
      ')',
  );
  await s.ctx.close();
});
sim('S: send replies: a refresh holds the lock', async b => {
  // a refresh's live lock: the Messenger tab is never touched and nothing is written
  let s = await freshS(b, {
    'meta/chat': SMETA,
    'refresh/status': {
      state: 'running',
      startedAt: new Date(Date.now() - 5 * 60000).toISOString(),
      step: 'scan',
      by: 'refresh 7',
    },
    'outbox/r1': row('Ana', 110, 'Sounds good', iso(NOW, -3)),
  });
  let R = await sendReplies(s);
  ok(
    JSON.stringify(s.log.slice(0, 3)) === JSON.stringify(['query outbox', 'get meta/chat', 'get refresh/status']) &&
      !browserCalls(s.log).length &&
      !s.log.some(x => x.startsWith('batch')) &&
      /refresh is running/.test(R.said[0]) &&
      s.db.d['outbox/r1'].v.state === 'queued' &&
      !(await s.sent()).length,
    'S: a live refresh lock: no browser call, no write, the row still queued, and a line saying the refresh posts it (' +
      JSON.stringify(s.log) +
      ')',
  );
  await s.ctx.close();
  // the Messenger tab open on another chat: not taken over; the lock taken is released as an error
  s = await freshS(b, {
    'meta/chat': Object.assign({}, SMETA, { chatUrl: URL + '?t=gear' }),
    'refresh/status': { state: 'idle' },
    'outbox/r1': row('Ana', 110, 'Sounds good', iso(NOW, -3)),
  });
  await s.p.goto(URL + '?t=other');
  R = await sendReplies(s);
  const st = s.db.d['refresh/status'].v;
  ok(
    JSON.stringify(browserCalls(s.log)) === JSON.stringify(['tabs_context_mcp']) &&
      st.state === 'error' &&
      st.message === 'Messenger tab is on another chat' &&
      s.db.d['outbox/r1'].v.state === 'queued',
    'S: a Messenger tab on another chat: only listed, never navigated or typed in; the lock ends as an error (' +
      JSON.stringify([browserCalls(s.log), st]) +
      ')',
  );
  await s.ctx.close();
});
sim('S: send replies: approved rows are posted', { s: 20 }, async b => {
  // outboxAuto on: both queued rows go out by outbox.md's three calls, oldest first; a stale lock is taken over
  const t0 = Date.now();
  const s = await freshS(b, {
    'meta/chat': SMETA,
    'refresh/status': {
      state: 'running',
      startedAt: new Date(Date.now() - 30 * 60000).toISOString(),
      step: 'scan',
      by: 'refresh 6',
    },
    'outbox/r0': row('Dee', 114, 'On my way', iso(NOW, -200), 'sending'),
    'outbox/r2': row('Ben', 111, 'Still have the stove?', iso(NOW, -2)),
    'outbox/r1': row('Ana', 110, MULTI, iso(NOW, -5)),
  });
  const R = await sendReplies(s);
  const sent = await s.sent();
  const r1 = s.db.d['outbox/r1'].v;
  const r2 = s.db.d['outbox/r2'].v;
  const st = s.db.d['refresh/status'].v;
  const writes = s.log.filter(x => x.startsWith('batch'));
  ok(
    sent.length === 2 &&
      sent[0].to === 'mid.$mock110' &&
      sent[0].text === MULTI &&
      sent[1].to === 'mid.$mock111' &&
      sent[1].text === 'Still have the stove?',
    'S: both approved replies went out, oldest first, each as a reply to its message, line breaks kept (' +
      JSON.stringify(sent) +
      ')',
  );
  ok(
    r1.state === 'sent' &&
      r1.sentMid === 'mid.$sent1' &&
      r2.state === 'sent' &&
      r2.sentMid === 'mid.$sent2' &&
      [r1, r2].every(
        r =>
          Date.parse(r.sentAt) >= NOW.getTime() - 1000 &&
          Date.parse(r.sentAt) <= NOW.getTime() + Date.now() - t0 + 1000,
      ),
    'S: each row written sent with the new message id and the clock time of its confirm (' +
      JSON.stringify([r1, r2]) +
      ')',
  );
  ok(
    JSON.stringify(writes) ===
      JSON.stringify([
        'batch set refresh/status running',
        'batch update outbox/r1 sending',
        'batch update outbox/r1 sent, update outbox/r2 sending',
        'batch update outbox/r2 sent',
        'batch update refresh/status done',
      ]) && s.db.ourSending === 1,
    "S: the lock, each row's sending before its Enter, a row's sent with the next row's sending, then the release; never two of this run's rows in sending (" +
      JSON.stringify(writes) +
      ')',
  );
  ok(
    s.log.indexOf('batch set refresh/status running') < s.log.indexOf('tabs_context_mcp') &&
      s.log.indexOf('batch update outbox/r1 sending') < s.log.indexOf('key Enter') &&
      st.state === 'done' &&
      !!st.finishedAt &&
      st.step === 'replies' &&
      st.by === 'send replies',
    'S: the lock is taken before the tab is touched and released as done, keeping step and by (' +
      JSON.stringify(st) +
      ')',
  );
  ok(
    s.db.d['outbox/r0'].ver === 1 && s.db.d['outbox/r0'].v.state === 'sending' && !s.log.includes('get chunks'),
    "S: a row an earlier run left in sending is left for the next refresh's settle check, and no chunk is read",
  );
  ok(R.said.length === 1, 'S: one report line (' + JSON.stringify(R.said) + ')');
  await s.ctx.close();
});
sim("S: send replies: with the helper's post", async b => {
  // helperPost on (helper 2.0+): the row's sending lands before post starts, and post's result settles it
  const s = await freshS(b, {
    'meta/chat': Object.assign({}, SMETA, { helperPost: true }),
    'refresh/status': { state: 'done' },
    'outbox/r1': row('Ana', 110, MULTI, iso(NOW, -5)),
  });
  await sendReplies(s);
  const r1 = s.db.d['outbox/r1'].v;
  const sent = await s.sent();
  ok(
    s.log.indexOf('batch update outbox/r1 sending') < s.log.indexOf('cmd post') &&
      !s.log.includes('key Enter') &&
      r1.state === 'sent' &&
      r1.sentMid === 'mid.$sent1' &&
      sent.length === 1 &&
      sent[0].text === MULTI,
    'S: with helperPost, the sending write, then one post, then sent with its mid (' +
      JSON.stringify([s.log.filter(x => /batch|cmd/.test(x)), r1]) +
      ')',
  );
  await s.ctx.close();
});
sim('S: send replies: unapproved rows are never posted', { s: 15 }, async b => {
  // outboxAuto off: "send replies" lists them and asks; nothing is locked, opened or sent until a yes to that exact text
  const docs = {
    'meta/chat': Object.assign({}, SMETA, { outboxAuto: false }),
    'refresh/status': { state: 'idle' },
    'outbox/r1': row('Ana', 110, 'Sounds good, Friday works', iso(NOW, -5)),
  };
  let s = await freshS(b, docs);
  let R = await sendReplies(s);
  ok(
    JSON.stringify(s.log.slice(0, 2)) === JSON.stringify(['query outbox', 'get meta/chat']) &&
      s.log.length === 3 &&
      /Ana/.test(R.said[0]) &&
      R.said[0].includes('Message number 110') &&
      R.said[0].includes('Sounds good, Friday works') &&
      s.db.d['refresh/status'].ver === 1 &&
      s.db.d['outbox/r1'].v.state === 'queued',
    'S: not approved: lists who it is to, their message and the exact reply, then stops: no lock, no browser call (' +
      JSON.stringify(s.log) +
      ')',
  );
  R = await sendReplies(Object.assign({}, s, { yes: ['Sounds good'] }));
  ok(
    !browserCalls(s.log).length && !(await s.sent()).length && s.db.d['outbox/r1'].v.state === 'queued',
    'S: a yes to other text approves nothing: still no browser call, nothing sent',
  );
  await s.ctx.close();
  s = await freshS(b, docs);
  R = await sendReplies(Object.assign({}, s, { yes: ['Sounds good, Friday works'] }));
  const sent = await s.sent();
  ok(
    sent.length === 1 && sent[0].text === 'Sounds good, Friday works' && s.db.d['outbox/r1'].v.state === 'sent',
    'S: a yes to that exact text: it goes out and is written sent (' + JSON.stringify(sent) + ')',
  );
  await s.ctx.close();
});
/* replies first: a reply from an earlier run whose confirm was lost (r0, in sending) is already in Messenger, and r1 is
   queued and approved */
const freshFirst = async b => {
  const s = await freshS(b, {
    'meta/chat': SMETA,
    'refresh/status': { state: 'done' },
    'outbox/r0': row('Ben', 111, 'Still have the stove?', iso(NOW, -10), 'sending'),
    'outbox/r1': row('Ana', 110, MULTI, iso(NOW, -5)),
  });
  await bridge(s.p, 'post', {
    mid: 'mid.$mock111',
    to: 'Ben',
    snip: 'Message number 111',
    text: 'Still have the stove?',
    helperPost: true,
  });
  return s;
};
sim('S: replies first in a refresh', { s: 25 }, async b => {
  // the refresh's own order: the reply goes out before the scan, so this run's capture holds it and step 8 settles
  const s = await freshFirst(b);
  const R = await refreshRun(s);
  const r0 = s.db.d['outbox/r0'].v;
  const r1 = s.db.d['outbox/r1'].v;
  const mine = R.cap.msgs.filter(m => m.f === 'You' && /^mid\.\$sent/.test(m.m));
  ok(
    s.log.indexOf('key Enter') > s.log.indexOf('cmd selfcheck') &&
      s.log.indexOf('key Enter') < s.log.indexOf('cmd scan'),
    'S: replies first: the reply is sent after selfcheck and before the scan starts (' +
      JSON.stringify(s.log.filter(x => /cmd|key Enter|navigate/.test(x))) +
      ')',
  );
  ok(
    r1.state === 'sent' &&
      r1.sentMid === 'mid.$sent2' &&
      mine.some(m => m.m === 'mid.$sent2' && sq(m.b) === sq(MULTI) && m.r === 'Ana'),
    "S: this run's capture holds the reply it posted, under the id its confirm gave (" +
      JSON.stringify(mine.map(m => [m.m, m.r, m.b])) +
      ')',
  );
  const asIfPending = settleFind(Object.assign({}, r1, { state: 'sending' }), R.cap.msgs);
  ok(
    asIfPending && asIfPending.m === r1.sentMid,
    "S: so a row the replies-first post left in sending is settled by the same run's step 8 (" +
      JSON.stringify(asIfPending && asIfPending.m) +
      ')',
  );
  ok(
    r0.state === 'sent' &&
      r0.sentMid === 'mid.$sent1' &&
      !!r0.sentAt &&
      s.log.indexOf('batch update outbox/r0 sent') > s.log.indexOf('cmd capture'),
    "S: an earlier run's row in sending is settled from the saved messages after the capture, never before the scan (" +
      JSON.stringify(r0) +
      ')',
  );
  await s.ctx.close();
});
sim('S: replies after the scan (control)', { s: 25 }, async b => {
  // the same run with Replies first moved after the scan: the capture misses the reply, so a pending row would wait
  const s = await freshFirst(b);
  const R = await refreshRun(
    Object.assign({}, s, {
      order: parts => {
        const k = parts.findIndex(x => x.m === '**Replies first**');
        const [rf] = parts.splice(k, 1);
        /* after the capture the tab shows COPY CAPTURE: back to the chat first, as step 5 does */
        const back = Object.assign({}, rf, { fn: async () => (await s.chrome.navigate(SMETA.chatUrl), rf.fn()) });
        parts.splice(parts.findIndex(x => x.m === '3. Scan with') + 1, 0, back);
        return parts;
      },
    }),
  );
  const r1 = s.db.d['outbox/r1'].v;
  ok(
    r1.state === 'sent' && !settleFind(Object.assign({}, r1, { state: 'sending' }), R.cap.msgs),
    "S (control): posted after the scan, the reply isn't in this run's capture, so the order the S case checks matters",
  );
  await s.ctx.close();
});

/* ---------- the runner: the cases above, SIM_JOBS at a time, each case's lines printed together when it ends ---------- */
const JOBS = Math.max(1, +process.env.SIM_JOBS || Math.max(4, 3 * os.cpus().length));
function pick(only) {
  if (!only) return CASES;
  const letters = /^[A-Z]+$/.test(only);
  const words = only.split(',').filter(Boolean);
  const want = new Set(CASES.filter(c => (letters ? only.includes(c.name[0]) : words.some(w => c.name.includes(w)))));
  for (const c of [...want]) for (const n of c.after) want.add(CASES.find(x => x.name === n));
  return CASES.filter(c => want.has(c));
}
async function main() {
  const t0 = Date.now();
  /* a promise a case left behind failing later fails the run, without taking the other cases' held lines with it */
  process.on('unhandledRejection', e => {
    console.log('FAIL unhandled rejection: ' + ((e && e.stack) || e));
    process.exitCode = 1;
  });
  const cases = pick(process.env.SIM_ONLY);
  /* a case that uses the clipboard and shares the browser is a bug in the test: fail it by name, not by a flake later */
  for (const c of cases)
    if (!c.own && /clipboard|(Control|Meta|ControlOrMeta)\+V|\.click\('#__copy'/.test(String(c.fn))) {
      console.log(
        'FAIL ' + c.name + ' uses the clipboard without { own: true }: it would share it with the other cases',
      );
      process.exitCode = 1;
    }
  const b = await chromium.launch();
  let free = JOBS;
  const waiting = [];
  const take = () => (free > 0 ? (free--, Promise.resolve()) : new Promise(r => waiting.push(r)));
  const give = () => (waiting.length ? waiting.shift()() : free++);
  const done = {};
  /* longest first, so the slowest cases don't start last; a case with "after" queues once those have ended */
  for (const c of cases.slice().sort((x, y) => y.s - x.s))
    done[c.name] = (async () => {
      await Promise.all(c.after.map(n => done[n]));
      await take();
      const lines = [];
      const start = Date.now();
      const secs = () => ((Date.now() - start) / 1000).toFixed(1) + ' s';
      const slow = setInterval(() => console.log('... ' + c.name + ' still running (' + secs() + ')'), 120000);
      /* own: a browser process of its own, so its own clipboard; closed when the case ends, crashed or not */
      let own = null;
      try {
        if (c.own) own = await chromium.launch();
        await LINES.run(lines, () => c.fn(own || b));
      } catch (e) {
        lines.push('FAIL ' + c.name + ' crashed: ' + ((e && e.stack) || e));
        process.exitCode = 1;
      }
      if (own) await own.close().catch(() => {});
      clearInterval(slow);
      give();
      console.log('--- ' + c.name + ' (' + secs() + ')\n' + lines.join('\n'));
    })();
  await Promise.all(Object.values(done));
  if (SHARED.cap1 && SHARED.cap2 && SHARED.cap3)
    fs.writeFileSync(D + 'tests/out/sim_caps.json', JSON.stringify([SHARED.cap1, SHARED.cap2, SHARED.cap3]));
  if (SHARED.first && SHARED.backfill && SHARED.multi) {
    const { first, backfill, multi } = SHARED;
    fs.writeFileSync(D + 'tests/out/sim_cap_photos.json', JSON.stringify({ first, backfill, multi }));
  }
  await b.close();
  console.log(
    'sim: ' + cases.length + ' cases in ' + ((Date.now() - t0) / 1000).toFixed(1) + ' s, ' + JOBS + ' at a time',
  );
}
main();
