"""
A natural standing pose for the clay athlete, applied to the finished surface (or any pack) after it is
built. The atlas stands in the anatomical position: arms straight, palms forward, fingers spread flat,
which reads as stiff and unnatural on a figure. This turns it into a relaxed standing pose:

  fingers    each finger curls at its knuckle, middle and end joints (a cascade: the little finger
             curls most, the index least; the end joint takes about 2/3 of the middle joint) and
             closes toward the middle finger; the thumb rests a little flexed beside the index
  pronation  the forearm turns about the radius-ulna axis so the palms face the thighs
  elbow      a soft bend
  shoulder   a small adduction (or abduction, negative) about the front-back axis
  feet       a slight toe-out about the vertical axis through the ankle

Every joint comes from the pack's own bones (humerus, radius, ulna, metacarpals, phalanges, tibia,
talus). Each joint turns a point by its own share of the angle (shares blend over a few millimetres
around the joint), so the surface stays continuous and nothing collapses. The arm chain follows
repose.py from the photoreal branch (same joints, axes and soft-tissue shares); fingers and feet are new.

Values: relaxed-hand joint angles from the clinical "resting hand" ranges (knuckle 45-75 deg, middle
5-20, end 0-10 for a hand at rest on a table; a hanging hand curls the middle joints more) and the
DIP ~ 2/3 PIP coupling used in hand animation; palms facing the thighs and soft elbows as in the
bodybuilding front relaxed stance.

  python pose.py -- <skin dir> <pack dir> <out dir> [--adduct 2] [--flex 14] [--pronate 82]
        [--curl 1.0] [--spread 0.6] [--toe-out 7]

Writes <out dir>/surface.bxm (posed) and copies surface_labels.{json,bin} (labels are per vertex and
do not change). As a module: Rig(bones).pose(P) -> posed points.
"""
import sys
import os
import json
import shutil
import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'anatomy-pipeline'))

ARM_BONES = ('humerus', 'radius', 'ulna', 'finger_of_hand', 'metacarp', 'capitate', 'hamate', 'lunate',
             'pisiform', 'scaphoid', 'trapezi', 'triquetrum')
HAND_BONES = ARM_BONES[3:]
TRUNK_BONES = ('rib', 'costal_cartilage', 'vertebra', 'sternum', 'xiphoid', 'manubrium', 'clavicle', 'scapula',
               'hip_bone', 'sacrum', 'coccyx', 'atlas', 'axis', 'femur', 'patella', 'tibia', 'fibula', 'skull',
               'mandible')
FOOT_BONES = ('talus', 'calcaneus', 'navicular', 'cuboid', 'cuneiform', 'metatarsal', 'finger_of_foot')
NUM = ('first', 'second', 'third', 'fourth', 'fifth')
NUMB = ('first', 'second', 'third', 'fourth', 'fifth')
# never part of an arm, however near a hand they lie (on a big build the outer thigh is nearer the hand's
# bones than its own femur): surface vertices labelled with these groups stay put
LEG_GROUPS = {'quads', 'hamstrings', 'adductors', 'glutes', 'calves', 'shins', 'feet', 'deep_hip', 'hip_flexors', 'pelvic_floor'}
DEFAULTS = dict(adduct=-3.0, flex=10.0, pronate=78.0, curl=0.35, spread=0.85, toe_out=7.0)
# relaxed cascade (degrees), index .. little finger: knuckle (MCP), middle (PIP); end joint (DIP) = 2/3 PIP
MCP = (20.0, 26.0, 31.0, 36.0)
PIP = (28.0, 34.0, 40.0, 46.0)
THUMB = dict(cmc=8.0, mcp=10.0, ip=14.0)


def unit(v):
    return v / max(np.linalg.norm(v), 1e-12)


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def rotate_points(P, origin, axis, ang):
    """Rodrigues for many points, each by its own angle."""
    a = unit(axis)
    v = P - origin
    c, s = np.cos(ang)[:, None], np.sin(ang)[:, None]
    return origin + v * c + np.cross(a, v) * s + a * (v @ a)[:, None] * (1 - c)


def long_axis(P):
    X = P - P.mean(0)
    w, V = np.linalg.eigh(X.T @ X)
    a = V[:, -1]
    return a if a[1] > 0 else -a


def end_centre(P, axis, top, frac=0.06):
    s = P @ axis
    lo, hi = s.min(), s.max()
    sel = s >= hi - frac * (hi - lo) if top else s <= lo + frac * (hi - lo)
    return P[sel].mean(0)


def joint_between(A, B, frac=0.08):
    """The joint between two consecutive bones: the middle of A's end toward B and B's end toward A."""
    a = unit(B.mean(0) - A.mean(0))
    return 0.5 * (end_centre(A, a, True, frac) + end_centre(B, a, False, frac))


class Rig:
    def __init__(self, bones, **kw):
        """bones: id -> positions (catalog frame: x the subject's left, y up, z forward)."""
        p = {**DEFAULTS, **kw}
        self.p = p
        trunk = [P[::2] for k, P in bones.items() if any(b in k for b in TRUNK_BONES)]
        self.trunk = cKDTree(np.vstack(trunk))
        self.side = {}
        for sd, sx in (('l', 1.0), ('r', -1.0)):
            B = {k[:-2]: P for k, P in bones.items() if k.endswith('_' + sd)}
            hum, rad, uln = B['humerus'], B['radius'], B['ulna']
            ah = long_axis(hum)
            sh, el = end_centre(hum, ah, True, 0.05), end_centre(hum, ah, False, 0.05)
            ar = long_axis(rad)
            rad_head = end_centre(rad, ar, True, 0.05)
            uln_head = end_centre(uln, long_axis(uln), False, 0.05)
            wrist = 0.5 * (end_centre(rad, ar, False, 0.05) + uln_head)
            up, fa = sh - el, wrist - el
            # the elbow hinges about a left-right axis across the humerus' condyles (not the normal of the
            # arm's own plane: in the anatomical position the carrying angle lays that plane sideways)
            e_ax = unit(np.cross(unit(up), np.array([0, 0, 1.0])))
            if (rotate_points(wrist[None], el, e_ax, np.array([0.2])) - wrist)[0, 2] < 0:
                e_ax = -e_ax                                    # positive bends the forearm forward
            s_ax = np.array([0, 0, 1.0])
            if (rotate_points(el[None], sh, s_ax, np.array([0.2])) - el)[0, 0] * sx > 0:
                s_ax = -s_ax                                    # positive brings the arm in
            p_ax = unit(uln_head - rad_head)
            thumb = B['first_metacarpal_bone'].mean(0)
            if (rotate_points(thumb[None], rad_head, p_ax, np.array([0.3])) - thumb)[0, 2] < 0:
                p_ax = -p_ax                                    # the thumb turns forward and in: pronation
            arm_pts = np.vstack([P[::2] for k, P in B.items() if any(b in k for b in ARM_BONES)])
            hand_pts, hand_lab = [], []
            # fingers: joints and axes
            mc = {k: B['%s_metacarpal_bone' % NUMB[k - 1]] for k in range(1, 6)}
            d_hand = unit(np.mean([mc[k].mean(0) for k in (2, 3, 4, 5)], 0) - wrist)
            n_palm = np.cross(d_hand, mc[2].mean(0) - mc[5].mean(0))
            n_palm = unit(n_palm - d_hand * (n_palm @ d_hand))
            if n_palm[2] < 0:
                n_palm = -n_palm                                # palms face forward in the atlas
            fingers = []
            for k in range(1, 6):
                segs = [mc[k], B['proximal_phalanx_of_%s_finger_of_hand' % NUM[k - 1]]]
                if k > 1:
                    segs.append(B['middle_phalanx_of_%s_finger_of_hand' % NUM[k - 1]])
                segs.append(B['distal_phalanx_of_%s_finger_of_hand' % NUM[k - 1]])
                tip = end_centre(segs[-1], unit(segs[-1].mean(0) - segs[-2].mean(0)), True, 0.1)
                joints = [joint_between(segs[i], segs[i + 1]) for i in range(len(segs) - 1)]
                if k == 1:   # the thumb also turns at its base (carpometacarpal joint)
                    a1 = unit(segs[1].mean(0) - segs[0].mean(0))
                    joints = [end_centre(segs[0], a1, False, 0.1)] + joints
                d = unit(tip - joints[0 if k > 1 else 1])
                for si, S in enumerate(segs):
                    hand_pts.append(S[::1])
                    hand_lab.append(np.full(len(S), k))
                fingers.append(dict(k=k, joints=joints, tip=tip, d=d))
            mid = fingers[2]['d']
            for f in fingers:
                k = f['k']
                if k == 1:
                    tow = mc[2].mean(0) + 0.5 * (fingers[1]['joints'][0] - mc[2].mean(0)) - f['tip']
                    b = unit(0.5 * n_palm + 0.5 * unit(tow - f['d'] * (tow @ f['d'])))
                    angs = [THUMB['cmc'], THUMB['mcp'], THUMB['ip']]
                    spread = 0.0
                else:
                    b = n_palm - f['d'] * (n_palm @ f['d'])
                    angs = [MCP[k - 2], PIP[k - 2], PIP[k - 2] * 2 / 3]
                    # close toward the middle finger: signed angle about the palm normal
                    spread = -np.arctan2(np.cross(mid, f['d']) @ n_palm, mid @ f['d']) * p['spread']
                f['axis'] = unit(np.cross(f['d'], unit(b)))
                f['ang'] = [np.radians(a) * p['curl'] for a in angs]
                f['spread'] = spread
            carp = np.vstack([P for k, P in B.items() if any(c in k for c in ('capitate', 'hamate', 'lunate', 'pisiform',
                                                                                'scaphoid', 'trapezi', 'triquetrum'))] + [rad[::4], uln[::4]])
            hand_pts.append(carp)
            hand_lab.append(np.zeros(len(carp), int))
            self.side[sd] = dict(sh=sh, el=el, wrist=wrist, rad_head=rad_head, e_ax=e_ax, s_ax=s_ax, p_ax=p_ax,
                                 up=unit(up), fa=unit(fa), flen=np.linalg.norm(fa), arm=cKDTree(arm_pts), sx=sx,
                                 fingers=fingers, n_palm=n_palm, d_hand=d_hand,
                                 hand=cKDTree(np.vstack(hand_pts)), hand_lab=np.concatenate(hand_lab))
            # foot: the ankle and the vertical axis through it
            tal = B['talus']
            foot = np.vstack([P for k, P in B.items() if any(f in k for f in FOOT_BONES)])
            tib = B['tibia']
            self.side[sd]['ankle'] = tal.mean(0)
            self.side[sd]['foot'] = cKDTree(foot[::2])
            self.side[sd]['shank'] = cKDTree(np.vstack([tib[::2], B['fibula'][::2]]))

    # ------------------------------------------------------------------ hands
    def _fingers(self, J, P, m):
        """Curl and close the fingers (rest frame), for points with arm membership m."""
        dist, idx = J['hand'].query(P)
        lab = J['hand_lab'][idx]
        near = (dist < 0.035) & (m > 0.5)
        if not near.any():
            return P
        Q = P[near]
        # soft finger membership: by distance to each finger's bones (the webs between fingers blend)
        dd = np.full((len(Q), 6), 1.0)
        for k in range(6):
            sel = J['hand_lab'] == k
            dd[:, k] = cKDTree(J['hand'].data[sel]).query(Q)[0]
        w = np.exp(-((dd - dd.min(1, keepdims=True)) / 0.004) ** 2)
        w /= w.sum(1, keepdims=True)
        out = Q * w[:, :1]                                     # palm and wrist: unchanged
        for f in J['fingers']:
            k = f['k']
            X = Q.copy()
            js = f['joints']
            # distal-first in the rest frame: each joint turns what lies beyond it by its share
            for ji in range(len(js) - 1, -1, -1):
                o = js[ji]
                s = (X - o) @ f['d']
                bw = 0.010 if ji == 0 else 0.006
                share = smooth(s / bw + 0.5)
                X = rotate_points(X, o, f['axis'], share * f['ang'][ji])
                if ji == 0 and f['spread']:
                    X = rotate_points(X, o, J['n_palm'], share * f['spread'])
            out += X * w[:, k:k + 1]
        P = P.copy()
        P[near] = out
        return P

    # ------------------------------------------------------------------ arms
    def _arm(self, sd, P, fixed=None):
        J, p = self.side[sd], self.p
        da, _ = J['arm'].query(P)
        dt, _ = self.trunk.query(P)
        m = 1 / (1 + np.exp(np.clip((da - dt) / 0.012, -40, 40)))
        if fixed is not None:
            m = m * ~fixed
        P = self._fingers(J, P, m)
        t_fa = (P - J['el']) @ J['fa'] / J['flen']
        w_pr = smooth((t_fa - 0.02) / 0.93) * m
        w_el = smooth(((P - J['el']) @ J['fa'] + 0.025) / 0.05) * m
        u = (J['sh'] - P) @ J['up']
        w_sh = smooth((u + 0.03) / 0.09) * m
        P = rotate_points(P, J['rad_head'], J['p_ax'], w_pr * np.radians(p['pronate']))
        P = rotate_points(P, J['el'], J['e_ax'], w_el * np.radians(p['flex']))
        P = rotate_points(P, J['sh'], J['s_ax'], w_sh * np.radians(p['adduct']))
        return P

    def _foot(self, sd, P):
        J, p = self.side[sd], self.p
        if not p['toe_out']:
            return P
        df, _ = J['foot'].query(P)
        ds, _ = J['shank'].query(P)
        m = 1 / (1 + np.exp(np.clip((df - ds) / 0.01, -40, 40)))
        w = m * smooth((J['ankle'][1] + 0.03 - P[:, 1]) / 0.05)
        ang = np.radians(p['toe_out']) * w * (1 if sd == 'l' else -1)   # toes turn outward
        return rotate_points(P, J['ankle'], np.array([0, 1.0, 0]), ang)

    def pose(self, P, fixed=None):
        """fixed: points that never follow an arm (the legs and hips)."""
        P = np.asarray(P, float).copy()
        for sd in ('l', 'r'):
            sel = P[:, 0] > 0 if sd == 'l' else P[:, 0] <= 0
            Q = self._arm(sd, P[sel], None if fixed is None else fixed[sel])
            Q = self._foot(sd, Q)
            P[sel] = Q
        return P


def bones_of(pack_dir):
    import bxm_py
    hdr, M = bxm_py.read(os.path.join(pack_dir, 'body.bxm'))
    cat = json.load(open(os.path.join(pack_dir, 'catalog.json')))
    S = {s['id']: s for s in cat['structures']}
    return {k: m['positions'] for k, m in M.items() if S.get(k, {}).get('tissue') == 'bone'}


def vertex_normals(P, T):
    fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    N = np.zeros_like(P)
    for i in range(3):
        np.add.at(N, T[:, i], fn)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


if __name__ == '__main__':
    import bxm_py
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    SKIN, PACK, OUT = argv[:3]

    def opt(k, d):
        key = '--' + k.replace('_', '-')
        return type(d)(argv[argv.index(key) + 1]) if key in argv else d

    params = {k: opt(k, v) for k, v in DEFAULTS.items()}
    os.makedirs(OUT, exist_ok=True)
    rig = Rig(bones_of(PACK), **params)
    hdr, M = bxm_py.read(os.path.join(SKIN, 'surface.bxm'))
    m = M['body_surface']
    T = m['indices'].reshape(-1, 3)
    fixed = None
    lj = os.path.join(SKIN, 'surface_labels.json')
    if os.path.exists(lj):
        names = json.load(open(lj))['labels']
        lab = np.fromfile(os.path.join(SKIN, 'surface_labels.bin'), dtype=np.uint16)
        cat = json.load(open(os.path.join(PACK, 'catalog.json')))
        grp = {s['id']: s.get('group') for s in cat['structures']}
        leg = np.array([grp.get(n.split('#')[0]) in LEG_GROUPS for n in names])
        fixed = leg[lab]
    P = rig.pose(m['positions'], fixed)
    N = vertex_normals(P, T)
    move = np.linalg.norm(P - m['positions'], axis=1)
    Tg, Sg = bxm_py.tangents(P, N, m['uvs'], m['indices'])
    bxm_py.write(os.path.join(OUT, 'surface.bxm'),
                 [dict(id='body_surface', P=P, N=N, UV=m['uvs'], T=Tg, S=Sg, I=m['indices'], sub=[('clay', 0, m['indices'].size)])])
    for f in ('surface_labels.json', 'surface_labels.bin'):
        if os.path.exists(os.path.join(SKIN, f)):
            shutil.copy(os.path.join(SKIN, f), os.path.join(OUT, f))
    json.dump(dict(pose='relaxed standing', **params), open(os.path.join(OUT, 'pose.json'), 'w'))
    for sd, J in rig.side.items():
        print(sd, 'shoulder', J['sh'].round(3), 'elbow', J['el'].round(3), 'wrist', J['wrist'].round(3),
              'palm normal', J['n_palm'].round(2))
    print('posed %d vertices: moved %.1f%%, max %.0f mm; %s' % (len(P), 100 * (move > 1e-4).mean(), move.max() * 1e3, params))
