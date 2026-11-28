const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
(async () => {
const cfg = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const outDir = process.argv[3];
fs.mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--js-flags=--max-old-space-size=4096'] });
const page = await browser.newPage();
page.on('console', m => console.log('console:', m.text()));
page.on('pageerror', e => console.log('pageerror:', e.message));
await page.route('http://local/**', async (route) => {
  const p = decodeURIComponent(new URL(route.request().url()).pathname);
  const f = path.join(process.cwd(), p);
  route.fulfill({ body: fs.readFileSync(f), contentType: f.endsWith('.js') ? 'text/javascript' : 'text/html' });
});
await page.addInitScript((c) => { window.__cfg = c; }, cfg);
await page.goto('http://local/sdf.html');
await page.waitForFunction(() => window.__done, null, { timeout: 300000, polling: 500 });
const pngs = await page.evaluate(() => window.__pngs);
for (const [n, d] of Object.entries(pngs)) { fs.writeFileSync(path.join(outDir, n + '.png'), Buffer.from(d.split(',')[1], 'base64')); console.log('wrote', n); }
await browser.close();
})();
