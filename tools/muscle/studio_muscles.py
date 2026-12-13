"""
Exact muscle regions on the studio body, taken from the atlas's real muscles.

The studio body (ai_surface.py) carries labels transferred from the clay build, whose muscles were
inflated for mass; inflation changes which muscle reaches the skin where (semitendinosus shrank, the
extensor digitorum longus and adductor magnus vanished from the surface). This puts the atlas itself
(Z-Anatomy / BodyParts3D, true shapes and layering) inside the studio body and labels each skin point
by the muscle that lies under it:

  1. pose      atlas points get the clay build's pose (pose.py: feet turned out; arms are not needed)
  2. match     every studio skin vertex finds its place on the clay skin through the registration
               (ai_surface.py registered/: the clay surface drawn onto the studio body, median 1.3 mm), so
               the projection runs in clay space where the posed atlas fits. (--space studio instead warps
               the atlas into the studio body per segment; it came out less symmetric and is kept for tests.)
  3. project   from every skin point in the region, a cone of rays goes inward: toward the bone axis in the
               thigh and shank (femur; tibia and fibula), against the smoothed normal elsewhere. The first
               muscle hit names the point. Deep muscles (layer 2+, DEEP) are skipped so a gap between two
               surface muscles is never given to what lies under them; bone and tendon name the point (bare
               skin) only when they are under 22 mm of tissue, otherwise the gap is filled from its
               neighbours; toes are bare. Thin fascia (iliotibial tract, retinacula, aponeuroses) is
               see-through, and the iliotibial tract keeps only the strip with no muscle close beneath it.
               Each vertex votes together with its mirror twin (the studio body is symmetric to 2 mm).
  4. clean     majority vote, small islands merged into their neighbours, then the borders snap to the
               sculpt's grooves (a random walker on concavity-weighted edges, within 25 mm of the border);
               the right side is the mirror of the left. Trunk labels the atlas would only reshuffle
               (aponeuroses over the abdomen and sacrum) keep their previous muscle.
  5. deep      (--deep) region muscles that do not reach the skin are carried into the studio body by
               the skin displacement field and kept 3 mm under the skin (deep.bxm), for an x-ray view.

  python studio_muscles.py -- <atlas dir> <clay ref dir> <registered dir> <studio dir> <out dir>
        [--region lower] [--deep] [--no-snap] [--band 0.025] [--space clay|studio]

  atlas dir       Assets/Anatomy (body.bxm, catalog.json)
  clay ref dir    the posed clay surface the studio body was registered from (surface.bxm)
  registered dir  ai_surface.py's <out>/registered (the clay surface drawn onto the studio body)
  studio dir      ai_surface.py's <out>: the studio surface with the labels carried from the clay build (not
                  Assets/ClayStudio, which already holds this script's output; the same inputs give the
                  same labels byte for byte)
  out dir         surface.bxm + surface_labels.{json,bin} (the region relabelled), studio_muscles.json
                  (per-muscle figures), deep.bxm + deep.json with --deep
"""
import sys
import os
import json
import time
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'anatomy-pipeline'))
sys.path.insert(0, HERE)
import bxm_py  # noqa: E402
from pose import Rig, LEG_GROUPS  # noqa: E402

T0 = time.time()


def log(*a):
    print('[%6.1fs]' % (time.time() - T0), *a, flush=True)


ARM_GROUPS = {'forearms', 'hands', 'biceps', 'triceps', 'shoulders', 'rotator_cuff'}
ARM_BONES = ('humerus', 'radius', 'ulna', 'hand', 'metacarp', 'capitate', 'hamate', 'lunate', 'pisiform',
             'scaphoid', 'trapezi', 'triquetrum', 'scapula', 'clavicle')
SEGMENTS = {
    'pelvis': ('hip_bone', 'sacrum', 'coccyx', 'lumbar_vertebra', 'fifth_lumbar', 'fourth_lumbar'),
    'thigh': ('femur', 'patella'),
    'shank': ('tibia', 'fibula'),
    'foot': ('talus', 'calcaneus', 'navicular', 'cuboid', 'cuneiform', 'metatarsal', 'finger_of_foot',
             'sesamoid_bones_of_foot'),
    'trunk': ('rib', 'costal_cartilage', 'thoracic_vertebra', 'sternum', 'xiphoid', 'manubrium'),
}
# thin sheets the rays pass through (the muscle under them names the skin)
SEE_THROUGH = ('iliotibial_tract', 'retinaculum', 'aponeurosis', 'transverse_metatarsal_ligament',
               'inguinal_ligament', 'thoracolumbar_fascia', 'linea_alba', 'tendon_of_extensor_digitorum_longus',
               'iliopectineal_arch', 'tendinous_arch')
# atlas muscles marked layer 1 that lie under others on a living leg (tibialis posterior, plantaris: under
# the calf; the deep layers of the sole): shown only in the x-ray view, never as a skin region
DEEP = ('tibialis_posterior', 'plantaris', 'popliteus', 'lumbrical', 'quadratus_plantae', 'plantar_interossei',
        'adductor_hallucis', 'lateral_head_of_flexor_hallucis_brevis', 'opponens_digiti_minimi')
SUBCUTANEOUS = 0.022   # a bone this close under the (clay) skin shows through it
REGIONS = {
    # skin to relabel: below the iliac crest (y in the pack frame) or already labelled with a leg group
    'lower': dict(y_max=1.02, groups=LEG_GROUPS),
}


# ---- mesh helpers ---------------------------------------------------------------------------------------
def normals(P, T):
    fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    N = np.zeros_like(P)
    for i in range(3):
        np.add.at(N, T[:, i], fn)
    return N / (np.linalg.norm(N, axis=1, keepdims=True) + 1e-12)


def graph(T, n):
    r = np.concatenate([T[:, 0], T[:, 1], T[:, 2], T[:, 1], T[:, 2], T[:, 0]])
    c = np.concatenate([T[:, 1], T[:, 2], T[:, 0], T[:, 0], T[:, 1], T[:, 2]])
    A = coo_matrix((np.ones(len(r)), (r, c)), shape=(n, n)).tocsr()
    A.data[:] = 1
    return A, np.asarray(A.sum(1)).ravel()


def read_surface(d):
    _, M = bxm_py.read(os.path.join(d, 'surface.bxm'))
    s = M['body_surface']
    return s['positions'].astype(np.float64), s['indices'].reshape(-1, 3).astype(np.int64)


def kabsch(X, Y, w=None):
    """Rigid R, t minimising sum w |R x + t - y|^2."""
    w = np.ones(len(X)) if w is None else w
    w = w / w.sum()
    cx, cy = w @ X, w @ Y
    H = (X - cx).T @ ((Y - cy) * w[:, None])
    U, _, Vt = np.linalg.svd(H)
    D = np.diag([1, 1, np.sign(np.linalg.det(Vt.T @ U.T))])
    R = Vt.T @ D @ U.T
    return R, cy - R @ cx


# ---- 1-2: pose and warp ---------------------------------------------------------------------------------
class Warp:
    """Clay space -> studio space: per-segment rigid moves blended by bone distance, plus the residual
    surface displacement faded from the skin to the bone."""

    def __init__(self, bones, P, R, fit, sigma=0.012):
        self.sigma = sigma
        self.trees, self.names = [], []
        for seg, keys in SEGMENTS.items():
            for sd in (('l', 'r') if seg in ('thigh', 'shank', 'foot') else ('',)):
                pts = [B for k, B in bones.items() if any(b in k for b in keys) and
                       (not sd or k.endswith('_' + sd))]
                if seg in ('pelvis', 'trunk'):
                    pts = [B for k, B in bones.items() if any(b in k for b in keys)]
                if not pts:
                    continue
                self.trees.append(cKDTree(np.vstack(pts)[::2]))
                self.names.append(seg + ('_' + sd if sd else ''))
        self.bone_tree = cKDTree(np.vstack([t.data for t in self.trees]))
        # surface correspondences: the clay surface P and where the registration put it on the studio body
        W = self.weights(P)
        self.moves = []
        for s, name in enumerate(self.names):
            sel = (W[:, s] > 0.9) & fit
            Rm, t = kabsch(P[sel], R[sel])
            self.moves.append((Rm, t))
            ang = np.degrees(np.arccos(np.clip((np.trace(Rm) - 1) / 2, -1, 1)))
            log('  segment %-8s %6d surface points, turn %4.1f deg, move %s mm'
                % (name, sel.sum(), ang, np.round((Rm @ P[sel].mean(0) + t - P[sel].mean(0)) * 1e3)))
        self.P = P
        self.res = R - self.rigid(P, W)
        self.surf = cKDTree(P)
        log('  residual after the segment moves: median %.1f mm, 95%% %.1f mm'
            % tuple(np.percentile(np.linalg.norm(self.res, axis=1), [50, 95]) * 1e3))

    def weights(self, X):
        D = np.stack([t.query(X)[0] for t in self.trees], 1)
        W = np.exp(-(D - D.min(1, keepdims=True)) / self.sigma)
        return W / W.sum(1, keepdims=True)

    def rigid(self, X, W=None):
        W = self.weights(X) if W is None else W
        out = np.zeros_like(X)
        for s, (Rm, t) in enumerate(self.moves):
            out += W[:, s:s + 1] * (X @ Rm.T + t)
        return out

    def __call__(self, X, k=16):
        X = np.asarray(X, float)
        d, j = self.surf.query(X, k=k)
        w = 1.0 / (d + 0.002) ** 2
        w /= w.sum(1, keepdims=True)
        res = np.einsum('ik,ikj->ij', w, self.res[j])
        db, _ = self.bone_tree.query(X)
        f = db / (db + d[:, 0] + 1e-9)              # 1 at the skin, 0 at the bone
        return self.rigid(X) + f[:, None] * res


# ---- 3: projection ---------------------------------------------------------------------------------------
def cone(n, deg, k):
    """k unit directions at angle deg around each row of n (plus n itself first)."""
    a = np.where(np.abs(n[:, :1]) < 0.9, np.array([[1.0, 0, 0]]), np.array([[0, 1.0, 0]]))
    u = np.cross(n, a)
    u /= np.linalg.norm(u, axis=1, keepdims=True)
    v = np.cross(n, u)
    out = [n]
    s, c = np.sin(np.radians(deg)), np.cos(np.radians(deg))
    for i in range(k):
        phi = 2 * np.pi * i / k
        out.append(c * n + s * (np.cos(phi) * u + np.sin(phi) * v))
    return out


def project(O, D0, sel, meshes, depth=0.12, spread=9.0, nring=6):
    """Rays from O[sel] along D0[sel] (inward unit directions) and a cone around them; returns per vertex
    the voted structure index (-1: nothing hit), the first hit's depth and the iliotibial-style sheet hit.
    meshes: list of (id, P, T, kind), kind 'muscle' | 'block' (bone, tendon) | 'sheet'."""
    import bpy  # noqa: F401  (loads mathutils)
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector

    def bvh(items):
        Ps, Ts, owner, off = [], [], [], 0
        for i, (_, P, T, _) in items:
            Ps.append(P)
            Ts.append(T + off)
            owner.append(np.full(len(T), i))
            off += len(P)
        P, T = np.vstack(Ps), np.vstack(Ts)
        return BVHTree.FromPolygons(P.tolist(), T.tolist(), epsilon=0.0), np.concatenate(owner)

    solid = [(i, m) for i, m in enumerate(meshes) if m[3] in ('muscle', 'block')]
    sheet = [(i, m) for i, m in enumerate(meshes) if m[3] == 'sheet']
    tree, owner = bvh(solid)
    stree, sowner = bvh(sheet) if sheet else (None, None)
    idx = np.nonzero(sel)[0]
    dirs = cone(D0[idx], spread, nring)
    K = len(meshes)
    votes = np.zeros((len(idx), K + 1), np.float32)          # last column: nothing hit
    first = np.full(len(idx), np.inf)
    sheet_hit = np.full(len(idx), -1)
    sheet_d = np.full(len(idx), np.inf)
    O = O[idx]
    for r, D in enumerate(dirs):
        wgt = 2.0 if r == 0 else 1.0
        for a in range(len(idx)):
            o, dv = Vector(O[a]), Vector(D[a])
            loc, _, fi, dist = tree.ray_cast(o, dv, depth)
            if fi is None:
                votes[a, K] += wgt
                continue
            m = owner[fi]
            votes[a, m] += wgt
            if r == 0:
                first[a] = dist
                if stree is not None:
                    sl, _, sf, sd = stree.ray_cast(o, dv, depth)
                    if sf is not None:
                        sheet_hit[a], sheet_d[a] = sowner[sf], sd
    return idx, votes, first, sheet_hit, sheet_d


def axis_of(P, lo=0.08, hi=0.88):
    """The long axis of a bone (or bone pair) as a segment between fractions lo..hi of its length."""
    c = P.mean(0)
    u = np.linalg.svd(P - c, full_matrices=False)[2][0]
    t = (P - c) @ u
    t0, t1 = t.min(), t.max()
    return c + u * (t0 + lo * (t1 - t0)), c + u * (t0 + hi * (t1 - t0))


def closest_on_segment(X, a, b):
    ab = b - a
    t = np.clip((X - a) @ ab / (ab @ ab), 0, 1)
    return a + t[:, None] * ab


def inward_directions(O, N, bones, sigma=0.015):
    """Inward ray directions: in the thigh and the shank, toward the bone axis (femur; tibia with fibula),
    so every muscle keeps its share of the limb's circumference however far the skin lies from it (the
    built body is much bigger than the atlas); elsewhere against the skin normal."""
    segs = {}
    for sd in ('l', 'r'):
        fem = np.vstack([bones['femur_' + sd]])
        shk = np.vstack([bones['tibia_' + sd], bones['fibula_' + sd]])
        segs['thigh_' + sd] = (fem, axis_of(fem, 0.12, 0.90))
        segs['shank_' + sd] = (shk, axis_of(shk, 0.10, 0.90))
        segs['foot_' + sd] = (np.vstack([B for k, B in bones.items() if k.endswith('_' + sd) and any(
            f in k for f in SEGMENTS['foot'])]), None)
    segs['pelvis'] = (np.vstack([B for k, B in bones.items() if any(f in k for f in SEGMENTS['pelvis'])]), None)
    names = list(segs)
    Dist = np.stack([cKDTree(segs[k][0][::2]).query(O)[0] for k in names], 1)
    W = np.exp(-(Dist - Dist.min(1, keepdims=True)) / sigma)
    W /= W.sum(1, keepdims=True)
    D = np.zeros_like(O)
    for s, k in enumerate(names):
        ax = segs[k][1]
        if ax is None:
            d = -N
        else:
            d = closest_on_segment(O, *ax) - O
            d /= np.linalg.norm(d, axis=1, keepdims=True) + 1e-12
        D += W[:, s:s + 1] * d
    return D / (np.linalg.norm(D, axis=1, keepdims=True) + 1e-12)


def fill(L, A, todo):
    """Unknown vertices (todo) take the label of the nearest known vertex along the mesh (breadth-first)."""
    L = L.copy()
    indptr, indices = A.indptr, A.indices
    front = np.nonzero(~todo)[0]
    todo = todo.copy()
    while todo.any():
        nb_rows = np.repeat(front, np.diff(indptr)[front])
        nb = indices[np.concatenate([np.arange(indptr[v], indptr[v + 1]) for v in front])] if len(front) else []
        if len(nb) == 0:
            break
        m = todo[nb]
        new, src = nb[m], nb_rows[m]
        if len(new) == 0:
            break
        new, first = np.unique(new, return_index=True)
        L[new] = L[src[first]]
        todo[new] = False
        front = new
    return L


def majority(L, A, keep, rounds=3, self_w=1.5):
    rows, cols = A.nonzero()
    n = len(L)
    K = int(L.max()) + 1
    for _ in range(rounds):
        votes = coo_matrix((np.ones(len(rows)), (rows, L[cols])), shape=(n, K)).tocsr()
        votes = votes + coo_matrix((np.full(n, self_w), (np.arange(n), L)), shape=(n, K)).tocsr()
        sm = np.asarray(votes.argmax(1)).ravel()
        L = np.where(keep, L, sm)
    return L


def components(mask, A):
    from scipy.sparse.csgraph import connected_components
    idx = np.nonzero(mask)[0]
    sub = A[idx][:, idx]
    nc, cl = connected_components(sub, directed=False)
    return idx, cl, nc


def drop_islands(L, A, region, frac=0.03, min_v=40):
    """Regions of a label that are small next to that label's largest region join their neighbours."""
    rows, cols = A.nonzero()
    changed = 0
    for lb in np.unique(L[region]):
        idx, cl, nc = components(region & (L == lb), A)
        if nc < 2:
            continue
        sizes = np.bincount(cl)
        big = sizes.max()
        for c in np.nonzero((sizes < frac * big) | (sizes < min_v))[0]:
            if sizes[c] == big:
                continue
            vs = idx[cl == c]
            m = np.isin(rows, vs) & ~np.isin(cols, vs)
            nb = L[cols[m]]
            if len(nb):
                L[vs] = np.bincount(nb).argmax()
                changed += len(vs)
    return L, changed


MIRROR_X = 0.001     # the studio body's plane of symmetry (x, metres)
SIDE_TOL = 0.004     # metres from the midline beyond which a skin point has a side


def swap_side(k):
    for a, b in (('_l#', '_r#'), ('_r#', '_l#')):
        if a in k:
            return k.replace(a, b)
    if k.endswith('_l'):
        return k[:-2] + '_r'
    if k.endswith('_r'):
        return k[:-2] + '_l'
    return k


def mirror_index(Q):
    """For each vertex, the nearest vertex to its mirror image across x = MIRROR_X."""
    M = Q * np.array([-1.0, 1, 1]) + np.array([2 * MIRROR_X, 0, 0])
    return cKDTree(Q).query(M)[1]


# ---- 4b: borders onto the sculpt's grooves ------------------------------------------------------------------
def concavity(P, T, A, deg, smooth=4):
    """> 0 in a valley, < 0 on a ridge, normalised so the 95th percentile of |c| is 1."""
    N = normals(P, T)
    Ps = P.copy()
    for _ in range(2):
        Ps = 0.5 * Ps + 0.5 * (A @ Ps) / deg[:, None]
    c = np.einsum('ij,ij->i', (A @ Ps) / deg[:, None] - Ps, N)
    for _ in range(smooth):
        c = 0.5 * c + 0.5 * (A @ c) / deg
    return c / np.percentile(np.abs(c), 95)


def snap_to_grooves(P, T, L, region, band=0.025, beta=5.0, prior=0.02, frac=0.35):
    """Random walker on the mesh: vertices within `band` of a label border (less for a narrow muscle, so
    every muscle keeps a core) are re-decided between the labels whose cores surround them; walks cross the
    sculpt's valleys reluctantly (edge weight exp(-beta * valley depth)), so the borders settle in the
    grooves the sculptor drew between muscles, and a weak pull toward the projected label keeps them where
    the surface is smooth. Outside `region` nothing changes."""
    from scipy.sparse import diags, vstack as svstack, hstack as shstack, csr_matrix
    from scipy.sparse.csgraph import dijkstra
    from scipy.sparse.linalg import splu
    n = len(P)
    A, deg = graph(T, n)
    c = concavity(P, T, A, deg)
    rows, cols = A.nonzero()
    elen = np.linalg.norm(P[rows] - P[cols], axis=1)
    # geodesic distance to the nearest border (a virtual source joined to every border vertex)
    border = np.zeros(n, bool)
    border[rows[(L[rows] != L[cols])]] = True
    border &= region
    G = coo_matrix((elen, (rows, cols)), shape=(n + 1, n + 1)).tocsr()
    src = np.nonzero(border)[0]
    G = G + coo_matrix((np.full(len(src), 1e-9), (np.full(len(src), n), src)), shape=(n + 1, n + 1)).tocsr()
    dist = dijkstra(G, indices=n, limit=0.08)[:n]
    dist[~np.isfinite(dist)] = 0.08
    width = np.zeros(L.max() + 1)
    np.maximum.at(width, L[region], dist[region])
    free = region & (dist < np.minimum(band, frac * width[L]))
    # weights: reluctant across valleys
    cv = 0.5 * (c[rows] + c[cols])
    W = coo_matrix((np.exp(-beta * np.clip(cv, 0, None)) + 1e-3, (rows, cols)), shape=(n, n)).tocsr()
    Lap = diags(np.asarray(W.sum(1)).ravel()) - W
    u = np.nonzero(free)[0]
    sd = np.nonzero(~free)[0]
    Luu = Lap[u][:, u] + diags(np.full(len(u), prior))
    Lus = Lap[u][:, sd]
    labs = np.unique(np.concatenate([L[u], L[sd[np.asarray(abs(Lus).sum(0)).ravel() > 0]]]))
    li = {l: i for i, l in enumerate(labs)}
    Sd = np.zeros((len(sd), len(labs)), np.float32)
    m = np.isin(L[sd], labs)
    Sd[np.nonzero(m)[0], [li[l] for l in L[sd][m]]] = 1
    Pu = np.zeros((len(u), len(labs)), np.float32)
    Pu[np.arange(len(u)), [li[l] for l in L[u]]] = prior
    rhs = -(Lus @ Sd) + Pu
    lu = splu(Luu.tocsc())
    X = lu.solve(np.asarray(rhs, np.float64))
    out = L.copy()
    out[u] = labs[X.argmax(1)]
    log('grooves: %d border-band vertices re-decided between %d labels, %d changed'
        % (len(u), len(labs), (out != L).sum()))
    return out


# ---- 5: deep muscles into the studio body ---------------------------------------------------------------
class SkinField:
    """A displacement known on a closed skin, carried inside it: from each point, rays in 42 directions
    find the skin around it, and their displacements are averaged with weights 1/distance (a cheap
    mean-value interpolation). A point near the bone gets the average of the whole limb's skin: the
    limb's move (the studio legs stand apart) without the bulk the skin gained."""

    def __init__(self, P, T, D):
        import bpy  # noqa: F401
        from mathutils.bvhtree import BVHTree
        self.P, self.T, self.D = P, T, D
        self.bvh = BVHTree.FromPolygons(P.tolist(), T.tolist(), epsilon=0.0)
        g = (1 + 5 ** 0.5) / 2                               # icosahedron, subdivided once: 42 directions
        V = np.array([[-1, g, 0], [1, g, 0], [-1, -g, 0], [1, -g, 0], [0, -1, g], [0, 1, g], [0, -1, -g],
                      [0, 1, -g], [g, 0, -1], [g, 0, 1], [-g, 0, -1], [-g, 0, 1]], float)
        F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2),
             (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11),
             (6, 2, 10), (8, 6, 7), (9, 8, 1)]
        E = {tuple(sorted((a, b))) for f in F for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0]))}
        V = np.vstack([V] + [0.5 * (V[a] + V[b]) for a, b in E])
        self.dirs = V / np.linalg.norm(V, axis=1, keepdims=True)

    def __call__(self, X, reach=0.5):
        from mathutils import Vector
        out = np.zeros_like(X)
        dv = [Vector(d) for d in self.dirs]
        for i, x in enumerate(X):
            o = Vector(x)
            acc, wsum = np.zeros(3), 0.0
            for d in dv:
                loc, _, f, dist = self.bvh.ray_cast(o, d, reach)
                if f is None:
                    continue
                t = self.T[f]
                q = np.array(loc)
                bw = 1.0 / (np.linalg.norm(self.P[t] - q, axis=1) + 1e-6)
                disp = (bw[:, None] * self.D[t]).sum(0) / bw.sum()
                w = 1.0 / max(dist, 1e-3)
                acc += w * disp
                wsum += w
            out[i] = acc / wsum if wsum else 0.0
        return out


# ---- main -------------------------------------------------------------------------------------------------
def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    ATLAS, REF, REG, STUDIO, OUT = argv[:5]
    region = REGIONS[argv[argv.index('--region') + 1] if '--region' in argv else 'lower']
    space = argv[argv.index('--space') + 1] if '--space' in argv else 'clay'
    os.makedirs(OUT, exist_ok=True)

    cat = json.load(open(os.path.join(ATLAS, 'catalog.json')))
    CS = {s['id']: s for s in cat['structures']}
    _, M = bxm_py.read(os.path.join(ATLAS, 'body.bxm'))
    bones = {k: m['positions'].astype(float) for k, m in M.items() if CS.get(k, {}).get('tissue') == 'bone'}
    rig = Rig(bones)

    def posed(P):
        return rig.pose(P, np.ones(len(P), bool))
    pbones = {k: posed(P) for k, P in bones.items()}

    P, TP = read_surface(REF)
    R, _ = read_surface(REG)
    Q, TQ = read_surface(STUDIO)
    names = json.load(open(os.path.join(STUDIO, 'surface_labels.json')))['labels']
    L0 = np.fromfile(os.path.join(STUDIO, 'surface_labels.bin'), dtype=np.uint16).astype(np.int64)
    log('studio surface %d vertices, %d labels; clay reference %d vertices' % (len(Q), len(names), len(P)))

    group = {s['id']: s.get('group') for s in cat['structures']}
    rn = json.load(open(os.path.join(REF, 'surface_labels.json')))['labels']
    rl = np.fromfile(os.path.join(REF, 'surface_labels.bin'), dtype=np.uint16).astype(np.int64)
    rg = np.array([group.get(n.split('#')[0]) for n in rn], object)
    fit = ~np.isin(rg, list(ARM_GROUPS) + ['head', 'neck', 'jaw'])[rl] & ~np.isin(np.array(rn, object), ['head'])[rl]
    log('warp: segment moves from the registration (%d of %d surface points: no arms or head)'
        % (fit.sum(), len(P)))
    warp = Warp({k: v for k, v in pbones.items() if not any(a in k for a in ARM_BONES)}, P, R, fit)

    # structures for the projection: everything below the chest that is not an arm
    meshes = []
    for k, m in M.items():
        s = CS.get(k)
        if s is None or s['tissue'] == 'eye' or s.get('group') in ARM_GROUPS or any(a in k for a in ARM_BONES):
            continue
        if s['min'][1] > region['y_max'] + 0.15:
            continue
        X = posed(m['positions'].astype(float))
        if space == 'studio':
            X = warp(X)
        T = m['indices'].reshape(-1, 3).astype(np.int64)
        kind = 'sheet' if any(t in k for t in SEE_THROUGH) else (
            ('muscle' if s.get('layer', 1) <= 1 and not any(t in k for t in DEEP) else 'deep')
            if s['tissue'] == 'muscle' else 'block')
        meshes.append((k, X, T, kind))
    log('%d structures warped into the studio body (%d muscles, %d sheets)'
        % (len(meshes), sum(m[3] == 'muscle' for m in meshes), sum(m[3] == 'sheet' for m in meshes)))

    base = [n.split('#')[0] for n in names]
    gl = np.array([group.get(b) for b in base], object)
    arm = np.isin(gl, list(ARM_GROUPS))
    sel = ((Q[:, 1] < region['y_max']) & ~arm[L0]) | np.isin(gl, list(region['groups']))[L0]
    A, deg = graph(TQ, len(Q))
    if space == 'studio':
        O, NO = Q, normals(Q, TQ)
        G, gdeg = A, deg
    else:
        # each studio point at its place on the clay skin (the registration's correspondence), so the rays
        # start from the skin the atlas was built under
        d, j = cKDTree(R).query(Q, k=4)
        w = 1.0 / (d + 1e-5)
        w /= w.sum(1, keepdims=True)
        O = np.einsum('ik,ikj->ij', w, P[j])
        NP = normals(P, TP)
        G, gdeg = graph(TP, len(P))
        for _ in range(12):
            NP = 0.5 * NP + 0.5 * (G @ NP) / gdeg[:, None]
        NO = np.einsum('ik,ikj->ij', w, NP[j])
        log('studio -> clay correspondence: median %.1f mm from the registered surface' % (np.median(d[:, 0]) * 1e3))
    if space == 'studio':
        for _ in range(12):                               # follow the body, not the sculpt's fine detail
            NO = 0.5 * NO + 0.5 * (A @ NO) / deg[:, None]
    NO /= np.linalg.norm(NO, axis=1, keepdims=True)
    D0 = inward_directions(O, NO, pbones) if space == 'clay' else -NO
    log('projecting %d skin points (%s space)' % (sel.sum(), space))
    idx, votes, first, sheet_hit, sheet_d = project(O, D0, sel, meshes)
    # the studio body is left-right symmetric (mirror distance ~2 mm): each point also counts the votes of its
    # mirror image (sides swapped), which halves the noise of the correspondence and the rays
    mir = mirror_index(Q)
    pos = -np.ones(len(Q), np.int64)
    pos[idx] = np.arange(len(idx))
    mi = pos[mir[idx]]
    ids = [m[0] for m in meshes]
    where = {k: i for i, k in enumerate(ids)}
    perm = np.array([where.get(swap_side(k), i) for i, k in enumerate(ids)] + [len(ids)])
    ok = mi >= 0
    votes[ok] += votes[mi[ok]][:, perm]
    hit = votes.argmax(1)
    hit[hit == len(meshes)] = -1
    del votes
    # a sided structure names skin on its own side only: where the thighs nearly touch, the correspondence can
    # cross to the other leg (the inner thigh found the other side's gracilis and semimembranosus). The muscle
    # found is the right one, so it becomes its twin.
    side_x = Q[idx, 0] - MIRROR_X
    sfx = np.array([1 if k.endswith('_l') else -1 if k.endswith('_r') else 0 for k in ids] + [0])
    wrong = (sfx[hit] * np.sign(side_x) < 0) & (np.abs(side_x) > SIDE_TOL)
    hit[wrong] = perm[hit[wrong]]
    log('hits on the wrong side swapped to their twin: %d skin points' % wrong.sum())
    # a bone or tendon hit names the skin only where it lies just under it (shin, kneecap, ankle bones,
    # crest of the pelvis, Achilles tendon); deeper, the ray went through a gap between two muscles
    bone_keys = [k for k in pbones if not any(a in k for a in ARM_BONES)]
    bone_pts = np.vstack([pbones[k][::2] for k in bone_keys])
    bone_of = np.concatenate([np.full(len(pbones[k][::2]), i) for i, k in enumerate(bone_keys)])
    d_bone, j_bone = cKDTree(bone_pts).query(O[idx])
    toe = np.array(['finger_of_foot' in bone_keys[b] for b in bone_of[j_bone]])
    log('projection done')

    # names: atlas ids; segmented labels (rectus abdominis #0..3) take the segment of the nearest old vertex
    new_names = list(names)
    name_ix = {n: i for i, n in enumerate(new_names)}

    def label_of(k):
        if k not in name_ix:
            name_ix[k] = len(new_names)
            new_names.append(k)
        return name_ix[k]
    def lgroup(Lx):
        lg = np.array([group.get(n.split('#')[0]) in region['groups'] or n.split('#')[0] in ('none', 'bone')
                       for n in names])
        return lg[Lx]
    seg_trees = {}
    for i, b in enumerate(base):
        if '#' in names[i]:
            seg_trees.setdefault(b, []).append(i)
    seg_trees = {b: (cKDTree(Q[np.isin(L0, ix)]), L0[np.isin(L0, ix)]) for b, ix in seg_trees.items()}
    L = L0.copy()
    none_ix, bone_ix = label_of('none'), label_of('bone')
    gap = np.zeros(len(Q), bool)
    for a, v in enumerate(idx):
        h = hit[a]
        if toe[a]:
            L[v] = bone_ix                                # the toes carry tendons only
            continue
        if h < 0:
            gap[v] = True
            continue
        k, _, _, kind = meshes[h]
        if kind == 'block':
            # skin over a bone or tendon; a sheet in front of it (iliotibial tract) keeps the sheet
            if sheet_hit[a] >= 0 and 'iliotibial' in meshes[sheet_hit[a]][0] and sheet_d[a] < first[a]:
                L[v] = label_of(meshes[sheet_hit[a]][0])
            elif d_bone[a] < SUBCUTANEOUS or 'tendon' in k:
                L[v] = bone_ix
            else:
                gap[v] = True
            continue
        if sheet_hit[a] >= 0 and 'iliotibial' in meshes[sheet_hit[a]][0] and first[a] - sheet_d[a] > 0.02:
            L[v] = label_of(meshes[sheet_hit[a]][0])        # the band lies well clear of any muscle here
            continue
        if k in seg_trees:
            t, lb = seg_trees[k]
            L[v] = lb[t.query(Q[v])[1]]
        else:
            L[v] = label_of(k)
    # this pass decides the leg muscles: where both the old and the new label belong to the trunk (an
    # oblique's or the latissimus' aponeurosis lies over the rectus abdominis and the sacrum in the atlas),
    # the old label stays
    def trunk_kept(L):
        lg = np.array([group.get(n.split('#')[0]) in region['groups'] or n.split('#')[0] in ('none', 'bone')
                       for n in new_names])
        keep = sel & ~lg[L] & ~lg[L0]
        return np.where(keep, L0, L)
    L[gap] = L0[gap]
    L = trunk_kept(L)
    gap &= lgroup(L0)
    L = fill(L, A, gap)
    log('gaps between muscles filled from their neighbours: %d skin points' % gap.sum())
    L = majority(L, A, ~sel, rounds=3)
    L, ch = drop_islands(L, A, sel)
    L = majority(L, A, ~sel, rounds=2)
    log('islands merged: %d vertices' % ch)
    if '--no-snap' not in argv:
        L = snap_to_grooves(Q, TQ, L, sel, band=float(argv[argv.index('--band') + 1]) if '--band' in argv else 0.025)
        L, ch = drop_islands(L, A, sel)
        L = majority(L, A, ~sel, rounds=2)
    # the left side keeps no right-side label (cleanup can carry one across a border), then exact symmetry: the
    # right side takes the left side's labels, mirrored
    left = np.where(sel & (Q[:, 0] > MIRROR_X + SIDE_TOL))[0]
    nm = [new_names[i] for i in L[left]]
    stray = np.array([n.split('#')[0].endswith('_r') for n in nm], bool)
    for i in np.where(stray)[0]:
        L[left[i]] = label_of(swap_side(nm[i]))
    log('right-side labels left on the left side, swapped: %d skin points' % stray.sum())
    right = sel & (Q[:, 0] < MIRROR_X)
    src = mir[right]
    names_now = new_names
    sw = np.array([label_of(swap_side(n)) for n in list(names_now)])
    L[right] = sw[L[src]]
    L = trunk_kept(L)
    log('right side mirrored from the left: %d skin points' % right.sum())

    # write
    _, MS = bxm_py.read(os.path.join(STUDIO, 'surface.bxm'))
    import shutil
    shutil.copy(os.path.join(STUDIO, 'surface.bxm'), os.path.join(OUT, 'surface.bxm'))
    used = np.unique(L)
    remap = -np.ones(len(new_names), np.int64)
    remap[used] = np.arange(len(used))
    out_names = [new_names[i] for i in used]
    L = remap[L]
    meta = json.load(open(os.path.join(STUDIO, 'surface_labels.json')))
    meta['labels'] = out_names
    cnt = np.bincount(L, minlength=len(out_names))
    meta['counts'] = {n: int(c) for n, c in zip(out_names, cnt) if c}
    meta['vertices'], meta['triangles'] = int(len(Q)), int(len(TQ))
    meta['studio_muscles'] = dict(region=argv[argv.index('--region') + 1] if '--region' in argv else 'lower',
                                  relabelled=int(sel.sum()))
    json.dump(meta, open(os.path.join(OUT, 'surface_labels.json'), 'w'))
    L.astype(np.uint16).tofile(os.path.join(OUT, 'surface_labels.bin'))
    rep = {}
    for i, n in enumerate(out_names):
        c = int((L == i).sum())
        if group.get(n.split('#')[0]) in region['groups'] or n in ('none', 'bone'):
            old = names.index(n) if n in names else -1
            rep[n] = dict(vertices=c, before=int((L0 == old).sum()) if old >= 0 else 0)
    json.dump(rep, open(os.path.join(OUT, 'studio_muscles.json'), 'w'), indent=1)
    log('wrote %s: %d labels' % (OUT, len(out_names)))

    if '--deep' in argv:
        # 5: the muscles that never reach the skin, as meshes inside the studio body
        on_skin = {n.split('#')[0] for n in out_names}
        # every region muscle that is not on the final skin: the deep ones, and surface-layer ones the studio
        # body hides (the external anal sphincter between the buttocks)
        deep = [m for m in meshes if m[3] in ('deep', 'muscle') and m[0] not in on_skin and group.get(m[0]) in region['groups']]
        disp = SkinField(P, TP, R - P)
        NQs = normals(Q, TQ)
        qtree = cKDTree(Q)
        items, ids = [], []
        for k, X, T, _ in deep:
            Y = X + disp(X)
            # anything that pokes through the studio skin (foot edge, perineum: the studio body is slimmer
            # there) is drawn back to 3 mm under it
            d, j = qtree.query(Y)
            h = np.einsum('ij,ij->i', Y - Q[j], NQs[j])
            out = h > -0.003
            Y[out] -= (h[out] + 0.003)[:, None] * NQs[j[out]]
            N = normals(Y, T)
            items.append(dict(id=k, P=Y, N=N, UV=np.zeros((len(Y), 2)), I=T.astype(np.uint32)))
            ids.append(k)
        for it in items:
            it['T'], it['S'] = bxm_py.tangents(it['P'], it['N'], it['UV'], it['I'].reshape(-1, 3).astype(np.int64))
            it['sub'] = [('muscle', 0, it['I'].size)]
        bxm_py.write(os.path.join(OUT, 'deep.bxm'), items)
        json.dump(dict(deep=ids, note='lower-body muscles that never reach the skin, warped from the atlas '
                       'into the studio body (studio_muscles.py --deep); shown in the x-ray view'),
                  open(os.path.join(OUT, 'deep.json'), 'w'), indent=1)
        log('deep: %d muscles -> deep.bxm' % len(ids))


if __name__ == '__main__':
    main()
