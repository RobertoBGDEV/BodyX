"""
Offline hero renderer for BodyX: a studio turntable of the sculpture plus an exact muscle-ID map for
every frame. The app shows the beauty frames (drag to spin) and reads the ID map under the finger to
know which training target was tapped; highlights and heat maps are tinted per pixel from the same
map, so they always line up with what is on screen.

The look follows the Military Press reference boards: a monochrome statue (grey muscle with visible
fibres, lighter tendons and bone, a realistic grey head with dark hair), studio key light from the
upper left and rim lights from behind.

  python render_hero.py -- --bxm Assets/Anatomy/body_athlete.bxm --catalog Assets/Anatomy/catalog_athlete.json \
      --content Content/content.json --textures Assets/Anatomy --out build/hero \
      [--head build/head] [--frames 36] [--size 720x1280] [--samples 48] [--only 0,9] [--style statue|color]
      [--hero body.obj]   # any body mesh (e.g. image-to-3D or an artist's sculpt of the reference character);
                          # it is scaled onto the anatomy and every vertex takes the training target of the
                          # nearest anatomical surface, so the ID maps work unchanged

Outputs (out/): beauty/fNNN.png (RGBA), ids/fNNN.png (8-bit: 0 = nothing tappable, k = target k),
regions.json (target per index, frame count, angle step).
"""
import sys, os, json, math, re
import numpy as np
import bpy
import mathutils

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'anatomy-pipeline'))
import bxm_py

argv = sys.argv[sys.argv.index('--') + 1:]


def opt(name, default=None):
    return argv[argv.index('--' + name) + 1] if '--' + name in argv else default


BXM, CATALOG, CONTENT = opt('bxm'), opt('catalog'), opt('content')
TEX, OUT, HEAD = opt('textures'), opt('out'), opt('head')
HERO = opt('hero')      # optional: render this body mesh (OBJ, Y-up, front +Z) instead, labelled from the anatomy
FRAMES = int(opt('frames', 36))
W, H = (int(v) for v in opt('size', '720x1280').split('x'))
SAMPLES = int(opt('samples', 48))
ONLY = [int(v) for v in opt('only').split(',')] if opt('only') else list(range(FRAMES))
STYLE = opt('style', 'statue')
IDS_ONLY = '--ids-only' in argv     # re-render only the ID maps (labels changed, look did not)
for d in ('beauty', 'ids'):
    os.makedirs(os.path.join(OUT, d), exist_ok=True)

# ---------------------------------------------------------------- regions (gym training targets)
content = json.load(open(CONTENT))
targets = content['targets']
base_to_region = {}
for i, t in enumerate(targets):
    for b in t['bases']:
        base_to_region[b.strip('()')] = i + 1
tid = {t['id']: i + 1 for i, t in enumerate(targets)}
# Muscles that are not listed in a target fall back to the closest training target of their group
# (a gym user taps "forearm", not one of 56 forearm structures). Hands, feet, pelvic floor and the
# breathing muscles are not tappable.
GROUP_FALLBACK = {
    'chest': 'pec_mid', 'shoulders': 'delt_side', 'traps': 'traps_upper', 'lats': 'lats',
    'upper_back': 'rhomboids', 'rotator_cuff': 'rotator_cuff', 'serratus': 'serratus', 'biceps': 'biceps',
    'triceps': 'triceps_short', 'abs': 'rectus_abdominis', 'obliques': 'obliques', 'lower_back': 'erectors',
    'glutes': 'glute_med', 'quads': 'vasti', 'hamstrings': 'hamstrings', 'adductors': 'adductors',
    'calves': 'deep_calf', 'shins': 'tibialis_anterior', 'neck': 'neck_flexors', 'deep_hip': 'deep_rotators',
    'hip_flexors': 'hip_flexors', 'deep_core': 'transversus',
}


def region_of(s):
    if s['tissue'] not in ('muscle', 'connective'):
        return 0
    r = base_to_region.get(s['base'])
    if r:
        return r
    if s['tissue'] != 'muscle':
        return 0
    if s['group'] == 'forearms':
        b = s['base'].lower()
        return tid['forearm_extensors'] if re.search(r'extensor|supinator|abductor pollicis longus', b) else tid['forearm_flexors']
    fb = GROUP_FALLBACK.get(s['group'])
    return tid[fb] if fb else 0


# The atlas's external/internal oblique meshes include the aponeurosis over the front of the
# abdomen; on the surface that is where the six-pack shows, so those faces count as abs.
# (Blender coordinates: x lateral, -y front, z up.)
SPLITS = {
    'External abdominal oblique muscle': ('rectus_abdominis', lambda c: (np.abs(c[:, 0]) < 0.082) & (c[:, 1] < 0) & (c[:, 2] > 0.93) & (c[:, 2] < 1.30)),
    'Internal abdominal oblique muscle': ('rectus_abdominis', lambda c: (np.abs(c[:, 0]) < 0.082) & (c[:, 1] < 0) & (c[:, 2] > 0.93) & (c[:, 2] < 1.30)),
}

catalog = json.load(open(CATALOG))
structs = {s['id']: s for s in catalog['structures']}

# ---------------------------------------------------------------- scene
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
root = bpy.data.objects.new('root', None)
scene.collection.objects.link(root)


def to_blender(p):
    return np.stack([p[:, 0], -p[:, 2], p[:, 1]], 1)


def add_mesh(name, co, tri, mat_index, uvs=None):
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(co))
    me.vertices.foreach_set('co', co.astype(np.float32).ravel())
    me.loops.add(len(tri) * 3)
    me.loops.foreach_set('vertex_index', tri.astype(np.int32).ravel())
    me.polygons.add(len(tri))
    me.polygons.foreach_set('loop_start', np.arange(0, len(tri) * 3, 3, dtype=np.int32))
    me.polygons.foreach_set('material_index', mat_index.astype(np.int32))
    me.polygons.foreach_set('use_smooth', np.ones(len(tri), bool))
    if uvs is not None:
        uv = me.uv_layers.new(name='UVMap')
        uv.data.foreach_set('uv', uvs[tri].reshape(-1, 2).astype(np.float32).ravel())
    me.update()
    me.validate()
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    ob.parent = root
    return ob


# ---------------------------------------------------------------- materials
def srgb(h):
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c] + [1.0]


PALETTE = {
    'statue': {'muscle': '#8a8d93', 'tendon': '#a9aaab', 'connective': '#a2a3a5', 'bone': '#b4b3b0',
               'skin': '#68696c', 'hair': '#1c1c1d', 'brows': '#202021', 'lips': '#646162',
               'sclera': '#c9c9c9', 'iris': '#353535', 'pupil': '#0e0e0e', 'eye': '#c4c4c4'},
    'color': {'muscle': '#8a8d93', 'tendon': '#c3c3bf', 'connective': '#bdbdb8', 'bone': '#cfcdc7',
              'skin': '#c9a98f', 'hair': '#1b1b1b', 'brows': '#241b16', 'lips': '#b87373',
              'sclera': '#ece8e2', 'iris': '#3b2a21', 'pupil': '#0a0a0a', 'eye': '#ece8e2'},
}[STYLE]
ROUGH = {'muscle': 0.5, 'tendon': 0.35, 'connective': 0.4, 'bone': 0.7, 'skin': 0.5, 'hair': 0.55,
         'brows': 0.7, 'lips': 0.45, 'sclera': 0.25, 'iris': 0.2, 'pupil': 0.1, 'eye': 0.25}
FIBRE = {'muscle': 1.0, 'tendon': 0.45, 'connective': 0.45}
albedo_img = bpy.data.images.load(os.path.join(TEX, 'fibre_albedo.png'))
normal_img = bpy.data.images.load(os.path.join(TEX, 'fibre_normal.png'))
normal_img.colorspace_settings.name = 'Non-Color'
beauty_mats = {}


def beauty(kind):
    if kind in beauty_mats:
        return beauty_mats[kind]
    m = bpy.data.materials.new(kind)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes['Principled BSDF']
    col = srgb(PALETTE.get(kind, PALETTE['muscle']))
    bsdf.inputs['Base Color'].default_value = col
    bsdf.inputs['Roughness'].default_value = ROUGH.get(kind, 0.5)
    if kind in ('hair', 'brows'):
        bsdf.inputs['Specular IOR Level'].default_value = 0.25
    if kind in ('skin', 'lips'):
        bsdf.inputs['Subsurface Weight'].default_value = float(opt('sss', 0.05))
        bsdf.inputs['Subsurface Radius'].default_value = (0.012, 0.006, 0.004)
        bsdf.inputs['Subsurface Scale'].default_value = 0.5
    if kind in FIBRE:
        uv = nt.nodes.new('ShaderNodeUVMap')
        uv.uv_map = 'UVMap'
        ta = nt.nodes.new('ShaderNodeTexImage')
        ta.image = albedo_img
        mul = nt.nodes.new('ShaderNodeMix')
        mul.data_type = 'RGBA'
        mul.blend_type = 'MULTIPLY'
        mul.inputs['Factor'].default_value = 0.85 * FIBRE[kind]
        mul.inputs['A'].default_value = col
        nt.links.new(uv.outputs['UV'], ta.inputs['Vector'])
        nt.links.new(ta.outputs['Color'], mul.inputs['B'])
        nt.links.new(mul.outputs['Result'], bsdf.inputs['Base Color'])
        tn = nt.nodes.new('ShaderNodeTexImage')
        tn.image = normal_img
        nm = nt.nodes.new('ShaderNodeNormalMap')
        nm.uv_map = 'UVMap'
        nm.inputs['Strength'].default_value = FIBRE[kind]
        nt.links.new(uv.outputs['UV'], tn.inputs['Vector'])
        nt.links.new(tn.outputs['Color'], nm.inputs['Color'])
        nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
    beauty_mats[kind] = m
    return m


id_mats = {}


def id_mat(k):
    """Emission material whose 8-bit output (Standard view transform) is exactly k in the red channel."""
    if k in id_mats:
        return id_mats[k]
    m = bpy.data.materials.new('id_%d' % k)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    em = nt.nodes.new('ShaderNodeEmission')
    v = k / 255
    lin = v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    em.inputs['Color'].default_value = (lin, 0, 0, 1)
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(em.outputs['Emission'], out.inputs['Surface'])
    id_mats[k] = m
    return m


# ---------------------------------------------------------------- geometry
_, meshes = bxm_py.read(BXM)
objects = []      # (object, region index)
for mid, m in meshes.items():
    s = structs.get(mid)
    if s is None:
        continue
    if HEAD and s['tissue'] in ('skin', 'eye'):
        continue                       # replaced by the head OBJs below
    tri = m['indices']
    mi = np.zeros(len(tri), int)
    kinds = []
    for k, sm in enumerate(m['submeshes']):
        a, n = sm['start'] // 3, sm['count'] // 3
        mi[a:a + n] = k
        kinds.append(sm['material'])
    co = to_blender(m['positions'])
    reg = region_of(s)
    split = SPLITS.get(s['base'])
    if split:
        # part of this mesh belongs to another training target (see SPLITS): extra slots for those faces
        cen = co[tri].mean(1)
        sel = split[1](cen)
        if sel.any():
            mi = np.where(sel, mi + len(kinds), mi)
            kinds = kinds + kinds
            reg = [reg] * (len(kinds) // 2) + [tid[split[0]]] * (len(kinds) // 2)
    ob = add_mesh(mid, co, tri, mi, m['uvs'])
    for kind in kinds:
        ob.data.materials.append(beauty(kind))
    objects.append((ob, reg))


def read_obj(path):
    vs, fs, mi, names = [], [], [], []
    cur = 0
    for line in open(path):
        if line.startswith('v '):
            vs.append([float(x) for x in line.split()[1:4]])
        elif line.startswith('usemtl '):
            n = line.split()[1]
            if n not in names:
                names.append(n)
            cur = names.index(n)
        elif line.startswith('f '):
            fs.append([int(t.split('/')[0]) - 1 for t in line.split()[1:4]])
            mi.append(cur)
    return np.array(vs), np.array(fs), np.array(mi), names


if HEAD:
    for f in ('head_skin.obj', 'head_eyes.obj'):
        co, tri, mi, names = read_obj(os.path.join(HEAD, f))
        ob = add_mesh(f[:-4], co, tri, mi)     # head OBJs are already in Blender coordinates
        for n in names:
            ob.data.materials.append(beauty(n))
        objects.append((ob, 0))
if HERO:
    # Label transfer: nearest anatomical surface point -> training target, per hero vertex.
    from mathutils.kdtree import KDTree
    pts, labs = [], []
    for ob, k in objects:
        co = np.empty(len(ob.data.vertices) * 3)
        ob.data.vertices.foreach_get('co', co)
        pts.append(co.reshape(-1, 3))
        labs.append(np.full(len(co) // 3, k))
    P, L = np.vstack(pts), np.concatenate(labs)

    def tree(mask):
        t = KDTree(int(mask.sum()))
        for j, i in enumerate(np.nonzero(mask)[0]):
            t.insert(P[i], int(i))
        t.balance()
        return t
    kd_all, kd_muscle = tree(np.ones(len(P), bool)), tree(L > 0)
    co, tri, _, _ = read_obj(HERO)
    co = to_blender(co)
    # align: same height, feet on the floor, centred like the anatomy
    lo, hi = co.min(0), co.max(0)
    alo, ahi = P.min(0), P.max(0)
    sc = (ahi[2] - alo[2]) / (hi[2] - lo[2])
    co = (co - [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]]) * sc + [(alo[0] + ahi[0]) / 2, (alo[1] + ahi[1]) / 2, alo[2]]
    vlab = np.zeros(len(co), int)
    for i, v in enumerate(co):
        _, im, dm = kd_muscle.find(v)
        _, _, da = kd_all.find(v)
        # skin over a thin bony spot still belongs to the muscle next to it
        if dm < max(0.03, da + 0.012):
            vlab[i] = L[im]
    flab = np.where(vlab[tri[:, 1]] == vlab[tri[:, 2]], vlab[tri[:, 1]], vlab[tri[:, 0]])
    regions_used = sorted(set(flab.tolist()))
    slot = {k: i for i, k in enumerate(regions_used)}
    for ob, _ in objects:
        ob.hide_render = True
    hob = add_mesh('hero_body', co, tri, np.array([slot[k] for k in flab]))
    for _ in regions_used:
        hob.data.materials.append(beauty('skin'))
    objects = [(hob, regions_used)]
    print('hero mesh', len(co), 'verts, labelled', len(regions_used) - (0 in slot), 'targets')
print('objects', len(objects))

# ---------------------------------------------------------------- camera + studio lights
cam_data = bpy.data.cameras.new('cam')
cam_data.lens = 85
cam_data.sensor_fit = 'VERTICAL'
cam_data.sensor_height = 24
cam = bpy.data.objects.new('cam', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
# framing: --fit metres visible vertically, --tz target height, --cz camera height (defaults: full body)
FIT, TZ = float(opt('fit', 1.86)), float(opt('tz', 0.875))
CZ = float(opt('cz', TZ + 0.075))
target = np.array([0.0, 0.0, TZ])
fov = 2 * math.atan(12 / 85)
dist = (FIT / 2) / math.tan(fov / 2)
cam.location = (0.0, -dist, CZ)
d = target - np.array(cam.location)
cam.rotation_euler = (math.atan2(math.hypot(d[0], d[1]), -d[2]), 0, 0)
CAMERA = dict(lens_mm=85, sensor_height_mm=24, distance=dist, height=CZ, target=target.tolist())


def light(name, kind, loc, energy, size, aim=(0, 0, 1.15)):
    ld = bpy.data.lights.new(name, kind)
    ld.energy = energy
    if kind == 'AREA':
        ld.shape = 'DISK'
        ld.size = size
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    scene.collection.objects.link(ob)
    dvec = np.array(aim) - np.array(loc)
    ob.rotation_euler = mathutils.Vector(dvec).to_track_quat('-Z', 'Y').to_euler()   # aim -Z at the target
    return ob


light('key', 'AREA', (-4.2, -4.2, 4.0), 900, 2.2)
light('fill', 'AREA', (4.0, -4.4, 1.2), 90, 3.5, aim=(0, 0, 0.9))
light('rim_r', 'AREA', (3.2, 3.4, 3.2), 1100, 1.2)
light('rim_l', 'AREA', (-3.4, 3.2, 2.2), 650, 1.2)
light('top', 'AREA', (0.0, 0.6, 4.6), 200, 1.6, aim=(0, 0, 1.4))
world = bpy.data.worlds.new('world')
scene.world = world
world.use_nodes = True
world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.6, 0.62, 0.66, 1)
world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.06

# ---------------------------------------------------------------- render settings
r = scene.render
r.engine = 'CYCLES'
r.resolution_x, r.resolution_y, r.resolution_percentage = W, H, 100
r.film_transparent = True
r.use_persistent_data = True
r.image_settings.file_format = 'PNG'
r.image_settings.color_mode = 'RGBA'
r.image_settings.color_depth = '8'
cy = scene.cycles
cy.device = 'CPU'
cy.use_adaptive_sampling = True
cy.adaptive_threshold = 0.02
cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces = 4, 2, 2
cy.transmission_bounces, cy.transparent_max_bounces, cy.volume_bounces = 2, 2, 0
cy.caustics_reflective = cy.caustics_refractive = False
scene.view_settings.view_transform = 'AgX'
try:
    scene.view_settings.look = 'AgX - Medium High Contrast'
except TypeError:
    pass


def set_angle(i):
    root.rotation_euler = (0, 0, math.radians(i * 360 / FRAMES))


# beauty pass
cy.samples = SAMPLES
cy.use_denoising = True
cy.filter_width = 1.5
for i in ([] if IDS_ONLY else ONLY):
    set_angle(i)
    r.filepath = os.path.join(OUT, 'beauty', 'f%03d.png' % i)
    bpy.ops.render.render(write_still=True)
    print('beauty', i, flush=True)

# ID pass: flat emission per training target, one sample, no pixel filter
for ob, k in objects:
    for slot in range(len(ob.data.materials)):
        ob.data.materials[slot] = id_mat(k[slot] if isinstance(k, list) else k)
for l in [o for o in scene.objects if o.type == 'LIGHT']:
    l.hide_render = True
world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.0
cy.samples = 1
cy.use_adaptive_sampling = False
cy.use_denoising = False
cy.filter_width = 0.01
cy.max_bounces = 0
scene.view_settings.view_transform = 'Standard'
scene.view_settings.look = 'None'
r.dither_intensity = 0
r.image_settings.color_mode = 'RGB'
for i in ONLY:
    set_angle(i)
    r.filepath = os.path.join(OUT, 'ids', 'f%03d.png' % i)
    bpy.ops.render.render(write_still=True)
    print('ids', i, flush=True)

json.dump({
    'frames': FRAMES, 'angleStep': 360 / FRAMES, 'width': W, 'height': H, 'style': STYLE,
    'camera': CAMERA,
    'regions': [{'index': i + 1, 'id': t['id'], 'name': t['name'], 'group': t['group']} for i, t in enumerate(targets)],
}, open(os.path.join(OUT, 'regions.json'), 'w'), indent=1)
print('done')
