"""
What the body does in each exercise of Content/content.json, as a pose for every moment p of the movement: 0 where the
exercise's phases start, 1 at the far end (web/rep.js travel). Hands stay on what they hold and feet on what they stand
on because the limbs are solved to them; the bends follow the studied ranges (research.rom) where there are any.
"""
import numpy as np

from pose import SG, SIDES, X, Y, Z, Pose, V, between, ease, euler, flat, mix, rot, unit

MOVES = {}
IN = V(-1, 0, 0)                                            # the thumb side of an overhand grip (left hand; mirrored)
OUT, FWD, BACK = V(1, 0, 0), V(0, 0, 1), V(0, 0, -1)


class Move:
    def __init__(self, fn, yaw, pitch, loop=0, zoom=1.0, focus=None, note=None):
        self.fn, self.yaw, self.pitch, self.loop, self.zoom, self.focus = fn, yaw, pitch, loop, zoom, focus

    def pose(self, rig, p):
        P = Pose(rig)
        self.fn(P, p)
        return P

    def frame(self, rig):
        """the picture that holds the whole movement: middle, half width, half height, and how far it reaches toward
        the camera"""
        import props as shapes
        pts = []
        for p in ((0, .25, .5, .75) if self.loop else (0, .33, .67, 1)):
            P = self.pose(rig, p)
            M = P.bones()
            if self.focus:
                c, r = self.focus(P)
                pts.append(np.asarray(c) + r * np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]))
                continue
            ix, w = rig.ix[::60], rig.w[::60] / 255.0
            q = np.zeros((len(ix), 3))
            R, t = np.array([m[0] for m in M]), np.array([m[1] for m in M])
            for j in range(4):
                q += (np.einsum('nij,nj->ni', R[ix[:, j]], rig.P[::60]) + t[ix[:, j]]) * w[:, j:j + 1]
            pts.append(q)
            for name, at, Rp, st, fit in P.props:
                if fit:
                    pts.append(shapes.mesh(name)[0][::9] @ Rp.T + at)
        q = np.concatenate(pts)
        a, b = np.radians(self.yaw), np.radians(self.pitch)
        f = V(np.sin(a) * np.cos(b), np.sin(b), np.cos(a) * np.cos(b))
        r = V(np.cos(a), 0, -np.sin(a))
        u = np.cross(f, r)
        v = np.stack([q @ r, q @ u, q @ f], 1)
        lo, hi = v.min(0), v.max(0)
        c = (lo + hi) / 2
        return r * c[0] + u * c[1] + f * c[2], (hi[0] - lo[0]) / 2, (hi[1] - lo[1]) / 2, (hi[2] - lo[2]) / 2

    def camera(self, rig, aspect, fov=26, margin=1.06):
        t, w, h, d = self.frame(rig)
        k = np.tan(np.radians(fov) / 2)
        return self.yaw, self.pitch, t, (max(h / k, w / k / aspect) * margin + d * .6) / self.zoom


def move(name, yaw=35, pitch=8, **kw):
    def add(fn):
        MOVES[name] = Move(fn, yaw, pitch, **kw)
        return fn
    return add


def m(v, s):
    """a direction or place of the left side, on this side"""
    return np.asarray(v, float) * V(SG[s], 1, 1)


def floor(P, y):
    return P.floor + y


# ---------------------------------------------------------------- furniture
def cushion(P, mid, angle, length, w=.27, t=.07):
    """a pad with its face at `mid` tipped back from upright by angle (90 is flat, face up, its top end to the back)"""
    P.prop(('pad', round(length, 2), w, t), mid, rot(X, -angle))


def post(P, at, top, r=.02):
    P.prop(('tube', r, round(max(.05, top - P.floor), 2)), V(at[0], P.floor, at[1]))


def feet_bar(P, z, w=.40, r=.02):
    P.prop(('tube', r, w), V(-w / 2, P.floor + r, z), rot(Z, -90))


def bench(P, top, z0, z1, w=.27):
    cushion(P, V(0, top, (z0 + z1) / 2), 90, abs(z1 - z0), w)
    for z in (z0 + .16, z1 - .16):
        post(P, (0, z), top - .05, .024)
        feet_bar(P, z)


def seat(P, top, z, depth=.34, w=.34):
    cushion(P, V(0, top, z), 90, depth, w)
    post(P, (0, z), top - .05, .026)
    feet_bar(P, z, .42)


def lying(P, top, z=0, **trunk):
    """on the back on a bench or the floor whose face is at `top`, the head to the back of the room"""
    P.trunk(at=V(0, top + P.rig.lie, z), pitch=-90, **trunk)


def sitting(P, top, z=0, pitch=0, **trunk):
    """on a seat: the thighs' undersides rest on it"""
    r = P.rig
    hip = r.J['thigh_l'] - r.J['pelvis']
    P.trunk(at=V(0, top + r.under + .012, z) - euler(pitch) @ (hip * V(0, 1, 1)), pitch=pitch, **trunk)


def seat_top(P):
    """a seat's height at which the thighs are level with the feet flat"""
    r = P.rig
    return P.floor + r.ankle + r.len['shin_l'] - r.under - .012


def feet(P, x, z, out=12, knees=None, heel=0, y=0):
    for s in SIDES:
        a = V(SG[s] * x, P.floor + P.rig.ankle + y, z)
        if heel:
            a = P.ankle_at(s, a + V(0, -P.rig.ankle, .13), heel, out)
        P.leg_to(s, a, V(np.tan(np.radians(out if knees is None else knees)), .35, 1), dict(out=out, heel=heel))


def find(P, name, f, lo, hi, want):
    """the number x between lo and hi at which f(x), which only grows or only shrinks, is `want`; found once per body"""
    k = (name, round(float(want), 4))
    if k not in P.rig.memo:
        a, b = f(lo) - want, f(hi) - want
        for _ in range(16):
            x = (lo + hi) / 2
            c = f(x) - want
            if (c > 0) == (a > 0):
                lo, a = x, c
            else:
                hi = x
        P.rig.memo[k] = (lo + hi) / 2
    return P.rig.memo[k]


def straighten(P, k=None, wrist=0, r=.0145):
    """both hands in line with their forearms round what they hold"""
    for s in SIDES:
        P.straight(s, wrist, None if k is None else m(k, s))
        P.close(s, r)


# ---------------------------------------------------------------- pressing
def press_on_bench(P, p, grip, touch, lean, pole, drift=.03):
    top = floor(P, .43)
    lying(P, top, neck=6)
    bench(P, top, -.84, .16)
    J = P.rig.J
    chest = P.on('chest', V(0, touch, P.rig.front(touch) + .016))
    sh = P.p['arm_l'].copy()
    def bend(h):
        P.grip('_l', V(grip, h, sh[2] + drift), IN, .0135, pole=pole, wrist=6)
        return P.angles()['l']['elbow']
    L = P.rig.len['arm_l'] + P.rig.len['fore_l']
    over = V(0, find(P, 'bench%g' % grip, bend, sh[1] + L * .8, sh[1] + L + .16, 5), sh[2] + drift)
    path = mix(chest, over, p) + V(0, 0, -.035 * np.sin(np.pi * p))
    for s in SIDES:
        P.grip(s, path + m(V(grip, 0, 0), s), m(IN, s), .0135, pole=pole, wrist=6)
    feet(P, .27, .40, 16)
    return path


@move('barbell-bench-press', 30, 30)
def _(P, p):
    press_on_bench(P, p, .39 if P.rig.key == 'clay' else .36, 1.255, 0, V(1, -1, .55))
    P.bar()


@move('close-grip-bench-press', 30, 30)
def _(P, p):
    press_on_bench(P, p, .185, 1.235, 0, V(.45, -1, .9))
    P.bar()


def dumbbells_on_bench(P, p, tip, k0, k1, x0, x1, low, pole):
    """tip: how far the bench is from upright"""
    r = P.rig
    top = floor(P, .43)
    J = r.J
    if tip > 80:
        lying(P, top, neck=6)
        bench(P, top, -.84, .16)
    else:
        P.trunk(at=V(0, 0, 0), pitch=-tip, neck=8)
        n = P.R['pelvis'] @ V(0, 0, 1)
        P.move(V(0, top + r.under + .02 - P.on('pelvis', J['thigh_l'])[1], 0))
        back_pad(P, tip)
        seat(P, top, P.p['pelvis'][2] + .10, .30, .30)
    n, up = P.R['chest'] @ Z, P.R['chest'] @ Y
    sh = (P.p['arm_l'] + P.p['arm_r']) / 2
    L = r.len['arm_l'] + r.len['fore_l'] + .055
    v = Y if tip > 80 else unit(Y + .25 * Z)
    def bend(h):
        P.grip('_l', sh + v * h + V(x1, 0, 0), k1, .0145, pole=pole, wrist=4)
        return P.angles()['l']['elbow']
    hi = sh + v * find(P, 'bells%g' % tip, bend, L * .8, L + .12, 8)
    lo = sh + n * low[0] - up * low[1]
    for s in SIDES:
        at = mix(lo + m(V(x0, 0, 0), s), hi + m(V(x1, 0, 0), s), p) + m(V(.03 * np.sin(np.pi * p), 0, 0), s)
        P.grip(s, at, m(unit(mix(k0, k1, p)), s), .0145, pole=pole, wrist=4)
        P.weight(s)
    feet(P, .27, P.p['pelvis'][2] + .40, 16)


def back_pad(P, tip, length=.80, w=.27):
    """the pad behind the back, touching its furthest skin"""
    r = P.rig
    R = P.R['pelvis']
    mid = P.p['pelvis'] + R @ V(0, .36, -r.lie - .002)
    cushion(P, mid, tip, length, w)
    end = P.p['pelvis'] + R @ V(0, .55, -r.lie - .05)
    P.prop(('tube', .024, round(max(.06, end[1] - P.floor), 2)), V(0, P.floor, end[2] - .02), None)
    feet_bar(P, end[2] - .02)


@move('incline-dumbbell-press', 44, 20)
def _(P, p):
    dumbbells_on_bench(P, p, 58, IN, IN, .39, .10, (.115, .09), V(1, -1, .2))


@move('dumbbell-bench-press', 62, 34)
def _(P, p):
    dumbbells_on_bench(P, 1 - p, 90, IN, IN, .38, .09, (.085, .11), V(1, -1, .5))


@move('push-up', 40, 12)
def _(P, p):
    pushing_up(P, p, .30)


def pushing_up(P, p, wide, reach=0, height=None, flex=0):
    """a straight line from the toes to the head, the hands on the floor under the shoulders"""
    r = P.rig
    J = r.J
    deep = P.rig.front(1.27) - J['arm_l'][2] + .035          # the shoulders' height with the chest near the floor
    high = r.len['arm_l'] + r.len['fore_l'] + r.palm * 1.25 - .012
    high -= .014
    h = mix(high, deep, p) if height is None else height(high, deep)
    ball = V(0, P.floor, -1.02)
    leg = J['arm_l'][1] - J['foot_l'][1]
    ank = P.ankle_at('_l', V(.11, P.floor, -1.02), 78, 0)
    a = np.degrees(np.arcsin(np.clip((P.floor + h - ank[1]) / leg, -1, 1)))
    P.trunk(at=V(0, 0, 0), pitch=90 - a, neck=-14, flex=flex)
    for s in SIDES:
        P.leg(s, d=V(.012, -1, 0), knee=1)
    P.move(V(0, 0, 0) + V(0, ank[1], ank[2]) - V(0, 1, 1) * P.p['foot_l'])
    for s in SIDES:
        P.foot(s, out=0, heel=78 - a * .3, toes=70)
        hand = V(SG[s] * wide, P.floor, P.p['arm_l'][2] + .03)
        P.palm_on(s, hand, Y, V(.12, 0, 1), pole=V(.9, .3, -1), reach=reach)


# ---------------------------------------------------------------- pulling
def bar_up_high(P):
    """a pull-up bar as high as straight arms reach with the knees bent off the floor"""
    r = P.rig
    y = P.floor + .22 + r.J['arm_l'][1] - r.J['foot_l'][1] + r.len['arm_l'] + r.len['fore_l'] + .17
    P.prop(('tube', .016, 1.30), V(-.65, y, 0), rot(Z, -90))
    return y


def hanging(P, y, x, k, drop, back, lean=0, pole=V(1, -.6, -.2), wrist=0, **trunk):
    """hands on the bar at height y, the shoulders `drop` under it and `back` behind it"""
    P.trunk(at=V(0, 0, 0), pitch=lean, **trunk)
    for _ in range(4):
        P.carry(V(0, y - drop, -back))
        for s in SIDES:
            P.grip(s, V(SG[s] * x, y, 0), m(k, s), .016, pole=pole, wrist=wrist)


def legs_back(P, hip=4, knee=72, out=3):
    for s in SIDES:
        P.leg(s, hip=hip, out=out, knee=knee, ankle=-28)


@move('pull-up', 152, 2)
def _(P, p):
    y = bar_up_high(P)
    r = P.rig
    pole, x = V(1, -.8, -.25 + .3 * p), .40 if r.key == 'clay' else .36
    def bend(drop):
        hanging(P, y, x, IN, drop, .02, 2, V(1, -.8, -.25))
        return P.angles()['l']['elbow']
    low = find(P, 'pull-up', bend, .30, .66, 7)
    hanging(P, y, x, IN, mix(low, .13, p), mix(.02, .17, p), mix(2, -12, p), pole, neck=mix(0, -10, p))
    legs_back(P, mix(4, 0, p), 70)


@move('chin-up', 130, 4)
def _(P, p):
    y = bar_up_high(P)
    r = P.rig
    def bend(drop):
        hanging(P, y, .20, OUT, drop, .02, 2, V(.35, -1, .8))
        return P.angles()['l']['elbow']
    low = find(P, 'chin-up', bend, .30, .68, 7)
    hanging(P, y, .20, OUT, mix(low, .11, p), mix(.02, .20, p), mix(2, -8, p), V(.35, -1, .8), neck=mix(0, -8, p))
    legs_back(P, mix(4, 8, p), 70)


# ---------------------------------------------------------------- shoulders
@move('dumbbell-lateral-raise', 24, 6)
def _(P, p):
    P.stand(4, 3, 0, width=.15, out=12)
    for s in SIDES:
        a = mix(9, 88, p)
        P.arm(s, d=rot(Y, -14) @ rot(Z, a) @ V(0, -1, 0), elbow=14, base='chest')
        P.straight(s, 0, m(V(0, .12 * p, 1), s))
        P.close(s, .0145)
        P.weight(s)


# ---------------------------------------------------------------- legs
@move('back-squat', 48, 6)
def _(P, p):
    q = 1 - p
    squat(P, q, 116, 34, 8)


def squat(P, q, knee, lean, flex):
    r = P.rig
    y = 1.425 if r.key == 'clay' else 1.415
    on = V(0, y, r.back(y) - .012)
    def arms(P):
        at = P.on('chest', on)
        x = P.R['chest'] @ X
        for s in SIDES:
            P.grip(s, at + SG[s] * x * .36, m(IN, s), .0135, pole=V(.25, -1, -.75), wrist=16)
        return at
    P.stand(mix(4, knee, q), mix(3, lean, q), flex * q, width=.24, out=24, knees=30, load=.6, arms=arms, neck=mix(0, -20, q))
    P.prop('barbell', P.on('chest', on), P.R['chest'])


@move('deadlift', 122, 8)
def _(P, p):
    # as deep as the plates let the bar go
    def low(a):
        hinge(P, 1, 64, a, 10)
        return P.props[-1][1][1] - P.floor
    a = find(P, 'deadlift', low, 30, 80, .206)
    hinge(P, 1 - p, 64, a, 10)


def hinge(P, q, knee, pitch, flex, grip=.27, k=IN, neck=-22, wide=.15, pull=0, belly=None, shrug=0):
    """bent over a bar that hangs from straight arms, close to the shins and thighs; pull draws it to the belly"""
    r = P.rig
    def arms(P):
        z = .075
        for _ in range(4):
            for s in SIDES:
                P.rhythm(s, V(0, -1, .05), shrug)
            y = P.hang(grip, z)
            z = max(.055, P.ahead(y) + .016)
        at = V(0, y, z)
        if pull:
            to = P.on('spine1', V(0, belly, r.front(belly) + .02))
            at = mix(at, to, pull) + V(0, 0, .03 * np.sin(np.pi * pull))
        for s in SIDES:
            P.grip(s, at + V(SG[s] * grip, 0, 0), m(k, s), .0135, pole=V(1, .2, -.6) if not pull else V(.55, .5, -1), shrug=shrug)
        return at
    P.stand(mix(3, knee, q), mix(2, pitch, q), flex * q, width=wide, out=10, load=.6, arms=arms, neck=neck * q)
    P.bar()


# ================================================================ the rest, by the part of the body
def pulley(P, at, tall=None):
    """a small wheel on a post, usually outside the picture"""
    at = np.asarray(at, float)
    P.prop(('ring', .035, .010), at, rot(Y, 90) if abs(at[0]) < .3 else np.eye(3), None, False)
    back = V(at[0], 0, at[2]) - V(0, 0, 0)
    q = unit(back) * .05
    P.prop(('tube', .024, round(tall or 2.05, 2)), V(at[0] + q[0], P.floor, at[2] + q[2]), None, None, False)


def strut(P, a, b, r=.016):
    P.line(('cable', r), a, b)


def stagger(P, dz=.20, knee=8, pitch=4, width=.12, heel=24, lead='_l', **trunk):
    """one foot in front of the other, the weight between them"""
    r = P.rig
    J = r.J
    la, lb, k = r.len['thigh_l'], r.len['shin_l'], np.radians(knee)
    D = np.sqrt(la * la + lb * lb + 2 * la * lb * np.cos(k))
    P.trunk(at=V(0, 0, 0), pitch=pitch, **trunk)
    h = P.on('pelvis', J['thigh_l'])
    y = P.floor + r.ankle + np.sqrt(D * D - (h[0] - width) ** 2 - (h[2] - dz) ** 2)
    P.move(V(0, y - h[1], 0))
    for s in SIDES:
        if s == lead:
            P.leg_to(s, V(SG[s] * width, P.floor + r.ankle, dz), V(.15, 0, 1), dict(out=8))
        else:
            P.leg_to(s, P.ankle_at(s, V(SG[s] * width, P.floor, -dz + .13), heel, 12), V(.2, 0, 1), dict(out=12, heel=heel))


def hand_on_hip(P, s):
    r = P.rig
    at = P.on('pelvis', V(SG[s] * (r.J['thigh_l'][0] + r.under * .95 + .012), r.J['pelvis'][1] + .055, r.J['pelvis'][2] + .015))
    P.arm_to(s, at, V(1, -.1, -.75))
    f = unit(P.p['hand' + s] - P.p['fore' + s])
    P.hand(s, unit(m(V(-.25, -.75, .75), s)), m(V(-.2, .5, .6), s))
    P.curl(s, 10, 25, 15, 4)


def arms_crossed(P):
    """the hands on the opposite shoulders"""
    r = P.rig
    for s in SIDES:
        g = SG[s]
        up = .03 if g > 0 else -.015
        at = P.on('chest', V(-g * .045, 1.285 + up, r.front(1.285) + (.060 if g > 0 else .032)))
        P.arm_to(s, at, P.R['chest'] @ V(.8, -1, .1) * V(1, 1, 1))
        P.hand(s, P.R['chest'] @ unit(V(-g * 1, .42, -.10)), P.R['chest'] @ V(0, 1, .1))
        P.curl(s, 14, 22, 12, 3)


def hands_behind_head(P):
    for s in SIDES:
        g = SG[s]
        J = P.rig.J
        at = P.on('head', J['head'] + V(g * .085, .045, -.035))
        P.arm_to(s, at, P.R['chest'] @ V(1, .25, .1))
        P.hand(s, P.R['head'] @ unit(V(-g * .8, .1, -.55)), P.R['head'] @ V(0, 1, 0))
        P.curl(s, 20, 25, 15, 4)


def arms_down(P, out=8, elbow=14, lift=-4):
    for s in SIDES:
        P.arm(s, d=V(np.sin(np.radians(out)), -1, np.sin(np.radians(lift))), elbow=elbow, pole=V(.25, 0, -1))
        P.straight(s, 0, P.folds(s) * .6 + P.R['chest'] @ m(V(-.4, 0, .5), s))


def weights(P, **k):
    for s in SIDES:
        P.weight(s, **k)


# ---------------------------------------------------------------- chest
def fly(P, p, d0, d1, k, bend0, bend1, wheel, pole, pole1=None):
    stagger(P, .19, 10, 8, neck=-4)
    for s in SIDES:
        P.arm(s, d=unit(mix(unit(d0), unit(d1), ease(p) * .35 + p * .65)), elbow=mix(bend0, bend1, p), pole=pole if pole1 is None else mix(pole, pole1, p))
        P.straight(s, 0, m(k, s))
        P.close(s, .0155)
        a = m(wheel, s)
        P.cable(s, a)
        pulley(P, a)


@move('cable-fly', 28, 6)
def _(P, p):
    fly(P, p, V(1, -.10, -.16), V(.03, -.24, 1), Y, 24, 16, V(1.05, floor(P, 1.62), -.50), V(.2, -.35, -1))


@move('low-to-high-cable-fly', 28, 6)
def _(P, p):
    fly(P, p, V(.62, -.80, -.22), V(.05, -.32, 1), V(1, .25, 0), 14, 18, V(1.0, floor(P, .16), -.55), V(-.6, -.6, -1), V(.05, -1, -.2))


@move('chest-dip', 52, 4)
def _(P, p):
    r = P.rig
    y = floor(P, 1.18)
    x = .30 if r.key == 'clay' else .27
    lean, bend = mix(14, 34, p), mix(10, 108, p)
    P.trunk(pitch=lean, neck=mix(-6, -18, p), flex=4)
    ext, side = np.radians(mix(0, 62, p)), np.radians(mix(10, 24, p))
    up = P.R['chest'] @ unit(V(np.sin(side), -np.cos(ext), -np.sin(ext)))
    for _ in range(5):
        mid = V(x, y + .055, 0) + unit(V(.05 * p, 1, mix(-.02, -.10, p))) * r.len['fore_l']
        P.carry(V(0, 0, 0) + (mid - up * r.len['arm_l']) * V(0, 1, 1))
        for s in SIDES:
            P.grip(s, V(SG[s] * x, y, 0), FWD, .017, pole=V(.35, .3, -1), wrist=8)
    for s in SIDES:
        P.leg(s, hip=mix(4, 8, p), out=2, knee=84, ankle=-25)
        P.prop(('tube', .017, .56), V(SG[s] * x, y, -.30), rot(X, 90))
        P.prop(('tube', .022, round(y - P.floor, 2)), V(SG[s] * x, P.floor, -.27), None, None)
        P.prop(('tube', .022, round(y - P.floor, 2)), V(SG[s] * x, P.floor, .23), None, None)


def machine_seat(P, tip=8, height=None, **trunk):
    """sitting against a back pad with the feet flat"""
    top = seat_top(P) if height is None else floor(P, height)
    sitting(P, top, 0, -tip, **trunk)
    cushion(P, V(0, top, .10), 90, .40, .38)
    post(P, (0, .08), top - .05, .03)
    feet_bar(P, .08, .5)
    back_pad(P, tip, .74, .30)
    return top


@move('machine-chest-press', 34, 8)
def _(P, p):
    r = P.rig
    machine_seat(P, 8, neck=6)
    feet(P, .22, P.p['shin_l'][2] + r.len['thigh_l'] * .96, 14)
    sh = P.on('chest', V(0, 1.30, 0))
    near, far = P.on('chest', V(.30, 1.27, r.front(1.27) + .03)), None
    def bend(h):
        P.grip('_l', V(.21, sh[1] - .03, sh[2] + h), IN, .016, pole=V(1, -.45, -.2))
        return P.angles()['l']['elbow']
    far = V(.21, sh[1] - .03, sh[2] + find(P, 'chest press', bend, .35, .80, 8))
    for s in SIDES:
        at = m(mix(far, near, p), s)
        P.grip(s, at, m(IN, s), .016, pole=V(1, -.45, -.2))
        k = m(V(1, 0, 0), s)
        P.prop(('tube', .016, .20), at - k * .06, between(Y, k))
        hinge_at = m(V(.44, sh[1] + .52, sh[2] + .02), s)
        end = at + k * .14
        strut(P, end, V(hinge_at[0], end[1] + .02, end[2]))
        strut(P, V(hinge_at[0], end[1] + .02, end[2]), hinge_at)
    strut(P, V(-.44, sh[1] + .52, sh[2] + .02), V(.44, sh[1] + .52, sh[2] + .02), .02)


# ---------------------------------------------------------------- shoulders
@move('overhead-press', 32, 4)
def _(P, p):
    r = P.rig
    x = .27 if r.key == 'clay' else .235
    P.stand(3, 0, mix(-3, -2, p), width=.16, out=12, neck=mix(-10, 0, np.clip(p * 1.6, 0, 1)))
    low = P.on('chest', V(0, 1.40, r.front(1.39, .1) + .03))
    def bend(h):
        P.grip('_l', V(x, h, P.p['chest'][2] + .055), IN, .0135, pole=V(1, -.3, .3), wrist=8)
        return P.angles()['l']['elbow']
    hi = V(0, find(P, 'press', bend, 1.75, 2.15, 6), P.p['chest'][2] + .055)
    face = P.on('head', r.J['head'] + V(0, .05, .17))[2]
    at = mix(low, hi, p)
    clear = np.clip((r.J['head'][1] + .20 - at[1]) / .12, 0, 1) * np.clip((at[1] - 1.42) / .06, 0, 1)
    at[2] = max(at[2], mix(at[2], face + .02, ease(clear)))
    for s in SIDES:
        P.grip(s, at + V(SG[s] * x, 0, 0), m(IN, s), .0135, pole=mix(V(.35, -1, .45), V(1, -.4, .3), p), wrist=mix(26, 8, p))
    P.bar()


def overhead_bells(P, q, k, x0=.33, fwd=.03, low=.05):
    """dumbbells from beside the shoulders (q 0) to overhead (1); k(q) is the thumb side"""
    sh = P.p['arm_l'].copy()
    def bend(h):
        P.grip('_l', V(.16, sh[1] + h, sh[2] + .04), IN, .0145, pole=V(1, -.3, .2), wrist=4)
        return P.angles()['l']['elbow']
    hi = V(.16, sh[1] + find(P, 'bells up', bend, .40, .72, 8), sh[2] + .04)
    lo = V(x0, sh[1] + low, sh[2] + fwd)
    for s in SIDES:
        at = m(mix(lo, hi, q) + V(.05 * np.sin(np.pi * q), 0, 0), s)
        P.grip(s, at, m(k(q), s), .0145, pole=V(1, -.9, .30), wrist=4)
        P.weight(s)


@move('seated-dumbbell-press', 34, 6)
def _(P, p):
    machine_seat(P, 8, neck=5)
    feet(P, .22, P.p['shin_l'][2] + P.rig.len['thigh_l'] * .96, 14)
    overhead_bells(P, 1 - p, lambda q: IN)


@move('arnold-press', 32, 4)
def _(P, p):
    r = P.rig
    P.stand(3, 0, 0, width=.15, out=12)
    sh = P.p['arm_l'].copy()
    def bend(h):
        P.grip('_l', V(.16, sh[1] + h, sh[2] + .04), IN, .0145, pole=V(1, -.3, .2), wrist=4)
        return P.angles()['l']['elbow']
    hi = V(.16, sh[1] + find(P, 'bells up', bend, .40, .72, 8), sh[2] + .04)
    front = P.on('chest', V(.115, 1.37, r.front(1.33) + .10))
    wide = V(.36, sh[1] + .13, sh[2] + .06)
    a, b = np.clip(p / .5, 0, 1), np.clip((p - .5) / .5, 0, 1)
    at = mix(mix(front, wide, a), mix(wide, hi, b), p)
    ang = np.radians(180 * ease(np.clip(p / .8, 0, 1)))
    k = V(np.cos(ang), 0, -np.sin(ang))
    for s in SIDES:
        P.grip(s, m(at, s), m(k, s), .0145, pole=mix(V(.1, -1, .35), V(1, -.7, .25), ease(np.clip(p * 1.6, 0, 1))), wrist=4)
        P.weight(s)


@move('cable-lateral-raise', 20, 5)
def _(P, p):
    P.stand(4, 2, 0, width=.15, out=12, roll=-2)
    d = unit(mix(unit(V(-.05, -1, .34)), unit(V(1, .02, .22)), p) + V(.10, 0, .14) * np.sin(np.pi * p))
    P.arm('_l', d=d, elbow=14, pole=V(.3, .6 * p, -1))
    P.straight('_l', 0, V(-.1, .15 * p, 1))
    P.close('_l', .0155)
    a = V(-.95, floor(P, .14), .52)
    P.cable('_l', a)
    pulley(P, a)
    hand_on_hip(P, '_r')


@move('front-raise', 48, 5)
def _(P, p):
    P.stand(4, mix(2, -2, p), 0, width=.15, out=12)
    for s in SIDES:
        a = np.radians(mix(17, 90, p))
        P.arm(s, d=V(mix(.06, .02, p), -np.cos(a), np.sin(a)), elbow=8, pole=V(1, 0, -.6))
        P.straight(s, 0, m(IN, s))
        P.close(s, .0145)
        P.weight(s)


@move('upright-row', 30, 4)
def _(P, p):
    r = P.rig
    P.stand(4, 2, 0, width=.15, out=12)
    x = .15
    z = .15
    for _ in range(3):
        y = P.hang(x, z)
        z = P.ahead(y) + .02
    lo, hi = V(0, y, z), P.on('chest', V(0, 1.30, r.front(1.27) + .03))
    at = mix(hi, lo, p)
    at[2] = max(at[2], mix(hi[2], lo[2], p))
    for s in SIDES:
        P.grip(s, at + V(SG[s] * x, 0, 0), m(IN, s), .0135, pole=mix(V(1, .75, .10), V(1, 0, -.2), p), wrist=0)
    P.bar()


@move('reverse-pec-deck', 148, 10)
def _(P, p):
    r = P.rig
    top = seat_top(P)
    sitting(P, top, 0, 4, neck=0)
    cushion(P, V(0, top, .06), 90, .36, .36)
    post(P, (0, .06), top - .05, .03)
    feet_bar(P, .06, .5)
    feet(P, .24, P.p['shin_l'][2] + r.len['thigh_l'] * .90, 18)
    R = P.R['chest']
    face = P.on('chest', V(0, 1.18, r.front(1.27) + .004))
    P.prop(('pad', .52, .24, .07), face, R @ rot(Y, 180))
    a = np.radians(mix(84, -8, p))
    pivot = P.on('chest', V(0, 1.86, r.J['arm_l'][2] + .02))
    for s in SIDES:
        P.arm(s, d=V(np.cos(a), -.02, np.sin(a)), elbow=12, pole=V(.5, -.2, -1))
        P.straight(s, 0, Y)
        P.close(s, .016)
        at, k = P.held(s, .016)
        P.prop(('tube', .016, .16), at - V(0, .08, 0))
        strut(P, at + V(0, .06, 0), V(at[0], pivot[1], at[2]))
        strut(P, V(at[0], pivot[1], at[2]), pivot)
    strut(P, pivot, V(0, pivot[1], face[2] + .20))
    strut(P, V(0, pivot[1], face[2] + .20), V(0, P.floor + .02, face[2] + .20), .022)


@move('face-pull', 138, 8)
def _(P, p):
    r = P.rig
    stagger(P, .15, 10, mix(2, -4, p), width=.14)
    wheel = V(0, floor(P, 1.66), 1.35)
    sh = P.p['arm_l'].copy()
    ear = P.on('head', r.J['head'] + V(.205, .035, .06))
    far = V(.075, sh[1] + .05, sh[2] + r.len['arm_l'] + r.len['fore_l'] + .06)
    at = mix(far, ear, p) + V(.05, 0, 0) * np.sin(np.pi * p)
    for s in SIDES:
        P.grip(s, m(at, s), m(unit(mix(V(-.2, 1, -.2), V(-.3, .35, -1), p)), s), .0125, pole=V(1, mix(-.5, .10, p), mix(-.4, -.35, p)))
    P.rope(mix(V(0, far[1] + .02, far[2] + .12), V(0, ear[1] + .02, ear[2] + .17), p), wheel)
    pulley(P, wheel)


@move('cable-external-rotation', 148, 8)
def _(P, p):
    P.stand(3, 1, 0, width=.14, out=12)
    a = np.radians(mix(-62, 48, p))
    f = V(np.sin(a), 0, np.cos(a))
    P.arm('_l', d=V(.13, -1, .02), elbow=90, pole=-f)
    P.straight('_l', 0, Y)
    P.close('_l', .0155)
    w = V(-1.05, P.p['hand_l'][1], .42)
    P.cable('_l', w)
    pulley(P, w)
    hand_on_hip(P, '_r')


# ---------------------------------------------------------------- back
@move('lat-pulldown', 150, 6)
def _(P, p):
    r = P.rig
    top = seat_top(P)
    sitting(P, top, 0, mix(-2, -16, p), neck=mix(-4, 2, p))
    cushion(P, V(0, top, .08), 90, .38, .36)
    post(P, (0, .06), top - .05, .03)
    feet_bar(P, .06, .5)
    feet(P, .20, P.p['shin_l'][2] + r.len['thigh_l'] * .94, 10)
    knee = (P.p['shin_l'] + P.p['shin_r']) / 2
    P.prop(('roll', .05, .46), V(0, top + r.under * 2 + .055, knee[2] - .13))
    post(P, (0, knee[2] + .16), top + r.under * 2 + .06, .024)
    x = .38
    sh = (P.p['arm_l'] + P.p['arm_r']) / 2
    def bend(h):
        P.grip('_l', V(x, sh[1] + h, sh[2] + .10), IN, .0135, pole=V(1, -.6, 0))
        return P.angles()['l']['elbow']
    hi = V(0, sh[1] + find(P, 'pulldown', bend, .3, .75, 6), sh[2] + .10)
    lo = P.on('chest', V(0, 1.355, r.front(1.35) + .03))
    at = mix(hi, lo, p)
    at[2] = max(at[2], mix(at[2], P.on('head', r.J['head'] + V(0, .05, .19))[2], np.sin(np.pi * np.clip(p, 0, 1)) ** .7))
    for s in SIDES:
        P.grip(s, at + V(SG[s] * x, 0, 0), m(IN, s), .0135, pole=V(1, -1, mix(.1, -.3, p)))
    P.prop('latbar', at)
    w = V(0, floor(P, 2.62), at[2] * 0 + hi[2])
    P.line(('cable', .004), at, w)


@move('straight-arm-pulldown', 128, 8)
def _(P, p):
    P.stand(14, 24, 0, width=.14, out=10, neck=-14)
    for s in SIDES:
        a = np.radians(mix(118, 41, p))
        P.arm(s, d=V(.02, -np.cos(a), np.sin(a)), elbow=10, pole=V(1, 0, -.5))
        P.straight(s, 0, m(IN, s))
        P.close(s, .0135)
    P.bar(('roll', .0135, .62))
    a, b = P.held('_l', .0135)[0], P.held('_r', .0135)[0]
    w = V(0, floor(P, 2.15), 1.15)
    P.line(('cable', .004), (a + b) / 2, w)
    pulley(P, w, 2.2)


@move('barbell-row', 126, 14)
def _(P, p):
    hinge(P, 1, 30, 54, 4, grip=.30, pull=p + 1e-6, belly=1.075, neck=-24)


def prone_on_bench(P, tip, hip=.90, back=-.20):
    """face down on a bench tipped `tip` from upright, the feet on the floor behind"""
    r = P.rig
    P.trunk(at=V(0, floor(P, hip), 0), pitch=tip, neck=-12)
    R = P.R['pelvis']
    deep = r.front(1.27) - r.J['pelvis'][2] + .004
    P.prop(('pad', .84, .25, .07), P.p['pelvis'] + R @ V(0, .20, deep), R @ rot(Y, 180))
    a = P.p['pelvis'] + R @ V(0, .42, deep + .06)
    b = P.p['pelvis'] + R @ V(0, -.06, deep + .06)
    for q in (a, b):
        P.prop(('tube', .024, round(max(.06, q[1] - P.floor), 2)), V(0, P.floor, q[2]))
        feet_bar(P, q[2])
    for s in SIDES:
        P.leg_to(s, P.ankle_at(s, V(SG[s] * .20, P.floor, back - .16), 34, 8), V(.2, 0, 1), dict(out=8, heel=34))


@move('chest-supported-row', 130, 14)
def _(P, p):
    prone_on_bench(P, 52)
    for s in SIDES:
        sh = P.p['arm' + s]
        lo = V(sh[0] + SG[s] * .03, sh[1] - P.rig.len['arm_l'] - P.rig.len['fore_l'] - .055, sh[2] + .02)
        hi = P.on('spine2', m(V(.255, 1.13, P.rig.front(1.2) - .06), s))
        P.grip(s, mix(lo, hi, p), FWD, .0145, pole=V(.55, .6, -1))
        P.weight(s)


@move('seated-cable-row', 132, 12)
def _(P, p):
    r = P.rig
    top = floor(P, .34)
    sitting(P, top, 0, mix(16, -6, p), flex=mix(14, 0, p), neck=mix(-16, 0, p))
    cushion(P, V(0, top, .02), 90, .62, .32)
    post(P, (0, .02), top - .05, .03)
    feet_bar(P, .02, .5)
    z = .02 + r.len['thigh_l'] + r.len['shin_l'] * .86
    for s in SIDES:
        P.leg_to(s, V(SG[s] * .13, floor(P, .30), z), V(.12, 1, 0), dict(fwd=unit(m(V(.12, .92, .30), s)), up=V(0, .30, -.92)))
    P.prop(('pad', .42, .46, .04), V(0, floor(P, .32), z + r.ankle * .98), rot(X, 18) @ rot(Y, 180))
    belly = P.on('spine2', V(0, 1.12, r.front(1.12) + .055))
    sh = (P.p['arm_l'] + P.p['arm_r']) / 2
    far = V(0, belly[1] + .06, sh[2] + (r.len['arm_l'] + r.len['fore_l']) * .97)
    at = mix(far, belly, p)
    for s in SIDES:
        P.grip(s, at + V(SG[s] * .052, 0, 0), Y, .0145, pole=V(.35, -.6, -1), reach=mix(8, -6, p))
        P.prop(('tube', .0145, .13), at + V(SG[s] * .052, -.065, 0))
        strut(P, at + V(SG[s] * .052, .055, 0), at + V(0, .0, .12), .006)
        strut(P, at + V(SG[s] * .052, -.055, 0), at + V(0, .0, .12), .006)
    w = V(0, floor(P, .62), 1.75)
    P.line(('cable', .004), at + V(0, 0, .12), w)
    pulley(P, w, 1.2)


@move('single-arm-dumbbell-row', 118, 18)
def _(P, p):
    r = P.rig
    top = floor(P, .42)
    P.trunk(at=V(0, top + r.len['thigh_r'] + .062, 0), pitch=78, flex=5, neck=-22)
    bench(P, top, -.36, .74)
    # the right knee and shin on the bench, the left foot on the floor
    knee = V(-.08, top + .045, P.p['thigh_r'][2] - .02)
    d = unit(knee - P.p['thigh_r'])
    P._limb('thigh_r', 'shin_r', P.p['thigh_r'], P.p['thigh_r'] + d * r.len['thigh_r'], P.p['thigh_r'] + d * r.len['thigh_r'] + V(0, .0, -1) * r.len['shin_r'], X)
    P.p['foot_r'] = P.p['shin_r'] + V(0, 0, -1) * r.len['shin_r']
    P.ankle('_r', -62)
    P.leg_to('_l', V(.27, P.floor + r.ankle, -.06), V(.2, 0, 1), dict(out=10))
    P.palm_on('_r', V(P.p['arm_r'][0] + .02, top, P.p['arm_r'][2] + .02), Y, V(.1, 0, 1), pole=V(.4, 0, -1))
    sh = P.p['arm_l']
    hi = P.on('spine2', V(.245, 1.09, r.front(1.2) - .10))
    def bend(h):
        P.grip('_l', V(sh[0] + .045, sh[1] - h, sh[2] + .02), FWD, .0145, pole=V(.25, .6, -1))
        return P.angles()['l']['elbow']
    lo = V(sh[0] + .045, sh[1] - find(P, 'row', bend, .35, .66, 9), sh[2] + .02)
    P.grip('_l', mix(lo, hi, p), FWD, .0145, pole=V(.25, .6, -1))
    P.weight('_l')


@move('barbell-shrug', 140, 8)
def _(P, p):
    hinge(P, 0, 0, 0, 0, grip=.27, shrug=20 * p)


@move('prone-y-raise', 140, 16)
def _(P, p):
    prone_on_bench(P, 56)
    R = P.R['chest']
    for s in SIDES:
        lo, hi = R.T @ V(0, -1, 0), unit(V(.55, .84, -.06))
        P.arm(s, d=unit(mix(lo + V(.08, 0, 0), hi, p) + V(.25, 0, 0) * np.sin(np.pi * p)), elbow=6, pole=mix(R.T @ V(.6, 0, -1), V(.8, -.5, 0), p))
        P.straight(s, 0, mix(V(0, 0, 1), R @ m(V(.1, 0, -1), s), p))
        P.close(s, .0145)
        P.weight(s)


@move('back-extension', 108, 12)
def _(P, p):
    r = P.rig
    line = 46
    leg = V(0, -np.cos(np.radians(line)), -np.sin(np.radians(line)))
    P.trunk(at=V(0, floor(P, .92), 0), pitch=mix(118, line - 2, p), flex=mix(20, 0, p), neck=mix(0, -6, p))
    for s in SIDES:
        P.leg(s, d=leg + V(.06, 0, 0), knee=2, base=None, ankle=0)
    arms_crossed(P)
    R = euler(line)
    hip = P.p['pelvis'] - V(0, 0, 0)
    P.prop(('pad', .30, .34, .09), hip + R @ V(0, -.13, r.thigh_front + .012), R @ rot(Y, 180))
    a = hip + R @ V(0, -.13, r.thigh_front + .08)
    P.prop(('tube', .026, round(a[1] - P.floor, 2)), V(0, P.floor, a[2]))
    feet_bar(P, a[2], .5)
    f = (P.p['foot_l'] + P.p['foot_r']) / 2
    P.prop(('roll', .05, .44), f + R @ V(0, .09, -.10))
    P.prop(('pad', .34, .44, .03), f + R @ V(0, -r.ankle - .002, .05), R @ rot(X, -90))
    strut(P, f + R @ V(0, -.13, .06), V(0, P.floor + .03, a[2]), .02)
    strut(P, V(0, P.floor + .03, a[2]), V(0, P.floor + .03, f[2] - .05), .02)


# ---------------------------------------------------------------- arms
def curl_standing(P, p, k, mesh, top=136):
    P.stand(4, 1, 0, width=.15, out=12)
    for s in SIDES:
        P.arm(s, d=V(.07, -1, mix(-.02, .12, p)), elbow=mix(4, top, p), pole=V(.12, 0, -1))
        P.straight(s, 0, m(OUT, s) if k is None else P.folds(s))
        P.close(s, .0145)
    if mesh == 'dumbbell':
        weights(P)
    else:
        P.bar(mesh)


@move('barbell-curl', 34, 5)
def _(P, p):
    curl_standing(P, p, None, 'barbell')


@move('hammer-curl', 34, 5)
def _(P, p):
    curl_standing(P, p, 'folds', 'dumbbell')


@move('incline-dumbbell-curl', 58, 8)
def _(P, p):
    r = P.rig
    top = floor(P, .43)
    P.trunk(at=V(0, 0, 0), pitch=-42, neck=8)
    P.move(V(0, top + r.under + .02 - P.on('pelvis', r.J['thigh_l'])[1], 0))
    back_pad(P, 42)
    seat(P, top, P.p['pelvis'][2] + .10, .30, .30)
    feet(P, .25, P.p['pelvis'][2] + .42, 14)
    for s in SIDES:
        P.arm(s, d=V(.10, -1, mix(-.03, .05, p)), elbow=mix(4, 128, p), pole=V(.12, 0, -1), base=None)
        P.straight(s, 0, m(OUT, s))
        P.close(s, .0145)
        P.weight(s)


@move('preacher-curl', 52, 8)
def _(P, p):
    r = P.rig
    top = seat_top(P)
    sitting(P, top, 0, 12, flex=6, neck=-4)
    cushion(P, V(0, top, .02), 90, .34, .34)
    post(P, (0, .02), top - .05, .03)
    feet_bar(P, .02, .5)
    feet(P, .24, P.p['shin_l'][2] + r.len['thigh_l'] * .86, 14)
    d = unit(V(-.10, -.74, .70))
    for s in SIDES:
        P.arm(s, d=d, elbow=mix(8, 128, p), pole=V(.05, -.7, -.7), base=None)
        P.straight(s, 0, m(OUT, s))
        P.close(s, .013)
    P.bar('ezbar', twist=mix(V(0, .7, .7), V(0, .9, -.4), p))
    a = (P.p['arm_l'] + P.p['arm_r']) / 2
    e = (P.p['fore_l'] + P.p['fore_r']) / 2
    u = unit(a - e)
    n = np.cross(X, u)
    n = n if n[1] > 0 else -n
    thick = .062 if r.key == 'clay' else .05
    R = np.stack([np.cross(u, n), u, n], 1)
    mid = mix(e, a, .32) - n * thick
    P.prop(('pad', .34, .52, .07), mid, R)
    post(P, (0, mid[2] + .03), mid[1] - .08, .026)
    feet_bar(P, mid[2] + .03, .5)


@move('rope-pushdown', 112, 6)
def _(P, p):
    r = P.rig
    P.stand(8, 10, 0, width=.13, out=10, neck=-6)
    for s in SIDES:
        P.arm(s, d=V(.05, -1, .42), elbow=mix(98, 3, p), pole=V(.1, 0, -1))
        P.straight(s, 0, P.folds(s) + m(V(mix(-.2, .35, p), 0, 0), s))
        P.close(s, .0125)
    a, b = P.held('_l', .0125)[0], P.held('_r', .0125)[0]
    c = (a + b) / 2
    w = V(0, floor(P, 2.12), .62)
    hook = c + unit(w - c) * mix(.15, .12, p)
    P.rope(hook, w)
    pulley(P, w, 2.2)


@move('overhead-cable-extension', 64, 5)
def _(P, p):
    stagger(P, .22, 14, 20, neck=-14, flex=2)
    for s in SIDES:
        P.arm(s, d=V(.10, 1, .22), elbow=mix(98, 4, p), pole=V(.12, .3, 1))
        P.straight(s, 0, P.folds(s))
        P.close(s, .0125)
    a, b = P.held('_l', .0125)[0], P.held('_r', .0125)[0]
    c = (a + b) / 2
    w = V(0, floor(P, 1.35), -1.25)
    P.rope(c + unit(w - c) * .15, w)
    pulley(P, w)


@move('skull-crusher', 58, 16)
def _(P, p):
    top = floor(P, .43)
    lying(P, top, neck=6)
    bench(P, top, -.84, .16)
    feet(P, .27, .40, 16)
    for s in SIDES:
        P.arm(s, d=V(-.12, 1, -.20), elbow=mix(112, 4, p), pole=V(.1, .2, 1), base=None)
        P.straight(s, 0, m(IN, s))
        P.close(s, .013)
    P.bar('ezbar')


def forearms_on_thighs(P):
    r = P.rig
    top = floor(P, .43)
    sitting(P, top, 0, 26, flex=18, neck=-14)
    bench(P, top, -.42, .30, .30)
    feet(P, .20, P.p['shin_l'][2] + r.len['thigh_l'] * .94, 8)
    for s in SIDES:
        kn, hp = P.p['shin' + s], P.p['thigh' + s]
        d = unit(kn - hp)
        P.arm_to(s, kn + d * .055 + V(-SG[s] * .01, r.thigh_front * .62, 0), V(.35, -.6, -1))


def hands_focus(rad, up=0.0, fwd=0.0):
    return lambda P: ((P.p['hand_l'] + P.p['hand_r']) / 2 + V(0, up, fwd), rad)


@move('wrist-curl', 40, 16, focus=hands_focus(.33, .06, -.10))
def _(P, p):
    forearms_on_thighs(P)
    for s in SIDES:
        P.straight(s, mix(48, -52, p), m(V(1, .22, 0), s))
        P.close(s, .0145)
        P.weight(s)


@move('reverse-wrist-curl', 40, 16, focus=hands_focus(.33, .06, -.10))
def _(P, p):
    forearms_on_thighs(P)
    for s in SIDES:
        P.straight(s, mix(-50, 48, p), m(IN, s))
        P.close(s, .0145)
        P.weight(s)


@move('dumbbell-pronation-supination', 40, 16, focus=lambda P: (P.p['hand_l'] + V(-.10, .06, -.08), .33))
def _(P, p):
    forearms_on_thighs(P)
    f = unit(P.p['hand_l'] - P.p['fore_l'])
    # from the palm up, over the upright thumb, to the palm down
    side = flat(V(1, 0, 0), f)
    a = np.radians(mix(8, 172, p))
    P.straight('_l', 0, side * np.cos(a) + flat(Y, f) * np.sin(a))
    P.close('_l', .0145)
    P.weight('_l')
    P.arm_to('_r', P.p['shin_r'] + V(.02, P.rig.thigh_front * .75, -.10), V(.6, 0, -1))
    P.straight('_r', 10, V(1, .2, 0))
    P.curl('_r', 25, 25, 15)


# ---------------------------------------------------------------- grip and fingers
def gait(P, u, stride=.27, lift=.10, drop=.026):
    """walking on the spot: u is once round (left and right step)"""
    r = P.rig
    def foot(v):
        v = v % 1
        if v < .60:                                          # on the floor, sliding back under the body
            z = mix(stride, -stride, v / .60)
            heel = 32 * ease(np.clip((v - .38) / .22, 0, 1))
            toe = -16 * (1 - ease(np.clip(v / .10, 0, 1)))
            return z, 0, heel + toe
        w = (v - .60) / .40
        z = mix(-stride, stride, ease(w))
        return z, lift * np.sin(np.pi * w) ** 1.3, mix(32, -16, ease(w)) + 14 * np.sin(np.pi * w)
    bob = .012 * np.cos(4 * np.pi * u)
    P.trunk(at=V(0, r.J['pelvis'][1] - drop - bob, 0), pitch=4, yaw=5 * np.sin(2 * np.pi * u + .3) * -1, twist=8 * np.sin(2 * np.pi * u + .3))
    for s, off in (('_l', 0), ('_r', .5)):
        z, y, heel = foot(u + off)
        w = r.J['thigh_l'][0] * 1.02
        if heel >= 0:
            a = P.ankle_at(s, V(SG[s] * w, P.floor + y, z + .13), heel, 6)
        else:
            a = V(SG[s] * w, P.floor + r.ankle + y, z)
        P.leg_to(s, a, V(.08, 0, 1), dict(out=6, heel=heel, toes=heel if heel > 0 and y < .02 else None))


@move('farmers-carry', 38, 5, loop=4)
def _(P, p):
    gait(P, p)
    for s, off in (('_l', 0), ('_r', .5)):
        P.arm(s, d=V(.13, -1, .05 * np.cos(2 * np.pi * (p + off)) * -1), elbow=5, pole=V(.3, 0, -1), base=None)
        P.straight(s, 0, m(FWD, s))
        P.close(s, .0145)
        P.weight(s)


@move('plate-pinch', 34, 5)
def _(P, p):
    P.stand(4, 1, 0, width=.15, out=12)
    for s in SIDES:
        P.arm(s, d=V(.14, -1, .0), elbow=mix(6, 9, p), pole=V(.2, 0, -1))
        P.hand(s, V(SG[s] * .02, -1, .03), FWD)
        P.curl(s, 24, 8, 4)
        a = P.hold_at(s, .0)[0]
        P.thumb(s, [(a * .55, .045, .030), (a * .95, .030, .055), (a * 1.3, .012, .058)])
        d, k, n = P.hand_axes(s)
        c = P.p['hand' + s] + d * (a + .155) + n * .040
        P.prop(('plate', .125, .024), c)


def hand_up(P, k=V(1, .05, .2), elbow=128, d=V(-.06, 1, .10)):
    """standing with the left hand held up in front, its back to the camera, for looking at the fingers"""
    P.stand(3, 0, 0, width=.15, out=12)
    P.arm('_l', d=V(.02, -.80, .60), elbow=elbow, pole=V(.25, -.4, -1))
    P.hand('_l', d, k)
    P.arm('_r', d=V(.12, -1, 0), elbow=12, pole=V(.2, 0, -1))


def tips(P, s):
    J = P.rig.J
    return [P.on(f + '3' + s, J[f + '_tip' + s]) for f in ('thumb', 'index', 'middle', 'ring', 'little')]


def band_round(P, pts, back=.010, r=.0035):
    c = sum(pts) / len(pts)
    q = [a + unit(a - c) * back for a in pts]
    for a, b in zip(q, q[1:] + q[:1]):
        strut(P, a, b, r)


HAND = lambda P: (P.p['hand_l'] + P.hand_axes('_l')[0] * .045, .165)


@move('band-finger-extension', 14, 6, focus=HAND)
def _(P, p):
    hand_up(P)
    P.curl('_l', mix(58, 2, p), mix(34, 3, p), mix(16, 2, p), mix(-5, 13, p))
    a = P.hold_at('_l', 0)[0]
    P.thumb('_l', [mix(V(a * .55, .045, .030), V(a * .50, .062, .012), p), mix(V(a * .90, .036, .070), V(a * .75, .098, .014), p),
                   mix(V(a * 1.5, .004, .126), V(a * 1.15, .158, .014), p)])
    band_round(P, tips(P, '_l'))


@move('band-finger-spread', 14, 6, focus=HAND)
def _(P, p):
    hand_up(P)
    P.curl('_l', 4, 4, 2, mix(-3, 17, p))
    a = P.hold_at('_l', 0)[0]
    P.thumb('_l', [mix(V(a * .60, .050, .012), V(a * .50, .062, .012), p), mix(V(a * 1.0, .062, .014), V(a * .75, .100, .014), p),
                   mix(V(a * 1.6, .074, .014), V(a * 1.10, .155, .014), p)])
    J = P.rig.J
    band_round(P, [P.on(f + '2_l', J[f + '3_l']) for f in ('index', 'middle', 'ring', 'little')])


@move('hand-gripper', -38, 6, focus=lambda P: (P.p['hand_l'] + V(0, .01, -.02), .18))
def _(P, p):
    P.stand(3, 0, 0, width=.15, out=12)
    P.arm('_l', d=V(.10, -.90, .45), elbow=78, pole=V(.3, -.3, -1))
    P.arm('_r', d=V(.12, -1, 0), elbow=12, pole=V(.2, 0, -1))
    f = unit(P.p['hand_l'] - P.p['fore_l'])
    P.hand('_l', f, V(0, 1, 0))
    J, t = P.rig.J, P.rig.digit
    d, k, n = P.hand_axes('_l')
    a, o = P.hold_at('_l', .0095)
    # one handle lies in the palm, the fingers draw the other one to it; the spring sits past the thumb
    P.curl('_l', mix(38, 74, p), mix(56, 84, p), mix(24, 44, p))
    P.thumb('_l', [(a * .50, .058, .022), (a * .72, .078, .044), (a * .95, .070, .066)])
    near = P.p['hand_l'] + d * (a - .020) + n * (o + .002)
    c = sum(P.on(q + '2_l', (J[q + '2_l'] + J[q + '3_l']) / 2) for q in ('index', 'middle', 'ring', 'little')) / 4
    far = c + unit(near - c) * (t + .010)
    top = (near + far) / 2 + k * .085
    for q in (near, far):
        w = flat(q - near, k) if q is far else V(0, 0, 0)
        strut(P, q - k * .062, q + k * .040, .0088)
        strut(P, q + k * .040, top, .0042)
    P.prop('coil', top, between(Z, unit(np.cross(k, far - near))))


# ================================================================ trunk
def kneeling(P, back, z=0, wide=.11, toes=False):
    """on both knees, the thighs leaning back (or, below 0, forward) by `back`; sets the legs under the pelvis as it is"""
    r = P.rig
    a = np.radians(back)
    hip = V(0, P.floor + .058 + r.len['thigh_l'] * np.cos(a), z - r.len['thigh_l'] * np.sin(a))
    P.move(V(0, 1, 1) * (hip - P.on('pelvis', r.J['thigh_l'])))
    for s in SIDES:
        h = P.on('pelvis', r.J['thigh' + s])
        kn = V(SG[s] * wide, 0, z)
        kn[1] = h[1] - np.sqrt(max(.0001, r.len['thigh_l'] ** 2 - (h[0] - kn[0]) ** 2 - (h[2] - z) ** 2))
        end = kn + unit(V(0, .025, -1)) * r.len['shin_l']
        P._limb('thigh' + s, 'shin' + s, h, kn, end, X)
        P.p['foot' + s] = end
        P.ankle(s, 6 if toes else -68)


@move('cable-crunch', 42, 8)
def _(P, p):
    r = P.rig
    P.trunk(at=V(0, 0, 0), pitch=mix(14, 30, p), flex=mix(4, 66, p), neck=mix(0, 26, p), spread=(.34, .36, .30))
    kneeling(P, mix(16, 24, p))
    head = P.on('head', r.J['head'] + V(0, .10, .10))
    up = P.R['head'] @ Y
    for s in SIDES:
        at = P.on('head', r.J['head'] + V(SG[s] * .115, .06, .115))
        P.grip(s, at, P.R['head'] @ m(V(-.1, -1, .15), s), .0125, pole=P.R['chest'] @ V(.8, -.4, .9))
    w = V(0, floor(P, 2.05), .75)
    a, b = P.held('_l', .0125)[0], P.held('_r', .0125)[0]
    c = (a + b) / 2
    P.rope(c + unit(w - c) * .14, w)
    pulley(P, w, 2.15)


def hang_from_bar(P, lean=0, flex=0, pitch=0, **trunk):
    y = bar_up_high(P)
    r = P.rig
    along, out = P.hold_at('_l', .016)
    L = (r.len['arm_l'] + r.len['fore_l']) * .996 + along
    P.trunk(at=V(0, 0, 0), pitch=pitch, flex=flex, **trunk)
    x = .26
    for _ in range(4):
        sh = P.p['arm_l']
        P.carry(V(0, y - np.sqrt(L * L - (x - sh[0]) ** 2), -.02))
        for s in SIDES:
            P.grip(s, V(SG[s] * x, y, 0), m(IN, s), .016, pole=V(1, 0, .35))


@move('hanging-leg-raise', 42, 2)
def _(P, p):
    hang_from_bar(P, pitch=mix(2, -26, p), flex=mix(0, 22, p), neck=mix(0, 6, p))
    for s in SIDES:
        P.leg(s, hip=mix(2, 68, p), out=1, knee=4, ankle=-24)


@move('hanging-knee-raise', 42, 2)
def _(P, p):
    hang_from_bar(P, pitch=mix(2, -24, p), flex=mix(0, 26, p), neck=mix(0, 8, p))
    for s in SIDES:
        P.leg(s, hip=mix(3, 92, p), out=2, knee=mix(6, 104, p), ankle=-18)


def plank_line(P, h, flex=0, neck=-10, heel=76):
    """a straight body from the toes to shoulders h above the floor, face down"""
    r = P.rig
    J = r.J
    ank = P.ankle_at('_l', V(.10, P.floor, -1.02), heel, 0)
    a = np.degrees(np.arcsin(np.clip((P.floor + h - ank[1]) / (J['arm_l'][1] - J['foot_l'][1]), -1, 1)))
    P.trunk(at=V(0, 0, 0), pitch=90 - a, neck=neck, flex=flex)
    for s in SIDES:
        P.leg(s, d=V(.008, -1, 0), knee=1)
    P.move(V(0, 1, 1) * (ank - P.p['foot_l']))
    for s in SIDES:
        P.foot(s, out=0, heel=heel - a * .3, toes=68)


@move('plank', 62, 9)
def _(P, p):
    r = P.rig
    h = r.len['arm_l'] + .050
    plank_line(P, h, flex=mix(2, 4, p))
    P.swell['chest'] = 1 + .012 * p
    for s in SIDES:
        sh = P.p['arm' + s]
        el = V(sh[0], P.floor + .045, sh[2] + .015)
        w = el + V(-SG[s] * .035, -.006, 1) * r.len['fore_l']
        P.arm_to(s, w, V(0, -1, -.45))
        P.hand(s, unit(V(-SG[s] * .05, -.02, 1)), Y)
        P.curl(s, 70, 85, 45, thumb=[(.03, .045, .02), (.055, .05, .045), (.075, .035, .055)])


def on_the_side(P, tilt, x=0, z=0, **trunk):
    """lying or propped on the left side, facing the front of the room, the head to the body's own up; tilt: how far the
    line of the body climbs toward the head"""
    P.trunk(at=V(x, 0, z), base=rot(Z, -(90 - tilt)), **trunk)


def side_support(P, tilt, top=None):
    """on the left forearm and the feet"""
    r = P.rig
    P.arm('_l', d=P.R['chest'].T @ V(0, -1, .02), elbow=90, pole=P.R['chest'].T @ V(0, 0, -1), reach=-4)
    el = P.p['fore_l']
    P.move(V(0, P.floor + .046 - el[1], 0))
    P.hand('_l', V(0, 0, 1), V(0, 1, 0))
    P.curl('_l', 70, 85, 45, thumb=[(.03, .045, .02), (.055, .05, .045), (.075, .035, .055)])


@move('side-plank', 14, 9)
def _(P, p):
    side_plank(P, 0, p)


def side_plank(P, lift, p=0):
    def line(tilt):                                          # how high the lower foot's edge is
        on_the_side(P, tilt, side=1 * p, neck=2)
        for s in SIDES:
            P.leg(s, d=V(-.055 if s == '_l' else -.02 + np.tan(np.radians(lift)), -1, .0), knee=1, ankle=6)
        side_support(P, tilt)
        return P.p['foot_l'][1] - P.floor
    line(find(P, 'side plank', line, 4, 24, .052))
    P.swell['chest'] = 1 + .010 * p
    hand_on_hip(P, '_r')


@move('side-plank-hip-abduction', 164, 10)
def _(P, p):
    side_plank(P, 30 * p)


@move('pallof-press', 34, 6)
def _(P, p):
    r = P.rig
    P.stand(14, 4, 0, width=.20, out=12)
    near = P.on('chest', V(0, 1.235, r.front(1.235) + .075))
    sh = (P.p['arm_l'] + P.p['arm_r']) / 2
    far = V(0, sh[1] - .06, sh[2] + (r.len['arm_l'] + r.len['fore_l']) * .93)
    at = mix(near, far, p)
    # both hands on one upright handle, the left above the right
    for s, y in (('_l', .042), ('_r', -.042)):
        P.grip(s, at + V(0, y, 0), Y, .0145, pole=V(1, -.55, -.35))
    P.prop(('tube', .0145, .20), at - V(0, .10, 0))
    w = V(-1.05, at[1], .30)
    P.line(('cable', .004), at, w)
    pulley(P, w)


@move('ab-wheel-rollout', 64, 9)
def _(P, p):
    r = P.rig
    P.trunk(at=V(0, 0, 0), pitch=mix(64, 79, p), flex=mix(26, 8, p), neck=-10)
    kneeling(P, mix(-4, -50, p), wide=.10)
    along, out = P.hold_at('_l', .0145)
    L = (r.len['arm_l'] + r.len['fore_l']) * .99 + along * .8
    y = P.floor + .093
    sh = P.p['arm_l']
    z = sh[2] + np.sqrt(max(.0004, L * L - (sh[1] - y) ** 2 - .01)) * mix(1, 1, p)
    for s in SIDES:
        P.grip(s, V(SG[s] * .105, y, z), m(IN, s), .0145, pole=V(1, .6, -.4), wrist=10)
    P.prop('wheel', V(0, y, z), rot(X, z / .092 * 57.3))


def arm_on_floor(P, s):
    """lying on the back: the arm at the side, the palm down on the floor"""
    r, sh = P.rig, P.p['arm' + s]
    L = (r.len['arm_l'] + r.len['fore_l']) * .985
    y = P.floor + r.palm * 1.9
    x = SG[s] * (abs(sh[0]) + L * .24)
    w = V(x, y, sh[2] + np.sqrt(L * L - (sh[1] - y) ** 2 - (L * .24) ** 2))
    P.arm_to(s, w, V(1, -.1, 0))
    f = unit((P.p['hand' + s] - P.p['fore' + s]) * V(1, 0, 1))
    P.hand(s, f, m(V(-1, 0, 0), s))
    P.curl(s, 4, 6, 3, 3)


@move('dead-bug', 62, 16)
def _(P, p):
    r = P.rig
    lying(P, P.floor, neck=8)
    P.leg('_r', hip=90, out=3, knee=90, ankle=4)
    P.leg('_l', hip=mix(90, 12, p), out=3, knee=mix(90, 8, p), ankle=mix(4, -10, p))
    P.arm('_l', d=V(.04, .02, 1), elbow=4, pole=V(1, 0, 0))
    P.arm('_r', d=mix(V(.04, .02, 1), V(.10, 1, .22), p), elbow=4, pole=V(1, 0, 0))
    for s in SIDES:
        P.straight(s)
        P.curl(s, 6, 8, 5, 3)


@move('lying-leg-raise', 58, 22)
def _(P, p):
    lying(P, P.floor, neck=6)
    a = mix(6, 88, p)
    for s in SIDES:
        P.leg(s, hip=a, out=1, knee=3, ankle=-16)
        arm_on_floor(P, s)


@move('pelvic-floor-contraction', 58, 14)
def _(P, p):
    lying(P, P.floor, neck=6, flex=1.5 * p)
    P.swell['spine2'] = 1 + .012 * (1 - p)
    r = P.rig
    feet_by_hips(P, 66, .13)
    for s in SIDES:
        arm_on_floor(P, s)


def feet_by_hips(P, knee, x, out=6, heel=0):
    """lying: the feet flat on the floor with the knees up"""
    r = P.rig
    la, lb = r.len['thigh_l'], r.len['shin_l']
    D = np.sqrt(la * la + lb * lb + 2 * la * lb * np.cos(np.radians(180 - knee)))
    h = P.p['thigh_l']
    y = P.floor + r.ankle
    z = h[2] + np.sqrt(max(.01, D * D - (h[1] - y) ** 2 - (h[0] - x) ** 2))
    for s in SIDES:
        P.leg_to(s, V(SG[s] * x, y, z), V(.05, 1, .2), dict(out=out))


@move('bird-dog', 104, 16)
def _(P, p):
    r = P.rig
    P.trunk(at=V(0, 0, 0), pitch=84, flex=2, neck=-12)
    kneeling(P, 0, wide=.09)
    q = ease(p)
    d = V(0, -np.cos(np.pi / 2 * q ** .8), -np.sin(np.pi / 2 * q ** .8))
    P.leg('_l', d=d, knee=mix(88, 3, q), base=None, ankle=mix(-66, -12, q ** 3))
    for s in SIDES:
        sh = P.p['arm' + s]
        P.palm_on(s, V(sh[0], P.floor, sh[2] + .02), Y, V(.05, 0, 1), pole=V(1, 0, -.4))
    w0, d0, k0 = P.p['hand_r'].copy(), *P.hand_axes('_r')[:2]
    sh = P.p['arm_r']
    f = unit(V(-.05, .02, 1))
    far = sh + f * (r.len['arm_l'] + r.len['fore_l']) * .995
    a = np.radians(90 * q)
    up = sh[1] - w0[1]
    w = V(mix(w0[0], far[0], q), w0[1] + (far[1] - w0[1]) * q ** 1.0 + .10 * np.sin(np.pi * q), mix(w0[2], far[2], np.sin(a)))
    reach = w - sh
    if np.linalg.norm(reach) > np.linalg.norm(far - sh):
        w = sh + unit(reach) * np.linalg.norm(far - sh)
    P.arm_to('_r', w, V(1, -.5 * (1 - q) - .3, -.4 * (1 - q)))
    P.hand('_r', mix(d0, f, q), mix(k0, V(.25, 1, 0), q))
    a0 = r.F0['hand_r'].T @ (r.J['middle1_r'] - r.J['hand_r'])
    P.curl('_r', mix(2, 5, q), mix(4, 8, q), mix(2, 4, q), mix(6, 2, q))
    P.thumb('_r', [(a0[0] * .55, .062, .004), (a0[0] * .85, .085, .006), (a0[0] * 1.1, .10, .008)])


# ---------------------------------------------------------------- the shoulder blade
@move('push-up-plus', 62, 10)
def _(P, p):
    r = P.rig
    a, b = np.clip(p / .72, 0, 1), np.clip((p - .72) / .28, 0, 1)
    b = ease(b)
    def top(reach, flex):                                    # the chest's height for nearly straight arms
        def bend(h):
            pushing_up(P, 0, .26, reach=reach, height=lambda hi, lo: hi + h, flex=flex)
            return min(P.angles()[q]['elbow'] for q in 'lr')
        return find(P, 'plus%g' % reach, bend, -.08, .24, 6)
    x0, x1 = top(-8, 0), top(20, 14)
    pushing_up(P, 0, .26, reach=mix(-8, 20, b), height=lambda hi, lo: mix(lo + .025, hi + mix(x0, x1, b), ease(a)), flex=14 * b)


@move('serratus-punch', 80, 24)
def _(P, p):
    top = floor(P, .43)
    lying(P, top, neck=6)
    bench(P, top, -.84, .16)
    feet(P, .27, .40, 16)
    P.arm('_l', d=V(-.02, 1, .02), elbow=3, pole=V(1, 0, 0), base=None, reach=mix(-14, 20, p))
    P.straight('_l', 0, IN)
    P.close('_l', .0145)
    P.weight('_l')
    P.arm('_r', d=V(.14, -1, .0), elbow=10, pole=V(1, 0, -.4))
    at = P.on('spine1', V(-.05, 1.05, P.rig.front(1.05) + .045))
    P.arm_to('_r', at, V(1, -.8, .2))
    P.hand('_r', V(1, .05, .15), V(0, 0, -1))
    P.curl('_r', 10, 14, 8, 3)


# ================================================================ legs
@move('front-squat', 40, 6)
def _(P, p):
    r = P.rig
    y = 1.425 if r.key == 'clay' else 1.40
    on = V(0, y, r.J['arm_l'][2] + (.105 if r.key == 'clay' else .085))
    def arms(P):
        C = P.R['chest']
        at = P.on('chest', on)
        for s in SIDES:                                      # crossed on top of the bar, the elbows high
            g = SG[s]
            q = P.on('chest', on + V(g * .015, .035 + (.012 if g > 0 else 0), .060))
            P.arm_to(s, q, V(.75, .10, 1))
            P.hand(s, C @ unit(V(-g, .16, -.30)), C @ V(0, .3, 1) * 1)
            P.hand(s, C @ unit(V(-g, .10, -.25)), C @ V(0, .55, -.8) * -1)
            P.curl(s, 34, 42, 20)
        return at
    P.stand(mix(4, 114, p), mix(2, 20, p), 5 * p, width=.24, out=24, knees=32, load=.55, arms=arms, neck=mix(0, -10, p))
    P.prop('barbell', P.on('chest', on), P.R['chest'])


@move('leg-press', 66, 8)
def _(P, p):
    r = P.rig
    top = floor(P, .40)
    P.trunk(at=V(0, 0, 0), pitch=-52, neck=14)
    P.move(V(0, top + r.under + .02 - P.on('pelvis', r.J['thigh_l'])[1], 0))
    back_pad(P, 52, .84, .34)
    cushion(P, V(0, top, P.p['pelvis'][2] + .10), 68, .28, .36)
    u = unit(V(0, 1, 1.05))
    hip = (P.p['thigh_l'] + P.p['thigh_r']) / 2
    la, lb = r.len['thigh_l'], r.len['shin_l']
    k = np.radians(mix(98, 10, p))
    D = np.sqrt(la * la + lb * lb + 2 * la * lb * np.cos(k))
    foot = hip + u * D * .995 + np.cross(X, u) * -.03
    up = -np.cross(u, X)
    up = up if up[1] > 0 else -up
    for s in SIDES:
        a = foot + V(SG[s] * .15, 0, 0)
        P.leg_to(s, a, V(.25, 1, -.2), dict(fwd=unit(up + m(V(.18, 0, 0), s)), up=-u))
        P.arm(s, d=V(.20, -1, .05), elbow=20, pole=V(.3, 0, -1))
        P.straight(s, 0, m(FWD, s))
        P.close(s, .016)
        at, kk = P.held(s, .016)
        P.prop(('tube', .015, .16), at - kk * .08, between(Y, kk))
    c = foot + u * (r.ankle + .004) + up * .05
    R = np.stack([X, up, np.cross(X, up)], 1)
    P.prop(('pad', .44, .56, .05), c, R if R[:, 2] @ u < 0 else R @ rot(Y, 180))
    for x in (-.24, .24):
        a = hip + u * .18 + V(x, 0, 0) - up * .22
        P.line(('cable', .016), a, a + u * .95)
        P.props[-1] = P.props[-1][:4] + (True,)
        P.prop(('tube', .02, round(a[1] - P.floor, 2)), V(x, P.floor, a[2]))


@move('bulgarian-split-squat', 52, 6)
def _(P, p):
    r = P.rig
    q = 1 - p
    top = floor(P, .40)
    knee = mix(12, 104, q)
    la, lb, k = r.len['thigh_l'], r.len['shin_l'], np.radians(knee)
    D = np.sqrt(la * la + lb * lb + 2 * la * lb * np.cos(k))
    P.trunk(at=V(0, 0, mix(-.10, -.18, q)), pitch=mix(6, 24, q), neck=-10 * q)
    h = P.on('pelvis', r.J['thigh_l'])
    front = V(.105, P.floor + r.ankle, .16)
    P.move(V(0, front[1] + np.sqrt(D * D - (h[0] - .105) ** 2 - (h[2] - .16) ** 2) - h[1], 0))
    P.leg_to('_l', front, V(.10, 0, 1), dict(out=6))
    back = V(-.10, top + .055, -.70)
    P.leg_to('_r', back, V(.05, -.6, 1), dict(fwd=V(0, -.28, -1), up=V(0, -1, .28)))
    bench_across(P, top, -.76)
    arms_hang(P)
    weights(P)


def bench_across(P, top, z, w=.95, d=.28):
    """a bench seen across the room"""
    P.prop(('pad', w, d, .07), V(0, top, z), rot(Y, 90) @ rot(X, -90))
    for x in (-w / 2 + .14, w / 2 - .14):
        P.prop(('tube', .024, round(top - .05 - P.floor, 2)), V(x, P.floor, z))
        P.prop(('tube', .02, .34), V(x, P.floor + .02, z - .17), rot(X, 90))


def arms_hang(P, out=.10, elbow=5):
    for s in SIDES:
        P.arm(s, d=V(out, -1, .02), elbow=elbow, pole=V(.3, 0, -1), base=None)
        P.straight(s, 0, m(FWD, s))
        P.close(s, .0145)


@move('walking-lunge', 52, 6, loop=1)
def _(P, u):
    """step forward and sink, then bring the back foot up beside the front one; the floor slides back under the body"""
    r = P.rig
    step = .74
    a = np.clip(u / .5, 0, 1)                                # out and down
    b = np.clip((u - .5) / .5, 0, 1)                         # up and together
    down = np.sin(np.pi * ease(np.clip((u - .12) / .82, 0, 1))) ** 1.15
    ez = lambda x: ease(np.clip(x, 0, 1))
    zf = step * ez(a / .62)                                  # the stepping foot
    zb = step * ez((b - .18) / .72)                          # the foot that follows
    body = step * mix(ez(u / .52) * .52, 1, ez((u - .52) / .46))
    yf = .11 * np.sin(np.pi * np.clip(a / .62, 0, 1))
    yb = .10 * np.sin(np.pi * np.clip((b - .18) / .72, 0, 1))
    heelb = 62 * ez((a - .25) / .6) * (1 - ez((b - .35) / .6))
    full = r.J['pelvis'][1] - .026
    y = mix(full, P.floor + .565, down)
    P.trunk(at=V(0, y, body), pitch=mix(2, 8, down))
    w = r.J['thigh_l'][0]
    P.leg_to('_l', V(w, P.floor + r.ankle + yf, zf), V(.08, 0, 1), dict(out=6, heel=-14 * np.sin(np.pi * np.clip(a / .62, 0, 1)) if yf > 0 else 0))
    ball = V(-w, P.floor + yb, zb + .13)
    P.leg_to('_r', P.ankle_at('_r', ball, heelb, 6), V(.05, -.4, 1), dict(out=6, heel=heelb))
    arms_hang(P)
    weights(P)
    slide = V(0, 0, -step * u)
    P.move(slide - V(0, 0, 0))
    P.props = [(n, at + slide, R, st, f) for n, at, R, st, f in P.props]


@move('step-up', 66, 6)
def _(P, p):
    r = P.rig
    h = .38
    top = floor(P, h)
    P.prop(('box', .56, h, .40), V(0, P.floor, .26))
    q = ease(p)
    up = V(.10, top + r.ankle, .24)
    la, lb = r.len['thigh_l'], r.len['shin_l']
    # the back leg pushes off nearly straight, the front one takes over and stands up
    lo, hi = V(-.10, P.floor, -.10), V(-.10, top, .24 + .13)
    back = P.ankle_at('_r', lo, 26, 6)
    P.trunk(at=V(mix(0, .015, p), 0, mix(-.13, .265, q)), pitch=mix(18, 3, p), neck=mix(-8, 0, p))
    hr = P.on('pelvis', r.J['thigh_r'])
    y0 = back[1] + np.sqrt(((la + lb) * .985) ** 2 - (hr[0] - back[0]) ** 2 - (-.13 + hr[2] - P.p['pelvis'][2] - back[2]) ** 2) - (hr[1] - P.p['pelvis'][1])
    hl = P.on('pelvis', r.J['thigh_l'])
    y1 = up[1] + (la + lb) * .9985 - (hl[1] - P.p['pelvis'][1])
    P.move(V(0, mix(y0, y1, ease(p) * .5 + p * .5) - P.p['pelvis'][1], 0))
    P.leg_to('_l', up, V(.10, 0, 1), dict(out=6))
    w = ease(np.clip((p - .06) / .94, 0, 1))
    ball = mix(lo, hi, w) + V(0, .10 * np.sin(np.pi * w), -.09 * np.sin(np.pi * w))
    heel = mix(26 + 34 * np.clip(p / .25, 0, 1), 0, w)
    P.leg_to('_r', P.ankle_at('_r', ball, heel, 6), V(.05, 0, 1), dict(out=6, heel=heel))
    arms_hang(P)
    weights(P)


@move('romanian-deadlift', 120, 8)
def _(P, p):
    hinge(P, 1 - p, 22, 66, 8, neck=-16)


@move('good-morning', 120, 8)
def _(P, p):
    squat(P, p, 20, 58, 6)


@move('hip-thrust', 62, 8)
def _(P, p):
    r = P.rig
    top = floor(P, .40)
    bench_across(P, top, -.40)
    pitch = mix(-46, -88, p)
    P.trunk(at=V(0, 0, 0), pitch=pitch, neck=mix(10, 26, p), flex=mix(6, 0, p))
    P.move(V(0, top + .012, -.30) * V(0, 1, 1) - V(0, 1, 1) * P.on('chest', V(0, 1.27, r.back(1.27))))
    knee_at = None
    for s in SIDES:
        P.leg_to(s, V(SG[s] * .17, P.floor + r.ankle, .545), V(.18, 1, .25), dict(out=14))
    lap = P.on('pelvis', V(0, r.J['thigh_l'][1] + .035, r.front(.93, .10) + .022))
    for s in SIDES:
        P.grip(s, lap + V(SG[s] * .30, 0, 0), m(IN, s), .0135, pole=V(1, -.6, -.4))
    P.prop('barbell', lap)
    P.prop(('roll', .034, .34), lap)


@move('kettlebell-swing', 118, 8)
def _(P, p):
    r = P.rig
    q = p
    ang = mix(82, -34, ease(q) * .6 + q * .4)               # the arms, from level in front to back between the legs
    def arms(P):
        sh = (P.p['arm_l'] + P.p['arm_r']) / 2
        a = np.radians(ang)
        L = r.len['arm_l'] + r.len['fore_l'] + .06
        at = sh + V(0, -np.cos(a), np.sin(a)) * L * .955
        for s in SIDES:
            P.grip(s, at + V(SG[s] * .040, 0, 0), m(IN, s), .0155, pole=V(1, 0, -.3))
        return at
    P.stand(mix(4, 36, q), mix(-2, 62, q), 5 * q, width=.24, out=16, load=.18, arms=arms, neck=-22 * q)
    at = arms(P)
    d = unit(at - (P.p['arm_l'] + P.p['arm_r']) / 2)
    P.prop('kettlebell', at, np.stack([X, -d, np.cross(X, -d)], 1))


@move('leg-extension', 58, 8)
def _(P, p):
    leg_machine(P, mix(100, 28, p), front=True, tip=14)


@move('seated-leg-curl', 62, 6)
def _(P, p):
    leg_machine(P, mix(6, 118, p), front=False, tip=10)


def leg_machine(P, k, front, tip):
    r = P.rig
    top = floor(P, .60)
    sitting(P, top, 0, -tip, neck=8)
    for s in SIDES:
        P.leg(s, d=V(.10, 0, 1), knee=k, base=None, ankle=8)
        P.arm(s, lift=-14, out=10, elbow=30)
        P.straight(s, 0, m(FWD, s))
        P.close(s, .016)
        at, kk = P.held(s, .016)
        P.prop(('tube', .015, .16), at - V(0, 0, .08), rot(X, 90))
    cushion(P, V(0, top, .13), 90, .42, .40)
    post(P, (0, .10), top - .05, .03)
    feet_bar(P, .10, .5)
    back_pad(P, tip, .62, .32)
    knee = (P.p['shin_l'] + P.p['shin_r']) / 2
    d = unit((P.p['foot_l'] + P.p['foot_r']) / 2 - knee)
    f = np.cross(d, X)                                       # out of the front of the shin
    f = f * (1 if front else -1)
    roll = knee + d * r.len['shin_l'] * (.84 if front else .88) + f * (.088 if front else .098)
    P.prop(('roll', .045, .46), roll)
    side = V(.29, 0, 0)
    strut(P, knee + side, roll + side, .016)
    P.prop(('tube', .016, .31), roll, rot(Z, -90))
    strut(P, knee + side, V(.29, top - .06, .10), .016)
    if not front:                                            # a pad holds the thighs down
        P.prop(('roll', .045, .46), V(0, top + 2 * r.under + .052, knee[2] - .12))


@move('lying-leg-curl', 64, 12)
def _(P, p):
    r = P.rig
    top = floor(P, .52)
    f = r.front(1.27) - r.J['pelvis'][2]
    P.trunk(at=V(0, top + f + .004, 0), pitch=92, neck=-10)
    bench(P, top, -.42, .62, .30)
    k = mix(4, 122, p)
    for s in SIDES:
        P.leg(s, d=V(.015, -1, .03), knee=k, ankle=4)
        g = SG[s]
        P.grip(s, V(g * .19, top - .06, P.p['arm' + s][2] + .10), FWD, .015, pole=V(1, .25, -.2))
        P.prop(('tube', .015, .16), V(g * .19, top - .06, P.p['arm' + s][2] + .02), rot(X, 90))
    knee = (P.p['shin_l'] + P.p['shin_r']) / 2
    d = unit((P.p['foot_l'] + P.p['foot_r']) / 2 - knee)
    b = np.cross(X, d)                                       # out of the back of the calf
    roll = knee + d * r.len['shin_l'] * .86 + b * .098
    P.prop(('roll', .045, .46), roll)
    side = V(.27, 0, 0)
    strut(P, knee + side, roll + side, .016)
    P.prop(('tube', .016, .29), roll, rot(Z, -90))
    strut(P, knee + side, V(.27, top - .05, -.36), .016)


@move('nordic-curl', 108, 10)
def _(P, p):
    r = P.rig
    a = mix(0, 62, p)
    P.trunk(at=V(0, 0, 0), pitch=a, neck=-6 * p)
    kneeling(P, -a, wide=.10)
    lift = .05
    P.prop(('pad', .50, .40, .05), V(0, P.floor + .0, -.10), rot(X, -90))
    P.move(V(0, 0, 0))
    ank = (P.p['foot_l'] + P.p['foot_r']) / 2
    P.prop(('roll', .05, .44), ank + V(0, .098, .05))
    for x in (-.25, .25):
        strut(P, V(x, ank[1] + .098, ank[2] + .05), V(x, P.floor + .01, ank[2] + .05), .016)
    strut(P, V(-.25, ank[1] + .098, ank[2] + .05), V(.25, ank[1] + .098, ank[2] + .05), .016)
    for s in SIDES:
        c = P.on('chest', V(SG[s] * .17, 1.20, r.front(1.27) + .16))
        c = mix(c, V(SG[s] * .24, max(P.floor + .075, c[1]), c[2] + .10), p)
        P.arm_to(s, c, V(.8, -1, -.6))
        f = P.R['chest'] @ unit(mix(V(-SG[s] * .1, .25, 1), V(-SG[s] * .15, 1, .35), p))
        P.hand(s, f, mix(P.R['chest'] @ V(0, 1, -.2), m(V(-1, 0, 0), s), ease(p)))
        P.curl(s, 12, 16, 8, 3)


def standing_on_one(P, stand='_r', x=.075, knee=3, pitch=0, roll=0, up=0, out=6, z=0, over=.05, **trunk):
    """all the weight on one leg"""
    r = P.rig
    J = r.J
    g = SG[stand]
    la, lb, k = r.len['thigh_l'], r.len['shin_l'], np.radians(knee)
    D = np.sqrt(la * la + lb * lb + 2 * la * lb * np.cos(k))
    P.trunk(at=V(0, 0, z), pitch=pitch, roll=roll, **trunk)
    h = P.on('pelvis', J['thigh' + stand])
    a = V(g * x, P.floor + r.ankle + up, z)
    P.move(V(0, a[1] + np.sqrt(max(.01, D * D - (h[0] - a[0]) ** 2 - (h[2] - a[2]) ** 2)) - h[1], 0))
    P.leg_to(stand, a, V(.10, 0, 1), dict(out=out))


def rest_hand(P, s, x=.42, z=.16, y=1.02):
    """a hand on an upright post beside the body, for balance"""
    at = V(SG[s] * x, floor(P, y), z)
    P.grip(s, at, Y, .018, pole=V(.7, -.5, -1))
    P.prop(('tube', .018, round(y + .16, 2)), V(at[0], P.floor, at[2]))


def strap(P, s, wheel, up=.055, r=.052):
    """a cuff round the ankle and its cable"""
    J = P.rig.J
    c = P.on('shin' + s, J['foot' + s] + V(0, up, 0))
    ax = unit(P.p['shin' + s] - P.p['foot' + s])
    P.prop(('ring', r, .009), c, between(Z, ax))
    w = np.asarray(wheel, float)
    P.line(('cable', .004), c + flat(w - c, ax) * (r + .008), w)


@move('cable-hip-abduction', 146, 6)
def _(P, p):
    standing_on_one(P, '_r', .09, roll=-3 * p)
    P.leg('_l', d=V(np.tan(np.radians(mix(-4, 36, p))), -1, .05), knee=3, base=None, ankle=4)
    w = V(-1.0, floor(P, .10), .16)
    strap(P, '_l', w, r=.050)
    pulley(P, w)
    rest_hand(P, '_r')
    hand_on_hip(P, '_l')


@move('hip-adduction-machine', 24, 10)
def _(P, p):
    r = P.rig
    top = seat_top(P) + .06
    sitting(P, top, 0, -12, neck=6)
    cushion(P, V(0, top, .10), 90, .40, .40)
    post(P, (0, .08), top - .05, .03)
    feet_bar(P, .08, .5)
    back_pad(P, 12, .72, .32)
    a = mix(38, 7, p)
    for s in SIDES:
        g = SG[s]
        P.leg(s, d=V(np.sin(np.radians(a)), -.02, np.cos(np.radians(a))), knee=88, base=None, ankle=4)
        kn, hp = P.p['shin' + s], P.p['thigh' + s]
        d = unit(kn - hp)
        inner = np.cross(Y, d) * -g
        inner = inner if inner[0] * g < 0 else -inner
        c = mix(hp, kn, .86) + inner * (r.under * .74 + .005)
        R = np.stack([d, Y, np.cross(d, Y)], 1)
        R = R if R[:, 2] @ inner < 0 else R @ rot(Y, 180)
        P.prop(('pad', .20, .24, .06), c, R)
        q = c + inner * .055
        strut(P, q, V(g * .06, top - .10, .16), .014)
        P.arm(s, lift=-6, out=12, elbow=34)
        P.straight(s, 0, m(FWD, s))
        P.close(s, .016)
        at, kk = P.held(s, .016)
        P.prop(('tube', .015, .16), at - kk * .08, between(Y, kk))


@move('standing-calf-raise', 126, 6)
def _(P, p):
    r = P.rig
    h = .14
    P.prop(('box', .56, h, .30), V(0, P.floor, .205))
    a = mix(-19, 38, p)
    P.trunk(at=V(0, 0, 0), pitch=1)
    w = r.J['thigh_l'][0] * 1.05
    ank = {s: P.ankle_at(s, V(SG[s] * w, P.floor + h, .13), a, 6) for s in SIDES}
    leg = (r.len['thigh_l'] + r.len['shin_l']) * .9985
    hp = P.on('pelvis', r.J['thigh_l'])
    P.move(V(0, ank['_l'][1] + leg - hp[1], ank['_l'][2] + .012 - hp[2]))
    for s in SIDES:
        P.leg_to(s, ank[s], V(.05, 0, 1), dict(out=6, heel=a, toes=a))
        sh = P.p['arm' + s]
        g = SG[s]
        P.grip(s, V(g * .19, sh[1] - .02, sh[2] + .20), Y, .016, pole=V(1, -1, .1))
        c = V(g * .155, sh[1] + (.082 if r.key == 'clay' else .068), sh[2] - .01)
        P.prop(('pad', .24, .11, .06), c, rot(X, 90))
        strut(P, c + V(0, .035, .10), V(g * .19, sh[1] - .02 + .09, sh[2] + .20), .016)
        strut(P, V(g * .19, sh[1] + .07, sh[2] + .20), V(g * .19, sh[1] - .14, sh[2] + .20), .016)
        strut(P, V(g * .19, sh[1] - .14, sh[2] + .20), V(0, sh[1] - .14, sh[2] + .42), .016)
    P.prop(('tube', .026, 1.75), V(0, P.floor, P.p['arm_l'][2] + .42))


@move('seated-calf-raise', 56, 8)
def _(P, p):
    r = P.rig
    h = .12
    a = mix(-17, 34, p)
    ball = V(.13, P.floor + h, .60)
    top = floor(P, .50)
    sitting(P, top, 0, 4)
    cushion(P, V(0, top, .02), 90, .36, .36)
    post(P, (0, .02), top - .05, .03)
    feet_bar(P, .02, .5)
    P.prop(('box', .50, h, .24), V(0, P.floor, .665))
    ank = P.ankle_at('_l', ball, a, 4)
    # the knee is wherever thigh and shin meet over the ankle
    for s in SIDES:
        g = V(SG[s], 1, 1)
        P.leg_to(s, ank * g, V(.05, 1, .6), dict(out=4, heel=a, toes=a))
        kn = P.p['shin' + s]
    kn = (P.p['shin_l'] + P.p['shin_r']) / 2
    pad = kn + V(0, r.thigh_front * .80 + .010, -.05)
    P.prop(('roll', .040, .44), pad + V(0, .04, 0))
    strut(P, pad + V(-.0, .04, 0), pad + V(0, .10, .24), .016)
    strut(P, pad + V(0, .10, .24), V(0, P.floor + .02, .86), .02)
    for s in SIDES:
        P.grip(s, pad + V(SG[s] * .14, .115, .02), m(IN, s), .015, pole=V(1, -.5, -.5))
    P.prop(('tube', .015, .44), pad + V(-.22, .115, .02), rot(Z, -90))
    for x in (-.05, .05):
        strut(P, pad + V(x, .115, .02), pad + V(x, .05, 0), .010)


@move('tibialis-raise', 42, 8)
def _(P, p):
    r = P.rig
    P.trunk(at=V(0, 0, 0), pitch=-7, flex=5)
    a = -26 * p
    w = .10
    leg = (r.len['thigh_l'] + r.len['shin_l']) * .998
    # turning on the heel: it stays, the ankle rolls back over it
    heel = V(0, P.floor + .012, -.045)
    rel = V(0, r.ankle - .012, .045)
    ank = heel + rot(X, a) @ rel
    hp = P.on('pelvis', r.J['thigh_l'])
    dz = -.13
    P.move(V(0, ank[1] + np.sqrt(leg ** 2 - dz ** 2 - .001) - hp[1], ank[2] + dz - hp[2]))
    for s in SIDES:
        P.leg_to(s, ank + V(SG[s] * w, 0, 0), V(.05, 0, 1), dict(out=6, heel=a))
        P.arm(s, d=V(.12, -1, 0), elbow=10, pole=V(.3, 0, -1))
    z = P.on('chest', V(0, 1.27, r.back(1.27)))[2] - .004
    P.prop(('box', .95, 1.62, .06), V(0, P.floor, min(z, P.on('pelvis', V(0, .9, r.J['pelvis'][2] - r.seat))[2]) - .03), None, None)


# ---------------------------------------------------------------- lying on the side, small hip work
def side_lying(P, hip, knee, **trunk):
    """lying on the right side, the head to the left of the picture, facing the front"""
    r = P.rig
    J = r.J
    # the hip and the shoulder both rest on the floor
    tip = np.degrees(np.arctan2(r.hip_side - J['arm_l'][0] - .050 * r.scale, J['arm_l'][1] - J['thigh_l'][1]))
    P.trunk(at=V(0, 0, 0), base=rot(Z, 90 + tip), tilt=-14, **trunk)
    P.move(V(0, P.floor - .010 - P.on('pelvis', V(-r.hip_side, J['thigh_l'][1], J['pelvis'][2]))[1], 0))
    P.leg('_r', d=V(-.02, -np.cos(np.radians(hip)), np.sin(np.radians(hip))), knee=knee, ankle=2)
    drop = P.p['foot_r'][1] - (P.floor + .050)               # the lower leg lies on the floor
    L = (r.len['thigh_l'] * max(.3, np.cos(np.radians(hip))) + r.len['shin_l'])
    if knee < 40:
        P.leg('_r', d=V(-.02 + drop / L, -np.cos(np.radians(hip)), np.sin(np.radians(hip))), knee=knee, ankle=2)
    # the lower arm folded under the head, the upper hand on the floor in front
    hd = P.on('head', J['head'] + V(0, .05, 0))
    P.arm_to('_r', V(hd[0] + .02, P.floor + .045, hd[2] + .01), V(.15, -.12, 1))
    f = unit((P.p['hand_r'] - P.p['fore_r']) * V(1, 0, 1))
    P.hand('_r', f, -np.cross(Y, f))
    P.curl('_r', 14, 18, 10, 2)
    sh = P.p['arm_l']
    P.palm_on('_l', V(sh[0] + .07, P.floor, sh[2] + .24), Y, V(-1, 0, .25), pole=V(.5, 1, .5))


@move('side-lying-hip-abduction', 10, 14)
def _(P, p):
    side_lying(P, 6, 14)
    P.leg('_l', d=V(np.tan(np.radians(mix(-6, 38, p))), -1, -.03), knee=3, ankle=4)


@move('clamshell', -30, 14)
def _(P, p):
    r = P.rig
    side_lying(P, 48, 88)
    a = mix(-6, 46, p)
    h = np.radians(48)
    d0 = V(0, -np.cos(h), np.sin(h))
    # the top thigh turns about the line from the hip to the feet: the feet stay together
    J = r.J
    P.leg('_l', d=V(-.05, d0[1], d0[2]), knee=88, ankle=2)
    hipj, foot = P.p['thigh_l'], P.p['foot_r'] + V(0, .085, 0)
    ax = unit(foot - hipj)
    base = P.p['shin_r'] + V(0, .15, 0)
    pole = rot(ax, 0) @ flat(base - hipj, ax)
    up = np.cross(ax, pole)
    up = up if up[1] > 0 else -up
    q = pole * np.cos(np.radians(max(a, 0))) + up * np.sin(np.radians(max(a, 0)))
    P.leg_to('_l', foot, q * V(1, 1, 1))
    P.ankle('_l', 2)
    kn = [mix(P.p['thigh' + s], P.p['shin' + s], .80) for s in ('_r', '_l')]
    loop_band(P, kn[0], kn[1], [unit(P.p['shin' + s] - P.p['thigh' + s]) for s in ('_r', '_l')], .086 * r.scale)


def loop_band(P, a, b, axes, half):
    """an elastic loop round two limbs: over the front, over the back, and round each side"""
    v = b - a
    for sgn in (1, -1):
        pts = []
        for c, ax, end in ((a, axes[0], -1), (b, axes[1], 1)):
            side = flat(v, ax) * end
            out = np.cross(ax, side) * sgn * end
            ring = [c + (out * np.cos(t) + side * np.sin(t)) * half for t in np.radians([0, 30, 60, 90])]
            pts.append(ring)
        for ring in pts:
            for x, y in zip(ring, ring[1:]):
                strut(P, x, y, .0065)
        strut(P, pts[0][0], pts[1][0], .0065)


@move('lateral-band-walk', 142, 7)
def _(P, p):
    r = P.rig
    P.stand(34, 22, 0, width=mix(.115, .27, p), out=8, neck=-10, arms=lambda P: hands_together(P))
    c = [mix(P.p['shin' + s], P.p['foot' + s], .72) for s in ('_r', '_l')]
    loop_band(P, c[0], c[1], [unit(P.p['foot' + s] - P.p['shin' + s]) for s in ('_r', '_l')], .052 * r.scale + .006)


def hands_together(P):
    """the hands clasped in front of the chest"""
    r = P.rig
    at = P.on('chest', V(0, 1.21, r.front(1.21) + .13))
    for s in SIDES:
        g = SG[s]
        P.arm_to(s, at + V(g * .030, -.02, -.045), V(1, -.8, -.2))
        P.hand(s, unit(V(-g * .25, .35, .9)), V(0, 1, -.3))
        P.curl(s, 45, 55, 25, thumb=[(.03, .045, .015), (.06, .05, .03), (.085, .045, .04)])
    return None


@move('hip-hitch', 142, 6)
def _(P, p):
    r = P.rig
    h = .16
    P.prop(('box', .30, h, .40), V(-.12, P.floor, .06))
    a = mix(4, -12, p)
    standing_on_one(P, '_r', .10, knee=2, roll=-a, up=h, side=a * .8)
    lo = P.on('pelvis', r.J['thigh_l'])
    P.leg('_l', d=V(.03, -1, .02), knee=3, base=None, ankle=2)
    hand_on_hip(P, '_l')
    hand_on_hip(P, '_r')


@move('single-leg-rdl', 112, 10)
def _(P, p):
    r = P.rig
    a = mix(3, 74, p)
    P.trunk(at=V(0, 0, 0), pitch=a, neck=-16 * p, flex=2)
    knee = np.radians(mix(4, 18, p))
    la, lb = r.len['thigh_l'], r.len['shin_l']
    D = np.sqrt(la * la + lb * lb + 2 * la * lb * np.cos(knee))
    foot = V(-.07, P.floor + r.ankle, 0)
    hp = P.on('pelvis', r.J['thigh_r'])
    dz = mix(0, -.13, p)
    dx = mix(.02, .02, p)
    P.move(V(foot[0] - dx - hp[0], foot[1] + np.sqrt(D * D - dz * dz - dx * dx) - hp[1], foot[2] + .03 + dz - hp[2]))
    P.leg_to('_r', foot, V(.10, 0, 1), dict(out=5))
    P.leg('_l', d=V(.03, -1, mix(-.06, .02, p)), knee=mix(30, 7, p), ankle=mix(-8, 0, p))
    for s in SIDES:
        P.arm(s, d=V(.04, -1, mix(.04, .06, p)), elbow=4, pole=V(1, 0, -.4), base=None)
        P.straight(s, 0, m(mix(FWD, IN, p), s))
        P.close(s, .0145)
        P.weight(s)


@move('single-leg-box-squat', 52, 7)
def _(P, p):
    r = P.rig
    seat_h = seat_top(P) - P.floor + .02
    P.prop(('box', .46, round(seat_h, 2), .34), V(0, P.floor, -.52))
    down = V(0, floor(P, seat_h) + r.under + .01, -.44)
    knee = mix(5, 0, 0)
    q = p
    pitch = mix(2, 30, np.sin(np.pi / 2 * q))
    P.trunk(at=V(0, 0, 0), pitch=pitch, flex=4 * q, neck=-12 * q)
    foot = V(-.075, P.floor + r.ankle, 0)
    hp = P.on('pelvis', r.J['thigh_r'])
    la, lb = r.len['thigh_l'], r.len['shin_l']
    up = foot[1] + (la + lb) * .9985
    y = mix(up, down[1], q)
    z = mix(-.02 + .03, down[2], np.sin(np.pi / 2 * q) ** 1.1)
    P.move(V(mix(.0, .0, q), y - hp[1], z - hp[2]))
    P.leg_to('_r', foot, V(.08, 0, 1), dict(out=5))
    P.leg('_l', d=V(.03, -np.cos(np.radians(mix(16, 80, np.sin(np.pi / 2 * q)))), np.sin(np.radians(mix(16, 80, np.sin(np.pi / 2 * q))))), knee=mix(30, 12, q), base=None, ankle=8)
    for s in SIDES:
        P.arm(s, d=mix(V(.10, -1, .15), V(.02, -.10, 1), ease(q)), elbow=mix(12, 6, q), pole=V(1, -.2, -.4), base=None)
        P.straight(s, 0, m(mix(FWD, V(-.3, 1, 0), q), s))
        P.curl(s, 8, 12, 6, 2)


@move('seated-hip-external-rotation', 18, 8)
def _(P, p):
    r = P.rig
    top = floor(P, .62)
    sitting(P, top, 0, 2)
    P.prop(('box', .62, .55, .42), V(0, P.floor, -.04))
    cushion(P, V(0, top, -.02), 90, .46, .62)
    a = mix(-6, 34, p)
    for s in SIDES:
        P.leg(s, d=V(.10, 0, 1), knee=88, base=None, ankle=4)
        at = P.on('pelvis', V(SG[s] * .22, .93, 0))
        P.arm(s, d=V(.22, -1, -.05), elbow=16, pole=V(.3, 0, -1))
        P.straight(s, 40)
        P.curl(s, 20, 20, 10)
    kn = P.p['shin_l']
    d = unit(kn - P.p['thigh_l'])
    f = rot(d, a) @ V(0, -1, 0)
    f = f if (rot(d, a) @ V(0, -1, 0))[0] <= (rot(d, -a) @ V(0, -1, 0))[0] else rot(d, -a) @ V(0, -1, 0)
    if a < 0:
        f = f * V(1, 1, 1)
    h = np.cross(d, f)
    P._limb('thigh_l', 'shin_l', P.p['thigh_l'], kn, kn + unit(f) * r.len['shin_l'], np.cross(d, unit(f)))
    P.p['foot_l'] = kn + unit(f) * r.len['shin_l']
    P.ankle('_l', 4)
    w = V(.95, P.p['foot_r'][1] + .03, .42)
    strap(P, '_l', w)
    pulley(P, w, .9)


@move('cable-hip-flexion', 34, 6)
def _(P, p):
    standing_on_one(P, '_r', .085, pitch=-3 * p)
    a = mix(-8, 88, p)
    P.leg('_l', hip=a, out=3, knee=mix(18, 88, p) + 14 * np.sin(np.pi * p), ankle=6, base=None)
    w = V(.10, floor(P, .10), -1.0)
    strap(P, '_l', w)
    pulley(P, w)
    rest_hand(P, '_r')
    hand_on_hip(P, '_l')


@move('copenhagen-adduction', 14, 8)
def _(P, p):
    r = P.rig
    top = floor(P, .42)
    # on the left forearm, the right (upper) leg on the bench, the left leg lifting up to it
    tilt = mix(4, 9, p)
    on_the_side(P, 0, neck=2)
    P.R  # the hips rise a little with the leg
    sh = P.p['arm_l'].copy()
    on_the_side(P, -tilt * 0 + mix(12, 4, p), side=mix(-9, 0, p), neck=2)
    side_support(P, 0)
    hip = P.p['thigh_r']
    ank = V(hip[0] - (r.len['thigh_l'] + r.len['shin_l']) * .985, top + .058, .02)
    P.leg_to('_r', ank, V(0, 0, 1))
    P.ankle('_r', 4)
    lo = V(P.p['thigh_l'][0] - (r.len['thigh_l'] + r.len['shin_l']) * .97, P.floor + .075, .10)
    hi = V(P.p['thigh_l'][0] - (r.len['thigh_l'] + r.len['shin_l']) * .985, top - .075 - .055, .02)
    P.leg_to('_l', mix(lo, hi, p), V(0, 0, 1))
    P.ankle('_l', 4)
    P.prop(('pad', .60, .28, .07), V(ank[0] - .02, top, .02), rot(X, -90))
    for z in (-.18, .22):
        P.prop(('tube', .024, round(top - .05 - P.floor, 2)), V(ank[0] - .02, P.floor, z))
    hand_on_hip(P, '_r')


@move('band-hip-adduction', 38, 6)
def _(P, p):
    standing_on_one(P, '_r', .06, roll=2)
    a = np.radians(mix(28, -13, p))
    P.leg('_l', d=V(np.sin(a), -np.cos(a), mix(.10, .30, p)), knee=3, base=None, ankle=6)
    w = V(1.05, floor(P, .12), .12)
    strap(P, '_l', w)
    P.props[-1] = (('cable', .007),) + P.props[-1][1:]
    pulley(P, w, .8)
    rest_hand(P, '_r')
    hand_on_hip(P, '_l')


# ---------------------------------------------------------------- feet
def foot_focus(rad=.20, y=.02, z=.05):
    return lambda P: (V(P.p['foot_l'][0], P.p['foot_l'][1] - y, P.p['foot_l'][2] + z), rad)


def foot_out(P, up=0, tip=0, turn=0):
    """sitting with the left leg stretched out in front, its foot free"""
    r = P.rig
    sitting(P, P.floor, 0, -22, flex=10, neck=6)
    for s in SIDES:
        P.leg(s, d=V(.10, .00 if s == '_l' else .55, 1), knee=4 if s == '_l' else 88, base=None, ankle=0)
        sh = P.p['arm' + s]
        P.palm_on(s, V(sh[0] + SG[s] * .04, P.floor, sh[2] - .08), Y, V(.6, 0, -1), pole=V(.4, .2, -1))
    P.leg_to('_r', V(-.13, P.floor + r.ankle, .50), V(.05, 1, .2), dict(out=6))
    P.leg('_l', d=V(.10, .010, 1), knee=3, base=None)
    P.ankle('_l', up, tip, turn)


@move('resisted-foot-adduction', 34, 26, focus=foot_focus(.19, 0, 0))
def _(P, p):
    foot_out(P, up=-8, tip=mix(4, -14, p), turn=mix(26, -20, p))
    foot_band(P, V(.62, 0, .04))


@move('band-foot-eversion', 34, 26, focus=foot_focus(.19, 0, 0))
def _(P, p):
    foot_out(P, up=2, tip=mix(-6, 26, p), turn=mix(-8, 12, p))
    foot_band(P, V(-.62, 0, .04))


def foot_band(P, away):
    """a band round the front of the foot, drawn off to one side"""
    J = P.rig.J
    a, b = P.on('foot_l', J['toe1_l'] + V(-.030, -.004, -.02)), P.on('foot_l', J['toe5_l'] + V(.026, -.004, .0))
    up = P.R['foot_l'] @ Y
    f = P.R['foot_l'] @ P.rig.F0['foot_l'][:, 0]
    side = unit(b - a)
    ring = [a - up * .012, a + up * .020, (a + b) / 2 + up * .034, b + up * .010, b - up * .016, (a + b) / 2 - up * .022]
    for x, y in zip(ring, ring[1:] + ring[:1]):
        strut(P, x, y, .006)
    end = (b if away[0] > 0 else a)
    P.line(('cable', .0065), end, end + away * V(1, 1, 1))


def standing_feet(P, **k):
    P.stand(3, 0, 0, width=.12, out=10)
    arms_down(P)


@move('short-foot', -62, 12, focus=foot_focus(.155, .035, .06))
def _(P, p):
    standing_feet(P)
    # the outer edge and the toes stay down while the inner arch draws up
    a = P.p['foot_l']
    P.foot('_l', out=10, roll=-9 * p)
    P.p['foot_l'] = a + V(.004, .004, 0) * p
    P.toes('_l', up=2 * p, spread=0)


@move('toe-spread', 14, 42, focus=foot_focus(.145, .05, .10))
def _(P, p):
    standing_feet(P)
    P.toes('_l', up=5 * p, spread=mix(-3, 26, p))


@move('towel-toe-curl', 48, 22, focus=foot_focus(.19, .05, .09))
def _(P, p):
    standing_feet(P)
    P.toes('_l', up=mix(14, -19, p), spread=0)
    a = P.p['foot_l']
    # the foot rides on the towel, which is drawn in under the toes
    P.prop('towel', V(a[0] + .02, P.floor + .0015, a[2] + mix(.17, .10, p)), rot(Y, 8) @ rot(X, -90))


# ================================================================ neck and breathing
def upper(rad=.30, y=0.0, z=0.0):
    return lambda P: (P.p['neck'] + V(0, .06 + y, .02 + z), rad)


@move('neck-curl', 62, 12)
def _(P, p):
    r = P.rig
    top = floor(P, .46)
    lying(P, top, neck=mix(-16, 40, p), nod=mix(-6, 12, p))
    bench(P, top, -.40, .72)
    feet(P, .26, .44, 14)
    plate_on_head(P, V(0, .105, .155), V(0, .25, 1), -1)


@move('neck-extension', 62, 12)
def _(P, p):
    r = P.rig
    top = floor(P, .56)
    f = r.front(1.27) - r.J['pelvis'][2]
    P.trunk(at=V(0, top + f + .004, 0), pitch=91, neck=mix(34, -10, p), nod=mix(8, -4, p))
    bench(P, top, -.62, .40, .30)
    for s in SIDES:
        P.leg_to(s, P.ankle_at(s, V(SG[s] * .22, P.floor, -.52), 40, 8), V(.25, -.3, 1), dict(out=8, heel=40))
    plate_on_head(P, V(0, .115, -.095), V(0, .45, -1))


def plate_on_head(P, at, n, thumb=1):
    """a small plate held on the head with both hands"""
    J = P.rig.J
    c = P.on('head', J['head'] + at)
    n = P.R['head'] @ unit(n)
    P.prop(('plate', .105, .024), c + n * .012, between(X, n))
    side = P.R['head'] @ X
    fwd = np.cross(n, side)
    for s in SIDES:
        g = SG[s]
        q = c + n * .018 + side * g * .100
        d = unit(-side * g * .55 + n * .10 - fwd * 0 + P.R['head'] @ V(0, .55, 0))
        w = q - d * .085 + side * g * .025
        P.arm_to(s, w, P.R['chest'] @ V(1, .15, .15))
        k = np.cross(-n, d) * g
        P.hand(s, d, k * thumb)
        P.curl(s, 16, 18, 10, 2)


@move('chin-tuck', 76, 4, focus=upper(.25, .03, .03))
def _(P, p):
    standing_feet(P)
    P.trunk(at=P.p['pelvis'], neck=mix(3, -5, p), nod=mix(-5, 15, p))
    J = P.rig.J
    back = P.R['chest'] @ V(0, .004, -.018) * p
    for n in ('head',):
        P.p[n] = P.p[n] + back
    arms_down(P)


@move('chin-tuck-against-resistance', 62, 4, focus=upper(.29, .02, .04))
def _(P, p):
    r = P.rig
    standing_feet(P)
    P.trunk(at=P.p['pelvis'], neck=mix(6, 14, p), nod=mix(2, 15, p))
    arms_down(P)
    chin = P.on('head', r.J['head'] + V(0, -.050, .105))
    chest = P.on('chest', V(0, 1.375, r.front(1.375)))
    R = .052
    P.prop(('ball', R), (chin + chest) / 2 + V(0, -.012, .035))


def breathing(P, q):
    """sitting tall with the trainer at the lips; q: how full the chest is"""
    r = P.rig
    top = seat_top(P)
    sitting(P, top, 0, 0, flex=mix(3, -3, q), neck=mix(2, -1, q))
    cushion(P, V(0, top, .06), 90, .40, .38)
    post(P, (0, .06), top - .05, .03)
    feet(P, .18, P.p['shin_l'][2] + r.len['thigh_l'] * .96, 10)
    P.swell['chest'] = 1 + .045 * q
    P.swell['spine2'] = 1 + .030 * q
    for s in SIDES:
        P.blade(s, up=4 * q)
    lips = P.on('head', r.J['head'] + V(0, .010, .145 if r.key == 'clay' else .140))
    P.prop('trainer', lips, P.R['head'])
    P.grip('_l', lips + P.R['head'] @ V(0, 0, .075), P.R['head'] @ V(0, .1, -1), .024, pole=V(.55, -1, -.1))
    P.arm_to('_r', P.p['shin_r'] + V(.02, r.thigh_front * .85, -.10), V(.6, 0, -1))
    P.straight('_r', 10, V(1, .2, 0))
    P.curl('_r', 25, 25, 15)


@move('inspiratory-muscle-training', -40, 5, focus=lambda P: (P.p['chest'] + V(0, .06, .08), .42))
def _(P, p):
    breathing(P, p)


@move('expiratory-muscle-training', -40, 5, focus=lambda P: (P.p['chest'] + V(0, .06, .08), .42))
def _(P, p):
    breathing(P, 1 - p)
