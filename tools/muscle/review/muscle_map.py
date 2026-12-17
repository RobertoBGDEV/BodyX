"""Muscle map colours for the review renderer: every muscle a bold colour, neighbours never the same colour, and a
dark outline wherever the label changes (the look of a colour-coded anatomy chart).

  python muscle_map.py <surface dir> <out.f32> [--palette palette.json] [--save-palette palette.json]
                       [--outline 1] [--group]

  surface dir      surface.bxm + surface_labels.{json,bin} (a studio_muscles.py / group_lines.py output)
  out.f32          float32 linear RGB per surface vertex, for review.js's vcol parameter
  --palette        reuse a colour assignment (so two builds of the same body compare colour for colour)
  --save-palette   write the assignment used
  --outline        outline width in edge rings (0: none)
  --group          colour by training group (the app's group highlight) instead of by muscle

When the surface dir holds the app pack's catalog (catalog_clay.json from clay_pack.py), its chart colours
(mapColor, groupColor) are used, so the renders show the app's own map. Points on a cut border (cut_borders.py
doubles them) count as touching.
"""
import sys
import os
import json
import hashlib
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'anatomy-pipeline'))
import bxm_py  # noqa: E402

# bold, well-separated colours in the spirit of hand-coloured anatomy charts
PALETTE = ['#e5533d', '#f08c2e', '#f4c430', '#9bc53d', '#2fa36b', '#1fb5ad', '#3a9ad9', '#3f5fbf', '#8a5cc7', '#d45ba8',
           '#f4a6a0', '#b08a5a', '#8c2f39', '#6a4c93']
CLAY = (0.86, 0.855, 0.84)
BARE = ('bone', 'none', 'head')


def hexrgb(h):
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5))


def base(n):
    n = n.split('#')[0]
    return n[:-2] if n.endswith(('_l', '_r')) else n


def main():
    argv = sys.argv[1:]
    d, out = argv[0], argv[1]
    opt = {argv[i]: argv[i + 1] for i in range(2, len(argv) - 1) if argv[i].startswith('--')}
    meta = json.load(open(os.path.join(d, 'surface_labels.json')))
    L = np.fromfile(os.path.join(d, 'surface_labels.bin'), dtype=np.uint16).astype(np.int64)
    _, M = bxm_py.read(os.path.join(d, 'surface.bxm'))
    T = M['body_surface']['indices'].reshape(-1, 3).astype(np.int64)
    names = meta['labels']
    if '--group' in argv:
        cat = json.load(open(os.path.join(HERE, '..', '..', '..', 'Assets', 'Anatomy', 'catalog.json')))
        items = cat if isinstance(cat, list) else cat.get('structures', [])
        grp = {s['id']: s.get('group') for s in items if isinstance(s, dict)}
        key = [n if n in BARE else (grp.get(n.split('#')[0]) or base(n)) for n in names]
    else:
        key = [n if n in BARE else base(n) for n in names]       # a muscle's segments share its colour (as the app)
    keys = sorted({k for k in key if k not in BARE})
    kid = {k: i for i, k in enumerate(keys)}
    lk = np.array([kid.get(k, -1) for k in key])
    V = lk[L]
    # which colour keys touch (an edge joins them, or two copies of a point on a cut border)
    e = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    P = M['body_surface']['positions']
    _, weld = np.unique(np.round(P, 6), axis=0, return_inverse=True)
    weld = weld.ravel()
    o = np.argsort(weld, kind='stable')
    twin = weld[o[1:]] == weld[o[:-1]]
    e = np.vstack([e, np.stack([o[:-1][twin], o[1:][twin]], 1)])
    a, b = V[e[:, 0]], V[e[:, 1]]
    m = (a != b) & (a >= 0) & (b >= 0)
    nb = {i: set() for i in range(len(keys))}
    for x, y in set(zip(a[m].tolist(), b[m].tolist())):
        nb[x].add(y)
        nb[y].add(x)
    pal = json.load(open(opt['--palette'])) if '--palette' in opt else {}
    pack = os.path.join(d, 'catalog_clay.json')
    if os.path.exists(pack) and '--palette' not in opt:
        field = 'groupColor' if '--group' in argv else 'mapColor'
        for x in json.load(open(pack))['structures']:
            if x.get(field):
                pal[x['group'] if '--group' in argv else base(x['id'])] = x[field]
    col = {}
    # greedy colouring, most-connected first, a stable hash breaking ties; a saved palette wins where it fits
    order = sorted(range(len(keys)), key=lambda i: (-len(nb[i]), hashlib.md5(keys[i].encode()).hexdigest()))
    for i in order:
        used = {col[j] for j in nb[i] if j in col}
        want = pal.get(keys[i])
        if want is not None and want not in used:
            col[i] = want
            continue
        start = int(hashlib.md5(keys[i].encode()).hexdigest(), 16) % len(PALETTE)
        free = [c for c in range(len(PALETTE)) if PALETTE[(start + c) % len(PALETTE)] not in used]
        col[i] = PALETTE[(start + (free[0] if free else 0)) % len(PALETTE)]
    if '--save-palette' in opt:
        json.dump({keys[i]: c for i, c in col.items()}, open(opt['--save-palette'], 'w'), indent=0)
    rgb = np.array([hexrgb(col[i]) for i in range(len(keys))] + [CLAY])
    rgb = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)    # sRGB -> linear (the renderer's space)
    C = rgb[np.where(V >= 0, V, len(keys))].copy()
    # outline: vertices with a neighbour of another label (the label itself, so rectus blocks get their lines)
    width = int(opt.get('--outline', 1))
    edge = np.zeros(len(L), bool)
    diff = L[e[:, 0]] != L[e[:, 1]]
    both_bare = np.isin(np.array(names, object)[L[e[:, 0]]], BARE) & np.isin(np.array(names, object)[L[e[:, 1]]], BARE)
    diff &= ~both_bare
    edge[e[diff, 0]] = True
    edge[e[diff, 1]] = True
    for _ in range(max(0, width - 1)):
        grow = edge.copy()
        grow[e[edge[e[:, 0]], 1]] = True
        grow[e[edge[e[:, 1]], 0]] = True
        edge = grow
    if width > 0:
        C[edge] *= 0.28
    C.astype(np.float32).tofile(out)
    print('wrote %s: %d colour keys, %d outline vertices' % (out, len(keys), edge.sum()))


if __name__ == '__main__':
    main()
