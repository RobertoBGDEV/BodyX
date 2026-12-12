"""
Geometry audit of muscle ids against anatomy: does the mesh that carries an id have the anatomy
its name says?

  validate_anatomy.py -- <pack.bxm> <catalog.json> [--spec reference/anatomy_spec.json] [--out report.json]

Runs with Blender's Python module (bpy, for mathutils' BVH trees) and numpy + scipy. For every muscle
in the spec (both sides) it checks:

  ids        the mesh exists, its catalog side matches its id suffix, its centroid lies on that side
  mirror     the left and right meshes mirror each other (a swapped pair shows as a large offset)
  attach     each expected origin / insertion bone lies within 1 cm of the muscle
  order      anatomical ordering against its neighbours (anterior deltoid in front of lateral, upper
             trapezius above middle, long head of biceps lateral to short head, ...)
  cover      tap test: a ray from the skin over each part of the muscle that lies under the skin meets
             that muscle first (a neighbour poking through it, or one wrongly lying over it, shows
             here: a tap there would select the neighbour)
  overlap    share of its vertices lying inside each neighbouring muscle (interpenetration)

Prints a table and writes the full report as JSON. Exit code 1 when any check fails.
"""
import sys
import os
import re
import json
import numpy as np
from scipy.spatial import cKDTree
import bpy  # noqa: F401  (loads mathutils)
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bxm_py  # noqa: E402

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
PACK, CAT = argv[0], argv[1]


def opt(name, default=None):
    return argv[argv.index('--' + name) + 1] if '--' + name in argv else default


SPEC = json.load(open(opt('spec', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'reference', 'anatomy_spec.json'))))
hdr, M = bxm_py.read(PACK)
cat = json.load(open(CAT))
S = {s['id']: s for s in cat['structures']}
ATTACH_D = 0.010


def base_of(sid):
    return sid[:-2] if sid[-2:] in ('_l', '_r') else sid


def side_of(sid):
    return sid[-1] if sid[-2:] in ('_l', '_r') else 'c'


bones = [k for k, s in S.items() if s['tissue'] == 'bone' and k in M]
bone_tree = {k: cKDTree(M[k]['positions']) for k in bones}
ALL_BONE_P = np.vstack([M[k]['positions'] for k in bones])
ALL_BONE_TREE = cKDTree(ALL_BONE_P)
# one BVH over every muscle and tendon mesh, each triangle knowing its structure
soft = [k for k, s in S.items() if s['tissue'] in ('muscle', 'connective') and k in M]
allP, allT, owner = [], [], []
off = 0
for k in soft:
    P, I = M[k]['positions'], M[k]['indices']
    allP.append(P)
    allT.append(I + off)
    owner += [k] * len(I)
    off += len(P)
allP, allT, owner = np.vstack(allP), np.vstack(allT), np.array(owner)
# the skin (the app's cutaway patches, or one body skin): taps come through it
skin_ids = [k for k, s in S.items() if s['tissue'] == 'skin' and k in M and k.startswith('skin_')]
SKIN_P = np.vstack([M[k]['positions'] for k in skin_ids]) if skin_ids else None
SKIN_TREE = cKDTree(SKIN_P) if skin_ids else None
BVH = BVHTree.FromPolygons(allP.tolist(), allT.tolist())
mesh_bvh = {}


def bvh_of(k):
    if k not in mesh_bvh:
        mesh_bvh[k] = BVHTree.FromPolygons(M[k]['positions'].tolist(), M[k]['indices'].tolist())
    return mesh_bvh[k]


def centroid(k):
    P, I = M[k]['positions'], M[k]['indices']
    a = np.linalg.norm(np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]]), axis=1)
    return (P[I].mean(1) * a[:, None]).sum(0) / max(a.sum(), 1e-12)


def inside(k, pts):
    """Parity test against mesh k along three axes (majority vote)."""
    b = bvh_of(k)
    votes = np.zeros(len(pts), int)
    for d in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
        for i, p in enumerate(pts):
            o = np.array(p, float)
            n = 0
            for _ in range(32):
                h = b.ray_cast(o.tolist(), d, 2.0)
                if h[0] is None:
                    break
                n += 1
                o = np.array(h[0]) + np.array(d) * 1e-5
            votes[i] += n % 2
    return votes >= 2


report = {'muscles': {}, 'order': [], 'failures': []}
rng = np.random.default_rng(0)


ALLOW = {(a['id'], a['check']): a for a in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'reference', 'audit_allowances.json')))['allowances']}


def fail(msg):
    report['failures'].append(msg)


for b in SPEC['muscles']:
    for side in ('l', 'r'):
        k = '%s_%s' % (b, side)
        r = {'id': k}
        report['muscles'][k] = r
        if k not in M or k not in S:
            fail('%s: missing (pack %s, catalog %s)' % (k, k in M, k in S))
            continue
        s = S[k]
        c = centroid(k)
        r.update(name=s['name'], side=s['side'], layer=s['layer'], centroid=np.round(c, 4).tolist())
        if s['side'] != side:
            fail('%s: catalog side %s' % (k, s['side']))
        if np.sign(c[0]) != (1 if side == 'l' else -1):
            fail('%s: centroid x %.3f is on the other side' % (k, c[0]))
        # attachments
        att = []
        for alts in SPEC['muscles'][b].get('attach', []):
            best = (0, None, None)
            expected_pts = []
            for bk in bones:
                if side_of(bk) not in (side, 'c'):
                    continue
                if not any(re.search(a, base_of(bk)) for a in alts):
                    continue
                expected_pts.append(M[bk]['positions'])
                d, _ = bone_tree[bk].query(M[k]['positions'], distance_upper_bound=ATTACH_D)
                ok_ = np.isfinite(d)
                n = int(ok_.sum())
                if n > best[0]:
                    best = (n, bk, M[k]['positions'][ok_].mean(0))
            # where the attachment is (the muscle's contact with the bone), or, when the muscle does not
            # reach the expected bones, where those bones are: the render audit expects the highlight there
            contact = best[2] if best[2] is not None else (np.vstack(expected_pts).mean(0) if expected_pts else None)
            att.append({'expect': alts, 'bone': best[1], 'verts_within_1cm': best[0],
                        'contact': None if contact is None else np.round(contact, 4).tolist(), 'reached': best[2] is not None})
            if best[0] < 3:
                fail('%s: no attachment to %s' % (k, ' | '.join(alts)))
        r['attach'] = att
        # cover (tap test): from the skin point over each of the muscle's vertices that lie under the
        # skin (within 3 cm of it), a ray toward the vertex: the first muscle it meets is what a tap there
        # selects. Without skin in the pack, rays come in from 4 cm out along the vertex normal.
        P, N = M[k]['positions'], M[k]['normals']
        idx = rng.choice(len(P), min(500, len(P)), replace=False)
        hits = {}
        for i in idx:
            if SKIN_TREE is not None:
                dq, j = SKIN_TREE.query(P[i])
                if dq > 0.03:
                    continue
                q = SKIN_P[j]
                d = P[i] - q
                L = float(np.linalg.norm(d))
                if L < 1e-5:
                    continue
                h = BVH.ray_cast((q - d / L * 0.002).tolist(), (d / L).tolist(), L + 0.006)
            else:
                # no skin: only the muscle's outer face (its normal points away from the nearest bone)
                db, jb = ALL_BONE_TREE.query(P[i])
                away = (P[i] - ALL_BONE_P[jb]) / max(db, 1e-6)
                if float(N[i] @ away) < 0.3:
                    continue
                h = BVH.ray_cast((P[i] + N[i] * 0.04).tolist(), (-N[i]).tolist(), 0.06)
            if h[0] is None:
                continue
            w = owner[h[2]]
            hits[w] = hits.get(w, 0) + 1
        tot = sum(hits.values())
        own = hits.get(k, 0) / max(tot, 1)
        others = sorted(((n / max(tot, 1), w) for w, n in hits.items() if w != k), reverse=True)[:4]
        r['cover'] = {'own': round(own, 3), 'samples': tot, 'covered_by': [(w, round(f, 3)) for f, w in others]}
        if b in SPEC.get('superficial', []) and tot >= 20 and own < 0.35:
            fail('%s: a tap over it selects it only %.0f%% of the time; %s' % (k, 100 * own, ', '.join('%s %.0f%%' % (w, 100 * f) for f, w in others[:2])))
# territory against the source anatomy: the same rays from the app's skin, cast into the unsculpted
# anatomical pack (lifted at the neck like the athlete's) and into this pack. Where the source anatomy
# puts muscle A under a skin point, a tap there should select A here too.
REF = opt('reference')
if REF and SKIN_P is not None:
    import neck_fit
    rhdr, RM = bxm_py.read(REF)
    rcat = {s['id']: s for s in json.load(open(opt('reference-catalog')))['structures']}
    for k in RM:                                     # lifted at the neck like the athlete, then posed like it
        P = RM[k]['positions']
        bl = neck_fit.lift(np.c_[P[:, 0], -P[:, 2], P[:, 1]])
        RM[k]['positions'] = np.c_[bl[:, 0], bl[:, 2], -bl[:, 1]]
    import repose
    repose.pose_like(cat, RM, rcat)
    rP, rT, rown, off = [], [], [], 0
    for k, s in rcat.items():
        if s['tissue'] not in ('muscle', 'connective') or k not in RM:
            continue
        P = RM[k]['positions']
        rP.append(P)
        rT.append(RM[k]['indices'] + off)
        rown += [k] * len(RM[k]['indices'])
        off += len(P)
    RBVH = BVHTree.FromPolygons(np.vstack(rP).tolist(), np.vstack(rT).tolist())
    rown = np.array(rown)
    skin_n = np.vstack([M[k]['normals'] for k in skin_ids])
    sel = rng.choice(len(SKIN_P), min(60000, len(SKIN_P)), replace=False)
    pairs = []
    for i in sel:
        q, n = SKIN_P[i], skin_n[i]
        # the skin's normal can face either way on double-sided patches: aim at the body's axis side
        o = (q + n * 0.001).tolist()
        d = (-n).tolist()
        ha = BVH.ray_cast(o, d, 0.08)
        hr = RBVH.ray_cast(o, d, 0.08)
        if ha[0] is None or hr[0] is None:
            continue
        pairs.append((rown[hr[2]], owner[ha[2]]))
    terr = {}
    for b in SPEC['muscles']:
        for side in ('l', 'r'):
            k = '%s_%s' % (b, side)
            ref_rays = [a for r_, a in pairs if r_ == k]
            got = [r_ for r_, a in pairs if a == k]
            if not ref_rays:
                continue
            keep = sum(1 for a in ref_rays if a == k) / len(ref_rays)
            thieves = {}
            for a in ref_rays:
                if a != k:
                    thieves[a] = thieves.get(a, 0) + 1
            stolen = {}
            for r_ in got:
                if r_ != k:
                    stolen[r_] = stolen.get(r_, 0) + 1
            t = {'rays': len(ref_rays), 'kept': round(keep, 3),
                 'taken_by': sorted(((w, round(n / len(ref_rays), 3)) for w, n in thieves.items()), key=lambda x: -x[1])[:3],
                 'took_from': sorted(((w, round(n / max(len(got), 1), 3)) for w, n in stolen.items()), key=lambda x: -x[1])[:3]}
            terr[k] = t
            report['muscles'][k]['territory'] = t
            # as audit_catalog.py: below 70 % fails, 70-80 % warns (a sculpted belly redistributes the surface
            # between neighbouring heads: the athlete's brachialis shows between biceps and triceps), and an
            # accepted deviation (reference/audit_allowances.json) holds down to its limit
            msg = '%s: keeps only %.0f%% of its skin territory in the source anatomy; taken by %s' % (
                k, 100 * keep, ', '.join('%s %.0f%%' % (w, 100 * f) for w, f in t['taken_by'][:2]))
            allow = ALLOW.get((k, 'territory'))
            if len(ref_rays) >= 30 and keep < 0.7 and not (allow and keep >= allow['limit']):
                fail(msg)
            elif len(ref_rays) >= 30 and keep < 0.8:
                print('warn ' + msg + (' (accepted: %s)' % allow['reason'] if allow and keep < 0.7 else ''))
    report['territory_rays'] = len(pairs)


# mirror symmetry
for b in SPEC['muscles']:
    l, rr = report['muscles'].get(b + '_l', {}), report['muscles'].get(b + '_r', {})
    if 'centroid' in l and 'centroid' in rr:
        cl, cr = np.array(l['centroid']), np.array(rr['centroid']) * [-1, 1, 1]
        d = float(np.linalg.norm(cl - cr))
        l['mirror_offset_mm'] = rr['mirror_offset_mm'] = round(1000 * d, 1)
        if d > 0.015:
            fail('%s: left and right are %.0f mm apart after mirroring' % (b, 1000 * d))
# order
for axis, rel, a, b, why in SPEC['order']:
    for side in ('l', 'r'):
        ma, mb = report['muscles'].get('%s_%s' % (a, side), {}), report['muscles'].get('%s_%s' % (b, side), {})
        if 'centroid' not in ma or 'centroid' not in mb:
            continue
        ca, cb = np.array(ma['centroid']), np.array(mb['centroid'])
        va, vb = (abs(ca[0]), abs(cb[0])) if axis == 'lat' else (ca['xyz'.index(axis)], cb['xyz'.index(axis)])
        ok = va > vb if rel == '>' else va < vb
        report['order'].append({'side': side, 'rule': why, 'a': a, 'b': b, 'axis': axis, 'a_val': round(float(va), 4), 'b_val': round(float(vb), 4), 'ok': bool(ok)})
        if not ok:
            fail('%s side: %s (%s %s %.3f vs %s %.3f)' % (side, why, a, axis, va, b, vb))
# overlaps between neighbouring priority muscles (one side; the other mirrors it)
ov = []
keys = [b + '_l' for b in SPEC['muscles'] if b + '_l' in M]
box = {k: (M[k]['positions'].min(0), M[k]['positions'].max(0)) for k in keys}
for a in keys:
    pa = M[a]['positions']
    sample = pa[rng.choice(len(pa), min(150, len(pa)), replace=False)]
    for b in keys:
        if a == b:
            continue
        (amin, amax), (bmin, bmax) = box[a], box[b]
        if np.any(amax < bmin) or np.any(bmax < amin):
            continue
        f = float(inside(b, sample).mean())
        if f > 0.02:
            ov.append({'a': a, 'inside': b, 'share': round(f, 3)})
report['overlaps'] = sorted(ov, key=lambda o: -o['share'])
def muscle_of(sid):
    # 'transverse_part_of_trapezius_muscle_l' -> 'trapezius_muscle': parts of one muscle share edges
    b = base_of(sid)
    return b.split('_of_')[-1] if '_of_' in b else b


for o in report['overlaps']:
    o['same_muscle'] = muscle_of(o['a']) == muscle_of(o['inside'])
    # the parts of one muscle (one sheet in the source) overlap along their shared borders
    if o['share'] > (0.25 if o['same_muscle'] else 0.15):
        fail('%s: %.0f%% of its vertices lie inside %s' % (o['a'], 100 * o['share'], o['inside']))

# ---------------------------------------------------------------- print
print('%-48s %-6s %-9s %-42s %s' % ('id', 'side', 'mirror', 'attachments (verts within 1 cm)', 'tap test / territory kept vs source anatomy'))
for k, r in report['muscles'].items():
    if 'attach' not in r:
        continue
    at = ', '.join('%s %d' % (base_of(a['bone'] or '-'), a['verts_within_1cm']) for a in r['attach'])
    cv = r['cover']
    tr = r.get('territory')
    trs = ('kept %3.0f%% of %d rays, lost to %s' % (100 * tr['kept'], tr['rays'], ', '.join('%s %.0f%%' % (base_of(w), 100 * f) for w, f in tr['taken_by'][:2]))) if tr else ''
    print('%-48s %-6s %-9s %-42s tap %3.0f%% | %s' % (k, r['side'], '%.0fmm' % r.get('mirror_offset_mm', -1), at[:42], 100 * cv['own'], trs))
print()
for o in report['order']:
    if o['side'] == 'l':
        print('%-4s %s' % ('ok' if o['ok'] else 'FAIL', o['rule']))
print()
for o in report['overlaps'][:12]:
    print('overlap: %.0f%% of %s inside %s' % (100 * o['share'], o['a'], o['inside']))
print()
print('%d failures' % len(report['failures']))
for f in report['failures']:
    print('  -', f)
if opt('out'):
    json.dump(report, open(opt('out'), 'w'), indent=1)
sys.exit(1 if report['failures'] else 0)
