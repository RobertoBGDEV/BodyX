"""Contact sheets of the movements for looking at: each exercise at the start, middle and end.
  python sheet.py OUT.png [--body clay|fit|woman] [--side] [--size 300] [--at 0,.5,1] exercise-id ...   (needs numba and Pillow)"""
import sys
import numpy as np
from PIL import Image, ImageDraw

import preview as pv
import props
from pose import Rig
import moves

RIGS, MESH = {}, {}


def rig(key):
    if key not in RIGS:
        RIGS[key] = Rig(key)
    return RIGS[key]


def scene(P):
    r = P.rig
    Q, K = pv.skin(r.P, r.N, r.ix, r.w, pv.matrices(P.bones()))
    out = [(Q, K, r.I, np.array([.82, .84, .88]))]
    for name, at, R, st, _ in P.props:
        k = props.key(name)
        if k not in MESH:
            MESH[k] = props.mesh(name)
        p, n, i = MESH[k]
        if st is not None:
            p = p * np.array([1, st, 1])
        out.append((p @ R.T + at, n @ R.T, i, np.array([.45, .62, .95])))
    return out


def picture(key, name, at=(0, .5, 1), size=300, side=False, tall=1.15):
    r, m = rig(key), moves.MOVES[name]
    Ps = [m.pose(r, p) for p in at]
    cam = m.camera(r, size / (size * tall))
    yaw, pitch, target, dist = cam
    if side:
        yaw, pitch = side, 4
    ims = [pv.draw(scene(P), pv.camera(yaw, pitch, target, dist), (size, int(size * tall))) for P in Ps]
    return np.hstack(ims), [P.note for P in Ps], [P.angles() for P in Ps]


if __name__ == '__main__':
    a = sys.argv[1:]
    opt = lambda k, d: a[a.index(k) + 1] if k in a else d
    size, body = int(opt('--size', 300)), opt('--body', 'clay')
    at = [float(x) for x in opt('--at', '0,.5,1').split(',')]
    side = float(opt('--side', 0)) if '--side' in a else False
    skip = {a.index(k) + 1 for k in ('--size', '--body', '--at', '--side', '--cols') if k in a}
    ids = [x for i, x in enumerate(a[1:], 1) if not x.startswith('--') and i not in skip]
    rows = []
    for n in ids:
        im, notes, ang = picture(body, n, at, size, side)
        im = Image.fromarray(im)
        ImageDraw.Draw(im).text((6, 4), n, fill=(255, 220, 120))
        rows.append(np.asarray(im))
        L = ang[0]['l'], ang[-1]['l'], ang[0]['r'], ang[-1]['r']
        print('%-26s' % n, 'lean %d>%d' % (ang[0]['lean'], ang[-1]['lean']),
              ' '.join('%s %d>%d' % (k, L[0][k], L[1][k]) + ('' if abs(L[0][k] - L[2][k]) + abs(L[1][k] - L[3][k]) < 4 else '|%d>%d' % (L[2][k], L[3][k]))
                       for k in ('elbow', 'shoulder', 'side', 'wrist', 'twist', 'knee', 'hip', 'ankle')), [x for x in notes if x] or '')
    cols = int(opt('--cols', 1)) if '--cols' in a else (2 if len(rows) > 3 else 1)
    while len(rows) % cols:
        rows.append(rows[0] * 0)
    Image.fromarray(np.vstack([np.hstack(rows[i:i + cols]) for i in range(0, len(rows), cols)])).save(a[0])
