// App audit over the whole catalog: for every muscle (and, with --tissues, other structures), what the
// web app (web/index.html) actually does when it is selected or tapped.
//
//   node tools/validate/app_audit.cjs [--assets ../Assets/Anatomy/] [--model athlete|anatomical]
//        [--tissues muscle,connective] [--only <regex>] [--out results.json] [--rays tap_rays.json]
//        [--modules <node_modules>]
//
// Per structure (window.__bodyx.auditOne, one synchronous call, no screenshots):
//   name       the sheet shows the catalog name and the right side
//   highlight  of the pixels shown in the selection colour, at least 90% belong to the mesh with that id
//              (id pass of the same view; Anatomy mode, everything revealed, peeled to its own layer)
//   tap        tapping where it is the nearest structure at its own depth selects it
//   cutaway    in Body mode, selecting it opens a cutaway that shows it
// Exit code 1 on any failure; structures too small on screen to judge, or never the nearest structure at
// their depth, are reported as warnings.
const fs = require('fs');
const path = require('path');
const args = process.argv.slice(2);
const opt = (k, d) => (args.includes('--' + k) ? args[args.indexOf('--' + k) + 1] : d);
const REPO = path.resolve(__dirname, '..', '..');
const NM = opt('modules', path.join(REPO, 'node_modules'));
const req = (m) => { try { return require(path.join(NM, m)); } catch (e) { return require(m); } };
const { chromium } = req('playwright');
const ALLOW = Object.fromEntries(JSON.parse(fs.readFileSync(path.join(REPO, 'tools', 'anatomy-pipeline', 'reference', 'audit_allowances.json'), 'utf8'))
  .allowances.map((a) => [`${a.id}|${a.check}`, a]));

(async () => {
  const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const page = await browser.newPage({ viewport: { width: 360, height: 560 }, deviceScaleFactor: 1 });
  page.on('pageerror', (e) => console.log('pageerror:', e.message));
  await page.route('https://cdn.jsdelivr.net/npm/three@0.160.0/**', (route) => {
    const p = new URL(route.request().url()).pathname.replace('/npm/three@0.160.0/', '');
    route.fulfill({ body: fs.readFileSync(path.join(NM, 'three', p)), contentType: 'text/javascript' });
  });
  // --assets may be a folder outside the repo (a candidate pack before it is installed): it is served
  // as /__pack/, and files it lacks (textures) come from the installed Assets/Anatomy
  const packDir = path.isAbsolute(opt('assets', '')) ? opt('assets') : null;
  await page.route('http://local/**', (route) => {
    const p = decodeURIComponent(new URL(route.request().url()).pathname);
    let f = path.join(REPO, p);
    if (packDir && p.startsWith('/__pack/')) {
      const name = p.slice('/__pack/'.length);
      f = fs.existsSync(path.join(packDir, name)) ? path.join(packDir, name) : path.join(REPO, 'Assets', 'Anatomy', name);
    }
    const ct = f.endsWith('.js') ? 'text/javascript' : f.endsWith('.png') ? 'image/png' : f.endsWith('.jpg') ? 'image/jpeg' : f.endsWith('.json') ? 'application/json' : f.endsWith('.html') ? 'text/html' : 'application/octet-stream';
    route.fulfill({ body: fs.readFileSync(f), contentType: ct });
  });
  const q = new URLSearchParams({ assets: packDir ? '/__pack/' : opt('assets', '../Assets/Anatomy/') });
  if (opt('model')) q.set('model', opt('model'));
  await page.goto('http://local/web/index.html?' + q.toString());
  await page.waitForFunction(() => window.__bodyx && window.__bodyx.ready, null, { timeout: 300000, polling: 500 });
  const tissues = opt('tissues', 'muscle').split(',');
  let ids = await page.evaluate((t) => window.__bodyx.structureIds(t), tissues);
  if (opt('only')) ids = ids.filter((i) => new RegExp(opt('only')).test(i));
  const catalog = await page.evaluate(() => Object.fromEntries(window.__bodyx.state.catalog.structures.map((s) => [s.id, { name: s.name, side: s.side, tissue: s.tissue }])));
  const results = [];
  let fails = 0, warns = 0;
  const t0 = Date.now();
  for (const [i, id] of ids.entries()) {
    const r = await page.evaluate((id) => window.__bodyx.auditOne(id), id);
    const c = catalog[id];
    const problems = [], notes = [], accepted = [];
    // a finding within an accepted deviation (reference/audit_allowances.json, check app_<name>) is
    // reported as accepted; kind 'min': the measured value may not fall below limit
    const flag = (check, msg, value) => {
      const a = ALLOW[`${id}|app_${check}`];
      if (a && value != null && (a.kind === 'min' ? value >= a.limit : value <= a.limit)) accepted.push(`${msg} (accepted: ${a.reason})`);
      else problems.push(msg);
    };
    const sideWord = c.side === 'l' ? 'LEFT' : c.side === 'r' ? 'RIGHT' : null;
    if (r.sheet.title !== c.name) problems.push(`sheet shows "${r.sheet.title}"`);
    if (sideWord && !(r.sheet.eyebrow || '').toUpperCase().includes(sideWord)) problems.push(`sheet side "${r.sheet.eyebrow}"`);
    if (r.visible_px < 120) notes.push(`only ${r.visible_px}px on screen`);
    else if (r.highlight.px < 40) problems.push('nothing shown in the selection colour');
    else if (r.highlight.precision < 0.9) problems.push(`highlight precision ${r.highlight.precision}`);
    if (r.tap.reachable === false) notes.push('never the nearest structure at its depth, or only in slivers (selectable from the list and search)');
    else if (!r.tap.ok) problems.push(`tap (depth ${r.tap.depth_px}px) selected ${r.tap.selected}`);
    if (r.cutaway.visible_px < Math.min(800, 0.2 * r.visible_px)) {
      if (r.cutaway.cuts === 0) notes.push(`no cutaway (shown ${r.cutaway.visible_px}px)`);
      else flag('cutaway', `cutaway shows only ${r.cutaway.visible_px}px`, r.cutaway.visible_px);
    }
    const ok = problems.length === 0;
    if (!ok) fails++;
    if (notes.length) warns++;
    results.push({ ...r, ok, problems, notes, accepted });
    if (accepted.length) console.log(`accepted ${id}: ${accepted.join('; ')}`);
    if (!ok) console.log(`FAIL ${id}: ${problems.join('; ')}`);
    if ((i + 1) % 40 === 0) console.log(`  ${i + 1}/${ids.length} audited (${Math.round((Date.now() - t0) / 1000)} s)`);
  }
  if (opt('out')) fs.writeFileSync(opt('out'), JSON.stringify({ assets: opt('assets', '../Assets/Anatomy/'), model: opt('model', 'athlete'), results }, null, 1));
  // the taps as rays, with what the web app selected, for the Swift picker to replay
  if (opt('rays')) {
    const taps = results.filter((r) => r.tap && r.tap.ray).map((r) => ({ id: r.id, selected: r.tap.selected, ...r.tap.ray }));
    const cutaways = Object.fromEntries(results.map((r) => [r.id, r.cutaway.cut_ids]));
    fs.writeFileSync(opt('rays'), JSON.stringify({ model: opt('model', 'athlete'), note: 'generated by tools/validate/app_audit.cjs --rays; replayed by Packages/BodyXCore/Tests/BodyXCoreTests/AssetValidationTests.swift', taps, cutaways }, null, 0));
  }
  console.log(`${ids.length} structures audited in ${Math.round((Date.now() - t0) / 1000)} s: ${fails} failing, ${warns} with notes`);
  await browser.close();
  process.exit(fails ? 1 : 0);
})();
