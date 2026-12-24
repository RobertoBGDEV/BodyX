"""
The skeleton inside each sculpted body, and how much every point of the skin follows each bone.

Joints: read off the three bodies (LAND: metres, left side; the right side is its mirror) from cross-sections of the
limbs and close-ups of the hands and feet, checked against the atlas skeleton's joint heights. The spine's joints
sit a fixed depth in front of the back's skin.

Weights: every point first belongs to one bone (planes across the joints, muscle labels at the armpit, the nearest
finger or toe). The borders are then spread along the skin by heat flow, a hand's breadth at the hip and a few
millimetres at a finger, so arm and chest never mix across the gap between them. At the big joints a helper bone
that turns half as far as the joint takes the middle of the border: without it a bent knee or a raised arm would
shrink like a kinked hose. The forearm hands its twist on in thirds. The sculptures' arms touch the ribs below the
armpit, so the skin there is one sheet: a helper (pit) slides its lower edge up into the armpit as the arm lifts, or the
arm would grow a wing.

  python rig.py [clay fit woman]     writes <cache>/rig_<body>.npz (joints, weights) for motion.py and preview.py
"""
import os
import sys
import time
import numpy as np
from scipy.sparse import coo_matrix, diags
from scipy.sparse.csgraph import dijkstra
from scipy.sparse.linalg import splu

from body import Body, BODIES

CACHE = os.environ.get('BODYX_MOTION_CACHE') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '.cache')
FINGERS = ('thumb', 'index', 'middle', 'ring', 'little')
V = lambda *a: np.array(a, float)

LAND = {
    'clay': dict(
        hip=(.098, .880, .012), knee=(.173, .478, .002), ankle=(.214, .080, -.032),
        shoulder=(.210, 1.375, -.035), elbow=(.300, 1.098, -.024), wrist=(.334, .895, .056),
        collar=(.022, 1.400, .030),
        # z and y of the knuckle, the middle joint and the tip, seen from the palm side; the depth is measured
        index=((.113, .812), (.118, .765), (.116, .729)), middle=((.088, .815), (.092, .765), (.091, .722)),
        ring=((.062, .812), (.067, .765), (.066, .729)), little=((.036, .805), (.037, .770), (.039, .732)),
        thumb=((.312, .872, .085), (.284, .842, .116), (.273, .808, .131), (.268, .780, .138)),
        toes=(((.222, .100), (.2385, .1855)), ((.250, .108), (.2685, .1755)), ((.262, .100), (.289, .163)),
              ((.2745, .090), (.305, .1455)), ((.2895, .073), (.315, .120)))),
    'fit': dict(
        hip=(.086, .878, .008), knee=(.133, .476, -.008), ankle=(.176, .080, -.066),
        shoulder=(.176, 1.355, -.036), elbow=(.239, 1.092, -.036), wrist=(.266, .862, .036),
        collar=(.020, 1.385, .015),
        index=((.088, .788), (.087, .735), (.082, .690)), middle=((.066, .790), (.070, .735), (.0686, .688)),
        ring=((.042, .790), (.045, .735), (.042, .689)), little=((.016, .785), (.016, .735), (.0186, .702)),
        thumb=((.252, .842, .064), (.231, .802, .092), (.220, .760, .098), (.217, .732, .101)),
        toes=(((.193, .090), (.204, .1415)), ((.215, .0875), (.233, .1215)), ((.229, .080), (.252, .110)),
              ((.2415, .070), (.2615, .0915)), ((.2515, .045), (.2675, .0675)))),
    'woman': dict(
        hip=(.088, .880, -.002), knee=(.139, .474, -.030), ankle=(.185, .080, -.054),
        shoulder=(.157, 1.352, -.040), elbow=(.206, 1.092, -.050), wrist=(.251, .856, .023),
        collar=(.018, 1.380, .008),
        index=((.068, .800), (.071, .748), (.072, .711)), middle=((.045, .803), (.047, .745), (.058, .711)),
        ring=((.022, .800), (.026, .745), (.036, .714)), little=((.000, .793), (.003, .748), (.016, .727)),
        thumb=((.246, .838, .053), (.233, .802, .081), (.226, .775, .088), (.225, .754, .094)),
        toes=(((.181, .0925), (.1945, .140)), ((.206, .0875), (.2195, .131)), ((.2195, .0825), (.2345, .120)),
              ((.231, .0725), (.2475, .105)), ((.2435, .0575), (.2575, .0875)))),
}
SPINE = (('pelvis', .930, None), ('spine1', 1.020, .062), ('spine2', 1.135, .068), ('chest', 1.265, .080),
         ('neck', 1.448, .052), ('head', 1.548, .058))
# how far (metres) a border spreads into each bone's skin
SPREAD = dict(pelvis=.036, spine1=.036, spine2=.036, chest=.034, neck=.022, head=.016, scap=.034, arm=.026, fore=.017,
              hand=.009, thigh=.034, shin=.021, foot=.013, finger=.0032, toe=.0045)
HALF = ('arm', 'fore', 'thigh', 'shin', 'foot')            # bones whose joint has a helper turning half as far


def side_names(s):
    f = ['%s%d' % (n, k) for n in FINGERS for k in (1, 2, 3)]
    t = ['toe%d' % k for k in range(1, 6)]
    return [n + s for n in ['scap', 'arm', 'fore', 'hand'] + f + ['thigh', 'shin', 'foot'] + t]


BASE = [n for n, _, _ in SPINE] + side_names('_l') + side_names('_r')
# the bones the app gets: the base ones, the half-turn helpers, and the forearm's two twist steps
BONES = BASE + [n + 'H' + s for s in ('_l', '_r') for n in HALF] + \
    [n + s for s in ('_l', '_r') for n in ('twist1', 'twist2', 'pit')]
PIT_REACH, PIT_TOP = .060, .078                             # the pit's skin round the edge, and the armpit under the joint
INDEX = {n: i for i, n in enumerate(BONES)}
PARENT = {'pelvis': None, 'spine1': 'pelvis', 'spine2': 'spine1', 'chest': 'spine2', 'neck': 'chest', 'head': 'neck'}
for _s in ('_l', '_r'):
    PARENT.update({'scap' + _s: 'chest', 'arm' + _s: 'scap' + _s, 'fore' + _s: 'arm' + _s, 'hand' + _s: 'fore' + _s,
                   'thigh' + _s: 'pelvis', 'shin' + _s: 'thigh' + _s, 'foot' + _s: 'shin' + _s})
    for _f in FINGERS:
        for _k in (1, 2, 3):
            PARENT['%s%d%s' % (_f, _k, _s)] = 'hand' + _s if _k == 1 else '%s%d%s' % (_f, _k - 1, _s)
    for _k in range(1, 6):
        PARENT['toe%d%s' % (_k, _s)] = 'foot' + _s


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def mirror(p):
    return p * V(-1, 1, 1)


def joints(B):
    """every joint's place on the standing body, plus each finger's and toe's tip ('<name>_tip')"""
    L, J = LAND[B.key], {}
    P = B.WP
    mid = P[np.abs(P[:, 0]) < .008]
    for n, y, depth in SPINE:
        q = mid[np.abs(mid[:, 1] - y) < .008]
        J[n] = V(0, y, L['hip'][2] if depth is None else q[:, 2].min() + depth)
    left = {}
    for n, k in (('arm', 'shoulder'), ('fore', 'elbow'), ('hand', 'wrist'), ('scap', 'collar'), ('thigh', 'hip'),
                 ('shin', 'knee'), ('foot', 'ankle')):
        left[n] = V(*L[k])
    hand = P[B.arm & (P[:, 0] > 0) & (P[:, 1] < L['wrist'][1])]
    for f in FINGERS[1:]:
        (z0, y0), (z1, y1), (z2, y2) = L[f]
        def at(y, z):
            q = hand[(np.abs(hand[:, 1] - y) < .004) & (np.abs(hand[:, 2] - z) < .009)]
            return V((q[:, 0].min() + q[:, 0].max()) / 2, y, z)
        a, b = at(y0, z0), at(y1, z1)
        tip = at(y2 + .005, z2)
        tip[1] = y2
        # the end joint lies a little under half way from the middle joint to the tip, on the finger's own curve
        ym = y1 + (y2 - y1) * .42
        c = at(ym, z1 + (z2 - z1) * .42)
        left[f + '1'], left[f + '2'], left[f + '3'], left[f + '_tip'] = a, b, c, tip
    for k, p in enumerate(L['thumb']):
        left['thumb%d' % (k + 1) if k < 3 else 'thumb_tip'] = V(*p)
    for k, ((x0, z0), (x1, z1)) in enumerate(L['toes']):
        left['toe%d' % (k + 1)] = V(x0, -.012, z0)
        left['toe%d_tip' % (k + 1)] = V(x1, -.016, z1)
    for n, p in left.items():
        J[n + '_l'], J[n + '_r'] = p, mirror(p)
    return J


def seg_dist(P, a, b):
    t = np.clip((P - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
    return np.linalg.norm(P - (a + t[:, None] * (b - a)), axis=1)


def first_owner(B, J):
    """one bone per point (index into BASE)"""
    P, own = B.WP, np.zeros(B.n, int)
    ix = {n: i for i, n in enumerate(BASE)}
    x = np.abs(P[:, 0])
    y, z = P[:, 1], P[:, 2]
    # trunk, from the pelvis up; the neck's lower edge runs from the seventh neck bone down to the breastbone, the
    # head's from the skull's base down to the chin
    for n, lo in (('spine1', J['spine1'][1] - .01), ('spine2', J['spine2'][1]), ('chest', J['chest'][1] - .02)):
        own[y > lo] = ix[n]
    nz, hz = J['neck'][2], J['head'][2]
    top = B.WP[(x < .01) & (y > 1.35) & (y < 1.42) & (z > 0)]
    own[(y > J['neck'][1] + .012 - (z - nz) * .55) & (x < .115)] = ix['neck']
    own[(B.wgroup == 'head') | (y > J['head'][1] + .005 - (z - hz) * .55)] = ix['head']
    for s, sg in (('_l', 1), ('_r', -1)):
        on = P[:, 0] * sg > 0
        Q = P * V(sg, 1, 1)
        j = {k[:-2]: v * V(sg, 1, 1) for k, v in J.items() if k.endswith(s)}
        arm = B.arm & on
        # shoulder blade: the upper outer back, the collarbone and the outer top of the chest
        sh = j['arm']
        r = np.sqrt(((Q[:, 0] - sh[0] * .72) / .085) ** 2 + ((Q[:, 1] - (sh[1] - .035)) / .115) ** 2)
        front = Q[:, 2] > sh[2] + .03
        blade = on & ~arm & (r < np.where(front, .72, 1.0)) & (own == ix['chest'])
        own[blade] = ix['scap' + s]
        own[on & ~arm & (y > 1.36) & (x > .085) & (own != ix['neck']) & (own != ix['head'])] = ix['scap' + s]
        d = (Q[:, 0] - sh[0]) - .62 * (Q[:, 1] - sh[1])
        own[arm] = np.where(d[arm] > -.012, ix['arm' + s], ix['scap' + s])
        up, fo, ha = unit(j['fore'] - j['arm']), unit(j['hand'] - j['fore']), unit(j['middle1'] - j['hand'])
        own[arm & ((Q - j['fore']) @ unit(up + fo) > 0) & (y < 1.2)] = ix['fore' + s]
        h = arm & ((Q - j['hand']) @ unit(fo + ha) > 0) & (y < 1.0)
        # hand: the nearest of the palm's rays, the fingers' and the thumb's bones
        parts, dist = [], []
        for f in FINGERS:
            chain = [j[f + '1'], j[f + '2'], j[f + '3'], j[f + '_tip']]
            rad = .014 if f == 'thumb' else .010
            for k in range(3):
                parts.append(ix['%s%d%s' % (f, k + 1, s)]); dist.append(seg_dist(Q[h], chain[k], chain[k + 1]) - rad)
            parts.append(ix['hand' + s])
            a = j['hand'] + (j['hand'] - j['middle1']) * .1
            dist.append(seg_dist(Q[h], a, chain[0]) - (.010 if f == 'thumb' else .014))
        own[h] = np.array(parts)[np.argmin(np.array(dist), 0)]
        # leg: under the fold of the groin, which climbs outward from the crotch
        leg = on & ~arm
        hp = j['thigh']
        t = leg & (y < hp[1] + (Q[:, 0] - hp[0]) * .55 + (Q[:, 2] - hp[2]) * .10) & (y < hp[1] + .055)
        t &= ~((Q[:, 0] < .012) & (y > .80))
        own[t] = ix['thigh' + s]
        th, sn = unit(j['shin'] - hp), unit(j['foot'] - j['shin'])
        own[leg & ((Q - j['shin']) @ unit(th + sn) > 0) & (y < .6)] = ix['shin' + s]
        f = leg & ((Q - j['foot']) @ unit(sn + V(0, 0, .30)) > 0) & (y < .16)
        parts, dist = [ix['foot' + s]], [seg_dist(Q[f], j['foot'], V(j['foot'][0], -.01, j['foot'][2] - .04)) - .03]
        for k in range(1, 6):
            a, b = j['toe%d' % k], j['toe%d_tip' % k]
            parts += [ix['foot' + s], ix['toe%d%s' % (k, s)]]
            dist += [seg_dist(Q[f], j['foot'], a) - .01, seg_dist(Q[f], a, b) - .01]
        own[f] = np.array(parts)[np.argmin(np.array(dist), 0)]
    return own


def armpit(B, J):
    """per side: how deep under the armpit an arm-to-chest edge of the mesh lies (0 .. 1), for points that touch one
    (0 elsewhere), and how far the lowest of them is from the armpit"""
    a = B.arm[B.E[:, 0]] != B.arm[B.E[:, 1]]
    deep, drop = np.zeros(B.n), {}
    for s, sg in (('_l', 1), ('_r', -1)):
        e = B.E[a & (B.WP[B.E[:, 0], 0] * sg > 0)]
        top = J['arm' + s][1] - PIT_TOP * (1 if B.key == 'clay' else .92)
        y = B.WP[np.unique(e), 1]
        drop[s] = top - np.percentile(y[y < top], 2)
        k = np.unique(e)
        deep[k] = np.clip((top - B.WP[k, 1]) / drop[s], 0, 1)
    return deep, drop


def spread(B, own, deep):
    """heat flow along the skin from the one-bone-per-point start, in three short steps; little of it crosses where the
    arm only touches the chest"""
    size = np.array([SPREAD[k] for k in map(kind, BASE)]) * {'clay': 1.0, 'fit': .93, 'woman': .88}[B.key]
    T, P = B.WI, B.WP
    w = np.zeros(len(T) * 3)
    ii, jj = [], []
    for k in range(3):
        a, b, c = T[:, k], T[:, (k + 1) % 3], T[:, (k + 2) % 3]
        u, v = P[a] - P[c], P[b] - P[c]
        cot = (u * v).sum(1) / np.maximum(np.linalg.norm(np.cross(u, v), axis=1), 1e-12)
        w[k * len(T):(k + 1) * len(T)] = np.clip(cot, .02, 6) / 2
        ii.append(a); jj.append(b)
    ii, jj = np.concatenate(ii), np.concatenate(jj)
    s = size[own]
    kap = (s[ii] ** 2 + s[jj] ** 2) / 2 / (2 * 3)           # three steps, spread s in all
    w = w * kap
    cross = B.arm[ii] != B.arm[jj]
    w[cross] *= 1 - .98 * np.clip(2 * np.minimum(deep[ii], deep[jj])[cross], 0, 1)
    A = coo_matrix((np.r_[w, w], (np.r_[ii, jj], np.r_[jj, ii])), shape=(B.n, B.n)).tocsr()
    lap = diags(np.asarray(A.sum(1)).ravel()) - A
    m = np.maximum(B.area, B.area.mean() * .02)
    lu = splu((diags(m) + lap).tocsc(), permc_spec='MMD_AT_PLUS_A', options=dict(SymmetricMode=True), diag_pivot_thresh=.0)
    W = np.zeros((B.n, len(BASE)))
    W[np.arange(B.n), own] = 1
    for _ in range(3):
        W = lu.solve(m[:, None] * W)
    W = np.clip(W, 0, 1)
    return W / W.sum(1, keepdims=True)


def kind(n):
    k = n.split('_')[0]
    return 'finger' if k[:-1] in FINGERS else 'toe' if k.startswith('toe') else k


def helpers(B, J, W, deep):
    """the base weights shared out over the half-turn helpers, the forearm's twist steps and the armpits"""
    out = np.zeros((B.n, len(BONES)))
    out[:, :len(BASE)] = W
    for s in ('_l', '_r'):
        for n in HALF:
            c = INDEX[n + s]
            kids = [i for i, b in enumerate(BASE) if b.endswith(s) and below(b, n + s)]
            others = [i for i in range(len(BASE)) if i not in kids]
            wa = out[:, others].sum(1)
            wb = out[:, c]                                   # only the bone itself gives, not the hand or toes
            h = np.minimum(wa, wb)
            out[:, INDEX[n + 'H' + s]] += 2 * h
            out[:, others] *= (1 - h / np.maximum(wa, 1e-9))[:, None]
            out[:, c] -= h
        a, b = J['fore' + s], J['hand' + s]
        t = np.clip((B.WP - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
        t = np.clip((t - .08) / .84, 0, 1) * 2
        f = out[:, INDEX['fore' + s]].copy()
        out[:, INDEX['fore' + s]] = f * np.clip(1 - t, 0, 1)
        out[:, INDEX['twist1' + s]] = f * np.clip(1 - np.abs(t - 1), 0, 1)
        out[:, INDEX['twist2' + s]] = f * np.clip(t - 1, 0, 1)
    ln = np.linalg.norm(B.WP[B.E[:, 0]] - B.WP[B.E[:, 1]], axis=1)
    G = coo_matrix((ln, (B.E[:, 0], B.E[:, 1])), shape=(B.n, B.n)).tocsr()
    src = np.nonzero(deep > 0)[0]
    reach = PIT_REACH * {'clay': 1.0, 'fit': .93, 'woman': .88}[B.key]
    dist, _, near = dijkstra(G, directed=False, indices=src, min_only=True, limit=reach, return_predecessors=True)
    ok = np.isfinite(dist)
    t = np.clip(1 - dist[ok] / reach, 0, 1)
    k = np.zeros(B.n)
    k[ok] = t * t * (3 - 2 * t) * deep[near[ok]]
    for _ in range(25):                                      # neighbours whose nearest edge point differs agree
        k = np.where(ok, .5 * k + .5 * (B.adj @ k) / B.deg, 0)
    out *= (1 - k)[:, None]
    for s, sg in (('_l', 1), ('_r', -1)):
        out[:, INDEX['pit' + s]] = np.where(B.WP[:, 0] * sg > 0, k, 0)
    return out


def below(b, top):
    while b:
        if b == top:
            return True
        b = PARENT[b]
    return False


def four(W):
    """the four strongest bones of each point: indices and weights in 255ths that add up to 255"""
    ix = np.argpartition(-W, 4, axis=1)[:, :4]
    w = np.take_along_axis(W, ix, 1)
    o = np.argsort(-w, 1)
    ix, w = np.take_along_axis(ix, o, 1), np.take_along_axis(w, o, 1)
    w = w / w.sum(1, keepdims=True) * 255
    q = np.floor(w)
    rest = (255 - q.sum(1)).astype(int)
    order = np.argsort(-(w - q), 1)
    for k in range(4):
        r = rest > k
        q[r, order[r, k]] += 1
    return ix.astype(np.uint8), q.astype(np.uint8)


def build(key):
    t0 = time.time()
    B = Body(key)
    J = joints(B)
    own = first_owner(B, J)
    deep, drop = armpit(B, J)
    W = helpers(B, J, spread(B, own, deep), deep)
    ix, w = four(W)
    lost = 1 - np.take_along_axis(W, ix.astype(int), 1).sum(1)
    os.makedirs(CACHE, exist_ok=True)
    np.savez(os.path.join(CACHE, 'rig_%s.npz' % key), own=own[B.weld], ix=ix[B.weld], w=w[B.weld],
             P=B.P, N=B.N, I=B.I, label=B.label, names=np.array(B.names), groups=np.array(B.groups),
             jn=np.array(list(J)), jp=np.array([J[k] for k in J]),
             drop=np.array([drop['_l'], drop['_r']]))
    print('%-6s %d points, %d bones; weight outside the best four: mean %.4f, 99th percentile %.3f (%.0f s)' % (
        key, len(B.P), len(BONES), lost.mean(), np.percentile(lost, 99), time.time() - t0), flush=True)


if __name__ == '__main__':
    from multiprocessing import Pool
    keys = [a for a in sys.argv[1:] if a in BODIES] or list(BODIES)
    with Pool(min(3, len(keys))) as p:
        p.map(build, keys)
