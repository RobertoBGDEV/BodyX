"""
The clay athlete as an app pack: the labelled clay surface (skin.py + pose.py, or ai_surface.py) split into
one mesh per muscle, with a catalog in the anatomy catalog's format, so the iOS sculpture view loads,
picks, tints and frames it like any other model variant (tap a muscle, a group, an exercise, heat maps).

  python clay_pack.py -- <surface dir> <anatomy catalog.json> <out dir> [--name clay]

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
- Every submesh is material "clay" (matte white, tinted for highlights by the app).
"""
import sys
import os
import json
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'anatomy-pipeline'))
import bxm_py  # noqa: E402

SHELL = 'clay_body'


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    if len(argv) < 3:
        raise SystemExit(__doc__)
    src, cat_path, out = argv[:3]
    name = argv[argv.index('--name') + 1] if '--name' in argv else 'clay'
    _, m = bxm_py.read(os.path.join(src, 'surface.bxm'))
    s = m['body_surface']
    P = s['positions'].astype(np.float64)
    N = s['normals'].astype(np.float64)
    T = s['indices'].reshape(-1, 3).astype(np.int64)
    names = json.load(open(os.path.join(src, 'surface_labels.json')))['labels']
    lab = np.fromfile(os.path.join(src, 'surface_labels.bin'), np.uint16).astype(np.int64)
    if len(lab) != len(P):
        raise SystemExit('labels (%d) do not match the surface (%d vertices)' % (len(lab), len(P)))
    cat = json.load(open(cat_path))
    by_id = {x['id']: x for x in cat['structures']}

    # label -> structure id (muscles the catalog knows; everything else is the shell)
    sid = []
    for nm in names:
        base = nm.split('#')[0]
        e = by_id.get(base)
        sid.append(base if e is not None and e.get('tissue') == 'muscle' else SHELL)
    sid = np.array(sid, dtype=object)

    a, b, c = lab[T[:, 0]], lab[T[:, 1]], lab[T[:, 2]]
    tl = np.where((b == c) & (a != b), b, a)                 # majority of the three corners, else the first
    tri_sid = sid[tl]

    meshes, structures = [], []
    order = sorted(set(tri_sid.tolist()), key=lambda k: (k != SHELL, k))
    for k in order:
        tris = T[tri_sid == k]
        used, inv = np.unique(tris.ravel(), return_inverse=True)
        Pk, Nk = P[used], N[used]
        Tk = inv.reshape(-1, 3)
        UV = np.zeros((len(Pk), 2))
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
        e.update(geo)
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
    nm = sum(1 for x in structures if x['tissue'] == 'muscle')
    print('wrote %s: %d meshes (%d muscles + body), %d triangles, %.1f MB'
          % (out, len(meshes), nm, sum(x['triangles'] for x in structures), os.path.getsize(bxm_path) / 1e6))


if __name__ == '__main__':
    main()
