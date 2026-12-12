"""
Skin maps for the real-time character from the final pack's geometry: what makes skin read as skin at a
normal viewing distance rather than as smooth CG.

  python skin_maps.py -- <pack dir> <textures in dir> <out dir> [--ao 0.6] [--face-ao 0.45] [--seed 7]

From the athlete pack (body_athlete.bxm: the skin patches, the base skin and the head) it bakes, per skin
vertex, ambient occlusion (rays over the hemisphere against the skin, head and shorts: the creases
under the pectorals, between the abdominals, armpits, the jaw over the neck, between fingers and
toes), and per texel the surface's 3D position, normal and nearest bone. Then, into copies of the
baked textures (skin_albedo.jpg, skin_roughness.jpg, face_albedo.jpg, face_roughness.jpg):
  albedo     occlusion; colour variation from 3D noise at three scales (no UV seams, nothing repeats):
             blotchy redness and slight tan differences; warmer, redder knuckles, knees, elbows and
             heels; lighter inner arms and thighs; a few small moles
  roughness  oilier upper chest, upper back and face centre; drier hands, feet, knees and elbows;
             noise at two scales; creases slightly rougher
Runs with Blender's Python module (bpy, for mathutils' BVH), numpy, scipy and Pillow.
"""
import sys
import os
import numpy as np
import bpy  # noqa: F401
from mathutils.bvhtree import BVHTree
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'anatomy-pipeline'))
import bxm_py  # noqa: E402

argv = sys.argv[sys.argv.index('--') + 1:]
PACK, TEXIN, OUT = argv[:3]


def opt(k, d):
    return type(d)(argv[argv.index('--' + k) + 1]) if '--' + k in argv else d


AO_K, FACE_AO_K, SEED = opt('ao', 0.6), opt('face-ao', 0.45), opt('seed', 7)
os.makedirs(OUT, exist_ok=True)
rng = np.random.default_rng(SEED)
import json
hdr, M = bxm_py.read(os.path.join(PACK, 'body_athlete.bxm'))
cat = {s['id']: s for s in json.load(open(os.path.join(PACK, 'catalog_athlete.json')))['structures']}


def tris_of(m, kinds):
    out = []
    flat = m['indices'].reshape(-1)                     # submesh ranges count indices, not triangles
    for sm in m['submeshes']:
        if sm['material'] in kinds:
            out.append(flat[sm['start']:sm['start'] + sm['count']].reshape(-1, 3))
    return np.vstack(out) if out else np.zeros((0, 3), int)


skin_ids = [k for k in M if k.startswith('skin_')]
parts = [(k, M[k], tris_of(M[k], {'skin'})) for k in skin_ids] + [('head', M['head'], tris_of(M['head'], {'face', 'lips', 'skin'}))]

# ---------------------------------------------------------------- occluders: skin, head, shorts
P_, T_, off = [], [], 0
for k in skin_ids + ['head']:
    t = tris_of(M[k], {'skin', 'cloth', 'face', 'lips'})
    P_.append(M[k]['positions'])
    T_.append(t + off)
    off += len(M[k]['positions'])
bvh = BVHTree.FromPolygons(np.vstack(P_).tolist(), np.vstack(T_).tolist())

# cosine-weighted hemisphere directions (z up), turned per vertex
NR = 22
i = np.arange(NR) + 0.5
r = np.sqrt(i / NR)
phi = i * np.pi * (3 - np.sqrt(5))
HEMI = np.c_[r * np.cos(phi), r * np.sin(phi), np.sqrt(1 - r * r)]
MAXD = 0.22


def vertex_ao(P, N, used):
    ao = np.ones(len(P))
    for v in used:
        n = N[v]
        a = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 1.0, 0])
        t = np.cross(n, a); t /= np.linalg.norm(t); b = np.cross(n, t)
        rot = rng.uniform(0, 2 * np.pi)
        c, s_ = np.cos(rot), np.sin(rot)
        tt, bb = c * t + s_ * b, -s_ * t + c * b
        o = (P[v] + n * 0.0015).tolist()
        occ = 0.0
        for d in HEMI:
            dv = d[0] * tt + d[1] * bb + d[2] * n
            h = bvh.ray_cast(o, dv.tolist(), MAXD)
            if h[0] is not None:
                occ += 1 - (h[3] / MAXD) ** 0.7
        ao[v] = 1 - occ / NR
    return ao


# ---------------------------------------------------------------- bones: which part of the body a point is near
bone_ids = [k for k, s in cat.items() if s['tissue'] == 'bone' and k in M]
CLASS = {'hand': ('finger_of_hand', 'metacarp', 'capitate', 'hamate', 'lunate', 'pisiform', 'scaphoid', 'trapezi', 'triquetrum'),
         'foot': ('finger_of_foot', 'metatars', 'calcaneus', 'talus', 'cuboid', 'cuneiform', 'navicular', 'sesamoid'),
         'knee': ('patella',), 'elbow': ('ulna',), 'shin': ('tibia',)}
bp, bc = [], []
for k in bone_ids:
    cls = next((c for c, keys in CLASS.items() if any(x in k for x in keys)), 'other')
    p = M[k]['positions'][::3]
    bp.append(p)
    bc += [cls] * len(p)
bp = np.vstack(bp)
bc = np.array(bc)
btree = cKDTree(bp)
# the elbow is the ulna's upper end, the knee the patella and the tibia's top
ulna_top = {sd: M['ulna_' + sd]['positions'][:, 1].max() for sd in 'lr' if 'ulna_' + sd in M}


# ---------------------------------------------------------------- rasterising per-vertex values into texture space
def raster(uv, tris, vals, W, H):
    out = np.zeros((H, W, vals.shape[1]))
    got = np.zeros((H, W), bool)
    px = np.c_[uv[:, 0] * W - 0.5, (1 - uv[:, 1]) * H - 0.5]
    for t in tris:
        a, b, c = px[t]
        x0, x1 = int(max(np.floor(min(a[0], b[0], c[0])), 0)), int(min(np.ceil(max(a[0], b[0], c[0])), W - 1))
        y0, y1 = int(max(np.floor(min(a[1], b[1], c[1])), 0)), int(min(np.ceil(max(a[1], b[1], c[1])), H - 1))
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-12:
            continue
        l1 = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / den
        l2 = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / den
        l3 = 1 - l1 - l2
        inside = (l1 >= -0.02) & (l2 >= -0.02) & (l3 >= -0.02)
        if not inside.any():
            continue
        v = l1[inside, None] * vals[t[0]] + l2[inside, None] * vals[t[1]] + l3[inside, None] * vals[t[2]]
        out[ys[inside], xs[inside]] = v
        got[ys[inside], xs[inside]] = True
    return out, got


def dilate(img, got, px=10):
    d, (iy, ix) = distance_transform_edt(~got, return_indices=True)
    fill = (d > 0) & (d <= px)
    img[fill] = img[iy[fill], ix[fill]]
    return img


# ---------------------------------------------------------------- 3D value noise (fBm), seamless across UV islands
TAB = rng.uniform(-1, 1, 1 << 16)


def vnoise(P, scale, salt):
    q = P / scale + salt
    i0 = np.floor(q).astype(np.int64)
    f = q - i0
    u = f * f * (3 - 2 * f)
    acc = 0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                h = ((i0[:, 0] + dx) * 73856093) ^ ((i0[:, 1] + dy) * 19349663) ^ ((i0[:, 2] + dz) * 83492791)
                w = (u[:, 0] if dx else 1 - u[:, 0]) * (u[:, 1] if dy else 1 - u[:, 1]) * (u[:, 2] if dz else 1 - u[:, 2])
                acc = acc + w * TAB[h & 0xFFFF]
    return acc


def fbm(P, scale, salt, octaves=3):
    s, a, tot, n = scale, 1.0, 0.0, 0.0
    for o in range(octaves):
        s_ = vnoise(P, s, salt + 17.3 * o)
        tot = tot + a * s_
        n += a
        s *= 0.5
        a *= 0.55
    return tot / n


to_lin = lambda a: np.power(a / 255.0, 2.2)
to_srgb = lambda a: np.clip(np.power(np.clip(a, 0, 1), 1 / 2.2) * 255 + 0.5, 0, 255).astype(np.uint8)


def process(kind):
    """kind 'skin' (body patches + base skin, skin_* textures) or 'face' (head, face_* textures)."""
    albedo = np.asarray(Image.open(os.path.join(TEXIN, kind + '_albedo.jpg')).convert('RGB')).astype(np.float64)
    rough_img = Image.open(os.path.join(TEXIN, kind + '_roughness.jpg')).convert('L')
    H, W = albedo.shape[:2]
    acc = np.zeros((H, W, 8))
    got = np.zeros((H, W), bool)
    for k, m, tris in parts:
        if (kind == 'face') != (k == 'head') or len(tris) == 0:
            continue
        used = np.unique(tris)
        P, N = m['positions'], m['normals']
        ao = vertex_ao(P, N, used)
        vals = np.c_[P, N, ao, np.zeros(len(P))]
        img, g = raster(m['uvs'], tris, vals, W, H)
        acc[g] = img[g]
        got |= g
        print('  %-28s %6d verts, ao mean %.3f' % (k, len(used), ao[used].mean()), flush=True)
    acc = dilate(acc, got)
    cov = (distance_transform_edt(~got) <= 10)
    P = acc[cov][:, :3]
    Nn = acc[cov][:, 3:6]
    ao = np.clip(acc[cov][:, 6], 0, 1)
    lin = to_lin(albedo[cov])

    # occlusion
    k_ao = AO_K if kind == 'skin' else FACE_AO_K
    lin = lin * (1 - k_ao * (1 - ao) ** 1.15)[:, None]
    # variation from 3D noise: luminance blotches at 6 cm / 1.5 cm / 4 mm; redness and tan independent
    lum = 0.055 * fbm(P, 0.06, 1.0) + 0.035 * fbm(P, 0.015, 5.0) + 0.02 * fbm(P, 0.004, 9.0, 2)
    red = 0.07 * fbm(P, 0.045, 21.0) + 0.03 * fbm(P, 0.012, 33.0)
    tan = 0.04 * fbm(P, 0.09, 41.0)
    lin = lin * (1 + lum)[:, None]
    lin[:, 0] *= 1 + red
    lin[:, 1] *= 1 + 0.25 * red - tan
    lin[:, 2] *= 1 - 0.2 * red - 1.6 * tan
    rough = np.asarray(rough_img.resize((W, H), Image.BILINEAR)).astype(np.float64)[cov] / 255.0

    if kind == 'skin':
        d, j = btree.query(P)
        cls = bc[j]
        near = np.clip(1 - d / 0.035, 0, 1)
        warm = np.zeros(len(P))
        warm += np.where(cls == 'hand', 0.9, 0) * np.clip(1 - d / 0.03, 0, 1)
        warm += np.where(cls == 'foot', 0.7, 0) * np.clip(1 - d / 0.03, 0, 1)
        warm += np.where(cls == 'knee', 1.0, 0) * near
        side_x = np.sign(P[:, 0])
        top = np.array([ulna_top.get('l' if s > 0 else 'r', 99) for s in side_x])
        elbow = (cls == 'elbow') & (P[:, 1] > top - 0.06)
        warm += np.where(elbow, 0.8, 0) * near
        # knuckles, knees, elbows, heels: warmer and a touch darker
        lin[:, 0] *= 1 + 0.10 * warm
        lin[:, 1] *= 1 - 0.03 * warm
        lin[:, 2] *= 1 - 0.06 * warm
        # inner arms and thighs (normals toward the midline on the limbs) see less sun: lighter
        limb = (np.abs(P[:, 0]) > 0.12) | (P[:, 1] < 0.85)
        inner = np.clip(-np.sign(P[:, 0]) * Nn[:, 0], 0, 1) * limb
        lin = lin * (1 + 0.07 * inner)[:, None]
        # a few small moles on the trunk, back and arms
        cand = np.nonzero((P[:, 1] > 0.9) & (P[:, 1] < 1.45))[0]
        pick = P[rng.choice(cand, 34, replace=False)]
        rad = rng.uniform(0.0009, 0.0022, len(pick))
        mt = cKDTree(pick)
        dd, jj = mt.query(P)
        spot = np.exp(-(dd / rad[jj]) ** 2)
        lin = lin * (1 - 0.45 * spot)[:, None]
        lin[:, 2] *= 1 - 0.15 * spot
        # roughness: oilier upper chest and back, drier hands, feet, knees, elbows
        oily = np.clip(1 - np.abs(P[:, 0]) / 0.14, 0, 1) * np.clip(1 - np.abs(P[:, 1] - 1.32) / 0.14, 0, 1)
        rough = 0.53 + 0.05 * fbm(P, 0.03, 61.0) + 0.035 * fbm(P, 0.007, 71.0, 2) - 0.07 * oily + 0.08 * warm + 0.06 * (1 - ao)
    else:
        # face: keep its painted roughness (oily T-zone), add fine breakup and creases
        rough = np.maximum(rough, 0.46) + 0.035 * fbm(P, 0.006, 81.0, 2) + 0.05 * (1 - ao)     # no wet, plastic shine
    out_a = albedo.copy().astype(np.uint8)
    out_a[cov] = to_srgb(lin)
    Image.fromarray(out_a).save(os.path.join(OUT, kind + '_albedo.jpg'), quality=93)
    rimg = np.zeros((H, W))
    rimg[cov] = np.clip(rough, 0.25, 0.85)
    rimg = gaussian_filter(rimg, 0.6)
    Image.fromarray((rimg * 255 + 0.5).astype(np.uint8)).resize((1024, 1024), Image.LANCZOS).save(os.path.join(OUT, kind + '_roughness.jpg'), quality=93)
    print(kind, 'maps written: %d texels, ao mean %.3f' % (cov.sum(), ao.mean()), flush=True)


for kind in ('skin', 'face'):
    process(kind)
