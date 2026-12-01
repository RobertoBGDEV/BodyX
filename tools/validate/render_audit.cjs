// Render audit: does the app highlight the muscle the user selected, where that muscle is?
//
//   node tools/validate/render_audit.cjs --report <validate_anatomy report.json> --out <dir>
//        [--assets ../Assets/Anatomy/] [--modules <node_modules with playwright + three@0.160.0>]
//
// For every muscle of the anatomy spec (both sides) it drives the web app (web/index.html):
//   1. Anatomy mode, everything revealed: selects the muscle by its id, frames it from a fixed view
//      (front, back or side, by where the muscle is), and captures the screen.
//   2. Takes the id pass of that view (exactly where the mesh carrying that id is visible) and compares
//      it with the highlight on screen (the selection colour): precision = share of highlighted pixels
//      that belong to the mesh (anything else highlighted is a wrong mapping), recall = share of the
//      mesh's visible pixels that are highlighted.
//   3. Projects the muscle's attachment points (from validate_anatomy.py's report) and checks that the
//      highlight lies between them, on the right side of the body.
//   4. Reads the sheet's title and side label and compares them with the catalog.
//   5. Body mode: selects it again (as a tap would) and checks the cutaway really shows it.
// Writes results.json and one image per muscle; exit code 1 on any failure.
const fs = require('fs');
const path = require('path');
const args = process.argv.slice(2);
const opt = (k, d) => (args.includes('--' + k) ? args[args.indexOf('--' + k) + 1] : d);
const REPO = path.resolve(__dirname, '..', '..');
const NM = opt('modules', path.join(REPO, 'node_modules'));
const req = (m) => { try { return require(path.join(NM, m)); } catch (e) { return require(m); } };
const { chromium } = req('playwright');
const OUT = opt('out', 'out/render_audit');
const ASSETS = opt('assets', '../Assets/Anatomy/');
const report = JSON.parse(fs.readFileSync(opt('report'), 'utf8'));
fs.mkdirSync(OUT, { recursive: true });

function emberMask(png, W, H, step) {
  // selection colour: saturated orange (the mirror side's light tint and the skin are far less saturated)
  const { data, width } = png;
  const m = new Uint8Array(W * H);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const i = ((y * step) * width + x * step) * 4;
    const r = data[i], g = data[i + 1], b = data[i + 2];
    const mx = Math.max(r, g, b), mn = Math.min(r, g, b);
    if (mx < 40) continue;
    const sat = (mx - mn) / mx;
    let hue = 0;
    if (mx === r) hue = (60 * ((g - b) / (mx - mn || 1)) + 360) % 360;
    m[y * W + x] = sat > 0.62 && hue >= 4 && hue <= 38 && r === mx ? 1 : 0;
  }
  return m;
}

(async () => {
  const { PNG } = req('pngjs');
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
  await page.goto('http://local/web/index.html?assets=' + encodeURIComponent(ASSETS));
  await page.waitForFunction(() => window.__bodyx && window.__bodyx.ready, null, { timeout: 300000, polling: 500 });
  // captures show the 3D view only: the sheet's orange badges must not count as a highlight
  await page.addStyleTag({ content: 'body.audit-capture * { visibility: hidden !important; } body.audit-capture canvas { visibility: visible !important; }' });
  const capture = async (file) => {
    await page.evaluate(() => document.body.classList.add('audit-capture'));
    await page.waitForTimeout(120);
    await page.screenshot({ path: file });
    await page.evaluate(() => document.body.classList.remove('audit-capture'));
  };
  const settle = async () => { await page.waitForFunction(() => !window.__bodyx.flying(), null, { timeout: 30000, polling: 100 }); await page.waitForTimeout(250); };
  const results = [];
  let failures = 0;
  const only = opt('only') ? new RegExp(opt('only')) : null;
  for (const [id, r] of Object.entries(report.muscles)) {
    if (!r.attach) continue;
    if (only && !only.test(id)) continue;
    const res = { id, name: r.name, side: r.side, checks: {} };
    const s = await page.evaluate((id) => { const s = window.__bodyx.state.byId[id]; return s && { name: s.name, side: s.side, min: s.min, max: s.max, center: s.center }; }, id);
    if (!s) { res.error = 'id not in the app'; failures++; results.push(res); continue; }
    // ---- 1. Anatomy mode, all revealed, fixed view
    await page.evaluate(() => { const b = window.__bodyx; b.setMode('anatomy'); b.state.revealAll = true; });
    await page.evaluate((id) => window.__bodyx.select(id), id);
    await settle();
    const c = s.center;
    const back = c[2] < -0.035;
    const lateralView = /acromial_part_of_deltoid/.test(id);
    const sx = s.side === 'l' ? 1 : -1;
    let dir = lateralView ? [sx * 1, 0.1, 0.15] : [sx * 0.35, 0.12, back ? -1 : 1];
    const n = Math.hypot(...dir); dir = dir.map((v) => v / n);
    const rad = Math.hypot(s.max[0] - s.min[0], s.max[1] - s.min[1], s.max[2] - s.min[2]) / 2;
    const dist = Math.min(Math.max(rad * 3.2 / Math.tan((30 / 2) * Math.PI / 180), 0.6), 2.6);
    const tgt = [c[0], c[1], c[2]];
    const pos = tgt.map((v, i) => v + dir[i] * dist);
    await page.evaluate(([t, p]) => window.__bodyx.setView(t, p), [tgt, pos]);
    await page.waitForTimeout(300);
    const shot = path.join(OUT, id + '_anatomy.png');
    await capture(shot);
    const png = PNG.sync.read(fs.readFileSync(shot));
    const ip = await page.evaluate((id) => window.__bodyx.idPass(id, 2), id);
    const em = emberMask(png, ip.W, ip.H, ip.step);
    let inter = 0, nE = 0, nI = 0, cx = 0, cy = 0;
    for (let i = 0; i < em.length; i++) {
      const a = em[i], b = ip.mask.charCodeAt(i) === 49;
      if (a) { nE++; cx += (i % ip.W) * ip.step; cy += Math.floor(i / ip.W) * ip.step; }
      if (b) nI++;
      if (a && b) inter++;
    }
    const precision = nE ? inter / nE : 0, recall = nI ? inter / nI : 0;
    res.checks.highlight = { highlighted_px: nE * ip.step * ip.step, mesh_px: nI * ip.step * ip.step, precision: +precision.toFixed(3), recall: +recall.toFixed(3), ok: nE > 40 && precision >= 0.9 && recall >= 0.3 };
    // ---- 3. between its attachments
    const pts = (r.attach || []).map((a) => a.contact).filter(Boolean);
    if (pts.length >= 2 && nE) {
      const pp = await page.evaluate((pts) => window.__bodyx.projectPoints(pts), pts);
      const xs = pp.map((p) => p[0]), ys = pp.map((p) => p[1]);
      const w = Math.max(...xs) - Math.min(...xs), h = Math.max(...ys) - Math.min(...ys);
      const mx = 0.35 * w + 40, my = 0.35 * h + 40;
      const hx = cx / nE, hy = cy / nE;
      const inside = hx > Math.min(...xs) - mx && hx < Math.max(...xs) + mx && hy > Math.min(...ys) - my && hy < Math.max(...ys) + my;
      res.checks.region = { highlight_centre: [Math.round(hx), Math.round(hy)], attachments_px: pp.map((p) => [Math.round(p[0]), Math.round(p[1])]), ok: inside };
    }
    // ---- 4. names
    const ui = await page.evaluate(() => { const sh = document.getElementById('sheet'); const h = sh && sh.querySelector('h2'); const k = sh && sh.querySelector('.eyebrow'); return { title: h ? h.textContent.trim() : null, kicker: k ? k.textContent.trim() : (sh ? sh.textContent.slice(0, 80) : null) }; });
    const sideWord = s.side === 'l' ? 'LEFT' : s.side === 'r' ? 'RIGHT' : '';
    res.checks.name = { shown: ui.title, catalog: s.name, kicker: ui.kicker, ok: ui.title === s.name && (!sideWord || (ui.kicker || '').toUpperCase().includes(sideWord)) };
    // ---- 5. Body mode: the selection opens a cutaway that shows it
    await page.evaluate(() => { const b = window.__bodyx; b.state.revealAll = false; b.setMode('body'); });
    await page.evaluate((id) => window.__bodyx.select(id), id);
    await settle();
    const shot2 = path.join(OUT, id + '_body.png');
    await capture(shot2);
    await page.screenshot({ path: path.join(OUT, id + '_body_ui.png') });
    const png2 = PNG.sync.read(fs.readFileSync(shot2));
    const ip2 = await page.evaluate((id) => window.__bodyx.idPass(id, 2), id);
    const em2 = emberMask(png2, ip2.W, ip2.H, ip2.step);
    let i2 = 0, e2 = 0, m2 = 0;
    for (let i = 0; i < em2.length; i++) { const a = em2[i], b = ip2.mask.charCodeAt(i) === 49; if (a) e2++; if (b) m2++; if (a && b) i2++; }
    const cuts = await page.evaluate(() => window.__bodyx.stats().cuts);
    res.checks.cutaway = { cuts, visible_px: m2 * 4, highlighted_px: e2 * 4, precision: e2 ? +(i2 / e2).toFixed(3) : 0, ok: m2 > 60 && e2 > 40 && i2 / Math.max(e2, 1) >= 0.85 };
    await page.evaluate(() => window.__bodyx.select(null));
    const ok = Object.values(res.checks).every((c) => c.ok);
    res.ok = ok;
    if (!ok) failures++;
    results.push(res);
    console.log(`${ok ? 'ok  ' : 'FAIL'} ${id}: highlight p=${res.checks.highlight.precision} r=${res.checks.highlight.recall}` +
      `${res.checks.region ? ' region=' + res.checks.region.ok : ''} name=${res.checks.name.ok} ("${res.checks.name.shown}")` +
      ` cutaway p=${res.checks.cutaway.precision} visible=${res.checks.cutaway.visible_px}px cuts=${res.checks.cutaway.cuts.length}`);
  }
  fs.writeFileSync(path.join(OUT, only ? 'results_' + opt('only').replace(/[^a-z_]/gi, '') + '.json' : 'results.json'), JSON.stringify(results, null, 1));
  console.log(`${results.length} checked, ${failures} failed`);
  await browser.close();
  process.exit(failures ? 1 : 0);
})();
