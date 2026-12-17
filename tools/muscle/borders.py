"""
Clean muscle borders: the last step on the studio body's labels (after group_lines.py).

The region passes decide each skin point's muscle from rays and walks, one vertex at a time, so their borders come
out jagged: wiggles of a few millimetres to a centimetre, single-vertex spikes and small bites out of a neighbour.
A colour-coded anatomy chart draws each border as one clean curve along the groove between two muscles. This step
redraws the borders that way, with the methods mesh segmentation uses for clean boundaries:

  1. fields    each muscle's skin becomes an indicator field (1 inside, 0 outside) and the fields diffuse over
               the mesh together (heat flow: a few Jacobi steps of the graph Laplacian). Taking the largest field
               at each point then moves every border like curve-shortening flow: wiggles and spikes melt, while
               the border stays where it was on average (the label-indicator smoothing of arXiv 1907.10163; the
               same flow as the geodesic curvature flow of Mesh Snapping, Zhang et al. 2010)
  2. grooves   the diffusion is weak across the sculpt's valleys (edge weight exp(-beta * valley depth)), the
               minima rule (Hoffman & Richards: people see part boundaries in concave creases), so a border that
               lies in a groove stays in it and a smooth border straightens toward the nearest one
  3. areas     each muscle keeps its skin area: a per-muscle offset on its field is tuned until every muscle is
               within `tol` of its area before (the flow would otherwise shrink narrow and convex regions). The
               small muscles of the hands, feet and face (under `small` skin points) are left as they were
  4. checks    specks under `speck` vertices join their neighbours, no muscle loses more than `keep` of its skin,
               and the right side is the mirror of the left

  python borders.py <studio dir> <out dir> [--iters 80] [--beta 6] [--tol 0.02] [--keep 0.15] [--speck 25]
                   [--small 150]

  studio dir   group_lines.py's output (surface.bxm, surface_labels.*, deep.*, studio_muscles.json)
  out dir      the same files with the borders redrawn; borders.json reports border length, the share of border
               in a groove, separate patches and the largest area changes, before and after
"""
import sys
import os
import json
import shutil
import time
import numpy as np
from scipy.sparse import coo_matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'anatomy-pipeline'))
import studio_muscles as sm  # noqa: E402

GROOVE = 0.25            # concavity above which a border point is in a groove (as group_lines.py)
T0 = time.time()


def log(msg):
    print('[%6.1fs] %s' % (time.time() - T0, msg), flush=True)


def vertex_areas(P, T):
    a = 0.5 * np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1)
    va = np.zeros(len(P))
    for i in range(3):
        np.add.at(va, T[:, i], a / 3)
    return va


def report(L, P, A, c, names, left):
    """Border length (metres, left side), share of border points in a groove, separate patches per muscle."""
    rows, cols = A.nonzero()
    up = rows < cols
    r, q = rows[up], cols[up]
    b = (L[r] != L[q]) & left[r] & left[q]
    length = float(np.linalg.norm(P[r[b]] - P[q[b]], axis=1).sum())
    bv = np.unique(np.concatenate([r[b], q[b]]))
    groove = float(np.mean(c[bv] > GROOVE)) if len(bv) else 0.0
    patches = 0
    for lb in np.unique(L[left]):
        if names[lb] in ('bone', 'none', 'head'):
            continue
        _, _, nc = sm.components(left & (L == lb), A)
        patches += nc
    return dict(border_m=round(length, 2), in_groove=round(groove, 3), patches=int(patches))


def main():
    argv = sys.argv[1:]
    src, dst = argv[0], argv[1]
    opt = lambda k, d: float(argv[argv.index(k) + 1]) if k in argv else d
    iters, beta, tol = int(opt('--iters', 80)), opt('--beta', 6.0), opt('--tol', 0.02)
    keep, speck, small = opt('--keep', 0.15), int(opt('--speck', 25)), int(opt('--small', 150))
    os.makedirs(dst, exist_ok=True)
    P, T = sm.read_surface(src)
    meta = json.load(open(os.path.join(src, 'surface_labels.json')))
    names = meta['labels']
    L = np.fromfile(os.path.join(src, 'surface_labels.bin'), dtype=np.uint16).astype(np.int64)
    n, K = len(P), len(names)
    A, deg = sm.graph(T, n)
    c = sm.concavity(P, T, A, deg)
    va = vertex_areas(P, T)
    left = P[:, 0] > sm.MIRROR_X + sm.SIDE_TOL
    before = report(L, P, A, c, names, left)
    log('before: %s' % before)

    # 1-2: indicator fields, diffused with weak links across valleys
    rows, cols = A.nonzero()
    w = np.exp(-beta * np.maximum(0.0, np.maximum(c[rows], c[cols]))).astype(np.float32)
    W = coo_matrix((w, (rows, cols)), shape=(n, n)).tocsr()
    dw = np.asarray(W.sum(1)).ravel().astype(np.float32)
    F = np.zeros((n, K), np.float32)
    F[np.arange(n), L] = 1.0
    for _ in range(iters):
        F = (F + W @ F) / (1.0 + dw)[:, None]
    log('fields diffused: %d steps, beta %.1f' % (iters, beta))

    # 3: per-muscle offsets so each keeps its area (only labels present; the argmax never picks an absent one)
    # muscles under `small` skin points (the small muscles of the hands, feet and face) keep their skin as it was:
    # their fields fade in the diffusion and an offset big enough to hold them would let them spill
    A0 = np.bincount(L, weights=va, minlength=K)
    cnt = np.bincount(L, minlength=K)
    present = A0 > 0
    tiny = present & (cnt < small)
    pinned = tiny[L]
    F[:, tiny] = 0.0
    floor = 50 * np.median(va)
    b = np.where(present, 0.0, -10.0).astype(np.float32)
    for it in range(120):
        L2 = np.where(pinned, L, np.argmax(F + b, axis=1))
        A2 = np.bincount(L2, weights=va, minlength=K)
        err = np.where(present & ~tiny, (A0 - A2) / np.maximum(A0, floor), 0.0)
        if np.abs(err).max() < tol:
            break
        b = np.clip(b + 0.1 * np.clip(err, -0.5, 0.5), -0.3, 0.3).astype(np.float32)
    log('areas matched in %d rounds: largest change %.1f%%; %d small muscles left as they were'
        % (it + 1, 100 * np.abs(err).max(), (tiny & ~np.isin(np.arange(K), [i for i, x in enumerate(names) if x in ('bone', 'none', 'head')])).sum()))
    del F

    # 4: specks, the keep guard, mirror
    L2, sp = sm.drop_islands(L2, A, np.ones(n, bool), frac=0.0, min_v=speck)
    if sp:
        log('specks joined to their neighbours: %d skin points' % sp)
    cnt0 = np.bincount(L[left], minlength=K)
    cnt2 = np.bincount(L2[left], minlength=K)
    lost = [i for i in range(K) if cnt0[i] and cnt2[i] < (1 - keep) * cnt0[i]]
    if lost:
        back = np.isin(L, lost) & (L2 != L)
        L2[back] = L[back]
        log('kept as they were (would lose over %.0f%%): %s' % (100 * keep, ', '.join(names[i] for i in lost)))
    mir = sm.mirror_index(P)
    right = P[:, 0] < sm.MIRROR_X - sm.SIDE_TOL
    label_of = {x: i for i, x in enumerate(names)}
    sw = np.array([label_of.get(sm.swap_side(x), i) for i, x in enumerate(names)])
    L2[right] = sw[L2[mir[right]]]
    after = report(L2, P, A, c, names, left)
    changed = int((L2 != L).sum())
    A2 = np.bincount(L2, weights=va, minlength=K)
    moves = sorted(((A2[i] - A0[i]) / A0[i], names[i]) for i in range(K) if A0[i] > 0 and names[i].endswith('_l'))
    log('after: %s; skin points that changed muscle: %d' % (after, changed))

    # write
    for f in ('surface.bxm', 'deep.bxm', 'deep.json', 'group_lines.json'):
        if os.path.exists(os.path.join(src, f)):
            shutil.copy(os.path.join(src, f), os.path.join(dst, f))
    cnt = np.bincount(L2, minlength=K)
    meta['counts'] = {x: int(k) for x, k in zip(names, cnt) if k}
    meta['borders'] = dict(iters=iters, beta=beta, changed=changed, before=before, after=after)
    json.dump(meta, open(os.path.join(dst, 'surface_labels.json'), 'w'))
    L2.astype(np.uint16).tofile(os.path.join(dst, 'surface_labels.bin'))
    rep = json.load(open(os.path.join(src, 'studio_muscles.json')))
    for x, r in rep.items():
        if x in label_of:
            r['vertices'] = int(cnt[label_of[x]])
    json.dump(rep, open(os.path.join(dst, 'studio_muscles.json'), 'w'), indent=1)
    json.dump(dict(before=before, after=after, changed=changed,
                   largest_area_changes=[dict(muscle=m, change=round(float(v), 3)) for v, m in moves[:5] + moves[-5:]]),
              open(os.path.join(dst, 'borders.json'), 'w'), indent=1)
    log('wrote %s' % dst)


if __name__ == '__main__':
    main()
