// BodyX clay athlete: the derived clay surface (tools/muscle/skin.py) with the soft orange highlight of the
// clay-mannequin references. Tap a muscle, pick a group, or pick an exercise: the worked muscles glow
// (primary ember, secondary amber, stabiliser pale), feathered across their borders.
//
// Several bodies carry the same muscle labels: the anatomical build (Assets/Clay, grown from the atlas by
// tools/muscle) and the studio-sculpted bodies, external models labelled by tools/muscle/ai_surface.py and
// studio_muscles.py: a muscular man (Assets/ClayStudio), a fit man (Assets/ClayFit) and a fit woman
// (Assets/ClayFitWoman). The muscular body is used by default; the switch lists every body installed.
//
// Deep muscles (deep.bxm next to the surface, tools/muscle/studio_muscles.py --deep) never reach the skin:
// selecting one, or an exercise that works one, turns the clay translucent (an x-ray) and lights the muscle
// inside it.
//
// Map: every muscle in its own colour with a thin dark outline, like a colour-coded anatomy chart (or every
// training group in its own colour). The colours come from the app pack (catalog_clay.json mapColor and
// groupColor, tools/muscle/clay_pack.py: muscles that touch never share one); the outline is drawn in the shader
// from each point's distance to the nearest border, about two pixels wide at any zoom. The studio body's borders
// are cut into the mesh (tools/muscle/cut_borders.py), so colours change on a smooth line, not across a triangle,
// and its texture coordinate u holds each point's exact distance to that line.
//
// Fibres: a tapped muscle comes closer (the camera zooms onto it) and shows its fibres, like an anatomy chart: the
// fibre texture of the atlas (Assets/Anatomy/fibre_albedo.png, fibre_normal.png) laid along each muscle's own fibre
// directions (fibres.bin next to the surface, tools/muscle/fibres.py from the research in tools/muscle/data/fibres.json:
// fan muscles converge, feather-shaped muscles slant onto their tendons). Groups, exercises and the map show the
// fibres of the muscles they light, and deep muscles show them in the x-ray.
//
// Explore: the camera comes close and walks round the body (drag sideways for all the way round, up and down to move
// along it, pinch or scroll to come closer). A fixed circle sits in the middle of the view: the muscles inside it
// light up in their chart colours with their fibres, like a colour-coded anatomy chart, and the rest of the body
// stays grey stone with faint fibres. As the camera moves, muscles come into the circle and light up, and the ones
// that leave it fade back to stone; a legend lists the muscles in the circle. What is in the circle comes from a
// small picture of label numbers drawn from the same camera (an ID pass), so only the muscles you can see count.
// Tapping a muscle brings it to the middle of the circle and shows its card.
//
// Query parameters: body (studio | fit | woman | anatomical), assets (folder with surface.bxm, surface_labels.json/.bin;
// overrides body), catalog, content, muscle (a catalog base name to select on load), view=map (open the map),
// by=group (the map by training group), view=explore (open the explore view).
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { parseBXM } from './bxm.js';

const params = new URLSearchParams(location.search);
// the sculpted bodies (each a full pack from tools/muscle, labelled the same way); the switch lists those installed
const BODIES = { studio: '../Assets/ClayStudio/', fit: '../Assets/ClayFit/', woman: '../Assets/ClayFitWoman/',
  anatomical: '../Assets/Clay/' };
const here = { anatomical: true };
if (!params.get('assets')) {
  await Promise.all(Object.keys(BODIES).filter((k) => k !== 'anatomical').map(async (k) => {
    here[k] = await fetch(BODIES[k] + 'surface_labels.json', { method: 'HEAD' }).then((r) => r.ok).catch(() => false);
  }));
}
const BODY = here[params.get('body')] ? params.get('body') : ['studio', 'fit', 'woman'].find((k) => here[k]) || 'anatomical';
const ASSETS = params.get('assets') || BODIES[BODY];
// each body's app pack has its own file names (so the iOS bundle can hold all of them)
const CLAY_CATALOG = params.get('assets') ? 'catalog_clay.json'
  : { fit: 'catalog_clay_fit.json', woman: 'catalog_clay_woman.json' }[BODY] || 'catalog_clay.json';
if (Object.values(here).filter(Boolean).length > 1) {
  const sw = document.getElementById('bodies');
  sw.hidden = false;
  for (const b of sw.querySelectorAll('button')) {
    b.hidden = !here[b.dataset.body];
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
const LINE = new THREE.Color(0x1d1f23);                      // the map's outline
const BD_CAP = 0.03;                                         // metres: border distances are only needed near borders
const MAP_FADE = 0.72;                                       // map with a selection: the rest fades this far to clay
const STONE = new THREE.Color(0x83868b);                     // explore: the muscles outside the circle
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
controls.minDistance = 0.3; controls.maxDistance = 7;
controls.update();
keyTarget.position.copy(controls.target);

// ---------------------------------------------------------------- data
const [sbuf, lj, lbuf, catalog, content, dbuf, clayCat, fbuf] = await Promise.all([
  fetch(ASSETS + 'surface.bxm').then((r) => r.arrayBuffer()),
  fetch(ASSETS + 'surface_labels.json').then((r) => r.json()),
  fetch(ASSETS + 'surface_labels.bin').then((r) => r.arrayBuffer()),
  fetch(CATALOG).then((r) => r.json()),
  fetch(CONTENT).then((r) => r.json()).catch(() => null),
  fetch(ASSETS + 'deep.bxm').then((r) => (r.ok ? r.arrayBuffer() : null)).catch(() => null),
  // the app pack's catalog (clay_pack.py): curated muscle actions (tools/muscle/data) replace the atlas's categories
  fetch(ASSETS + CLAY_CATALOG).then((r) => (r.ok ? r.json() : null)).catch(() => null),
  // fibre texture coordinates per point (tools/muscle/fibres.py): two float16, across and along the fibres
  fetch(ASSETS + 'fibres.bin').then((r) => (r.ok ? r.arrayBuffer() : null)).catch(() => null),
]);
const surf = parseBXM(sbuf).meshes[0];
const geom = surf.geometry;
const lab = new Uint16Array(lbuf);
const nV = geom.attributes.position.count;
const byId = Object.fromEntries(catalog.structures.map((s) => [s.id, s]));
for (const s of clayCat?.structures || []) if (byId[s.id] && s.function) byId[s.id] = { ...byId[s.id], function: s.function };
// chart colours of the map, by catalog id (surface muscles only)
const chart = Object.fromEntries((clayCat?.structures || []).filter((s) => s.mapColor).map((s) => [s.id, s]));
const hasMap = Object.keys(chart).length > 0;
// every surface label with its catalog entry; segments (rectus_abdominis_muscle_l#2) share their muscle's entry
const L = lj.labels.map((id, i) => ({ i, id, s: byId[id.split('#')[0]] || null }));
const selectable = L.filter((l) => l.s && l.s.tissue === 'muscle' && (lj.counts[l.id] || 0) > 0);
// a muscle in the list is its everyday name (Content/content.json muscles, by base), both sides together; the
// anatomical name stays as a subtitle
const plainByBase = Object.fromEntries((content?.muscles || []).map((m) => [m.base, m]));
const newMuscle = (s) => {
  const p = plainByBase[s.base];
  return { name: p?.name || s.name, anatomical: p ? s.name : null, group: s.group, fn: p?.does || s.function, base: s.base,
    fibres: p?.fibres || null, labels: [] };
};
const muscles = new Map();
for (const l of selectable) {
  const k = plainByBase[l.s.base]?.name || l.s.name;
  if (!muscles.has(k)) muscles.set(k, newMuscle(l.s));
  muscles.get(k).labels.push(l.i);
}
// the atlas's fibre texture (tiling: 8 bundles of 2.8 mm across, 7 cm along): grey shading and a normal map
const fibTex = (f) => {
  const t = new THREE.TextureLoader().load('../Assets/Anatomy/' + f);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.anisotropy = renderer.capabilities.getMaxAnisotropy();
  return t;
};
const FIB_A = fibTex('fibre_albedo.png'), FIB_N = fibTex('fibre_normal.png');
// deep muscles: their own meshes inside the body, drawn only in the x-ray, with the atlas's fibre coordinates
const deep = new Map();                                   // id -> THREE.Mesh
if (dbuf) {
  for (const dm of parseBXM(dbuf).meshes) {
    const s = byId[dm.id];
    if (!s) continue;
    const m3 = new THREE.Mesh(dm.geometry, new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.5, metalness: 0,
      map: FIB_A, normalMap: FIB_N, normalScale: new THREE.Vector2(0.8, 0.8) }));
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
// each label's map colours (null: bare skin, which stays clay)
const labelChart = L.map((l) => chart[l.id.split('#')[0]] || null);
const muscleCol = labelChart.map((c) => (c ? new THREE.Color(c.mapColor) : null));
const groupCol = labelChart.map((c) => (c ? new THREE.Color(c.groupColor || c.mapColor) : null));
const hexOf = (m, by) => { const c = labelChart[m.labels[0]]; return c ? (by === 'group' ? c.groupColor || c.mapColor : c.mapColor) : null; };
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
const bdist = new Float32Array(nV).fill(BD_CAP);            // distance to the nearest muscle border (filled below)
geom.setAttribute('bd', new THREE.BufferAttribute(bdist, 1));
const lineW = new Float32Array(nV).fill(1);                  // the outline's strength (a selection fades the rest)
geom.setAttribute('lw', new THREE.BufferAttribute(lineW, 1));
// fibres: each point's texture coordinates across and along its muscle's fibres (fibres.bin; none off the muscles),
// and the fibre layer's strength (1 on the lit muscles)
const fibUV = new Float32Array(nV * 2), hasFib = new Uint8Array(nV);
if (fbuf && fbuf.byteLength === nV * 4) {
  const h = new Uint16Array(fbuf), half = THREE.DataUtils.fromHalfFloat;
  for (let v = 0; v < nV; v++) {
    const a = half(h[2 * v]), b = half(h[2 * v + 1]);
    if (Number.isFinite(a) && Number.isFinite(b)) { fibUV[2 * v] = a; fibUV[2 * v + 1] = b; hasFib[v] = 1; }
  }
}
geom.setAttribute('fib', new THREE.BufferAttribute(fibUV, 2));
const fibW = new Float32Array(nV);
geom.setAttribute('fw', new THREE.BufferAttribute(fibW, 1));
// explore: each point's label number, and each label's weight in the circle (0 stone .. 1 lit) and its colour there
// (sRGB), one texel a label
const lidA = new Float32Array(nV);
for (let v = 0; v < nV; v++) lidA[v] = lab[v];
geom.setAttribute('lid', new THREE.BufferAttribute(lidA, 1));
const focusData = new Uint8Array(lj.labels.length * 4);
const focusTex = new THREE.DataTexture(focusData, lj.labels.length, 1, THREE.RGBAFormat);
focusTex.needsUpdate = true;
const mapU = { uMap: { value: 0 }, uLine: { value: LINE }, uPx: { value: 1e-3 },
  uFibA: { value: FIB_A }, uFibN: { value: FIB_N }, uFibShade: { value: 0.5 }, uFibBump: { value: 0.9 },
  uExplore: { value: 0 }, uFocus: { value: focusTex }, uStone: { value: STONE } };
const mat = new THREE.MeshStandardMaterial({ color: 0xffffff, vertexColors: true, roughness: 0.55, metalness: 0 });
mat.onBeforeCompile = (sh) => {
  Object.assign(sh.uniforms, mapU);
  sh.vertexShader = 'attribute vec3 hle;\nattribute float bd;\nattribute float lw;\nattribute vec2 fib;\nattribute float fw;\nattribute float lid;\n' +
    'uniform sampler2D uFocus;\nuniform float uExplore;\n' +
    'varying vec3 vHle;\nvarying float vBd;\nvarying float vLw;\nvarying float vDepth;\nvarying vec2 vFib;\nvarying float vFw;\nvarying float vFocus;\nvarying vec3 vFCol;\n' +
    sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n vHle = hle;\n vBd = bd;\n vLw = lw;\n vFib = fib;\n vFw = fw;\n' +
      ' vFocus = 1.0; vFCol = vec3(0.0);\n' +
      ' if (uExplore > 0.5) { vec4 ft = texelFetch(uFocus, ivec2(int(lid + 0.5), 0), 0); vFocus = ft.r; vFCol = pow(ft.gba, vec3(2.2)); }')
      .replace('#include <project_vertex>', '#include <project_vertex>\n vDepth = -mvPosition.z;');
  // fibres: the texture's grooves darken the colour (and the glow) and bend the normal; the tangent frame comes from
  // the screen-space derivatives of the fibre coordinates (no tangents needed)
  // the map's outline: points within half a line width of a border, the width about two screen pixels at the
  // point's depth (uPx: metres per pixel at one metre) and at least a millimetre, the edge antialiased
  // explore: a label's weight in the circle (vFocus) takes it from stone with faint fibres to its colour in the circle
  // (vFCol) with full fibres, a soft glow and its outline
  sh.fragmentShader = 'varying vec3 vHle;\nvarying float vBd;\nvarying float vLw;\nvarying float vDepth;\nvarying vec2 vFib;\nvarying float vFw;\nvarying float vFocus;\nvarying vec3 vFCol;\n' +
    'uniform float uMap;\nuniform vec3 uLine;\nuniform float uPx;\nuniform sampler2D uFibA;\nuniform sampler2D uFibN;\nuniform float uFibShade;\nuniform float uFibBump;\n' +
    'uniform float uExplore;\nuniform vec3 uStone;\n' + sh.fragmentShader
    .replace('#include <color_fragment>', '#include <color_fragment>\n float fwE = vFw;\n' +
      ' if (uExplore > 0.5) { diffuseColor.rgb = mix(uStone, vFCol, vFocus); fwE *= mix(0.6, 1.0, vFocus); }\n' +
      ' float fibShade = 1.0;\n' +
      ' if (fwE > 0.001) { float fa = texture2D(uFibA, vFib).r;' +
      ' fibShade = mix(1.0, mix(1.0 - uFibShade, 1.0 + 0.2 * uFibShade, smoothstep(0.69, 1.0, fa)), fwE);' +
      ' diffuseColor.rgb *= fibShade; }\n' +
      ' if (uMap > 0.5 || uExplore > 0.5) { float hw = max(0.0005, 0.9 * uPx * vDepth);' +
      ' float aa = max(fwidth(vBd), 1e-6) * 0.7; float k = 1.0 - smoothstep(hw - aa, hw + aa, vBd);' +
      ' diffuseColor.rgb = mix(diffuseColor.rgb, uLine, k * (uExplore > 0.5 ? 0.75 * vFocus : vLw)); }')
    .replace('#include <normal_fragment_maps>', '#include <normal_fragment_maps>\n' +
      ' if (fwE > 0.001) { vec3 q0 = dFdx(-vViewPosition), q1 = dFdy(-vViewPosition);' +
      ' vec2 st0 = dFdx(vFib), st1 = dFdy(vFib); vec3 q1p = cross(q1, normal), q0p = cross(normal, q0);' +
      ' vec3 ft = q1p * st0.x + q0p * st1.x, fb = q1p * st0.y + q0p * st1.y;' +
      ' float det = max(dot(ft, ft), dot(fb, fb));' +
      ' if (det > 0.0) { float sc = inversesqrt(det); vec3 mn = texture2D(uFibN, vFib).xyz * 2.0 - 1.0;' +
      ' mn.xy *= uFibBump * fwE; normal = normalize(mat3(ft * sc, fb * sc, normal) * mn); } }')
    .replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n totalEmissiveRadiance += (uExplore > 0.5 ? vFCol * 0.1 * vFocus : vHle) * fibShade;');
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

// edge graph (CSR) once; each highlight is a capped Dijkstra from the region border. Points on a cut border
// (cut_borders.py) are doubled, one copy per muscle: the copies are joined by zero-length edges, so distances
// (and the highlight's feathering) run across the cut
const pos = geom.attributes.position.array, idx = geom.index.array;
const twins = [];
{
  const bits = new Uint32Array(pos.buffer, pos.byteOffset, pos.length), seen = new Map();
  for (let v = 0; v < nV; v++) {
    const k = bits[3 * v] + ',' + bits[3 * v + 1] + ',' + bits[3 * v + 2], w = seen.get(k);
    if (w !== undefined) twins.push(w, v);
    seen.set(k, v);
  }
}
const deg = new Int32Array(nV + 1);
for (let k = 0; k < idx.length; k++) deg[idx[k] + 1] += 2;
for (let k = 0; k < twins.length; k++) deg[twins[k] + 1] += 1;
for (let v = 0; v < nV; v++) deg[v + 1] += deg[v];
const adj = new Int32Array(deg[nV]), elen = new Float32Array(deg[nV]);
{
  const fp = deg.slice(0, nV);
  const len = (a, b) => Math.hypot(pos[3 * a] - pos[3 * b], pos[3 * a + 1] - pos[3 * b + 1], pos[3 * a + 2] - pos[3 * b + 2]);
  for (let t = 0; t < idx.length; t += 3) for (let e = 0; e < 3; e++) {
    const a = idx[t + e], b = idx[t + (e + 1) % 3], d = len(a, b);
    adj[fp[a]] = b; elen[fp[a]++] = d; adj[fp[b]] = a; elen[fp[b]++] = d;
  }
  for (let k = 0; k < twins.length; k += 2) {
    const a = twins[k], b = twins[k + 1];
    adj[fp[a]] = b; elen[fp[a]++] = 0; adj[fp[b]] = a; elen[fp[b]++] = 0;
  }
}

// capped Dijkstra: dist (a Float64Array: with the zero-length edges, float32 rounding would let two copies of a
// point re-queue each other forever) holds the seeds, and grows across edges whose ends `same` joins
function spread(dist, cap, same) {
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
  for (let v = 0; v < dist.length; v++) if (dist[v] < cap) push(dist[v], v);
  while (hd.length) {
    const [d, a] = pop();
    if (d > dist[a] || d > cap) continue;
    for (let k = deg[a]; k < deg[a + 1]; k++) {
      const b = adj[k], nd = d + elen[k];
      if (same(a, b) && nd < dist[b] - 1e-12) { dist[b] = nd; push(nd, b); }
    }
  }
  return dist;
}

function regionWeights(member) {
  // smoothstep of the signed edge distance to the region border (inside +), capped
  const dist = new Float64Array(nV).fill(1e9);
  for (let a = 0; a < nV; a++) for (let k = deg[a]; k < deg[a + 1]; k++) {
    if (member[a] !== member[adj[k]]) dist[a] = Math.min(dist[a], 0.5 * elen[k]);
  }
  spread(dist, Math.max(GLOW_OUT, RAMP_IN) * 1.5, (a, b) => member[a] === member[b]);
  const w = new Float32Array(nV);
  for (let v = 0; v < nV; v++) {
    const sd = member[v] ? Math.min(dist[v], 1) : -Math.min(dist[v], 1);
    const x = THREE.MathUtils.clamp((sd + GLOW_OUT) / (GLOW_OUT + RAMP_IN), 0, 1);
    w[v] = x * x * (3 - 2 * x);
  }
  return w;
}

// the map's border distance: on a cut surface its texture coordinate u (cut_borders.py, exact); otherwise from
// every border between two labels (at least one of them a muscle), within each label, starting at half an edge
if (lj.cut) {
  const uv = geom.attributes.uv.array;
  for (let v = 0; v < nV; v++) bdist[v] = Math.min(uv[2 * v], BD_CAP);
} else {
  const bare = L.map((l) => !labelChart[l.i]), d = new Float64Array(nV).fill(BD_CAP);
  for (let a = 0; a < nV; a++) for (let k = deg[a]; k < deg[a + 1]; k++) {
    const b = adj[k];
    if (lab[a] !== lab[b] && !(bare[lab[a]] && bare[lab[b]])) d[a] = Math.min(d[a], 0.5 * elen[k]);
  }
  bdist.set(spread(d, BD_CAP, (a, b) => lab[a] === lab[b]));
}

// the fibre layer on the given labels (and nowhere else)
function showFibres(labels) {
  for (let v = 0; v < nV; v++) fibW[v] = hasFib[v] && labels && labels.has(lab[v]) ? 1 : 0;
  geom.attributes.fw.needsUpdate = true;
}

// roles: { primary: [label indices], secondary: [...], stabilizer: [...] }; deepRoles: the same with deep mesh ids;
// view.zoom: come close to the selection (a tapped muscle; view.at: the tapped point, for its side)
function paint(roles, deepRoles = {}, view = null) {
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
  if (mode === 'explore') { paintExplore(); return; }
  if (mode === 'map') { paintMap(roles, deepRoles, anyDeep, view); return; }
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
  showFibres(all.length ? new Set(all) : null);
  if (all.length) faceSelection(new Set(all), view);
  else if (anyDeep) faceDeep(Object.values(deepRoles).flat(), view);
}
// the map: every muscle (or group) in its chart colour; with a selection, the rest fades toward the clay
function paintMap(roles, deepRoles, anyDeep, view) {
  const all = Object.values(roles).flat();
  const focus = all.length ? new Set(all) : null;
  const cols = mapBy === 'group' ? groupCol : muscleCol;
  for (let v = 0; v < nV; v++) {
    const i = lab[v], c = cols[i] || CLAY;
    const f = focus && !focus.has(i) ? MAP_FADE : 0;
    lineW[v] = f ? 0.22 : 1;
    colors[3 * v] = c.r + (CLAY.r - c.r) * f; colors[3 * v + 1] = c.g + (CLAY.g - c.g) * f; colors[3 * v + 2] = c.b + (CLAY.b - c.b) * f;
    const e = focus && !f ? 0.12 : 0;
    emis[3 * v] = c.r * e; emis[3 * v + 1] = c.g * e; emis[3 * v + 2] = c.b * e;
  }
  geom.attributes.color.needsUpdate = true;
  geom.attributes.hle.needsUpdate = true;
  geom.attributes.lw.needsUpdate = true;
  showFibres(focus);
  if (focus) faceSelection(focus, view);
  else if (anyDeep) faceDeep(Object.values(deepRoles).flat(), view);
}

// explore: stone with fibres everywhere; the shader colours the muscles in the circle (the focus texture below)
function paintExplore() {
  for (let v = 0; v < nV; v++) fibW[v] = hasFib[v];
  geom.attributes.fw.needsUpdate = true;
}

// a deep-only selection: look at it from the side of the body it lies nearest
function faceDeep(ids, view) {
  if (view?.zoom) {
    // one side (the tapped one, else the one nearer the camera); both if the two lie close together
    const sideOf = (id) => (id.endsWith('_l') ? 1 : id.endsWith('_r') ? -1 : 0);
    const boxOf = (sel) => { const b = new THREE.Box3(); for (const id of sel) if (deep.get(id)) { deep.get(id).geometry.computeBoundingBox(); b.union(deep.get(id).geometry.boundingBox); } return b; };
    const L_ = ids.filter((id) => sideOf(id) > 0), R_ = ids.filter((id) => sideOf(id) < 0);
    let pick = ids;
    if (L_.length && R_.length) {
      const cl = boxOf(L_).getCenter(new THREE.Vector3()), cr = boxOf(R_).getCenter(new THREE.Vector3());
      if (cl.distanceTo(cr) > 0.12) {
        const left = view.at ? view.at.x >= 0 : cl.distanceTo(camera.position) <= cr.distanceTo(camera.position);
        pick = [...(left ? L_ : R_), ...ids.filter((id) => !sideOf(id))];
      }
    }
    const box = boxOf(pick);
    if (box.isEmpty()) return;
    const c = box.getCenter(new THREE.Vector3()), r = box.getSize(new THREE.Vector3()).length() / 2;
    const n = new THREE.Vector3(Math.abs(c.x) > 0.06 ? Math.sign(c.x) * 0.7 : 0, 0.15, c.z >= -0.02 ? 1 : -1).normalize();
    zoomTo(c, n, r);
    return;
  }
  const box = new THREE.Box3();
  for (const id of ids) if (deep.get(id)) { deep.get(id).geometry.computeBoundingBox(); box.union(deep.get(id).geometry.boundingBox); }
  if (box.isEmpty()) return;
  const c = box.getCenter(new THREE.Vector3());
  const n = new THREE.Vector3(Math.abs(c.x) > 0.12 ? Math.sign(c.x) * 0.5 : 0, 0, c.z >= -0.02 ? 1 : -1).normalize();
  const dist = Math.max(camera.position.distanceTo(controls.target), FAR);
  const target = new THREE.Vector3(0, THREE.MathUtils.lerp(0.95, c.y, 0.5), 0);
  const to = target.clone().addScaledVector(n, dist).setY(target.y + 0.3);
  tween = { t: 0, fromP: camera.position.clone(), fromT: controls.target.clone(), toP: to, toT: target };
}

// come close: aim at c from direction n, near enough that a selection of radius r fills most of the view
const FAR = 3.2;                                            // metres: a group or an exercise shows the whole body
function zoomTo(c, n, r) {
  const tanH = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * Math.min(1, camera.aspect);
  const d = THREE.MathUtils.clamp((2.0 * r) / tanH, 0.5, 2.8);
  tween = { t: 0, fromP: camera.position.clone(), fromT: controls.target.clone(), toP: c.clone().addScaledVector(n, d), toT: c.clone() };
}
// a tapped muscle: its side nearest the tap (or the camera), from the way its surface faces
const labelSide = L.map((l) => { const b = l.id.split('#')[0]; return b.endsWith('_l') ? 1 : b.endsWith('_r') ? -1 : 0; });
function zoomOn(labels, at) {
  const acc = { 1: [new THREE.Vector3(), 0], [-1]: [new THREE.Vector3(), 0], 0: [new THREE.Vector3(), 0] };
  for (let v = 0; v < nV; v += 2) {
    if (!labels.has(lab[v])) continue;
    const a = acc[labelSide[lab[v]]];
    a[0].x += pos[3 * v]; a[0].y += pos[3 * v + 1]; a[0].z += pos[3 * v + 2]; a[1]++;
  }
  const cen = (s) => (acc[s][1] ? acc[s][0].clone().multiplyScalar(1 / acc[s][1]) : null);
  const cl = cen(1), cr = cen(-1);
  let sides = new Set([1, -1, 0]);
  if (cl && cr && cl.distanceTo(cr) > 0.12) {
    const left = at ? at.x >= 0 : cl.distanceTo(camera.position) <= cr.distanceTo(camera.position);
    sides = new Set([left ? 1 : -1, 0]);
  }
  const c = new THREE.Vector3(), n = new THREE.Vector3(), pts = [];
  for (let v = 0; v < nV; v += 2) {
    if (!labels.has(lab[v]) || !sides.has(labelSide[lab[v]])) continue;
    c.x += pos[3 * v]; c.y += pos[3 * v + 1]; c.z += pos[3 * v + 2];
    n.x += nrm[3 * v]; n.y += nrm[3 * v + 1]; n.z += nrm[3 * v + 2];
    pts.push(v);
  }
  if (!pts.length) return false;
  c.multiplyScalar(1 / pts.length);
  // the radius that holds 95% of the points
  const ds = pts.map((v) => Math.hypot(pos[3 * v] - c.x, pos[3 * v + 1] - c.y, pos[3 * v + 2] - c.z)).sort((a, b) => a - b);
  const r = Math.max(ds[Math.floor(0.95 * (ds.length - 1))], 0.03);
  // the way the surface faces; a muscle that wraps round (the deltoid) or faces straight up looks from the side
  // of the body it lies on, a little from above
  const m = n.length() / pts.length;
  n.normalize();
  const radial = new THREE.Vector3(c.x, 0, c.z - 0.02);
  if (radial.length() < 0.05) radial.set(0, 0, 1);
  radial.normalize();
  if (m < 0.35 || Math.abs(n.y) > 0.8) n.copy(radial).setY(0.25);
  n.y = THREE.MathUtils.clamp(n.y, -0.3, 0.55);
  n.normalize();
  zoomTo(c, n, r);
  return true;
}

// turn the camera to the selection: aim at its centre from the side its surface faces (lats: the back)
const nrm = geom.attributes.normal.array;
let tween = null;
function faceSelection(labels, view) {
  if (view?.zoom && zoomOn(labels, view.at)) return;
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
  const dist = Math.max(camera.position.distanceTo(controls.target), FAR);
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
let mode = 'muscles', current = null, mapBy = params.get('by') === 'group' ? 'group' : 'muscle';
const groupsPresent = GROUPS.filter(([g]) => [...muscles.values()].some((m) => m.group === g));
const nDeep = [...muscles.values()].filter((m) => !m.labels.length).length;
$('count').textContent = nDeep ? `BODYX · ${muscles.size - nDeep} ON THE SURFACE · ${nDeep} DEEP` : `BODYX · ${muscles.size} MUSCLES ON THE SURFACE`;

function card(html) { $('card').innerHTML = html; $('card').style.display = html ? 'block' : 'none'; }
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const groupName = (g) => (GROUPS.find(([k]) => k === g) || [g, g])[1];

function muscleCard(m) {
  const depth = m.labels.length ? '' : ' · deep inside, shown see-through';
  card(`<h2>${esc(m.name)}</h2>${m.anatomical ? `<p class="anat">${esc(m.anatomical)}</p>` : ''}` +
       `${m.fn ? `<p class="does">${esc(m.fn)}</p>` : ''}${m.fibres ? `<p class="fib"><b>Fibres</b> ${esc(m.fibres)}</p>` : ''}` +
       `<p>${esc(groupName(m.group))}${depth}</p>${exercisesFor(m)}`);
}
function selectMuscle(m, at = null) {
  current = { kind: 'muscle', key: m.name };
  paint({ primary: m.labels }, { primary: m.deep || [] }, { zoom: true, at });
  muscleCard(m);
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
  el.style.display = mode === 'exercises' ? 'none' : 'flex';
  if (mode === 'map') {
    // the map's colouring: each muscle, or each training group
    for (const [by, name] of [['muscle', 'Each muscle'], ['group', 'Muscle groups']]) {
      const b = document.createElement('button');
      b.textContent = name;
      b.setAttribute('aria-pressed', String(mapBy === by));
      b.onclick = () => { if (mapBy !== by) { mapBy = by; clearSelection(); } };
      el.appendChild(b);
    }
    return;
  }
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
  if (mode !== 'exercises') {
    const items = [...muscles.values()].filter((m) => !q || m.name.toLowerCase().includes(q) || (m.anatomical || '').toLowerCase().includes(q) ||
      groupName(m.group).toLowerCase().includes(q))
      .sort((a, b) => groupName(a.group).localeCompare(groupName(b.group)) || a.name.localeCompare(b.name));
    for (const m of items) {
      const b = document.createElement('button');
      const sw = mode === 'map' && m.labels.length ? hexOf(m, mapBy) : null;
      b.innerHTML = `${sw ? `<i class="sw" style="background:${esc(sw)}"></i>` : ''}${esc(m.name)}<small>${esc(groupName(m.group))}${m.labels.length ? '' : ' · deep'}</small>`;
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
  const was = mode;
  mode = m;
  for (const k of ['muscles', 'exercises', 'map', 'explore']) $('m-' + k).setAttribute('aria-pressed', String(m === k));
  $('q').placeholder = m === 'exercises' ? 'Search exercises' : 'Search muscles';
  $('q').value = '';
  mapU.uMap.value = m === 'map' ? 1 : 0;
  mapU.uExplore.value = m === 'explore' ? 1 : 0;
  document.body.classList.toggle('explore', m === 'explore');
  $('legend').hidden = $('lens').hidden = m !== 'explore';
  if (was === 'explore' && m !== 'explore') leaveExplore();
  clearSelection();
  if (m === 'explore' && was !== 'explore') enterExplore();
  if (m === 'map') card('<h2>Muscle map</h2><p>Every muscle in its own colour, like an anatomy chart. Tap one to see what it does, or colour the body by muscle group.</p>');
}
$('m-muscles').onclick = () => setMode('muscles');
$('m-exercises').onclick = () => setMode('exercises');
$('m-map').onclick = () => setMode('map');
$('m-map').hidden = !hasMap;
$('m-explore').onclick = () => setMode('explore');
$('m-explore').hidden = !hasMap;
$('q').oninput = renderList;

// ---------------------------------------------------------------- explore
// muscles in the circle: each muscle side by side (the pieces of a segmented muscle light together)
const fgOf = new Int32Array(L.length).fill(-1), fgs = [];
{
  const at = new Map();
  for (const l of L) {
    const m = muscleOfLabel.get(l.i);
    if (!m || !muscleCol[l.i]) continue;
    const k = m.name + '|' + labelSide[l.i];
    if (!at.has(k)) { at.set(k, fgs.length); fgs.push({ m, side: labelSide[l.i], labels: [], col: labelChart[l.i].mapColor }); }
    fgOf[l.i] = at.get(k);
    fgs[at.get(k)].labels.push(l.i);
  }
}
const MAX_FOCUS = 8;
// the ID pass: the surface drawn from the camera with each label's number as its colour (number + 1, 0 is nothing)
const idScene = new THREE.Scene();
idScene.add(new THREE.Mesh(geom, new THREE.ShaderMaterial({
  vertexShader: 'attribute float lid;\nflat varying float vId;\nvoid main() { vId = lid; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
  fragmentShader: 'flat varying float vId;\nvoid main() { float k = floor(vId + 0.5) + 1.0; gl_FragColor = vec4(mod(k, 256.0), floor(k / 256.0), 0.0, 255.0) / 255.0; }',
})));
const idRT = new THREE.WebGLRenderTarget(64, 64, { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter });
let idBuf = new Uint8Array(0);
// about 40 000 pixels whatever the screen: enough to tell a thumb-sized muscle, cheap to read back
function sizeId() {
  const k = Math.sqrt(40000 / (innerWidth * innerHeight));
  idRT.setSize(Math.max(64, Math.round(innerWidth * k)), Math.max(64, Math.round(innerHeight * k)));
  idBuf = new Uint8Array(idRT.width * idRT.height * 4);
}
sizeId();
// the circle: about a fifth of the screen's height, narrower on a phone held upright
const lensR = () => Math.min(0.18 * innerHeight, 0.34 * innerWidth);
function sizeLens() {
  const R = lensR();
  $('ring').style.width = $('ring').style.height = `${2 * R}px`;
  $('lens').style.background = `radial-gradient(circle at 50% 50%, rgba(8,9,11,0) ${R + 2}px, rgba(8,9,11,0.42) ${R + 110}px)`;
}
// what is in the circle: a muscle comes in when it covers 4.5% of it, or when most of what shows of it is inside
// (a small muscle); it stays until it drops below about half of that, so muscles do not flicker at the edge
const inC = new Float32Array(fgs.length), tot = new Float32Array(fgs.length);
let focusSet = new Set(), focusScore = new Map();
const fTgt = new Float32Array(L.length), fCur = new Float32Array(L.length);
function focusPass() {
  renderer.setRenderTarget(idRT);
  renderer.render(idScene, camera);
  renderer.setRenderTarget(null);
  const W = idRT.width, H = idRT.height;
  renderer.readRenderTargetPixels(idRT, 0, 0, W, H, idBuf);
  inC.fill(0); tot.fill(0);
  const cx = W / 2, cy = H / 2, R = lensR() * H / innerHeight, R2 = R * R;
  for (let y = 0; y < H; y++) {
    const dy = y + 0.5 - cy;
    for (let x = 0, o = 4 * y * W; x < W; x++, o += 4) {
      const id = idBuf[o] + 256 * idBuf[o + 1] - 1;
      if (id < 0) continue;
      const g = fgOf[id];
      if (g < 0) continue;
      tot[g]++;
      const dx = x + 0.5 - cx;
      if (dx * dx + dy * dy <= R2) inC[g]++;
    }
  }
  const A = Math.PI * R2, cand = [];
  for (let g = 0; g < fgs.length; g++) {
    if (!inC[g]) continue;
    const s = inC[g] / A, share = inC[g] / tot[g];
    const ok = focusSet.has(g) ? s >= 0.025 || (s >= 0.006 && share >= 0.45) : s >= 0.045 || (s >= 0.01 && share >= 0.6);
    if (ok) cand.push([s, g]);
  }
  cand.sort((a, b) => b[0] - a[0]);
  const next = new Set(cand.slice(0, MAX_FOCUS).map(([, g]) => g));
  focusScore = new Map(cand.map(([sc, g]) => [g, sc]));
  if (next.size === focusSet.size && [...next].every((g) => focusSet.has(g))) return;
  focusSet = next;
  fTgt.fill(0);
  for (const g of focusSet) for (const i of fgs[g].labels) fTgt[i] = 1;
  renderLegend();
}
// colours in the circle: one a muscle (both sides alike, as on a chart), its map colour unless a muscle already in
// the circle has one like it (the map only keeps touching muscles apart; here an arm can sit in front of the
// trunk), else the chart colour furthest from those in use; a muscle keeps its colour while it stays in the circle
const PALETTE = ['#d8473d', '#f0913a', '#3b7dd8', '#55ad4b', '#8d5bc9', '#e9c440', '#22aea8', '#e0669f', '#a2c83a',
  '#5cc1ec', '#c06d3c', '#7769ef'].map((h) => [1, 3, 5].map((k) => parseInt(h.slice(k, k + 2), 16)));
const rgbOf = (h) => [1, 3, 5].map((k) => parseInt(h.slice(k, k + 2), 16));
const cdist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
let exCol = new Map();
function colourFocus(items) {
  const next = new Map(), used = [];
  for (const e of items) if (exCol.has(e.m.name)) { next.set(e.m.name, exCol.get(e.m.name)); used.push(exCol.get(e.m.name)); }
  for (const e of items) {
    if (next.has(e.m.name)) continue;
    let c = rgbOf(e.pref);
    if (used.some((u) => cdist(u, c) < 95)) {
      c = PALETTE.map((p) => [Math.min(...used.map((u) => cdist(u, p))), p]).sort((a, b) => b[0] - a[0])[0][1];
    }
    next.set(e.m.name, c); used.push(c);
  }
  exCol = next;
  for (const g of focusSet) {
    const c = exCol.get(fgs[g].m.name);
    for (const i of fgs[g].labels) { focusData[4 * i + 1] = c[0]; focusData[4 * i + 2] = c[1]; focusData[4 * i + 3] = c[2]; }
  }
  focusTex.needsUpdate = true;
}
// a muscle fades in or out over about a quarter of a second
function stepFocus(dt) {
  const k = dt / 0.25;
  let ch = false;
  for (let i = 0; i < fCur.length; i++) {
    const t = fTgt[i], c = fCur[i];
    if (c === t) continue;
    fCur[i] = t > c ? Math.min(t, c + k) : Math.max(t, c - k);
    focusData[4 * i] = Math.round(255 * fCur[i]);
    ch = true;
  }
  if (ch) focusTex.needsUpdate = true;
}
// the legend: the muscles in the circle, the biggest first, both sides of a muscle together
function renderLegend() {
  const by = new Map();
  for (const g of focusSet) {
    const f = fgs[g], sc = focusScore.get(g) || 0, e = by.get(f.m.name) || { m: f.m, pref: f.col, top: -1, s: 0 };
    if (sc > e.top) { e.top = sc; e.pref = f.col; }
    e.s += sc;
    by.set(f.m.name, e);
  }
  const items = [...by.values()].sort((a, b) => b.s - a.s);
  colourFocus(items);
  const sw = (m) => `rgb(${exCol.get(m.name).join(',')})`;
  $('lg').innerHTML = items.length ? items.map((e) =>
    `<li><button data-m="${esc(e.m.name)}"><i class="sw" style="background:${sw(e.m)}"></i><b>${esc(e.m.name)}</b>` +
    `<small>${esc(e.m.fn || groupName(e.m.group))}</small></button></li>`).join('')
    : '<li class="none">No muscle in the circle. Move along the body.</li>';
}
$('lg').addEventListener('click', (e) => {
  const b = e.target.closest('button[data-m]');
  const m = b && muscles.get(b.dataset.m);
  if (m) muscleCard(m);
});

// the explore camera: it turns round a vertical line (the body's middle, or a limb you tapped) at a height, from
// a distance; dragging sideways turns it all the way round, dragging up and down moves it along the body
geom.computeBoundingBox();
const bb = geom.boundingBox, Y0 = bb.min.y, HT = bb.max.y - bb.min.y;
const axis = (() => {
  let sz = 0, k = 0;
  for (let v = 0; v < nV; v += 5) {
    const y = pos[3 * v + 1];
    if (y > Y0 + 0.6 * HT && y < Y0 + 0.75 * HT && Math.abs(pos[3 * v]) < 0.12) { sz += pos[3 * v + 2]; k++; }
  }
  return new THREE.Vector2(0.5 * (bb.min.x + bb.max.x), k ? sz / k : 0);
})();
const EX = { yMin: Y0 + 0.05 * HT, yMax: Y0 + 0.87 * HT, dMin: 0.55, dMax: 2.2 };
// below the hips the camera turns round one leg (the one on its side), not the gap between the legs: each leg's
// middle every 2 cm of height, from its muscles; the hips are the top of the inner-thigh muscles
const LEG_GROUPS = new Set(['quads', 'hamstrings', 'adductors', 'calves', 'shins', 'feet']);
const LEG_STEP = 0.02, nLeg = Math.ceil(HT / LEG_STEP) + 1;
const legMid = { 1: new Float32Array(2 * nLeg).fill(NaN), [-1]: new Float32Array(2 * nLeg).fill(NaN) };
let hipY = Y0 + 0.47 * HT;
{
  const acc = { 1: new Float64Array(3 * nLeg), [-1]: new Float64Array(3 * nLeg) }, addY = [];
  for (let v = 0; v < nV; v += 2) {
    const g = L[lab[v]].s?.group;
    if (!LEG_GROUPS.has(g)) continue;
    const x = pos[3 * v], y = pos[3 * v + 1], s = x >= axis.x ? 1 : -1, b = Math.round((y - Y0) / LEG_STEP), a = acc[s];
    a[3 * b] += x; a[3 * b + 1] += pos[3 * v + 2]; a[3 * b + 2]++;
    if (g === 'adductors') addY.push(y);
  }
  if (addY.length) { addY.sort((p, q) => p - q); hipY = addY[Math.floor(0.98 * (addY.length - 1))]; }
  for (const s of [1, -1]) {
    const a = acc[s], m = legMid[s];
    for (let b = 0; b < nLeg; b++) if (a[3 * b + 2] >= 8) { m[2 * b] = a[3 * b] / a[3 * b + 2]; m[2 * b + 1] = a[3 * b + 1] / a[3 * b + 2]; }
    // fill the gaps (the knee) from the nearest heights on each side
    for (let b = 0; b < nLeg; b++) {
      if (!Number.isNaN(m[2 * b])) continue;
      let lo = b - 1, hi = b + 1;
      while (lo >= 0 && Number.isNaN(m[2 * lo])) lo--;
      while (hi < nLeg && Number.isNaN(m[2 * hi])) hi++;
      const ok = (k) => k >= 0 && k < nLeg;
      if (!ok(lo) && !ok(hi)) continue;
      const t = ok(lo) && ok(hi) ? (b - lo) / (hi - lo) : 0, a0 = ok(lo) ? lo : hi, a1 = ok(hi) ? hi : lo;
      m[2 * b] = m[2 * a0] + (m[2 * a1] - m[2 * a0]) * t; m[2 * b + 1] = m[2 * a0 + 1] + (m[2 * a1 + 1] - m[2 * a0 + 1]) * t;
    }
  }
}
const legAt = (s, y) => {
  const m = legMid[s], b = THREE.MathUtils.clamp(Math.round((y - Y0) / LEG_STEP), 0, nLeg - 1);
  return Number.isNaN(m[2 * b]) ? null : [m[2 * b], m[2 * b + 1]];
};
// tgt.x, z: the line the camera turns round when it is above the hips (auto) or wherever it is (a tapped limb)
const ex = { cur: { az: 0, y: 1.3, d: 1.2, x: 0, z: 0 }, tgt: { az: 0, y: 1.3, d: 1.2, x: 0, z: 0 }, auto: true, leg: 1 };
const exLook = new THREE.Vector3(), exPrev = new THREE.Vector3();
let exDirty = true, exClock = 0;
// near enough that the circle holds about 20 cm of the body
const exDefaultD = () => 0.1 / ((lensR() / (innerHeight / 2)) * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2))) + 0.13;
const clampEx = () => {
  const t = ex.tgt;
  t.y = THREE.MathUtils.clamp(t.y, EX.yMin, EX.yMax);
  t.d = THREE.MathUtils.clamp(t.d, EX.dMin, EX.dMax);
  const ox = t.x - axis.x, oz = t.z - axis.y, r = Math.hypot(ox, oz);
  if (r > 0.45) { t.x = axis.x + (ox * 0.45) / r; t.z = axis.y + (oz * 0.45) / r; }
};
function placeExplore() {
  const { az, y, d, x, z } = ex.cur;
  // over the shoulders the camera rises and looks down a little, onto the traps
  const up = THREE.MathUtils.smoothstep(y, Y0 + 0.76 * HT, Y0 + 0.86 * HT);
  exLook.set(x, y, z);
  camera.position.set(x + Math.sin(az) * d, y + d * (0.05 + 0.35 * up), z + Math.cos(az) * d);
  camera.lookAt(exLook);
  controls.target.copy(exLook);
}
function stepExplore(dt) {
  const k = 1 - Math.exp(-dt * 9);
  for (const p of ['az', 'y', 'd']) ex.cur[p] += (ex.tgt[p] - ex.cur[p]) * k;
  // below the hips (auto): the leg on the camera's side, kept until the camera is well round on the other side
  let gx = ex.tgt.x, gz = ex.tgt.z;
  if (ex.auto) {
    const sa = Math.sin(ex.cur.az);
    if (Math.abs(sa) > 0.25) ex.leg = sa > 0 ? 1 : -1;
    const w = 1 - THREE.MathUtils.smoothstep(ex.cur.y, hipY - 0.12, hipY - 0.02), lg = w > 0 && legAt(ex.leg, ex.cur.y);
    if (lg) { gx += (lg[0] - gx) * w; gz += (lg[1] - gz) * w; }
  }
  ex.cur.x += (gx - ex.cur.x) * k; ex.cur.z += (gz - ex.cur.z) * k;
  placeExplore();
  if (camera.position.distanceToSquared(exPrev) > 1e-10) exDirty = true;
  exPrev.copy(camera.position);
}
function enterExplore() {
  tween = null;
  controls.enabled = false;
  const off = camera.position.clone().sub(controls.target);
  const az = Math.atan2(off.x, off.z);
  Object.assign(ex.cur, { az, y: controls.target.y, d: Math.hypot(off.x, off.z), x: controls.target.x, z: controls.target.z });
  Object.assign(ex.tgt, { az, y: Y0 + 0.74 * HT, d: exDefaultD(), x: axis.x, z: axis.y });
  ex.auto = true;
  focusSet = new Set(); exCol = new Map(); fTgt.fill(0); fCur.fill(0); focusData.fill(0); focusTex.needsUpdate = true;
  exDirty = true;
  sizeLens();
  renderLegend();
}
// leaving: the camera glides back out to the whole body, from the side it is on
function leaveExplore() {
  controls.enabled = true;
  controls.target.copy(exLook);
  const toT = new THREE.Vector3(0, 0.95, 0), dir = camera.position.clone().sub(exLook).setY(0);
  if (dir.lengthSq() < 1e-6) dir.set(0, 0, 1);
  const toP = toT.clone().addScaledVector(dir.normalize(), 3.6).setY(1.25);
  tween = { t: 0, fromP: camera.position.clone(), fromT: exLook.clone(), toP, toT };
}
// a tapped point comes to the middle of the circle, seen square on: an arm or a leg becomes the line the camera
// turns round; on the trunk the line stays inside the body, behind the point
const LIMB = new Set(['biceps', 'triceps', 'forearms', 'hands', 'quads', 'hamstrings', 'adductors', 'calves', 'shins', 'feet']);
const wrapPi = (a) => Math.atan2(Math.sin(a), Math.cos(a));
function centreOn(p, n, label) {
  const g = L[label]?.s?.group, nh = Math.hypot(n.x, n.z);
  let px = axis.x, pz = axis.y;
  if (LIMB.has(g)) {
    const r = ['quads', 'hamstrings', 'adductors'].includes(g) ? 0.13 : 0.09, side = Math.sign(p.x - axis.x);
    let sx = 0, sz = 0, k = 0;
    for (let v = 0; v < nV; v++) {
      if (Math.abs(pos[3 * v + 1] - p.y) > 0.012 || Math.sign(pos[3 * v] - axis.x) !== side) continue;
      const dx = pos[3 * v] - p.x, dz = pos[3 * v + 2] - p.z;
      if (dx * dx + dz * dz > r * r) continue;
      sx += pos[3 * v]; sz += pos[3 * v + 2]; k++;
    }
    if (k) { px = sx / k; pz = sz / k; } else { px = p.x; pz = p.z; }
  } else if (nh > 0.2) {
    const ux = n.x / nh, uz = n.z / nh;
    const t = THREE.MathUtils.clamp((p.x - axis.x) * ux + (p.z - axis.y) * uz, 0.03, 0.22);
    px = p.x - ux * t; pz = p.z - uz * t;
  }
  if (nh > 0.35) ex.tgt.az = ex.cur.az + wrapPi(Math.atan2(n.x, n.z) - ex.cur.az);
  Object.assign(ex.tgt, { x: px, z: pz, y: p.y });
  ex.auto = !LIMB.has(g);
  if (ex.auto && p.y < hipY) ex.leg = p.x >= axis.x ? 1 : -1;
  clampEx();
}
$('recentre').onclick = () => { Object.assign(ex.tgt, { x: axis.x, z: axis.y, d: exDefaultD() }); ex.auto = true; };
// gestures: one finger (or the mouse) turns round and moves along the body, with the body under the finger;
// two fingers pinch to come closer and slide to shift the view; the right mouse button or shift shifts it too
const exPtr = new Map(), narrow = matchMedia('(max-width: 720px)');
const exMpp = () => (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * ex.cur.d) / innerHeight;
function exShift(dx, dy) {
  const m = exMpp(), az = ex.tgt.az;
  ex.tgt.x -= Math.cos(az) * dx * m; ex.tgt.z += Math.sin(az) * dx * m;
  ex.tgt.y += dy * m;
  clampEx();
}
renderer.domElement.addEventListener('pointerdown', (e) => {
  if (mode !== 'explore') return;
  renderer.domElement.setPointerCapture(e.pointerId);
  exPtr.set(e.pointerId, [e.clientX, e.clientY]);
});
renderer.domElement.addEventListener('pointermove', (e) => {
  if (mode !== 'explore' || !exPtr.has(e.pointerId)) return;
  const [ox, oy] = exPtr.get(e.pointerId);
  // on a phone the card covers the legend: walking on closes it
  if (narrow.matches && $('card').style.display === 'block' && down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 6) card('');
  if (exPtr.size === 1) {
    const dx = e.clientX - ox, dy = e.clientY - oy;
    if (e.shiftKey || e.buttons & 2) exShift(dx, dy);
    else {
      ex.tgt.az -= (dx * 2 * Math.PI * 0.8) / innerHeight;
      ex.tgt.y += dy * exMpp();
      clampEx();
    }
  } else if (exPtr.size === 2) {
    const [a, b] = [...exPtr.entries()];
    const other = a[0] === e.pointerId ? b[1] : a[1];
    const d0 = Math.hypot(ox - other[0], oy - other[1]), d1 = Math.hypot(e.clientX - other[0], e.clientY - other[1]);
    if (d0 > 10 && d1 > 10) { ex.tgt.d *= d0 / d1; clampEx(); }
    exShift((e.clientX - ox) / 2, (e.clientY - oy) / 2);
  }
  exPtr.set(e.pointerId, [e.clientX, e.clientY]);
});
for (const t of ['pointerup', 'pointercancel']) renderer.domElement.addEventListener(t, (e) => exPtr.delete(e.pointerId));
renderer.domElement.addEventListener('contextmenu', (e) => { if (mode === 'explore') e.preventDefault(); });
renderer.domElement.addEventListener('wheel', (e) => {
  if (mode !== 'explore') return;
  e.preventDefault();
  ex.tgt.d *= Math.exp(e.deltaY * 0.0012);
  clampEx();
}, { passive: false });
addEventListener('keydown', (e) => {
  if (mode !== 'explore' || e.target.closest?.('input')) return;
  const step = { ArrowLeft: ['az', 0.26], ArrowRight: ['az', -0.26], ArrowUp: ['y', 0.05], ArrowDown: ['y', -0.05], '+': ['d', -0.12], '=': ['d', -0.12], '-': ['d', 0.12] }[e.key];
  if (!step) return;
  e.preventDefault();
  ex.tgt[step[0]] += step[1];
  clampEx();
});

// tap a muscle: the label of the nearest corner of the hit triangle (a drag rotates instead)
const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
let down = null;
renderer.domElement.addEventListener('pointerdown', (e) => { down = [e.clientX, e.clientY]; });
renderer.domElement.addEventListener('pointerup', (e) => {
  if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 6) return;
  ndc.set((e.clientX / innerWidth) * 2 - 1, -(e.clientY / innerHeight) * 2 + 1);
  ray.setFromCamera(ndc, camera);
  if (mode === 'explore') {
    // explore: bring the tapped point to the middle of the circle and show its muscle's card
    const h = ray.intersectObject(mesh, false)[0];
    if (!h) return;
    const near = [h.face.a, h.face.b, h.face.c].map((v) => [v, Math.hypot(pos[3 * v] - h.point.x, pos[3 * v + 1] - h.point.y, pos[3 * v + 2] - h.point.z)]).sort((a, b) => a[1] - b[1])[0][0];
    centreOn(h.point, h.face.normal, lab[near]);
    const em = muscleOfLabel.get(lab[near]);
    if (em) muscleCard(em);
    return;
  }
  const lit = [...deep.values()].filter((m3) => m3.visible);
  const dh = mat.transparent && lit.length ? ray.intersectObjects(lit, false)[0] : null;
  if (dh) { const dm = muscleOfDeep.get(dh.object.userData.id); if (dm) { if (mode === 'exercises') setMode('muscles'); selectMuscle(dm, dh.point); } return; }
  const hit = ray.intersectObject(mesh, false)[0];
  if (!hit) return;
  const f = hit.face, p = hit.point;
  const best = [f.a, f.b, f.c].map((v) => [v, Math.hypot(pos[3 * v] - p.x, pos[3 * v + 1] - p.y, pos[3 * v + 2] - p.z)]).sort((a, b) => a[1] - b[1])[0][0];
  const m = muscleOfLabel.get(lab[best]);
  if (!m) return;
  if (mode === 'exercises') setMode('muscles');
  // the map by group: a tap picks the muscle's whole group
  if (mode === 'map' && mapBy === 'group') selectGroup(m.group); else selectMuscle(m, p);
});

const pxScale = () => { mapU.uPx.value = 2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) / innerHeight; };
pxScale();
addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
  pxScale();
  sizeId(); sizeLens();
  exDirty = true;
});

renderChips(); renderList();
const start = params.get('group') || params.get('exercise') || params.get('muscle');
if (params.get('muscle')) { const m = [...muscles.values()].find((x) => x.base === params.get('muscle') || x.name === params.get('muscle')); if (m) selectMuscle(m); }
else if (params.get('group')) selectGroup(params.get('group'));
else if (params.get('exercise') && content) { const ex = content.exercises.find((e) => e.id === params.get('exercise')); if (ex) { setMode('exercises'); selectExercise(ex); } }
if (params.get('view') === 'map' && hasMap && !start) setMode('map');
else if (params.get('view') === 'explore' && hasMap && !start) setMode('explore');
else if (!start) card('<h2>Tap a muscle</h2><p>Or pick a group or an exercise: the worked muscles glow.</p>');
$('status').remove();
const clock = new THREE.Clock();
renderer.domElement.addEventListener('pointerdown', () => { tween = null; });
renderer.setAnimationLoop(() => {
  const dt = Math.min(clock.getDelta(), 0.1);
  if (mode === 'explore') { stepExplore(dt); stepFocus(dt); } else { stepTween(dt); controls.update(); }
  keyTarget.position.copy(controls.target);
  renderer.render(scene, camera);
  // explore: look again at what is in the circle, about ten times a second while the camera moves
  exClock += dt;
  if (mode === 'explore' && exDirty && exClock > 0.09) { exClock = 0; exDirty = false; focusPass(); }
});
window.__clay = { ready: true,
  // for checks: open the explore view at a place ({ az, y, d, x, z }) without the glide, and read what is lit
  explore(o = {}) {
    if (mode !== 'explore') setMode('explore');
    Object.assign(ex.tgt, o); clampEx(); Object.assign(ex.cur, ex.tgt);
    for (let i = 0; i < 40; i++) stepExplore(0.1);
    exDirty = true;
  },
  inFocus: () => [...focusSet].map((g) => `${fgs[g].m.name}${fgs[g].side > 0 ? ' (left)' : fgs[g].side < 0 ? ' (right)' : ''}`),
  body: { y0: Y0, height: HT, axis: [axis.x, axis.y], hip: hipY } };
