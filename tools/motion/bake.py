"""
Writes what the web atlas and the iPhone app need to let a body perform the exercises:

  Assets/<body>/motion_<pack>.bin   for every exercise: where each bone and each piece of equipment is at evenly spaced
                                    moments of the movement, and how the camera looks at it
  Assets/<body>/skin.bin            how much each point of surface.bxm and deep.bxm follows which bones (the web atlas)
  Assets/<body>/skin_<pack>.bin     the same for body_<pack>.bxm (the iPhone app)
  Assets/Motion/props.bxm           the equipment (one pack for all bodies)

motion_*.bin: "BXP1" | u32 header length | JSON header | int16 numbers. The header:
  bones    the bones' names; origin: the place each turns about on the standing body; parent: the number of the bone it
           hangs on (-1: none), always an earlier one, so that a body can glide from one pose to another limb by limb
  unit     what the numbers are divided by: turn (quaternion x y z w), place (metres), size
  moves    by exercise id: at (its first number), n (how many moments, the first at the start of the movement and the last
           at its far end, or for loop once round), loop (how many times it runs in one beat; 0: out and back), camera
           (yaw and pitch in degrees, 0 from the front, growing toward the body's left), look (the point looked at),
           half (half the width, height and depth that must fit in the picture), props (mesh names in props.bxm)
Eight numbers per bone, then per piece of equipment, for each moment: turn x y z w, place x y z, size (a bone's growth
in a deep breath; how long a cable is). A standing point x goes to size * turn(x - origin) + place; a point of a piece
of equipment is stretched by its size along y, turned, and put in its place. Between two moments every number moves in
a straight line (and the turn is made one long again), which stays within TOLERANCE of the real movement.
skin*.bin: for each point four bone numbers and four weights in 255ths, one byte each.

  python bake.py [clay fit woman] [--skins | --moves] [--only ids...]      needs rig.py's output in the cache
"""
import json
import struct
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / 'anatomy-pipeline'))
import bxm_py as bxm                                         # noqa: E402

import moves                                                 # noqa: E402
import props                                                 # noqa: E402
from pose import Rig                                         # noqa: E402
from rig import BONES, PARENT                                   # noqa: E402

PACKS = {'clay': ('ClayStudio', 'clay'), 'fit': ('ClayFit', 'clay_fit'), 'woman': ('ClayFitWoman', 'clay_woman')}
GRID = 32                                                    # the finest steps looked at
TOLERANCE = .003                                             # metres any point may be off between two moments
TURN, PLACE, SIZE = 32767, 10000, 8192
PARTS = 4


def quaternion(R):
    """turns (n, 3, 3) as unit quaternions x y z w"""
    m = np.asarray(R, float)
    K = np.stack([1 + m[:, 0, 0] - m[:, 1, 1] - m[:, 2, 2], 1 - m[:, 0, 0] + m[:, 1, 1] - m[:, 2, 2],
                  1 - m[:, 0, 0] - m[:, 1, 1] + m[:, 2, 2], 1 + m[:, 0, 0] + m[:, 1, 1] + m[:, 2, 2]], 1)
    k = K.argmax(1)
    s = np.sqrt(np.maximum(K, 1e-12))
    a, b, c = m[:, 2, 1] - m[:, 1, 2], m[:, 0, 2] - m[:, 2, 0], m[:, 1, 0] - m[:, 0, 1]
    d, e, f = m[:, 0, 1] + m[:, 1, 0], m[:, 0, 2] + m[:, 2, 0], m[:, 1, 2] + m[:, 2, 1]
    q = np.empty((len(m), 4))
    for i, row in enumerate(((None, d, e, a), (d, None, f, b), (e, f, None, c), (a, b, c, None))):
        o = k == i
        for j, v in enumerate(row):
            q[o, j] = s[o, i] / 2 if v is None else v[o] / (2 * s[o, i])
    return q / np.linalg.norm(q, axis=1, keepdims=True)


def matrices(q):
    x, y, z, w = np.moveaxis(q / np.linalg.norm(q, axis=-1, keepdims=True), -1, 0)
    return np.stack([np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], -1),
                     np.stack([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], -1),
                     np.stack([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1)], -2)


def parents():
    """the number of the bone each hangs on; the helpers hang where their joint's bone does"""
    out = []
    for n in BONES:
        s = n[-2:]
        up = 'arm' + s if n.startswith('twist') else 'scap' + s if n.startswith('pit') else \
            PARENT[n[:-3] + s] if n[-3:-2] == 'H' else PARENT[n]
        out.append(-1 if up is None else BONES.index(up))
    assert all(p < i for i, p in enumerate(out))
    return out


def origins(r):
    """the place on the standing body that each bone turns about"""
    out = []
    for n in BONES:
        s = n[-2:]
        if n.startswith('twist'):
            n = 'fore' + s
        elif n.startswith('pit'):
            n = 'arm' + s
        elif n[-3:-2] == 'H':
            n = n[:-3] + s
        out.append(r.J[n])
    return np.array(out)


def moment(P, O):
    """one pose as rows of eight numbers"""
    M = P.bones()
    R, t = np.array([a for a, _ in M]), np.array([b for _, b in M])
    k = np.cbrt(np.linalg.det(R))
    rows = [np.concatenate([quaternion(R / k[:, None, None]), np.einsum('nij,nj->ni', R, O) + t, k[:, None]], 1)]
    if P.props:
        Q = np.array([q[2] for q in P.props], float)
        assert np.linalg.det(Q).min() > .99, 'a mirrored piece of equipment'
        rows.append(np.concatenate([quaternion(Q), np.array([q[1] for q in P.props]),
                                    np.array([[1.0 if q[3] is None else q[3]] for q in P.props])], 1))
    return np.concatenate(rows)


def between(A, B, f):
    q = A * (1 - f) + B * f
    q[:, :4] /= np.linalg.norm(q[:, :4], axis=1, keepdims=True)
    return q


def points(row, O, skin, kit):
    """where the test points are for one row of numbers: some of the skin, and the corners of the equipment"""
    ix, w, X = skin
    R, p, k = matrices(row[:, :4]), row[:, 4:7], row[:, 7]
    n = len(O)
    q = np.zeros_like(X)
    for j in range(4):
        b = ix[:, j]
        q += (np.einsum('nij,nj->ni', R[b], X - O[b]) * k[b, None] + p[b]) * w[:, j:j + 1]
    return [q] + [(m * [1, k[n + i], 1]) @ R[n + i].T + p[n + i] for i, m in enumerate(kit)]


def some_moves(job):
    key, names = job
    r = Rig(key)
    O = origins(r)
    skin = (r.ix[::97].astype(int), r.w[::97] / 255.0, r.P[::97])
    out = {}
    for name in names:
        mv = moves.MOVES[name]
        Ps = [mv.pose(r, i / GRID) for i in range(GRID + 1)]
        kit = [props.key(q[0]) for q in Ps[0].props]
        assert all([props.key(q[0]) for q in P.props] == kit for P in Ps), name + ': its equipment changes'
        rows = np.array([moment(P, O) for P in Ps])
        for i in range(1, len(rows)):                        # the short way round from moment to moment
            flip = (rows[i, :, :4] * rows[i - 1, :, :4]).sum(1) < 0
            rows[i, flip, :4] *= -1
        corners = [props.mesh(q[0])[0][::7] for q in Ps[0].props]
        exact = [points(q, O, skin, corners) for q in rows]
        for step in (8, 4, 2, 1):
            off = 0
            for i in range(GRID):
                if i % step == 0:
                    continue
                a = i // step * step
                near = points(between(rows[a], rows[a + step], (i - a) / step), O, skin, corners)
                off = max(off, max(np.linalg.norm(x - y, axis=1).max() for x, y in zip(near, exact[i])))
            if off < TOLERANCE:
                break
        c, w, h, d = mv.frame(r)
        q = rows[::step]
        assert np.abs(q[:, :, 4:7]).max() < 32767 / PLACE and q[:, :, 7].max() < 32767 / SIZE, name + ' is too large'
        q = np.round(q * ([TURN] * 4 + [PLACE] * 3 + [SIZE])).astype('<i2')
        out[name] = (dict(n=len(q), loop=mv.loop, camera=[mv.yaw, mv.pitch], look=c.round(4).tolist(),
                          half=[round(float(v), 4) for v in (w, h, d)], props=kit),
                     q, {props.key(p[0]): p[0] for p in Ps[0].props}, off)
    return key, out


def read_moves(path):
    data = path.read_bytes()
    n = struct.unpack('<I', data[4:8])[0]
    head, num = json.loads(data[8:8 + n]), np.frombuffer(data, '<i2', offset=8 + n)
    out = {}
    for k, m in head['moves'].items():
        at = m.pop('at')
        w = 8 * (len(head['bones']) + len(m['props']))
        out[k] = (m, num[at:at + m['n'] * w].reshape(m['n'], -1, 8), {}, 0)
    return out


def write_moves(keys, only=None):
    names = list(moves.MOVES)
    todo = [n for n in names if not only or n in only]
    jobs = [(k, todo[i::PARTS]) for k in keys for i in range(PARTS)]
    found, kit = {k: {} for k in keys}, {}
    with ProcessPoolExecutor(4) as ex:
        for k, out in ex.map(some_moves, jobs):
            found[k].update(out)
    for k in keys:
        folder, pack = PACKS[k]
        path = ROOT / 'Assets' / folder / ('motion_%s.bin' % pack)
        if only:                                             # the others stay as they are
            found[k] = {**read_moves(path), **found[k]}
        head = dict(format='BXP', version=1, bones=BONES, origin=origins(Rig(k)).round(5).tolist(), parent=parents(),
                    unit=dict(turn=TURN, place=PLACE, size=SIZE), moves={})
        blob, at, worst = [], 0, (0, '')
        for n in names:
            m, q, own, off = found[k][n]
            head['moves'][n] = dict(at=at, **m)
            blob.append(q.tobytes())
            at += q.size
            kit.update(own)
            worst = max(worst, (off, n))
        hj = json.dumps(head, separators=(',', ':')).encode()
        hj += b' ' * (-(8 + len(hj)) % 4)
        path.write_bytes(b'BXP1' + struct.pack('<I', len(hj)) + hj + b''.join(blob))
        steps = [found[k][n][0]['n'] for n in names]
        print('%-6s %d exercises, %.1f MB, %s moments; furthest off between two: %.1f mm (%s)' % (
            k, len(names), path.stat().st_size / 1e6, {s: steps.count(s) for s in sorted(set(steps))}, worst[0] * 1000, worst[1]))
    return kit


def write_props(kit):
    ms = []
    for k in sorted(kit):
        P, N, I = props.mesh(kit[k])
        T = np.cross(N, [0, 1, 0])
        T = np.where(np.linalg.norm(T, axis=1, keepdims=True) < 1e-6, [1.0, 0, 0], T)
        ms.append(dict(id=k, P=P, N=N, UV=np.zeros((len(P), 2)), T=T, S=np.ones(len(P)), I=I, sub=[('prop', 0, I.size)]))
    out = ROOT / 'Assets/Motion/props.bxm'
    out.parent.mkdir(exist_ok=True)
    bxm.write(out, ms)
    print('equipment: %d pieces, %d triangles, %.1f MB' % (len(ms), sum(len(m['I']) for m in ms), out.stat().st_size / 1e6))


def deep_weights(r, M, ident):
    """a deep muscle follows the bones under the skin round it, on its own side of the body"""
    X, I = M['positions'], M['indices']
    s = r.P[:, 0]
    ok = s > -.004 if ident.endswith('_l') else s < .004 if ident.endswith('_r') else np.ones(len(s), bool)
    ok = np.flatnonzero(ok)[::3]
    d, j = cKDTree(r.P[ok]).query(X, k=24)
    g = np.exp(-.5 * (d / (d[:, :1] + .012)) ** 2)
    W = np.zeros((len(X), len(BONES)))
    for a in range(j.shape[1]):
        v = ok[j[:, a]]
        for b in range(4):
            np.add.at(W, (np.arange(len(X)), r.ix[v, b]), g[:, a] * r.w[v, b])
    W /= W.sum(1, keepdims=True)
    e = np.unique(np.sort(np.concatenate([I[:, [0, 1]], I[:, [1, 2]], I[:, [2, 0]]]), 1), axis=0)
    n = np.bincount(e.ravel(), minlength=len(X))[:, None]
    for _ in range(12):                                      # even across the muscle
        S = np.zeros_like(W)
        np.add.at(S, e[:, 0], W[e[:, 1]])
        np.add.at(S, e[:, 1], W[e[:, 0]])
        W = np.where(n > 0, .5 * W + .5 * S / np.maximum(n, 1), W)
    from rig import four
    return np.concatenate(four(W), 1)


def write_skins(key):
    t0 = time.time()
    folder, pack = PACKS[key]
    D = ROOT / 'Assets' / folder
    r = Rig(key)
    top = np.concatenate([r.ix, r.w], 1)
    (sid, surf), = bxm.read(D / 'surface.bxm')[1].items()
    assert len(surf['positions']) == len(top) and np.abs(surf['positions'] - r.P).max() < 1e-4, 'another surface: run rig.py'
    deep = bxm.read(D / 'deep.bxm')[1]
    low = {k: deep_weights(r, m, k) for k, m in deep.items()}
    np.concatenate([top] + list(low.values())).tofile(D / 'skin.bin')
    # the app's pack: the same skin cut into its muscles, and the same deep muscles
    app = bxm.read(D / ('body_%s.bxm' % pack))[1]
    tree, rows, far = cKDTree(r.P), [], 0
    for k, m in app.items():
        X = m['positions']
        if k in deep:
            d, j = (np.linalg.norm(deep[k]['positions'] - X, axis=1), np.arange(len(X))) if len(X) == len(low[k]) else (None, None)
            if d is None or d.max() > .001:
                d, j = cKDTree(deep[k]['positions']).query(X)
            rows.append(low[k][j])
        else:
            d, j = tree.query(X)
            rows.append(top[j])
        far = max(far, d.max())
    np.concatenate(rows).tofile(D / ('skin_%s.bin' % pack))
    return '%-6s skin: %d + %d points for the web, %d for the app (at most %.2f mm from their twin), %.0f s' % (
        key, len(top), sum(map(len, low.values())), sum(map(len, rows)), far * 1000, time.time() - t0)


if __name__ == '__main__':
    a = sys.argv[1:]
    keys = [k for k in a if k in PACKS] or list(PACKS)
    if '--moves' not in a:
        with ProcessPoolExecutor(3) as ex:
            for line in ex.map(write_skins, keys):
                print(line, flush=True)
    if '--skins' not in a:
        only = a[a.index('--only') + 1:] if '--only' in a else None
        kit = write_moves(keys, only)
        if len(keys) == len(PACKS) and not only:
            write_props(kit)
