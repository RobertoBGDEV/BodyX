"""Register three historic cast portraits to the atlas eye, chin and neck landmarks."""

import numpy as np
from pathlib import Path
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from mathutils.bvhtree import BVHTree

NAMES = ("lansdowne-heracles", "belvedere-antinous", "apollo-belvedere")
REGISTRATION = (
    (24, -5, ((112, 181), (179, 179)), (146, 296), (0.064, 0.100), 0.008),
    (-9, -22, ((105, 216), (178, 209)), (147, 339), (0.064, 0.099), 0.005),
    (68, -4, ((115, 216), (181, 203)), (153, 329), (0.063, 0.100), 0.005),
)


def unit(p):
    return p / np.maximum(np.linalg.norm(p, axis=-1, keepdims=True), 1e-12)


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def G(x, w):
    return np.exp(-((x / w) ** 2))


def normals(p, f):
    n = np.zeros_like(p)
    face = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])
    for col in f.T:
        np.add.at(n, col, face)
    return unit(n)


def compact(p, f):
    used, inv = np.unique(f, return_inverse=True)
    return p[used], inv.reshape(-1, 3)


def tree(p, f):
    return BVHTree.FromPolygons(p.tolist(), f.tolist(), all_triangles=True)


def castdata(folder, name):
    p = np.fromfile(folder / (name + ".p"), "<f4").astype(float).reshape(-1, 3)
    f = np.fromfile(folder / (name + ".f"), "<i4").reshape(-1, 3)
    return p, f


def edges(f):
    return np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)


def crop(p, f, height):
    d = p[:, 1] - height
    inside = d[f] >= 0
    new = p.tolist()
    ff = f[inside.all(1)].tolist()
    memo = {}
    for face in f[inside.any(1) & ~inside.all(1)]:
        poly = []
        for i, j in zip(face, np.roll(face, -1)):
            if d[i] >= 0:
                poly.append(i)
            if (d[i] >= 0) != (d[j] >= 0):
                k = tuple(sorted((i, j)))
                if k not in memo:
                    memo[k] = len(new)
                    new.append((p[i] + (p[j] - p[i]) * d[i] / (d[i] - d[j])).tolist())
                poly.append(memo[k])
        for h in range(1, len(poly) - 1):
            ff.append([poly[0], poly[h], poly[h + 1]])
    return compact(np.array(new), np.array(ff))


def subd(p, f):
    pairs, inv, cnt = np.unique(
        edges(f), axis=0, return_inverse=True, return_counts=True
    )
    mids = (p[pairs[:, 0]] + p[pairs[:, 1]]) * 0.375
    np.add.at(mids, inv, np.r_[p[f[:, 2]], p[f[:, 0]], p[f[:, 1]]] * 0.125)
    mids[cnt == 1] = p[pairs[cnt == 1]].mean(1)
    ee = np.vstack([pairs, pairs[:, ::-1]])
    adj = coo_matrix((np.ones(len(ee)), ee.T), shape=(len(p), len(p))).tocsr()
    deg = np.maximum(1, adj.sum(1).A1)
    w = np.where(deg == 3, 3 / 16, 3 / (8 * deg))
    moved = p * (1 - w * deg)[:, None] + (adj @ p) * w[:, None]
    boundary = np.unique(pairs[cnt == 1])
    moved[boundary] = p[boundary]
    ab, bc, ca = (inv + len(p)).reshape(3, -1)
    a, b, c = f.T
    return np.vstack([moved, mids]), np.vstack(
        [np.c_[a, ab, ca], np.c_[ab, b, bc], np.c_[ca, bc, c], np.c_[ab, bc, ca]]
    )


def az(v):
    return np.arctan2(v[:, 0], v[:, 2] - 0.012)


def ring_ids(p, f, height):
    e, c = np.unique(edges(f), axis=0, return_counts=True)
    vid = np.unique(e[c == 1])
    return vid[np.abs(p[vid, 1] - height) < 0.00015]


def cervical_normals(p, n):
    x, y, z = p.T
    a = np.arctan2(x / 0.066, (z + 0.018) / 0.070)
    seam = 1.505 - 0.014 * np.cos(a)
    w = G(y - seam, 0.011)[:, None]
    guide = unit(np.c_[x / 0.066**2, np.full(len(x), 2.0), (z + 0.018) / 0.070**2])
    return unit((1 - w) * n + w * guide)


def prepare(folder, name, neck):
    p, f = castdata(folder, name)
    idx = NAMES.index(name)
    yaw, pitch, pixels, chin, spans, jaw = REGISTRATION[idx]
    y, b = np.radians([yaw, pitch])
    rot = np.array(
        [[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]]
    ) @ np.array([[np.cos(y), 0, -np.sin(y)], [0, 1, 0], [np.sin(y), 0, np.cos(y)]])
    mid = p[p[:, 1] > p[:, 1].max() - 0.05].mean(0)
    mid[1] = p[:, 1].max() - 0.15
    p = (p - mid) @ rot.T
    bv = tree(p, f)

    def pick(v):
        xy = (np.array(v) - [150, 175]) * [0.355 / 350, -0.355 / 350]
        hit = bv.ray_cast([*xy, 0.65], [0, 0, -1], 1.2)[0]
        if hit is None:
            raise ValueError((name, v))
        return np.array(hit)

    eyes = np.array([pick(v) for v in pixels])
    center = eyes.mean(0)
    side = unit(eyes[1] - eyes[0])
    forward = unit(np.cross(side, [0, 1, 0]))
    up = unit(np.cross(forward, side))
    mat = np.stack([side, up, forward])
    xscale = spans[0] / np.linalg.norm(eyes[1] - eyes[0])
    yscale = spans[1] / abs((pick(chin) - center) @ up)
    p = (p - center) @ mat.T * [xscale, yscale, xscale] + [0, 1.634, 0.099]
    # Separate the head by its cervical section; loose clubs and drapery are other components.
    h = 1.541
    p, f = crop(p, f, h - 0.020 * np.cos(az(p)))
    e = edges(f)
    a = coo_matrix((np.ones(len(e)), e.T), shape=(len(p), len(p))).tocsr()
    _, lab = connected_components(a, directed=False)
    nose = np.argmin(np.linalg.norm(p - [0, 1.603, 0.128], axis=1))
    p, f = compact(p, f[lab[f[:, 0]] == lab[nose]])
    # Resolve close-fitting shoulders or attributes below the lower jaw. Only the neck
    # radius is changed in this band, leaving the mandibular angle intact.
    x, y, z = p.T
    rad = np.hypot(x, z - 0.012)
    weight = 1 - smooth((y - h + 0.020 * np.cos(az(p))) / 0.032)
    ratio = 1 - weight * np.maximum(0, 1 - 0.062 / np.maximum(rad, 0.001))
    p[:, 0] *= ratio
    p[:, 2] = 0.012 + (p[:, 2] - 0.012) * ratio
    p, f = subd(p, f)
    x, y, z = p.copy().T
    ax = abs(x)
    sg = np.sign(x)
    front = smooth((z - 0.013) / 0.054)
    # Emphasise the mandibular corner, chin pad, zygomatic arch and supraorbital ridge.
    p[:, 0] += sg * (
        jaw * G(y - 1.565, 0.021) * G(ax - 0.052, 0.026)
        + 0.0028 * G(y - 1.623, 0.018) * G(ax - 0.055, 0.021)
    )
    p[:, 2] += front * (
        0.004 * G(y - 1.548, 0.013) * G(ax, 0.028)
        + 0.0038 * G(y - 1.648, 0.008) * G(ax - 0.031, 0.026)
        - 0.0027 * G(y - 1.632, 0.009) * G(ax - 0.033, 0.014)
    )
    p[:, 2] += 0.0028 * front * G(ax, 0.0085) * G(y - 1.621, 0.025)
    eyelid = G(ax - 0.032, 0.012)
    p[:, 2] += (
        front * eyelid * (0.0015 * G(y - 1.638, 0.003) - 0.0010 * G(y - 1.632, 0.0027))
    )
    # Build a ruled, smoothly flared section between the atlas collar and this specific scan.
    boundary, counts = np.unique(edges(f), axis=0, return_counts=True)
    ids = np.unique(boundary[counts == 1])
    ids = ids[np.abs(p[ids, 1] - (h - 0.020 * np.cos(az(p[ids])))) < 0.0025]
    angles = az(p[ids])
    ids = ids[np.argsort(angles)]
    angles = az(p[ids])
    neck = neck[np.argsort(az(neck))]
    ang0 = az(neck)

    # Original collar is not level; interpolation preserves every boundary vertex.
    def ring_at(a):
        return np.column_stack(
            [np.interp(a, ang0, neck[:, i], period=2 * np.pi) for i in range(3)]
        )

    rings = [np.arange(len(neck)) + len(p)]
    verts = [p, neck]
    start = len(p) + len(neck)
    ff = [f]
    for j, t in enumerate(np.linspace(0.14, 0.88, 7)):
        lower = ring_at(angles)
        v = (1 - t) * lower + t * p[ids]
        neck_side = np.sin(angles)
        v[:, 0] += 0.0028 * np.sin(t * np.pi) * neck_side
        v[:, 2] += 0.0018 * np.sin(t * np.pi) * np.cos(angles)
        verts.append(v)
        rings.append(start + np.arange(len(ids)))
        start += len(ids)
    rings.append(ids)
    for j, (a, b) in enumerate(zip(rings, rings[1:])):
        aa = ang0 if j == 0 else angles
        bb = angles
        # Zip monotone angular samples rather than creating coincident unwelded rims.
        i = k = 0
        part = []
        while i < len(a) or k < len(b):
            va = (
                aa[(i + 1) % len(a)] + (2 * np.pi if i + 1 >= len(a) else 0)
                if i < len(a)
                else 100.0
            )
            vb = (
                bb[(k + 1) % len(b)] + (2 * np.pi if k + 1 >= len(b) else 0)
                if k < len(b)
                else 100.0
            )
            if va < vb:
                part.append([a[i % len(a)], a[(i + 1) % len(a)], b[k % len(b)]])
                i += 1
            else:
                part.append([a[i % len(a)], b[(k + 1) % len(b)], b[k % len(b)]])
                k += 1
        ff.append(np.asarray(part))
    p = np.vstack(verts)
    f = np.vstack(ff)
    # Carry the nape behind the vertebrae until it blends into the occiput.
    x, y, z = p.T.copy()
    theta = np.arctan2(x, z + 0.018)
    rad = np.hypot(x, z + 0.018)
    floor = 1 / np.sqrt((np.sin(theta) / 0.066) ** 2 + (np.cos(theta) / 0.070) ** 2)
    weight = (
        smooth((y - 1.511) / 0.022)
        * smooth((1.608 - y) / 0.044)
        * smooth((-0.12 - np.cos(theta)) / 0.60)
    )
    extra = np.maximum(0, floor - rad) * weight
    p[:, 0] += np.sin(theta) * extra
    p[:, 2] += np.cos(theta) * extra
    p[:, 2] += (
        0.016
        * G(x, 0.023)
        * G(y - 1.518, 0.018)
        * smooth((z - 0.012) / 0.030)
        * smooth((y - 1.492) / 0.012)
    )
    n = cervical_normals(p, normals(p, f))
    fc = p[f].mean(1)
    ex, ey, ez = fc.T
    eye = ((abs(ex) - 0.032) / 0.0115) ** 2 + ((ey - 1.6335) / 0.0040) ** 2 < 1
    eye &= ez > 0.079
    # The eye surface belongs to the sculpture itself; preserve its atlas object ID.
    print(
        name,
        len(f),
        len(ids),
        "neck section",
        len(neck),
        "eyes",
        eye.sum(),
        p.min(0).round(3),
        p.max(0).round(3),
        flush=True,
    )
    return p, n, f, eye
