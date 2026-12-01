// Tap audit: tap the skin where a muscle is the first structure under the finger, and check that the
// app selects that muscle (and, for a muscle lying mostly under others, that selecting it shows it).
//
//   node tools/validate/tap_audit.cjs --report <validate_anatomy report.json> [--assets ...] [--modules ...]
//
// For each muscle of the report: Anatomy mode with everything revealed, a fixed view; the id pass gives
// the pixels where that muscle is the nearest structure; the tap goes to the pixel deepest inside that
// region (farthest from its edge). Then Body mode, same camera, skin closed: a tap there, through the
// skin, must select the muscle. Exit code 1 on any mismatch.
const fs = require('fs');
const path = require('path');
const args = process.argv.slice(2);
const opt = (k, d) => (args.includes('--' + k) ? args[args.indexOf('--' + k) + 1] : d);
const REPO = path.resolve(__dirname, '..', '..');
const NM = opt('modules', path.join(REPO, 'node_modules'));
const req = (m) => { try { return require(path.join(NM, m)); } catch (e) { return require(m); } };
const { chromium } = req('playwright');
const report = JSON.parse(fs.readFileSync(opt('report'), 'utf8'));

function deepest(mask, W, H) {
  // two-pass chamfer distance to the region's edge; returns the farthest pixel
  const d = new Float32Array(W * H);
  for (let i = 0; i < W * H; i++) d[i] = mask.charCodeAt(i) === 49 ? 1e9 : 0;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const i = y * W + x; if (!d[i]) continue;
    if (x > 0) d[i] = Math.min(d[i], d[i - 1] + 1);
    if (y > 0) d[i] = Math.min(d[i], d[i - W] + 1);
  }
  for (let y = H - 1; y >= 0; y--) for (let x = W - 1; x >= 0; x--) {
    const i = y * W + x; if (!d[i]) continue;
    if (x < W - 1) d[i] = Math.min(d[i], d[i + 1] + 1);
    if (y < H - 1) d[i] = Math.min(d[i], d[i + W] + 1);
  }
  let best = -1, bi = -1;
  for (let i = 0; i < W * H; i++) if (d[i] > best && d[i] < 1e9) { best = d[i]; bi = i; }
  return bi < 0 ? null : { x: bi % W, y: Math.floor(bi / W), depth: best };
}

(async () => {
  const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const page = await browser.newPage({ viewport: { width: 520, height: 820 }, deviceScaleFactor: 1 });
  page.on('pageerror', (e) => console.log('pageerror:', e.message));
  await page.route('https://cdn.jsdelivr.net/npm/three@0.160.0/**', (route) => {
    const p = new URL(route.request().url()).pathname.replace('/npm/three@0.160.0/', '');
    route.fulfill({ body: fs.readFileSync(path.join(NM, 'three', p)), contentType: 'text/javascript' });
  });
  await page.route('http://local/**', (route) => {
    const p = decodeURIComponent(new URL(route.request().url()).pathname);
    const f = path.join(REPO, p);
    const ct = f.endsWith('.js') ? 'text/javascript' : f.endsWith('.png') ? 'image/png' : f.endsWith('.jpg') ? 'image/jpeg' : f.endsWith('.json') ? 'application/json' : f.endsWith('.html') ? 'text/html' : 'application/octet-stream';
    route.fulfill({ body: fs.readFileSync(f), contentType: ct });
  });
  await page.goto('http://local/web/index.html?assets=' + encodeURIComponent(opt('assets', '../Assets/Anatomy/')));
  await page.waitForFunction(() => window.__bodyx && window.__bodyx.ready, null, { timeout: 300000, polling: 500 });
  let fails = 0, n = 0;
  const rows = [];
  for (const id of Object.keys(report.muscles)) {
    if (!report.muscles[id].attach) continue;
    const s = await page.evaluate((id) => { const s = window.__bodyx.state.byId[id]; return s && { side: s.side, min: s.min, max: s.max, center: s.center, covered: s.covered || 0 }; }, id);
    if (!s) continue;
    const c = s.center, sx = s.side === 'l' ? 1 : -1;
    const lateral = /acromial_part_of_deltoid/.test(id);
    let dir = lateral ? [sx, 0.1, 0.15] : [sx * 0.35, 0.12, c[2] < -0.035 ? -1 : 1];
    const nn = Math.hypot(...dir); dir = dir.map((v) => v / nn);
    const dist = 1.3;
    const pos = c.map((v, i) => v + dir[i] * dist);
    await page.evaluate(() => { const b = window.__bodyx; b.setMode('anatomy'); b.state.revealAll = true; b.state.bones = false; b.select(null); });   // select() re-renders
    await page.evaluate(([t, p]) => window.__bodyx.setView(t, p), [c, pos]);
    await page.waitForTimeout(150);
    const ip = await page.evaluate((id) => window.__bodyx.idPass(id, 2), id);
    const px = deepest(ip.mask, ip.W, ip.H);
    if (!px) { rows.push({ id, error: 'not visible from this view' }); continue; }
    const x = px.x * ip.step, y = px.y * ip.step;
    await page.evaluate(() => { const b = window.__bodyx; b.state.revealAll = false; b.setMode('body'); b.select(null); });
    await page.evaluate(([t, p]) => window.__bodyx.setView(t, p), [c, pos]);
    await page.waitForTimeout(150);
    await page.evaluate(([x, y]) => window.__bodyx.pick(x, y), [x, y]);
    const got = await page.evaluate(() => window.__bodyx.state.selected);
    // a muscle lying mostly under others: once selected, the ones over it step aside and it shows
    let shown = null;
    await page.evaluate((id) => window.__bodyx.select(id), id);
    await page.waitForFunction(() => !window.__bodyx.flying(), null, { timeout: 30000, polling: 100 });
    const ip2 = await page.evaluate((id) => window.__bodyx.idPass(id, 2), id);
    shown = (ip2.mask.match(/1/g) || []).length * ip2.step * ip2.step;
    const ok = got === id && shown > 3000;
    n++; if (!ok) fails++;
    rows.push({ id, tap: [x, y], selected: got, ok, visible_after_select_px: shown, covered: s.covered });
    console.log(`${ok ? 'ok  ' : 'FAIL'} ${id}: tap (${x},${y}) depth ${px.depth} -> ${got}; shown ${shown}px after selecting (covered ${s.covered})`);
  }
  if (opt('out')) fs.writeFileSync(opt('out'), JSON.stringify(rows, null, 1));
  console.log(`${n} taps, ${fails} wrong`);
  await browser.close();
  process.exit(fails ? 1 : 0);
})();
