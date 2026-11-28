// Signed-distance "sculpt" of a stylised muscular figure, meshed with marching cubes.
import * as THREE from 'three';
import { edgeTable, triTable } from './node_modules/three/examples/jsm/objects/MarchingCubes.js';
import { RoomEnvironment } from './node_modules/three/examples/jsm/environments/RoomEnvironment.js';

const v = (a) => new THREE.Vector3(a[0], a[1], a[2]);

// ---------------- primitive builders ----------------
// core parts blend softly; muscles blend tightly so a crease separates them.
function E(id, group, p0, p1, rw, rd, up, o = {}) { return { kind: 'm', id, group, p0, p1, rw, rd, up, ...o }; }
function O(id, c, r, o = {}) { return { kind: 'o', id, group: 'core', c, r, ...o }; }       // core ellipsoid (axis aligned + rotZ)
function C(id, a, b, ra, rb, o = {}) { return { kind: 'c', id, group: 'core', a, b, ra, rb, ...o }; } // core round cone
function P(id, group, c, r, o = {}) { return { kind: 'p', id, group, c, r, ...o }; }        // muscle pad (axis-aligned ellipsoid)

export const PARTS = [
  // ---------- core ----------
  O('head', [0, 1.70, 0.004], [0.074, 0.10, 0.091]),
  O('jaw', [0, 1.628, 0.032], [0.053, 0.044, 0.056]),
  C('neck', [0, 1.49, -0.015], [0, 1.645, -0.012], 0.058, 0.049),
  O('ribs', [0, 1.315, -0.012], [0.138, 0.175, 0.098]),
  O('waist', [0, 1.11, 0.0], [0.124, 0.15, 0.088]),
  O('girdle', [0, 1.475, -0.025], [0.165, 0.045, 0.075]),
  O('trapfill', [0, 1.53, -0.045], [0.09, 0.07, 0.06]),
  O('pelvis', [0, 0.95, -0.012], [0.148, 0.096, 0.098]),
  O('shoulder', [0.19, 1.425, -0.01], [0.048, 0.048, 0.048], { m: 1 }),
  C('uarm', [0.195, 1.42, -0.006], [0.272, 1.155, -0.012], 0.037, 0.029, { m: 1 }),
  C('farm', [0.275, 1.152, -0.01], [0.352, 0.905, 0.018], 0.029, 0.019, { m: 1 }),
  O('hand', [0.368, 0.84, 0.022], [0.019, 0.066, 0.04], { m: 1, rz: 0.12 }),
  O('fingers', [0.378, 0.77, 0.026], [0.016, 0.05, 0.035], { m: 1, rz: 0.12 }),
  C('thumb', [0.356, 0.872, 0.046], [0.353, 0.815, 0.064], 0.012, 0.009, { m: 1 }),
  C('thigh', [0.092, 0.90, -0.01], [0.10, 0.53, 0.0], 0.072, 0.05, { m: 1 }),
  O('knee', [0.10, 0.505, 0.008], [0.046, 0.05, 0.047], { m: 1 }),
  O('patella', [0.10, 0.51, 0.045], [0.024, 0.03, 0.014], { m: 1 }),
  C('shin', [0.10, 0.49, -0.006], [0.096, 0.09, -0.012], 0.038, 0.023, { m: 1 }),
  O('ankle', [0.097, 0.075, -0.012], [0.03, 0.03, 0.03], { m: 1 }),
  O('foot', [0.10, 0.033, 0.045], [0.04, 0.032, 0.108], { m: 1 }),
  O('heel', [0.097, 0.04, -0.03], [0.032, 0.035, 0.035], { m: 1 }),

  // ---------- neck & traps ----------
  E('scm', 'neck', [0.022, 1.47, 0.058], [0.056, 1.635, -0.012], 0.013, 0.012, [0.4, 0, 1], { m: 1 }),
  E('trap_up', 'traps', [0.02, 1.59, -0.05], [0.185, 1.468, -0.03], 0.05, 0.03, [0.2, 0.9, -0.35], { m: 1, taper: 0.2 }),
  E('trap_mid', 'traps', [0.0, 1.43, -0.098], [0.18, 1.45, -0.07], 0.04, 0.02, [0, 0.2, -1], { m: 1 }),
  E('trap_low', 'traps', [0.0, 1.10, -0.092], [0.12, 1.42, -0.098], 0.05, 0.018, [0, 0, -1], { m: 1, taper: -0.35 }),

  // ---------- deltoids ----------
  E('delt_ant', 'delt_front', [0.125, 1.47, 0.045], [0.235, 1.31, 0.024], 0.04, 0.036, [0.45, 0.2, 0.85], { m: 1, bulge: 0.006, taper: 0.3 }),
  E('delt_lat', 'delt_side', [0.182, 1.495, 0.0], [0.244, 1.305, 0.004], 0.044, 0.04, [1, 0.25, 0], { m: 1, bulge: 0.006, taper: 0.3 }),
  E('delt_post', 'delt_rear', [0.135, 1.47, -0.065], [0.235, 1.31, -0.018], 0.04, 0.034, [0.45, 0.2, -0.85], { m: 1, bulge: 0.006, taper: 0.3 }),

  // ---------- chest ----------
  // pectoralis as a fan of fibre bundles converging on the humerus
  ...[[0.03, 1.425, 0.094], [0.075, 1.437, 0.088]].map((o, i) => E('pec_clav' + i, 'chest_upper', o, [0.185, 1.392, 0.052], 0.027, 0.019, [0.05, 0.3, 1], { m: 1, bulge: 0.006, taper: 0.15 })),
  ...[[0.018, 1.392, 0.104], [0.019, 1.352, 0.108], [0.021, 1.312, 0.11], [0.03, 1.275, 0.108], [0.062, 1.255, 0.1]].map((o, i) => E('pec_stern' + i, 'chest', o, [0.188, 1.378, 0.05], 0.028, 0.02, [0.0, 0.0, 1], { m: 1, bulge: 0.006, taper: 0.1 })),
  P('pec_pad', 'chest', [0.088, 1.33, 0.102], [0.07, 0.058, 0.022], { m: 1 }),
  ...[0, 1, 2, 3].map((i) => E('serratus' + i, 'serratus', [0.146 - 0.004 * i, 1.355 - 0.042 * i, -0.005], [0.118 - 0.006 * i, 1.318 - 0.046 * i, 0.07], 0.014, 0.012, [1, 0, 0.35], { m: 1, bulge: 0.004 })),

  // ---------- abs & obliques ----------
  ...[[1.24, 0.078], [1.165, 0.083], [1.09, 0.084]].map(([y, z], i) => P('abs' + i, 'abs', [0.03, y, z - 0.002], [0.03, 0.037, 0.017], { m: 1 })),
  P('abs3', 'abs', [0.028, 0.985, 0.076], [0.028, 0.066, 0.016], { m: 1 }),
  E('oblique', 'obliques', [0.12, 1.25, 0.045], [0.12, 0.99, 0.032], 0.05, 0.022, [1, 0, 0.5], { m: 1 }),

  // ---------- arms ----------
  E('biceps', 'biceps', [0.205, 1.36, 0.03], [0.272, 1.155, 0.035], 0.033, 0.036, [0.15, 0, 1], { m: 1, bulge: 0.018 }),
  E('brachialis', 'biceps', [0.248, 1.27, 0.0], [0.276, 1.14, 0.018], 0.022, 0.02, [1, 0, 0.3], { m: 1 }),
  E('tri_long', 'triceps', [0.185, 1.39, -0.045], [0.272, 1.155, -0.05], 0.032, 0.034, [-0.15, 0, -1], { m: 1, bulge: 0.02, taper: 0.15 }),
  E('tri_lat', 'triceps', [0.222, 1.375, -0.025], [0.278, 1.17, -0.035], 0.028, 0.028, [0.85, 0, -0.55], { m: 1, bulge: 0.012, taper: 0.2 }),
  E('brachiorad', 'forearms', [0.262, 1.215, 0.018], [0.35, 0.93, 0.04], 0.027, 0.024, [0.6, 0, 0.8], { m: 1, bulge: 0.012, taper: 0.5 }),
  E('flexors', 'forearms', [0.25, 1.155, 0.005], [0.345, 0.93, 0.035], 0.027, 0.025, [-0.35, 0, 1], { m: 1, bulge: 0.01, taper: 0.5 }),
  E('extensors', 'forearms', [0.29, 1.17, -0.028], [0.365, 0.93, 0.003], 0.026, 0.023, [0.6, 0, -0.8], { m: 1, bulge: 0.01, taper: 0.5 }),

  // ---------- back ----------
  E('lat', 'lats', [0.04, 1.03, -0.092], [0.19, 1.37, -0.03], 0.075, 0.03, [0.55, 0, -0.85], { m: 1, bulge: 0.01, taper: -0.2 }),
  E('teres', 'lats', [0.105, 1.30, -0.10], [0.195, 1.37, -0.04], 0.024, 0.02, [0.3, 0, -1], { m: 1 }),
  E('infraspin', 'rotator_cuff', [0.055, 1.335, -0.105], [0.19, 1.405, -0.065], 0.04, 0.02, [0.15, 0.2, -1], { m: 1 }),
  E('erector', 'lower_back', [0.032, 0.97, -0.088], [0.035, 1.36, -0.085], 0.024, 0.024, [0, 0, -1], { m: 1, bulge: 0.02 }),

  // ---------- hips & legs ----------
  E('glute_max', 'glutes', [0.02, 1.0, -0.1], [0.17, 0.83, -0.035], 0.075, 0.042, [0.2, -0.1, -1], { m: 1, bulge: 0.02 }),
  E('glute_med', 'glutes', [0.07, 1.03, -0.06], [0.172, 0.915, -0.005], 0.05, 0.025, [1, 0.35, -0.3], { m: 1 }),
  E('tfl', 'glutes', [0.145, 0.985, 0.045], [0.172, 0.85, 0.018], 0.022, 0.018, [1, 0, 0.6], { m: 1 }),
  E('rec_fem', 'quads', [0.118, 0.905, 0.058], [0.104, 0.555, 0.055], 0.043, 0.036, [0, 0, 1], { m: 1, bulge: 0.018 }),
  E('vas_lat', 'quads', [0.163, 0.885, 0.0], [0.132, 0.545, 0.03], 0.052, 0.04, [1, 0, 0.3], { m: 1, bulge: 0.01 }),
  E('vas_med', 'quads', [0.072, 0.74, 0.035], [0.09, 0.535, 0.05], 0.036, 0.032, [-0.6, 0, 0.8], { m: 1, bulge: 0.01, taper: -0.5 }),
  E('sart_a', 'adductors', [0.14, 0.97, 0.07], [0.085, 0.74, 0.085], 0.013, 0.01, [-0.3, 0, 1], { m: 1 }),
  E('sart_b', 'adductors', [0.085, 0.74, 0.085], [0.064, 0.53, 0.01], 0.012, 0.01, [-0.6, 0, 0.8], { m: 1 }),
  E('adductors', 'adductors', [0.025, 0.86, 0.02], [0.072, 0.61, 0.0], 0.042, 0.038, [-1, 0, 0.3], { m: 1 }),
  E('biceps_fem', 'hamstrings', [0.105, 0.86, -0.075], [0.142, 0.545, -0.04], 0.036, 0.036, [0.35, 0, -1], { m: 1, bulge: 0.018 }),
  E('semit', 'hamstrings', [0.075, 0.86, -0.075], [0.066, 0.545, -0.04], 0.034, 0.034, [-0.35, 0, -1], { m: 1, bulge: 0.018 }),
  E('gast_med', 'calves', [0.078, 0.535, -0.035], [0.094, 0.255, -0.05], 0.035, 0.032, [-0.45, 0, -1], { m: 1, bulge: 0.03, taper: 0.45 }),
  E('gast_lat', 'calves', [0.124, 0.535, -0.035], [0.106, 0.265, -0.05], 0.03, 0.028, [0.5, 0, -1], { m: 1, bulge: 0.025, taper: 0.45 }),
  E('soleus', 'calves', [0.10, 0.42, -0.028], [0.098, 0.13, -0.035], 0.044, 0.024, [0, 0, -1], { m: 1, bulge: 0.012 }),
  E('tib_ant', 'shins', [0.117, 0.465, 0.03], [0.092, 0.15, 0.03], 0.021, 0.018, [0.35, 0, 1], { m: 1, bulge: 0.008, taper: 0.4 }),
];

// ---------------- expand mirrored parts into concrete primitives ----------------
function mirrorPart(p) {
  const mx = (a) => a && [-a[0], a[1], a[2]];
  const q = { ...p, side: -1 };
  for (const k of ['p0', 'p1', 'up', 'c', 'a', 'b']) if (p[k]) q[k] = mx(p[k]);
  if (p.rz) q.rz = -p.rz;
  return q;
}

function compile(p) {
  if (p.kind === 'm') {
    const P0 = v(p.p0), P1 = v(p.p1);
    const A = P1.clone().sub(P0); const L = A.length(); A.normalize();
    const U = v(p.up).normalize();
    const D = U.clone().sub(A.clone().multiplyScalar(U.dot(A))).normalize();
    const W = new THREE.Vector3().crossVectors(A, D);
    const c = P0.clone().add(P1).multiplyScalar(0.5).add(D.clone().multiplyScalar(p.bulge || 0));
    const ru = L / 2 * (p.ext || 1.0);
    const ext = Math.max(ru, p.rw, p.rd) * (1 + Math.abs(p.taper || 0)) + 0.03;
    return { ...p, cc: c, A, W, D, ru, ext, inner: p.inner || 0.7, taper: p.taper || 0 };
  }
  if (p.kind === 'o' || p.kind === 'p') {
    const ext = Math.max(...p.r) + 0.04;
    return { ...p, cc: v(p.c), ext };
  }
  if (p.kind === 'c') {
    const a = v(p.a), b = v(p.b);
    const cc = a.clone().add(b).multiplyScalar(0.5);
    const ext = a.distanceTo(b) / 2 + Math.max(p.ra, p.rb) + 0.04;
    return { ...p, av: a, bv: b, cc, ext };
  }
}

function sdEll(x, y, z, rx, ry, rz) {
  const k0 = Math.sqrt((x / rx) ** 2 + (y / ry) ** 2 + (z / rz) ** 2);
  const k1 = Math.sqrt((x / (rx * rx)) ** 2 + (y / (ry * ry)) ** 2 + (z / (rz * rz)) ** 2);
  if (k1 < 1e-9) return -Math.min(rx, ry, rz);
  return k0 * (k0 - 1) / k1;
}

function sdf(q, x, y, z) {
  if (q.kind === 'm') {
    const dx = x - q.cc.x, dy = y - q.cc.y, dz = z - q.cc.z;
    const pu = dx * q.A.x + dy * q.A.y + dz * q.A.z;
    let pw = dx * q.W.x + dy * q.W.y + dz * q.W.z;
    let pd = dx * q.D.x + dy * q.D.y + dz * q.D.z;
    const s = 1 + q.taper * Math.max(-1, Math.min(1, -pu / q.ru));
    pw /= s; pd /= s;
    if (pd < 0) pd /= q.inner;
    return sdEll(pu, pw, pd, q.ru, q.rw, q.rd) * Math.min(1, s);
  }
  if (q.kind === 'o' || q.kind === 'p') {
    let dx = x - q.cc.x, dy = y - q.cc.y; const dz = z - q.cc.z;
    if (q.rz) { const c = Math.cos(-q.rz), s = Math.sin(-q.rz); const nx = c * dx - s * dy; dy = s * dx + c * dy; dx = nx; }
    return sdEll(dx, dy, dz, q.r[0], q.r[1], q.r[2]);
  }
  if (q.kind === 'c') {
    const bax = q.bv.x - q.av.x, bay = q.bv.y - q.av.y, baz = q.bv.z - q.av.z;
    const pax = x - q.av.x, pay = y - q.av.y, paz = z - q.av.z;
    const t = Math.max(0, Math.min(1, (pax * bax + pay * bay + paz * baz) / (bax * bax + bay * bay + baz * baz)));
    const ex = pax - bax * t, ey = pay - bay * t, ez = paz - baz * t;
    return Math.sqrt(ex * ex + ey * ey + ez * ez) - (q.ra + (q.rb - q.ra) * t);
  }
}

const smin = (a, b, k) => { const h = Math.max(k - Math.abs(a - b), 0) / k; return Math.min(a, b) - h * h * k * 0.25; };

// ---------------- field + marching cubes ----------------
export function sculpt({ h = 0.0045, kCore = 0.035, kMus = 0.022 } = {}) {
  const prims = [];
  for (const p of PARTS) { prims.push(compile({ ...p, side: 1 })); if (p.m) prims.push(compile(mirrorPart(p))); }
  const x0 = -0.45, y0 = -0.01, z0 = -0.215;
  const nx = Math.ceil(0.9 / h) + 1, ny = Math.ceil(1.84 / h) + 1, nz = Math.ceil(0.43 / h) + 1;
  const N = nx * ny * nz;
  const F = new Float32Array(N).fill(1);
  const best = new Float32Array(N).fill(1);
  const lab = new Int16Array(N).fill(-1);
  const at = (i, j, k) => (k * ny + j) * nx + i;
  const order = [...prims.filter((p) => p.group === 'core'), ...prims.filter((p) => p.group !== 'core')];
  for (const q of order) {
    const pi = prims.indexOf(q);
    const k = q.group === 'core' ? kCore : kMus;
    const i0 = Math.max(0, Math.floor((q.cc.x - q.ext - x0) / h)), i1 = Math.min(nx - 1, Math.ceil((q.cc.x + q.ext - x0) / h));
    const j0 = Math.max(0, Math.floor((q.cc.y - q.ext - y0) / h)), j1 = Math.min(ny - 1, Math.ceil((q.cc.y + q.ext - y0) / h));
    const k0 = Math.max(0, Math.floor((q.cc.z - q.ext - z0) / h)), k1 = Math.min(nz - 1, Math.ceil((q.cc.z + q.ext - z0) / h));
    for (let kk = k0; kk <= k1; kk++) for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) {
      const d = sdf(q, x0 + i * h, y0 + j * h, z0 + kk * h);
      const id = at(i, j, kk);
      F[id] = smin(F[id], d, k);
      // label: muscles win ties near the surface so their footprint reads cleanly
      const dl = q.group === 'core' ? d + 0.002 : d;
      if (dl < best[id]) { best[id] = dl; lab[id] = pi; }
    }
  }

  const pos = [], labels = [], idx = [];
  const vmap = new Map();
  const corner = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]];
  const edges = [[0, 1], [1, 2], [2, 3], [3, 0], [4, 5], [5, 6], [6, 7], [7, 4], [0, 4], [1, 5], [2, 6], [3, 7]];
  const vals = new Float32Array(8); const cid = new Int32Array(8);
  const eV = new Int32Array(12);
  for (let k = 0; k < nz - 1; k++) for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) {
    let ci = 0;
    for (let c = 0; c < 8; c++) {
      const id = at(i + corner[c][0], j + corner[c][1], k + corner[c][2]);
      cid[c] = id; vals[c] = F[id];
      if (vals[c] < 0) ci |= 1 << c;
    }
    const em = edgeTable[ci];
    if (!em) continue;
    for (let e = 0; e < 12; e++) {
      if (!(em & (1 << e))) continue;
      const [a, b] = edges[e];
      const ia = cid[a], ib = cid[b];
      const key = ia < ib ? ia * 4 + (ib - ia === 1 ? 0 : ib - ia === nx ? 1 : 2) : ib * 4 + (ia - ib === 1 ? 0 : ia - ib === nx ? 1 : 2);
      let vi = vmap.get(key);
      if (vi === undefined) {
        const t = vals[a] / (vals[a] - vals[b]);
        const ax = i + corner[a][0], ay = j + corner[a][1], az = k + corner[a][2];
        const bx = i + corner[b][0], by = j + corner[b][1], bz = k + corner[b][2];
        pos.push(x0 + (ax + (bx - ax) * t) * h, y0 + (ay + (by - ay) * t) * h, z0 + (az + (bz - az) * t) * h);
        const inside = vals[a] < 0 ? ia : ib;
        labels.push(lab[inside]);
        vi = pos.length / 3 - 1; vmap.set(key, vi);
      }
      eV[e] = vi;
    }
    const base = ci * 16;
    for (let t = 0; triTable[base + t] !== -1; t += 3) idx.push(eV[triTable[base + t]], eV[triTable[base + t + 2]], eV[triTable[base + t + 1]]);
  }

  // trilinear field sample for AO
  const sample = (x, y, z) => {
    const fx = (x - x0) / h, fy = (y - y0) / h, fz = (z - z0) / h;
    const i = Math.floor(fx), j = Math.floor(fy), k = Math.floor(fz);
    if (i < 0 || j < 0 || k < 0 || i >= nx - 1 || j >= ny - 1 || k >= nz - 1) return 1;
    const tx = fx - i, ty = fy - j, tz = fz - k;
    const g = (a, b, c) => F[at(i + a, j + b, k + c)];
    const l = (a, b, t) => a + (b - a) * t;
    return l(l(l(g(0, 0, 0), g(1, 0, 0), tx), l(g(0, 1, 0), g(1, 1, 0), tx), ty), l(l(g(0, 0, 1), g(1, 0, 1), tx), l(g(0, 1, 1), g(1, 1, 1), tx), ty), tz);
  };

  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geo.setIndex(idx);
  geo.computeVertexNormals();
  const nrm = geo.getAttribute('normal');
  const ao = new Float32Array(pos.length / 3);
  for (let n = 0; n < ao.length; n++) {
    const px = pos[n * 3], py = pos[n * 3 + 1], pz = pos[n * 3 + 2];
    const qx = nrm.getX(n), qy = nrm.getY(n), qz = nrm.getZ(n);
    let occ = 0;
    for (const [dd, w] of [[0.006, 0.5], [0.014, 0.3], [0.03, 0.2]]) {
      const f = sample(px + qx * dd, py + qy * dd, pz + qz * dd);
      occ += w * Math.max(0, (dd - f) / dd);
    }
    ao[n] = Math.max(0.42, 1 - 1.0 * occ);
  }
  geo.setAttribute('color', new THREE.Float32BufferAttribute(new Float32Array(pos.length), 3));
  return { geo, labels: Int16Array.from(labels), ao, prims };
}

// colour the sculpt. paint: {groupOrId: '#hex' | {color, mix}}
export function colourise(model, { base = '#a3a7ae', paint = {}, aoStrength = 1 } = {}) {
  const { geo, labels, ao, prims } = model;
  const col = geo.getAttribute('color');
  const b = new THREE.Color(base);
  const tmp = new THREE.Color();
  for (let n = 0; n < labels.length; n++) {
    const p = prims[labels[n]];
    let c = b;
    if (p) {
      const hit = paint[p.id + (p.side === -1 ? ':L' : ':R')] ?? paint[p.id] ?? paint[p.group];
      if (hit) { tmp.set(typeof hit === 'string' ? hit : hit.color); c = typeof hit === 'string' ? tmp : b.clone().lerp(tmp, hit.mix ?? 1); }
    }
    const a = 1 - aoStrength * (1 - ao[n]);
    col.setXYZ(n, c.r * a, c.g * a, c.b * a);
  }
  if (!model.adj) {
    const ix = geo.getIndex().array; const nV = labels.length;
    const sets = Array.from({ length: nV }, () => new Set());
    for (let t = 0; t < ix.length; t += 3) { const a0 = ix[t], b0 = ix[t + 1], c0 = ix[t + 2]; sets[a0].add(b0).add(c0); sets[b0].add(a0).add(c0); sets[c0].add(a0).add(b0); }
    model.adj = sets.map((s) => Int32Array.from(s));
  }
  let arr = col.array;
  for (let pass = 0; pass < (model.smoothPasses ?? 3); pass++) {
    const out = new Float32Array(arr.length);
    for (let n = 0; n < labels.length; n++) {
      const nb = model.adj[n]; let r = arr[n * 3] * 2, g = arr[n * 3 + 1] * 2, bb = arr[n * 3 + 2] * 2;
      for (let q = 0; q < nb.length; q++) { r += arr[nb[q] * 3]; g += arr[nb[q] * 3 + 1]; bb += arr[nb[q] * 3 + 2]; }
      const w = 2 + nb.length; out[n * 3] = r / w; out[n * 3 + 1] = g / w; out[n * 3 + 2] = bb / w;
    }
    arr = out;
  }
  col.array.set(arr);
  col.needsUpdate = true;
}

export function stage({ width, height, bg = null, exposure = 1.0 }) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(1);
  renderer.setSize(width, height);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = exposure;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  if (bg) renderer.setClearColor(bg, 1); else renderer.setClearColor(0x000000, 0);
  document.body.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environmentIntensity = 0.35;
  const hemi = new THREE.HemisphereLight(0xffffff, 0x6d7079, 0.5); scene.add(hemi);
  const key = new THREE.DirectionalLight(0xffffff, 2.3); scene.add(key);
  const fill = new THREE.DirectionalLight(0xdfe6ff, 0.35); scene.add(fill);
  const rim = new THREE.DirectionalLight(0xffffff, 1.6); scene.add(rim);
  const cam = new THREE.PerspectiveCamera(18, width / height, 0.1, 50);
  const views = { front: 0, back: Math.PI, left: -Math.PI / 2, right: Math.PI / 2, tq: -0.55, tqr: 0.55, tqback: Math.PI - 0.6 };
  function aim({ view = 'front', target = [0, 0.92, 0], fov = 18, dist = 6.2, lift = 0.25 }) {
    const ang = typeof view === 'number' ? view : views[view];
    cam.fov = fov; cam.updateProjectionMatrix();
    cam.position.set(Math.sin(ang) * dist + target[0], target[1] + lift, Math.cos(ang) * dist + target[2]);
    cam.lookAt(...target);
    const Y = new THREE.Vector3(0, 1, 0);
    key.position.copy(new THREE.Vector3(-2.4, 3.6, 3.0).applyAxisAngle(Y, ang));
    fill.position.copy(new THREE.Vector3(3, 0.6, 2).applyAxisAngle(Y, ang));
    rim.position.copy(new THREE.Vector3(1.8, 2.2, -3.4).applyAxisAngle(Y, ang));
  }
  return { renderer, scene, cam, aim };
}
