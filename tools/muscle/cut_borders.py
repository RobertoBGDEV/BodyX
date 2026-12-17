"""
Sharp, smooth muscle borders: the studio body's surface cut along each border, after borders.py.

Every skin point carries one muscle, so a border runs along the triangle edges between points of different
muscles: drawn as colours it is a fine staircase (or a blur, when the colours blend across the triangles it
crosses), and a muscle split into its own mesh (clay_pack.py, the iOS app) has a toothed edge when one zooms in.
A colour-coded anatomy chart draws each border as one clean line. This step cuts the mesh along such a line:

  1. fields   each muscle's skin becomes an indicator field (1 on its points, 0 elsewhere), smoothed over the mesh
              by a few steps of the graph Laplacian; where two smoothed fields are equal is a smooth curve close to
              the border (the iso-contour of smoothed label indicators, arXiv 1907.10163)
  2. cut      every edge between two muscles is cut where their fields cross (kept between 8% and 92% of the edge;
              a point that sticks out past the curve, a tooth of the staircase, has the cut close to it),
              every triangle with two muscles is split along the segment joining its two cuts, and a triangle with
              three muscles is split around its centre (the point where three muscles meet)
  3. seams    the points on a cut are doubled, one copy for each muscle, with the same position and normal: the
              shading stays seamless, while colours, highlights and per-muscle meshes change at the cut itself
  4. outline  every point's distance to the nearest cut (metres, up to 3 cm; borders between two kinds of bare skin
              do not count) is stored in the surface's first texture coordinate (u; the clay has no texture), so a
              viewer can draw the muscle map's outline as a line of even width along the cut

Every skin point keeps its muscle, so no muscle gains or loses a region; only the line between them moves, by
less than one edge.

  python cut_borders.py <studio dir> <out dir> [--smooth 8]

  studio dir   borders.py's output (surface.bxm, surface_labels.*, deep.*, studio_muscles.json)
  out dir      the same files on the cut surface; cut_borders.json reports the edges cut and the points added
"""
import sys
import os
import json
import shutil
import time
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'anatomy-pipeline'))
import bxm_py  # noqa: E402

T0 = time.time()
TMIN, TMAX = 0.08, 0.92      # a cut stays this far from the edge's ends (no slivers)
BD_CAP = 0.03                # metres: the outline distance is stored up to this
BARE = ('bone', 'none', 'head')


def log(msg):
    print('[%6.1fs] %s' % (time.time() - T0, msg), flush=True)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-12)


def main():
    argv = sys.argv[1:]
    if len(argv) < 2:
        raise SystemExit(__doc__)
    src, dst = argv[0], argv[1]
    smooth = int(argv[argv.index('--smooth') + 1]) if '--smooth' in argv else 8
    os.makedirs(dst, exist_ok=True)
    _, M = bxm_py.read(os.path.join(src, 'surface.bxm'))
    s = M['body_surface']
    P, N = s['positions'].astype(np.float64), s['normals'].astype(np.float64)
    T = s['indices'].reshape(-1, 3).astype(np.int64)
    meta = json.load(open(os.path.join(src, 'surface_labels.json')))
    names = meta['labels']
    L = np.fromfile(os.path.join(src, 'surface_labels.bin'), dtype=np.uint16).astype(np.int64)
    n = len(P)
    if len(L) != n:
        raise SystemExit('labels (%d) do not match the surface (%d vertices)' % (len(L), n))

    # edges, and the ones between two muscles
    E = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), axis=1)
    E = np.unique(E, axis=0)
    B = E[L[E[:, 0]] != L[E[:, 1]]]
    nb = len(B)
    log('%d vertices, %d triangles, %d edges, %d on a border' % (n, len(T), len(E), nb))

    # 1: smoothed indicator fields, only for the muscles on some border and only as far as the smoothing reaches
    used = np.unique(np.concatenate([L[B[:, 0]], L[B[:, 1]]]))
    col = -np.ones(len(names), np.int64)
    col[used] = np.arange(len(used))
    W = coo_matrix((np.ones(2 * len(E)), (np.concatenate([E[:, 0], E[:, 1]]), np.concatenate([E[:, 1], E[:, 0]]))),
                   shape=(n, n)).tocsr()
    deg = np.asarray(W.sum(1)).ravel()
    W = coo_matrix((1.0 / deg[W.nonzero()[0]], W.nonzero()), shape=(n, n)).tocsr()      # row-normalised
    F = np.zeros((n, len(used)), np.float32)
    has = col[L] >= 0
    F[np.nonzero(has)[0], col[L[has]]] = 1.0
    for _ in range(smooth):
        F = 0.5 * F + 0.5 * (W @ F)
    log('fields smoothed: %d muscles, %d steps' % (len(used), smooth))

    # 2: where each border edge is cut: g = F_a - F_b is > 0 at the a end and < 0 at the b end, linear between
    u, v = B[:, 0], B[:, 1]
    a, b = col[L[u]], col[L[v]]
    gu = F[u, a] - F[u, b]
    gv = F[v, a] - F[v, b]
    # a point on the wrong side of the curve (a tooth of the staircase, gu <= 0 or gv >= 0) keeps its muscle, and
    # the cut hugs it instead, so the tooth shrinks to a sliver; both ends wrong (a muscle too thin to tell): the middle
    ok = (gu > 0) & (gv < 0)
    t = np.where(ok, gu / np.where(ok, gu - gv, 1.0), np.where(gu > 0, TMAX, np.where(gv < 0, TMIN, 0.5)))
    t = np.clip(t, TMIN, TMAX)
    del F
    log('cut positions: %d of %d edges where the fields cross, %d hugging a tooth, %d at the middle'
        % (ok.sum(), nb, ((gu > 0) ^ (gv < 0)).sum(), ((gu <= 0) & (gv >= 0)).sum()))
    X = P[u] + t[:, None] * (P[v] - P[u])
    NX = unit(N[u] + t[:, None] * (N[v] - N[u]))
    # the two copies of cut k: n + 2k carries the muscle of the edge's lower vertex, n + 2k + 1 the other
    key = u * n + v
    order = np.argsort(key)
    skey = key[order]

    def cut(p, q, lab):
        """Index of the copy of the cut on edge (p, q) that carries muscle `lab` (arrays)."""
        lo, hi = np.minimum(p, q), np.maximum(p, q)
        k = order[np.searchsorted(skey, lo * n + hi)]
        return n + 2 * k + (L[lo] != lab)

    # triangles by how many muscles they touch
    la, lb, lc = L[T[:, 0]], L[T[:, 1]], L[T[:, 2]]
    one = (la == lb) & (lb == lc)
    three = (la != lb) & (lb != lc) & (la != lc)
    two = ~one & ~three
    out = [T[one]]
    # two muscles: rotate each triangle (o, p, q) so that o is the odd corner
    T2 = T[two]
    l2 = L[T2]
    rot = np.where(l2[:, 1] == l2[:, 2], 0, np.where(l2[:, 0] == l2[:, 2], 1, 2))
    ix = (rot[:, None] + np.arange(3)[None, :]) % 3
    T2 = np.take_along_axis(T2, ix, axis=1)
    o, p, q = T2[:, 0], T2[:, 1], T2[:, 2]
    lo_, lp = L[o], L[p]
    m_op_o, m_oq_o = cut(o, p, lo_), cut(o, q, lo_)
    m_op_p, m_oq_p = cut(o, p, lp), cut(o, q, lp)
    out += [np.stack([o, m_op_o, m_oq_o], 1), np.stack([m_op_p, p, q], 1), np.stack([m_op_p, q, m_oq_p], 1)]
    # three muscles: each corner keeps the quad between its two cuts and the centre
    T3 = T[three]
    n3 = len(T3)
    base = n + 2 * nb
    centre = base + 3 * np.arange(n3)[:, None] + np.arange(3)[None, :]      # one copy per corner's muscle
    x, y, z = T3[:, 0], T3[:, 1], T3[:, 2]
    tris3 = []
    for i, (c0, c1, c2) in enumerate(((x, y, z), (y, z, x), (z, x, y))):
        lab = L[c0]
        m01, m20 = cut(c0, c1, lab), cut(c2, c0, lab)
        ce = centre[:, i]
        tris3 += [np.stack([c0, m01, ce], 1), np.stack([c0, ce, m20], 1)]
    out += tris3
    TN = np.concatenate(out)

    # new points: the cut copies, then the centres
    cP = np.repeat(X, 2, axis=0)
    cN = np.repeat(NX, 2, axis=0)
    cL = np.stack([L[u], L[v]], 1).ravel()
    m_xy, m_yz, m_zx = (cut(x, y, L[x]), cut(y, z, L[y]), cut(z, x, L[z]))
    C = (np.concatenate([P, cP])[m_xy] + np.concatenate([P, cP])[m_yz] + np.concatenate([P, cP])[m_zx]) / 3.0
    CN = unit(N[x] + N[y] + N[z])
    PN = np.concatenate([P, cP, np.repeat(C, 3, axis=0)])
    NN = np.concatenate([N, cN, np.repeat(CN, 3, axis=0)])
    LN = np.concatenate([L, cL, np.stack([L[x], L[y], L[z]], 1).ravel()])
    # every new triangle has one muscle
    tl = LN[TN]
    bad = int(((tl[:, 0] != tl[:, 1]) | (tl[:, 1] != tl[:, 2])).sum())
    if bad:
        raise SystemExit('%d cut triangles still span two muscles' % bad)
    # drop degenerate triangles (none expected: cuts keep off the corners)
    area = 0.5 * np.linalg.norm(np.cross(PN[TN[:, 1]] - PN[TN[:, 0]], PN[TN[:, 2]] - PN[TN[:, 0]]), axis=1)
    area0 = 0.5 * np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1)
    if abs(area.sum() - area0.sum()) > 1e-6 * area0.sum():
        raise SystemExit('cut surface area %.6f differs from the original %.6f' % (area.sum(), area0.sum()))
    log('cut: %d triangles with two muscles, %d with three; %d -> %d vertices, %d -> %d triangles'
        % (two.sum(), n3, n, len(PN), len(T), len(TN)))

    # 4: distance to the nearest cut, for the outline: the exact distance to the cut's segments (the edges joining two
    # cut points) near it, and the distance along the surface (within each muscle) beyond, so the outline never
    # reaches across a gap to another part of the body
    nn = len(PN)
    bare = np.array([x.split('#')[0] in BARE for x in names])
    onseam = np.zeros(nn, bool)
    onseam[n:] = True
    cut_lab = np.stack([L[u], L[v]], 1)
    drawn = ~(bare[cut_lab[:, 0]] & bare[cut_lab[:, 1]])                      # a cut with a muscle on one side
    onseam[n:n + 2 * nb] = np.repeat(drawn, 2)
    if n3:
        l3 = np.stack([L[x], L[y], L[z]], 1)
        onseam[n + 2 * nb:] = np.repeat(~bare[l3].all(1), 3)
    EN = np.concatenate([TN[:, [0, 1]], TN[:, [1, 2]], TN[:, [2, 0]]])
    seg = EN[onseam[EN[:, 0]] & onseam[EN[:, 1]]]
    seg = np.unique(np.sort(seg, axis=1), axis=0)
    # along the surface (an edge graph within each muscle, seeded at the cut)
    same = LN[EN[:, 0]] == LN[EN[:, 1]]
    El = EN[same]
    G = coo_matrix((np.linalg.norm(PN[El[:, 0]] - PN[El[:, 1]], axis=1) + 1e-9, (El[:, 0], El[:, 1])), shape=(nn, nn)).tocsr()
    BD = dijkstra(G, directed=False, indices=np.nonzero(onseam)[0], min_only=True, limit=BD_CAP) \
        if onseam.any() else np.full(nn, np.inf)
    BD = np.minimum(np.where(np.isfinite(BD), BD, BD_CAP), BD_CAP)
    # exact, near the cut: the nearest of the 8 segments with the closest midpoints
    near = np.nonzero(BD < 0.012)[0]
    if len(seg) and len(near):
        A0, A1 = PN[seg[:, 0]], PN[seg[:, 1]]
        _, cand = cKDTree(0.5 * (A0 + A1)).query(PN[near], k=min(8, len(seg)))
        cand = cand.reshape(len(near), -1)
        a, d = A0[cand], A1[cand] - A0[cand]
        w = PN[near][:, None, :] - a
        tt = np.clip(np.einsum('ijk,ijk->ij', w, d) / np.maximum(np.einsum('ijk,ijk->ij', d, d), 1e-18), 0, 1)
        ex = np.linalg.norm(w - tt[..., None] * d, axis=2).min(1)
        BD[near] = np.minimum(BD[near], ex)
    BD[onseam] = 0.0
    log('outline distance: %d cut segments, %d points within 1.2 cm measured exactly' % (len(seg), len(near)))

    # write
    Tg, Sg = bxm_py.tangents(PN, NN, np.zeros((len(PN), 2)), TN)      # (the clay has no texture to align to)
    UV = np.zeros((len(PN), 2))
    UV[:, 0] = BD
    bxm_py.write(os.path.join(dst, 'surface.bxm'), [dict(id='body_surface', P=PN, N=NN, UV=UV, T=Tg, S=Sg,
                                                         I=TN.astype(np.uint32), sub=[('clay', 0, TN.size)])])
    LN.astype(np.uint16).tofile(os.path.join(dst, 'surface_labels.bin'))
    cnt = np.bincount(LN, minlength=len(names))
    meta['counts'] = {x: int(k) for x, k in zip(names, cnt) if k}
    rep = dict(smooth=smooth, outline='uv.x: metres to the nearest cut, up to %g' % BD_CAP, border_edges=int(nb), from_fields=int(ok.sum()), two_muscle_triangles=int(two.sum()),
               three_muscle_triangles=int(n3), vertices=[int(n), int(len(PN))], triangles=[int(len(T)), int(len(TN))])
    meta['cut'] = rep
    json.dump(meta, open(os.path.join(dst, 'surface_labels.json'), 'w'))
    for f in ('deep.bxm', 'deep.json', 'studio_muscles.json', 'borders.json', 'group_lines.json'):
        if os.path.exists(os.path.join(src, f)):
            shutil.copy(os.path.join(src, f), os.path.join(dst, f))
    json.dump(rep, open(os.path.join(dst, 'cut_borders.json'), 'w'), indent=1)
    log('wrote %s' % dst)


if __name__ == '__main__':
    main()
