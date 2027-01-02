// ==UserScript==
// @name         Messenger Catch-up Helper
// @namespace    https://claude.ai/
// @version      5.9
// @description  Jump-to-message links for your Messenger Catch-up page, plus the scan/verify/capture steps Claude runs during a refresh (and, for Facebook groups, reading their posts, comments and notifications). Read-only except opening the Reply box when you follow a Reply link, and posting a reply you queued only if you turned that on. It downloads GIFs from Facebook's image servers for your page (the permission Tampermonkey asks for).
// @match        https://www.facebook.com/messages/*
// @match        https://www.facebook.com/groups/*
// @match        https://www.facebook.com/notifications*
// @run-at       document-idle
// @grant        GM_xmlhttpRequest
// @grant        GM_getValue
// @grant        GM_setValue
// @grant        GM_deleteValue
// @connect      fbsbx.com
// @connect      fbcdn.net
// @updateURL    https://github.com/roopesh/messenger-catchup/releases/latest/download/helper.user.js
// @downloadURL  https://github.com/roopesh/messenger-catchup/releases/latest/download/helper.user.js
// ==/UserScript==
(function () {
  /* One copy runs per page. A copy already there (installed, or injected earlier) that is as new as this one or newer
     keeps the page. An older one gives way: Claude injects this file when the installed helper is too old (several
     chats need 2.3 or later). This copy then sets data-mc-helper to its version and answers the bridge; the older
     copy's bridge listener stays registered but is stopped before it runs (the bridge, below; owns()). */
  /* B68 (#93): with a @grant (3.7+, for GIFs) Tampermonkey runs the helper in its sandbox, where `window` is a proxy
     that an event's `view` refuses ("Failed to convert value to 'Window'"), so every synthetic click and hover threw.
     Events take the page's real window there (unsafeWindow), else none: the page's handlers don't need it. */
  const VIEW = (() => {
    for (const w of [window, typeof unsafeWindow !== 'undefined' ? unsafeWindow : null])
      try {
        if (w) return new MouseEvent('mc-probe', { view: w }), { view: w };
      } catch (e) {}
    return {};
  })();
  const root = document.documentElement;
  const had = [window.__mcHelper, root.getAttribute('data-mc-helper')].filter(Boolean).map(String);
  const num = v => v.split('.').map(n => +n || 0);
  const below = (a, b) => {
    const x = num(a),
      y = num(b);
    for (let k = 0; k < Math.max(x.length, y.length); k++)
      if ((x[k] || 0) !== (y[k] || 0)) return (x[k] || 0) < (y[k] || 0);
    return false;
  };
  const prev = window.__mcHelper;
  window.__mcHelper = '5.9';
  const V = window.__mcHelper;
  if (had.some(h => !below(h, V))) {
    window.__mcHelper = prev;
    return;
  }
  root.setAttribute('data-mc-helper', '5.9');
  /* still the copy that owns the page: it gives way only when data-mc-helper holds a newer version (a newer copy
     injected later takes over the same way); an attribute removed or rewritten by anything else doesn't silence it */
  const owns = () => !below(V, String(root.getAttribute('data-mc-helper') || ''));
  /* While a scan runs, clicks on links are swallowed so scrolling can't navigate away. Registered once per page load. */
  document.addEventListener(
    'click',
    e => {
      const a = e.target.closest && e.target.closest('a[href]');
      if (a && window.__rf && !window.__rf.done) e.preventDefault();
    },
    true,
  );
  /* Messenger's label on every message: "At <time>, <name>: <text>". The time is 12-hour ("9:15 AM") or 24-hour
     ("17:52"), after an optional day ("Yesterday", "Mon", "November 3, 2026", "3 November 2026"). */
  const AT = /^At (.*?\d{1,2}:\d{2}(?:\s?[AaPp][Mm])?), /;
  const N = s => (s || '').replace(/\s+/g, ' ').trim();
  /* B103/B104 (5.5): Messenger's text for a message that is only an attachment: "One image attached", "3 images
     attached", "One image attached, titled Happy Dance GIF" (and the video, GIF, sticker, file and attachment forms).
     ATT_LABEL is a whole bare label (the reader never stores one as text; the page and catchup.py use the same
     pattern for rows stored before 5.5). ATT_SNIP is the start of a queued reply's snip, which the page may have cut to
     120 characters. ATT_WORD is the reply bar's second line for an attachment ("Image" live). Keep the three
     patterns in step with the page's ATT_LABEL and catchup.py's ATT_LABEL. B129 (5.7): a photo group's label is
     "<Name> sent 4 photos", with the sender's own name: SENT_PH is its pattern (the page's and catchup.py's SENT_PH are
     the same) and attLabel(text, who) takes it only for that sender; ATT_SNIP takes it too, so a reply queued on such a
     row before 5.7 still counts as a photo reply. */
  const ATT_LABEL =
    /^(One|\d+) (images?|photos?|videos?|GIFs?|stickers?|files?|attachments?) attached(?:, titled .*)?$/;
  const ATT_SNIP =
    /^(?:(One|\d+) (images?|photos?|videos?|GIFs?|stickers?|files?|attachments?) attached\b|.+ sent \d+ photos$)/;
  const SENT_PH = /^(.+) sent \d+ photos$/;
  const attLabel = (s, who) => ATT_LABEL.test(s) || (x => !!x && x[1] === who)(SENT_PH.exec(s));
  const ATT_WORD = /^(?:(?:One|\d+) )?(?:images?|photos?|GIFs?|videos?|stickers?|files?|attachments?)$/i;
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  /* B67: Messenger's who-reacted dialog ("Message reactions"), shared by the scan and react (B79): found by its own
     label or heading (Facebook keeps a hidden Notifications dialog in the page), read row by row, closed with Escape. */
  const EMO = /\p{Extended_Pictographic}(?:️|\p{Emoji_Modifier}|‍\p{Extended_Pictographic})*/u;
  const EMOG = new RegExp(EMO.source, 'gu');
  const dlgName = d => {
    const lab = (d.getAttribute('aria-label') || '').trim();
    if (lab) return lab;
    const by = d.getAttribute('aria-labelledby');
    const le = by && document.getElementById(by);
    if (le) return (le.textContent || '').trim();
    const h = d.querySelector('h1,h2,h3,h4,[role="heading"]');
    return h ? (h.textContent || '').trim() : '';
  };
  const rxDialog = () =>
    Array.from(document.querySelectorAll('[role="dialog"]')).find(
      d => dlgName(d) === 'Message reactions' && d.getBoundingClientRect().height > 0,
    ) || null;
  const rxEsc = async () => {
    for (let t = 0; t < 2; t++) {
      const d = rxDialog();
      if (!d) return true;
      const at = document.activeElement && d.contains(document.activeElement) ? document.activeElement : d;
      const k = { key: 'Escape', code: 'Escape', keyCode: 27, which: 27, bubbles: true, cancelable: true };
      at.dispatchEvent(new KeyboardEvent('keydown', k));
      at.dispatchEvent(new KeyboardEvent('keyup', k));
      for (let w = 0; w < 10; w++) {
        await sleep(150);
        if (!rxDialog()) return true;
      }
    }
    return false;
  };
  const rowEmoji = n => {
    const t = (n.innerText || n.textContent || '').match(EMO);
    if (t) return t[0];
    for (const x of n.querySelectorAll('img[alt],[aria-label]')) {
      const v = (x.getAttribute('alt') || x.getAttribute('aria-label') || '').trim();
      const mm = v.match(EMO);
      if (mm && mm[0] === v) return v;
    }
    return '';
  };
  const rowName = n =>
    (n.innerText || n.textContent || '')
      .split('\n')
      .map(s => s.replace(EMOG, '').trim())
      /* B80: the tab row's labels ("All 3", "More") are never a name, even when a copy of the row isn't in its tablist */
      .filter(
        s =>
          s &&
          !/^click to remove$/i.test(s) &&
          !/^\d+$/.test(s) &&
          s !== 'Message reactions' &&
          !/^(all \d+|more)$/i.test(s),
      )[0] || '';
  /* the rows: the smallest elements holding a name and an emoji (never the tab row); "Click to remove" is looked
     for in the widest block around a row that holds no other row */
  const rxRows = d => {
    const ok = n => !n.closest('[role="tablist"],[role="tab"]') && n !== d && !!rowEmoji(n) && !!rowName(n);
    const all = Array.from(d.querySelectorAll('*')).filter(ok);
    const rows = all.filter(n => !all.some(o => o !== n && n.contains(o)));
    const out = [];
    for (const n of rows) {
      let w = n;
      while (w.parentElement && w.parentElement !== d && rows.filter(r => w.parentElement.contains(r)).length === 1)
        w = w.parentElement;
      const you = /(^|\n)\s*click to remove\s*($|\n)/i.test(w.innerText || w.textContent || '');
      const row = [you ? 'You' : rowName(n).slice(0, 80), rowEmoji(n)];
      if (!out.some(x => x[0] === row[0] && x[1] === row[1])) out.push(row);
    }
    return out.slice(0, 60);
  };
  /* The sender in a label: the name Messenger prints (a nickname or the first name), or "You". B105 (5.5): a shown
     name can hold ": " itself (a nickname like "Cy: Night Owl"), so with a list of known names the longest one that
     fits wins; without a list (or none fits) the name ends at the first ": " as before. */
  const nameOf = (label, names) => {
    const a = String(label || '').replace(AT, '');
    if (names && names.length) {
      let best = '';
      for (const n of names)
        if (typeof n === 'string' && n.length > best.length && (a === n || a.indexOf(n + ': ') === 0)) best = n;
      if (best) return best;
    }
    const k = a.indexOf(': ');
    return k > 0 ? a.slice(0, k) : a;
  };
  const LANG = l =>
    'page language is "' +
    l +
    '", not English: the reader reads Messenger\'s English labels, so dates, replies and names may be missed (Facebook settings › Language: English)';
  const CLOCK24 =
    '24-hour clock (times like 17:52): read and stored as 12-hour times; this form is tested on a simulated Messenger only';
  /* A message's date from its Messenger time label: "9:15 AM" (today), "Yesterday 9:15 AM", "Monday 9:15 AM" or "Mon 9:15 AM"
   (the last 7 days), "November 3, 2026 9:15 AM", "Nov 3 9:15 AM" or "3 Nov 2026 17:52" (a year-less date in the future
   means last year). Returns "YYYY-MM-DD", or null for a label it can't read. */
  function mcDate(when, now) {
    now = now || new Date();
    const W = ['sunday', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday'],
      M = [
        'january',
        'february',
        'march',
        'april',
        'may',
        'june',
        'july',
        'august',
        'september',
        'october',
        'november',
        'december',
      ];
    const ymd = d =>
      d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
    const ago = n => {
      const d = new Date(now);
      d.setDate(d.getDate() - n);
      return ymd(d);
    };
    const pick = (names, w) => {
      w = w.toLowerCase();
      return w.length >= 3 ? names.findIndex(x => x.indexOf(w) === 0) : -1;
    };
    const day = (y, mi, d) => {
      let x = new Date(y ? +y : now.getFullYear(), mi, +d);
      if (!y && x - now > 864e5) x = new Date(now.getFullYear() - 1, mi, +d);
      return ymd(x);
    };
    const s = String(when || '').trim();
    if (/^\d{1,2}:\d{2}/.test(s) || /^today\b/i.test(s)) return ymd(now);
    if (/^yesterday\b/i.test(s)) return ago(1);
    const md = s.match(/^([A-Za-z]+)\.? (\d{1,2})(?![\d:])(?:,? (\d{4}))?/);
    if (md && pick(M, md[1]) >= 0) return day(md[3], pick(M, md[1]), md[2]);
    const dm = s.match(/^(\d{1,2}) ([A-Za-z]+)\.?(?:,? (\d{4}))?(?![\d:])/);
    if (dm && pick(M, dm[2]) >= 0) return day(dm[3], pick(M, dm[2]), dm[1]);
    const dw = s.match(/^([A-Za-z]+)\.?\s/);
    if (dw) {
      const wi = pick(W, dw[1]);
      if (wi >= 0) return ago((now.getDay() - wi + 7) % 7 || 7);
    }
    return null;
  }
  window.__mcDate = mcDate;
  /* Minutes after midnight from a label's time, 12- or 24-hour (the last time in it); null when it has none. */
  function mcMinutes(when) {
    const all = [...String(when || '').matchAll(/(\d{1,2}):(\d{2})(?:\s?([AaPp])[Mm])?/g)];
    if (!all.length) return null;
    const t = all[all.length - 1];
    const h = t[3] ? (+t[1] % 12) + (/p/i.test(t[3]) ? 12 : 0) : +t[1];
    return h > 23 || +t[2] > 59 ? null : h * 60 + +t[2];
  }
  /* The scrolling message list. Path "message": the nearest scrollable ancestor of a message that holds (nearly) all of
     the log's messages, so a scrollable box inside one message (a code block, a carousel) is never taken for the list.
     Failing that, helper 1.9's rule, the first scrollable element in the chat log ("first-div"), or a scrollable ancestor
     with nothing to scroll yet ("message-short", a chat too short to scroll). Returns {el, path} or null. */
  function mcScroller(log) {
    if (!log) return null;
    const can = x => /(auto|scroll)/.test(getComputedStyle(x).overflowY);
    const all = log.querySelectorAll('[data-message-id]').length;
    const most = x => x.querySelectorAll('[data-message-id]').length >= Math.max(1, all * 0.9);
    const m = log.querySelector('[data-message-id]');
    let quiet = null;
    for (let x = m && m.parentElement; x && x !== document.body; x = x.parentElement) {
      if (!can(x) || !most(x)) continue;
      if (x.scrollHeight > x.clientHeight) return { el: x, path: log.contains(x) ? 'message' : 'message-outside-log' };
      quiet = quiet || x;
    }
    const first = Array.from(log.querySelectorAll('div')).find(x => can(x) && x.scrollHeight > x.clientHeight);
    if (first) return { el: first, path: 'first-div' };
    return quiet ? { el: quiet, path: 'message-short' } : null;
  }
  /* Messenger shows a spinner at the top of the list while it loads older messages: that isn't the top of the chat. Only a
     visible progress bar near the top of the list counts, never one inside a message (a poll, a voice clip, an upload). */
  function loadingTop(sc) {
    if (!sc) return false;
    const r = sc.getBoundingClientRect();
    return Array.from(sc.querySelectorAll('[role="progressbar"]')).some(p => {
      if (p.closest('[data-message-id]')) return false;
      const b = p.getBoundingClientRect();
      const seen = p.checkVisibility
        ? p.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })
        : !!p.offsetParent;
      return seen && b.height > 0 && b.width > 0 && b.top < r.top + 200;
    });
  }
  /* B140 (#272): some chats' history answers only wheel input: at the top of what has loaded, setting scrollTop asks
     Messenger for nothing more (no spinner), while a wheel turn up loads older messages at once. A turn is a wheel event
     (VIEW: the page's window in Tampermonkey's sandbox, B68) plus the same distance by scrollBy, as a person's wheel. */
  const WHEEL = { dy: -800, ms: 700, screens: 3, quiet: 2 };
  function wheelUp(s) {
    try {
      s.dispatchEvent(
        new WheelEvent(
          'wheel',
          Object.assign({ deltaY: WHEEL.dy, deltaMode: 0, bubbles: true, cancelable: true }, VIEW),
        ),
      );
    } catch (e) {}
    s.scrollBy(0, WHEEL.dy);
  }
  /* One per command (a scan, a verify, a people scan). tick(s, grew) after each step's collect: a turn followed by new
     messages within 2 steps turns wheel mode on for the rest of the command; before that, WHEEL.quiet steps in a row
     with nothing new, no movement and no spinner send a turn (and again every WHEEL.quiet steps). near(s): wheel mode
     is on and the list is within WHEEL.screens screens of the top, so the step is a turn and a WHEEL.ms wait. rest(): a
     new pass (the verify's retry) starts its quiet count over; wheel mode stays. */
  function wheeler() {
    const W = { on: false, turns: 0, quiet: 0, wait: 0, last: null };
    W.turn = s => {
      wheelUp(s);
      W.turns++;
      W.wait = 2;
    };
    W.tick = (s, grew) => {
      const top = s.scrollTop;
      const still = !grew && W.last != null && Math.abs(top - W.last) <= 2;
      W.last = top;
      if (grew && W.wait > 0) W.on = true;
      if (W.wait > 0) W.wait--;
      if (!W.on && still && !loadingTop(s)) {
        if (++W.quiet % WHEEL.quiet === 0) W.turn(s);
      } else W.quiet = 0;
    };
    W.near = s => W.on && s.scrollTop < s.clientHeight * WHEEL.screens;
    W.rest = () => {
      W.last = null;
      W.quiet = 0;
      W.wait = 0;
    };
    W.out = () => ({ on: W.on, turns: W.turns });
    return W;
  }
  const TOP_TRIES = 8;
  const TOP_MS = 12000;
  /* The top-of-chat wait: TOP_TRIES steps and TOP_MS with nothing new. A test option, topMs, shortens it: topMs with
     nothing new, and at least 2 steps at the top (the steps scale with it, 8 at the default 12 s). */
  const topWait = o => {
    const ms = +(o && o.topMs) || TOP_MS;
    return { ms, tries: Math.max(2, Math.min(TOP_TRIES, Math.round((ms * TOP_TRIES) / TOP_MS))) };
  };
  /* The sender's avatar (a ~28 px square image at the message's left edge) carries their full name as alt text; the
     name Messenger prints is a nickname or the first name. Reaction emoji and "seen" faces are smaller. Messenger shows
     the avatar once per run of messages from one sender; the scan gives the run's other messages its name (avr). */
  function avatar(e) {
    const er = e.getBoundingClientRect();
    /* B60: a name has a letter in it; a big emoji image (an emoji-only message) can be avatar-sized too */
    const im = Array.from(e.querySelectorAll('img[alt]')).find(i => {
      const r = i.getBoundingClientRect();
      const a = i.alt.trim();
      return (
        r.width >= 24 &&
        r.width <= 40 &&
        Math.abs(r.width - r.height) < 2 &&
        r.left - er.left < 60 &&
        /\p{L}/u.test(a) &&
        !/^(GIF|Photo|Sticker|Open|Seen)\b/.test(a)
      );
    });
    const a = im ? im.alt.trim() : '';
    return a.length <= 80 ? a : '';
  }
  /* A photo link with no Facebook CDN image in it: the capture would miss that photo. Videos are left out. */
  function photoNoImage(e) {
    if (!e.querySelector('a[href*="messenger_media"]') || e.querySelector('video')) return false;
    return !Array.from(e.querySelectorAll('a[href*="messenger_media"] img, [aria-label^="Open photo"] img')).some(i =>
      /fbcdn/.test(i.currentSrc || i.getAttribute('src') || ''),
    );
  }
  /* R16: a message's photo links ("tiles") in page order, so a photo keeps its slot k even when an image before it
     hasn't loaded yet (a quick backfill scan). Each: {u, aid, kind}. aid = Messenger's attachment id from the link's
     attachment_id ('' when there is none). kind: "photo" (a Facebook image, u its URL), "gif" (only a small Facebook
     image, a GIF's still, or a GIF or video), "other" (an image from elsewhere: GIPHY), or "unloaded": nothing loaded
     yet (no image at all, an image with no source, or a data:/blob: placeholder).
     B112 (5.6): with detail, each also carries el (its element, in memory only), sz ("<w>x<h>": the first image's natural
     size, else the element's box) and, for "unloaded" and "other", why: "data", "blob", "no-img" or "other-host". */
  function photoRaw(e, detail) {
    const links = Array.from(e.querySelectorAll('a[href*="messenger_media"]'));
    let cands = links.length ? links : Array.from(e.querySelectorAll('[aria-label^="Open photo"]'));
    cands = cands.filter(x => !cands.some(y => y !== x && y.contains(x)));
    const src = i => i.currentSrc || i.getAttribute('src') || '';
    return cands.map(t => {
      const a = t.matches('a[href*="messenger_media"]') ? t : t.querySelector('a[href*="messenger_media"]');
      const m = a && (a.getAttribute('href') || '').match(/[?&]attachment_id=(\d+)/);
      const aid = m ? m[1] : '';
      const im = Array.from(t.querySelectorAll('img'));
      const fb = im.filter(i => /fbcdn/.test(src(i)));
      const big = fb.filter(i => !(i.naturalWidth && i.naturalWidth <= 220 && i.naturalHeight <= 120));
      let r;
      if (big.length) r = { u: src(big[0]), aid, kind: 'photo' };
      else if (fb.length || t.querySelector('video') || im.some(i => i.alt === 'GIF Image'))
        r = { u: '', aid, kind: 'gif' };
      else if (im.some(i => /^https?:/.test(src(i)))) r = { u: '', aid, kind: 'other' };
      else r = { u: '', aid, kind: 'unloaded' };
      if (!detail) return r;
      r.el = t;
      if (r.kind === 'other') r.why = 'other-host';
      if (r.kind === 'unloaded') {
        const s0 = im.map(src).find(Boolean) || '';
        r.why = /^data:/.test(s0) ? 'data' : /^blob:/.test(s0) ? 'blob' : 'no-img';
      }
      const b = t.getBoundingClientRect();
      r.sz =
        im[0] && im[0].naturalWidth > 0
          ? im[0].naturalWidth + 'x' + im[0].naturalHeight
          : Math.round(b.width) + 'x' + Math.round(b.height);
      return r;
    });
  }
  /* The photos among the tiles (loaded or not). The same image twice is one photo, as before. When photos of one
     message share an attachment id, the ids can't tell them apart: all of that message's ids are dropped, so its photos
     match by position as before helper 2.1, and shared is set (a scan warning). */
  function tilesOf(raw) {
    let t = raw.filter(x => x.kind === 'photo' || x.kind === 'unloaded');
    t = t.filter((x, j) => !x.u || t.findIndex(y => y.u === x.u) === j);
    const ids = t.map(x => x.aid).filter(Boolean);
    const shared = new Set(ids).size < ids.length;
    return { tiles: t.map(x => ({ u: x.u, aid: shared ? '' : x.aid })), shared };
  }
  function photoInfo(e) {
    const imgs = Array.from(
      e.querySelectorAll('a[href*="messenger_media"] img, [aria-label^="Open photo"] img'),
    ).filter(i => i.currentSrc && /fbcdn/.test(i.currentSrc));
    const big = imgs.filter(i => !(i.naturalWidth && i.naturalWidth <= 220 && i.naturalHeight <= 120));
    const raw = photoRaw(e);
    return Object.assign(
      {
        srcs: [...new Set(big.map(i => i.currentSrc))],
        raw,
        gif: !!e.querySelector('img[alt="GIF Image"]') || (imgs.length > 0 && big.length === 0),
        /* F39: the GIF's own image (Facebook serves an animated WebP from cdn.fbsbx.com). #172: one picked from
           Messenger's GIF search has its title as alt text (and a GIPHY image on static.xx.fbcdn.net beside it), so
           any cdn.fbsbx.com image in the message's media link counts too */
        gu: [
          ...new Set(
            Array.from(e.querySelectorAll('img[alt="GIF Image"], a[href*="messenger_media"] img'))
              .filter(i => i.alt === 'GIF Image' || /^https:\/\/cdn\.fbsbx\.com\//.test(i.currentSrc || ''))
              .map(i => i.currentSrc || i.getAttribute('src') || '')
              .filter(u => /^https:\/\//.test(u)),
          ),
        ],
      },
      tilesOf(raw),
    );
  }
  /* The scan reads a message many times while it scrolls: keep what each read saw, tile by tile. Two reads line up when
     they saw as many tiles with no ids that disagree, or when both have distinct ids on every tile; then each tile keeps
     the better read: a loaded photo over a GIF or another image, over one not loaded yet. Reads that don't line up: the
     one that saw more tiles loaded (or recognised), then the one with more tiles. */
  const RANK = { photo: 3, gif: 2, other: 2, unloaded: 1 };
  function mergePh(a, b) {
    if (!a || !a.raw) return b;
    const ar = a.raw;
    const br = b.raw;
    const better = (x, y) => (RANK[y.kind] > RANK[x.kind] ? y : x);
    const ided = r => r.every(x => x.aid) && new Set(r.map(x => x.aid)).size === r.length;
    let raw;
    if (ar.length === br.length && ar.every((x, j) => !x.aid || !br[j].aid || x.aid === br[j].aid))
      raw = ar.map((x, j) => better(x, br[j]));
    else if (ided(ar) && ided(br)) {
      const base = br.length >= ar.length ? br : ar;
      const other = base === br ? ar : br;
      raw = base.map(x => better(x, other.find(y => y.aid === x.aid) || x));
    } else {
      const known = r => r.filter(x => x.kind !== 'unloaded').length;
      raw = known(br) > known(ar) || (known(br) === known(ar) && br.length >= ar.length) ? br : ar;
    }
    return Object.assign(
      {
        srcs: a.srcs.length > b.srcs.length ? a.srcs : b.srcs,
        raw,
        gif: !!(a.gif || b.gif),
        gu: ((a.gu || []).length >= (b.gu || []).length ? a.gu : b.gu) || [],
      },
      tilesOf(raw),
    );
  }
  /* for tests: read and merge photo tiles as the scan does */
  window.__mcPh = { photoInfo, mergePh };
  const refList = refs => refs.slice(0, 3).join(', ') + (refs.length > 3 ? ', …' : '');
  /* Reply markers that disagree. Without this a reworded "X replied to Y" line reads as a reply to nobody, and both
     markers reworded read as no replies at all. items: [{text, reply (has a "Go to replied message" link), ref}]. */
  function replyWarn(items) {
    const w = [];
    const line = it => / replied to /.test((it.text || '').split('\n')[0]);
    const noLine = items.filter(it => it.reply && !line(it));
    const quoteOnly = items.filter(it => !it.reply && !line(it) && (it.text || '').includes('Original message:'));
    if (noLine.length)
      w.push(
        noLine.length +
          ' reply link(s) without an "X replied to Y" line (' +
          refList(noLine.map(it => it.ref)) +
          "): who they reply to can't be read, so they get no Messenger link (perr noreplyline). Messenger may have reworded that line",
      );
    if (quoteOnly.length)
      w.push(
        quoteOnly.length +
          ' message(s) with an "Original message:" quote but no reply link or reply line (' +
          refList(quoteOnly.map(it => it.ref)) +
          '): their reply links are missed. Messenger may have reworded its reply markers',
      );
    return w;
  }
  /* Times that go backwards, or lie in the future, mean dates are being read wrong: a time-only label taken as today when
     it isn't, or messages out of order. A step back of an hour or less is allowed (clock changes). seq: [{when, ref}]. */
  function timeWarn(seq, now) {
    const back = [];
    const fut = [];
    let prev = null;
    for (const it of seq) {
      const d = mcDate(it.when, now);
      const mn = mcMinutes(it.when);
      if (!d || mn == null) continue;
      const ts = new Date(d + 'T00:00:00').getTime() + mn * 60000;
      if (prev && ts < prev.ts - 3600000)
        back.push(prev.ref + ' "' + prev.when + '" then ' + it.ref + ' "' + it.when + '"');
      if (ts > now.getTime() + 600000) fut.push(it.ref + ' "' + it.when + '"');
      prev = { ts, ref: it.ref, when: it.when };
    }
    const w = [];
    if (back.length)
      w.push(
        'time labels go backwards ' +
          back.length +
          ' time(s) (' +
          back.slice(0, 2).join('; ') +
          '): those dates may be wrong',
      );
    if (fut.length)
      w.push(
        fut.length +
          ' message(s) dated in the future (' +
          refList(fut) +
          '): a time-only label may not mean today, so those dates may be wrong',
      );
    return w;
  }
  /* One shown name with full names that don't share a first name: one of them likely came from the wrong avatar. Two
     people who share a first name ("Ben" = Ben Brooks and Ben Ortiz) are normal and not reported. pairs: [[shown, full]]. */
  function nameWarn(pairs) {
    const by = new Map();
    for (const [s, f] of pairs) {
      if (!s || !f || s === 'You') continue;
      if (!by.has(s)) by.set(s, new Set());
      by.get(s).add(f);
    }
    const w = [];
    for (const [s, fs] of by) {
      const firsts = new Set([...fs].map(f => f.split(' ')[0].toLowerCase()));
      if (fs.size > 1 && firsts.size > 1)
        w.push(
          '"' +
            s +
            '" shows as ' +
            [...fs].join(' and ') +
            ' in one capture: one of those full names may come from the wrong avatar',
        );
    }
    return w;
  }
  /* Replies to a photo or GIF carry no "Original message:" quote, so a screen whose replies are all of that kind shows
     none (#171; 5.8, #268: mcSelfcheck now judges each reply by its own link and only looks here for replies that should
     have one). Looks up to `screens` screens further up the chat (older messages load as it goes) for a message with
     a quote, then puts the list back where it was, counted from the bottom as older messages load above. Returns how
     many screens it looked and whether it found one. */
  async function quoteFurther(log, s, screens) {
    const msgs = () => log.querySelectorAll('[data-message-id]');
    const quoted = () => Array.from(msgs()).some(e => (e.innerText || '').includes('Original message:'));
    const fromBottom = s.scrollHeight - s.scrollTop;
    let looked = 0,
      found = false;
    while (looked < screens && !found) {
      looked++;
      const n0 = msgs().length;
      s.scrollTop = Math.max(0, s.scrollTop - Math.round(s.clientHeight * 0.9));
      await sleep(600);
      /* at the top of what has loaded, or with Messenger's loading spinner showing: wait up to 3.5 s more for older ones */
      for (let w = 0; w < 14 && (loadingTop(s) || (s.scrollTop < 5 && msgs().length === n0)); w++) await sleep(250);
      found = quoted();
    }
    s.scrollTop = s.scrollHeight - fromBottom;
    return { looked, found };
  }
  /* selfcheck: read-only. Confirms that each part of Messenger's page the reader relies on is present in the open chat,
     so a markup change reads "Messenger changed: <what>" instead of failing somewhere inside a scan. Immediate, except
     when text replies show but no quote does: then it looks up to 2 screens further and scrolls back (5.2, #171). A
     reply whose "Go to replied message" link holds only a picture (its parent is a photo or GIF) carries no quote and
     isn't expected to (5.8, #268).
     missing = the reader can't work; warn = it works with less (no full names, guessed dates) or may read wrong. */
  async function mcSelfcheck() {
    const missing = [];
    const warn = [];
    const lang = document.documentElement.lang || '';
    if (lang && !/^en\b/i.test(lang)) warn.push(LANG(lang));
    const log = document.querySelector('[role="log"]');
    if (!log || log.getBoundingClientRect().width < 300) missing.push('chat log ([role="log"])');
    const msgs = log ? Array.from(log.querySelectorAll('[data-message-id]')) : [];
    if (log && !msgs.length) missing.push('message ids (data-message-id)');
    const S = mcScroller(log);
    if (log && msgs.length && !S) missing.push('scrolling message list');
    const labels = msgs.map(e => e.getAttribute('aria-label') || '').filter(l => AT.test(l));
    if (msgs.length && labels.length < msgs.length / 2) missing.push('message labels ("At <time>, <name>: ...")');
    const whens = labels.map(l => l.match(AT)[1]);
    if (whens.length && whens.filter(w => !/[AaPp][Mm]$/.test(w)).length > whens.length / 2) warn.push(CLOCK24);
    const texts = msgs.map(e => e.innerText || '');
    const replyLines = texts.filter(t => / replied to /.test(t.split('\n')[0])).length;
    const replyLinks = msgs.filter(e => e.querySelector('[aria-label="Go to replied message"]')).length;
    if (replyLines && !replyLinks) missing.push('"Go to replied message" links');
    /* B137 (#268): a reply to a photo or GIF shows its parent as a picture inside "Go to replied message" and no quote,
       so only replies whose link holds no picture are expected to carry "Original message:" */
    const mediaReply = e => {
      const g = e.querySelector('[aria-label="Go to replied message"]');
      return !!g && !!g.querySelector('img,video') && !(g.innerText || '').trim();
    };
    const textReplies = msgs.filter(e => e.querySelector('[aria-label="Go to replied message"]') && !mediaReply(e));
    let further = 0;
    if (textReplies.length && !textReplies.some(e => (e.innerText || '').includes('Original message:'))) {
      const q = S ? await quoteFurther(log, S.el, 2) : { looked: 0, found: false };
      further = q.looked;
      if (!q.found) missing.push('"Original message:" quotes');
    }
    warn.push(
      ...replyWarn(
        msgs.map((e, k) => ({
          text: texts[k],
          reply: !!e.querySelector('[aria-label="Go to replied message"]'),
          ref: '"' + (e.getAttribute('aria-label') || '').slice(0, 40) + '"',
        })),
      ),
    );
    const noImg = msgs.filter(photoNoImage).length;
    if (noImg)
      warn.push(
        noImg +
          " photo link(s) with no Facebook image: the capture can't fetch those photos (Messenger's photo markup?)",
      );
    const others = msgs.filter(e => nameOf(e.getAttribute('aria-label')) !== 'You');
    const named = others.filter(e => avatar(e)).length;
    if (others.length >= 3 && !named) warn.push('sender avatars (full names)');
    const now = new Date();
    const undated = whens.filter(w => !mcDate(w, now)).length;
    if (whens.length && undated > whens.length / 2)
      warn.push('date labels (' + undated + ' of ' + whens.length + ' unreadable)');
    warn.push(
      ...timeWarn(
        whens.map((w, k) => ({ when: w, ref: 'label ' + (k + 1) })),
        now,
      ),
    );
    return {
      ok: !missing.length,
      missing,
      warn,
      lang,
      counts: {
        messages: msgs.length,
        labeled: labels.length,
        named,
        replies: replyLinks,
        photoReplies: replyLinks - textReplies.length,
        further,
        scroller: S ? S.path : null,
      },
    };
  }
  /* people{count,maxMs}: read-only. Scrolls back through up to count messages (or to the top, or for maxMs) and reads
     each sender's shown name and avatar name. Stops early, with `stalled` (and `spinner` when a loading spinner stays at
     the top), when nothing new loads for stallMs (30 s). Returns {seen, top, stalled, spinner, ms, people:[[shown, full,
     messages]]}. */
  async function mcPeople(a) {
    const count = (a && a.count) || 2000;
    const maxMs = (a && a.maxMs) || 480000;
    const STALL = +(a && a.stallMs) || 30000;
    const t0 = Date.now();
    let log = null;
    for (let w = 0; w < 40 && !(log && log.getBoundingClientRect().width >= 300); w++) {
      log = document.querySelector('[role="log"]');
      if (!log || log.getBoundingClientRect().width < 300) await sleep(500);
    }
    if (!log) return { err: 'chat not loaded' };
    const sc = () => (mcScroller(log) || {}).el;
    const seen = new Set();
    const loaded = new Set();
    const pairs = new Map();
    /* B105 (5.5): a shown name can hold ": " itself ("Cy: Night Owl"), so the first ": " of a label can't end it. Each
       message's label is kept with its avatar name; the names are settled at the end, when every name line and reply
       line seen is known: a message's own first line (the name line) when the label starts with it, both names of an
       "X replied to Y" line, and the names the page passes (a.names). */
    const NOT_NAME = /^(you|yourself|themself|themselves|himself|herself|participant)$/i;
    const cands = new Set(
      (Array.isArray(a && a.names) ? a.names : []).filter(n => typeof n === 'string' && n).slice(0, 50),
    );
    const collect = () =>
      log.querySelectorAll('[data-message-id]').forEach(e => {
        const id = e.getAttribute('data-message-id');
        loaded.add(id);
        if (seen.has(id)) return;
        const l = e.getAttribute('aria-label') || '';
        const m = AT.test(l) ? nameOf(l) : null;
        const full = avatar(e);
        if (m && m !== 'You' && !full) return; /* avatar not laid out yet: read it on a later pass */
        seen.add(id);
        if (!m || m === 'You') return;
        const first = String(e.innerText || '').split('\n')[0];
        const after = l.replace(AT, '');
        const rl = first.match(/^(.*) replied to (.*)$/);
        if (rl) {
          for (const n of [rl[1], rl[2]]) if (n && !NOT_NAME.test(n)) cands.add(n);
        } else if (first && (after === first || after.indexOf(first + ': ') === 0)) cands.add(first);
        const k = l.slice(0, 200) + '\u0000' + full;
        pairs.set(k, (pairs.get(k) || 0) + 1);
      });
    const W = wheeler();
    for (let b = 0; b < 4; b++) {
      const s0 = sc();
      if (s0) s0.scrollTop = s0.scrollHeight;
      await sleep(600);
    }
    collect();
    let tops = 0,
      len = loaded.size,
      grownAt = Date.now(),
      stalled = false,
      spinner = false;
    while (seen.size < count && Date.now() - t0 < maxMs && tops <= TOP_TRIES) {
      const s = sc();
      if (!s) break;
      if (W.near(s)) {
        W.turn(s);
        await sleep(WHEEL.ms);
      } else {
        s.scrollTop = Math.max(0, s.scrollTop - Math.round(s.clientHeight * 0.7));
        await sleep(s.scrollTop < 5 ? 1500 : 600);
      }
      collect();
      const grew = loaded.size > len;
      W.tick(s, grew);
      if (grew) {
        len = loaded.size;
        grownAt = Date.now();
      }
      spinner = s.scrollTop < 5 && loadingTop(s);
      tops = s.scrollTop < 5 && !grew && !spinner ? tops + 1 : 0;
      if (Date.now() - grownAt > STALL) {
        stalled = true;
        break;
      }
    }
    const list = Array.from(cands);
    const tally = new Map();
    for (const [k, n] of pairs) {
      const [l, full] = k.split('\u0000');
      const key = nameOf(l, list) + '\u0000' + full;
      tally.set(key, (tally.get(key) || 0) + n);
    }
    const people = () => [...tally].map(([k, n]) => k.split('\u0000').concat(n));
    return {
      seen: seen.size,
      top: tops > TOP_TRIES,
      stalled,
      spinner: stalled && spinner,
      wheel: W.out(),
      ms: Date.now() - t0,
      people: people(),
    };
  }
  /* scan: scroll back from the newest message until a STOP id (or, for a first run, FIRST.count messages or the first
     message older than FIRST.days days, or the top of the chat, confirmed after a nudge: B53), then settle reply parents. OPT: {base (numbers the
     warnings), stallMs (default 30 s), topMs (a test option: the top-of-chat wait, default 12 s), old (4.8, #146: a backfill's window starts with
     this many messages the page already stores, which the import only checks: no reply clicks, who reacted or warnings for them; they count
     toward rxBack), repMax, repMs (4.8: at most 20 photo-reply clicks and 90 s; the rest keep no parent)}. Stops with err "stalled" when
     nothing new loads for stallMs, so Claude retries instead of waiting on a hung scan. B140 (#272): it also turns the mouse
     wheel (wheeler, above) when the top goes quiet and with each nudge, and keeps turning it once a turn brought messages. */
  async function mcScan(STOPS, FIRST, OPT) {
    STOPS = STOPS || [];
    OPT = OPT || {};
    const STALL = +OPT.stallMs || 30000;
    const TOP = topWait(OPT);
    sessionStorage.removeItem('__mcsave');
    for (let w = 0; w < 40; w++) {
      const l = document.querySelector('[role="log"]');
      if (l && l.getBoundingClientRect().width >= 300) break;
      await sleep(500);
    }
    const WH = wheeler();
    window.__rf = {
      phase: 'collect',
      order: [],
      info: {},
      parents: {},
      done: false,
      err: null,
      steps: 0,
      t0: Date.now(),
    };
    await (async () => {
      const R = window.__rf;
      try {
        let LOG = null,
          SC = null;
        const log = () => {
          if (!LOG || !LOG.isConnected) LOG = document.querySelector('[role="log"]');
          return LOG;
        };
        const sc = () => {
          if (!SC || !SC.isConnected) {
            const f = mcScroller(log());
            SC = f && f.el;
            if (f) R.scroller = f.path;
          }
          return SC;
        };
        const dec = h => {
          try {
            const u = new URL(h, location.href);
            if (u.hostname === 'l.facebook.com') {
              const t = u.searchParams.get('u');
              if (t) {
                const x = new URL(t);
                x.searchParams.delete('fbclid');
                return x.toString();
              }
            }
            return u.toString();
          } catch (e) {
            return h;
          }
        };
        function collect() {
          const ids = [];
          log()
            .querySelectorAll('[data-message-id]')
            .forEach(e => {
              const id = e.getAttribute('data-message-id');
              ids.push(id);
              const labels = Array.from(e.querySelectorAll('[aria-label]')).map(x => x.getAttribute('aria-label'));
              const prev = R.info[id];
              const text = e.innerText;
              const ph = photoInfo(e);
              const av = avatar(e);
              if (!prev || text.length > prev.text.length)
                R.info[id] = {
                  label: e.getAttribute('aria-label') || '',
                  text,
                  reply: labels.includes('Go to replied message'),
                  rx: labels.filter(l => /reactions? with/.test(l)),
                  att: labels.filter(l => /^Open Attachment|^Open photo/i.test(l)),
                  links: [...new Set(Array.from(e.querySelectorAll('a[href]')).map(a => dec(a.getAttribute('href'))))],
                  ph: mergePh(prev && prev.ph, ph),
                  av: av || (prev && prev.av) || '',
                  vid: !!e.querySelector('video') || !!(prev && prev.vid),
                };
              else {
                prev.ph = mergePh(prev.ph, ph);
                if (av && !prev.av) prev.av = av;
              }
            });
          if (!ids.length) return;
          if (!R.order.length) {
            R.order = ids;
            return;
          }
          const set = new Set(R.order);
          const k = ids.findIndex(i => set.has(i));
          if (k < 0) {
            R.gap = (R.gap || 0) + 1;
            R.order = ids.concat(R.order);
            return;
          }
          R.order.splice(R.order.indexOf(ids[k]), 0, ...ids.slice(0, k));
          let pos = R.order.indexOf(ids[k]);
          for (let j = k + 1; j < ids.length; j++) {
            if (!set.has(ids[j])) R.order.splice(pos + 1, 0, ids[j]);
            pos = R.order.indexOf(ids[j]);
          }
        }
        for (let w = 0; w < 20 && !(log() && sc()); w++) await sleep(500);
        let s = sc();
        if (!s) throw new Error('no scrolling message list in the chat');
        for (let b = 0; b < 4; b++) {
          s = sc();
          s.scrollTop = s.scrollHeight;
          await sleep(700);
        }
        collect();
        /* FIRST.days (F34): the anchor is the newest message older than the cutoff, read from the time labels; a message
           with no readable time is passed over. FIRST.count, given with it, caps the scan in case no label is readable. */
        const cut = FIRST && FIRST.days ? Date.now() - FIRST.days * 864e5 : 0;
        const now = new Date();
        const tsc = new Map();
        const tsOf = id => {
          if (!tsc.has(id)) {
            const w = (((R.info[id] || {}).label || '').match(AT) || [])[1];
            const d = w && mcDate(w, now);
            const mn = w && mcMinutes(w);
            tsc.set(id, d && mn != null ? new Date(d + 'T00:00:00').getTime() + mn * 60000 : null);
          }
          return tsc.get(id);
        };
        const hit = () => {
          if (FIRST && (FIRST.count || FIRST.days)) {
            if (cut) {
              let k = -1;
              for (let i = 0; i < R.order.length; i++) {
                const t = tsOf(R.order[i]);
                if (t == null) continue;
                if (t >= cut) break;
                k = i;
              }
              if (k >= 0) return R.order[k];
            }
            if (FIRST.count && R.order.length > FIRST.count) return R.order[R.order.length - FIRST.count - 1];
            return R.atTop ? '__top__' : null;
          }
          return STOPS.find(m => R.order.includes(m));
        };
        /* The top of the chat: the list stays at the top for TOP_TRIES steps and TOP_MS with nothing new and no
           loading spinner, twice. B53: a quiet pause at the top can be a request for older messages that Messenger
           dropped or is slow to answer, not the chat's start. So the first time, nudge instead: scroll down two screens
           and back up, which makes Messenger ask again, and wait once more; anything new resumes the scan (and a later
           pause gets its own nudge). A stall: nothing new for STALL, not at the top; the nudge starts that timer over,
           as the verify's retry does (B65). */
        let extra = 0,
          tops = 0,
          topSince = 0,
          nudged = 0,
          stuckSince = 0,
          grownAt = Date.now(),
          len = R.order.length;
        R.nudges = 0;
        /* B84 (#148): a later scan's stops are stored messages, so a quiet top before them is far likelier Messenger
           dropping its request than the chat's start: nudge up to 3 times per pause (a first scan, once) */
        const NUDGES = FIRST ? 1 : 3;
        /* B69: rxBack, the stored messages whose reactions to read again (back to the chat's catch-up marker): once
           the anchor is found the scan goes on up until that many stored messages have loaded (the anchor counts),
           newest first, at most RX_MAX of them and RX_MS from the anchor; it stops early at the top or when nothing
           older loads for RX_STALL. A first scan has nothing stored. */
        const RX_MAX = OPT.rxMax != null ? Math.max(0, +OPT.rxMax || 0) : 400;
        const RX_MS = +OPT.rxMs || 60000;
        const RX_STALL = Math.min(STALL, 15000);
        const RXASK = FIRST ? 0 : Math.max(0, Math.floor(+OPT.rxBack || 0));
        const RXB = Math.min(RXASK, RX_MAX);
        /* #146: a backfill's stored messages, the window's first OLD (clamped to the window once it's known) */
        let OLD = FIRST ? 0 : Math.max(0, Math.floor(+OPT.old || 0));
        let rxT0 = 0,
          rxEnd = '';
        for (let r = 0; r < 1500; r++) {
          const h = hit();
          if (h) {
            if (!rxT0) rxT0 = Date.now();
            if (RXB && !rxEnd) {
              if (h === '__top__' || R.order.indexOf(h) + 1 + OLD >= RXB) rxEnd = 'done';
              else if (Date.now() - rxT0 > RX_MS) rxEnd = 'time';
              else if (Date.now() - grownAt > RX_STALL) rxEnd = 'stalled';
            }
            if ((!RXB || rxEnd) && ++extra > 2) break;
          }
          s = sc();
          if (h && RXB && !rxEnd) {
            /* rechecking (B69): only reactions are read, and every loaded message is in the list, on screen or not,
               so go straight to the top of what has loaded and wait just until the next older batch arrives */
            const n0 = log().querySelectorAll('[data-message-id]').length;
            s.scrollTop = 0;
            if (WH.on) WH.turn(s);
            for (let w = 0; w < 10; w++) {
              await sleep(150);
              if (log().querySelectorAll('[data-message-id]').length > n0) break;
            }
            await sleep(300);
          } else if (WH.near(s)) {
            /* B140 (#272): this chat's history answers the wheel: keep turning it */
            WH.turn(s);
            await sleep(WHEEL.ms);
          } else {
            const st = Math.round(s.clientHeight * 0.6);
            s.scrollTop = s.scrollTop > st ? s.scrollTop - st : 0;
            await sleep(s.scrollTop < 5 ? 1500 : 500);
          }
          collect();
          R.steps++;
          const grew = R.order.length > len;
          if (grew) {
            len = R.order.length;
            grownAt = Date.now();
            nudged = 0;
          }
          WH.tick(s, grew);
          if (s.scrollTop < 5 && !grew && !loadingTop(s)) {
            if (!tops++) topSince = Date.now();
            if (tops > TOP.tries && Date.now() - topSince >= TOP.ms) {
              if (nudged < NUDGES) {
                nudged++;
                R.nudges++;
                tops = 0;
                s.scrollTop = Math.min(s.scrollHeight, s.clientHeight * 2);
                await sleep(700);
                s.scrollTop = 0;
                WH.turn(s);
                grownAt = Date.now();
              } else if (!R.atTop) {
                R.atTop = true;
                if (!FIRST) break;
              }
            }
          } else tops = 0;
          /* B86 (#155): within a screen of the top, nothing new for TOP.ms before the anchor, but not the quiet top
             above: a request hanging with a loading spinner, or the list held just off the top. Nudge it the same way,
             up to NUDGES, before the stall timer runs out (helper 4.9 waited out the stall: a backfill in an added
             chat failed twice) */
          const stuck = !grew && s.scrollTop < s.clientHeight && !(s.scrollTop < 5 && !loadingTop(s));
          if (!stuck) stuckSince = 0;
          else if (!stuckSince) stuckSince = Date.now();
          if (stuck && !hit() && !R.atTop && nudged < NUDGES && Date.now() - stuckSince >= TOP.ms) {
            nudged++;
            R.nudges++;
            tops = 0;
            stuckSince = 0;
            s.scrollTop = Math.min(s.scrollHeight, s.scrollTop + s.clientHeight * 2);
            await sleep(700);
            s.scrollTop = 0;
            WH.turn(s);
            grownAt = Date.now();
          }
          if (!hit() && !R.atTop && Date.now() - grownAt > STALL) {
            R.stalled = true;
            R.spinner = s.scrollTop < 5 && loadingTop(s);
            /* where it stood, so a stall says which case it was (#155) */
            R.stallAt = { scrollTop: Math.round(s.scrollTop), spinner: loadingTop(s) };
            break;
          }
        }
        R.tCollect = Date.now() - R.t0;
        const anchor = hit();
        if (!anchor) {
          /* B84: how far back it got, to tell a false top from stops that are gone */
          R.loaded = R.order.length;
          const t0 = R.order.length ? tsOf(R.order[0]) : null;
          R.oldest = t0 ? new Date(t0).toISOString() : null;
          /* top-spinner: at the top, a loading spinner stayed for stallMs and nothing loaded */
          R.err = R.stalled
            ? R.spinner
              ? 'top-spinner'
              : 'stalled'
            : FIRST
              ? 'Could not load enough history for the first catch-up'
              : 'None of the stored anchor messages was found while scrolling back' +
                (R.atTop ? ' (reached the top of the chat)' : '');
          R.done = true;
          return;
        }
        R.anchor = anchor;
        R.win = anchor === '__top__' ? R.order.slice() : R.order.slice(R.order.indexOf(anchor) + 1);
        OLD = Math.min(OLD, R.win.length);
        /* the window's new messages: the rest (#146) */
        const NEW = R.win.slice(OLD);
        /* the stored messages read again (B69), oldest first; the newest when it stopped short. In a backfill the
           newest stored ones are the window's first OLD */
        const ai = (anchor === '__top__' ? -1 : R.order.indexOf(anchor)) + OLD;
        const rxGot = Math.min(RXB, ai + 1);
        const rxRange = rxGot > 0 ? R.order.slice(ai + 1 - rxGot, ai + 1) : [];
        R.rx = {
          back: RXASK,
          read: rxGot,
          cap: RXASK > RXB && rxGot === RXB ? 'max' : rxGot < RXB ? (rxEnd && rxEnd !== 'done' ? rxEnd : 'top') : '',
          ms: rxT0 && RXB ? Date.now() - rxT0 : 0,
          n: 0,
          same: false,
        };
        /* B41: Messenger shows a sender's avatar once per group of messages, on the group's last message. So within a run
           of one shown name, each avatar names the messages from the end of the previous group up to itself, and no others:
           two people who share a shown name and post back to back each keep their own name. Messages after the run's last
           avatar get none. */
        for (let a = 0; a < R.order.length; ) {
          const who = nameOf((R.info[R.order[a]] || {}).label);
          let b = a + 1;
          while (b < R.order.length && nameOf((R.info[R.order[b]] || {}).label) === who) b++;
          if (who !== 'You' && AT.test((R.info[R.order[a]] || {}).label || '')) {
            let group = [];
            for (const id of R.order.slice(a, b)) {
              const m = R.info[id];
              if (!m) continue;
              group.push(m);
              if (!m.av) continue;
              group.forEach(g => {
                if (!g.av) g.avr = m.av;
              });
              group = [];
            }
          }
          a = b;
        }
        R.phase = 'replies';
        const reps = NEW.filter(id => R.info[id].reply);
        R.replyCount = reps.length;
        /* 1) quote match: a reply's quote must match exactly one earlier loaded message from the replied-to person (12+ chars) */
        const posOf = id => R.order.indexOf(id);
        for (const id of reps) {
          const m = R.info[id];
          const lines = m.text.split('\n');
          const rm = (lines[0] || '').match(/^(.*) replied to (.*)$/);
          if (!rm) continue;
          let who = rm[2];
          if (/^you$/i.test(who)) who = 'You';
          else if (/^(themself|themselves|himself|herself|yourself)$/i.test(who)) who = rm[1] === 'You' ? 'You' : rm[1];
          else if (/^participant$/i.test(who)) continue;
          const lab = m.label.replace(AT, '');
          const from = rm[1];
          const lb = lab.indexOf(from + ': ') === 0 ? lab.slice(from.length + 2) : '';
          const oi = m.text.indexOf('Original message:\n');
          if (oi < 0) continue;
          const r2 = m.text.slice(oi + 18);
          const bi = lb ? r2.lastIndexOf(lb.slice(0, Math.min(20, lb.length))) : -1;
          const qn = N(bi > 0 ? r2.slice(0, bi) : r2.split('\n')[0])
            .replace(/…$/, '')
            .trim();
          if (qn.length < 12) continue;
          const me = posOf(id);
          const c = R.order.slice(0, me).filter(o => {
            const a = ((R.info[o] || {}).label || '').replace(AT, '');
            return a.indexOf(who + ': ') === 0 && N(a.slice(who.length + 2)).indexOf(qn) === 0;
          });
          if (c.length === 1) {
            const L = R.info[c[0]].label;
            R.parents[id] = { p: c[0], pl: L.slice(0, 120), how: 'q' };
          }
        }
        R.quoteMatched = Object.keys(R.parents).length;
        /* 2) click only what the quotes couldn't settle */
        async function bring(id) {
          const want = posOf(id);
          for (let t = 0; t < 80; t++) {
            const e = log().querySelector('[data-message-id="' + CSS.escape(id) + '"]');
            if (e) {
              e.scrollIntoView({ block: 'center' });
              await sleep(200);
              return log().querySelector('[data-message-id="' + CSS.escape(id) + '"]') || e;
            }
            const els = log().querySelectorAll('[data-message-id]');
            const fi = els.length ? posOf(els[0].getAttribute('data-message-id')) : -1;
            s = sc();
            const st = Math.round(s.clientHeight * 0.8);
            if (fi < 0 || want < fi) s.scrollTop = Math.max(0, s.scrollTop - st);
            else s.scrollTop = s.scrollTop + st;
            await sleep(450);
            collect();
          }
          return null;
        }
        /* Click ONLY replies to a photo/attachment (no quoted text to match). Text replies are matched by Claude against the stored history. */
        const isPhotoReply = id => {
          const t = R.info[id].text || '';
          const oi = t.indexOf('Original message:\n');
          if (oi < 0) return true;
          const f = (t.slice(oi + 18).split('\n')[0] || '').trim();
          return !f || /^(Attachment|Photo|GIF|Video|Sticker)$/i.test(f);
        };
        R.photoReplies = reps.filter(isPhotoReply).length;
        /* A click on "Go to replied message" leaves the view at the parent, possibly far up the chat. Jump back to the
           bottom before the next reply (replies are in the recent window), instead of stepping down from up there. */
        let away = false;
        /* 4.8 (#146): a click that doesn't find its parent costs up to 46 s, so the clicks stop at REP_MAX or REP_MS */
        const REP_MAX = OPT.repMax != null ? Math.max(0, +OPT.repMax || 0) : 20;
        const REP_MS = +OPT.repMs || 90000;
        const RC = (R.clicks = { want: 0, n: 0, cap: false });
        const rc0 = Date.now();
        /* Who the reply is to, from its "X replied to Y" line: the focused parent must be theirs. A parent that loads late
           can take focus while the next reply is being clicked; this keeps that from becoming a wrong link. null = the
           line can't be read (then nothing is linked); {any:true} = "a participant" (anyone; Messenger doesn't say). */
        const repliedTo = id => {
          const rm = ((R.info[id].text || '').split('\n')[0] || '').match(/^(.*) replied to (.*)$/);
          if (!rm) return null;
          if (/^participant$/i.test(rm[2])) return { any: true };
          if (/^you$/i.test(rm[2])) return { who: 'You' };
          if (/^(themself|themselves|himself|herself|yourself)$/i.test(rm[2]))
            return { who: rm[1] === 'You' ? 'You' : rm[1] };
          return { who: rm[2] };
        };
        for (const id of reps.slice().reverse()) {
          if (R.parents[id]) continue;
          const want = repliedTo(id);
          if (!want) {
            R.parents[id] = { err: 'noreplyline' };
            continue;
          }
          if (!isPhotoReply(id)) continue;
          RC.want++;
          if (RC.cap || RC.n >= REP_MAX || Date.now() - rc0 > REP_MS) {
            RC.cap = true;
            continue;
          }
          RC.n++;
          if (away) {
            for (let b = 0; b < 3; b++) {
              s = sc();
              s.scrollTop = s.scrollHeight;
              await sleep(400);
            }
            away = false;
          }
          const e = await bring(id);
          if (!e) {
            R.parents[id] = { err: 'notfound' };
            continue;
          }
          const b = e.querySelector('[aria-label="Go to replied message"]');
          if (!b) {
            R.parents[id] = { err: 'nobtn' };
            continue;
          }
          if (document.activeElement) document.activeElement.blur();
          b.click();
          away = true;
          let got = null;
          for (let t = 0; t < 40; t++) {
            /* up to 10 s: a parent far up takes Messenger a few seconds to load */
            await sleep(250);
            const a = document.activeElement;
            const am = a && a.closest && a.closest('[data-message-id]');
            if (am && am.getAttribute('data-message-id') !== id) {
              got = am;
              break;
            }
          }
          /* B105 (5.5): the replied-to name can hold ": " itself, so the focused message's sender is read against it */
          const from = got
            ? nameOf(
                got.getAttribute('aria-label'),
                (typeof want.who === 'string' ? [want.who] : []).concat(OPT.names || []),
              )
            : '';
          const theirs =
            want.any || from === want.who || from.startsWith(want.who + ' ') || want.who.startsWith(from + ' ');
          if (!got) R.parents[id] = { err: 'nofocus' };
          else if (!theirs) R.parents[id] = { err: 'wrongfocus' };
          else
            R.parents[id] = {
              p: got.getAttribute('data-message-id'),
              pl: (got.getAttribute('aria-label') || '').slice(0, 120),
            };
          R.steps++;
        }
        R.tReplies = Date.now() - R.t0;
        /* B67: who reacted, read from Messenger's "see who reacted" list, for the new messages where it can answer
           something: a reply to you, one that names you (OPT.me) or a question (a "?" at the end of a sentence). A
           click on the message's reactions opens a dialog headed "Message reactions"; the helper reads each row's name
           and emoji (your own row says "Click to remove": "You"), then closes it with Escape and checks that it closed.
           It never clicks inside the dialog: a click on your row would remove your reaction. Only that dialog counts,
           found by its own label or heading (Facebook keeps a hidden Notifications dialog in the page). At most
           OPT.rxw (30, 0 = none) messages and OPT.rxwMs (45 s) a run; the rest keep only their count (x). */
        R.phase = 'reactions';
        const RXW_MAX = OPT && OPT.rxw != null ? Math.max(0, +OPT.rxw || 0) : 30;
        const RXW_MS = +((OPT && OPT.rxwMs) || 45000);
        const ME = ((OPT && OPT.me) || [])
          .filter(n => typeof n === 'string' && n.trim().length >= 2)
          .map(
            n =>
              new RegExp(
                '(^|[^\\p{L}\\p{N}])' + n.trim().replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '($|[^\\p{L}\\p{N}])',
                'iu',
              ),
          );
        const rxWorth = id => {
          const m = R.info[id];
          if (!m || !m.rx.length) return false;
          const lab = (m.label || '').replace(AT, '');
          if (/^.* replied to you$/i.test((m.text || '').split('\n')[0] || '')) return true;
          if (/\?+["')\]]*(\s|$)/.test(lab)) return true;
          return ME.some(re => re.test(lab));
        };
        const want = NEW.filter(rxWorth);
        const RW = (R.rxw = { want: want.length, read: 0, noopen: 0, empty: 0, cap: false, stuck: false });
        R.xw = {};
        /* one message's list: opened from its reactions, read, closed with Escape. 'none' when it has no reactions
           (nothing to open), 'noopen', 'empty', or the rows. C counts into RW or the rechecks' (B69) counts */
        const whoRead = async (id, C) => {
          const e = await bring(id);
          if (!e) {
            if (C === RW) C.noopen++;
            else C.notfound++;
            return 'notfound';
          }
          if (C !== RW && R.info[id])
            /* a recheck: the reactions as they are now, beside who gave them */
            R.info[id].rx = Array.from(e.querySelectorAll('[aria-label]'))
              .map(x => x.getAttribute('aria-label'))
              .filter(l => /reactions? with/.test(l));
          const pill = e.querySelector('[aria-label*="see who reacted"]');
          if (!pill) {
            if (C !== RW && R.info[id] && !R.info[id].rx.length) return 'none';
            C.noopen++;
            return 'noopen';
          }
          if (document.activeElement) document.activeElement.blur();
          pill.click();
          let d = null;
          for (let w = 0; w < 20 && !d; w++) {
            await sleep(150);
            d = rxDialog();
          }
          if (!d) {
            C.noopen++;
            return 'noopen';
          }
          let rows = [];
          for (let w = 0; w < 10 && !rows.length; w++) {
            await sleep(200);
            rows = rxRows(rxDialog() || d);
          }
          if (rows.length) C.read++;
          else C.empty++;
          if (!(await rxEsc())) RW.stuck = true;
          R.steps++;
          return rows.length ? rows : 'empty';
        };
        if (want.length && RXW_MAX) {
          const t0 = Date.now();
          if (rxDialog() && !(await rxEsc())) RW.stuck = true;
          for (const id of want.slice().reverse()) {
            if (RW.stuck) break;
            if (RW.read + RW.noopen + RW.empty >= RXW_MAX || Date.now() - t0 > RXW_MS) {
              RW.cap = true;
              break;
            }
            const rows = await whoRead(id, RW);
            if (Array.isArray(rows)) R.xw[id] = rows;
          }
        }
        R.tReactions = Date.now() - R.t0;
        /* B69: rxIds, stored messages Claude names (open questions and Needs you messages of the last few days): each
           found by its id as jump does (scrolling up from what has loaded, read-only: no Reply), and who reacted read
           as above. At most RXID_MAX and RXID_MS a run, newest first; one not found in time keeps what's stored. */
        R.phase = 'rechecks';
        const RXID_MAX = OPT.rxIdMax != null ? Math.max(0, +OPT.rxIdMax || 0) : 20;
        const RXID_MS = +OPT.rxIdMs || 45000;
        const inWin = new Set(R.win);
        const IDS = [
          ...new Set(
            (Array.isArray(OPT.rxIds) ? OPT.rxIds : []).filter(m => typeof m === 'string' && m && !inWin.has(m)),
          ),
        ].slice(0, RXID_MAX);
        const RI = (R.rx.ids = {
          want: IDS.length,
          read: 0,
          none: 0,
          noopen: 0,
          empty: 0,
          notfound: 0,
          cap: false,
          changed: 0,
          unknown: 0,
        });
        const rxWho = {};
        if (IDS.length && !FIRST) {
          const t0 = Date.now();
          const lost = () => IDS.filter(m => !R.order.includes(m));
          if (lost().length) {
            /* older than what has loaded: up from the top of the list until they load, the top, a stall or the time */
            s = sc();
            s.scrollTop = 0;
            await sleep(1000);
            collect();
            let n = R.order.length,
              grown = Date.now(),
              still = 0;
            while (lost().length && Date.now() - t0 < RXID_MS && Date.now() - grown < RX_STALL) {
              s = sc();
              if (WH.near(s)) {
                WH.turn(s);
                await sleep(WHEEL.ms);
              } else {
                const st = Math.round(s.clientHeight * 0.6);
                s.scrollTop = s.scrollTop > st ? s.scrollTop - st : 0;
                await sleep(s.scrollTop < 5 ? 1500 : 500);
              }
              collect();
              R.steps++;
              WH.tick(s, R.order.length > n);
              if (R.order.length > n) {
                n = R.order.length;
                grown = Date.now();
                still = 0;
              } else if (s.scrollTop < 5 && !loadingTop(s) && ++still > 4) break;
            }
          }
          if (rxDialog() && !(await rxEsc())) RW.stuck = true;
          const byAge = IDS.filter(m => R.order.includes(m)).sort((a, b) => posOf(b) - posOf(a));
          RI.notfound = IDS.length - byAge.length;
          for (const id of byAge) {
            if (RW.stuck) break;
            if (Date.now() - t0 > RXID_MS) {
              RI.cap = true;
              break;
            }
            const rows = await whoRead(id, RI);
            if (rows === 'none') RI.none++;
            if (Array.isArray(rows) || rows === 'none') rxWho[id] = Array.isArray(rows) ? rows : null;
          }
        }
        /* what the capture carries for stored messages (rx): [{m, x?, xw?}], the range oldest first, then the messages
           read by id that aren't in it; x as the capture writes it, none when the message has no reactions now */
        const xOf = m =>
          m && m.rx && m.rx.length
            ? m.rx.map(r => r.replace(/; see who reacted to this\.?/, '').replace(/ reactions? with /, ' ')).join('; ')
            : '';
        const rxEnt = id => {
          const o = { m: id };
          const x = xOf(R.info[id]);
          if (x) o.x = x;
          return o;
        };
        const rxl = rxRange.map(rxEnt);
        Object.keys(rxWho)
          .sort((a, b) => posOf(a) - posOf(b))
          .forEach(id => {
            let o = rxl.find(e => e.m === id);
            if (!o) rxl.push((o = rxEnt(id)));
            if (rxWho[id]) o.xw = rxWho[id];
          });
        R.rxl = rxl;
        R.rx.n = rxl.length;
        /* the digest, "N:hex" (B95): x only (B106, 5.5: the messages with reactions only), over the newest N of the messages the next run will read again: the
           stored messages read (rxRange) and this run's new ones (NEW), as Messenger shows them now. With a catch-up
           marker the next run reads both (rxBack grows by NEW); without one (rxFrom "last": back to where the last
           refresh's messages start) only NEW, unless there's none. At most RX_MAX, the next run's cap. A later run that
           reads at least N compares its newest N, so a recheck capped by time doesn't capture on every quiet run; one
           that reads fewer captures; a change older than N waits for the next run with new messages. A run asked for
           nothing back (rxBack 0: just after Mark caught up) has no range to compare. The messages read by id aren't
           in the digest: each is compared with what the page stores (OPT.rxHave, {id: {x?, xw?}} from scan-args), and
           one with nothing given (rxWant, #168: a reaction Claude couldn't confirm) always differs. Ones it didn't get
           to don't count. */
        const hex = async v =>
          [...new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(JSON.stringify(v))))]
            .slice(0, 8)
            .map(x => x.toString(16).padStart(2, '0'))
            .join('');
        /* B106 (5.5, rxv 2): only the messages that have reactions are in the digest (N and the slice stay over messages).
           Before 5.5 a message without any was in it as {m}, so a window edge or an odd extra element in the range moved
           the digest. The page computes its own digest of what it stores the same way (the capture says which form: rxv)
           and keeps that one, so one odd read costs one paste, not two. */
        const sumOf = (L, n) =>
          hex(
            L.slice(L.length - n)
              .map(rxEnt)
              .filter(e => e.x),
          );
        const have = OPT.rxHave && typeof OPT.rxHave === 'object' && !Array.isArray(OPT.rxHave) ? OPT.rxHave : {};
        for (const id of Object.keys(rxWho)) {
          const h = Object.prototype.hasOwnProperty.call(have, id) ? have[id] : null;
          if (!h || typeof h !== 'object') {
            RI.unknown++;
            continue;
          }
          const e = rxEnt(id);
          const same =
            (e.x || '') === (typeof h.x === 'string' ? h.x : '') &&
            (!rxWho[id] || JSON.stringify(rxWho[id]) === JSON.stringify(Array.isArray(h.xw) ? h.xw : null));
          if (!same) RI.changed++;
        }
        if (!FIRST) {
          const next = rxRange.concat(NEW);
          const keep = OPT.rxFrom === 'last' && NEW.length ? 0 : rxRange.length;
          const D = Math.min(RX_MAX, keep + NEW.length);
          R.rxsum = D + ':' + (await sumOf(next, D));
          R.rx.sum = R.rxsum;
          const was = typeof OPT.rxSum === 'string' ? OPT.rxSum.match(/^(\d{1,4}):([0-9a-f]{16})$/) : null;
          const rangeSame =
            !RXASK || (!!was && +was[1] <= rxRange.length && (await sumOf(rxRange, +was[1])) === was[2]);
          R.rx.same = rangeSame && !RI.changed && !RI.unknown;
        }
        R.tRechecks = Date.now() - R.t0;
        /* Warnings: what the reader may have read wrong, for the refresh report (R3). */
        const ref = k => (OPT.base != null ? '#' + (+OPT.base + 1 + OLD + k) : 'new message ' + (k + 1));
        const W = [];
        const lang = document.documentElement.lang || '';
        if (lang && !/^en\b/i.test(lang)) W.push(LANG(lang));
        const wins = NEW.map(id => R.info[id]);
        const whens = wins.map(m => (m.label.match(AT) || [])[1] || '');
        const timed = whens.filter(Boolean);
        if (timed.length && timed.filter(w => !/[AaPp][Mm]$/.test(w)).length > timed.length / 2) W.push(CLOCK24);
        W.push(...replyWarn(wins.map((m, k) => ({ text: m.text, reply: m.reply, ref: ref(k) }))));
        const noImg = [];
        wins.forEach((m, k) => {
          if (m.links.some(l => /messenger_media/.test(l)) && !m.ph.srcs.length && !m.ph.gif && !m.vid)
            noImg.push(ref(k));
        });
        const shared = [];
        wins.forEach((m, k) => m.ph && m.ph.shared && shared.push(ref(k)));
        if (shared.length)
          W.push(
            shared.length +
              ' message(s) whose photos share one Messenger id (' +
              refList(shared) +
              '): their photos are matched by position, as before helper 2.1 (Messenger may have changed its photo links)',
          );
        if (noImg.length)
          W.push(
            noImg.length +
              ' photo link(s) with no Facebook image (' +
              refList(noImg) +
              "): those photos are missing from the capture. Messenger's photo markup may have changed",
          );
        const seq = [];
        const lastOld = OLD ? R.win[OLD - 1] : anchor;
        if (lastOld !== '__top__' && R.info[lastOld]) {
          const aw = (R.info[lastOld].label.match(AT) || [])[1];
          if (aw) seq.push({ when: aw, ref: FIRST ? 'the message before them' : 'the last stored message' });
        }
        whens.forEach((w, k) => seq.push({ when: w, ref: ref(k) }));
        W.push(...timeWarn(seq, new Date()));
        const others = wins.filter(m => AT.test(m.label) && nameOf(m.label) !== 'You');
        W.push(...nameWarn(others.map(m => [nameOf(m.label), m.av || m.avr])));
        if (others.length >= 3 && !others.some(m => m.av || m.avr))
          W.push(
            'no full names: none of the ' + others.length + ' new messages from others had an avatar to read (fn)',
          );
        if (RW.stuck)
          W.push(
            'who reacted: the "Message reactions" list didn\'t close with Escape, so the helper stopped reading it (the reload closes it)',
          );
        const RI2 = R.rx.ids || {};
        const noR = RW.noopen + (RI2.noopen || 0);
        const emR = RW.empty + (RI2.empty || 0);
        if (!RW.read && !RI2.read && noR + emR >= 2)
          W.push(
            'who reacted: the "Message reactions" list ' +
              (noR ? "didn't open" : 'had no rows the helper could read') +
              ' for ' +
              (noR + emR) +
              ' message(s): those keep only their count (x). Messenger may have changed it',
          );
        R.warn = W;
        /* the rows read above, kept apart until now so a later read of a message (collect) can't drop them */
        for (const [id, w] of Object.entries(R.xw)) if (R.info[id]) R.info[id].xw = w;
        sessionStorage.setItem(
          '__mcsave',
          JSON.stringify({
            win: R.win,
            info: Object.fromEntries(
              R.win
                .concat(
                  Object.values(R.parents)
                    .map(p => p.p)
                    .filter(Boolean),
                )
                .map(id => [id, R.info[id]])
                .filter(x => x[1]),
            ),
            parents: R.parents,
            anchor: R.anchor,
            replyCount: R.replyCount,
            rx: R.rxl || [],
            rxsum: R.rxsum || null,
          }),
        );
        R.phase = 'done';
      } catch (e) {
        R.err = String((e && e.stack) || e);
      }
      R.done = true;
    })();
    const R = window.__rf;
    return {
      err: R.err,
      anchor: R.anchor || null,
      win: R.win ? R.win.length : 0,
      reps: R.replyCount || 0,
      qm: R.quoteMatched || 0,
      gap: R.gap || 0,
      perr: Object.values(R.parents || {}).filter(p => p.err).length,
      photoReplies: R.photoReplies || 0,
      clicks: R.clicks || null,
      top: !!R.atTop,
      nudges: R.nudges || 0,
      loaded: R.loaded != null ? R.loaded : null,
      oldest: R.oldest || null,
      stalled: !!R.stalled,
      stallAt: R.stallAt || null,
      scroller: R.scroller || null,
      warn: R.warn || [],
      rxw: R.rxw || null,
      rx: R.rx || null,
      wheel: WH.out(),
      ms: Date.now() - R.t0,
      labels: (R.win || []).slice(-40).map(id => (R.info[id].label || '').slice(0, 90)),
    };
  }
  /* verify: scrolls back from the bottom to the scan's anchor and compares the window. B140 (#272): the same wheel turns as
     the scan's (one state for both passes). */
  async function mcVerify(OPT) {
    const STALL = +((OPT && OPT.stallMs) || 30000);
    const TOPW = topWait(OPT);
    window.__v = { order: [], done: false, err: null, gap: 0 };
    const W = wheeler();
    await (async () => {
      const V = window.__v;
      try {
        const S = JSON.parse(sessionStorage.getItem('__mcsave'));
        const anchor = S.anchor;
        let LOG = null,
          SC = null;
        const log = () => {
          if (!LOG || !LOG.isConnected) LOG = document.querySelector('[role="log"]');
          return LOG;
        };
        const sc = () => {
          if (!SC || !SC.isConnected) SC = (mcScroller(log()) || {}).el;
          return SC;
        };
        function collect() {
          const ids = [...log().querySelectorAll('[data-message-id]')].map(e => e.getAttribute('data-message-id'));
          if (!ids.length) return;
          if (!V.order.length) {
            V.order = ids;
            return;
          }
          const set = new Set(V.order);
          const k = ids.findIndex(i => set.has(i));
          if (k < 0) {
            V.gap++;
            V.order = ids.concat(V.order);
            return;
          }
          V.order.splice(V.order.indexOf(ids[k]), 0, ...ids.slice(0, k));
          let pos = V.order.indexOf(ids[k]);
          for (let j = k + 1; j < ids.length; j++) {
            if (!set.has(ids[j])) V.order.splice(pos + 1, 0, ids[j]);
            pos = V.order.indexOf(ids[j]);
          }
        }
        async function pass(frac, ms) {
          W.rest();
          V.order = [];
          V.gap = 0;
          V.stalled = false;
          V.spinner = false;
          const TOP = anchor === '__top__';
          let tops = 0,
            topSince = 0,
            atTop = false,
            len = 0,
            grownAt = Date.now();
          let s = sc();
          for (let b = 0; b < 4; b++) {
            s = sc();
            s.scrollTop = s.scrollHeight;
            await sleep(600);
          }
          collect();
          grownAt = Date.now();
          let lastTop = s.scrollTop,
            extra = 0;
          for (let r = 0; r < 1500; r++) {
            if (TOP ? atTop : V.order.includes(anchor)) {
              if (++extra > 2) break;
            }
            s = sc();
            if (W.near(s)) {
              W.turn(s);
              await sleep(WHEEL.ms);
            } else {
              const st = Math.round(s.clientHeight * frac);
              s.scrollTop = s.scrollTop > st ? s.scrollTop - st : 0;
              await sleep(s.scrollTop < 5 ? 1500 : ms);
            }
            collect();
            const grew = V.order.length > len;
            W.tick(s, grew);
            if (grew) len = V.order.length;
            /* a stall is nothing new and no movement: scrolling through messages already loaded isn't one */
            if (grew || Math.abs(s.scrollTop - lastTop) > 2) grownAt = Date.now();
            lastTop = s.scrollTop;
            if (s.scrollTop < 5 && !grew && !loadingTop(s)) {
              if (!tops++) topSince = Date.now();
              if (tops > TOPW.tries && Date.now() - topSince >= TOPW.ms) atTop = true;
            } else tops = 0;
            if (!(TOP ? atTop : V.order.includes(anchor)) && Date.now() - grownAt > STALL) {
              V.stalled = true;
              V.spinner = s.scrollTop < 5 && loadingTop(s);
              break;
            }
          }
          V.seen.push(V.order.length);
          if (TOP ? !atTop : !V.order.includes(anchor)) return false;
          const w = TOP ? V.order.slice() : V.order.slice(V.order.indexOf(anchor) + 1);
          V.win = w;
          V.prefixSame = JSON.stringify(w.slice(0, S.win.length)) === JSON.stringify(S.win);
          V.extra = w.length - S.win.length;
          return V.gap === 0 && V.prefixSame;
        }
        /* until the list shows messages and its height holds for 2 s (at most 15 s) */
        async function settle() {
          let h = -1,
            same = 0;
          for (let w = 0; w < 30 && same < 4; w++) {
            await sleep(500);
            const s = log() && sc();
            const n = s && log().querySelector('[data-message-id]') ? s.scrollHeight : -1;
            same = n > 0 && n === h ? same + 1 : 0;
            h = n;
          }
        }
        V.seen = [];
        for (let w = 0; w < 20 && !(log() && sc()); w++) await sleep(500);
        V.mode = 'fast';
        let ok = await pass(0.6, 500);
        if (!ok && V.stalled) {
          /* B65: on a busy chat Messenger can drop the first request for older messages after the reload. Find the list
             again, let it settle, and start over from the bottom: scrolling back down makes Messenger ask again. */
          V.mode = 'retry';
          LOG = SC = null;
          await settle();
          ok = await pass(0.6, 500);
        } else if (!ok) {
          /* a slower pass helps when Messenger skipped content */
          V.mode = 'slow';
          ok = await pass(0.35, 900);
        }
        V.ok = ok;
        if (!ok && V.stalled) V.err = V.spinner ? 'top-spinner' : 'stalled';
        else if (!ok && anchor !== '__top__' && !V.order.includes(anchor)) V.err = 'anchor not found';
      } catch (e) {
        V.err = String(e);
      }
      V.done = true;
    })();
    const X = window.__v;
    return {
      ok: !!X.ok,
      gap: X.gap,
      prefixSame: !!X.prefixSame,
      extra: X.extra,
      err: X.err,
      win: X.win ? X.win.length : 0,
      mode: X.mode,
      seen: X.seen || [],
      wheel: W.out(),
    };
  }
  /* capture: the window's messages and photos. OPT.skip (helper 2.1, references/photos.md › Backfill) = {"<i>": [k or
     "aid", ...]}: photos the page already holds, never fetched. Each photo is {i, k, aid?, type, b64}: k is its tile's
     place in the message, aid its attachment id. phfail lists the photos it couldn't get ({i, k, aid?, e}: e "fetch",
     or "unloaded" when the image never loaded; for a GIF, "gif: " and why, #134), so the page keeps them owed and a
     later run retries them (R15); phskip lists the photos skipped. */
  async function mcCapture(BASE, OPT) {
    return await (async () => {
      const R = JSON.parse(sessionStorage.getItem('__mcsave'));
      const now = new Date();
      const todayD = mcDate('12:00', now);
      const guessed = [];
      let lastD = null;
      const D = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
      const pos = new Map(R.win.map((id, k) => [id, BASE + 1 + k]));
      const firsts = Object.values(R.info).map(x => x.text.split('\n')[0]);
      /* B105 (5.5): the names a message without its own name line can start with, longest first: the name lines seen,
         both sides of every real reply line, and the names the page passes (OPT.names: the chat's stored shown names
         that contain ": "). A shown name can hold ": " itself ("Cy: Night Owl"), so the first ": " can't end it. */
      const NOT_NAME = /^(you|yourself|themself|themselves|himself|herself|participant)$/i;
      const known = [];
      for (const x of Object.values(R.info)) {
        const rl = x.reply ? (x.text.split('\n')[0] || '').match(/^(.*) replied to (.*)$/) : null;
        if (rl) known.push(rl[1], rl[2]);
      }
      const bySize = Array.from(
        new Set(
          firsts
            .concat(known.filter(n => n && !NOT_NAME.test(n)))
            .concat(
              (Array.isArray(OPT && OPT.names) ? OPT.names : []).filter(n => typeof n === 'string' && n).slice(0, 50),
            ),
        ),
      )
        .filter(Boolean)
        .sort((x, y) => y.length - x.length);
      const fits = (after, c) => !!c && (after === c || after.indexOf(c + ': ') === 0);
      let prevFrom = '';
      const out = R.win.map((id, k) => {
        const m = R.info[id];
        const lab = m.label;
        const wm = lab.match(AT);
        const when = wm ? wm[1] : '';
        const after = wm ? lab.slice(wm[0].length) : '';
        const lines = m.text.split('\n');
        const first = lines[0] || '';
        let from = '',
          rTo = '';
        const rm = m.reply
          ? first.match(/^(.*) replied to (.*)$/)
          : null; /* only a real reply (it has a reply link): message text can say "X replied to Y" too */
        if (rm) {
          from = rm[1];
          rTo = rm[2];
        } else if (first && (after === first || after.indexOf(first + ': ') === 0)) from = first;
        else {
          const hit = bySize.find(c => fits(after, c)) || '';
          from = fits(after, prevFrom) && prevFrom.length > hit.length ? prevFrom : hit || after.split(': ')[0];
        }
        if (
          /^You\b/.test(after) ||
          (rm && rm[1] === 'You') ||
          /^You sent (a photo|\d+ photos|an attachment|a GIF|a sticker|a video|a voice message)\.?$/.test(first)
        )
          from = 'You'; /* own status lines only, never a message that starts "You sent…" */
        prevFrom = from;
        const lb = after.indexOf(from + ': ') === 0 ? after.slice(from.length + 2) : '';
        let j = 0;
        if (rm) {
          j = 1;
          if (lines[1] === 'Original message:') {
            if (lb) {
              const key = N(lb).slice(0, 20);
              const rest = lines.slice(2);
              let f = -1;
              for (let t = rest.length - 1; t >= 0; t--) {
                if (N(rest.slice(t).join(' ')).indexOf(key) === 0) {
                  f = t;
                  break;
                }
              }
              j = f >= 0 ? 2 + f : 3;
            } else {
              let t2 = 2;
              while (t2 < lines.length && !/…$/.test(lines[t2])) t2++;
              j = t2 < lines.length ? t2 + 1 : 3;
            }
          }
        } else if (lines[0] === from) j = 1;
        const body = lines.slice(j);
        while (
          body.length &&
          (/^\d+$/.test(body[body.length - 1].trim()) ||
            /^(Sent \d+[smhd] ago|Sent|Seen|Delivered)$/.test(body[body.length - 1].trim()))
        )
          body.pop();
        let bt = body
          .join('\n')
          .trim()
          .replace(/^(?:·\s*\n)?Edited\n/, '')
          .trim();
        if (/^(GIPHY|Edited|·)$/.test(N(bt))) bt = '';
        const a =
          m.att.filter(x => /^Open Attachment, /.test(x)).map(x => x.replace(/^Open Attachment, /, ''))[0] || '';
        /* B104 (5.5): Messenger's own text for an attachment ("One image attached") is not what the person wrote, so it
           is never stored as the message's text: lt is the label's text without it, and a body that is only the label
           (or starts with it on its own line) loses it. The caption, when there is one, is still in bt. lb stays whole
           for the reply quote below, which looks the label up in the quoted text. Only for a message that has an
           attachment (hasAtt): a text-only message whose sender typed "3 photos attached" stays as written. */
        const hasAtt = !!a || m.links.some(l => /messenger_media/.test(l)) || m.ph.srcs.length || m.ph.gif || m.vid;
        const lt = hasAtt && attLabel(N(lb), from) ? '' : lb;
        const bl = bt.split('\n');
        if (hasAtt && bl.length > 1 && attLabel(N(bl[0]), from)) bt = bl.slice(1).join('\n').trim();
        let b;
        if (a && !lt) b = '';
        else if (lt && N(bt).indexOf(N(lt)) === 0) b = bt;
        else if (lt) b = lt;
        else b = bt;
        if (a && lt && N(b) !== N(lt)) b = lt;
        if (hasAtt && attLabel(N(b), from)) b = '';
        {
          const del = lines
            .map(x => x.trim())
            .find(x =>
              /^(?:You|.+?) (?:deleted|unsent|removed) a message\.?$/.test(x),
            ); /* Messenger's own line, alone; never a message that merely says it */
          if (del && !lines.some(x => x.trim() && x.trim() !== del && x.trim() !== from)) b = '(deleted a message)';
        }
        let q = '';
        const oi = m.text.indexOf('Original message:\n');
        if (oi >= 0) {
          const r2 = m.text.slice(oi + 18);
          const bi = b ? r2.lastIndexOf(b.slice(0, Math.min(20, b.length))) : -1;
          q = (bi > 0 ? r2.slice(0, bi) : r2.split('\n')[0]).trim();
        }
        const media = m.links.find(l => /messenger_media/.test(l)) || '';
        const pm = media.match(/attachment_id=(\d+)/);
        const ext = m.links
          .filter(l => !/messenger_media|l\.facebook|facebook\.com\/share\//.test(l))
          .map(l =>
            l
              .replace(/[?&](utm_[^&]+|srtk=[^&]+|fs=e|s=m|ref=[^&]+|fbclid=[^&]+)/g, '')
              .replace(/\?&/, '?')
              .replace(/[?&]$/, '')
              .replace(/^([^?#]*)&/, '$1?'),
          );
        let dd = mcDate(when, now);
        if (!dd) {
          guessed.push(BASE + 1 + k);
          dd = lastD || todayD;
        }
        lastD = dd; /* unreadable label: borrow the previous message's date */
        const mn = mcMinutes(when);
        const tm =
          mn == null
            ? '12:00 AM'
            : (Math.floor(mn / 60) % 12 || 12) +
              ':' +
              String(mn % 60).padStart(2, '0') +
              ' ' +
              (mn < 720 ? 'AM' : 'PM');
        const wd = D[new Date(dd + 'T12:00:00').getDay()];
        const o = { i: BASE + 1 + k, t: wd + ' ' + tm, f: from, b, m: id, d: dd };
        if (rTo) o.r = rTo;
        const fn = m.av || m.avr;
        if (fn && from !== 'You') o.fn = fn;
        if (q) o.q = q.slice(0, 160);
        if (m.rx.length)
          o.x = m.rx
            .map(r => r.replace(/; see who reacted to this\.?/, '').replace(/ reactions? with /, ' '))
            .join('; ');
        if (m.xw && m.xw.length) o.xw = m.xw; /* B67: who reacted, [[name or "You", emoji], ...] */
        if (ext.length) o.l = [...new Set(ext)];
        if (a) o.a = a.slice(0, 220);
        if (pm) o.p = pm[1];
        const pr = R.parents[id];
        if (pr) {
          if (pr.p && pos.has(pr.p)) {
            o.pi = pos.get(pr.p);
            if (pr.how === 'q') o.pq = 1;
          } else if (pr.p) {
            o.pmid = pr.p;
            o.pl = pr.pl;
            if (pr.how === 'q') o.pq = 1;
          } else o.perr = pr.err;
        }
        return o;
      });
      const sha = async t => {
        const dg = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(t));
        return [...new Uint8Array(dg)].map(x => x.toString(16).padStart(2, '0')).join('');
      };
      const b64 = blob =>
        new Promise((res, rej) => {
          const fr = new FileReader();
          fr.onload = () => res(String(fr.result).split(',')[1]);
          fr.onerror = rej;
          fr.readAsDataURL(blob);
        });
      /* F39: Tampermonkey's download, which the helper's @connect lets read Facebook's image servers; an injected
         copy has none, and then its GIFs go in phfail ("no-download") */
      const gmGet = typeof GM_xmlhttpRequest === 'function' ? GM_xmlhttpRequest : null;
      const gmBlob = u =>
        new Promise((res, rej) =>
          gmGet({
            method: 'GET',
            url: u,
            responseType: 'arraybuffer',
            timeout: 30000,
            onload: r => {
              const ty = ((r.responseHeaders || '').match(/content-type:\s*([^;\r\n]+)/i) || [])[1] || '';
              if (r.status === 200 && r.response) res(new Blob([r.response], { type: ty.trim().toLowerCase() }));
              else rej(r.status);
            },
            onerror: () => rej('error'),
            ontimeout: () => rej('timeout'),
          }),
        );
      /* a photo: the page's own fetch, else Tampermonkey's (a helper running in the extension's own world) */
      const getBlob = async u => {
        let r;
        try {
          r = await fetch(u);
        } catch (e) {
          if (gmGet) return gmBlob(u);
          throw 'error';
        }
        if (!r.ok) throw r.status;
        return r.blob();
      };
      /* B63: a line break every 76 characters (MIME style). A short run inside a photo's plain base64 can trip a
         content filter in the browser automation, and the paste of the whole capture then never fires; the page
         removes the breaks before anything else (the photo checksum is over the capture as pasted). */
      const lined = t => t.replace(/(.{76})/g, '$1\n');
      const GIF_MAX = 3 * 1024 * 1024;
      let gifStored = 0;
      const photos = [];
      const gifs = [];
      const phfail = [];
      const gifFailed = [];
      const phskip = [];
      const SKIP = (OPT && OPT.skip) || {};
      const skipped = (sk, t, j) => sk.some(x => x === j || (t.aid && x === t.aid));
      /* B112 (5.6): a second look, before giving up on a photo whose image hadn't loaded when the scan read it (a
         backfill reads its oldest message, the one that owes a photo, in its last second). Each such message (oldest
         first, at most LOOK_MAX) is scrolled to the middle of the screen and read again every LOOK_STEP ms for up to
         LOOK_MS; a tile that turns into a photo gets its address. Only t.u is filled in: the tiles are never rebuilt,
         so no slot moves. A tile still open keeps why and sz from its last read, for phfail. Then the list goes back. */
      const LOOK_MS = 4000;
      const LOOK_STEP = 250;
      const LOOK_MAX = 10;
      const again = [];
      for (const [k, id] of R.win.entries()) {
        const m = R.info[id];
        if (!m || !m.ph || !Array.isArray(m.ph.tiles)) continue;
        const sk = Array.isArray(SKIP[BASE + 1 + k]) ? SKIP[BASE + 1 + k] : [];
        const open = m.ph.tiles.filter((t, j) => !t.u && !skipped(sk, t, j));
        if (open.length) again.push({ id, tiles: m.ph.tiles, open });
      }
      const look = { n: 0, got: 0, pre: 0 };
      if (again.length) {
        const log = document.querySelector('[role="log"]');
        const sc = (mcScroller(log) || {}).el;
        const top0 = sc ? sc.scrollTop : 0;
        for (const [q, a] of again.entries()) {
          const el = log && log.querySelector('[data-message-id="' + CSS.escape(a.id) + '"]');
          if (!el) {
            for (const t of a.open) t.why = 'gone';
            continue;
          }
          const wait = q < LOOK_MAX;
          if (wait) {
            const t0 = a.open[0];
            const lk = t0.aid ? el.querySelector('a[href*="attachment_id=' + t0.aid + '"]') : null;
            (lk || el).scrollIntoView({ block: 'center' });
            look.n++;
          }
          const last = new Map();
          for (let w = 0; ; w++) {
            const raw = photoRaw(el, true);
            const nogif = raw.filter(x => x.kind !== 'gif');
            for (const t of a.open) {
              if (t.u) continue;
              const j = a.tiles.indexOf(t);
              const e = t.aid ? raw.find(x => x.aid === t.aid) : nogif.length === a.tiles.length ? nogif[j] : null;
              if (!e || e.kind === 'gif') continue;
              last.set(t, e);
              if (e.kind !== 'photo') continue;
              t.u = e.u;
              look.got++;
              if (!w) look.pre++;
            }
            if (!wait || a.open.every(t => t.u) || (w + 1) * LOOK_STEP >= LOOK_MS) break;
            await sleep(LOOK_STEP);
          }
          for (const t of a.open) {
            if (t.u) continue;
            const e = last.get(t);
            t.why = e ? e.why : 'no-match';
            if (e && e.sz) t.sz = e.sz;
          }
        }
        if (sc) {
          sc.scrollTop = top0;
          await sleep(300);
        }
        window.__mcLook = { n: look.n, got: look.got, pre: look.pre, top0, top1: sc ? sc.scrollTop : 0 };
      }
      for (const [k, id] of R.win.entries()) {
        const m = R.info[id];
        if (!m || !m.ph) continue;
        const i = BASE + 1 + k;
        const tiles = m.ph.tiles || m.ph.srcs.map(u => ({ u, aid: '' }));
        const sk = Array.isArray(SKIP[i]) ? SKIP[i] : [];
        if (!tiles.length) {
          if (!m.ph.gif) continue;
          gifs.push(i);
          /* F39: the GIF itself, stored like a photo (slot k), up to 3 MB. #134: one that isn't stored goes in phfail
             with why (no https address read, slot 0; no Tampermonkey download; too large; wrong type; the download's
             error or HTTP status), so the page keeps its slot owed and a later run retries it, as for a photo */
          const gu = (m.ph.gu || []).slice(0, 4);
          const gifFail = (k, why) => {
            const f = { i, k, e: 'gif: ' + why };
            phfail.push(f);
            gifFailed.push(f);
          };
          if (!gu.length && !sk.includes(0)) gifFail(0, 'no-url');
          for (const [j, u] of gu.entries()) {
            if (sk.includes(j)) continue;
            if (!gmGet) {
              gifFail(j, 'no-download');
              continue;
            }
            try {
              const bl = await gmBlob(u);
              if (!/^image\/(webp|gif|png|jpeg)$/.test(bl.type)) throw 'type ' + (bl.type || 'none');
              if (bl.size > GIF_MAX) throw 'too-large ' + (bl.size / 1048576).toFixed(1) + ' MB';
              photos.push({ i, k: j, type: bl.type, b64: lined(await b64(bl)) });
              gifStored++;
            } catch (e) {
              gifFail(j, typeof e === 'number' ? 'HTTP ' + e : typeof e === 'string' ? e : 'error');
            }
          }
          continue;
        }
        for (const [j, t] of tiles.entries()) {
          const at = t.aid ? { i, k: j, aid: t.aid } : { i, k: j };
          if (skipped(sk, t, j)) {
            phskip.push(at);
            continue;
          }
          /* B112 (5.6): every photo failure says why (the second look's reason, or the download's) */
          if (!t.u) {
            phfail.push(Object.assign({}, at, { e: 'unloaded', why: t.why || 'no-img' }, t.sz ? { sz: t.sz } : {}));
            continue;
          }
          try {
            const bl = await getBlob(t.u);
            if (!/^image\/(jpeg|png|webp|gif)$/.test(bl.type)) throw 'type ' + (bl.type || 'none');
            photos.push(Object.assign({}, at, { type: bl.type, b64: lined(await b64(bl)) }));
          } catch (e) {
            const why = 'fetch ' + (typeof e === 'number' ? e : typeof e === 'string' ? e : 'error');
            phfail.push(Object.assign({}, at, { e: 'fetch', why }));
          }
        }
      }
      const msgsTxt = JSON.stringify(out);
      const cap = {
        kind: 'mc-capture',
        base: BASE,
        anchor: R.anchor,
        count: out.length,
        sha: await sha(msgsTxt),
        msgs: out,
        gifs,
        photos,
        phsha: await sha(JSON.stringify(photos)),
        phfail,
        phskip,
      };
      /* B69: reactions read again on stored messages, by Messenger id, for the page to update in place; rxsum, the
         helper's digest of them (rxv 2: its form, 5.5), which the page checks against its own, computed from what it
         stores, and keeps (meta/chat.rxSum) so a run with nothing new can tell nothing changed */
      if (Array.isArray(R.rx) && (R.rx.length || R.rxsum)) {
        cap.rx = R.rx; /* B95: even none, so the page keeps the digest of this run's new messages */
        cap.rxsum = R.rxsum;
        if (R.rxsum) cap.rxv = 2; /* B106 (5.5): the digest's form: only messages with reactions are in it */
      }
      if (OPT && typeof OPT.run === 'string' && OPT.run) cap.run = OPT.run.slice(0, 64);
      if (threadId()) cap.thread = threadId(); /* the page imports it only into this chat (F1) */
      const text = JSON.stringify(cap);
      window.__capText = text;
      /* B130 (5.7): a capture longer than OPT.partMax (the run passes it from catchup.py scan-args) is handed over in
         parts: part 1 has every message and the reactions, the later parts their photos and just the messages those
         belong to. Without partMax, or when it fits, the text is exactly what 5.6 made. */
      const pm = OPT && Number.isInteger(OPT.partMax) && OPT.partMax >= 1000 ? OPT.partMax : 0;
      let groups = [photos];
      let texts = [text];
      if (pm && text.length > pm && photos.length) {
        const sp = await capGroups(cap, pm);
        groups = sp.groups;
        texts = sp.texts;
      }
      /* B112 (5.6): the photos not captured, each with its reason, for the summary and the run's warning */
      const phList = phfail
        .filter(f => !/^gif: /.test(f.e))
        .map(f => '#' + f.i + (f.k ? '/' + f.k : '') + ' (' + f.why + ')')
        .join(', ');
      const phN = phfail.filter(f => !/^gif: /.test(f.e)).length;
      window.__capWarn = phN ? phN + ' photo(s) not captured: ' + phList : '';
      const art = document.createElement('article');
      art.style.marginTop = '90px';
      const pre = document.createElement('pre');
      pre.style.whiteSpace = 'pre-wrap';
      pre.textContent = msgsTxt;
      art.append(pre);
      capPage(texts, art, { cap, groups, pm });
      return (
        'count ' +
        out.length +
        ' len ' +
        text.length +
        ' sha ' +
        cap.sha.slice(0, 8) +
        ' photos ' +
        photos.length +
        (phList ? ' FAILED ' + phList : '') +
        (look.n ? ' looked again ' + look.n + ' (got ' + look.got + ')' : '') +
        (phskip.length ? ' skipped ' + phskip.length : '') +
        ' gifs ' +
        gifs +
        (gifStored ? ' (stored ' + gifStored + ')' : '') +
        (gifFailed.length ? ' FAILED ' + gifFailed.map(f => '#' + f.i + ' (' + f.e + ')').join(', ') : '') +
        ' you ' +
        out.filter(o => o.f === 'You').map(o => o.i) +
        (guessed.length ? ' DATES-GUESSED ' + guessed : '') +
        (texts.length > 1 ? ' parts ' + texts.length : '')
      );
    })();
  }
  function jump() {
    (async function mcJump() {
      var h = location.hash.match(/mcjump=([^&]+)/);
      if (!h) return;
      var mid = decodeURIComponent(h[1]);
      var wantReply = !/noreply/.test(location.hash);
      if (window.__mcJumping === mid) return;
      /* data-mc-jumping on <html> ("<mid> <ms>"): a jump to this message is running in another copy of the helper,
         maybe in another JS world, where window.__mcJumping isn't seen (2.4 and later set it) */
      var de = document.documentElement;
      var jm = (de.getAttribute('data-mc-jumping') || '').split(' ');
      if (jm[0] === mid && Date.now() - Number(jm[1]) < 300000) return;
      de.setAttribute('data-mc-jumping', mid + ' ' + Date.now());
      var free = function () {
        window.__mcJumping = null;
        if ((de.getAttribute('data-mc-jumping') || '').split(' ')[0] === mid) de.removeAttribute('data-mc-jumping');
      };
      window.__mcJumping = mid;
      window.__mcJumpAt = Date.now();
      window.__mcJumpRes = { mid: mid, state: 'running' };
      var sleep = function (ms) {
        return new Promise(function (r) {
          setTimeout(r, ms);
        });
      };
      var tip = document.getElementById('mcjump-tip');
      if (!tip) {
        tip = document.createElement('div');
        tip.id = 'mcjump-tip';
        tip.style.cssText =
          'position:fixed;left:50%;top:70px;transform:translateX(-50%);z-index:2147483647;background:#1f5fd6;color:#fff;font:600 14px system-ui;padding:8px 14px;border-radius:8px;box-shadow:0 4px 14px rgba(0,0,0,.3)';
        document.body.appendChild(tip);
      }
      var say = function (t) {
        tip.textContent = t;
        tip.style.display = 'block';
      };
      /* The outcome, for the helper's post command: ready (Reply is open), found (no Reply), notfound or noload. */
      var done = function (state, via) {
        window.__mcJumpRes = { mid: mid, state: state, via: via || null, tip: tip.textContent };
      };
      say('Jump: finding the message…');
      var log = function () {
        return document.querySelector('[role="log"]');
      };
      for (var w = 0; w < 60 && !(log() && log().getBoundingClientRect().width >= 300); w++) await sleep(250);
      if (!log()) {
        say('Jump: chat not loaded.');
        done('noload');
        free();
        return;
      }
      /* The scrolling list: the nearest scrollable ancestor of a message that holds (nearly) all of the log's messages,
         else the first scrollable element in the log. */
      var sc = function () {
        var can = function (x) {
          return /(auto|scroll)/.test(getComputedStyle(x).overflowY) && x.scrollHeight > x.clientHeight;
        };
        var all = log().querySelectorAll('[data-message-id]').length;
        var m = log().querySelector('[data-message-id]');
        for (var x = m && m.parentElement; x && x !== document.body; x = x.parentElement)
          if (can(x) && x.querySelectorAll('[data-message-id]').length >= Math.max(1, all * 0.9)) return x;
        return Array.prototype.find.call(log().querySelectorAll('div'), can);
      };
      var find = function () {
        return log().querySelector('[data-message-id="' + CSS.escape(mid) + '"]');
      };
      var e = find(),
        n = 0,
        top = 0;
      if (!e) {
        for (var bb = 0; bb < 5; bb++) {
          var s0 = sc();
          if (s0) s0.scrollTop = s0.scrollHeight;
          await sleep(600);
        }
        e = find();
      }
      /* B140 (#272): a chat whose history answers only the wheel: at the top, turn it; once a turn brought messages, every
         step within 3 screens of the top is a turn */
      var wheelOn = false,
        turned = 0,
        prevCnt = 0;
      var wheel = function (s) {
        try {
          s.dispatchEvent(new WheelEvent('wheel', { deltaY: -800, deltaMode: 0, bubbles: true, cancelable: true }));
        } catch (x) {}
        s.scrollBy(0, -800);
        turned = log().querySelectorAll('[data-message-id]').length;
      };
      while (!e && n < 600) {
        var s = sc();
        if (!s) break;
        var cnt = log().querySelectorAll('[data-message-id]').length;
        if (turned && cnt > turned) wheelOn = true;
        if (wheelOn && s.scrollTop < s.clientHeight * 3) {
          /* at the top with nothing new for a while is the top of the chat */
          if (s.scrollTop < 5 && cnt <= prevCnt) {
            top++;
            if (top > 16) break;
          } else top = 0;
          wheel(s);
          await sleep(700);
        } else {
          s.scrollTop = Math.max(0, s.scrollTop - Math.round(s.clientHeight * 0.9));
          if (s.scrollTop < 5) {
            top++;
            if (top > 12) break;
            if (top >= 2) wheel(s);
          } else top = 0;
          await sleep(s.scrollTop < 5 ? 1200 : 350);
        }
        prevCnt = cnt;
        n++;
        if (n % 10 === 0) say('Jump: scrolling back… (' + n + ')');
        e = find();
      }
      if (!e) {
        say('Jump: couldn’t find that message.');
        done('notfound');
        free();
        setTimeout(function () {
          tip.style.display = 'none';
        }, 6000);
        return;
      }
      e.scrollIntoView({ block: 'center' });
      await sleep(400);
      e = find();
      e.style.outline = '3px solid #f5b400';
      e.style.borderRadius = '10px';
      setTimeout(function () {
        var x = find();
        if (x) x.style.outline = '';
      }, 8000);
      if (wantReply) {
        /* The message's own toolbar: in the message, or in wrappers around it that hold no other message. */
        var own = e;
        for (var up = 0; up < 4 && own.parentElement; up++) {
          if (own.parentElement.querySelectorAll('[data-message-id]').length > 1) break;
          own = own.parentElement;
        }
        ['pointerover', 'pointerenter', 'mouseover', 'mouseenter', 'mousemove'].forEach(function (t) {
          e.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true, ...VIEW }));
        });
        var b = null,
          via = 'button';
        for (var k = 0; k < 10 && !b; k++) {
          await sleep(150);
          b = own.querySelector('[aria-label="Reply to this message"]');
        }
        if (!b) {
          /* A photo-only message has no Reply button on its toolbar: Reply is in its More actions menu. */
          var more = own.querySelector('[aria-label="More actions"]');
          if (more) {
            via = 'menu';
            /* Only the menu this click opens counts: a menu left open elsewhere must never be used. */
            var before = Array.prototype.slice.call(document.querySelectorAll('[role="menu"]'));
            var menu = null;
            more.click();
            for (var j = 0; j < 14 && !b; j++) {
              await sleep(150);
              menu =
                menu ||
                Array.prototype.find.call(document.querySelectorAll('[role="menu"]'), function (x) {
                  return before.indexOf(x) < 0;
                }) ||
                null;
              if (menu)
                b =
                  Array.prototype.find.call(menu.querySelectorAll('[role="menuitem"]'), function (x) {
                    return (x.innerText || '').trim() === 'Reply' && x.getBoundingClientRect().height > 0;
                  }) || null;
            }
            if (!b) {
              /* No Reply in it: close the menu (Escape, then a click outside it) */
              var esc = { key: 'Escape', code: 'Escape', keyCode: 27, bubbles: true };
              if (menu) menu.dispatchEvent(new KeyboardEvent('keydown', esc));
              document.dispatchEvent(new KeyboardEvent('keydown', esc));
              await sleep(200);
              if (menu && menu.isConnected && menu.getBoundingClientRect().height > 0) {
                document.body.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, ...VIEW }));
                document.body.dispatchEvent(new MouseEvent('click', { bubbles: true, ...VIEW }));
                await sleep(200);
              }
            }
          }
        }
        if (b) {
          b.click();
          say('Jump: reply box is ready. Type and press Enter.');
          done('ready', via);
        } else {
          say('Jump: found it (hover it and click Reply).');
          done('found');
        }
      } else {
        say('Jump: found it.');
        done('found');
      }
      history.replaceState(null, '', location.pathname + location.search);
      free();
      setTimeout(function () {
        tip.style.display = 'none';
      }, 5000);
    })();
  }
  /* Keys for an editor: Messenger's box and a Facebook comment box both run Lexical, which acts on keydown */
  const press = (el, o) => {
    o = Object.assign({ bubbles: true, cancelable: true }, o);
    el.dispatchEvent(new KeyboardEvent('keydown', o));
    el.dispatchEvent(new KeyboardEvent('keyup', o));
  };
  const key = (el, shift) => press(el, { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, shiftKey: shift });
  /* Lexical undoes DOM edits it didn't make, so a box is cleared with keys: select all (ctrl+A, or cmd+A on a Mac),
     then Backspace. Lexical also needs a moment after focus before it takes input. */
  const clear = async el => {
    el.focus();
    await sleep(120);
    press(el, { key: 'a', code: 'KeyA', keyCode: 65, ctrlKey: true });
    press(el, { key: 'a', code: 'KeyA', keyCode: 65, metaKey: true });
    press(el, { key: 'Backspace', code: 'Backspace', keyCode: 8 });
    await sleep(150);
  };
  /* post{mid,to,snip,text,helperPost}: sends one approved reply, and only when the user turned helper posting on
     (meta/chat.helperPost, which Claude passes as helperPost:true). Only this bridge command reaches it: no link, URL hash
     or page can. It opens Reply on the message (jump, with the More actions fallback), checks that the "Replying to" bar
     names `to` and shows `snip`, checks that the box is empty, types the text (shift+Enter between lines), checks the bar
     again, presses Enter, and waits up to 15 s for the message to appear.
     Returns {sent:true, mid, at}, or {sent:false, err, stage, entered, detail}. err "unconfirmed" means some or all of the
     reply may have gone out, so the row must stay sending. Every other err means the helper checked that nothing was sent:
     no new message from you appeared and the box still held what was typed. entered: an Enter or shift+Enter was pressed.
     Before each key it records its stage in the command's result ({running:true, stage}) and in sessionStorage mc_post,
     so a result that never arrives can be told apart. After a refusal it cancels the reply bar it opened (barClosed).
     mentions (F35): full names to tag where the text has "@" plus the name; the result lists them in tagged (a real
     mention) or missed (left as plain text, because Messenger's list didn't offer exactly that name).
     photos (F36, 2.9): how many photos go with the reply. After the bar check it waits (stage "attach", up to attachMs,
     3 minutes by default) while Claude puts them into Messenger's file input with Chrome's file upload, until that many
     previews ("Remove attachment") show; then it types the text (which may be empty) and sends. Too few or too many:
     photos-not-attached, the previews removed, nothing sent. */
  async function mcPost(a, id) {
    a = a || {};
    const t0 = Date.now();
    const out = o => Object.assign({ sent: false, entered: false, ms: Date.now() - t0 }, o);
    if (a.helperPost !== true)
      return out({
        err: 'not-opted-in',
        stage: 'optin',
        detail: 'helper posting is off (meta/chat.helperPost): post by references/outbox.md instead',
      });
    if (
      ![a.mid, a.to].every(x => typeof x === 'string' && x.trim()) ||
      typeof a.text !== 'string' ||
      (a.photos != null && !(Number.isInteger(a.photos) && a.photos >= 0 && a.photos <= 10)) ||
      !(a.text.trim() || a.photos > 0) ||
      (a.snip && typeof a.snip !== 'string') ||
      (a.mentions != null && !Array.isArray(a.mentions))
    )
      return out({
        err: 'bad-args',
        stage: 'args',
        detail:
          'post needs mid, to and text (strings; text may be empty with photos), snip, mentions (a list of names) and photos (0 to 10) if given',
      });
    const b = busy();
    if (b) return out(Object.assign({ stage: 'args' }, b));
    window.__mcPosting = a.mid;
    a.tags = { tagged: [], missed: [] };
    try {
      const r = await postOne(a, out, t0, id);
      return a.tags.tagged.length || a.tags.missed.length ? Object.assign(r, a.tags) : r;
    } finally {
      window.__mcPosting = null;
    }
  }
  /* Another post or reaction, a scan, or a jump (a Reply link) running in this tab: post and react wait for it */
  function busy() {
    if (window.__mcPosting)
      return {
        err: 'post-running',
        detail:
          'another post or reaction (' +
          window.__mcPosting +
          ') is still running in this tab: never start a second one',
      };
    if (window.__rf && !window.__rf.done) return { err: 'scan-running', detail: 'a scan is running in this tab' };
    const jm = (root.getAttribute('data-mc-jumping') || '').split(' ');
    if (
      (window.__mcJumping && Date.now() - (window.__mcJumpAt || 0) < 300000) ||
      (jm[0] && Date.now() - Number(jm[1]) < 300000)
    )
      return { err: 'jump-running', detail: 'a jump (a Reply link) is running in this tab' };
    return null;
  }
  async function postOne(a, out, t0, id) {
    const box = () => document.querySelector('[role="textbox"][contenteditable="true"]');
    const lines = s =>
      String(s || '')
        .split('\n')
        .map(N)
        .filter(Boolean);
    const same = (x, y) => JSON.stringify(lines(x)) === JSON.stringify(lines(y));
    /* F35: a name in mentions written as "@Name" in the text is typed as "@" plus the name, which opens Messenger's mention
       list; when the list offers exactly that name, ArrowDown moves the pick to it and Tab makes it a mention (a span
       with spellcheck="false" holding "@Name"). Otherwise it stays plain text, listed in missed. */
    const tags = (Array.isArray(a.mentions) ? a.mentions : [])
      .filter(x => typeof x === 'string' && N(x))
      .map(N)
      .sort((x, y) => y.length - x.length);
    const listEl = () => {
      const c = box() && box().getAttribute('aria-controls');
      return (c && document.getElementById(c)) || document;
    };
    const options = () =>
      Array.from(listEl().querySelectorAll('[role="option"]')).filter(o => o.getClientRects().length);
    const optName = o => N((o.innerText || o.textContent || '').split('\n')[0]).toLowerCase();
    const tag = async name => {
      document.execCommand('insertText', false, '@' + name);
      const want = name.toLowerCase();
      for (let k = 0; k < 10 && !options().length; k++) await sleep(200);
      for (let n = 0, all = options().length; n <= all; n++) {
        const on = options().find(o => o.getAttribute('aria-selected') === 'true');
        if (on && optName(on) === want) {
          press(box(), { key: 'Tab', code: 'Tab', keyCode: 9 });
          await sleep(300);
          const sp = box() && Array.from(box().querySelectorAll('[spellcheck="false"]')).pop();
          return !!sp && N(sp.textContent) === '@' + name;
        }
        if (!options().some(o => optName(o) === want)) return false;
        press(box(), { key: 'ArrowDown', code: 'ArrowDown', keyCode: 40 });
        await sleep(120);
      }
      return false;
    };
    const typeLine = async line => {
      let rest = line;
      while (rest) {
        let at = -1,
          name = null;
        tags.forEach(t => {
          const k = rest.indexOf('@' + t);
          if (k >= 0 && (at < 0 || k < at)) {
            at = k;
            name = t;
          }
        });
        if (at < 0) {
          document.execCommand('insertText', false, rest);
          return;
        }
        if (at) document.execCommand('insertText', false, rest.slice(0, at));
        await sleep(40);
        a.tags[(await tag(name)) ? 'tagged' : 'missed'].push(name);
        rest = rest.slice(at + 1 + name.length);
      }
    };
    const mark = stage => {
      const st = { running: true, stage, entered: stage === 'typing' || stage === 'enter', mid: a.mid };
      if (id) sessionStorage.setItem('mc_res_' + id, JSON.stringify(st));
      sessionStorage.setItem('mc_post', JSON.stringify({ mid: a.mid, stage, at: Date.now() }));
    };
    /* The "Replying to …" bar: it must name `to` (the first name; "yourself" for You) and show the start of `snip`.
       B103 (5.5): the bar is read from the visible bar itself, never from the page's text, which can also hold a stale
       copy of "Replying to <name>" (a 1x1 screen-reader live region that outlives the bar). It is found from its cancel
       button (aria-label "Cancel reply"), skipping elements without a real size. Live it reads "Replying to <name>" and
       an attachment's word under it ("Image"), with no thumbnail, so for a photo row (a "[photo]" snip, or Messenger's
       own attachment text such as "One image attached") the check is that word, and that the bar's text is the same
       at the first check, after the photos are attached and right before Enter: it can't tell two photos by the same
       person apart (the mid the jump targets does). A text row is checked as before. */
    const who = a.to === 'You' ? 'yourself' : a.to.split(' ')[0];
    const snip = N(a.snip);
    const photoLike = !snip || snip === '[photo]' || ATT_SNIP.test(snip);
    const shown = e => {
      const r = e.getBoundingClientRect();
      return r.width >= 4 && r.height >= 4;
    };
    const vbar = () => {
      let found = null;
      for (const c of document.querySelectorAll('[aria-label]')) {
        if (!/^(cancel|close|remove|stop)\b.*\brepl/i.test(c.getAttribute('aria-label')) || !shown(c)) continue;
        if (c.closest('[role="log"]')) continue;
        for (let x = c, up = 0; x && up < 6 && x !== document.body; x = x.parentElement, up++)
          if ((x.innerText || '').indexOf('Replying to ') >= 0) {
            found = {
              el: x,
              text: String(x.innerText).split('\n').map(N).filter(Boolean).join('\n'),
            };
            break;
          }
      }
      return found;
    };
    const barOk = () => {
      const v = vbar();
      if (!v) return false;
      const k = v.text.lastIndexOf('Replying to ' + who);
      if (k < 0) return false;
      if (!snip) return true;
      if (!photoLike) return N(v.text.slice(k)).indexOf(snip.slice(0, 20)) >= 0;
      return ATT_WORD.test(v.text.slice(k).split('\n')[1] || '');
    };
    let bar0 = null;
    const barSame = () => {
      if (!photoLike) return true;
      const v = vbar();
      return !!v && v.text === bar0;
    };
    const barEl = () => {
      const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      let n,
        found = null;
      while ((n = w.nextNode()))
        if (/^\s*Replying to /.test(n.nodeValue) && !n.parentElement.closest('[role="log"]') && shown(n.parentElement))
          found = n.parentElement;
      return found;
    };
    /* Cancel the reply bar this post opened: its own cancel button (a label about the reply), else Escape in the box. */
    const closeBar = async () => {
      const b = barEl();
      if (!b) return true;
      for (
        let x = b, up = 0;
        x && up < 4 && x !== document.body && !x.closest('[role="log"]');
        x = x.parentElement, up++
      ) {
        const c = Array.from(x.querySelectorAll('[aria-label]')).find(e =>
          /^(cancel|close|remove|stop)\b.*\brepl/i.test(e.getAttribute('aria-label')),
        );
        if (c) {
          c.click();
          break;
        }
      }
      await sleep(250);
      if (barEl() && box()) {
        press(box(), { key: 'Escape', code: 'Escape', keyCode: 27 });
        await sleep(250);
      }
      return !barEl();
    };
    /* F36: the photo previews in the box, each with its "Remove attachment" button */
    const previews = () =>
      Array.from(document.querySelectorAll('[aria-label="Remove attachment"]')).filter(e => e.getClientRects().length);
    const nPhotos = a.photos || 0;
    const unattach = async () => {
      for (let k = 0; k < 12 && previews().length; k++) {
        previews()[0].click();
        await sleep(200);
      }
      return !previews().length;
    };
    const refuse = async o =>
      out(Object.assign(nPhotos ? { unattached: await unattach() } : {}, { barClosed: await closeBar() }, o));
    const ids = () =>
      Array.from(document.querySelectorAll('[role="log"] [data-message-id]')).map(e =>
        e.getAttribute('data-message-id'),
      );
    if (!box())
      return out({ err: 'no-box', stage: 'check', detail: 'no message box ([role="textbox"][contenteditable])' });
    if (N(box().innerText) || previews().length)
      return out({
        err: 'box-not-empty',
        stage: 'check',
        detail: "the message box already holds text (the user's draft), left as it is",
      });
    mark('jump');
    window.__mcJumpRes = null;
    history.replaceState(null, '', location.pathname + location.search + '#mcjump=' + encodeURIComponent(a.mid));
    jump();
    let j = null;
    for (let k = 0; k < 1000; k++) {
      await sleep(250);
      j = window.__mcJumpRes;
      if (j && j.mid === a.mid && j.state !== 'running') break;
    }
    if (!j || j.state !== 'ready')
      return refuse({ err: 'jump-failed', stage: 'jump', detail: (j && j.tip) || 'the jump did not finish' });
    await sleep(300);
    if (!barOk()) {
      const shownBar =
        photoLike && vbar() ? ' (the bar reads: ' + vbar().text.replace(/\n/g, ' / ').slice(0, 80) + ')' : '';
      return refuse({
        err: 'wrong-reply-target',
        stage: 'check',
        via: j.via,
        detail: 'the "Replying to ' + who + '" bar is missing or shows another message' + shownBar,
      });
    }
    bar0 = (vbar() || {}).text || null;
    if (!box() || N(box().innerText))
      return refuse({ err: 'box-not-empty', stage: 'check', detail: 'the message box already holds text' });
    if (nPhotos) {
      mark('attach');
      let n = 0;
      for (let k = 0, lim = Math.ceil((a.attachMs || 180000) / 250); k < lim && (n = previews().length) < nPhotos; k++)
        await sleep(250);
      await sleep(600);
      n = previews().length;
      if (n !== nPhotos)
        return refuse({
          err: 'photos-not-attached',
          stage: 'attach',
          detail: n + ' of ' + nPhotos + ' photos showed in the box; nothing was sent',
        });
      if (!barOk() || !barSame())
        return refuse({
          err: 'wrong-reply-target',
          stage: 'attach',
          detail: 'the reply bar moved to another message while the photos were attached; nothing was sent',
        });
    }
    /* From here on, anything new from you in the chat means some of the reply went out. */
    const before = new Set(ids());
    const mine = () =>
      Array.from(document.querySelectorAll('[role="log"] [data-message-id]')).filter(e => {
        if (before.has(e.getAttribute('data-message-id'))) return false;
        return nameOf(e.getAttribute('aria-label')) === 'You' || /^You replied to /.test(e.innerText || '');
      });
    /* a sent mention may show without its "@" */
    const bare = s => (tags.length ? s.replace(/@/g, '') : s);
    const match = () => {
      const want = lines(a.text).map(bare);
      return mine()
        .reverse()
        .find(e => {
          const body = bare(N((e.innerText || '') + ' ' + (e.getAttribute('aria-label') || '')));
          return want.every(x => body.includes(x));
        });
    };
    const maybeSent = (stage, entered, detail) =>
      out({ err: 'unconfirmed', stage, entered, partial: true, detail: detail + ': leave the row sending' });
    /* Before reporting "nothing sent", wait a moment and make sure nothing new from you appeared. */
    const quiet = async () => {
      await sleep(1200);
      return !mine().length;
    };
    /* After a missed mention, Messenger's list may still be open, and Enter or shift+Enter would pick a name from it */
    const listOpen = async stage => {
      if (!tags.length || !options().length) return null;
      if (!(await quiet())) return maybeSent(stage, entered, 'a message from you appeared while typing');
      if (box()) await clear(box());
      return refuse({
        err: 'mention-list-open',
        stage,
        entered,
        cleared: !box() || !N(box().innerText),
        detail: "Messenger's mention list was still open, so Enter would have picked a name; nothing was sent",
      });
    };
    box().focus();
    await sleep(120);
    const parts = a.text.replace(/\r\n?/g, '\n').split('\n');
    let entered = false,
      typed = '';
    for (let p = 0; p < parts.length; p++) {
      if (p) {
        const lo = await listOpen('typing');
        if (lo) return lo;
        mark('typing');
        entered = true;
        key(box(), true);
        await sleep(150);
        /* If Messenger took this shift+Enter as Enter, it sent what was typed: the box lost the text, or a new message
           from you shows up. Stop typing; part of the reply may be out. */
        if (mine().length || !box() || !same(box().innerText, typed))
          return maybeSent('typing', true, 'a scripted shift+Enter may have sent the first line(s)');
      }
      if (parts[p]) await typeLine(parts[p]);
      typed += (p ? '\n' : '') + parts[p];
      await sleep(40);
    }
    await sleep(200);
    if (!box() || !same(box().innerText, a.text)) {
      const now = box() ? box().innerText : '';
      if (!(await quiet())) return maybeSent('type', entered, 'a message from you appeared while typing');
      const flat = s => String(s || '').replace(/\s+/g, '');
      const err = flat(now) === flat(a.text) ? 'linebreak-not-accepted' : 'type-mismatch';
      if (box()) await clear(box());
      return refuse({
        err,
        stage: 'type',
        entered,
        cleared: !box() || !N(box().innerText),
        detail: 'the box did not hold the reply as queued; nothing was sent',
      });
    }
    /* Just before Enter: the bar must still point at this message (a Reply link followed meanwhile moves it). */
    if (!barOk() || !barSame()) {
      if (!(await quiet())) return maybeSent('type', entered, 'a message from you appeared while typing');
      if (box()) await clear(box());
      return refuse({
        err: 'wrong-reply-target',
        stage: 'enter',
        entered,
        cleared: !box() || !N(box().innerText),
        detail: 'the reply bar moved to another message while typing; nothing was sent',
      });
    }
    const lo = await listOpen('enter');
    if (lo) return lo;
    if (previews().length !== nPhotos) {
      if (box()) await clear(box());
      return refuse({
        err: 'photos-not-attached',
        stage: 'enter',
        entered,
        cleared: !box() || !N(box().innerText),
        detail: 'the box held ' + previews().length + ' of ' + nPhotos + ' photos just before Enter; nothing was sent',
      });
    }
    mark('enter');
    key(box(), false);
    for (let w = 0; w < 60; w++) {
      await sleep(250);
      const el = match();
      if (el && (!box() || !N(box().innerText)))
        return {
          sent: true,
          mid: el.getAttribute('data-message-id'),
          at: new Date().toISOString(),
          entered: true,
          via: j.via,
          ms: Date.now() - t0,
        };
    }
    const el = match();
    if (el)
      return {
        sent: true,
        mid: el.getAttribute('data-message-id'),
        at: new Date().toISOString(),
        entered: true,
        via: j.via,
        boxLeft: true,
        ms: Date.now() - t0,
      };
    if (box() && same(box().innerText, a.text) && !mine().length)
      return out({
        err: 'enter-not-accepted',
        stage: 'enter',
        entered: true,
        held: true,
        detail:
          'the box still holds the whole reply with Reply open, and no new message from you appeared: Enter was not accepted',
      });
    return out({
      err: 'unconfirmed',
      stage: 'confirm',
      entered: true,
      detail: 'the reply may have been sent but did not show up within 15 s: leave the row sending',
    });
  }
  async function probe(anchor) {
    var sleep = function (ms) {
      return new Promise(function (r) {
        setTimeout(r, ms);
      });
    };
    for (var w = 0; w < 60; w++) {
      var l = document.querySelector('[role="log"]');
      if (l && l.getBoundingClientRect().width >= 300) break;
      await sleep(250);
    }
    await sleep(2500);
    var ids = [].map.call(document.querySelectorAll('[role="log"] [data-message-id]'), function (e) {
      return e.getAttribute('data-message-id');
    });
    var k = ids.indexOf(anchor);
    return { vis: document.visibilityState, n: ids.length, found: k >= 0, after: k >= 0 ? ids.length - k - 1 : null };
  }
  /* Which chat the tab shows (F1): the thread id in Messenger's address (null on a page without one). A scan's state
     must be for the same thread after its reload; a reload that only changes the path (/t/<id> to /e2ee/t/<id>) or the
     query is the same chat. One Messenger tab moves between a page's chats. */
  const threadId = () => (location.pathname.match(/\/t\/(\d+)/) || [])[1] || null;
  /* Full refresh pipeline: scan, reload, verify after the reload, then capture. State rides in sessionStorage across the reload. */
  /* the scan's options from a command's args: me (the user's names) and rxw, rxwMs (B67: who reacted) since 4.0;
     rxBack, rxIds, rxSum and the caps rxMax, rxMs, rxIdMax, rxIdMs (B69: reactions read again on stored messages) since 4.1;
     rxHave (the stored reactions of the rxIds messages) and rxFrom (B95) since 5.4;
     names (B105: the chat's stored shown names that contain ": ") and the digest's form rxv 2 (B106) since 5.5;
     old, repMax, repMs (#146: a backfill's stored messages, the photo-reply clicks' caps) since 4.8 */
  const scanOpt = a => ({
    base: a.base,
    stallMs: a.stallMs,
    topMs: a.topMs,
    old: a.old,
    repMax: a.repMax,
    repMs: a.repMs,
    me: Array.isArray(a.me) ? a.me : [],
    rxw: a.rxw,
    rxwMs: a.rxwMs,
    rxBack: a.rxBack,
    rxIds: a.rxIds,
    rxSum: a.rxSum,
    rxHave: a.rxHave,
    rxFrom: a.rxFrom,
    rxMax: a.rxMax,
    rxMs: a.rxMs,
    rxIdMax: a.rxIdMax,
    rxIdMs: a.rxIdMs,
    names: Array.isArray(a.names) ? a.names.filter(x => typeof x === 'string' && x).slice(0, 50) : [],
  });
  async function full(a) {
    sessionStorage.removeItem('mc_result');
    const r = await mcScan(a.stops, a.first, scanOpt(a));
    /* B69: nothing new, but the reactions read again differ from the last ones the page stored (rxSum): capture them
       now. There are no new messages to verify, so no reload. */
    if (!r.err && !r.win && r.rx && r.rx.n && !r.rx.same) {
      const o = {
        stage: 'captured',
        rxOnly: true,
        run: a.run || null,
        thread: threadId(),
        scan: r,
        warn: r.warn || [],
      };
      try {
        o.capture = await mcCapture(a.base, { run: a.run, names: scanOpt(a).names, partMax: a.partMax });
      } catch (e) {
        o.err = String(e);
      }
      o.ms = r.ms;
      sessionStorage.setItem('mc_result', JSON.stringify(o));
      return o;
    }
    if (r.err || !r.win) {
      const o = Object.assign({ stage: 'scan', run: a.run || null, thread: threadId() }, r);
      sessionStorage.setItem('mc_result', JSON.stringify(o));
      return o;
    }
    sessionStorage.setItem(
      'mc_pipe',
      JSON.stringify({
        base: a.base,
        run: a.run || null,
        scan: r,
        stallMs: a.stallMs,
        topMs: a.topMs,
        skip: a.skip || null,
        names: scanOpt(a).names,
        partMax: a.partMax || null,
        t0: Date.now(),
        thread: threadId(),
      }),
    );
    setTimeout(function () {
      location.reload();
    }, 300);
    return { stage: 'reloading', scan: r };
  }
  async function resumePipe() {
    const p = JSON.parse(sessionStorage.getItem('mc_pipe') || 'null');
    if (!p) return;
    sessionStorage.removeItem('mc_pipe');
    let out = {
      stage: 'verify',
      run: p.run || null,
      thread: threadId(),
      scan: p.scan,
      warn: ((p.scan && p.scan.warn) || []).slice(),
    };
    /* the tab was moved to another chat before the reload: this scan's state isn't for the chat it shows now */
    if (p.thread && threadId() !== p.thread) {
      out.stage = 'wrong-thread';
      out.err = 'wrong-thread';
      out.ms = Date.now() - p.t0;
      sessionStorage.removeItem('__mcsave');
      sessionStorage.setItem('mc_result', JSON.stringify(out));
      return;
    }
    try {
      await new Promise(function (r) {
        setTimeout(r, 5000);
      });
      const v = await mcVerify({ stallMs: p.stallMs, topMs: p.topMs });
      out.verify = v;
      if (v.ok) {
        out.stage = 'captured';
        out.capture = await mcCapture(p.base, { skip: p.skip, run: p.run, names: p.names || [], partMax: p.partMax });
        /* B112 (5.6): the capture looked again at the photos the scan saw unloaded, so the scan's warning gives way to
           the capture's own: the photos it still couldn't get, each with why */
        out.warn = out.warn.filter(w => !/^\d+ photo link\(s\) with no Facebook image/.test(w));
        if (window.__capWarn) out.warn.push(window.__capWarn);
      } else out.stage = 'verify-failed';
    } catch (e) {
      out.err = String(e);
    }
    out.ms = Date.now() - p.t0;
    sessionStorage.setItem('mc_result', JSON.stringify(out));
  }
  /* react{mid,emoji,search,approved} (F37): adds one reaction the user approved (Claude passes approved:true only for an
     outbox row the user said yes to, or one that auto-posting covers). It finds the message (a jump without Reply), opens
     its "React with an emoji" menu and picks the emoji there, else under "Show more emojis" (in its grid, else by typing
     search, an English word for the emoji, into its search box). If your own reaction is already that emoji it clicks
     nothing, since picking it again would remove it. Then it waits up to 6 s for the message's reactions label to show it.
     Returns {done:true, mid, at, via, replaced, already} or {done:false, err, detail}. err "unconfirmed": it clicked the
     emoji, but neither the message's reactions nor its who-reacted list showed it, so it may be there. err "not-added"
     (B79): it clicked, and the who-reacted list, holding every reaction, has no such reaction of yours: nothing was
     added. Every other err means nothing was clicked.
     remove:true (F38) takes your reaction away instead: if the menu's checked reaction is that emoji it clicks it again
     (how Messenger removes one) and waits for the message's reactions to drop it; if your reaction isn't that emoji it
     clicks nothing ({done:true, already:true}); an emoji that isn't in the menu can't be removed here (err not-in-menu).
     An "unconfirmed" removal may still be there. */
  async function mcReact(a) {
    a = a || {};
    const t0 = Date.now();
    const out = o => Object.assign({ done: false, ms: Date.now() - t0 }, o);
    if (a.approved !== true)
      return out({ err: 'not-approved', detail: 'react needs approved:true, only for a reaction the user approved' });
    if (
      ![a.mid, a.emoji].every(x => typeof x === 'string' && x.trim()) ||
      (a.search != null && typeof a.search !== 'string') ||
      (a.remove != null && typeof a.remove !== 'boolean')
    )
      return out({
        err: 'bad-args',
        detail: 'react needs mid and emoji (strings), search (a string) and remove (true or false) if given',
      });
    const b = busy();
    if (b) return out(b);
    window.__mcPosting = a.mid;
    try {
      return await reactOne(a, out, t0);
    } finally {
      window.__mcPosting = null;
    }
  }
  async function reactOne(a, out, t0) {
    const bare = s =>
      String(s || '')
        .replace(/\uFE0F/g, '')
        .trim();
    const want = bare(a.emoji);
    const isIt = im => !!im && bare(im.alt) === want;
    const esc = el => {
      const o = { key: 'Escape', code: 'Escape', keyCode: 27, bubbles: true };
      if (el) el.dispatchEvent(new KeyboardEvent('keydown', o));
      document.dispatchEvent(new KeyboardEvent('keydown', o));
    };
    window.__mcJumpRes = null;
    history.replaceState(
      null,
      '',
      location.pathname + location.search + '#mcjump=' + encodeURIComponent(a.mid) + '&noreply',
    );
    jump();
    let j = null;
    for (let k = 0; k < 1000; k++) {
      await sleep(250);
      j = window.__mcJumpRes;
      if (j && j.mid === a.mid && j.state !== 'running') break;
    }
    if (!j || j.state !== 'found')
      return out({ err: 'jump-failed', detail: (j && j.tip) || 'the jump did not finish' });
    const msg = () => document.querySelector('[role="log"] [data-message-id="' + CSS.escape(a.mid) + '"]');
    /* the message's own block: wrappers around it that hold no other message (its toolbar and reactions sit there) */
    const ownOf = e => {
      let o = e;
      for (let up = 0; up < 4 && o.parentElement; up++) {
        if (o.parentElement.querySelectorAll('[data-message-id]').length > 1) break;
        o = o.parentElement;
      }
      return o;
    };
    const label = () => {
      const e = msg();
      const p =
        e &&
        Array.from(ownOf(e).querySelectorAll('[aria-label]')).find(x =>
          / reactions? with /.test(' ' + x.getAttribute('aria-label')),
        );
      return p ? p.getAttribute('aria-label') : '';
    };
    const count = l => +((l.match(/^(\d+) reactions? with/) || [])[1] || 0);
    const shows = l => bare(l).indexOf(want) >= 0;
    const e = msg();
    if (!e) return out({ err: 'jump-failed', detail: 'the message is not on screen after the jump' });
    ['pointerover', 'pointerenter', 'mouseover', 'mouseenter', 'mousemove'].forEach(t =>
      e.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true, ...VIEW })),
    );
    let rb = null;
    for (let k = 0; k < 10 && !rb; k++) {
      await sleep(150);
      rb = ownOf(e).querySelector('[aria-label="React with an emoji"]');
    }
    if (!rb) return out({ err: 'no-react-button', detail: 'the message has no "React with an emoji" button' });
    /* Only the menu this click opens counts: a menu left open elsewhere is never used. */
    const before = Array.from(document.querySelectorAll('[role="menu"]'));
    rb.click();
    let menu = null;
    for (let k = 0; k < 14 && !menu; k++) {
      await sleep(150);
      menu = Array.from(document.querySelectorAll('[role="menu"]')).find(x => before.indexOf(x) < 0) || null;
    }
    if (!menu) return out({ err: 'no-menu', detail: 'the reactions menu did not open' });
    const items = Array.from(menu.querySelectorAll('[role="menuitemradio"]'));
    const mineEl = items.find(x => x.getAttribute('aria-checked') === 'true');
    const mine = mineEl && mineEl.querySelector('img') ? mineEl.querySelector('img').alt : null;
    if (a.remove) {
      const l1 = label();
      /* Messenger marks your reaction only among the menu's own emoji: one picked under "Show more emojis" isn't marked
         there, so it can't be told apart or removed from this menu */
      if (!items.some(x => isIt(x.querySelector('img')))) {
        esc(menu);
        return out({
          err: 'not-in-menu',
          detail:
            a.emoji + " isn't in this message's reaction menu, so the helper can't remove it: remove it in Messenger",
        });
      }
      if (!mineEl || !isIt(mineEl.querySelector('img'))) {
        esc(menu);
        return {
          done: true,
          already: true,
          removed: false,
          mid: a.mid,
          at: new Date().toISOString(),
          via: 'menu',
          ms: Date.now() - t0,
        };
      }
      mineEl.click();
      for (let k = 0; k < 24; k++) {
        await sleep(250);
        const l = label();
        if (count(l) < count(l1) || (shows(l1) && !shows(l)))
          return {
            done: true,
            removed: true,
            mid: a.mid,
            at: new Date().toISOString(),
            via: 'menu',
            ms: Date.now() - t0,
          };
      }
      return out({
        err: 'unconfirmed',
        via: 'menu',
        detail: 'clicked your ' + a.emoji + ' to remove it, but the message still shows it after 6 s: check Messenger',
      });
    }
    if (mineEl && isIt(mineEl.querySelector('img'))) {
      esc(menu);
      return { done: true, already: true, mid: a.mid, at: new Date().toISOString(), via: 'menu', ms: Date.now() - t0 };
    }
    const l0 = label();
    let target = items.find(x => isIt(x.querySelector('img'))) || null,
      via = 'menu';
    if (!target) {
      const more = Array.from(menu.querySelectorAll('[aria-label]')).find(x =>
        /more emoji/i.test(x.getAttribute('aria-label')),
      );
      if (!more) {
        esc(menu);
        return out({ err: 'emoji-not-found', detail: 'not in the reactions menu, which has no "Show more emojis"' });
      }
      more.click();
      let inp = null;
      for (let k = 0; k < 14 && !inp; k++) {
        await sleep(150);
        inp = document.querySelector('input[aria-label="Search emoji"]');
      }
      const dg = inp && (inp.closest('[role="dialog"]') || inp.parentElement);
      if (!dg) {
        esc(menu);
        return out({ err: 'emoji-not-found', detail: '"Show more emojis" did not open the emoji picker' });
      }
      const pick = () => Array.from(dg.querySelectorAll('[role="gridcell"] img')).find(isIt) || null;
      let im = pick();
      via = 'picker';
      if (!im && a.search) {
        via = 'search';
        inp.focus();
        await sleep(120);
        document.execCommand('insertText', false, a.search);
        for (let k = 0; k < 10 && !(im = pick()); k++) await sleep(200);
      }
      if (!im) {
        esc(dg);
        return out({
          err: 'emoji-not-found',
          via,
          detail: a.search
            ? 'the emoji picker has no ' + a.emoji + ' for "' + a.search + '"'
            : 'not in the emoji picker: pass search',
        });
      }
      target = im.closest('[role="button"]') || im.closest('[role="gridcell"]');
    }
    if (via === 'menu') target.click();
    else {
      /* B79: the picker's emoji ignore a bare .click() (Nov 28: no reaction picked there ever landed), so it gets the
         pointer and mouse events a real click sends, at the emoji's middle */
      const r = target.getBoundingClientRect();
      const at = {
        bubbles: true,
        cancelable: true,
        button: 0,
        clientX: r.left + r.width / 2,
        clientY: r.top + r.height / 2,
        ...VIEW,
      };
      target.dispatchEvent(new PointerEvent('pointerdown', at));
      target.dispatchEvent(new MouseEvent('mousedown', at));
      target.dispatchEvent(new PointerEvent('pointerup', at));
      target.dispatchEvent(new MouseEvent('mouseup', at));
      target.dispatchEvent(new MouseEvent('click', at));
    }
    for (let k = 0; k < 24; k++) {
      await sleep(250);
      const l = label();
      if (shows(l) && (!shows(l0) || count(l) > count(l0) || (mine && l !== l0)))
        return { done: true, mid: a.mid, at: new Date().toISOString(), via, replaced: mine, ms: Date.now() - t0 };
    }
    /* B79: the count didn't show it, so ask the message's who-reacted list, where your row says "Click to remove". Only
       a list holding every reaction can say it isn't there; otherwise it stays unconfirmed. */
    const l1 = label();
    const e1 = msg();
    const pill = e1 && ownOf(e1).querySelector('[aria-label*="see who reacted"]');
    let rows = [];
    if (pill && !(rxDialog() && !(await rxEsc()))) {
      pill.click();
      let d = null;
      for (let k = 0; k < 20 && !d; k++) {
        await sleep(150);
        d = rxDialog();
      }
      for (let k = 0; d && k < 10 && !rows.length; k++) {
        await sleep(200);
        rows = rxRows(rxDialog() || d);
      }
      if (d) await rxEsc();
    }
    const you = rows.find(r => r[0] === 'You');
    if (you && bare(you[1]) === want)
      return { done: true, mid: a.mid, at: new Date().toISOString(), via, replaced: mine, ms: Date.now() - t0 };
    if ((!pill && !l1) || (rows.length && rows.length >= count(l1)))
      return out({
        err: 'not-added',
        via,
        detail: 'clicked ' + a.emoji + " but it is not among the message's reactions: nothing was added",
      });
    return out({
      err: 'unconfirmed',
      via,
      detail: 'clicked ' + a.emoji + ' but the message did not show it within 6 s: it may be there, check Messenger',
    });
  }
  /* ---------- F25: Facebook groups (read only) ----------
     Built from the Nov 25 survey of a real group page. Never click inside a post: polls vote on a click, and like,
     react and comment buttons sit next to everything. The only actions here: scrolling, pointer events on a post's
     time link (they fill in its address), "View N replies", and a post's own comment-sort menu (the viewer's view
     only). Claude opens each page (the feed with ?sorting_setting=…, a post at /groups/G/posts/P/, /notifications/);
     a navigation ends a running command, so each command reads only the page it's started on. */
  const qp = (href, k) => {
    try {
      return new URL(href, location.origin).searchParams.get(k);
    } catch (e) {
      return null;
    }
  };
  const groupOf = () => (location.pathname.match(/\/groups\/([^/?#]+)/) || [])[1] || null;
  /* a post card's id without any pointer: a comment preview's comment_id link, a photo's set=pcb.P, or the time link
     once it holds /posts/P/ */
  function cardPid(card) {
    for (const a of card.querySelectorAll('a[href*="/posts/"], a[href*="set=pcb."]')) {
      const h = a.getAttribute('href') || '';
      const m = h.match(/\/posts\/(\d+)/) || h.match(/[?&]set=pcb\.(\d+)/);
      if (m) return m[1];
    }
    return null;
  }
  /* the card's own time link, before the post's text: one holding span[aria-labelledby] (its readable time), or, on
     cards further down the feed (live check, Nov 25), a bare placeholder link (href "?__cft__…") that gets that span,
     and its address, only once a pointer is over it */
  function cardTime(card, own = () => true) {
    const msg = Array.from(card.querySelectorAll('[data-ad-rendering-role="story_message"]')).find(own);
    const before = x => own(x) && (!msg || !(msg.compareDocumentPosition(x) & Node.DOCUMENT_POSITION_FOLLOWING));
    for (const s of card.querySelectorAll('a span[aria-labelledby]')) {
      if (!before(s)) continue;
      const l = document.getElementById(s.getAttribute('aria-labelledby'));
      return { a: s.closest('a'), age: l ? N(l.textContent) : '' };
    }
    const a = Array.from(card.querySelectorAll('a[href^="?__cft__"]')).find(before);
    return { a: a || null, age: '' };
  }
  const point = a => {
    ['pointerover', 'pointerenter', 'mouseover', 'mouseenter', 'mousemove'].forEach(ty =>
      a.dispatchEvent(new MouseEvent(ty, { bubbles: true, ...VIEW })),
    );
    a.focus({ preventScroll: true });
  };
  async function readCard(card) {
    const live = card.querySelector('[data-virtualized="false"]');
    const cb = card.querySelector('[data-ad-rendering-role="comment_button"]');
    if (!live || !cb) return null;
    let t = cardTime(card);
    let pid = cardPid(card);
    if ((!pid || !t.age) && t.a) {
      point(t.a);
      for (let k = 0; k < 10 && (!(pid = pid || cardPid(card)) || !(t = cardTime(card)).age); k++) await sleep(150);
      t.a && t.a.blur();
    }
    if (!pid) return { err: 'no-id' };
    /* the count is on the "Comment on <name>'s post, N comments" button (no ", N comments" when there are none); the
       comment_button marker itself has no label (live check, Nov 25) */
    const cl = card.querySelector('[aria-label^="Comment on"]');
    const lbl = (cl && cl.getAttribute('aria-label')) || cb.getAttribute('aria-label') || '';
    const f = postFields(card, t.age, lbl, () => true);
    if (f.count == null) f.count = 0;
    return Object.assign({ pid }, f);
  }
  /* a post's own author, text, photos and comment count: readCard on a feed card, mcGroupPost on an open post. own(x)
     leaves out what isn't the post's (an open post's comments). count is null when lbl isn't a "Comment on" label. */
  function postFields(root, age, lbl, own) {
    const all = sel => Array.from(root.querySelectorAll(sel)).filter(own);
    const au = all('[data-ad-rendering-role="profile_name"] a[href*="/user/"]').find(x => N(x.textContent));
    const msg = all('[data-ad-rendering-role="story_message"]')[0];
    const cm = lbl.match(/,\s*([\d,]+)\s+comments?$/);
    return {
      who: au ? N(au.textContent) : '',
      uid: au ? ((au.getAttribute('href') || '').match(/\/user\/(\d+)/) || [])[1] || null : null,
      age,
      text: msg ? N(msg.innerText) : '',
      more: !!(msg && Array.from(msg.querySelectorAll('[role="button"]')).some(b => /^See more$/.test(N(b.innerText)))),
      photos: all('a[href*="/photo/?fbid="]').map(a => qp(a.getAttribute('href'), 'fbid')),
      count: cm ? +cm[1].replace(/,/g, '') : /^Comment on/.test(lbl) ? 0 : null,
    };
  }
  /* A group run's buffer (`run`: Claude's run id): each command merges its full result into localStorage on
     facebook.com (kept across the page loads between commands) and answers Claude only with a summary, so posts and
     comments reach the page through groupCapture's COPY CAPTURE, never through Claude's tokens. */
  const gKey = run => 'mc_g_' + String(run).slice(0, 64);
  const gSha = async t =>
    Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(t))))
      .map(x => x.toString(16).padStart(2, '0'))
      .join('');
  /* B72 (#103): the buffer lives in Tampermonkey's own storage when the helper has it (installed 4.2+): something on
     facebook.com wiped the localStorage key between a group read's commands (61 posts gone after one groupPost), and
     a page's scripts can't touch userscript storage. An injected copy (no GM storage) keeps using localStorage. */
  const GMS = typeof GM_getValue === 'function' && typeof GM_setValue === 'function';
  const gGet = k => (GMS ? GM_getValue(k, null) : localStorage.getItem(k));
  const gSet = (k, v) => (GMS ? GM_setValue(k, v) : localStorage.setItem(k, v));
  const gDel = k => (GMS && typeof GM_deleteValue === 'function' ? GM_deleteValue(k) : localStorage.removeItem(k));
  const gBuf = run => {
    try {
      return JSON.parse(gGet(gKey(run)) || 'null') || { posts: {}, comments: {}, notifs: [] };
    } catch (e) {
      return { posts: {}, comments: {}, notifs: [] };
    }
  };
  const gSave = (run, b) => gSet(gKey(run), JSON.stringify(b));
  /* what the buffer holds now, in every command's answer, so a buffer that shrank shows at once */
  const gCount = b => ({
    store: GMS ? 'gm' : 'local',
    posts: Object.keys(b.posts || {}).length,
    comments: Object.values(b.comments || {}).reduce((n, c) => n + (c || []).length, 0),
    notifs: (b.notifs || []).length,
  });
  /* a post's age in hours from Facebook's English time label ("17 hours ago", "about an hour ago", "3 days ago",
     "Yesterday at 4:05 PM", "November 3 at 4:05 PM", "March 2, 2025"); null when it can't be read */
  function ageHours(t) {
    t = N(t).toLowerCase();
    if (!t) return null;
    let m;
    if (/^(just now|a few seconds ago)/.test(t)) return 0;
    if ((m = t.match(/^(about )?(an|a|\d+) (minute|hour|day|week|month|year)s? ago/))) {
      const n = /^\d/.test(m[2]) ? +m[2] : 1;
      return n * { minute: 1 / 60, hour: 1, day: 24, week: 168, month: 720, year: 8760 }[m[3]];
    }
    if (/^yesterday/.test(t)) return 24;
    const d = Date.parse(t.replace(/ at /, ' ') + (/\d{4}/.test(t) ? '' : ' ' + new Date().getFullYear()));
    return isNaN(d) ? null : Math.max(0, (Date.now() - d) / 3600000);
  }
  /* groupFeed{known, cap, extra, steps}: on a group's feed, scrolls the window and reads each post card while it's on
     screen (cards are emptied about two screens away). known: {postId: comment count when last read}. Sorted by New
     posts it stops at the first known post; by Recent activity, `extra` cards (2) after the first known post whose count
     hasn't changed (the order is approximate). It also stops after `cap` changed posts (new, or a count that rose; 50)
     or at the end of the feed. Returns {group, sort, posts:[{pid, who, uid, age, text, more, photos, count, known}],
     changed:[pid], stop: "known" | "cap" | "end" | "steps" | "age"}. maxDays (a first read): stops at the first post
     older than that many days (its time label), which isn't kept. through (a first read catching up): known posts
     don't stop it, and only new ones count toward the cap. */
  async function mcGroupFeed(a) {
    a = a || {};
    const t0 = Date.now();
    const feed = document.querySelector('[role="feed"]');
    if (!feed) return { err: 'no-feed', detail: 'no [role="feed"] on this page: open the group (signed in) first' };
    const known = a.known && typeof a.known === 'object' ? a.known : {};
    const cap = a.cap || 50;
    const extra = a.extra == null ? 2 : a.extra;
    const st = N((feed.firstElementChild && feed.firstElementChild.innerText) || '');
    const sort = /Recent activity/i.test(st) ? 'activity' : /New posts/i.test(st) ? 'new' : 'unknown';
    const posts = [],
      seen = new Set(),
      changed = [];
    let after = -1,
      stop = null,
      idle = 0;
    /* each run reads from the top; cards it has read carry its run mark */
    const run = 'r' + t0;
    scrollTo(0, 0);
    await sleep(400);
    for (let step = 0; step < (a.steps || 400) && !stop; step++) {
      for (const card of Array.from(feed.children).slice(1)) {
        if (stop) break;
        if (card.dataset.mcRead === run) continue;
        const r = await readCard(card);
        if (!r) continue;
        card.dataset.mcRead = run;
        if (r.err || seen.has(r.pid)) continue;
        seen.add(r.pid);
        const h = a.maxDays ? ageHours(r.age) : null;
        if (h != null && h > a.maxDays * 24) {
          stop = 'age';
          break;
        }
        const k = Object.prototype.hasOwnProperty.call(known, r.pid);
        r.known = k;
        posts.push(r);
        if (!k || r.count > known[r.pid]) changed.push(r.pid);
        if (sort === 'new') {
          if (k && !a.through) stop = 'known';
        } else if (k && r.count <= known[r.pid] && after < 0) after = 0;
        else if (after >= 0 && ++after >= extra) stop = 'known';
        if (!stop && changed.length >= cap) stop = 'cap';
      }
      if (stop) break;
      const y = scrollY;
      scrollBy(0, Math.round(innerHeight * 0.7));
      await sleep(450);
      if (scrollY === y) {
        if (++idle >= 6) stop = 'end';
      } else idle = 0;
    }
    const res = { group: groupOf(), sort, posts, changed, stop: stop || 'steps', ms: Date.now() - t0 };
    if (!a.run) return res;
    const b = gBuf(a.run);
    posts.forEach(x => (b.posts[x.pid] = Object.assign(b.posts[x.pid] || {}, x)));
    gSave(a.run, b);
    return Object.assign({}, res, {
      buf: gCount(b),
      posts: undefined,
      read: posts.length,
      counts: Object.fromEntries(posts.filter(x => changed.includes(x.pid)).map(x => [x.pid, x.count])),
    });
  }
  /* groupPost{newest, want, maxComments}: on an open post (/groups/G/posts/P/, a dialog), reads its comments. newest
     (true): set the post's comment sort to Newest first (it resets on every post). Scrolls the dialog's list until no
     more load, opens every "View N replies", then reads each comment: {cid, rid (a reply's own id), parent (the comment
     or reply it answers), who, uid, text, age}. 5.3 (B96, #184): it always reads to the end (up to maxComments, 400,
     and 80 scrolls): stopping at the first stored comment (`known`, now ignored) missed new replies under older
     comments. want: comment and reply ids (a notification's): while any isn't read, it scrolls on with more patience
     (two more rounds) and answers missing: [the ids still not read]. post (4.3): the post itself as a feed card gives
     it, {pid, who, uid, age, text, more, photos, count?}, or null; with run, the buffer keeps it unless this run's feed
     read the card, and the answer says body: true or false. */
  /* An open post's dialog (groupPost, groupComment). It shows before its comments load (live check, Nov 25): wait up
     to 15 s for a comment or the sort button too. */
  async function postDialog() {
    const dlg = () =>
      Array.from(document.querySelectorAll('[role="dialog"][aria-labelledby]')).find(d => d.getClientRects().length);
    const ready = x =>
      x.querySelector('[role="article"][aria-label^="Comment by"]') ||
      Array.from(x.querySelectorAll('[role="button"][aria-haspopup="menu"]')).some(b =>
        /^Most relevant/.test(N(b.innerText)),
      );
    let d = null;
    for (let k = 0; k < 60 && !((d = dlg()) && ready(d)); k++) await sleep(250);
    return d;
  }
  /* a comment's ids and age from its time link (comment_id, and reply_comment_id on a reply) */
  const cIds = ar => {
    const l = ar.querySelector('a[href*="comment_id"]');
    const h = l ? l.getAttribute('href') : '';
    return { cid: qp(h, 'comment_id'), rid: qp(h, 'reply_comment_id'), age: l ? N(l.textContent) : '' };
  };
  /* the post's comment sort set to Newest first (it resets on every post; it changes only the viewer's view) */
  async function sortNewest(d) {
    const sb = Array.from(d.querySelectorAll('[role="button"][aria-haspopup="menu"]')).find(b =>
      /^Most relevant/.test(N(b.innerText)),
    );
    if (!sb) return false;
    sb.click();
    let it = null;
    for (let k = 0; k < 12 && !it; k++) {
      await sleep(200);
      it = Array.from(document.querySelectorAll('[role="menu"] [role="menuitem"]')).find(x =>
        /^Newest/.test(N(x.innerText)),
      );
    }
    if (!it) {
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
      return false;
    }
    it.click();
    await sleep(800);
    return true;
  }
  /* the element that scrolls a dialog's comments */
  const dScroller = d => {
    const f = d.querySelector('[role="article"]');
    for (let x = f && f.parentElement; x && x !== d; x = x.parentElement)
      if (/(auto|scroll)/.test(getComputedStyle(x).overflowY) && x.scrollHeight > x.clientHeight) return x;
    return null;
  };
  async function mcGroupPost(a) {
    a = a || {};
    const t0 = Date.now();
    const d = await postDialog();
    if (!d) return { err: 'no-post', detail: 'no post dialog: open /groups/<g>/posts/<p>/ first' };
    const pid = (location.pathname.match(/\/posts\/(\d+)/) || [])[1] || null;
    /* B77 (#128): the post's own author, text, age, photos and count, above its comments, read like a feed card (no
       click: a pointer over its time link fills in the age). It fills a post stored only from its comments or a
       notification. Kept only when an author is found; the dialog's title ("<name>'s post") stands in when the
       profile_name marker isn't there. */
    const notCmt = x =>
      !x.closest('[role="article"][aria-label^="Comment by"], [role="article"][aria-label^="Reply by"]');
    let t = cardTime(d, notCmt);
    const ta = t.a;
    if (!t.age && ta) {
      point(ta);
      for (let k = 0; k < 10 && !(t = cardTime(d, notCmt)).age; k++) await sleep(150);
      ta.blur();
    }
    const cl = Array.from(d.querySelectorAll('[aria-label^="Comment on"]')).find(notCmt);
    const pf = postFields(d, t.age, (cl && cl.getAttribute('aria-label')) || '', notCmt);
    /* B82 (#142): a post opened by its address puts the group in profile_name, with the author's /user/ link outside it;
       its title reads "<name>'s Post" */
    const au =
      !pf.who &&
      Array.from(d.querySelectorAll('a[href*="/user/"]')).find(
        x => notCmt(x) && !x.closest('[data-ad-rendering-role="story_message"]') && N(x.textContent),
      );
    if (au) {
      pf.who = N(au.textContent);
      pf.uid = ((au.getAttribute('href') || '').match(/\/user\/(\d+)/) || [])[1] || null;
    }
    if (!pf.who) {
      const tl = document.getElementById(d.getAttribute('aria-labelledby'));
      pf.who = ((tl ? N(tl.textContent) : '').match(/^(.+)['’]s post$/i) || [])[1] || '';
    }
    if (pf.count == null) delete pf.count;
    const post = pid && pf.who ? Object.assign({ pid }, pf) : null;
    const want = Array.isArray(a.want) ? [...new Set(a.want.filter(Boolean).map(String))] : null;
    const sorted = a.newest !== false && (await sortNewest(d)) ? 'newest' : 'relevant';
    const arts = () => Array.from(d.querySelectorAll('[role="article"]'));
    const ids = cIds;
    const scroller = () => dScroller(d);
    const cap = a.maxComments || 400;
    /* the ids read: a top-level comment's cid, a reply's rid */
    const missing = () => {
      const got = new Set(
        arts()
          .map(ar => ids(ar))
          .map(i => i.rid || i.cid),
      );
      return (want || []).filter(x => !got.has(x));
    };
    let steps = 0;
    /* scrolls to the end: stops when `patience` scrolls in a row load nothing, at the cap, or after 80 scrolls in all */
    const toEnd = async patience => {
      for (let still = 0; still < patience && steps < 80 && arts().length < cap; steps++) {
        const n = arts().length;
        const sc = scroller();
        if (!sc) break;
        sc.scrollTop = sc.scrollHeight;
        await sleep(500);
        still = arts().length > n ? 0 : still + 1;
      }
    };
    let opened = 0;
    const openReplies = async () => {
      for (; opened < 60; opened++) {
        const v = Array.from(d.querySelectorAll('[role="button"]')).find(b =>
          /^View \d+ repl(y|ies)$/.test(N(b.innerText)),
        );
        if (!v) break;
        v.click();
        await sleep(500);
      }
    };
    await toEnd(3);
    await openReplies();
    /* an id it was sent for and hasn't read: nudge the list (up a screen, back down) and wait longer for more */
    for (let round = 0; round < 2 && missing().length && steps < 80 && arts().length < cap; round++) {
      const sc = scroller();
      if (sc) {
        sc.scrollTop = Math.max(0, sc.scrollHeight - 2 * sc.clientHeight);
        await sleep(300);
      }
      await toEnd(6);
      await openReplies();
    }
    /* a reply answers the nearest comment above it that sits further left (Facebook indents each reply level; the
       nesting of its boxes doesn't say it reliably: live check, Nov 25) */
    const all = arts();
    const lefts = all.map(ar => ar.getBoundingClientRect().left);
    const parentOf = j => {
      for (let k = j - 1; k >= 0; k--) if (lefts[k] < lefts[j] - 2) return ids(all[k]);
      return null;
    };
    const comments = all.map((ar, j) => {
      const i = ids(ar);
      /* the first /user/ link is the avatar (no text): the name is the first one with text */
      const au = Array.from(ar.querySelectorAll('a[href*="/user/"]')).find(x => N(x.textContent));
      const tx = ar.querySelector('div[dir="auto"]');
      const p = i.rid ? parentOf(j) : null;
      return {
        cid: i.cid,
        rid: i.rid,
        parent: p ? p.rid || p.cid : null,
        who: au ? N(au.textContent) : '',
        uid: au ? ((au.getAttribute('href') || '').match(/\/user\/(\d+)/) || [])[1] || null : null,
        text: tx ? N(tx.innerText) : '',
        age: i.age,
      };
    });
    const res = Object.assign(
      { group: groupOf(), pid, sorted, post, comments, ms: Date.now() - t0 },
      want ? { missing: missing() } : {},
    );
    if (!a.run || !pid) return res;
    const b = gBuf(a.run);
    b.comments[pid] = comments;
    /* a card this run's feed pass read wins */
    if (post && !(b.posts[pid] && b.posts[pid].who)) b.posts[pid] = Object.assign(b.posts[pid] || {}, post);
    gSave(a.run, b);
    return Object.assign({}, res, {
      post: undefined,
      body: !!post,
      comments: undefined,
      read: comments.length,
      buf: gCount(b),
    });
  }
  /* groupComment{group, pid, cid, rid, to, text, me, helperPost} (G3a, F25): posts one approved comment on a group's
     post, or with cid a reply to that comment (rid: the reply's own id, for a reply to a reply), only with helper
     posting on (helperPost:true, as for post). Claude opens the post first (/groups/<group>/posts/<pid>/). Before
     anything is typed the address must be that group (group: its id or name, or a list of both) and that post, else
     wrong-group or wrong-post. A reply: it finds the comment by its ids (sorted Newest, scrolling the dialog, opening
     "View N replies"), clicks its Reply, and checks that the box that opens names `to` (Facebook puts the person's name
     in it). A comment on the post: the post's own box ("Write a comment…" or "Comment as …"), which must be empty. It
     types as post does (Lexical: a moment after focus, execCommand insertText, shift+Enter between lines), checks the
     box holds the text, presses Enter, and waits up to 15 s for a new comment with that text (by one of `me`, the
     user's names, when given). Returns {sent:true, cid, rid, id (the new comment's own id: rid for a reply), who, at},
     or {sent:false, err, stage, entered, detail}: only "unconfirmed" means it may have gone out. */
  async function mcGroupComment(a, id) {
    a = a || {};
    const t0 = Date.now();
    const out = o => Object.assign({ sent: false, entered: false, ms: Date.now() - t0 }, o);
    const str = x => typeof x === 'string' && !!x.trim();
    if (a.helperPost !== true)
      return out({
        err: 'not-opted-in',
        stage: 'optin',
        detail: 'helper posting is off (meta/chat.helperPost): a group comment posts only with the helper',
      });
    const groups = []
      .concat(a.group || [])
      .map(x => (typeof x === 'number' ? String(x) : x))
      .filter(str);
    if (
      !groups.length ||
      !str(a.pid) ||
      !str(a.text) ||
      (a.cid != null && !(str(a.cid) && str(a.to))) ||
      (a.rid != null && !(str(a.rid) && a.cid != null)) ||
      (a.me != null && !Array.isArray(a.me))
    )
      return out({
        err: 'bad-args',
        stage: 'args',
        detail:
          'groupComment needs group, pid and text (strings); a reply also cid and to, and rid for a reply to a reply; me a list of names',
      });
    const b = busy();
    if (b) return out(Object.assign({ stage: 'args' }, b));
    window.__mcPosting = 'comment on ' + a.pid;
    try {
      return await commentOne(a, groups, out, t0, id);
    } finally {
      window.__mcPosting = null;
    }
  }
  async function commentOne(a, groups, out, t0, id) {
    const mark = stage => {
      if (id)
        sessionStorage.setItem(
          'mc_res_' + id,
          JSON.stringify({ running: true, stage, entered: stage === 'typing' || stage === 'enter', pid: a.pid }),
        );
    };
    /* the address, before anything is typed: this group and this post */
    const g = String(groupOf());
    if (!groups.includes(g))
      return out({
        err: 'wrong-group',
        stage: 'check',
        detail: 'the tab is on group ' + g + ', not ' + groups.join(' or ') + '; nothing was typed',
      });
    const pid = (location.pathname.match(/\/posts\/(\d+)/) || [])[1] || null;
    if (pid !== String(a.pid))
      return out({
        err: 'wrong-post',
        stage: 'check',
        detail: 'the tab is on post ' + pid + ', not ' + a.pid + '; nothing was typed',
      });
    mark('open');
    const d = await postDialog();
    if (!d) return out({ err: 'no-post', stage: 'check', detail: 'no post dialog on this page; nothing was typed' });
    const arts = () => Array.from(d.querySelectorAll('[role="article"]'));
    const boxes = () =>
      Array.from(d.querySelectorAll('[role="textbox"][contenteditable="true"]')).filter(x => x.getClientRects().length);
    const flat = s => String(s || '').replace(/\s+/g, '');
    let box = null;
    if (a.cid) {
      mark('find');
      const want = ar => {
        const i = cIds(ar);
        return i.cid === String(a.cid) && (i.rid || null) === (a.rid ? String(a.rid) : null);
      };
      await sortNewest(d);
      let ar = null;
      for (let still = 0, k = 0; k < 120 && still < 3 && !(ar = arts().find(want)); k++) {
        const v = Array.from(d.querySelectorAll('[role="button"]')).find(x =>
          /^View \d+ repl(y|ies)$/.test(N(x.innerText)),
        );
        if (v) {
          v.click();
          await sleep(500);
          continue;
        }
        const n = arts().length;
        const sc = dScroller(d);
        if (!sc) break;
        sc.scrollTop = sc.scrollHeight;
        await sleep(500);
        still = arts().length > n ? 0 : still + 1;
      }
      if (!ar)
        return out({
          err: 'comment-not-found',
          stage: 'find',
          detail: 'comment ' + a.cid + (a.rid ? ' / reply ' + a.rid : '') + ' is not on this post; nothing was typed',
        });
      const rb = Array.from(ar.querySelectorAll('[role="button"]')).find(x => /^Reply$/.test(N(x.innerText)));
      if (!rb)
        return out({ err: 'no-reply-button', stage: 'find', detail: 'the comment has no Reply; nothing was typed' });
      const had = new Set(boxes());
      rb.click();
      for (let k = 0; k < 20 && !box; k++) {
        await sleep(150);
        box = boxes().find(x => !had.has(x)) || null;
      }
      if (!box)
        return out({
          err: 'no-box',
          stage: 'reply',
          detail: 'no reply box opened under the comment; nothing was typed',
        });
      const names = [box.getAttribute('aria-label'), box.getAttribute('aria-placeholder'), box.innerText]
        .map(N)
        .join(' ')
        .toLowerCase();
      if (!names.includes(N(a.to).toLowerCase()))
        return out({
          err: 'wrong-reply-target',
          stage: 'reply',
          detail: 'the reply box does not name ' + a.to + '; nothing was typed',
        });
    } else {
      box = boxes().find(x => /^(write a comment|comment as)\b/i.test(N(x.getAttribute('aria-label'))));
      if (!box)
        return out({
          err: 'no-box',
          stage: 'check',
          detail: 'no "Write a comment" box on the post; nothing was typed',
        });
    }
    /* a reply box may hold only the person's name, a post's box nothing (else it's the user's draft, left as it is) */
    const pre = N(box.innerText);
    if (pre && !(a.cid && flat(a.to).toLowerCase().includes(flat(pre).toLowerCase())))
      return out({
        err: 'box-not-empty',
        stage: 'check',
        detail: "the box already holds text (the user's draft), left as it is; nothing was typed",
      });
    const ckey = ar => {
      const i = cIds(ar);
      return i.cid + '/' + (i.rid || '');
    };
    const before = new Set(arts().map(ckey));
    const me = (a.me || []).map(x => N(x).toLowerCase()).filter(Boolean);
    const byMe = ar => {
      if (!me.length) return true;
      const au = Array.from(ar.querySelectorAll('a[href*="/user/"]')).find(x => N(x.textContent));
      const w = au ? N(au.textContent).toLowerCase() : '';
      return me.some(m => w === m || w.startsWith(m + ' '));
    };
    const fresh = () => arts().filter(ar => !before.has(ckey(ar)) && byMe(ar));
    const match = () =>
      fresh()
        .reverse()
        .find(ar => {
          const i = cIds(ar);
          const t = ar.querySelector('div[dir="auto"]');
          return flat(t && t.innerText).endsWith(flat(a.text)) && (a.cid ? i.rid && i.cid === String(a.cid) : !i.rid);
        });
    mark('type');
    box.focus();
    await sleep(150);
    /* the caret after what the box holds (the name in a reply box), and a space after that name */
    const sel = getSelection();
    sel.selectAllChildren(box);
    sel.collapseToEnd();
    await sleep(100);
    let typed = '';
    const holds = () => box.isConnected && flat(box.innerText) === flat(pre) + flat(typed);
    if (pre && !/\s$/.test(box.innerText)) document.execCommand('insertText', false, ' ');
    const parts = a.text.replace(/\r\n?/g, '\n').split('\n');
    let entered = false;
    for (let p = 0; p < parts.length; p++) {
      if (p) {
        mark('typing');
        entered = true;
        key(box, true);
        await sleep(150);
        /* a shift+Enter taken as Enter posts what was typed: the box lost it, or a comment from you shows up */
        if (fresh().length || !holds())
          return out({
            err: 'unconfirmed',
            stage: 'typing',
            entered: true,
            partial: true,
            detail: 'a scripted shift+Enter may have posted the first line(s): leave the row sending',
          });
      }
      if (parts[p]) document.execCommand('insertText', false, parts[p]);
      typed += parts[p];
      await sleep(40);
    }
    await sleep(200);
    if (!holds()) {
      await sleep(1200);
      if (fresh().length)
        return out({
          err: 'unconfirmed',
          stage: 'type',
          entered,
          partial: true,
          detail: 'a comment from you appeared while typing: leave the row sending',
        });
      if (box.isConnected) await clear(box);
      return out({
        err: 'type-mismatch',
        stage: 'type',
        entered,
        cleared: !box.isConnected || !N(box.innerText),
        detail: 'the box did not hold the comment as queued; nothing was sent',
      });
    }
    mark('enter');
    key(box, false);
    for (let k = 0; k < 60; k++) {
      await sleep(250);
      const el = match();
      if (el) {
        const i = cIds(el);
        const au = Array.from(el.querySelectorAll('a[href*="/user/"]')).find(x => N(x.textContent));
        return {
          sent: true,
          cid: i.cid,
          rid: i.rid,
          id: i.rid || i.cid,
          who: au ? N(au.textContent) : '',
          at: new Date().toISOString(),
          entered: true,
          ms: Date.now() - t0,
        };
      }
    }
    if (holds() && !fresh().length)
      return out({
        err: 'enter-not-accepted',
        stage: 'enter',
        entered: true,
        held: true,
        detail: 'the box still holds the whole comment and no new comment from you appeared: Enter was not accepted',
      });
    return out({
      err: 'unconfirmed',
      stage: 'confirm',
      entered: true,
      detail: 'the comment may have been posted but did not show up within 15 s: leave the row sending',
    });
  }
  /* notifs{seen, since, more}: on /notifications/, reads the items without clicking any (a click marks it read): each
     {id (notif_id), kind (notif_t), group, post, comment, reply, unread, age, text}. 5.3 (B97, #185): Facebook moves
     an updated, aggregated item back to the top with its old notif_id, so the list isn't a log and one cursor flips.
     seen: the keys already read, each the id and a digest of the text without "Unread" and the age; an item is new
     when its key isn't in it (a re-top of a mention or reply that says something new is new once). 5.5 (B108): a
     reaction notification's key is its id alone, so a re-top with a new count never comes back. It presses "See previous
     notifications" up to `more` times (0) while the last item loaded isn't in seen. With no seen (the first run after
     the update), since (a notif_id) works as before: the items above it are new, paging until it shows. Either way
     the answer's seen is this read's keys, then the old ones, the newest 50: the next run's seen. reachedSince: the
     read reached what was read before (the since item, or a seen last item). */
  async function mcNotifs(a) {
    a = a || {};
    const read = () =>
      Array.from(document.querySelectorAll('[role="listitem"] a[href*="notif_id"]')).map(l => {
        const h = l.getAttribute('href') || '';
        const t = l.innerText || '';
        const g = h.match(/\/groups\/([^/?#]+)/);
        const ag = Array.from(l.querySelectorAll('span'))
          .map(x => N(x.textContent))
          .find(x => /^\d+[mhdwy]$/.test(x));
        return {
          id: qp(h, 'notif_id'),
          kind: qp(h, 'notif_t'),
          group: g ? g[1] : null,
          post: qp(h, 'post_id') || (h.match(/\/posts\/(\d+)/) || [])[1] || null,
          comment: qp(h, 'comment_id'),
          reply: qp(h, 'reply_comment_id'),
          unread: /^Unread\b/.test(t),
          age: ag || '',
          text: N(t.replace(/^Unread\s*/, '')),
        };
      });
    /* B108 (5.5): a reaction's text is its count ("Ben and 2 others like your comment"), which changes with every new
       reaction, so a reaction is keyed by its id alone ("id:r"): it is new once, never again. A key of the 5.4 form
       (id and a digest) already in seen counts too, so the update doesn't open them once more. A mention or a reply
       keeps B97's key: its text is what's new. */
    const isRx = x => /reaction/i.test(String(x.kind || ''));
    const keyOf = async x =>
      isRx(x) ? x.id + ':r' : x.id + ':' + (await gSha(x.text.replace(/\s*\d+[mhdwy]$/, ''))).slice(0, 12);
    const keys = async l => Promise.all(l.map(keyOf));
    const seen = Array.isArray(a.seen) ? new Set(a.seen.map(String)) : null;
    const isSeen = (x, k) => seen.has(k) || (isRx(x) && Array.from(seen).some(s => s.indexOf(x.id + ':') === 0));
    const reached = async () => {
      const l = read();
      if (!seen) return !!a.since && l.some(x => x.id === String(a.since));
      return !!l.length && isSeen(l[l.length - 1], await keyOf(l[l.length - 1]));
    };
    for (let k = 0; k < (a.more || 0) && !(await reached()); k++) {
      const b = Array.from(document.querySelectorAll('[role="button"]')).find(x =>
        /^See previous notifications$/.test(N(x.innerText)),
      );
      if (!b) break;
      b.click();
      await sleep(1200);
    }
    const all = read();
    const ks = await keys(all);
    let items, hit;
    if (seen) {
      items = all.filter((x, j) => !isSeen(x, ks[j]));
      hit = await reached();
    } else {
      const cut = a.since ? all.findIndex(x => x.id === String(a.since)) : -1;
      items = cut >= 0 ? all.slice(0, cut) : all;
      hit = cut >= 0;
    }
    const seenOut = [...new Set(ks.concat(a.seen || []).map(String))].slice(0, 50);
    if (!a.run) return { items, reachedSince: hit, seen: seenOut };
    const b = gBuf(a.run);
    b.notifs = items;
    gSave(a.run, b);
    return {
      buf: gCount(b),
      reachedSince: hit,
      read: items.length,
      newest: items.length ? items[0].id : null,
      seen: seenOut,
      groups: [...new Set(items.map(x => x.group).filter(Boolean))],
      byGroup: items.reduce(
        (o, x) => (x.group ? Object.assign(o, { [x.group]: (o[x.group] || []).concat(x.post || []) }) : o),
        {},
      ),
      /* B96 (#184): each post's comment and reply ids, for groupPost's want */
      want: items.reduce(
        (o, x) =>
          x.post && (x.comment || x.reply)
            ? Object.assign(o, {
                [x.post]: [...new Set((o[x.post] || []).concat([x.comment, x.reply].filter(Boolean)))],
              })
            : o,
        {},
      ),
    };
  }
  /* groupCapture{run, group}: the run's buffer as one capture for the page, {kind:"mc-gcapture", v, group, run, posts,
     comments, notifs (this group's), sha}, behind the same COPY CAPTURE button as a chat capture; the buffer is then
     cleared. Answers with the counts and the capture's length. */
  /* B130 (5.7): the capture page, for a chat's capture and a group's. One button (#__copy, COPY CAPTURE, or COPY PART k
     of n when the capture comes in parts) writes the current part to the clipboard; the run then pastes once here, in
     the Messenger tab, and #__copyst reads CHECKED when what arrived is exactly what was copied, COPY FAILED when it
     isn't. No paste event at all leaves "COPIED …: paste here to check", which the run treats as not checked. Only then
     does it paste on the catch-up page. window.__capText stays the whole, unsplit capture. */
  function capPage(texts, extra, meta) {
    const P = (window.__capParts = { texts, cur: 0, meta });
    window.__capWant = null;
    document.body.innerHTML = '';
    const bt = document.createElement('button');
    bt.id = '__copy';
    bt.style.cssText =
      'position:fixed;left:16px;top:16px;width:260px;height:56px;font:700 18px system-ui;z-index:2147483647;background:#0a7;color:#fff;border:0;border-radius:8px';
    const st = document.createElement('div');
    st.id = '__copyst';
    st.style.cssText = 'position:fixed;left:300px;top:30px;font:16px system-ui;z-index:2147483647';
    P.relabel = () => {
      bt.textContent = P.texts.length > 1 ? 'COPY PART ' + (P.cur + 1) + ' of ' + P.texts.length : 'COPY CAPTURE';
    };
    P.relabel();
    bt.onclick = async () => {
      const j = P.cur;
      const text = P.texts[j];
      window.__capWant = null;
      try {
        await navigator.clipboard.writeText(text);
        window.__capWant = { j, text };
        st.textContent =
          'COPIED ' +
          text.length +
          ' chars' +
          (P.texts.length > 1 ? ' (part ' + (j + 1) + ' of ' + P.texts.length + ')' : '') +
          ': paste here to check';
      } catch (e) {
        st.textContent = 'COPY FAILED: ' + e;
      }
    };
    document.body.append(bt, st);
    if (extra) document.body.append(extra);
    if (!window.__capChk) {
      window.__capChk = true;
      window.addEventListener(
        'paste',
        e => {
          const Q = window.__capParts;
          const w = window.__capWant;
          if (!Q || !w) return;
          e.preventDefault();
          e.stopImmediatePropagation();
          const got = (e.clipboardData && e.clipboardData.getData('text/plain')) || '';
          const n = Q.texts.length;
          const k = w.j + 1;
          const sfx = n > 1 ? ' (part ' + k + ' of ' + n + ')' : '';
          const out = document.getElementById('__copyst');
          if (!out) return;
          if (got === w.text) {
            window.__capWant = null;
            Q.cur = Math.min(w.j + 1, n - 1);
            Q.relabel();
            out.textContent =
              'CHECKED ' +
              w.text.length +
              ' chars' +
              (n === 1
                ? ''
                : k < n
                  ? ' (part ' + k + ' of ' + n + '): paste it on the page, then click COPY PART ' + (k + 1) + ' of ' + n
                  : ' (part ' + n + ' of ' + n + ', the last)');
          } else {
            out.textContent =
              'COPY FAILED: the paste check got ' +
              (got.length === w.text.length
                ? 'different text of the same length'
                : got.length + ' of ' + w.text.length + ' chars') +
              sfx;
          }
        },
        true,
      );
    }
  }
  /* a photo's place in a capture, as part 1's phlater lists it */
  const capRef = ph => (ph.aid ? { i: ph.i, k: ph.k, aid: ph.aid } : { i: ph.i, k: ph.k });
  /* the part texts for photo groups (groups[0] is part 1's). One group is the capture as it is. Part 1 is the capture
     with its group's photos and phlater, the later photos' places; a later part has just the messages from its first
     photo's to its last photo's (consecutive numbers, all stored once part 1 is in), no reactions and no phlater. */
  async function capBuild(cap, groups) {
    const n = groups.length;
    if (n === 1) return [JSON.stringify(cap)];
    const later = [];
    groups.slice(1).forEach(g => g.forEach(ph => later.push(capRef(ph))));
    const out = [
      JSON.stringify(
        Object.assign({}, cap, {
          photos: groups[0],
          phsha: await gSha(JSON.stringify(groups[0])),
          phlater: later,
          part: [1, n],
        }),
      ),
    ];
    for (let j = 1; j < n; j++) {
      const g = groups[j];
      const lo = Math.min.apply(
        null,
        g.map(x => x.i),
      );
      const hi = Math.max.apply(
        null,
        g.map(x => x.i),
      );
      const ms = cap.msgs.filter(m => m.i >= lo && m.i <= hi);
      const o = {
        kind: 'mc-capture',
        base: cap.base,
        anchor: cap.anchor,
        count: ms.length,
        sha: await gSha(JSON.stringify(ms)),
        msgs: ms,
        gifs: [],
        photos: g,
        phsha: await gSha(JSON.stringify(g)),
        phfail: cap.phfail,
        phskip: cap.phskip,
        part: [j + 1, n],
      };
      if (cap.run) o.run = cap.run;
      if (cap.thread) o.thread = cap.thread;
      out.push(JSON.stringify(o));
    }
    return out;
  }
  /* the groups for a capture longer than pm: filled in order by an estimate of each part's size, then every part is
     built and measured, and one over pm (with more than one photo, or part 1 with any) hands its last photo on */
  async function capGroups(cap, pm) {
    const ph = cap.photos;
    const len = ph.map(x => JSON.stringify(x).length + 1);
    const i0 = cap.msgs.length ? cap.msgs[0].i : 0;
    const pre = [0];
    cap.msgs.forEach(m => pre.push(pre[pre.length - 1] + JSON.stringify(m).length + 1));
    const rl = (a, b) => {
      const x = Math.max(0, Math.min(cap.msgs.length, a - i0));
      const y = Math.max(0, Math.min(cap.msgs.length, b - i0 + 1));
      return y > x ? pre[y] - pre[x] : 0;
    };
    const h = '0'.repeat(64);
    const ov1 = JSON.stringify(
      Object.assign({}, cap, { photos: [], phsha: h, phlater: ph.map(capRef), part: [99, 99] }),
    ).length;
    const ovL = JSON.stringify({
      kind: 'mc-capture',
      base: cap.base,
      anchor: cap.anchor,
      count: 99999,
      sha: h,
      msgs: [],
      gifs: [],
      photos: [],
      phsha: h,
      phfail: cap.phfail,
      phskip: cap.phskip,
      part: [99, 99],
      run: cap.run,
      thread: cap.thread,
    }).length;
    const groups = [[]];
    let size = ov1;
    let hiI = -1;
    ph.forEach((p, x) => {
      let g = groups[groups.length - 1];
      const first = groups.length === 1;
      let add = first ? len[x] : g.length ? len[x] + rl(hiI + 1, p.i) : ovL + rl(p.i, p.i) + len[x];
      if (size + add > pm && (first || g.length)) {
        groups.push([]);
        g = groups[groups.length - 1];
        size = 0;
        add = ovL + rl(p.i, p.i) + len[x];
      }
      g.push(p);
      size += add;
      hiI = p.i;
    });
    for (;;) {
      const texts = await capBuild(cap, groups);
      const j = texts.findIndex((t, k) => t.length > pm && groups[k].length > (k ? 1 : 0));
      if (j < 0) return { groups, texts };
      const mv = groups[j].pop();
      if (j + 1 < groups.length) groups[j + 1].unshift(mv);
      else groups.push([mv]);
    }
  }
  /* B130 (5.7): the bridge's parts command, on the capture page's parts. {} reads the state; {part:k} points the button
     at an earlier part (to copy it again); {split:true} splits the current part (part 1 gives up its photos, which
     become parts of their own right after it; a later part with two photos or more becomes two); {skip:true} passes a
     later part that holds one photo. A part is split when its paste check keeps failing: one bad photo then costs just
     that photo. */
  async function mcParts(a) {
    a = a || {};
    const P = window.__capParts;
    if (!P) return { err: 'no-capture' };
    const M = P.meta;
    const groups = () => (M ? M.groups : [[]]);
    const state = extra =>
      Object.assign(
        {
          part: P.cur + 1,
          n: P.texts.length,
          parts: P.texts.map((t, j) => ({
            part: j + 1,
            len: t.length,
            photos: (groups()[j] || []).map(x => '#' + x.i + '/' + x.k),
          })),
        },
        extra || {},
      );
    const st = document.getElementById('__copyst');
    if (a.part != null) {
      if (!Number.isInteger(a.part) || a.part < 1 || a.part > P.texts.length)
        return { err: 'bad-args', detail: 'part ' + a.part };
      P.cur = a.part - 1;
      window.__capWant = null;
      P.relabel();
    }
    let extra = null;
    if (a.split) {
      const g = groups()[P.cur] || [];
      if (!M || (!g.length && P.cur === 0)) return { err: 'single', detail: 'part 1 holds no photos' };
      if (P.cur > 0 && g.length === 1)
        return { err: 'single', detail: 'part ' + (P.cur + 1) + ' holds one photo: skip it' };
      const half = Math.ceil(g.length / 2);
      const parts = g.length === 1 ? [g] : [g.slice(0, half), g.slice(half)];
      M.groups.splice(P.cur, 1, ...(P.cur === 0 ? [[]].concat(parts) : parts));
      P.texts = await capBuild(M.cap, M.groups);
      window.__capWant = null;
      P.relabel();
      if (st) st.textContent = 'SPLIT: ' + P.texts.length + ' parts; copy part ' + (P.cur + 1);
    } else if (a.skip) {
      const g = groups()[P.cur] || [];
      if (!M || P.cur === 0 || g.length !== 1)
        return { err: 'bad-args', detail: 'skip passes a later part with one photo' };
      extra = { skipped: '#' + g[0].i + '/' + g[0].k };
      P.cur = Math.min(P.cur + 1, P.texts.length - 1);
      window.__capWant = null;
      P.relabel();
    }
    return state(extra);
  }
  async function mcGroupCapture(a) {
    a = a || {};
    if (!a.run || !a.group) return { err: 'bad-args', detail: 'groupCapture needs run and group' };
    const b = gBuf(a.run);
    const posts = Object.values(b.posts);
    const notifs = (b.notifs || []).filter(x => x.group === String(a.group));
    const body = { posts, comments: b.comments, notifs };
    const cap = Object.assign(
      { kind: 'mc-gcapture', v: 1, group: String(a.group), run: String(a.run).slice(0, 64) },
      body,
      { sha: await gSha(JSON.stringify(body)) },
    );
    const text = JSON.stringify(cap);
    window.__capText = text;
    gDel(gKey(a.run));
    capPage([text], null, null);
    return {
      posts: posts.length,
      comments: Object.values(b.comments).reduce((n, l) => n + l.length, 0),
      notifs: notifs.length,
      len: text.length,
      sha: cap.sha.slice(0, 8),
    };
  }
  const CMDS = {
    probe: a => probe(a.anchor),
    scan: a => mcScan(a.stops, a.first, scanOpt(a)),
    verify: a => mcVerify(a),
    capture: a => mcCapture(a.base, a),
    people: a => mcPeople(a),
    selfcheck: () => mcSelfcheck(),
    full: a => full(a),
    jump: a => {
      history.replaceState(
        null,
        '',
        location.pathname + '#mcjump=' + encodeURIComponent(a.mid) + (a.reply === false ? '&noreply' : ''),
      );
      jump();
      return { started: true };
    },
    post: (a, id) => mcPost(a, id),
    react: a => mcReact(a),
    groupFeed: a => mcGroupFeed(a),
    groupPost: a => mcGroupPost(a),
    notifs: a => mcNotifs(a),
    groupCapture: a => mcGroupCapture(a),
    parts: a => mcParts(a),
    groupComment: (a, id) => mcGroupComment(a, id),
    ping: () => ({ v: '5.9' }),
  };
  /* Bridge: Claude's browser tool dispatches 'mc-cmd' with a JSON string; the answer lands in sessionStorage 'mc_res_<id>'. Works whether the userscript runs in the page or in the extension's own world.
     Heard on window while capturing, so it runs before an older copy's listener on document (2.3 and before), which
     it stops; a copy that has given way to a newer one lets the event through to it. */
  addEventListener(
    'mc-cmd',
    async function (e) {
      if (!owns()) return;
      e.stopImmediatePropagation();
      let d;
      try {
        d = JSON.parse(e.detail);
      } catch (x) {
        return;
      }
      if (!CMDS[d.cmd]) return;
      sessionStorage.setItem('mc_res_' + d.id, JSON.stringify({ running: true }));
      let res;
      try {
        res = await CMDS[d.cmd](d.args || {}, d.id);
      } catch (x) {
        res = { err: String((x && x.stack) || x) };
      }
      sessionStorage.setItem('mc_res_' + d.id, JSON.stringify(res));
    },
    true,
  );
  /* Taking over from an older copy: that copy already handled this page load (a pending pipeline, a jump in the address) */
  if (!had.length) {
    resumePipe();
    jump();
  }
  /* Jump links: an older copy's hashchange listener on window runs first and can't be stopped (Chrome runs a window's
     own listeners in the order they were added), nor its address check. Both copies read the same address:
     window.__mcJumping lets only the first one jump when they share a world (an installed userscript with
     @grant none and Claude's injected copy both run in the page's), and data-mc-jumping does across worlds between
     copies from 2.4 on. */
  addEventListener('hashchange', function () {
    if (owns()) jump();
  });
  var last = location.href;
  setInterval(function () {
    if (owns() && location.href !== last) {
      last = location.href;
      if (/mcjump=/.test(location.hash)) jump();
    }
  }, 800);
})();
