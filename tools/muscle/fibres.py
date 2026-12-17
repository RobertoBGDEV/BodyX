"""
Muscle fibres on a labelled sculpted body: which way the fibres run on every muscle patch of the skin, as texture
coordinates for the fibre texture (Assets/Anatomy/fibre_albedo.png, fibre_normal.png), so a selected muscle can show
its fibres like an anatomy chart.

How each muscle's fibres run comes from tools/muscle/data/fibres.json (the research: type, pennation angle, plain
description). The path the fibres take comes from the atlas muscle itself, after Choi & Blemker (PLoS One 2013,
PMC3808403): fascicles follow a Laplace field between the muscle's origin and insertion areas.

  1. every atlas muscle (Assets/Anatomy/body.bxm, welded) posed like the clay body (pose.py), with its origin and
     insertion areas (the vertices touching the curated origin and insertion bones, musclelib.attachment_patches; a
     missing area is the far end of the muscle's long axis, musclelib.fallback_end)
  2. the fibres' path on the atlas muscle. Fan muscles (chest, lats, trapezius, deltoid, glutes, adductors): the
     gradient of a harmonic field, 0 on the whole origin area and 1 on the whole insertion area, so their paths
     converge. Other muscles: the tangent of the muscle's centre line (the centroids of slices across the line from
     the origin area's centre to the insertion area's), so their paths follow the muscle's line of pull, curves
     included (a long origin strip along a bone, as on the shin, would otherwise turn the harmonic paths across the
     muscle). Each skin point is carried to its place on the clay body (the registration's correspondence, as in
     studio_muscles.py) and takes the path of the nearest point of its own atlas muscle; laid into the sculpted
     skin's tangent planes and smoothed over the patch, that is the fibres' path
  3. sheets follow a rule instead (fibres.json rule: the outer belly muscle down and toward the middle, the inner one
     up and toward the middle, the intercostals down and forward round the chest)
  4. two coordinates on each muscle patch (the segments of one muscle, e.g. the six-pack, solved together across
     their cuts), by least squares: s across the fibres (its gradient at right angles to the path, one metre per
     metre) and a along them
  5. pennation: pennate muscles slant their fibres by the angle in fibres.json toward the tendon: unipennate toward the
     edge nearest the insertion, bipennate toward a tendon down the middle (a feather), multipennate toward several
     tendon sheets (bands): u = |s - s_tendon| cos(angle) + a sin(angle); parallel, fan, sheet: u = s
  6. texture coordinates u / U_TILE across (8 fibre bundles of 2.8 mm per tile, as the atlas), a / V_TILE along

Writes into <out dir> (default the surface dir):
  fibres.bin   per skin point two float16 values, across and along the fibres in texture tiles (NaN off the muscles);
               web/clay.js draws the selected muscle's fibres from it, clay_pack.py makes it the app pack's texture
               coordinates
  fibres.json  per muscle: type, angle, points, how its ends were found
  deep.bxm     the deep (x-ray) muscles get the atlas's own fibre texture coordinates (same vertices)

Usage: fibres.py -- <atlas dir> <posed clay dir> <registered dir> <surface dir> [--out <dir>]
  atlas dir       Assets/Anatomy (body.bxm, catalog.json)
  posed clay dir  the clay build the sculpted body was registered to (build_clay.sh's <workdir>/posed)
  registered dir  ai_surface.py's <workdir>/studio/registered (the clay surface fitted onto the sculpted body)
  surface dir     the labelled, cut sculpted body (build_body.sh's <workdir>/studio_cut)
"""
import os
import sys
import json
import time
import numpy as np
from scipy.sparse import coo_matrix, diags, identity
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import musclelib as ml  # noqa: E402  (also loads bpy, bxm_py)
from musclelib import bxm_py, BVHTree  # noqa: E402
from pose import Rig, LEG_GROUPS  # noqa: E402

U_TILE, V_TILE = ml.U_TILE, ml.V_TILE
W_ORTHO, W_SPACE = 100.0, 1.0          # least squares: s across the path (strong), one metre per metre (weak)
D_SMOOTH = 20                           # smoothing passes of the direction field on the skin
EPS = 1e-8


def log(*a):
    print(*a, flush=True)


def read_surface(d):
    _, M = bxm_py.read(os.path.join(d, 'surface.bxm'))
    s = M['body_surface']
    return s['positions'].astype(np.float64), s['normals'].astype(np.float64), s['indices'].reshape(-1, 3).astype(np.int64)


def cot_laplacian(P, T):
    n = len(P)
    I, J, W = [], [], []
    for k in range(3):
        i, j, o = T[:, k], T[:, (k + 1) % 3], T[:, (k + 2) % 3]
        u, v = P[i] - P[o], P[j] - P[o]
        cot = np.einsum('ij,ij->i', u, v) / np.maximum(np.linalg.norm(np.cross(u, v), axis=1), 1e-12)
        w = 0.5 * np.clip(cot, 1e-3, 1e3)              # clamped: no negative weights, so t stays within [0, 1]
        I += [i, j]
        J += [j, i]
        W += [w, w]
    A = coo_matrix((np.concatenate(W), (np.concatenate(I), np.concatenate(J))), shape=(n, n)).tocsr()
    return diags(np.asarray(A.sum(1)).ravel()) - A


def harmonic_t(P, T, O, I):
    """0 on O, 1 on I, harmonic between (a geodesic guess holds any piece without an end)."""
    n = len(P)
    L = cot_laplacian(P, T).tocsr()
    t0 = ml.geodesic_t(P, T, O, I, smooth_it=0)
    fixed = np.zeros(n, bool)
    fixed[O] = True
    fixed[I] = True
    tc = np.zeros(n)
    tc[I] = 1.0
    free = np.nonzero(~fixed)[0]
    if not len(free):
        return t0
    Lff = L[free][:, free]
    Lfc = L[free][:, np.nonzero(fixed)[0]]
    eps = EPS * float(np.abs(L.diagonal()).mean())
    rhs = -Lfc @ tc[fixed] + eps * t0[free]
    t = tc.copy()
    t[free] = spsolve((Lff + eps * identity(len(free))).tocsc(), rhs)
    return np.clip(t, 0, 1)


def nearest_on_mesh(X, T, pts):
    """For each point: the nearest triangle of the mesh and the barycentric weights of the nearest point on it."""
    bvh = BVHTree.FromPolygons(X.tolist(), T.tolist())
    tri = np.zeros((len(pts), 3), np.int64)
    bw = np.zeros((len(pts), 3))
    for i, o in enumerate(pts):
        loc, _, fi, _ = bvh.find_nearest(o)
        t = T[fi]
        a, b, c = X[t]
        v0, v1, v2 = b - a, c - a, np.array(loc) - a
        d00, d01, d11 = v0 @ v0, v0 @ v1, v1 @ v1
        d20, d21 = v2 @ v0, v2 @ v1
        den = max(d00 * d11 - d01 * d01, 1e-18)
        y = (d11 * d20 - d01 * d21) / den
        z = (d00 * d21 - d01 * d20) / den
        tri[i] = t
        bw[i] = (1 - y - z, y, z)
    return tri, bw


def unit_rows(V):
    n = np.linalg.norm(V, axis=1, keepdims=True)
    return np.where(n > 1e-12, V / np.maximum(n, 1e-12), 0.0)


def harmonic_paths(Pa, Ta, Oa, Ia, Xa, Ow):
    """Fan muscles: the harmonic t's gradient on the posed atlas muscle (unit, the flat attachment areas filled from
    around them), carried to the skin points' clay places (nearest point of the muscle)."""
    ta = harmonic_t(Pa, Ta, Oa, Ia)
    _, area, G = face_frames(Xa, Ta)
    g = unit_rows(sum(ta[Ta[:, i]][:, None] * G[i] for i in range(3)))
    V = np.zeros_like(Xa)
    for i in range(3):
        np.add.at(V, Ta[:, i], g * area[:, None])
    A, deg = adjacency(Ta, len(Xa))
    V = unit_rows(smooth(unit_rows(V), A, deg, 4))
    tri, bw = nearest_on_mesh(Xa, Ta, Ow)
    return np.einsum('ik,ikj->ij', bw, V[tri])


def centre_line(Xa, Oa, Ia, step=0.012):
    """The posed muscle's centre line from its origin area to its insertion area: slice centroids, smoothed."""
    oc, ic = Xa[Oa].mean(0), Xa[Ia].mean(0)
    ax = ic - oc
    length = max(np.linalg.norm(ax), 1e-4)
    ax /= length
    p = (Xa - oc) @ ax
    lo, hi = np.quantile(p, 0.01), np.quantile(p, 0.99)
    nb = int(np.clip((hi - lo) / step, 6, 48))
    edges = np.linspace(lo, hi, nb + 1)
    C = np.zeros((nb, 3))
    have = np.zeros(nb, bool)
    for b in range(nb):
        m = (p >= edges[b]) & (p <= edges[b + 1])
        if m.sum() >= 3:
            C[b] = Xa[m].mean(0)
            have[b] = True
    if have.sum() < 2:
        return np.array([oc, ic])
    ix = np.arange(nb)
    for j in range(3):
        C[:, j] = np.interp(ix, ix[have], C[have, j])
    for _ in range(3):
        C[1:-1] = 0.25 * C[:-2] + 0.5 * C[1:-1] + 0.25 * C[2:]
    return C


def centre_line_paths(Xa, Oa, Ia, Ow):
    """Other muscles: the tangent of the centre line at the point nearest each skin point's clay place (blended
    between the line's points, so it turns smoothly with the muscle)."""
    C = centre_line(Xa, Oa, Ia)
    seg = C[1:] - C[:-1]
    sl = np.maximum(np.linalg.norm(seg, axis=1), 1e-9)
    Tc = np.zeros_like(C)
    Tc[:-1] += seg / sl[:, None]
    Tc[1:] += seg / sl[:, None]
    Tc = unit_rows(Tc)
    best = np.full(len(Ow), np.inf)
    V = np.zeros_like(Ow)
    for j in range(len(seg)):
        u = np.clip(((Ow - C[j]) @ seg[j]) / sl[j] ** 2, 0, 1)
        dd = np.linalg.norm(Ow - (C[j] + u[:, None] * seg[j]), axis=1)
        better = dd < best
        best[better] = dd[better]
        V[better] = (1 - u[better, None]) * Tc[j] + u[better, None] * Tc[j + 1]
    return V


def face_frames(P, T):
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    N = np.cross(b - a, c - a)
    A2 = np.maximum(np.linalg.norm(N, axis=1), 1e-14)
    n = N / A2[:, None]
    E = [c - b, a - c, b - a]                         # edge opposite each corner
    G = [np.cross(n, e) / A2[:, None] for e in E]     # grad f = sum_i f_i G_i
    return n, 0.5 * A2, G


def adjacency(T, n):
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    A = coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)).tocsr()
    A = ((A + A.T) > 0).astype(np.float64)
    return A, np.maximum(np.asarray(A.sum(1)).ravel(), 1)


def smooth(X, A, deg, it):
    for _ in range(it):
        X = 0.5 * X + 0.5 * (A @ X) / (deg[:, None] if X.ndim == 2 else deg)
    return X


def rule_field(rule, X, N, side):
    """A body-frame direction (left side; the right side mirrored) projected on the skin."""
    up = np.array([0, 1.0, 0])
    V = np.zeros_like(X)
    for tok in rule.split('+'):
        if tok == 'down':
            v = np.broadcast_to(-up, X.shape)
        elif tok == 'up':
            v = np.broadcast_to(up, X.shape)
        elif tok == 'medial':
            v = np.broadcast_to(np.array([-side, 0, 0.0]), X.shape)
        elif tok == 'around':                          # forward round the trunk, on its own side
            v = side * np.cross(N, up)
        else:
            raise SystemExit('unknown rule %r' % tok)
        v = v - N * np.einsum('ij,ij->i', v, N)[:, None]
        V += v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
    return V


def solve_coords(P, T, d, w_s, w_a):
    """Least-squares s (gradient across the path d, unit) and a (gradient along d) on a patch."""
    n = len(P)
    nf, area, G = face_frames(P, T)
    dp = np.cross(nf, d)
    rows = np.repeat(np.arange(len(T)), 3)
    cols = T.ravel()
    cd = np.stack([np.einsum('ij,ij->i', d, g) for g in G], 1).ravel()
    cp = np.stack([np.einsum('ij,ij->i', dp, g) for g in G], 1).ravel()
    Dd = coo_matrix((cd, (rows, cols)), shape=(len(T), n)).tocsr()
    Dp = coo_matrix((cp, (rows, cols)), shape=(len(T), n)).tocsr()
    out = []
    for wo, wm, D_o, D_m in ((w_s[0], w_s[1], Dd, Dp), (w_a[0], w_a[1], Dp, Dd)):
        Wo, Wm = diags(area * wo), diags(area * wm)
        M = (D_o.T @ Wo @ D_o + D_m.T @ Wm @ D_m).tocsc()
        eps = 1e-9 * float(M.diagonal().mean())
        x = spsolve(M + eps * identity(n), D_m.T @ (area * wm))
        out.append(x - x.min())
    return out


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    ATLAS, POSED, REG, SURF = argv[:4]
    OUT = argv[argv.index('--out') + 1] if '--out' in argv else SURF
    os.makedirs(OUT, exist_ok=True)
    t_start = time.time()
    data = json.load(open(os.path.join(HERE, 'data', 'fibres.json')))
    FIB = {e['base']: e for e in data['fibres']}
    pack = ml.Pack(os.path.join(ATLAS, 'body.bxm'), os.path.join(ATLAS, 'catalog.json'))
    bones = {k: pack.M[k]['positions'].astype(float) for k in pack.bones}
    rig = Rig(bones)

    Pc, _, _ = read_surface(POSED)
    R, _, _ = read_surface(REG)
    Q, NQ, TQ = read_surface(SURF)
    lj = json.load(open(os.path.join(SURF, 'surface_labels.json')))
    names = lj['labels']
    lab = np.fromfile(os.path.join(SURF, 'surface_labels.bin'), dtype=np.uint16).astype(np.int64)
    assert len(lab) == len(Q) and len(R) == len(Pc)
    # each skin point at its place on the clay body (the registration's correspondence)
    dq, jq = cKDTree(R).query(Q, k=4)
    w = 1.0 / (dq + 1e-5)
    w /= w.sum(1, keepdims=True)
    O = np.einsum('ik,ikj->ij', w, Pc[jq])
    log('%d skin points, %d labels; correspondence median %.1f mm' % (len(Q), len(names), np.median(dq[:, 0]) * 1e3))

    # the muscle patches: labels grouped by atlas muscle (rectus abdominis #0..#3 together)
    groups = {}
    for i, n in enumerate(names):
        k = n.split('#')[0]
        s = pack.S.get(k)
        if s is not None and s.get('tissue') == 'muscle' and k in pack.M:
            groups.setdefault(k, []).append(i)
    fib = np.full((len(Q), 2), np.nan)
    report = {}
    tri_lab = lab[TQ[:, 0]]
    for k in sorted(groups):
        t0 = time.time()
        s_ = pack.S[k]
        e = FIB.get(s_['base'])
        if e is None:
            raise SystemExit('no fibres.json entry for %s (%s)' % (k, s_['base']))
        vs = np.nonzero(np.isin(lab, groups[k]))[0]
        tris = TQ[np.isin(tri_lab, groups[k])]
        if len(vs) < 3 or not len(tris):
            continue
        side = 1.0 if k.endswith('_l') else -1.0
        # the patch, its cut copies welded (the segments of one muscle solve together)
        key = np.round(Q[vs] / 1e-7).astype(np.int64)
        _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
        inv = inv.ravel()
        gl = np.full(len(Q), -1)
        gl[vs] = inv
        Pw = Q[vs[first]]
        Tw = gl[tris]
        Tw = Tw[(Tw[:, 0] != Tw[:, 1]) & (Tw[:, 1] != Tw[:, 2]) & (Tw[:, 0] != Tw[:, 2])]
        Nw = np.zeros_like(Pw)
        np.add.at(Nw, inv, NQ[vs])
        Nw /= np.maximum(np.linalg.norm(Nw, axis=1, keepdims=True), 1e-9)
        Ow = O[vs[first]]
        A, deg = adjacency(Tw, len(Pw))

        # the atlas muscle: its ends and t, posed like the clay body
        Pa, Ta, _, Oa, Ia, info = ml.attachment_patches(pack, k)
        how = 'bones'
        if Oa is None or not len(Oa):
            Oa = ml.fallback_end(Pa, Ia if Ia is not None and len(Ia) else None)
            how = 'origin from the long axis'
        if Ia is None or not len(Ia):
            Ia = ml.fallback_end(Pa, Oa)
            how = 'insertion from the long axis' if how == 'bones' else 'both ends from the long axis'
        Ia = np.setdiff1d(Ia, Oa)
        fixed = np.ones(len(Pa), bool) if s_.get('group') in LEG_GROUPS else None
        Xa = rig.pose(Pa, fixed)
        ins_c = Xa[Ia].mean(0)

        if e['type'] == 'sheet':
            V = rule_field(e['rule'], Pw, Nw, side)
            path = 'rule ' + e['rule']
        else:
            if e['type'] == 'fan':
                V = harmonic_paths(Pa, Ta, Oa, Ia, Xa, Ow)
                path = 'harmonic'
            else:
                V = centre_line_paths(Xa, Oa, Ia, Ow)
                path = 'centre line'
        # the path on the skin: laid into its tangent planes and smoothed (fills any point with nowhere to go)
        V -= Nw * np.einsum('ij,ij->i', V, Nw)[:, None]
        V = smooth(unit_rows(V), A, deg, D_SMOOTH)
        V -= Nw * np.einsum('ij,ij->i', V, Nw)[:, None]
        nf, area, _ = face_frames(Pw, Tw)
        d = V[Tw].mean(1)
        d -= nf * np.einsum('ij,ij->i', d, nf)[:, None]
        dn = np.linalg.norm(d, axis=1)
        weak = dn < 1e-6 * max(dn.max(), 1e-12)
        if weak.any():                                  # nowhere to go: the patch's mean path
            m = (d * area[:, None]).sum(0)
            d[weak] = m - nf[weak] * (nf[weak] @ m)[:, None]
            dn = np.linalg.norm(d, axis=1)
        d /= np.maximum(dn, 1e-12)[:, None]

        s, a = solve_coords(Pw, Tw, d, (W_ORTHO, W_SPACE), (W_ORTHO, W_SPACE))
        th = np.radians(e.get('angle', 0) or 0)
        typ = e['type']
        if typ in ('unipennate', 'bipennate', 'multipennate') and th > 0:
            if typ == 'unipennate':
                si = s[np.argmin(np.linalg.norm(Ow - ins_c, axis=1))]
                st = s.max() if si - s.min() > s.max() - si else s.min()
                r = np.abs(s - st)
            elif typ == 'bipennate':
                o = np.argsort(s)
                wv = np.zeros(len(s))
                np.add.at(wv, Tw.ravel(), np.repeat(area, 3))
                cw = np.cumsum(wv[o])
                st = s[o][np.searchsorted(cw, 0.5 * cw[-1])]
                r = np.abs(s - st)
            else:
                P_ = (s.max() - s.min()) / max(int(e.get('bands', 3)), 1)
                r = np.abs(np.mod(s - s.min(), P_) - 0.5 * P_)
            u = r * np.cos(th) + a * np.sin(th)
        else:
            u = s
        fib[vs, 0] = (u - u.min())[inv] / U_TILE
        fib[vs, 1] = a[inv] / V_TILE
        # how well the path follows the muscle: mean |cos| between the path and the atlas muscle's line of pull
        axis = ins_c - Xa[Oa].mean(0)
        axis /= max(np.linalg.norm(axis), 1e-9)
        report[k] = dict(base=s_['base'], type=typ, angle=e.get('angle', 0), points=int(len(vs)),
                         path=path, ends=how, origin_points=int(len(Oa)), insertion_points=int(len(Ia)),
                         along_line_of_pull=round(float((np.abs(d @ axis) * area).sum() / area.sum()), 3),
                         seconds=round(time.time() - t0, 2))
    on = np.isfinite(fib[:, 0])
    log('fibres on %d of %d skin points (%d muscle patches)' % (on.sum(), len(Q), len(report)))
    fib.astype('<f2').tofile(os.path.join(OUT, 'fibres.bin'))

    # the deep muscles: the atlas's own fibre texture coordinates (deep.bxm keeps the atlas meshes' vertices)
    deep_path = os.path.join(SURF, 'deep.bxm')
    nd = 0
    if os.path.exists(deep_path):
        _, D = bxm_py.read(deep_path)
        items = []
        for k, m in D.items():
            P_, N_ = m['positions'], m['normals']
            I_ = m['indices'].reshape(-1, 3)
            UV = m['uvs']
            if k in pack.M and len(pack.M[k]['uvs']) == len(P_):
                UV = pack.M[k]['uvs'].astype(np.float64)
                nd += 1
            Tg, Sg = bxm_py.tangents(P_, N_, UV, I_)
            items.append(dict(id=k, P=P_, N=N_, UV=UV, T=Tg, S=Sg, I=I_.astype(np.uint32),
                              sub=[(sm['material'], sm['start'], sm['count']) for sm in m['submeshes']]))
        bxm_py.write(os.path.join(OUT, 'deep.bxm'), items)
        log('deep: atlas fibre coordinates on %d of %d meshes' % (nd, len(D)))
    json.dump(dict(note='fibres.py: per muscle patch, the fibre type and angle drawn (tools/muscle/data/fibres.json), '
                        'how its ends were found, and along_line_of_pull: the mean |cos| between the drawn path and '
                        'the line from origin to insertion (1 = parallel to it)',
                   tile=dict(across=U_TILE, along=V_TILE), points=int(on.sum()), deep_with_fibres=nd, muscles=report),
              open(os.path.join(OUT, 'fibres.json'), 'w'), indent=1)
    log('done in %.0f s' % (time.time() - t_start))


if __name__ == '__main__':
    main()
