"""
Builds the head for the "athlete" model variant, following the character reference sheet:
young athletic male, strong angular jaw, prominent chin, high cheekbones, straight defined nose,
almond eyes, thick dark brows, defined lips, thick neck, voluminous dark wavy hair (full on top,
short on the sides).

Source: MakeHuman base mesh + targets (CC0). The head is shaped with MakeHuman's own macro and
face targets, fitted over the anatomical skull of the BodyX pack (eye centres aligned, a few
millimetres of soft tissue over the cranium), cut at the base of the neck and tucked under the
trapezius and clavicles. It is then subdivided, and the hair is sculpted on the dense mesh: a
volume profile (full on top, faded sides), wavy locks from anisotropic noise aligned with the
strand direction, and grooves between the locks. Faces are tagged with materials (skin, hair,
brows, lips; sclera, iris, pupil) that the app colours from the reference palette.

  python make_head.py -- <makehuman/data dir> <anatomy body.bxm> <out_dir>
Writes head_skin.obj and head_eyes.obj (Blender coordinates: Z up, front = -Y, metres).
"""
import sys, os
import numpy as np
import bpy
from mathutils import Vector, noise as mnoise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bxm_py

ARGS = sys.argv[sys.argv.index('--') + 1:]
MH, BXM, OUT = ARGS[0], ARGS[1], ARGS[2]
os.makedirs(OUT, exist_ok=True)

MACRO = {
    'macrodetails/universal-male-young-maxmuscle-averageweight': 1.0,
    'macrodetails/caucasian-male-young': 1.0,
}
FACE = {
    'head/head-square': 0.75, 'head/head-fat-decr': 0.35, 'head/head-age-decr': 0.25,
    'head/head-scale-vert-decr': 0.15,
    'chin/chin-bones-incr': 0.8, 'chin/chin-width-incr': 0.45, 'chin/chin-prominent-incr': 0.4,
    'chin/chin-height-decr': 0.2, 'chin/chin-cleft-incr': 0.2,
    'cheek/l-cheek-bones-incr': 0.55, 'cheek/r-cheek-bones-incr': 0.55,
    'cheek/l-cheek-volume-decr': 0.2, 'cheek/r-cheek-volume-decr': 0.2,
    'cheek/l-cheek-inner-decr': 0.15, 'cheek/r-cheek-inner-decr': 0.15,
    'nose/nose-hump-decr': 0.45, 'nose/nose-scale-vert-decr': 0.15, 'nose/nose-width1-decr': 0.2,
    'nose/nose-width2-decr': 0.15, 'nose/nose-point-width-decr': 0.25, 'nose/nose-flaring-decr': 0.25,
    'nose/nose-greek-incr': 0.15, 'nose/nose-point-up': 0.15,
    'eyebrows/eyebrows-trans-down': 0.3, 'eyebrows/eyebrows-angle-down': 0.2, 'forehead/forehead-nubian-incr': 0.15,
    'forehead/forehead-scale-vert-decr': 0.25,
    'eyes/l-eye-height2-decr': 0.35, 'eyes/r-eye-height2-decr': 0.35, 'eyes/l-eye-bag-decr': 0.5, 'eyes/r-eye-bag-decr': 0.5,
    'eyes/l-eye-corner1-up': 0.2, 'eyes/r-eye-corner1-up': 0.2,
    'mouth/mouth-cupidsbow-incr': 0.4, 'mouth/mouth-lowerlip-volume-incr': 0.3, 'mouth/mouth-upperlip-volume-incr': 0.2,
    'mouth/mouth-scale-horiz-incr': 0.1, 'mouth/mouth-scale-vert-decr': 0.1,
    'neck/neck-scale-horiz-incr': 0.55, 'neck/neck-scale-depth-incr': 0.35,
}

# ------------------------------------------------------------------ MakeHuman mesh + targets
V, F, G = [], [], []
group = None
for line in open(os.path.join(MH, '3dobjs', 'base.obj')):
    if line.startswith('v '):
        V.append([float(x) for x in line.split()[1:4]])
    elif line.startswith('g '):
        group = line.split()[1]
    elif line.startswith('f '):
        F.append([int(t.split('/')[0]) - 1 for t in line.split()[1:]])
        G.append(group)
V = np.array(V)


def target(name, w):
    d = np.zeros_like(V)
    path = os.path.join(MH, 'targets', name + '.target')
    if not os.path.exists(path):
        print('missing target', name)
        return d
    for line in open(path):
        if line.startswith('#') or not line.strip():
            continue
        a = line.split()
        d[int(a[0])] = [float(x) for x in a[1:4]]
    return d * w


for name, w in {**MACRO, **FACE}.items():
    V = V + target(name, w)
V = V * 0.1  # decimetres -> metres; MakeHuman is Y-up, front +Z (same as the BXM pack)


def verts_of(groups):
    return np.unique(np.concatenate([np.array(f) for f, g in zip(F, G) if g in groups]))


body_faces = [f for f, g in zip(F, G) if g == 'body']
eyeL_v, eyeR_v = verts_of({'helper-l-eye'}), verts_of({'helper-r-eye'})
mouth_v = verts_of({'helper-upper-teeth', 'helper-lower-teeth'})
mh_eye = np.vstack([V[eyeL_v], V[eyeR_v]]).mean(0)

# ------------------------------------------------------------------ anatomy landmarks + fit
_, meshes = bxm_py.read(BXM)
a_eye = np.vstack([m['positions'] for k, m in meshes.items() if 'eyeball' in k]).mean(0)
shell = np.vstack([m['positions'] for k, m in meshes.items() if m['positions'][:, 1].mean() > 1.52])
cr_a = shell[shell[:, 1] > a_eye[1]]
SKIN = 0.0045
a_top = cr_a[:, 1].max() + SKIN
a_half = np.abs(cr_a[:, 0]).max() + SKIN + 0.002
a_back = cr_a[:, 2].min() - SKIN

hv = V[np.unique(np.concatenate([np.array(f) for f in body_faces]))]
cr_m = hv[(hv[:, 1] > mh_eye[1]) & (np.abs(hv[:, 0]) < 0.12)]
m_top, m_half, m_back = cr_m[:, 1].max(), np.abs(cr_m[:, 0]).max(), cr_m[:, 2].min()
S = np.array([a_half / m_half, (a_top - a_eye[1]) / (m_top - mh_eye[1]), (a_eye[2] - a_back) / (mh_eye[2] - m_back)])
print('fit scales', S.round(3))
# Face keeps natural proportions (uniform scale from the width); only the cranium above the
# eyes is stretched to sit over the anatomical skull.
R = V - mh_eye
top_h = m_top - mh_eye[1]
yr = R[:, 1]
fy = np.where(yr < 0, S[0], S[0] + (S[1] - S[0]) * np.clip(yr / top_h, 0, 1))
P = np.stack([R[:, 0] * S[0], yr * fy, R[:, 2] * S[2]], 1) + a_eye


def smoothstep(a, b, x):
    y = np.clip((x - a) / (b - a), 0, 1)
    return y * y * (3 - 2 * y)


# ------------------------------------------------------------------ head + neck down to the clavicles
# Keep the neck down to the jugular notch, but not the shoulders: below the jaw only the neck
# column (|x| < NECK_HALF) is kept. Its lower rim is drawn inwards so it disappears under the
# trapezius, clavicles and pectorals of the muscle body (the anatomical neck muscles are dropped
# by build_model.py for this variant).
CUT, JAW, NECK_HALF = 1.398, 1.488, 0.086
keep = [f for f in body_faces
        if P[f, 1].min() >= CUT and (P[f, 1].min() >= 1.47 or np.abs(P[f, 0]).max() <= NECK_HALF)]
used = np.unique(np.concatenate([np.array(f) for f in keep]))
remap = -np.ones(len(V), int)
remap[used] = np.arange(len(used))
Ph = P[used].copy()
faces = [[remap[i] for i in f] for f in keep]
neck_axis = np.array([0.0, 0.0, -0.035])
low = Ph[:, 1] < JAW
t = np.clip((JAW - Ph[low, 1]) / (JAW - CUT), 0, 1)
d = Ph[low][:, [0, 2]] - neck_axis[[0, 2]]
front = smoothstep(0.0, 0.05, d[:, 1] - 0.0)                 # throat: barely tucked, it meets the clavicles
k = 1 - (0.10 - 0.07 * front) * t ** 2.2
Ph[low, 0] = neck_axis[0] + d[:, 0] * k
Ph[low, 2] = neck_axis[2] + d[:, 1] * k
print('head + neck', len(Ph), 'verts', len(faces), 'faces')


# ------------------------------------------------------------------ Blender helpers
def to_blender(p):
    return np.stack([p[:, 0], -p[:, 2], p[:, 1]], 1)


def from_blender(b):
    return np.stack([b[:, 0], b[:, 2], -b[:, 1]], 1)


def make(name, verts, faces):
    me = bpy.data.meshes.new(name)
    me.from_pydata(to_blender(verts).tolist(), [], faces)
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    for p in me.polygons:
        p.use_smooth = True
    return ob


def subdivided(ob, levels):
    """Catmull-Clark subdivision; returns (Y-up verts, polygon list, Y-up vertex normals)."""
    m = ob.modifiers.new('sub', 'SUBSURF')
    m.levels = levels
    dg = bpy.context.evaluated_depsgraph_get()
    me = ob.evaluated_get(dg).to_mesh()
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', co)
    nrm = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('normal', nrm)
    polys = [list(p.vertices) for p in me.polygons]
    return from_blender(co.reshape(-1, 3)), polys, from_blender(nrm.reshape(-1, 3))


def neighbours(n, polys):
    e = []
    for p in polys:
        for a, b in zip(p, p[1:] + p[:1]):
            e.append((a, b))
    e = np.array(e)
    e = np.vstack([e, e[:, ::-1]])
    deg = np.bincount(e[:, 0], minlength=n).astype(float)
    return e, deg


def laplace(x, e, deg, it, lam=0.5, w=None):
    for _ in range(it):
        acc = np.zeros_like(x)
        np.add.at(acc, e[:, 0], x[e[:, 1]])
        avg = acc / np.maximum(deg, 1)[:, None]
        step = lam if w is None else lam * w[:, None]
        x = x + step * (avg - x)
    return x


# ------------------------------------------------------------------ dense skin mesh
base = make('head_base', Ph, faces)
D, polys, N = subdivided(base, 2)
e, deg = neighbours(len(D), polys)
print('dense head', len(D), 'verts', len(polys), 'quads')

rel = D - a_eye
eyeL = P[eyeL_v].mean(0) - a_eye
eyeR = P[eyeR_v].mean(0) - a_eye
mouth = P[mouth_v].mean(0) - a_eye

# head-centred spherical coordinates (az 0 = front, +-pi = back; el up from the ear plane)
cran = rel[rel[:, 1] > 0.03]
C = np.array([0.0, 0.025, (cran[:, 2].max() + cran[:, 2].min()) / 2])
h = rel - C
az = np.arctan2(h[:, 0], h[:, 2])
aaz = np.abs(az)
el = np.arctan2(h[:, 1], np.hypot(h[:, 0], h[:, 2]))
front_w = (np.cos(az) + 1) / 2

# ears: the vertices that stand out sideways at ear height, plus a margin
ear = np.zeros(len(D), bool)
for s in (1, -1):
    band = (rel[:, 1] > -0.05) & (rel[:, 1] < 0.025) & (s * rel[:, 0] > 0)
    idx = np.nonzero(band)[0]
    outer = idx[np.argsort(-s * rel[idx, 0])[:120]]
    E = rel[outer].mean(0)
    E[0] -= s * 0.010
    q = (rel - E) / np.array([0.030, 0.036, 0.024])
    ear |= (np.einsum('ij,ij->i', q, q) < 1) & (s * rel[:, 0] > 0)
    print('ear', 'L' if s > 0 else 'R', E.round(3), 'az %.2f' % np.arctan2(E[0] - C[0], E[2] - C[2]))

# hairline height (above the eye centre) around the head
HL_AZ = [0.00, 0.40, 0.80, 1.05, 1.22, 1.36, 1.46, 1.62, 2.05, 2.35, 2.75, np.pi]
HL_Y = [0.070, 0.074, 0.050, 0.008, -0.026, -0.026, 0.022, 0.026, 0.020, -0.050, -0.072, -0.078]
hairline = np.interp(aaz, HL_AZ, HL_Y)
dh = rel[:, 1] - hairline
hair = smoothstep(0.0, 0.006, dh) * (~ear)                  # displacement weight
hair_mat = (dh > -0.0008) & (~ear)                           # every displaced vertex is hair-coloured

# brows: thick, slightly arched, low over the eyes
brows = np.zeros(len(D))
for eye in (eyeL, eyeR):
    s = np.sign(eye[0]) if eye[0] != 0 else 1.0
    u = (s * rel[:, 0] - 0.0095) / 0.047
    uc = np.clip(u, 0, 1)
    yb = eye[1] + 0.0150 + 0.0040 * np.sin(np.pi * uc * 0.85) - 0.0040 * uc
    th = 0.0090 * (1 - uc) ** 0.7 + 0.0030 * uc
    m = 1 - smoothstep(th * 0.5 - 0.0008, th * 0.5 + 0.0008, np.abs(rel[:, 1] - yb))
    m = m * smoothstep(-0.10, 0.0, u) * (1 - smoothstep(0.92, 1.05, u))
    m = m * (rel[:, 2] > eye[2] - 0.015)
    brows = np.maximum(brows, m)

# lips: mouth-centred ellipse on the front of the face
ly = np.where(rel[:, 1] > mouth[1], (rel[:, 1] - mouth[1]) / 0.0078, (mouth[1] - rel[:, 1]) / 0.0095)
lx = (rel[:, 0] - mouth[0]) / 0.0255
lips = (1 - smoothstep(0.75, 1.05, np.sqrt(lx ** 2 + ly ** 2))) * (rel[:, 2] > mouth[2] - 0.004)


# ------------------------------------------------------------------ hair sculpt
def noise_at(pts, scale, offset):
    sc, of = np.asarray(scale, float), np.asarray(offset, float)
    return np.array([mnoise.noise(Vector((p + of) * sc), noise_basis='PERLIN_NEW') for p in pts])


H = np.nonzero(hair > 0.001)[0]
hp = h[H]
topness = smoothstep(0.30, 0.85, np.sin(el[H]))          # 0 on the sides/back, 1 on top
fw = front_w[H]

# volume: full on top with a lifted front (textured quiff), faded short sides and back
crown = smoothstep(0.10, 0.80, np.sin(el[H]))
thick = (0.0050 + 0.0060 * smoothstep(-0.4, 0.4, -np.cos(az[H]))           # a little more at the back
         + 0.0170 * crown * (0.55 + 0.45 * fw)
         + 0.0040 * smoothstep(0.10, 0.50, np.sin(el[H])) * (1 - smoothstep(0.75, 0.95, np.sin(el[H])))  # fuller upper sides
         + 0.0060 * smoothstep(0.35, 0.80, np.sin(el[H])) * smoothstep(0.70, 0.98, fw))
fade = 0.20 + 0.80 * smoothstep(0.0, 0.024, dh[H])                         # tapered edge on sides/back
fade = np.maximum(fade, smoothstep(0.85, 0.97, fw) * smoothstep(0.0, 0.006, dh[H]))  # crisp front edge
thick *= fade
thick += 0.0045 * noise_at(hp, [1 / 0.045] * 3, (3.1, 7.7, 1.3)) * crown  # big soft waves on top

# locks: anisotropic noise, long along the strands (front-back on top, downward on the sides);
# the zero set of the noise gives the grooves between locks, the wave warp makes them wavy
waveT = 0.008 * np.sin(2 * np.pi * hp[:, 2] / 0.040 + 6.0 * noise_at(hp, [1 / 0.05] * 3, (9, 2, 5)))
qT = np.stack([hp[:, 0] + waveT, hp[:, 1], hp[:, 2]], 1)
nT = noise_at(qT, [1 / 0.016, 1 / 0.030, 1 / 0.048], (1.7, 4.2, 8.9))
waveS = 0.004 * np.sin(2 * np.pi * hp[:, 1] / 0.030 + 4.0 * noise_at(hp, [1 / 0.04] * 3, (5, 1, 3)))
lat = np.where(np.abs(hp[:, 0]) > np.abs(hp[:, 2]), hp[:, 2], hp[:, 0])   # across the strands on the sides
qS = np.stack([lat + waveS, hp[:, 1], np.abs(hp[:, 0]) + np.abs(hp[:, 2])], 1)
nS = noise_at(qS, [1 / 0.011, 1 / 0.032, 1 / 0.03], (6.3, 0.4, 2.2))
g = np.abs(topness * nT + (1 - topness) * nS)
locks = smoothstep(0.0, 0.30, g) - 0.6
amp = 0.0010 + 0.0036 * crown
disp = np.zeros(len(D))
disp[H] = hair[H] * (thick + amp * locks)

# displacement direction: heavily smoothed normals so locks do not fold over each other
Ns = laplace(N, e, deg, 20)
Ns /= np.linalg.norm(Ns, axis=1, keepdims=True)
X = D + Ns * disp[:, None]
X = laplace(X, e, deg, 2, lam=0.4, w=hair)                  # soften noise spikes on the hair only
X = X + Ns * (0.0005 * brows)[:, None]                        # brows sit just proud of the skin

# ------------------------------------------------------------------ materials + export


def triangulate(polys):
    tri, src = [], []
    for i, p in enumerate(polys):
        for j in range(1, len(p) - 1):
            tri.append((p[0], p[j], p[j + 1]))
            src.append(i)
    return np.array(tri), np.array(src)


def majority(tri, mat, passes=2):
    """Clean material borders: a face takes the material of at least two of its three neighbours."""
    E = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    E.sort(1)
    fid = np.tile(np.arange(len(tri)), 3)
    key = E[:, 0] * 10 ** 7 + E[:, 1]
    o = np.argsort(key)
    ks, fo = key[o], fid[o]
    same = ks[1:] == ks[:-1]
    a, b = fo[:-1][same], fo[1:][same]
    for _ in range(passes):
        cnt = np.zeros((len(tri), mat.max() + 1), int)
        np.add.at(cnt, (a, mat[b]), 1)
        np.add.at(cnt, (b, mat[a]), 1)
        best = cnt.argmax(1)
        flip = (cnt.max(1) >= 2) & (best != mat) & (cnt[np.arange(len(tri)), mat] == 0)
        mat = np.where(flip, best, mat)
    return mat


def write_obj(path, co, tri, mat_of_face, names):
    with open(path, 'w') as f:
        f.write('# BodyX athlete head, from the MakeHuman base mesh (CC0)\n')
        for v in co:
            f.write('v %.6f %.6f %.6f\n' % tuple(v))
        for k, n in enumerate(names):
            sel = np.nonzero(mat_of_face == k)[0]
            if not len(sel):
                continue
            f.write('usemtl %s\n' % n)
            for t in tri[sel] + 1:
                f.write('f %d %d %d\n' % tuple(t))
    print('wrote', path, len(co), 'verts', len(tri), 'tris', {n: int((mat_of_face == k).sum()) for k, n in enumerate(names)})


tri, _ = triangulate(polys)
avg = {n: w[tri].mean(1) for n, w in (('hair', hair_mat.astype(float)), ('brows', brows), ('lips', lips))}
mat = np.zeros(len(tri), int)                    # 0 skin
mat[avg['lips'] > 0.5] = 3
mat[avg['brows'] > 0.5] = 2
mat[avg['hair'] > 0.5] = 1
mat = majority(tri, mat)
write_obj(os.path.join(OUT, 'head_skin.obj'), to_blender(X), tri, mat, ['skin', 'hair', 'brows', 'lips'])

eye_v = np.concatenate([eyeL_v, eyeR_v])
eremap = -np.ones(len(V), int)
eremap[eye_v] = np.arange(len(eye_v))
eye_faces = [[eremap[i] for i in f] for f, g in zip(F, G) if g in ('helper-l-eye', 'helper-r-eye')]
eyes = make('head_eyes', P[eye_v], eye_faces)
ED, epolys, _ = subdivided(eyes, 2)
etri, _ = triangulate(epolys)
# classify each eye's faces by the angle from its forward axis (+Z, Y-up coordinates)
emat = np.zeros(len(etri), int)                  # 0 sclera
cen = ED[etri].mean(1)
for left in (True, False):
    sel = (cen[:, 0] > 0) if left else (cen[:, 0] <= 0)
    c = ED[ED[:, 0] > 0].mean(0) if left else ED[ED[:, 0] <= 0].mean(0)
    dvec = cen[sel] - c
    cosang = dvec[:, 2] / np.maximum(np.linalg.norm(dvec, axis=1), 1e-9)
    m = np.zeros(int(sel.sum()), int)
    m[cosang > 0.905] = 1                         # iris
    m[cosang > 0.986] = 2                         # pupil
    emat[sel] = m
write_obj(os.path.join(OUT, 'head_eyes.obj'), to_blender(ED), etri, emat, ['sclera', 'iris', 'pupil'])
