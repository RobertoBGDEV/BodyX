"""
Tap map: which muscle a tap selects at every point of the skin, drawn front and back.

  tap_map.py -- <pack.bxm> <catalog.json> <out.png> [--skin-from <pack with skin>] [--lift] [--title T]

From each skin vertex a ray goes straight in (as a tap does, through the skin) and the first muscle it
meets colours that point; the priority muscles (deltoid, pectoralis major, biceps, triceps, trapezius,
latissimus) each get their own colour, everything else is grey. --skin-from casts the same rays (from
another pack's skin) into a pack without skin, e.g. the unsculpted source anatomy; --lift applies the
athlete's neck fit to that pack first. Runs with Blender's Python module (bpy, for the BVH).
"""
import sys
import os
import json
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import bpy  # noqa: F401  (mathutils)
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'anatomy-pipeline'))
import bxm_py  # noqa: E402

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
PACK, CAT, OUT = argv[0], argv[1], argv[2]


def opt(name, default=None):
    return argv[argv.index('--' + name) + 1] if '--' + name in argv else default


COLORS = {
    'clavicular_part_of_deltoid_muscle': (230, 80, 60), 'acromial_part_of_deltoid_muscle': (250, 150, 40),
    'scapular_spinal_part_of_deltoid_muscle': (200, 60, 140),
    'clavicular_head_of_pectoralis_major_muscle': (70, 130, 230), 'sternocostal_head_of_pectoralis_major_muscle': (40, 70, 170),
    'abdominal_part_of_pectoralis_major_muscle': (120, 170, 250),
    'long_head_of_biceps_brachii': (60, 180, 90), 'short_head_of_biceps_brachii': (150, 220, 110),
    'long_head_of_triceps_brachii': (150, 90, 210), 'lateral_head_of_triceps_brachii': (200, 150, 240), 'medial_head_of_triceps_brachii': (110, 60, 150),
    'descending_part_of_trapezius_muscle': (240, 200, 60), 'transverse_part_of_trapezius_muscle': (210, 150, 70), 'ascending_part_of_trapezius_muscle': (160, 110, 50),
    'latissimus_dorsi_muscle': (40, 170, 170),
}
hdr, M = bxm_py.read(PACK)
S = {s['id']: s for s in json.load(open(CAT))['structures']}
soft = [k for k, s in S.items() if s['tissue'] in ('muscle', 'connective') and k in M]
P_, T_, own, off = [], [], [], 0
for k in soft:
    P = M[k]['positions']
    if '--lift' in argv:
        import neck_fit
        bl = neck_fit.lift(np.c_[P[:, 0], -P[:, 2], P[:, 1]])
        P = np.c_[bl[:, 0], bl[:, 2], -bl[:, 1]]
    P_.append(P)
    T_.append(M[k]['indices'] + off)
    own += [k] * len(M[k]['indices'])
    off += len(P)
bvh = BVHTree.FromPolygons(np.vstack(P_).tolist(), np.vstack(T_).tolist())
own = np.array(own)
# skin points
SH, SM = (bxm_py.read(opt('skin-from')) if opt('skin-from') else (hdr, M))
SS = {s['id']: s for s in json.load(open(opt('skin-from').replace('body_athlete.bxm', 'catalog_athlete.json')))['structures']} if opt('skin-from') else S
skin = [k for k, s in SS.items() if s['tissue'] == 'skin' and k in SM and k.startswith('skin_')]
SP = np.vstack([SM[k]['positions'] for k in skin])
SN = np.vstack([SM[k]['normals'] for k in skin])
col = np.full((len(SP), 3), 205, np.uint8)
for i in range(len(SP)):
    h = bvh.ray_cast((SP[i] + SN[i] * 0.001).tolist(), (-SN[i]).tolist(), 0.08)
    if h[0] is None:
        continue
    k = own[h[2]]
    b = k[:-2] if k[-2:] in ('_l', '_r') else k
    if b in COLORS:
        col[i] = COLORS[b]
    else:
        col[i] = (150, 150, 155)


def view(front):
    # orthographic, upper body; front: looking along -z (the subject faces +z); back: along +z
    W, H = 360, 420
    x0, x1, y0, y1 = -0.36, 0.36, 0.95, 1.79
    img = np.full((H, W, 3), 245, np.uint8)
    zb = np.full((H, W), -1e9)
    vis = SN[:, 2] > -0.05 if front else SN[:, 2] < 0.05
    for i in np.nonzero(vis)[0]:
        x, y, z = SP[i]
        # seen from the front the subject's left (+x) is on the image's right; from behind, on its left
        u = int((x - x0) / (x1 - x0) * W) if front else int((x1 - x) / (x1 - x0) * W)
        v = int((y1 - y) / (y1 - y0) * H)
        d = z if front else -z
        for du in (0, 1):
            for dv in (0, 1):
                uu, vv = u + du, v + dv
                if 0 <= uu < W and 0 <= vv < H and d > zb[vv, uu]:
                    zb[vv, uu] = d
                    img[vv, uu] = col[i]
    return Image.fromarray(img)


f, b = view(True), view(False)
out = Image.new('RGB', (f.width * 2 + 10, f.height + 34), (255, 255, 255))
out.paste(f, (0, 34))
out.paste(b, (f.width + 10, 34))
d = ImageDraw.Draw(out)
try:
    font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 16)
except OSError:
    font = ImageFont.load_default()
d.text((8, 8), opt('title', os.path.basename(PACK)), fill=(20, 20, 20), font=font)
out.save(OUT)
print('wrote', OUT, len(SP), 'skin points')
