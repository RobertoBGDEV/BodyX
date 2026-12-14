// BodyX web app: the same character pack the iOS app ships, in three.js.
// One model, three presentations:
//   Body      skin-covered character; a tap goes through the skin to the actual muscle beneath
//   Anatomy   tap the skin to open local cutaways, peel layers, select any muscle (deep ones too)
//   Exercise  the muscles of an exercise revealed and coloured by role (primary / secondary / stabiliser)
// Selection paints the muscle orange, greys the rest of the body and cuts the skin away over it.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { OBSIDIAN_ROLES, sculptureSurface, mineral, lightSculpture } from './obsidian.js';
import { loadBXM } from './bxm.js';

const params = new URLSearchParams(location.search);
const CLASSIC = '../Assets/Anatomy/';
const CONTENT = params.get('content') || '../Content/content.json';
const MODEL = params.get('model') === 'anatomical' ? 'anatomical' : 'athlete';
const OBSIDIAN = MODEL === 'athlete' && !params.has('assets') && params.get('look') !== 'classic';
const obsidianArchive = {
  'muscle-study': '../Assets/Fallback/Obsidian-Muscle-Study/',
  'obsidian-v2': '../Assets/Fallback/Obsidian-V2/',
  'obsidian-v1': '../Assets/Fallback/Obsidian-V1/',
};
const sculptureLook = params.get('look');
const ASSETS = params.get('assets') || (OBSIDIAN
  ? (Object.hasOwn(obsidianArchive, sculptureLook) ? obsidianArchive[sculptureLook] : '../Assets/Obsidian/')
  : CLASSIC);
document.documentElement.classList.toggle('obsidian', OBSIDIAN);
const PACK = OBSIDIAN ? {bxm:'body_obsidian.bxm',catalog:'catalog_obsidian.json'} : MODEL === 'athlete' ? { bxm: 'body_athlete.bxm', catalog: 'catalog_athlete.json' } : { bxm: 'body.bxm', catalog: 'catalog.json' };

const GROUP_NAMES = {
  chest: 'Chest', shoulders: 'Shoulders', biceps: 'Biceps', triceps: 'Triceps', forearms: 'Forearms', abs: 'Abs', obliques: 'Obliques',
  serratus: 'Serratus', traps: 'Traps', lats: 'Lats', upper_back: 'Upper back', rotator_cuff: 'Rotator cuff', lower_back: 'Lower back',
  glutes: 'Glutes', deep_hip: 'Deep hip rotators', hip_flexors: 'Hip flexors', quads: 'Quads', hamstrings: 'Hamstrings', adductors: 'Adductors',
  calves: 'Calves', shins: 'Shins', neck: 'Neck', deep_core: 'Deep core', breathing: 'Breathing muscles', jaw: 'Jaw', head: 'Head & face',
  hands: 'Hands', feet: 'Feet', pelvic_floor: 'Pelvic floor', bone: 'Skeleton', eye: 'Eyes', skin: 'Skin'
};
// same fallback as tools/anatomy-pipeline/regions.py: a muscle outside every target trains with its group's main target
const GROUP_FALLBACK = {
  chest: 'pec_mid', shoulders: 'delt_side', traps: 'traps_upper', lats: 'lats', upper_back: 'rhomboids', rotator_cuff: 'rotator_cuff',
  serratus: 'serratus', biceps: 'biceps', triceps: 'triceps_short', abs: 'rectus_abdominis', obliques: 'obliques', lower_back: 'erectors',
  glutes: 'glute_med', quads: 'vasti', hamstrings: 'hamstrings', adductors: 'adductors', calves: 'deep_calf', shins: 'tibialis_anterior',
  neck: 'neck_flexors', deep_hip: 'deep_rotators', hip_flexors: 'hip_flexors', deep_core: 'transversus',
  feet: 'foot_intrinsics', pelvic_floor: 'pelvic_floor', breathing: 'diaphragm', hands: 'hand_intrinsics',
};
const COLORS = { muscle: 0xa6a9b0, tendon: 0xdad6cc, connective: 0xdad6cc, bone: 0xd8d3c6, eye: 0xc4c6cb, ember: 0xff5a1f,
  skin: 0xc29b80, skinGrey: 0xb3b5ba, hair: 0x1b1b1b, brows: 0x241b16, lips: 0xb87373, sclera: 0xece8e2, iris: 0x3b2a21, pupil: 0x0a0a0a };
const ROLE_COLORS = OBSIDIAN ? OBSIDIAN_ROLES : { primary: 0xff5a1f, secondary: 0xffa25c, stabilizer: 0xf1cfb4 };
const ROUGHNESS = { bone: 0.72, eye: 0.3, skin: 0.58, muscle: 0.52, hair: 0.6, brows: 0.7, lips: 0.45, sclera: 0.25, iris: 0.2, pupil: 0.1 };
const FIXED_KINDS = new Set(['hair', 'brows', 'lips', 'sclera', 'iris', 'pupil', 'haircard', 'eyeball', 'cornea', 'cloth', 'groom', 'undercoat', 'lidmargin', 'ocularfilm']); // keep their own look on the greyed body
const HEAD_KINDS = new Set(['skin', 'lips', 'face']);

const renderer = new THREE.WebGLRenderer({ alpha: OBSIDIAN, antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.9;
renderer.outputColorSpace = THREE.SRGBColorSpace;
document.body.prepend(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0xeef0f3);
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.42;
scene.add(new THREE.HemisphereLight(0xffffff, 0x6d7079, 0.4));

const camera = new THREE.PerspectiveCamera(30, window.innerWidth / window.innerHeight, 0.02, 40);
const HOME = { target: new THREE.Vector3(0, 0.9, 0), position: new THREE.Vector3(0, 0.98, 4.7) };
function fitHome() {
  if (!OBSIDIAN) return;
  HOME.position.set(.83,1.025,innerWidth < 800 ? 4.30 : 3.88);
  HOME.target.set(0,.91,0);
}
fitHome();
camera.position.copy(HOME.position);
scene.add(camera);
const key = new THREE.DirectionalLight(0xffffff, 2.1); key.position.set(-1.7, 2.6, 1.2); camera.add(key);
const rim = new THREE.DirectionalLight(0xffffff, 1.2); rim.position.set(2.0, 1.6, -4.0); camera.add(rim);
const fill = new THREE.DirectionalLight(0xdfe6ff, 0.35); fill.position.set(2.5, -0.4, 1.0); camera.add(fill);

const controls = new OrbitControls(camera, renderer.domElement);
controls.target.copy(HOME.target);
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.minDistance = 0.18;
controls.maxDistance = 7.5;
controls.rotateSpeed = 0.7;
controls.update();

const $ = (id) => document.getElementById(id);
const state = {
  mode: 'body',            // body | anatomy | exercise
  selected: null,          // structure id
  exercise: null,          // exercise id
  cuts: new Set(),         // hidden skin patches (cutaways)
  revealAll: false,        // anatomy: whole skin off
  peel: 0, bones: true, isolate: false,
  catalog: null, content: null, byId: {}, meshes: [], meshById: {}, byBase: {},
  patches: [], hasSkin: false,
};

// ---------------------------------------------------------------- loading
const packPromise = loadBXM(ASSETS + PACK.bxm);
const usesScan = packPromise.then(({ header }) => header.meshes.some(m => m.id === 'head' && m.submeshes.some(s => s.material === 'groom')));
const tl = new THREE.TextureLoader();
const fibrePath = OBSIDIAN ? CLASSIC : ASSETS;
const [albedo, normal] = await Promise.all([OBSIDIAN ? null : tl.loadAsync(fibrePath + 'fibre_albedo.png'), tl.loadAsync(fibrePath + 'fibre_normal.png')]);
for (const t of [albedo, normal].filter(Boolean)) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = renderer.capabilities.getMaxAnisotropy(); }
if (albedo) albedo.colorSpace = THREE.SRGBColorSpace;

// photoreal character textures (baked by tools/render/render_photo.py --bake; optional, older packs lack them)
async function optionalTexture(name, srgb = true) {
  if (OBSIDIAN) return null;
  try {
    const t = await tl.loadAsync(ASSETS + name);
    t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
    t.anisotropy = renderer.capabilities.getMaxAnisotropy();
    return t;
  } catch { return null; }
}
const hasOcularFilm = packPromise.then(({ header }) => header.meshes.some(m => m.id === 'eyes' && m.submeshes.some(s => s.material === 'ocularfilm')));
const scanTexture = (name, srgb = true) => usesScan.then(enabled => enabled ? optionalTexture(name, srgb) : null);
const [skinAlb, skinNrm, skinRgh, faceAlb, faceNrm, faceRgh, hairTex, eyeTex, shortsTex, groomTex, scalpTex, faceAO, lidTex, scalpNormal, refinedSkin] = await Promise.all([
  optionalTexture('skin_albedo.jpg'), optionalTexture('skin_normal.png', false), optionalTexture('skin_roughness.jpg', false),
  optionalTexture('face_albedo.jpg'), optionalTexture('face_normal.png', false), optionalTexture('face_roughness.jpg', false),
  optionalTexture('hair_strands.png'), optionalTexture('eye_brown.png'),
  MODEL === 'athlete' ? optionalTexture('shorts-knit.png') : null,
  scanTexture('groom_albedo.png'),
  scanTexture('scalp_albedo.jpg'),
  scanTexture('face_occlusion.jpg', false),
  scanTexture('lid_margin.png'),
  scanTexture('scalp_normal.png', false), hasOcularFilm,
]);
for (const t of [skinAlb, skinNrm, skinRgh, faceAlb, faceNrm, faceRgh]) if (t) t.flipY = true;

// Keep the athlete's softbox directions consistent as the camera moves in for a face or cutaway.
if (shortsTex) {
  const lightTarget = new THREE.Object3D();
  camera.add(lightTarget);
  key.target = fill.target = rim.target = lightTarget;
  key.position.set(-2.1, 2.7, 3.3);
  fill.position.set(2.4, 0.7, 1.8);
  fill.intensity = 0.78;
  rim.position.set(1.8, 1.5, -2.6);
  rim.intensity = 0.85;
}

if (groomTex) {
  document.querySelector('.credit').innerHTML = 'Anatomy: Z-Anatomy / BodyParts3D (CC BY-SA). Body: MakeHuman (CC0). Skin detail: Microsoft Rocketbox (MIT). Adapted head scan: Lee Perry-Smith / Infinite-Realities (<a href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>).';
  scene.add(new THREE.HemisphereLight(0xfff6ee, 0xe2cebd, 0.26));
  key.intensity = 1.54;
  key.color.setHex(0xfff3e6);
  fill.position.set(1.65, -0.25, 2.8);
  fill.intensity = 1.12;
  fill.color.setHex(0xe6efff);
  rim.intensity = 0.65;
}

function photoreal(kind, opts) {
  if (kind === 'ocularfilm') return new THREE.MeshPhysicalMaterial({
    color: 0x948074, roughness: 0.052, ior: 1.376, clearcoat: 0.95, clearcoatRoughness: 0.045,
    transparent: true, opacity: 0.10, depthWrite: false,
  });
  if (kind === 'lidmargin') return new THREE.MeshStandardMaterial({map: lidTex, roughness: 0.37, side: THREE.DoubleSide});
  if (kind === 'groom' || kind === 'undercoat') {
    const fibre = kind === 'groom';
    return new THREE.MeshPhysicalMaterial({
      map: fibre ? groomTex : scalpTex, color: 0xffffff,
      side: THREE.DoubleSide, roughness: fibre ? 0.53 : 0.78,
      metalness: 0, specularIntensity: fibre ? 0.28 : 0.12,
      normalMap: fibre ? null : scalpNormal, normalScale: new THREE.Vector2(0.48, 0.48),
    });
  }
  // skin: baked albedo / normal / roughness, a warm sheen standing in for subsurface scattering
  if ((kind === 'skin' && skinAlb) || ((kind === 'face' || kind === 'lips') && faceAlb)) {
    const face = kind !== 'skin';
    if (opts.grey) return null;
    const skin = new THREE.MeshPhysicalMaterial({
      map: face ? faceAlb : skinAlb, normalMap: face ? faceNrm : skinNrm, roughnessMap: face ? faceRgh : skinRgh,
      roughness: 1.0, metalness: 0, sheen: shortsTex ? 0.12 : 0.35, sheenRoughness: 0.55, sheenColor: new THREE.Color(0.85, 0.42, 0.3),
      ior: groomTex ? 1.44 : 1.5,
      aoMap: face && opts.grey !== true ? faceAO : null, aoMapIntensity: 0.63,
      normalScale: new THREE.Vector2(1, 1).multiplyScalar(face && groomTex ? 0.48 : 1),
      specularIntensity: face && groomTex ? 0.38 : 0.5, side: opts.patch ? THREE.DoubleSide : THREE.FrontSide,
    });
    if (refinedSkin) {
      skin.sheen = 0.055;
      skin.specularIntensity = face ? 0.32 : 0.34;
      skin.normalScale.setScalar(face ? 0.54 : 0.62);
      // Wavelength-dependent diffuse wrap approximates short-range skin scattering in one pass.
      const diffuse = 'reflectedLight.directDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );';
      const wrapped = `
        vec3 width = vec3(0.26, 0.13, 0.065);
        vec3 wrappedNL = saturate((dot(geometryNormal, directLight.direction) + width) / (1.0 + width));
        vec3 skinLight = mix(vec3(dotNL), wrappedNL / (1.0 + width), 0.64);
        reflectedLight.directDiffuse += directLight.color * skinLight * BRDF_Lambert(material.diffuseColor);
      `;
      skin.onBeforeCompile = shader => {
        shader.fragmentShader = shader.fragmentShader.replace('#include <lights_physical_pars_fragment>',
          THREE.ShaderChunk.lights_physical_pars_fragment.replace(diffuse, wrapped));
      };
      skin.customProgramCacheKey = () => 'bodyx-skin-wrap';
    }
    return skin;
  }
  // hair cards: matte (no foil-like glints on the flat ribbons), alpha-tested strands
  if (kind === 'haircard' && hairTex && shortsTex) return new THREE.MeshPhysicalMaterial({
    map: hairTex, alphaTest: 0.34, alphaToCoverage: true, side: THREE.DoubleSide,
    roughness: 0.68, metalness: 0, specularIntensity: 0.34, envMapIntensity: 0.7,
  });
  if (kind === 'haircard' && hairTex) return new THREE.MeshStandardMaterial({ map: hairTex, alphaTest: 0.42, side: THREE.DoubleSide, roughness: 0.9, metalness: 0, envMapIntensity: 0.35, color: 0xb8b0aa });
  if (kind === 'eyeball' && eyeTex) return new THREE.MeshPhysicalMaterial({
    map: eyeTex, roughness: groomTex ? 0.23 : 0.25, clearcoat: refinedSkin ? 0.42 : (groomTex ? 0.24 : 1),
    clearcoatRoughness: refinedSkin ? 0.055 : (groomTex ? 0.09 : 0.03), envMapIntensity: groomTex ? 0.32 : 1,
    ior: groomTex ? 1.38 : 1.5, specularIntensity: groomTex ? 0.40 : 1,
  });
  if (kind === 'cornea') return new THREE.MeshPhysicalMaterial({ color: 0xffffff, transparent: true, opacity: 0.08, roughness: 0.02, depthWrite: false });
  if (kind === 'cloth') return new THREE.MeshStandardMaterial({ color: shortsTex ? 0xffffff : 0x141518, map: shortsTex, roughness: 0.86, metalness: 0 });
  return null;
}

const atlas = OBSIDIAN ? (await packPromise).header.obsidian : null;
const sculpture = atlas ? sculptureSurface(atlas) : null;
if (sculpture) {
  lightSculpture(scene,camera,key,fill,rim);
  document.querySelector('.credit').innerHTML = 'BodyX · <a href="../LICENSE-ANATOMY.md">Sculpture credits and licence</a>';
  const archive = $('studio');
  const previous = sculptureLook === 'obsidian-v1' ? ['classic', 'Previous athlete']
    : sculptureLook === 'obsidian-v2' ? ['obsidian-v1', 'Obsidian V1'] : sculptureLook === 'muscle-study' ? ['obsidian-v2', 'Obsidian V2'] : ['muscle-study', 'Obsidian Muscle Study'];
  archive.href = '?look=' + previous[0];
  archive.title = previous[1];
  archive.setAttribute('aria-label','Open ' + archive.title);
  const contours = $('contours');
  contours.hidden = false;
  contours.onclick = () => {
    const enabled = contours.getAttribute('aria-pressed') !== 'true';
    contours.setAttribute('aria-pressed', String(enabled));
    sculpture.setContours(enabled);
  };
}
const matCache = new Map();
function material(kind, tint, opts = {}) {
  const k = kind + '|' + (tint ?? '-') + '|' + (opts.grey ? 'g' : '') + (opts.patch ? 'p' : '');
  if (matCache.has(k)) return matCache.get(k);
  if (sculpture) {
    const m = kind === 'obsidian' ? sculpture.shell : mineral(kind,tint,normal,atlas.version);
    matCache.set(k,m);
    return m;
  }
  if (tint == null) {
    const pr = photoreal(kind, opts);
    if (pr) { matCache.set(k, pr); return pr; }
  }
  const textured = kind === 'muscle' || kind === 'tendon' || kind === 'connective';
  let color = tint ?? COLORS[kind] ?? COLORS.muscle;
  if (opts.grey && (kind === 'skin' || kind === 'face')) color = COLORS.skinGrey;
  if (opts.grey && kind === 'lips') color = 0xa7a2a2;
  if (kind === 'face' && !opts.grey) color = COLORS.skin;
  const m = new THREE.MeshStandardMaterial({
    color, roughness: ROUGHNESS[kind] ?? 0.36, metalness: 0,
    map: textured ? albedo : null, normalMap: textured ? normal : null,
    normalScale: new THREE.Vector2(kind === 'muscle' ? 1 : 0.5, kind === 'muscle' ? 1 : 0.5),
    // body skin is double-sided so a cutaway's rim reads as a cut, not a hole into the void
    side: opts.patch ? THREE.DoubleSide : THREE.FrontSide,
  });
  matCache.set(k, m);
  return m;
}

const [pack, catalog, content] = await Promise.all([
  packPromise,
  fetch(ASSETS + PACK.catalog).then((r) => r.json()),
  fetch(CONTENT).then((r) => r.json()).catch(() => null),
]);
state.catalog = catalog; state.content = content;
for (const s of catalog.structures) { state.byId[s.id] = s; (state.byBase[s.base] ||= []).push(s); }
const root = new THREE.Group();
scene.add(root);
for (const m of pack.meshes) {
  const s = state.byId[m.id] || {};
  const isPatch = s.tissue === 'skin' && m.id.startsWith('skin_');
  const mesh = new THREE.Mesh(m.geometry, m.submeshes.map((sm) => material(sm.material, null, { patch: isPatch })));
  mesh.name = m.id;
  mesh.userData = { structure: s, kinds: m.submeshes.map((sm) => sm.material), patch: isPatch };
  m.geometry.computeBoundingBox();
  root.add(mesh);
  state.meshes.push(mesh);
  state.meshById[m.id] = mesh;
  if (isPatch) state.patches.push(mesh);
}
if (groomTex && state.meshById.head && state.meshById.eyes) {
  // The atlas is static. Cache one head-sized shadow map for the eyelid, nose and hair contacts.
  const head = state.meshById.head;
  const eyes = state.meshById.eyes;
  const focus = new THREE.Object3D();
  focus.position.fromArray(state.byId.head.center);
  scene.add(focus, key);
  key.target = focus;
  key.position.copy(focus.position).add(new THREE.Vector3(-0.44, 0.50, 0.82));
  key.castShadow = true;
  const size = innerWidth < 600 ? 512 : 1024;
  key.shadow.mapSize.set(size, size);
  Object.assign(key.shadow.camera, { left: -0.19, right: 0.19, top: 0.19, bottom: -0.19, near: 0.55, far: 1.55 });
  key.shadow.camera.updateProjectionMatrix();
  key.shadow.normalBias = 0.00032;
  key.shadow.bias = -0.00006;
  head.castShadow = head.receiveShadow = eyes.receiveShadow = true;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.shadowMap.autoUpdate = false;
  renderer.shadowMap.needsUpdate = true;
}
state.hasSkin = state.patches.length > 0;
if (!state.hasSkin) state.mode = 'anatomy';
$('loading').remove();

// ---------------------------------------------------------------- muscles <-> targets <-> exercises
const targets = Object.fromEntries((content?.targets || []).map((t) => [t.id, t]));
const targetByBase = {};
for (const t of content?.targets || []) for (const b of t.bases) targetByBase[b.replace(/[()]/g, '')] = t.id;
function targetOf(s) {
  if (!s) return null;
  if (s.target) return s.target;
  if (s.tissue !== 'muscle' && s.tissue !== 'connective') return null;
  if (targetByBase[s.base]) return targetByBase[s.base];
  // forearm muscles no target lists: extensors or flexors by name (regions.py region_of)
  if (s.group === 'forearms' && s.tissue === 'muscle') return /extensor|supinator|abductor pollicis longus/i.test(s.base) ? 'forearm_extensors' : 'forearm_flexors';
  return GROUP_FALLBACK[s.group] || null;
}
const structuresOfTarget = {};
for (const s of catalog.structures) {
  if (s.tissue !== 'muscle' && s.tissue !== 'connective') continue;
  const t = targetByBase[s.base];               // exact membership only (fallbacks are not part of a target)
  if (t) (structuresOfTarget[t] ||= []).push(s.id);
}
const rank = { primary: 0, secondary: 1, stabilizer: 2 };
function exercisesForTarget(tid) {
  if (!content || !tid) return [];
  return content.exercises.map((e) => ({ e, role: (e.muscles.find((m) => m.target === tid) || {}).role })).filter((x) => x.role)
    .sort((a, b) => rank[a.role] - rank[b.role] || (!!b.e.lab - !!a.e.lab) || a.e.name.localeCompare(b.e.name));
}
const exerciseById = Object.fromEntries((content?.exercises || []).map((e) => [e.id, e]));

function mirrorId(s) {
  if (s.side === 'l') return s.id.slice(0, -2) + '_r';
  if (s.side === 'r') return s.id.slice(0, -2) + '_l';
  return null;
}

// skin patches over a structure. The pack lists, per patch, the muscles lying right under it
// (make_skin.py); deep muscles, which no skin touches, take the patches over the muscles covering
// them, and as a last resort the patches whose centre lies within their box.
const patchesUnder = {};
for (const p of state.patches) for (const id of p.userData.structure.under || []) (patchesUnder[id] ||= []).push(p.name);
function patchesOver(s, bothSides = false) {
  const out = new Set();
  const ids = [s.id];
  if (bothSides) { const m = mirrorId(s); if (m) ids.push(m); }
  for (const id of ids) for (const p of patchesUnder[id] || []) out.add(p);
  if (out.size && !(s.layer > 1)) return out;
  // deep or untouched by skin: also open the patches lying over its extent
  const sides = bothSides || s.side === 'c' ? ['l', 'r'] : [s.side];
  const box = new THREE.Box3(new THREE.Vector3(...s.min), new THREE.Vector3(...s.max)).expandByScalar(0.015);
  for (const p of state.patches) {
    const ps = p.userData.structure;
    if (!sides.includes(ps.side)) continue;
    if (box.containsPoint(new THREE.Vector3(...ps.center))) out.add(p.name);
  }
  const t = targetOf(s);
  for (const sd of sides) if (t && state.meshById[`skin_${t}_${sd}`]) out.add(`skin_${t}_${sd}`);
  return out;
}

// ---------------------------------------------------------------- appearance
function paint() {
  const sel = state.selected && state.byId[state.selected];
  const mirror = sel ? mirrorId(sel) : null;
  const ex = state.mode === 'exercise' && state.exercise ? exerciseById[state.exercise] : null;
  const roleOf = {};
  if (ex) for (const m of ex.muscles) for (const id of structuresOfTarget[m.target] || []) roleOf[id] = m.role;
  const targetRoles = Object.fromEntries(ex ? ex.muscles.map(m => [m.target,m.role]) : []);
  sculpture?.update(sel?.id, mirror, roleOf, targetRoles);
  const grey = !!sel || !!ex;
  for (const mesh of state.meshes) {
    const s = mesh.userData.structure;
    let tint = null;
    if (sel && s.id === sel.id) tint = ROLE_COLORS.primary;
    else if (mirror && s.id === mirror) tint = OBSIDIAN ? ROLE_COLORS.secondary : 0xe9a27f;
    else if (roleOf[s.id]) tint = ROLE_COLORS[roleOf[s.id]];
    mesh.material = mesh.userData.kinds.map((k) => {
      if (sculpture) return material(k,tint);
      if (FIXED_KINDS.has(k)) return material(k);
      if (mesh.userData.patch || s.id === 'head') return material(k, null, { grey: grey && HEAD_KINDS.has(k), patch: mesh.userData.patch });
      // a muscle's tendon takes a paler tint; a structure with no belly (a tendon, ligament or tract
      // such as the iliotibial tract) the full one
      return material(k, tint == null ? null : (k === 'tendon' && mesh.userData.kinds.includes('muscle') ? 0xe6b49e : tint));
    });
  }
}

function cutsForState() {
  const cuts = new Set();
  if (!state.hasSkin) return cuts;
  if (state.mode === 'anatomy' && state.revealAll) { for (const p of state.patches) cuts.add(p.name); return cuts; }
  for (const c of state.cuts) cuts.add(c);
  const sel = state.selected && state.byId[state.selected];
  if (sel && (!sculpture || state.mode === 'anatomy' || state.isolate || !sculpture.contains(sel.id))) for (const c of patchesOver(sel)) cuts.add(c);
  const ex = state.mode === 'exercise' && state.exercise ? exerciseById[state.exercise] : null;
  if (ex && (!sculpture || state.exerciseCut)) {
    for (const m of ex.muscles) {
      if (m.role === 'stabilizer') continue;
      for (const id of structuresOfTarget[m.target] || []) for (const c of patchesOver(state.byId[id], true)) cuts.add(c);
    }
  }
  return cuts;
}

// A selected muscle that lies mostly under others (the medial head of the triceps under the long and
// lateral heads): those step aside, so the cutaway shows the muscle the user chose. The pack lists what
// covers each muscle (annotate_cover.py).
function stepAside(sel) {
  return new Set(sel && (sel.covered || 0) >= 0.4 ? (sel.covered_by || []) : []);
}

function applyVisibility() {
  const sel = state.selected && state.byId[state.selected];
  const keep = new Set(sel ? [sel.id, mirrorId(sel)] : []);
  const aside = stepAside(sel);
  const cuts = cutsForState();
  const anyCut = cuts.size > 0 || !state.hasSkin;
  // only the anatomy near an open cutaway is drawn; the rest stays under the skin
  const cutBoxes = [];
  if (state.hasSkin && !(state.mode === 'anatomy' && state.revealAll)) {
    for (const c of cuts) { const ps = state.byId[c]; if (ps) cutBoxes.push(new THREE.Box3(new THREE.Vector3(...ps.min), new THREE.Vector3(...ps.max)).expandByScalar(0.03)); }
  }
  const nearCut = (s) => !cutBoxes.length || cutBoxes.some((b) => b.intersectsBox(new THREE.Box3(new THREE.Vector3(...s.min), new THREE.Vector3(...s.max))));
  // a deep selection peels what lies above it (the skin still covers everything outside the cut)
  const peel = sel && sel.layer > 1 && state.mode !== 'anatomy' ? sel.layer - 1 : state.peel;
  for (const mesh of state.meshes) {
    const s = mesh.userData.structure;
    let visible;
    if (mesh.userData.patch) visible = !cuts.has(mesh.name);
    else if (s.tissue === 'skin' || s.tissue === 'eye') visible = true;                // head, eyes
    else if (!anyCut) visible = false;                                                   // fully covered: skip the anatomy
    else if (!nearCut(s) && !(sel && s.id === sel.id)) visible = false;
    else if (s.tissue === 'bone') visible = state.bones;
    else visible = !s.layer || s.layer > peel || (sel && s.id === sel.id);
    if (aside.has(s.id)) visible = false;
    if (state.isolate && sel && s.tissue !== 'bone' && s.tissue !== 'skin' && s.tissue !== 'eye') visible = keep.has(s.id);
    if (state.isolate && sel && mesh.userData.patch) visible = false;
    mesh.visible = visible;
  }
  updateChrome();
}

// ---------------------------------------------------------------- camera flights
let flight = null;
function flyTo(target, position, duration = 900) {
  flight = { t0: performance.now(), duration, fromT: controls.target.clone(), fromP: camera.position.clone(), toT: target.clone(), toP: position.clone() };
}
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

function focusBox(min, max, normal, scale = 1.9) {
  const c = new THREE.Vector3().addVectors(new THREE.Vector3(...min), new THREE.Vector3(...max)).multiplyScalar(0.5);
  const radius = new THREE.Vector3(...max).sub(new THREE.Vector3(...min)).length() / 2;
  let dir = normal ? normal.clone() : new THREE.Vector3(c.x * 0.6, 0.15, c.z < -0.02 ? -1 : 1);
  dir.y = THREE.MathUtils.clamp(dir.y, -0.45, 0.55);
  if (Math.abs(dir.x) < 1e-3 && Math.abs(dir.z) < 1e-3) dir.z = 1;
  dir.normalize();
  const fit = (radius * scale) / Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
  const dist = THREE.MathUtils.clamp(fit, 0.22, 3.4);
  const lift = OBSIDIAN ? 0 : -dist * .12;
  const target = c.clone().add(new THREE.Vector3(0, lift, 0));      // keep the subject above the sheet
  flyTo(target, target.clone().add(dir.multiplyScalar(dist)));
}
function resetView() { flyTo(HOME.target, HOME.position); }

// ---------------------------------------------------------------- sheets
const sheet = $('sheet');
function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
function closeButton(onClick) { const b = el('button', 'close', '✕'); b.setAttribute('aria-label', 'Close'); b.onclick = onClick; return b; }

function muscleSheet(s) {
  const def = catalog.definitions[s.base] || catalog.definitions[s.base.replace(/[()]/g, '')];
  const tid = targetOf(s);
  const t = targets[tid];
  const side = s.side === 'l' ? 'Left' : s.side === 'r' ? 'Right' : '';
  const layer = s.layer === 1 ? 'Superficial' : s.layer ? `Layer ${s.layer}` : '';
  sheet.innerHTML = '';
  sheet.append(closeButton(() => select(null)));
  sheet.append(el('div', 'eyebrow', [GROUP_NAMES[s.group] || s.group, side, layer].filter(Boolean).join(' · ')));
  sheet.append(el('h2', null, s.name));
  if (t) sheet.append(el('div', 'sub', `Training target: ${t.name}`));
  const ex = exercisesForTarget(tid).slice(0, 6);
  if (ex.length) {
    sheet.append(el('div', 'label', 'Exercises'));
    const ul = el('ul');
    for (const { e, role } of ex) {
      const li = el('li'); const b = el('button', 'linkrow');
      b.append(el('span', 'name', e.name), el('span', 'badge ' + role, role));
      b.onclick = () => startExercise(e.id);
      li.append(b); ul.append(li);
    }
    sheet.append(ul);
  }
  if (def) sheet.append(el('p', null, def), el('div', 'attr', 'Adapted from Wikipedia via Z-Anatomy · CC BY-SA'));
  const row = el('div', 'row');
  const iso = el('button', 'primary', state.isolate ? 'Show all' : 'Isolate');
  iso.onclick = () => { state.isolate = !state.isolate; applyVisibility(); iso.textContent = state.isolate ? 'Show all' : 'Isolate'; };
  const both = el('button', null, 'Other side');
  both.onclick = () => { const m = mirrorId(s); if (m && state.byId[m]) select(m); };
  row.append(iso);
  if (mirrorId(s) && state.byId[mirrorId(s)]) row.append(both);
  sheet.append(row);
  sheet.classList.add('open');
}

function exerciseSheet(e) {
  sheet.innerHTML = '';
  sheet.append(closeButton(() => { state.exercise = null; render(); exercisePicker(); }));
  sheet.append(el('div', 'eyebrow', ['Exercise', e.equipment?.map((x) => x.replace('_', ' ')).join(' · '), e.level].filter(Boolean).join(' · ')));
  sheet.append(el('h2', null, e.name));
  if (e.summary) sheet.append(el('p', null, e.summary));
  const legend = el('div', 'legend');
  for (const [role, label] of [['primary', 'Primary'], ['secondary', 'Secondary'], ['stabilizer', 'Stabiliser']]) {
    const i = el('span', 'key'); i.append(el('i', 'dot ' + role), document.createTextNode(label)); legend.append(i);
  }
  sheet.append(legend);
  if (sculpture) {
    const row = el('div','row');
    const cut = el('button',null,state.exerciseCut ? 'Show surface' : 'Open cutaways');
    cut.setAttribute('aria-pressed',String(!!state.exerciseCut));
    cut.onclick = () => { state.exerciseCut = !state.exerciseCut; render(); exerciseSheet(e); };
    row.append(cut); sheet.append(row);
  }
  const ul = el('ul');
  for (const m of [...e.muscles].sort((a, b) => rank[a.role] - rank[b.role])) {
    const t = targets[m.target]; if (!t) continue;
    const li = el('li'); const b = el('button', 'linkrow');
    b.append(el('span', 'name', t.name), el('span', 'badge ' + m.role, m.role));
    b.onclick = () => { const ids = structuresOfTarget[m.target] || []; const first = ids.find((i) => state.byId[i].side !== 'r') || ids[0]; if (first) { setMode('body', true); select(first); } };
    li.append(b); ul.append(li);
  }
  sheet.append(ul);
  if (e.cues?.length) { sheet.append(el('div', 'label', 'Cues')); const cl = el('ul', 'cues'); for (const c of e.cues) cl.append(el('li', null, c)); sheet.append(cl); }
  sheet.classList.add('open');
}

function exercisePicker() {
  sheet.innerHTML = '';
  sheet.append(el('div', 'eyebrow', 'Exercise mode'));
  sheet.append(el('h2', null, 'Pick an exercise'));
  const input = el('input', 'filter'); input.type = 'search'; input.placeholder = 'Filter exercises…'; input.setAttribute('aria-label', 'Filter exercises');
  const ul = el('ul');
  const fill = () => {
    ul.innerHTML = '';
    const q = input.value.trim().toLowerCase();
    for (const e of content.exercises.filter((x) => !q || x.name.toLowerCase().includes(q)).slice(0, 40)) {
      const li = el('li'); const b = el('button', 'linkrow');
      const prim = e.muscles.filter((m) => m.role === 'primary').map((m) => targets[m.target]?.name).filter(Boolean).join(', ');
      b.append(el('span', 'name', e.name), el('span', 'meta', prim));
      b.onclick = () => startExercise(e.id);
      li.append(b); ul.append(li);
    }
  };
  input.oninput = fill; fill();
  sheet.append(input, ul);
  sheet.classList.add('open');
}

// ---------------------------------------------------------------- state changes
function render() { paint(); applyVisibility(); }

function select(id, normal) {
  state.selected = id;
  if (!id) state.isolate = false;
  render();
  if (!id) {
    if (state.mode === 'exercise' && state.exercise) exerciseSheet(exerciseById[state.exercise]);
    else if (state.mode === 'exercise') exercisePicker();
    else sheet.classList.remove('open');
    return;
  }
  const s = state.byId[id];
  focusBox(s.min, s.max, normal, s.layer > 1 ? 2.6 : 1.9);
  muscleSheet(s);
}

function startExercise(id) {
  setMode('exercise', true);
  state.exercise = id; state.exerciseCut = false; state.isolate = false;
  state.selected = null;
  render();
  const e = exerciseById[id];
  // frame the involved muscles
  const box = new THREE.Box3();
  for (const m of e.muscles) if (m.role !== 'stabilizer') for (const sid of structuresOfTarget[m.target] || []) {
    const s = state.byId[sid]; box.expandByPoint(new THREE.Vector3(...s.min)); box.expandByPoint(new THREE.Vector3(...s.max));
  }
  if (!box.isEmpty()) {
    const back = e.muscles.filter((m) => m.role === 'primary').some((m) => ['lats', 'hamstrings', 'glute_max', 'traps_upper', 'traps_mid', 'erectors', 'triceps_long', 'delt_rear', 'gastrocnemius'].includes(m.target));
    if (sculpture) {
      const center=box.getCenter(new THREE.Vector3());
      const mobile = innerWidth < 800;
      const target=new THREE.Vector3(0,center.y < .90 ? .66 : (mobile ? 1.26 : 1.20),0);
      const distance = mobile ? 3.22 : 2.52;
      flyTo(target,target.clone().add(new THREE.Vector3(.38,.05,back ? -distance : distance)));
    } else focusBox(box.min.toArray(), box.max.toArray(), new THREE.Vector3(0.25, 0.1, back ? -1 : 1), 1.25);
  }
  exerciseSheet(e);
}

function setMode(mode, silent = false) {
  if (!state.hasSkin && mode === 'body') mode = 'anatomy';
  state.mode = mode;
  if (mode !== 'exercise') state.exercise = null;
  if (mode !== 'anatomy') { state.revealAll = false; state.peel = 0; $('peel').value = 0; }
  if (mode === 'body' || (sculpture && mode === 'exercise')) state.cuts.clear();
  for (const b of document.querySelectorAll('#modes button')) b.setAttribute('aria-pressed', b.dataset.mode === mode);
  if (silent) return;
  state.selected = null;
  render();
  if (mode === 'exercise') exercisePicker(); else sheet.classList.remove('open');
}

function updateChrome() {
  document.body.dataset.mode = state.mode;
  $('reveal').setAttribute('aria-pressed', state.revealAll);
  $('bones').setAttribute('aria-pressed', state.bones);
  $('restore').hidden = !(state.mode === 'anatomy' && (state.cuts.size || state.revealAll));
  const tissueCount = catalog.structures.filter((s) => s.tissue === 'muscle').length;
  $('count').textContent = `${OBSIDIAN ? 'OBSIDIAN' : MODEL === 'athlete' ? 'ATHLETE' : 'ANATOMICAL'} · ${tissueCount} MUSCLES`;
}

// ---------------------------------------------------------------- picking: the actual muscle under the finger
const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
let down = null;
renderer.domElement.addEventListener('pointerdown', (e) => { down = { x: e.clientX, y: e.clientY, t: performance.now() }; flight = null; });
renderer.domElement.addEventListener('pointerup', (e) => {
  if (!down) return;
  const moved = Math.hypot(e.clientX - down.x, e.clientY - down.y);
  const quick = performance.now() - down.t < 450;
  down = null;
  if (moved > 6 || !quick) return;
  pick(e.clientX, e.clientY);
});
renderer.domElement.addEventListener('dblclick', () => { select(null); resetView(); });

function rayFrom(x, y) {
  pointer.set((x / window.innerWidth) * 2 - 1, -(y / window.innerHeight) * 2 + 1);
  raycaster.setFromCamera(pointer, camera);
}
function muscleUnder() {
  // Skin never takes the tap: the ray goes through it to the first anatomical structure that is
  // shown (or would be, under the skin) at the current depth. A bone in front blocks the tap.
  const sel = state.selected && state.byId[state.selected];
  const peel = sel && sel.layer > 1 && state.mode !== 'anatomy' ? sel.layer - 1 : state.peel;
  const aside = stepAside(sel);
  const cand = state.meshes.filter((m) => {
    const s = m.userData.structure;
    if (aside.has(s.id)) return false;
    if (s.tissue === 'bone') return state.bones;
    if (s.tissue !== 'muscle' && s.tissue !== 'connective') return false;
    if (state.isolate && sel) return m.visible;
    return !s.layer || s.layer > peel || (sel && s.id === sel.id);
  });
  const hit = raycaster.intersectObjects(cand, false)[0];
  if (!hit || hit.object.userData.structure.tissue === 'bone') return null;
  return hit;
}
function pick(x, y) {
  rayFrom(x, y);
  if (sculpture && state.mode !== 'anatomy' && !state.isolate && !cutsForState().size) {
    const hit = raycaster.intersectObjects([...state.patches, state.meshById.head, state.meshById.eyes].filter(m=>m.visible), false)[0];
    if (hit?.object.userData.patch) {
      const id = atlas.regions[Math.floor(hit.uv.y * atlas.rows)]?.id;
      if (id) {
        if (state.mode === 'exercise') setMode('body',true);
        select(id,hit.face.normal); return;
      }
    }
  }
  // in Anatomy mode a tap on closed skin opens a cutaway instead of selecting
  if (state.mode === 'anatomy' && state.hasSkin && !state.revealAll) {
    const skinHit = raycaster.intersectObjects(state.patches.filter((p) => p.visible), false)[0];
    const head = raycaster.intersectObject(state.meshById.head || new THREE.Object3D(), false)[0];
    const m = muscleUnder();
    if (skinHit && (!m || skinHit.distance < m.distance - 1e-4) && (!head || skinHit.distance < head.distance) && skinHit.object.name !== 'skin_body') {
      state.cuts.add(skinHit.object.name);
      render();
      return;
    }
  }
  const head = state.meshById.head && raycaster.intersectObject(state.meshById.head, false)[0];
  const hit = muscleUnder();
  if (hit && !(head && head.distance < hit.distance)) {
    const n = hit.face ? hit.face.normal.clone().transformDirection(hit.object.matrixWorld) : null;
    if (n && n.dot(raycaster.ray.direction) > 0) n.negate();
    if (state.mode === 'exercise') setMode('body', true);
    select(hit.object.name, n);
  } else if (state.selected) {
    select(null);
  }
}

// ---------------------------------------------------------------- tools
for (const b of document.querySelectorAll('#modes button')) b.onclick = () => setMode(b.dataset.mode);
$('peel').addEventListener('input', (e) => {
  state.peel = Number(e.target.value);
  $('peelLabel').textContent = ['SURFACE', 'LAYER 2', 'LAYER 3', 'DEEP', 'DEEPEST'][state.peel];
  applyVisibility();
});
$('reveal').onclick = () => { state.revealAll = !state.revealAll; applyVisibility(); };
$('restore').onclick = () => { state.cuts.clear(); state.revealAll = false; state.peel = 0; $('peel').value = 0; $('peelLabel').textContent = 'SURFACE'; render(); };
$('bones').onclick = () => { state.bones = !state.bones; applyVisibility(); };
$('reset').onclick = () => { setMode(state.hasSkin ? 'body' : 'anatomy'); resetView(); };
$('flip').onclick = () => {
  const t = controls.target.clone();
  const off = camera.position.clone().sub(t);
  off.x = -off.x; off.z = -off.z;
  flyTo(t, t.clone().add(off), 800);
};
$('model').onclick = () => { const p = new URLSearchParams(location.search); p.set('model', MODEL === 'athlete' ? 'anatomical' : 'athlete'); location.search = p.toString(); };
$('diag').onclick = () => { const d = $('diagnostics'); d.hidden = !d.hidden; };
const search = $('search'), results = $('results');
search.addEventListener('input', () => {
  const q = search.value.trim().toLowerCase();
  results.innerHTML = '';
  if (q.length < 2) { results.style.display = 'none'; return; }
  const seen = new Set();
  const hits = catalog.structures.filter((s) => (s.tissue === 'muscle' || s.tissue === 'connective') && (s.base.toLowerCase().includes(q) || (GROUP_NAMES[s.group] || '').toLowerCase().includes(q)))
    .filter((s) => (seen.has(s.base) ? false : seen.add(s.base))).slice(0, 18);
  const exHits = (content?.exercises || []).filter((e) => e.name.toLowerCase().includes(q)).slice(0, 6);
  for (const s of hits) {
    const b = el('button', null, s.name); b.append(el('small', null, GROUP_NAMES[s.group] || s.group));
    b.onclick = () => { results.style.display = 'none'; search.value = ''; setMode(state.mode === 'anatomy' || !state.hasSkin ? 'anatomy' : 'body', true); select(s.id); };
    results.append(b);
  }
  for (const e of exHits) {
    const b = el('button', null, e.name); b.append(el('small', null, 'Exercise'));
    b.onclick = () => { results.style.display = 'none'; search.value = ''; startExercise(e.id); };
    results.append(b);
  }
  results.style.display = hits.length + exHits.length ? 'block' : 'none';
});

window.addEventListener('resize', () => {
  const atHome = camera.position.distanceTo(HOME.position) < .03 && controls.target.distanceTo(HOME.target) < .02;
  fitHome();
  if (OBSIDIAN && atHome) camera.position.copy(HOME.position);
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
});

// ---------------------------------------------------------------- loop + diagnostics
function frameInspector() {
  if (!sculpture) return;
  const open = sheet.classList.contains('open');
  const wide = innerWidth >= 800;
  if (open) camera.setViewOffset(innerWidth,innerHeight,wide ? Math.min(174,innerWidth*.16) : 0,wide ? 0 : innerHeight*.063,innerWidth,innerHeight);
  else if (!wide) camera.setViewOffset(innerWidth,innerHeight,0,-innerHeight*.035,innerWidth,innerHeight);
  else camera.clearViewOffset();
}
frameInspector();
new MutationObserver(frameInspector).observe(sheet,{attributes:true,attributeFilter:['class']});
window.addEventListener('resize',frameInspector);
let frames = 0, fpsT = performance.now(), fps = 0;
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
  frames++;
  if (now - fpsT > 1000) {
    fps = Math.round((frames * 1000) / (now - fpsT)); frames = 0; fpsT = now;
    const d = $('diagnostics');
    if (!d.hidden) d.textContent = `${fps} fps · ${renderer.info.render.triangles.toLocaleString()} tris · ${renderer.info.render.calls} draws · ${state.cuts.size} cuts`;
  }
  requestAnimationFrame(frame);
}
render();
setMode(state.mode, true);
const initialExercise = params.get('exercise');
if (initialExercise && exerciseById[initialExercise]) startExercise(initialExercise);
updateChrome();
requestAnimationFrame(frame);

// test hooks
window.__bodyx = {
  select: (id) => select(id), pick, state, ready: true, setMode, startExercise, camera, controls,
  project(id) {
    const s = state.byId[id];
    const v = new THREE.Vector3(...s.center).project(camera);
    return { x: (v.x + 1) / 2 * window.innerWidth, y: (1 - v.y) / 2 * window.innerHeight };
  },
  // screen point of a structure's visible surface, found by sampling its vertices toward the camera
  projectSurface(id) {
    const m = state.meshById[id]; const pos = m.geometry.attributes.position; const nrm = m.geometry.attributes.normal;
    const camDir = new THREE.Vector3(); let best = null, bestDot = -2;
    for (let i = 0; i < pos.count; i += 7) {
      const p = new THREE.Vector3().fromBufferAttribute(pos, i); const n = new THREE.Vector3().fromBufferAttribute(nrm, i);
      camDir.copy(camera.position).sub(p).normalize();
      const d = n.dot(camDir);
      if (d > bestDot) { bestDot = d; best = p; }
    }
    const v = best.clone().project(camera);
    return { x: (v.x + 1) / 2 * window.innerWidth, y: (1 - v.y) / 2 * window.innerHeight };
  },
  stats: () => ({ tris: renderer.info.render.triangles, calls: renderer.info.render.calls, fps, visible: state.meshes.filter((m) => m.visible).length, cuts: [...cutsForState()] }),
  flying: () => !!flight,
  // ---- anatomy validation (tools/validate/render_audit.cjs)
  setView(target, position) {
    flight = null;
    controls.target.set(...target); camera.position.set(...position); controls.update();
    renderer.render(scene, camera);
  },
  projectPoints(pts) {
    return pts.map((p) => { const v = new THREE.Vector3(...p).project(camera); return [(v.x + 1) / 2 * window.innerWidth, (1 - v.y) / 2 * window.innerHeight, v.z]; });
  },
  // where mesh `id` is visible from the current camera, with everything currently shown occluding it:
  // renders an id pass (that mesh white, every other visible mesh black) and returns a coarse mask
  idPass(id, step = 2) {
    const w = renderer.domElement.width, h = renderer.domElement.height;
    const rt = new THREE.WebGLRenderTarget(w, h);
    const black = new THREE.MeshBasicMaterial({ color: 0x000000, side: THREE.DoubleSide });
    const white = new THREE.MeshBasicMaterial({ color: 0xffffff, side: THREE.DoubleSide });
    const saved = state.meshes.map((m) => m.material);
    const bg = scene.background; scene.background = new THREE.Color(0x000000);
    const fog = scene.fog; scene.fog = null;
    for (const m of state.meshes) m.material = m.userData.kinds.map(() => (m.name === id ? white : black));
    renderer.setRenderTarget(rt); renderer.render(scene, camera); renderer.setRenderTarget(null);
    const buf = new Uint8Array(w * h * 4); renderer.readRenderTargetPixels(rt, 0, 0, w, h, buf);
    state.meshes.forEach((m, i) => { m.material = saved[i]; });
    scene.background = bg; scene.fog = fog; rt.dispose();
    // downsample to CSS pixels / step, rows top to bottom
    const dpr = w / window.innerWidth, W = Math.floor(window.innerWidth / step), H = Math.floor(window.innerHeight / step);
    const mask = new Array(W * H).fill(0);
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const px = Math.floor(x * step * dpr), py = h - 1 - Math.floor(y * step * dpr);
      mask[y * W + x] = buf[(py * w + px) * 4] > 127 ? 1 : 0;
    }
    return { W, H, step, mask: mask.join('') };
  },
  meshIds: () => state.meshes.map((m) => m.name),
  // One-call audit of a structure (tools/validate/app_audit.cjs): best view, highlight vs id pass, a tap
  // at its own depth, the Body-mode cutaway, and the sheet's name and side. Renders synchronously.
  // every mesh a ray meets, nearest first (debugging taps)
  rayHits(o, d) {
    const rc = new THREE.Raycaster(new THREE.Vector3(...o), new THREE.Vector3(...d).normalize());
    return rc.intersectObjects(state.meshes, false).slice(0, 8).map((h) => {
      const s = h.object.userData.structure;
      return { id: h.object.name, d: +h.distance.toFixed(4), visible: h.object.visible, layer: s.layer, tissue: s.tissue,
        front: h.face ? h.face.normal.clone().transformDirection(h.object.matrixWorld).dot(rc.ray.direction) < 0 : null };
    });
  },
  auditOne(id) {
    const s = state.byId[id];
    if (!s) return { id, error: 'no such structure' };
    const W = renderer.domElement.width, H = renderer.domElement.height;
    const dpr = W / window.innerWidth;
    const rt = new THREE.WebGLRenderTarget(W, H);
    const buf = new Uint8Array(W * H * 4);
    // the id pass draws faces as the app does: anatomy front faces only, skin patches both sides
    const black = new THREE.MeshBasicMaterial({ color: 0x000000, side: THREE.FrontSide });
    const white = new THREE.MeshBasicMaterial({ color: 0xffffff, side: THREE.FrontSide });
    const black2 = new THREE.MeshBasicMaterial({ color: 0x000000, side: THREE.DoubleSide });
    const step = 2, MW = Math.floor(window.innerWidth / step), MH = Math.floor(window.innerHeight / step);
    const read = () => { renderer.readRenderTargetPixels(rt, 0, 0, W, H, buf); };
    const px = (x, y) => (((H - 1 - Math.floor(y * step * dpr)) * W + Math.floor(x * step * dpr)) * 4);
    function renderTo(override) {
      const saved = state.meshes.map((m) => m.material);
      const bg = scene.background;
      if (override) { scene.background = new THREE.Color(0x000000); for (const m of state.meshes) m.material = m.userData.kinds.map(() => (m.name === id ? white : m.userData.patch ? black2 : black)); }
      renderer.setRenderTarget(rt); renderer.render(scene, camera); renderer.setRenderTarget(null);
      state.meshes.forEach((m, i) => { m.material = saved[i]; });
      scene.background = bg;
      read();
    }
    function maskOf(fn) { const m = new Uint8Array(MW * MH); for (let y = 0; y < MH; y++) for (let x = 0; x < MW; x++) m[y * MW + x] = fn(px(x, y)) ? 1 : 0; return m; }
    const isWhite = (i) => buf[i] > 127;
    // the selection colour: red dominant, green and blue low (the mirror's and tendons' tints are paler)
    const isEmber = (i) => { const r = buf[i], g = buf[i + 1], b = buf[i + 2]; return r > 30 && g < 0.3 * r && b < 0.15 * r; };
    function view(dir) {
      const c = new THREE.Vector3(...s.center);
      const rad = new THREE.Vector3(...s.max).sub(new THREE.Vector3(...s.min)).length() / 2;
      const dist = THREE.MathUtils.clamp((rad * 2.6) / Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)), 0.35, 2.8);
      const d = new THREE.Vector3(...dir).normalize();
      flight = null; controls.target.copy(c); camera.position.copy(c.clone().add(d.multiplyScalar(dist))); controls.update();
    }
    const sx = s.side === 'r' ? -1 : 1;
    const dirs = [[0, 0.1, 1], [0, 0.1, -1], [sx, 0.1, 0.1], [sx * 0.6, 0.1, 0.8], [sx * 0.6, 0.1, -0.8], [0.15 * sx, -1, 0.25], [0.15 * sx, 1, 0.3]];
    const out = { id, name: s.name, side: s.side, layer: s.layer };
    // 1. Anatomy mode, everything revealed, peeled down to its own layer: the view where it shows most
    setMode('anatomy', true); state.revealAll = true; state.bones = false; state.isolate = false;
    state.peel = Math.max(0, Math.min(4, (s.layer || 1) - 1));
    select(id);
    let best = null;
    for (const d of dirs) {
      view(d); renderTo(true);
      const m = maskOf(isWhite); let n = 0; for (const v of m) n += v;
      if (!best || n > best.n) best = { d, n, m };
    }
    out.view = best.d; out.visible_px = best.n * step * step;
    view(best.d);
    renderTo(false);
    const em = maskOf(isEmber);
    let inter = 0, nE = 0;
    for (let i = 0; i < em.length; i++) { if (em[i]) { nE++; if (best.m[i]) inter++; } }
    out.highlight = { px: nE * step * step, precision: nE ? +(inter / nE).toFixed(3) : 0, recall: best.n ? +(inter / best.n).toFixed(3) : 0 };
    // 2. a tap at the pixel deepest inside the region where it is the nearest structure with nothing
    // selected (a selection makes the muscles over it step aside; a first tap has none of that)
    select(null); state.peel = Math.max(0, Math.min(4, (s.layer || 1) - 1)); applyVisibility();
    view(best.d); renderTo(true);
    const tm = maskOf(isWhite);
    const d = new Float32Array(MW * MH);
    for (let i = 0; i < d.length; i++) d[i] = tm[i] ? 1e9 : 0;
    for (let y = 0; y < MH; y++) for (let x = 0; x < MW; x++) { const i = y * MW + x; if (!d[i]) continue; if (x) d[i] = Math.min(d[i], d[i - 1] + 1); if (y) d[i] = Math.min(d[i], d[i - MW] + 1); }
    for (let y = MH - 1; y >= 0; y--) for (let x = MW - 1; x >= 0; x--) { const i = y * MW + x; if (!d[i]) continue; if (x < MW - 1) d[i] = Math.min(d[i], d[i + 1] + 1); if (y < MH - 1) d[i] = Math.min(d[i], d[i + MW] + 1); }
    let bi = -1, bd = 0; for (let i = 0; i < d.length; i++) if (d[i] > bd && d[i] < 1e9) { bd = d[i]; bi = i; }
    // a tap needs a target at least 6 px from the region's edge (a sliver between neighbours is not one)
    if (bi >= 0 && bd * step >= 6) {
      const tx = (bi % MW) * step + step / 2, ty = Math.floor(bi / MW) * step + step / 2;
      const peelAtTap = state.peel;
      pick(tx, ty);
      const r = raycaster.ray, f = (v) => [+v.x.toFixed(6), +v.y.toFixed(6), +v.z.toFixed(6)];
      // the ray in the catalog frame (the model root has no transform), for replaying the tap in other
      // pickers (Packages/BodyXCore AssetValidationTests): Anatomy mode, nothing selected, no bones
      out.tap = { at: [tx, ty], depth_px: bd * step, selected: state.selected, ok: state.selected === id,
        ray: { origin: f(r.origin), direction: f(r.direction), peel: peelAtTap } };
    } else {
      out.tap = { reachable: false, depth_px: bd * step };   // nowhere (or only slivers) the nearest structure at its depth
    }
    // 3. the sheet
    select(id);
    const sh = document.getElementById('sheet');
    out.sheet = { title: sh.querySelector('h2')?.textContent || null, eyebrow: sh.querySelector('.eyebrow')?.textContent || null };
    // 4. Body mode: selecting it opens a cutaway that shows it, from some side the user can orbit to
    state.revealAll = false; state.peel = 0; setMode('body', true); state.cuts.clear(); select(id);
    let nb = 0, nbView = null;
    for (const d of [best.d, ...dirs.filter((x) => x !== best.d)]) {
      view(d); renderTo(true);
      let n = 0; for (const v of maskOf(isWhite)) n += v;
      if (n > nb) { nb = n; nbView = d; }
      if (nb * step * step >= 800) break;
    }
    const cutIds = [...cutsForState()].sort();
    out.cutaway = { visible_px: nb * step * step, view: nbView, cuts: cutIds.length, cut_ids: cutIds };
    select(null);
    rt.dispose(); black.dispose(); black2.dispose(); white.dispose();
    return out;
  },
  structureIds: (tissues = ['muscle']) => catalog.structures.filter((s) => tissues.includes(s.tissue)).map((s) => s.id),
};
