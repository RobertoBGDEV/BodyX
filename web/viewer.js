// BodyX web preview: the same sculpture pack the iOS app ships, in three.js.
// Tap a muscle → it glows Ember, the camera flies in along the surface normal, a sheet explains it.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { loadBXM } from './bxm.js';

const params = new URLSearchParams(location.search);
const ASSETS = params.get('assets') || '../Assets/Anatomy/';
const CONTENT = params.get('content') || '../Content/content.json';
const MODEL = params.get('model') === 'anatomical' ? 'anatomical' : 'athlete';
const PACK = MODEL === 'athlete' ? { bxm: 'body_athlete.bxm', catalog: 'catalog_athlete.json' } : { bxm: 'body.bxm', catalog: 'catalog.json' };

const GROUP_NAMES = {
  chest: 'Chest', shoulders: 'Shoulders', biceps: 'Biceps', triceps: 'Triceps', forearms: 'Forearms', abs: 'Abs', obliques: 'Obliques',
  serratus: 'Serratus', traps: 'Traps', lats: 'Lats', upper_back: 'Upper back', rotator_cuff: 'Rotator cuff', lower_back: 'Lower back',
  glutes: 'Glutes', deep_hip: 'Deep hip rotators', hip_flexors: 'Hip flexors', quads: 'Quads', hamstrings: 'Hamstrings', adductors: 'Adductors',
  calves: 'Calves', shins: 'Shins', neck: 'Neck', deep_core: 'Deep core', breathing: 'Breathing muscles', jaw: 'Jaw', head: 'Head & face',
  hands: 'Hands', feet: 'Feet', pelvic_floor: 'Pelvic floor', bone: 'Skeleton', eye: 'Eyes'
};
const COLORS = { muscle: 0xa6a9b0, tendon: 0xdad6cc, connective: 0xdad6cc, bone: 0xd8d3c6, eye: 0xc4c6cb, ember: 0xff5a1f,
  // sculpted athlete head (character reference sheet palette)
  skin: 0xc9a98f, hair: 0x1b1b1b, brows: 0x241b16, lips: 0xb87373, sclera: 0xece8e2, iris: 0x3b2a21, pupil: 0x0a0a0a };
const ROUGHNESS = { bone: 0.72, eye: 0.3, skin: 0.55, muscle: 0.52, hair: 0.45, brows: 0.7, lips: 0.45, sclera: 0.25, iris: 0.2, pupil: 0.1 };
const FIXED_KINDS = new Set(['hair', 'brows', 'lips', 'sclera', 'iris', 'pupil']); // never tinted

const canvasHost = document.body;
const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.95;
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.shadowMap.enabled = false;
canvasHost.prepend(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0xeef0f3);
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.42;
scene.add(new THREE.HemisphereLight(0xffffff, 0x6d7079, 0.4));

const camera = new THREE.PerspectiveCamera(30, window.innerWidth / window.innerHeight, 0.02, 40);
camera.position.set(0, 0.95, 4.6);
scene.add(camera);
const key = new THREE.DirectionalLight(0xffffff, 2.1); key.position.set(-1.7, 2.6, 1.2); camera.add(key);
const rim = new THREE.DirectionalLight(0xffffff, 1.2); rim.position.set(2.0, 1.6, -4.0); camera.add(rim);
const fill = new THREE.DirectionalLight(0xdfe6ff, 0.35); fill.position.set(2.5, -0.4, 1.0); camera.add(fill);

const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0, 0.88, 0);
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.minDistance = 0.18;
controls.maxDistance = 7.5;
controls.rotateSpeed = 0.7;
controls.update();

const $ = (id) => document.getElementById(id);
const state = { selected: null, peel: 0, bones: true, isolate: false, catalog: null, content: null, byId: {}, meshes: [], meshById: {}, byBase: {} };

// ---------------------------------------------------------------- loading
const tl = new THREE.TextureLoader();
const [albedo, normal] = await Promise.all([tl.loadAsync(ASSETS + 'fibre_albedo.png'), tl.loadAsync(ASSETS + 'fibre_normal.png')]);
for (const t of [albedo, normal]) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = renderer.capabilities.getMaxAnisotropy(); }
albedo.colorSpace = THREE.SRGBColorSpace;

const matCache = new Map();
function material(kind, tint) {
  const k = kind + '|' + (tint ?? '-');
  if (matCache.has(k)) return matCache.get(k);
  const textured = kind === 'muscle' || kind === 'tendon' || kind === 'connective';
  const m = new THREE.MeshStandardMaterial({
    color: tint ?? COLORS[kind] ?? COLORS.muscle,
    roughness: ROUGHNESS[kind] ?? 0.36,
    metalness: 0,
    map: textured ? albedo : null,
    normalMap: textured ? normal : null,
    normalScale: new THREE.Vector2(kind === 'muscle' ? 1 : 0.5, kind === 'muscle' ? 1 : 0.5),
  });
  matCache.set(k, m);
  return m;
}

const [pack, catalog, content] = await Promise.all([
  loadBXM(ASSETS + PACK.bxm),
  fetch(ASSETS + PACK.catalog).then((r) => r.json()),
  fetch(CONTENT).then((r) => r.json()).catch(() => null),
]);
state.catalog = catalog; state.content = content;
for (const s of catalog.structures) { state.byId[s.id] = s; (state.byBase[s.base] ||= []).push(s); }
const root = new THREE.Group();
scene.add(root);
for (const m of pack.meshes) {
  const s = state.byId[m.id] || {};
  const mesh = new THREE.Mesh(m.geometry, m.submeshes.map((sm) => material(sm.material)));
  mesh.name = m.id;
  mesh.userData = { structure: s, kinds: m.submeshes.map((sm) => sm.material) };
  root.add(mesh);
  state.meshes.push(mesh);
  state.meshById[m.id] = mesh;
}
$('count').textContent = `${MODEL === 'athlete' ? 'ATHLETE' : 'ANATOMICAL'} · ${catalog.structures.filter((s) => s.tissue === 'muscle' || s.tissue === 'connective').length} STRUCTURES`;
$('model').setAttribute('aria-label', MODEL === 'athlete' ? 'Switch to the anatomical model' : 'Switch to the sculpted athlete');
$('model').onclick = () => { const p = new URLSearchParams(location.search); p.set('model', MODEL === 'athlete' ? 'anatomical' : 'athlete'); location.search = p.toString(); };
$('loading').remove();

// exercises per base name (from content targets)
const exercisesForBase = {};
if (content) {
  const targetsByBase = {};
  for (const t of content.targets) for (const b of t.bases) (targetsByBase[b] ||= []).push(t.id);
  const rank = { primary: 0, secondary: 1, stabilizer: 2 };
  for (const [base, tids] of Object.entries(targetsByBase)) {
    const list = [];
    for (const e of content.exercises) {
      const roles = e.muscles.filter((m) => tids.includes(m.target)).map((m) => m.role);
      if (roles.length) list.push({ e, role: roles.sort((a, b) => rank[a] - rank[b])[0] });
    }
    list.sort((a, b) => rank[a.role] - rank[b.role] || (!!b.e.lab - !!a.e.lab) || a.e.name.localeCompare(b.e.name));
    exercisesForBase[base] = list;
  }
}

// ---------------------------------------------------------------- appearance
function paint() {
  const sel = state.selected && state.byId[state.selected];
  const mirror = sel ? mirrorId(sel) : null;
  for (const mesh of state.meshes) {
    const s = mesh.userData.structure;
    let tint = null;
    if (sel && s.id === sel.id) tint = COLORS.ember;
    else if (mirror && s.id === mirror) tint = 0xd88a6a;
    mesh.material = mesh.userData.kinds.map((k) => material(k, tint == null || FIXED_KINDS.has(k) ? null : (k === 'tendon' ? 0xe6b49e : tint)));
  }
}

function applyVisibility() {
  const sel = state.selected && state.byId[state.selected];
  const keep = new Set(sel ? [sel.id, mirrorId(sel)] : []);
  for (const mesh of state.meshes) {
    const s = mesh.userData.structure;
    let visible = true;
    if (s.tissue === 'bone') visible = state.bones;
    else if (s.tissue === 'eye') visible = state.peel === 0 || MODEL === 'athlete';
    else if (s.tissue === 'skin') visible = true;
    else visible = !s.layer || s.layer > state.peel;
    if (state.isolate && sel && s.tissue !== 'bone') visible = keep.has(s.id);
    mesh.visible = visible;
  }
}

function mirrorId(s) {
  if (s.side === 'l') return s.id.slice(0, -2) + '_r';
  if (s.side === 'r') return s.id.slice(0, -2) + '_l';
  return null;
}

// ---------------------------------------------------------------- camera flights
let flight = null;
function flyTo(target, position, duration = 900) {
  flight = { t0: performance.now(), duration, fromT: controls.target.clone(), fromP: camera.position.clone(), toT: target.clone(), toP: position.clone() };
}
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

function focusStructure(s, normal) {
  const c = new THREE.Vector3(...s.center);
  let dir = normal ? normal.clone() : new THREE.Vector3(s.center[0] * 0.6, 0.15, s.center[2] < -0.02 ? -1 : 1);
  dir.y = THREE.MathUtils.clamp(dir.y, -0.45, 0.55);
  if (Math.abs(dir.x) < 1e-3 && Math.abs(dir.z) < 1e-3) dir.z = 1;
  dir.normalize();
  const fit = (s.radius * 1.9) / Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
  const dist = THREE.MathUtils.clamp(fit, 0.22, 2.4);
  // keep the subject above the sheet
  const target = c.clone().add(new THREE.Vector3(0, -dist * 0.12, 0));
  flyTo(target, c.clone().add(dir.multiplyScalar(dist)).add(new THREE.Vector3(0, -dist * 0.12, 0)));
}

function resetView() {
  flyTo(new THREE.Vector3(0, 0.88, 0), new THREE.Vector3(0, 0.95, 4.6));
}

// ---------------------------------------------------------------- selection + sheet
function select(id, normal) {
  state.selected = id;
  paint();
  applyVisibility();
  const sheet = $('sheet');
  if (!id) { sheet.classList.remove('open'); return; }
  const s = state.byId[id];
  focusStructure(s, normal);
  const def = catalog.definitions[s.base] || catalog.definitions[s.base.replace(/[()]/g, '')];
  const ex = (exercisesForBase[s.base] || []).slice(0, 5);
  const side = s.side === 'l' ? 'Left' : s.side === 'r' ? 'Right' : '';
  const layer = s.layer === 1 ? 'Superficial' : s.layer ? `Layer ${s.layer}` : '';
  sheet.innerHTML = '';
  const eyebrow = document.createElement('div'); eyebrow.className = 'eyebrow';
  eyebrow.textContent = [GROUP_NAMES[s.group] || s.group, side, layer].filter(Boolean).join(' · ');
  const h = document.createElement('h2'); h.textContent = s.name;
  sheet.append(eyebrow, h);
  if (ex.length) {
    const ul = document.createElement('ul');
    for (const { e, role } of ex) {
      const li = document.createElement('li');
      li.textContent = e.name;
      const badge = document.createElement('span'); badge.textContent = role[0].toUpperCase() + role.slice(1);
      if (role === 'primary') badge.className = 'primary';
      li.append(badge); ul.append(li);
    }
    sheet.append(ul);
  }
  if (def) {
    const p = document.createElement('p'); p.textContent = def;
    const a = document.createElement('div'); a.className = 'attr'; a.textContent = 'Adapted from Wikipedia via Z-Anatomy · CC BY-SA';
    sheet.append(p, a);
  }
  const row = document.createElement('div'); row.className = 'row';
  const iso = document.createElement('button'); iso.className = 'primary'; iso.textContent = state.isolate ? 'Show all' : 'Isolate';
  iso.onclick = () => { state.isolate = !state.isolate; $('isolate').setAttribute('aria-pressed', state.isolate); applyVisibility(); iso.textContent = state.isolate ? 'Show all' : 'Isolate'; };
  const close = document.createElement('button'); close.textContent = 'Close';
  close.onclick = () => { state.isolate = false; select(null); };
  row.append(iso, close); sheet.append(row);
  sheet.classList.add('open');
}

// ---------------------------------------------------------------- picking
const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
let down = null;
renderer.domElement.addEventListener('pointerdown', (e) => { down = { x: e.clientX, y: e.clientY, t: performance.now() }; flight = null; });
renderer.domElement.addEventListener('pointerup', (e) => {
  if (!down) return;
  const moved = Math.hypot(e.clientX - down.x, e.clientY - down.y);
  const quick = performance.now() - down.t < 400;
  down = null;
  if (moved > 6 || !quick) return;
  pick(e.clientX, e.clientY);
});
renderer.domElement.addEventListener('dblclick', () => { state.isolate = false; select(null); resetView(); });

function pick(x, y) {
  pointer.set((x / window.innerWidth) * 2 - 1, -(y / window.innerHeight) * 2 + 1);
  raycaster.setFromCamera(pointer, camera);
  const candidates = state.meshes.filter((m) => m.visible && m.userData.structure.tissue !== 'eye');
  const hit = raycaster.intersectObjects(candidates, false)[0];
  if (hit) {
    const n = hit.face ? hit.face.normal.clone().transformDirection(hit.object.matrixWorld) : null;
    if (n && n.dot(raycaster.ray.direction) > 0) n.negate();
    select(hit.object.name, n);
  } else if (state.selected) {
    state.isolate = false;
    select(null);
  }
}

// ---------------------------------------------------------------- tools
$('peel').addEventListener('input', (e) => {
  state.peel = Number(e.target.value);
  $('peelLabel').textContent = ['SURFACE', 'LAYER 2', 'LAYER 3', 'DEEP', 'DEEPEST'][state.peel];
  applyVisibility();
});
$('bones').onclick = () => { state.bones = !state.bones; $('bones').setAttribute('aria-pressed', state.bones); applyVisibility(); };
$('isolate').onclick = () => { state.isolate = !state.isolate; $('isolate').setAttribute('aria-pressed', state.isolate); applyVisibility(); };
$('reset').onclick = () => { state.isolate = false; select(null); resetView(); };
$('flip').onclick = () => {
  const t = controls.target.clone();
  const off = camera.position.clone().sub(t);
  off.x = -off.x; off.z = -off.z;
  flyTo(t, t.clone().add(off), 800);
};
const search = $('search'), results = $('results');
search.addEventListener('input', () => {
  const q = search.value.trim().toLowerCase();
  results.innerHTML = '';
  if (q.length < 2) { results.style.display = 'none'; return; }
  const seen = new Set();
  const hits = catalog.structures.filter((s) => (s.tissue === 'muscle' || s.tissue === 'connective' || s.tissue === 'skin') && (s.base.toLowerCase().includes(q) || (GROUP_NAMES[s.group] || '').toLowerCase().includes(q)))
    .filter((s) => (seen.has(s.base) ? false : seen.add(s.base)))
    .slice(0, 24);
  for (const s of hits) {
    const b = document.createElement('button');
    b.textContent = s.name;
    const small = document.createElement('small'); small.textContent = GROUP_NAMES[s.group] || s.group; b.append(small);
    b.onclick = () => { results.style.display = 'none'; search.value = ''; state.peel = 0; $('peel').value = 0; select(s.id); };
    results.append(b);
  }
  results.style.display = hits.length ? 'block' : 'none';
});

window.addEventListener('resize', () => {
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
});

// ---------------------------------------------------------------- loop
function frame(now) {
  if (flight) {
    const k = Math.min(1, (now - flight.t0) / flight.duration);
    const e = ease(k);
    controls.target.lerpVectors(flight.fromT, flight.toT, e);
    camera.position.lerpVectors(flight.fromP, flight.toP, e);
    if (k >= 1) flight = null;
  }
  controls.update();
  renderer.render(scene, camera);
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);

// test hook
window.__bodyx = {
  select: (id) => select(id), pick, state, ready: true,
  project(id) {
    const s = state.byId[id];
    const v = new THREE.Vector3(...s.center).project(camera);
    return { x: (v.x + 1) / 2 * window.innerWidth, y: (1 - v.y) / 2 * window.innerHeight };
  },
  flying: () => !!flight,
};
