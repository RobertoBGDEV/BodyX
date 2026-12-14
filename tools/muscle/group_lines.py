"""
Group outlines onto the body's lines: the last step on the studio body's labels.

When the app highlights a training group (chest, shoulders, biceps, quads...), what shows is the union of its
muscles' skin regions, and its outline should be the line the sculpt draws round that group: the deltopectoral
groove between chest and shoulder, the linea semilunaris between abs and obliques, the groove where the deltoid
inserts between biceps and triceps. studio_muscles.py snaps each muscle's borders to the grooves within its own
region pass, but a border between two passes (chest | shoulders, abs | obliques after the arms moved) had only
one free side, and a groove 3-4 cm away is out of its reach. Here the borders between groups are re-decided:

  1. groups    every skin vertex gets its muscle's training group (the atlas group, per side)
  2. snap      a random walker on the mesh, as in studio_muscles.snap_to_grooves, decides the band of skin
               within `band` of a group border between the groups whose cores surround it; walks cross the
               sculpt's valleys reluctantly, so the outline settles in the deepest groove nearby. Only borders
               between two muscle groups move (bone, head, hands and feet stay), and only within `reach` of a
               groove deeper than `gate`: where the skin is smooth the atlas's outline stands
  3. muscles   skin that changed group takes the muscle of the nearest skin of its new group (along the mesh);
               the borders between the muscles of a group are left as they were
  4. checks    no muscle may lose more than `keep` of its skin (a muscle is never pushed off the body), and the
               right side is the mirror of the left

  python group_lines.py <studio dir> <out dir> [--band 0.05] [--beta 12] [--prior 0.005] [--frac 0.45]
                                                    [--gate 0.3] [--reach 0.03] [--iters 3] [--keep 0.35]

  studio dir   studio_muscles.py's output after the last region (surface.bxm, surface_labels.*, deep.*)
  out dir      the same files with the group outlines moved; group_lines.json reports each border's share in
               a groove before and after
"""
import sys
import os
import json
import shutil
import time
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'anatomy-pipeline'))
import studio_muscles as sm  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
FIXED = ('hands', 'feet', 'head', 'jaw', 'eye')        # groups whose outline is the body's own edge
GROOVE = 0.25                                         # concavity above which a border vertex is in a groove
T0 = time.time()


def log(msg):
    print('[%6.1fs] %s' % (time.time() - T0, msg), flush=True)


def ring_max(c, A, k):
    """The largest value of c within k rings of each vertex."""
    m = c.copy()
    for _ in range(k):
        m = np.maximum(m, np.maximum.reduceat(m[A.indices], A.indptr[:-1]))
    return m


def border_report(A, P, G, gnames, c, left, movable):
    """Per pair of muscle groups (left side): border vertices and the share of them in a groove."""
    rows, cols = A.nonzero()
    b = (G[rows] != G[cols]) & left[rows] & movable[G[rows]] & movable[G[cols]]
    pairs = {}
    for r, q in zip(rows[b], cols[b]):
        pairs.setdefault(tuple(sorted((gnames[G[r]], gnames[G[q]]))), set()).add(r)
    out = {}
    for k, vs in pairs.items():
        vs = np.fromiter(vs, int)
        if len(vs) >= 30:
            out[' | '.join(k)] = dict(vertices=int(len(vs)), in_groove=round(float(np.mean(c[vs] > GROOVE)), 3))
    return out


def main():
    argv = sys.argv[1:]
    src, dst = argv[0], argv[1]
    opt = lambda k, d: float(argv[argv.index(k) + 1]) if k in argv else d
    band, beta, keep = opt('--band', 0.05), opt('--beta', 12.0), opt('--keep', 0.35)
    prior, frac = opt('--prior', 0.005), opt('--frac', 0.45)
    gate, reach, iters = opt('--gate', 0.3), opt('--reach', 0.03), int(opt('--iters', 3))
    os.makedirs(dst, exist_ok=True)
    cat = {s['id']: s for s in json.load(open(os.path.join(REPO, 'Assets', 'Anatomy', 'catalog.json')))['structures']}
    Q, TQ = sm.read_surface(src)
    meta = json.load(open(os.path.join(src, 'surface_labels.json')))
    names = meta['labels']
    L = np.fromfile(os.path.join(src, 'surface_labels.bin'), dtype=np.uint16).astype(np.int64)
    n = len(Q)
    A, deg = sm.graph(TQ, n)
    c = sm.concavity(Q, TQ, A, deg)

    # 1: groups
    def group_of(name):
        s = cat.get(name.split('#')[0])
        if not s or s.get('tissue') != 'muscle':
            return name                                   # bone, head, none: a group of its own
        b = name.split('#')[0]
        return '%s_%s' % (s.get('group'), b[-1] if b[-2:] in ('_l', '_r') else 'c')
    gnames = sorted({group_of(x) for x in names})
    gi = {g: i for i, g in enumerate(gnames)}
    lab_group = np.array([gi[group_of(x)] for x in names])
    G = lab_group[L]
    muscle_group = np.array([g[:-2] not in FIXED and g[-2:] in ('_l', '_r', '_c') and g not in names for g in gnames])
    left = Q[:, 0] > sm.MIRROR_X + sm.SIDE_TOL
    before = border_report(A, Q, G, gnames, c, left, muscle_group)

    # 2: snap the group borders (left side; muscle groups only)
    rows, cols = A.nonzero()
    ring = np.median(np.linalg.norm(Q[rows] - Q[cols], axis=1))
    near = ring_max(c, A, int(round(reach / ring))) > gate
    sm.log = log
    G2 = G.copy()
    for _ in range(iters):                              # each round moves an outline at most `band`
        region = left & muscle_group[G2] & near
        Gn = sm.snap_to_grooves(Q, TQ, G2, region, band=band, beta=beta, prior=prior, frac=frac)
        G2 = np.where(region & muscle_group[Gn], Gn, G2)
    region = left & muscle_group[G] & near
    moved = region & (G2 != G)
    G2 = np.where(moved, G2, G)
    log('group outlines: %d skin points changed group' % moved.sum())

    # 3: the muscle of the nearest skin of the new group, along the mesh within that group
    elen = np.linalg.norm(Q[rows] - Q[cols], axis=1)
    L2 = L.copy()
    for g in np.unique(G2[moved]):
        inside = G2 == g
        e = inside[rows] & inside[cols]
        W = coo_matrix((elen[e], (rows[e], cols[e])), shape=(n, n)).tocsr()
        seeds = np.nonzero(inside & (G == g) & ~moved)[0]
        todo = np.nonzero(moved & (G2 == g))[0]
        if not len(seeds):
            G2[todo] = G[todo]
            continue
        _, _, srcs = dijkstra(W, indices=seeds, min_only=True, return_predecessors=True, limit=0.15)
        got = srcs[todo]
        ok = got >= 0
        L2[todo[ok]] = L[got[ok]]
        G2[todo[~ok]] = G[todo[~ok]]                    # unreachable inside its new group: stays

    # 4: no muscle pushed off the body; mirror
    cnt0 = np.bincount(L[left], minlength=len(names))
    for _ in range(3):
        cnt2 = np.bincount(L2[left], minlength=len(names))
        lost = [i for i in range(len(names)) if cnt0[i] and cnt2[i] < (1 - keep) * cnt0[i]]
        if not lost:
            break
        back = left & np.isin(L, lost) & (L2 != L)
        L2[back] = L[back]
        log('kept from shrinking past %.0f%%: %s' % (100 * keep, ', '.join(names[i] for i in lost)))
    L2, specks = sm.drop_islands(L2, A, left, frac=0.0, min_v=10)
    if specks:
        log('specks joined to their neighbours: %d skin points' % specks)
    mir = sm.mirror_index(Q)
    right = (Q[:, 0] < sm.MIRROR_X) & np.isin(mir, np.nonzero(region)[0])
    label_of = {x: i for i, x in enumerate(names)}
    sw = np.array([label_of.get(sm.swap_side(x), i) for i, x in enumerate(names)])
    L2[right] = sw[L2[mir[right]]]
    G3 = lab_group[L2]
    after = border_report(A, Q, G3, gnames, c, left, muscle_group)
    tot = lambda r: (sum(v['vertices'] for v in r.values()), sum(v['vertices'] * v['in_groove'] for v in r.values()))
    (nb, gb), (na, ga) = tot(before), tot(after)
    log('group borders in a groove: %.0f%% of %d border points before, %.0f%% of %d after'
        % (100 * gb / nb, nb, 100 * ga / na, na))
    changed = (L2 != L).sum()
    log('skin points that changed muscle: %d' % changed)

    # write
    for f in ('surface.bxm', 'deep.bxm', 'deep.json'):
        if os.path.exists(os.path.join(src, f)):
            shutil.copy(os.path.join(src, f), os.path.join(dst, f))
    cnt = np.bincount(L2, minlength=len(names))
    meta['counts'] = {x: int(k) for x, k in zip(names, cnt) if k}
    meta['group_lines'] = dict(band=band, beta=beta, changed=int(changed),
                               in_groove_before=round(gb / nb, 3), in_groove_after=round(ga / na, 3))
    json.dump(meta, open(os.path.join(dst, 'surface_labels.json'), 'w'))
    L2.astype(np.uint16).tofile(os.path.join(dst, 'surface_labels.bin'))
    rep = json.load(open(os.path.join(src, 'studio_muscles.json')))
    for x, r in rep.items():
        if x in label_of:
            r['vertices'] = int(cnt[label_of[x]])
    json.dump(rep, open(os.path.join(dst, 'studio_muscles.json'), 'w'), indent=1)
    pairs = sorted(set(before) | set(after))
    json.dump({k: dict(before=before.get(k), after=after.get(k)) for k in pairs},
              open(os.path.join(dst, 'group_lines.json'), 'w'), indent=1)
    log('wrote %s' % dst)


if __name__ == '__main__':
    main()
