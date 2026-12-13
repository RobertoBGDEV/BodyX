"""
Tape-measure girths of the clay surface, compared with classic physique ratios.

Each girth is the perimeter of the convex hull of a thin horizontal slab of surface vertices (what a
tape pulls round), restricted by the per-vertex muscle labels so the arms never count in the chest or
waist and the torso never counts in the arm. The left side is measured (the build is mirrored).

Ratios to the chest after John McCallum's "Keys to Progress" proportions (hips 85%, waist 70%,
thigh 53%, neck 37%, upper arm 36%, calf 34%, forearm 29% of the chest; chest 6.5 x wrist). They are
a classic aesthetic yardstick, not a measured norm.

  python measure.py <skin dir> <pack catalog.json> [--json out.json]
"""
import sys
import os
import json
import numpy as np
from scipy.spatial import ConvexHull

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'anatomy-pipeline'))
try:
    import bpy  # noqa: F401  (bxm_py's tangent helpers import mathutils under bpy builds)
except ImportError:
    pass
import bxm_py

IDEAL = dict(hips=0.85, waist=0.70, thigh=0.53, neck=0.37, upper_arm=0.36, calf=0.34, forearm=0.29)
ARM = {'shoulders', 'biceps', 'triceps', 'forearms', 'hands'}
UPPER_ARM = {'biceps', 'triceps'}
FOREARM = {'forearms'}
LEG = {'quads', 'hamstrings', 'adductors', 'glutes', 'calves', 'shins', 'feet', 'deep_hip', 'hip_flexors'}


def hull_cm(Q):
    if len(Q) < 12:
        return float('nan')
    try:
        return ConvexHull(Q).area * 100
    except Exception:
        return float('nan')


def main():
    skin, catp = sys.argv[1], sys.argv[2]
    P = bxm_py.read(os.path.join(skin, 'surface.bxm'))[1]['body_surface']['positions']
    names = json.load(open(os.path.join(skin, 'surface_labels.json')))['labels']
    lab = np.fromfile(os.path.join(skin, 'surface_labels.bin'), dtype=np.uint16)
    grp_of = {s['id']: s.get('group') for s in json.load(open(catp))['structures']}
    g = np.array([grp_of.get(n.split('#')[0]) or n for n in names])[lab]
    arm = np.isin(g, list(ARM))
    leg = np.isin(g, list(LEG))
    y0, y1 = P[:, 1].min(), P[:, 1].max()
    H = y1 - y0
    # arm vertices without a muscle label (hands, the skin between): nearer the arm than the torso midline
    unl = np.isin(g, ['none', 'bone'])
    armish = arm | (unl & (np.abs(P[:, 0]) > 0.21) & (P[:, 1] > y0 + 0.42 * H) & (P[:, 1] < y0 + 0.82 * H))
    left = P[:, 0] > 0

    def slab(y, sel, w=0.004):
        return sel & (np.abs(P[:, 1] - y) < w)

    def scan(lo, hi, sel, ax=(0, 2), fn=max, step=0.005):
        best = None
        for y in np.arange(y0 + lo * H, y0 + hi * H, step):
            v = hull_cm(P[slab(y, sel)][:, list(ax)])
            if v == v and (best is None or fn(v, best[0]) == v):
                best = (v, y)
        return best or (float('nan'), float('nan'))

    m = {}
    m['height'] = (H * 100, y1)
    m['chest'] = scan(0.70, 0.78, ~armish)                      # under the armpits, round the lats
    m['waist'] = scan(0.56, 0.64, ~armish, fn=min)              # narrowest between ribs and hips
    m['hips'] = scan(0.48, 0.56, ~armish)                       # round the glutes
    m['thigh'] = scan(0.40, 0.47, left & leg & ~armish)         # just below the gluteal fold
    m['calf'] = scan(0.18, 0.30, left & leg)
    m['upper_arm'] = scan(0.62, 0.76, left & np.isin(g, list(UPPER_ARM)))
    m['forearm'] = scan(0.50, 0.62, left & armish & ~np.isin(g, list(UPPER_ARM)))
    m['wrist'] = scan(0.46, 0.53, left & armish, fn=min)
    m['neck'] = scan(0.86, 0.92, np.abs(P[:, 0]) < 0.09, fn=min)
    chest = m['chest'][0]
    print('%-10s %7s %7s %7s %9s' % ('', 'cm', 'y (m)', '/chest', 'McCallum'))
    for k, (v, y) in m.items():
        r = v / chest if k not in ('height', 'chest') else float('nan')
        ideal = IDEAL.get(k)
        print('%-10s %7.1f %7.2f %7s %9s' % (k, v, y, '' if r != r else '%.2f' % r,
                                             '' if ideal is None else '%.2f' % ideal))
    if m['wrist'][0] == m['wrist'][0]:
        print('chest / wrist %.2f (McCallum 6.5)' % (chest / m['wrist'][0]))
    if '--json' in sys.argv:
        json.dump({k: dict(cm=round(v, 1), y=round(float(y), 3)) for k, (v, y) in m.items()},
                  open(sys.argv[sys.argv.index('--json') + 1], 'w'), indent=1)


if __name__ == '__main__':
    main()
