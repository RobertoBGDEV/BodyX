"""
Derived body surface: the clay "mannequin" skin made from the muscles themselves.

  python surface.py -- <pack dir> <out dir> [--voxel 0.002] [--groove 0.001] [--smooth 8] [--tris 300000]

<pack dir> holds body.bxm + catalog.json (the atlas, or a rebuild.py output). The surface is the union of
  - every muscle (face and jaw muscles excepted) and the superficial connective sheets, each shrunk by
    `groove` along its normals so neighbouring muscles meet in a soft groove instead of fusing,
  - every bone below the skull, dilated by a thin layer of soft tissue,
  - a neutral mannequin head: the convex hull of the cranium, cheekbones and jaw (no nose, eyes or mouth),
voxel-remeshed (OpenVDB, through Blender's remesher) into one closed shell, then rebuilt volumetrically:
occupancy on a voxel grid (internal cavities filled, crevices narrower than ~2 x `close` closed, the hands
left open so the fingers stay apart), signed distance blurred by `blur` voxels, marching cubes, decimation.
Grooves are then carved on purpose along the borders between major muscles (`groove-depth` between
different muscles, a third of it between parts of one muscle such as the deltoid's), not left to chance.
Every vertex is labelled with the structure under it (nearest muscle, 'bone' or 'head').

Writes <out>/surface.bxm (one mesh 'body_surface', material 'clay'), <out>/surface_labels.json
({labels: [...], counts: {...}}) and <out>/surface_labels.bin (uint16 label index per vertex).
"""
import sys
import os
import json
import time
import numpy as np
from scipy.spatial import cKDTree, ConvexHull

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'tools', 'anatomy-pipeline'))
import bxm_py  # noqa: E402
import bpy  # noqa: E402

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
PACK, OUT = argv[0], argv[1]


def opt(k, d):
    return type(d)(argv[argv.index('--' + k) + 1]) if '--' + k in argv else d


VOXEL = opt('voxel', 0.003)
GROOVE = opt('groove', 0.0)          # optional shrink of each muscle before the union
BLUR = opt('blur', 1.2)              # voxels
CLOSE = opt('close', 1)              # voxels
GDEPTH = opt('groove-depth', 0.0018)
GWIDTH = opt('groove-width', 0.0028)
MIN_EXPOSURE = opt('min-exposure', 0.05)
TRIS = opt('tris', 300000)
BONE_PAD = opt('bone-pad', 0.0025)
HEAD_PAD = opt('head-pad', 0.004)
os.makedirs(OUT, exist_ok=True)
t0 = time.time()
log = lambda *a: print('[%5.1fs]' % (time.time() - t0), *a, flush=True)

header, M = bxm_py.read(os.path.join(PACK, 'body.bxm'))
cat = json.load(open(os.path.join(PACK, 'catalog.json')))
S = {s['id']: s for s in cat['structures']}

SKIP_GROUPS = {'head', 'jaw'}
CONNECTIVE_KEEP = ('iliotibial', 'thoracolumbar', 'calcaneal_tendon', 'aponeurosis', 'retinaculum', 'tendon_of', 'patellar')
CONNECTIVE_SKIP = ('linea_alba', 'epicranial', 'tendinous_ring', 'trochlea', 'digastric')
HEAD_HULL_SKIP = ('nasal', 'alar', 'septal', 'concha', 'vomer', 'lacrimal', 'ethmoid', 'incisor', 'canine', 'premolar',
                  'molar', 'malleus', 'incus', 'stapes', 'hyoid', 'atlas_c1', 'axis_c2')


def welded_normals(P, T):
    key = np.round(P / 1e-6).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    W = np.zeros((inv.max() + 1, 3))
    for i in range(3):
        np.add.at(W, inv[T[:, i]], n)
    W /= np.maximum(np.linalg.norm(W, axis=1, keepdims=True), 1e-12)
    N = W[inv]
    vol = np.einsum('ij,ij->i', P[T[:, 0]], np.cross(P[T[:, 1]], P[T[:, 2]])).sum() / 6
    return -N if vol < 0 else N


def head_bone(k):
    s = S[k]
    return s['tissue'] == 'bone' and s['min'][1] > 1.49 and not any(w in k for w in ('hyoid', 'atlas_c1', 'axis_c2'))


parts, label_pts, label_ids = [], [], []
labels = ['none', 'bone', 'head']
for k, s in S.items():
    if k not in M:
        continue
    P, T = M[k]['positions'], M[k]['indices'].reshape(-1, 3)
    tissue = s['tissue']
    if tissue == 'muscle':
        if s.get('group') in SKIP_GROUPS or s['center'][1] > 1.53:
            continue
        if not s.get('rebuilt') and s.get('exposure', 0) < MIN_EXPOSURE and s.get('group') not in ('hands', 'feet'):
            continue
        N = welded_normals(P, T)
        parts.append((P - N * GROOVE, T))
        labels.append(k)
        label_pts.append(P)
        label_ids.append(np.full(len(P), len(labels) - 1))
    elif tissue == 'connective':
        if any(w in k for w in CONNECTIVE_SKIP) or not any(w in k for w in CONNECTIVE_KEEP):
            continue
        parts.append((P, T))
        labels.append(k)
        label_pts.append(P)
        label_ids.append(np.full(len(P), len(labels) - 1))
    elif tissue == 'bone' and not head_bone(k):
        N = welded_normals(P, T)
        parts.append((P + N * BONE_PAD, T))
        label_pts.append(P)
        label_ids.append(np.full(len(P), 1))

# neutral head: convex hull of the skull without the nose, ears, teeth
HP = np.vstack([M[k]['positions'] for k in S if k in M and head_bone(k) and not any(w in k for w in HEAD_HULL_SKIP)])
hull = ConvexHull(HP)
hv = np.unique(hull.simplices)
remap = -np.ones(len(HP), int)
remap[hv] = np.arange(len(hv))
HPv, HT = HP[hv], remap[hull.simplices]
c = HPv.mean(0)
fix = np.einsum('ij,ij->i', np.cross(HPv[HT[:, 1]] - HPv[HT[:, 0]], HPv[HT[:, 2]] - HPv[HT[:, 0]]), HPv[HT[:, 0]] - c) < 0
HT[fix] = HT[fix][:, ::-1]
HN = welded_normals(HPv, HT)
parts.append((HPv + HN * HEAD_PAD, HT))
label_pts.append(HPv + HN * HEAD_PAD)
label_ids.append(np.full(len(HPv), 2))
log('union of %d parts (%d labelled structures)' % (len(parts), len(labels) - 3))

# ---------------------------------------------------------------- Blender: union -> voxel remesh -> smooth -> decimate
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob)
offs = np.cumsum([0] + [len(p) for p, _ in parts])
AP = np.vstack([p for p, _ in parts]).astype(np.float32)
AT = np.vstack([t + o for (_, t), o in zip(parts, offs[:-1])]).astype(np.int32)
me = bpy.data.meshes.new('union')
me.vertices.add(len(AP))
me.vertices.foreach_set('co', AP.ravel())
me.loops.add(AT.size)
me.loops.foreach_set('vertex_index', AT.ravel())
me.polygons.add(len(AT))
me.polygons.foreach_set('loop_start', np.arange(0, AT.size, 3, dtype=np.int32))
me.polygons.foreach_set('loop_total', np.full(len(AT), 3, np.int32))
me.update()
ob = bpy.data.objects.new('union', me)
bpy.context.scene.collection.objects.link(ob)
m1 = ob.modifiers.new('remesh', 'REMESH')
m1.mode, m1.voxel_size, m1.adaptivity = 'VOXEL', VOXEL, 0.0
dg = bpy.context.evaluated_depsgraph_get()
me2 = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
me2.calc_loop_triangles()
UP = np.zeros(len(me2.vertices) * 3, np.float32)
me2.vertices.foreach_get('co', UP)
UP = UP.reshape(-1, 3).astype(np.float64)
UT = np.zeros(len(me2.loop_triangles) * 3, np.int32)
me2.loop_triangles.foreach_get('vertices', UT)
UT = UT.reshape(-1, 3)
log('union shell: %d vertices' % len(UP))

# ---------------------------------------------------------------- occupancy grid by ray parity along +z
from mathutils.bvhtree import BVHTree
from scipy import ndimage
from skimage.measure import marching_cubes
h = VOXEL
lo = UP.min(0) - 4 * h
hi = UP.max(0) + 4 * h
nx, ny, nz = np.ceil((hi - lo) / h).astype(int) + 1
bvh = BVHTree.FromPolygons(UP.tolist(), UT.tolist())
occ = np.zeros((nx, ny, nz), bool)
zs = lo[2] + np.arange(nz) * h
for ix in range(nx):
    x = lo[0] + ix * h
    for iy in range(ny):
        y = lo[1] + iy * h
        z, hits = lo[2] - h, []
        while True:
            loc, nrm, _, d = bvh.ray_cast((x, y, z), (0.0, 0.0, 1.0), hi[2] - z + h)
            if loc is None:
                break
            hits.append(loc[2])
            z = loc[2] + 1e-5
        for a, b in zip(hits[0::2], hits[1::2]):
            occ[ix, iy, (zs >= a) & (zs <= b)] = True
log('occupancy %dx%dx%d, %.1f%% filled' % (nx, ny, nz, 100 * occ.mean()))
occ = ndimage.binary_fill_holes(occ)
if CLOSE > 0:
    ball = ndimage.generate_binary_structure(3, 1)
    ball = ndimage.iterate_structure(ball, CLOSE)
    closed = ndimage.binary_closing(occ, structure=ball, border_value=0)
    # hands stay open (fingers apart): below the hips and outside the thighs
    X, Y = np.meshgrid(lo[0] + np.arange(nx) * h, lo[1] + np.arange(ny) * h, indexing='ij')
    hand = ((np.abs(X) > 0.19) & (Y < 0.98))[:, :, None]
    occ = np.where(hand, occ, closed)
sdf = (ndimage.distance_transform_edt(~occ) - ndimage.distance_transform_edt(occ)) * h
sdf = ndimage.gaussian_filter(sdf, BLUR)
V, F, _, _ = marching_cubes(sdf, level=0.0, spacing=(h, h, h))
V += lo
log('marching cubes: %d vertices, %d triangles' % (len(V), len(F)))

me2b = bpy.data.meshes.new('mc')
me2b.vertices.add(len(V))
me2b.vertices.foreach_set('co', V.astype(np.float32).ravel())
me2b.loops.add(F.size)
me2b.loops.foreach_set('vertex_index', F.astype(np.int32).ravel())
me2b.polygons.add(len(F))
me2b.polygons.foreach_set('loop_start', np.arange(0, F.size, 3, dtype=np.int32))
me2b.polygons.foreach_set('loop_total', np.full(len(F), 3, np.int32))
me2b.update()
ob2 = bpy.data.objects.new('surf', me2b)
bpy.context.scene.collection.objects.link(ob2)
n_tri0 = len(F)
m3 = ob2.modifiers.new('dec', 'DECIMATE')
m3.ratio = min(1.0, TRIS / max(n_tri0, 1))
dg = bpy.context.evaluated_depsgraph_get()
me3 = bpy.data.meshes.new_from_object(ob2.evaluated_get(dg))
me3.calc_loop_triangles()
P = np.zeros(len(me3.vertices) * 3, np.float32)
me3.vertices.foreach_get('co', P)
P = P.reshape(-1, 3).astype(np.float64)
T = np.zeros(len(me3.loop_triangles) * 3, np.int32)
me3.loop_triangles.foreach_get('vertices', T)
T = T.reshape(-1, 3).astype(np.int64)
# keep the largest connected piece (drops voxel crumbs)
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
_, comp = connected_components(coo_matrix((np.ones(len(E)), (E[:, 0], E[:, 1])), shape=(len(P), len(P))), directed=False)
big = np.bincount(comp).argmax()
keepv = comp == big
keept = keepv[T[:, 0]]
newi = -np.ones(len(P), int)
newi[keepv] = np.arange(keepv.sum())
P, T = P[keepv], newi[T[keept]]
log('surface: %d vertices, %d triangles (%d pieces dropped)' % (len(P), len(T), comp.max()))

# ---------------------------------------------------------------- labels: the structure under each vertex
LP = np.vstack(label_pts)
LI = np.concatenate(label_ids)
_, j = cKDTree(LP).query(P)
lab = LI[j].astype(np.uint16)
counts = {labels[i]: int(c) for i, c in zip(*np.unique(lab, return_counts=True))}

N = bxm_py.vertex_normals(P, T)
vol0 = np.einsum('ij,ij->i', P[T[:, 0]], np.cross(P[T[:, 1]], P[T[:, 2]])).sum() / 6
if vol0 < 0:
    N = -N
# ---------------------------------------------------------------- grooves along the borders between major muscles
fam = lambda k: __import__('re').sub(r'^.*?_(part|head|portion|belly)_of_(the_)?', '', k[:-2] if k[-2:] in ('_l', '_r') else k)
major = np.array([i >= 3 and counts.get(labels[i], 0) >= 150 and S.get(labels[i], {}).get('tissue') == 'muscle' for i in range(len(labels))])
E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
a, b = E[:, 0], E[:, 1]
la, lb = lab[a].astype(int), lab[b].astype(int)
border = (la != lb) & major[la] & major[lb]
famid = {i: fam(labels[i]) for i in range(len(labels))}
same = np.array([famid[x] == famid[y] for x, y in zip(la[border], lb[border])])
wt = np.zeros(len(P))
np.maximum.at(wt, a[border], np.where(same, 0.35, 1.0))
np.maximum.at(wt, b[border], np.where(same, 0.35, 1.0))
src = np.nonzero(wt > 0)[0]
if len(src):
    L = np.linalg.norm(P[a] - P[b], axis=1)
    G = coo_matrix((np.concatenate([L, L]), (np.concatenate([a, b]), np.concatenate([b, a]))), shape=(len(P), len(P))).tocsr()
    dist, _, srcs = dijkstra(G, directed=False, indices=src, min_only=True, limit=3 * GWIDTH, return_predecessors=True)
    ok = np.isfinite(dist)
    depth = np.zeros(len(P))
    depth[ok] = GDEPTH * wt[srcs[ok]] * np.exp(-(dist[ok] / GWIDTH) ** 2)
    P = P - N * depth[:, None]
    log('grooves: %d border vertices, max depth %.1f mm' % (len(src), depth.max() * 1e3))
N = bxm_py.vertex_normals(P, T)
vol = np.einsum('ij,ij->i', P[T[:, 0]], np.cross(P[T[:, 1]], P[T[:, 2]])).sum() / 6
if vol < 0:
    T = T[:, ::-1]
    N = bxm_py.vertex_normals(P, T)
UV = np.stack([P[:, 0], P[:, 1]], 1)
Tg, Sg = bxm_py.tangents(P, N, UV, T)
bxm_py.write(os.path.join(OUT, 'surface.bxm'), [dict(id='body_surface', P=P, N=N, UV=UV, T=Tg, S=Sg, I=T, sub=[('clay', 0, T.size)])])
lab.tofile(os.path.join(OUT, 'surface_labels.bin'))
json.dump(dict(labels=labels, counts=counts, voxel=VOXEL, groove=GROOVE, vertices=int(len(P)), triangles=int(len(T))),
          open(os.path.join(OUT, 'surface_labels.json'), 'w'))
log('wrote %s (volume %.1f L, %d labels used)' % (OUT, abs(vol) * 1e3, len(counts)))
