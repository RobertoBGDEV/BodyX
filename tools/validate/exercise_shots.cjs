// Exercise-mode screenshots: the app's highlight for given exercises, from behind (back muscles) or
// the front, UI hidden.   node tools/validate/exercise_shots.cjs --out <dir> --ids a,b [--assets ...] [--view back]
const fs = require('fs');
const path = require('path');
const args = process.argv.slice(2);
const opt = (k, d) => (args.includes('--' + k) ? args[args.indexOf('--' + k) + 1] : d);
const REPO = path.resolve(__dirname, '..', '..');
const NM = opt('modules', path.join(REPO, 'node_modules'));
const req = (m) => { try { return require(path.join(NM, m)); } catch (e) { return require(m); } };
const { chromium } = req('playwright');
const OUT = opt('out', 'out/exercise_shots');
fs.mkdirSync(OUT, { recursive: true });
(async () => {
  const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const page = await browser.newPage({ viewport: { width: 520, height: 820 }, deviceScaleFactor: 1 });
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
  await page.addStyleTag({ content: 'body.audit-capture * { visibility: hidden !important; } body.audit-capture canvas { visibility: visible !important; }' });
  for (const id of opt('ids', '').split(',').filter(Boolean)) {
    await page.evaluate((id) => window.__bodyx.startExercise(id), id);
    await page.waitForFunction(() => !window.__bodyx.flying(), null, { timeout: 30000, polling: 100 });
    const back = opt('view', 'back') === 'back';
    await page.evaluate((back) => window.__bodyx.setView([0, 1.33, 0], [0.35, 1.45, back ? -1.55 : 1.55]), back);
    await page.waitForTimeout(400);
    await page.evaluate(() => document.body.classList.add('audit-capture'));
    await page.waitForTimeout(150);
    await page.screenshot({ path: path.join(OUT, id + '.png') });
    await page.evaluate(() => document.body.classList.remove('audit-capture'));
    const sheet = await page.evaluate(() => document.getElementById('sheet').innerText.slice(0, 300));
    console.log(id, '|', sheet.replace(/\n+/g, ' | ').slice(0, 200));
  }
  await browser.close();
})();
