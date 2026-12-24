// Checks the body atlas (web/clay.html) in a real browser: every page opens, every control works, nothing sticks out.
//   python3 -m http.server 8767 --bind 127.0.0.1        (from the repository root)
//   node tools/looks/check_viewer.cjs [part ...]        parts: pages desktop phone explore bodies moves (default: all, side by side)
// Prints one line a check; exits 1 when one fails.
const { chromium } = require('playwright');
const URL_ = process.env.ATLAS_URL || 'http://127.0.0.1:8767/web/clay.html';
const results = [];
const ok = (part, name, pass, more = '') => { results.push(pass); console.log(`${pass ? 'ok  ' : 'FAIL'} ${part}: ${name}${pass ? '' : ' ' + JSON.stringify(more)}`); };
async function openPage(b, part, q = '', o = {}) {
  const ctx = await b.newContext({ viewport: { width: 1280, height: 800 }, ...o }), p = await ctx.newPage(), errs = [];
  p.on('pageerror', (e) => errs.push(e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/404/.test(m.text())) errs.push(m.text().slice(0, 300)); });
  await p.goto(URL_ + q);
  await p.waitForFunction('window.__clay && __clay.ready', null, { timeout: 90000 });
  await p.waitForTimeout(400);                             // one drawn frame (shader errors show up), then only the logic
  await p.evaluate(() => __clay.draw(false));
  p.done = async () => { ok(part, 'no errors in the page', !errs.length, errs.slice(0, 3)); await ctx.close(); };
  return p;
}
// anything wider than its box, or text cut off sideways
const overflow = () => {
  const bad = [], c = document.getElementById('card');
  if (document.documentElement.scrollWidth > innerWidth) bad.push('page ' + document.documentElement.scrollWidth);
  if (!c.hidden && c.scrollWidth > c.clientWidth + 1) bad.push('card ' + c.scrollWidth + ' > ' + c.clientWidth);
  for (const e of document.querySelectorAll('#card *, header *, #side *')) {
    if (e.closest('#chips') || e.closest('svg') || e.closest('.sr') || !e.clientWidth) continue;
    if (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).textOverflow !== 'ellipsis' && getComputedStyle(e).display !== 'inline') bad.push(`${e.tagName}.${e.className} ${e.textContent.trim().slice(0, 40)}`);
  }
  return bad.slice(0, 4);
};
const PARTS = {
  // every muscle, group and exercise, all three tabs, at a phone's width
  async pages(b) {
    const p = await openPage(b, 'pages', '', { viewport: { width: 360, height: 640 } });
    const r = await p.evaluate(async (src) => {
      const over = eval(src), bad = [], C = window.__clay, s = C.state(); let n = 0;
      const look = (what) => { n++; const o = over(); const t = document.getElementById('card').innerHTML; if (o.length) bad.push([what, o]); if (/undefined|NaN|\[object/.test(t)) bad.push([what, 'bad text']); };
      for (const m of C.names()) { C.quiet({ kind: 'muscle', key: m }); look(m); }
      for (const g of C.groups()) { C.quiet({ kind: 'group', key: g }); look(g); }
      for (const e of C.exercises()) for (const t of ['muscles', 'movement', 'studies']) { C.quiet({ kind: 'exercise', key: e, mode: 'exercises' }, t); look(e + ' ' + t); if (n % 60 === 0) await new Promise((f) => setTimeout(f)); }
      return { n, bad: bad.slice(0, 6), total: bad.length, s };
    }, `(${overflow})`);
    ok('pages', `${r.n} pages fit and read`, r.total === 0 && r.n > 480, [r.total, r.bad]);
    ok('pages', '185 muscles and 100 exercises', r.s.muscles === 185 && r.s.exercises === 100, r.s);
    await p.done();
  },
  async desktop(b) {
    const p = await openPage(b, 'desktop'), st = () => p.evaluate(() => __clay.state()), title = () => p.textContent('#card h2');
    await p.evaluate(() => { __clay.settle(); });
    // tap the middle of the chest
    const r = await p.evaluate(() => __clay.at(0.045, 0.745));
    await p.mouse.click(r[0], r[1]);
    ok('desktop', 'tapping the body opens a muscle', /chest/i.test(await title()), await title());
    await p.click('#card [data-ex]');
    ok('desktop', 'its exercise opens', (await st()).mode === 'exercises' && (await st()).trail.length === 2, await st());
    await p.click('[data-tab="movement"]');
    await p.evaluate(() => __clay.hold(0.05)); await p.waitForTimeout(300);
    const a = await p.evaluate(() => [document.querySelector('.swing')?.getAttribute('transform'), __clay.state().phase]);
    await p.evaluate(() => __clay.hold(0.5)); await p.waitForTimeout(300);
    const c = await p.evaluate(() => [document.querySelector('.swing')?.getAttribute('transform'), __clay.state().phase]);
    ok('desktop', 'the joints and the phase move on the beat', a[0] !== c[0] && a[1] !== c[1], [a, c]);
    await p.locator('.track input').focus(); await p.keyboard.press('Home'); await p.waitForTimeout(200);
    const h = await p.evaluate(() => [document.querySelector('[data-do=play]').getAttribute('aria-label'), __clay.state()]);
    ok('desktop', 'moving the dot pauses the rep at that place', h[0] === 'Play' && h[1].phase === 0 && h[1].rep < 0.01, h);
    await p.click('[data-do="play"]');
    ok('desktop', 'play carries on', (await p.getAttribute('[data-do="play"]', 'aria-label')) === 'Pause');
    await p.click('[data-tab="studies"]');
    ok('desktop', 'the studies are linked', (await p.locator('#card .src a').count()) > 0);
    await p.click('[data-do="back"]');
    ok('desktop', 'back returns to the muscle', /chest/i.test(await title()) && (await st()).trail.length === 1, await st());
    await p.click('.tiles [data-only="secondary"]');
    ok('desktop', 'the tiles filter the exercises', (await p.locator('#card .work.role-primary').count()) === 0 && (await p.locator('#card .work.role-secondary').count()) > 0);
    await p.keyboard.press('Escape');
    ok('desktop', 'Escape closes the page', (await st()).trail.length === 0 && !(await p.isVisible('#card')));
    await p.fill('#q', 'soleus');
    ok('desktop', 'search finds a muscle by its anatomical name', (await p.locator('#list [data-m]').count()) === 1);
    await p.click('#list [data-m]');
    ok('desktop', 'and opens it', /soleus/i.test(await title()), await title());
    await p.click('#m-exercises'); await p.click('#chips button:has-text("Glutes")');
    const n = await p.locator('#list [data-ex]').count();
    ok('desktop', 'exercises filter by muscle group', n > 2 && n < 40, n);
    await p.click('#m-map'); await p.click('#chips button:has-text("Muscle groups")');
    ok('desktop', 'the map colours by group', (await p.locator('#list .sw').count()) > 60);
    await p.evaluate(() => { __clay.settle(); });
    const q = await p.evaluate(() => __clay.at(0.045, 0.745)); await p.mouse.click(q[0], q[1]);
    ok('desktop', 'and a tap opens the whole group', (await st()).trail[0] === 'group:chest', await st());
    await p.evaluate(() => __clay.home());
    const v0 = await p.evaluate(() => { __clay.settle(); return __clay.facing(); }); await p.click('#turn'); await p.evaluate(() => __clay.settle());
    const v1 = await p.evaluate(() => __clay.facing());
    ok('desktop', 'the turn button shows the other side', Math.abs(Math.abs(v0 - v1) - Math.PI) < 0.02, [v0, v1]);
    for (const w of [1280, 900, 768]) { await p.setViewportSize({ width: w, height: 760 }); await p.evaluate(() => __clay.open({ kind: 'exercise', key: 'back-squat', mode: 'exercises' })); const o = await p.evaluate(overflow); ok('desktop', `nothing sticks out at ${w}`, !o.length, o); }
    await p.done();
  },
  async phone(b) {
    const p = await openPage(b, 'phone', '', { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
    const box = (s) => p.locator(s).boundingBox();
    const tall = (id, f) => p.waitForFunction(([i, g]) => eval(g)(document.querySelector(i).getBoundingClientRect().height), [id, f], { timeout: 5000 }).then(() => true, () => false);
    await p.tap('#grip');
    ok('phone', 'the sheet opens to the list', (await tall('#side', '(h) => h > 400')) && (await p.isVisible('#list')), await box('#side'));
    await p.tap('#list [data-m]'); await p.waitForTimeout(450);
    ok('phone', 'a muscle takes the sheet over', (await p.isVisible('#card')) && !(await p.isVisible('#side')));
    await p.tap('[data-do="size"]');
    ok('phone', 'the page folds to show the body', await tall('#card', '(h) => h < 200'), await box('#card'));
    await p.tap('[data-do="close"]');
    ok('phone', 'closing brings the sheet back', (await p.isVisible('#side')) && !(await p.isVisible('#card')));
    // what a thumb must hit is big enough
    const small = await p.evaluate(() => { __clay.open({ kind: 'exercise', key: 'deadlift', mode: 'exercises' }); __clay.tab('movement');
      return [...document.querySelectorAll('button, select, input')].filter((e) => e.offsetParent && !e.closest('[hidden]')).map((e) => [e.id || e.textContent.trim().slice(0, 20) || e.className, e.getBoundingClientRect()]).filter(([, r]) => r.width && r.height < 34).map(([n, r]) => [n, Math.round(r.height)]); });
    ok('phone', 'buttons are big enough to tap', !small.length, small);
    for (const w of [390, 360, 320]) { await p.setViewportSize({ width: w, height: 700 }); const o = await p.evaluate(overflow); ok('phone', `nothing sticks out at ${w}`, !o.length, o); }
    await p.done();
  },
  async explore(b) {
    const p = await openPage(b, 'explore', '?view=explore');
    const at = async (o) => { await p.evaluate((x) => __clay.explore(x), o); await p.evaluate(() => __clay.settle()); await p.waitForTimeout(700); return p.evaluate(() => __clay.inFocus()); };
    const y = await p.evaluate(() => __clay.body);
    const front = await at({ az: 0, y: y.y0 + 0.74 * y.height }), rear = await at({ az: Math.PI, y: y.y0 + 0.74 * y.height });
    ok('explore', 'the chest is in the circle from the front', front.some((m) => /chest/i.test(m)), front);
    ok('explore', 'the back is, from behind', rear.some((m) => /traps|Lats|shoulder|Rotator/i.test(m)) && !rear.some((m) => /chest/i.test(m)), rear);
    ok('explore', 'the legend lists them', (await p.locator('#lg [data-m]').count()) > 0);
    await p.click('#lg [data-m]'); ok('explore', 'a name opens its page', await p.isVisible('#card'));
    await p.click('#card [data-ex]'); ok('explore', 'and leads on to an exercise', (await p.evaluate(() => __clay.state().mode)) === 'exercises' && !(await p.isVisible('#legend')));
    await p.done();
  },
  // the body performs every exercise (tools/motion), in the free part of the window
  async moves(b) {
    const p = await openPage(b, 'moves', '?body=woman'), act = () => p.evaluate(() => __clay.act());
    await p.evaluate(() => __clay.acts);
    ok('moves', 'every exercise has a movement', await p.evaluate(() => __clay.exercises().every((e) => __clay.moves()[e])));
    const r = await p.evaluate(async () => {
      const C = window.__clay, bad = [], pts = Array.from({ length: 500 }, (_, i) => i * 630);
      const free = () => [document.getElementById('side').getBoundingClientRect().right, document.getElementById('card').getBoundingClientRect().left];
      for (const id of C.exercises()) {
        C.hold(0); C.open({ kind: 'exercise', key: id, mode: 'exercises' }); C.settle();
        const near = Math.max(...C.moves()[id].half) < 0.65, was = pts.map((v) => C.now(v)), [x0, x1] = free(); let moved = 0;
        for (const t of [0, 0.3, 0.55]) {
          C.hold(t); C.settle();
          const q = pts.map((v) => C.pixel(v)), out = q.filter(([x, y]) => !(x > x0 - 4 && x < x1 + 4 && y > 60 && y < innerHeight)).length;
          if (near ? out > 480 : out > 5) bad.push([id, t, out]);
          pts.forEach((v, i) => { const n = C.now(v); moved = Math.max(moved, Math.hypot(n[0] - was[i][0], n[1] - was[i][1], n[2] - was[i][2])); });
        }
        if (!(moved > 0.002)) bad.push([id, 'does not move', moved]);
        if (C.act().id !== id || C.act().f !== 1) bad.push([id, C.act()]);
        await new Promise((f) => setTimeout(f));
      }
      return [bad.length, bad.slice(0, 8)];
    });
    ok('moves', 'all of them move, inside the picture', r[0] === 0, r);
    // a tap on the bent leg opens the muscle that is there now, and the way back leads on into the exercise
    await p.evaluate(() => { __clay.hold(0.05); __clay.open({ kind: 'exercise', key: 'back-squat', mode: 'exercises' }); __clay.settle(); });
    const at = await p.evaluate(() => { let best = null; for (let v = 0; v < 300000; v += 37) { const n = __clay.now(v); if (n[1] > 0.45 && n[1] < 0.62 && n[0] > 0.12 && (!best || n[2] > best[1])) best = [v, n[2]]; } return __clay.pixel(best[0]); });
    await p.mouse.click(at[0], at[1]);
    ok('moves', 'a tap finds the muscle on the moving body', /quad|knee/i.test(await p.textContent('#card h2')), await p.textContent('#card h2'));
    await p.evaluate(() => __clay.settle());
    ok('moves', 'a muscle is shown on the standing body', (await act()).posed === 0 && !(await act()).kit.length && !(await p.isVisible('#hold')), await act());
    await p.click('[data-do="back"]'); await p.evaluate(() => __clay.settle());
    ok('moves', 'back carries on with the exercise', (await act()).id === 'back-squat' && (await act()).posed === 1, await act());
    // the pause button by the body, and the dot
    await p.evaluate(() => __clay.hold(null)); await p.click('#hold'); await p.waitForTimeout(300);
    const hip = () => p.evaluate(() => __clay.now(0)), a = await hip(); await p.waitForTimeout(700);
    ok('moves', 'pause stops the body', JSON.stringify(a) === JSON.stringify(await hip()) && (await p.getAttribute('#hold', 'aria-label')) === 'Play');
    await p.click('[data-tab="movement"]'); await p.locator('.track input').focus(); await p.keyboard.press('End'); await p.waitForTimeout(300); const top = await hip();
    await p.keyboard.press('Home'); await p.waitForTimeout(300); const low = await hip();
    ok('moves', 'the dot moves the body', Math.abs(top[1] - low[1]) > 0.1 || Math.hypot(top[0] - low[0], top[1] - low[1], top[2] - low[2]) > 0.1, [top, low]);
    await p.evaluate(() => __clay.open({ kind: 'exercise', key: 'deadlift', mode: 'exercises' }));
    ok('moves', 'another exercise starts moving again', (await p.getAttribute('#hold', 'aria-label')) === 'Pause');
    await p.evaluate(() => { __clay.home(); __clay.settle(); });
    ok('moves', 'closing it, the body stands', (await act()).posed === 0, await act());
    await p.done();
    // someone who asked their device for less motion: the exercise waits, and moves when they say so
    const q = await openPage(b, 'moves', '?exercise=back-squat', { reducedMotion: 'reduce' });
    await q.evaluate(() => __clay.acts); await q.waitForTimeout(300);
    const y = () => q.evaluate(() => __clay.now(0)[1]), y0 = await y(); await q.waitForTimeout(500);
    ok('moves', 'with less motion asked for it waits', (await y()) === y0 && (await q.evaluate(() => __clay.act().posed)) === 1 && (await q.getAttribute('#hold', 'aria-label')) === 'Play');
    await q.click('#hold'); await q.waitForTimeout(900);
    ok('moves', 'and moves on request', Math.abs((await y()) - y0) > 0.002, [y0, await y()]);
    await q.done();
  },
  async bodies(b) {
    for (const k of ['fit', 'woman', 'anatomical']) {
      const p = await openPage(b, k, `?body=${k}&muscle=Lats`);
      ok(k, 'opens on the lats', (await p.textContent('#card h2')) === 'Lats' && (await p.inputValue('#body')) === k);
      await p.done();
    }
  },
};
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const want = process.argv.slice(2);
  await Promise.all(Object.keys(PARTS).filter((k) => !want.length || want.includes(k)).map((k) => PARTS[k](b).catch((e) => ok(k, 'ran to the end', false, e.message.slice(0, 500)))));
  await b.close();
  console.log(`${results.filter(Boolean).length} of ${results.length} checks passed`);
  process.exit(results.every(Boolean) ? 0 : 1);
})();
