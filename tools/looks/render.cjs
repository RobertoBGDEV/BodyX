// Renders look-lab pictures (web/looks.html) with Playwright's Chromium.
//   python3 -m http.server 8767 --bind 127.0.0.1      (from the repo root)
//   node tools/looks/render.cjs tools/looks/shots.json <out dir> [name filter, comma separated]
// Each entry in the shots file is {name, w, h, scale, spec}; spec is the look-lab spec (see the top of web/looks.js).
const { chromium } = require('playwright');
const fs = require('fs');
const PORT = process.env.PORT || 8767;
const [file, out, only] = process.argv.slice(2);
const specs = JSON.parse(fs.readFileSync(file, 'utf8')).filter((s) => !only || only.split(',').some((o) => s.name.includes(o)));
fs.mkdirSync(out, { recursive: true });
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  for (const s of specs) {
    const p = await b.newPage({ viewport: { width: s.w || 800, height: s.h || 1000 }, deviceScaleFactor: s.scale || 2 });
    const errs = [];
    p.on('pageerror', (e) => errs.push('pageerror: ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errs.push(m.text().slice(0, 400)); });
    const t0 = Date.now();
    await p.goto('http://127.0.0.1:' + PORT + '/web/looks.html#' + encodeURIComponent(JSON.stringify(s.spec)), { waitUntil: 'load' });
    try { await p.waitForFunction(() => window.__ready === true, null, { timeout: 400000 }); } catch (e) { errs.push('timeout'); }
    await p.screenshot({ path: `${out}/${s.name}.png` });
    console.log(s.name, ((Date.now() - t0) / 1000).toFixed(1) + 's', errs.filter((e) => !e.includes('GPU stall')).join(' | ') || 'ok');
    await p.close();
  }
  await b.close();
})();
