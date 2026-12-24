"""
Posing the skeleton (rig.py) in the words an exercise is written in: how far a joint bends, where the hands hold,
where the feet stand. A pose ends as one turn and one shift per bone, which is all the app has to know.

Directions: x to the body's left, y up, z to the front; metres and degrees. The floor is at Pose.floor.
"""
import os
import numpy as np

from rig import BASE, BONES, CACHE, FINGERS, HALF, INDEX, PARENT, V, unit

SIDES = ('_l', '_r')
SG = {'_l': 1.0, '_r': -1.0}
X, Y, Z = V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)


def rot(axis, deg):
    a, t = unit(np.asarray(axis, float)), np.radians(deg)
    K = V([0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0])
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K


def euler(pitch=0, yaw=0, roll=0):
    """nose down by pitch, turned to the left by yaw, tipped to the left by roll"""
    return rot(Y, yaw) @ rot(X, pitch) @ rot(Z, -roll)


def flat(v, n):
    """v without its part along n, unit length"""
    return unit(v - n * (v @ n))


def frame(d, h):
    """a bone's axes: along it, its hinge, and the third"""
    d = unit(d)
    h = flat(h, d)
    return np.stack([d, h, np.cross(d, h)], 1)


def between(a, b):
    """the shortest turn from direction a to direction b"""
    a, b = unit(a), unit(b)
    c, v = a @ b, np.cross(a, b)
    if c < -.9999:
        return rot(np.cross(a, X) if abs(a[0]) < .9 else np.cross(a, Y), 180)
    K = V([0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0])
    return np.eye(3) + K + K @ K / (1 + c)


def turn_angle(R, axis):
    """how far R turns about axis, degrees (the twist left when its swing is taken off)"""
    a = unit(axis)
    T = between(a, R @ a).T @ R
    e = flat(X if abs(a[0]) < .8 else Y, a)
    return np.degrees(np.arctan2(np.cross(e, T @ e) @ a, e @ T @ e))


def part(R, axis, k):
    """a share k of the turn R, swing and twist apart, so half way to overhead is out to the side and not a flip"""
    a = unit(axis)
    S = between(a, R @ a)
    v = np.cross(a, R @ a)
    ang = np.degrees(np.arctan2(np.linalg.norm(v), a @ (R @ a)))
    H = rot(v, ang * k) if np.linalg.norm(v) > 1e-9 else np.eye(3)
    return H @ rot(a, turn_angle(R, a) * k)


def mix(a, b, p):
    return a + (b - a) * p


def ease(p):
    return p * p * (3 - 2 * p)


class Rig:
    def __init__(self, key):
        z = np.load(os.path.join(CACHE, 'rig_%s.npz' % key))
        self.key = key
        self.J = {str(n): p for n, p in zip(z['jn'], z['jp'])}
        self.memo = {}                                       # numbers a movement finds once and keeps
        self.P, self.N, self.I = z['P'], z['N'], z['I']
        self.ix, self.w = z['ix'], z['w']
        self.label, self.names, self.groups = z['label'], z['names'], z['groups']
        self.drop = dict(zip(SIDES, z['drop']))
        self.floor = float(self.P[:, 1].min())
        self.scale = {'clay': 1.0, 'fit': .93, 'woman': .88}[key]
        J = self.J
        # each limb's resting axes: along the bone and its hinge. An elbow folds the forearm toward the biceps, a knee
        # folds the shin away from where the foot points
        self.F0, self.len = {}, {}
        nm = self.names[self.label]
        y = self.P[:, 1]
        for s in SIDES:
            g = SG[s]
            up = (y > 1.12) & (y < 1.24) & (self.P[:, 0] * g > .1)
            bi = self.P[up & np.char.startswith(nm, 'long_head_of_biceps_brachii')]
            tr = self.P[up & (np.char.find(nm, 'triceps') >= 0)]
            d = unit(J['fore' + s] - J['arm' + s])
            h = np.cross(d, bi.mean(0) - tr.mean(0))
            self.F0['arm' + s] = frame(d, h)
            self.F0['fore' + s] = frame(J['hand' + s] - J['fore' + s], h)
            foot = (J['toe2' + s] - J['foot' + s]) * V(1, 0, 1)
            self.F0['foot' + s] = np.stack([unit(foot), Y, np.cross(unit(foot), Y)], 1)
            fw = unit(unit(foot) + Z)
            d = unit(J['shin' + s] - J['thigh' + s])
            self.F0['thigh' + s] = frame(d, np.cross(fw, d))
            self.F0['shin' + s] = frame(J['foot' + s] - J['shin' + s], np.cross(fw, d))
            k = J['index1' + s] - J['little1' + s]
            d = flat(J['middle1' + s] - J['hand' + s], unit(k))
            n = np.cross(d, unit(k)) * g
            self.F0['hand' + s] = np.stack([d, unit(k), n], 1)
            for a, b in (('arm', 'fore'), ('fore', 'hand'), ('thigh', 'shin'), ('shin', 'foot')):
                self.len[a + s] = np.linalg.norm(J[b + s] - J[a + s])
        self.ankle = J['foot_l'][1] - self.floor           # how high the ankle stands
        torso = ~np.isin(self.groups[self.label], ('biceps', 'triceps', 'forearms', 'hands', 'shoulders', 'bone', 'none', 'head'))
        self._mid = self.P[torso & (np.abs(self.P[:, 0]) < .13)]
        glutes = self.P[self.groups[self.label] == 'glutes']
        self.seat = J['pelvis'][2] - glutes[:, 2].min()      # from the pelvis to the back of the buttocks
        self.lie = J['pelvis'][2] - self._mid[self._mid[:, 1] > .85][:, 2].min()       # and to the furthest back skin
        ham = self.P[(self.groups[self.label] == 'hamstrings') & (np.abs(y - .70) < .02)]
        t = (J['thigh_l'][1] - .70) / (J['thigh_l'][1] - J['shin_l'][1])
        fr = self.P[(self.groups[self.label] == 'quads') & (np.abs(y - .74) < .02)]
        t = (J['thigh_l'][1] - .74) / (J['thigh_l'][1] - J['shin_l'][1])
        self.thigh_front = fr[:, 2].max() - (J['thigh_l'][2] + (J['shin_l'][2] - J['thigh_l'][2]) * t)
        t = (J['thigh_l'][1] - .70) / (J['thigh_l'][1] - J['shin_l'][1])
        self.under = J['thigh_l'][2] + (J['shin_l'][2] - J['thigh_l'][2]) * t - ham[:, 2].min()  # half a thigh's depth
        side = ~np.isin(self.groups[self.label], ('biceps', 'triceps', 'forearms', 'hands', 'shoulders', 'bone', 'none', 'head')) & (self.P[:, 0] > 0)
        self.hip_side = float(self.P[side & (np.abs(y - J['thigh_l'][1]) < .10), 0].max())          # half the hips' width
        self.palm = {'clay': .017, 'fit': .0145, 'woman': .012}[key]      # half the palm's thickness
        self.digit = {'clay': .0105, 'fit': .0095, 'woman': .0085}[key]   # half a finger's thickness


    def back(self, y):
        q = self._mid[np.abs(self._mid[:, 1] - y) < .012]
        return float(q[:, 2].min())

    def front(self, y, x=.05):
        q = self._mid[(np.abs(self._mid[:, 1] - y) < .012) & (np.abs(self._mid[:, 0]) < x)]
        return float(q[:, 2].max())


class Pose:
    """One moment of a movement. Set the trunk first, then the legs and arms, then the hands."""

    def __init__(self, rig):
        self.rig, self.R, self.p = rig, {}, {}
        self.props, self.note, self.swell = [], {}, {}
        self.floor = rig.floor
        self.trunk()

    # ------------------------------------------------------------------ trunk
    def trunk(self, at=None, pitch=0, yaw=0, roll=0, flex=0, side=0, twist=0, neck=0, look=0, nod=0, tilt=0, base=None,
              spread=(.40, .34, .26)):
        """the pelvis at a place (its joint; the standing height by default) and turned, the back bent forward (flex),
        sideways (side) and turned (twist) along its length; the neck bent forward (neck) and the head nodded (nod),
        turned (look) or tipped (tilt)"""
        J = self.rig.J
        self.p['pelvis'] = J['pelvis'].copy() if at is None else np.asarray(at, float)
        self.R['pelvis'] = euler(pitch, yaw, roll) if base is None else base
        for n, k in zip(('spine1', 'spine2', 'chest'), spread):
            self._child(n, euler(flex * k, twist * k, side * k))
        self._child('neck', euler(neck * .6, look * .4, tilt * .5))
        self._child('head', euler(neck * .4 + nod, look * .6, tilt * .5))
        for s in SIDES:
            self.blade(s)
        for n in BASE:                                       # the limbs come along as they hang on the standing body
            if PARENT[n] and n not in ('spine1', 'spine2', 'chest', 'neck', 'head') and not n.startswith('scap'):
                self._child(n, np.eye(3))
        return self

    def _child(self, n, local):
        q = PARENT[n]
        J = self.rig.J
        self.p[n] = self.R[q] @ (J[n] - self.origin(q)) + self.p[q]
        self.R[n] = self.R[q] @ local

    def on(self, bone, rest):
        """where a point of the standing body is now, carried by a bone"""
        return self.R[bone] @ (np.asarray(rest, float) - self.origin(bone)) + self.p[bone]

    def origin(self, bone):
        k = bone[:-2]
        return self.rig.J['arm' + bone[-2:] if k == 'scap' else bone]

    def move(self, by):
        for n in self.p:
            self.p[n] = self.p[n] + by
        return self

    # ------------------------------------------------------------------ shoulder blade
    def blade(self, s, up=0, fwd=0, turn=0):
        """raised (up) and drawn forward (fwd) about the collarbone's inner end, and turned upward (turn)"""
        J, g = self.rig.J, SG[s]
        R = self.R['chest'] @ rot(Y, -g * fwd) @ rot(Z, g * up)
        c = self.on('chest', J['scap' + s])
        self.p['scap' + s] = R @ (J['arm' + s] - J['scap' + s]) + c
        self.R['scap' + s] = R @ rot(Z, g * turn)
        self.p['arm' + s] = self.p['scap' + s]

    def rhythm(self, s, d, shrug=0, reach=0):
        """the shoulder blade's own share of an arm pointing along d"""
        c = self.R['chest'].T @ unit(d) * V(SG[s], 1, 1)
        lift = np.degrees(np.arccos(np.clip(-c[1], -1, 1)))
        over = np.clip((lift - 25) / 145, 0, 1.1)
        fwd = np.clip(c[2], -1, 1) * (14 if c[2] > 0 else 12) * (1 - .6 * np.clip(c[1], 0, 1))
        self.blade(s, up=26 * over + shrug, fwd=fwd + reach, turn=30 * over)

    # ------------------------------------------------------------------ two-bone limbs
    def _bend(self, a, b, root, goal, pole):
        """the middle joint of a limb from root to goal, its bend pointing to the pole"""
        la, lb = self.rig.len[a], self.rig.len[b]
        v = goal - root
        D = np.linalg.norm(v)
        u = v / D
        far = D > (la + lb) * .9995
        D = min(D, (la + lb) * .9995)
        D = max(D, abs(la - lb) * 1.02)
        e = flat(np.asarray(pole, float), u)
        c = (la * la + D * D - lb * lb) / (2 * la * D)
        mid = root + u * la * c + e * la * np.sqrt(max(0, 1 - c * c))
        end = root + u * D
        return mid, end, np.cross(e, u), far

    def _limb(self, a, b, root, mid, end, hinge):
        F0 = self.rig.F0
        self.p[a], self.p[b] = root, mid
        self.R[a] = frame(mid - root, hinge) @ F0[a].T
        self.R[b] = frame(end - mid, hinge) @ F0[b].T

    def arm_to(self, s, wrist, pole, shrug=0, reach=0):
        """the wrist at a point, the elbow pointing to the pole (a direction, x outward)"""
        pole = np.asarray(pole, float) * V(SG[s], 1, 1)
        w = np.asarray(wrist, float)
        d = w - self.p['scap' + s]
        for _ in range(4):
            self.rhythm(s, d, shrug, reach)
            root = self.p['scap' + s]
            mid, end, h, far = self._bend('arm' + s, 'fore' + s, root, w, pole)
            d = mid - root
        self._limb('arm' + s, 'fore' + s, root, mid, end, h)
        self.p['hand' + s] = end
        if far:
            self.note['short arm' + s] = round(float(np.linalg.norm(w - end)), 3)
        return self

    def arm(self, s, lift=0, out=0, elbow=0, inward=0, shrug=0, reach=0, base='chest', d=None, pole=None):
        """the arm by its angles: lift forward from hanging, out to the side, the elbow's bend, the upper arm turned
        inward. `d` points the upper arm directly (x outward, in the trunk's axes, or the world's with base=None), and
        `pole` is where the elbow's point looks (same axes): the forearm folds away from it"""
        g = SG[s]
        B = self.R[base] if base else np.eye(3)
        if d is None:
            d = rot(X, -lift) @ rot(Z, out) @ V(0, -1, 0)
        d = B @ (unit(np.asarray(d, float)) * V(g, 1, 1))
        self.rhythm(s, d, shrug, reach)
        root = self.p['scap' + s]
        rest = self.rig.F0['arm' + s]
        R = B @ between(rest[:, 0], B.T @ d)
        h = R @ rest[:, 1]
        if pole is not None:
            h = np.cross(flat(B @ (np.asarray(pole, float) * V(g, 1, 1)), d), d)
        h = rot(d, g * inward) @ h
        mid = root + d * self.rig.len['arm' + s]
        f = rot(h, elbow) @ d
        self._limb('arm' + s, 'fore' + s, root, mid, mid + f * self.rig.len['fore' + s], h)
        self.p['hand' + s] = mid + f * self.rig.len['fore' + s]
        return self

    def leg_to(self, s, ankle, pole=None, foot=None):
        """the ankle at a point, the knee pointing to the pole (x outward); foot: see foot()"""
        pole = V(0, 0, 1) if pole is None else np.asarray(pole, float)
        root = self.on('pelvis', self.rig.J['thigh' + s])
        a = np.asarray(ankle, float)
        mid, end, h, far = self._bend('thigh' + s, 'shin' + s, root, a, pole * V(SG[s], 1, 1))
        self._limb('thigh' + s, 'shin' + s, root, mid, end, h)
        self.p['foot' + s] = end
        if far:
            self.note['short leg' + s] = round(float(np.linalg.norm(a - end)), 3)
        if foot is not None:
            self.foot(s, **foot)
        else:
            self.R['foot' + s] = self.R['shin' + s]
        return self

    def leg(self, s, hip=0, out=0, knee=0, inward=0, ankle=0, base='pelvis', d=None):
        """the leg by its angles: the thigh lifted forward (hip), out to the side, the knee's bend, the thigh turned
        inward; ankle: toes toward the shin (+) or pointed (-)"""
        g = SG[s]
        B = self.R[base] if base else np.eye(3)
        if d is None:
            d = rot(X, -hip) @ rot(Z, out) @ V(0, -1, 0)
        d = B @ (unit(np.asarray(d, float)) * V(g, 1, 1))
        root = self.on('pelvis', self.rig.J['thigh' + s])
        # the hinge stays the pelvis's own left-right line as the thigh swings, turned with the thigh
        h = B @ (rot(X, -hip) @ rot(Z, out) @ X * V(1, g, g))
        if abs(flat(h, d) @ h) < .2 or d is not None:
            h = flat(B @ X, d) if abs((B @ X) @ d) < .9 else flat(B @ Z, d)
        h = rot(d, g * inward) @ h
        mid = root + d * self.rig.len['thigh' + s]
        f = rot(h, knee) @ d
        end = mid + f * self.rig.len['shin' + s]
        self._limb('thigh' + s, 'shin' + s, root, mid, end, h)
        self.p['foot' + s] = end
        self.ankle(s, ankle)
        return self

    def ankle(self, s, up=0, tip=0, turn=0):
        """the foot on its shin: 0 is square to it; up lifts the toes toward the shin; tip turns the sole outward;
        turn sweeps the toes outward"""
        F0, g = self.rig.F0, SG[s]
        S = self.R['shin' + s] @ F0['shin' + s]            # along the shin, its hinge, forward or back
        d, h = S[:, 0], S[:, 1]
        fwd = np.cross(d, h)
        fwd = fwd * np.sign(fwd @ (self.R['shin' + s] @ F0['foot' + s][:, 0]))
        f, u = fwd, -d
        T = rot(h, -up)
        f, u = T @ f, T @ u
        T = rot(f, g * -tip) @ rot(u, g * turn)
        self._foot(s, T @ f, T @ u)
        return self

    def foot(self, s, out=None, heel=0, toes=None, roll=0, fwd=None, up=None):
        """the foot in the room: its toes turned out, the heel lifted (or, below 0, the front), or given directly"""
        g = SG[s]
        if fwd is None:
            f0 = self.rig.F0['foot' + s][:, 0]
            a = np.degrees(np.arctan2(f0[0] * g, f0[2])) if out is None else out
            fwd = rot(Y, g * a) @ Z
            up = Y
            T = rot(np.cross(up, fwd), heel) @ rot(fwd, -g * roll)
            fwd, up = T @ fwd, T @ up
        self._foot(s, fwd, up)
        if toes is None and heel > 0:
            toes = heel                                      # the toes stay on the floor as the heel lifts
        if toes:
            self.toes(s, toes)
        return self

    def _foot(self, s, fwd, up):
        fwd = unit(fwd)
        up = flat(up, fwd)
        self.R['foot' + s] = np.stack([fwd, up, np.cross(fwd, up)], 1) @ self.rig.F0['foot' + s].T
        for k in range(1, 6):
            self._child('toe%d%s' % (k, s), np.eye(3))

    def toes(self, s, up=0, spread=0, only=None):
        F = self.rig.F0['foot' + s]
        for k in range(1, 6):
            if only and k not in only:
                continue
            fan = (k - 2.4) / 2.6
            self._child('toe%d%s' % (k, s), rot(Y, SG[s] * spread * fan) @ rot(F[:, 2], up))
        return self

    def sole(self, s, heel=0, out=None):
        """how far above the floor, and how far behind the ball of the foot, the ankle is when the heel is lifted"""
        r = self.rig
        ball = r.J['toe2' + s] * V(1, 0, 1) + V(0, r.floor, 0)
        rel = r.J['foot' + s] - ball
        f0 = r.F0['foot' + s][:, 0]
        return rel, f0

    def ankle_at(self, s, ball, heel=0, out=None):
        """the ankle's place for a foot whose ball rests at a point of the floor with its heel lifted"""
        g = SG[s]
        rel, f0 = self.sole(s)
        a0 = np.degrees(np.arctan2(f0[0] * g, f0[2]))
        T = rot(Y, g * ((a0 if out is None else out) - a0))
        f = T @ f0
        return np.asarray(ball, float) + rot(np.cross(Y, f), heel) @ T @ rel

    # ------------------------------------------------------------------ hands
    def hand(self, s, d, k):
        """the hand along d, its thumb side toward k"""
        d = unit(d)
        k = flat(k, d)
        n = np.cross(d, k) * SG[s]
        self.R['hand' + s] = np.stack([d, k, n], 1) @ self.rig.F0['hand' + s].T
        for f in FINGERS:
            for j in (1, 2, 3):
                self._child('%s%d%s' % (f, j, s), np.eye(3))
        return self

    def hand_axes(self, s):
        return (self.R['hand' + s] @ self.rig.F0['hand' + s]).T

    def straight(self, s, wrist=0, k=None, dev=0):
        """the hand in line with the forearm, bent back by `wrist` degrees (negative: toward the palm)"""
        f = unit(self.p['hand' + s] - self.p['fore' + s])
        if k is None:
            k = self.R['fore' + s] @ self.rig.F0['hand' + s][:, 1]
        k = flat(np.asarray(k, float), f)
        n = np.cross(f, k) * SG[s]
        d = rot(np.cross(f, n), -wrist) @ f
        d = rot(n, dev * SG[s]) @ d
        self.hand(s, d, k)
        return self

    def curl(self, s, mcp=0, pip=0, dip=0, spread=0, thumb=None, only=None):
        """fingers at set bends: at the knuckle, the middle and the end joint (0 is straight)"""
        F0, J = self.rig.F0['hand' + s], self.rig.J
        for i, f in enumerate(FINGERS[1:]):
            if only and f not in only:
                continue
            want = np.cumsum([mcp, pip, dip])
            chain = [J['%s%d%s' % (f, j, s)] for j in (1, 2, 3)] + [J[f + '_tip' + s]]
            fan = (1.5 - i) / 1.5
            for j in range(3):
                v = F0.T @ (chain[j + 1] - chain[j])
                have = np.degrees(np.arctan2(v[2], v[0]))
                self._finger(s, f, j, want[j] - have, spread * fan)
        if thumb is not None:
            self.thumb(s, thumb)
        return self

    def _finger(self, s, f, j, deg, fan=0):
        """phalanx j of a finger turned by deg from rest toward the palm, in the hand's axes"""
        F0 = self.rig.F0['hand' + s]
        a = np.cross(F0[:, 0], F0[:, 2])
        n = '%s%d%s' % (f, j + 1, s)
        q = PARENT[n]
        J = self.rig.J
        self.p[n] = self.R[q] @ (J[n] - J[q]) + self.p[q]
        self.R[n] = self.R['hand' + s] @ rot(F0[:, 2], SG[s] * fan) @ rot(a, deg)

    def thumb(self, s, goals):
        """each thumb bone aimed at a point given in the hand's axes (along the hand, thumb side, out of the palm)
        from the wrist; the end joint is counted from the last bone"""
        J, F0 = self.rig.J, self.rig.F0['hand' + s]
        H = self.R['hand' + s] @ F0
        chain = ['thumb1' + s, 'thumb2' + s, 'thumb3' + s, 'thumb_tip' + s]
        for j, g in enumerate(goals):
            n = chain[j]
            q = PARENT[n]
            self.p[n] = self.R[q] @ (J[n] - J[q]) + self.p[q]
            d0 = J[chain[j + 1]] - J[n]
            self.R[n] = between(self.R['hand' + s] @ d0, self.p['hand' + s] + H @ np.asarray(g, float) - self.p[n]) @ self.R['hand' + s]
        return self

    def hold_at(self, s, r):
        """where a bar of radius r lies in the closed hand, from the wrist: along the hand and out of the palm"""
        J = self.rig.J
        a = self.rig.F0['hand' + s].T @ (J['middle1' + s] - J['hand' + s])
        return a[0] * .86, a[2] + self.rig.palm + r

    def grip(self, s, at, k, r=.014, pole=(.6, -1, -.3), wrist=0, shrug=0, reach=0, turn=None, closed=1.0, dev=0, _again=2):
        """hold a round bar: its middle in the hand at a point, its direction k running toward the thumb. The palm turns
        round the bar until the hand is in line with the forearm (bent back by `wrist`), and the elbow points to pole"""
        at, k = np.asarray(at, float), unit(np.asarray(k, float))
        g = SG[s]
        along, out = self.hold_at(s, r)
        d = flat(at - self.p['scap' + s], k) if abs(unit(at - self.p['scap' + s]) @ k) < .98 else flat(-Y, k)
        for it in range(24):
            n = np.cross(d, k) * g
            w = at - d * along - n * out
            self.arm_to(s, w, pole, shrug, reach)
            if turn is not None:
                break
            f = unit(self.p['hand' + s] - self.p['fore' + s])
            want = flat(f, k) if abs(f @ k) < .97 else d
            want = rot(np.cross(want, np.cross(want, k) * g), -wrist) @ want
            step = unit(d * .5 + want * .5)
            if np.linalg.norm(step - d) < 1e-5:
                break
            d = step
        self.hand(s, d, k)
        # a forearm turns only so far: past that the whole arm turns, the elbow moving round the line to the hand
        if _again:
            t = self.turned(s)
            over = t - np.clip(t, -122, 78)
            if abs(over) > 1:
                u = unit(self.p['hand' + s] - self.p['arm' + s])
                q = rot(u, -over if _again == 2 else over) @ (np.asarray(pole, float) * V(g, 1, 1))
                self.grip(s, at, k, r, q * V(g, 1, 1), wrist, shrug, reach, turn, closed, dev, _again - 1)
                t2 = self.turned(s)
                if abs(t2) > abs(t) + 1:                     # the other way round
                    q = rot(u, over) @ (np.asarray(pole, float) * V(g, 1, 1))
                    self.grip(s, at, k, r, q * V(g, 1, 1), wrist, shrug, reach, turn, closed, dev, 0)
                return self
        # the skeleton's reach may fall short of the bar: the hand follows the wrist, the bar's own place is unchanged
        self.close(s, r, closed)
        return self

    def turned(self, s):
        """how far the forearm is turned from hanging at rest: below 0 palm up, above it palm down (either side)"""
        a = self.rig.J['hand' + s] - self.rig.J['fore' + s]
        return turn_angle(self.R['fore' + s].T @ self.R['hand' + s], a) * SG[s]

    def folds(self, s):
        """the way the forearm folds: where the thumb looks when the fist is upright"""
        d = unit(self.p['hand' + s] - self.p['fore' + s])
        return np.cross(self.R['fore' + s] @ self.rig.F0['fore' + s][:, 1], d)

    def close(self, s, r=.014, closed=1.0):
        """the fingers wrapped round a bar of radius r lying in the palm, each bone resting on it, the thumb over them"""
        J, F0, t = self.rig.J, self.rig.F0['hand' + s], self.rig.digit
        along, out = self.hold_at(s, r)
        rho = r + t
        for f in FINGERS[1:]:
            chain = [J['%s%d%s' % (f, j, s)] for j in (1, 2, 3)] + [J[f + '_tip' + s]]
            q = [F0.T @ (c - J['hand' + s]) for c in chain]
            c = np.array([along, out])
            pt = np.array([q[0][0], q[0][2]])
            lim, last = (95, 112, 80), 0.0
            for j in range(3):
                v = q[j + 1] - q[j]
                ln, have = np.hypot(v[0], v[2]), np.degrees(np.arctan2(v[2], v[0]))
                rel = c - pt
                D = np.linalg.norm(rel)
                to = np.degrees(np.arctan2(rel[1], rel[0]))
                off = np.degrees(np.arcsin(min(1, rho / D)))
                want = to - off                              # the line from the joint that just touches the bar
                want = np.clip(want if want > -60 else want + 360, last + (0 if j else -10), last + lim[j])
                want = mix(have, want, closed)
                self._finger(s, f, j, want - have)
                a = np.radians(want)
                pt = pt + ln * np.array([np.cos(a), np.sin(a)])
                last = want
        # the thumb lies on the other side of the bar, its end across the first two fingers
        ro = r + t * 2.1
        i1 = F0.T @ (J['index1' + s] - J['hand' + s])
        self.thumb(s, [
            (along - (r + t * 1.5), i1[1] + .012, out - r * .2 + .004),
            (along - ro * .55, i1[1] - .002, out + ro * .85),
            (along + ro * .55, i1[1] - .020, out + ro * .95)] if closed > .5 else [
            (along * .55, i1[1] + .022, out), (along * .9, i1[1] + .020, out + .02), (along * 1.2, i1[1] + .015, out + .03)])
        return self

    def palm_on(self, s, at, up=Y, fwd=Z, pole=(1, 0, -.6), height=None, spread=6, shrug=0, reach=0, heel=0):
        """the flat hand on a surface: the middle of the palm at a point, fingers along fwd"""
        g = SG[s]
        up, fwd = unit(np.asarray(up, float)), np.asarray(fwd, float) * V(g, 1, 1)
        d = flat(fwd, up)
        a = self.rig.F0['hand' + s].T @ (self.rig.J['middle1' + s] - self.rig.J['hand' + s])
        w = np.asarray(at, float) - d * a[0] * .5 + up * (self.rig.palm * 1.25 + a[2] * 0)
        self.arm_to(s, w, pole, shrug, reach)
        k = np.cross(up, d) * -g
        n = -up
        k = np.cross(n, d) * g
        self.hand(s, d, k)
        self.curl(s, 2, 4, 2, spread)
        self.thumb(s, [(a[0] * .55, .062, .004), (a[0] * .85, .085, .006), (a[0] * 1.1, .10, .008)])
        return self

    # ------------------------------------------------------------------ what is held
    def held(self, s, r=.0145):
        """the middle of a bar in the closed hand, and which way it runs (toward the thumb)"""
        along, out = self.hold_at(s, r)
        d, k, n = self.hand_axes(s)
        return self.p['hand' + s] + d * along + n * out, k

    def weight(self, s, mesh='dumbbell', r=.0145, slide=0):
        at, k = self.held(s, r)
        d = self.hand_axes(s)[0]
        return self.prop(mesh, at + k * slide, np.stack([k, -d, np.cross(k, -d)], 1))

    def bar(self, mesh='barbell', r=.0135, twist=None):
        """one bar through both hands"""
        a, b = self.held('_l', r)[0], self.held('_r', r)[0]
        x = unit(a - b)
        if twist is None:
            return self.prop(mesh, (a + b) / 2, between(X, x))
        z = flat(np.asarray(twist, float), x)
        return self.prop(mesh, (a + b) / 2, np.stack([x, np.cross(z, x), z], 1))

    def cable(self, s, anchor, mesh='handle', r=.0155):
        """a stirrup in the hand and its cable to the pulley"""
        at, k = self.held(s, r)
        u = flat(np.asarray(anchor, float) - at, k)
        self.prop(mesh, at, np.stack([k, u, np.cross(k, u)], 1))
        return self.line(('cable', .004), at + u * .118, anchor)

    def rope(self, hook, anchor, r=.0125):
        """a rope through both fists from its hook, and the cable up to the pulley"""
        hook = np.asarray(hook, float)
        for s in SIDES:
            at, k = self.held(s, r)
            v = at - hook
            self.prop('ropeend', hook, between(-Y, v))
        self.prop(('ball', .018), hook)
        return self.line(('cable', .004), hook, anchor)

    # ------------------------------------------------------------------ balance and standing
    def middle_of_mass(self):
        p = self.p
        m = [(.10, self.on('head', self.rig.J['head'] + V(0, .07, .02))), (.21, self.on('chest', self.rig.J['chest'] + V(0, .05, .02))),
             (.13, p['spine2']), (.14, p['pelvis'])]
        for s in SIDES:
            m += [(.03, (p['arm' + s] + p['fore' + s]) / 2), (.025, (p['fore' + s] + p['hand' + s]) / 2),
                  (.10, (p['thigh' + s] + p['shin' + s]) / 2), (.055, (p['shin' + s] + p['foot' + s]) / 2)]
        w = sum(a for a, _ in m)
        return sum(a * q for a, q in m) / w

    def stand(self, knee=4, pitch=0, flex=0, width=None, out=14, knees=None, load=0, arms=None, z=0, heel=0, sides=SIDES,
              over=.055, up=0, **trunk):
        """on both feet with the knees bent this far and the pelvis tipped forward by pitch, the weight (and a load
        of `load` body weights at the point arms() returns) over the middle of the feet. arms(P) sets the arms."""
        J, r = self.rig.J, self.rig
        w = J['foot_l'][0] if width is None else width
        spots = {s: self.ankle_at(s, V(SG[s] * (w + .03), r.floor + up, z + .13), heel, out) for s in SIDES}
        for s in SIDES:
            spots[s] = V(SG[s] * w, spots[s][1], z)
        la, lb, k = r.len['thigh_l'], r.len['shin_l'], np.radians(knee)
        D = np.sqrt(la * la + lb * lb + 2 * la * lb * np.cos(k))
        zp = z - .25 * np.sin(k)
        pole = V(np.tan(np.radians(out if knees is None else knees)), 0, 1)
        for _ in range(14):
            self.props, self.note = [], {}
            self.trunk(at=(0, 0, zp), pitch=pitch, flex=flex, **trunk)
            h = self.on('pelvis', J['thigh_l'])
            a = spots['_l']
            dy = np.sqrt(max(1e-4, D * D - (h[0] - a[0]) ** 2 - (h[2] - a[2]) ** 2))
            self.move(V(0, a[1] + dy - h[1], 0))
            for s in SIDES:
                self.leg_to(s, spots[s], pole, dict(out=out, heel=heel))
            at = arms(self) if arms else None
            c = self.middle_of_mass()
            if load and at is not None:
                c = (c + load * np.asarray(at, float)) / (1 + load)
            e = z + over - c[2]
            zp += e * .8
            if abs(e) < 5e-4:
                break
        return self

    def ahead(self, y):
        """how far to the front the thighs' and belly's skin is at a height"""
        r, best = self.rig, -9.0
        a, b = self.p['thigh_l'], self.p['shin_l']
        if min(a[1], b[1]) - .02 < y < max(a[1], b[1]) + .02 and abs(a[1] - b[1]) > .05:
            t = (a[1] - y) / (a[1] - b[1])
            best = a[2] + (b[2] - a[2]) * t + r.thigh_front * (1 - .35 * t) / max(.3, abs(unit(b - a)[1]))
        if y >= a[1] - .02:
            best = max(best, self.p['pelvis'][2] + r.front(.92, .10) - r.J['pelvis'][2])
        if y <= b[1] + .03:
            best = max(best, b[2] + .062)
        return best

    def hang(self, x, z, s='_l'):
        """the height of a bar hanging from straight arms at x, z"""
        r = self.rig
        along, out = self.hold_at(s, .0135)
        L2 = ((r.len['arm_l'] + r.len['fore_l']) * .9985 + along) ** 2 + out ** 2
        sh = self.p['arm' + s]
        return sh[1] - np.sqrt(max(.01, L2 - (x - abs(sh[0])) ** 2 - (sh[2] - z) ** 2))

    def carry(self, at, sides=SIDES):
        """moves the whole body so that the middle of its shoulders is at a point"""
        return self.move(np.asarray(at, float) - sum(self.p['arm' + s] for s in sides) / len(sides))

    # ------------------------------------------------------------------ result
    def prop(self, mesh, at, R=None, stretch=None, fit=True):
        """a piece of equipment: a mesh of props.py, where it is and how it is turned; stretch: its length (cables);
        fit: whether the camera has to keep it in the picture"""
        self.props.append((mesh, np.asarray(at, float), np.eye(3) if R is None else R, stretch, fit))
        return self

    def line(self, mesh, a, b):
        """a cable or band from a to b (a mesh one metre long, up its y axis)"""
        a, b = np.asarray(a, float), np.asarray(b, float)
        return self.prop(mesh, a, between(Y, b - a), float(np.linalg.norm(b - a)), False)

    def bones(self):
        """for every bone of BONES: (turn, shift) so that a standing point x goes to turn @ x + shift"""
        J, out = self.rig.J, [None] * len(BONES)
        R, p = dict(self.R), dict(self.p)
        for n in BASE:
            k = self.swell.get(n, 1.0)                       # a deep breath: the chest grows about its joint
            out[INDEX[n]] = (R[n] * k, p[n] - R[n] @ self.origin(n) * k)
        for s in SIDES:
            for n in HALF:
                q = PARENT[n + s]
                rel = R[q].T @ R[n + s]
                ax = {'arm': 'fore', 'fore': 'hand', 'thigh': 'shin', 'shin': 'foot', 'foot': 'toe2'}[n]
                a = J[ax + s] - J[n + s]
                H = R[q] @ part(rel, a, .5)
                out[INDEX[n + 'H' + s]] = (H, p[n + s] - H @ J[n + s])
                if n == 'arm':                               # the armpit's skin rises as the arm leaves the side
                    a0 = unit(a)
                    away = np.degrees(np.arccos(np.clip(a0 @ rel @ a0, -1, 1)))
                    up = ease(np.clip((away - 5) / 65, 0, 1)) * self.rig.drop[s]
                    out[INDEX['pit' + s]] = (H, H @ (Y * up) + p[n + s] - H @ J[n + s])
            a = J['hand' + s] - J['fore' + s]
            tw = turn_angle(R['fore' + s].T @ R['hand' + s], a)
            for n, k in (('twist1', .5), ('twist2', 1)):
                T = R['fore' + s] @ rot(a, tw * k)
                out[INDEX[n + s]] = (T, p['fore' + s] - T @ J['fore' + s])
        return out

    # ------------------------------------------------------------------ what the joints are doing
    def angles(self):
        out = {}
        for s in SIDES:
            u, f = self.p['fore' + s] - self.p['arm' + s], self.p['hand' + s] - self.p['fore' + s]
            t, c = self.p['shin' + s] - self.p['thigh' + s], self.p['foot' + s] - self.p['shin' + s]
            ang = lambda a, b: float(np.degrees(np.arccos(np.clip(unit(a) @ unit(b), -1, 1))))
            C, Pv = self.R['chest'], self.R['pelvis']
            uc, tp = C.T @ u * V(SG[s], 1, 1), Pv.T @ t * V(SG[s], 1, 1)
            h = self.R['hand' + s] @ self.rig.F0['hand' + s][:, 0]
            ft = self.R['foot' + s] @ self.rig.F0['foot' + s][:, 0]
            out[s[1]] = dict(elbow=ang(u, f), knee=ang(t, c), shoulder=float(np.degrees(np.arctan2(uc[2], -uc[1]))),
                             side=float(np.degrees(np.arctan2(uc[0], -uc[1]))), raise_=ang(uc, -Y),
                             hip=float(np.degrees(np.arctan2(tp[2], -tp[1]))), ankle=90 - ang(-c, ft), wrist=ang(f, h),
                             twist=turn_angle(self.R['fore' + s].T @ self.R['hand' + s], self.rig.J['hand' + s] - self.rig.J['fore' + s]))
        up = self.R['chest'] @ Y
        out['lean'] = float(np.degrees(np.arctan2(np.hypot(up[0], up[2]), up[1])))
        return out
