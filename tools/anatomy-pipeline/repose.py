"""
A natural standing pose for the athlete: arms closer to the body, elbows softly bent, palms turned in
toward the thighs, instead of the atlas's anatomical position (arms out, palms forward).

  python repose.py -- <pack dir> <out dir> [--adduct 11] [--flex 14] [--pronate 78]

One deformation is applied to everything in the athlete pack (skin, head, muscles, tendons, bones), so
the skin stays registered on the muscles and every id keeps its geometry. The joints come from the
pack's own bones:
  pronation  the forearm turns about the radius-ulna axis (radial head to ulnar head): the radius and
             the hand's bones rotate rigidly with it, the ulna stays, soft tissue and skin twist from
             none at the elbow to all of it at the wrist
  elbow      flexion about the elbow's axis (through the humerus' condyles)
  shoulder   adduction about the front-back axis through the humeral head
Each joint turns a point by its own share of the angle (not a blend of positions: nothing collapses).
A point's share of the arm comes from its distance to the arm's bones against the trunk's.

As a module (audit_catalog.py poses the unsculpted source the same way): Pose(bones).apply(id, tissue, P).
"""
import sys
import os
import json
import numpy as np
from scipy.spatial import cKDTree

ARM_BONES = ('humerus', 'radius', 'ulna', 'finger_of_hand', 'metacarp', 'capitate', 'hamate', 'lunate',
             'pisiform', 'scaphoid', 'trapezi', 'triquetrum')
HAND_BONES = ARM_BONES[3:]
# the rest of the skeleton: a point nearer these than the arm's bones stays (the thighs beside the hands)
TRUNK_BONES = ('rib', 'costal_cartilage', 'vertebra', 'sternum', 'xiphoid', 'manubrium', 'clavicle', 'scapula',
               'hip_bone', 'sacrum', 'coccyx', 'atlas', 'axis', 'femur', 'patella', 'tibia', 'fibula')
DEFAULTS = dict(adduct=6.0, flex=8.0, pronate=75.0)
# never part of an arm, however near a hand they lie: the legs, hips, pelvis and the shorts
LEG_GROUPS = {'quads', 'hamstrings', 'adductors', 'glutes', 'calves', 'shins', 'feet', 'deep_hip', 'hip_flexors', 'pelvic_floor'}
LEG_PATCHES = ('adductors', 'glute', 'hamstrings', 'vasti', 'rectus_femoris', 'sartorius', 'gastrocnemius', 'soleus',
               'deep_calf', 'tibialis', 'fibularis', 'foot', 'hip_flexors', 'deep_rotators')


def rot(axis, ang):
    a = axis / np.linalg.norm(axis)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(ang) * K + (1 - np.cos(ang)) * K @ K


def rotate_points(P, origin, axis, ang):
    """Rodrigues for many points, each by its own angle."""
    a = axis / np.linalg.norm(axis)
    v = P - origin
    c, s = np.cos(ang)[:, None], np.sin(ang)[:, None]
    return origin + v * c + np.cross(a, v) * s + a * (v @ a)[:, None] * (1 - c)


def rotate_vectors(V, axis, ang):
    a = axis / np.linalg.norm(axis)
    c, s = np.cos(ang)[:, None], np.sin(ang)[:, None]
    return V * c + np.cross(a, V) * s + a * (V @ a)[:, None] * (1 - c)


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def end_centre(P, axis, top, frac=0.06):
    """Centre of a long bone's end: the points within frac of its length from that end."""
    s = P @ axis
    lo, hi = s.min(), s.max()
    sel = s >= hi - frac * (hi - lo) if top else s <= lo + frac * (hi - lo)
    return P[sel].mean(0)


def long_axis(P):
    X = P - P.mean(0)
    w, V = np.linalg.eigh(X.T @ X)
    a = V[:, -1]
    return a if a[1] > 0 else -a          # pointing up


class Pose:
    def __init__(self, bones, adduct=DEFAULTS['adduct'], flex=DEFAULTS['flex'], pronate=DEFAULTS['pronate']):
        """bones: id -> positions (catalog frame: x the subject's left, y up, z forward)."""
        self.side = {}
        arm_pts, trunk_pts = {'l': [], 'r': []}, []
        for k, P in bones.items():
            if any(b in k for b in TRUNK_BONES):
                trunk_pts.append(P[::2])
        self.trunk = cKDTree(np.vstack(trunk_pts))
        for sd, sx in (('l', 1.0), ('r', -1.0)):
            hum, rad, uln = bones['humerus_' + sd], bones['radius_' + sd], bones['ulna_' + sd]
            hand = np.vstack([P for k, P in bones.items() if k.endswith('_' + sd) and any(b in k for b in HAND_BONES)])
            for k, P in bones.items():
                if k.endswith('_' + sd) and any(b in k for b in ARM_BONES):
                    arm_pts[sd].append(P[::2])
            ah = long_axis(hum)
            sh = end_centre(hum, ah, True, 0.05)            # humeral head
            el = end_centre(hum, ah, False, 0.05)           # condyles
            ar = long_axis(rad)
            rad_head = end_centre(rad, ar, True, 0.05)
            uln_head = end_centre(uln, long_axis(uln), False, 0.05)
            wrist = 0.5 * (end_centre(rad, ar, False, 0.05) + uln_head)
            # axes. Elbow: perpendicular to the arm's plane (upper arm and forearm), pointing so that a
            # positive angle bends the forearm forward. Shoulder: front-back; positive brings the arm in.
            up = sh - el
            fa = wrist - el
            e_ax = np.cross(fa, up)
            e_ax /= np.linalg.norm(e_ax)
            if (rotate_points(wrist[None], el, e_ax, np.array([0.2])) - wrist)[0, 2] < 0:
                e_ax = -e_ax
            s_ax = np.array([0, 0, 1.0])
            if (rotate_points(el[None], sh, s_ax, np.array([0.2])) - el)[0, 0] * sx > 0:   # must move toward the midline
                s_ax = -s_ax
            p_ax = uln_head - rad_head
            p_ax /= np.linalg.norm(p_ax)
            thumb = bones['first_metacarpal_bone_' + sd].mean(0)
            if (rotate_points(thumb[None], rad_head, p_ax, np.array([0.3])) - thumb)[0, 2] < 0:     # thumb turns forward
                p_ax = -p_ax
            self.side[sd] = dict(sh=sh, el=el, wrist=wrist, rad_head=rad_head, e_ax=e_ax, s_ax=s_ax, p_ax=p_ax,
                                 up=up / np.linalg.norm(up), fa=fa / np.linalg.norm(fa), flen=np.linalg.norm(fa),
                                 arm=cKDTree(np.vstack(arm_pts[sd])), sx=sx)
        self.ang = dict(adduct=np.radians(adduct), flex=np.radians(flex), pronate=np.radians(pronate))

    def weights(self, sd, P, kind):
        """Per point: (pronation, elbow, shoulder) shares. kind: 'radius', 'ulna', 'hand', 'humerus',
        'trunk' (rigid bones) or 'soft'."""
        J = self.side[sd]
        n = len(P)
        if kind == 'radius' or kind == 'hand':
            return np.ones(n), np.ones(n), np.ones(n)
        if kind == 'ulna':
            return np.zeros(n), np.ones(n), np.ones(n)
        if kind == 'humerus':
            return np.zeros(n), np.zeros(n), np.ones(n)
        if kind == 'trunk':
            return np.zeros(n), np.zeros(n), np.zeros(n)
        da, _ = J['arm'].query(P)
        dt, _ = self.trunk.query(P)
        # membership of the arm: nearer its bones than the trunk's, softly over a few centimetres
        m = 1 / (1 + np.exp(np.clip((da - dt) / 0.012, -40, 40)))
        t_fa = (P - J['el']) @ J['fa'] / J['flen']                     # 0 at the elbow, 1 at the wrist
        w_pr = smooth((t_fa - 0.02) / 0.93) * m
        w_el = smooth(((P - J['el']) @ J['fa'] + 0.025) / 0.05) * m
        # the shoulder: from the joint down the arm; the deltoid and armpit take part of it
        u = (J['sh'] - P) @ J['up']                                     # distance below the humeral head along the arm
        w_sh = smooth((u + 0.03) / 0.09) * m
        return w_pr, w_el, w_sh

    def apply(self, sid, tissue, P, N=None, fixed=None):
        """Pose the points (and normals) of one structure. fixed: points that never move (the shorts)."""
        P = np.asarray(P, float)
        sd = 'l' if P[:, 0].mean() > 0 else 'r'
        if tissue == 'bone':
            kind = ('radius' if 'radius' in sid else 'ulna' if 'ulna' in sid else 'humerus' if 'humerus' in sid
                    else 'hand' if any(b in sid for b in HAND_BONES) else 'trunk')
            if kind == 'trunk' or (sid.endswith('_c')):
                return (P, N) if N is not None else P
            # a bone moves whole: the shares at its own centre
            out_P, out_N = P.copy(), None if N is None else N.copy()
            out_P, out_N = self._chain(sd, out_P, out_N, *[np.full(len(P), w) for w in self._rigid(kind)])
            return (out_P, out_N) if N is not None else out_P
        # soft tissue and skin: each side of the body by its own arm (a central structure: both, by x)
        out_P, out_N = P.copy(), None if N is None else N.copy()
        for s_ in ('l', 'r'):
            sel = (P[:, 0] > 0) if s_ == 'l' else (P[:, 0] <= 0)
            if not sel.any():
                continue
            w = self.weights(s_, P[sel], 'soft')
            if fixed is not None:
                w = tuple(x * (~fixed[sel]) for x in w)
            if max(x.max() for x in w) <= 0:
                continue
            p_, n_ = self._chain(s_, P[sel], None if N is None else N[sel], *w)
            out_P[sel] = p_
            if N is not None:
                out_N[sel] = n_
        return (out_P, out_N) if N is not None else out_P

    @staticmethod
    def _rigid(kind):
        return {'radius': (1, 1, 1), 'hand': (1, 1, 1), 'ulna': (0, 1, 1), 'humerus': (0, 0, 1)}[kind]

    def _chain(self, sd, P, N, w_pr, w_el, w_sh):
        J, A = self.side[sd], self.ang
        if np.any(w_pr > 0):
            P = rotate_points(P, J['rad_head'], J['p_ax'], w_pr * A['pronate'])
            if N is not None:
                N = rotate_vectors(N, J['p_ax'], w_pr * A['pronate'])
        if np.any(w_el > 0):
            P = rotate_points(P, J['el'], J['e_ax'], w_el * A['flex'])
            if N is not None:
                N = rotate_vectors(N, J['e_ax'], w_el * A['flex'])
        if np.any(w_sh > 0):
            P = rotate_points(P, J['sh'], J['s_ax'], w_sh * A['adduct'])
            if N is not None:
                N = rotate_vectors(N, J['s_ax'], w_sh * A['adduct'])
        return P, N


def bones_of(meshes, catalog):
    return {k: m['positions'] for k, m in meshes.items() if k in catalog and catalog[k]['tissue'] == 'bone'}


def pose_like(pack_catalog, meshes, structs):
    """Pose another pack's meshes (in place) as pack_catalog records its own pose: the audits compare the
    posed athlete with the unsculpted source, which must stand the same way. No-op for an unposed pack."""
    p = pack_catalog.get('pose')
    if not p:
        return False
    pose = Pose(bones_of(meshes, structs), **{k: p[k] for k in DEFAULTS})
    # the pack's own joints (its bones and the other pack's are decimated differently: a joint estimated
    # from each would differ by millimetres, enough to shift a small hand muscle)
    for sd, J in (p.get('joints') or {}).items():
        for key, v in J.items():
            pose.side[sd][key] = np.array(v) if isinstance(v, list) else v
    for k, m in meshes.items():
        s = structs.get(k, {})
        fixed = np.full(len(m['positions']), s.get('group') in LEG_GROUPS)
        m['positions'] = pose.apply(k, s.get('tissue', 'skin'), m['positions'], fixed=fixed)
    return True


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import bxm_py
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    SRC, OUT = argv[0], argv[1]

    def opt(k, d):
        return type(d)(argv[argv.index('--' + k) + 1]) if '--' + k in argv else d

    params = {k: opt(k, v) for k, v in DEFAULTS.items()}
    os.makedirs(OUT, exist_ok=True)
    hdr, M = bxm_py.read(os.path.join(SRC, 'body_athlete.bxm'))
    cat = json.load(open(os.path.join(SRC, 'catalog_athlete.json')))
    S = {s['id']: s for s in cat['structures']}
    pose = Pose(bones_of(M, S), **params)
    out = []
    for rec in hdr['meshes']:
        k = rec['id']
        m = M[k]
        tissue = S[k]['tissue'] if k in S else 'skin'
        flat = m['indices'].reshape(-1)
        fixed = np.zeros(len(m['positions']), bool)
        for s_ in m['submeshes']:
            if s_['material'] == 'cloth':
                fixed[flat[s_['start']:s_['start'] + s_['count']]] = True
        if (k in S and S[k].get('group') in LEG_GROUPS) or (k.startswith('skin_') and any(x in k for x in LEG_PATCHES)):
            fixed[:] = True
        P, N = pose.apply(k, tissue, m['positions'], m['normals'], fixed=fixed)
        N = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
        T, Sg = bxm_py.tangents(P, N, m['uvs'], m['indices'])
        out.append(dict(id=k, P=P, N=N, UV=m['uvs'], T=T, S=Sg, I=m['indices'],
                        sub=[(s['material'], s['start'], s['count']) for s in m['submeshes']]))
        if k in S:
            lo, hi = P.min(0), P.max(0)
            S[k].update(center=((lo + hi) / 2).round(4).tolist(), radius=round(float(np.linalg.norm(hi - lo) / 2), 4),
                        min=lo.round(4).tolist(), max=hi.round(4).tolist())
    extra = {k: v for k, v in hdr.items() if k not in ('format', 'version', 'bounds', 'upAxis', 'frontAxis', 'units', 'meshes')}
    bxm_py.write(os.path.join(OUT, 'body_athlete.bxm'), out, extra=extra)
    allP = np.vstack([o['P'] for o in out])
    cat['bounds'] = dict(min=allP.min(0).round(4).tolist(), max=allP.max(0).round(4).tolist()) if isinstance(cat.get('bounds'), dict) else cat.get('bounds')
    JK = ('sh', 'el', 'wrist', 'rad_head', 'e_ax', 's_ax', 'p_ax', 'up', 'fa', 'flen')
    joints = {sd: {key: (J[key].round(6).tolist() if hasattr(J[key], 'tolist') else float(J[key])) for key in JK}
              for sd, J in pose.side.items()}
    cat['pose'] = dict(name='relaxed standing', **params, joints=joints)
    json.dump(cat, open(os.path.join(OUT, 'catalog_athlete.json'), 'w'), separators=(',', ':'))
    for sd, J in pose.side.items():
        print(sd, 'shoulder', J['sh'].round(3), 'elbow', J['el'].round(3), 'wrist', J['wrist'].round(3))
    print('posed', len(out), 'meshes:', params)
