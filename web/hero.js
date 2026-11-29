// BodyX studio view (web preview of the app's hero screen): a pre-rendered turntable of the
// sculpture plus a per-frame training-target ID map (Assets/Hero, built by tools/render).
const ASSETS = '../Assets/Hero/';
const CONTENT = '../Content/content.json';
const $ = (id) => document.getElementById(id);
const canvas = $('c');
const ctx = canvas.getContext('2d');

const [manifest, content] = await Promise.all([
  fetch(ASSETS + 'hero_regions.json').then((r) => r.json()),
  fetch(CONTENT).then((r) => r.json()),
]);
const N = manifest.frames, W = manifest.width, H = manifest.height;
const regionByIndex = {}, regionByTarget = {};
for (const r of manifest.regions) { regionByIndex[r.index] = r; regionByTarget[r.id] = r; }
const targets = Object.fromEntries(content.targets.map((t) => [t.id, t]));

const frames = new Array(N);
const ids = new Array(N);
function loadImage(src) { return new Promise((ok, fail) => { const i = new Image(); i.onload = () => ok(i); i.onerror = fail; i.src = src; }); }
const pad = (i) => String(i).padStart(3, '0');
async function idMap(i) {
  if (ids[i]) return ids[i];
  const img = await loadImage(ASSETS + `hero_id_${pad(i)}.png`);
  const c = new OffscreenCanvas(W, H);
  const x = c.getContext('2d', { willReadFrequently: true });
  x.drawImage(img, 0, 0);
  const d = x.getImageData(0, 0, W, H).data;
  const px = new Uint8Array(W * H);
  for (let k = 0; k < W * H; k++) px[k] = d[k * 4];
  return (ids[i] = px);
}
await Promise.all(Array.from({ length: N }, async (_, i) => { frames[i] = await loadImage(ASSETS + `hero_${pad(i)}.webp`); }));
await idMap(0);
$('loading').remove();
$('count').textContent = `STUDIO · ${manifest.regions.filter((r) => r.visible).length} MUSCLES`;

const state = { frame: 0, zoom: 1, cx: 0.5, cy: 0.5, selected: null, tints: {} };
const wrap = (f) => ((f % N) + N) % N;

// ---------------------------------------------------------------- drawing
const comp = new OffscreenCanvas(W, H), cctx = comp.getContext('2d');
const tint = new OffscreenCanvas(W, H), tctx = tint.getContext('2d');
let overlayKey = '';
async function buildOverlay() {
  const key = state.frame + JSON.stringify(state.tints);
  if (key === overlayKey) return;
  overlayKey = key;
  const map = await idMap(state.frame);
  const img = tctx.createImageData(W, H);
  const lut = new Array(256).fill(null);
  for (const [t, c] of Object.entries(state.tints)) { const r = regionByTarget[t]; if (r) lut[r.index] = c; }
  for (let k = 0; k < W * H; k++) {
    const c = lut[map[k]];
    if (!c) continue;
    img.data[k * 4] = c[0]; img.data[k * 4 + 1] = c[1]; img.data[k * 4 + 2] = c[2]; img.data[k * 4 + 3] = c[3];
  }
  tctx.putImageData(img, 0, 0);
}
function fitted() {
  const h = Math.min(innerHeight - 70, innerWidth / (W / H));
  return { w: h * (W / H), h };
}
function draw() {
  const dpr = devicePixelRatio || 1;
  if (canvas.width !== innerWidth * dpr || canvas.height !== innerHeight * dpr) {
    canvas.width = innerWidth * dpr; canvas.height = innerHeight * dpr;
    canvas.style.width = innerWidth + 'px'; canvas.style.height = innerHeight + 'px';
  }
  // compose beauty + colour-blended tint at frame resolution, then place it
  cctx.globalCompositeOperation = 'source-over';
  cctx.clearRect(0, 0, W, H);
  cctx.drawImage(frames[state.frame], 0, 0);
  if (Object.keys(state.tints).length) {
    cctx.globalCompositeOperation = 'color';
    cctx.drawImage(tint, 0, 0);
    cctx.globalCompositeOperation = 'overlay';
    cctx.globalAlpha = 0.45;
    cctx.drawImage(tint, 0, 0);
    cctx.globalAlpha = 1;
    cctx.globalCompositeOperation = 'destination-in';     // keep the silhouette's alpha
    cctx.drawImage(frames[state.frame], 0, 0);
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, innerWidth, innerHeight);
  const f = fitted(), sw = f.w * state.zoom, sh = f.h * state.zoom;
  const x = innerWidth / 2 - state.cx * sw, y = 35 + (innerHeight - 70) / 2 + 35 - state.cy * sh;
  ctx.imageSmoothingQuality = 'high';
  ctx.drawImage(comp, x, y, sw, sh);
  state.rect = { x, y, w: sw, h: sh };
}
let pending = false;
function render() {
  if (pending) return;
  pending = true;
  requestAnimationFrame(async () => { await buildOverlay(); draw(); pending = false; });
}

// ---------------------------------------------------------------- interaction
function toImage(px, py) { const r = state.rect; return { u: (px - r.x) / r.w, v: (py - r.y) / r.h }; }
async function regionAt(px, py) {
  const { u, v } = toImage(px, py);
  const map = await idMap(state.frame);
  const at = (x, y) => (x < 0 || y < 0 || x >= W || y >= H ? 0 : map[y * W + x]);
  const cx = Math.floor(u * W), cy = Math.floor(v * H);
  if (at(cx, cy)) return regionByIndex[at(cx, cy)];
  const votes = {};
  for (let dy = -10; dy <= 10; dy += 2) for (let dx = -10; dx <= 10; dx += 2) {
    const k = at(cx + dx, cy + dy); if (k) votes[k] = (votes[k] || 0) + 1;
  }
  const best = Object.entries(votes).sort((a, b) => b[1] - a[1])[0];
  return best ? regionByIndex[best[0]] : null;
}

const pointers = new Map();
let drag = null, pinch = null, moved = false;
canvas.addEventListener('pointerdown', (e) => {
  canvas.setPointerCapture(e.pointerId);
  pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
  moved = false;
  if (pointers.size === 1) drag = { x: e.clientX, y: e.clientY, frame: state.frame, cx: state.cx, cy: state.cy };
  if (pointers.size === 2) { const [a, b] = [...pointers.values()]; pinch = { d: Math.hypot(a.x - b.x, a.y - b.y), zoom: state.zoom }; drag = null; }
});
canvas.addEventListener('pointermove', (e) => {
  if (!pointers.has(e.pointerId)) return;
  pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
  if (pinch && pointers.size === 2) {
    const [a, b] = [...pointers.values()];
    setZoom(pinch.zoom * Math.hypot(a.x - b.x, a.y - b.y) / pinch.d);
    return;
  }
  if (!drag) return;
  const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
  if (Math.hypot(dx, dy) > 6) moved = true;
  if (!moved) return;
  stopSpin();
  if (state.zoom <= 1.02) {
    state.frame = wrap(drag.frame + Math.round(dx / 14));
  } else {
    state.cx = clamp(drag.cx - dx / state.rect.w); state.cy = clamp(drag.cy - dy / state.rect.h);
  }
  render();
});
canvas.addEventListener('pointerup', async (e) => {
  pointers.delete(e.pointerId);
  if (pointers.size < 2) pinch = null;
  if (drag && !moved) {
    const r = await regionAt(e.clientX, e.clientY);
    if (r) select(r.id, false); else if (state.selected) select(null);
  }
  drag = null;
});
canvas.addEventListener('wheel', (e) => { e.preventDefault(); setZoom(state.zoom * Math.exp(-e.deltaY * 0.002)); }, { passive: false });
const clamp = (v) => Math.min(1, Math.max(0, v));
function setZoom(z) { state.zoom = Math.min(3.5, Math.max(1, z)); if (state.zoom <= 1.01) { state.cx = 0.5; state.cy = 0.5; } render(); }

// ---------------------------------------------------------------- focus: spin to the best frame, zoom on the target
let spinTimer = null, flying = false;
function stopSpin() { if (spinTimer) { clearInterval(spinTimer); spinTimer = null; flying = false; } }
function path(a, b) { let d = (wrap(b) - wrap(a) + N) % N; if (d > N / 2) d -= N; const s = Math.sign(d); return Array.from({ length: Math.abs(d) }, (_, i) => wrap(a + (i + 1) * s)); }
async function bbox(r, f) {
  if (f === r.bestFrame) return r.box;
  const map = await idMap(f);
  let x0 = W, y0 = H, x1 = 0, y1 = 0;
  for (let y = 0; y < H; y += 2) for (let x = 0; x < W; x += 2) if (map[y * W + x] === r.index) { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
  return x1 > x0 ? [x0 / W, y0 / H, x1 / W, y1 / H] : r.box;
}
async function zoomTo(r, f) {
  const b = await bbox(r, f);
  const fit = fitted(), sheetH = Math.min(innerHeight * 0.44, 380);
  const bw = Math.max(b[2] - b[0], 0.02), bh = Math.max(b[3] - b[1], 0.02);
  const z = Math.min(3, Math.max(1, Math.min(0.7 * innerWidth / (bw * fit.w), 0.8 * (innerHeight - sheetH - 120) / (bh * fit.h))));
  const goal = { zoom: z, cx: (b[0] + b[2]) / 2, cy: clamp((b[1] + b[3]) / 2 + (sheetH / 2) / (fit.h * z)) };
  const start = { zoom: state.zoom, cx: state.cx, cy: state.cy }, t0 = performance.now();
  flying = true;
  await new Promise((done) => {
    const step = (now) => {
      const t = Math.min(1, (now - t0) / 650), e = 1 - Math.pow(1 - t, 3);
      for (const k of ['zoom', 'cx', 'cy']) state[k] = start[k] + (goal[k] - start[k]) * e;
      draw();
      if (t < 1) requestAnimationFrame(step); else { flying = false; done(); }
    };
    requestAnimationFrame(step);
  });
}
async function focus(r) {
  stopSpin();
  const goal = r.pixels[state.frame] >= 0.6 * r.pixels[r.bestFrame] ? state.frame : r.bestFrame;
  const steps = path(state.frame, goal);
  flying = true;
  await new Promise((done) => {
    if (!steps.length) return done();
    spinTimer = setInterval(() => { state.frame = steps.shift(); render(); if (!steps.length) { clearInterval(spinTimer); spinTimer = null; done(); } }, 22);
  });
  await zoomTo(r, state.frame);
}

// ---------------------------------------------------------------- selection + sheet
const EMBER = [255, 90, 31, 255];
const rank = { primary: 0, secondary: 1, stabilizer: 2 };
function select(id, spin = true) {
  state.selected = id;
  state.tints = id ? { [id]: EMBER } : {};
  const sheet = $('sheet');
  if (!id) {
    sheet.classList.remove('open');
    const s0 = { zoom: state.zoom, cx: state.cx, cy: state.cy }, t0 = performance.now();
    const step = (now) => { const t = Math.min(1, (now - t0) / 450), e = 1 - Math.pow(1 - t, 3);
      state.zoom = s0.zoom + (1 - s0.zoom) * e; state.cx = s0.cx + (0.5 - s0.cx) * e; state.cy = s0.cy + (0.5 - s0.cy) * e; draw();
      if (t < 1) requestAnimationFrame(step); };
    requestAnimationFrame(step);
    render();
    return;
  }
  const t = targets[id], r = regionByTarget[id];
  const list = content.exercises.map((e) => ({ e, role: (e.muscles.find((m) => m.target === id) || {}).role })).filter((x) => x.role)
    .sort((a, b) => rank[a.role] - rank[b.role] || (!!b.e.lab - !!a.e.lab) || a.e.name.localeCompare(b.e.name)).slice(0, 8);
  sheet.innerHTML = '';
  const close = document.createElement('button'); close.className = 'close'; close.textContent = '✕'; close.setAttribute('aria-label', 'Close'); close.onclick = () => select(null);
  const eyebrow = document.createElement('div'); eyebrow.className = 'eyebrow'; eyebrow.textContent = `${t.group.replace('_', ' ')} · both sides`;
  const h = document.createElement('h2'); h.textContent = t.name;
  const anat = document.createElement('div'); anat.className = 'anat'; anat.textContent = t.anatomical;
  sheet.append(close, eyebrow, h, anat);
  if (t.note) { const p = document.createElement('p'); p.textContent = t.note; sheet.append(p); }
  const ul = document.createElement('ul');
  for (const { e, role } of list) {
    const li = document.createElement('li'); li.textContent = e.name;
    const tag = document.createElement('span'); tag.textContent = role; if (role === 'primary') tag.className = 'primary';
    li.append(tag); ul.append(li);
  }
  sheet.append(ul);
  sheet.classList.add('open');
  render();
  if (r && r.visible) (spin ? focus(r) : zoomTo(r, state.frame));
}

// group chips
for (const [label, id] of [['Chest', 'pec_mid'], ['Shoulders', 'delt_side'], ['Lats', 'lats'], ['Traps', 'traps_upper'], ['Biceps', 'biceps'], ['Triceps', 'triceps_long'], ['Abs', 'rectus_abdominis'], ['Glutes', 'glute_max'], ['Quads', 'vasti'], ['Hamstrings', 'hamstrings'], ['Calves', 'gastrocnemius']]) {
  const b = document.createElement('button'); b.className = 'glass'; b.textContent = label; b.onclick = () => select(id);
  $('chips').append(b);
}
$('reset').onclick = () => { select(null); stopSpin(); };
addEventListener('resize', render);
render();

// test hooks
window.__hero = {
  ready: true, state, select, flying: () => flying || !!spinTimer,
  // screen point of a target's centre of mass in the current frame
  project: async (id) => {
    const r = regionByTarget[id]; const map = await idMap(state.frame);
    let sx = 0, sy = 0, n = 0;
    for (let y = 0; y < H; y += 2) for (let x = 0; x < W; x += 2) if (map[y * W + x] === r.index) { sx += x; sy += y; n++; }
    if (!n) return null;
    return { x: state.rect.x + (sx / n / W) * state.rect.w, y: state.rect.y + (sy / n / H) * state.rect.h };
  },
};
