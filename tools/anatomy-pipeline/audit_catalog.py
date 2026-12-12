"""
Full-catalog anatomy audit: every muscle and connective structure of a pack, against curated anatomy
(reference/muscle_attachments.json) and against the unsculpted source atlas.

  audit_catalog.py -- <pack.bxm> <catalog.json> [--content Content/content.json]
                      [--reference <source pack.bxm> --reference-catalog <catalog.json> [--lift]]
                      [--out report.json] [--quiet]

Checks, per structure:
  side      id suffix, catalog side and centroid agree (central structures straddle the midline)
  mirror    a left/right pair mirrors (centroid within 15 mm, shapes within 8 mm median)
  attach    the curated origin and insertion bones (or the tendon / aponeurosis they act through)
            lie within 1 cm; bones the pack does not model (the athlete has no skull) are skipped
  region    the structure lies in its body segment (its nearest bones belong to that segment)
  group     its catalog group belongs to that same segment (a leg muscle grouped with the forearms
            gets the forearms' training target, sheet label and skin patch)
  target    its training target is a target of that segment
  source    (with --reference) no bone it touches in the source atlas is lost in the pack, its skin
            territory (what a tap selects) is kept, and it sits no deeper inside a neighbour than in
            the source
And per skin patch: a patch is one piece of skin over its own target's muscles (not two pieces in
different body parts).
Territory: below 70 % fails, 70-80 % warns; on the obliques' sheet over the rectus (its sheath,
regions.SPLITS) a tap belongs to the rectus. Overlaps found on a 48-point screen are confirmed on 400.
Accepted deviations, each with its reason and worst accepted value: reference/audit_allowances.json.
Runs with Blender's Python module (bpy, for mathutils' BVH) and numpy + scipy. Exit code 1 on failure.
"""
import sys
import os
import re
import json
import numpy as np
from scipy.spatial import cKDTree
import bpy  # noqa: F401
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bxm_py  # noqa: E402
from regions import Regions, SPLITS  # noqa: E402

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
PACK, CAT = argv[0], argv[1]


def opt(name, default=None):
    return argv[argv.index('--' + name) + 1] if '--' + name in argv else default


SPEC = json.load(open(opt('spec', os.path.join(HERE, 'reference', 'muscle_attachments.json'))))
ALIAS = SPEC['aliases']


def pats(lst):
    out = []
    for p in lst:
        out.append(ALIAS[p[1:]] if p.startswith('@') else p)
    return [re.compile(p) for p in out]


REGION_PATS = {k: pats(v) for k, v in SPEC['regions'].items()}
hdr, M = bxm_py.read(PACK)
cat = json.load(open(CAT))
S = {s['id']: s for s in cat['structures']}
content = json.load(open(opt('content', os.path.join(HERE, '..', '..', 'Content', 'content.json'))))
REG = Regions(content)


def base_id(sid):
    return sid[:-2] if sid[-2:] in ('_l', '_r') else sid


def side_of(sid):
    return sid[-1] if sid[-2:] in ('_l', '_r') else 'c'


bones = [k for k, s in S.items() if s['tissue'] == 'bone' and k in M]
BP = np.vstack([M[k]['positions'] for k in bones])
BL = np.concatenate([np.full(len(M[k]['positions']), i) for i, k in enumerate(bones)])
BTREE = cKDTree(BP)
bone_present = set(base_id(k) for k in bones)
soft = [k for k, s in S.items() if s['tissue'] in ('muscle', 'connective') and k in M]
rng = np.random.default_rng(0)
fails, warns = [], []
rep = {}


# Accepted deviations (reference/audit_allowances.json): each names a structure, a check and the worst
# value accepted, with the reason. Within it the finding is reported as accepted; beyond it, it fails.
ALLOW = {(a['id'], a['check']): a for a in json.load(open(os.path.join(HERE, 'reference', 'audit_allowances.json')))['allowances']}
accepted = []


def fail(k, check, msg, value=None):
    a = ALLOW.get((k, check))
    if a is not None and value is not None and (value >= a['limit'] if a.get('kind') == 'min' else value <= a['limit']):
        accepted.append({'id': k, 'check': check, 'msg': msg, 'reason': a['reason']})
        rep.setdefault(k, {}).setdefault('accepted', []).append(check + ': ' + msg)
        return
    fails.append({'id': k, 'check': check, 'msg': msg})
    rep.setdefault(k, {}).setdefault('fail', []).append(check + ': ' + msg)


def warn(k, check, msg):
    warns.append({'id': k, 'check': check, 'msg': msg})
    rep.setdefault(k, {}).setdefault('warn', []).append(check + ': ' + msg)


def in_sheet(P):
    """Points (catalog frame) on the oblique's sheet over the front of the abdomen (regions.SPLITS):
    the sculpted rectus shows through it, and on the surface it counts as the rectus."""
    P = np.atleast_2d(P)
    return next(iter(SPLITS.values()))[1](np.c_[P[:, 0], -P[:, 2], P[:, 1]])


def centroid(k):
    P, I = M[k]['positions'], M[k]['indices']
    a = np.linalg.norm(np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]]), axis=1)
    return (P[I].mean(1) * a[:, None]).sum(0) / max(a.sum(), 1e-12)


def contacts(P, d=0.010):
    """bone id -> number of the points within d of it"""
    dist, j = BTREE.query(P, distance_upper_bound=d)
    ok = np.isfinite(dist)
    out = {}
    for b, n in zip(*np.unique(BL[j[ok]], return_counts=True)):
        out[bones[b]] = int(n)
    return out


def matches(bone_key, plist):
    b = base_id(bone_key)
    return any(p.search(b) for p in plist)


soft_tree = {}


def tree_of(k):
    if k not in soft_tree:
        soft_tree[k] = cKDTree(M[k]['positions'])
    return soft_tree[k]


cent = {k: centroid(k) for k in soft}
by_base = {}
for k in soft:
    by_base.setdefault(S[k]['base'], []).append(k)
# the curated region of each training target: the region most of its bases have
target_region = {}
for t in content['targets']:
    regs = [SPEC['muscles'].get(b, {}).get('region') for b in t['bases']]
    regs = [r for r in regs if r]
    if regs:
        target_region[t['id']] = max(set(regs), key=regs.count)
COMPAT = {('trunk', 'shoulder_arm'), ('shoulder_arm', 'trunk'), ('hip_thigh', 'leg_foot'), ('leg_foot', 'hip_thigh'),
          ('forearm_hand', 'hand'), ('hand', 'forearm_hand'), ('leg_foot', 'foot'), ('foot', 'leg_foot'),
          ('trunk', 'axial_neck'), ('axial_neck', 'trunk'), ('pelvis', 'hip_thigh'), ('hip_thigh', 'pelvis'),
          ('pelvis', 'trunk'), ('trunk', 'pelvis'), ('head', 'axial_neck'), ('axial_neck', 'head'),
          ('shoulder_arm', 'forearm_hand'), ('forearm_hand', 'shoulder_arm'), ('trunk', 'hip_thigh'), ('hip_thigh', 'trunk')}


def same_region(a, b):
    return a == b or (a, b) in COMPAT

# ---------------------------------------------------------------- per structure
for k in soft:
    s = S[k]
    P = M[k]['positions']
    c = cent[k]
    r = rep.setdefault(k, {})
    r['name'] = s['name']
    sd = side_of(k)
    # side
    if s['side'] != sd:
        fail(k, 'side', 'catalog side %s, id says %s' % (s['side'], sd))
    if sd in 'lr' and abs(c[0]) > 0.01 and np.sign(c[0]) != (1 if sd == 'l' else -1):
        fail(k, 'side', 'centroid x %.3f is on the other side' % c[0])
    if sd == 'c' and not (P[:, 0].min() < 0.005 and P[:, 0].max() > -0.005) and abs(c[0]) > 0.02:
        fail(k, 'side', 'central structure lies to one side (x %.3f)' % c[0])
    # curated anatomy
    spec = SPEC['muscles'].get(s['base']) or SPEC['muscles'].get(s['base'].strip('()'))
    if spec is None:
        fail(k, 'spec', 'no curated anatomy for "%s"' % s['base'])
        continue
    con = contacts(P)
    r['touches'] = sorted(((base_id(b), n) for b, n in con.items()), key=lambda x: -x[1])[:6]
    via_hit = False
    for v in spec.get('via', []):
        for vk in ([v + '_' + sd, v] if sd in 'lr' else [v]):
            if vk in M and vk != k:
                d, _ = tree_of(vk).query(P, distance_upper_bound=0.010)
                if np.isfinite(d).sum() >= 3:
                    via_hit = True
    for end in ('o', 'i'):
        alts = spec.get(end, [])
        if not alts:
            continue
        pl = pats(alts)
        modelled = any(any(p.search(b) for p in pl) for b in bone_present)
        if not modelled:
            continue                         # e.g. the skull on the athlete
        hit = max([n for b, n in con.items() if matches(b, pl)] or [0])
        if hit < 3 and not via_hit:
            fail(k, 'attach', '%s: none of %s within 1 cm (touches %s)' % (
                'origin' if end == 'o' else 'insertion', alts, ', '.join('%s %d' % x for x in r['touches'][:3]) or 'no bone'))
    # region: its nearest bones
    region = spec.get('region')
    if region:
        dist, j = BTREE.query(P[rng.choice(len(P), min(300, len(P)), replace=False)])
        lab, cnt = np.unique(BL[j], return_counts=True)
        home = [bones[b] for b in lab[np.argsort(-cnt)][:3]]
        r['near'] = [base_id(b) for b in home]
        if not any(matches(b, REGION_PATS[region]) for b in home):
            fail(k, 'region', 'expected in %s, nearest bones %s' % (region, [base_id(b) for b in home]))
        g = s.get('group')
        greg = SPEC['group_regions'].get(g)
        if greg and not same_region(greg, region):
            fail(k, 'group', 'group "%s" (%s) but the structure is in %s' % (g, greg, region))
        ti = REG.region_of(s)
        if ti:
            tid = REG.target_id(ti)
            treg = target_region.get(tid)
            if treg and not same_region(treg, region):
                fail(k, 'target', 'training target "%s" (%s) but the structure is in %s' % (tid, treg, region))
# ---------------------------------------------------------------- mirror pairs
for k in soft:
    if not k.endswith('_l'):
        continue
    kr = k[:-2] + '_r'
    if kr not in M:
        fail(k, 'mirror', 'no right-side counterpart')
        continue
    cl, cr = cent[k], cent[kr] * [-1, 1, 1]
    d = float(np.linalg.norm(cl - cr))
    Pl = M[k]['positions'][rng.choice(len(M[k]['positions']), min(400, len(M[k]['positions'])), replace=False)] * [-1, 1, 1]
    dd, _ = tree_of(kr).query(Pl)
    md = float(np.median(dd))
    rep[k]['mirror'] = {'centroid_mm': round(1000 * d, 1), 'shape_median_mm': round(1000 * md, 1)}
    if d > 0.015 or md > 0.008:
        fail(k, 'mirror', 'left and right differ: centroids %.0f mm, shapes %.1f mm' % (1000 * d, 1000 * md))

# ---------------------------------------------------------------- against the source atlas
REF = opt('reference')
skin_ids = [k for k, s in S.items() if s['tissue'] == 'skin' and k in M and k.startswith('skin_')]
if REF:
    rhdr, RM = bxm_py.read(REF)
    RS = {s['id']: s for s in json.load(open(opt('reference-catalog')))['structures']}
    if '--lift' in argv:
        import neck_fit
        for k in list(RM):
            P = RM[k]['positions']
            bl = neck_fit.lift(np.c_[P[:, 0], -P[:, 2], P[:, 1]])
            RM[k]['positions'] = np.c_[bl[:, 0], bl[:, 2], -bl[:, 1]]
    import repose
    if repose.pose_like(cat, RM, RS):
        print('reference posed like the pack:', cat['pose'])
    rbones = [k for k, s in RS.items() if s['tissue'] == 'bone' and k in RM and k in M]
    RBP = np.vstack([RM[k]['positions'] for k in rbones])
    RBL = np.concatenate([np.full(len(RM[k]['positions']), i) for i, k in enumerate(rbones)])
    RTREE = cKDTree(RBP)
    for k in soft:
        if k not in RM:
            continue
        dist, j = RTREE.query(RM[k]['positions'], distance_upper_bound=0.010)
        ok = np.isfinite(dist)
        rc = {rbones[b]: int(n) for b, n in zip(*np.unique(RBL[j[ok]], return_counts=True))}
        con = contacts(M[k]['positions'])
        lost = [base_id(b) for b, n in rc.items() if n >= 15 and con.get(b, 0) == 0]
        if lost:
            fail(k, 'source', 'no longer touches %s (the source atlas does)' % ', '.join(lost))
    # territory: the same rays from this pack's skin into both
    if skin_ids:
        def soft_bvh(MM, keys):
            P_, T_, own, tend, off = [], [], [], [], 0
            for k in keys:
                P_.append(MM[k]['positions'])
                T_.append(MM[k]['indices'] + off)
                own += [k] * len(MM[k]['indices'])
                t = np.zeros(len(MM[k]['indices']), bool)
                for sm in MM[k]['submeshes']:
                    if sm['material'] == 'tendon':
                        t[sm['start'] // 3:(sm['start'] + sm['count']) // 3] = True
                tend.append(t)
                off += len(MM[k]['positions'])
            return BVHTree.FromPolygons(np.vstack(P_).tolist(), np.vstack(T_).tolist()), np.array(own), np.concatenate(tend)
        rsoft = [k for k, s in RS.items() if s['tissue'] in ('muscle', 'connective') and k in RM]
        # obliques (split structures) -> the structure of their split target on the same side
        sheet_owner = {}
        for k in rsoft:
            if RS[k]['base'] in SPLITS:
                tgt_bases = {b.strip('()') for t in content['targets'] if t['id'] == SPLITS[RS[k]['base']][0] for b in t['bases']} if content else set()
                for k2, s2 in S.items():
                    if s2['base'] in tgt_bases and s2['side'] == RS[k]['side'] and s2['tissue'] == 'muscle':
                        sheet_owner[k] = k2
                        break
        bvh, own, _ = soft_bvh(M, soft)
        rbvh, rown, rtend = soft_bvh(RM, rsoft)
        SP = np.vstack([M[k]['positions'] for k in skin_ids])
        SN = np.vstack([M[k]['normals'] for k in skin_ids])
        pairs = []
        for i in rng.choice(len(SP), min(60000, len(SP)), replace=False):
            o, d = (SP[i] + SN[i] * 0.001).tolist(), (-SN[i]).tolist()
            ha, hr = bvh.ray_cast(o, d, 0.08), rbvh.ray_cast(o, d, 0.08)
            # a source hit on a tendon or an aponeurosis (the oblique's sheet over the rectus) is no
            # muscle's territory: a tap there may select the muscle under it
            if ha[0] is not None and hr[0] is not None and not rtend[hr[2]]:
                src = rown[hr[2]]
                if src in sheet_owner and in_sheet(np.array(hr[0]))[0]:
                    # the sheet over the rectus (its sheath): the six-pack there is the rectus's
                    # (through the external and internal obliques' laminae, within 2.5 cm)
                    at, h2 = np.array(hr[0]), None
                    for _ in range(6):
                        h2 = rbvh.ray_cast((at + np.array(d) * 1e-4).tolist(), d, 0.025 - float(np.linalg.norm(at - np.array(hr[0]))))
                        if h2[0] is None or rown[h2[2]] not in sheet_owner:
                            break
                        at = np.array(h2[0])
                    if h2 is not None and h2[0] is not None and rown[h2[2]] == sheet_owner[src]:
                        src = sheet_owner[src]
                pairs.append((src, own[ha[2]]))
        tot = {}
        kept = {}
        thief = {}
        for a, b in pairs:
            tot[a] = tot.get(a, 0) + 1
            if a == b:
                kept[a] = kept.get(a, 0) + 1
            else:
                thief.setdefault(a, {}).setdefault(b, 0)
                thief[a][b] += 1
        for k, n in tot.items():
            if k not in rep:
                continue
            f = kept.get(k, 0) / n
            rep[k]['territory'] = {'rays': n, 'kept': round(f, 3)}
            if n >= 30 and f < 0.80:
                top = sorted(thief.get(k, {}).items(), key=lambda x: -x[1])[:2]
                msg = 'a tap over it selects it %.0f%% of the time (source atlas); taken by %s' % (
                    100 * f, ', '.join('%s %.0f%%' % (w, 100 * c / n) for w, c in top))
                if f < 0.70:
                    fail(k, 'territory', msg, f)
                else:
                    warn(k, 'territory', msg)
    # overlap: no deeper inside a neighbour than in the source
    def inside_share(MM, a, b, cache, n_pts=48):
        sheet = S[a]['base'] in SPLITS or S[b]['base'] in SPLITS
        if b not in cache:
            cache[b] = BVHTree.FromPolygons(MM[b]['positions'].tolist(), MM[b]['indices'].tolist())
        t = cache[b]
        Pa = MM[a]['positions']
        belly = np.ones(len(Pa), bool)
        for sm in MM[a]['submeshes']:
            if sm['material'] == 'tendon':
                ti = MM[a]['indices'][sm['start'] // 3:(sm['start'] + sm['count']) // 3]
                belly[np.unique(ti)] = False
        Pa = Pa[belly] if belly.sum() >= 12 else Pa
        if sheet:
            # the oblique's sheet wraps the rectus (its sheath) and carries the pectoral's abdominal slip
            off_sheet = ~in_sheet(Pa)
            if off_sheet.sum() < 12:
                return 0.0
            Pa = Pa[off_sheet]
        sel = Pa[np.random.default_rng(1).choice(len(Pa), min(n_pts, len(Pa)), replace=False)]
        ins = 0
        for p in sel:
            n_ = 0
            o = np.array(p, float)
            for _ in range(24):
                h = t.ray_cast(o.tolist(), (0.577, 0.577, 0.577), 2.0)
                if h[0] is None:
                    break
                n_ += 1
                o = np.array(h[0]) + 1e-5
            ins += n_ % 2
        return ins / len(sel)
    ca, cr_ = {}, {}
    box = {k: (M[k]['positions'].min(0), M[k]['positions'].max(0)) for k in soft if S[k]['tissue'] == 'muscle'}
    mk = list(box)
    for a in mk:
        if a not in RM:
            continue
        for b in mk:
            if a == b or b not in RM or side_of(a) != side_of(b) and side_of(a) != 'c' and side_of(b) != 'c':
                continue
            (amin, amax), (bmin, bmax) = box[a], box[b]
            if np.any(amax < bmin) or np.any(bmax < amin):
                continue
            # cheap pre-test: any vertex of a near b at all
            dd, _ = tree_of(b).query(M[a]['positions'][::7], distance_upper_bound=0.004)
            if not np.isfinite(dd).any():
                continue
            sa = inside_share(M, a, b, ca)
            if sa < 0.12:
                continue
            sr = inside_share(RM, a, b, cr_)
            same = S[a]['base'].split(' of ')[-1] == S[b]['base'].split(' of ')[-1]
            if sa > sr + (0.25 if same else 0.15):
                # 48 points screen; a finding is confirmed on 400 (the screen's noise is about 5%)
                sa, sr = inside_share(M, a, b, ca, 400), inside_share(RM, a, b, cr_, 400)
            if sa > sr + (0.25 if same else 0.15):
                fail(a, 'overlap', '%.0f%% of it lies inside %s (source atlas %.0f%%)' % (100 * sa, b, 100 * sr), sa - sr)
# ---------------------------------------------------------------- skin patches
for k in skin_ids:
    p = S[k]
    tgt = p.get('target')
    if not tgt or k == 'skin_body':
        continue
    P, I = M[k]['positions'], M[k]['indices']
    # connected pieces of the patch (by shared vertices, welded at 1 mm)
    q = np.round(P / 0.001).astype(np.int64)
    _, inv = np.unique(q, axis=0, return_inverse=True)
    inv = inv.ravel()
    par = np.arange(inv.max() + 1)

    def find(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    for t in I:
        a, b, c = find(inv[t[0]]), find(inv[t[1]]), find(inv[t[2]])
        par[b] = a
        par[c] = a
    roots = np.array([find(inv[i]) for i in range(len(P))])
    ids, cnt = np.unique(roots, return_counts=True)
    # every piece of the patch lies over its own target's muscles (a patch may be split by a neighbour's,
    # but no piece may sit in another body part, like a forearm patch with a piece on the foot)
    sd = side_of(k)
    mine = [m for m in soft if REG.region_of(S[m]) and REG.target_id(REG.region_of(S[m])) == tgt and side_of(m) in (sd, 'c')]
    if mine:
        mtree = cKDTree(np.vstack([M[m]['positions'] for m in mine]))
        for g, n in zip(ids, cnt):
            if n < 30:
                continue
            Q = P[roots == g]
            d, _ = mtree.query(Q[::2])
            far = float((d > 0.06).mean())
            if far > 0.5:
                c_ = Q.mean(0)
                fail(k, 'patch', 'a piece of %d vertices at (%.2f, %.2f, %.2f) lies away from every muscle of its target %s' % (
                    n, c_[0], c_[1], c_[2], tgt))

# ---------------------------------------------------------------- report
n_struct = len(soft)
checked = {'structures': n_struct, 'muscles': sum(1 for k in soft if S[k]['tissue'] == 'muscle'), 'patches': len(skin_ids)}
by_check = {}
for f in fails:
    by_check.setdefault(f['check'], []).append(f)
print('audited %(structures)d structures (%(muscles)d muscles) and %(patches)d skin patches' % checked)
for ch in ('spec', 'side', 'mirror', 'attach', 'region', 'group', 'target', 'source', 'territory', 'overlap', 'patch'):
    lst = by_check.get(ch, [])
    print('  %-10s %4d failing' % (ch, len(lst)))
print('  %d warnings, %d accepted deviations (reference/audit_allowances.json)' % (len(warns), len(accepted)))
if not ('--quiet' in argv):
    for f in warns:
        print('warn %-9s %-52s %s' % (f['check'], f['id'], f['msg']))
    for f in accepted:
        print('accepted %-9s %-48s %s' % (f['check'], f['id'], f['msg']))
    for f in fails:
        print('FAIL %-9s %-52s %s' % (f['check'], f['id'], f['msg']))
if opt('out'):
    json.dump({'checked': checked, 'failures': fails, 'warnings': warns, 'accepted': accepted, 'structures': rep}, open(opt('out'), 'w'), indent=1)
sys.exit(1 if fails else 0)
