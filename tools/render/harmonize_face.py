"""
Make the face texture belong to the body: the face albedo is projected from photographs, so it carries
their lighting (dark eye sockets, hollow cheeks, a shadow band under the jaw) and their colour, and the
head reads as a separate, pasted-on asset next to the body's baked skin.

  python3 harmonize_face.py <face_albedo.jpg> <skin_albedo.jpg> <head dir> <body dir> <out face_albedo.jpg>
      [--delight 0.92] [--sigma 12] [--match 0.85] [--seam 0.05]

  1. De-light: the face's large-scale luminance (blurred over about a centimetre) is flattened toward its
     median, keeping pores, stubble, brows and lips (the scalp, brows, lips and lashes are left alone:
     head_masks.npz from make_head.py).
  2. Tone: the face's mean colour moves toward the body skin's.
  3. Seam: along the neck seam (make_body.py welds the body to the head's rim) the face takes the body's
     colour, fading out over a few centimetres up the head, so no line shows where the two meet.
Needs numpy, scipy and Pillow.
"""
import os
import sys
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter
from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import cKDTree

args = sys.argv[1:]
FACE, SKIN, HEAD, BODY, OUT = args[:5]


def opt(k, d):
    return type(d)(args[args.index('--' + k) + 1]) if '--' + k in args else d


DELIGHT, SIGMA, MATCH, SEAM = opt('delight', 0.92), opt('sigma', 12.0), opt('match', 0.85), opt('seam', 0.05)


def read_obj(path):
    V, VT, F, FT = [], [], [], []
    for line in open(path):
        if line.startswith('v '):
            V.append([float(x) for x in line.split()[1:4]])
        elif line.startswith('vt '):
            VT.append([float(x) for x in line.split()[1:3]])
        elif line.startswith('f '):
            c = [t.split('/') for t in line.split()[1:4]]
            F.append([int(t[0]) - 1 for t in c])
            FT.append([int(t[1]) - 1 for t in c])
    return np.array(V), np.array(VT), np.array(F), np.array(FT)


to_lin = lambda a: np.power(a / 255.0, 2.2)
to_srgb = lambda a: np.clip(np.power(np.clip(a, 0, 1), 1 / 2.2) * 255 + 0.5, 0, 255).astype(np.uint8)

face = to_lin(np.asarray(Image.open(FACE).convert('RGB')).astype(np.float64))
skin = to_lin(np.asarray(Image.open(SKIN).convert('RGB')).astype(np.float64))
H, W = face.shape[:2]
HS, WS = skin.shape[:2]

hv, hvt, hf, hft = read_obj(os.path.join(HEAD, 'head_skin.obj'))
masks = np.load(os.path.join(HEAD, 'head_masks.npz'))
keep_out = np.zeros(len(hv))
for k in ('scalp', 'brows', 'lips', 'lash'):
    if k in masks.files:
        keep_out = np.maximum(keep_out, masks[k])

# per UV point: its 3D position and mask (a UV point belongs to one vertex)
vt_v = np.zeros(len(hvt), int)
vt_v[hft.reshape(-1)] = hf.reshape(-1)
px = np.c_[hvt[:, 0] * W, (1 - hvt[:, 1]) * H]

# texels the head covers
cov_img = Image.new('L', (W, H), 0)
dr = ImageDraw.Draw(cov_img)
for t in hft:
    dr.polygon([tuple(px[i]) for i in t], fill=255)
cov = np.asarray(cov_img) > 0
ys, xs = np.nonzero(cov)
interp = LinearNDInterpolator(px, np.c_[hv[vt_v], keep_out[vt_v]])
vals = interp(np.c_[xs + 0.5, ys + 0.5])
okv = np.isfinite(vals[:, 0])
P3 = np.full((H, W, 3), np.nan)
P3[ys[okv], xs[okv]] = vals[okv, :3]
KO = np.zeros((H, W))
KO[ys[okv], xs[okv]] = vals[okv, 3]
valid = cov & (KO < 0.3) & np.isfinite(P3[:, :, 0])
print('face texels %d, skin texels used %d' % (cov.sum(), valid.sum()))

# 1. de-light
L = face @ np.array([0.2126, 0.7152, 0.0722])
vw = valid.astype(float)
Lb = gaussian_filter(L * vw, SIGMA) / np.maximum(gaussian_filter(vw, SIGMA), 1e-4)
L0 = np.median(L[valid])
gain = np.power(np.clip(L0 / np.maximum(Lb, 1e-4), 0.45, 2.6), DELIGHT)
# full strength on skin, fading to none over the scalp, brows and lips
wsk = np.clip(gaussian_filter(vw, 3.0), 0, 1)
gain = 1 + (gain - 1) * wsk
out = face * gain[:, :, None]

# 2. tone toward the body's skin
body_px = skin.reshape(-1, 3)
body_px = body_px[body_px.sum(1) > 0.01]
body_mean = body_px.mean(0)
face_mean = out[valid].mean(0)
tone = np.power(body_mean / face_mean, MATCH)
out[cov] = out[cov] * tone
print('body mean', (body_mean * 255).round(1), 'face mean before', (face[valid].mean(0) * 255).round(1), 'after', (out[valid].mean(0) * 255).round(1))

# 3. the neck seam: the face takes the body's colour along the rim, fading up the head
bv, bvt, bf, bft = read_obj(os.path.join(BODY, 'body_skin.obj'))
seam = np.load(os.path.join(BODY, 'body_seam.npz'))['idx']
bvt_of_v = np.full(len(bv), -1)
bvt_of_v[bf.reshape(-1)] = bft.reshape(-1)
# the head's rim: edges with one face
e = np.sort(np.concatenate([hf[:, [0, 1]], hf[:, [1, 2]], hf[:, [2, 0]]]), 1)
u, c = np.unique(e, axis=0, return_counts=True)
rim = np.unique(u[c == 1])
# the neck rim is the lowest open loop (the head may have other openings: eyes, mouth)
rim = rim[hv[rim, 2] < np.percentile(hv[rim, 2], 100) - 0.0]
rim = rim[hv[rim, 2] < hv[:, 2].min() + 0.08]
print('neck rim vertices', len(rim))
blur_face = np.stack([gaussian_filter(out[:, :, k] * vw, 5) for k in range(3)], 2) / np.maximum(gaussian_filter(vw, 5), 1e-4)[:, :, None]
cov_s = (skin.sum(2) > 0.01).astype(float)
blur_skin = np.stack([gaussian_filter(skin[:, :, k] * cov_s, 5) for k in range(3)], 2) / np.maximum(gaussian_filter(cov_s, 5), 1e-4)[:, :, None]
btree = cKDTree(bv[seam])
v_vt = {}
for vi, ti in zip(hf.reshape(-1), hft.reshape(-1)):
    v_vt.setdefault(vi, ti)
ratios = []
for vi in rim:
    ti = v_vt[vi]
    fx, fy = int(np.clip(px[ti, 0], 0, W - 1)), int(np.clip(px[ti, 1], 0, H - 1))
    _, j = btree.query(hv[vi])
    bt = bvt_of_v[seam[j]]
    sx, sy = int(np.clip(bvt[bt, 0] * WS, 0, WS - 1)), int(np.clip((1 - bvt[bt, 1]) * HS, 0, HS - 1))
    ratios.append(blur_skin[sy, sx] / np.maximum(blur_face[fy, fx], 1e-4))
ratios = np.clip(np.array(ratios), 0.4, 2.5)
rtree = cKDTree(hv[rim])
# smooth along the rim
_, nb = rtree.query(hv[rim], k=min(9, len(rim)))
ratios = np.exp(np.log(ratios)[nb].mean(1))
d, j = rtree.query(P3[ys[okv], xs[okv]])
w = 1 - np.clip(d / SEAM, 0, 1)
w = w * w * (3 - 2 * w)
fac = 1 + (ratios[j] - 1) * w[:, None]
out[ys[okv], xs[okv]] *= fac
print('seam ratio mean', ratios.mean(0).round(3), 'min', ratios.min(0).round(3), 'max', ratios.max(0).round(3))

res = np.asarray(Image.open(FACE).convert('RGB')).copy()
res[cov] = to_srgb(out[cov])
os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
Image.fromarray(res).save(OUT, quality=93)
print('wrote', OUT)
