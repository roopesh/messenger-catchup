/* The outbox's posting steps (references/outbox.md › Posting) run word for word against a stand-in for Messenger's
   reply composer (tests/mock/composer.html), with the real helper's jump. Run from the repo root: npm test
   (tests/run.js serves the mock and sets COMPOSER_URL). */
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const D = path.join(__dirname, '..') + '/';
const URL = process.env.COMPOSER_URL || 'http://localhost:8765/mock/composer.html';
const HELPER = fs.readFileSync(D + 'plugin/skills/refresh/assets/helper.user.js', 'utf8');
const OUTBOX = fs.readFileSync(D + 'plugin/skills/refresh/references/outbox.md', 'utf8');

const ok = (c, msg) => {
  console.log((c ? 'PASS ' : 'FAIL ') + msg);
  if (!c) process.exitCode = 1;
};
/* The three code blocks in outbox.md, in order: call 1, the check, the confirm. */
const blocks = [...OUTBOX.matchAll(/```js\n([\s\S]*?)```/g)].map(m => m[1]);
/* javascript_tool takes top-level await; page.evaluate awaits the promise the expression returns. */
const code = (k, row, start = true) =>
  blocks[k]
    .replace(/^await /, '')
    .replace('ROW', JSON.stringify(row))
    .replace('START = true', 'START = ' + start);
const insert = line => "document.execCommand('insertText',false," + JSON.stringify(line) + ')';
const boxParas = p => p.evaluate(() => [...document.querySelectorAll('#box p')].map(x => x.textContent));

(async () => {
  ok(
    blocks.length === 3,
    'outbox.md has the three code blocks: call 1, the check, the confirm (' + blocks.length + ')',
  );
  if (blocks.length !== 3) return;
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 900, height: 800 } });
  await ctx.addInitScript('document.addEventListener("DOMContentLoaded",function(){' + HELPER + '\n});');
  const p = await ctx.newPage();
  const fresh = async (qs = '') => {
    await p.goto(URL + qs);
    await p.waitForFunction(() => document.documentElement.dataset.mcHelper);
  };
  const row = {
    mid: 'mid.$c1',
    to: 'Ana Alvarez',
    snip: 'Is the blue tent still available? I could come by this week.',
    text: 'Yes, still here.\n\nPick it up Friday?\nCash is fine.',
  };
  const lines = row.text.split('\n');

  // The mock behaves like Messenger's editor: line breaks inside inserted text are dropped.
  await fresh();
  await p.evaluate(() => document.getElementById('box').focus());
  await p.evaluate(insert(row.text));
  ok((await boxParas(p)).length === 1, 'composer: inserting the whole reply at once loses its line breaks');

  // Call 1: jump, the "Replying to" bar, the snip, the empty box, then the first line.
  await fresh();
  const r1 = await p.evaluate(code(0, row));
  ok(
    r1 && r1.typed && r1.lines === 4,
    'call 1: jumps, checks the bar and the box, types the first line (' + JSON.stringify(r1) + ')',
  );
  ok(JSON.stringify(await boxParas(p)) === JSON.stringify([lines[0]]), 'call 1: the box holds only the first line');

  // Call 3: shift+Return and insertText per later line, the check, Return, the confirm.
  for (const line of lines.slice(1)) {
    await p.keyboard.press('Shift+Enter');
    if (line) await p.evaluate(insert(line));
  }
  ok(
    JSON.stringify(await boxParas(p)) === JSON.stringify(lines),
    'call 3: the box holds the reply paragraph by paragraph',
  );
  ok((await p.evaluate(code(1, row))) === 'ok', 'call 3: the check passes (whitespace collapsed)');
  await p.keyboard.press('Enter');
  const t0 = Date.now();
  const r3 = await p.evaluate(code(2, row));
  ok(
    r3 && r3.sent && r3.mid === 'mid.$sent1' && Math.abs(Date.parse(r3.at) - t0) < 20000,
    'call 3: the confirm finds the new message, its id and the clock time (' + JSON.stringify(r3) + ')',
  );
  const sent = await p.evaluate(() => window.__sent);
  ok(
    sent.length === 1 && JSON.stringify(sent[0]) === JSON.stringify(lines),
    'the reply went out with its paragraphs, blank line included (' + JSON.stringify(sent) + ')',
  );

  // A box that doesn't match the reply: the check throws and leaves the box, so Return sends nothing.
  await fresh();
  await p.evaluate(code(0, row));
  let threw = false;
  try {
    await p.evaluate(code(1, row));
  } catch (e) {
    threw = /did not match/.test(String(e));
  }
  ok(threw, 'check: throws when the box lacks the later lines');
  await p.keyboard.press('Enter');
  const rA = await p.evaluate(code(2, row));
  ok(rA && rA.abort, 'confirm: reports the failed check (' + JSON.stringify(rA) + ')');
  ok((await p.evaluate(() => window.__sent.length)) === 0, 'check: Return after a failed check sent nothing');

  // A reply box pointing at someone else's message: call 1 fails before typing.
  await fresh();
  const rB = await p.evaluate(code(0, Object.assign({}, row, { mid: 'mid.$c2' })));
  ok(
    rB && rB.fail === 'reply box points at a different message',
    'call 1: refuses a bar for another message (' + JSON.stringify(rB) + ')',
  );
  ok(JSON.stringify(await boxParas(p)) === JSON.stringify(['']), 'call 1: typed nothing after a failed check');

  // A message that isn't on the screen: the jump's tip is passed on as the failure.
  await fresh();
  const rC = await p.evaluate(code(0, Object.assign({}, row, { mid: 'mid.$gone' })));
  ok(
    rC && (rC.wait !== undefined || /couldn/.test(rC.fail || '')),
    'call 1: a missing message never types (' + JSON.stringify(rC) + ')',
  );
  // B103 (helper 5.5): a photo-only message's snip is "[photo]" or Messenger's own attachment text; call 1 checks the
  // bar's name only for both (the bar's second line is "Image", which no snip holds)
  const photoRow = Object.assign({}, row, { mid: 'mid.$c4', to: 'Dee Diaz', text: 'Nice one' });
  for (const snip of [
    'One image attached',
    '3 images attached',
    'One image attached, titled Happy Dance GIF',
    '[photo]',
  ]) {
    await fresh();
    const rP = await p.evaluate(code(0, Object.assign({}, photoRow, { snip })));
    ok(rP && rP.typed, 'call 1: a photo-only message with snip "' + snip + '" is typed (' + JSON.stringify(rP) + ')');
  }
  await fresh();
  const rT = await p.evaluate(code(0, Object.assign({}, photoRow, { snip: 'Is the blue tent still available?' })));
  ok(rT && rT.fail, 'call 1: a text snip that is not in the bar still fails (' + JSON.stringify(rT) + ')');

  // B110 (helper 5.6): call 1 reads the visible bar (its shown Cancel reply button), never the page's text, which can
  // hold a stale 1x1 screen-reader copy of "Replying to <name>"; the check refuses a bar that changed since call 1
  const photo1 = Object.assign({}, photoRow, { snip: 'One image attached' });
  // 1. A stale copy and no bar (Messenger ignored the Reply click): nothing typed
  await fresh('?srbar=Dee&nobar');
  const rS = await p.evaluate(code(0, photo1));
  ok(
    rS && rS.fail === 'no reply bar',
    'call 1: a stale "Replying to" copy with no bar fails (' + JSON.stringify(rS) + ')',
  );
  ok(JSON.stringify(await boxParas(p)) === JSON.stringify(['']), 'call 1: typed nothing with only a stale copy');
  // 2. The visible bar with a stale copy beside it: typed
  await fresh('?srbar');
  const rV = await p.evaluate(code(0, photo1));
  ok(rV && rV.typed, 'call 1: the visible bar is read with a stale copy present (' + JSON.stringify(rV) + ')');
  // 3. The bar cancelled (the stale copy stays): nothing typed
  await p.click('[aria-label="Cancel reply"]');
  await p.evaluate(() => {
    const bx = document.getElementById('box');
    bx.focus();
    const r = document.createRange();
    r.selectNodeContents(bx);
    getSelection().removeAllRanges();
    getSelection().addRange(r);
  });
  await p.keyboard.press('Delete');
  const rX = await p.evaluate(code(0, photo1, false));
  ok(
    rX && rX.fail === 'no reply bar',
    'call 1: a cancelled bar fails though its copy stays (' + JSON.stringify(rX) + ')',
  );
  ok(JSON.stringify(await boxParas(p)) === JSON.stringify(['']), 'call 1: typed nothing after Cancel');
  // 4. The bar moves to another message after call 1: the check throws, and Return sends nothing
  await fresh('?srbar');
  const rM = await p.evaluate(code(0, photo1));
  ok(rM && rM.typed, 'call 1: typed before the bar moves (' + JSON.stringify(rM) + ')');
  await p.evaluate(() =>
    document.querySelector('[data-message-id="mid.$c2"] [aria-label="Reply to this message"]').click(),
  );
  let moved = false;
  try {
    await p.evaluate(code(1, photo1));
  } catch (e) {
    moved = /reply bar changed/.test(String(e));
  }
  ok(moved, 'check: throws when the reply bar changed since call 1');
  await p.keyboard.press('Enter');
  const rMA = await p.evaluate(code(2, photo1));
  ok(rMA && rMA.abort, 'confirm: reports the changed bar (' + JSON.stringify(rMA) + ')');
  ok((await p.evaluate(() => window.__sent.length)) === 0, 'check: Return after a changed bar sent nothing');
  await b.close();
})();
