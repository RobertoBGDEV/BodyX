"""
Use an external body mesh (for example an image-to-3D model from 3D AI Studio) as the clay athlete's
surface, with this project's muscle labels carried over so tap-to-highlight keeps working.

  1. import    the GLB/GLTF/OBJ through Blender, all mesh objects joined, glTF Y-up turned to the pack
               frame (x = subject's left, y up, z forward). Which horizontal axis is left-right and which
               way the figure faces are found from the mesh itself (shoulder width; the toes lie in front
               of the ankles), so a model that comes in sideways or backwards is turned round.
  2. fit       scaled to the reference surface's height, feet on its floor, centred on it; duplicate
               vertices merged; decimated (Blender collapse) to about the reference's vertex count.
  3. register  the labelled reference surface (a finished clay build: skin.py, then pose.py) is drawn
               onto the new mesh by non-rigid ICP: nearest points both ways (source -> target and
               target -> source, only between points that face the same way), the pulls diffused over the
               reference's own mesh graph (so an arm never drags the flank beside it), coarse to fine.
  4. labels    every new vertex takes the label of the nearest registered reference vertex that faces
               the same way, then a few rounds of majority vote remove speckle.
  2b. symmetric (optional, --symmetric) the body is turned so its own plane of symmetry is x = 0.001, then
               drawn onto its own mirror image (the registration of step 3) and every vertex moved halfway: the
               surface becomes symmetric, as the labelling tools need (they label the left side and mirror it).
               For bodies generated from a front image, whose sides differ by a few millimetres to a few
               centimetres (an arm or a hand posed a little differently).
  5. snap      (optional, --snap) label borders move within a narrow band onto the new mesh's own
               grooves, by a marker-controlled watershed on concavity, then a majority vote smooths
               them. On the December 2026 studio body it left flecks at the upper chest and front delt,
               so plain transfer is the default.

  python ai_surface.py -- <model.glb> <reference dir> <out dir> [--vertices 252000] [--symmetric] [--snap]
        [--band 0.008]

<reference dir> holds surface.bxm + surface_labels.{json,bin} (e.g. the posed clay build); <out dir> gets
the same three files, ready for web/clay.html (?assets=) or Assets/Clay/, plus registered/ (the
reference after registration, for review) and ai_surface.json (fit and registration figures).

Licensing: a generated model carries its generator's terms. 3D AI Studio grants a commercial,
distributable licence only for output generated while a paid plan is active; free-plan output is for
personal, non-commercial use. Check before installing a generated model into the repository.
"""
import sys
import os
import json
import time
import heapq
import shutil
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'anatomy-pipeline'))
import bxm_py  # noqa: E402

T0 = time.time()


def log(*a):
    print('[%6.1fs]' % (time.time() - T0), *a, flush=True)


# ---- mesh helpers ----------------------------------------------------------------------------------
def load_surface(d):
    _, m = bxm_py.read(os.path.join(d, 'surface.bxm'))
    s = m['body_surface']
    return s['positions'].astype(np.float64), s['indices'].reshape(-1, 3).astype(np.int64)


def normals(P, T):
    fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    N = np.zeros_like(P)
    for i in range(3):
        np.add.at(N, T[:, i], fn)
    return N / (np.linalg.norm(N, axis=1, keepdims=True) + 1e-12)


def graph(T, n):
    r = np.concatenate([T[:, 0], T[:, 1], T[:, 2], T[:, 1], T[:, 2], T[:, 0]])
    c = np.concatenate([T[:, 1], T[:, 2], T[:, 0], T[:, 0], T[:, 1], T[:, 2]])
    A = coo_matrix((np.ones(len(r)), (r, c)), shape=(n, n)).tocsr()
    A.data[:] = 1
    return A, np.asarray(A.sum(1)).ravel()


def write_surface(d, P, T, labels_json=None, labels=None):
    os.makedirs(d, exist_ok=True)
    N = normals(P, T)
    UV = np.zeros((len(P), 2))
    Tg, Sg = bxm_py.tangents(P, N, UV, T)
    bxm_py.write(os.path.join(d, 'surface.bxm'), [dict(id='body_surface', P=P, N=N, UV=UV, T=Tg, S=Sg,
                                                       I=T.astype(np.uint32), sub=[('clay', 0, T.size)])])
    if labels_json is not None:
        shutil.copy(labels_json, os.path.join(d, 'surface_labels.json'))
        np.asarray(labels, np.uint16).tofile(os.path.join(d, 'surface_labels.bin'))


# ---- 1-2: import, orient, fit, decimate ----------------------------------------------------------------
def import_mesh(path, vertices):
    """Blender import + join + merge doubles + collapse decimation; returns P (Blender frame), T."""
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ext = os.path.splitext(path)[1].lower()
    if ext in ('.glb', '.gltf'):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == '.obj':
        bpy.ops.wm.obj_import(filepath=path)
    else:
        raise SystemExit('unsupported model format: ' + ext)
    dg = bpy.context.evaluated_depsgraph_get()
    Ps, Ts, off = [], [], 0
    for o in bpy.context.scene.objects:             # evaluated meshes in world space (modifiers, poses applied)
        if o.type != 'MESH':
            continue
        me = o.evaluated_get(dg).to_mesh()
        me.transform(o.matrix_world)
        me.calc_loop_triangles()
        Ps.append(np.array([v.co[:] for v in me.vertices], np.float64))
        Ts.append(np.array([t.vertices[:] for t in me.loop_triangles], np.int64) + off)
        off += len(Ps[-1])
    if not Ps:
        raise SystemExit('no mesh in ' + path)
    P, T = np.vstack(Ps), np.vstack(Ts)
    bpy.ops.wm.read_factory_settings(use_empty=True)   # one plain mesh (no UV seams or colours to block merges)
    me = bpy.data.meshes.new('body')
    me.from_pydata(P.tolist(), [], T.tolist())
    me.update()
    ob = bpy.data.objects.new('body', me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.remove_doubles(threshold=1e-5)
    bpy.ops.mesh.delete_loose()
    bpy.ops.object.mode_set(mode='OBJECT')
    n0 = len(me.vertices)
    if vertices and n0 > vertices:
        md = ob.modifiers.new('decimate', 'DECIMATE')
        md.decimate_type = 'COLLAPSE'
        md.ratio = vertices / n0
        md.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=md.name)
    me = ob.data
    me.calc_loop_triangles()
    P = np.array([v.co[:] for v in me.vertices], np.float64)
    T = np.array([t.vertices[:] for t in me.loop_triangles], np.int64)
    log('imported %s: %d vertices -> %d vertices, %d triangles' % (os.path.basename(path), n0, len(P), len(T)))
    return P, T


def orient(P):
    """Blender Z-up -> y up; then the larger horizontal extent at shoulder height is left-right, and the
    figure faces the way its toes point (toes lie in front of the ankles). Returns P in the pack frame."""
    P = np.stack([P[:, 0], P[:, 2], -P[:, 1]], 1)
    y0, y1 = P[:, 1].min(), P[:, 1].max()
    H = y1 - y0
    sh = P[np.abs(P[:, 1] - (y0 + 0.80 * H)) < 0.01 * H]
    ext = sh.max(0) - sh.min(0)
    if ext[2] > ext[0]:                             # left-right lies along z: turn 90 degrees about y
        P = np.stack([-P[:, 2], P[:, 1], P[:, 0]], 1)
    sole = P[P[:, 1] < y0 + 0.02 * H]
    ankle = P[np.abs(P[:, 1] - (y0 + 0.06 * H)) < 0.01 * H]
    if np.median(sole[:, 2]) < np.median(ankle[:, 2]):   # toes behind the ankles: it faces -z, turn 180
        P = P * np.array([-1.0, 1.0, -1.0])
    return P


def fit_to(P, R):
    """Scale to the reference's height, feet on its floor, centred on it in x and z."""
    s = (R[:, 1].max() - R[:, 1].min()) / (P[:, 1].max() - P[:, 1].min())
    P = P * s
    P[:, 1] += R[:, 1].min() - P[:, 1].min()
    for k in (0, 2):
        P[:, k] += 0.5 * (R[:, k].max() + R[:, k].min()) - 0.5 * (P[:, k].max() + P[:, k].min())
    return P, s


MIRROR_X = 0.001     # the plane of symmetry the labelling tools expect (studio_muscles.MIRROR_X)


def mirror(P):
    return P * np.array([-1.0, 1, 1]) + np.array([2 * MIRROR_X, 0, 0])


def mirror_gap(P, T):
    """How far the mirror image of each vertex lies from the surface (point to tangent plane), in mm."""
    N = normals(P, T)
    M = mirror(P)
    _, j = cKDTree(P).query(M)
    g = np.abs(np.einsum('ij,ij->i', M - P[j], N[j])) * 1e3
    return float(np.median(g)), float(np.percentile(g, 95))


def symmetrize(P, T):
    """Make the body left-right symmetric about x = MIRROR_X, as the labelling tools expect (they label the
    left side and mirror it):
      1. turn and shift it so its own plane of symmetry is that plane: the mirror image is fitted onto the body
         (nearest points facing the same way, rigid), and half of that fit's yaw, roll and sideways shift is
         undone, until the fit is the identity
      2. draw the body onto its own mirror image with the registration below (coarse to fine, every move smoothed
         over the mesh), then move every vertex halfway along its move. Each point meets its twin from the other
         side halfway, so the surface becomes symmetric; parts posed a little differently on the two sides (an arm,
         the fingers) are averaged smoothly instead of crumpled, and the vertices keep their places along the skin
    Returns P and the mirror gap (median, 95th percentile, mm) before and after."""
    from scipy.spatial.transform import Rotation
    before = mirror_gap(P, T)
    P = P.copy()
    for _ in range(12):
        N = normals(P, T)
        M, NM = mirror(P), normals(P, T) * np.array([-1.0, 1, 1])
        d, j = cKDTree(P).query(M)
        ok = (d < 0.02) & (np.einsum('ij,ij->i', NM, N[j]) > 0.5)
        A, B = M[ok], P[j[ok]]
        ca, cb = A.mean(0), B.mean(0)
        U, _, Vt = np.linalg.svd((A - ca).T @ (B - cb))
        Rm = Vt.T @ np.diag([1.0, 1.0, np.sign(np.linalg.det(Vt.T @ U.T))]) @ U.T
        rv = Rotation.from_matrix(Rm).as_rotvec()
        rv[0] = 0.0                                  # a turn about the left-right axis commutes with the mirror
        t = cb - Rm @ ca
        c = P.mean(0)
        P = Rotation.from_rotvec(-rv / 2).apply(P - c) + c
        P[:, 0] -= t[0] / 2
        if np.abs(rv).max() < 2e-4 and abs(t[0]) < 2e-4:
            break
    log('symmetry plane: rigid gap median %.2f mm, 95%% %.2f mm' % mirror_gap(P, T))
    X, _ = register(P, T, mirror(P), T[:, ::-1])     # mirrored triangles, reversed, still face outward
    P = 0.5 * (P + X)
    after = mirror_gap(P, T)
    log('symmetric about x = %.3f: mirror gap median %.2f mm, 95%% %.2f mm (was %.2f, %.2f)'
        % (MIRROR_X, after[0], after[1], before[0], before[1]))
    return P, before, after


# ---- 3: non-rigid registration ---------------------------------------------------------------------------
def match(Pa, Na, tree, Pb, Nb, k=12, cos=0.3, dmax=0.08):
    """For each point of a, the nearest point of b (within dmax) whose normal faces the same way."""
    d, j = tree.query(Pa, k=k, distance_upper_bound=dmax)
    ok = np.isfinite(d)
    jj = np.where(ok, j, 0)
    good = ok & (np.einsum('ikj,ij->ik', Nb[jj], Na) > cos)
    first = np.argmax(good, 1)
    rows = np.arange(len(Pa))
    return jj[rows, first], good[rows, first]


SCHEDULE = ((2400, 4, 0.12), (1200, 4, 0.10), (600, 4, 0.08), (300, 4, 0.06), (150, 3, 0.04), (60, 3, 0.03),
            (20, 3, 0.02), (6, 2, 0.015))     # (diffusion steps, iterations, match radius in metres)


def register(X, TX, Y, TY):
    A, deg = graph(TX, len(X))
    NY = normals(Y, TY)
    ty = cKDTree(Y)
    X = X.copy()
    stats = []

    def diffuse(F, n):
        for _ in range(n):
            F = 0.5 * F + 0.5 * (A @ F) / deg[:, None]
        return F
    for n_diff, its, dmax in SCHEDULE:
        for _ in range(its):
            NX = normals(X, TX)
            tx = cKDTree(X)
            jf, hf = match(X, NX, ty, Y, NY, dmax=dmax)
            jr, hr = match(Y, NY, tx, X, NX, dmax=dmax)
            D = np.zeros_like(X)
            W = np.zeros(len(X))
            D[hf] += Y[jf[hf]] - X[hf]
            W[hf] += 1
            np.add.at(D, jr[hr], Y[hr] - X[jr[hr]])
            np.add.at(W, jr[hr], 1)
            Ds = diffuse(np.hstack([D, W[:, None]]), n_diff)
            X += Ds[:, :3] / np.maximum(Ds[:, 3:], 1e-6)
        r, _ = ty.query(X)
        stats.append(dict(diffusion=n_diff, median_mm=round(float(np.median(r)) * 1e3, 2),
                          p95_mm=round(float(np.percentile(r, 95)) * 1e3, 2)))
        log('register (diffusion %4d): distance to target median %.1f mm, 95%% %.1f mm, matched %.0f%% / %.0f%%'
            % (n_diff, np.median(r) * 1e3, np.percentile(r, 95) * 1e3, hf.mean() * 100, hr.mean() * 100))
    return X, stats


# ---- 4-5: labels -------------------------------------------------------------------------------------------
def transfer_labels(X, TX, lab, Y, TY, K):
    NX, NY = normals(X, TX), normals(Y, TY)
    tx = cKDTree(X)
    j, h = match(Y, NY, tx, X, NX, k=16, cos=0.0, dmax=0.05)
    _, jn = tx.query(Y)
    L = lab[np.where(h, j, jn)].astype(np.int64)
    A, _ = graph(TY, len(Y))
    rows, cols = A.nonzero()
    for _ in range(3):
        votes = coo_matrix((np.ones(len(rows)), (rows, L[cols])), shape=(len(Y), K)).tocsr()
        votes = votes + coo_matrix((np.full(len(Y), 1.5), (np.arange(len(Y)), L)), shape=(len(Y), K)).tocsr()
        L = np.asarray(votes.argmax(1)).ravel()
    return L, float(h.mean())


def snap_borders(Y, TY, L, band=0.008, keep=None):
    """Marker-controlled watershed: vertices within `band` (geodesic, metres) of a label border are
    unassigned, then regrown from the remaining labels in order of increasing concavity, so the borders
    settle in the mesh's own grooves. Labels in `keep` (e.g. unlabelled skin) are left as they are."""
    n = len(Y)
    A, deg = graph(TY, n)
    N = normals(Y, TY)
    lap = (A @ Y) / deg[:, None] - Y
    conc = np.einsum('ij,ij->i', lap, N)                 # > 0 in a valley (the neighbours sit above)
    for _ in range(10):                                  # grooves a few millimetres wide, not facet noise
        conc = 0.5 * conc + 0.5 * (A @ conc) / deg
    rows, cols = A.nonzero()
    border = np.zeros(n, bool)
    diff = L[rows] != L[cols]
    border[rows[diff]] = True
    if keep is not None:
        border &= ~np.isin(L, list(keep))
    # geodesic distance to the border along edges (Dijkstra, capped at band)
    indptr, indices = A.indptr, A.indices
    elen = np.linalg.norm(Y[np.repeat(np.arange(n), np.diff(indptr))] - Y[indices], axis=1)
    dist = np.full(n, np.inf)
    hq = [(0.0, int(v)) for v in np.nonzero(border)[0]]
    for _, v in hq:
        dist[v] = 0.0
    heapq.heapify(hq)
    while hq:
        d, v = heapq.heappop(hq)
        if d > dist[v] or d > band:
            continue
        for e in range(indptr[v], indptr[v + 1]):
            u = indices[e]
            nd = d + elen[e]
            if nd < dist[u] and nd <= band:
                dist[u] = nd
                heapq.heappush(hq, (nd, int(u)))
    free = np.isfinite(dist)
    if keep is not None:
        free &= ~np.isin(L, list(keep))
    out = L.copy()
    out[free] = -1
    hq = []
    for v in np.nonzero(~free)[0]:
        for e in range(indptr[v], indptr[v + 1]):
            u = indices[e]
            if out[u] < 0:
                heapq.heappush(hq, (conc[u], int(u), int(out[v])))
    while hq:
        _, v, lb = heapq.heappop(hq)
        if out[v] >= 0:
            continue
        out[v] = lb
        for e in range(indptr[v], indptr[v + 1]):
            u = indices[e]
            if out[u] < 0:
                heapq.heappush(hq, (conc[u], int(u), lb))
    out[out < 0] = L[out < 0]
    # smooth the regrown borders (a watershed follows every facet of a noisy groove)
    K = int(max(L.max(), out.max())) + 1
    for _ in range(4):
        votes = coo_matrix((np.ones(len(rows)), (rows, out[cols])), shape=(n, K)).tocsr()
        votes = votes + coo_matrix((np.full(n, 1.5), (np.arange(n), out)), shape=(n, K)).tocsr()
        sm = np.asarray(votes.argmax(1)).ravel()
        out = np.where(free, sm, out)
    log('snap: %d vertices within %.0f mm of a border regrown, %d changed label'
        % (free.sum(), band * 1e3, (out != L).sum()))
    return out


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    if len(argv) < 3:
        raise SystemExit(__doc__)
    model, ref, out = argv[:3]

    def opt(key, d):
        return type(d)(argv[argv.index(key) + 1]) if key in argv else d
    R, TR = load_surface(ref)
    lab = np.fromfile(os.path.join(ref, 'surface_labels.bin'), np.uint16)
    names = json.load(open(os.path.join(ref, 'surface_labels.json')))['labels']
    Y, TY = import_mesh(model, opt('--vertices', len(R)))
    Y = orient(Y)
    Y, scale = fit_to(Y, R)
    log('fitted: scale %.4f, bounds %s .. %s' % (scale, Y.min(0).round(3), Y.max(0).round(3)))
    sym = None
    if '--symmetric' in argv:
        Y, before, after = symmetrize(Y, TY)
        Y[:, 1] += R[:, 1].min() - Y[:, 1].min()          # feet back on the floor after the turn
        sym = dict(mirror_gap_mm_before=[round(v, 2) for v in before], mirror_gap_mm_after=[round(v, 2) for v in after])
    X, stats = register(R, TR, Y, TY)
    L, facing = transfer_labels(X, TR, lab, Y, TY, len(names))
    if '--snap' in argv:
        keep = {i for i, nm in enumerate(names) if nm in ('none', 'bone')}
        L = snap_borders(Y, TY, L, band=opt('--band', 0.008), keep=keep)
    lj = os.path.join(ref, 'surface_labels.json')
    write_surface(out, Y, TY, lj, L)
    write_surface(os.path.join(out, 'registered'), X, TR, lj, lab)
    json.dump(dict(model=os.path.basename(model), reference=os.path.abspath(ref), scale=scale,
                   vertices=len(Y), triangles=len(TY), registration=stats, facing_match=round(facing, 4), symmetry=sym),
              open(os.path.join(out, 'ai_surface.json'), 'w'), indent=1)
    log('wrote', out)


if __name__ == '__main__':
    main()
