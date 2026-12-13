// Golden-camera review renderer for the muscle rework (docs/muscle-rework-plan.md, section 6).
// One frame per page load, fixed lights, lens and exposure, so frames are comparable across iterations.
//
// Query parameters:
//   bxm, catalog   pack and catalog URLs
//   look           clay | ecorche
//   cam            front | tq | side | back | tq_r | back_tq   (direction)
//   frame          full (whole body) | focus (fit the focus structures) | box:x0,y0,z0,x1,y1,z1
//   focus          comma-separated ids to frame (frame=focus)
//   highlight      comma-separated ids shown in the selection orange
//   show, hide     regular expressions on ids (show defaults to everything)
//   tissues        comma list of tissues drawn (default muscle,connective,bone)
//   w, h           canvas size in pixels
//   margin         framing margin factor (default 1.15)
//   surface        derived clay surface (surface.bxm from tools/muscle/surface.py); with it the pack is not drawn
//   labels         its surface_labels.json (surface_labels.bin next to it); highlight / hlre pick labels
//   hlre           regular expression on label ids added to the highlight
//   glow           highlight falloff in metres outside the region (default 0.008), inside ramp 0.004
//   vcol           a raw float32 RGB file, one colour per surface vertex (curvature maps and the like)
//   paint          regular expression: labels it matches each get their own colour (a label map, for
//                  checking borders); the highlight is not drawn
// Sets window.__review = { done: true, info } when the frame is ready.
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { parseBXM } from '../../../web/bxm.js';

const q = new URLSearchParams(location.search);
const W = +(q.get('w') || 900), H = +(q.get('h') || 1200);
const look = q.get('look') || 'clay';
const list = (k) => (q.get(k) || '').split(',').map((s) => s.trim()).filter(Boolean);
const highlight = new Set(list('highlight'));
const focus = list('focus');
const show = q.get('show') ? new RegExp(q.get('show')) : null;
const hide = q.get('hide') ? new RegExp(q.get('hide')) : null;
const tissues = new Set(q.get('tissues') ? list('tissues') : ['muscle', 'connective', 'bone']);

const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
renderer.setSize(W, H);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x1c1e21);
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.35;
scene.add(new THREE.HemisphereLight(0xffffff, 0x3a3d42, 0.55));

const camera = new THREE.PerspectiveCamera(28, W / H, 0.01, 50);
scene.add(camera);
// camera-relative rig: soft key high and left, cool rim behind right, weak fill
const key = new THREE.DirectionalLight(0xfff3e8, 2.6); key.position.set(-2.0, 2.6, 1.6); camera.add(key);
const keyTarget = new THREE.Object3D(); scene.add(keyTarget); key.target = keyTarget;
key.castShadow = true; key.shadow.mapSize.set(2048, 2048); key.shadow.bias = -0.0004; key.shadow.normalBias = +(q.get('nbias') || (q.get('surface') ? 0.015 : 0.004)); key.shadow.radius = 4;
const rim = new THREE.DirectionalLight(0xdfe8ff, 1.5); rim.position.set(2.2, 1.4, -3.5); camera.add(rim);
const fill = new THREE.DirectionalLight(0xe8ecff, 0.35); fill.position.set(2.5, 0.0, 1.5); camera.add(fill);

const tl = new THREE.TextureLoader();
async function tex(url, srgb) {
  try { const t = await tl.loadAsync(url); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace; t.anisotropy = 8; return t; } catch { return null; }
}
const fibreNormal = await tex('../../../Assets/Anatomy/fibre_normal.png', false);

const PALETTE = {
  clay: { muscle: 0xd9d5ce, tendon: 0xe6e2da, connective: 0xe6e2da, bone: 0xcdc6b8, rough: 0.62 },
  ecorche: { muscle: 0xa8463a, tendon: 0xe9e2d2, connective: 0xe9e2d2, bone: 0xd8cfbc, rough: 0.5 },
};
const HL = 0xff5a1f;
const mats = new Map();
function material(kind, hl) {
  const k = kind + (hl ? '|hl' : '');
  if (mats.has(k)) return mats.get(k);
  const p = PALETTE[look] || PALETTE.clay;
  const base = kind === 'tendon' ? p.tendon : kind === 'bone' ? p.bone : kind === 'connective' ? p.connective : p.muscle;
  const fibred = look === 'ecorche' && kind === 'muscle' && fibreNormal;
  const m = new THREE.MeshStandardMaterial({
    color: hl ? (kind === 'tendon' ? 0xffb08a : HL) : base,
    roughness: kind === 'tendon' ? 0.38 : p.rough, metalness: 0,
    normalMap: fibred ? fibreNormal : null, normalScale: new THREE.Vector2(0.7, 0.7),
    emissive: hl ? 0x3a1200 : 0x000000,
  });
  mats.set(k, m);
  return m;
}

const surfaceUrl = q.get('surface');
const [buf, catalog] = surfaceUrl ? [null, { structures: [] }] : await Promise.all([
  fetch(q.get('bxm')).then((r) => r.arrayBuffer()),
  fetch(q.get('catalog')).then((r) => r.json()),
]);
const byId = Object.fromEntries(catalog.structures.map((s) => [s.id, s]));
const pack = buf ? parseBXM(buf) : { meshes: [] };
const box = new THREE.Box3();
const focusBox = new THREE.Box3();
let drawn = 0;

// ---- derived clay surface with a soft highlight
function highlightWeights(geom, member, glowOut, rampIn) {
  // signed distance (inside +) to the border of the highlighted region along mesh edges, capped
  const pos = geom.attributes.position.array, idx = geom.index.array, n = pos.length / 3;
  const deg = new Int32Array(n + 1);
  for (let i = 0; i < idx.length; i++) deg[idx[i] + 1] += 2;
  for (let i = 0; i < n; i++) deg[i + 1] += deg[i];
  const adj = new Int32Array(deg[n]), fillp = deg.slice(0, n);
  for (let t = 0; t < idx.length; t += 3) for (let e = 0; e < 3; e++) {
    const a = idx[t + e], b = idx[t + (e + 1) % 3];
    adj[fillp[a]++] = b; adj[fillp[b]++] = a;
  }
  const len = (a, b) => Math.hypot(pos[3 * a] - pos[3 * b], pos[3 * a + 1] - pos[3 * b + 1], pos[3 * a + 2] - pos[3 * b + 2]);
  const dist = new Float32Array(n).fill(1e9);
  const heap = [];
  const push = (d, v) => { heap.push([d, v]); let i = heap.length - 1; while (i > 0) { const p = (i - 1) >> 1; if (heap[p][0] <= heap[i][0]) break; [heap[p], heap[i]] = [heap[i], heap[p]]; i = p; } };
  const pop = () => { const top = heap[0], last = heap.pop(); if (heap.length) { heap[0] = last; let i = 0; for (;;) { const l = 2 * i + 1, r = l + 1; let m = i; if (l < heap.length && heap[l][0] < heap[m][0]) m = l; if (r < heap.length && heap[r][0] < heap[m][0]) m = r; if (m === i) break; [heap[m], heap[i]] = [heap[i], heap[m]]; i = m; } } return top; };
  for (let a = 0; a < n; a++) for (let k = deg[a]; k < deg[a + 1]; k++) {
    const b = adj[k];
    if (member[a] !== member[b]) { const d = 0.5 * len(a, b); if (d < dist[a]) { dist[a] = d; push(d, a); } }
  }
  const cap = Math.max(glowOut, rampIn) * 1.5;
  while (heap.length) {
    const [d, a] = pop();
    if (d > dist[a] || d > cap) continue;
    for (let k = deg[a]; k < deg[a + 1]; k++) {
      const b = adj[k], nd = d + len(a, b);
      if (member[b] === member[a] && nd < dist[b]) { dist[b] = nd; push(nd, b); }
    }
  }
  const w = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const sd = member[i] ? Math.min(dist[i], 1) : -Math.min(dist[i], 1);
    const x = THREE.MathUtils.clamp((sd + glowOut) / (glowOut + rampIn), 0, 1);
    w[i] = x * x * (3 - 2 * x);
  }
  return w;
}

if (surfaceUrl) {
  const [sbuf, lj, lbuf] = await Promise.all([
    fetch(surfaceUrl).then((r) => r.arrayBuffer()),
    fetch(q.get('labels')).then((r) => r.json()),
    fetch(q.get('labels').replace(/\.json$/, '.bin')).then((r) => r.arrayBuffer()),
  ]);
  const surf = parseBXM(sbuf).meshes[0];
  const lab = new Uint16Array(lbuf);
  const hlre = q.get('hlre') ? new RegExp(q.get('hlre')) : null;
  const sel = new Uint8Array(lj.labels.length);
  lj.labels.forEach((id, i) => { if (highlight.has(id) || (hlre && hlre.test(id))) sel[i] = 1; });
  const member = new Uint8Array(lab.length);
  let any = 0;
  for (let i = 0; i < lab.length; i++) { member[i] = sel[lab[i]]; any |= member[i]; }
  const w = any ? highlightWeights(surf.geometry, member, +(q.get('glow') || 0.008), 0.004) : new Float32Array(lab.length);
  surf.geometry.setAttribute('hlw', new THREE.BufferAttribute(w, 1));
  const paint = q.get('paint') ? new RegExp(q.get('paint')) : null;
  const vcol = q.get('vcol') ? new Float32Array(await fetch(q.get('vcol')).then((r) => r.arrayBuffer())) : null;
  if (vcol) {
    surf.geometry.setAttribute('color', new THREE.BufferAttribute(vcol, 3));
    w.fill(0);
  } else if (paint) {
    // a label map: matching labels get well-separated hues (golden-angle steps), the rest stay clay
    const cols = lj.labels.map((id, i) => {
      if (!paint.test(id)) return new THREE.Color(0xdcdad6);
      const h = ((i * 0.381966) % 1);
      return new THREE.Color().setHSL(h, 0.62 + 0.25 * ((i * 7) % 3) / 2, 0.42 + 0.14 * ((i * 5) % 3) / 2);
    });
    const c = new Float32Array(lab.length * 3);
    for (let i = 0; i < lab.length; i++) { const k = cols[lab[i]]; c[3 * i] = k.r; c[3 * i + 1] = k.g; c[3 * i + 2] = k.b; }
    surf.geometry.setAttribute('color', new THREE.BufferAttribute(c, 3));
    w.fill(0);
  }
  const m = new THREE.MeshStandardMaterial({ color: (paint || vcol) ? 0xffffff : (look === 'ecorche' ? 0xa8463a : 0xdcdad6), roughness: 0.55, metalness: 0, vertexColors: !!(paint || vcol) });
  const hlCol = new THREE.Color(HL);
  m.onBeforeCompile = (sh) => {
    sh.uniforms.hlColor = { value: hlCol };
    sh.vertexShader = 'attribute float hlw;\nvarying float vHlw;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n vHlw = hlw;');
    sh.fragmentShader = 'uniform vec3 hlColor;\nvarying float vHlw;\n' + sh.fragmentShader
      .replace('#include <color_fragment>', '#include <color_fragment>\n diffuseColor.rgb = mix(diffuseColor.rgb, hlColor, vHlw);')
      .replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n totalEmissiveRadiance += hlColor * vHlw * 0.35;');
  };
  const mesh = new THREE.Mesh(surf.geometry, m);
  mesh.castShadow = mesh.receiveShadow = true;
  scene.add(mesh);
  drawn++;
  surf.geometry.computeBoundingBox();
  box.union(surf.geometry.boundingBox);
}
for (const m of pack.meshes) {
  const s = byId[m.id];
  const tissue = s ? s.tissue : 'skin';
  if (!tissues.has(tissue)) continue;
  if (show && !show.test(m.id)) continue;
  if (hide && hide.test(m.id)) continue;
  const hl = highlight.has(m.id);
  const mesh = new THREE.Mesh(m.geometry, m.submeshes.map((sm) => material(sm.material === 'muscle' && tissue === 'connective' ? 'connective' : sm.material, hl)));
  mesh.castShadow = mesh.receiveShadow = true;
  scene.add(mesh);
  drawn++;
  m.geometry.computeBoundingBox();
  box.union(m.geometry.boundingBox);
  if (focus.includes(m.id)) focusBox.union(m.geometry.boundingBox);
}

const DIRS = {
  front: [0, 0.06, 1], back: [0, 0.06, -1], side: [1, 0.05, 0.02], side_r: [-1, 0.05, 0.02],
  tq: [0.72, 0.08, 0.7], tq_r: [-0.72, 0.08, 0.7], back_tq: [0.7, 0.08, -0.72], back_tq_r: [-0.7, 0.08, -0.72],
  top: [0.0, 1, 0.25], below: [0.15, -0.6, 0.8],
};
const dir = new THREE.Vector3(...(DIRS[q.get('cam') || 'front'] || DIRS.front)).normalize();
const frame = q.get('frame') || 'full';
let fbox;
if (frame === 'full') fbox = new THREE.Box3(new THREE.Vector3(-0.45, -0.02, -0.25), new THREE.Vector3(0.45, 1.92, 0.25));
else if (frame.startsWith('box:')) { const v = frame.slice(4).split(',').map(Number); fbox = new THREE.Box3(new THREE.Vector3(v[0], v[1], v[2]), new THREE.Vector3(v[3], v[4], v[5])); }
else fbox = focusBox.isEmpty() ? box : focusBox;
const center = fbox.getCenter(new THREE.Vector3());
const size = fbox.getSize(new THREE.Vector3());
// distance so the box fits both vertically and horizontally (projected extents approximated by the box)
const margin = +(q.get('margin') || 1.15);
const vfov = THREE.MathUtils.degToRad(camera.fov / 2);
const hfov = Math.atan(Math.tan(vfov) * camera.aspect);
const right = new THREE.Vector3().crossVectors(new THREE.Vector3(0, 1, 0), dir).normalize();
const halfW = 0.5 * (Math.abs(right.x) * size.x + Math.abs(right.z) * size.z);
const halfH = 0.5 * size.y;
const depth = 0.5 * (Math.abs(dir.x) * size.x + Math.abs(dir.z) * size.z);
const dist = margin * Math.max(halfH / Math.tan(vfov), halfW / Math.tan(hfov)) + depth;
camera.position.copy(center).addScaledVector(dir, dist);
camera.lookAt(center);
camera.updateMatrixWorld();
keyTarget.position.copy(center);
const ext = Math.max(size.x, size.y, size.z) * 0.8 + 0.05;
Object.assign(key.shadow.camera, { left: -ext, right: ext, top: ext, bottom: -ext, near: 0.05, far: 20 });
key.shadow.camera.updateProjectionMatrix();

renderer.render(scene, camera);
window.__review = { done: true, info: { drawn, center: center.toArray(), dist, look } };
