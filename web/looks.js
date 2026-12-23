// Look lab: renders a clay body (studio | fit | woman) in one material look, described by a JSON spec in the URL hash.
// Every look is a shader on the body's own data: muscle labels and chart colours, the distance to the nearest muscle
// border (cut into the studio mesh), the fibre coordinates (across / along each muscle's fibres) and the surface
// curvature at two scales (fine: ridges, broad: the hollows between muscles).
// A prototype for choosing looks, not part of the app: docs/looks.md has the shortlist, tools/looks renders the pictures.
//
// Open web/looks.html#<spec> from a server at the repo root. The spec is JSON:
//   look   today | marble | bronze | porcelain | wax | glass | hologram | neon | points | chrome | pearl | satin |
//          crystal | engraving | contour | riso | placard (the gym-machine chart) | debug (ch: bd | fib | fw | dir)
//   body   studio (default) | fit | woman
//   sel    'ohp' (overhead-press muscles, default) | 'map' (every muscle in its chart colour) | 'none' |
//          [[label substring, '#hex'], ...]
//   shot   (default: upper body, ty and span) | 'full' | 'detail' (a close-up, dist and shift)
//   az, el, fov, cam {pos, target}, light (studio | museum | neon | sunset), exposure, bloom, scanY, time
//   copies [{x, rotY}, ...] draws the body more than once (the chart's back and front views side by side)
//   placard only: gut (half the gap between muscles, m), shade, printW / printM (outline and margin, px), printThr
//   rims   [[hex, strength, [x, y, z]], ...] up to two coloured edge lights; the direction is in camera space
//          ([-1, 0.3, 0] lights the body's left outline as seen on screen); rimPow sets how thin the edge is (default 2.5)
//   backdrop {c, spot: [hex, intensity, [x, y, z]], angle, pen, wallZ, soft} a floor that curves up into a wall behind
//          the body, lit by a spotlight (position relative to the body's feet) that casts the body's shadow on it
//   occlude  true: a points body also hides what is behind it and casts a shadow
//   band   {y, w, c, k} a soft band of light across the body at height y (0 feet, 1 head), w wide (both as a share of
//          the body's height), in colour c at strength k: frames of a light rising up the body
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { parseBXM } from './bxm.js';

const spec = JSON.parse(decodeURIComponent(location.hash.slice(1) || '{}'));
const W = innerWidth, H = innerHeight, DPR = devicePixelRatio;
const info = {}; window.__info = info;
const t0 = performance.now();

const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(DPR); renderer.setSize(W, H);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
document.body.appendChild(renderer.domElement);
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(spec.fov || 26, W / H, 0.02, 60);
scene.add(camera);
const col = (h) => new THREE.Color(h);

// ------------------------------------------------------------------ the body and its per-point data
const BODIES = { studio: ['../Assets/ClayStudio/', 'catalog_clay.json'], fit: ['../Assets/ClayFit/', 'catalog_clay_fit.json'],
  woman: ['../Assets/ClayFitWoman/', 'catalog_clay_woman.json'] };
const [A, C] = BODIES[spec.body || 'studio'];
const [sbuf, lj, lbuf, fbuf, cat, studioCat] = await Promise.all([
  fetch(A + 'surface.bxm').then((r) => r.arrayBuffer()), fetch(A + 'surface_labels.json').then((r) => r.json()),
  fetch(A + 'surface_labels.bin').then((r) => r.arrayBuffer()), fetch(A + 'fibres.bin').then((r) => r.arrayBuffer()),
  fetch(A + C).then((r) => r.json()), fetch(BODIES.studio[0] + BODIES.studio[1]).then((r) => r.json())]);
const byId = Object.fromEntries(cat.structures.map((s) => [s.id, s]));
const chart = Object.fromEntries(studioCat.structures.filter((s) => s.mapColor).map((s) => [s.id, s.mapColor]));
const geom = parseBXM(sbuf).meshes[0].geometry;
const nV = geom.attributes.position.count;
const P = geom.attributes.position.array, NR = geom.attributes.normal.array, IX = geom.index.array;
const lab = new Uint16Array(lbuf);
const L = lj.labels.map((id) => byId[id.split('#')[0]] || null);

const SETS = {
  // the overhead press chart: front / side / rear shoulder, triceps, upper chest, upper traps, serratus
  ohp: [['clavicular_part_of_deltoid', '#e5533d'], ['acromial_part_of_deltoid', '#f08c2e'],
    ['scapular_spinal_part_of_deltoid', '#3a9ad9'], ['triceps_brachii', '#2fa36b'], ['clavicular_head_of_pectoralis', '#8a5cc7'],
    ['descending_part_of_trapezius', '#f4c430'], ['serratus_anterior', '#f2d35b']],
  none: [],
};
const selSet = spec.sel === undefined ? SETS.ohp : typeof spec.sel === 'string' ? SETS[spec.sel] : spec.sel;
const isMus = L.map((s) => !!s && s.tissue === 'muscle');
const labCol = lj.labels.map((id, i) => {
  if (!isMus[i]) return null;
  if (spec.sel === 'map') return col(chart[id.split('#')[0]] || '#888888');
  const hit = selSet.find(([k]) => id.includes(k));
  return hit ? col(hit[1]) : null;
});
const mapCol = lj.labels.map((id, i) => (isMus[i] ? col(chart[id.split('#')[0]] || '#9a9a9a') : null));
const hash = (s) => { let h = 2166136261; for (const ch of s) h = Math.imul(h ^ ch.charCodeAt(0), 16777619); return (h >>> 0) / 4294967295; };

const aCol = new Float32Array(nV * 3), aSel = new Float32Array(nV), aMus = new Float32Array(nV), aRnd = new Float32Array(nV);
const aFib = new Float32Array(nV * 2), aFw = new Float32Array(nV), aBd = new Float32Array(nV).fill(0.03);
const half = THREE.DataUtils.fromHalfFloat, fh = new Uint16Array(fbuf);
const labRnd = lj.labels.map((id) => hash(id));
for (let v = 0; v < nV; v++) {
  const i = lab[v], c = labCol[i] || mapCol[i];
  if (c) aCol.set([c.r, c.g, c.b], 3 * v);
  aSel[v] = labCol[i] ? 1 : 0; aMus[v] = isMus[i] ? 1 : 0; aRnd[v] = labRnd[i];
  const a = half(fh[2 * v]), b = half(fh[2 * v + 1]);
  if (Number.isFinite(a) && Number.isFinite(b) && isMus[i]) { aFib[2 * v] = a; aFib[2 * v + 1] = b; aFw[v] = 1; }
}

// weld the points that share a position (the studio mesh is cut along the muscle borders) for the curvature
const weld = new Int32Array(nV), keyOf = new Map();
let nW = 0;
for (let v = 0; v < nV; v++) {
  const k = Math.round(P[3 * v] * 2e4) + ',' + Math.round(P[3 * v + 1] * 2e4) + ',' + Math.round(P[3 * v + 2] * 2e4);
  let w = keyOf.get(k);
  if (w === undefined) { w = nW++; keyOf.set(k, w); }
  weld[v] = w;
}
const WP = new Float32Array(nW * 3), WN = new Float32Array(nW * 3);
for (let v = 0; v < nV; v++) {
  const w = weld[v];
  WP[3 * w] = P[3 * v]; WP[3 * w + 1] = P[3 * v + 1]; WP[3 * w + 2] = P[3 * v + 2];
  WN[3 * w] += NR[3 * v]; WN[3 * w + 1] += NR[3 * v + 1]; WN[3 * w + 2] += NR[3 * v + 2];
}
function csr(n, edges) {   // edges: Int32Array pairs a,b (both directions added)
  const deg = new Int32Array(n + 1);
  for (let e = 0; e < edges.length; e += 2) { deg[edges[e] + 1]++; deg[edges[e + 1] + 1]++; }
  for (let i = 0; i < n; i++) deg[i + 1] += deg[i];
  const adj = new Int32Array(deg[n]), fill = deg.slice(0, n);
  for (let e = 0; e < edges.length; e += 2) { const a = edges[e], b = edges[e + 1]; adj[fill[a]++] = b; adj[fill[b]++] = a; }
  return { deg, adj };
}
const wEdges = new Int32Array(IX.length * 2);
for (let t = 0, e = 0; t < IX.length; t += 3) {
  const a = weld[IX[t]], b = weld[IX[t + 1]], c = weld[IX[t + 2]];
  wEdges[e++] = a; wEdges[e++] = b; wEdges[e++] = b; wEdges[e++] = c; wEdges[e++] = c; wEdges[e++] = a;
}
const WG = csr(nW, wEdges);
const curv = new Float32Array(nW);
for (let w = 0; w < nW; w++) {
  let nx = WN[3 * w], ny = WN[3 * w + 1], nz = WN[3 * w + 2];
  const nl = Math.hypot(nx, ny, nz) || 1; nx /= nl; ny /= nl; nz /= nl;
  let s = 0, k = 0;
  for (let j = WG.deg[w]; j < WG.deg[w + 1]; j++) {
    const o = WG.adj[j];
    const dx = WP[3 * o] - WP[3 * w], dy = WP[3 * o + 1] - WP[3 * w + 1], dz = WP[3 * o + 2] - WP[3 * w + 2];
    const d2 = dx * dx + dy * dy + dz * dz;
    if (d2 > 0) { s += (dx * nx + dy * ny + dz * nz) / d2; k++; }
  }
  curv[w] = k ? -2 * s / k : 0;   // positive on the convex parts
}
function smooth(src, iters) {
  let a = Float32Array.from(src), b = new Float32Array(nW);
  for (let it = 0; it < iters; it++) {
    for (let w = 0; w < nW; w++) {
      let s = a[w], k = 1;
      for (let j = WG.deg[w]; j < WG.deg[w + 1]; j++) { s += a[WG.adj[j]]; k++; }
      b[w] = s / k;
    }
    [a, b] = [b, a];
  }
  return a;
}
function normalise(a) {
  const s = Float32Array.from(a).map(Math.abs).sort();
  const q = s[Math.floor(s.length * 0.9)] || 1;
  return a.map((x) => Math.max(-2, Math.min(2, x / q)));
}
const cvFine = normalise(smooth(curv, 2)), cvBroad = normalise(smooth(curv, 30));
const aCv = new Float32Array(nV * 2);
for (let v = 0; v < nV; v++) { aCv[2 * v] = cvFine[weld[v]]; aCv[2 * v + 1] = cvBroad[weld[v]]; }

// the distance to the nearest muscle border: exact on a cut surface (texture u), else along the mesh edges
if (lj.cut && geom.attributes.uv) {
  const uv = geom.attributes.uv.array;
  for (let v = 0; v < nV; v++) aBd[v] = Math.min(uv[2 * v], 0.03);
} else {
  const e = new Int32Array(IX.length * 2);
  for (let t = 0, k = 0; t < IX.length; t += 3) {
    const a = IX[t], b = IX[t + 1], c = IX[t + 2];
    e[k++] = a; e[k++] = b; e[k++] = b; e[k++] = c; e[k++] = c; e[k++] = a;
  }
  const G = csr(nV, e), len = (a, b) => Math.hypot(P[3 * a] - P[3 * b], P[3 * a + 1] - P[3 * b + 1], P[3 * a + 2] - P[3 * b + 2]);
  const heap = [], push = (d, v) => { heap.push([d, v]); let i = heap.length - 1;
    while (i > 0) { const p = (i - 1) >> 1; if (heap[p][0] <= heap[i][0]) break; [heap[p], heap[i]] = [heap[i], heap[p]]; i = p; } };
  const pop = () => { const top = heap[0], last = heap.pop(); if (heap.length) { heap[0] = last; let i = 0;
    for (;;) { const l = 2 * i + 1, r = l + 1; let m = i; if (l < heap.length && heap[l][0] < heap[m][0]) m = l;
      if (r < heap.length && heap[r][0] < heap[m][0]) m = r; if (m === i) break; [heap[m], heap[i]] = [heap[i], heap[m]]; i = m; } } return top; };
  for (let a = 0; a < nV; a++) for (let k = G.deg[a]; k < G.deg[a + 1]; k++) {
    const b = G.adj[k];
    if (lab[a] !== lab[b] && (isMus[lab[a]] || isMus[lab[b]])) aBd[a] = Math.min(aBd[a], 0.5 * len(a, b));
  }
  for (let v = 0; v < nV; v++) if (aBd[v] < 0.03) push(aBd[v], v);
  while (heap.length) {
    const [d, a] = pop();
    if (d > aBd[a]) continue;
    for (let k = G.deg[a]; k < G.deg[a + 1]; k++) {
      const b = G.adj[k];
      if (lab[b] !== lab[a]) continue;
      const nd = d + len(a, b);
      if (nd < aBd[b]) { aBd[b] = nd; push(nd, b); }
    }
  }
}
// the gym-placard blocks: the distance to the nearest border between whole muscles (the parts of one muscle merged,
// the forearm, hand and foot muscles merged per side), across the cut seams (points sharing a position) and the edges
const MERGE = [['deltoid', 'deltoid'], ['trapezius', 'trapezius'], ['pectoralis_major', 'pec'], ['triceps_brachii', 'triceps'],
  ['biceps_brachii', 'biceps'], ['gastrocnemius', 'calf'], ['biceps_femoris', 'biceps_femoris']];
const aBm = Float32Array.from(aBd);
if (spec.look === 'placard') {
  const labKey = lj.labels.map((id, i) => {
    if (!isMus[i]) return 'x';
    const b = id.split('#')[0], side = b.slice(-2), g = L[i] && L[i].group;
    if (['forearms', 'hands', 'feet'].includes(g)) return g + side;
    const m = MERGE.find(([k]) => b.includes(k));
    return m ? m[1] + side : id;
  });
  const keyIx = new Map(), kv = new Int32Array(nV);
  for (let v = 0; v < nV; v++) { const k = labKey[lab[v]]; if (!keyIx.has(k)) keyIx.set(k, keyIx.size); kv[v] = keyIx.get(k); }
  const tS = new Int32Array(nW + 1); for (let v = 0; v < nV; v++) tS[weld[v] + 1]++;
  for (let w = 0; w < nW; w++) tS[w + 1] += tS[w];
  const tL = new Int32Array(nV), tf = tS.slice(0, nW); for (let v = 0; v < nV; v++) tL[tf[weld[v]]++] = v;
  const e = new Int32Array(IX.length * 2);
  for (let t = 0, k = 0; t < IX.length; t += 3) { const a = IX[t], b = IX[t + 1], c = IX[t + 2]; e[k++] = a; e[k++] = b; e[k++] = b; e[k++] = c; e[k++] = c; e[k++] = a; }
  const G = csr(nV, e), len = (a, b) => Math.hypot(P[3 * a] - P[3 * b], P[3 * a + 1] - P[3 * b + 1], P[3 * a + 2] - P[3 * b + 2]);
  const D = new Float64Array(nV).fill(0.03);   // float64: the zero-length seam links would loop on float32 rounding
  for (let a = 0; a < nV; a++) for (let k = G.deg[a]; k < G.deg[a + 1]; k++) if (kv[a] !== kv[G.adj[k]]) D[a] = Math.min(D[a], 0.5 * len(a, G.adj[k]));
  for (let w = 0; w < nW; w++) {
    let mixed = false; for (let j = tS[w] + 1; j < tS[w + 1]; j++) if (kv[tL[j]] !== kv[tL[tS[w]]]) mixed = true;
    if (mixed) for (let j = tS[w]; j < tS[w + 1]; j++) D[tL[j]] = 0;
  }
  const hp = [], push = (d, v) => { hp.push([d, v]); let i = hp.length - 1;
    while (i > 0) { const q = (i - 1) >> 1; if (hp[q][0] <= hp[i][0]) break; [hp[q], hp[i]] = [hp[i], hp[q]]; i = q; } };
  const pop = () => { const top = hp[0], last = hp.pop(); if (hp.length) { hp[0] = last; let i = 0;
    for (;;) { const l = 2 * i + 1, r = l + 1; let m = i; if (l < hp.length && hp[l][0] < hp[m][0]) m = l;
      if (r < hp.length && hp[r][0] < hp[m][0]) m = r; if (m === i) break; [hp[m], hp[i]] = [hp[i], hp[m]]; i = m; } } return top; };
  for (let v = 0; v < nV; v++) if (D[v] < 0.03) push(D[v], v);
  const relax = (a, b, d) => { if (kv[b] === kv[a] && d < D[b]) { D[b] = d; push(d, b); } };
  while (hp.length) {
    const [d, a] = pop();
    if (d > D[a]) continue;
    for (let k = G.deg[a]; k < G.deg[a + 1]; k++) relax(a, G.adj[k], d + len(a, G.adj[k]));
    const w = weld[a]; for (let j = tS[w]; j < tS[w + 1]; j++) relax(a, tL[j], d);
  }
  aBm.set(D);
}
for (const [n, a, s] of [['aCol', aCol, 3], ['aSel', aSel, 1], ['aMus', aMus, 1], ['aRnd', aRnd, 1], ['aFib', aFib, 2],
  ['aFw', aFw, 1], ['aBd', aBd, 1], ['aCv', aCv, 2], ['aBm', aBm, 1]]) geom.setAttribute(n, new THREE.BufferAttribute(a, s));
geom.computeBoundingBox();
const bb = geom.boundingBox, y0 = bb.min.y, HT = bb.max.y - bb.min.y;
info.body = { nV, nW, y0, HT, cut: !!lj.cut, prepMs: Math.round(performance.now() - t0) };

// ------------------------------------------------------------------ shared shader code
const fibTex = async (f) => {
  const t = await new THREE.TextureLoader().loadAsync('../Assets/Anatomy/' + f);
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = renderer.capabilities.getMaxAnisotropy();
  return t;
};
const [FIB_A, FIB_N] = await Promise.all([fibTex('fibre_albedo.png'), fibTex('fibre_normal.png')]);
const U = { uTime: { value: spec.time ?? 0.7 }, uKeyV: { value: new THREE.Vector3(0, 0, 1) }, uRimV: { value: new THREE.Vector3(0, 0, 1) },
  uFibA: { value: FIB_A }, uFibN: { value: FIB_N }, uInflate: { value: 0 }, uScanY: { value: y0 + 0.8 * HT },
  uContourDir: { value: new THREE.Vector3(0, 0, 1) }, uDot: { value: 6.5 * DPR },
  uRimA: { value: new THREE.Color(0, 0, 0) }, uRimAD: { value: new THREE.Vector3(-1, 0, 0) },
  uRimB: { value: new THREE.Color(0, 0, 0) }, uRimBD: { value: new THREE.Vector3(1, 0, 0) }, uRimP: { value: spec.rimPow || 2.5 },
  uBandC: { value: new THREE.Color(0, 0, 0) }, uBandY: { value: 0 }, uBandW: { value: 0.1 } };
if (spec.band) {
  U.uBandC.value.set(spec.band.c || '#ffffff').convertSRGBToLinear().multiplyScalar(spec.band.k ?? 1);
  U.uBandY.value = y0 + spec.band.y * HT; U.uBandW.value = (spec.band.w ?? 0.12) * HT;
}
(spec.rims || []).slice(0, 2).forEach(([h, k, d], i) => {
  U[i ? 'uRimB' : 'uRimA'].value.set(h).convertSRGBToLinear().multiplyScalar(k); U[i ? 'uRimBD' : 'uRimAD'].value.fromArray(d).normalize(); });
const RIM = spec.rims || spec.band ? `{ vec3 nR = normalize(normal); float frR = pow(1.0 - clamp(dot(nR, normalize(vViewPosition)), 0.0, 1.0), uRimP);
  totalEmissiveRadiance += frR * (uRimA * smoothstep(-0.15, 0.75, dot(nR, uRimAD)) + uRimB * smoothstep(-0.15, 0.75, dot(nR, uRimBD)));
  totalEmissiveRadiance += uBandC * exp(-pow((vWPos.y - uBandY) / uBandW, 2.0)) * (0.12 + frR); }` : '';
const VDECL = `attribute vec3 aCol; attribute float aSel; attribute float aMus; attribute float aRnd; attribute vec2 aFib;
attribute float aFw; attribute float aBd; attribute vec2 aCv; attribute float aBm; uniform float uInflate; varying float vBm;
varying vec3 vCol; varying float vSel; varying float vMus; varying float vRnd; varying vec2 vFib; varying float vFw;
varying float vBd; varying vec2 vCv; varying vec3 vOPos; varying vec3 vWPos;
`;
const VBODY = `transformed += objectNormal * uInflate;
vCol = aCol; vSel = aSel; vMus = aMus; vRnd = aRnd; vFib = aFib; vFw = aFw; vBd = aBd; vCv = aCv; vBm = aBm; vOPos = position;
vWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;
`;
const FDECL = `varying vec3 vCol; varying float vSel; varying float vMus; varying float vRnd; varying vec2 vFib; varying float vFw;
varying float vBd; varying vec2 vCv; varying vec3 vOPos; varying vec3 vWPos; varying float vBm;
uniform float uTime; uniform vec3 uKeyV; uniform vec3 uRimV; uniform sampler2D uFibA; uniform sampler2D uFibN;
uniform float uScanY; uniform vec3 uContourDir; uniform float uDot; uniform mat3 normalMatrix;
uniform vec3 uRimA; uniform vec3 uRimAD; uniform vec3 uRimB; uniform vec3 uRimBD; uniform float uRimP;
uniform vec3 uBandC; uniform float uBandY; uniform float uBandW;
float hash13(vec3 p) { p = fract(p * 0.1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y) * p.z); }
vec3 hash33(vec3 p) { p = fract(p * vec3(0.1031, 0.1030, 0.0973)); p += dot(p, p.yxz + 33.33); return fract((p.xxy + p.yxx) * p.zyx); }
float vnoise(vec3 p) { vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(hash13(i), hash13(i + vec3(1, 0, 0)), f.x), mix(hash13(i + vec3(0, 1, 0)), hash13(i + vec3(1, 1, 0)), f.x), f.y),
             mix(mix(hash13(i + vec3(0, 0, 1)), hash13(i + vec3(1, 0, 1)), f.x), mix(hash13(i + vec3(0, 1, 1)), hash13(i + vec3(1, 1, 1)), f.x), f.y), f.z); }
float fbm(vec3 p) { float a = 0.5, s = 0.0; for (int i = 0; i < 5; i++) { s += a * vnoise(p); p = p * 2.03 + 11.7; a *= 0.5; } return s; }
// a line at every integer of x, w wide (in units of x), smoothed over a pixel; fades out where lines crowd the pixels
float lineAA(float x, float w) { float d = abs(fract(x - 0.5) - 0.5); float f = fwidth(x);
  return (1.0 - smoothstep(w * 0.5 - f * 0.5, w * 0.5 + f * 0.75, d)) * (1.0 - smoothstep(0.25, 0.6, f)); }
float borderLine(float w) { float f = fwidth(vBd); return 1.0 - smoothstep(w - f, w + f, vBd); }
vec3 fibreNormal(vec3 n, float k) {
  vec3 q0 = dFdx(-vViewPosition), q1 = dFdy(-vViewPosition); vec2 st0 = dFdx(vFib), st1 = dFdy(vFib);
  vec3 q1p = cross(q1, n), q0p = cross(n, q0); vec3 ft = q1p * st0.x + q0p * st1.x, fb = q1p * st0.y + q0p * st1.y;
  float det = max(dot(ft, ft), dot(fb, fb)); vec3 mn = texture2D(uFibN, vFib).xyz * 2.0 - 1.0; mn.xy *= k;
  return (det > 0.0 && k > 0.001) ? normalize(mat3(ft * inversesqrt(det), fb * inversesqrt(det), n) * mn) : n; }
// the direction the fibres run, in view space: the surface gradient of the along-fibre coordinate
vec3 fibreDir(vec3 n) { vec3 dpx = dFdx(-vViewPosition), dpy = dFdy(-vViewPosition); float dx = dFdx(vFib.y), dy = dFdy(vFib.y);
  vec3 r1 = cross(dpy, n), r2 = cross(n, dpx); float det = dot(dpx, r1); vec3 g = (r1 * dx + r2 * dy) / (abs(det) > 1e-14 ? det : 1e-14);
  g -= n * dot(g, n); return length(g) > 1e-8 ? normalize(g) : vec3(0.0, 1.0, 0.0); }
`;
function physical(params, parts, extra = {}) {
  const m = new THREE.MeshPhysicalMaterial(params);
  m.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, U, extra);
    sh.vertexShader = VDECL + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n' + VBODY);
    let f = sh.fragmentShader.replace('#include <clipping_planes_pars_fragment>', '#include <clipping_planes_pars_fragment>\n' + FDECL + (parts.decl || ''));
    const at = (chunk, code) => { if (code) { const k = `#include <${chunk}>`; if (!f.includes(k)) throw new Error('no chunk ' + chunk); f = f.replace(k, `${k}\n${code}`); } };
    at('color_fragment', parts.col); at('metalnessmap_fragment', parts.rough); at('normal_fragment_maps', parts.nrm);
    at('emissivemap_fragment', (parts.emis || '') + RIM); at('lights_physical_fragment', parts.phys); at('opaque_fragment', parts.out);
    sh.fragmentShader = f;
  };
  m.customProgramCacheKey = () => JSON.stringify(parts) + JSON.stringify(Object.keys(extra));
  return m;
}

// ------------------------------------------------------------------ the looks
const STONE_COL = `float fa = texture2D(uFibA, vFib).r;
float fibShade = mix(1.0, mix(0.5, 1.1, smoothstep(0.69, 1.0, fa)), vFw * mix(0.55, 1.0, vSel));
vec3 baseC = mix(vec3(0.227, 0.238, 0.258), vCol, vSel) * fibShade;
diffuseColor.rgb = baseC;`;
const LIGHTS = {
  studio: { key: ['#fff3e8', 2.6, [-2.0, 2.6, 1.6]], rim: ['#dfe8ff', 1.5, [2.2, 1.4, -3.5]], fill: ['#e8ecff', 0.35, [2.5, 0, 1.5]],
    hemi: ['#ffffff', '#3a3d42', 0.55], env: 0.35, bg: { c0: '#2a2e34', c1: '#17191c' } },
  museum: { key: ['#ffd7a6', 5.5, [0.3, 4.0, 0.25]], rim: ['#9fb4ff', 0.6, [2.2, 1.0, -3.5]], fill: ['#ffffff', 0.0, [2.5, 0, 1.5]],
    hemi: ['#ffffff', '#000000', 0.02], env: 0.03, exposure: 0.95, bg: { c0: '#4a3a2b', c1: '#030202', cy: 0.08, r: 0.8 } },
  neon: { key: ['#ffffff', 0.12, [0.2, 0.6, 3.0]], rim: ['#ff2d95', 2.6, [-3.2, 0.9, -1.8]], fill: ['#22d3ff', 2.6, [3.2, 1.1, -1.6]],
    hemi: ['#3a2a66', '#000000', 0.05], env: 0.02, bg: { c0: '#1a0f2a', c1: '#030207' }, bloom: [0.45, 0.4, 0.8] },
  sunset: { key: ['#ffab66', 3.6, [-3.2, 0.5, 0.9]], rim: ['#ffe0b8', 0.8, [2.5, 1.0, -3.0]], fill: ['#7b9cff', 0.25, [2.5, 0.5, 1.5]],
    hemi: ['#6f8fd8', '#2a1a14', 0.6], env: 0.15, bg: { linear: ['#2c3966', '#7a5f84', '#f0a06a'] } },
};
const LOOKS = {
  // today's app: grey stone, the selected muscles in their colours with their fibres
  today: () => ({ ...LIGHTS[spec.light || 'studio'], parts: [{ mat: physical({ roughness: 0.55, metalness: 0 }, {
    col: STONE_COL, nrm: 'normal = fibreNormal(normal, vFw * mix(0.5, 0.9, vSel));',
    emis: 'totalEmissiveRadiance += vCol * vSel * 0.1 * fibShade;' }) }] }),

  // white marble, the selected muscles inlaid as coloured stones (Florentine pietra dura)
  marble: () => ({ key: ['#ffe9cf', 3.4, [-1.4, 3.0, 1.3]], rim: ['#cfdcff', 1.1, [2.2, 1.4, -3.5]], fill: ['#fff', 0.12, [2.5, 0, 1.5]],
    hemi: ['#ffffff', '#1d1a17', 0.25], env: 0.5, bg: { c0: '#3a332c', c1: '#0c0a09', cy: 0.3 }, exposure: 0.85,
    parts: [{ mat: physical({ roughness: 0.3, metalness: 0, clearcoat: 0.5, clearcoatRoughness: 0.1 }, {
      col: `vec3 p = vOPos * 7.0;
float w = fbm(p * 0.8);
float m = sin(dot(vOPos, vec3(9.0, 14.0, 5.0)) + w * 9.0 + fbm(p * 2.0) * 2.0);
float m2 = sin(dot(vOPos, vec3(-20.0, 7.0, 13.0)) + fbm(p * 1.7 + 3.0) * 7.0);
float m3 = sin(dot(vOPos, vec3(31.0, -12.0, 22.0)) + fbm(p * 3.1 + 9.0) * 6.0);
float vein = clamp(pow(1.0 - abs(m), 10.0) + 0.6 * pow(1.0 - abs(m2), 22.0) + 0.35 * pow(1.0 - abs(m3), 40.0), 0.0, 1.0);
float cloud = smoothstep(0.35, 0.75, fbm(p * 1.3 + 5.0));
vec3 white = vec3(0.72, 0.71, 0.68) * (0.93 + 0.1 * fbm(p * 3.0));
vec3 stoneC = mix(mix(white, vec3(0.52, 0.53, 0.54), cloud * 0.35), vec3(0.26, 0.28, 0.31), vein * 0.6);
float bandG = 0.5 + 0.5 * sin(fbm(p * 2.2 + 7.0) * 22.0 + vOPos.y * 30.0);
vec3 gem = vCol * mix(0.6, 1.0, bandG) * (0.85 + 0.2 * fbm(p * 6.0));
gem = mix(gem, vec3(0.86, 0.80, 0.70), vein * 0.45);
vec3 baseC = mix(stoneC, gem, vSel) * mix(0.8, 1.0, smoothstep(-1.2, 0.2, vCv.y));
diffuseColor.rgb = baseC;`,
      rough: 'roughnessFactor = mix(0.34, 0.22, vSel); metalnessFactor = 0.0;',
      nrm: 'normal = fibreNormal(normal, vFw * mix(0.22, 0.6, vSel));',
      emis: 'totalEmissiveRadiance += baseC * 0.05 * (1.0 + vSel);',
      phys: 'material.clearcoat = mix(0.3, 0.6, vSel); material.clearcoatRoughness = 0.08;' }) }] }),

  // a bronze écorché: polished on the raised parts, green patina in the hollows, the selected muscles gilded
  bronze: () => ({ key: ['#ffe2bd', 3.2, [-1.6, 2.8, 1.4]], rim: ['#bcd2ff', 2.4, [2.4, 1.6, -3.2]], fill: ['#fff', 0.2, [2.5, 0, 1.5]],
    hemi: ['#ffffff', '#1d1a17', 0.15], env: 0.55, bg: { c0: '#2e261d', c1: '#080605', cy: 0.32 },
    parts: [{ mat: physical({ roughness: 0.4, metalness: 1 }, {
      col: `float n1 = fbm(vOPos * 30.0), n2 = fbm(vOPos * 6.0 + 3.0);
float cav = smoothstep(0.3, -0.8, vCv.y + (n1 - 0.5) * 1.1);
float hi = smoothstep(0.1, 1.3, vCv.x + vCv.y * 0.6);
vec3 bronze = mix(vec3(0.10, 0.05, 0.025), vec3(0.40, 0.23, 0.11), hi) * (0.8 + 0.35 * n2);
vec3 patina = mix(vec3(0.08, 0.22, 0.18), vec3(0.20, 0.36, 0.29), n1);
vec3 gold = vec3(1.0, 0.70, 0.28) * (0.9 + 0.15 * n1);
float pat = cav * (1.0 - vSel) * 0.9;
vec3 baseC = mix(mix(bronze, gold, vSel), patina, pat);
diffuseColor.rgb = baseC;`,
      rough: 'metalnessFactor = 1.0 - pat; roughnessFactor = mix(mix(mix(0.55, 0.3, hi), 0.85, pat), 0.2, vSel);',
      nrm: 'normal = fibreNormal(normal, vFw * mix(0.35, 0.55, vSel));' }) }] }),

  // glazed white porcelain, gold seams on every muscle border (kintsugi), cobalt brushwork along the selected fibres
  porcelain: () => ({ key: ['#ffffff', 2.3, [-2.0, 2.6, 1.8]], rim: ['#e6eeff', 1.0, [2.2, 1.4, -3.5]], fill: ['#ffffff', 0.45, [2.5, 0, 1.5]],
    hemi: ['#ffffff', '#8a8580', 0.45], env: 0.8, bg: { c0: '#fbf9f5', c1: '#d6d0c6', cy: 0.35 }, exposure: 0.92,
    parts: [{ mat: physical({ roughness: 0.32, metalness: 0, clearcoat: 1, clearcoatRoughness: 0.04 }, {
      col: `vec3 glaze = vec3(0.86, 0.87, 0.86) * (0.97 + 0.03 * fbm(vOPos * 20.0));
float stroke = lineAA(vFib.x * 8.0, 0.45) * vFw;
float wash = 0.3 + 0.2 * fbm(vOPos * 25.0);
vec3 baseC = mix(glaze, vec3(0.012, 0.035, 0.26), vSel * clamp(wash + stroke * 0.95, 0.0, 1.0));
float seam = borderLine(0.0013);
diffuseColor.rgb = mix(baseC, vec3(1.0, 0.70, 0.28), seam);`,
      rough: 'roughnessFactor = mix(0.32, 0.2, seam); metalnessFactor = seam;',
      phys: 'material.clearcoat = 1.0 - seam; material.clearcoatRoughness = 0.04;' }) }] }),

  // an anatomical wax (the Florence collections): deep red striated muscle, ivory fascia lines, varnished
  wax: () => ({ key: ['#ffe4c4', 2.8, [-1.6, 2.8, 1.5]], rim: ['#ffd9c9', 1.0, [2.2, 1.4, -3.5]], fill: ['#fff', 0.2, [2.5, 0, 1.5]],
    hemi: ['#ffffff', '#24120e', 0.3], env: 0.45, bg: { c0: '#3a1d17', c1: '#0b0605', cy: 0.32 }, exposure: 0.95,
    parts: [{ mat: physical({ roughness: 0.38, metalness: 0, clearcoat: 0.8, clearcoatRoughness: 0.14, sheen: 0.4,
      sheenColor: col('#ff9f8a'), sheenRoughness: 0.6 }, {
      col: `float fa = texture2D(uFibA, vFib).r;
vec3 red = mix(vec3(0.15, 0.014, 0.011), vec3(0.42, 0.085, 0.06), smoothstep(0.55, 1.0, fa));
red = mix(vec3(0.24, 0.035, 0.025), red, vFw) * mix(0.8, 1.0, vSel);
vec3 ivory = vec3(0.74, 0.62, 0.46);
float fascia = borderLine(0.0009) * vMus;
vec3 baseC = mix(ivory, red, vMus);
baseC = mix(baseC, baseC * vec3(1.9, 1.2, 1.0) + vec3(0.05, 0.008, 0.0), vSel);
baseC = mix(baseC, ivory * 0.9, fascia * 0.8);
diffuseColor.rgb = baseC;`,
      nrm: 'normal = fibreNormal(normal, vFw * 0.85);',
      emis: 'totalEmissiveRadiance += baseC * (0.04 + 0.18 * vSel);' }) }] }),

  // a glass body (the Dresden "glass man"): a clear shell with the selected muscles glowing inside
  glass: () => ({ key: ['#dfe9ff', 1.6, [-2.0, 2.6, 1.6]], rim: ['#bfe1ff', 2.2, [2.2, 1.4, -3.5]], fill: ['#fff', 0.2, [2.5, 0, 1.5]],
    hemi: ['#9ab8ff', '#05070c', 0.3], env: 0.7, bg: { c0: '#13233f', c1: '#03050a', cy: 0.36 }, bloom: [0.55, 0.45, 0.3],
    parts: [
      { mat: physical({ roughness: 0.3, metalness: 0 }, {
        col: 'if (vSel < 0.5) discard; float fa = texture2D(uFibA, vFib).r; diffuseColor.rgb = vCol * 0.55;',
        nrm: 'normal = fibreNormal(normal, vFw * 0.8);',
        emis: 'totalEmissiveRadiance += vCol * (0.12 + 0.3 * smoothstep(0.7, 1.0, fa));' }, { uInflate: { value: -0.004 } }) },
      { order: 2, mat: Object.assign(physical({ color: 0x050608, roughness: 0.05, metalness: 0, clearcoat: 1, clearcoatRoughness: 0.03,
        transparent: true, depthWrite: false }, {
        out: `vec3 nG = normalize(normal); vec3 vG = normalize(vViewPosition);
float fr = pow(1.0 - clamp(dot(nG, vG), 0.0, 1.0), 3.0);
float etch = borderLine(0.0007) * vMus * (1.0 - vSel);
gl_FragColor = vec4(outgoingLight + vec3(0.55, 0.75, 1.0) * (fr * 0.3 + etch * 0.25), clamp(0.03 + fr * 0.7 + etch * 0.3, 0.0, 1.0));` })) },
    ] }),

  // a holographic body scan: cyan rim light, scan lines, a bright band sweeping the body, the selected muscles filled
  hologram: () => ({ key: ['#fff', 1, [-2.0, 2.6, 1.6]], rim: ['#fff', 1, [2.2, 1.4, -3.5]], fill: ['#fff', 0, [0, 0, 1]],
    hemi: ['#fff', '#000', 0], env: 0, bg: { c0: '#062233', c1: '#010409', cy: 0.45 }, bloom: [0.7, 0.5, 0.06], prepass: true,
    parts: [{ order: 2, mat: Object.assign(physical({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }, {
      out: `vec3 nH = normalize(normal); vec3 vH = normalize(vViewPosition);
float fr = pow(1.0 - clamp(dot(nH, vH), 0.0, 1.0), 2.2);
vec3 cyan = vec3(0.12, 0.72, 1.0);
float scan = lineAA(vWPos.y * 220.0, 0.25);
float band = exp(-pow((vWPos.y - uScanY) / 0.01, 2.0));
float trail = smoothstep(uScanY - 0.3, uScanY, vWPos.y) * step(vWPos.y, uScanY);
float fib = lineAA(vFib.x * 8.0, 0.16) * vFw;
float edge = borderLine(0.0008) * vMus;
vec3 c = cyan * (0.012 + fr * 0.32 + scan * 0.025 + edge * 0.22 * (1.0 - vSel) + fib * 0.05 * (1.0 - vSel));
c += vec3(0.75, 0.95, 1.0) * band * 0.7 + cyan * trail * 0.04;
float lit = 0.3 + 0.7 * clamp(dot(nH, uKeyV), 0.0, 1.0);
c += vSel * vCol * (0.12 * lit + fr * 0.35 + fib * 0.3);
gl_FragColor = vec4(c, 1.0);` })) }] }),

  // obsidian black, the fibres drawn as thin neon lines; the selected muscles' fibres glow in their colours
  neon: () => ({ key: ['#dfe6ff', 0.45, [-2.0, 2.6, 1.6]], rim: ['#cfd8ff', 1.3, [2.2, 1.4, -3.5]], fill: ['#fff', 0.05, [2.5, 0, 1.5]],
    hemi: ['#ffffff', '#000000', 0.05], env: 0.06, bg: { c0: '#14161c', c1: '#030304', cy: 0.36 }, bloom: [0.9, 0.4, 0.6],
    parts: [{ mat: physical({ roughness: 0.7, metalness: 0, specularIntensity: 0.35 }, {
      col: 'diffuseColor.rgb = vec3(0.012, 0.013, 0.016);',
      emis: `float fib = lineAA(vFib.x * 8.0, 0.22) * vFw;
float edge = borderLine(0.0007) * vMus;
float flow = 0.55 + 0.45 * sin(vFib.y * 25.0 - uTime * 3.0 + vRnd * 6.28);
totalEmissiveRadiance += vec3(0.55, 0.62, 0.75) * (fib * 0.06 + edge * 0.06) * (1.0 - vSel);
totalEmissiveRadiance += vSel * vCol * (fib * 2.2 * flow + 0.03 + edge * 0.8);` }) }] }),

  // liquid chrome in a pastel studio; the selected muscles candy-coloured metal with a thin-film sheen
  chrome: () => ({ key: ['#ffffff', 0.8, [-2.0, 2.6, 1.6]], rim: ['#ffffff', 0.6, [2.2, 1.4, -3.5]], fill: ['#fff', 0.2, [2.5, 0, 1.5]],
    hemi: ['#ffffff', '#555', 0.05], env: 0.85, envKind: 'pastel', bg: { linear: ['#f6dcea', '#e9e2f4', '#b9c6ef'] }, bloom: [0.3, 0.4, 0.9],
    parts: [{ mat: physical({ roughness: 0.08, metalness: 1, iridescence: 1, iridescenceIOR: 1.6, iridescenceThicknessRange: [250, 620] }, {
      col: 'vec3 baseC = mix(vec3(0.93, 0.93, 0.95), vCol * 1.1, vSel * 0.9); diffuseColor.rgb = baseC;',
      rough: 'metalnessFactor = 1.0; roughnessFactor = mix(0.06, 0.16, vSel);',
      nrm: 'normal = fibreNormal(normal, vFw * vSel * 0.35);',
      phys: 'material.iridescence = vSel * 0.8;' }) }] }),

  // mother-of-pearl: a thin-film shimmer that changes with the angle, the selected muscles in pastel tints
  pearl: () => ({ key: ['#ffffff', 2.0, [-2.0, 2.6, 1.6]], rim: ['#ffe8f6', 1.2, [2.2, 1.4, -3.5]], fill: ['#eef0ff', 0.5, [2.5, 0, 1.5]],
    hemi: ['#ffffff', '#9a90a8', 0.4], env: 0.9, envKind: 'pastel', bg: { c0: '#f5f1f8', c1: '#cdc5da', cy: 0.35 }, exposure: 0.9,
    parts: [{ mat: physical({ roughness: 0.3, metalness: 0, iridescence: 1, iridescenceIOR: 1.35, iridescenceThicknessRange: [200, 900],
      sheen: 0.5, sheenColor: col('#ffd9ef'), sheenRoughness: 0.5, clearcoat: 0.7, clearcoatRoughness: 0.1 }, {
      col: 'vec3 pearlC = vec3(0.78, 0.76, 0.76) * (0.96 + 0.05 * fbm(vOPos * 18.0)); diffuseColor.rgb = mix(pearlC, mix(pearlC, vCol, 0.7), vSel);',
      emis: 'float ndvP = clamp(dot(normalize(normal), normalize(vViewPosition)), 0.0, 1.0); vec3 film = 0.5 + 0.5 * cos(6.2832 * (vec3(0.0, 0.33, 0.67) + (1.0 - ndvP) * 1.3 + fbm(vOPos * 9.0) * 0.5)); diffuseColor.rgb *= mix(vec3(1.0), film, 0.45); totalEmissiveRadiance += film * 0.03;',
      rough: 'roughnessFactor = 0.28; metalnessFactor = 0.0;',
      nrm: 'normal = fibreNormal(normal, vFw * mix(0.2, 0.55, vSel));',
      phys: 'material.iridescence = mix(0.7, 1.0, vSel);' }) }] }),

  // satin: a highlight that runs across each muscle's fibres, like light on silk thread; it moves as the body turns
  satin: () => ({ key: ['#fff4ea', 1.4, [-2.0, 2.6, 1.6]], rim: ['#c9d8ff', 1.6, [2.2, 1.4, -3.5]], fill: ['#fff', 0.15, [2.5, 0, 1.5]],
    hemi: ['#ffffff', '#000000', 0.15], env: 0.25, bg: { c0: '#1a1720', c1: '#050407', cy: 0.36 }, bloom: [0.25, 0.35, 0.9],
    parts: [{ mat: physical({ roughness: 0.85, metalness: 0, specularIntensity: 0.3 }, {
      col: 'vec3 baseC = mix(vec3(0.03, 0.03, 0.035), vCol * 0.2, vSel); diffuseColor.rgb = baseC;',
      emis: `vec3 nS = normalize(normal); vec3 vS = normalize(vViewPosition);
vec3 tS = fibreDir(nS);
float faS = texture2D(uFibA, vFib).r;
tS = normalize(tS + nS * (faS - 0.5) * 0.35);
vec3 tint = mix(vec3(0.42, 0.45, 0.52), vCol * 1.7 + 0.05, vSel);
float s = 0.0;
for (int i = 0; i < 2; i++) {
  vec3 l = i == 0 ? uKeyV : uRimV;
  vec3 h = normalize(l + vS);
  float th = dot(tS, h);
  float kk = sqrt(max(0.0, 1.0 - th * th));
  float nl = smoothstep(-0.2, 0.5, dot(nS, l));
  s += (pow(kk, 80.0) * 1.6 + pow(kk, 12.0) * 0.16) * nl * (i == 0 ? 1.0 : 0.8);
}
totalEmissiveRadiance += tint * s * vMus * mix(0.05, 1.0, vSel) * step(0.001, vFw);` }) }] }),

  // grey volcanic stone; the selected muscles grown over with coloured crystal (after Daniel Arsham's eroded casts)
  crystal: () => ({ key: ['#fff1e0', 3.0, [-1.6, 2.8, 1.5]], rim: ['#d6e4ff', 1.6, [2.2, 1.4, -3.5]], fill: ['#fff', 0.2, [2.5, 0, 1.5]],
    hemi: ['#ffffff', '#202124', 0.3], env: 0.8, bg: { c0: '#33363b', c1: '#0c0d0f', cy: 0.34 }, bloom: [0.45, 0.35, 0.75],
    parts: [{ mat: physical({ roughness: 0.9, metalness: 0, clearcoat: 1, clearcoatRoughness: 0.02 }, {
      col: `vec3 q = vOPos * 55.0; vec3 ip = floor(q), fp = fract(q);
float d1 = 8.0, d2 = 8.0; vec3 cid = vec3(0.0);
for (int z = -1; z <= 1; z++) for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
  vec3 g = vec3(float(x), float(y), float(z)); vec3 r = g + hash33(ip + g) - fp; float d = dot(r, r);
  if (d < d1) { d2 = d1; d1 = d; cid = ip + g; } else if (d < d2) { d2 = d; } }
float edgeC = smoothstep(0.0, 0.09, sqrt(d2) - sqrt(d1));
vec3 cr = hash33(cid * 1.7 + 3.1);
float grain = fbm(vOPos * 60.0);
vec3 stoneC = vec3(0.30, 0.295, 0.29) * (0.72 + 0.45 * grain) * (0.88 + 0.24 * hash13(floor(vOPos * 900.0)));
stoneC *= mix(0.7, 1.0, smoothstep(-1.2, 0.2, vCv.y));
vec3 crystalC = vCol * (0.5 + 0.7 * cr.x) * mix(0.3, 1.0, edgeC);
vec3 baseC = mix(stoneC, crystalC, vSel);
diffuseColor.rgb = baseC;`,
      nrm: 'if (vSel > 0.5) { vec3 jit = normalize(cr * 2.0 - 1.0); normal = normalize(normal + (normalMatrix * jit) * 0.8); }',
      rough: 'roughnessFactor = mix(0.92, 0.05 + cr.y * 0.1, vSel); metalnessFactor = 0.0;',
      phys: 'material.clearcoat = vSel; material.clearcoatRoughness = 0.02;',
      emis: 'totalEmissiveRadiance += vSel * vCol * (0.07 + 0.3 * pow(cr.z, 8.0)) * edgeC;' }) }] }),

  // an engraved anatomy plate: ink hatching along the fibres, cross-hatched in shadow, the selected muscles washed in colour
  engraving: () => ({ key: ['#fff', 1, [-2.0, 2.4, 1.8]], rim: ['#fff', 1, [2.2, 1.4, -3.5]], fill: ['#fff', 0, [0, 0, 1]],
    hemi: ['#fff', '#000', 0], env: 0, tone: 'none', bg: { c0: '#e6dcc7', c1: '#c4b493', cy: 0.4, r: 0.85, grain: 0.035 },
    parts: [{ mat: physical({}, { out: `vec3 nE = normalize(normal); vec3 vE = normalize(vViewPosition);
float tone = clamp(0.08 + 0.92 * pow(clamp(dot(nE, uKeyV), 0.0, 1.0), 1.5), 0.0, 1.0) * mix(0.65, 1.0, smoothstep(-1.2, 0.3, vCv.y));
float dark = 1.0 - tone;
vec3 paper = vec3(0.74, 0.66, 0.52);
bool onFib = vMus * vFw > 0.0;
float hx = onFib ? vFib.x * 8.0 : vOPos.y * 330.0;
float h1 = lineAA(hx, clamp(0.06 + dark * 1.1, 0.0, 0.85));
float hy = onFib ? vFib.y * 10.0 + vFib.x * 2.5 : (vOPos.x * 0.7 + vOPos.z * 0.7 - vOPos.y * 0.3) * 300.0;
float h2 = lineAA(hy, clamp((dark - 0.5) * 1.3, 0.0, 0.6));
float edge = 1.0 - smoothstep(0.1, 0.3, dot(nE, vE));
float seam = borderLine(0.0005) * vMus;
vec3 wash = mix(vec3(1.0), clamp(vCol * 1.7 + 0.06, 0.0, 1.0), 0.8);
vec3 tint = paper * mix(vec3(1.0), wash, vSel);
float ink = clamp(max(max(max(h1, h2) * 0.88, edge), seam * 0.75), 0.0, 1.0);
gl_FragColor = vec4(mix(tint, vec3(0.05, 0.035, 0.025), ink), 1.0);` }) }] }),

  // a topographic map: lines at every 5.5 mm of depth toward the viewer, the selected muscles in stepped colour bands
  contour: () => ({ key: ['#fff', 1, [-2.0, 2.6, 1.6]], rim: ['#fff', 1, [2.2, 1.4, -3.5]], fill: ['#fff', 0, [0, 0, 1]],
    hemi: ['#fff', '#000', 0], env: 0, bg: { c0: '#0b1621', c1: '#020509', cy: 0.4 }, bloom: [0.6, 0.4, 0.2],
    parts: [{ mat: physical({}, { out: `vec3 nC = normalize(normal);
float z = dot(vWPos, uContourDir) * 180.0;
float l1 = lineAA(z, 0.14), l5 = lineAA(z / 5.0, 0.055);
float shade = 0.25 + 0.75 * clamp(dot(nC, uKeyV), 0.0, 1.0);
float band = floor(fract(z / 5.0) * 5.0) / 5.0;
vec3 ink = vec3(0.3, 0.85, 1.0);
vec3 c = mix(vec3(0.006, 0.012, 0.02) * shade, vCol * (0.06 + 0.25 * band) * shade, vSel);
c += mix(ink * 0.3, vCol * 1.5 + 0.08, vSel) * (l1 * 0.55 + l5 * 0.9);
c += ink * borderLine(0.0007) * vMus * 0.07 * (1.0 - vSel);
gl_FragColor = vec4(c, 1.0);` }) }] }),

  // a risograph print: halftone dots in two inks on paper, printed a touch out of register
  riso: () => ({ key: ['#fff', 1, [-2.0, 2.6, 1.6]], rim: ['#fff', 1, [2.2, 1.4, -3.5]], fill: ['#fff', 0, [0, 0, 1]],
    hemi: ['#fff', '#000', 0], env: 0, tone: 'none', bg: { c0: '#f2efe8', c1: '#e2dccf', cy: 0.4, grain: 0.03 },
    parts: [{ mat: physical({}, { out: `vec3 nR = normalize(normal); vec3 vR = normalize(vViewPosition);
float dark = 1.0 - clamp(dot(nR, uKeyV) * 0.85 + 0.15, 0.0, 1.0);
vec2 p1 = mat2(0.966, 0.259, -0.259, 0.966) * (gl_FragCoord.xy / uDot);
float d1 = length(fract(p1) - 0.5), f1 = fwidth(d1), r1 = sqrt(clamp(dark * 0.95 + 0.05, 0.0, 1.0)) * 0.56;
float blue = 1.0 - smoothstep(r1 - f1, r1 + f1, d1);
vec2 p2 = mat2(0.259, 0.966, -0.966, 0.259) * ((gl_FragCoord.xy + vec2(2.0, -1.5)) / uDot);
float d2 = length(fract(p2) - 0.5), f2 = fwidth(d2), r2 = sqrt(clamp(0.5 + dark * 0.5, 0.0, 1.0)) * 0.64 * vSel;
float inkS = 1.0 - smoothstep(r2 - f2, r2 + f2, d2);
vec3 c = vec3(0.89, 0.86, 0.80);
c *= mix(vec3(1.0), vec3(0.06, 0.2, 0.72), blue * (1.0 - vSel * 0.65));
c *= mix(vec3(1.0), clamp(vCol * 1.25, 0.0, 1.0), inkS);
c = mix(c, vec3(0.04, 0.1, 0.45), (1.0 - smoothstep(0.08, 0.24, dot(nR, vR))) * 0.85);
gl_FragColor = vec4(c, 1.0);` }) }] }),

  // a gym-machine placard: flat grey muscle blocks parted by black gaps, a white outline, the worked muscles in flat colour
  placard: () => ({ key: ['#fff', 1, [-2.0, 2.6, 1.6]], rim: ['#fff', 1, [2.2, 1.4, -3.5]], fill: ['#fff', 0, [0, 0, 1]],
    hemi: ['#fff', '#000', 0], env: 0, tone: 'none', bg: { c0: '#2e2d2a', c1: '#1b1a18', cy: 0.45, r: 0.95, grain: 0.07 },
    outline: spec.outline ?? 0, print: { w: spec.printW ?? 3.2, m: spec.printM ?? 14, thr: spec.printThr ?? 0.05 },
    parts: [{ mat: physical({}, { out: `vec3 nP = normalize(normal);
float fP = fwidth(vBm);
float block = smoothstep(${(spec.gut ?? 0.013).toFixed(4)} - fP, ${(spec.gut ?? 0.013).toFixed(4)} + fP, vBm) * vMus;
vec3 fillP = mix(vec3(0.391, 0.371, 0.439), vCol, vSel);
fillP *= 1.0 - ${(spec.shade ?? 0).toFixed(3)} * (1.0 - clamp(dot(nP, uKeyV), 0.0, 1.0));
gl_FragColor = vec4(mix(vec3(0.004), fillP, block), 1.0);` }) }] }),

  // debug: channels of the body data (spec.ch: bd | fib | fw | dir)
  debug: () => ({ key: ['#fff', 1, [-2.0, 2.6, 1.6]], rim: ['#fff', 1, [2.2, 1.4, -3.5]], fill: ['#fff', 0, [0, 0, 1]],
    hemi: ['#fff', '#000', 0], env: 0, tone: 'none', bg: { c0: '#333', c1: '#111' },
    parts: [{ mat: physical({}, { out: `vec3 nD = normalize(normal);
vec3 dbg = vec3(0.0);
${{ bd: 'dbg = vec3(vBd * 33.0, borderLine(0.0007), fwidth(vBd) * 300.0);', fib: 'dbg = vec3(fract(vFib.x), fract(vFib.y), vFw);',
  dir: 'dbg = fibreDir(nD) * 0.5 + 0.5;', fw: 'dbg = vec3(vFw, vMus, vSel);' }[spec.ch || 'bd']}
gl_FragColor = vec4(dbg, 1.0);` }) }] }),
  // a body of light points (a data sculpture); the selected muscles' points bright in their colours
  points: () => ({ key: ['#fff', 1, [-2.0, 2.6, 1.6]], rim: ['#fff', 1, [2.2, 1.4, -3.5]], fill: ['#fff', 0, [0, 0, 1]],
    hemi: ['#fff', '#000', 0], env: 0, bg: { c0: '#0b1020', c1: '#010205', cy: 0.4 }, bloom: [0.75, 0.45, 0.04], points: true, parts: [] }),
};

// ------------------------------------------------------------------ build the scene for the chosen look
const look = LOOKS[spec.look || 'today']();
if (spec.light && LIGHTS[spec.light] && spec.look !== 'today') Object.assign(look, LIGHTS[spec.light]);
function bgTexture(b) {
  const c = document.createElement('canvas'); c.width = Math.round(W / 2); c.height = Math.round(H / 2);
  const g = c.getContext('2d');
  let gr;
  if (b.linear) { gr = g.createLinearGradient(0, 0, 0, c.height); b.linear.forEach((s, i) => gr.addColorStop(i / (b.linear.length - 1), s)); }
  else {
    const cy = c.height * (b.cy ?? 0.38), r = Math.max(c.width, c.height) * (b.r ?? 0.75);
    gr = g.createRadialGradient(c.width / 2, cy, 4, c.width / 2, cy, r); gr.addColorStop(0, b.c0); gr.addColorStop(1, b.c1);
  }
  g.fillStyle = gr; g.fillRect(0, 0, c.width, c.height);
  if (b.grain) {
    const d = g.getImageData(0, 0, c.width, c.height);
    for (let i = 0; i < d.data.length; i += 4) { const n = (Math.random() - 0.5) * 255 * b.grain; d.data[i] += n; d.data[i + 1] += n; d.data[i + 2] += n; }
    g.putImageData(d, 0, 0);
  }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}
scene.background = bgTexture(spec.bg || look.bg);
renderer.toneMapping = look.tone === 'none' ? THREE.NoToneMapping : THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = spec.exposure || look.exposure || 1;
const pmrem = new THREE.PMREMGenerator(renderer);
if (look.envKind === 'pastel') {
  // a pastel photo studio: a gradient sky, a bright horizon, a few soft boxes
  const es = new THREE.Scene();
  const sky = new THREE.Mesh(new THREE.SphereGeometry(10, 64, 32), new THREE.ShaderMaterial({ side: THREE.BackSide,
    vertexShader: 'varying vec3 vP; void main() { vP = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: `varying vec3 vP; void main() { float y = vP.y;
      vec3 top = vec3(1.0, 0.62, 0.82), mid = vec3(1.0, 0.97, 0.95), low = vec3(0.18, 0.24, 0.75), floorC = vec3(0.02, 0.02, 0.05);
      vec3 c = y > 0.0 ? mix(mid, top, smoothstep(0.0, 0.7, y)) : mix(mid, mix(low, floorC, smoothstep(-0.3, -0.9, y)), smoothstep(0.0, -0.25, y));
      float band = smoothstep(0.32, 0.36, y) * (1.0 - smoothstep(0.44, 0.48, y)); c = mix(c, vec3(0.04, 0.04, 0.08), band * 0.9);
      gl_FragColor = vec4(c, 1.0); }` }));
  es.add(sky);
  for (const [x, y, z, s, c] of [[-4, 3, 3, 3, '#ffffff'], [5, 1, -2, 2.5, '#ffd0f0'], [0, 6, -4, 4, '#ffffff'], [-5, 0.5, -3, 2, '#9fd4ff']]) {
    const b = new THREE.Mesh(new THREE.PlaneGeometry(s, s * 0.6), new THREE.MeshBasicMaterial({ color: col(c).multiplyScalar(3), side: THREE.DoubleSide }));
    b.position.set(x, y, z); b.lookAt(0, 1, 0); es.add(b);
  }
  scene.environment = pmrem.fromScene(es, 0.02).texture;
} else if (look.env) scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = look.env ?? 0.35;
if (look.hemi && look.hemi[2] > 0) scene.add(new THREE.HemisphereLight(col(look.hemi[0]), col(look.hemi[1]), look.hemi[2]));
const lamp = (d) => { const l = new THREE.DirectionalLight(col(d[0]), d[1]); l.position.fromArray(d[2]); camera.add(l); return l; };
const key = lamp(look.key), rim = lamp(look.rim); lamp(look.fill);
const keyTarget = new THREE.Object3D(); scene.add(keyTarget); key.target = keyTarget; rim.target = keyTarget;
key.castShadow = !spec.backdrop; key.shadow.mapSize.set(2048, 2048); key.shadow.bias = -0.0004; key.shadow.normalBias = 0.015;
Object.assign(key.shadow.camera, { left: -1.2, right: 1.2, top: 1.2, bottom: -1.2, near: 0.1, far: 20 });

// copies: [{x, rotY}] places the body more than once (the placard's back and front side by side)
const hullMat = look.outline ? new THREE.ShaderMaterial({ side: THREE.BackSide, uniforms: { uW: { value: look.outline } },
  vertexShader: 'uniform float uW; void main() { gl_Position = projectionMatrix * modelViewMatrix * vec4(position + normal * uW, 1.0); }',
  fragmentShader: 'void main() { gl_FragColor = vec4(1.0); }' }) : null;
for (const cp of spec.copies || [{ x: 0, rotY: 0 }]) {
  const place = (m) => { m.position.x = cp.x || 0; m.rotation.y = cp.rotY || 0; scene.add(m); return m; };
  if (look.prepass) place(new THREE.Mesh(geom, new THREE.MeshBasicMaterial({ colorWrite: false }))).renderOrder = 0;
  if (hullMat) place(new THREE.Mesh(geom, hullMat)).renderOrder = 0;
  for (const p of look.parts) {
    const m = place(new THREE.Mesh(geom, p.mat));
    m.castShadow = !p.mat.transparent; m.receiveShadow = true; m.renderOrder = p.order || 1;
  }
}
if (look.points) {
  const pr = new Float32Array(nV); for (let v = 0; v < nV; v++) pr[v] = Math.random();
  const pg = new THREE.BufferGeometry();
  for (const n of ['position', 'normal', 'aCol', 'aSel']) pg.setAttribute(n, geom.attributes[n]);
  pg.setAttribute('aR', new THREE.BufferAttribute(pr, 1));
  const pts = new THREE.Points(pg, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    uniforms: { uSize: { value: (spec.pointSize || 1.25) * DPR }, uRimA: U.uRimA, uRimAD: U.uRimAD, uRimB: U.uRimB, uRimBD: U.uRimBD, uRimP: U.uRimP,
      uBandC: U.uBandC, uBandY: U.uBandY, uBandW: U.uBandW },
    vertexShader: `attribute vec3 aCol; attribute float aSel; attribute float aR; uniform float uSize; varying vec3 vC;
      uniform vec3 uRimA; uniform vec3 uRimAD; uniform vec3 uRimB; uniform vec3 uRimBD; uniform float uRimP;
      uniform vec3 uBandC; uniform float uBandY; uniform float uBandW;
      void main() { vec4 mv = modelViewMatrix * vec4(position + normal * (aR - 0.5) * 0.006, 1.0); gl_Position = projectionMatrix * mv;
        gl_PointSize = uSize * mix(1.0, 1.7, aSel) * (2.6 / -mv.z) * projectionMatrix[1][1] / 4.33;   // 4.33: the default 26° lens
        vec3 nV = normalize(normalMatrix * normal); float fr = 1.0 - abs(dot(nV, normalize(-mv.xyz)));
        float front = step(0.0, dot(nV, normalize(-mv.xyz)));
        vC = mix(vec3(0.5, 0.68, 1.0) * (0.012 + 0.09 * pow(fr, 2.0)) * mix(0.3, 1.0, front), aCol * mix(0.06, 0.45, front), aSel) * (0.6 + 0.8 * aR);
        vC += pow(fr, uRimP) * 0.25 * (uRimA * smoothstep(-0.15, 0.75, dot(nV, uRimAD)) + uRimB * smoothstep(-0.15, 0.75, dot(nV, uRimBD))) * (0.6 + 0.8 * aR);
        vC += uBandC * exp(-pow((position.y - uBandY) / uBandW, 2.0)) * (0.04 + 0.3 * pow(fr, uRimP)) * (0.6 + 0.8 * aR); }`,
    fragmentShader: 'varying vec3 vC; void main() { float d = length(gl_PointCoord - 0.5); if (d > 0.5) discard; gl_FragColor = vec4(vC * smoothstep(0.5, 0.05, d), 1.0); }' }));
  for (const cp of spec.copies || [{ x: 0, rotY: 0 }]) {
    const c = cp.x || cp.rotY ? pts.clone() : pts; c.position.x = cp.x || 0; c.rotation.y = cp.rotY || 0; scene.add(c);
    if (spec.occlude || spec.backdrop) {
      const o = new THREE.Mesh(geom, new THREE.MeshBasicMaterial({ colorWrite: false }));
      o.position.x = cp.x || 0; o.rotation.y = cp.rotY || 0; o.renderOrder = 0; o.castShadow = true; scene.add(o);
    }
  }
}

// backdrop: a floor curving up into a wall (a photo studio sweep), lit by a spotlight that casts the body's shadow
if (spec.backdrop) {
  const b = spec.backdrop, R = b.radius ?? 0.7, zW = -(b.wallZ ?? 0.55), prof = [];
  for (let z = 6; z > zW + R; z -= 0.25) prof.push([z, 0]);
  for (let i = 0; i <= 24; i++) { const a = (i / 24) * Math.PI / 2; prof.push([zW + R - Math.sin(a) * R, R - Math.cos(a) * R]); }
  for (let y = R + 0.25; y <= 7; y += 0.25) prof.push([zW, y]);
  const pos = [], idx = [];
  prof.forEach(([z, y]) => { pos.push(-8, y0 + y, z, 8, y0 + y, z); });
  for (let i = 0; i < prof.length - 1; i++) { const a = 2 * i; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
  const sg = new THREE.BufferGeometry(); sg.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); sg.setIndex(idx); sg.computeVertexNormals();
  const sweep = new THREE.Mesh(sg, new THREE.MeshStandardMaterial({ color: col(b.c || '#30333a'), roughness: 0.92, metalness: 0 }));
  sweep.receiveShadow = true; sweep.renderOrder = 1; scene.add(sweep);
  const [sc, si, sp] = b.spot || ['#ffffff', 40, [-0.6, 2.4, 2.2]];
  const spot = new THREE.SpotLight(col(sc), si, 0, b.angle ?? 0.55, b.pen ?? 1, 2);
  spot.position.set(sp[0], y0 + sp[1], sp[2]); spot.target.position.set(0, y0 + (b.aim ?? 0.45) * HT, zW * 0.6); scene.add(spot, spot.target);
  spot.castShadow = true; spot.shadow.mapSize.set(2048, 2048); spot.shadow.bias = -0.0002; spot.shadow.normalBias = 0.02;
  spot.shadow.radius = b.soft ?? 12; spot.shadow.blurSamples = 24; spot.shadow.camera.near = 0.3; spot.shadow.camera.far = 12;
  renderer.shadowMap.type = THREE.VSMShadowMap;
}

// ------------------------------------------------------------------ camera: hero (upper body), full, detail, or spec.cam
const az = THREE.MathUtils.degToRad(spec.az ?? -32), el = THREE.MathUtils.degToRad(spec.el ?? 6);
const dirTo = new THREE.Vector3(Math.sin(az) * Math.cos(el), Math.sin(el), Math.cos(az) * Math.cos(el));
const tanH = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
let target;
const shot = spec.shot || 'hero';
if (spec.cam) { target = new THREE.Vector3(...spec.cam.target); camera.position.fromArray(spec.cam.pos); }
else if (shot === 'full') { target = new THREE.Vector3(0, y0 + 0.5 * HT, 0); camera.position.copy(target).addScaledVector(dirTo, 0.56 * HT / tanH); }
else if (shot === 'detail') {
  const want = spec.detail || 'acromial_part_of_deltoid', side = Math.sin(az) >= 0 ? 1 : -1;
  const c = new THREE.Vector3(); let n = 0;
  for (let v = 0; v < nV; v++) {
    const id = lj.labels[lab[v]];
    if (!id.includes(want) || Math.sign(P[3 * v]) !== side) continue;
    c.x += P[3 * v]; c.y += P[3 * v + 1]; c.z += P[3 * v + 2]; n++;
  }
  target = c.divideScalar(Math.max(n, 1)).add(new THREE.Vector3(...(spec.shift || [0, 0, 0])));
  camera.position.copy(target).addScaledVector(dirTo, spec.dist || 0.5);
} else {
  target = new THREE.Vector3(0, y0 + (spec.ty ?? 0.73) * HT, 0);
  camera.position.copy(target).addScaledVector(dirTo, (spec.span ?? 0.31) * HT / tanH);
}
camera.lookAt(target);
camera.updateMatrixWorld();
keyTarget.position.copy(target);
const tv = target.clone().applyMatrix4(camera.matrixWorldInverse);
U.uKeyV.value.copy(key.position).sub(tv).normalize();
U.uRimV.value.copy(rim.position).sub(tv).normalize();
U.uContourDir.value.copy(camera.position).sub(target).normalize();
if (spec.scanY !== undefined) U.uScanY.value = y0 + spec.scanY * HT;

// ------------------------------------------------------------------ render
const rt = new THREE.WebGLRenderTarget(W * DPR, H * DPR, { type: THREE.HalfFloatType, samples: 4 });
const composer = new EffectComposer(renderer, rt);
composer.setPixelRatio(DPR); composer.setSize(W, H);
composer.addPass(new RenderPass(scene, camera));
if (look.print) {
  // print outline: a layer buffer (alpha: body, red: distance from the camera); a white line on every silhouette and
  // every jump in depth (an arm in front of the chest), a black margin inside it. Widths in pixels of a 1600 px tall image.
  const rtL = new THREE.WebGLRenderTarget(W * DPR, H * DPR, { type: THREE.FloatType });
  const lm = new THREE.ShaderMaterial({ vertexShader: 'varying float vZ; void main() { vec4 mv = modelViewMatrix * vec4(position, 1.0); vZ = -mv.z; gl_Position = projectionMatrix * mv; }',
    fragmentShader: 'varying float vZ; void main() { gl_FragColor = vec4(vZ, 0.0, 0.0, 1.0); }' });
  const bg = scene.background; scene.background = null; scene.overrideMaterial = lm;
  renderer.setClearColor(0x000000, 0); renderer.setRenderTarget(rtL); renderer.clear(); renderer.render(scene, camera);
  renderer.setRenderTarget(null); scene.overrideMaterial = null; scene.background = bg;
  const k = (H * DPR) / 1600, pr = look.print;
  const pp = new ShaderPass({ uniforms: { tDiffuse: { value: null }, tL: { value: null },
    uPx: { value: new THREE.Vector2(1 / (W * DPR), 1 / (H * DPR)) }, uW: { value: pr.w * k }, uM: { value: pr.m * k }, uThr: { value: pr.thr } },
  vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
  fragmentShader: `uniform sampler2D tDiffuse, tL; uniform vec2 uPx; uniform float uW, uM, uThr; varying vec2 vUv;
    bool differ(vec4 a, vec4 b) { return (a.a > 0.5) != (b.a > 0.5) || (a.a > 0.5 && abs(a.r - b.r) > uThr); }
    void main() {
      vec4 c = texture2D(tDiffuse, vUv), l = texture2D(tL, vUv);
      float rMin = 1e3;
      for (int i = 0; i < 24; i++) {
        float an = 6.2831853 * (float(i) + 0.5) / 24.0; vec2 d = vec2(cos(an), sin(an)) * uPx;
        for (int s = 1; s <= 64; s++) {
          float r = float(s) * 0.5; if (r > uM + 1.0 || r >= rMin) break;
          if (differ(l, texture2D(tL, vUv + d * r))) { rMin = r; break; }
        }
      }
      vec3 o = c.rgb;
      if (l.a > 0.5) o = mix(vec3(0.004), o, smoothstep(uM - 0.5, uM + 0.5, rMin));
      o = mix(vec3(0.82), o, smoothstep(uW - 0.5, uW + 0.5, rMin));
      gl_FragColor = vec4(o, 1.0);
    }` });
  pp.uniforms.tL.value = rtL.texture;   // set after the pass copies its uniforms (render-target textures are not copied)
  composer.addPass(pp);
}
const bloom = spec.bloom === undefined ? look.bloom : spec.bloom;
if (bloom) composer.addPass(new UnrealBloomPass(new THREE.Vector2(W, H), bloom[0], bloom[1], bloom[2]));
composer.addPass(new OutputPass());
composer.render();
await new Promise((r) => requestAnimationFrame(r));
composer.render();
await new Promise((r) => requestAnimationFrame(r));
info.ms = Math.round(performance.now() - t0);
window.__ready = true;
