"""
What covers each muscle: written into the catalog so the apps can show a selected muscle that lies
under others (the medial head of the triceps under the long and lateral heads, the brachialis under the
biceps): when one is selected, the structures over it step aside.

  annotate_cover.py -- <pack.bxm> <catalog.json>        (updates the catalog in place)

For every muscle and connective structure, rays leave its outer face (vertices whose normal points away
from the nearest bone) along the normal; the first other muscle or connective sheet each ray meets covers
it there. Adds to each:
  covered     share of its outer face that another muscle covers (0..1)
  covered_by  the muscles covering at least 6% of it, most first (its own side or central)
With a skin pack, also lists each structure under the skin patches over it (rays along its normals to
the nearest skin), so the apps open those patches when it is selected (CutawayPlanner, viewer.js).
Runs with Blender's Python module (bpy, for mathutils' BVH) and numpy + scipy.
"""
import sys
import os
import json
import numpy as np
from scipy.spatial import cKDTree
import bpy  # noqa: F401  (loads mathutils)
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bxm_py  # noqa: E402

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
PACK, CAT = argv[0], argv[1]
hdr, M = bxm_py.read(PACK)
cat = json.load(open(CAT))
S = {s['id']: s for s in cat['structures']}
bones = [k for k, s in S.items() if s['tissue'] == 'bone' and k in M]
BP = np.vstack([M[k]['positions'] for k in bones])
btree = cKDTree(BP)
# muscles and the connective sheets over them (palmar aponeurosis, thoracolumbar fascia, iliotibial
# tract): either can cover a selected structure and step aside
musc = [k for k, s in S.items() if s['tissue'] in ('muscle', 'connective') and k in M]
P_, T_, own, off = [], [], [], 0
for k in musc:
    P_.append(M[k]['positions'])
    T_.append(M[k]['indices'] + off)
    own += [k] * len(M[k]['indices'])
    off += len(M[k]['positions'])
bvh = BVHTree.FromPolygons(np.vstack(P_).tolist(), np.vstack(T_).tolist())
own = np.array(own)
rng = np.random.default_rng(1)
n_cov = 0
for k in musc:
    P, N = M[k]['positions'], M[k]['normals']
    d, j = btree.query(P)
    away = (P - BP[j]) / np.maximum(d, 1e-6)[:, None]
    outer = np.nonzero((N * away).sum(1) > 0.3)[0]
    if len(outer) == 0:
        continue
    idx = outer[rng.permutation(len(outer))[:240]]
    cx = S[k]['center'][0]
    hits, n = {}, 0
    for i in idx:
        # an arm's inner side faces the trunk, not a viewer: rays from it toward the midline do not count
        if abs(cx) > 0.14 and -np.sign(cx) * N[i][0] > 0.5:
            continue
        n += 1
        o = P[i] + N[i] * 0.0015                      # start just outside its own surface
        h = bvh.ray_cast(o.tolist(), N[i].tolist(), 0.015)   # lying on it, not across a gap (arm to trunk)
        if h[0] is None or own[h[2]] == k:
            continue
        w = own[h[2]]
        hits[str(w)] = hits.get(str(w), 0) + 1
    # a structure on the other side (at the midline) never steps aside for this one: the cutaway
    # opens on this side only
    for w in list(hits):
        if S[k]['side'] in ('l', 'r') and S[w]['side'] not in (S[k]['side'], 'c'):
            del hits[w]
    covered = sum(hits.values()) / max(n, 1)
    by = [str(w) for w, c in sorted(hits.items(), key=lambda x: -x[1]) if c / max(n, 1) >= 0.06]
    S[k]['covered'] = round(covered, 3)
    S[k]['covered_by'] = by
    n_cov += covered > 0.5

# The skin over each structure. Rays leave every selectable structure along its normals; the first skin
# each meets within a few centimetres of the structure's nearest skin (the far side of the body does not
# count) is skin over it. A patch over at least 12% of it lists it in `under`, so selecting it opens that
# patch even when it lies deep (multifidus under the erector patch, rhomboid minor under the trapezius,
# the hand's muscles under the hand). The base skin and the head never open.
patches = [k for k, s in S.items() if s['tissue'] == 'skin' and k.startswith('skin_') and k in M]
if patches:
    skins = patches + [k for k in ('head',) if k in M and k not in patches]
    P2, T2, own2, off = [], [], [], 0
    for k in skins:
        P2.append(M[k]['positions'])
        T2.append(M[k]['indices'] + off)
        own2 += [k] * len(M[k]['indices'])
        off += len(M[k]['positions'])
    sbvh = BVHTree.FromPolygons(np.vstack(P2).tolist(), np.vstack(T2).tolist())
    own2 = np.array(own2)
    for p in patches:
        if p == 'skin_body':
            S[p]['under'] = []                       # never opens: it would bare the whole body
    n_added, none = 0, []
    sel = [k for k, s in S.items() if s['tissue'] in ('muscle', 'connective') and k in M]
    for k in sel:
        P, N = M[k]['positions'], M[k]['normals']
        idx = rng.permutation(len(P))[:400]
        hits = []
        for i in idx:
            h = sbvh.ray_cast((P[i] + N[i] * 0.001).tolist(), N[i].tolist(), 0.12)
            if h[0] is not None:
                hits.append((str(own2[h[2]]), h[3]))
        if not hits:
            continue
        d = np.array([x[1] for x in hits])
        near = d <= np.percentile(d, 10) + 0.03
        cnt = {}
        for (w, _), ok in zip(hits, near):
            if ok:
                cnt[w] = cnt.get(w, 0) + 1
        tot = sum(cnt.values())
        over = [w for w, c in sorted(cnt.items(), key=lambda x: -x[1])
                if w in patches and w != 'skin_body' and c >= max(4, 0.12 * tot)
                and (S[k]['side'] == 'c' or S[w]['side'] == S[k]['side'])]
        for w in over:
            u = S[w].setdefault('under', [])
            if k not in u:
                u.append(k)
                n_added += 1
        if not any(k in (S[w].get('under') or []) for w in patches):
            none.append(k)
    # under the sculpted neck (the head mesh does not open) or deep in the pelvis no ray finds a patch:
    # the nearest patch on its side within 6 cm opens instead
    ptree = {w: cKDTree(M[w]['positions']) for w in patches if w != 'skin_body'}
    still = []
    for k in none:
        P = M[k]['positions'][rng.permutation(len(M[k]['positions']))[:300]]
        best = min(((float(ptree[w].query(P)[0].min()), w) for w in ptree
                    if S[k]['side'] == 'c' or S[w]['side'] == S[k]['side']), default=(9, None))
        if best[0] < 0.06:
            S[best[1]].setdefault('under', []).append(k)
            n_added += 1
        else:
            still.append(k)
    none = still
    print('skin projection: %d structure-patch pairs added; %d structures with no patch over them' % (n_added, len(none)))
    if none:
        print('  no patch over:', ', '.join(none[:40]))

json.dump(cat, open(CAT, 'w'), separators=(',', ':'))
print('annotated', len(musc), 'muscles and connective structures;', n_cov, 'mostly covered (> 50%)')
for k in ('medial_head_of_triceps_brachii_l', 'brachialis_muscle_l', 'short_head_of_biceps_brachii_l', 'long_head_of_triceps_brachii_l',
          'clavicular_part_of_deltoid_muscle_l', 'sternocostal_head_of_pectoralis_major_muscle_l', 'descending_part_of_trapezius_muscle_l'):
    if k in S and 'covered' in S[k]:
        print('  %-48s covered %.2f by %s' % (k, S[k]['covered'], S[k]['covered_by'][:4]))
