"""
Muscle-by-muscle rebuild library (docs/muscle-rework-plan.md, sections 4 and 5).

Fit-then-regenerate: an atlas muscle gives the anatomy (where it attaches, the path it takes, how its
cross-sections change, where it is tendon). From that the muscle is regenerated as a clean, smooth
grid of cross-section loops:

  1. weld the atlas mesh (the pack splits vertices along UV seams)
  2. origin and insertion patches: the muscle's vertices touching its curated origin and insertion
     bones (tools/anatomy-pipeline/reference/muscle_attachments.json)
  3. a fibre coordinate t on the surface: 0 at the origin patch, 1 at the insertion patch, from
     geodesic distances along the mesh (fusiform and fan muscles alike)
  4. cross-section loops: the isolines of t at K stations, resampled to N points, aligned
  5. smoothing: low-pass around each loop (Fourier) and along the muscle (Gaussian)
  6. athletic shaping: the belly grows away from the bone it lies on, tendons stay thin; the growth
     is solved to hit a target volume
  7. ends capped onto the bone surface (attachments stay exact); bone and neighbour penetration
     pushed out
The result is a quad grid: u around the muscle, v along its fibres (fibre maps line up for free).
Needs numpy, scipy and mathutils (Blender's bpy module).
"""
import os
import re
import json
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter1d, gaussian_filter
import bpy  # noqa: F401  (loads mathutils)
from mathutils.bvhtree import BVHTree
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, 'tools', 'anatomy-pipeline'))
import bxm_py  # noqa: E402

ATTACH = json.load(open(os.path.join(REPO, 'tools', 'anatomy-pipeline', 'reference', 'muscle_attachments.json')))
ALIAS = ATTACH['aliases']


def base_id(sid):
    return sid[:-2] if sid[-2:] in ('_l', '_r') else sid


def family(base):
    """The whole muscle a part belongs to: 'clavicular_part_of_deltoid_muscle' -> 'deltoid_muscle'."""
    return re.sub(r'^.*?_(part|head|portion|belly|fibres|fibers)_of_(the_)?', '', base)


def side_of(sid):
    return sid[-1] if sid[-2:] in ('_l', '_r') else 'c'


def pats(lst):
    return [re.compile(ALIAS[p[1:]] if p.startswith('@') else p) for p in lst]


# ---------------------------------------------------------------- pack access
class Pack:
    def __init__(self, bxm, catalog):
        self.header, self.M = bxm_py.read(bxm)
        self.catalog = json.load(open(catalog))
        self.S = {s['id']: s for s in self.catalog['structures']}
        self.bones = [k for k, s in self.S.items() if s['tissue'] == 'bone' and k in self.M]
        P = [self.M[k]['positions'] for k in self.bones]
        self.BP = np.vstack(P)
        self.BL = np.concatenate([np.full(len(p), i) for i, p in enumerate(P)])
        self.btree = cKDTree(self.BP)
        self._bvh = {}

    def tris(self, k, kinds=None):
        m = self.M[k]
        flat = m['indices'].reshape(-1)
        out, mat = [], []
        for sm in m['submeshes']:
            if kinds is None or sm['material'] in kinds:
                t = flat[sm['start']:sm['start'] + sm['count']].reshape(-1, 3)
                out.append(t)
                mat += [sm['material']] * len(t)
        return np.vstack(out), np.array(mat)

    def bvh(self, keys):
        key = tuple(sorted(keys))
        if key not in self._bvh:
            P_, T_, off = [], [], 0
            for k in key:
                t, _ = self.tris(k)
                P_.append(self.M[k]['positions'])
                T_.append(t + off)
                off += len(self.M[k]['positions'])
            self._bvh[key] = BVHTree.FromPolygons(np.vstack(P_).tolist(), np.vstack(T_).tolist())
        return self._bvh[key]

    def side_bones(self, side):
        return [b for b in self.bones if side_of(b) in (side, 'c')]


# ---------------------------------------------------------------- geometry helpers
def weld(P, T, tol=1e-6):
    key = np.round(P / tol).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    inv = inv.reshape(-1)
    T2 = inv[T]
    T2 = T2[(T2[:, 0] != T2[:, 1]) & (T2[:, 1] != T2[:, 2]) & (T2[:, 0] != T2[:, 2])]
    return P[first], T2, inv


def edges_of(T):
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    e = np.sort(e, axis=1)
    return np.unique(e, axis=0)


def volume(P, T):
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    return float(np.einsum('ij,ij->i', a, np.cross(b, c)).sum() / 6.0)


def vertex_normals(P, T):
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    N = np.zeros_like(P)
    for i in range(3):
        np.add.at(N, T[:, i], n)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


# ---------------------------------------------------------------- attachments
def attachment_patches(pack, sid, d=0.005):
    """Origin and insertion vertex sets (welded indices) of an atlas muscle, with the bones they touch."""
    s = pack.S[sid]
    spec = ATTACH['muscles'].get(s['base']) or ATTACH['muscles'].get(s['base'].strip('()'))
    T, mat = pack.tris(sid)
    P, Tw, inv = weld(pack.M[sid]['positions'], T)
    side = side_of(sid)
    dist, j = pack.btree.query(P, distance_upper_bound=d)
    ok = np.isfinite(dist)
    bone_of = np.full(len(P), -1)
    bone_of[ok] = pack.BL[j[ok]]
    names = np.array([base_id(b) for b in pack.bones])
    sides = np.array([side_of(b) for b in pack.bones])
    info = {'id': sid, 'base': s['base'], 'spec': spec}
    if spec is None:
        return P, Tw, mat, None, None, info
    o_p, i_p = pats(spec['o']), pats(spec['i'][:1])
    good_side = (sides == side) | (sides == 'c') if side != 'c' else np.ones(len(sides), bool)
    is_ins_bone = np.array([any(p.search(n) for p in i_p) for n in names]) & good_side
    is_org_bone = np.array([any(p.search(n) for p in o_p) for n in names]) & good_side & ~is_ins_bone
    O = np.nonzero(ok & (bone_of >= 0) & is_org_bone[np.maximum(bone_of, 0)])[0]
    I = np.nonzero(ok & (bone_of >= 0) & is_ins_bone[np.maximum(bone_of, 0)])[0]
    info['origin_bones'] = sorted({pack.bones[b] for b in bone_of[O]})
    info['insertion_bones'] = sorted({pack.bones[b] for b in bone_of[I]})
    info['origin_n'], info['insertion_n'] = int(len(O)), int(len(I))
    return P, Tw, mat, O, I, info


def fallback_end(P, other, axis_sign=1.0, frac=0.04):
    """When a patch is missing: the vertices at the far end of the muscle's long axis from the other end."""
    X = P - P.mean(0)
    _, V = np.linalg.eigh(X.T @ X)
    a = V[:, -1]
    s = X @ a
    if other is not None and len(other):
        if (P[other] - P.mean(0)).mean(0) @ a > 0:
            s = -s
    lo = np.quantile(s, 1 - frac)
    return np.nonzero(s >= lo)[0]


# ---------------------------------------------------------------- the fibre coordinate
def geodesic_t(P, T, O, I, smooth_it=30):
    E = edges_of(T)
    w = np.linalg.norm(P[E[:, 0]] - P[E[:, 1]], axis=1)
    n = len(P)
    G = coo_matrix((np.r_[w, w], (np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]])), shape=(n, n)).tocsr()
    dO = dijkstra(G, indices=O, min_only=True)
    dI = dijkstra(G, indices=I, min_only=True)
    big = np.nanmax(np.where(np.isfinite(dO), dO, np.nan)) if np.isfinite(dO).any() else 1.0
    dO = np.where(np.isfinite(dO), dO, big)
    dI = np.where(np.isfinite(dI), dI, big)
    t = dO / np.maximum(dO + dI, 1e-9)
    # light smoothing with the patches held: isolines without zig-zags
    fixed = np.zeros(n, bool)
    fixed[O] = True
    fixed[I] = True
    t[O], t[I] = 0.0, 1.0
    deg = np.bincount(E.ravel(), minlength=n).astype(float)
    for _ in range(smooth_it):
        acc = np.zeros(n)
        np.add.at(acc, E[:, 0], t[E[:, 1]])
        np.add.at(acc, E[:, 1], t[E[:, 0]])
        tn = acc / np.maximum(deg, 1)
        t = np.where(fixed, t, 0.5 * t + 0.5 * tn)
    return t


def isoline_loops(P, T, t, c):
    """Closed loops (and open chains) of the level set t = c, as lists of 3D points."""
    tv = t[T] - c
    s = np.sign(tv)
    s[s == 0] = 1e-9
    cross = (s[:, [0, 1, 2]] * s[:, [1, 2, 0]]) < 0           # edges (0,1) (1,2) (2,0) crossed
    sel = np.nonzero(cross.sum(1) == 2)[0]
    if len(sel) == 0:
        return []
    pts, adj = {}, {}

    def ep(a, b):
        key = (min(a, b), max(a, b))
        if key not in pts:
            ta, tb = t[a] - c, t[b] - c
            f = ta / (ta - tb)
            pts[key] = P[a] + f * (P[b] - P[a])
        return key

    pairs = ((0, 1), (1, 2), (2, 0))
    for f in sel:
        ks = [ep(T[f, a], T[f, b]) for e, (a, b) in enumerate(pairs) if cross[f, e]]
        k0, k1 = ks
        adj.setdefault(k0, []).append(k1)
        adj.setdefault(k1, []).append(k0)
    seen, loops = set(), []
    for start in adj:
        if start in seen:
            continue
        chain = [start]
        seen.add(start)
        prev, cur = None, start
        while True:
            nxt = [x for x in adj[cur] if x != prev and x not in seen]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            chain.append(cur)
            seen.add(cur)
        closed = start in adj[cur] and len(chain) > 2
        loops.append((np.array([pts[k] for k in chain]), closed))
    return loops


def resample_loop(L, N):
    L = np.vstack([L, L[:1]])
    seg = np.linalg.norm(np.diff(L, axis=0), axis=1)
    s = np.r_[0, np.cumsum(seg)]
    u = np.linspace(0, s[-1], N, endpoint=False)
    return np.stack([np.interp(u, s, L[:, k]) for k in range(3)], 1)


def fourier_smooth(X, keep):
    """X: (N, 3) closed loop; keep the lowest `keep` harmonics."""
    F = np.fft.rfft(X, axis=0)
    F[keep + 1:] = 0
    return np.fft.irfft(F, n=len(X), axis=0)


# ---------------------------------------------------------------- regenerate
def stations(K, lo=0.012, hi=0.988):
    x = (1 - np.cos(np.pi * np.arange(K) / (K - 1))) / 2
    return lo + (hi - lo) * x


def build_grid(P, T, t, tendon_v, K=48, N=96, harmonics=18, sigma_k=0.9):
    ts = stations(K)
    loops, tf = [], []
    prev = None
    ref = None
    for c in ts:
        cand = isoline_loops(P, T, t, c)
        if not cand:
            loops.append(None); tf.append(1.0); continue
        L, closed = max(cand, key=lambda x: (x[1], len(x[0])))
        X = resample_loop(L, N)
        cen = X.mean(0)
        # consistent winding: loop normal along the muscle's direction of travel
        nrm = np.cross(X - cen, np.roll(X, -1, 0) - cen).sum(0)
        if prev is not None:
            travel = cen - prev.mean(0)
            if nrm @ travel < 0:
                X = X[::-1]
        elif ref is None:
            pass
        # consistent start: the cyclic shift closest to the previous loop
        if prev is not None:
            best = min(range(N), key=lambda r: np.sum((np.roll(X, -r, 0) - prev) ** 2))
            X = np.roll(X, -best, 0)
        loops.append(X)
        prev = X
        # tendon share of this loop: interpolate the per-vertex tendon value at the loop's points
        d, j = cKDTree(P).query(X)
        tf.append(float(tendon_v[j].mean()))
    # fill missing stations by interpolation
    idx = [i for i, L in enumerate(loops) if L is not None]
    if len(idx) < 4:
        raise RuntimeError('too few cross-sections (%d)' % len(idx))
    G = np.zeros((K, N, 3))
    for k in range(K):
        if loops[k] is not None:
            G[k] = loops[k]
        else:
            a = max([i for i in idx if i < k], default=idx[0])
            b = min([i for i in idx if i > k], default=idx[-1])
            w = 0 if a == b else (k - a) / (b - a)
            G[k] = (1 - w) * G[a] + w * G[b] if loops[a] is not None else G[b]
    # first pass for the winding/start of stations before the first found one
    # smoothing around (Fourier) and along (Gaussian, ends held)
    for k in range(K):
        G[k] = fourier_smooth(G[k], harmonics)
    Gs = gaussian_filter1d(G, sigma_k, axis=0, mode='nearest')
    Gs[0], Gs[-1] = G[0], G[-1]
    return ts, Gs, np.array(tf)


# fibre texture scale, as the atlas (build_model.py): one tile = 8 bundles of 2.8 mm across, 70 mm along
U_TILE, V_TILE = 8 * 0.0028, 0.07


def grid_mesh(G, ts, cap=True):
    """Quad grid (K stations x N around) with a UV seam column and fan caps.
    Returns positions, triangles, uv (real-scale fibre UVs: v along the fibres), per-triangle station
    index and, per vertex, the welded index (the seam column and caps share positions)."""
    K, N, _ = G.shape
    Gc = np.concatenate([G, G[:, :1]], axis=1)                     # seam column
    P = Gc.reshape(-1, 3)
    vid = np.arange(K * (N + 1)).reshape(K, N + 1)
    weld_id = np.tile(np.r_[np.arange(N), 0], K) + np.repeat(np.arange(K) * N, N + 1)
    T, st = [], []
    for k in range(K - 1):
        for j in range(N):
            a, b = vid[k, j], vid[k, j + 1]
            c, d = vid[k + 1, j + 1], vid[k + 1, j]
            T += [[a, b, c], [a, c, d]]
            st += [k, k]
    seg = np.linalg.norm(np.diff(Gc, axis=1), axis=2)                 # (K, N)
    u = np.concatenate([np.zeros((K, 1)), np.cumsum(seg, axis=1)], 1) / U_TILE
    cen = G.mean(1)
    v = np.r_[0, np.cumsum(np.linalg.norm(np.diff(cen, axis=0), axis=1))] / V_TILE
    uv = np.stack([u.reshape(-1), np.repeat(v, N + 1)], 1)
    P, uv, weld_id = list(P), list(uv), list(weld_id)
    if cap:
        for k, rev in ((0, True), (K - 1, False)):
            ci = len(P)
            P.append(G[k].mean(0))
            uv.append([u[k].mean(), v[k]])
            weld_id.append(K * N + (0 if k == 0 else 1))
            for j in range(N):
                a, b = vid[k, j], vid[k, j + 1]
                T.append([ci, b, a] if rev else [ci, a, b])
                st.append(k)
    return np.array(P), np.array(T), np.array(uv), np.array(st), np.array(weld_id)


def welded_normals(P, T, weld_id):
    """Vertex normals computed across the UV seam (no crease along it)."""
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    W = np.zeros((weld_id.max() + 1, 3))
    for i in range(3):
        np.add.at(W, weld_id[T[:, i]], n)
    W /= np.maximum(np.linalg.norm(W, axis=1, keepdims=True), 1e-12)
    return W[weld_id]


def orient_outward(P, T):
    v = volume(P, T)
    return (T[:, ::-1].copy(), -v) if v < 0 else (T, v)


# ---------------------------------------------------------------- athletic shaping
def peak_warp(t, peak=0.5):
    """Remap t in [0, 1] so that 0.5 lands on `peak`: a sine over the result peaks there (the belly of
    the gastrocnemius sits high, the teardrop of the vastus medialis low, the biceps' toward the elbow)."""
    t = np.clip(t, 0, 1)
    if abs(peak - 0.5) < 1e-3:
        return t
    return t ** (np.log(0.5) / np.log(np.clip(peak, 0.12, 0.88)))


def belly_profile(tf, ts, floor=0.0, peak=0.5, power=0.6):
    """1 in the fleshy belly, 0 in the tendon; smooth, with a gentle peak at `peak` along the fibres."""
    b = np.clip(1.0 - tf, 0, 1)
    b = gaussian_filter1d(b, 1.2, mode='nearest')
    w = np.sin(peak_warp(ts, peak) * np.pi) ** power
    return np.clip(np.maximum(b * w, floor), 0, 1)


def grow(G, prof, bone_tree, BP, g, deep=0.18):
    """Thicken each loop outward, mostly on the side facing away from the bone it lies on."""
    K, N, _ = G.shape
    out = G.copy()
    for k in range(K):
        if prof[k] <= 0:
            continue
        X = G[k]
        c = X.mean(0)
        r = X - c
        R = np.linalg.norm(r, axis=1)
        rh = r / np.maximum(R[:, None], 1e-9)
        _, j = bone_tree.query(X)
        a = X - BP[j]
        a /= np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-9)
        w = deep + (1 - deep) * np.clip((rh * a).sum(1), 0, 1) ** 0.8
        w = fourier_smooth(w[:, None], 6)[:, 0]
        # direction: mostly away from the bone, so neighbouring muscles (the deltoid's parts, the pec's
        # heads) thicken together instead of drifting apart along their shared borders
        dv = 0.7 * a + 0.3 * rh
        dv /= np.maximum(np.linalg.norm(dv, axis=1, keepdims=True), 1e-9)
        dv = fourier_smooth(dv, 8)
        dv /= np.maximum(np.linalg.norm(dv, axis=1, keepdims=True), 1e-9)
        out[k] = X + (g * prof[k] * R.mean() * np.clip(w, 0, 1))[:, None] * dv
    return out


def floor_height(G, floor_bvh, reach=0.08):
    """Height of every grid point above the 'floor' the muscle lies on (bones, deeper muscles, muscles
    already rebuilt) and the unit direction away from it. Points inside the floor get height 0."""
    K, N, _ = G.shape
    H = np.full((K, N), reach)
    A = np.zeros((K, N, 3))
    for k in range(K):
        c = G[k].mean(0)
        for j in range(N):
            p = G[k, j]
            loc, nrm, _, d = floor_bvh.find_nearest(p.tolist(), reach)
            if loc is None:
                r = p - c
                A[k, j] = r / max(np.linalg.norm(r), 1e-9)
                continue
            loc, nrm = np.array(loc), np.array(nrm)
            v = p - loc
            s = v @ nrm
            if s <= 0:
                H[k, j], A[k, j] = 0.0, nrm
            else:
                H[k, j], A[k, j] = d, v / max(d, 1e-9)
    return H, A


def floor_height_ray(G, floor_bvh, bone_tree, BP, reach=0.08, miss=0.012):
    """Height above the floor measured inward: from each grid point cast a ray toward the nearest bone
    (direction smoothed over the grid) and take the first hit on the floor (bones + every other muscle).
    Muscles covering this one never block the ray, muscles beneath it always do."""
    K, N, _ = G.shape
    _, j = bone_tree.query(G.reshape(-1, 3))
    U = (BP[j] - G.reshape(-1, 3)).reshape(K, N, 3)
    U /= np.maximum(np.linalg.norm(U, axis=2, keepdims=True), 1e-9)
    # muscles thicken across their fibres: keep only the part of the inward direction normal to the
    # fibre (a bone lying along the fibre, like the clavicle under the clavicular head, says nothing)
    F = np.gradient(G, axis=0)
    F /= np.maximum(np.linalg.norm(F, axis=2, keepdims=True), 1e-9)
    U = U - (U * F).sum(2, keepdims=True) * F
    rin = G.mean(1, keepdims=True) - G
    rin /= np.maximum(np.linalg.norm(rin, axis=2, keepdims=True), 1e-9)
    weak = np.linalg.norm(U, axis=2, keepdims=True) < 0.35
    U = np.where(weak, U + 0.5 * rin, U)
    U = gaussian_filter(U, sigma=(1.5, 3.0, 0), mode=('nearest', 'wrap', 'nearest'))
    U /= np.maximum(np.linalg.norm(U, axis=2, keepdims=True), 1e-9)
    H = np.full((K, N), miss)
    for k in range(K):
        for jj in range(N):
            p = G[k, jj]
            loc, nrm, _, d = floor_bvh.find_nearest(p.tolist(), 0.002)
            if loc is not None and (p - np.array(loc)) @ np.array(nrm) <= 0:
                H[k, jj] = 0.0
                continue
            hit = floor_bvh.ray_cast((p + U[k, jj] * 1e-4).tolist(), U[k, jj].tolist(), reach)
            if hit[0] is not None:
                H[k, jj] = hit[3]
    return H, -U


def grow_floor(G, prof, H, A, g, hmax=0.06, radial=0.25, dcap=0.035, carve=None, soft=False, hsig=(1.0, 1.5)):
    """Hypertrophy as a thickening of the muscle layer over its floor: every point moves away from the
    floor by g x its height above it. Free edges (lying on the floor) stay thin; borders shared with a
    part of the same muscle (high above the floor on both sides) rise together, so no groove opens."""
    K, N, _ = G.shape
    c = G.mean(1, keepdims=True)
    rh = G - c
    rh /= np.maximum(np.linalg.norm(rh, axis=2, keepdims=True), 1e-9)
    dv = (1 - radial) * A + radial * rh
    dv = gaussian_filter(dv, sigma=(1.0, 2.0, 0), mode=('nearest', 'wrap', 'nearest'))
    dv /= np.maximum(np.linalg.norm(dv, axis=2, keepdims=True), 1e-9)
    h = gaussian_filter(np.clip(H, 0, hmax), sigma=tuple(hsig), mode=('nearest', 'wrap'))
    if soft:
        # saturate smoothly: a hard cap flattens a big belly into a plateau with a crease round it
        d = dcap * np.tanh(g * prof[:, None] * h / dcap)
    else:
        d = np.minimum(g * prof[:, None] * h, dcap)
    if carve is not None:   # inward notches (tendinous intersections), only where the muscle has thickness
        d = d - carve[:, None] * np.clip(H / 0.008, 0, 1)
    return G + d[..., None] * dv


def dip_profile(t, dips):
    """(growth multiplier, carve in metres) at fibre coordinates t for a list of [t0, width, depth, carve_mm]."""
    mult, carve = np.ones_like(t, dtype=float), np.zeros_like(t, dtype=float)
    for t0, w, dep, cmm in dips:
        e = np.exp(-((t - t0) / w) ** 2)
        mult *= 1 - dep * e
        carve += cmm * 1e-3 * e
    return mult, carve


# ---------------------------------------------------------------- fallback: inflate the atlas mesh itself
def lap_smooth(V, E, iters=6, alpha=0.5, fixed=None):
    """Jacobi Laplacian smoothing of a per-vertex field V over edges E (fixed rows keep their value)."""
    n = len(V)
    deg = np.zeros(n)
    np.add.at(deg, E[:, 0], 1)
    np.add.at(deg, E[:, 1], 1)
    for _ in range(iters):
        acc = np.zeros_like(V)
        np.add.at(acc, E[:, 0], V[E[:, 1]])
        np.add.at(acc, E[:, 1], V[E[:, 0]])
        Vn = (1 - alpha) * V + alpha * acc / np.maximum(deg, 1).reshape((-1,) + (1,) * (V.ndim - 1))
        V = Vn if fixed is None else np.where(fixed.reshape((-1,) + (1,) * (V.ndim - 1)), V, Vn)
    return V


def mesh_floor_height(P, T, floor_bvh, reach=0.08, miss=0.006):
    """Per-vertex height above the floor along the inward normal (the ray crosses the muscle itself,
    which is not part of the floor). Returns (H, outward unit normals, edges)."""
    E = edges_of(T)
    Nv = vertex_normals(P, T)
    if volume(P, T) < 0:
        Nv = -Nv
    Nv = lap_smooth(Nv, E, 4)
    Nv /= np.maximum(np.linalg.norm(Nv, axis=1, keepdims=True), 1e-9)
    H = np.full(len(P), miss)
    for i, p in enumerate(P):
        loc, nrm, _, d = floor_bvh.find_nearest(p.tolist(), 0.002)
        if loc is not None and (p - np.array(loc)) @ np.array(nrm) <= 0:
            H[i] = 0.0
            continue
        hit = floor_bvh.ray_cast((p - Nv[i] * 1e-4).tolist(), (-Nv[i]).tolist(), reach)
        if hit[0] is not None:
            H[i] = hit[3]
    return H, Nv, E


def inflate(P, E, prof_v, H, Nv, g, hmax=0.06, dcap=0.035, soft=False):
    d = dcap * np.tanh(g * prof_v * np.clip(H, 0, hmax) / dcap) if soft else np.minimum(g * prof_v * np.clip(H, 0, hmax), dcap)
    d = lap_smooth(d, E, 6)
    return P + d[:, None] * Nv


def solve_growth_fn(G, ts, growfn, target_v, cap=True, g_max=4.0):
    """Bisection on the growth amount g so that the capped grid mesh reaches target_v."""
    def vol(g):
        P, T = grid_mesh(growfn(g), ts, cap)[:2]
        return abs(volume(P, T))
    v0 = vol(0.0)
    if target_v <= v0:
        return 0.0, v0, v0
    lo, hi = 0.0, 0.25
    while vol(hi) < target_v and hi < g_max:
        hi *= 2
    for _ in range(28):
        mid = 0.5 * (lo + hi)
        if vol(mid) < target_v:
            lo = mid
        else:
            hi = mid
    g = 0.5 * (lo + hi)
    return g, v0, vol(g)


def solve_growth(G, ts, prof, bone_tree, BP, target_v, cap=True):
    def vol(g):
        P, T = grid_mesh(grow(G, prof, bone_tree, BP, g), ts, cap)[:2]
        return abs(volume(P, T))
    v0 = vol(0.0)
    if target_v <= v0:
        return 0.0, v0, v0
    lo, hi = 0.0, 0.25
    while vol(hi) < target_v and hi < 3.0:
        hi *= 2
    for _ in range(30):
        mid = 0.5 * (lo + hi)
        if vol(mid) < target_v:
            lo = mid
        else:
            hi = mid
    g = 0.5 * (lo + hi)
    return g, v0, vol(g)


# ---------------------------------------------------------------- contact with bone and neighbours
def push_out(P, bvh, gap=0.0006, reach=0.03):
    """Move points that lie inside the surfaces of `bvh` to just outside them. Returns (P, n_moved, max_depth)."""
    out = P.copy()
    moved, depth = 0, 0.0
    for i, p in enumerate(P):
        loc, nrm, _, d = bvh.find_nearest(p.tolist(), reach)
        if loc is None:
            continue
        loc, nrm = np.array(loc), np.array(nrm)
        s = (p - loc) @ nrm
        if s < gap:
            out[i] = loc + nrm * gap
            moved += 1
            depth = max(depth, gap - s)
    return out, moved, depth


def penetration(P, bvh, reach=0.03):
    """Deepest point of P inside the closed surfaces of bvh (m) and the share of points inside."""
    inside, worst = 0, 0.0
    for p in P:
        loc, nrm, _, d = bvh.find_nearest(p.tolist(), reach)
        if loc is None:
            continue
        s = (p - np.array(loc)) @ np.array(nrm)
        if s < -0.0002:
            inside += 1
            worst = max(worst, -s)
    return worst, inside / max(len(P), 1)


def snap_ends(G, bvh, rows, reach=0.012, gap=0.0004, blend=(1.0, 0.6, 0.25)):
    """Pull the end rings (rows[0] is the end station, then inward) onto the bone surface."""
    G = G.copy()
    for r, w in zip(rows, blend):
        for j in range(G.shape[1]):
            loc, nrm, _, d = bvh.find_nearest(G[r, j].tolist(), reach)
            if loc is None:
                continue
            target = np.array(loc) + np.array(nrm) * gap
            G[r, j] = G[r, j] + w * (target - G[r, j])
    return G
