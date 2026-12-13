"""
Projected clay skin: a fixed, clean skin topology (the MakeHuman base mesh, CC0, posed and fitted to this
skeleton by make_body.py, stored in data/skin_base.npz)
shrink-wrapped over the rebuilt muscles. Unlike a raw union of anatomy meshes it can never show deep
structures or gaps: every skin vertex only takes the outermost surface along its own normal.

  python skin.py -- <pack dir> <out dir> [--skin-base tools/muscle/data/skin_base.npz] [--inset 0.006]
                    [--voxel 0.003] [--blur 1.2] [--close 1] [--subdiv 2] [--groove-depth 0.0018] [--tris 400000]

Target volume (voxels): union of
  - the visible muscles (rebuilt ones and atlas ones with exposure >= --min-exposure; face/jaw excepted),
  - every bone below the skull padded by 2.5 mm,
  - the original skin inset by --inset (the soft-tissue floor: fills the anatomy's gaps and hollows),
  - a neutral mannequin head (convex hull of cranium, cheekbones and jaw, dilated 4 mm),
cavities filled, crevices closed (not in the hands), signed distance blurred.
The skin (subdivided --subdiv times) is projected along its normals to the outermost zero crossing, the
displacement is smoothed, grooves are carved along the borders between major muscles, and every vertex is
labelled with the structure under it (muscle id, 'bone', 'head', 'none').

Writes <out>/surface.bxm (mesh 'body_surface'), surface_labels.json and surface_labels.bin (uint16 per vertex),
the same layout as surface.py, so review.js renders it with surface=... labels=...
"""
import sys
import os
import re
import json
import time
import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree, ConvexHull
from scipy.sparse import coo_matrix, csr_matrix, identity
from scipy.sparse.csgraph import dijkstra, connected_components

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'tools', 'anatomy-pipeline'))
import bxm_py  # noqa: E402
import bpy  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402
from mathutils import Vector  # noqa: E402

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
PACK, OUT = argv[0], argv[1]


def opt(k, d):
    return type(d)(argv[argv.index('--' + k) + 1]) if '--' + k in argv else d


SKIN_BASE = opt('skin-base', os.path.join(HERE, 'data', 'skin_base.npz'))
INSET = opt('inset', 0.006)
VOXEL = opt('voxel', 0.003)
BLUR = opt('blur', 1.2)
CLOSE = opt('close', 2)
SUBDIV = opt('subdiv', 2)
GDEPTH = opt('groove-depth', 0.0018)
GWIDTH = opt('groove-width', 0.0028)
MIN_EXPOSURE = opt('min-exposure', 0.08)
WINDOW = opt('window', 0.06)
TRIS = opt('tris', 400000)
OUTLIER = opt('outlier', 0.0025)
DSMOOTH = opt('dsmooth', 3)
FILL = opt('fill', 0.0)            # radius (m) of the ball that fills narrow trenches in the displacement
# larger balls round the joints, where big bellies meet over thin tendons (zone:radius, comma separated;
# zones: hips, knees, elbows, shoulders, back): the lateral glute hollow, the knee and elbow pinches, the
# crease round the rear deltoid
FILL_ZONES = [(z.split(':')[0], float(z.split(':')[1])) for z in opt('fill-zones', '').split(',') if z]
# extra Taubin iterations over the final mesh round the same joints (zone:iterations): the hip's ripples.
# Zones: hips, knees, elbows, shoulders, back
FINAL_ZONES = [(z.split(':')[0], int(z.split(':')[1])) for z in opt('final-zones', '').split(',') if z]
LABEL_SMOOTH = opt('label-smooth', 20)
LABEL_MIN = opt('label-min', 150)
PICK = opt('pick', 'near')
BLEND = opt('blend', 0.03)
PROJ = opt('proj', 'sdf')
NSMOOTH = opt('nsmooth', 40)
SNAKE_IT = opt('snake-it', 80)
SNAKE_STEP = opt('snake-step', 0.001)
KAPPA = opt('kappa', 0.3)
NECK_TAPER = opt('neck-taper', 0.15)
NECK_CUT = opt('neck-cut', 1.455)
HEAD_SCALE = opt('head-scale', 1.06)
NECK_RING = opt('neck-ring', 2)
neck_ring = None
SKIN_RELAX = opt('skin-relax', 15)
FINAL_SMOOTH = opt('final-smooth', 10)
CROTCH = opt('crotch', 0)          # Laplacian iterations that smooth the base skin's genital bulge into a mound
# Laplacian iterations over the base skin's deep hollow behind each hip: projecting out of it, neighbouring
# rays cross (the normals turn fast there) and the untangled folds show as ripples across the glute
HIP_RELAX = opt('hip-relax', 0)
HEAD_SMOOTH = opt('head-smooth', 30)       # Taubin iterations on the subdivided head hull (--head hull)
HEAD_MODE = opt('head', 'egg')              # egg: mannequin egg joined to the neck; hull: the older hull egg
HEAD_TILT = opt('head-tilt', 25.0)          # degrees the egg's long axis leans back from vertical
BONE_PAD, HEAD_PAD = 0.0025, 0.004
os.makedirs(OUT, exist_ok=True)
t0 = time.time()
log = lambda *a: print('[%5.1fs]' % (time.time() - t0), *a, flush=True)

header, M = bxm_py.read(os.path.join(PACK, 'body.bxm'))
cat = json.load(open(os.path.join(PACK, 'catalog.json')))
S = {s['id']: s for s in cat['structures']}
DEEP_LABEL = ('internal_abdominal_oblique', 'transversus_abdominis')
SKIP_MUSCLES = ('platysma',)   # a thin skin muscle standing off the neck: it makes fins, not form
CONNECTIVE_KEEP = ('iliotibial', 'thoracolumbar', 'calcaneal_tendon', 'patellar')
HEAD_HULL_SKIP = ('nasal', 'alar', 'septal', 'concha', 'vomer', 'lacrimal', 'ethmoid', 'incisor', 'canine', 'premolar',
                  'molar', 'malleus', 'incus', 'stapes', 'hyoid', 'atlas_c1', 'axis_c2')


# ---------------------------------------------------------------- helpers
def weld(P, T, tol=1e-6):
    key = np.round(P / tol).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    inv = inv.reshape(-1)
    T2 = inv[T]
    T2 = T2[(T2[:, 0] != T2[:, 1]) & (T2[:, 1] != T2[:, 2]) & (T2[:, 0] != T2[:, 2])]
    return P[first], T2, inv


def signed_volume(P, T):
    return np.einsum('ij,ij->i', P[T[:, 0]], np.cross(P[T[:, 1]], P[T[:, 2]])).sum() / 6


def normals(P, T):
    n = bxm_py.vertex_normals(P, T)
    return -n if signed_volume(P, T) < 0 else n


def welded_normals(P, T):
    Pw, Tw, inv = weld(P, T)
    return normals(Pw, Tw)[inv]


def to_blender(P, T, name):
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(P))
    me.vertices.foreach_set('co', P.astype(np.float32).ravel())
    me.loops.add(T.size)
    me.loops.foreach_set('vertex_index', T.astype(np.int32).ravel())
    me.polygons.add(len(T))
    me.polygons.foreach_set('loop_start', np.arange(0, T.size, 3, dtype=np.int32))
    me.polygons.foreach_set('loop_total', np.full(len(T), 3, np.int32))
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def from_blender(ob, mods=True):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg) if mods else ob)
    me.calc_loop_triangles()
    P = np.zeros(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get('co', P)
    T = np.zeros(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get('vertices', T)
    return P.reshape(-1, 3).astype(np.float64), T.reshape(-1, 3).astype(np.int64)


def cap_holes(P, T):
    """Close every boundary loop with a fan around its centroid (so parity ray casts work)."""
    E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    key = np.sort(E, 1)
    u, cnt = np.unique(key, axis=0, return_counts=True)
    bset = {tuple(e) for e in u[cnt == 1]}
    nxt = {}
    for a, b in E:
        if (min(a, b), max(a, b)) in bset:
            nxt[a] = b
    P, T = list(P), [T]
    seen = set()
    loops = 0
    for s in list(nxt):
        if s in seen:
            continue
        loop, v = [], s
        while v not in seen and v in nxt:
            seen.add(v)
            loop.append(v)
            v = nxt[v]
        if len(loop) < 3:
            continue
        c = len(P)
        P.append(np.mean([P[i] for i in loop], 0))
        T.append(np.array([[loop[(i + 1) % len(loop)], loop[i], c] for i in range(len(loop))]))
        loops += 1
    return np.array(P), np.vstack(T), loops


def occupancy(P, T, lo, shape, h):
    """Inside test on a voxel grid by ray parity along +z (P, T must be closed)."""
    nx, ny, nz = shape
    bvh = BVHTree.FromPolygons(P.tolist(), T.tolist())
    occ = np.zeros(shape, bool)
    zs = lo[2] + np.arange(nz) * h
    ztop = lo[2] + nz * h
    pmin, pmax = P.min(0), P.max(0)
    for ix in range(nx):
        x = lo[0] + ix * h
        if x < pmin[0] or x > pmax[0]:
            continue
        for iy in range(ny):
            y = lo[1] + iy * h
            if y < pmin[1] or y > pmax[1]:
                continue
            z, hits = lo[2] - h, []
            while True:
                loc, nrm, _, d = bvh.ray_cast((x, y, z), (0.0, 0.0, 1.0), ztop - z + h)
                if loc is None:
                    break
                hits.append(loc[2])
                z = loc[2] + 1e-5
            for a, b in zip(hits[0::2], hits[1::2]):
                occ[ix, iy, (zs >= a) & (zs <= b)] = True
    return occ


def occupancy3(P, T, lo, shape, h):
    """Inside test by ray parity along x, y and z, majority of the three: robust to self-intersections and to
    rays that graze an edge (a single axis turns a whole column inside out)."""
    votes = np.zeros(shape, np.uint8)
    for perm in ((0, 1, 2), (1, 2, 0), (2, 0, 1)):
        o = occupancy(P[:, perm], T, lo[list(perm)], tuple(shape[i] for i in perm), h)
        votes += np.transpose(o, np.argsort(perm)).astype(np.uint8)
    return votes >= 2


def trilinear(F, lo, h, X):
    g = (X - lo) / h
    return ndimage.map_coordinates(F, g.T, order=1, mode='nearest')


# ---------------------------------------------------------------- the skin to project
_sk = np.load(SKIN_BASE)
SP, ST, handfoot = _sk['P'].astype(np.float64), _sk['T'].astype(np.int64), _sk['handfoot'].astype(bool)
# the stored mask misses fingers, soles and toes: add the hands below the wrist and the feet below the ankle
handfoot |= ((np.abs(SP[:, 0]) > 0.2) & (SP[:, 1] < 0.86)) | (SP[:, 1] < 0.06)
skin_ids = ['skin_base']
# the base skin's neck opening is a jagged cut with spikes (their normals throw the projection): cut the neck column
# again along a tilted plane (lower in front) and relax the collar so the opening is a clean, round loop
if NECK_CUT > 0:
    rad = np.hypot(SP[:, 0], SP[:, 2] + 0.006)
    cutv = (SP[:, 1] > NECK_CUT - 0.42 * SP[:, 2]) & (rad < 0.085)
    keepT = ~cutv[ST].any(1)
    ST = ST[keepT]
    _, cc = connected_components(coo_matrix((np.ones(3 * len(ST)), (ST.ravel(), np.roll(ST, 1, 1).ravel())), shape=(len(SP), len(SP))), directed=False)
    big = np.bincount(cc[ST[:, 0]]).argmax()
    ST = ST[cc[ST[:, 0]] == big]
    used_v = np.unique(ST)
    remap_v = -np.ones(len(SP), np.int64)
    remap_v[used_v] = np.arange(len(used_v))
    SP, ST, handfoot = SP[used_v], remap_v[ST], handfoot[used_v]
    dE = np.concatenate([ST[:, [0, 1]], ST[:, [1, 2]], ST[:, [2, 0]]])
    cd = dE[:, 0] * len(SP) + dE[:, 1]
    bnd = dE[~np.isin(cd, dE[:, 1] * len(SP) + dE[:, 0])]
    bv = np.unique(bnd)
    Lc = np.linalg.norm(SP[dE[:, 0]] - SP[dE[:, 1]], axis=1)
    dcol = dijkstra(coo_matrix((Lc, (dE[:, 0], dE[:, 1])), shape=(len(SP), len(SP))).tocsr(), directed=False, indices=bv, min_only=True, limit=0.05)
    col = np.nonzero(np.isfinite(dcol))[0]
    wcol = (1 - dcol[col] / 0.05) ** 0.5
    Eu = np.unique(np.sort(dE, 1), axis=0)
    isb = np.zeros(len(SP), bool)
    isb[bv] = True
    for _ in range(40):
        acc = np.zeros_like(SP)
        cnt = np.zeros(len(SP))
        both = isb[Eu[:, 0]] == isb[Eu[:, 1]]       # boundary vertices relax along the loop only
        for a_, b_ in ((Eu[:, 0], Eu[:, 1]), (Eu[:, 1], Eu[:, 0])):
            m_ = both | ~isb[a_]
            np.add.at(acc, a_[m_], SP[b_[m_]])
            np.add.at(cnt, a_[m_], 1)
        avg = acc[col] / np.maximum(cnt[col], 1)[:, None]
        SP[col] += 0.5 * wcol[:, None] * (avg - SP[col])
    log('neck: re-cut at y = %.3f - 0.42 z, %d boundary vertices, %d collar vertices relaxed' % (NECK_CUT, len(bv), len(col)))
log('skin: %d vertices, %d triangles (%d hand/foot)' % (len(SP), len(ST), handfoot.sum()))
# relax pinches in the posed base skin (the shoulder top folds where the arm was brought down): their tilted
# normals send the projection sideways. Taubin smoothing keeps the volume; hands and feet keep their shape.
if SKIN_RELAX > 0:
    Eu_ = np.unique(np.sort(np.concatenate([ST[:, [0, 1]], ST[:, [1, 2]], ST[:, [2, 0]]]), 1), axis=0)
    A_ = coo_matrix((np.ones(2 * len(Eu_)), (np.concatenate([Eu_[:, 0], Eu_[:, 1]]), np.concatenate([Eu_[:, 1], Eu_[:, 0]]))), shape=(len(SP), len(SP))).tocsr()
    deg_ = np.asarray(A_.sum(1)).ravel()
    wfree = 1.0 - handfoot.astype(float)
    for _ in range(6):
        wfree = 0.5 * wfree + 0.5 * (A_ @ wfree) / np.maximum(deg_, 1)
    wfree = np.where(handfoot, 0.0, wfree)
    for _ in range(SKIN_RELAX):
        for lam in (0.5, -0.53):
            SP = SP + lam * wfree[:, None] * ((A_ @ SP) / np.maximum(deg_, 1)[:, None] - SP)
    log('base skin relaxed: %d Taubin iterations' % SKIN_RELAX)
if CROTCH > 0:
    # a mannequin: the genital bulge of the base skin is smoothed into a plain mound (Laplacian, so it shrinks)
    cw = np.clip(1 - np.sqrt((SP[:, 0] / 0.07) ** 2 + ((SP[:, 1] - 0.82) / 0.09) ** 2 + ((SP[:, 2] - 0.03) / 0.09) ** 2), 0, 1)
    cw = np.where(handfoot, 0.0, np.clip(cw * 2.5, 0, 1))
    Eu_ = np.unique(np.sort(np.concatenate([ST[:, [0, 1]], ST[:, [1, 2]], ST[:, [2, 0]]]), 1), axis=0)
    A_ = coo_matrix((np.ones(2 * len(Eu_)), (np.concatenate([Eu_[:, 0], Eu_[:, 1]]), np.concatenate([Eu_[:, 1], Eu_[:, 0]]))), shape=(len(SP), len(SP))).tocsr()
    deg_ = np.asarray(A_.sum(1)).ravel()
    for _ in range(CROTCH):
        SP = SP + 0.5 * cw[:, None] * ((A_ @ SP) / np.maximum(deg_, 1)[:, None] - SP)
    log('crotch: %d vertices smoothed (%d iterations)' % ((cw > 0).sum(), CROTCH))
if HIP_RELAX > 0:
    hw = np.zeros(len(SP))
    for s_, sx in (('l', 1.0), ('r', -1.0)):
        Xf = M['femur_' + s_]['positions']
        c = Xf[Xf[:, 1] >= np.percentile(Xf[:, 1], 95)].mean(0) + np.array([0.03 * sx, -0.04, -0.05])
        r = np.sqrt(((SP[:, 0] - c[0]) / 0.11) ** 2 + ((SP[:, 1] - c[1]) / 0.14) ** 2 + ((SP[:, 2] - c[2]) / 0.12) ** 2)
        hw = np.maximum(hw, np.clip((1 - r) * 2.0, 0, 1))
    hw = np.where(handfoot, 0.0, hw)
    Eu_ = np.unique(np.sort(np.concatenate([ST[:, [0, 1]], ST[:, [1, 2]], ST[:, [2, 0]]]), 1), axis=0)
    A_ = coo_matrix((np.ones(2 * len(Eu_)), (np.concatenate([Eu_[:, 0], Eu_[:, 1]]), np.concatenate([Eu_[:, 1], Eu_[:, 0]]))), shape=(len(SP), len(SP))).tocsr()
    deg_ = np.asarray(A_.sum(1)).ravel()
    for _ in range(HIP_RELAX):
        SP = SP + 0.5 * hw[:, None] * ((A_ @ SP) / np.maximum(deg_, 1)[:, None] - SP)
    log('hip hollows: %d vertices smoothed (%d iterations)' % ((hw > 0).sum(), HIP_RELAX))
SPc, STc, nh = cap_holes(SP, ST)
if signed_volume(SPc, STc) < 0:
    STc = STc[:, ::-1]
log('capped %d boundary loops (volume %.1f L)' % (nh, signed_volume(SPc, STc) * 1e3))

# ---------------------------------------------------------------- body parts
# The target is built per part so a strong closing can smooth over the anatomy's gaps without fusing an arm to
# the torso or the thighs together. Structures at the joints belong to both parts, so the envelopes agree there.
ARM_GROUPS, LEG_GROUPS = {'biceps', 'triceps', 'forearms', 'hands'}, {'quads', 'hamstrings', 'adductors', 'calves', 'shins', 'feet'}
ARM_SHARED_GROUPS, LEG_SHARED_GROUPS = {'shoulders', 'rotator_cuff'}, {'glutes'}
ARM_BONES = re.compile(r'humerus|radius|ulna|scaphoid|lunate|triquetr|pisiform|trapezi|capitate|hamate|metacarp|of_hand|sesamoid_bones_of_hand')
LEG_BONES = re.compile(r'femur|patella|tibia|fibula|talus|calcane|navicular|cuboid|cuneiform|metatars|of_foot')
SHOULDER_BONES, HIP_BONES = re.compile(r'scapula|clavicle'), re.compile(r'hip_bone|ilium|ischium|pubis|sacrum|coccyx')
PARTS = ['trunk', 'arm_l', 'arm_r', 'leg_l', 'leg_r']
CLOSE_MM = {'trunk': opt('close-trunk', 0.012), 'arm_l': opt('close-limb', 0.008), 'arm_r': opt('close-limb', 0.008),
            'leg_l': opt('close-limb', 0.008), 'leg_r': opt('close-limb', 0.008)}


def parts_of(k, s):
    side = k[-1] if k[-2:] in ('_l', '_r') else None
    g = s.get('group')
    if s['tissue'] == 'bone':
        if side and ARM_BONES.search(k):
            return {'arm_' + side}
        if side and LEG_BONES.search(k):
            return {'leg_' + side}
        if side and SHOULDER_BONES.search(k):
            return {'trunk', 'arm_' + side}
        if HIP_BONES.search(k):
            return {'trunk'} | ({'leg_' + side} if side else {'leg_l', 'leg_r'})
        return {'trunk'}
    if side and g in ARM_GROUPS:
        return {'arm_' + side}
    if side and g in LEG_GROUPS:
        return {'leg_' + side}
    if side and (g in ARM_SHARED_GROUPS or 'pectoralis_major' in k or 'latissimus' in k or 'teres_major' in k):
        return {'trunk', 'arm_' + side}
    if side and (g in LEG_SHARED_GROUPS or 'iliotibial' in k or 'sartorius' in k):
        return {'trunk', 'leg_' + side}
    return {'trunk'}


# ---------------------------------------------------------------- muscles, bones, head
contrib = {p: [] for p in PARTS}
label_pts, label_ids, label_part = [], [], []
label_mesh = []   # (P, T, per-vertex label) of every labelled structure, for the inward ray labels
labels = ['none', 'bone', 'head']
seg_dips = json.load(open(os.path.join(HERE, 'data', 'muscle_specs.json')))


def head_bone(k):
    s = S[k]
    return s['tissue'] == 'bone' and s['min'][1] > 1.49 and not any(w in k for w in ('hyoid', 'atlas_c1', 'axis_c2'))


def add_labels(k, P, T, base_label):
    """Label points of a structure; muscles with dips (rectus) are split into segments along their fibre coordinate."""
    b = k[:-2] if k[-2:] in ('_l', '_r') else k
    dips = seg_dips.get(b, {}).get('dips') if isinstance(seg_dips.get(b), dict) else None
    gz = os.path.join(PACK, 'grids', k + '.npz')
    if dips and os.path.exists(gz):
        g = np.load(gz)
        K, Ng = g['grid'].shape[:2]
        tv = np.zeros(len(P))
        nrow = K * (Ng + 1)
        tv[:nrow] = np.repeat(g['stations'], Ng + 1)[:nrow]
        tv[nrow:] = np.where(np.arange(len(P) - nrow) < (len(P) - nrow) // 2, 0.0, 1.0)
        seg = np.searchsorted(np.array([d[0] for d in dips]), tv)
        vl = np.zeros(len(P), int)
        for si in range(len(dips) + 1):
            m = seg == si
            if m.any():
                labels.append('%s#%d' % (k, si))
                label_pts.append(P[m])
                label_ids.append(np.full(m.sum(), len(labels) - 1))
                vl[m] = len(labels) - 1
        label_mesh.append((P, T, vl))
        return
    if base_label is None:
        labels.append(k)
        base_label = len(labels) - 1
    label_pts.append(P)
    label_ids.append(np.full(len(P), base_label))
    label_mesh.append((P, T, np.full(len(P), base_label)))


def trim_over(k, P, T):
    """Drop the part of a sheet that lies over the muscles named in its spec's label_over (the external oblique's
    aponeurosis over the rectus): the growth lifted it off the rectus, and the rectus should shape the surface."""
    b = k[:-2] if k[-2:] in ('_l', '_r') else k
    sp = seg_dips.get(b)
    if not isinstance(sp, dict) or 'label_over' not in sp:
        return T
    sides = [k[-2:]] if k[-2:] in ('_l', '_r') else ['_l', '_r']
    keys = [o + sd for o in sp['label_over'] for sd in sides if o + sd in M] + [o for o in sp['label_over'] if o in M]
    if not keys:
        return T
    Q = np.vstack([M[q]['positions'] for q in keys])
    QT = np.vstack([M[q]['indices'].reshape(-1, 3) + o for q, o in zip(keys, np.cumsum([0] + [len(M[q]['positions']) for q in keys])[:-1])])
    bv = BVHTree.FromPolygons(Q.tolist(), QT.tolist())
    Nv = welded_normals(P, T)
    over = np.zeros(len(P), bool)
    for i in range(len(P)):
        for sg in (-1.0, 1.0):
            if bv.ray_cast(Vector(P[i]), Vector(sg * Nv[i]), 0.03)[2] is not None:
                over[i] = True
                break
    keep = ~over[T].all(1)
    log('%s: %d of %d triangles over %s left out of the target' % (k, (~keep).sum(), len(T), ', '.join(keys)))
    return T[keep]


for k, s in S.items():
    if k not in M:
        continue
    P, T = M[k]['positions'], M[k]['indices'].reshape(-1, 3)
    if s['tissue'] == 'muscle':
        T = trim_over(k, P, T)
        if s.get('group') in ('head', 'jaw') or s['center'][1] > 1.53 or any(w in k for w in SKIP_MUSCLES):
            continue
        if not s.get('rebuilt') and s.get('exposure', 0) < MIN_EXPOSURE:
            continue
        if s.get('rebuilt') and s.get('exposure', 0) < 0.02 and s.get('group') not in ('abs', 'chest', 'shoulders', 'traps', 'lats', 'upper_back', 'rotator_cuff', 'lower_back'):
            continue   # deep rebuilt muscles (transversus, deep forearm, ...) stay under the floor
        add_labels(k, P, T, None)
    elif s['tissue'] == 'connective' and any(w in k for w in CONNECTIVE_KEEP):
        add_labels(k, P, T, None)
    elif s['tissue'] == 'bone' and not head_bone(k):
        P = P + welded_normals(P, T) * BONE_PAD
        add_labels(k, P, T, 1)
    else:
        continue
    for prt in parts_of(k, s):
        contrib[prt].append((P, T))
HP = np.vstack([M[k]['positions'] for k in S if k in M and head_bone(k) and not any(w in k for w in HEAD_HULL_SKIP)])
hull = ConvexHull(HP)
hv = np.unique(hull.simplices)
remap = -np.ones(len(HP), int)
remap[hv] = np.arange(len(hv))
HPv, HT = HP[hv], remap[hull.simplices]
c = HPv.mean(0)
fix = np.einsum('ij,ij->i', np.cross(HPv[HT[:, 1]] - HPv[HT[:, 0]], HPv[HT[:, 2]] - HPv[HT[:, 0]]), HPv[HT[:, 0]] - c) < 0
HT[fix] = HT[fix][:, ::-1]
HPv = HPv + normals(HPv, HT) * HEAD_PAD
_hc = HPv.mean(0)
HPv = _hc + (HPv - _hc) * HEAD_SCALE + np.array([0.0, -0.008, -0.008])
# the head hull is not in the target: neck skin would project onto the jaw and flare out
log('target: %s, %d labels' % (', '.join('%s %d' % (p, len(v)) for p, v in contrib.items()), len(labels) - 3))

# part of every base-skin vertex: the part of the nearest labelled structure that belongs to one part only
LPall = np.vstack(label_pts)
LIall = np.concatenate(label_ids)
own = {}
for k, s in S.items():
    if k in M:
        ps = parts_of(k, s)
        own[k] = next(iter(ps)) if len(ps) == 1 else None
lab_part = np.array([PARTS.index(own[l.split('#')[0]]) if l.split('#')[0] in own and own[l.split('#')[0]] else -1 for l in labels])
uniq = lab_part[LIall] >= 0
# bones are labelled 'bone' (shared label): give them their own part through the point's structure instead
bone_part = []
for k, s in S.items():
    if k in M and s['tissue'] == 'bone' and not head_bone(k):
        ps = parts_of(k, s)
        bone_part.append(np.full(len(M[k]['positions']), PARTS.index(next(iter(ps))) if len(ps) == 1 else -1))
pt_part = lab_part[LIall].copy()
bmask = LIall == 1
if bmask.any() and len(bone_part):
    pt_part[bmask] = np.concatenate(bone_part)[:bmask.sum()]
okp = pt_part >= 0
_, jj = cKDTree(LPall[okp]).query(SP)
skin_part = pt_part[okp][jj]
skin_part[SP[:, 1] > 1.45] = 0
# a limb is one connected piece of skin: stray islands (waist skin next to the hanging hand) go to the trunk
_E = np.concatenate([ST[:, [0, 1]], ST[:, [1, 2]], ST[:, [2, 0]]])
for ip in range(1, len(PARTS)):
    m = skin_part == ip
    e = _E[m[_E[:, 0]] & m[_E[:, 1]]]
    _, cc = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(len(SP), len(SP))), directed=False)
    big = np.bincount(cc[m]).argmax()
    skin_part[m & (cc != big)] = 0
log('skin parts: ' + ', '.join('%s %d' % (p, (skin_part == i).sum()) for i, p in enumerate(PARTS)))
# near a part border the skin sees the union of both envelopes, so the two sides meet without a step
_Eb = np.concatenate([ST[:, [0, 1]], ST[:, [1, 2]], ST[:, [2, 0]]])
_Lb = np.linalg.norm(SP[_Eb[:, 0]] - SP[_Eb[:, 1]], axis=1)
_Gb = coo_matrix((_Lb, (_Eb[:, 0], _Eb[:, 1])), shape=(len(SP), len(SP))).tocsr()
allow = np.zeros((len(SP), len(PARTS)), bool)
for ip in range(len(PARTS)):
    src_p = np.nonzero(skin_part == ip)[0]
    if len(src_p):
        allow[:, ip] = np.isfinite(dijkstra(_Gb, directed=False, indices=src_p, min_only=True, limit=BLEND))

# ---------------------------------------------------------------- per-part target signed distance
h = VOXEL
skin_tree = cKDTree(SP)
fields = {}
floors = {}
# the closed skin's inside, once on a lattice every part grid is cut from
lo_g = SPc.min(0) - 8 * h - WINDOW
shape_g = tuple((np.ceil((SPc.max(0) + 8 * h + WINDOW - lo_g) / h).astype(int) + 1).tolist())
occ_g = occupancy3(SPc, STc, lo_g, shape_g, h)
log('skin inside: grid %s, %.1f L' % (shape_g, occ_g.sum() * h ** 3 * 1e3))
if '--folds' in argv:
    sdf_g = (ndimage.distance_transform_edt(~occ_g) - ndimage.distance_transform_edt(occ_g)) * h
    vs = trilinear(sdf_g.astype(np.float32), lo_g, h, SP)
    for th in (0.002, 0.004, 0.008):
        m = vs < -th
        log('folds: %d skin vertices buried deeper than %.0f mm (parts %s)' % (m.sum(), th * 1e3, np.bincount(skin_part[m], minlength=len(PARTS))))
    np.save(os.path.join(OUT, 'skin_sdf_at_vertices.npy'), vs)


def cut_global(lo, shape):
    off = np.round((lo - lo_g) / h).astype(int)
    out = np.zeros(shape, bool)
    src = [slice(max(o, 0), min(o + n, g)) for o, n, g in zip(off, shape, shape_g)]
    dst = [slice(sl.start - o, sl.stop - o) for sl, o in zip(src, off)]
    if all(sl.stop > sl.start for sl in src):
        out[tuple(dst)] = occ_g[tuple(src)]
    return out


for ip, prt in enumerate(PARTS):
    cl = contrib[prt]
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    offs = np.cumsum([0] + [len(p) for p, _ in cl])
    ob = to_blender(np.vstack([p for p, _ in cl]), np.vstack([t + o for (_, t), o in zip(cl, offs[:-1])]), 'union_' + prt)
    mr = ob.modifiers.new('remesh', 'REMESH')
    mr.mode, mr.voxel_size, mr.adaptivity = 'VOXEL', VOXEL, 0.0
    UP, UT = from_blender(ob)
    # soft-tissue floor: the whole (closed) skin inset, keeping the voxels whose nearest skin vertex is in this part
    used = np.nonzero(skin_part == ip)[0]
    PSp = SP[used]
    lo = np.minimum(UP.min(0), PSp.min(0)) - 6 * h - WINDOW
    lo = lo_g + np.floor((lo - lo_g) / h) * h      # on the skin lattice
    hi = np.maximum(UP.max(0), PSp.max(0)) + 6 * h + WINDOW
    shape = tuple((np.ceil((hi - lo) / h).astype(int) + 1).tolist())
    occ_m = occupancy(UP, UT, lo, shape, h)
    occ_s = cut_global(lo, shape)
    flo = ndimage.distance_transform_edt(occ_s) * h > INSET
    fi = np.argwhere(flo)
    if len(fi):
        own_p = skin_part[skin_tree.query(lo + fi * h)[1]]
        flo[tuple(fi[own_p != ip].T)] = False
    if '--probe' in argv:
        floors[prt] = (occ_s.astype(np.float32), flo.astype(np.float32), occ_m.astype(np.float32), lo)
    occ = ndimage.binary_fill_holes(occ_m | flo)
    r = CLOSE_MM[prt]
    if r > 0:   # Euclidean closing; hands and feet only lightly
        dil = ndimage.distance_transform_edt(~occ) * h <= r
        closed = ~(ndimage.distance_transform_edt(dil) * h <= r) if False else (ndimage.distance_transform_edt(dil) * h > r)
        X, Y = np.meshgrid(lo[0] + np.arange(shape[0]) * h, lo[1] + np.arange(shape[1]) * h, indexing='ij')
        handreg = ((np.abs(X) > 0.19) & (Y < 0.98))[:, :, None] | (Y < 0.09)[:, :, None]
        occ = np.where(handreg, occ, closed | occ)
    sdf = (ndimage.distance_transform_edt(~occ) - ndimage.distance_transform_edt(occ)) * h
    fields[prt] = (ndimage.gaussian_filter(sdf, BLUR).astype(np.float32), lo)
    log('%-6s grid %s, %d structures, skin floor %d verts' % (prt, shape, len(cl), len(used)))

# ---------------------------------------------------------------- subdivide and project the skin
ob = to_blender(SP, ST, 'skin')
if SUBDIV > 0:
    ms = ob.modifiers.new('sub', 'SUBSURF')
    ms.levels = ms.render_levels = SUBDIV
    ms.subdivision_type = 'CATMULL_CLARK'
    ms.boundary_smooth = 'PRESERVE_CORNERS'
P, T = from_blender(ob)
nb = cKDTree(SP).query(P)[1]
hfmask = handfoot[nb]
vpart = skin_part[nb]
# displacement directions from a smoothed copy of the skin: the posed skin's own normals swing up to 60 degrees
# over a centimetre at pinches, and neighbouring vertices stepping along them cross over (folds)
_Es = np.unique(np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1), axis=0)
_As = coo_matrix((np.ones(2 * len(_Es)), (np.concatenate([_Es[:, 0], _Es[:, 1]]), np.concatenate([_Es[:, 1], _Es[:, 0]]))), shape=(len(P), len(P))).tocsr()
_ds = np.maximum(np.asarray(_As.sum(1)).ravel(), 1)
Psm = P.copy()
for _ in range(NSMOOTH):
    Psm = 0.5 * Psm + 0.5 * (_As @ Psm) / _ds[:, None]
N = normals(Psm, T)
del Psm
log('subdivided skin: %d vertices, %d triangles' % (len(P), len(T)))
steps = np.arange(-WINDOW, WINDOW + 1e-9, h / 2)
if '--probe' in argv:   # --probe x,y,z,nx,ny,nz: print every part's field along that ray and the parts the skin there sees
    pr = np.array([float(v) for v in opt('probe', '').split(',')])
    q0, n0 = pr[:3], pr[3:] / np.linalg.norm(pr[3:])
    jn = cKDTree(P).query(q0)[1]
    sp_ = np.arange(-0.05, 0.0501, 0.0025)
    log('probe: nearest skin vertex part %s, allowed %s' % (PARTS[vpart[jn]], [PARTS[i] for i in range(len(PARTS)) if allow[nb[jn], i]]))
    Xp = q0 + n0 * sp_[:, None]
    dsk, jsk = cKDTree(SP).query(Xp)
    log('  skin vertex distance ' + ' '.join('%d' % round(v * 1e3) for v in dsk))
    log('  nearest skin part    ' + ''.join(str(v) for v in skin_part[jsk]))
    i15 = np.argmin(np.abs(sp_ + 0.015))
    log('  at s=-15 mm nearest skin vertex %s (dist %.1f mm)' % (SP[jsk[i15]].round(3), dsk[i15] * 1e3))
    for prt in PARTS:
        F_, lo_ = fields[prt]
        log('  %-6s ' % prt + ' '.join('%+d' % round(v * 1e3) for v in trilinear(F_, lo_, h, q0 + n0 * sp_[:, None])))
        if prt in floors:
            for nm, G_ in zip(('skin', 'floor', 'muscle'), floors[prt][:3]):
                log('    %-6s ' % nm + ''.join('#' if v > 0.5 else '.' for v in ndimage.map_coordinates(G_, ((q0 + n0 * sp_[:, None] - floors[prt][3]) / h).T, order=0, mode='nearest')))
best = np.full(len(P), np.nan)
akey = allow[nb] @ (1 << np.arange(len(PARTS)))
if PROJ in ('sdf', 'snake'):
    # step along the normal by the signed distance: a vertex never moves further than the nearest target surface
    # (a ray along a grazing normal can run 2 cm to a far crossing and fold the skin)
    for key in np.unique(akey):
        sel = np.nonzero(akey == key)[0]
        use = [fields[PARTS[ip]] for ip in range(len(PARTS)) if key >> ip & 1]
        Q, Nq = P[sel], N[sel]
        dq = np.zeros(len(sel))
        far = None
        for _ in range(10):
            v = np.min([trilinear(F_, lo_, h, Q + Nq * dq[:, None]) for F_, lo_ in use], axis=0)
            if far is None:
                far = np.abs(v) > 0.6 * WINDOW     # nothing to wrap within reach: filled from the neighbours
            dq = np.clip(dq - 0.85 * v, -WINDOW, WINDOW)
        dq[far] = np.nan
        best[sel] = dq
for key in (np.unique(akey) if PROJ != 'sdf' else []):
    sel = np.nonzero(akey == key)[0]
    use = [fields[PARTS[ip]] for ip in range(len(PARTS)) if key >> ip & 1]
    Q, Nq = P[sel], N[sel]
    bq = np.full(len(sel), np.nan)
    prev = None
    for s_ in steps:   # the inside->outside crossing along the normal nearest to the skin
        v = np.min([trilinear(F_, lo_, h, Q + Nq * s_) for F_, lo_ in use], axis=0)
        if prev is not None:
            cross = (prev < 0) & (v >= 0)
            frac = prev[cross] / (prev[cross] - v[cross])
            cand = s_ - h / 2 + frac * (h / 2)
            cur = bq[cross]
            take = np.isnan(cur) | ((cand > cur) if PICK == 'outer' else (np.abs(cand) < np.abs(cur)))
            bq[np.nonzero(cross)[0][take]] = cand[take]
        prev = v
    best[sel] = bq
miss = np.isnan(best)
best[hfmask] = 0.0
miss &= ~hfmask
E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
deg = np.bincount(E.ravel(), minlength=len(P)).astype(float)


def smooth(V, it):
    for _ in range(it):
        acc = np.zeros_like(V)
        np.add.at(acc, E[:, 0], V[E[:, 1]])
        np.add.at(acc, E[:, 1], V[E[:, 0]])
        V = 0.5 * V + 0.5 * acc / np.maximum(deg, 1)
    return V


# no crossing in the window: fill from the neighbours (in-painting), never jump to a far surface
D = np.where(miss, 0.0, np.clip(best, -0.04, 0.04))
for _ in range(40):
    D = np.where(miss, smooth(D, 1), D)
# robust smoothing: a vertex that disagrees with its neighbourhood by more than OUTLIER took another layer
for _ in range(8):
    Ds = smooth(D, 3)
    out = np.abs(D - Ds) > OUTLIER
    if not out.any():
        break
    D = np.where(out, Ds, D)
def _ball(V, sign, R, rows, cand):
    """Dilation (sign +1: max of V + o) or erosion (-1: min of V - o) of the displacement over a ball of
    radius R (o = the ball's height offset), at `rows`, from neighbours in `cand` facing the same way."""
    out = V.copy()
    tree = cKDTree(P[cand])
    for c0 in range(0, len(rows), 4000):
        idx = rows[c0:c0 + 4000]
        sd = cKDTree(P[idx]).sparse_distance_matrix(tree, R, output_type='ndarray')
        ii, jj = idx[sd['i']], cand[sd['j']]
        ok = np.einsum('ij,ij->i', N[ii], N[jj]) > 0.7
        ii, jj = ii[ok], jj[ok]
        o = np.sqrt(np.maximum(R ** 2 - sd['v'][ok] ** 2, 0)) - R
        if sign > 0:
            np.maximum.at(out, ii, V[jj] + o)
        else:
            np.minimum.at(out, ii, V[jj] - o)
    return out


_body = np.nonzero(~hfmask)[0]     # hands and feet are dense (MakeHuman fingers) and keep D = 0 anyway
if FILL > 0:
    # fill narrow trenches: a ball of radius FILL rolled over the displacement field from outside (closing of
    # the height field). Deep, narrow valleys between big muscles (rectus femoris / vastus lateralis, the
    # infraspinatus / lat step) otherwise project as ripples; the grooves below re-carve the borders softly
    Dc = _ball(_ball(D, 1, FILL, _body, _body), -1, FILL, _body, _body)
    log('fill: ball %.0f mm, %d vertices raised > 2 mm (max %.1f mm)' % (FILL * 1e3, ((Dc - D) > 0.002).sum(), (Dc - D).max() * 1e3))
    D = np.where(hfmask, D, Dc)
    del Dc
def _end(k, top):
    X = M[k]['positions']
    a = X[:, 1]
    return X[a >= np.percentile(a, 95)].mean(0) if top else X[a <= np.percentile(a, 5)].mean(0)


# joint zones (centre, radius): the lateral hip behind the trochanter, the knee, the elbow
ZC = {'hips': [(_end('femur_' + s_, True) + np.array([0.025 * sx, -0.02, -0.05]), 0.17) for s_, sx in (('l', 1), ('r', -1))],
      'knees': [(_end('femur_' + s_, False) + np.array([0, 0.03, 0]), 0.11) for s_ in 'lr'],
      'elbows': [(_end('humerus_' + s_, False), 0.10) for s_ in 'lr'],
      # the rear and side deltoid where it meets the infraspinatus, teres and trapezius
      'shoulders': [(_end('humerus_' + s_, True) + np.array([-0.03 * sx, -0.01, -0.06]), 0.13) for s_, sx in (('l', 1), ('r', -1))],
      # the upper back between and over the shoulder blades (small muscles under the trapezius)
      'back': [(np.array([0.0, _end('humerus_l', True)[1] - 0.12, M['scapula_l']['positions'][:, 2].min() - 0.02]), 0.24)]}


def zone_weight(X, zn):
    w = np.zeros(len(X))
    for c, rz in ZC[zn]:
        tz = np.clip((np.linalg.norm(X - c, axis=1) - 0.55 * rz) / (0.45 * rz), 0, 1)
        w = np.maximum(w, 1 - tz * tz * (3 - 2 * tz))
    return w


if FILL_ZONES:
    for zn, R in FILL_ZONES:
        for c, rz in ZC[zn]:
            dz = np.linalg.norm(P[_body] - c, axis=1)
            rows, cand = _body[dz < rz], _body[dz < rz + 2 * R]
            if not len(rows):
                continue
            Dc = _ball(_ball(D, 1, R, cand, _body), -1, R, rows, cand)
            tz = np.clip((np.linalg.norm(P[rows] - c, axis=1) - 0.55 * rz) / (0.45 * rz), 0, 1)
            w = 1 - tz * tz * (3 - 2 * tz)
            up = (Dc[rows] - D[rows]) * w
            D[rows] += up
            log('fill zone %s: ball %.0f mm over %d vertices, %d raised > 2 mm (max %.1f mm)' % (zn, R * 1e3, len(rows), (up > 0.002).sum(), up.max() * 1e3))
keep = smooth(hfmask.astype(float), 12)         # hands and feet keep their sculpted shape, blended at the joints
D = smooth(D, DSMOOTH) * (1 - np.clip(keep * 1.5, 0, 1))
if '--debug' in argv:
    np.savez_compressed(os.path.join(OUT, 'debug_projection.npz'), P=P, N=N, best=best, miss=miss, D=D, part=vpart)
    np.savez_compressed(os.path.join(OUT, 'debug_trunk.npz'), F=fields['trunk'][0], lo=fields['trunk'][1], h=h)
    from skimage.measure import marching_cubes
    os.makedirs(os.path.join(OUT, 'target'), exist_ok=True)
    for prt in ('trunk', 'arm_l'):
        F_, lo_ = fields[prt]
        vv, ff, _, _ = marching_cubes(F_, 0.0, spacing=(h, h, h))
        vv = vv + lo_
        ff = ff[:, ::-1].copy()
        nn = bxm_py.vertex_normals(vv, ff)
        uv = vv[:, :2].copy()
        tg, sg = bxm_py.tangents(vv, nn, uv, ff)
        bxm_py.write(os.path.join(OUT, 'target', prt + '.bxm'), [dict(id='body_surface', P=vv, N=nn, UV=uv, T=tg, S=sg, I=ff, sub=[('clay', 0, ff.size)])])
        log('debug: target %s iso-surface %d triangles' % (prt, len(ff)))
P0 = P.copy()
if PROJ == 'snake':
    # shrink-wrap: small steps toward the target along the current normals, with tangential relaxation (keeps the
    # triangles even) and a little curvature flow (rounds ridges before an offset could fold them)
    _dE = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    _cd = _dE[:, 0].astype(np.int64) * len(P) + _dE[:, 1]
    onb = np.zeros(len(P), bool)
    onb[_dE[~np.isin(_cd, _dE[:, 1].astype(np.int64) * len(P) + _dE[:, 0])].ravel()] = True
    free = 1 - np.clip(keep * 1.5, 0, 1)
    groups = [(np.nonzero(akey == key)[0], [fields[PARTS[ip]] for ip in range(len(PARTS)) if key >> ip & 1]) for key in np.unique(akey)]
    X = P.copy()
    for it in range(SNAKE_IT):
        Nx = normals(X, T)
        v = np.empty(len(X))
        for sel, use in groups:
            v[sel] = np.min([trilinear(F_, lo_, h, X[sel]) for F_, lo_ in use], axis=0)
        f = np.clip(-0.6 * v, -SNAKE_STEP, SNAKE_STEP)
        f[miss] = 0.0
        L = (_As @ X) / _ds[:, None] - X
        Ln = np.einsum('ij,ij->i', L, Nx)
        mv = Nx * f[:, None] + 0.5 * (L - Ln[:, None] * Nx) + KAPPA * Ln[:, None] * Nx
        mv[onb] = Nx[onb] * f[onb, None]
        X += free[:, None] * mv
        if it % 20 == 19:
            log('snake %d: |sdf| median %.1f mm, 95%% %.1f mm' % (it + 1, np.median(np.abs(v[~miss])) * 1e3, np.percentile(np.abs(v[~miss]), 95) * 1e3))
    P = X
else:
    P = P + N * D[:, None]
# untangle: where a triangle turned over, relax the positions around it
fn0 = np.cross(P0[T[:, 1]] - P0[T[:, 0]], P0[T[:, 2]] - P0[T[:, 0]])
for rnd in range(4):
    fn1 = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    flip = np.einsum('ij,ij->i', fn0, fn1) < 0
    if not flip.any():
        break
    fv = np.zeros(len(P))
    fv[T[flip].ravel()] = 1
    for _ in range(3):
        fv = np.maximum(fv, (_As @ fv) > 0)
    fvm = fv > 0
    for _ in range(10):
        P[fvm] = 0.5 * P[fvm] + 0.5 * ((_As @ P) / _ds[:, None])[fvm]
    log('untangle %d: %d turned triangles, %d vertices relaxed' % (rnd, flip.sum(), fvm.sum()))
    if '--debug' in argv and rnd == 0:
        a0 = np.linalg.norm(fn0[flip], axis=1) * 0.5
        cfl = P[T[flip]].mean(1)
        _pr = cKDTree(cfl).query_pairs(0.012, output_type='ndarray')
        _nc, _lb = connected_components(coo_matrix((np.ones(len(_pr)), (_pr[:, 0], _pr[:, 1])), shape=(len(cfl), len(cfl))), directed=False)
        _sz = np.bincount(_lb)
        for _i in np.argsort(-_sz)[:12]:
            log('    %5d flipped at %s (D mean %.1f mm, parts %s)' % (_sz[_i], cfl[_lb == _i].mean(0).round(3), D[T[flip][_lb == _i].ravel()].mean() * 1e3, np.bincount(vpart[T[flip][_lb == _i].ravel()], minlength=5)))
        log('  flipped: area median %.2e m2 (all faces %.2e), y-hist %s, hand/foot %d' % (np.median(a0), np.median(np.linalg.norm(fn0, axis=1) * 0.5), np.histogram(cfl[:, 1], bins=[0, 0.1, 0.5, 0.9, 1.1, 1.3, 1.5, 1.8])[0], hfmask[T[flip][:, 0]].sum()))
del P0

# the neck: the skin is open at the neck; extrude the ring up into the egg head so the neck runs into it
dirE = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
code = dirE[:, 0].astype(np.int64) * len(P) + dirE[:, 1]
rev = dirE[:, 1].astype(np.int64) * len(P) + dirE[:, 0]
bE = dirE[~np.isin(code, rev)]
if len(bE):
    nxt = dict(zip(bE[:, 0].tolist(), bE[:, 1].tolist()))
    start = max(nxt, key=lambda v: P[v, 1] * 0 - abs(P[v, 0]))   # any vertex of the (single) loop
    loop = [start]
    while nxt[loop[-1]] != start and len(loop) <= len(nxt):
        loop.append(nxt[loop[-1]])
    loop = np.array(loop)
    c0 = P[loop].mean(0)
    # taper the top 4 cm of the neck toward its axis so it tucks under the egg
    _Ln = np.linalg.norm(P[dirE[:, 0]] - P[dirE[:, 1]], axis=1)
    dn = dijkstra(coo_matrix((_Ln, (dirE[:, 0], dirE[:, 1])), shape=(len(P), len(P))).tocsr(), directed=False, indices=loop, min_only=True, limit=0.04)
    near_ring = np.isfinite(dn)
    f = 1 - NECK_TAPER * (1 - dn[near_ring] / 0.04) ** 2
    P[near_ring, 0] = c0[0] + (P[near_ring, 0] - c0[0]) * f
    P[near_ring, 2] = c0[2] + (P[near_ring, 2] - c0[2]) * f
    # a round, smooth ring: the radius about the neck axis and the height, smoothed along the loop
    rel = P[loop] - c0
    ang = np.arctan2(rel[:, 2], rel[:, 0])
    rr = np.hypot(rel[:, 0], rel[:, 2])
    from scipy.ndimage import gaussian_filter1d as _g1
    rr_s, y_s = _g1(rr, 6, mode='wrap'), _g1(P[loop, 1], 6, mode='wrap')
    P[loop, 0] = c0[0] + rr_s * np.cos(ang)
    P[loop, 2] = c0[2] + rr_s * np.sin(ang)
    P[loop, 1] = y_s
    ring = P[loop]
    head_c = HPv.mean(0)
    head_c[1] = 0.5 * (HPv[:, 1].min() + head_c[1])     # aim at the lower half of the head
    rings, newT, prev = [], [], loop
    nv = len(P)
    for kk in range(1, 7):
        sk = [0.97, 0.9, 0.8, 0.66, 0.5, 0.35][kk - 1]
        rk = ring.copy()
        wk = min(1.0, kk / 4)        # upward the rings turn round and level: a smooth stub, no ridges under the egg
        rk_r = (rr_s * (1 - wk) + rr_s.mean() * wk) * sk
        rk[:, 0] = c0[0] + rk_r * np.cos(ang)
        rk[:, 2] = c0[2] + rk_r * np.sin(ang)
        rk[:, 1] = y_s * (1 - wk) + y_s.mean() * wk
        rk += (head_c - c0) * (0.9 * kk / 6)     # along the neck axis, into the egg
        idx = nv + np.arange(len(loop))
        nv += len(loop)
        rings.append(rk)
        a_, b_ = prev, np.roll(prev, -1)
        a1, b1 = idx, np.roll(idx, -1)
        newT += [np.stack([b_, a_, a1], 1), np.stack([b_, a1, b1], 1)]
        prev = idx
    top = c0 + (head_c - c0) * 0.85
    newT.append(np.stack([np.roll(prev, -1), prev, np.full(len(prev), nv)], 1))
    neck_ring = rings[NECK_RING - 1].copy() if NECK_RING > 0 else None
    neck_inner = np.vstack(rings[NECK_RING:] + [top[None]]) if NECK_RING > 0 else None   # inside the egg
    P = np.vstack([P] + rings + [top[None]])
    T = np.vstack([T] + newT)
    log('neck: ring of %d vertices extruded into the head' % len(loop))
log('projected: displacement median %.1f mm, 95%% %.1f mm, %d without a crossing (filled)' % (np.median(np.abs(D)) * 1e3, np.percentile(np.abs(D), 95) * 1e3, miss.sum()))

# decimate to the budget
ob = to_blender(P, T, 'proj')
if len(T) > TRIS:
    md = ob.modifiers.new('dec', 'DECIMATE')
    md.ratio = TRIS / len(T)
    P, T = from_blender(ob)
# a light Taubin pass over the final mesh: removes the triangle-scale sawtooth the projection and the decimation
# leave along creases, without shrinking the forms. Hands and feet (and the neck tube) keep their shape.
if FINAL_SMOOTH > 0:
    _Ef = np.unique(np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1), axis=0)
    _Af = coo_matrix((np.ones(2 * len(_Ef)), (np.concatenate([_Ef[:, 0], _Ef[:, 1]]), np.concatenate([_Ef[:, 1], _Ef[:, 0]]))), shape=(len(P), len(P))).tocsr()
    _df = np.maximum(np.asarray(_Af.sum(1)).ravel(), 1)
    _hf = handfoot[cKDTree(SP).query(P)[1]].astype(float)
    for _ in range(4):
        _hf = np.maximum(_hf, 0.5 * (_Af @ _hf) / _df)
    _wf = (1 - _hf)[:, None]
    _dEf = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    _cdf = _dEf[:, 0].astype(np.int64) * len(P) + _dEf[:, 1]
    _bf = np.zeros(len(P), bool)
    _bf[_dEf[~np.isin(_cdf, _dEf[:, 1].astype(np.int64) * len(P) + _dEf[:, 0])].ravel()] = True
    _wf[_bf] = 0
    for _ in range(FINAL_SMOOTH):
        for lam in (0.5, -0.53):
            P = P + lam * _wf * ((_Af @ P) / _df[:, None] - P)
    log('final Taubin smoothing: %d iterations' % FINAL_SMOOTH)
    for zn, it in FINAL_ZONES:
        _wz = _wf * zone_weight(P, zn)[:, None]
        for _ in range(it):
            for lam in (0.5, -0.53):
                P = P + lam * _wz * ((_Af @ P) / _df[:, None] - P)
        log('final Taubin smoothing, zone %s: %d more iterations over %d vertices' % (zn, it, int((_wz[:, 0] > 0.01).sum())))

# ---------------------------------------------------------------- labels and grooves
N = normals(P, T)
LP = np.vstack([LPall, HPv])
LI = np.concatenate([LIall, np.full(len(HPv), 2)])
_, j = cKDTree(LP).query(P)
lab = LI[j].astype(int)
# what lies under the skin: the first labelled structure met going inward along the normal (nearest point if none)
offs = np.cumsum([0] + [len(m[0]) for m in label_mesh] + [len(HPv)])
BV = np.vstack([m[0] for m in label_mesh] + [HPv])
BT = np.vstack([m[1] + o for m, o in zip(label_mesh, offs[:-2])] + [HT + offs[-2]])
BL = np.concatenate([m[2] for m in label_mesh] + [np.full(len(HPv), 2)])
tri_lab = BL[BT[:, 0]]
bvh = BVHTree.FromPolygons(BV.tolist(), BT.tolist())
# sheets that lie over another muscle (the external oblique's aponeurosis over the rectus) let it show through:
# muscle_specs.json "label_over": the muscles that take the label where they lie within 15 mm under the sheet
lbase = [re.sub(r'_[lr]$', '', x.split('#')[0]) for x in labels]
OVER = {b: set(v['label_over']) for b, v in seg_dips.items() if isinstance(v, dict) and 'label_over' in v}
nhit = nover = 0
for i in range(len(P)):
    d = Vector(-N[i])
    loc, nor, fi, dist = bvh.ray_cast(Vector(P[i] + N[i] * 0.004), d, 0.05)
    if fi is None:
        continue
    l = tri_lab[fi]
    nhit += 1
    if lbase[l] in OVER:
        o2, rem = loc, 0.015
        for _ in range(4):
            loc2, _, fi2, d2 = bvh.ray_cast(o2 + d * 1e-4, d, rem)
            if fi2 is None:
                break
            if lbase[tri_lab[fi2]] in OVER[lbase[l]]:
                l = tri_lab[fi2]
                nover += 1
                break
            o2, rem = loc2, rem - d2
            if rem <= 0:
                break
    lab[i] = l
# bone under a thin muscle (ribs under the oblique): the muscle within 8 mm takes the label
mus = np.array([i >= 3 and S.get(x.split('#')[0], {}).get('tissue') == 'muscle' for i, x in enumerate(labels)])
# deep muscles that only surface through thin spots (the internal oblique under the external) are labelled as
# the superficial muscle nearby, like bone under a thin muscle
deep = np.array([any(w in x for w in DEEP_LABEL) for x in labels])
mpts = mus[LIall] & ~deep[LIall]
mtree = cKDTree(LPall[mpts])
isb = np.nonzero((lab == 1) | deep[lab])[0]
dd, jj = mtree.query(P[isb], distance_upper_bound=0.02)
okb = np.isfinite(dd)
lab[isb[okb]] = LIall[mpts][jj[okb]]
E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
nP, nL = len(P), len(labels)
A = coo_matrix((np.ones(2 * len(E)), (np.concatenate([E[:, 0], E[:, 1]]), np.concatenate([E[:, 1], E[:, 0]]))), shape=(nP, nP)).tocsr()
A.data[:] = 1.0
A = A + identity(nP, format='csr')
onehot = lambda l, rows=None: csr_matrix((np.ones(nP if rows is None else rows.sum()), ((np.arange(nP) if rows is None else np.nonzero(rows)[0]), l if rows is None else l[rows])), shape=(nP, nL))
# clean borders: diffuse the one-hot labels over the surface (about LABEL_SIGMA) and take the strongest
present, lab_c = np.unique(lab, return_inverse=True)
Xl = np.zeros((nP, len(present)), np.float32)
Xl[np.arange(nP), lab_c] = 1.0
An = A.multiply(1.0 / np.asarray(A.sum(1))).tocsr().astype(np.float32)
for _ in range(LABEL_SMOOTH):
    Xl = 0.5 * Xl + 0.5 * (An @ Xl)
lab = present[Xl.argmax(1)]
del Xl
for _ in range(6):                # islands smaller than LABEL_MIN vertices join their neighbours
    same = lab[E[:, 0]] == lab[E[:, 1]]
    _, comp = connected_components(coo_matrix((np.ones(same.sum()), (E[same, 0], E[same, 1])), shape=(nP, nP)), directed=False)
    small = np.bincount(comp)[comp] < LABEL_MIN
    if not small.any():
        break
    while small.any():
        C = A @ onehot(lab, ~small)
        got = np.asarray(C.sum(1)).ravel() > 0
        upd = small & got
        if not upd.any():
            break
        lab[upd] = np.asarray(C[upd].argmax(axis=1)).ravel()
        small &= ~upd
# a muscle is one piece of surface: pieces of a label away from its main region (an oblique island at the navel)
# join their neighbours, unless they are a real second region (at least 35% of the main one)
same = lab[E[:, 0]] == lab[E[:, 1]]
_, comp = connected_components(coo_matrix((np.ones(same.sum()), (E[same, 0], E[same, 1])), shape=(nP, nP)), directed=False)
csize = np.bincount(comp)
main = np.zeros(nL, np.int64)
np.maximum.at(main, lab, csize[comp])
stray = csize[comp] < 0.35 * main[lab]
nstray = stray.sum()
while stray.any():
    C = A @ onehot(lab, ~stray)
    got = np.asarray(C.sum(1)).ravel() > 0
    upd = stray & got
    if not upd.any():
        break
    lab[upd] = np.asarray(C[upd].argmax(axis=1)).ravel()
    stray &= ~upd
log('labels: %d%% from the inward ray (%d through sheets), %d after cleaning, %d stray vertices merged' % (100 * nhit // nP, nover, len(np.unique(lab)), nstray))
lab = lab.astype(np.uint16)
counts = {labels[i]: int(c) for i, c in zip(*np.unique(lab, return_counts=True))}
base_of = lambda k: k.split('#')[0]
side_of = lambda k: base_of(k)[-1] if base_of(k)[-2:] in ('_l', '_r') else 'c'
fam = lambda k: re.sub(r'^.*?_(part|head|portion|belly)_of_(the_)?', '', base_of(k)[:-2] if side_of(k) != 'c' else base_of(k)) + '|' + side_of(k)
major = np.array([i >= 3 and counts.get(labels[i], 0) >= 120 and S.get(base_of(labels[i]), {}).get('tissue') == 'muscle' for i in range(len(labels))])
E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
a, b = E[:, 0], E[:, 1]
la, lb = lab[a].astype(int), lab[b].astype(int)
border = (la != lb) & major[la] & major[lb]
famid = [fam(x) for x in labels]
same = np.array([famid[x] == famid[y] for x, y in zip(la[border], lb[border])], bool)
segm = np.array([base_of(labels[x]) == base_of(labels[y]) for x, y in zip(la[border], lb[border])], bool)
w_edge = np.where(segm, 1.4, np.where(same, 0.35, 1.0))     # rectus segments (six-pack) cut deepest
wt = np.zeros(len(P))
np.maximum.at(wt, a[border], w_edge)
np.maximum.at(wt, b[border], w_edge)
src = np.nonzero(wt > 0)[0]
if len(src) and GDEPTH > 0:
    L = np.linalg.norm(P[a] - P[b], axis=1)
    G = coo_matrix((np.concatenate([L, L]), (np.concatenate([a, b]), np.concatenate([b, a]))), shape=(len(P), len(P))).tocsr()
    dist, _, srcs = dijkstra(G, directed=False, indices=src, min_only=True, limit=3 * GWIDTH, return_predecessors=True)
    ok = np.isfinite(dist)
    depth = np.zeros(len(P))
    depth[ok] = GDEPTH * wt[srcs[ok]] * np.exp(-(dist[ok] / GWIDTH) ** 2)
    for _ in range(4):                      # soften the stair-steps of a border that follows triangle edges
        depth = 0.5 * depth + 0.5 * (An @ depth.astype(np.float32))
    P = P - N * depth[:, None]
    log('grooves along %d border vertices' % len(src))

# the head, its own piece. 'egg' (default): a mannequin egg (long axis from the chin up to the crown, tilted
# HEAD_TILT degrees back, radii from the head points) smoothly joined to a plug over the neck tube (the hull of
# its inner rings), so the neck enters the head with a fillet. 'hull': the older hull of the head points and the
# neck ring, subdivided and Taubin-smoothed (keeps broad facets).
if '--dump-head' in argv:
    np.savez(os.path.join(OUT, 'head_inputs.npz'), HPv=HPv, neck_ring=neck_ring, neck_inner=neck_inner)
if HEAD_MODE == 'egg' and neck_ring is not None:
    from skimage.measure import marching_cubes
    _t = np.radians(HEAD_TILT)
    _V = np.stack([[0, np.cos(_t), -np.sin(_t)], [1, 0, 0], [0, np.sin(_t), np.cos(_t)]], 1)   # columns: long, width, depth
    _c = 0.5 * (HPv.min(0) + HPv.max(0))
    _U = (HPv - _c) @ _V
    _c = _c + _V @ (0.5 * (np.percentile(_U, 99, 0) + np.percentile(_U, 1, 0)))
    _r = np.percentile(np.abs((HPv - _c) @ _V), 99, 0) * np.array([1.0, 0.94, 0.95])
    _pl = np.vstack([neck_ring, neck_inner])
    _hull = ConvexHull(_pl)
    _hh = 0.002
    _lo = np.minimum(HPv.min(0), _pl.min(0)) - 0.03
    _shape = np.ceil((np.maximum(HPv.max(0), _pl.max(0)) + 0.03 - _lo) / _hh).astype(int)
    _G = np.stack(np.meshgrid(*[_lo[i] + np.arange(_shape[i]) * _hh for i in range(3)], indexing='ij'), -1).reshape(-1, 3)
    _U = (_G - _c) @ _V
    _s = 1 - 0.14 * np.clip(-_U[:, 0] / _r[0], 0, 1)          # narrower toward the chin
    _egg = (np.linalg.norm(np.stack([_U[:, 0] / _r[0], _U[:, 1] / (_r[1] * _s), _U[:, 2] / (_r[2] * _s)], 1), axis=1) - 1) * _r[1]
    _plug = np.concatenate([np.max(_G[i:i + 50000] @ _hull.equations[:, :3].T + _hull.equations[:, 3], axis=1) for i in range(0, len(_G), 50000)])
    _k = 0.03
    _f = ndimage.gaussian_filter((-_k * np.logaddexp(-_egg / _k, -_plug / _k)).reshape(tuple(_shape)).astype(np.float32), 1.5)
    HPs, HTs, _, _ = marching_cubes(_f, 0.0, spacing=(_hh, _hh, _hh))
    HPs = HPs + _lo
    if signed_volume(HPs, HTs) < 0:
        HTs = HTs[:, ::-1].copy()
    HTs = np.ascontiguousarray(HTs)
    del _G, _U, _s, _egg, _plug, _f
    log('head: egg radii %s mm, tilt %.0f deg, %d vertices' % ((_r * 1e3).round().astype(int).tolist(), HEAD_TILT, len(HPs)))
else:
    if neck_ring is not None:
        HPall = np.vstack([HPv, neck_ring, neck_inner])
        hull = ConvexHull(HPall)
        hv = np.unique(hull.simplices)
        remap = -np.ones(len(HPall), int)
        remap[hv] = np.arange(len(hv))
        HPv, HT = HPall[hv], remap[hull.simplices]
        c = HPv.mean(0)
        fix = np.einsum('ij,ij->i', np.cross(HPv[HT[:, 1]] - HPv[HT[:, 0]], HPv[HT[:, 2]] - HPv[HT[:, 0]]), HPv[HT[:, 0]] - c) < 0
        HT[fix] = HT[fix][:, ::-1]
    ob = to_blender(HPv, HT, 'head')
    ms = ob.modifiers.new('sub', 'SUBSURF')
    ms.levels = 3
    HPs, HTs = from_blender(ob)
    _Eh = np.unique(np.sort(np.concatenate([HTs[:, [0, 1]], HTs[:, [1, 2]], HTs[:, [2, 0]]]), 1), axis=0)
    _Ah = coo_matrix((np.ones(2 * len(_Eh)), (np.concatenate([_Eh[:, 0], _Eh[:, 1]]), np.concatenate([_Eh[:, 1], _Eh[:, 0]]))), shape=(len(HPs), len(HPs))).tocsr()
    _dh = np.maximum(np.asarray(_Ah.sum(1)).ravel(), 1)[:, None]
    for _ in range(HEAD_SMOOTH):
        for lam in (0.6, -0.63):
            HPs = HPs + lam * ((_Ah @ HPs) / _dh - HPs)
oh = len(P)
P = np.vstack([P, HPs])
T = np.vstack([T, HTs + oh])
lab = np.concatenate([lab, np.full(len(HPs), 2, np.uint16)])

N = normals(P[:oh], T[:len(T) - len(HTs)])
NH = normals(HPs, HTs)
Nall = np.vstack([N, NH])
UV = np.stack([P[:, 0], P[:, 1]], 1)
Tg, Sg = bxm_py.tangents(P, Nall, UV, T)
bxm_py.write(os.path.join(OUT, 'surface.bxm'), [dict(id='body_surface', P=P, N=Nall, UV=UV, T=Tg, S=Sg, I=T, sub=[('clay', 0, T.size)])])
lab.tofile(os.path.join(OUT, 'surface_labels.bin'))
counts = {labels[i]: int(c) for i, c in zip(*np.unique(lab, return_counts=True))}
json.dump(dict(labels=labels, counts=counts, voxel=VOXEL, inset=INSET, vertices=int(len(P)), triangles=int(len(T))),
          open(os.path.join(OUT, 'surface_labels.json'), 'w'))
log('wrote %s: %d vertices, %d triangles, %d labels used' % (OUT, len(P), len(T), len(counts)))
