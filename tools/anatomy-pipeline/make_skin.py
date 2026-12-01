"""
Builds the skin-covered BodyX character for the interactive 3D views, from the anatomy itself, so
skin, muscles and head share one geometry and one coordinate system.

1. Skin. Every structure of the athlete pack (muscles, tendons, bones) plus the head's neck is
   voxel-unioned (OpenVDB, Blender's voxel remesh); the outer shell is kept, decimated, smoothed into
   skin over the muscles (Taubin, volume-preserving) and offset 1.5 mm outwards. Its top tucks under
   the head's neck.
2. Patches. Each skin vertex takes the training target and side of the anatomical muscle right under
   it, and the skin is split into one mesh per target and side (skin_biceps_l, ...), plus skin_body
   for areas over bone, hands and feet. The apps hide patches to open local cutaways over the real
   muscle meshes.
3. Head. The sculpted head (make_head.py: face, brows, lash line, neck, eyes) with the real-time
   curl locks merged into its hair submesh.
4. Muscles. Every structure keeps its id, name, side, layer and fibre UVs; geometry is decimated
   for phones (--lod). The obliques' aponeurosis over the rectus is tucked behind it so the abs show
   (same as the studio renders).

  python make_skin.py -- <full body_athlete.bxm> <catalog_athlete.json> <content.json> <head_dir> <out_dir>
                         [--voxel 0.0045] [--skin-tris 110000] [--lod 0.5] [--head-ratio 0.5]
Writes out/body_athlete.bxm and out/catalog_athlete.json.
"""
import sys, os, json, time
import numpy as np
import bpy
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bxm_py
import neck_fit
from regions import Regions, SPLITS

argv = sys.argv[sys.argv.index('--') + 1:]
BXM, CATALOG, CONTENT, HEAD, OUT = argv[:5]


def opt(name, default):
    return type(default)(argv[argv.index('--' + name) + 1]) if '--' + name in argv else default


VOXEL = opt('voxel', 0.0045)
SKIN_TRIS = opt('skin-tris', 110000)
LOD = opt('lod', 0.5)
HEAD_RATIO = opt('head-ratio', 0.5)
BODY = opt('body', '')       # make_body.py output: the MakeHuman body skin, welded to the head
if BODY:
    HEAD_RATIO = 1.0         # the body is welded to the full-resolution head's rim
OFFSET = 0.0022          # skin + a thin fat layer over the muscles
SMOOTH = opt('smooth', 30)   # softer transitions between muscle groups (no carved grooves)


def zl(z):
    # a height on the original anatomy -> the same place after the neck fit (neck_fit.py)
    return float(neck_fit.lift(np.array([[0.0, 0.0, z]]))[0, 2])


NECK_TOP = zl(1.475)        # the skin ends here (Y-up metres); the head's own neck covers above
os.makedirs(OUT, exist_ok=True)
T0 = time.time()


def log(*a):
    print('[%5.1fs]' % (time.time() - T0), *a, flush=True)


def to_bl(p):
    return np.stack([p[:, 0], -p[:, 2], p[:, 1]], 1)


def from_bl(b):
    return np.stack([b[:, 0], b[:, 2], -b[:, 1]], 1)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-12)


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def mesh_object(name, co, tri, uv=None, mat=None):
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(co))
    me.vertices.foreach_set('co', co.astype(np.float32).ravel())
    me.loops.add(len(tri) * 3)
    me.loops.foreach_set('vertex_index', tri.astype(np.int32).ravel())
    me.polygons.add(len(tri))
    me.polygons.foreach_set('loop_start', np.arange(0, len(tri) * 3, 3, dtype=np.int32))
    if mat is not None:
        me.polygons.foreach_set('material_index', mat.astype(np.int32))
    if uv is not None:
        layer = me.uv_layers.new(name='UVMap')
        layer.data.foreach_set('uv', uv.astype(np.float32).ravel())     # per loop
    me.update()
    me.validate()
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


def evaluated(ob, want_uv=False):
    dg = bpy.context.evaluated_depsgraph_get()
    eo = ob.evaluated_get(dg)
    me = eo.to_mesh()
    me.calc_loop_triangles()
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', co)
    lt = me.loop_triangles
    tri = np.empty(len(lt) * 3, np.int64)
    lt.foreach_get('vertices', tri)
    mat = np.empty(len(lt), np.int64)
    lt.foreach_get('material_index', mat)
    uv = None
    if want_uv and me.uv_layers:
        loops = np.empty(len(lt) * 3, np.int64)
        lt.foreach_get('loops', loops)
        luv = np.empty(len(me.loops) * 2)
        me.uv_layers[0].data.foreach_get('uv', luv)
        uv = luv.reshape(-1, 2)[loops].reshape(-1, 3, 2)
    eo.to_mesh_clear()
    return co.reshape(-1, 3), tri.reshape(-1, 3), mat, uv


def decimate(ob, ratio):
    if ratio >= 0.999:
        return
    m = ob.modifiers.new('dec', 'DECIMATE')
    m.ratio = ratio
    m.use_collapse_triangulate = True


def components(n, tri):
    """Connected components (vectorised union-find with pointer jumping)."""
    e = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]]])
    parent = np.arange(n)
    while True:
        pa, pb = parent[e[:, 0]], parent[e[:, 1]]
        lo, hi = np.minimum(pa, pb), np.maximum(pa, pb)
        before = parent.copy()
        np.minimum.at(parent, hi, lo)
        for _ in range(8):
            parent = parent[parent]
        if np.array_equal(parent, before):
            return parent


def edges_of(tri, n):
    e = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    e = np.vstack([e, e[:, ::-1]])
    deg = np.bincount(e[:, 0], minlength=n).astype(float)
    return e, deg


def taubin(P, e, deg, it, lam=0.5, mu=-0.53, w=None):
    for _ in range(it):
        for f in (lam, mu):
            acc = np.zeros_like(P)
            np.add.at(acc, e[:, 0], P[e[:, 1]])
            d = acc / np.maximum(deg, 1)[:, None] - P
            P = P + (f if w is None else f * w[:, None]) * d
    return P


def read_obj(path, with_uv=False):
    vs, vts, fs, fts, mi, names = [], [], [], [], [], []
    cur = 0
    for line in open(path):
        if line.startswith('v '):
            vs.append([float(x) for x in line.split()[1:4]])
        elif line.startswith('vt '):
            vts.append([float(x) for x in line.split()[1:3]])
        elif line.startswith('usemtl '):
            n = line.split()[1]
            if n not in names:
                names.append(n)
            cur = names.index(n)
        elif line.startswith('f '):
            toks = line.split()[1:4]
            fs.append([int(t.split('/')[0]) - 1 for t in toks])
            fts.append([int(t.split('/')[1]) - 1 if t.count('/') else 0 for t in toks])
            mi.append(cur)
    out = (np.array(vs), np.array(fs, np.int64), np.array(mi, np.int64), names)
    if with_uv:
        vt = np.array(vts) if vts else np.zeros((1, 2))
        return out + (vt[np.array(fts, np.int64)],)
    return out


# ---------------------------------------------------------------- inputs
hdr, meshes = bxm_py.read(BXM)
catalog = json.load(open(CATALOG))
structs = {s['id']: s for s in catalog['structures']}
regions = Regions(json.load(open(CONTENT)))
body_ids = [k for k in meshes if k in structs and structs[k]['tissue'] not in ('skin', 'eye')]
log('anatomy', len(body_ids), 'structures')

# abs: tuck the obliques' aponeurosis behind the rectus (Blender coordinates, +y is into the body)
bl_pos = {}
for k in body_ids:
    co = to_bl(meshes[k]['positions'])
    s = structs[k]
    if s['base'] in SPLITS:
        box = SPLITS[s['base']][1](co)
        ax = np.abs(co[:, 0])
        co = co.copy()
        co[:, 1] += 0.011 * np.clip((0.080 - ax) / 0.016, 0, 1) ** 1.5 * box
    bl_pos[k] = neck_fit.lift(co)       # the athlete's long neck: the anatomy stretches with the head (make_head.py)

hco, htri, hmi, hnames, htuv = read_obj(os.path.join(HEAD, 'head_skin.obj'), with_uv=True)   # Blender coordinates

def smart_uv(co_, tri_, margin=0.003):
    ob = mesh_object('uv', co_, tri_)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=margin)
    bpy.ops.object.mode_set(mode='OBJECT')
    luv = np.empty(len(ob.data.loops) * 2)
    ob.data.uv_layers[0].data.foreach_get('uv', luv)
    ob.select_set(False)
    return luv.reshape(-1, 3, 2)          # mesh_object writes one loop per triangle corner, in order


if not BODY:
    # ---------------------------------------------------------------- 1. skin envelope
    parts_co, parts_tri, off = [], [], 0
    for k in body_ids:
        parts_co.append(bl_pos[k])
        parts_tri.append(meshes[k]['indices'] + off)
        off += len(bl_pos[k])
    neck = np.all(hco[htri][:, :, 2] < zl(1.53), axis=1)    # the head's neck fills the top of the envelope
    parts_co.append(hco)
    parts_tri.append(htri[neck] + off)
    U = mesh_object('union', np.vstack(parts_co), np.vstack(parts_tri))
    rm = U.modifiers.new('remesh', 'REMESH')
    rm.mode = 'VOXEL'
    rm.voxel_size = VOXEL
    rm.adaptivity = 0.0
    co, tri, _, _ = evaluated(U)
    log('voxel union', len(co), 'verts', len(tri), 'tris')
    lab = components(len(co), tri)
    big = np.bincount(lab).argmax()
    keep_v = lab == big
    keep_f = keep_v[tri[:, 0]]
    remap = -np.ones(len(co), int)
    remap[keep_v] = np.arange(keep_v.sum())
    co, tri = co[keep_v], remap[tri[keep_f]]
    log('outer shell', len(co), 'verts (dropped', int((~keep_v).sum()), 'inner-void verts)')
    E = mesh_object('envelope', co, tri)
    decimate(E, SKIN_TRIS * 1.15 / len(tri))
    co, tri, _, _ = evaluated(E)
    e, deg = edges_of(tri, len(co))
    co = taubin(co, e, deg, SMOOTH)
    N = bxm_py.vertex_normals(co, tri)
    # no fat-layer offset where the body skin meets the head's own neck
    co = co + N * (OFFSET * (1 - np.clip((co[:, 2] - zl(1.425)) / (zl(1.465) - zl(1.425)), 0, 1)))[:, None]
    # ---------------------------------------------------------------- head / body join at the neck
    # The sculpted head's neck (MakeHuman: Adam's apple, smooth sculpted form, continuous with the jaw) is
    # the visible neck. The anatomy's envelope is a little thicker and runs in a trench down the throat
    # (nothing in the anatomy fills the space in front of the windpipe), so: inflate the head's neck to the
    # envelope's size with the trench closed (at most 2 cm), drop the body skin wherever it lies inside
    # that neck, and let what stays outside (trapezius, clavicles) meet it along a natural crease. Under
    # the jaw nothing overlaps: the neck and the face are one mesh. The inflated head is written next to
    # the pack (head_skin.obj) for the studio renderer.
    from mathutils.bvhtree import BVHTree
    L3h = json.load(open(os.path.join(HEAD, 'face_landmarks3d.json')))
    chin = np.array(L3h['chin'])


    def jaw_line(P_):
        return chin[2] - 0.004 + (P_[:, 1] - chin[1]) * 0.45


    def smooth01(t):
        t = np.clip(t, 0, 1)
        return t * t * (3 - 2 * t)


    bvh_e = BVHTree.FromPolygons(co.tolist(), tri.tolist())
    Z_BASE = zl(1.400)                                       # the head's neck ends here (its lower rim)
    neck_h = hco[(hco[:, 2] < jaw_line(hco) - 0.005)]


    def neck_centre(z):
        sl = neck_h[np.abs(neck_h[:, 2] - z) < 0.004]
        if len(sl) < 20:
            return None
        return (sl[:, :2].min(0) + sl[:, :2].max(0)) / 2


    def ray_r(bvh, c2, z, th):
        hit = bvh.ray_cast((c2[0], c2[1], z), (np.cos(th), np.sin(th), 0.0), 0.25)
        return hit[3] if hit[0] is not None else None


    w_neck = smooth01((jaw_line(hco) - hco[:, 2]) / 0.02) * smooth01((hco[:, 2] - Z_BASE) / 0.01)
    grow = np.zeros(len(hco))
    dirs = np.zeros((len(hco), 2))
    cache = {}
    for i in np.nonzero(w_neck > 0)[0]:
        zq = round(float(hco[i, 2]), 3)
        if zq not in cache:
            cache[zq] = neck_centre(zq)
        c2 = cache[zq]
        if c2 is None:
            continue
        d2 = hco[i, :2] - c2
        r_h = float(np.linalg.norm(d2))
        if r_h < 1e-4:
            continue
        th = np.arctan2(d2[1], d2[0])
        rs = [ray_r(bvh_e, c2, hco[i, 2], th + np.radians(k)) for k in (-20, -10, 0, 10, 20)]
        rs = [r for r in rs if r is not None]
        if not rs:
            continue
        r_t = max(rs) + 0.0015                               # trench closed, just outside the envelope
        grow[i] = np.clip(r_t - r_h, 0, 0.020)
        dirs[i] = d2 / r_h
    eh, dh_ = edges_of(htri, len(hco))
    for _ in range(8):                                        # an even inflation, no lumps
        acc = np.zeros(len(hco))
        np.add.at(acc, eh[:, 0], grow[eh[:, 1]])
        grow = np.where(w_neck > 0, 0.5 * grow + 0.5 * acc / np.maximum(dh_, 1), grow)
    hco[:, :2] += dirs * (grow * w_neck)[:, None]
    log('neck join: head neck inflated on', int((w_neck > 0).sum()), 'verts, mean %.1f mm' % (1000 * (grow * w_neck)[w_neck > 0].mean()))
    vi_ = 0
    with open(os.path.join(OUT, 'head_skin.obj'), 'w') as fo:
        for line in open(os.path.join(HEAD, 'head_skin.obj')):
            if line.startswith('v '):
                fo.write('v %.6f %.6f %.6f\n' % tuple(hco[vi_]))
                vi_ += 1
            else:
                fo.write(line)

    # body skin inside the (inflated) neck, or lying on the face above the jaw line, goes
    bvh_h = BVHTree.FromPolygons(hco.tolist(), htri.tolist())
    neck_h = hco[(hco[:, 2] < jaw_line(hco) - 0.005)]
    cache = {}
    inside = np.zeros(len(co), bool)
    r_gap = np.full(len(co), 1.0)                            # how far outside the neck surface (m)
    zj = jaw_line(co)
    for i in np.nonzero((co[:, 2] > Z_BASE + 0.012) & (co[:, 2] < zj + 0.01))[0]:      # overlap the neck's rim
        zq = round(float(co[i, 2]), 3)
        if zq not in cache:
            cache[zq] = neck_centre(zq)
        c2 = cache[zq]
        if c2 is None:
            continue
        d2 = co[i, :2] - c2
        r_v = float(np.linalg.norm(d2))
        r_n = ray_r(bvh_h, c2, co[i, 2], np.arctan2(d2[1], d2[0]))
        if r_n is None:
            continue
        r_gap[i] = r_v - r_n
        inside[i] = r_v < r_n + 0.0008
    on_face = np.zeros(len(co), bool)
    for i in np.nonzero(co[:, 2] > zj - 0.01)[0]:
        loc, nrm, _, dist_ = bvh_h.find_nearest(co[i].tolist())
        if loc is not None and dist_ < 0.012 and float((co[i] - np.array(loc)) @ np.array(nrm)) < 0.0015:
            on_face[i] = True
    # no speckles: a vertex only goes with most of its neighbours (single dropped vertices punch holes)
    e_all, deg_all = edges_of(tri, len(co))
    for _ in range(2):
        nb_in = np.bincount(e_all[:, 0], weights=inside[e_all[:, 1]].astype(float), minlength=len(co))
        inside = inside & (nb_in >= 0.6 * deg_all)
    top = (co[:, 2] > NECK_TOP) | inside | on_face
    log('neck join: body skin dropped inside the neck on', int(inside.sum()), 'verts, under the face on', int(on_face.sum()))
    # the cut edge lands on the neck: snap the edge ring onto it so the trapezius meets the neck in a crease
    cut_f = np.any(top[tri], axis=1)
    ring1 = np.zeros(len(co), bool)
    ring1[np.unique(tri[cut_f])] = True
    ring1 &= ~top & (r_gap < 0.012)
    co_before = co.copy()
    fn_before = np.cross(co[tri[:, 1]] - co[tri[:, 0]], co[tri[:, 2]] - co[tri[:, 0]])
    for ring, f_ in ((ring1, 1.0),):
        for i in np.nonzero(ring)[0]:
            zq = round(float(co[i, 2]), 3)
            c2 = cache.get(zq)
            if c2 is None:
                continue
            d2 = co[i, :2] - c2
            r_v = float(np.linalg.norm(d2))
            # just under the neck's surface: the edge always hides, also under the phones' lighter head mesh
            co[i, :2] = c2 + d2 / max(r_v, 1e-9) * (r_v - f_ * (r_gap[i] + 0.0008))
    # snapping must not fold a triangle over (it shows as a black sliver): put back what flipped
    for _ in range(3):
        fn_now = np.cross(co[tri[:, 1]] - co[tri[:, 0]], co[tri[:, 2]] - co[tri[:, 0]])
        flip = np.einsum('ij,ij->i', fn_now, fn_before) <= 0.2 * np.linalg.norm(fn_now, axis=1) * np.linalg.norm(fn_before, axis=1)
        if not flip.any():
            break
        back = np.unique(tri[flip & ~np.any(top[tri], axis=1)])
        co[back] = co_before[back]
    # the jugular notch: the anatomy leaves a deep pit between the clavicle heads; keep it a shallow notch
    pit = (np.abs(co[:, 0]) < 0.03) & (co[:, 1] < 0) & (co[:, 2] > zl(1.355)) & (co[:, 2] < Z_BASE + 0.035)
    if pit.any():
        ref_ = (np.abs(co[:, 0]) > 0.03) & (np.abs(co[:, 0]) < 0.045) & (co[:, 1] < 0)
        for i in np.nonzero(pit)[0]:
            rr = ref_ & (np.abs(co[:, 2] - co[i, 2]) < 0.006)
            if rr.sum() < 2:
                continue
            y_ref = float(np.median(co[rr, 1]))
            lim = y_ref + 0.002 + 0.004 * (1 - (abs(co[i, 0]) / 0.03) ** 2)
            if co[i, 1] > lim:
                co[i, 1] = lim
    log('neck join: edge ring', int(ring1.sum()), 'notch verts', int(pit.sum()))
    f_keep = ~np.any(top[tri], axis=1)
    used = np.unique(tri[f_keep])
    remap = -np.ones(len(co), int)
    remap[used] = np.arange(len(used))
    co, tri = co[used], remap[tri[f_keep]]
    N = bxm_py.vertex_normals(co, tri)


    def front_point(x, z, rx=0.03, rz=0.03):
        sel = np.nonzero((np.abs(co[:, 0] - x) < rx) & (np.abs(co[:, 2] - z) < rz) & (co[:, 1] < 0))[0]
        d = (co[sel, 0] - x) ** 2 + (co[sel, 2] - z) ** 2
        near = sel[d < np.percentile(d, 25)]
        return co[near[np.argmin(co[near, 1])]]


    # navel and nipples: small, real details the anatomy does not model
    LANDMARKS = {'navel': front_point(0.0, 1.07, 0.02, 0.04)}
    for sgn, nm in ((1, 'nipple_l'), (-1, 'nipple_r')):
        LANDMARKS[nm] = front_point(sgn * 0.098, 1.292)
    disp = np.zeros(len(co))
    r = np.linalg.norm(co - LANDMARKS['navel'], axis=1)
    disp += -0.0065 * np.exp(-(r / 0.0055) ** 2) + 0.0010 * np.exp(-((r - 0.0095) / 0.004) ** 2)
    for nm in ('nipple_l', 'nipple_r'):
        r = np.linalg.norm(co - LANDMARKS[nm], axis=1)
        disp += 0.0007 * np.exp(-(r / 0.012) ** 2) + 0.0020 * np.exp(-(r / 0.0032) ** 2)
    co = co + N * disp[:, None]
    N = bxm_py.vertex_normals(co, tri)
    log('skin', len(co), 'verts', len(tri), 'tris')


    skin_tuv = smart_uv(co, tri)
    log('skin UVs unwrapped')
else:
    # ------------------------------------------------------------ 1b. the MakeHuman body (make_body.py)
    co, tri, _, _, skin_tuv = read_obj(os.path.join(BODY, 'body_skin.obj'), with_uv=True)
    LANDMARKS = {k: np.array(v) for k, v in json.load(open(os.path.join(BODY, 'body_landmarks.json'))).items()}
    N = bxm_py.vertex_normals(co, tri)
    seam = np.load(os.path.join(BODY, 'body_seam.npz'))
    N[seam['idx']] = seam['normals']               # the seam takes the head's normals: no shading crease
    import shutil
    shutil.copy(os.path.join(HEAD, 'head_skin.obj'), os.path.join(OUT, 'head_skin.obj'))
    log('skin: the MakeHuman body', len(co), 'verts', len(tri), 'tris, MakeHuman UVs')


# ---------------------------------------------------------------- 2. patches: the muscle under each skin vertex
pts, labs, owners = [], [], []
for k in body_ids:
    s = structs[k]
    if s['tissue'] in ('muscle', 'connective') and s['layer'] > 2:
        continue                                       # deep muscles never sit under the skin
    r = regions.region_of(s) if s['tissue'] in ('muscle', 'connective') else 0
    pts.append(bl_pos[k])
    labs.append(np.full(len(bl_pos[k]), r))
    owners.append(np.full(len(bl_pos[k]), body_ids.index(k)))
P_, L_, O_ = np.vstack(pts), np.concatenate(labs), np.concatenate(owners)


def kdtree(mask):
    t = KDTree(int(mask.sum()))
    for i in np.nonzero(mask)[0]:
        t.insert(P_[i], int(i))
    t.balance()
    return t


kd_all, kd_mus = kdtree(np.ones(len(P_), bool)), kdtree(L_ > 0)
vreg = np.zeros(len(co), int)
vown = -np.ones(len(co), int)                          # the anatomical structure right under the vertex
for i, v in enumerate(co):
    _, im, dm = kd_mus.find(v)
    _, ia, da = kd_all.find(v)
    vown[i] = O_[ia]
    if dm < max(0.022, da + 0.010):
        vreg[i] = L_[im]
        vown[i] = O_[im]
# Hands and feet have no training target but get their own patches, so a selected hand or foot muscle
# shows through the skin: the skin whose nearest bone is a hand (foot) bone.
import re
NT = len(regions.targets)
EXTRA = {NT + 1: ('hand', 'the hand'), NT + 2: ('foot', 'the foot')}
HAND_BONE = re.compile(r'finger of hand|metacarpal|capitate|hamate|lunate|pisiform|scaphoid|trapezium|trapezoid|triquetrum', re.I)
FOOT_BONE = re.compile(r'finger of foot|metatarsal|calcaneus|talus|cuboid|cuneiform|navicular|sesamoid bones of foot', re.I)
bone_kind = np.zeros(len(body_ids), int)
for j, k in enumerate(body_ids):
    if structs[k]['tissue'] == 'bone':
        bone_kind[j] = 1 if HAND_BONE.search(structs[k]['base']) else 2 if FOOT_BONE.search(structs[k]['base']) else 3
kd_bone = kdtree(bone_kind[O_] > 0)
for i, v in enumerate(co):
    _, ib, db = kd_bone.find(v)
    kind = bone_kind[O_[ib]]
    if kind in (1, 2) and db < 0.035:
        vreg[i] = NT + kind
side = np.where(co[:, 0] >= 0, 0, 1)                   # Blender +x = body's left
vkey = vreg * 2 + side
fkey = np.where(vkey[tri[:, 1]] == vkey[tri[:, 2]], vkey[tri[:, 1]], vkey[tri[:, 0]])
fkey = np.where(vreg[tri].max(1) == 0, 0, fkey)        # any bone/hand corner -> base skin
fkey = np.where(fkey < 2, 0, fkey)
# clean speckles: a face takes the label held by at least two of its three neighbours
ek = np.sort(np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), axis=1)
fid = np.tile(np.arange(len(tri)), 3)
key = ek[:, 0] * (len(co) + 1) + ek[:, 1]
o = np.argsort(key)
same = key[o][1:] == key[o][:-1]
fa, fb = fid[o][:-1][same], fid[o][1:][same]
for _ in range(3):
    nb = [[] for _ in range(len(tri))]
    for a_, b_ in zip(fa, fb):
        nb[a_].append(fkey[b_])
        nb[b_].append(fkey[a_])
    new = fkey.copy()
    for f in range(len(tri)):
        if len(nb[f]) >= 2:
            vals, cnt = np.unique(nb[f], return_counts=True)
            if cnt.max() >= 2 and vals[cnt.argmax()] != fkey[f]:
                new[f] = vals[cnt.argmax()]
    fkey = new
# a patch of a few faces (a pinhole) opens nothing useful: both sides go back to the base skin, so the
# muscles under it open the patches around them instead (annotate_cover.py projects them on the skin)
nf = {k: int(c) for k, c in zip(*np.unique(fkey, return_counts=True))}
for r in sorted({k // 2 for k in nf if k >= 2}):
    if min(nf.get(2 * r, 0), nf.get(2 * r + 1, 0)) < 60:
        log('patch', regions.target_id(r) if r <= NT else EXTRA[r][0], 'too small (%d / %d faces): merged into the base skin'
            % (nf.get(2 * r, 0), nf.get(2 * r + 1, 0)))
        fkey[(fkey == 2 * r) | (fkey == 2 * r + 1)] = 0
log('patches', len(set(fkey.tolist())))

# ---------------------------------------------------------------- shorts (the reference athlete's training shorts)
ARM_GROUPS = {'forearms', 'hands', 'biceps', 'triceps', 'shoulders', 'rotator_cuff'}
vgroup = np.array([structs[body_ids[o]]['group'] if o >= 0 else '' for o in vown])
back = np.clip(co[:, 1] / 0.08, 0, 1)                   # 0 front, 1 back (Blender +y is the back)
z_top = 1.000 + 0.035 * back
z_hem = 0.795 + 0.012 * back
cen = co[tri].mean(1)
c_top = 1.000 + 0.035 * np.clip(cen[:, 1] / 0.08, 0, 1)
c_hem = 0.795 + 0.012 * np.clip(cen[:, 1] / 0.08, 0, 1)
arm_f = np.isin(vgroup[tri], list(ARM_GROUPS)).any(1) | (np.abs(cen[:, 0]) > 0.205)
short_f = (cen[:, 2] < c_top) & (cen[:, 2] > c_hem) & ~arm_f
sv = np.unique(tri[short_f])
smap = -np.ones(len(co), int)
smap[sv] = np.arange(len(sv))
s_tri = smap[tri[short_f]]
s_key = fkey[short_f]
s_co = co[sv].copy()
s_n = N[sv]
zz = s_co[:, 2]
tt = np.clip((z_top[sv] - zz) / (z_top[sv] - z_hem[sv]), 0, 1)
loose = 0.0045 + 0.016 * tt ** 1.6                       # training shorts: snug at the waist, flared at the hem
band = np.clip((zz - (z_top[sv] - 0.030)) / 0.030, 0, 1)                                     # waistband
s_co = s_co + s_n * (loose + 0.0012 * band)[:, None]
es, dgs = edges_of(s_tri, len(s_co))
# clean hem and waistband: the open rims sit on level lines (the face-by-face cut leaves them ragged)
ed_s = np.sort(np.concatenate([s_tri[:, [0, 1]], s_tri[:, [1, 2]], s_tri[:, [2, 0]]]), 1)
u_s, c_s = np.unique(ed_s, axis=0, return_counts=True)
rim_s = np.zeros(len(s_co), bool)
rim_s[np.unique(u_s[c_s == 1])] = True
mid_z = (z_top[sv] + z_hem[sv]) / 2
hem_v = rim_s & (s_co[:, 2] < mid_z)
top_v = rim_s & (s_co[:, 2] >= mid_z)
for _ in range(3):
    s_co[hem_v, 2] = z_hem[sv][hem_v] - 0.004
    s_co[top_v, 2] = z_top[sv][top_v] + 0.002
    s_co = taubin(s_co, es, dgs, 4)
s_co[hem_v, 2] = z_hem[sv][hem_v] - 0.004
s_co[top_v, 2] = z_top[sv][top_v] + 0.002
s_co = taubin(s_co, es, dgs, 8, w=(~rim_s).astype(float))          # fabric does not follow the muscle grooves
from mathutils import noise as mnoise, Vector
folds = np.array([mnoise.noise(Vector((p[0] * 7, p[1] * 7, p[2] * 3.5))) for p in s_co])
s_co = s_co + bxm_py.vertex_normals(s_co, s_tri) * (0.0016 * folds * (1 - band) * (0.4 + 0.6 * tt))[:, None]
s_co = taubin(s_co, es, dgs, 4, w=(~rim_s).astype(float))
s_tuv = smart_uv(s_co, s_tri)
log('shorts', len(s_co), 'verts', len(s_tri), 'tris')

out_meshes, out_structs = [], []
P_skin, N_skin = from_bl(co), from_bl(N)


def add_out(mid, P, Nn, UV, I, sub, entry):
    T, S = bxm_py.tangents(P, Nn, UV, I)
    out_meshes.append(dict(id=mid, P=P, N=Nn, UV=UV, T=T, S=S, I=I, sub=sub))
    lo, hi = P.min(0), P.max(0)
    entry.update(center=((lo + hi) / 2).round(4).tolist(), radius=round(float(np.linalg.norm(hi - lo) / 2), 4),
                 min=lo.round(4).tolist(), max=hi.round(4).tolist(), triangles=int(len(I)))
    out_structs.append(entry)


def weld(co_, tri_, tuv_):
    corners = tri_.reshape(-1)
    kuv = np.round(tuv_.reshape(-1, 2) * 8192).astype(np.int64)
    uniq, inv = np.unique(np.concatenate([corners[:, None], kuv], 1), axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    UV = np.zeros((len(uniq), 2))
    UV[inv] = tuv_.reshape(-1, 2)
    return uniq[:, 0], UV, inv.reshape(-1, 3)


N_cloth = bxm_py.vertex_normals(s_co, s_tri)
for k in sorted(set(fkey.tolist())):
    vid, UV, I = weld(co, tri[fkey == k], skin_tuv[fkey == k])
    P, Nn = from_bl(co[vid]), from_bl(N[vid])
    sub = [('skin', 0, I.size)]
    if np.any(s_key == k):
        cvid, cUV, cI = weld(s_co, s_tri[s_key == k], s_tuv[s_key == k])
        sub.append(('cloth', I.size, cI.size))
        I = np.vstack([I, cI + len(P)])
        P = np.vstack([P, from_bl(s_co[cvid])])
        Nn = np.vstack([Nn, from_bl(N_cloth[cvid])])
        UV = np.vstack([UV, cUV])
    used = np.unique(tri[fkey == k])
    if k == 0:
        mid, name, tgt, sd = 'skin_body', 'Skin', None, 'c'
    else:
        r, sd = k // 2, 'l' if k % 2 == 0 else 'r'
        if r > NT:
            tgt = None
            mid = 'skin_%s_%s' % (EXTRA[r][0], sd)
            name = 'Skin over %s' % EXTRA[r][1]
        else:
            tgt = regions.target_id(r)
            mid = 'skin_%s_%s' % (tgt, sd)
            name = 'Skin over %s' % regions.targets[r - 1]['name'].lower()
    # the muscles this patch covers (>= 2% of its vertices sit right over them): exact cutaways. Only
    # structures of its own side (at the midline the other side's lie under its edge), and none for the
    # base skin, which never opens (opening it would bare the whole body)
    own, cnt = np.unique(vown[used][vown[used] >= 0], return_counts=True)
    under = [body_ids[o] for o, c in zip(own, cnt) if c >= max(3, 0.02 * len(used))
             and structs[body_ids[o]]['side'] in (sd, 'c') and structs[body_ids[o]]['tissue'] in ('muscle', 'connective')]
    if k == 0:
        under = []
    add_out(mid, P, Nn, UV, I, sub,
            dict(id=mid, name=name, latin=None, base='Skin', side=sd, tissue='skin', group='skin', layer=0,
                 exposure=1.0, function=None, target=tgt, under=under))
log('skin patches written')

# ---------------------------------------------------------------- 3. head: face, eyes, hair (real-time locks)
H = mesh_object('head', hco, htri, mat=np.zeros(len(htri), int), uv=htuv.reshape(-1, 2))
if HEAD_RATIO < 0.999:
    decimate(H, HEAD_RATIO)
hc, ht, _, huv = evaluated(H, want_uv=True)
vid, UVh, Ih = weld(hc, ht, huv)
P, Nn, UV = from_bl(hc[vid]), from_bl(bxm_py.vertex_normals(hc, ht)[vid]), UVh
sub = [('face', 0, Ih.size)]
cco, ctri, _, _, ctuv = read_obj(os.path.join(HEAD, 'head_hair_cards.obj'), with_uv=True)
cvid, cUV, cI = weld(cco, ctri, ctuv)
cN = bxm_py.vertex_normals(from_bl(cco), ctri)[cvid]
sub.append(('haircard', Ih.size, cI.size))
ltri = cI
I = np.vstack([Ih, cI + len(P)])
P = np.vstack([P, from_bl(cco[cvid])])
Nn = np.vstack([Nn, cN])
UV = np.vstack([UV, cUV])
ht = I
head_entry = dict(structs.get('head', {}))
head_entry.update(id='head', name='Head', base='Head', side='c', tissue='skin', group='head', layer=1)
add_out('head', P, Nn, UV, I, sub, head_entry)
eco, etri, emi, enames, etuv = read_obj(os.path.join(HEAD, 'head_eyes_hp.obj'), with_uv=True)
evid, eUV, eI = weld(eco, etri, etuv)
P = from_bl(eco[evid])
eyes_entry = dict(structs.get('eyes', {}))
eyes_entry.update(id='eyes', name='Eyes', base='Eyes', side='c', tissue='eye', group='eye', layer=0)
corn = (eUV[eI].mean(1)[:, 0] > 0.85) & (eUV[eI].mean(1)[:, 1] < 0.16)     # MakeHuman eye UVs: the cornea island
eI = np.vstack([eI[~corn], eI[corn]])
add_out('eyes', P, bxm_py.vertex_normals(P, eI), eUV, eI,
        [('eyeball', 0, int((~corn).sum()) * 3), ('cornea', int((~corn).sum()) * 3, int(corn.sum()) * 3)], eyes_entry)
log('head', len(ht), 'tris (with', len(ltri), 'hair-card tris), eyes', len(eI))

# ---------------------------------------------------------------- 4. muscles and bones, decimated for phones
n_in = n_out = 0
for k in body_ids:
    m, s = meshes[k], structs[k]
    tri = m['indices']
    n_in += len(tri)
    mat = np.zeros(len(tri), int)
    names = []
    for j, sm in enumerate(m['submeshes']):
        mat[sm['start'] // 3:(sm['start'] + sm['count']) // 3] = j
        names.append(sm['material'])
    # weld by position so decimation and normals see one surface; UVs stay per corner
    q = np.round(bl_pos[k] / 1e-5).astype(np.int64)
    _, first, inv = np.unique(q, axis=0, return_index=True, return_inverse=True)
    inv = inv.reshape(-1)
    pco = bl_pos[k][first]
    ptri = inv[tri]
    cuv = m['uvs'][tri]                                      # (T, 3, 2)
    want = max(60, int(len(tri) * LOD))
    if want < len(tri) * 0.95:
        ob = mesh_object('m', pco, ptri, uv=cuv.reshape(-1, 2), mat=mat)
        decimate(ob, want / len(tri))
        pco, ptri, mat, cuv = evaluated(ob, want_uv=True)
        bpy.data.meshes.remove(ob.data)
    order = np.argsort(mat, kind='stable')
    ptri, mat, cuv = ptri[order], mat[order], cuv[order]
    Npos = bxm_py.vertex_normals(pco, ptri)
    # weld corners (position + uv) into vertices
    corners = ptri.reshape(-1)
    kuv = np.round(cuv.reshape(-1, 2) * 4096).astype(np.int64)
    key = np.concatenate([corners[:, None], kuv], 1)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    vid = uniq[:, 0]
    UV = np.zeros((len(uniq), 2))
    UV[inv] = cuv.reshape(-1, 2)
    I = inv.reshape(-1, 3)
    sub, start = [], 0
    for j in range(len(names)):
        n = int((mat == j).sum())
        if n:
            sub.append((names[j], start * 3, n * 3))
            start += n
    add_out(k, from_bl(pco[vid]), from_bl(Npos[vid]), UV, I, sub, dict(s))
    n_out += len(I)
log('anatomy', n_in, '->', n_out, 'tris')

# ---------------------------------------------------------------- write
bxm_py.write(os.path.join(OUT, 'body_athlete.bxm'), out_meshes, extra=dict(fibre=hdr.get('fibre')))
order = {m['id']: i for i, m in enumerate(out_meshes)}
cat_out = dict(catalog)
cat_out['structures'] = out_structs
cat_out['skin'] = dict(method='voxel union of the anatomy, smoothed and offset; patches by the muscle beneath',
                       landmarks={k: from_bl(v[None])[0].round(4).tolist() for k, v in LANDMARKS.items()},
                       patches=[s['id'] for s in out_structs if s['tissue'] == 'skin' and s['id'].startswith('skin_')])
json.dump(cat_out, open(os.path.join(OUT, 'catalog_athlete.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
tot = sum(len(m['I']) for m in out_meshes)
log('wrote', OUT, len(out_meshes), 'meshes,', tot, 'tris,',
    round(os.path.getsize(os.path.join(OUT, 'body_athlete.bxm')) / 1e6, 1), 'MB')
