"""
The equipment, drawn as simply as the body: rounded shapes that take the same edge light. A piece is named by its
shape and measures, e.g. ('pad', 1.2, .28, .08); mesh(name) makes it (points, normals, triangles), and key(name) is
its name in the pack.

  tube r length        a straight rod up the y axis from 0, round ends        cable r        the same, one metre long,
                                                                                             stretched to fit
  pad length width thickness    a cushion: length along y, width along x, thickness along z, centred, face at z = 0
  box width height depth        a solid block with round edges, standing on y = 0
  barbell, ezbar, dumbbell      along x, the middle at 0          plate r t     a disc round the x axis
  ring r t             a round tube in the x-y plane              ball r        roll r length    a padded roller along x
"""
import numpy as np


def _done(P, I):
    P, I = np.asarray(P, float), np.asarray(I, int)
    n = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]])
    N = np.zeros_like(P)
    for k in range(3):
        np.add.at(N, I[:, k], n)
    return P, N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12), I


def lathe(prof, seg=36, axis='x'):
    """a profile of (along, radius) points turned round an axis; doubled points keep an edge crisp"""
    prof = np.asarray(prof, float)
    a = np.linspace(0, 2 * np.pi, seg + 1)[:-1]
    c, s = np.cos(a), np.sin(a)
    P = []
    for x, r in prof:
        ring = {'x': (np.full(seg, x), r * c, r * s), 'y': (r * s, np.full(seg, x), r * c)}[axis]
        P.append(np.stack(ring, 1))
    I = []
    for k in range(len(prof) - 1):
        for j in range(seg):
            a0, a1, b0, b1 = k * seg + j, k * seg + (j + 1) % seg, (k + 1) * seg + j, (k + 1) * seg + (j + 1) % seg
            I += [[a0, b1, b0], [a0, a1, b1]]
    P, N, I = _done(np.concatenate(P), I)
    # outward
    mid = P.copy()
    mid[:, 0 if axis == 'x' else 1] = 0
    if (N * mid).sum() < 0:
        I, N = I[:, ::-1], -N
    return P, N, I


def disc(r, t, edge=None, hole=0.0, bulge=0.0):
    """a wheel's profile from its left face to its right one"""
    e = min(t * .45, r * .3) if edge is None else edge
    q = np.linspace(0, np.pi / 2, 7)
    left = [(-t / 2 + e - e * np.sin(np.pi / 2 - u), r - e + e * np.sin(u)) for u in q]
    right = [(-x, y) for x, y in reversed(left)]
    inner = [(-t / 2 - bulge, max(hole, 1e-4)), (-t / 2 - bulge * .6, r * .45), (-t / 2, r - e - r * .10)]
    return inner + left + right + [(-x, y) for x, y in reversed(inner)]


def rod(r, a, b, n=5):
    q = np.linspace(0, np.pi / 2, n)
    return [(a + r - r * np.cos(u), max(r * np.sin(u), 1e-5)) for u in q] + [(b - r + r * np.sin(u), max(r * np.cos(u), 1e-5)) for u in q]


def join(*parts):
    P, N, I, k = [], [], [], 0
    for p, n, i in parts:
        P.append(p); N.append(n); I.append(i + k); k += len(p)
    return np.concatenate(P), np.concatenate(N), np.concatenate(I)


def shift(m, x=0, y=0, z=0):
    return m[0] + np.array([x, y, z]), m[1], m[2]


def prism(w, d, t, corner, edge, up='z'):
    """a slab w wide and d deep with round corners, t thick with round edges, its top face at 0"""
    corner, edge = min(corner, w / 2 - 1e-3, d / 2 - 1e-3), min(edge, t / 2 - 1e-4)
    a = np.linspace(0, np.pi / 2, 9)
    out, nor = [], []
    for k, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        q = a + k * np.pi / 2
        n = np.stack([np.cos(q), np.sin(q)], 1)
        out.append(np.array([sx * (w / 2 - corner), sy * (d / 2 - corner)]) + n * corner); nor.append(n)
    out, nor = np.concatenate(out), np.concatenate(nor)
    m, rows, nrm = len(out), [], []
    q = np.linspace(0, np.pi / 2, 6)
    for z0, qs, sg in ((-edge, q, 1), (-t + edge, q[::-1], -1)):
        for u in qs:
            i = edge * (1 - np.sin(u))
            rows.append(np.c_[out - nor * i, np.full(m, z0 + sg * edge * np.cos(u))])
            nrm.append(np.c_[nor * np.sin(u), np.full(m, sg * np.cos(u))])
    P, N, I = np.concatenate(rows), np.concatenate(nrm), []
    for i in range(len(rows) - 1):
        for j in range(m):
            k, l = i * m + j, i * m + (j + 1) % m
            I += [[k, k + m, l + m], [k, l + m, l]]
    for base, nz in ((0, 1), ((len(rows) - 1) * m, -1)):     # the two faces, as fans round a middle point
        c = len(P)
        P, N = np.r_[P, [[0, 0, rows[0][0][2] if nz > 0 else rows[-1][0][2]]]], np.r_[N, [[0, 0, nz]]]
        I += [[c, base + j, base + (j + 1) % m][::nz] for j in range(m)]
    if up == 'y':
        T = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)
        P, N = P @ T.T, N @ T.T
    return P, N, np.array(I)


def torus(r, t, seg=48, sec=12, arc=2 * np.pi, start=0.0):
    a = start + np.linspace(0, arc, seg + 1)
    b = np.linspace(0, 2 * np.pi, sec + 1)[:-1]
    P, N, I = [], [], []
    for u in a:
        c = np.array([np.cos(u), np.sin(u), 0])
        for v in b:
            n = c * np.cos(v) + np.array([0, 0, 1]) * np.sin(v)
            P.append(c * r + n * t); N.append(n)
    for i in range(seg):
        for j in range(sec):
            k, l = i * sec + j, i * sec + (j + 1) % sec
            I += [[k, k + sec, l + sec], [k, l + sec, l]]
    return np.array(P), np.array(N), np.array(I)


def path(pts, r, sec=12):
    """a round tube along a line of points, with round ends"""
    pts = np.asarray(pts, float)
    d = np.gradient(pts, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    e = np.cross(d[0], [0, 0, 1] if abs(d[0][2]) < .9 else [0, 1, 0])
    e /= np.linalg.norm(e)
    q = np.linspace(0, np.pi / 2, 5)
    rows = [(pts[0] - d[0] * r * np.cos(u), d[0], r * np.sin(u)) for u in q[:-1]]
    rows += [(p, t, r) for p, t in zip(pts, d)]
    rows += [(pts[-1] + d[-1] * r * np.sin(u), d[-1], r * np.cos(u)) for u in q[1:]]
    P = []
    for p, t, rr in rows:
        e = e - t * (e @ t)
        e /= np.linalg.norm(e)
        f = np.cross(t, e)
        for v in np.linspace(0, 2 * np.pi, sec + 1)[:-1]:
            P.append(p + (e * np.cos(v) + f * np.sin(v)) * max(rr, 1e-5))
    I = []
    for i in range(len(rows) - 1):
        for j in range(sec):
            k, l = i * sec + j, i * sec + (j + 1) % sec
            I += [[k, l, l + sec], [k, l + sec, k + sec]]
    return _done(P, I)


def bend(pts, r=.03, n=6):
    """a line of points with its corners rounded"""
    pts = [np.asarray(p, float) for p in pts]
    out = [pts[0]]
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        u, v = (a - b) / np.linalg.norm(a - b), (c - b) / np.linalg.norm(c - b)
        k = min(r, np.linalg.norm(a - b) * .45, np.linalg.norm(c - b) * .45)
        for t in np.linspace(0, 1, n):
            out.append((1 - t) ** 2 * (b + u * k) + 2 * t * (1 - t) * b + t * t * (b + v * k))
    out.append(pts[-1])
    return np.array(out)


def _barbell(half=.80, r1=.205, r2=.15):
    parts = [lathe(rod(.0135, -half, half), 16)]
    for s in (-1, 1):
        parts += [shift(lathe(disc(r1, .045, bulge=-.004)), s * (half - .155)),
                  shift(lathe(disc(r2, .035, bulge=-.003)), s * (half - .108)),
                  shift(lathe(disc(.026, .05), 20), s * (half - .062)), shift(lathe(disc(.028, .02), 20), s * (half - .195))]
    return join(*parts)


def _dumbbell(grip=.066, r=.056, t=.062):
    parts = [lathe(rod(.0145, -grip - t * .8, grip + t * .8), 16)]
    for s in (-1, 1):
        parts += [shift(lathe(disc(r, t * .62), 32), s * (grip + t * .31 + .004)), shift(lathe(disc(r * .74, t * .40), 28), s * (grip + t * .82 + .004))]
    return join(*parts)


def _ezbar(half=.56):
    z = .028
    pts = [(-half, 0, 0), (-.27, 0, 0), (-.225, z, 0), (-.095, -z * .55, 0), (-.045, z * .2, 0), (.045, z * .2, 0),
           (.095, -z * .55, 0), (.225, z, 0), (.27, 0, 0), (half, 0, 0)]
    parts = [path(bend(pts, .03), .013, 14)]
    for s in (-1, 1):
        parts += [shift(lathe(disc(.115, .04, bulge=-.003)), s * (half - .11)), shift(lathe(disc(.024, .035), 20), s * (half - .062))]
    return join(*parts)


def _kettlebell():
    q = np.linspace(-np.pi / 2, np.pi / 2, 26)
    ball = lathe([(max(np.sin(u) * .098, -.088), max(.098 * np.cos(u), 1e-4)) for u in q], 40, 'y')
    h = path(bend([(-.058, .070, 0), (-.066, .150, 0), (0, .168, 0), (.066, .150, 0), (.058, .070, 0)], .045), .0155, 14)
    return shift(join(ball, h), y=-.156)                    # 0 is the middle of the handle


def _latbar(half=.50):
    return path(bend([(-half, -.075, 0), (-half + .13, 0, 0), (0, 0, 0), (half - .13, 0, 0), (half, -.075, 0)], .06), .0135, 14)


def _handle():
    """a stirrup: the grip along x at 0, its strap meeting the cable above (y)"""
    g = lathe(rod(.0155, -.062, .062), 16)
    s = path(bend([(-.058, 0, 0), (-.052, .060, 0), (0, .115, 0), (.052, .060, 0), (.058, 0, 0)], .03), .005, 10)
    return join(g, s)


def _ropeend():
    """one hand's part of a rope: from the hook at 0 down the y axis, a knob at its end"""
    q = np.linspace(0, np.pi, 14)
    knob = lathe([(-.25 - .024 * np.cos(u), max(.024 * np.sin(u), 1e-4)) for u in q], 24, 'y')
    return join(lathe([(y, .0125) for y in np.linspace(-.25, 0, 5)], 16, 'y'), knob)


def _wheel():
    parts = [lathe(rod(.0145, -.17, .17), 16), lathe(disc(.092, .040, bulge=-.008), 44)]
    return join(*parts)


def _trainer():
    """a breathing trainer: a mouthpiece at 0 and a small round barrel in front of it (z)"""
    a = lathe([(z, r) for z, r in [(0, 1e-4), (0, .013), (.004, .016), (.03, .013), (.045, .022), (.05, .027), (.12, .027), (.128, .022), (.13, 1e-4)]], 28, 'y')
    P, N, I = a
    T = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)
    return P @ T.T, N @ T.T, I


def _gripper():
    """a hand gripper seen flat: two handles from a coil at the top; it closes by turning its two halves"""
    return path(bend([(0, 0, 0), (.004, -.03, 0), (.004, -.115, 0)], .02), .0095, 14)


def _coil():
    return join(torus(.017, .0045), shift(torus(.017, .0045), z=.009), shift(torus(.017, .0045), z=-.009))


MAKE = {
    'tube': lambda r, ln: lathe(rod(r, 0, ln), 18, 'y'),
    'cable': lambda r: lathe([(y, r) for y in (0, .25, .5, .75, 1)], 10, 'y'),
    'pad': lambda ln, w, t: prism(w, ln, t, w * .42, min(t * .48, .04)),
    'box': lambda w, h, d: shift(prism(w, d, h, min(w, d) * .34, .035, 'y'), y=h),
    'plate': lambda r, t: lathe(disc(r, t, hole=.0, bulge=-.004), 48),
    'ball': lambda r: lathe([(-r * np.cos(u), max(r * np.sin(u), 1e-5)) for u in np.linspace(0, np.pi, 22)], 36, 'y'),
    'roll': lambda r, ln: lathe(disc(r, ln, r * .5), 28),
    'ring': lambda r, t: torus(r, t),
    'barbell': _barbell, 'dumbbell': _dumbbell, 'ezbar': _ezbar, 'kettlebell': _kettlebell, 'latbar': _latbar,
    'handle': _handle, 'ropeend': _ropeend, 'wheel': _wheel, 'trainer': _trainer, 'grip': _gripper, 'coil': _coil,
    'towel': lambda: prism(.30, .40, .009, .05, .004),
}


def key(name):
    if isinstance(name, str):
        return name
    return name[0] + ''.join('_%g' % (round(v * 1000)) for v in name[1:])


def mesh(name):
    if isinstance(name, str):
        return MAKE[name]()
    return MAKE[name[0]](*name[1:])
