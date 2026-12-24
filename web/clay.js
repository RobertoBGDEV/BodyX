// BodyX body atlas, on the clay bodies: a matte black body that gives off its own light (the "Pearl" look, docs/looks.md).
// Tap a muscle, pick a group or pick an exercise: the muscles light up along their own fibres (white the main ones,
// periwinkle the ones that help, a dim blue the ones that steady) and a page says what they do, which exercises train
// them, how you move and how hard each muscle works through the rep. The outline of the body breathes on an eight second
// beat, and everything that moves (the joints' figures, the rep's dot, the muscles' effort) moves on that beat (rep.js).
//
// Several bodies carry the same muscle labels: the anatomical build (Assets/Clay, grown from the atlas by
// tools/muscle) and the studio-sculpted bodies, external models labelled by tools/muscle/ai_surface.py and
// studio_muscles.py: a muscular man (Assets/ClayStudio), a fit man (Assets/ClayFit) and a fit woman
// (Assets/ClayFitWoman). The muscular body is used by default; the picker lists every body installed.
//
// Deep muscles (deep.bxm next to the surface, tools/muscle/studio_muscles.py --deep) never reach the skin:
// selecting one, or an exercise that works one, turns the body to glass (an x-ray) and lights the muscle inside it.
//
// Map: every muscle in its own colour, like a colour-coded anatomy chart (or every training group in its own colour).
// The colours come from the app pack (catalog_clay.json mapColor and groupColor, tools/muscle/clay_pack.py: muscles that
// touch never share one). The studio body's borders are cut into the mesh (tools/muscle/cut_borders.py), so colours
// change on a smooth line, not across a triangle, and its texture coordinate u holds each point's distance to that line.
//
// Fibres: thin lines along each muscle's own fibre directions (fibres.bin next to the surface, tools/muscle/fibres.py
// from the research in tools/muscle/data/fibres.json: fan muscles converge, feather-shaped muscles slant onto their
// tendons), faint on the whole body and bright, with a slow run of light, on the muscles that are lit. A tapped muscle
// comes closer (the camera zooms onto it).
//
// Explore: the camera comes close and walks round the body (drag sideways for all the way round, up and down to move
// along it, pinch or scroll to come closer). A fixed circle sits in the middle of the view: the muscles inside it
// light up in their chart colours, and the rest of the body stays dark. As the camera moves, muscles come into the
// circle and light up, and the ones that leave it fade back; a legend lists the muscles in the circle. What is in the
// circle comes from a small picture of label numbers drawn from the same camera (an ID pass), so only the muscles you
// can see count. Tapping a muscle brings it to the middle of the circle and shows its page.
//
// Exercises: the body performs them (motion.js, Assets/<body>/motion_*.bin and skin.bin, written by tools/motion), with
// simple equipment (Assets/Motion/props.bxm) that gives off the same light as the outline. The movements come after the
// body is on the screen: until then, and on a body without them, an exercise lights the standing body.
//
// Query parameters: body (studio | fit | woman | anatomical), assets (folder with surface.bxm, surface_labels.json/.bin;
// overrides body), catalog, content, muscle (a name or a catalog base), group or exercise to open on load, tab (muscles |
// movement | studies, with exercise), view (map | explore), by=group (the map by training group).
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { parseBXM } from './bxm.js';
import { ROW, fasten, loosen, matrices, mix, parseMotion, poseAt, progress, skinned, standing } from './motion.js';
import { BEAT, along, dialSvg, effortAt, heldAt, movement, phaseAt, timeAt, travel, turnOf } from './rep.js';

const params = new URLSearchParams(location.search);
const ROOT = window.BODYX_ROOT || '../';                    // where Assets/ and Content/ are
// the sculpted bodies (each a full pack from tools/muscle, labelled the same way); the picker lists those installed
const BODIES = { studio: ROOT + 'Assets/ClayStudio/', fit: ROOT + 'Assets/ClayFit/', woman: ROOT + 'Assets/ClayFitWoman/',
  anatomical: ROOT + 'Assets/Clay/' };
const here = { anatomical: true };
if (window.BODYX_BODIES) { delete here.anatomical; for (const k of window.BODYX_BODIES) here[k] = true; }
else if (!params.get('assets')) {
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
  const sel = document.getElementById('body');
  document.getElementById('bodies').hidden = false;
  for (const o of [...sel.options]) if (!here[o.value]) o.remove();
  sel.value = BODY;
  sel.onchange = () => { const q = new URLSearchParams(location.search); q.set('body', sel.value); location.search = q.toString(); };
}
const CATALOG = params.get('catalog') || ROOT + 'Assets/Anatomy/catalog.json';
const CONTENT = params.get('content') || ROOT + 'Content/content.json';
const ROLES = ['primary', 'secondary', 'stabilizer'];        // strongest first
const ROLE_COLOR = { primary: new THREE.Color(0xeef2fa), secondary: new THREE.Color(0x86a8ff), stabilizer: new THREE.Color(0x66779f) };
const ROLE_WORD = { primary: 'Main', secondary: 'Helps', stabilizer: 'Steadies' };
const SKIN = [0.012, 0.013, 0.016];                          // the matte black body
const GLOW_OUT = 0.008, RAMP_IN = 0.005;                    // metres: falloff outside a region, ramp inside it (uncut bodies)
const BD_CAP = 0.03;                                         // metres: border distances are only needed near borders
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
const phone = matchMedia('(max-width: 760px)'), still = matchMedia('(prefers-reduced-motion: reduce)');

// ---------------------------------------------------------------- renderer, light
const renderer = new THREE.WebGLRenderer({ antialias: false });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setSize(innerWidth, innerHeight);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.outputColorSpace = THREE.SRGBColorSpace;
document.body.prepend(renderer.domElement);

const scene = new THREE.Scene();
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.06;
scene.add(new THREE.HemisphereLight(0xffffff, 0x000000, 0.05));
const camera = new THREE.PerspectiveCamera(28, innerWidth / innerHeight, 0.05, 50);
scene.add(camera);
// barely lit from outside (the light is the body's own): a soft key high left and a cool rim behind right
for (const [c, k, p] of [[0xdfe6ff, 0.45, [-2.0, 2.6, 1.6]], [0xcfd8ff, 1.3, [2.2, 1.4, -3.5]], [0xffffff, 0.05, [2.5, 0, 1.5]]]) {
  const l = new THREE.DirectionalLight(c, k);
  l.position.set(...p); camera.add(l); camera.add(l.target);
}
// a faint light in the air behind the body, dithered so that it does not show bands
function backdrop() {
  const c = document.createElement('canvas'); c.width = 512; c.height = Math.max(64, Math.round((512 * innerHeight) / innerWidth));
  const g = c.getContext('2d'), r = Math.hypot(c.width, c.height) * 0.62;
  const gr = g.createRadialGradient(c.width / 2, c.height * 0.36, 0, c.width / 2, c.height * 0.36, r);
  gr.addColorStop(0, '#151922'); gr.addColorStop(1, '#040506');
  g.fillStyle = gr; g.fillRect(0, 0, c.width, c.height);
  const im = g.getImageData(0, 0, c.width, c.height);
  for (let i = 0; i < im.data.length; i += 4) { const n = Math.random() * 2 - 1; for (let k = 0; k < 3; k++) im.data[i + k] += n; }
  g.putImageData(im, 0, 0);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  return t;
}
scene.background = backdrop();
const composer = new EffectComposer(renderer);
composer.renderTarget1.samples = composer.renderTarget2.samples = 4;
composer.addPass(new RenderPass(scene, camera));
const bloom = new UnrealBloomPass(new THREE.Vector2(innerWidth, innerHeight), 0.6, 0.45, 0.6);
// the glow is as wide (and as smooth) on a plain screen as on a sharp one: always worked out at two dots a page pixel
bloom.setSize = (w, h) => { const k = 2 / renderer.getPixelRatio(); UnrealBloomPass.prototype.setSize.call(bloom, w * k, h * k); };
composer.addPass(bloom);
composer.addPass(new OutputPass());

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.minDistance = 0.3; controls.maxDistance = 12;

// ---------------------------------------------------------------- data
// the big files say how far they are
const sizes = new Map();
const load = async (url) => {
  const r = await fetch(url);
  if (!r.ok) return null;
  const all = +r.headers.get('content-length') || 0;
  if (!r.body) return r.arrayBuffer();
  const parts = [], rd = r.body.getReader();
  let n = 0;
  for (;;) {
    const { done, value } = await rd.read();
    if (done) break;
    parts.push(value); n += value.length;
    sizes.set(url, [n, all && Math.max(all, n)]);
    const [a, b] = [...sizes.values()].reduce((s, x) => [s[0] + x[0], s[1] + x[1]], [0, 0]);
    // some hosts do not say how big a file is: then how much has come
    const far = [...sizes.values()].every((x) => x[1]) ? `${Math.min(99, Math.round((100 * a) / b))}%` : `${Math.round(a / 1e6)} MB so far`;
    $('status').querySelector('span').textContent = `Loading the body, ${far}`;
  }
  const out = new Uint8Array(n);
  let o = 0;
  for (const p of parts) { out.set(p, o); o += p.length; }
  return out.buffer;
};
const [sbuf, lj, lbuf, catalog, content, dbuf, clayCat, fbuf] = await Promise.all([
  load(ASSETS + 'surface.bxm'),
  fetch(ASSETS + 'surface_labels.json').then((r) => r.json()),
  fetch(ASSETS + 'surface_labels.bin').then((r) => r.arrayBuffer()),
  fetch(CATALOG).then((r) => r.json()),
  fetch(CONTENT).then((r) => r.json()).catch(() => null),
  load(ASSETS + 'deep.bxm').catch(() => null),
  // the app pack's catalog (clay_pack.py): curated muscle actions (tools/muscle/data) replace the atlas's categories
  fetch(ASSETS + CLAY_CATALOG).then((r) => (r.ok ? r.json() : null)).catch(() => null),
  // fibre texture coordinates per point (tools/muscle/fibres.py): two float16, across and along the fibres
  load(ASSETS + 'fibres.bin').catch(() => null),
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
// ---------------------------------------------------------------- light and shader
// the beat every light and graphic shares (rep.js): seconds into it, and how far out it is (0 .. 1)
const beat = { t: 0, hold: null };
const U = { uTime: { value: 0 }, uFade: { value: 1 }, uMap: { value: 0 }, uExplore: { value: 0 }, uBody: { value: 0.06 },
  uRimK: { value: 0.5 }, uRimP: { value: 2 }, uGain: { value: 2.2 }, uRim: { value: new THREE.Color(0xeef2fa) },
  uRimL: { value: new THREE.Vector3(-1, 0.35, -0.5).normalize() }, uRimR: { value: new THREE.Vector3(1, 0.35, -0.5).normalize() },
  uFocus: { value: null }, uEff: { value: null }, uBones: { value: null }, uPosed: { value: 0 } };
// the skin follows the bones (up to four a point; uBones: three texels a bone, the rows of its matrix)
const BEND = `attribute vec4 bi; attribute vec4 bw; uniform sampler2D uBones; uniform float uPosed;
mat3x4 bent() { if (uPosed < 0.5) return mat3x4(vec4(1, 0, 0, 0), vec4(0, 1, 0, 0), vec4(0, 0, 1, 0));
  mat3x4 m = mat3x4(0.0);
  for (int j = 0; j < 4; j++) { int b = int(bi[j] + 0.5);
    if (bw[j] > 0.0) m += bw[j] * mat3x4(texelFetch(uBones, ivec2(0, b), 0), texelFetch(uBones, ivec2(1, b), 0), texelFetch(uBones, ivec2(2, b), 0)); }
  return m; }
`;
const bend = (vertexShader) => BEND + vertexShader
  .replace('#include <beginnormal_vertex>', '#include <beginnormal_vertex>\n mat3x4 bone = bent(); objectNormal = vec4(objectNormal, 0.0) * bone;')
  .replace('#include <begin_vertex>', '#include <begin_vertex>\n transformed = vec4(transformed, 1.0) * bone;');
// fibre lines, about 8 to the texture's 2.2 cm, antialiased; where they are too thin to draw, their average light
const LINES = `
float lineAA(float x, float w) { float d = abs(fract(x - 0.5) - 0.5); float f = fwidth(x);
  return mix(1.0 - smoothstep(w * 0.5 - f * 0.5, w * 0.5 + f * 0.75, d), 0.9 * w, smoothstep(0.25, 0.6, f)); }
`;
const RIM = `
  { vec3 nR = normalize(normal); float frR = pow(1.0 - clamp(dot(nR, normalize(vViewPosition)), 0.0, 1.0), uRimP);
    totalEmissiveRadiance += uRim * uRimK * frR * (smoothstep(-0.15, 0.75, dot(nR, uRimL)) + smoothstep(-0.15, 0.75, dot(nR, uRimR)));
    totalEmissiveRadiance = min(totalEmissiveRadiance, vec3(1.7)); }              // brighter than this, edges turn jagged
`;

// deep muscles: their own meshes inside the body, drawn only in the x-ray, with the atlas's fibre coordinates
const deep = new Map();                                   // id -> THREE.Mesh
let deepPoints = 0;                                       // skin.bin: the deep meshes' points follow the surface's
if (dbuf) {
  for (const dm of parseBXM(dbuf).meshes) {
    const s = byId[dm.id], first = geom.attributes.position.count + deepPoints;
    deepPoints += dm.geometry.attributes.position.count;
    if (!s) continue;
    const u = { uCol: { value: new THREE.Color() }, uEffD: { value: 1 } };
    const m = new THREE.MeshPhysicalMaterial({ color: new THREE.Color(...SKIN), roughness: 0.7, specularIntensity: 0.35 });
    m.onBeforeCompile = (sh) => {
      Object.assign(sh.uniforms, U, u);
      sh.vertexShader = 'varying vec2 vFb;\n' + bend(sh.vertexShader).replace('#include <begin_vertex>', '#include <begin_vertex>\n vFb = uv;');
      sh.fragmentShader = 'varying vec2 vFb;\nuniform vec3 uCol; uniform float uEffD, uTime, uFade, uGain;\n' + LINES +
        sh.fragmentShader.replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
  float fr = pow(1.0 - clamp(dot(normalize(normal), normalize(vViewPosition)), 0.0, 1.0), 2.0);
  float flow = 0.8 + 0.2 * sin(vFb.y * 3.5 - uTime * 2.356);
  totalEmissiveRadiance += uCol * uFade * uEffD * (lineAA(vFb.x * 8.0, 0.22) * uGain * flow + 0.1 + fr * 0.9);`);
    };
    const m3 = new THREE.Mesh(dm.geometry, m);
    m3.visible = false;
    m3.renderOrder = 1;
    m3.userData = { id: dm.id, u, first };
    m3.frustumCulled = false;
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
// each label's map colours (null: bare skin)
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
const muscleOfBase = new Map();
for (const m of muscles.values()) for (const b of [m.base, ...m.labels.map((i) => L[i].s.base), ...(m.deep || []).map((id) => byId[id].base)]) if (!muscleOfBase.has(b)) muscleOfBase.set(b, m);
const plainBase = (b) => b.replace(/^\(|\)$/g, '');
const targetsById = content ? Object.fromEntries(content.targets.map((t) => [t.id, t])) : {};
const studiesById = content ? Object.fromEntries(content.studies.map((s) => [s.id, s])) : {};

// ---------------------------------------------------------------- the surface
// lit: each point's light (linear colour, strength 0 .. 1)
const lit = new Float32Array(nV * 4);
geom.setAttribute('lit', new THREE.BufferAttribute(lit, 4));
const bdist = new Float32Array(nV).fill(BD_CAP);            // distance to the nearest muscle border (filled below)
geom.setAttribute('bd', new THREE.BufferAttribute(bdist, 1));
// fibres: each point's texture coordinates across and along its muscle's fibres (fibres.bin; none off the muscles)
const fibUV = new Float32Array(nV * 2), fibW = new Float32Array(nV), mus = new Float32Array(nV);
const isMus = L.map((l) => !!l.s && l.s.tissue === 'muscle');
if (fbuf && fbuf.byteLength === nV * 4) {
  const h = new Uint16Array(fbuf), half = THREE.DataUtils.fromHalfFloat;
  for (let v = 0; v < nV; v++) {
    const a = half(h[2 * v]), b = half(h[2 * v + 1]);
    if (isMus[lab[v]] && Number.isFinite(a) && Number.isFinite(b)) { fibUV[2 * v] = a; fibUV[2 * v + 1] = b; fibW[v] = 1; }
  }
}
for (let v = 0; v < nV; v++) mus[v] = isMus[lab[v]] ? 1 : 0;
geom.setAttribute('fib', new THREE.BufferAttribute(fibUV, 2));
geom.setAttribute('fw', new THREE.BufferAttribute(fibW, 1));
geom.setAttribute('mus', new THREE.BufferAttribute(mus, 1));
// each point's label number, one texel a label in two small textures: the explore view's weight in the circle
// (0 dark .. 1 lit) and its colour there (sRGB), and how hard the muscle works right now
const lidA = new Float32Array(nV);
for (let v = 0; v < nV; v++) lidA[v] = lab[v];
geom.setAttribute('lid', new THREE.BufferAttribute(lidA, 1));
const labelTex = () => {
  const d = new Uint8Array(lj.labels.length * 4), t = new THREE.DataTexture(d, lj.labels.length, 1, THREE.RGBAFormat);
  t.needsUpdate = true;
  return [d, t];
};
const [focusData, focusTex] = labelTex(), [effData, effTex] = labelTex();
U.uFocus.value = focusTex; U.uEff.value = effTex;
const mat = new THREE.MeshPhysicalMaterial({ color: new THREE.Color(...SKIN), roughness: 0.7, specularIntensity: 0.35 });
mat.onBeforeCompile = (sh) => {
  Object.assign(sh.uniforms, U);
  sh.vertexShader = `attribute vec4 lit; attribute float bd; attribute vec2 fib; attribute float fw; attribute float mus; attribute float lid;
uniform sampler2D uFocus; uniform sampler2D uEff; uniform float uExplore;
varying vec4 vLit; varying float vBd; varying vec2 vFib; varying float vFw; varying float vMus; varying float vEff; varying float vRnd;
` + bend(sh.vertexShader).replace('#include <begin_vertex>', `#include <begin_vertex>
  vLit = lit; vBd = bd; vFib = fib; vFw = fw; vMus = mus;
  vEff = texelFetch(uEff, ivec2(int(lid + 0.5), 0), 0).r * 1.25;
  vRnd = fract(sin(lid * 12.9898) * 43758.5453);
  if (uExplore > 0.5) { vec4 ft = texelFetch(uFocus, ivec2(int(lid + 0.5), 0), 0); vLit = vec4(pow(ft.gba, vec3(2.2)), ft.r); vEff = 1.0; }`);
  // the whole body: fibres and borders just visible. Lit muscles: bright fibres with a run of light along them and a
  // bright border. Map and explore: the same lines in the chart's colours over a deep tint, so each muscle is a field
  sh.fragmentShader = `varying vec4 vLit; varying float vBd; varying vec2 vFib; varying float vFw; varying float vMus; varying float vEff; varying float vRnd;
uniform float uTime, uFade, uMap, uExplore, uBody, uRimK, uRimP, uGain; uniform vec3 uRim, uRimL, uRimR;
` + LINES + sh.fragmentShader.replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
  float fib = mix(0.2, lineAA(vFib.x * 8.0, 0.22), vFw) * vMus;                 // no known fibres: their average light
  float bf = fwidth(vBd), edge = (1.0 - smoothstep(0.0007 - bf, 0.0007 + bf, vBd)) * vMus;
  float flow = 0.8 + 0.2 * sin(vFib.y * 3.5 - uTime * 2.356 + vRnd * 6.28);
  float on = vLit.a * uFade;
  totalEmissiveRadiance += vec3(0.55, 0.62, 0.75) * (fib + edge) * uBody * (1.0 - on);
  if (uMap > 0.5 || uExplore > 0.5) {
    float nv = clamp(dot(normalize(normal), normalize(vViewPosition)), 0.0, 1.0);
    totalEmissiveRadiance += on * vLit.rgb * (fib * 0.75 * (0.7 + 0.3 * flow) + 0.1 + 0.22 * nv * nv + edge * 0.9);
  } else totalEmissiveRadiance += on * vEff * vLit.rgb * (fib * uGain * flow + 0.03 + edge * 0.8);` + RIM);
};
const mesh = new THREE.Mesh(geom, mat);
mesh.frustumCulled = false;                                 // an exercise takes the body out of its standing box
scene.add(mesh);
for (const m3 of deep.values()) scene.add(m3);
// x-ray: the body turns to glass (only its light is added, after the deep muscles) so a lit muscle inside shows. Only the
// skin nearest to the eye gives its light, or a bent body's two sides would add up to plain white: this copy marks where
// that is, just before the glass is drawn
const nearest = new THREE.Mesh(geom, new THREE.MeshBasicMaterial({ colorWrite: false, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 2 }));
nearest.material.onBeforeCompile = (sh) => {
  Object.assign(sh.uniforms, U);
  sh.vertexShader = BEND + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n transformed = vec4(transformed, 1.0) * bent();');
};
nearest.visible = nearest.frustumCulled = false;
nearest.renderOrder = 1.5;
scene.add(nearest);
function xray(on) {
  if (mat.transparent === on) return;
  nearest.visible = on;
  mat.transparent = on;
  mat.blending = on ? THREE.AdditiveBlending : THREE.NormalBlending;
  mat.depthWrite = !on;
  mesh.renderOrder = on ? 2 : 0;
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

// roles: { primary: [label indices], secondary: [...], stabilizer: [...] }; deepRoles: the same with deep mesh ids;
// view.zoom: come close to the selection (a tapped muscle; view.at: the tapped point, for its side)
const allMuscles = new Set(selectable.map((l) => l.i));
let fadeT = 1;
function paint(roles, deepRoles = {}, view = null) {
  let anyDeep = false;
  for (const m3 of deep.values()) m3.visible = false;
  for (const role of [...ROLES].reverse()) for (const id of deepRoles[role] || []) {
    const m3 = deep.get(id);
    if (!m3) continue;
    m3.userData.u.uCol.value.copy(ROLE_COLOR[role]);
    m3.userData.u.uEffD.value = 1;
    m3.visible = true;
    anyDeep = true;
  }
  xray(anyDeep);
  setEffort(null);
  if (mode === 'explore') return;
  const all = Object.values(roles).flat(), focus = all.length ? new Set(all) : null;
  lit.fill(0);
  if (mode === 'map') {
    // the map: every muscle (or group) in its chart colour; with a selection, the rest nearly goes out
    const cols = mapBy === 'group' ? groupCol : muscleCol;
    for (let v = 0; v < nV; v++) { const i = lab[v], c = cols[i]; if (c) lit.set([c.r, c.g, c.b, anyDeep ? 0.05 : focus && !focus.has(i) ? 0.14 : 1], 4 * v); }
  } else {
    const taken = new Uint8Array(lj.labels.length);        // a muscle in two roles shows the stronger one
    ROLES.forEach((role, k) => { for (const i of roles[role] || []) if (!taken[i]) taken[i] = 1 + k; });
    ROLES.forEach((role, k) => {
      if (!(roles[role] || []).length) return;
      const c = ROLE_COLOR[role], member = new Uint8Array(nV);
      for (let v = 0; v < nV; v++) if (taken[lab[v]] === 1 + k) member[v] = 1;
      // a cut surface has its borders in the mesh: the light stops on the line; otherwise it feathers across
      const w = lj.cut ? member : regionWeights(member);
      for (let v = 0; v < nV; v++) if (w[v] > lit[4 * v + 3]) lit.set([c.r, c.g, c.b, w[v]], 4 * v);
    });
    fadeT = still.matches ? 1 : 0;
  }
  geom.attributes.lit.needsUpdate = true;
  if (view?.move && watch(view.move)) return;
  if (all.length) {
    // seen from the side the main muscles face, with the helping ones in the picture
    const main = roles.primary?.length ? roles.primary : all, near = [...main, ...(roles.secondary || [])];
    faceSelection(focus, view, new Set(main), new Set(near));
  }
  else if (anyDeep) faceDeep(Object.values(deepRoles).flat(), view);
  else if (view?.home) goHome();
}
// how hard each lit muscle works now: rows { labels, deep, get(t) -> 0 .. 1 or null }; null: all full
let efforts = null;
const bright = (x) => (x == null ? 0.62 : 0.16 + 0.98 * x);
function setEffort(rows) {
  efforts = rows;
  effData.fill(204);                                       // 204 / 255 * 1.25 = 1
  stepEffort(rep.t);
  effTex.needsUpdate = true;
}
function stepEffort(t) {
  if (!efforts) return;
  // a label two rows name takes the harder one
  const got = new Map();
  for (const r of efforts) {
    const b = bright(r.get(t));
    for (const i of r.labels) got.set(i, Math.max(got.get(i) || 0, b));
    for (const id of r.deep) deep.get(id).userData.u.uEffD.value = b;
  }
  for (const [i, b] of got) effData[4 * i] = Math.round((255 * b) / 1.25);
  effTex.needsUpdate = true;
}

// ---------------------------------------------------------------- the body performs the exercise
// where the rep is on the beat, whether it runs, and how far it has fallen out of step with the light
const rep = { t: still.matches ? 0.25 : 0, off: 0, play: !still.matches };
// pack: the movements; id, move: the one the body performs (null: it stands); pose: where its bones are now; from: the
// pose it is leaving, limb by limb; f: how far it has come from there; kits: the equipment on the screen
const act = { pack: null, skin: null, shapes: null, id: null, move: null, pose: null, from: null, f: 1, mats: null, kits: [] };
const GLIDE = 1.3;                                          // seconds from one pose into another
const smooth = (x) => x * x * x * (x * (6 * x - 15) + 10);
async function loadActs() {
  if (BODY === 'anatomical' || params.get('assets')) return;
  const get = (url) => fetch(url).then((r) => (r.ok ? r.arrayBuffer() : null)).catch(() => null);
  const [mb, sb, pb] = await Promise.all([get(ASSETS + CLAY_CATALOG.replace('catalog', 'motion').replace('json', 'bin')), get(ASSETS + 'skin.bin'), get(ROOT + 'Assets/Motion/props.bxm')]);
  if (!mb || !sb || !pb || sb.byteLength !== 8 * (nV + deepPoints)) return;
  const pack = parseMotion(mb);
  act.skin = new Uint8Array(sb);
  const wear = (g, first) => {
    const ib = new THREE.InterleavedBuffer(act.skin.subarray(8 * first, 8 * (first + g.attributes.position.count)), 8);
    g.setAttribute('bi', new THREE.InterleavedBufferAttribute(ib, 4, 0, false));
    g.setAttribute('bw', new THREE.InterleavedBufferAttribute(ib, 4, 4, true));
  };
  wear(geom, 0);
  for (const m3 of deep.values()) wear(m3.geometry, m3.userData.first);
  act.shapes = new Map(parseBXM(pb).meshes.map((m) => [m.id, m.geometry]));
  act.pose = standing(pack);
  act.mats = matrices(pack, act.pose);
  U.uBones.value = new THREE.DataTexture(act.mats, 3, pack.bones.length, THREE.RGBAFormat, THREE.FloatType);
  U.uBones.value.needsUpdate = true;
  act.pack = pack;
  // an exercise is already open: into it
  const p = page();
  if (p?.kind === 'exercise') { perform(p.key); watch(p.key); show(false); }
}
// equipment: the same matte black, with the outline's light on its edges, a little dimmer than the body's
function kitOf(move) {
  const u = { uShow: { value: 0 } }, m = new THREE.MeshPhysicalMaterial({ color: new THREE.Color(...SKIN), roughness: 0.6, specularIntensity: 0.4, transparent: true });
  m.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, U, u);
    sh.fragmentShader = 'uniform float uShow, uRimK, uRimP; uniform vec3 uRim, uRimL, uRimR;\n' +
      sh.fragmentShader.replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
  diffuseColor.a = uShow;` + RIM + `  totalEmissiveRadiance = totalEmissiveRadiance * 0.62 + uRim * 0.012;`);
  };
  const g = new THREE.Group();
  for (const k of move.props) {
    const o = new THREE.Mesh(act.shapes.get(k), m);
    o.matrixAutoUpdate = false; o.frustumCulled = false;
    g.add(o);
  }
  scene.add(g);
  return { g, m, u, move };
}
function placeKit(kit, rows) {
  const n = act.pack.bones.length, q = new THREE.Quaternion(), p = new THREE.Vector3(), k = new THREE.Vector3();
  kit.g.children.forEach((o, i) => {
    const a = ROW * (n + i);
    o.matrix.compose(p.set(rows[a + 4], rows[a + 5], rows[a + 6]), q.set(rows[a], rows[a + 1], rows[a + 2], rows[a + 3]), k.set(1, rows[a + 7], 1));
    o.matrixWorldNeedsUpdate = true;
  });
}
// from however the body is now into an exercise, or back to standing (null)
function perform(id) {
  const { pack } = act, move = (id && pack?.moves[id]) || null;
  if (!pack || act.id === (move ? id : null)) return;
  act.from = loosen(pack, act.pose);
  act.f = still.matches ? 1 : 0;
  act.id = move ? id : null; act.move = move;
  if (move) { act.kits.push(kitOf(move)); if (!still.matches) rep.play = true; }
  document.body.classList.toggle('acting', !!move);
  label();
}
function stepAct(dt) {
  const { pack } = act;
  if (!pack) return;
  for (const kit of act.kits) {
    // the equipment comes as the body arrives, and goes at once
    const mine = kit === act.kits[act.kits.length - 1] && kit.move === act.move, u = kit.u.uShow;
    u.value = still.matches ? +mine : THREE.MathUtils.clamp(mine ? (act.f - 0.55) / 0.4 : u.value - dt / 0.25, 0, 1);
    kit.gone = !mine && u.value <= 0;
    const solid = u.value >= 1;
    if (kit.m.transparent === solid) { kit.m.transparent = !solid; kit.m.needsUpdate = true; }
    if (kit.gone) { scene.remove(kit.g); kit.m.dispose(); }
  }
  act.kits = act.kits.filter((k) => !k.gone);
  if (!act.move && act.f >= 1) { U.uPosed.value = 0; return; }
  act.f = Math.min(1, act.f + dt / GLIDE);
  const rows = act.move ? poseAt(pack, act.move, progress(act.move, rep.t)) : standing(pack);
  act.pose = act.f < 1 ? fasten(pack, mix(act.from, loosen(pack, rows), smooth(act.f))) : rows;
  matrices(pack, act.pose, act.mats);
  U.uBones.value.needsUpdate = true;
  U.uPosed.value = 1;
  if (act.move) placeKit(act.kits[act.kits.length - 1], rows);
}
// the camera an exercise asks for: from where it shows best, near enough to hold the whole of the movement
function watch(id) {
  const m = act.pack?.moves[id];
  if (!m) return false;
  const [yaw, pitch] = m.camera.map(THREE.MathUtils.degToRad), [hw, hh, hd] = m.half;
  go(new THREE.Vector3(...m.look), new THREE.Vector3(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch)),
    () => 1.06 * fit(hw, hh) + 0.6 * hd);
  return true;
}
// a mesh as it is on the screen now, for a tap to hit
function asPosed(m3, first) {
  if (U.uPosed.value < 0.5) return m3;
  const g = new THREE.BufferGeometry(), o = new THREE.Mesh(g, m3.material);
  g.setAttribute('position', new THREE.BufferAttribute(skinned(m3.geometry.attributes.position.array, act.skin, first, act.mats), 3));
  g.setIndex(m3.geometry.index);
  o.userData = m3.userData;
  return o;
}

// ---------------------------------------------------------------- the camera
// the part of the window the body has to itself (the sheets and bars cover the rest), in page pixels
function region() {
  const box = (id) => { const e = $(id); return e.hidden || getComputedStyle(e).display === 'none' ? null : e.getBoundingClientRect(); };
  const top = document.querySelector('header').getBoundingClientRect().bottom + 10;
  if (phone.matches) {
    const card = box('card'), side = box('side');
    const h = card ? ($('card').classList.contains('low') ? 178 : 0.54 * innerHeight) : side ? 152 : 0;   // where the sheet comes to rest
    return { x0: 0, x1: innerWidth, y0: top, y1: innerHeight - h - 16 };
  }
  const side = box('side') || box('legend'), card = box('card');
  // an exercise stays clear of the buttons under it
  return { x0: side ? side.right : 0, x1: card ? card.left : innerWidth, y0: top, y1: innerHeight - (act.id ? 84 : 24) };
}
// the distance at which hw by hh metres (half sizes) fill the free part
function fit(hw, hh) {
  const r = region(), t = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
  return Math.max((hh * innerHeight) / (t * Math.max(120, r.y1 - r.y0)), (hw * innerHeight) / (t * Math.max(120, r.x1 - r.x0)));
}
// the view slides so that the point looked at sits in the middle of the free part
const slide = { x: 0, y: 0 };
function stepSlide(dt) {
  let x = 0, y = 0;
  if (mode !== 'explore') { const r = region(); x = (r.x0 + r.x1 - innerWidth) / 2; y = (r.y0 + r.y1 - innerHeight) / 2; }
  const k = still.matches ? 1 : 1 - Math.exp(-dt * 8);
  slide.x += (x - slide.x) * k; slide.y += (y - slide.y) * k;
  camera.setViewOffset(innerWidth, innerHeight, -slide.x, -slide.y, innerWidth, innerHeight);
  for (const b of [$('turn'), $('hold')]) b.style.left = phone.matches ? '' : `${Math.round(innerWidth / 2 + slide.x)}px`;
}
const nrm = geom.attributes.normal.array;
geom.computeBoundingBox();
const bb = geom.boundingBox, Y0 = bb.min.y, HT = bb.max.y - bb.min.y, MID = Y0 + 0.5 * HT;
const wholeD = () => fit(0.29 * HT, 0.53 * HT);
let tween = null, spin = null;
// aim at a point from a direction, at a distance that is worked out again when the free part changes (reframe)
let aim = null;
function go(target, dir, dist) {
  aim = { target: target.clone(), dist };
  spin = null;
  tween = { t: 0, fromP: camera.position.clone(), fromT: controls.target.clone(), toP: target.clone().addScaledVector(dir, dist()), toT: target.clone() };
}
function reframe() {
  if (!aim || mode === 'explore') return;
  const d = tween ? tween.toP.clone().sub(tween.toT) : camera.position.clone().sub(controls.target);
  go(aim.target, d.normalize(), aim.dist);
}
const HOME = new THREE.Vector3(Math.sin(-0.25), 0.07, Math.cos(-0.25)).normalize();
function goHome() { go(new THREE.Vector3(0, MID, 0), HOME, wholeD); }

// a deep-only selection: look at it from the side of the body it lies nearest
function faceDeep(ids, view) {
  const boxOf = (sel) => { const b = new THREE.Box3(); for (const id of sel) if (deep.get(id)) { deep.get(id).geometry.computeBoundingBox(); b.union(deep.get(id).geometry.boundingBox); } return b; };
  if (view?.zoom) {
    // one side (the tapped one, else the one nearer the camera); both if the two lie close together
    const sideOf = (id) => (id.endsWith('_l') ? 1 : id.endsWith('_r') ? -1 : 0);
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
  const box = boxOf(ids);
  if (box.isEmpty()) return;
  const c = box.getCenter(new THREE.Vector3());
  const n = new THREE.Vector3(Math.abs(c.x) > 0.12 ? Math.sign(c.x) * 0.5 : 0, 0.1, c.z >= -0.02 ? 1 : -1).normalize();
  frame(box.min.y, box.max.y, n);
}
// the whole width of the body, and as much of its height as holds y0 to y1 with room round it
function frame(y0, y1, n) {
  const hh = THREE.MathUtils.clamp((0.5 * (y1 - y0)) * 1.35, 0.23 * HT, 0.53 * HT);
  const y = THREE.MathUtils.clamp((y0 + y1) / 2, Y0 + hh - 0.03 * HT, Y0 + HT - hh + 0.03 * HT);
  go(new THREE.Vector3(0, y, 0), n, () => fit(0.27 * HT, hh));
}

// come close: aim at c from direction n, near enough that a selection of radius r fills most of the free part
function zoomTo(c, n, r) { go(c, n, () => THREE.MathUtils.clamp(fit(1.25 * r, 1.25 * r), 0.42, 3.2)); }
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

// turn the camera to the selection: aim at its height from the side its surface faces (lats: the back)
function faceSelection(labels, view, main = labels, near = labels) {
  if (view?.zoom && zoomOn(labels, view.at)) return;
  const n = new THREE.Vector3(), ys = [];
  let k = 0;
  for (let v = 0; v < nV; v += 3) {
    if (!near.has(lab[v])) continue;
    ys.push(pos[3 * v + 1]);
    if (main.has(lab[v])) { n.x += nrm[3 * v]; n.z += nrm[3 * v + 2]; k++; }
  }
  if (!ys.length) return;
  // a bilateral pair's normals cancel sideways: keep the front/back sense, and the current side if it is unclear
  const cur = camera.position.clone().sub(controls.target).setY(0).normalize();
  if (n.length() < 0.15 * k) n.copy(cur); else n.normalize();
  if (Math.abs(n.z) > 0.3) n.set(0.35 * Math.sign(cur.x || 1), 0, Math.sign(n.z)).normalize();
  ys.sort((a, b) => a - b);
  frame(ys[Math.floor(0.03 * ys.length)], ys[Math.floor(0.97 * (ys.length - 1))], n.setY(0.08).normalize());
}
function stepTween(dt) {
  if (spin) {
    spin.t = Math.min(1, spin.t + dt / (still.matches ? 0.01 : 1.1));
    const a = spin.from + Math.PI * spin.t * spin.t * (3 - 2 * spin.t);
    camera.position.set(controls.target.x + Math.sin(a) * spin.r, spin.y, controls.target.z + Math.cos(a) * spin.r);
    if (spin.t >= 1) spin = null;
    return;
  }
  if (!tween) return;
  tween.t = Math.min(1, tween.t + dt / (still.matches ? 0.01 : 0.8));
  const e = tween.t * tween.t * (3 - 2 * tween.t);
  // swing round the body (the offset turns about the vertical) rather than through it
  const a = new THREE.Spherical().setFromVector3(tween.fromP.clone().sub(tween.fromT)), b = new THREE.Spherical().setFromVector3(tween.toP.clone().sub(tween.toT));
  const dth = Math.atan2(Math.sin(b.theta - a.theta), Math.cos(b.theta - a.theta));
  const off = new THREE.Vector3().setFromSpherical(new THREE.Spherical(THREE.MathUtils.lerp(a.radius, b.radius, e), THREE.MathUtils.lerp(a.phi, b.phi, e), a.theta + dth * e));
  controls.target.lerpVectors(tween.fromT, tween.toT, e);
  camera.position.copy(controls.target).add(off);
  if (tween.t >= 1) tween = null;
}
$('turn').onclick = () => {
  tween = null;
  const o = camera.position.clone().sub(controls.target);
  spin = { t: 0, from: Math.atan2(o.x, o.z), r: Math.hypot(o.x, o.z), y: camera.position.y };
};
// ---------------------------------------------------------------- pages
let mode = 'muscles', mapBy = params.get('by') === 'group' ? 'group' : 'muscle';
const groupsPresent = GROUPS.filter(([g]) => [...muscles.values()].some((m) => m.group === g));
const nDeep = [...muscles.values()].filter((m) => !m.labels.length).length;
$('count').textContent = `${muscles.size} muscles${nDeep ? `, ${nDeep} of them deep inside` : ''}`;
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : '');
const groupName = (g) => (GROUPS.find(([k]) => k === g) || [g, g])[1];
const ICON = {
  back: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m14.5 5.5-6.5 6.5 6.5 6.5"/></svg>',
  close: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m7 7 10 10M17 7 7 17"/></svg>',
  size: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m7 9.5 5 5 5-5"/></svg>',
  play: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8.5 6.2c0-.9 1-1.5 1.8-1l8.2 5.3c.7.5.7 1.5 0 2l-8.2 5.3c-.8.5-1.8-.1-1.8-1z"/></svg>',
  pause: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="6.5" y="5.5" width="4" height="13" rx="2"/><rect x="13.5" y="5.5" width="4" height="13" rx="2"/></svg>',
};

// what an exercise works: each target's labels (or its deep muscles when nothing of it reaches the skin), the role it
// has, and the studies' row for it
const RANK = { primary: 0, secondary: 1, stabilizer: 2 };
const levelVal = { minimal: 0.12, low: 0.35, moderate: 0.62, high: 0.92 };
const WORKS = { minimal: 'barely', low: 'a little', moderate: 'medium', high: 'hard' };
const SURE = { high: 'Strong evidence', moderate: 'Some evidence', low: 'Early evidence' };
const PCT = '% of max effort';
function targetParts(id) {
  const bases = (targetsById[id]?.bases || []).map(plainBase);
  const labels = bases.flatMap((b) => labelsOfBase.get(b) || []);
  return { labels, deep: labels.length ? [] : bases.flatMap((b) => deepOfBase.get(b) || []) };
}
const muscleOfTarget = (id) => (targetsById[id]?.bases || []).map((b) => muscleOfBase.get(plainBase(b))).find(Boolean);
// the exercises that train a muscle: { ex, role, row }, strongest role first, then the harder work
function exercisesFor(m) {
  if (!content) return [];
  const bases = new Set([m.base, ...m.labels.map((i) => L[i].s.base), ...(m.deep || []).map((id) => byId[id].base)]);
  const ts = new Set(content.targets.filter((t) => t.bases.some((b) => bases.has(plainBase(b)))).map((t) => t.id));
  const hits = [];
  for (const ex of content.exercises) {
    const role = ex.muscles.filter((mu) => ts.has(mu.target)).map((mu) => mu.role).sort((a, b) => RANK[a] - RANK[b])[0];
    if (!role) continue;
    const rows = (ex.research?.muscles || []).filter((r) => ts.has(r.target) && r.overall?.level);
    // a study's row that names this very muscle beats one for the whole target
    const row = rows.find((r) => r.name.toLowerCase() === m.name.toLowerCase()) || rows.sort((a, b) => levelVal[b.overall.level] - levelVal[a.overall.level])[0];
    hits.push({ ex, role, lv: row?.overall || null });
  }
  return hits.sort((a, b) => RANK[a.role] - RANK[b.role] || (levelVal[b.lv?.level] || 0) - (levelVal[a.lv?.level] || 0) || a.ex.name.localeCompare(b.ex.name));
}
const meter = (lv) => (levelVal[lv?.level] == null ? '' : `<div class="meter"><i class="${lv.evidence === 'measured' ? 'm' : 'e'}" style="width:${Math.round(100 * levelVal[lv.level])}%"></i></div>`);
const KEY = '<p class="key"><span><i class="m"></i>Measured in studies</span><span><i class="e"></i>Estimated</span></p>';

// the trail of pages: { kind: muscle | group | exercise, key, mode, at }
let trail = [], tab = ['muscles', 'movement', 'studies'].includes(params.get('tab')) ? params.get('tab') : 'muscles', only = null, more = false;
const page = () => trail[trail.length - 1] || null;
const titleOf = (p) => (p.kind === 'exercise' ? content.exercises.find((e) => e.id === p.key)?.name : p.kind === 'group' ? groupName(p.key) : p.key);
function open(p, keep = false) {
  if (p.mode && p.mode !== mode) switchMode(p.mode);
  p.mode = mode;
  trail = keep ? [...trail, p] : [p];
  only = null; more = false;
  $('side').classList.remove('open'); $('card').classList.remove('low');
  show(true);
  renderChips(); renderList();
}
function back() { const p = trail.length > 1 ? trail[trail.length - 2] : null; if (!p) return home(); trail = trail.slice(0, -2); open(p, true); }
function home(view = { home: true }) {
  trail = [];
  perform(null);
  card('');
  paint({}, {}, view);
  renderChips(); renderList();
}
let shut = 0;
function card(html) {
  const c = $('card');
  c.innerHTML = html; c.hidden = !html; c.scrollTop = 0;
  document.body.classList.toggle('reading', !!html);
  parts = null; shut = performance.now();
}
// the top of a page: where to go back to, or the title itself, beside the buttons
const barHtml = (title) => {
  const p = trail[trail.length - 2], h = `<h2>${esc(title)}</h2>`;
  return `<div class="bar">${p ? `<button class="back" data-do="back">${ICON.back}<span>${esc(titleOf(p))}</span></button>` : h}` +
    `<span class="btns"><button class="round size" data-do="size" aria-label="Make this page smaller or bigger">${ICON.size}</button><button class="round" data-do="close" aria-label="Close">${ICON.close}</button></span></div>${p ? h : ''}`;
};
// draw the page on top of the trail; lights: also paint the body
function show(lights) {
  const p = page();
  if (p?.kind !== 'exercise') perform(null); else if (act.id !== p.key) perform(p.key);
  if (!p) return card('');
  if (p.kind === 'muscle') showMuscle(muscles.get(p.key), p, lights);
  else if (p.kind === 'group') showGroup(p.key, lights);
  else showExercise(content.exercises.find((e) => e.id === p.key), lights);
}
function showMuscle(m, p, lights) {
  const all = exercisesFor(m), n = (r) => all.filter((h) => h.role === r).length;
  const list = all.filter((h) => !only || h.role === only), cut = more ? list : list.slice(0, 6);
  card(barHtml(m.name) + `${m.anatomical ? `<p class="anat">${esc(m.anatomical)}</p>` : ''}` +
    `${m.fn ? `<p>${esc(m.fn)}</p>` : ''}` +
    `<div class="tiles">${ROLES.map((r) => `<button data-only="${r}" class="role-${r}" aria-pressed="${only === r}" ${n(r) ? '' : 'disabled'}><b>${n(r)}</b><small><i></i>${ROLE_WORD[r]}</small></button>`).join('')}</div>` +
    (all.length ? `<h3>Exercises that train it</h3><div class="works">${cut.map((h) =>
      `<button class="work role-${h.role}" data-ex="${esc(h.ex.id)}"><span>${esc(h.ex.name)}</span><small>${esc(h.lv ? WORKS[h.lv.level] : ROLE_WORD[h.role].toLowerCase())}</small>${meter(h.lv)}</button>`).join('')}</div>` +
      (list.length > cut.length ? `<button class="more" data-do="more">Show all ${list.length}</button>` : '') + (cut.some((h) => h.lv) ? KEY : '')
      : '<p class="soft">No exercise in the atlas trains this one on its own.</p>') +
    (m.fibres ? `<h3>How its fibres run</h3><p class="soft" style="margin-top:0">${esc(m.fibres)}</p>` : '') +
    `<p class="soft">Part of: ${esc(groupName(m.group))}.${m.labels.length ? '' : ' It lies deep inside, so the body turns to glass to show it.'}</p>`);
  if (lights) paint({ primary: m.labels }, { primary: m.deep || [] }, { zoom: true, at: p.at });
}
function showGroup(g, lights) {
  const inGroup = [...muscles.values()].filter((m) => m.group === g), top = inGroup.filter((m) => m.labels.length), low = inGroup.filter((m) => !m.labels.length);
  const rows = (ms) => ms.map((m) => `<button class="row" data-m="${esc(m.name)}"><span>${esc(m.name)}${m.anatomical ? `<small>${esc(m.anatomical)}</small>` : ''}</span></button>`).join('');
  const inEx = content ? content.exercises.filter((e) => mainGroup(e) === g).length : 0;
  card(barHtml(groupName(g)) + `<p class="anat">${inGroup.length} ${inGroup.length === 1 ? 'muscle' : 'muscles'}${inEx ? `, the main one in ${inEx} ${inEx === 1 ? 'exercise' : 'exercises'}` : ''}</p>` +
    `<div style="margin:14px -12px 0">${rows(top)}</div>${low.length ? `<h3>Deep inside</h3><div style="margin:0 -12px">${rows(low)}</div>` : ''}`);
  // a group lights its surface; one with nothing on the surface (breathing, deep core) shows its deep muscles
  const labels = selectable.filter((l) => l.s.group === g).map((l) => l.i);
  if (lights) paint({ primary: labels }, { primary: labels.length ? [] : low.flatMap((m) => m.deep || []) });
}
const mainGroup = (e) => { const t = e.muscles.find((m) => m.role === 'primary'); return targetsById[t?.target]?.group || 'other'; };

function showExercise(ex, lights) {
  const r = ex.research, tabs = r ? ['muscles', 'movement', 'studies'] : ['muscles'];
  if (!tabs.includes(tab)) tab = 'muscles';
  card(barHtml(ex.name) +
    (tabs.length > 1 ? `<div class="seg tabs" role="tablist">${tabs.map((t) => `<button role="tab" data-tab="${t}" aria-selected="${t === tab}">${cap(t)}</button>`).join('')}</div>` : '') +
    (tab === 'movement' ? movementHtml(r) : tab === 'studies' ? studiesHtml(r) : worksHtml(ex)));
  if (lights) {
    const roles = { primary: [], secondary: [], stabilizer: [] }, deepRoles = { primary: [], secondary: [], stabilizer: [] };
    for (const mu of ex.muscles) {
      if (!roles[mu.role]) continue;
      const t = targetParts(mu.target);
      roles[mu.role].push(...t.labels); deepRoles[mu.role].push(...t.deep);
    }
    paint(roles, deepRoles, { move: ex.id });
  }
  // the light follows the work, moment by moment; where the body stands still, the muscles page shows all of the lift
  if (r) {
    const rows = r.muscles.map((m) => ({ ...targetParts(m.target), get: tab === 'movement' || act.id ? (t) => effortAt(m, r, t) : () => levelVal[m.overall?.level] ?? null }));
    setEffort(rows.filter((x) => x.labels.length || x.deep.length));
  }
  if (tab === 'movement') wireMovement(r);
}
const rowNote = (m) => {
  const o = m.overall;
  if (o?.value != null && o.unit === PCT) return `${WORKS[o.level]}, ${Math.round(o.value)}%`;
  return o?.level ? WORKS[o.level] : 'not known yet';
};
function worksHtml(ex) {
  const r = ex.research;
  const rows = (r?.muscles || ex.muscles.map((m) => ({ ...m, name: targetsById[m.target]?.name || m.target, overall: null }))).slice()
    .sort((a, b) => RANK[a.role] - RANK[b.role] || (levelVal[b.overall?.level] || 0) - (levelVal[a.overall?.level] || 0) || (b.overall?.value || 0) - (a.overall?.value || 0));
  const pct = rows.filter((m) => m.overall?.value != null && m.overall.unit === PCT), src = new Set(pct.flatMap((m) => m.overall.studies));
  const roles = ROLES.filter((q) => rows.some((m) => m.role === q));
  return `<p>${esc(ex.summary || '')}</p><h3>Muscles it works</h3><div class="works">` + rows.map((m) => {
    const mu = muscleOfTarget(m.target);
    const inner = `<span>${esc(cap(m.name))}</span><small>${esc(rowNote(m))}</small>${meter(m.overall)}`;
    return mu ? `<button class="work role-${m.role}" data-m="${esc(mu.name)}" title="${esc(m.anatomical || '')}">${inner}</button>` : `<div class="work role-${m.role}">${inner}</div>`;
  }).join('') + `</div><p class="key">${roles.map((q) => `<span class="role-${q}"><i></i>${ROLE_WORD[q]}</span>`).join('')}</p>${KEY}` +
    (pct.length ? `<p class="soft">The percentages say how much of the hardest effort the muscle can make was used. They come from ${src.size === 1 ? 'one study' : `${src.size} studies with different weights, so compare them loosely`}. ${cites([...src])}</p>` : '');
}

// ---- the movement page
let parts = null;                                          // the page's moving parts
function movementHtml(r) {
  const n = r.phases.length, moves = r.rep !== 'hold', hi = r.hardest ? r.phases.findIndex((p) => p.id === r.hardest.phase) : -1;
  const x = (i) => (r.rep === 'positions' ? (n > 1 ? i / (n - 1) : 0) : (i + 0.5) / n);
  const out = [];
  if (moves) {
    out.push(`<div class="play"><button class="round" data-do="play"></button><output><b></b><small>Drag the dot to move through the rep</small></output></div>` +
      `<div class="track ${r.rep}"><input type="range" min="0" max="1000" value="0" aria-label="Where you are in the rep">${hi >= 0 ? `<i class="peak" style="left:calc(10px + (100% - 20px) * ${x(hi).toFixed(3)})" title="Hardest part"></i>` : ''}</div>` +
      `<div class="stops ${r.rep}">${r.phases.map((p) => `<span>${esc(p.name)}</span>`).join('')}</div>`);
  } else out.push('<p>You hold this one still, so the muscles work at one steady level.</p>');
  const nums = r.rom.filter((q) => q.dial), words = r.rom.filter((q) => !q.dial);
  if (r.rom.length) {
    out.push('<h3>How you move</h3>');
    if (nums.length) {
      out.push(`<div class="dials">${nums.map((q, i) => {
        const h = heldAt(q), deg = Math.round(h ?? movement(q));
        return `<div${nums.length % 2 && i === nums.length - 1 ? ' class="wide"' : ''}>${dialSvg(q)}<div><span class="deg">${deg}°</span> <b>${esc(q.joint)}</b><small>${h != null ? 'Held at this angle. ' : ''}${esc(q.text)}${q.measured ? '' : ' (the usual range, not measured)'}</small></div></div>`;
      }).join('')}</div>`);
    }
    if (words.length) out.push(`<ul class="says">${words.map((q) => `<li><b>${esc(cap(q.joint))}</b> ${esc(q.text)}</li>`).join('')}</ul>`);
  }
  const rows = r.muscles.filter((m) => m.phases.some((p) => levelVal[p.level] != null));
  if (rows.length) {
    const cell = (lv, m) => {
      if (levelVal[lv?.level] == null) return '<div class="c" aria-label="not known"><em>–</em></div>';
      const say = `${cap(m.name)}: ${lv.level === 'moderate' ? 'medium work' : lv.level === 'high' ? 'hard work' : lv.level === 'low' ? 'a little work' : 'barely any work'}, ${lv.evidence === 'measured' ? 'measured in studies' : 'estimated'}`;
      return `<div class="c role-${m.role}" role="img" aria-label="${esc(say)}" title="${esc(say)}"><i class="${lv.evidence === 'measured' ? 'm' : 'e'}" style="height:${Math.round(100 * levelVal[lv.level])}%"></i></div>`;
    };
    out.push(`<h3>How hard each muscle works</h3><div class="grid" style="--n:${n}"><div class="h"></div>${r.phases.map((p) => `<div class="h">${esc(p.name)}</div>`).join('')}` +
      rows.map((m) => `<div class="n">${esc(cap(m.name))}</div>${r.phases.map((p) => cell(m.phases.find((q) => q.phase === p.id), m)).join('')}`).join('') + `</div>${KEY}`);
  } else out.push('<p class="soft">No study has looked at how the work changes through this rep, so the muscles keep one steady light.</p>');
  if (r.hardest) out.push(`<h3></h3><div class="hard"><b>Hardest part</b><p>${esc(r.hardest.text)}</p>${cites(r.hardest.studies)}</div>`);
  return out.join('');
}
function wireMovement(r) {
  const c = $('card'), n = r.phases.length, q = (s) => [...c.querySelectorAll(s)];
  const cells = q('.grid .c'), heads = q('.grid .h').slice(1), input = c.querySelector('.track input');
  parts = { r, n, last: -1, input, btn: c.querySelector('[data-do="play"]'), out: c.querySelector('.play output b'),
    swings: q('.dial .swing'), roms: r.rom.filter((x) => x.dial),
    cols: r.phases.map((_, i) => [heads[i], ...cells.filter((_, k) => k % n === i)].filter(Boolean)), stops: q('.stops span') };
  if (input) {
    const drag = () => { rep.play = false; const x = input.value / 1000; rep.t = r.rep === 'positions' ? timeAt(x) : Math.min(x, 0.9999); label(); stepRep(true); };
    input.addEventListener('input', drag);
    label();
  }
  stepRep(true);
}
function label() {
  for (const b of [parts?.btn, $('hold')]) {
    if (!b) continue;
    b.innerHTML = rep.play ? ICON.pause : ICON.play;
    b.setAttribute('aria-label', rep.play ? 'Pause' : 'Play');
  }
}
function playPause() {
  rep.play = !rep.play;
  // carry on from here, and fall back into step with the light over the next few seconds
  if (rep.play) rep.off = rep.t - beat.t - Math.round(rep.t - beat.t);
  label();
}
$('hold').onclick = playPause;
function stepRep(force) {
  if (!parts || (!rep.play && !force)) return;
  const { r, n } = parts, t = rep.t, p = travel(r.rep, t);
  parts.swings.forEach((g, i) => g.setAttribute('transform', turnOf(parts.roms[i], p)));
  if (parts.input && rep.play) parts.input.value = Math.round(1000 * (r.rep === 'positions' ? p : t));
  const k = phaseAt(r.rep, n, t);
  if (k !== parts.last) {
    parts.last = k;
    parts.cols.forEach((els, i) => els.forEach((e) => e.classList.toggle('on', i === k)));
    parts.stops.forEach((e, i) => e.classList.toggle('on', i === k));
    if (parts.out) { parts.out.textContent = r.phases[k].name; parts.input.setAttribute('aria-valuetext', r.phases[k].name); }
  }
}

// ---- the studies page
const shortCite = (st) => {
  const first = st.authors.split(',')[0].trim(), w = first.split(' ');
  const surname = w.length > 1 && /^[A-Z.\-]+$/.test(w[w.length - 1]) ? w.slice(0, -1).join(' ') : first;
  return `${surname}${st.authors.includes(',') ? ' et al.' : ''} ${st.year}`;
};
const cites = (ids) => {
  const ss = (ids || []).map((i) => studiesById[i]).filter(Boolean);
  return ss.length ? `<cite>${ss.map((st) => esc(shortCite(st))).join(', ')}</cite>` : '';
};
function studiesHtml(r) {
  const out = [`<h3>How sure we are <span>${esc(SURE[r.confidence] || SURE.low)}</span></h3>`];
  if (r.evidence) out.push(`<p class="soft" style="margin-top:0">${esc(r.evidence)}</p>`);
  if (r.findings.length) out.push('<h3>Good to know</h3><ul class="says">' + r.findings.map((t) => `<li>${esc(t.text)}${cites(t.studies)}</li>`).join('') + '</ul>');
  if (r.tips.length) out.push('<h3>Try this</h3><ul class="says">' + r.tips.map((v) => `<li><b>${esc(cap(v.change))}.</b> ${esc(v.effect)}${cites(v.studies)}</li>`).join('') + '</ul>');
  const units = {};
  for (const m of r.muscles) if (m.overall?.evidence === 'measured' && m.overall.value != null && m.overall.unit && m.overall.unit !== PCT) (units[m.overall.unit] ||= []).push(m);
  for (const [unit, ms] of Object.entries(units)) if (ms.length > 1) {
    const top = Math.max(...ms.map((m) => m.overall.value));
    out.push(`<h3>Measured <span>${esc(unit)}</span></h3><div class="works">` + ms.sort((a, b) => b.overall.value - a.overall.value).map((m) =>
      `<div class="work role-${m.role}"><span>${esc(cap(m.name))}</span><small>${m.overall.value >= 10 ? Math.round(m.overall.value) : m.overall.value}</small><div class="meter"><i style="width:${Math.round((100 * m.overall.value) / top)}%"></i></div></div>`).join('') + '</div>');
  }
  const ss = r.studies.map((i) => studiesById[i]).filter(Boolean);
  if (ss.length) {
    out.push(`<h3>Where this comes from <span>${ss.length} ${ss.length === 1 ? 'study' : 'studies'}</span></h3><ul class="src">` + ss.map((st) => {
      const url = st.pmid ? `https://pubmed.ncbi.nlm.nih.gov/${encodeURIComponent(st.pmid)}/` : `https://pubmed.ncbi.nlm.nih.gov/?term=${encodeURIComponent(st.title)}`;
      return `<li><a href="${url}" target="_blank" rel="noopener">${esc(shortCite(st))}</a> ${esc(st.title)}. ${esc(st.journal)}</li>`;
    }).join('') + '</ul>');
  }
  return out.join('');
}

$('card').addEventListener('click', (e) => {
  const b = e.target.closest('button');
  if (!b) return;
  const d = b.dataset;
  if (d.ex) { if (mode === 'explore') page().mode = 'muscles'; open({ kind: 'exercise', key: d.ex, mode: 'exercises' }, true); }
  else if (d.m) open({ kind: 'muscle', key: d.m, mode: mode === 'map' ? 'map' : 'muscles' }, true);
  else if (d.tab) { tab = d.tab; show(false); $('card').querySelector(`[data-tab="${tab}"]`)?.focus({ preventScroll: true }); }
  else if (d.only) { only = only === d.only ? null : d.only; more = false; keepScroll(() => show(false)); }
  else if (d.do === 'more') { more = true; keepScroll(() => show(false)); }
  else if (d.do === 'back') back();
  else if (d.do === 'close') home();
  else if (d.do === 'size') { $('card').classList.toggle('low'); reframe(); }
  else if (d.do === 'play') playPause();
});
const keepScroll = (f) => { const y = $('card').scrollTop; f(); $('card').scrollTop = y; };
addEventListener('keydown', (e) => { if (e.key === 'Escape' && page()) back(); });

// ---- the list
let exGroup = null;
function renderChips() {
  const el = $('chips'), p = page();
  const chip = (name, on, act) => { const b = document.createElement('button'); b.textContent = name; b.setAttribute('aria-pressed', String(on)); b.onclick = act; el.appendChild(b); };
  const x = el.scrollLeft;
  el.innerHTML = '';
  // the map's colouring: each muscle, or each training group
  if (mode === 'map') for (const [by, name] of [['muscle', 'Each muscle'], ['group', 'Muscle groups']]) chip(name, mapBy === by, () => { if (mapBy !== by) { mapBy = by; home(null); } });
  else if (mode === 'exercises') for (const [g, name] of groupsPresent.filter(([k]) => content?.exercises.some((e) => mainGroup(e) === k))) chip(name, exGroup === g, () => { exGroup = exGroup === g ? null : g; if (exGroup) $('side').classList.add('open'); renderChips(); renderList(); });
  else for (const [g, name] of groupsPresent) chip(name, p?.kind === 'group' && p.key === g, () => (p?.kind === 'group' && p.key === g ? home() : open({ kind: 'group', key: g })));
  el.scrollLeft = x;
}
// the licences ask for these (docs and App/Features/Settings/AboutView.swift say the same)
const CREDITS = `<details class="about"><summary>About this atlas</summary>
  <p>The muscles come from <a href="https://github.com/Z-Anatomy/Models-of-human-anatomy">Z-Anatomy</a> (CC BY-SA 4.0), which is based on <a href="https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html">BodyParts3D</a> by The Database Center for Life Science (CC BY-SA 2.1 Japan). We changed them to fit our bodies, and share the result under CC BY-SA 4.0. Muscle descriptions are partly adapted from Wikipedia (CC BY-SA 3.0).</p>
  <p>The exercise numbers come from the studies named on each page. BodyX is for learning and does not give medical advice.</p></details>`;
function renderList() {
  const el = $('list'), q = $('q').value.trim().toLowerCase(), p = page();
  const secs = new Map(), add = (g, html) => { if (!secs.has(g)) secs.set(g, []); secs.get(g).push(html); };
  if (mode !== 'exercises') {
    const items = [...muscles.values()].filter((m) => !q || m.name.toLowerCase().includes(q) || (m.anatomical || '').toLowerCase().includes(q) || groupName(m.group).toLowerCase().includes(q));
    for (const m of items) {
      const sw = mode === 'map' && m.labels.length ? hexOf(m, mapBy) : null, on = p?.kind === 'muscle' && p.key === m.name;
      add(m.group, `<button class="row" data-m="${esc(m.name)}" aria-pressed="${on}">${sw ? `<i class="sw" style="background:${esc(sw)}"></i>` : ''}<span>${esc(m.name)}<small>${esc(m.anatomical || '')}${m.labels.length ? '' : `${m.anatomical ? ', ' : ''}deep inside`}</small></span></button>`);
    }
  } else {
    const items = (content?.exercises || []).filter((e) => (!q || e.name.toLowerCase().includes(q) || (e.aliases || []).some((a) => a.toLowerCase().includes(q))) && (!exGroup || mainGroup(e) === exGroup));
    for (const e of items) add(mainGroup(e), `<button class="row" data-ex="${esc(e.id)}" aria-pressed="${p?.kind === 'exercise' && p.key === e.id}"><span>${esc(e.name)}<small>${esc(cap((e.equipment || []).map((x) => x.replace(/_/g, ' ')).join(', ')))}</small></span></button>`);
  }
  const order = GROUPS.map(([g]) => g).filter((g) => secs.has(g));
  for (const g of secs.keys()) if (!order.includes(g)) order.push(g);
  el.innerHTML = order.length ? order.map((g) => `<h3>${esc(groupName(g))}</h3>${secs.get(g).join('')}`).join('') + CREDITS : `<p class="none">Nothing called “${esc($('q').value.trim())}”. Try another word.</p>`;
}
$('list').addEventListener('click', (e) => {
  const b = e.target.closest('button');
  if (b?.dataset.m) open({ kind: 'muscle', key: b.dataset.m });
  else if (b?.dataset.ex) open({ kind: 'exercise', key: b.dataset.ex });
});
$('q').oninput = () => { $('side').classList.add('open'); renderList(); };
$('q').onfocus = () => { if (phone.matches) $('side').classList.add('open'); };
$('grip').onclick = () => { const o = $('side').classList.toggle('open'); $('grip').setAttribute('aria-expanded', String(o)); };

function switchMode(m) {
  const was = mode;
  mode = m;
  for (const k of ['muscles', 'exercises', 'map', 'explore']) $('m-' + k).setAttribute('aria-pressed', String(m === k));
  $('q').placeholder = m === 'exercises' ? 'Search exercises' : 'Search muscles';
  $('q').value = ''; exGroup = null;
  U.uMap.value = m === 'map' ? 1 : 0;
  U.uExplore.value = m === 'explore' ? 1 : 0;
  document.body.classList.toggle('explore', m === 'explore');
  $('legend').hidden = $('lens').hidden = m !== 'explore';
  if (was === 'explore' && m !== 'explore') leaveExplore();
}
function setMode(m) {
  const was = mode;
  if (m === was && !page()) return;
  switchMode(m);
  $('list').scrollTop = 0; $('chips').scrollLeft = 0; $('side').classList.remove('open');
  home(was === 'explore' ? null : { home: m !== 'explore' });
  if (m === 'explore' && was !== 'explore') enterExplore();
}
for (const m of ['muscles', 'exercises', 'map', 'explore']) $('m-' + m).onclick = () => setMode(m);
$('m-map').hidden = $('m-explore').hidden = !hasMap;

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
  $('lens').style.background = `radial-gradient(circle at 50% 50%, rgba(4,5,6,0) ${R + 2}px, rgba(4,5,6,0.4) ${R + 110}px)`;
}
// a muscle's page over the explore view: nothing is painted, the circle keeps its light
function glance(m) { trail = [{ kind: 'muscle', key: m.name, mode: 'explore' }]; only = null; more = false; show(false); }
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
    `<li><button class="row" data-m="${esc(e.m.name)}"><i class="sw" style="background:${sw(e.m)}"></i><span><b>${esc(e.m.name)}</b>` +
    `<small>${esc(e.m.fn || groupName(e.m.group))}</small></span></button></li>`).join('')
    : '<li class="none">No muscle in the circle. Move along the body.</li>';
}
$('lg').addEventListener('click', (e) => {
  const b = e.target.closest('button[data-m]');
  const m = b && muscles.get(b.dataset.m);
  if (m) glance(m);
});

// the explore camera: it turns round a vertical line (the body's middle, or a limb you tapped) at a height, from
// a distance; dragging sideways turns it all the way round, dragging up and down moves it along the body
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
  if (camera.position.distanceToSquared(exPrev) > 1e-10 || Math.abs(slide.x) + Math.abs(slide.y) > 0.5) exDirty = true;
  exPrev.copy(camera.position);
}
function enterExplore() {
  tween = spin = null;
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
  const dir = camera.position.clone().sub(exLook).setY(0);
  if (dir.lengthSq() < 1e-6) dir.set(0, 0, 1);
  go(new THREE.Vector3(0, MID, 0), dir.normalize().setY(0.07).normalize(), wholeD);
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
const exPtr = new Map(), narrow = phone;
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
  if (narrow.matches && !$('card').hidden && down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 6) home();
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
renderer.domElement.addEventListener('pointerdown', (e) => { down = [e.clientX, e.clientY]; tween = spin = null; document.activeElement?.blur?.(); $('side').classList.remove('open'); });
renderer.domElement.addEventListener('pointerup', (e) => {
  if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 6) return;
  ndc.set((e.clientX / innerWidth) * 2 - 1, -(e.clientY / innerHeight) * 2 + 1);
  ray.setFromCamera(ndc, camera);
  const shown = [...deep.values()].filter((m3) => m3.visible).map((m3) => asPosed(m3, m3.userData.first)), body = asPosed(mesh, 0);
  const dh = mode !== 'explore' && mat.transparent && shown.length ? ray.intersectObjects(shown, false)[0] : null;
  const hit = dh || ray.intersectObject(body, false)[0];
  if (!hit) return;
  const p = hit.point, f = hit.face, now = body.geometry.attributes.position.array;
  const near = dh ? -1 : [f.a, f.b, f.c].map((v) => [v, Math.hypot(now[3 * v] - p.x, now[3 * v + 1] - p.y, now[3 * v + 2] - p.z)]).sort((a, b) => a[1] - b[1])[0][0];
  const m = dh ? muscleOfDeep.get(dh.object.userData.id) : muscleOfLabel.get(lab[near]);
  if (mode === 'explore') {
    // explore: bring the tapped point to the middle of the circle and show its muscle's page
    centreOn(p, f.normal, lab[near]);
    if (m) glance(m);
    return;
  }
  if (!m) return;
  // the muscle's page shows the standing body: the place tapped, there
  const at = dh ? new THREE.Vector3().fromBufferAttribute(deep.get(dh.object.userData.id).geometry.attributes.position, f.a)
    : new THREE.Vector3().fromArray(pos, 3 * near);
  // from an exercise, the muscle's page leads back to it; on the map by group, a tap picks the whole group
  if (mode === 'map' && mapBy === 'group') open({ kind: 'group', key: m.group });
  else open({ kind: 'muscle', key: m.name, at, mode: mode === 'exercises' ? 'muscles' : mode }, page()?.kind === 'exercise');
});

addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight;
  renderer.setSize(innerWidth, innerHeight);
  composer.setSize(innerWidth, innerHeight);
  scene.background.dispose(); scene.background = backdrop();
  sizeId(); sizeLens(); reframe();
  exDirty = true;
});

renderChips(); renderList();
controls.target.set(0, MID, 0);
goHome(); tween.t = 0.999; stepTween(1);
stepSlide(1e3);
const byName = params.get('muscle') && [...muscles.values()].find((x) => x.base === params.get('muscle') || x.name === params.get('muscle'));
if (params.get('view') === 'map' && hasMap) setMode('map');
if (byName) open({ kind: 'muscle', key: byName.name });
else if (params.get('group')) open({ kind: 'group', key: params.get('group') });
else if (params.get('exercise') && content?.exercises.some((e) => e.id === params.get('exercise'))) open({ kind: 'exercise', key: params.get('exercise'), mode: 'exercises' });
else if (params.get('view') === 'explore' && hasMap) setMode('explore');
$('status').remove();
label();
const acts = loadActs();
const clock = new THREE.Clock();
function frameTick(dt) {
  beat.t = beat.hold ?? (still.matches ? 0.25 : (performance.now() / 1000 / BEAT) % 1);
  if (mode === 'explore') { stepExplore(dt); stepFocus(dt); } else { stepTween(dt); if (!spin) controls.update(); }
  stepSlide(dt);
  // the body's light breathes: the outline, the fibres and the air behind it together
  const k = travel('positions', beat.t);
  // close up there is less glow, on a thinner outline, so that the fibres stay clear
  const far = THREE.MathUtils.smoothstep(camera.position.distanceTo(controls.target), 0.5, 3.8);
  U.uRimK.value = (0.4 + 0.75 * k) * (0.34 + 0.66 * far) * (mode === 'map' ? 0.6 : 1);
  U.uRimP.value = 3.4 - 1.2 * far;
  U.uGain.value = 0.95 + 1.25 * far;
  U.uBody.value = (0.05 + 0.04 * k) * (0.7 + 0.3 * far);
  scene.backgroundIntensity = 0.8 + 0.4 * k;
  U.uTime.value = still.matches ? 0 : beat.t * BEAT + Math.floor(performance.now() / 1000 / BEAT) * BEAT;
  if (fadeT < 1) fadeT = Math.min(1, fadeT + dt / 0.5);
  U.uFade.value = fadeT * fadeT * (3 - 2 * fadeT);
  if (rep.play && still.matches && beat.hold == null) rep.t = (rep.t + dt / BEAT) % 1;     // asked for: the light stays still
  else if (rep.play) { rep.off *= Math.exp(-dt * 0.8); rep.t = (((beat.t + rep.off) % 1) + 1) % 1; }
  stepRep(false);
  stepEffort(rep.t);
  stepAct(dt);
}
let drawing = true;
renderer.setAnimationLoop(() => {
  const dt = Math.min(clock.getDelta(), 0.1);
  frameTick(dt);
  if (drawing) composer.render(dt);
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
  body: { y0: Y0, height: HT, axis: [axis.x, axis.y], hip: hipY },
  // hold the beat at a moment (0 .. 1; null lets it run), open a page, finish every glide, and read what is open
  hold(t) { beat.hold = t; if (t != null) { rep.play = true; rep.off = 0; label(); } },
  draw(on) { drawing = on; },
  open: (p) => open(p), tab(t) { tab = t; show(true); }, mode: setMode, home: () => home(),
  settle() { for (let i = 0; i < 60; i++) frameTick(0.1); },
  view(az, el = 4, k = 1) { settleView(az, el, k); },
  state: () => ({ mode, trail: trail.map((p) => p.kind + ':' + p.key), tab, rep: rep.t, phase: parts?.last, muscles: muscles.size, exercises: content?.exercises.length }),
  names: () => [...muscles.keys()], groups: () => groupsPresent.map(([g]) => g), exercises: () => content.exercises.map((e) => e.id),
  // a page without its light (quick), the page pixel of a point on the body (x metres, height 0 .. 1), and the way we look
  quiet(p, t) { if (t) tab = t; if (p.mode && p.mode !== mode) switchMode(p.mode); trail = [p]; only = null; more = true; show(false); },
  at(x, h) { const v = new THREE.Vector3(x, Y0 + h * HT, 0.12).project(camera); return [((v.x + 1) / 2) * innerWidth, ((1 - v.y) / 2) * innerHeight]; },
  // the movements have come; which one the body performs, how far into it, and where a point of the skin is now
  acts, moves: () => act.pack.moves, act: () => ({ ready: !!act.pack, id: act.id, f: act.f, kit: act.kits.map((k) => k.g.children.length), posed: U.uPosed.value }),
  now: (v) => (U.uPosed.value ? [...skinned(pos.subarray(3 * v, 3 * v + 3), act.skin, v, act.mats)] : [...pos.subarray(3 * v, 3 * v + 3)]),
  pixel(v) { const p = new THREE.Vector3(...this.now(v)).project(camera); return [((p.x + 1) / 2) * innerWidth, ((1 - p.y) / 2) * innerHeight]; },
  facing: () => Math.atan2(camera.position.x - controls.target.x, camera.position.z - controls.target.z) };
function settleView(az, el, k) {
  const a = THREE.MathUtils.degToRad(az), e = THREE.MathUtils.degToRad(el), d = camera.position.distanceTo(controls.target) * k;
  tween = spin = null;
  camera.position.set(controls.target.x + Math.sin(a) * Math.cos(e) * d, controls.target.y + Math.sin(e) * d, controls.target.z + Math.cos(a) * Math.cos(e) * d);
}
