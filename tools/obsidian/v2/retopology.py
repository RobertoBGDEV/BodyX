"""Extract a fresh continuous surface and transfer cutaway ownership from the registered cage."""

import bpy, cv2
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.ndimage import (
    gaussian_filter,
    map_coordinates,
    uniform_filter1d,
    maximum_filter,
)
from skimage.measure import marching_cubes
from casts import edges, compact, crop, unit, normals


def collar(mesh):
    count = mesh["submeshes"][0]["count"]
    pts, inv = np.unique(mesh["positions"].round(5), axis=0, return_inverse=True)
    e, c = np.unique(
        edges(inv[mesh["indices"].ravel()[:count].reshape(-1, 3)]),
        axis=0,
        return_counts=True,
    )
    q = np.unique(e[c == 1])
    pts = pts[q[pts[q, 1] < 1.538]]
    a = np.sort(theta(pts))
    return np.c_[
        0.066 * np.sin(a), 1.505 - 0.014 * np.cos(a), -0.018 + 0.070 * np.cos(a)
    ]


def theta(p):
    return np.arctan2(p[:, 0], p[:, 2] + 0.015)


def fresh_surface(points, faces, neck, interior):
    ang = theta(neck)
    count = len(neck)
    ids = np.arange(count) + len(points)
    more = []
    raised = neck.copy()
    raised[:, 1] = 1.59
    for j in range(count):
        a = ids[j]
        b = ids[(j + 1) % count]
        more.extend(
            [
                [a, b, b + count],
                [a, b + count, a + count],
                [a + count, b + count, len(points) + 2 * count],
            ]
        )
    p = np.vstack([points, neck, raised, [[0, 1.59, -0.015]]])
    f = np.vstack([faces, more])
    # Rasterize actual triangle/plane intersections. Filling their outer boundaries
    # repairs the source cage's overlapping triangles, seams and inconsistent winding.
    step = 0.0025
    origin = np.minimum(p.min(0), interior.min(axis=(0, 1))) - 6 * step
    shape = (
        np.ceil(
            (np.maximum(p.max(0), interior.max(axis=(0, 1))) - origin) / step
        ).astype(int)
        + 7
    )
    tri = p[f]
    vote = np.zeros(shape, dtype="uint8")
    for axis in (0, 1, 2):
        u = (axis + 1) % 3
        v = (axis + 2) % 3
        sample = np.zeros((shape[axis], shape[v], shape[u]), "uint8")
        amin = tri[:, :, axis].min(1)
        amax = tri[:, :, axis].max(1)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        for row in range(1, shape[axis] - 1):
            level = origin[axis] + row * step
            sl = tri[(amin < level) & (amax >= level)]
            if not len(sl):
                continue
            a = sl
            b = np.roll(sl, -1, axis=1)
            hit = (a[:, :, axis] < level) != (b[:, :, axis] < level)
            aa = a[hit]
            bb = b[hit]
            t = ((level - aa[:, axis]) / (bb[:, axis] - aa[:, axis]))[:, None]
            q = aa + (bb - aa) * t
            xy = (
                np.rint((q[:, [u, v]] - origin[[u, v]]) * (2 / step))
                .astype("i4")
                .reshape(-1, 2, 2)
            )
            layer = np.zeros((2 * shape[v], 2 * shape[u]), "uint8")
            cv2.polylines(layer, list(xy), False, 255, 2)
            layer = cv2.morphologyEx(layer, cv2.MORPH_CLOSE, kernel)
            loops, _ = cv2.findContours(
                layer, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
            )
            cv2.drawContours(layer, loops, -1, 255, cv2.FILLED)
            sample[row] = cv2.resize(
                layer, (shape[u], shape[v]), interpolation=cv2.INTER_AREA
            )
        stable = uniform_filter1d(sample, 5, axis=0) > 115
        vote += stable.transpose(np.argsort([axis, v, u]))
    # Add a soft tissue floor around every registered muscle, tendon and bone,
    # including the lateral toes and heel, before extracting the final exterior.
    core = np.zeros_like(vote)
    low = interior[:, :, 1].min(1)
    high = interior[:, :, 1].max(1)
    for row in range(1, shape[1] - 1):
        y = origin[1] + row * step
        if y > 1.472:
            break
        sl = interior[(low < y) & (high >= y)]
        if not len(sl):
            continue
        b = np.roll(sl, -1, axis=1)
        hit = (sl[:, :, 1] < y) != (b[:, :, 1] < y)
        a = sl[hit]
        b = b[hit]
        points = a + (b - a) * ((y - a[:, 1]) / (b[:, 1] - a[:, 1]))[:, None]
        xy = (
            np.rint((points[:, [0, 2]] - origin[[0, 2]]) / step)
            .astype("i4")
            .reshape(-1, 2, 2)
        )
        im = np.zeros((shape[2], shape[0]), "uint8")
        cv2.polylines(im, list(xy), False, 1, 2)
        loops, _ = cv2.findContours(im, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(im, loops, -1, 1, cv2.FILLED)
        core[:, row, :] = im.T
    skin = gaussian_filter((vote >= 2).astype("f"), 1.55)
    fascia = gaussian_filter(maximum_filter(core, size=5).astype("f"), 2.0)
    field = np.maximum(skin, fascia)
    # The sternocleidomastoid and nuchal muscles enclose the larynx and cervical spine.
    # Extend a connected cervical volume above the sternum before extracting the surface.
    xx = origin[0] + step * np.arange(shape[0])[:, None]
    zz = origin[2] + step * np.arange(shape[2])[None, :]
    for iy in range(shape[1]):
        level = origin[1] + iy * step
        if not 1.396 < level < 1.565:
            continue
        t = np.clip((level - 1.408) / 0.094, 0, 1)
        rx = 0.066 + 0.033 * (1 - t) ** 1.7
        rz = 0.070 + 0.016 * (1 - t) ** 1.4
        angle = np.arctan2(xx, zz + 0.018)
        relief = 0.003 * np.exp(-(((np.abs(angle) - (0.81 + 0.30 * t)) / 0.22) ** 2))
        distance = (1 - np.hypot(xx / rx, (zz + 0.018) / rz)) * rz + relief
        field[:, iy, :] = np.maximum(
            field[:, iy, :], np.clip(0.5 + distance / (3.2 * step), 0, 1)
        )
    field = gaussian_filter(field, 0.8)
    vp, ff, _, _ = marching_cubes(field, 0.50, allow_degenerate=False)
    test = vp[ff[::31]]
    center = test.mean(1)
    direction = unit(np.cross(test[:, 1] - test[:, 0], test[:, 2] - test[:, 0]))
    if map_coordinates(field, (center + 0.55 * direction).T, order=1).mean() > 0.5:
        ff = ff[:, ::-1]
    p = vp * step + origin
    f = ff
    me = bpy.data.meshes.new("Reconstructed tissue")
    me.from_pydata(p.tolist(), [], f.tolist())
    me.update()
    ob = bpy.data.objects.new("Envelope", me)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    sm = ob.modifiers.new("Fascial continuity", "SMOOTH")
    sm.factor = 0.69
    sm.iterations = 6
    bpy.ops.object.modifier_apply(modifier=sm.name)
    ob.data.calc_loop_triangles()
    before = len(ob.data.loop_triangles)
    dec = ob.modifiers.new("Anatomical surface error", "DECIMATE")
    dec.ratio = min(1.0, 145000 / before)
    dec.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=dec.name)
    me = ob.data
    me.calc_loop_triangles()
    pp = np.empty(len(me.vertices) * 3, "f")
    ff = np.empty(len(me.loop_triangles) * 3, "i")
    me.vertices.foreach_get("co", pp)
    me.loop_triangles.foreach_get("vertices", ff)
    p = pp.reshape(-1, 3).astype(float)
    f = ff.reshape(-1, 3)
    # Drop interior shells and retain the exterior connected to the chest.
    e = edges(f)
    g = coo_matrix((np.ones(len(e)), e.T), shape=(len(p), len(p))).tocsr()
    _, cc = connected_components(g, directed=False)
    p, f = compact(p, f[cc[f[:, 0]] == np.bincount(cc).argmax()])

    # Cut below the atlas neck and stitch to every point of its exact curved collar.
    def neckheight(v):
        return np.interp(theta(v), ang, neck[:, 1], period=2 * np.pi)

    base_height = 1.461
    p[:, 1] = base_height - p[:, 1]
    p, f = crop(p, f, 0.0)
    e, c = np.unique(edges(f), axis=0, return_counts=True)
    rim = np.unique(e[c == 1])
    rim = rim[abs(p[rim, 1]) < 1e-6]
    p[:, 1] = base_height - p[:, 1]
    rr = rim[np.argsort(theta(p[rim]))]
    aa = theta(p[rr])
    bb = ang
    # The cervical slope sweeps from the shoulders into the neck before the scan joins.
    lower = p[rr].copy()
    upper = np.column_stack(
        [np.interp(aa, ang, neck[:, j], period=2 * np.pi) for j in range(3)]
    )
    patch = []
    a = rr
    for t in (0.17, 0.34, 0.51, 0.68, 0.85):
        blend = 1 - (1 - t) ** 1.65
        ring = (1 - blend) * lower + blend * upper
        ring[:, 1] = base_height + t * (upper[:, 1] - base_height)
        ring[:, 2] += 0.0025 * np.sin(t * np.pi) * np.cos(aa) * np.cos(aa - 0.4) ** 2
        b = len(p) + np.arange(len(rr))
        p = np.vstack([p, ring])
        for j in range(len(a)):
            k = (j + 1) % len(a)
            patch.extend([[a[j], a[k], b[k]], [a[j], b[k], b[j]]])
        a = b
    b = len(p) + np.arange(len(neck))
    i = k = 0
    while i < len(a) or k < len(b):
        va = (
            aa[(i + 1) % len(a)] + (2 * np.pi if i + 1 >= len(a) else 0)
            if i < len(a)
            else np.inf
        )
        vb = (
            bb[(k + 1) % len(b)] + (2 * np.pi if k + 1 >= len(b) else 0)
            if k < len(b)
            else np.inf
        )
        if va < vb:
            patch.append([a[i % len(a)], a[(i + 1) % len(a)], b[k % len(b)]])
            i += 1
        else:
            patch.append([a[i % len(a)], b[(k + 1) % len(b)], b[k % len(b)]])
            k += 1
    bpy.data.objects.remove(ob, do_unlink=True)
    return np.vstack([p, neck]), np.vstack([f, patch])


def adjacency(p, f):
    e = np.unique(edges(f), axis=0)
    e = np.vstack([e, e[:, ::-1]])
    a = coo_matrix((np.ones(len(e), "f"), e.T), shape=(len(p), len(p))).tocsr()
    return a, np.maximum(1, a.sum(1).A1)


def register(P, F, own, texture, neck, interior):
    p, f = fresh_surface(P, F, neck, interior)
    cent = P[F].mean(1)
    tree = cKDTree(cent)
    normal = unit(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]))
    nn = normals(p, f)
    d, near = tree.query(p, k=10)
    agree = np.einsum("ij,ikj->ik", nn, normal[near])
    weight = np.exp(-((d / (0.004 + d[:, :1])) ** 2)) * (
        0.10 + 0.9 * np.clip(agree, 0, 1) ** 2
    )
    scores = np.zeros((len(p), int(max(own)) + 1), "f")
    np.add.at(scores, (np.arange(len(p))[:, None], own[near]), weight)
    scores /= np.maximum(scores.sum(1, keepdims=True), 1e-7)
    adj, deg = adjacency(p, f)
    for _ in range(7):
        scores = 0.60 * scores + 0.40 * (adj @ scores) / deg[:, None]
    lab = scores.argmax(1)
    l = lab[f]
    same = (l == l[:, :1]).all(1)
    P2 = p.tolist()
    F2 = f[same].tolist()
    own2 = l[same, 0].tolist()
    cache = {}
    for tri in f[~same]:
        labs = lab[tri]
        ring = []
        splits = []
        for j in range(3):
            a, b = tri[j], tri[(j + 1) % 3]
            ring.append(a)
            if lab[a] == lab[b]:
                continue
            key = tuple(sorted((a, b)))
            if key not in cache:
                la, lb = lab[a], lab[b]
                u = scores[a, la] - scores[a, lb]
                v = scores[b, la] - scores[b, lb]
                t = u / max(u - v, 1e-10)
                cache[key] = len(P2)
                P2.append((1 - t) * p[a] + t * p[b])
            splits.append(len(ring))
            ring.append(cache[key])
        mid = None
        if len(splits) == 3:
            mid = len(P2)
            P2.append(np.mean([P2[ring[i]] for i in splits], 0))
        for start, end in zip(splits, splits[1:] + splits[:1]):
            poly = (
                ring[start : end + 1] if start < end else ring[start:] + ring[: end + 1]
            )
            region = lab[poly[1]]
            if mid is not None:
                poly = [mid] + poly
            for j in range(1, len(poly) - 1):
                F2.append([poly[0], poly[j], poly[j + 1]])
                own2.append(region)
    p = np.array(P2)
    f = np.array(F2)
    owner = np.array(own2)
    cent2 = p[f].mean(1)
    d, near = tree.query(cent2, k=7)
    n2 = unit(np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]]))
    penalty = np.maximum(
        0, 1 - np.einsum("ij,ikj->ik", n2, normal[near])
    ) * 0.002 + 0.0018 * (own[near] != owner[:, None])
    nearest = near[np.arange(len(f)), (d + penalty).argmin(1)]
    # Interpolate the fibre coordinate inside one semantic cell, including new cut vertices.
    tri = P[F[nearest]]
    e1 = tri[:, 1] - tri[:, 0]
    e2 = tri[:, 2] - tri[:, 0]
    delta = p[f] - tri[:, :1]
    aa = (e1 * e1).sum(1)
    bb = (e2 * e2).sum(1)
    ab = (e1 * e2).sum(1)
    det = np.maximum(aa * bb - ab**2, 1e-18)
    da = np.einsum("ijk,ik->ij", delta, e1)
    db = np.einsum("ijk,ik->ij", delta, e2)
    u = (da * bb[:, None] - db * ab[:, None]) / det[:, None]
    v = (db * aa[:, None] - da * ab[:, None]) / det[:, None]
    uv = texture[nearest]
    tex = uv[:, :1] + u * (uv[:, 1:2] - uv[:, :1]) + v * (uv[:, 2:] - uv[:, :1])
    cell = np.floor(np.median(uv, axis=1) * 128)
    tex = np.clip(tex, (cell[:, None] + 0.04) / 128, (cell[:, None] + 0.96) / 128)
    print("new skin", len(p), len(f), "cut patches", len(np.unique(owner)), flush=True)
    return p, f, owner, tex
