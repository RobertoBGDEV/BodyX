// BodyX clay athlete: the derived clay surface (tools/muscle/skin.py) with the soft orange highlight of the
// clay-mannequin references. Tap a muscle, pick a group, or pick an exercise: the worked muscles glow
// (primary ember, secondary amber, stabiliser pale), feathered across their borders.
//
// Two bodies can carry the same muscle labels: the anatomical build (Assets/Clay, grown from the atlas by
// tools/muscle) and a studio-sculpted body (Assets/ClayStudio, an external model labelled by
// tools/muscle/ai_surface.py). The studio body is used when it is installed; the switch shows when both are.
//
// Query parameters: body (studio | anatomical), assets (folder with surface.bxm, surface_labels.json/.bin;
// overrides body), catalog, content.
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
const CLAY = new THREE.Color(0xdcdad6);
const GLOW_OUT = 0.008, RAMP_IN = 0.005;                    // metres: falloff outside a region, ramp inside it
const GROUPS = [
  ['chest', 'Chest'], ['shoulders', 'Shoulders'], ['biceps', 'Biceps'], ['triceps', 'Triceps'], ['forearms', 'Forearms'],
  ['abs', 'Abs'], ['obliques', 'Obliques'], ['serratus', 'Serratus'], ['lats', 'Lats'], ['traps', 'Traps'],
  ['upper_back', 'Upper back'], ['lower_back', 'Lower back'], ['glutes', 'Glutes'], ['quads', 'Quads'],
  ['hamstrings', 'Hamstrings'], ['adductors', 'Adductors'], ['calves', 'Calves'], ['shins', 'Shins'], ['neck', 'Neck'],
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
const [sbuf, lj, lbuf, catalog, content] = await Promise.all([
  fetch(ASSETS + 'surface.bxm').then((r) => r.arrayBuffer()),
  fetch(ASSETS + 'surface_labels.json').then((r) => r.json()),
  fetch(ASSETS + 'surface_labels.bin').then((r) => r.arrayBuffer()),
  fetch(CATALOG).then((r) => r.json()),
  fetch(CONTENT).then((r) => r.json()).catch(() => null),
]);
const surf = parseBXM(sbuf).meshes[0];
const geom = surf.geometry;
const lab = new Uint16Array(lbuf);
const nV = geom.attributes.position.count;
const byId = Object.fromEntries(catalog.structures.map((s) => [s.id, s]));
// every surface label with its catalog entry; segments (rectus_abdominis_muscle_l#2) share their muscle's entry
const L = lj.labels.map((id, i) => ({ i, id, s: byId[id.split('#')[0]] || null }));
const selectable = L.filter((l) => l.s && l.s.tissue === 'muscle' && (lj.counts[l.id] || 0) > 0);
// a muscle in the list is its name, both sides together
const muscles = new Map();
for (const l of selectable) {
  const k = l.s.name;
  if (!muscles.has(k)) muscles.set(k, { name: k, group: l.s.group, fn: l.s.function, base: l.s.base, labels: [] });
  muscles.get(k).labels.push(l.i);
}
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

// roles: { primary: [label indices], secondary: [...], stabilizer: [...] }
function paint(roles) {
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
const groupsPresent = GROUPS.filter(([g]) => selectable.some((l) => l.s.group === g));
$('count').textContent = `BODYX · ${muscles.size} MUSCLES ON THE SURFACE`;

function card(html) { $('card').innerHTML = html; $('card').style.display = html ? 'block' : 'none'; }
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const groupName = (g) => (GROUPS.find(([k]) => k === g) || [g, g])[1];

function selectMuscle(m) {
  current = { kind: 'muscle', key: m.name };
  paint({ primary: m.labels });
  card(`<h2>${esc(m.name)}</h2><p>${esc(groupName(m.group))}${m.fn ? ' · ' + esc(m.fn) : ''}</p>`);
  renderList();
}
function selectGroup(g) {
  current = { kind: 'group', key: g };
  const labels = selectable.filter((l) => l.s.group === g).map((l) => l.i);
  paint({ primary: labels });
  const names = [...new Set(selectable.filter((l) => l.s.group === g).map((l) => l.s.name))];
  card(`<h2>${esc(groupName(g))}</h2><p>${names.map(esc).join(', ')}</p>`);
  renderChips(); renderList();
}
function selectExercise(ex) {
  current = { kind: 'exercise', key: ex.id };
  const roles = { primary: [], secondary: [], stabilizer: [] };
  for (const mu of ex.muscles) {
    const t = targetsById[mu.target];
    if (!t || !roles[mu.role]) continue;
    for (const b of t.bases) for (const i of labelsOfBase.get(b.replace(/^\(|\)$/g, '')) || []) roles[mu.role].push(i);
  }
  paint(roles);
  const legend = ['primary', 'secondary', 'stabilizer'].filter((r) => roles[r].length)
    .map((r) => `<span style="--c:#${ROLE_COLOR[r].getHexString()}">${r[0].toUpperCase() + r.slice(1)}</span>`).join('');
  card(`<h2>${esc(ex.name)}</h2><p>${esc(ex.summary || '')}</p><div class="legend">${legend}</div>`);
  renderList();
}
function clearSelection() { current = null; paint({}); card(''); renderChips(); renderList(); }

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
    const items = [...muscles.values()].filter((m) => !q || m.name.toLowerCase().includes(q) || groupName(m.group).toLowerCase().includes(q))
      .sort((a, b) => groupName(a.group).localeCompare(groupName(b.group)) || a.name.localeCompare(b.name));
    for (const m of items) {
      const b = document.createElement('button');
      b.innerHTML = `${esc(m.name)}<small>${esc(groupName(m.group))}</small>`;
      b.setAttribute('aria-pressed', String(current?.kind === 'muscle' && current.key === m.name));
      b.onclick = () => selectMuscle(m);
      el.appendChild(b);
    }
  } else {
    const items = (content?.exercises || []).filter((e) => !q || e.name.toLowerCase().includes(q) || (e.aliases || []).some((a) => a.includes(q)));
    for (const e of items) {
      const b = document.createElement('button');
      b.innerHTML = `${esc(e.name)}<small>${esc((e.pattern || '').replace(/_/g, ' '))} · ${esc(e.equipment?.join(', ') || '')}</small>`;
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
const start = params.get('group') || params.get('exercise');
if (params.get('group')) selectGroup(params.get('group'));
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
