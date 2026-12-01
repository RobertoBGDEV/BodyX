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
import sys, os, json
import numpy as np
import bpy
import bmesh
from mathutils import Vector, noise as mnoise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bxm_py
import neck_fit

ARGS = sys.argv[sys.argv.index('--') + 1:]
MH, BXM, OUT = ARGS[0], ARGS[1], ARGS[2]
os.makedirs(OUT, exist_ok=True)

MACRO = {
    'macrodetails/universal-male-young-maxmuscle-averageweight': 1.0,
    'macrodetails/caucasian-male-young': 1.0,
}
FACE = {
    # Proportions measured on the reference front view (in eye-spacing units): a longer midface
    # and lower face, brows low over deep-set eyes, eyes slightly closer together, wide
    # cheekbones, broad angular jaw, strong chin.
    'head/head-square': 0.75, 'head/head-fat-decr': 0.35, 'head/head-age-decr': 0.25,
    'chin/chin-bones-incr': 1.0, 'chin/chin-width-incr': 0.75, 'chin/chin-prominent-incr': 0.55,
    'chin/chin-height-incr': 0.3, 'chin/chin-cleft-incr': 0.2,
    'cheek/l-cheek-bones-incr': 1.0, 'cheek/r-cheek-bones-incr': 1.0,
    'cheek/l-cheek-volume-decr': 0.35, 'cheek/r-cheek-volume-decr': 0.35,
    'cheek/l-cheek-inner-decr': 0.2, 'cheek/r-cheek-inner-decr': 0.2,
    'nose/nose-hump-decr': 0.45, 'nose/nose-scale-vert-incr': 0.45, 'nose/nose-trans-down': 0.35,
    'nose/nose-point-width-decr': 0.1, 'nose/nose-greek-incr': 0.2,
    'eyebrows/eyebrows-trans-down': 0.9, 'eyebrows/eyebrows-angle-down': 0.25, 'eyebrows/eyebrows-trans-forward': 0.7,
    'forehead/forehead-nubian-incr': 0.15,
    'eyes/l-eye-bag-decr': 0.5, 'eyes/r-eye-bag-decr': 0.5,
    'eyes/l-eye-corner1-up': 0.15, 'eyes/r-eye-corner1-up': 0.15,
    'eyes/l-eye-eyefold-down': 0.2, 'eyes/r-eye-eyefold-down': 0.2,      # open eyes (the reference's are not hooded)
    'eyes/l-eye-height2-incr': 0.35, 'eyes/r-eye-height2-incr': 0.35, 'eyes/l-eye-height1-incr': 0.15, 'eyes/r-eye-height1-incr': 0.15,
    'eyes/l-eye-height3-incr': 0.15, 'eyes/r-eye-height3-incr': 0.15,
    'eyes/l-eye-push1-in': 0.5, 'eyes/r-eye-push1-in': 0.5, 'eyes/l-eye-trans-in': 0.35, 'eyes/r-eye-trans-in': 0.35,
    'mouth/mouth-cupidsbow-incr': 0.4, 'mouth/mouth-lowerlip-volume-incr': 0.6, 'mouth/mouth-upperlip-volume-incr': 0.35,
    'mouth/mouth-scale-horiz-incr': 0.3, 'mouth/mouth-trans-down': 0.25,
    'neck/neck-scale-horiz-incr': 1.0, 'neck/neck-scale-depth-incr': 0.7,
}
FACE_STRETCH = 1.08    # extra vertical length below the eyes (reference face is longer for its eye spacing)

# ------------------------------------------------------------------ MakeHuman mesh + targets
V, F, G, VT, FT = [], [], [], [], []
group = None
for line in open(os.path.join(MH, '3dobjs', 'base.obj')):
    if line.startswith('v '):
        V.append([float(x) for x in line.split()[1:4]])
    elif line.startswith('vt '):
        VT.append([float(x) for x in line.split()[1:3]])
    elif line.startswith('g '):
        group = line.split()[1]
    elif line.startswith('f '):
        toks = line.split()[1:]
        F.append([int(t.split('/')[0]) - 1 for t in toks])
        FT.append([int(t.split('/')[1]) - 1 if t.count('/') and t.split('/')[1] else 0 for t in toks])
        G.append(group)
V = np.array(V)
VT = np.array(VT) if VT else np.zeros((1, 2))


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
V_mh = V.copy()


def verts_of(groups):
    return np.unique(np.concatenate([np.array(f) for f, g in zip(F, G) if g in groups]))


body_faces = [f for f, g in zip(F, G) if g == 'body']
body_ft = [ft for ft, g in zip(FT, G) if g == 'body']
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
ramp = np.clip((-yr - 0.006) / 0.024, 0, 1)        # eyes keep their shape; the stretch starts below them
fy = np.where(yr < 0, S[0] * (1 + (FACE_STRETCH - 1) * ramp * ramp * (3 - 2 * ramp)),
              S[0] + (S[1] - S[0]) * np.clip(yr / top_h, 0, 1))
P = np.stack([R[:, 0] * S[0], yr * fy, R[:, 2] * S[2]], 1) + a_eye


def smoothstep(a, b, x):
    y = np.clip((x - a) / (b - a), 0, 1)
    return y * y * (3 - 2 * y)


# ------------------------------------------------------------------ head, cut along the jaw line
# The head ends ~1.5 cm under the mandible's lower border (chin -> jaw angle -> skull base, the same
# line neck_fit.py pivots on). Below it the MakeHuman body (make_body.py: the same base mesh, posed
# onto the anatomy and fitted to it) carries the neck, the shoulders and the rest, and is welded to
# this head's lower rim, so skin runs continuously from the face down the neck.
J = neck_fit.JAW


def jaw_cut(P_):
    y_bl = -P_[:, 2]                                   # Blender y (front is -y)
    return (J['z'] - 0.005 + (np.minimum(y_bl, J['y_angle']) - J['y']) * J['slope']
            + np.maximum(y_bl - J['y_angle'], 0) * J['slope_back'])


keep_i = [i for i, f in enumerate(body_faces) if np.all(P[f, 1] >= jaw_cut(P[f]))]
keep = [body_faces[i] for i in keep_i]
keep_uv = [[VT[t] for t in body_ft[i]] for i in keep_i]
used = np.unique(np.concatenate([np.array(f) for f in keep]))
remap = -np.ones(len(V), int)
remap[used] = np.arange(len(used))
Ph = P[used].copy()
faces = [[remap[i] for i in f] for f in keep]
CUT = float(P[used, 1].min())
json.dump({'about': 'indices into the base mesh\'s body-group faces (file order) kept in the head; '
                    'make_body.py builds the body from the others', 'head_faces': [int(i) for i in keep_i]},
          open(os.path.join(OUT, 'head_faces.json'), 'w'))
print('head + neck', len(Ph), 'verts', len(faces), 'faces')


# ------------------------------------------------------------------ Blender helpers
def to_blender(p):
    return np.stack([p[:, 0], -p[:, 2], p[:, 1]], 1)


def from_blender(b):
    return np.stack([b[:, 0], b[:, 2], -b[:, 1]], 1)


def to_blender_pos(p):
    # exported positions take the athlete's neck proportions (neck_fit.py; make_skin.py warps the
    # anatomy the same way); directions use to_blender alone
    return neck_fit.lift(to_blender(p))


def make(name, verts, faces, uvs=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(to_blender(verts).tolist(), [], faces)
    me.update()
    if uvs is not None:
        layer = me.uv_layers.new(name='UVMap')
        flat = [c for f in uvs for c in f]
        layer.data.foreach_set('uv', np.array(flat, np.float32).ravel())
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
    global LAST_POLY_UV
    LAST_POLY_UV = None
    if me.uv_layers:
        luv = np.empty(len(me.loops) * 2)
        me.uv_layers[0].data.foreach_get('uv', luv)
        luv = luv.reshape(-1, 2)
        LAST_POLY_UV = [luv[list(p.loop_indices)] for p in me.polygons]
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
# hairline height (above the eye centre) around the head
HL_AZ = [0.00, 0.40, 0.80, 1.05, 1.22, 1.36, 1.46, 1.62, 2.05, 2.35, 2.75, np.pi]
HL_Y = [0.064, 0.066, 0.052, 0.032, 0.006, -0.008, 0.012, 0.030, 0.026, -0.036, -0.058, -0.064]
HAIR_T = -0.0004   # hair colour starts this far below the hairline; the hair volume starts at it

# head centre (eye-relative), for azimuth/elevation around the skull
relb = Ph - a_eye
cranb = relb[relb[:, 1] > 0.03]
C = np.array([0.0, 0.025, (cranb[:, 2].max() + cranb[:, 2].min()) / 2])
hb = relb - C
dhb = relb[:, 1] - np.interp(np.abs(np.arctan2(hb[:, 0], hb[:, 2])), HL_AZ, HL_Y)

base = make('head_base', Ph, faces, uvs=keep_uv)
# The MakeHuman cranium is much coarser than the face: split the scalp once more before the
# Catmull-Clark pass so the hair gets the same density as the face.
bm = bmesh.new()
bm.from_mesh(base.data)
bm.verts.ensure_lookup_table()
scalp = dhb > -0.025
cut = [ed for ed in bm.edges if scalp[ed.verts[0].index] and scalp[ed.verts[1].index]]
bmesh.ops.subdivide_edges(bm, edges=cut, cuts=1, use_grid_fill=True)
bm.to_mesh(base.data)
bm.free()
D, polys, N = subdivided(base, 2)
POLY_UV = LAST_POLY_UV
e, deg = neighbours(len(D), polys)
print('dense head', len(D), 'verts', len(polys), 'quads')

eyeL = P[eyeL_v].mean(0) - a_eye
eyeR = P[eyeR_v].mean(0) - a_eye
mouth = P[mouth_v].mean(0) - a_eye
rel = D - a_eye

# ears: the vertices that stand out sideways at ear height, plus a margin
EARS = []
for s in (1, -1):
    band = (rel[:, 1] > -0.05) & (rel[:, 1] < 0.025) & (s * rel[:, 0] > 0)
    idx = np.nonzero(band)[0]
    outer = idx[np.argsort(-s * rel[idx, 0])[:120]]
    E = rel[outer].mean(0)
    E[0] -= s * 0.010
    EARS.append((s, E))
    print('ear', 'L' if s > 0 else 'R', E.round(3), 'az %.2f' % np.arctan2(E[0] - C[0], E[2] - C[2]))



def fields(D):
    """Region fields on the dense mesh: head-centred angles, hair (signed height over the
    hairline, negative on the ears), brow and lip masks."""
    rel = D - a_eye
    h = rel - C
    az = np.arctan2(h[:, 0], h[:, 2])                        # 0 = front, +-pi = back
    el = np.arctan2(h[:, 1], np.hypot(h[:, 0], h[:, 2]))     # up from the ear plane
    ear = np.zeros(len(D), bool)
    for s, E in EARS:
        q = (rel - E) / np.array([0.030, 0.036, 0.024])
        ear |= (np.einsum('ij,ij->i', q, q) < 1) & (s * rel[:, 0] > 0)
    dh = rel[:, 1] - np.interp(np.abs(az), HL_AZ, HL_Y)
    # a natural, irregular hairline: low-frequency wobble of a few millimetres
    dh = dh + 0.004 * np.sin(9 * az + 1.3) + 0.003 * np.sin(23 * az + 0.4)
    dh = np.where(ear, -0.01, dh)
    # brows: thick, slightly arched, low over the eyes
    brows = np.zeros(len(D))
    for eye in (eyeL, eyeR):
        s = np.sign(eye[0]) if eye[0] != 0 else 1.0
        u = (s * rel[:, 0] - 0.0095) / 0.047
        uc = np.clip(u, 0, 1)
        yb = eye[1] + 0.0105 + 0.0036 * np.sin(np.pi * uc * 0.85) - 0.0040 * uc
        th = 0.0100 * (1 - uc) ** 0.6 + 0.0035 * uc
        edge = 0.0007 * np.sin(rel[:, 0] / 0.0011 + 2.0 * np.sin(rel[:, 0] / 0.0037)) * (0.5 + uc)   # hairs at the edge
        m = 1 - smoothstep(th * 0.5 - 0.0008, th * 0.5 + 0.0008, np.abs(rel[:, 1] - yb) + edge)
        m = m * smoothstep(-0.10, 0.0, u) * (1 - smoothstep(0.92, 1.05, u))
        m = m * (rel[:, 2] > eye[2] - 0.015)
        brows = np.maximum(brows, m)
    # lips: mouth-centred ellipse on the front of the face
    ly = np.where(rel[:, 1] > mouth[1], (rel[:, 1] - mouth[1]) / 0.0078, (mouth[1] - rel[:, 1]) / 0.0095)
    lx = (rel[:, 0] - mouth[0]) / 0.0255
    lips = (1 - smoothstep(0.75, 1.05, np.sqrt(lx ** 2 + ly ** 2))) * (rel[:, 2] > mouth[2] - 0.004)
    return dict(rel=rel, h=h, az=az, el=el, dh=dh, hair=dh - HAIR_T, brows=brows - 0.5, lips=lips - 0.5)


# Snap the vertices nearest each material border onto the border itself (the zero line of the
# region's field), so the colour edges follow smooth curves instead of the quad grid's stairs.
ue = e[e[:, 0] < e[:, 1]]
snapped = {}
for name in ('hair', 'brows', 'lips'):
    f = fields(D)[name]
    a, b = ue[:, 0], ue[:, 1]
    cross = (f[a] > 0) != (f[b] > 0)
    a, b = a[cross], b[cross]
    s = f[a] / (f[a] - f[b])
    pt = D[a] + s[:, None] * (D[b] - D[a])
    who = np.where(s < 0.5, a, b)
    acc = np.zeros_like(D)
    cnt = np.zeros(len(D))
    np.add.at(acc, who, pt)
    np.add.at(cnt, who, 1)
    moved = cnt > 0
    D[moved] = acc[moved] / cnt[moved][:, None]
    snapped[name] = moved
    print('snapped', name, int(moved.sum()), 'border vertices')

F_ = fields(D)
rel, h, az, el = F_['rel'], F_['h'], F_['az'], F_['el']
aaz = np.abs(az)
front_w = (np.cos(az) + 1) / 2
dh = F_['dh']
hair = smoothstep(0.0, 0.006, dh)                                  # hair volume weight


def label(name):
    """Per-vertex material label: 1 inside, 0 outside, 0.5 on the snapped border."""
    return np.where(snapped[name], 0.5, (F_[name] > 0).astype(float))


# ------------------------------------------------------------------ hair sculpt
def noise_at(pts, scale, offset):
    sc, of = np.asarray(scale, float), np.asarray(offset, float)
    return np.array([mnoise.noise(Vector((p + of) * sc), noise_basis='PERLIN_NEW') for p in pts])


H = np.nonzero(hair > 0.001)[0]
hp = h[H]
fw = front_w[H]
sel = np.sin(el[H])
crown = smoothstep(0.10, 0.80, sel)

# smoothed normals: displacement direction and local frames for the curls
Ns = laplace(N, e, deg, 20)
Ns /= np.linalg.norm(Ns, axis=1, keepdims=True)

# base volume: full and rounded on top, shorter on the sides and the back
thick = (0.0050 + 0.0070 * smoothstep(-0.4, 0.4, -np.cos(az[H]))
         + 0.0170 * smoothstep(0.15, 0.95, sel) * (0.6 + 0.4 * fw)
         + 0.0070 * smoothstep(0.05, 0.45, sel) * (1 - smoothstep(0.70, 0.95, sel)))   # round, wide silhouette
fade = 0.12 + 0.88 * smoothstep(0.0, 0.022, dh[H])
fade = np.maximum(fade, smoothstep(0.85, 0.97, fw) * smoothstep(0.0, 0.005, dh[H]))
thick *= fade
thick += 0.0035 * noise_at(hp, [1 / 0.05] * 3, (3.1, 7.7, 1.3)) * crown

# curls (reference: dark, voluminous, curly): clumps scattered over the scalp with jittered-grid
# sampling, bigger and taller on top, small and tight on the sides and nape. Each clump is a
# rounded mound with a spiral of strand grooves around its centre; taking the highest mound per
# vertex leaves crevices where clumps meet.
rng = np.random.default_rng(7)
big = crown > 0.45
seeds = []
for zone, vox in ((big, 0.0170), (~big, 0.0115)):
    idx = np.nonzero(zone)[0]
    key = np.floor((hp[idx] + rng.uniform(0, vox, 3)) / vox).astype(np.int64)
    perm = rng.permutation(len(idx))
    _, first = np.unique(key[perm], axis=0, return_index=True)
    seeds.append(idx[perm[first]])
seeds = np.concatenate(seeds)
S_p = hp[seeds]
S_n = Ns[H][seeds]
S_R = np.where(crown[seeds] > 0.45, 0.0135, 0.0090)
S_A = 0.35 * (0.0045 + 0.0050 * crown[seeds]) * rng.uniform(0.8, 1.2, len(seeds))   # under the locks: subtle
S_ph = rng.uniform(0, 2 * np.pi, len(seeds))
S_hand = rng.choice([-1.0, 1.0], len(seeds))
up = np.array([0.0, 1.0, 0.0])
S_t1 = np.cross(S_n, up)
S_t1[np.linalg.norm(S_t1, axis=1) < 1e-6] = [1.0, 0.0, 0.0]
S_t1 /= np.linalg.norm(S_t1, axis=1, keepdims=True)
S_t2 = np.cross(S_n, S_t1)
curl = np.zeros(len(H))
for c0 in range(0, len(H), 4000):
    q = hp[c0:c0 + 4000]
    dd = np.linalg.norm(q[:, None, :] - S_p[None, :, :], axis=2)          # (chunk, seeds)
    rho = dd / S_R[None, :]
    mound = S_A[None, :] * np.sqrt(np.clip(1 - rho ** 2, 0, 1))
    j = mound.argmax(1)
    rows = np.arange(len(q))
    v = q - S_p[j]
    th = np.arctan2((v * S_t2[j]).sum(1), (v * S_t1[j]).sum(1)) * S_hand[j]
    r = np.clip(rho[rows, j], 0, 1)
    spiral = np.cos(th + 2 * np.pi * 1.2 * r + S_ph[j]) * 4 * r * (1 - r)    # strand grooves
    curl[c0:c0 + 4000] = mound[rows, j] + 0.30 * S_A[j] * spiral
print('curls', len(seeds))
disp = np.zeros(len(D))
# the hair's volume comes from the curls themselves (build_curls); the scalp under them is only a
# thin dark layer (a thick displaced mass reads as a helmet)
HAIR_MASS = float(ARGS[ARGS.index('--hair-mass') + 1]) if '--hair-mass' in ARGS else 0.3
disp[H] = hair[H] * (thick + curl - 0.0035 * crown) * HAIR_MASS

X = D + Ns * disp[:, None]
X = laplace(X, e, deg, 1, lam=0.3, w=hair)                  # soften the sharpest crevices
# brows sit just proud of the skin, with fine hair strands running outwards along the brow
bl = label('brows') > 0.25

# neck: sternocleidomastoid ridges (behind the ear down to the sternum) and the larynx
zc = -0.035 - a_eye[2]                       # neck axis (the tuck axis) in eye-relative coordinates
ny = rel[:, 1]
cut_rel = CUT - a_eye[1]
nth = np.arctan2(rel[:, 0], rel[:, 2] - zc)  # 0 = front of the neck
u_ = np.clip((ny - (cut_rel + 0.012)) / (-0.065 - (cut_rel + 0.012)), 0, 1)   # 0 at the sternum, 1 under the ear
win = smoothstep(cut_rel + 0.004, cut_rel + 0.020, ny) * (1 - smoothstep(-0.075, -0.055, ny))
skin_only = label('hair') < 0.25
neck_bump = np.zeros(len(D))
for sgn in (1, -1):
    thp = sgn * (0.24 + (1.80 - 0.24) * u_)
    neck_bump += 0.0030 * np.exp(-((nth - thp) / (0.22 + 0.10 * u_)) ** 2) * win
neck_bump += 0.0024 * np.exp(-(nth / 0.20) ** 2 - ((ny - (cut_rel + 0.075)) / 0.013) ** 2)
X = X + Ns * (neck_bump * skin_only)[:, None]

# facial creases every real face has (the base mesh is too smooth): upper-eyelid crease, tear
# trough, nasolabial folds, philtrum ridges, mentolabial crease. Each is a soft groove (or ridge)
# along a short curve, measured in the front view (x, y) of the eye-relative coordinates.
def along(segs, width, depth, front_z=None):
    out = np.zeros(len(D))
    xy = rel[:, :2]
    for (x0, y0), (x1, y1) in segs:
        a_ = np.array([x0, y0]); b_ = np.array([x1, y1])
        ab = b_ - a_
        t_ = np.clip(((xy - a_) @ ab) / max(ab @ ab, 1e-12), 0, 1)
        d_ = np.linalg.norm(xy - (a_ + t_[:, None] * ab), axis=1)
        out = np.minimum(out, depth * np.exp(-(d_ / width) ** 2)) if depth < 0 else np.maximum(out, depth * np.exp(-(d_ / width) ** 2))
    if front_z is not None:
        out *= rel[:, 2] > front_z
    return out


crease = np.zeros(len(D))
ez = min(eyeL[2], eyeR[2])
for sgn, eye in ((1, eyeL), (-1, eyeR)):
    ex = eye[0]
    crease += along([((ex - sgn * 0.013, eye[1] + 0.0065), (ex, eye[1] + 0.0095)), ((ex, eye[1] + 0.0095), (ex + sgn * 0.014, eye[1] + 0.0055))],
                    0.0012, -0.0007, ez - 0.004)                                   # upper-eyelid crease
    crease += along([((ex - sgn * 0.010, eye[1] - 0.010), (ex + sgn * 0.006, eye[1] - 0.014))], 0.0025, -0.0004, ez - 0.004)   # tear trough
    crease += along([((sgn * 0.017, -0.038), (sgn * 0.027, -0.058)), ((sgn * 0.027, -0.058), (sgn * 0.031, -0.074))],
                    0.0022, -0.0007, ez - 0.010)                                   # nasolabial fold
    crease += along([((sgn * 0.022, -0.040), (sgn * 0.032, -0.062))], 0.0045, 0.0004, ez - 0.010)    # cheek fullness beside it
    crease += along([((sgn * 0.0045, -0.050), (sgn * 0.0055, mouth[1] + 0.006))], 0.0011, 0.00035, mouth[2] - 0.004)  # philtrum ridge
crease += along([((-0.010, mouth[1] - 0.014), (0.010, mouth[1] - 0.014))], 0.0022, -0.0008, mouth[2] - 0.012)        # mentolabial crease
X = X + Ns * (crease * (label('hair') < 0.25))[:, None]

# eyelashes: a dark ridge along the upper lid margin, where the lid skin meets the eyeball
lash = np.zeros(len(D), bool)
for ev in (eyeL_v, eyeR_v):
    pts = P[ev] - a_eye
    c = pts.mean(0)
    rad = np.linalg.norm(pts - c, axis=1).mean()
    dd = np.linalg.norm(rel - c, axis=1) - rad
    lash |= (dd < 0.0018) & (dd > -0.002) & (rel[:, 1] > c[1] + 0.0012) & (rel[:, 2] > c[2] + 0.002)
X = X + Ns * (0.0004 * lash)[:, None]
print('lash line', int(lash.sum()), 'vertices')
X_pre = X.copy()                  # region masks are measured on the unwarped head (see below)

# ------------------------------------------------------------------ fit to the face reference photos
# Optional: --ref face_reference.json (landmarks measured on the reference turnaround). Our own
# landmarks are found on the mesh; targets come from the front view (x, y) and the profile (depth),
# scaled by the eye spacing. A Gaussian RBF field moves the face to the targets while the eyes,
# ears, cranium and neck base stay pinned.
REF = ARGS[ARGS.index('--ref') + 1] if '--ref' in ARGS else None
EYE_SHIFT = {1: np.zeros(3), -1: np.zeros(3)}
EYE_DEPTH = float(ARGS[ARGS.index('--eye-depth') + 1]) if '--eye-depth' in ARGS else 0.5   # share of the profile's eye depth
# No real face is symmetric. A perfectly mirrored one reads as a model, so the fitted (symmetrised)
# landmarks get small, typical left/right differences (metres, MakeHuman axes: x left, y up, z forward),
# scaled by --asym (0 = mirror-symmetric)
ASYM = float(ARGS[ARGS.index('--asym') + 1]) if '--asym' in ARGS else 1.0
# Lower-face width: the fitted jaw angles move toward the midline by this factor (1 = as fitted). The
# fit leaves the jaw ~3% wider than the reference's (jaw width / eye spacing 2.12 vs 2.06), and the base
# mesh's full masseters make it read wider still: 0.95 brings it in by ~3.5 mm a side.
JAW_SCALE = float(ARGS[ARGS.index('--jaw-scale') + 1]) if '--jaw-scale' in ARGS else 0.95
ASYM_OFFSETS = {
    'eye_r': (0.0, 0.0009, 0.0), 'brow_out_l': (0.0, 0.0012, 0.0), 'brow_in_l': (0.0, 0.0006, 0.0),
    'mouth_l': (0.0, 0.0007, 0.0004), 'mouth_r': (0.0004, -0.0002, 0.0),
    'nose_tip': (0.0008, 0.0, 0.0), 'subnasale': (0.0005, 0.0, 0.0), 'alar_l': (0.0006, 0.0003, 0.0),
    'pogonion': (-0.0009, 0.0, 0.0), 'chin': (-0.0007, 0.0, 0.0),
    'jaw_l': (0.0012, 0.0, 0.0), 'zyg_r': (-0.0008, 0.0, 0.0),
}
if REF:
    ref = json.load(open(REF))['landmarks']
    relX = X - a_eye
    Fp = fields(X)
    lipsv = np.nonzero(Fp['lips'] > 0)[0]
    mid = (np.abs(relX[:, 0]) < 0.0045) & (relX[:, 2] > 0.0)
    r_eye = float(np.linalg.norm(P[eyeL_v] - P[eyeL_v].mean(0), axis=1).mean())

    def pick(mask, key):
        idx = np.nonzero(mask)[0]
        return idx[np.argmax(key(relX[idx]))]

    src = {}
    src['eye_l'], src['eye_r'] = eyeL.copy(), eyeR.copy()
    src['nose_tip'] = relX[pick(mid & (relX[:, 1] < -0.01) & (relX[:, 1] > -0.07), lambda q: q[:, 2])]
    ty = src['nose_tip'][1]
    src['subnasale'] = relX[pick(mid & (relX[:, 1] < ty - 0.006) & (relX[:, 1] > ty - 0.016), lambda q: -q[:, 2])]
    for sgn, sd in ((1, 'l'), (-1, 'r')):
        band = (relX[:, 1] > ty - 0.008) & (relX[:, 1] < ty + 0.002) & (relX[:, 2] > src['subnasale'][2] - 0.006) & (np.abs(relX[:, 0]) < 0.024) & (sgn * relX[:, 0] > 0)
        src['alar_' + sd] = relX[pick(band, lambda q: sgn * q[:, 0])]
        src['mouth_' + sd] = relX[lipsv[np.argmax(sgn * relX[lipsv, 0])]]
        eye = eyeL if sgn > 0 else eyeR
        for nm, x_, y_ in (('brow_in_', 0.0095, 0.0105), ('brow_out_', 0.0565, 0.006)):
            near = (np.abs(relX[:, 0] - sgn * x_) < 0.003) & (np.abs(relX[:, 1] - (eye[1] + y_)) < 0.003)
            src[nm + sd] = relX[pick(near, lambda q: q[:, 2])]
    lm = lipsv[np.abs(relX[lipsv, 0]) < 0.004]
    src['lip_top'] = relX[lm[np.argmax(relX[lm, 1])]]
    src['lip_bot'] = relX[lm[np.argmin(relX[lm, 1])]]
    src['pogonion'] = relX[pick(mid & (relX[:, 1] < src['lip_bot'][1] - 0.015) & (relX[:, 1] > src['lip_bot'][1] - 0.05), lambda q: q[:, 2])]
    src['chin'] = relX[pick(mid & (relX[:, 2] > src['pogonion'][2] - 0.02) & (relX[:, 1] < src['pogonion'][1]), lambda q: -q[:, 1])]
    src['glabella'] = relX[pick(mid & (relX[:, 1] > 0.004) & (relX[:, 1] < 0.02), lambda q: q[:, 2])]
    src['nasion'] = relX[pick(mid & (relX[:, 1] > -0.01) & (relX[:, 1] < 0.012) & (relX[:, 2] > eyeL[2]), lambda q: -q[:, 2])]
    ez_ear = np.mean([E[2] for _, E in EARS])
    for sgn, sd in ((1, 'l'), (-1, 'r')):
        yj = src['chin'][1] + 0.03
        jaw = (np.abs(relX[:, 1] - yj) < 0.006) & (relX[:, 2] > ez_ear - 0.005) & (relX[:, 2] < ez_ear + 0.035) & (sgn * relX[:, 0] > 0)
        src['jaw_' + sd] = relX[pick(jaw, lambda q: sgn * q[:, 0])]
        zy = (relX[:, 1] > -0.016) & (relX[:, 1] < -0.006) & (relX[:, 2] > ez_ear + 0.012) & (relX[:, 2] < ez_ear + 0.05) & (sgn * relX[:, 0] > 0)
        src['zyg_' + sd] = relX[pick(zy, lambda q: sgn * q[:, 0])]

    fr, pr = ref['front'], ref['profile']
    # similarity fits (Procrustes, no rotation): the photo's landmarks mapped onto ours as a whole,
    # so only the shape differences remain as targets
    kf = [k for k in src if k in fr]
    A = np.array([[fr[k][0], -fr[k][1], 1, 0] for k in kf] + [[-fr[k][1], -fr[k][0], 0, 1] for k in kf])
    A = np.array([[fr[k][0], 1, 0] for k in kf] + [[-fr[k][1], 0, 1] for k in kf])
    bvec = np.array([src[k][0] for k in kf] + [src[k][1] for k in kf])
    s_f, tx, ty_ = np.linalg.lstsq(A, bvec, rcond=None)[0]
    mids = [k for k in ('nose_tip', 'subnasale', 'lip_top', 'lip_bot', 'pogonion', 'chin', 'glabella', 'nasion') if k in pr]
    A = np.array([[-pr[k][0], 1, 0] for k in mids] + [[-pr[k][1], 0, 1] for k in mids])
    bvec = np.array([src[k][2] for k in mids] + [src[k][1] for k in mids])
    s_p, tz, ty2 = np.linalg.lstsq(A, bvec, rcond=None)[0]
    print('photo fit: front %.3f mm/px, profile %.3f mm/px' % (1000 * s_f, 1000 * s_p))
    tgt = {k: v.copy() for k, v in src.items()}
    for k in tgt:
        if k in fr:
            tgt[k][0] = s_f * fr[k][0] + tx
            tgt[k][1] = -s_f * fr[k][1] + ty_
        if k in mids:
            tgt[k][2] = -s_p * pr[k][0] + tz
    # front-only landmarks have no depth of their own: let them follow their profile neighbours so the
    # forehead, nostrils and mouth move as units (no ridge between a moved glabella and pinned brows)
    follow = {'brow_in': ('glabella', 1.0), 'brow_out': ('glabella', 0.6), 'alar': ('subnasale', 0.8), 'mouth': ('lip_top', 0.6)}
    for k in tgt:
        base_ = k[:-2] if k[-2:] in ('_l', '_r') else k
        if base_ in follow and follow[base_][0] in mids:
            nb, f_ = follow[base_]
            tgt[k][2] = src[k][2] + f_ * (tgt[nb][2] - src[nb][2])
    for k in list(tgt):                                  # keep the face symmetric
        if k.endswith('_l') and k[:-2] + '_r' in tgt:
            a_, b_ = tgt[k], tgt[k[:-2] + '_r']
            ax, ay, az = (abs(a_[0]) + abs(b_[0])) / 2, (a_[1] + b_[1]) / 2, (a_[2] + b_[2]) / 2
            tgt[k] = np.array([ax, ay, az]); tgt[k[:-2] + '_r'] = np.array([-ax, ay, az])
        elif not k.endswith('_r'):
            tgt[k][0] = 0.0 if abs(src[k][0]) < 0.006 else tgt[k][0]
    STRENGTH = 0.85
    for k in tgt:
        tgt[k] = src[k] + STRENGTH * (tgt[k] - src[k])
    for k, off in ASYM_OFFSETS.items():
        if k in tgt:
            tgt[k] = tgt[k] + ASYM * np.array(off)
    for k in ('jaw_l', 'jaw_r'):
        if k in tgt:
            tgt[k][0] *= JAW_SCALE
    # eye depth from the profile: the reference's eyes sit deep under the brow. The photo marks the
    # visible iris; the cornea is ~4 px ahead of it and the eyeball centre one eye radius behind that.
    EYE_DZ = 0.0
    if 'eye_l' in pr:
        ez = -s_p * (pr['eye_l'][0] - 4.0) + tz - r_eye
        EYE_DZ = EYE_DEPTH * (ez - 0.5 * (src['eye_l'][2] + src['eye_r'][2]))
        print('eye depth: %.1f mm (photo says %.1f mm)' % (1000 * EYE_DZ, 1000 * EYE_DZ / max(EYE_DEPTH, 1e-9)))
    ctrl = [src[k] for k in src] + [src['eye_l'] + [0, 0, r_eye], src['eye_r'] + [0, 0, r_eye]]
    disp = [tgt[k] - src[k] for k in src] + [tgt['eye_l'] - src['eye_l'], tgt['eye_r'] - src['eye_r']]
    # pins: ears, cranium, back of the head, neck base
    pins = [E for _, E in EARS]
    rng_p = np.random.default_rng(3)
    cr = np.nonzero((relX[:, 1] > 0.05) | (relX[:, 2] < ez_ear - 0.02) | (relX[:, 1] < CUT - a_eye[1] + 0.035))[0]
    pins += [relX[i] for i in rng_p.choice(cr, 160, replace=False)]
    C_ = np.array(ctrl + pins)
    Dsp = np.array(disp + [np.zeros(3)] * len(pins))
    sig = 0.028
    Kmat = np.exp(-np.sum((C_[:, None] - C_[None]) ** 2, -1) / sig ** 2) + 1e-6 * np.eye(len(C_))
    Wt = np.linalg.solve(Kmat, Dsp)
    field = np.zeros_like(X)
    for c0 in range(0, len(X), 20000):
        q = relX[c0:c0 + 20000]
        field[c0:c0 + 20000] = np.exp(-np.sum((q[:, None] - C_[None]) ** 2, -1) / sig ** 2) @ Wt
    field *= (label('hair') < 0.6)[:, None]              # the scalp under the hair stays put
    X = X + field
    if EYE_DZ < 0:
        # recess the eyes: lids, canthi and the socket go back with the eyeball, the brow stays (its
        # hair is ~10 mm above the eye centre, so the upper lid folds in under it), the cheek below
        # follows part way (tear trough), the nose bridge stays
        sm = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1))
        relF = X - a_eye
        w_eye = np.zeros(len(X))
        for e_ in (tgt['eye_l'], tgt['eye_r']):
            d = relF - e_
            lat = np.sign(d[:, 0]) == np.sign(e_[0])
            dxn = d[:, 0] / np.where(lat, 0.030, 0.019)
            dyn = d[:, 1] / np.where(d[:, 1] > 0, 0.0105, 0.026)
            dzn = np.minimum(d[:, 2] + 0.006, 0) / 0.012
            w_eye = np.maximum(w_eye, 1 - sm((np.sqrt(dxn ** 2 + dyn ** 2 + dzn ** 2) - 0.45) / 0.55))
        w_eye *= label('hair') < 0.6
        X[:, 2] += EYE_DZ * w_eye
        for k in ('eye_l', 'eye_r'):
            tgt[k] = tgt[k] + np.array([0, 0, EYE_DZ])
    EYE_SHIFT = {1: tgt['eye_l'] - src['eye_l'], -1: tgt['eye_r'] - src['eye_r']}     # eyeballs follow the face
    L3 = {k: v + a_eye for k, v in tgt.items()}
    for sgn, E in EARS:
        L3['ear_l' if sgn > 0 else 'ear_r'] = E + np.array([sgn * 0.012, 0, 0]) + a_eye
    for k in ('eye_l', 'eye_r'):
        L3[k] = L3[k] + np.array([0, 0, r_eye])                     # the visible pupil sits on the cornea
    json.dump({k: to_blender_pos(np.array([v]))[0].round(5).tolist() for k, v in L3.items()},
              open(os.path.join(OUT, 'face_landmarks3d.json'), 'w'), indent=1)
    print('face fit: %d landmarks, mean move %.1f mm, max %.1f mm' % (len(ctrl), 1000 * np.mean(np.linalg.norm(disp, axis=1)), 1000 * np.max(np.linalg.norm(disp, axis=1))))
    for k in src:
        print('   %-10s src %s -> tgt %s  move %.1f mm' % (k, (1000 * src[k]).round(1), (1000 * tgt[k]).round(1), 1000 * np.linalg.norm(tgt[k] - src[k])))


# ------------------------------------------------------------------ curl locks
# Large, connected curls: each lock is a tapered tube that grows from the scalp, follows the hair
# flow (away from the crown, rising off the forehead at the front) while staying on the hair mass,
# and coils around its own path. The tube is fluted so the strands spiral with the curl. Locks go
# to head_hair.obj (studio renders); the interactive 3D model keeps the lighter hair mass only.
from mathutils.kdtree import KDTree


def vertex_normals(co, tri):
    fn = np.cross(co[tri[:, 1]] - co[tri[:, 0]], co[tri[:, 2]] - co[tri[:, 0]])
    vn = np.zeros_like(co)
    for k in range(3):
        np.add.at(vn, tri[:, k], fn)
    return vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)


PATHS = []


def build_locks(X, tri_all, hair_w, rel, seed=11, K=9, NS=34):
    PATHS.clear()
    rng = np.random.default_rng(seed)
    VN = vertex_normals(X, tri_all)
    Hv = np.nonzero(hair_w > 0.5)[0]
    # locks slide over the hair mass, and at the front also over the forehead below the hairline, so a
    # few curls can fall onto it (the reference's loose forelock)
    hz = rel - C
    fwd_all = (np.cos(np.arctan2(hz[:, 0], hz[:, 2])) + 1) / 2
    Hk = np.concatenate([Hv, np.nonzero((hair_w <= 0.5) & (dh > -0.040) & (fwd_all > 0.85))[0]])
    kd = KDTree(len(Hk))
    for j, i in enumerate(Hk):
        kd.insert(X[i], j)
    kd.balance()
    hrel = rel[Hv]
    crown = X[Hv[np.argmax(hrel[:, 1] - 0.6 * np.maximum(0, hrel[:, 2] - (C[2] - 0.03)))]]
    hc = hrel - C
    sel_ = np.sin(np.arctan2(hc[:, 1], np.hypot(hc[:, 0], hc[:, 2])))
    fw_ = (np.cos(np.arctan2(hc[:, 0], hc[:, 2])) + 1) / 2
    topw = np.clip((sel_ - 0.15) / 0.6, 0, 1)
    # roots on a jittered grid: big curls on top, smaller ones on the sides and back
    roots = []
    for zone, vox in ((topw > 0.5, 0.0190), (topw <= 0.5, 0.0140)):
        idx = np.nonzero(zone & (dh[Hv] > 0.003))[0]
        key = np.floor((X[Hv[idx]] + rng.uniform(0, vox, 3)) / vox).astype(np.int64)
        perm = rng.permutation(len(idx))
        _, first = np.unique(key[perm], axis=0, return_index=True)
        roots.append(idx[perm[first]])
    roots = np.concatenate(roots)
    up = np.array([0.0, 1.0, 0.0])                       # X is Y-up here
    verts, faces = [], []
    for j in roots:
        i = Hv[j]
        tw, fwr = topw[j], fw_[j]
        back = max(0.0, -np.cos(np.arctan2(hc[j, 0], hc[j, 2])))  # 1 at the back of the head
        # short over and around the ears (the reference shows them), fuller on top
        ear_zone = float(np.exp(-((abs(np.arctan2(hc[j, 0], hc[j, 2])) - 1.75) / 0.45) ** 2)) * (1 - tw)
        L = (0.042 + 0.040 * tw - 0.012 * back * (1 - tw)) * rng.uniform(0.80, 1.20) * (1 - 0.45 * ear_zone)
        Rmax = (0.0080 + 0.0060 * tw) * rng.uniform(0.85, 1.15) * (1 - 0.30 * ear_zone)       # loose, large curls
        pitch = (0.046 + 0.022 * tw) * rng.uniform(0.85, 1.15)
        r0 = (0.0045 + 0.0025 * tw) * rng.uniform(0.85, 1.15)         # thick clumps of strands
        hand = rng.choice([-1.0, 1.0])
        phi0 = rng.uniform(0, 2 * np.pi)
        q = X[i].copy()
        n = VN[i]
        away = q - crown
        away -= n * (away @ n)
        rise = up - n * (up @ n)
        t = away / max(np.linalg.norm(away), 1e-9)
        falls = False
        if fwr > 0.75 and dh[i] < 0.03:
            if abs(X[i][0] - a_eye[0]) < 0.035 and rng.uniform() < 0.30:   # a loose curl falling onto the forehead
                t = -rise / max(np.linalg.norm(rise), 1e-9) * 0.8 + t * 0.2
                L *= 0.6
                falls = True
            else:                                          # front: rise off the forehead, then curl back
                t = t * 0.35 + rise / max(np.linalg.norm(rise), 1e-9) * 0.65
        t += rng.normal(0, 0.25, 3)
        t -= n * (t @ n)
        t /= max(np.linalg.norm(t), 1e-9)
        ds = L / NS
        path, frames = [], []
        for k in range(NS + 1):
            sfrac = k / NS
            h = 0.0015 + 0.0035 * np.sin(np.pi * min(sfrac * 1.4, 1.0))
            co_, jj, _ = kd.find(q)
            m = Hk[jj]
            n = VN[m]
            q = X[m] + n * h + (q - X[m]) - n * ((q - X[m]) @ n)  # slide on the mass at height h
            b = np.cross(t, n)
            b /= max(np.linalg.norm(b), 1e-9)
            R = Rmax * min(1.0, sfrac / 0.25) * (1 - 0.25 * sfrac)
            phi = phi0 + hand * 2 * np.pi * (sfrac * L) / pitch
            nc = 0.25 * (1 + np.cos(phi)) + 0.15 if falls else 0.5 * np.cos(phi)     # curls on the forehead stay off the skin
            c = q + R * (nc * n + np.sin(phi) * b)   # loose S-wave with some depth
            path.append(c)
            frames.append(n)
            # advance: keep heading, bend a little toward the flow away from the crown and gravity
            away = q - crown
            away -= n * (away @ n)
            grav = np.array([0.0, -1.0, 0.0]) - n * (-n[1])
            t = t + (0.0 if falls else 0.08) * away / max(np.linalg.norm(away), 1e-9) + (0.10 if falls else 0.04 * (1 - tw)) * grav
            t -= n * (t @ n)
            t /= max(np.linalg.norm(t), 1e-9)
            q = q + t * ds
        path = np.array(path)
        tang = np.gradient(path, axis=0)
        tang /= np.maximum(np.linalg.norm(tang, axis=1, keepdims=True), 1e-9)
        base = len(verts)
        for k in range(NS + 1):
            tk = tang[k]
            nk = frames[k] - tk * (frames[k] @ tk)
            nk /= max(np.linalg.norm(nk), 1e-9)
            bk = np.cross(tk, nk)
            sfrac = k / NS
            r = r0 * (1 - 0.75 * sfrac ** 1.6) * min(1.0, 0.45 + sfrac * 4)
            for a in range(K):
                th = 2 * np.pi * a / K
                flute = 1 + 0.24 * np.cos(3 * th + sfrac * L / 0.007)  # strands spiral along the lock
                verts.append(path[k] + r * flute * (np.cos(th) * nk + np.sin(th) * bk))
        for k in range(NS):
            for a in range(K):
                a2 = (a + 1) % K
                v00, v01 = base + k * K + a, base + k * K + a2
                v10, v11 = base + (k + 1) * K + a, base + (k + 1) * K + a2
                faces.append((v00, v10, v11))
                faces.append((v00, v11, v01))
        tip = len(verts)
        verts.append(path[-1] + tang[-1] * r0 * 0.3)
        for a in range(K):
            faces.append((base + NS * K + a, tip, base + NS * K + (a + 1) % K))
        PATHS.append((path, tang, np.array(frames), r0))
    print('curl locks', len(roots), 'locks,', len(verts), 'verts')
    return np.array(verts), np.array(faces)

def build_curls(X, tri_all, hair_w, rel, seed=11, K=7, NS=44, spacing=0.0115):
    """Ringlet curls like the reference's (loose, ~1.5 cm loops, dark brown-black): many separate
    curls rooted over the scalp on a jittered grid. Each grows out of the scalp, bends over under
    gravity and away from the crown, stays clear of the scalp and of the curls below it (a minimum
    height that grows along the curl gives the hair its volume), and spirals around that centreline.
    Lengths vary per curl and per zone: fullest on top and at the front, short at the temples, over
    the ears and on the nape, so the hairline, the temples and the ears show and the silhouette is
    irregular. A few curls fall onto the forehead. PATHS gets each curl's spiral (strands are grown
    around it in the studio renders; the phones' hair cards follow it); returns a tube mesh."""
    PATHS.clear()
    rng = np.random.default_rng(seed)
    VN = vertex_normals(X, tri_all)
    kd_all = KDTree(len(X))
    for i_, p_ in enumerate(X):
        kd_all.insert(p_, i_)
    kd_all.balance()
    Hv = np.nonzero(hair_w > 0.5)[0]
    hrel = rel[Hv]
    hc_ = hrel - C
    az_ = np.arctan2(hc_[:, 0], hc_[:, 2])
    el_s = np.sin(np.arctan2(hc_[:, 1], np.hypot(hc_[:, 0], hc_[:, 2])))
    topw_ = np.clip((el_s - 0.15) / 0.6, 0, 1)
    crown_p = X[Hv[np.argmax(hrel[:, 1] - 0.6 * np.maximum(0, hrel[:, 2] - (C[2] - 0.03)))]]
    idx = np.nonzero(dh[Hv] > 0.002)[0]
    key = np.floor((X[Hv[idx]] + rng.uniform(0, spacing, 3)) / spacing).astype(np.int64)
    perm = rng.permutation(len(idx))
    _, first = np.unique(key[perm], axis=0, return_index=True)
    roots = idx[perm[first]]
    up = np.array([0.0, 1.0, 0.0])
    grav = np.array([0.0, -1.0, 0.0])
    verts, faces_ = [], []
    for j in roots:
        i = Hv[j]
        a_, tw = az_[j], topw_[j]
        fwr = (np.cos(a_) + 1) / 2
        back = max(0.0, -np.cos(a_))
        ear = float(np.exp(-((abs(a_) - 1.75) / 0.45) ** 2)) * (1 - tw)
        temple = float(np.exp(-((abs(a_) - 1.15) / 0.30) ** 2)) * (1 - tw)
        L = (0.052 + 0.032 * tw + 0.010 * fwr * tw - 0.036 * ear - 0.020 * temple - 0.014 * back * (1 - tw))
        L = max(0.014, L * rng.uniform(0.70, 1.30))
        R = (0.0080 + 0.0030 * tw) * rng.uniform(0.80, 1.25) * (1 - 0.4 * ear)     # loose loops, ~2 cm
        pitch = rng.uniform(0.024, 0.034)
        r0 = rng.uniform(0.0032, 0.0046)                  # thick clumps of strands
        hand = rng.choice([-1.0, 1.0])
        phi0 = rng.uniform(0, 2 * np.pi)
        n = VN[i]
        away = X[i] - crown_p
        away -= n * (away @ n)
        flow = away / max(np.linalg.norm(away), 1e-9)
        up_t = up - n * (up @ n)
        up_t /= max(np.linalg.norm(up_t), 1e-9)
        falls = False
        if fwr > 0.8 and dh[i] < 0.025:
            if abs(X[i][0] - a_eye[0]) < 0.030 and rng.uniform() < 0.07:      # a loose curl onto the forehead
                d = 0.45 * n - 0.55 * up_t
                falls = True
                L *= 0.55                                  # onto the upper forehead, never over the brows
            else:                                          # swept up and back off the forehead
                fwd_t = np.array([0.0, 0.0, 1.0]) - n * n[2]
                d = 0.45 * n + 0.65 * up_t - 0.35 * fwd_t
                L *= 0.75
        else:
            d = 0.55 * n + 0.45 * flow
        d = d + rng.normal(0, 0.15, 3)
        d /= np.linalg.norm(d)
        ds = L / NS
        q = X[i] + n * 0.0008
        cen = []
        for k in range(NS + 1):
            sf = k / NS
            hmin = 0.0012 + (0.010 * (0.35 + 0.65 * tw) * min(1.0, sf * 2.5) if not falls else 0.0025 * min(1.0, sf * 3))
            _, jj, _ = kd_all.find(q)
            nrm = VN[jj]
            hgt = float((q - X[jj]) @ nrm)
            if hgt < hmin:
                q = q + nrm * (hmin - hgt)
            cen.append(q.copy())
            g_t = grav - nrm * (grav @ nrm) * 0.5
            d = d + (0.10 + 0.30 * sf) * (0.35 if fwr > 0.8 and not falls else 1.0) * g_t + 0.05 * flow + rng.normal(0, 0.05, 3)
            if fwr > 0.75 and q[1] < X[i][1] - (0.030 if falls else 0.018):
                d = d + 0.9 * up                           # the forehead stays clear: front curls turn back up
            d /= np.linalg.norm(d)
            q = q + d * ds
        cen = np.array(cen)
        T = np.gradient(cen, axis=0)
        T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-9)
        b1 = np.cross(T[0], n if abs(T[0] @ n) < 0.95 else np.array([1.0, 0, 0]))
        b1 /= np.linalg.norm(b1)
        helix, frames = [], []
        # no two loops alike: the radius and the pitch drift along the curl, the loops are a little
        # oval, and the phase wanders
        fq = rng.uniform(1.0, 3.0, 4)
        ph = rng.uniform(0, 2 * np.pi, 4)
        ex, ey = rng.uniform(0.80, 1.20, 2)
        phi = phi0
        for k in range(NS + 1):
            b1 = b1 - T[k] * (b1 @ T[k])                 # parallel transport
            b1 /= max(np.linalg.norm(b1), 1e-9)
            b2 = np.cross(T[k], b1)
            sf = k / NS
            wob_r = 1 + 0.16 * np.sin(fq[0] * np.pi * sf + ph[0]) + 0.08 * np.sin(fq[1] * 2.3 * np.pi * sf + ph[1])
            wob_p = 1 + 0.18 * np.sin(fq[2] * np.pi * sf + ph[2]) + 0.06 * np.sin(fq[3] * 3.1 * np.pi * sf + ph[3])
            Rk = R * np.clip(sf / 0.18, 0.25, 1.0) * (1 - 0.15 * sf) * wob_r
            if falls:
                Rk *= 0.8
            if k:
                phi += hand * 2 * np.pi * (L / NS) / (pitch * wob_p)
            radial = ex * np.cos(phi) * b1 + ey * np.sin(phi) * b2
            helix.append(cen[k] + Rk * radial)
            frames.append(radial)
        helix = np.array(helix)
        tang = np.gradient(helix, axis=0)
        tang /= np.maximum(np.linalg.norm(tang, axis=1, keepdims=True), 1e-9)
        frames = np.array(frames)
        PATHS.append((helix, tang, frames, r0))
        base = len(verts)
        for k in range(NS + 1):
            nk = frames[k] - tang[k] * (frames[k] @ tang[k])
            nk /= max(np.linalg.norm(nk), 1e-9)
            bk = np.cross(tang[k], nk)
            rr = r0 * 1.2 * (1 - 0.7 * (k / NS) ** 1.5)
            for a in range(K):
                th = 2 * np.pi * a / K
                verts.append(helix[k] + rr * (np.cos(th) * nk + np.sin(th) * bk))
        for k in range(NS):
            for a in range(K):
                a2 = (a + 1) % K
                v00, v01 = base + k * K + a, base + k * K + a2
                v10, v11 = base + (k + 1) * K + a, base + (k + 1) * K + a2
                faces_.append((v00, v10, v11))
                faces_.append((v00, v11, v01))
    print('curls', len(roots), 'ringlets,', len(verts), 'verts')
    return np.array(verts), np.array(faces_)

# ------------------------------------------------------------------ materials + export


def triangulate(polys):
    tri, src = [], []
    for i, p in enumerate(polys):
        for j in range(1, len(p) - 1):
            tri.append((p[0], p[j], p[j + 1]))
            src.append(i)
    return np.array(tri), np.array(src)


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


def triangulate_uv(polys, puv):
    tri, tuv = [], []
    for i, p in enumerate(polys):
        for j in range(1, len(p) - 1):
            tri.append((p[0], p[j], p[j + 1]))
            if puv is not None:
                tuv.append((puv[i][0], puv[i][j], puv[i][j + 1]))
    return np.array(tri), (np.array(tuv) if tuv else None)


def write_obj_uv(path, co, tri, tuv, mat_of_face, names):
    """OBJ with per-corner UVs (deduplicated) and usemtl groups."""
    with open(path, 'w') as f:
        f.write('# BodyX athlete, from the MakeHuman base mesh (CC0)\n')
        for v in co:
            f.write('v %.6f %.6f %.6f\n' % tuple(v))
        if tuv is not None:
            q = np.round(tuv.reshape(-1, 2) * 1e5).astype(np.int64)
            uq, inv = np.unique(q, axis=0, return_inverse=True)
            for u in uq / 1e5:
                f.write('vt %.5f %.5f\n' % tuple(u))
            tinv = inv.reshape(-1, 3)
        for k, n in enumerate(names):
            sel = np.nonzero(mat_of_face == k)[0]
            if not len(sel):
                continue
            f.write('usemtl %s\n' % n)
            for i in sel:
                a, b_, c = tri[i] + 1
                if tuv is not None:
                    ta, tb, tc = tinv[i] + 1
                    f.write('f %d/%d %d/%d %d/%d\n' % (a, ta, b_, tb, c, tc))
                else:
                    f.write('f %d %d %d\n' % (a, b_, c))
    print('wrote', path, len(co), 'verts', len(tri), 'tris', {n: int((mat_of_face == k).sum()) for k, n in enumerate(names)})


tri, tuv = triangulate_uv(polys, POLY_UV)
# the head uses one part of MakeHuman's full-body UV layout: stretch it over the whole texture
if tuv is not None:
    lo, hi = tuv.reshape(-1, 2).min(0), tuv.reshape(-1, 2).max(0)
    tuv = 0.01 + 0.98 * (tuv - lo) / np.maximum(hi - lo, 1e-9)
avg = {n: label(n)[tri].mean(1) for n in ('hair', 'brows', 'lips')}
mat = np.zeros(len(tri), int)                    # 0 skin
mat[avg['lips'] > 0.5] = 3
mat[avg['brows'] > 0.5] = 2
mat[lash[tri].mean(1) > 0.5] = 2                 # lash line shares the brow material
mat[avg['hair'] > 0.5] = 1
write_obj_uv(os.path.join(OUT, 'head_skin.obj'), to_blender_pos(X), tri, tuv, mat, ['skin', 'hair', 'brows', 'lips'])

# ------------------------------------------------------------------ face masks for the skin shader
# per vertex of head_skin.obj: where brows, lips, stubble, redness and under-eye shadow go
F_m = fields(X_pre)
relX = X_pre - a_eye
yv = relX[:, 1]
fwv = (np.cos(np.arctan2(relX[:, 0] - C[0], relX[:, 2] - C[2])) + 1) / 2
brows_m = np.clip(F_m['brows'] + 0.5, 0, 1)
lips_m = np.clip(F_m['lips'] + 0.5, 0, 1)
chin_y = yv[(np.abs(relX[:, 0]) < 0.01) & (fwv > 0.9)].min() if np.any((np.abs(relX[:, 0]) < 0.01) & (fwv > 0.9)) else -0.13
beard = (smoothstep(-0.028, -0.050, yv) * (1 - smoothstep(chin_y - 0.030, chin_y - 0.055, yv))
         * smoothstep(0.30, 0.55, fwv) * (1 - lips_m) * (label('hair') < 0.25))
moustache = smoothstep(-0.040, -0.048, yv) * (1 - smoothstep(-0.060, -0.066, yv)) * (np.abs(relX[:, 0]) < 0.028) * (relX[:, 2] > mouth[2] - 0.006)
beard = np.maximum(beard, 0.8 * moustache * (1 - lips_m))
red = np.zeros(len(X))
for cpt, rad, w in (((0, -0.030, eyeL[2] + 0.028), 0.016, 0.8), ((0.040, -0.030, eyeL[2] + 0.004), 0.022, 0.45),
                    ((-0.040, -0.030, eyeL[2] + 0.004), 0.022, 0.45)):
    red = np.maximum(red, w * np.exp(-np.sum((relX - np.array(cpt)) ** 2, 1) / rad ** 2))
ears = np.zeros(len(X), bool)
for sgn, E in EARS:
    qe = (relX - E) / np.array([0.030, 0.036, 0.024])
    ears |= np.einsum('ij,ij->i', qe, qe) < 1.2
red = np.maximum(red, 0.6 * ears)
under_eye = np.zeros(len(X))
for eye in (eyeL, eyeR):
    under_eye = np.maximum(under_eye, np.exp(-((relX[:, 0] - eye[0]) / 0.016) ** 2 - ((relX[:, 1] - eye[1] + 0.013) / 0.006) ** 2) * (relX[:, 2] > eye[2] - 0.01))
np.savez_compressed(os.path.join(OUT, 'head_masks.npz'), brows=brows_m.astype(np.float32), lips=lips_m.astype(np.float32),
                    beard=beard.astype(np.float32), red=red.astype(np.float32), under_eye=under_eye.astype(np.float32),
                    scalp=smoothstep(-0.003, 0.007, F_m['dh']).astype(np.float32), lash=lash.astype(np.float32),
                    dh=F_m['dh'].astype(np.float32))

# ------------------------------------------------------------------ hair
LV, LF = build_curls(X, tri, label('hair'), rel)
write_obj(os.path.join(OUT, 'head_hair.obj'), to_blender_pos(LV), LF, np.zeros(len(LF), int), ['hair'])
# lock centrelines for strand hair in the studio renders (Blender coordinates)
np.savez_compressed(os.path.join(OUT, 'hair_locks.npz'),
                    paths=np.array([to_blender_pos(p) for p, _, _, _ in PATHS], np.float32),
                    normals=np.array([to_blender(fr) for _, _, fr, _ in PATHS], np.float32),
                    radius=np.array([r for _, _, _, r in PATHS], np.float32))
# the same locks at real-time resolution (interactive 3D: phones, web)
LV, LF = build_curls(X, tri, label('hair'), rel, K=5, NS=22)
write_obj(os.path.join(OUT, 'head_hair_lite.obj'), to_blender_pos(LV), LF, np.zeros(len(LF), int), ['hair'])

# hair cards for phones: two crossed ribbons per lock, textured with strands (alpha), following the curl
cv, cf, cuv = [], [], []
for path, tang, frames, r0 in PATHS:
    n_ = len(path)
    for kind in (0, 1):
        base = len(cv)
        for k in range(n_):
            t_ = tang[k]
            nk = frames[k] - t_ * (frames[k] @ t_)
            nk /= max(np.linalg.norm(nk), 1e-9)
            side = np.cross(t_, nk) if kind == 0 else nk
            w = r0 * 2.6 * (1 - 0.55 * (k / (n_ - 1)) ** 1.3)
            cv.append(path[k] - side * w)
            cv.append(path[k] + side * w)
            v_ = k / (n_ - 1)
            cuv.append((0.0, v_))
            cuv.append((1.0, v_))
        for k in range(n_ - 1):
            a0, a1, b0, b1 = base + 2 * k, base + 2 * k + 1, base + 2 * k + 2, base + 2 * k + 3
            cf.append((a0, b0, b1))
            cf.append((a0, b1, a1))
cv, cf, cuv = np.array(cv), np.array(cf), np.array(cuv)
write_obj_uv(os.path.join(OUT, 'head_hair_cards.obj'), to_blender_pos(cv), cf, cuv[cf], np.zeros(len(cf), int), ['hair'])

# ------------------------------------------------------------------ brows + lashes as hair (studio renders)
Xn = vertex_normals(X, tri)
bv = np.nonzero(brows_m > 0.55)[0]
brow_dir = []
for i in bv:
    sgn = 1.0 if relX[i, 0] > 0 else -1.0
    u_ = np.clip((abs(relX[i, 0]) - 0.0095) / 0.047, 0, 1)
    d_ = np.array([sgn * 1.0, 0.55 * (1 - u_) - 0.15 * u_, 0.0])     # rises at the head, flattens at the tail
    d_ -= Xn[i] * (d_ @ Xn[i])
    brow_dir.append(d_ / max(np.linalg.norm(d_), 1e-9))
lv = np.nonzero(lash)[0]
np.savez_compressed(os.path.join(OUT, 'face_hair.npz'),
                    brow_pts=to_blender_pos(X[bv]).astype(np.float32), brow_dir=to_blender(np.array(brow_dir)).astype(np.float32),
                    brow_n=to_blender(Xn[bv]).astype(np.float32), brow_w=brows_m[bv].astype(np.float32),
                    lash_pts=to_blender_pos(X[lv]).astype(np.float32), lash_n=to_blender(Xn[lv]).astype(np.float32),
                    eyes=to_blender_pos(np.array([eyeL + a_eye + EYE_SHIFT[1], eyeR + a_eye + EYE_SHIFT[-1]])).astype(np.float32))

# ------------------------------------------------------------------ eyes
eye_v = np.concatenate([eyeL_v, eyeR_v])
eremap = -np.ones(len(V), int)
eremap[eye_v] = np.arange(len(eye_v))
eye_faces = [[eremap[i] for i in f] for f, g in zip(F, G) if g in ('helper-l-eye', 'helper-r-eye')]
Pe = P[eye_v].copy()
for sgn in (1, -1):
    Pe[Pe[:, 0] * sgn > 0] += EYE_SHIFT[sgn]
eyes = make('head_eyes', Pe, eye_faces)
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
write_obj(os.path.join(OUT, 'head_eyes.obj'), to_blender_pos(ED), etri, emat, ['sclera', 'iris', 'pupil'])

# realistic eyes: MakeHuman's CC0 high-poly eyes, fitted with its own proxy file (mhclo), textured
EYE_DIR = os.path.join(MH, 'eyes', 'high-poly')
if os.path.exists(os.path.join(EYE_DIR, 'high-poly.mhclo')):
    Vm = V_mh                                    # MakeHuman coordinates (metres) after the targets
    scales, refs = {}, []
    lines = open(os.path.join(EYE_DIR, 'high-poly.mhclo')).read().split('\n')
    in_verts = False
    for ln in lines:
        t_ = ln.split()
        if not t_:
            continue
        if t_[0] in ('x_scale', 'y_scale', 'z_scale'):
            a_, b2, r_ = int(t_[1]), int(t_[2]), float(t_[3])
            ax = 'xyz'.index(t_[0][0])
            scales[ax] = abs(Vm[a_, ax] - Vm[b2, ax]) / r_
        elif t_[0] == 'verts':
            in_verts = True
        elif in_verts and len(t_) == 9:
            refs.append([float(x) for x in t_])
        elif in_verts and len(t_) != 9:
            in_verts = False
    refs = np.array(refs)
    idx = refs[:, :3].astype(int)
    pos_mh = (refs[:, 3:6, None] * Vm[idx]).sum(1) + refs[:, 6:9] * np.array([scales[0], scales[1], scales[2]])
    Rr = pos_mh - mh_eye
    ramp_e = np.clip((-Rr[:, 1] - 0.006) / 0.024, 0, 1)
    fy_e = np.where(Rr[:, 1] < 0, S[0] * (1 + (FACE_STRETCH - 1) * ramp_e * ramp_e * (3 - 2 * ramp_e)),
                    S[0] + (S[1] - S[0]) * np.clip(Rr[:, 1] / top_h, 0, 1))
    pos = np.stack([Rr[:, 0] * S[0], Rr[:, 1] * fy_e, Rr[:, 2] * S[2]], 1) + a_eye
    # seat each eye in its socket: same width as the helper eyeball, front just behind the lids' rim
    for sgn in (1, -1):
        hp_m, he_m = pos[:, 0] * sgn > 0, ED[:, 0] * sgn > 0
        hp_lo, hp_hi = pos[hp_m].min(0), pos[hp_m].max(0)
        he_lo, he_hi = ED[he_m].min(0), ED[he_m].max(0)
        k_ = (he_hi[0] - he_lo[0]) / (hp_hi[0] - hp_lo[0])
        c_ = (hp_lo + hp_hi) / 2
        pos[hp_m] = c_ + (pos[hp_m] - c_) * k_
        sh = np.array([(he_lo[0] + he_hi[0]) / 2 - c_[0], (he_lo[1] + he_hi[1]) / 2 - c_[1], he_hi[2] - 0.0004 - (c_[2] + (hp_hi[2] - c_[2]) * k_)])
        pos[hp_m] += sh
    hv, hvt, hf = [], [], []
    for ln in open(os.path.join(EYE_DIR, 'high-poly.obj')):
        if ln.startswith('vt '):
            hvt.append([float(x) for x in ln.split()[1:3]])
        elif ln.startswith('f '):
            toks = ln.split()[1:]
            vi = [int(t.split('/')[0]) - 1 for t in toks]
            ti = [int(t.split('/')[1]) - 1 for t in toks]
            for j in range(1, len(vi) - 1):
                hf.append(((vi[0], vi[j], vi[j + 1]), (ti[0], ti[j], ti[j + 1])))
    hvt = np.array(hvt)
    htri = np.array([f for f, _ in hf])
    htuv = hvt[np.array([t for _, t in hf])]
    write_obj_uv(os.path.join(OUT, 'head_eyes_hp.obj'), to_blender_pos(pos), htri, htuv, np.zeros(len(htri), int), ['eye'])
    import shutil
    shutil.copy(os.path.join(MH, 'eyes', 'materials', 'brown_eye.png'), os.path.join(OUT, 'eye_brown.png'))
