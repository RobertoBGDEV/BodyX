// Render review frames headless: node capture.cjs <jobs.json> [--modules <node_modules>]
// jobs.json: [{ "bxm": "/abs/or/repo/path.bxm", "catalog": "...json", "out": "/abs/out.png", ("surface"+"labels" instead of bxm+catalog for the derived clay surface)
//               "look": "clay", "cam": "front", "frame": "full", "focus": [], "highlight": [],
//               "show": "regex", "hide": "regex", "tissues": "muscle,connective,bone", "w": 900, "h": 1200 }]
// Paths outside the repo are served under /__f/. Exit code 1 if any frame fails.
const fs = require('fs');
const path = require('path');
const args = process.argv.slice(2);
const opt = (k, d) => (args.includes('--' + k) ? args[args.indexOf('--' + k) + 1] : d);
const REPO = path.resolve(__dirname, '..', '..', '..');
const NM = opt('modules', path.join(REPO, 'node_modules'));
const { chromium } = (() => { try { return require(path.join(NM, 'playwright')); } catch (e) { return require('playwright'); } })();
const jobs = JSON.parse(fs.readFileSync(args[0], 'utf8'));

const urlOf = (p) => {
  const abs = path.resolve(REPO, p);
  return abs.startsWith(REPO + path.sep) ? 'http://local/' + path.relative(REPO, abs).split(path.sep).join('/') : 'http://local/__f' + abs;
};
const TYPES = { '.js': 'text/javascript', '.mjs': 'text/javascript', '.html': 'text/html', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg' };

(async () => {
  const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  let failed = 0;
  for (const [i, j] of jobs.entries()) {
    const w = j.w || 900, h = j.h || 1200;
    const page = await browser.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
    page.on('pageerror', (e) => console.log('pageerror:', e.message));
    await page.route('http://local/**', (route) => {
      const p = decodeURIComponent(new URL(route.request().url()).pathname);
      const f = p.startsWith('/__f/') ? p.slice(4) : path.join(REPO, p);
      if (!fs.existsSync(f)) return route.fulfill({ status: 404, body: 'missing ' + f });
      route.fulfill({ body: fs.readFileSync(f), contentType: TYPES[path.extname(f)] || 'application/octet-stream' });
    });
    const qs = new URLSearchParams({
      look: j.look || 'clay', cam: j.cam || 'front', frame: j.frame || 'full',
      focus: (j.focus || []).join(','), highlight: (j.highlight || []).join(','), w: String(w), h: String(h),
    });
    for (const k of ['bxm', 'catalog', 'surface', 'labels', 'vcol']) if (j[k]) qs.set(k, urlOf(j[k]));
    for (const k of ['show', 'hide', 'tissues', 'margin', 'hlre', 'glow', 'nbias', 'paint']) if (j[k]) qs.set(k, String(j[k]));
    try {
      await page.goto('http://local/tools/muscle/review/review.html?' + qs.toString());
      await page.waitForFunction(() => window.__review && window.__review.done, null, { timeout: 600000, polling: 250 });
      fs.mkdirSync(path.dirname(j.out), { recursive: true });
      await page.locator('canvas').screenshot({ path: j.out, timeout: 600000 });
      const info = await page.evaluate(() => window.__review.info);
      console.log(`[${i + 1}/${jobs.length}] ${path.basename(j.out)} drawn=${info.drawn}`);
    } catch (e) {
      failed++;
      console.log(`[${i + 1}/${jobs.length}] FAILED ${j.out}: ${e.message.split('\n')[0]}`);
    }
    await page.close();
  }
  await browser.close();
  process.exit(failed ? 1 : 0);
})();
