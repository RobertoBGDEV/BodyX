"""
The clay athlete as an app pack: the labelled clay surface (skin.py + pose.py, or ai_surface.py) split into
one mesh per muscle, with a catalog in the anatomy catalog's format, so the iOS sculpture view loads,
picks, tints and frames it like any other model variant (tap a muscle, a group, an exercise, heat maps).

  python clay_pack.py -- <surface dir> <anatomy catalog.json> <out dir> [--name clay] [--shared <dir>,<dir>...]

<surface dir> holds surface.bxm + surface_labels.{json,bin}. Writes <out dir>/body_<name>.bxm and
<out dir>/catalog_<name>.json.

- Each triangle goes to the label most of its corners carry (ties: the first corner). Segments of one muscle
  (rectus_abdominis_muscle_l#1, #2 ...) join into that muscle's mesh.
- Vertices on a border are duplicated with their original normals, so the shading stays seamless.
- Unlabelled skin (head, hands, feet, and labels the catalog does not know) becomes one structure,
  clay_body, tissue "skin": always drawn, never picked.
- Muscle entries copy the anatomy catalog's names, groups, functions and definitions; their bounds,
  centre, radius and triangle count are measured on the clay mesh. Every muscle is on the surface, so
  layer 0, exposure 1, and no covering muscles (nothing steps aside).
- Every submesh is material "clay" (matte white, tinted for highlights by the app). Texture coordinates: with
  <surface dir>/fibres.bin (fibres.py), each muscle's fibre coordinates (across and along its fibres, in tiles of
  the atlas's fibre texture), so the app can draw a selected muscle's fibres; tangents follow them. Without it the
  surface's own are kept (on a cut surface, cut_borders.py, u is each point's distance to the nearest border).
- Deep muscles (<surface dir>/deep.bxm from studio_muscles.py --deep, if present) are added as their own
  meshes, layer 2 and exposure 0: they never reach the skin, so the app draws them only when they are
  selected or worked by an exercise, seen through the translucent surface (an x-ray view). They keep deep.bxm's
  texture coordinates (fibres.py gives them the atlas's fibre coordinates).
- A muscle listed in a reference file (tools/muscle/data/*.json, e.g. lower_body.json) takes its `function`
  from the reference's action, which replaces the atlas's coarse category ("Adductor", "Biarticular").
- Chart colours for the muscle map (the colour-coded anatomy chart view): every surface muscle gets `mapColor`
  and `groupColor` (hex), so that two muscles (or two training groups) whose skin touches never share a colour,
  while a muscle's two sides and its segments do. Touching is read on the surface, by edge and by position (a
  cut border, cut_borders.py, doubles its points). With --shared (the labelled surface dirs of the other bodies),
  the colouring runs over all of them: no two muscles (or groups) that touch on any body share a colour, and every
  body packed with the same list gets the same colours, so switching bodies keeps them.
"""
import sys
import os
import json
import hashlib
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'anatomy-pipeline'))
import bxm_py  # noqa: E402

SHELL = 'clay_body'
# bold colours in the spirit of hand-coloured anatomy charts, each at least 21 CIELAB units from every other
# and well away from the clay (as tools/muscle/review/muscle_map.py)
PALETTE = ['#e5533d', '#f08c2e', '#f4c430', '#9bc53d', '#2fa36b', '#1fb5ad', '#3a9ad9', '#3f5fbf', '#8a5cc7', '#d45ba8',
           '#f4a6a0', '#b08a5a', '#8c2f39', '#6a4c93']


def lab(hexes):
    """CIELAB (D65) of sRGB hex colours, for colour differences."""
    c = np.array([[int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5)] for h in hexes])
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    xyz = c @ np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]).T
    xyz /= np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], 1)


def touching(P, T, vkey, nkeys):
    """For each key index, the set of key indices whose skin touches it: by a shared edge, or by position (a cut
    border, cut_borders.py, doubles its points). vkey: each vertex's key index (-1: none)."""
    e = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    _, weld = np.unique(np.round(P, 6), axis=0, return_inverse=True)
    weld = weld.ravel()
    o = np.argsort(weld, kind='stable')
    twin = weld[o[1:]] == weld[o[:-1]]                       # the copies of a point on a cut border
    a = np.concatenate([vkey[e[:, 0]], vkey[o[:-1][twin]]])
    b = np.concatenate([vkey[e[:, 1]], vkey[o[1:][twin]]])
    m = (a != b) & (a >= 0) & (b >= 0)
    nb = {i: set() for i in range(nkeys)}
    for x, y in set(zip(a[m].tolist(), b[m].tolist())):
        nb[x].add(y)
        nb[y].add(x)
    return nb


def colour_graph(nb, keys):
    """key -> hex colour: greedy graph colouring, most-connected key first, so two keys that touch never share a
    colour; of the free colours, the one most unlike the neighbours' (CIELAB distance, enough at 45), a stable hash
    choosing among equals."""
    h = lambda k: hashlib.md5(k.encode()).hexdigest()
    col = {}
    lab_of = dict(zip(PALETTE, lab(PALETTE)))
    for i in sorted(range(len(keys)), key=lambda i: (-len(nb[i]), h(keys[i]))):
        near = [lab_of[col[j]] for j in nb[i] if j in col]
        start = int(h(keys[i]), 16) % len(PALETTE)

        def score(r):
            c = PALETTE[(start + r) % len(PALETTE)]
            d = min((float(np.linalg.norm(lab_of[c] - x)) for x in near), default=99.0)
            return (-min(d, 45.0), r)
        col[i] = PALETTE[(start + min(range(len(PALETTE)), key=score)) % len(PALETTE)]
    return {keys[i]: c for i, c in col.items()}


def read_labelled(src):
    """A labelled surface dir (surface.bxm + surface_labels.{json,bin}): positions, normals, uvs, triangles, label
    names and each vertex's label."""
    _, m = bxm_py.read(os.path.join(src, 'surface.bxm'))
    s = m['body_surface']
    P = s['positions'].astype(np.float64)
    T = s['indices'].reshape(-1, 3).astype(np.int64)
    names = json.load(open(os.path.join(src, 'surface_labels.json')))['labels']
    lab = np.fromfile(os.path.join(src, 'surface_labels.bin'), np.uint16).astype(np.int64)
    if len(lab) != len(P):
        raise SystemExit('labels (%d) do not match the surface (%d vertices) in %s' % (len(lab), len(P), src))
    return P, s['normals'].astype(np.float64), s['uvs'].astype(np.float64), T, names, lab


def structure_ids(names, by_id):
    """label -> structure id (muscles the catalog knows; everything else is the shell)."""
    sid = []
    for nm in names:
        base = nm.split('#')[0]
        e = by_id.get(base)
        sid.append(base if e is not None and e.get('tissue') == 'muscle' else SHELL)
    return np.array(sid, dtype=object)


def chart_colours(bodies, by_id):
    """Chart colours by muscle (both sides and all segments share the catalog's base) and by training group, over
    one or more labelled surfaces [(P, T, structure id per label, labels)]: two keys that touch on any of them never
    share a colour, and every body packed with the same surfaces gets the same colours.
    Returns {field: (catalog key, {key: hex})}."""
    out = {}
    for field, of in (('mapColor', 'base'), ('groupColor', 'group')):
        per = [[by_id[x][of] if x != SHELL else None for x in sid] for _, _, sid, _ in bodies]
        keys = sorted({k for lk in per for k in lk if k})
        kid = {k: i for i, k in enumerate(keys)}
        nb = {i: set() for i in range(len(keys))}
        for (P, T, _, lab), lk in zip(bodies, per):
            vkey = np.array([kid[k] if k else -1 for k in lk], np.int64)[lab]
            for i, js in touching(P, T, vkey, len(keys)).items():
                nb[i] |= js
        out[field] = (of, colour_graph(nb, keys))
    return out


def actions():
    """base -> action sentence, from the curated muscle references in tools/muscle/data."""
    out = {}
    d = os.path.join(HERE, 'data')
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if f.endswith('.json'):
            for x in json.load(open(os.path.join(d, f))).get('muscles', []):
                out[x['base']] = x['action']
    return out


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    if len(argv) < 3:
        raise SystemExit(__doc__)
    src, cat_path, out = argv[:3]
    name = argv[argv.index('--name') + 1] if '--name' in argv else 'clay'
    P, N, UV0, T, names, lab = read_labelled(src)       # UV0: cut_borders.py's u = metres to the nearest border
    fib_path = os.path.join(src, 'fibres.bin')
    if os.path.exists(fib_path):                        # fibres.py: fibre texture coordinates (NaN off the muscles)
        F = np.fromfile(fib_path, '<f2').astype(np.float64).reshape(-1, 2)
        if len(F) != len(P):
            raise SystemExit('fibres.bin (%d) does not match the surface (%d vertices) in %s' % (len(F), len(P), src))
        UV0 = np.where(np.isfinite(F), F, 0.0)
    cat = json.load(open(cat_path))
    by_id = {x['id']: x for x in cat['structures']}
    act = actions()
    for x in by_id.values():
        if x.get('tissue') == 'muscle' and x.get('base') in act:
            x['function'] = act[x['base']]

    sid = structure_ids(names, by_id)

    # chart colours: by muscle (both sides, all segments) and by training group; with --shared, over this body and the
    # other bodies listed, so that all of them get the same colours
    bodies = [(P, T, sid, lab)]
    if '--shared' in argv:
        for d in argv[argv.index('--shared') + 1].split(','):
            if d and os.path.abspath(d) != os.path.abspath(src):
                P2, _, _, T2, names2, lab2 = read_labelled(d)
                bodies.append((P2, T2, structure_ids(names2, by_id), lab2))
    colours = chart_colours(bodies, by_id)

    a, b, c = lab[T[:, 0]], lab[T[:, 1]], lab[T[:, 2]]
    tl = np.where((b == c) & (a != b), b, a)                 # majority of the three corners, else the first
    tri_sid = sid[tl]

    meshes, structures = [], []
    order = sorted(set(tri_sid.tolist()), key=lambda k: (k != SHELL, k))
    for k in order:
        tris = T[tri_sid == k]
        used, inv = np.unique(tris.ravel(), return_inverse=True)
        Pk, Nk, UV = P[used], N[used], UV0[used]
        Tk = inv.reshape(-1, 3)
        Tg, Sg = bxm_py.tangents(Pk, Nk, UV, Tk)
        meshes.append(dict(id=k, P=Pk, N=Nk, UV=UV, T=Tg, S=Sg, I=Tk.astype(np.uint32), sub=[('clay', 0, Tk.size)]))
        lo, hi = Pk.min(0), Pk.max(0)
        ctr = 0.5 * (lo + hi)
        geo = dict(center=[round(float(v), 5) for v in ctr], radius=round(float(np.linalg.norm(Pk - ctr, axis=1).max()), 5),
                   min=[round(float(v), 5) for v in lo], max=[round(float(v), 5) for v in hi], triangles=int(len(Tk)))
        if k == SHELL:
            e = dict(id=SHELL, name='Clay body', latin=None, base='Clay body', side='c', tissue='skin', group='skin',
                     layer=0, exposure=1.0, function=None, target=None, under=[])
        else:
            e = {f: v for f, v in by_id[k].items() if f not in ('covered', 'covered_by')}
            e.update(layer=0, exposure=1.0)
            for field, (of, cmap) in colours.items():
                e[field] = cmap[e[of]]
        e.update(geo)
        structures.append(e)

    deep_path = os.path.join(src, 'deep.bxm')
    if os.path.exists(deep_path) and '--no-deep' not in argv:
        _, D = bxm_py.read(deep_path)
        for k in sorted(D):
            if k not in by_id or by_id[k].get('tissue') != 'muscle' or any(x['id'] == k for x in structures):
                continue
            d = D[k]
            Pk, Nk = d['positions'].astype(np.float64), d['normals'].astype(np.float64)
            Tk = d['indices'].reshape(-1, 3).astype(np.int64)
            UV = d['uvs'].astype(np.float64)
            Tg, Sg = bxm_py.tangents(Pk, Nk, UV, Tk)
            meshes.append(dict(id=k, P=Pk, N=Nk, UV=UV, T=Tg, S=Sg, I=Tk.astype(np.uint32), sub=[('clay', 0, Tk.size)]))
            lo, hi = Pk.min(0), Pk.max(0)
            ctr = 0.5 * (lo + hi)
            e = {f: v for f, v in by_id[k].items() if f not in ('covered', 'covered_by')}
            e.update(layer=max(2, int(by_id[k].get('layer') or 2)), exposure=0.0,
                     center=[round(float(v), 5) for v in ctr], radius=round(float(np.linalg.norm(Pk - ctr, axis=1).max()), 5),
                     min=[round(float(v), 5) for v in lo], max=[round(float(v), 5) for v in hi], triangles=int(len(Tk)))
            structures.append(e)

    os.makedirs(out, exist_ok=True)
    bxm_path = os.path.join(out, 'body_%s.bxm' % name)
    bxm_py.write(bxm_path, meshes)
    lo = np.min([x['min'] for x in structures], 0)
    hi = np.max([x['max'] for x in structures], 0)
    catalog = dict(source=cat.get('source', '') + ' | clay surface: tools/muscle (clay_pack.py)',
                   attribution=cat.get('attribution', []),
                   bounds=dict(min=[round(float(v), 5) for v in lo], max=[round(float(v), 5) for v in hi]),
                   structures=structures, definitions=cat.get('definitions', {}))
    json.dump(catalog, open(os.path.join(out, 'catalog_%s.json' % name), 'w'), indent=1)
    nm = sum(1 for x in structures if x['tissue'] == 'muscle' and x['layer'] == 0)
    nd = sum(1 for x in structures if x['tissue'] == 'muscle' and x['layer'] > 0)
    print('wrote %s: %d meshes (%d surface muscles, %d deep, + body), %d triangles, %.1f MB'
          % (out, len(meshes), nm, nd, sum(x['triangles'] for x in structures), os.path.getsize(bxm_path) / 1e6))


if __name__ == '__main__':
    main()
