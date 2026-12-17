// BodyX clay athlete: the derived clay surface (tools/muscle/skin.py) with the soft orange highlight of the
// clay-mannequin references. Tap a muscle, pick a group, or pick an exercise: the worked muscles glow
// (primary ember, secondary amber, stabiliser pale), feathered across their borders.
//
// Two bodies can carry the same muscle labels: the anatomical build (Assets/Clay, grown from the atlas by
// tools/muscle) and a studio-sculpted body (Assets/ClayStudio, an external model labelled by
// tools/muscle/ai_surface.py). The studio body is used when it is installed; the switch shows when both are.
//
// Deep muscles (deep.bxm next to the surface, tools/muscle/studio_muscles.py --deep) never reach the skin:
// selecting one, or an exercise that works one, turns the clay translucent (an x-ray) and lights the muscle
// inside it.
//
// Query parameters: body (studio | anatomical), assets (folder with surface.bxm, surface_labels.json/.bin;
// overrides body), catalog, content, muscle (a catalog base name to select on load).
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { parseBXM } from './bxm.js';

const params = new URLSearchParams(location.search);
const BODIES = { studio: '../Assets/ClayStudio/', anatomical: '../Assets/Clay/' };
const studioHere = !params.get('assets') &&
  await fetch(BODIES.studio + 'surface_labels.json', { method: 'HEAD' }).then((r) => r.ok).catch(() => false);
const BODY = params.get('body') === 'anatomical' || !studioHere ? 'anatomical' : 'studio';
const ASSETS = params.get('assets') || BODIES[BODY];
if (studioHere) {
  const sw = document.getElementById('bodies');
  sw.hidden = false;
  for (const b of sw.querySelectorAll('button')) {
    b.setAttribute('aria-pressed', String(b.dataset.body === BODY));
    b.addEventListener('click', () => {
      if (b.dataset.body === BODY) return;
      const q = new URLSearchParams(location.search);
      q.set('body', b.dataset.body);
      location.search = q.toString();
    });
  }
}
const CATALOG = params.get('catalog') || '../Assets/Anatomy/catalog.json';
const CONTENT = params.get('content') || '../Content/content.json';
const ROLE_COLOR = { primary: new THREE.Color(0xff5a1f), secondary: new THREE.Color(0xffa25c), stabilizer: new THREE.Color(0xf1cfb4) };
const ROLE_ORDER = ['stabilizer', 'secondary', 'primary'];   // painted in this order, the strongest on top
const ROLE_WORD = { primary: 'Main', secondary: 'Helps', stabilizer: 'Steadies' };
const CLAY = new THREE.Color(0xdcdad6);
const GLOW_OUT = 0.008, RAMP_IN = 0.005;                    // metres: falloff outside a region, ramp inside it
const GROUPS = [
  ['chest', 'Chest'], ['shoulders', 'Shoulders'], ['rotator_cuff', 'Rotator cuff'], ['biceps', 'Biceps'], ['triceps', 'Triceps'],
  ['forearms', 'Forearms'], ['hands', 'Hands'],
  ['abs', 'Abs'], ['obliques', 'Obliques'], ['serratus', 'Side of the ribs'], ['lats', 'Lats'], ['traps', 'Traps'],
  ['upper_back', 'Upper back'], ['lower_back', 'Lower back'], ['glutes', 'Glutes'], ['quads', 'Quads'],
  ['hamstrings', 'Hamstrings'], ['adductors', 'Inner thighs'], ['calves', 'Calves'], ['shins', 'Shins'], ['feet', 'Feet'],
  ['hip_flexors', 'Hip flexors'], ['deep_hip', 'Deep hip muscles'], ['pelvic_floor', 'Pelvic floor'], ['neck', 'Neck'],
  ['deep_core', 'Deep core'], ['breathing', 'Breathing muscles'],
];
const $ = (id) => document.getElementById(id);

// ---------------------------------------------------------------- renderer, lights
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });   // the page's studio gradient shows through
renderer.setClearColor(0x000000, 0);
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setSize(innerWidth, innerHeight);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
document.body.prepend(renderer.domElement);

const scene = new THREE.Scene();
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.35;
scene.add(new THREE.HemisphereLight(0xffffff, 0x3a3d42, 0.55));
const camera = new THREE.PerspectiveCamera(28, innerWidth / innerHeight, 0.05, 50);
scene.add(camera);
// the review rig, attached to the camera: soft key high left, cool rim behind right, weak fill
const key = new THREE.DirectionalLight(0xfff3e8, 2.6); key.position.set(-2.0, 2.6, 1.6); camera.add(key);
const keyTarget = new THREE.Object3D(); scene.add(keyTarget); key.target = keyTarget;
key.castShadow = true; key.shadow.mapSize.set(2048, 2048); key.shadow.bias = -0.0004; key.shadow.normalBias = 0.015;
Object.assign(key.shadow.camera, { left: -1.3, right: 1.3, top: 1.3, bottom: -1.3, near: 0.1, far: 20 });
const rim = new THREE.DirectionalLight(0xdfe8ff, 1.5); rim.position.set(2.2, 1.4, -3.5); camera.add(rim);
const fill = new THREE.DirectionalLight(0xe8ecff, 0.35); fill.position.set(2.5, 0.0, 1.5); camera.add(fill);

const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0, 0.95, 0);
camera.position.set(1.55, 1.25, 3.6);
controls.enableDamping = true;
controls.minDistance = 0.6; controls.maxDistance = 7;
controls.update();
keyTarget.position.copy(controls.target);

// ---------------------------------------------------------------- data
const [sbuf, lj, lbuf, catalog, content, dbuf, clayCat] = await Promise.all([
  fetch(ASSETS + 'surface.bxm').then((r) => r.arrayBuffer()),
  fetch(ASSETS + 'surface_labels.json').then((r) => r.json()),
  fetch(ASSETS + 'surface_labels.bin').then((r) => r.arrayBuffer()),
  fetch(CATALOG).then((r) => r.json()),
  fetch(CONTENT).then((r) => r.json()).catch(() => null),
  fetch(ASSETS + 'deep.bxm').then((r) => (r.ok ? r.arrayBuffer() : null)).catch(() => null),
  // the app pack's catalog (clay_pack.py): curated muscle actions (tools/muscle/data) replace the atlas's categories
  fetch(ASSETS + 'catalog_clay.json').then((r) => (r.ok ? r.json() : null)).catch(() => null),
]);
const surf = parseBXM(sbuf).meshes[0];
const geom = surf.geometry;
const lab = new Uint16Array(lbuf);
const nV = geom.attributes.position.count;
const byId = Object.fromEntries(catalog.structures.map((s) => [s.id, s]));
for (const s of clayCat?.structures || []) if (byId[s.id] && s.function) byId[s.id] = { ...byId[s.id], function: s.function };
// every surface label with its catalog entry; segments (rectus_abdominis_muscle_l#2) share their muscle's entry
const L = lj.labels.map((id, i) => ({ i, id, s: byId[id.split('#')[0]] || null }));
const selectable = L.filter((l) => l.s && l.s.tissue === 'muscle' && (lj.counts[l.id] || 0) > 0);
// a muscle in the list is its everyday name (Content/content.json muscles, by base), both sides together; the
// anatomical name stays as a subtitle
const plainByBase = Object.fromEntries((content?.muscles || []).map((m) => [m.base, m]));
const newMuscle = (s) => {
  const p = plainByBase[s.base];
  return { name: p?.name || s.name, anatomical: p ? s.name : null, group: s.group, fn: p?.does || s.function, base: s.base, labels: [] };
};
const muscles = new Map();
for (const l of selectable) {
  const k = plainByBase[l.s.base]?.name || l.s.name;
  if (!muscles.has(k)) muscles.set(k, newMuscle(l.s));
  muscles.get(k).labels.push(l.i);
}
// deep muscles: their own meshes inside the body, drawn only in the x-ray
const deep = new Map();                                   // id -> THREE.Mesh
if (dbuf) {
  for (const dm of parseBXM(dbuf).meshes) {
    const s = byId[dm.id];
    if (!s) continue;
    const m3 = new THREE.Mesh(dm.geometry, new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.5, metalness: 0 }));
    m3.visible = false;
    m3.renderOrder = 1;
    m3.userData.id = dm.id;
    deep.set(dm.id, m3);
    const k = plainByBase[s.base]?.name || s.name;
    if (!muscles.has(k)) muscles.set(k, { ...newMuscle(s), deep: [] });
    const mu = muscles.get(k);
    (mu.deep ||= []).push(dm.id);
  }
}
const deepOfBase = new Map();
for (const [id, m3] of deep) {
  const b = byId[id].base;
  if (!deepOfBase.has(b)) deepOfBase.set(b, []);
  deepOfBase.get(b).push(id);
}
const muscleOfDeep = new Map();
for (const m of muscles.values()) for (const id of m.deep || []) muscleOfDeep.set(id, m);
const muscleOfLabel = new Map();
for (const m of muscles.values()) for (const i of m.labels) muscleOfLabel.set(i, m);
// content targets name catalog bases ("(...)" marks a minor part, still shown)
const labelsOfBase = new Map();
for (const l of selectable) {
  const b = l.s.base;
  if (!labelsOfBase.has(b)) labelsOfBase.set(b, []);
  labelsOfBase.get(b).push(l.i);
}
const targetsById = content ? Object.fromEntries(content.targets.map((t) => [t.id, t])) : {};
const studiesById = content ? Object.fromEntries(content.studies.map((s) => [s.id, s])) : {};

// ---------------------------------------------------------------- the surface
const colors = new Float32Array(nV * 3);
const emis = new Float32Array(nV * 3);
for (let v = 0; v < nV; v++) { colors[3 * v] = CLAY.r; colors[3 * v + 1] = CLAY.g; colors[3 * v + 2] = CLAY.b; }
geom.setAttribute('color', new THREE.BufferAttribute(colors, 3));
geom.setAttribute('hle', new THREE.BufferAttribute(emis, 3));
const mat = new THREE.MeshStandardMaterial({ color: 0xffffff, vertexColors: true, roughness: 0.55, metalness: 0 });
mat.onBeforeCompile = (sh) => {
  sh.vertexShader = 'attribute vec3 hle;\nvarying vec3 vHle;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n vHle = hle;');
  sh.fragmentShader = 'varying vec3 vHle;\n' + sh.fragmentShader.replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n totalEmissiveRadiance += vHle;');
};
const mesh = new THREE.Mesh(geom, mat);
mesh.castShadow = mesh.receiveShadow = true;
scene.add(mesh);
for (const m3 of deep.values()) scene.add(m3);
// x-ray: the clay goes translucent (drawn after the deep muscles, without depth writes) so a lit muscle
// inside shows through it
function xray(on) {
  if (mat.transparent === on) return;
  mat.transparent = on;
  mat.opacity = on ? 0.28 : 1;
  mat.depthWrite = !on;
  mesh.renderOrder = on ? 2 : 0;
  mesh.castShadow = !on;
  mat.needsUpdate = true;
}

// edge graph (CSR) once; each highlight is a capped Dijkstra from the region border
const pos = geom.attributes.position.array, idx = geom.index.array;
const deg = new Int32Array(nV + 1);
for (let k = 0; k < idx.length; k++) deg[idx[k] + 1] += 2;
for (let v = 0; v < nV; v++) deg[v + 1] += deg[v];
const adj = new Int32Array(deg[nV]), elen = new Float32Array(deg[nV]);
{
  const fp = deg.slice(0, nV);
  const len = (a, b) => Math.hypot(pos[3 * a] - pos[3 * b], pos[3 * a + 1] - pos[3 * b + 1], pos[3 * a + 2] - pos[3 * b + 2]);
  for (let t = 0; t < idx.length; t += 3) for (let e = 0; e < 3; e++) {
    const a = idx[t + e], b = idx[t + (e + 1) % 3], d = len(a, b);
    adj[fp[a]] = b; elen[fp[a]++] = d; adj[fp[b]] = a; elen[fp[b]++] = d;
  }
}

function regionWeights(member) {
  // smoothstep of the signed edge distance to the region border (inside +), capped
  const dist = new Float32Array(nV).fill(1e9);
  const hd = [], hv = [];
  const push = (d, v) => {
    hd.push(d); hv.push(v);
    let i = hd.length - 1;
    while (i > 0) { const p = (i - 1) >> 1; if (hd[p] <= hd[i]) break; [hd[p], hd[i]] = [hd[i], hd[p]]; [hv[p], hv[i]] = [hv[i], hv[p]]; i = p; }
  };
  const pop = () => {
    const d = hd[0], v = hv[0], ld = hd.pop(), lv = hv.pop();
    if (hd.length) {
      hd[0] = ld; hv[0] = lv;
      let i = 0;
      for (;;) {
        const l = 2 * i + 1, r = l + 1;
        let m = i;
        if (l < hd.length && hd[l] < hd[m]) m = l;
        if (r < hd.length && hd[r] < hd[m]) m = r;
        if (m === i) break;
        [hd[m], hd[i]] = [hd[i], hd[m]]; [hv[m], hv[i]] = [hv[i], hv[m]]; i = m;
      }
    }
    return [d, v];
  };
  for (let a = 0; a < nV; a++) for (let k = deg[a]; k < deg[a + 1]; k++) {
    if (member[a] !== member[adj[k]]) { const d = 0.5 * elen[k]; if (d < dist[a]) { dist[a] = d; push(d, a); } }
  }
  const cap = Math.max(GLOW_OUT, RAMP_IN) * 1.5;
  while (hd.length) {
    const [d, a] = pop();
    if (d > dist[a] || d > cap) continue;
    for (let k = deg[a]; k < deg[a + 1]; k++) {
      const b = adj[k], nd = d + elen[k];
      if (member[b] === member[a] && nd < dist[b]) { dist[b] = nd; push(nd, b); }
    }
  }
  const w = new Float32Array(nV);
  for (let v = 0; v < nV; v++) {
    const sd = member[v] ? Math.min(dist[v], 1) : -Math.min(dist[v], 1);
    const x = THREE.MathUtils.clamp((sd + GLOW_OUT) / (GLOW_OUT + RAMP_IN), 0, 1);
    w[v] = x * x * (3 - 2 * x);
  }
  return w;
}

// roles: { primary: [label indices], secondary: [...], stabilizer: [...] }; deepRoles: the same with deep mesh ids
function paint(roles, deepRoles = {}) {
  let anyDeep = false;
  for (const m3 of deep.values()) m3.visible = false;
  for (const role of ROLE_ORDER) for (const id of deepRoles[role] || []) {
    const m3 = deep.get(id);
    if (!m3) continue;
    const c = ROLE_COLOR[role];
    m3.material.color.copy(c);
    m3.material.emissive.copy(c).multiplyScalar(role === 'primary' ? 0.45 : 0.25);
    m3.visible = true;
    anyDeep = true;
  }
  xray(anyDeep);
  for (let v = 0; v < nV; v++) {
    colors[3 * v] = CLAY.r; colors[3 * v + 1] = CLAY.g; colors[3 * v + 2] = CLAY.b;
    emis[3 * v] = emis[3 * v + 1] = emis[3 * v + 2] = 0;
  }
  const taken = new Uint8Array(lj.labels.length);   // a muscle in two roles shows the stronger one
  for (const role of [...ROLE_ORDER].reverse()) for (const i of roles[role] || []) if (!taken[i]) taken[i] = 1 + ROLE_ORDER.indexOf(role);
  for (const role of ROLE_ORDER) {
    const code = 1 + ROLE_ORDER.indexOf(role);
    const member = new Uint8Array(nV);
    let any = false;
    for (let v = 0; v < nV; v++) if (taken[lab[v]] === code) { member[v] = 1; any = true; }
    if (!any) continue;
    const w = regionWeights(member), c = ROLE_COLOR[role];
    for (let v = 0; v < nV; v++) {
      const a = w[v];
      if (a <= 0) continue;
      colors[3 * v] += (c.r - colors[3 * v]) * a; colors[3 * v + 1] += (c.g - colors[3 * v + 1]) * a; colors[3 * v + 2] += (c.b - colors[3 * v + 2]) * a;
      const e = a * (role === 'primary' ? 0.35 : 0.2);
      emis[3 * v] += c.r * e; emis[3 * v + 1] += c.g * e; emis[3 * v + 2] += c.b * e;
    }
  }
  geom.attributes.color.needsUpdate = true;
  geom.attributes.hle.needsUpdate = true;
  const all = Object.values(roles).flat();
  if (all.length) faceSelection(new Set(all));
  else if (anyDeep) faceDeep(Object.values(deepRoles).flat());
}
// a deep-only selection: look at it from the side of the body it lies nearest
function faceDeep(ids) {
  const box = new THREE.Box3();
  for (const id of ids) if (deep.get(id)) { deep.get(id).geometry.computeBoundingBox(); box.union(deep.get(id).geometry.boundingBox); }
  if (box.isEmpty()) return;
  const c = box.getCenter(new THREE.Vector3());
  const n = new THREE.Vector3(Math.abs(c.x) > 0.12 ? Math.sign(c.x) * 0.5 : 0, 0, c.z >= -0.02 ? 1 : -1).normalize();
  const dist = camera.position.distanceTo(controls.target);
  const target = new THREE.Vector3(0, THREE.MathUtils.lerp(0.95, c.y, 0.5), 0);
  const to = target.clone().addScaledVector(n, dist).setY(target.y + 0.3);
  tween = { t: 0, fromP: camera.position.clone(), fromT: controls.target.clone(), toP: to, toT: target };
}

// turn the camera to the selection: aim at its centre from the side its surface faces (lats: the back)
const nrm = geom.attributes.normal.array;
let tween = null;
function faceSelection(labels) {
  const c = new THREE.Vector3(), n = new THREE.Vector3();
  let k = 0;
  for (let v = 0; v < nV; v += 3) {
    if (!labels.has(lab[v])) continue;
    c.x += pos[3 * v]; c.y += pos[3 * v + 1]; c.z += pos[3 * v + 2];
    n.x += nrm[3 * v]; n.z += nrm[3 * v + 2];
    k++;
  }
  if (!k) return;
  c.multiplyScalar(1 / k);
  // a bilateral pair's normals cancel sideways: keep the front/back sense, and the current side if it is unclear
  const cur = camera.position.clone().sub(controls.target).setY(0).normalize();
  n.y = 0;
  if (n.length() < 0.15 * k) n.copy(cur); else n.normalize();
  if (Math.abs(n.z) > 0.3) n.set(0.35 * Math.sign(cur.x || 1), 0, Math.sign(n.z)).normalize();
  const dist = camera.position.distanceTo(controls.target);
  const target = new THREE.Vector3(0, THREE.MathUtils.lerp(0.95, c.y, 0.5), 0);
  const to = target.clone().addScaledVector(n, dist).setY(target.y + 0.3);
  tween = { t: 0, fromP: camera.position.clone(), fromT: controls.target.clone(), toP: to, toT: target };
}
function stepTween(dt) {
  if (!tween) return;
  tween.t = Math.min(1, tween.t + dt / 0.7);
  const e = tween.t * tween.t * (3 - 2 * tween.t);
  // swing around the body (slerp of the offset) rather than through it
  const a = tween.fromP.clone().sub(tween.fromT), b = tween.toP.clone().sub(tween.toT);
  const ra = a.length(), rb = b.length();
  const qa = new THREE.Vector3().copy(a).normalize(), qb = new THREE.Vector3().copy(b).normalize();
  const q = new THREE.Quaternion().setFromUnitVectors(qa, qb);
  const off = qa.applyQuaternion(new THREE.Quaternion().slerp(q, e)).multiplyScalar(THREE.MathUtils.lerp(ra, rb, e));
  controls.target.lerpVectors(tween.fromT, tween.toT, e);
  camera.position.copy(controls.target).add(off);
  if (tween.t >= 1) tween = null;
}

// ---------------------------------------------------------------- UI
let mode = 'muscles', current = null;
const groupsPresent = GROUPS.filter(([g]) => [...muscles.values()].some((m) => m.group === g));
const nDeep = [...muscles.values()].filter((m) => !m.labels.length).length;
$('count').textContent = nDeep ? `BODYX · ${muscles.size - nDeep} ON THE SURFACE · ${nDeep} DEEP` : `BODYX · ${muscles.size} MUSCLES ON THE SURFACE`;

function card(html) { $('card').innerHTML = html; $('card').style.display = html ? 'block' : 'none'; }
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const groupName = (g) => (GROUPS.find(([k]) => k === g) || [g, g])[1];

function selectMuscle(m) {
  current = { kind: 'muscle', key: m.name };
  paint({ primary: m.labels }, { primary: m.deep || [] });
  const depth = m.labels.length ? '' : ' · deep inside, shown see-through';
  card(`<h2>${esc(m.name)}</h2>${m.anatomical ? `<p class="anat">${esc(m.anatomical)}</p>` : ''}` +
       `${m.fn ? `<p class="does">${esc(m.fn)}</p>` : ''}<p>${esc(groupName(m.group))}${depth}</p>${exercisesFor(m)}`);
  renderList();
}
function selectGroup(g) {
  current = { kind: 'group', key: g };
  const labels = selectable.filter((l) => l.s.group === g).map((l) => l.i);
  // a group lights its surface, and its deep muscles are one tap away in the list; a group with nothing on the
  // surface (breathing, deep core) shows its deep muscles in the x-ray instead
  const inGroup = [...muscles.values()].filter((m) => m.group === g);
  const deepIds = labels.length ? [] : inGroup.flatMap((m) => m.deep || []);
  paint({ primary: labels }, { primary: deepIds });
  const names = [...new Set(inGroup.filter((m) => !labels.length || m.labels.length).map((m) => m.name))];
  card(`<h2>${esc(groupName(g))}</h2><p>${names.map(esc).join(', ')}</p>`);
  renderChips(); renderList();
}
function selectExercise(ex) {
  current = { kind: 'exercise', key: ex.id };
  const roles = { primary: [], secondary: [], stabilizer: [] };
  const deepRoles = { primary: [], secondary: [], stabilizer: [] };
  for (const mu of ex.muscles) {
    const t = targetsById[mu.target];
    if (!t || !roles[mu.role]) continue;
    for (const b of t.bases) {
      const base = b.replace(/^\(|\)$/g, '');
      for (const i of labelsOfBase.get(base) || []) roles[mu.role].push(i);
      // a target with nothing on the surface (deep rotators, hip flexors) shows its deep muscles
      if (!t.bases.some((x) => labelsOfBase.has(x.replace(/^\(|\)$/g, '')))) for (const id of deepOfBase.get(base) || []) deepRoles[mu.role].push(id);
    }
  }
  paint(roles, deepRoles);
  const legend = ['primary', 'secondary', 'stabilizer'].filter((r) => roles[r].length)
    .map((r) => `<span style="--c:#${ROLE_COLOR[r].getHexString()}">${ROLE_WORD[r]}</span>`).join('');
  card(`<h2>${esc(ex.name)}</h2><p>${esc(ex.summary || '')}</p><div class="legend">${legend}</div>${researchHtml(ex.research)}`);
  renderList();
}

// what the studies say (Content/content.json exercise.research), in everyday words: how you move, how hard each
// muscle works through the rep (solid = measured in studies, outlined = estimated), which muscles work hardest,
// the hardest part, good to know, try this, how sure we are, and the sources
const LEVEL = { minimal: 0.12, low: 0.35, moderate: 0.62, high: 0.92 };
const WORKS = { minimal: 'barely works', low: 'works a little', moderate: 'works moderately', high: 'works hard' };
const SURE = { high: 'Strong evidence', moderate: 'Some evidence', low: 'Early evidence' };
const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : '');
const shortCite = (st) => {
  const first = st.authors.split(',')[0].trim(), w = first.split(' ');
  const surname = w.length > 1 && /^[A-Z.\-]+$/.test(w[w.length - 1]) ? w.slice(0, -1).join(' ') : first;
  return `${surname}${st.authors.includes(',') ? ' et al.' : ''} ${st.year}`;
};
const cites = (ids) => {
  const ss = (ids || []).map((i) => studiesById[i]).filter(Boolean);
  return ss.length ? `<cite>${ss.map((st) => esc(shortCite(st))).join(' · ')}</cite>` : '';
};
const bar = (lv) => {
  const w = LEVEL[lv?.level];
  if (w == null) return '<td class="na">–</td>';
  return `<td title="${esc(WORKS[lv.level])}${lv.evidence === 'measured' ? ' (measured in studies)' : ' (estimated)'}"><i class="lv ${lv.evidence === 'measured' ? 'm' : 'e'}" style="width:${Math.round(w * 100)}%"></i></td>`;
};
function researchHtml(r) {
  if (!r) return '';
  const out = [];
  if (r.rom.length) out.push('<h4>How you move</h4><ul class="rom">' + r.rom.map((x) => `<li><b>${esc(cap(x.joint))}</b> ${esc(x.text)}</li>`).join('') + '</ul>');
  const rows = r.muscles.filter((m) => m.phases.some((p) => LEVEL[p.level] != null));
  if (rows.length) {
    out.push('<h4>Through the rep</h4><table class="grid"><tr><th></th>' + r.phases.map((p) => `<th>${esc(p.name)}</th>`).join('') + '</tr>' +
      rows.map((m) => `<tr><th title="${esc(m.anatomical || '')}">${esc(cap(m.name))}</th>${r.phases.map((p) => bar(m.phases.find((x) => x.phase === p.id))).join('')}</tr>`).join('') +
      '</table><p class="key"><i class="lv m"></i>measured in studies <i class="lv e"></i>estimated</p>');
  }
  const meas = r.muscles.filter((m) => m.overall && m.overall.evidence === 'measured' && m.overall.value != null && m.overall.unit);
  const units = {};
  for (const m of meas) units[m.overall.unit] = (units[m.overall.unit] || 0) + 1;
  const pref = '% of max effort';
  const unit = Object.keys(units).sort((a, b) => units[b] - units[a] || (b === pref) - (a === pref))[0];
  const bars = meas.filter((m) => m.overall.unit === unit).sort((a, b) => b.overall.value - a.overall.value);
  if (bars.length >= 2) {
    const top = Math.max(...bars.map((m) => m.overall.value), 1);
    const src = new Set(bars.flatMap((m) => m.overall.studies));
    out.push(`<h4>Which muscles work hardest <span>${esc(unit)}</span></h4><table class="bars">` + bars.map((m) =>
      `<tr><th title="${esc(m.anatomical || '')}">${esc(cap(m.name))}</th><td><i style="width:${Math.round(100 * Math.min(m.overall.value / top, 1))}%"></i></td><td>${m.overall.value >= 10 ? Math.round(m.overall.value) : m.overall.value.toFixed(1)}</td></tr>`).join('') +
      `</table><p class="key">${src.size > 1 ? `Measured in ${src.size} studies with different weights and set-ups, so compare bars from the same study.` : 'Measured in one study: ' + cites([...src])}</p>`);
  }
  if (r.hardest) out.push(`<div class="stick"><h4>Hardest part</h4><p>${esc(r.hardest.text)}</p>${cites(r.hardest.studies)}</div>`);
  if (r.findings.length) out.push('<h4>Good to know</h4><ul class="tk">' + r.findings.map((t) => `<li>${esc(t.text)}${cites(t.studies)}</li>`).join('') + '</ul>');
  if (r.tips.length) out.push('<h4>Try this</h4><ul class="tk">' + r.tips.map((v) => `<li><b>${esc(cap(v.change))}</b>: ${esc(v.effect)}${cites(v.studies)}</li>`).join('') + '</ul>');
  if (r.evidence) out.push(`<h4>How sure we are</h4><p>${esc(r.evidence)}</p>`);
  const ss = r.studies.map((i) => studiesById[i]).filter(Boolean);
  if (ss.length) {
    out.push(`<h4>Sources · ${ss.length} ${ss.length === 1 ? 'study' : 'studies'}</h4><ul class="st">` + ss.map((st) => {
      const url = st.pmid ? `https://pubmed.ncbi.nlm.nih.gov/${encodeURIComponent(st.pmid)}/` : `https://pubmed.ncbi.nlm.nih.gov/?term=${encodeURIComponent(st.title)}`;
      return `<li><a href="${url}" target="_blank" rel="noopener">${esc(shortCite(st))}</a> ${esc(st.title)}. <i>${esc(st.journal)}</i></li>`;
    }).join('') + '</ul>');
  }
  return `<details class="research"><summary>What the studies say <span>${esc(SURE[r.confidence] || SURE.low)}</span></summary>${out.join('')}</details>`;
}
function clearSelection() { current = null; paint({}); card(''); renderChips(); renderList(); }
// the exercises that train a muscle (content targets name catalog bases), strongest role first
function exercisesFor(m) {
  if (!content) return '';
  const bases = new Set([m.base]);
  const rank = { primary: 0, secondary: 1, stabilizer: 2 };
  const hits = [];
  for (const ex of content.exercises) {
    let best = 9;
    for (const mu of ex.muscles) {
      const t = targetsById[mu.target];
      if (t && t.bases.some((b) => bases.has(b.replace(/^\(|\)$/g, '')))) best = Math.min(best, rank[mu.role] ?? 9);
    }
    if (best < 9) hits.push([best, ex]);
  }
  if (!hits.length) return '';
  hits.sort((a, b) => a[0] - b[0] || a[1].name.localeCompare(b[1].name));
  const items = hits.slice(0, 6).map(([r, ex]) => `<button class="ex" data-ex="${esc(ex.id)}">${esc(ex.name)}<small>${['main', 'helps', 'steadies'][r]}</small></button>`).join('');
  return `<div class="exs">${items}</div>`;
}
$('card').addEventListener('click', (e) => {
  const b = e.target.closest('button.ex');
  if (!b || !content) return;
  const ex = content.exercises.find((x) => x.id === b.dataset.ex);
  if (ex) { setMode('exercises'); selectExercise(ex); }
});

function renderChips() {
  const el = $('chips');
  el.innerHTML = '';
  el.style.display = mode === 'muscles' ? 'flex' : 'none';
  for (const [g, name] of groupsPresent) {
    const b = document.createElement('button');
    b.textContent = name;
    b.setAttribute('aria-pressed', String(current?.kind === 'group' && current.key === g));
    b.onclick = () => (current?.kind === 'group' && current.key === g ? clearSelection() : selectGroup(g));
    el.appendChild(b);
  }
}
function renderList() {
  const el = $('list'), q = $('q').value.trim().toLowerCase();
  el.innerHTML = '';
  if (mode === 'muscles') {
    const items = [...muscles.values()].filter((m) => !q || m.name.toLowerCase().includes(q) || (m.anatomical || '').toLowerCase().includes(q) ||
      groupName(m.group).toLowerCase().includes(q))
      .sort((a, b) => groupName(a.group).localeCompare(groupName(b.group)) || a.name.localeCompare(b.name));
    for (const m of items) {
      const b = document.createElement('button');
      b.innerHTML = `${esc(m.name)}<small>${esc(groupName(m.group))}${m.labels.length ? '' : ' · deep'}</small>`;
      b.title = m.anatomical || '';
      b.setAttribute('aria-pressed', String(current?.kind === 'muscle' && current.key === m.name));
      b.onclick = () => selectMuscle(m);
      el.appendChild(b);
    }
  } else {
    const items = (content?.exercises || []).filter((e) => !q || e.name.toLowerCase().includes(q) || (e.aliases || []).some((a) => a.includes(q)));
    for (const e of items) {
      const b = document.createElement('button');
      b.innerHTML = `${esc(e.name)}<small>${esc(e.movement || (e.pattern || '').replace(/_/g, ' '))} · ${esc((e.equipment || []).map((q) => q.replace(/_/g, ' ')).join(', '))}</small>`;
      b.setAttribute('aria-pressed', String(current?.kind === 'exercise' && current.key === e.id));
      b.onclick = () => selectExercise(e);
      el.appendChild(b);
    }
  }
}
function setMode(m) {
  mode = m;
  $('m-muscles').setAttribute('aria-pressed', String(m === 'muscles'));
  $('m-exercises').setAttribute('aria-pressed', String(m === 'exercises'));
  $('q').placeholder = m === 'muscles' ? 'Search muscles' : 'Search exercises';
  $('q').value = '';
  clearSelection();
}
$('m-muscles').onclick = () => setMode('muscles');
$('m-exercises').onclick = () => setMode('exercises');
$('q').oninput = renderList;

// tap a muscle: the label of the nearest corner of the hit triangle (a drag rotates instead)
const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
let down = null;
renderer.domElement.addEventListener('pointerdown', (e) => { down = [e.clientX, e.clientY]; });
renderer.domElement.addEventListener('pointerup', (e) => {
  if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 6) return;
  ndc.set((e.clientX / innerWidth) * 2 - 1, -(e.clientY / innerHeight) * 2 + 1);
  ray.setFromCamera(ndc, camera);
  const lit = [...deep.values()].filter((m3) => m3.visible);
  const dh = mat.transparent && lit.length ? ray.intersectObjects(lit, false)[0] : null;
  if (dh) { const dm = muscleOfDeep.get(dh.object.userData.id); if (dm) { if (mode !== 'muscles') setMode('muscles'); selectMuscle(dm); } return; }
  const hit = ray.intersectObject(mesh, false)[0];
  if (!hit) return;
  const f = hit.face, p = hit.point;
  const best = [f.a, f.b, f.c].map((v) => [v, Math.hypot(pos[3 * v] - p.x, pos[3 * v + 1] - p.y, pos[3 * v + 2] - p.z)]).sort((a, b) => a[1] - b[1])[0][0];
  const m = muscleOfLabel.get(lab[best]);
  if (!m) return;
  if (mode !== 'muscles') setMode('muscles');
  selectMuscle(m);
});

addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
});

renderChips(); renderList();
const start = params.get('group') || params.get('exercise') || params.get('muscle');
if (params.get('muscle')) { const m = [...muscles.values()].find((x) => x.base === params.get('muscle') || x.name === params.get('muscle')); if (m) selectMuscle(m); }
else if (params.get('group')) selectGroup(params.get('group'));
else if (params.get('exercise') && content) { const ex = content.exercises.find((e) => e.id === params.get('exercise')); if (ex) { setMode('exercises'); selectExercise(ex); } }
if (!start) card('<h2>Tap a muscle</h2><p>Or pick a group or an exercise: the worked muscles glow.</p>');
$('status').remove();
const clock = new THREE.Clock();
renderer.domElement.addEventListener('pointerdown', () => { tween = null; });
renderer.setAnimationLoop(() => {
  stepTween(clock.getDelta());
  controls.update();
  keyTarget.position.copy(controls.target);
  renderer.render(scene, camera);
});
window.__clay = { ready: true };
