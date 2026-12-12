"""
BodyX anatomy pipeline.

Builds the app's sculpture from the Z-Anatomy atlas (BodyParts3D-derived, CC BY-SA 4.0):

  1. picks every skeletal muscle, its tendons, key aponeuroses/retinacula, the bones and the eyes
  2. welds, lightly smooths (removes scan noise) and decimates each mesh to a per-layer budget
  3. peels the body layer by layer with ray casts to find how deep each structure sits
  4. computes a per-muscle "fibre parameterisation" (u across fibres, v along them) on a curved
     centreline so a tiling fibre texture follows each muscle's real fibre direction
  5. writes a compact binary mesh pack (body.bxm) + catalog.json (names, groups, layers, bounds,
     definitions) that the iOS app and the web preview both read.

Run (Blender as a Python module, `pip install bpy`):
  python build_model.py -- <Startup.blend> <out_dir> [--quick]
"""
import bpy, bmesh, mathutils, sys, os, re, json, math, struct
import numpy as np
from mathutils.bvhtree import BVHTree

ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[-2:]
SRC, OUT = ARGS[0], ARGS[1]
QUICK = '--quick' in ARGS
VARIANT = ARGS[ARGS.index('--variant') + 1] if '--variant' in ARGS else 'anatomical'
HEAD_DIR = ARGS[ARGS.index('--head') + 1] if '--head' in ARGS else None

# ---------------------------------------------------------------- selection
SIDE_RE = re.compile(r'^(.*)\.(l|r)$')
PLAIN_RE = re.compile(r'^[^.]*$')
EXCLUDED_MATERIALS = {'Bursa', 'Articular capsule', 'Cartilage', 'Text'}
FASCIA_KEEP = {'Palmar aponeurosis', 'Posterior layer of thoracolumbar fascia'}
BONE_SKIP = ('Sinus of', 'cells of ethmoid')
EYE_PARTS = {'Anterior segment of eyeball', 'Posterior segment of eyeball'}

# fibre spacing: one texture tile = K fibre bundles across, L_TILE metres along
K_BUNDLES = 8
BUNDLE = 0.0028          # m per bundle
L_TILE = 0.07            # m per tile along fibres

# decimation targets (m^2 per triangle) by layer
TARGET_AREA = {1: 4.5e-6, 2: 11e-6, 3: 20e-6, 4: 32e-6, 5: 40e-6, 'bone': 13e-6, 'eye': 6e-6, 'skin': 2.6e-6}


def split_name(n):
    m = SIDE_RE.match(n)
    if m:
        return m.group(1), m.group(2)
    return n, 'c'


# Corrections to the source's labels, each verified on the geometry (validate_anatomy.py checks the
# attachments). Z-Anatomy swaps the names of the trapezius' upper and lower parts: the object it calls
# "Descending part" runs from the thoracic spines (T3-T12) to the spine of the scapula, which is the
# ascending part (pars ascendens, lower trapezius); the one it calls "Ascending part" runs from the
# cervical spine to the lateral clavicle, which is the descending part (pars descendens, upper
# trapezius). The ids, names, training targets and fibre directions follow the corrected names.
NAME_FIXES = {
    'Descending part of trapezius muscle': 'Ascending part of trapezius muscle',
    'Ascending part of trapezius muscle': 'Descending part of trapezius muscle',
}


def slug(s):
    s = s.lower().replace('(', '').replace(')', '').replace("'", '')
    s = re.sub(r'[^a-z0-9]+', '_', s).strip('_')
    return s


def display_name(base):
    n = base.strip('()')
    n = re.sub(r' muscles?$', '', n)
    return n[0].upper() + n[1:]


GROUPS = [
    # leg and foot muscles whose names contain a forearm muscle's ("extensor digitorum"): before it, or they
    # would get the forearms' group, training target and skin patch (validated by audit_catalog.py)
    ('extensor digitorum longus', 'shins'), ('extensor digitorum brevis', 'feet'),
    ('pubo-analis', 'pelvic_floor'),
    ('rectus anterior capitis', 'neck'), ('rectus lateralis capitis', 'neck'), ('rectus posterior', 'neck'),
    ('obliquus inferior capitis', 'neck'), ('obliquus superior capitis', 'neck'),
    ('pectoralis major', 'chest'), ('pectoralis minor', 'chest'), ('subclavius', 'chest'),
    ('deltoid', 'shoulders'),
    ('supraspinatus', 'rotator_cuff'), ('infraspinatus', 'rotator_cuff'), ('teres minor', 'rotator_cuff'), ('subscapularis', 'rotator_cuff'),
    ('trapezius', 'traps'), ('levator scapulae', 'traps'),
    ('latissimus dorsi', 'lats'), ('teres major', 'upper_back'), ('rhomboid', 'upper_back'), ('serratus posterior', 'upper_back'),
    ('serratus anterior', 'serratus'),
    ('biceps brachii', 'biceps'), ('brachialis', 'biceps'), ('coracobrachialis', 'biceps'),
    ('triceps brachii', 'triceps'), ('anconeus', 'triceps'),
    ('brachioradialis', 'forearms'), ('carpi', 'forearms'), ('digitorum superficialis', 'forearms'), ('digitorum profundus', 'forearms'),
    ('pronator', 'forearms'), ('supinator', 'forearms'), ('palmaris longus', 'forearms'), ('flexor pollicis longus', 'forearms'),
    ('extensor pollicis', 'forearms'), ('abductor pollicis longus', 'forearms'), ('extensor indicis', 'forearms'),
    ('extensor digitorum', 'forearms'), ('extensor digiti minimi', 'forearms'), ('extensor retinaculum of wrist', 'forearms'), ('flexor retinaculum of wrist', 'forearms'),
    ('of hand', 'hands'), ('pollicis', 'hands'), ('palmar', 'hands'), ('metacarpal', 'hands'),
    ('rectus abdominis', 'abs'), ('pyramidalis', 'abs'), ('linea alba', 'abs'),
    ('abdominal oblique', 'obliques'), ('transversus abdominis', 'deep_core'), ('quadratus lumborum', 'deep_core'),
    ('intercostal', 'breathing'), ('subcostal', 'breathing'), ('transversus thoracis', 'breathing'), ('levatores', 'breathing'), ('diaphragm', 'breathing'),
    ('splenius', 'neck'), ('semispinalis capitis', 'neck'), ('rectus capitis', 'neck'), ('obliquus capitis', 'neck'),
    ('iliocostalis', 'lower_back'), ('longissimus', 'lower_back'), ('spinalis', 'lower_back'), ('multifidus', 'lower_back'),
    ('rotatores', 'lower_back'), ('interspinales', 'lower_back'), ('intertransversarii', 'lower_back'), ('semispinalis', 'lower_back'),
    ('thoracolumbar', 'lower_back'),
    ('gluteus', 'glutes'), ('tensor fasciae latae', 'glutes'), ('iliotibial', 'glutes'),
    ('piriformis', 'deep_hip'), ('gemellus', 'deep_hip'), ('obturator', 'deep_hip'), ('quadratus femoris', 'deep_hip'),
    ('iliacus', 'hip_flexors'), ('psoas', 'hip_flexors'), ('iliopectineal', 'hip_flexors'), ('inguinal', 'hip_flexors'),
    ('rectus femoris', 'quads'), ('vastus', 'quads'), ('articularis genus', 'quads'), ('sartorius', 'quads'), ('patellar retinaculum', 'quads'),
    ('biceps femoris', 'hamstrings'), ('semitendinosus', 'hamstrings'), ('semimembranosus', 'hamstrings'),
    ('adductor hallucis', 'feet'), ('adductor', 'adductors'), ('gracilis', 'adductors'), ('pectineus', 'adductors'),
    ('gastrocnemius', 'calves'), ('soleus', 'calves'), ('plantaris', 'calves'), ('calcaneal tendon', 'calves'), ('popliteus', 'calves'),
    ('tibialis posterior', 'calves'), ('flexor digitorum longus', 'calves'), ('flexor hallucis longus', 'calves'),
    ('tibialis anterior', 'shins'), ('extensor digitorum longus', 'shins'), ('extensor hallucis longus', 'shins'), ('fibularis', 'shins'),
    ('retinaculum of ankle', 'shins'), ('fibular retinaculum', 'shins'),
    ('of foot', 'feet'), ('hallucis', 'feet'), ('quadratus plantae', 'feet'), ('plantar', 'feet'), ('digitorum brevis', 'feet'), ('metatarsal', 'feet'),
    ('sternocleidomastoid', 'neck'), ('scalene', 'neck'), ('scalenus', 'neck'), ('platysma', 'neck'), ('hyoid', 'neck'), ('digastric', 'neck'),
    ('longus colli', 'neck'), ('longus capitis', 'neck'), ('omohyoid', 'neck'), ('sternothyroid', 'neck'),
    ('masseter', 'jaw'), ('temporalis', 'jaw'), ('pterygoid', 'jaw'),
    ('levator ani', 'pelvic_floor'), ('coccygeus', 'pelvic_floor'), ('sphincter', 'pelvic_floor'), ('perine', 'pelvic_floor'),
    ('bulbospongiosus', 'pelvic_floor'), ('ischiocavernosus', 'pelvic_floor'), ('iliococcygeus', 'pelvic_floor'), ('pubococcygeus', 'pelvic_floor'), ('puborectalis', 'pelvic_floor'),
]


def group_for(it):
    if it['tissue'] in ('bone', 'eye'):
        return it['tissue']
    b = it['base'].lower()
    for k, g in GROUPS:
        if k in b:
            return g
    return 'head'



FIBRE_HINTS = [  # (substring, direction for the LEFT side in Blender coords: +x lateral-left, -y front, +z up)
    ('sternocostal head of pectoralis major', (1, 0, 0.25)),
    ('clavicular head of pectoralis major', (1, 0, -0.35)),
    ('abdominal part of pectoralis major', (1, 0, 0.8)),
    ('latissimus dorsi', (0.55, 0, 0.85)),
    ('clavicular part of deltoid', (0.35, -0.25, -1)),
    ('acromial part of deltoid', (0.15, 0, -1)),
    ('spinal part of deltoid', (0.35, 0.25, -1)),
    ('descending part of trapezius', (1, 0.15, -0.9)),
    ('transverse part of trapezius', (1, 0, 0)),
    ('ascending part of trapezius', (1, 0, 1.1)),
    ('serratus anterior', (0.4, -1, -0.15)),
    ('external abdominal oblique', (-0.55, -0.45, -0.7)),
    ('internal abdominal oblique', (-0.6, -0.3, 0.75)),
    ('gluteus maximus', (0.75, -0.1, -0.65)),
    ('gluteus medius', (0.3, 0, -1)),
    ('gluteus minimus', (0.3, 0, -1)),
    ('rhomboid', (1, 0, -0.6)),
    ('infraspinatus', (1, -0.1, 0.25)),
    ('teres major', (0.8, -0.3, 0.7)),
    ('teres minor', (1, -0.1, 0.3)),
    ('supraspinatus', (1, 0, 0)),
    ('temporalis', (0, 0.2, 1)),
    ('frontalis', (0, 0, 1)),
    ('occipitalis', (0, 0, 1)),
    ('epicranial aponeurosis', (0, 1, 0)),
    ('buccinator', (0, 1, 0)),
    ('pectoralis minor', (0.3, -0.2, 1)),
    ('platysma', (0.2, -0.2, 1)),
]
HEIGHT_MODE = ('transversus abdominis', 'diaphragm')
RADIAL_MODE = ('orbicularis oris', 'orbicularis oculi', 'external anal sphincter')


def hint_for(it):
    b = it['base'].lower()
    for key, d in FIBRE_HINTS:
        if key in b:
            d = np.array(d, float)
            if it['side'] == 'r':
                d[0] = -d[0]
            return d / np.linalg.norm(d)
    return None


def unit(v):
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-12)



bpy.ops.wm.open_mainfile(filepath=SRC)
musc = bpy.data.collections['4: Muscular system']
skel = bpy.data.collections['1: Skeletal system']
sense = bpy.data.collections['7: Nervous system & Sense organs']

items = []
seen = set()
for o in musc.all_objects:
    if o.type != 'MESH' or len(o.data.polygons) == 0 or o.name in seen:
        continue
    if not (SIDE_RE.match(o.name) or PLAIN_RE.match(o.name)):
        continue
    mat0 = o.material_slots[0].material.name if o.material_slots and o.material_slots[0].material else ''
    base, side = split_name(o.name)
    base = NAME_FIXES.get(base, base)
    if mat0 == 'Fascia':
        if base not in FASCIA_KEEP:
            continue
        tissue = 'connective'
    elif mat0 in EXCLUDED_MATERIALS:
        continue
    elif mat0 in ('Ligament', 'Tendon'):
        tissue = 'connective'
    else:
        tissue = 'muscle'
    seen.add(o.name)
    items.append(dict(obj=o, base=base, side=side, tissue=tissue, func=mat0 if tissue == 'muscle' else None))
for o in skel.all_objects:
    if o.type != 'MESH' or len(o.data.polygons) == 0 or o.name in seen:
        continue
    if not (SIDE_RE.match(o.name) or PLAIN_RE.match(o.name)) or any(s in o.name for s in BONE_SKIP):
        continue
    base, side = split_name(o.name)
    seen.add(o.name)
    items.append(dict(obj=o, base=base, side=side, tissue='bone', func=None))
for o in sense.all_objects:
    if o.type == 'MESH' and SIDE_RE.match(o.name) and split_name(o.name)[0] in EYE_PARTS and o.name not in seen:
        seen.add(o.name)
        base, side = split_name(o.name)
        items.append(dict(obj=o, base=base, side=side, tissue='eye', func=None))
import os as _os
if _os.environ.get('BXM_ONLY'):
    _only = set(_os.environ['BXM_ONLY'].split(','))
    items = [it for it in items if it['obj'].name in _only or it['tissue'] == 'bone']
if QUICK:
    items = [it for it in items if it['tissue'] != 'muscle' or any(k in it['base'].lower() for k in ('deltoid', 'pectoralis', 'trapezius', 'biceps', 'latissimus', 'abdominis', 'oblique'))]
if VARIANT == 'athlete':
    # The sculpted head (MakeHuman, CC0) covers the anatomical head: drop the structures inside it.
    def _centre_z(o):
        mw = np.array(o.matrix_world)
        bb = np.array([list(c) for c in o.bound_box]) @ mw[:3, :3].T + mw[:3, 3]
        return bb[:, 2].mean(), bb[:, 2].min()
    kept = []
    for it in items:
        cz, zmin = _centre_z(it['obj'])
        g = group_for(it)
        b = it['base'].lower()
        axial = any(k in b for k in ('vertebra', 'atlas', 'axis', 'clavicle', 'scapula', 'sternum', 'rib'))
        if (it['tissue'] == 'eye' or g in ('head', 'jaw')
                or (cz > 1.545 and 'trapezius' not in b)
                or (it['tissue'] == 'bone' and cz > 1.50 and not axial)
                or (g == 'neck' and cz > 1.50)):   # the neck's own muscles (SCM, scalenes, splenius, strap
                                                    # muscles) shape the skin's neck; those in the head go
            continue
        kept.append(it)
    print('athlete: dropped', len(items) - len(kept), 'head structures')
    items = kept
    if HEAD_DIR:
        items.append(dict(obj=None, base='Head', side='c', tissue='skin', func=None, mesh_file=os.path.join(HEAD_DIR, 'head_skin.obj')))
        items.append(dict(obj=None, base='Eyes', side='c', tissue='eye', func=None, mesh_file=os.path.join(HEAD_DIR, 'head_eyes.obj')))

# Capture stored world transforms before any depsgraph evaluation: many atlas meshes are parented to
# animated label objects, and evaluating the scene moves them.
for it in items:
    it['mw'] = np.array(it['obj'].matrix_world) if it['obj'] is not None else np.eye(4)
print('selected', len(items), {t: sum(1 for i in items if i['tissue'] == t) for t in ('muscle', 'connective', 'bone', 'eye')})

# ---------------------------------------------------------------- extraction + cleanup
dg = bpy.context.evaluated_depsgraph_get()


def read_obj(path):
    """OBJ reader returning vertices, triangles, per-face material index and material names (usemtl)."""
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
    return np.array(vs), np.array(fs, np.int64), np.array(mi, np.int64), (names or ['skin'])


def extract(it):
    if it.get('mesh_file'):
        co, tri, mi, names = read_obj(it['mesh_file'])
        it['mat_names'] = names
        return co, tri, mi
    o = it['obj']
    eo = o.evaluated_get(dg)
    me = eo.to_mesh()
    me.calc_loop_triangles()
    nv = len(me.vertices)
    co = np.empty(nv * 3, np.float64)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    mw = it['mw']
    co = co @ mw[:3, :3].T + mw[:3, 3]
    nt = len(me.loop_triangles)
    tri = np.empty(nt * 3, np.int64)
    me.loop_triangles.foreach_get('vertices', tri)
    tri = tri.reshape(-1, 3)
    mi = np.empty(nt, np.int64)
    me.loop_triangles.foreach_get('material_index', mi)
    slots = [s.material.name if s.material else '' for s in o.material_slots]
    tendon = np.array([(slots[i] == 'Tendon') if i < len(slots) else False for i in mi], bool)
    it['mat_names'] = ['muscle' if it['tissue'] == 'muscle' else it['tissue'], 'tendon']
    eo.to_mesh_clear()
    if np.linalg.det(mw[:3, :3]) < 0:
        tri = tri[:, ::-1]
    return co, tri, tendon.astype(np.int64)


def make_object(name, co, tri, tendon):
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(co))
    me.vertices.foreach_set('co', co.astype(np.float32).ravel())
    me.loops.add(len(tri) * 3)
    me.loops.foreach_set('vertex_index', tri.astype(np.int32).ravel())
    me.polygons.add(len(tri))
    me.polygons.foreach_set('loop_start', np.arange(0, len(tri) * 3, 3, dtype=np.int32))
    me.polygons.foreach_set('material_index', tendon.astype(np.int32))
    me.update(calc_edges=True)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def clean(ob, smooth_iters):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-5)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-7, edges=bm.edges)
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context='VERTS')
    if smooth_iters:
        # Laplacian volume preservation rescales about the origin: smooth around the mesh centre,
        # and skip volume preservation for open sheets (aponeuroses, retinacula), where it explodes.
        cx = sum((v.co for v in bm.verts), mathutils.Vector((0.0, 0.0, 0.0))) / max(len(bm.verts), 1)
        for v in bm.verts:
            v.co -= cx
        closed = all(e.is_manifold for e in bm.edges)
        before = [v.co.copy() for v in bm.verts]

        def diag():
            xs = [v.co for v in bm.verts]
            lo = mathutils.Vector((min(c.x for c in xs), min(c.y for c in xs), min(c.z for c in xs)))
            hi = mathutils.Vector((max(c.x for c in xs), max(c.y for c in xs), max(c.z for c in xs)))
            return (hi - lo).length

        d0 = diag()
        for _ in range(smooth_iters):
            bmesh.ops.smooth_laplacian_vert(bm, verts=bm.verts, lambda_factor=0.45, lambda_border=0.0,
                                            use_x=True, use_y=True, use_z=True, preserve_volume=closed)
        if closed and not (0.97 < diag() / max(d0, 1e-9) < 1.03):
            # thin closed sheets: volume preservation inflates them; redo plain smoothing
            for v, c in zip(bm.verts, before):
                v.co = c
            for _ in range(smooth_iters):
                bmesh.ops.smooth_laplacian_vert(bm, verts=bm.verts, lambda_factor=0.45, lambda_border=0.0,
                                                use_x=True, use_y=True, use_z=True, preserve_volume=False)
        for v in bm.verts:
            v.co += cx
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()


def arrays(ob):
    me = ob.data
    me.calc_loop_triangles()
    nv = len(me.vertices)
    co = np.empty(nv * 3, np.float64); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    nrm = np.empty(nv * 3, np.float64); me.vertices.foreach_get('normal', nrm); nrm = nrm.reshape(-1, 3)
    nt = len(me.loop_triangles)
    tri = np.empty(nt * 3, np.int64); me.loop_triangles.foreach_get('vertices', tri); tri = tri.reshape(-1, 3)
    mi = np.empty(nt, np.int64); me.loop_triangles.foreach_get('material_index', mi)
    return co, nrm, tri, mi


def tri_areas(co, tri):
    a = co[tri[:, 1]] - co[tri[:, 0]]
    b = co[tri[:, 2]] - co[tri[:, 0]]
    return 0.5 * np.linalg.norm(np.cross(a, b), axis=1)


# Extract everything first: adding objects re-evaluates the depsgraph, and the atlas parents many
# meshes to label objects whose transforms change on re-evaluation.
raw = [extract(it) for it in items]
# A paired structure the source names without its side (the left iliocostalis colli is "Iliocostalis
# colli muscle" next to "...muscle.r"): it lies wholly on one side, so it takes that side's id.
sided_bases = {it['base'] for it in items if it['side'] in ('l', 'r')}
for it, (co, tri, tendon) in zip(items, raw):
    if it['side'] == 'c' and it['base'] in sided_bases and (co[:, 0].min() > 0.005 or co[:, 0].max() < -0.005):
        it['side'] = 'l' if co[:, 0].mean() > 0 else 'r'      # Blender: +x is the subject's left
        print('side from geometry:', it['base'], '->', it['side'])
for it, (co, tri, tendon) in zip(items, raw):  # 'tendon' = per-face material index
    if _os.environ.get('BXM_ONLY') and it['tissue'] != 'bone':
        print('DBG extract', it['obj'].name, co.min(0).round(3), co.max(0).round(3))
    it['id'] = slug(it['base']) + ('' if it['side'] == 'c' else '_' + it['side'])
    ob = make_object(it['id'], co, tri, tendon)
    clean(ob, 0 if it['tissue'] in ('bone', 'eye', 'skin') else (1 if it['tissue'] == 'connective' else 3))
    it['ob'] = ob
del raw
print('extracted + cleaned')

# ---------------------------------------------------------------- layers (ray-cast peeling)
rng = np.random.default_rng(7)


def build_bvh(objs):
    verts, polys, owners = [], [], []
    off = 0
    for k, it in objs:
        co, _, tri, _ = arrays(it['ob'])
        verts.extend(map(tuple, co))
        polys.extend(map(tuple, (tri + off)))
        owners.append((off, len(tri), k))
        off += len(co)
    poly_owner = np.concatenate([np.full(n, k) for _, n, k in owners]) if owners else np.zeros(0, int)
    return BVHTree.FromPolygons(verts, polys, all_triangles=True), poly_owner


def exposure(k, it, bvh, owner, n_samples=260):
    co, nrm, tri, _ = arrays(it['ob'])
    idx = rng.choice(len(co), size=min(n_samples, len(co)), replace=False)
    out, outward = 0, np.zeros(3)
    for i in idx:
        p, d = co[i], nrm[i]
        if not np.isfinite(d).all() or np.linalg.norm(d) < 0.5:
            continue
        origin = p + d * 6e-4
        escaped = False
        for _ in range(5):
            loc, _, pi, _ = bvh.ray_cast(origin, d, 2.0)
            if loc is None:
                escaped = True
                break
            if owner[pi] != k:
                break
            origin = np.array(loc) + d * 4e-4
        if escaped:
            out += 1
            outward += d
    frac = out / max(1, len(idx))
    return frac, outward


soft = [(k, it) for k, it in enumerate(items) if it['tissue'] in ('muscle', 'connective', 'skin')]
hard = [(k, it) for k, it in enumerate(items) if it['tissue'] in ('bone', 'eye')]
for _, it in soft + hard:
    co, _, tri, _ = arrays(it['ob'])
    it['area'] = float(tri_areas(co, tri).sum())
remaining = dict(soft)
for layer in range(1, 5):
    if not remaining:
        break
    bvh, owner = build_bvh(list(remaining.items()) + hard)
    assigned = []
    for k, it in remaining.items():
        frac, outward = exposure(k, it, bvh, owner)
        if layer == 1:
            it['outward'] = outward
            it['exposure'] = frac
        if frac >= 0.10 or frac * it['area'] >= 6e-4:
            it['layer'] = layer
            if np.linalg.norm(outward) > 0 and 'outward' in it and np.linalg.norm(it['outward']) == 0:
                it['outward'] = outward
            assigned.append(k)
    for k in assigned:
        remaining.pop(k)
    print(f'layer {layer}: {len(assigned)} structures, {len(remaining)} left')
for k, it in remaining.items():
    it['layer'] = 5
# a left/right pair sits at one depth: the peeling can split them by a layer where the two sides' meshes
# differ slightly, which would peel, bulk and decimate the two sides differently. Both take the deeper.
pair = {}
for _, it in soft:
    if it['side'] in ('l', 'r'):
        pair.setdefault((it['base'], it['tissue']), []).append(it)
for (base, _), its in pair.items():
    deep = max(it['layer'] for it in its)
    if len(its) == 2 and any(it['layer'] != deep for it in its):
        print('layer of %s: %s -> %d on both sides' % (base, '/'.join(str(it['layer']) for it in its), deep))
        for it in its:
            it['layer'] = deep
for _, it in hard:
    it['layer'] = 0
    it['exposure'] = 0.0

# ---------------------------------------------------------------- athlete bulk
# metres of thickening per group: a trained, athletic man (broad capped shoulders, full chest, wide lats,
# thick arms and thighs), not a bodybuilder. The atlas's donor is a slim adult.
BULK = {'chest': 0.024, 'shoulders': 0.026, 'traps': 0.021, 'lats': 0.023, 'upper_back': 0.012, 'rotator_cuff': 0.008,
        'serratus': 0.010, 'biceps': 0.020, 'triceps': 0.021, 'forearms': 0.012, 'abs': 0.014, 'obliques': 0.007,
        'lower_back': 0.011, 'glutes': 0.016, 'quads': 0.022, 'hamstrings': 0.017, 'adductors': 0.012, 'calves': 0.017,
        'shins': 0.007, 'neck': 0.0, 'deep_hip': 0.005}
BULK = {k: v * float(sys.argv[sys.argv.index('--bulk-scale') + 1]) if '--bulk-scale' in sys.argv else v for k, v in BULK.items()}
# thin straps barely thicken with training (a thick sartorius would cover the adductor longus)
BULK_BASE = {'Sartorius muscle': 0.007, 'Gracilis muscle': 0.007}


def bulk_of(it):
    return BULK_BASE.get(it['base'], BULK.get(group_of(it), 0.0))


def bulk_muscle(it, gain):
    """Thicken the muscle belly along its normals; attachments and tendons stay anchored."""
    me = it['ob'].data
    co, nrm, tri, tend = arrays(it['ob'])
    c = co.mean(0)
    X = co - c
    h = hint_for(it)
    if h is None:
        w_, V_ = np.linalg.eigh(X.T @ X)
        h = V_[:, 2]
    t = X @ h
    lo, hi = np.percentile(t, 1), np.percentile(t, 99)
    tn = np.clip((t - lo) / max(hi - lo, 1e-4), 0, 1)
    belly = np.sin(np.pi * tn) ** 0.6
    # displace along a heavily smoothed normal field: the scan's sculpted fibre noise makes raw
    # vertex normals jitter, which would crumple the surface
    ed = np.empty(len(me.edges) * 2, np.int64)
    me.edges.foreach_get('vertices', ed)
    E = ed.reshape(-1, 2)
    ns = unit(nrm.copy())
    for _ in range(28):
        acc = ns.copy()
        np.add.at(acc, E[:, 0], ns[E[:, 1]])
        np.add.at(acc, E[:, 1], ns[E[:, 0]])
        ns = unit(acc)
    nrm = ns
    out = it.get('outward', np.zeros(3))
    out = out / np.linalg.norm(out) if np.linalg.norm(out) > 1e-9 else np.zeros(3)
    facing = np.clip(0.35 + 0.65 * (nrm @ out), 0.15, 1.0) if out.any() else 0.6
    w = belly * facing
    tend = tend == 1
    if tend.any():
        tv = np.unique(tri[tend].ravel())
        w[tv] = 0
    disp = nrm * (gain * w)[:, None]
    new = (co + disp).astype(np.float32)
    me.vertices.foreach_set('co', new.ravel())
    me.update()


def group_of(it):
    b = it['base'].lower()
    for k, g in GROUPS:
        if k in b:
            return g
    return 'head'


def belly_weight(it, co):
    """0 at the muscle's two ends (its attachments), 1 over the belly, along its fibre direction."""
    X = co - co.mean(0)
    h = hint_for(it)
    if h is None:
        w_, V_ = np.linalg.eigh(X.T @ X)
        h = V_[:, 2]
    t = X @ h
    lo, hi = np.percentile(t, 1), np.percentile(t, 99)
    return np.sin(np.pi * np.clip((t - lo) / max(hi - lo, 1e-4), 0, 1)) ** 0.6


def athlete_bulk_field(items, cell=0.006, depth=0.03, sig_gain=0.015, sig_dir=0.010):
    """Athletic bulk as ONE smooth displacement field applied to every soft structure, instead of each
    muscle swelling along its own normals (which let a swollen belly push through the neighbour lying
    over it: the biceps through the front deltoid, the medial triceps through the long head, the
    intercostals through the pectoralis, so a tap there selected the wrong muscle).

    Every point moves away from the nearest bone by gain(p) * s(depth): s grows from 0 at the bone to
    1 at `depth` metres from it, so a deep muscle moves less than the one over it and every stack of
    muscles keeps its order (each muscle thickens, none overtakes another). gain(p) is the athletic
    bulk of the superficial muscles there (BULK by group, fading to 0 at their attachments), smoothed
    in space so that neighbours share it and no seam opens or folds between them. Bones stay put."""
    try:
        from scipy.spatial import cKDTree
        from scipy.ndimage import gaussian_filter, map_coordinates
    except ImportError:
        raise SystemExit('athlete bulk needs scipy (pip install scipy)')
    soft = [it for it in items if it['tissue'] in ('muscle', 'connective')]
    bones = [it for it in items if it['tissue'] == 'bone']
    bone_pts = np.vstack([arrays(it['ob'])[0] for it in bones])
    tree = cKDTree(bone_pts)
    data = {id(it): arrays(it['ob']) for it in soft}
    allco = np.vstack([d[0] for d in data.values()])
    lo, hi = allco.min(0) - 0.05, allco.max(0) + 0.05
    shape = tuple(np.ceil((hi - lo) / cell).astype(int) + 1)
    # gain: scattered from the bulked muscles' vertices (tendons and unbulked muscles add zeros)
    gsum = np.zeros(shape, np.float32)
    gw = np.zeros(shape, np.float32)
    wsum = np.zeros(shape, np.float32)
    for it in soft:
        co, nrm, tri, tend = data[id(it)]
        ijk = tuple(np.clip(np.round((co - lo) / cell).astype(int), 0, np.array(shape) - 1).T)
        np.add.at(wsum, ijk, 1.0)
        if it['tissue'] == 'muscle' and it.get('layer', 9) > 2:
            continue                       # deep muscles take the gain of the muscles over them
        g = 0.0
        if it['tissue'] == 'muscle':
            g = bulk_of(it) * (1.0 if it['layer'] == 1 else 0.55)
        val = np.full(len(co), g) * (belly_weight(it, co) if g > 0 else 1.0)
        if (tend == 1).any():
            val[np.unique(tri[tend == 1].ravel())] = 0.0     # tendons anchor the field
        np.add.at(gsum, ijk, val)
        np.add.at(gw, ijk, 1.0)
    s_g = sig_gain / cell
    gain = gaussian_filter(gsum, s_g) / np.maximum(gaussian_filter(gw, s_g), 1e-6)
    gain *= gaussian_filter(gw, s_g) > 1e-5
    # direction and depth: away from the nearest bone, on the grid cells that hold tissue
    occ = gaussian_filter(wsum, 2.0) > 1e-4
    cells = np.argwhere(occ)
    pts = lo + cells * cell
    d, j = tree.query(pts)
    u = (pts - bone_pts[j]) / np.maximum(d, 1e-6)[:, None]
    t = np.clip(d / depth, 0, 1)
    sd = (t * t * (3 - 2 * t))[:, None] * u
    V = np.zeros(shape + (3,), np.float32)
    V[tuple(cells.T)] = sd
    s_d = sig_dir / cell
    W = gaussian_filter(occ.astype(np.float32), s_d)
    V = np.stack([gaussian_filter(V[..., c], s_d) for c in range(3)], -1) / np.maximum(W, 1e-6)[..., None]
    moved = 0
    for it in soft:
        co, nrm, tri, tend = data[id(it)]
        q = ((co - lo) / cell).T
        gq = map_coordinates(gain, q, order=1, mode='nearest')
        vq = np.stack([map_coordinates(V[..., c], q, order=1, mode='nearest') for c in range(3)], -1)
        disp = vq * gq[:, None]
        me = it['ob'].data
        me.vertices.foreach_set('co', (co + disp).astype(np.float32).ravel())
        me.update()
        moved += 1
    print('athlete: bulk field applied to %d soft structures (grid %s, max %.1f mm)' % (moved, shape, 1000 * float(gain.max())))


if VARIANT == 'athlete':
    if '--legacy-bulk' in ARGS:                        # the earlier per-muscle swelling (kept for comparison)
        n_bulk = 0
        for it in items:
            if it['tissue'] != 'muscle' or it.get('layer', 9) > 2:
                continue
            g = bulk_of(it) * (1.0 if it['layer'] == 1 else 0.55)
            if g > 0:
                bulk_muscle(it, g)
                n_bulk += 1
        print('athlete: bulked', n_bulk, 'muscles (legacy)')
    else:
        athlete_bulk_field(items)

# ---------------------------------------------------------------- decimation
total = 0
for it in items:
    ob = it['ob']
    co, _, tri, _ = arrays(ob)
    area = it['area']
    tgt = TARGET_AREA[it['tissue']] if it['tissue'] in ('bone', 'eye', 'skin') else TARGET_AREA[it['layer']]
    want = max(80, int(area / tgt))
    if it.get('mesh_file'):
        want = len(tri)  # the sculpted head and eyes come at their final density; decimating would blur the material borders
    if len(tri) > want * 1.15:
        mod = ob.modifiers.new('dec', 'DECIMATE')
        mod.ratio = want / len(tri)
        mod.use_collapse_triangulate = True
        dg = bpy.context.evaluated_depsgraph_get()
        new = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
        ob.modifiers.remove(mod)
        old = ob.data
        ob.data = new
        bpy.data.meshes.remove(old)
    co, _, tri, _ = arrays(ob)
    total += len(tri)
print('total triangles after decimation', total)

# ---------------------------------------------------------------- fibre parameterisation
def fibre_uv(co, tri, it):
    """Return per-corner uv (T,3,2) following the muscle's fibre direction."""
    b = it['base'].lower()
    c = co.mean(0)
    X = co - c
    outward = it.get('outward', np.zeros(3))
    if np.linalg.norm(outward) < 1e-9:
        outward = np.array([c[0], c[1] - 0.0, 0.0])
        outward[2] = 0
        if np.linalg.norm(outward) < 1e-6:
            outward = np.array([0, -1.0, 0])
    outward = outward / np.linalg.norm(outward)
    if any(k in b for k in RADIAL_MODE):
        ax = unit(-outward)
        e1 = unit(np.cross(ax, [0, 0, 1.0]) if abs(ax[2]) < 0.9 else np.cross(ax, [1.0, 0, 0]))
        e2 = np.cross(ax, e1)
        d = X - np.outer(X @ ax, ax)
        r = np.linalg.norm(d, axis=1)
        th = np.arctan2(d @ e2, d @ e1)
        u = r / (K_BUNDLES * BUNDLE)
        nv_t = max(1, round(2 * math.pi * np.median(r) / L_TILE))
        v = th / (2 * math.pi) * nv_t
        return corner_uv(u, v, th, tri, wrap_v=nv_t)
    if any(k in b for k in HEIGHT_MODE):
        z = co[:, 2]
        th = np.arctan2(X[:, 1], X[:, 0])
        rr = np.median(np.linalg.norm(X[:, :2], axis=1))
        nv_t = max(1, round(2 * math.pi * rr / L_TILE))
        u = (z - z.min()) / (K_BUNDLES * BUNDLE)
        v = th / (2 * math.pi) * nv_t
        return corner_uv(u, v, th, tri, wrap_v=nv_t)

    h = hint_for(it)
    if h is None:
        w, V = np.linalg.eigh(X.T @ X)
        a = V[:, 2]
    else:
        a = h
    t = X @ a
    lo, hi = np.percentile(t, 0.5), np.percentile(t, 99.5)
    length = max(hi - lo, 1e-3)
    nb = int(np.clip(length / 0.018, 6, 28))
    edges = np.linspace(lo, hi, nb + 1)
    centres = np.zeros((nb, 3))
    have = np.zeros(nb, bool)
    for k in range(nb):
        m = (t >= edges[k]) & (t <= edges[k + 1])
        if m.sum() >= 3:
            centres[k] = co[m].mean(0); have[k] = True
    if have.sum() < 2:
        centres[:] = c + np.outer((edges[:-1] + edges[1:]) / 2, a); have[:] = True
    idx = np.arange(nb)
    for dim in range(3):
        centres[:, dim] = np.interp(idx, idx[have], centres[have, dim])
    for _ in range(2):
        centres[1:-1] = 0.25 * centres[:-2] + 0.5 * centres[1:-1] + 0.25 * centres[2:]
    T = unit(np.gradient(centres, axis=0))
    # frames: N points outward (seam goes to the hidden inner side)
    N = np.zeros_like(T)
    for k in range(nb):
        n = outward - T[k] * (outward @ T[k])
        if np.linalg.norm(n) < 1e-6:
            n = np.cross(T[k], [0, 0, 1.0])
        N[k] = n / np.linalg.norm(n)
    Bv = np.cross(T, N)
    # arclength along centreline
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(centres, axis=0), axis=1))]
    tb = np.clip((t - lo) / length * (nb - 1), 0, nb - 1)
    i0 = np.floor(tb).astype(int); i1 = np.minimum(i0 + 1, nb - 1); w1 = tb - i0
    s_along = seg[i0] * (1 - w1) + seg[i1] * w1

    # ---- flat sheets (pecs, lats, traps, obliques…): lateral coordinate across the sheet
    lam = np.linalg.eigvalsh(X.T @ X / len(X))
    flat = math.sqrt(max(lam[0], 0) / max(lam[1], 1e-12)) < 0.38
    if flat:
        w_, V_ = np.linalg.eigh(X.T @ X)
        n_sheet = V_[:, 0]
        W = np.cross(T, n_sheet)
        W = unit(W - T * (W * T).sum(1, keepdims=True))
        for k in range(1, nb):  # keep a consistent sign along the centreline
            if W[k] @ W[k - 1] < 0:
                W[k] = -W[k]
        lat0 = ((co - centres[i0]) * W[i0]).sum(1)
        lat1 = ((co - centres[i1]) * W[i1]).sum(1)
        lat = lat0 * (1 - w1) + lat1 * w1
        lo_b = np.zeros(nb); hi_b = np.zeros(nb)
        for k in range(nb):
            m = np.abs(tb - k) <= 1.0
            if m.sum() < 4:
                m = np.ones(len(co), bool)
            lo_b[k], hi_b[k] = np.percentile(lat[m], 1), np.percentile(lat[m], 99)
        lo_v = lo_b[i0] * (1 - w1) + lo_b[i1] * w1
        hi_v = hi_b[i0] * (1 - w1) + hi_b[i1] * w1
        width = np.maximum(hi_b - lo_b, 1e-3)
        n_ref = max(1, int(round(np.percentile(width, 70) / (K_BUNDLES * BUNDLE))))
        frac = np.clip((lat - lo_v) / np.maximum(hi_v - lo_v, 1e-4), -0.05, 1.05)
        u = frac * n_ref
        v = s_along / L_TILE
        return np.stack([u[tri], v[tri]], -1)

    # per-bin cross-section perimeter maps theta -> normalised arc length
    nang = 72
    angs = np.linspace(-math.pi, math.pi, nang + 1)
    perim = np.zeros(nb)
    cum = np.zeros((nb, nang + 1))
    thetas = []
    for k in range(nb):
        d = co - centres[k]
        d = d - np.outer(d @ T[k], T[k])
        th = np.arctan2(d @ Bv[k], d @ N[k])
        thetas.append(th)
        m = np.abs(tb - k) <= 1.0
        if m.sum() < 6:
            m = np.ones(len(co), bool)
        r = np.linalg.norm(d[m], axis=1)
        a_bin = np.clip(((th[m] + math.pi) / (2 * math.pi) * nang).astype(int), 0, nang - 1)
        rad = np.zeros(nang); cnt = np.zeros(nang)
        np.add.at(rad, a_bin, r); np.add.at(cnt, a_bin, 1)
        ok = cnt > 0
        if ok.sum() < 3:
            rad[:] = r.mean() if len(r) else 0.01
        else:
            rad = rad / np.maximum(cnt, 1)
            mid = (angs[:-1] + angs[1:]) / 2
            rad = np.interp(mid, mid[ok], rad[ok], period=2 * math.pi)
        mid = (angs[:-1] + angs[1:]) / 2
        pts = np.stack([np.cos(mid) * rad, np.sin(mid) * rad], 1)
        pts = np.vstack([pts, pts[:1]])
        segl = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        cum_k = np.r_[0, np.cumsum(segl)]  # at mid points shifted; good enough
        perim[k] = cum_k[-1]
        cum[k] = cum_k / max(cum_k[-1], 1e-9)
    n_ref = max(1, int(round(np.percentile(perim, 75) / (K_BUNDLES * BUNDLE))))
    th0 = np.stack(thetas)[i0, np.arange(len(co))]
    th1 = np.stack(thetas)[i1, np.arange(len(co))]
    f0 = np.array([np.interp(th0[j], angs, cum[i0[j]]) for j in range(len(co))])
    f1 = np.array([np.interp(th1[j], angs, cum[i1[j]]) for j in range(len(co))])
    # blend across bins (avoid blending across the seam)
    jump = np.abs(f0 - f1) > 0.5
    f1 = np.where(jump & (f1 < f0), f1 + 1, np.where(jump & (f1 > f0), f1 - 1, f1))
    frac = f0 * (1 - w1) + f1 * w1
    u = frac * n_ref
    v = s_along / L_TILE
    return corner_uv(u, v, frac * 2 * math.pi - math.pi, tri, wrap_u=n_ref)


def corner_uv(u, v, ang, tri, wrap_u=None, wrap_v=None):
    U = u[tri].copy(); Vv = v[tri].copy(); A = ang[tri]
    span = A.max(1) - A.min(1)
    seam = span > math.pi
    lowm = seam[:, None] & (A < 0)
    if wrap_u:
        U[lowm] += wrap_u
    if wrap_v:
        Vv[lowm] += wrap_v
    return np.stack([U, Vv], -1)


# ---------------------------------------------------------------- tangents + vertex welding
def oct_encode(n):
    n = n / np.maximum(np.abs(n).sum(1, keepdims=True), 1e-12)
    xy = n[:, :2].copy()
    neg = n[:, 2] < 0
    xy[neg] = (1 - np.abs(xy[neg][:, ::-1])) * np.where(xy[neg] >= 0, 1, -1)
    return np.clip(np.round(xy * 32767), -32767, 32767).astype(np.int16)


def to_yup(p):
    return np.stack([p[:, 0], p[:, 2], -p[:, 1]], 1)


meshes = []
for it in items:
    co, nrm, tri, tend = arrays(it['ob'])
    if len(tri) == 0:
        continue
    order = np.argsort(tend, kind='stable')
    tri, tend = tri[order], tend[order]
    names = it.get('mat_names') or ['muscle' if it['tissue'] == 'muscle' else it['tissue'], 'tendon']
    if it['tissue'] in ('muscle', 'connective'):
        cuv = fibre_uv(co, tri, it)
    else:
        cuv = np.zeros((len(tri), 3, 2))
    # weld corners into unique vertices (position index + uv)
    corners_v = tri.reshape(-1)
    corners_uv = cuv.reshape(-1, 2)
    key = np.concatenate([corners_v[:, None].astype(np.float64), np.round(corners_uv * 4096)], 1)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    vid = uniq[:, 0].astype(int)
    P = co[vid]; Nn = unit(nrm[vid])
    UV = np.zeros((len(uniq), 2)); UV[inv] = corners_uv
    I = inv.reshape(-1, 3)
    # tangents
    p0, p1, p2 = P[I[:, 0]], P[I[:, 1]], P[I[:, 2]]
    w0, w1, w2 = UV[I[:, 0]], UV[I[:, 1]], UV[I[:, 2]]
    e1, e2 = p1 - p0, p2 - p0
    d1, d2 = w1 - w0, w2 - w0
    r = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    r = np.where(np.abs(r) < 1e-12, 1e-12, r)
    sdir = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / r[:, None]
    tdir = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) / r[:, None]
    Tacc = np.zeros_like(P); Bacc = np.zeros_like(P)
    for j in range(3):
        np.add.at(Tacc, I[:, j], sdir); np.add.at(Bacc, I[:, j], tdir)
    Tg = Tacc - Nn * (Tacc * Nn).sum(1, keepdims=True)
    bad = np.linalg.norm(Tg, axis=1) < 1e-12
    Tg[bad] = np.cross(Nn[bad], [0, 0, 1.0]) + 1e-6
    Tg = unit(Tg)
    sign = np.where((np.cross(Nn, Tg) * Bacc).sum(1) < 0, -1.0, 1.0)
    sub = []
    start = 0
    for k in sorted(set(tend.tolist())):
        n = int((tend == k).sum())
        sub.append((names[k] if k < len(names) else names[0], start * 3, n * 3))
        start += n
    meshes.append(dict(it=it, P=to_yup(P), N=to_yup(Nn), UV=UV, T=to_yup(Tg), S=sign, I=I, sub=sub))
print('meshes', len(meshes), 'tris', sum(len(m['I']) for m in meshes), 'verts', sum(len(m['P']) for m in meshes))

# ---------------------------------------------------------------- write binary pack
import os
os.makedirs(OUT, exist_ok=True)
allP = np.concatenate([m['P'] for m in meshes])
bmin, bmax = allP.min(0) - 1e-4, allP.max(0) + 1e-4
ext = bmax - bmin
blob = bytearray()


def put(arr):
    while len(blob) % 4:
        blob.append(0)
    off = len(blob)
    blob.extend(arr.tobytes())
    return off


records = []
for m in meshes:
    q = np.clip(np.round((m['P'] - bmin) / ext * 65535), 0, 65535).astype('<u2')
    n = oct_encode(m['N']).astype('<i2')
    uv = m['UV'].astype('<f2')
    tg = np.concatenate([oct_encode(m['T']).astype('<i2'), np.where(m['S'] < 0, -1, 1).astype('<i2')[:, None]], 1)
    idx_t = '<u2' if len(m['P']) <= 65535 else '<u4'
    I = m['I'].astype(idx_t)
    rec = dict(id=m['it']['id'], vertexCount=int(len(m['P'])), indexCount=int(I.size), index32=idx_t == '<u4',
               positions=put(q), normals=put(n), uvs=put(uv), tangents=put(tg), indices=put(I),
               submeshes=[dict(material=s, start=int(a), count=int(c)) for s, a, c in m['sub']])
    records.append(rec)
header = dict(format='BXM', version=1, bounds=dict(min=bmin.round(6).tolist(), max=bmax.round(6).tolist()),
              upAxis='y', frontAxis='+z', units='m', meshes=records,
              fibre=dict(bundlesPerTile=K_BUNDLES, bundleWidth=BUNDLE, tileLength=L_TILE))
hj = json.dumps(header, separators=(',', ':')).encode()
pad = (-(8 + len(hj))) % 4
with open(os.path.join(OUT, 'body.bxm'), 'wb') as f:
    f.write(b'BXM1')
    f.write(struct.pack('<I', len(hj) + pad))
    f.write(hj + b' ' * pad)
    f.write(bytes(blob))
print('wrote body.bxm', (8 + len(hj) + pad + len(blob)) / 1e6, 'MB')

# ---------------------------------------------------------------- catalog
def definition(base):
    t = bpy.data.texts.get(base) or bpy.data.texts.get(base.strip('()'))
    if not t:
        return None
    s = t.as_string()
    s = s.split('== ')[0]
    lines = [l.strip() for l in s.split('\n') if l.strip()]
    if lines and lines[0].upper() == lines[0]:
        lines = lines[1:]
    txt = ' '.join(lines)
    txt = re.sub(r'\s+', ' ', txt).strip()
    if len(txt) > 700:
        cut = txt[:700].rfind('. ')
        txt = txt[:cut + 1] if cut > 200 else txt[:700] + '…'
    return txt or None


structures, definitions = [], {}
for m in meshes:
    it = m['it']
    P = m['P']
    lo, hi = P.min(0), P.max(0)
    ctr = (lo + hi) / 2
    structures.append(dict(
        id=it['id'], name=display_name(it['base']), latin=None, base=it['base'], side=it['side'],
        tissue=it['tissue'], group=group_for(it), layer=int(it.get('layer', 0)),
        exposure=round(float(it.get('exposure', 0)), 3), function=it['func'],
        center=ctr.round(4).tolist(), radius=round(float(np.linalg.norm(hi - lo) / 2), 4),
        min=lo.round(4).tolist(), max=hi.round(4).tolist(), triangles=int(len(m['I']))))
    if it['tissue'] in ('muscle', 'connective') and it['base'] not in definitions:
        d = definition(it['base'])
        if d:
            definitions[it['base']] = d
catalog = dict(
    source='Z-Anatomy (BodyParts3D-derived), CC BY-SA 4.0; definitions adapted from Wikipedia, CC BY-SA',
    attribution=['BodyParts3D - The Database Center for Life Science - CC-BY-SA 2.1 Japan',
                 'Z-Anatomy - The libre 3D atlas of anatomy - CC-BY-SA 4.0',
                 'Wikipedia - CC-BY-SA 3.0 (definitions)'],
    bounds=header['bounds'], structures=structures, definitions=definitions)
with open(os.path.join(OUT, 'catalog.json'), 'w') as f:
    json.dump(catalog, f, ensure_ascii=False, separators=(',', ':'))
from collections import Counter
print('layers', Counter(s['layer'] for s in structures if s['tissue'] == 'muscle'))
print('groups', Counter(s['group'] for s in structures))
print('definitions', len(definitions))
