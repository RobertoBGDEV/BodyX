"""
The athlete's body skin from the MakeHuman base mesh (CC0): a real human surface with hands, feet,
navel, nipples and continuous topology, instead of a skin shrunk over the muscles.

  1. Base mesh + athletic body targets (MakeHuman), its skeleton and skin weights (default rig).
  2. Posed onto the anatomy: every arm, hand, finger and leg bone of the rig is turned (and
     stretched) onto the matching bones of the anatomy pack (humerus, radius/ulna, metacarpals,
     phalanges, femur, tibia, talus, metatarsals), forearms twisted gradually so the palms face
     forward like the anatomy's, then linear-blend skinned.
  3. Fitted to the anatomy: the skin moves along its normals onto the anatomy's outer envelope, but
     the envelope's broad shape plus most of its finer relief (a 5.5 mm voxel envelope, lightly smoothed),
     so the muscles and the lines between them show as on a lean, trained athlete.
     Hands and feet keep MakeHuman's shape (only posed); a thin fat layer sits over everything.
  4. Welded to the head: make_head.py cuts the head along the jaw line and lists the base-mesh faces
     it kept (head_faces.json); the body is all the other faces, so its open neck rim follows the
     head's rim. The rim is snapped onto the head's (the head's extra rim vertices are inserted), the
     correction fades out down the neck, and the seam takes the head's normals: one watertight skin.

Writes body_skin.obj (Blender coordinates, MakeHuman UVs), body_seam.npz (seam vertices and their
normals) and body_landmarks.json (navel, nipples) for make_skin.py --body.

  python make_body.py -- <makehuman/data> <anatomy body.bxm> <catalog.json> <head dir> <out dir>
"""
import sys, os, json, time
import numpy as np
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bxm_py
import neck_fit

ARGS = sys.argv[sys.argv.index('--') + 1:]
MH, BXM, CATALOG, HEAD, OUT = ARGS[:5]
os.makedirs(OUT, exist_ok=True)
T0 = time.time()


def opt(name, default):
    k = '--' + name
    return type(default)(ARGS[ARGS.index(k) + 1]) if k in ARGS else default


def log(*a):
    print('[%5.1fs]' % (time.time() - T0), *a, flush=True)


def to_bl(p):
    return np.stack([p[:, 0], -p[:, 2], p[:, 1]], 1)


def unit(v):
    return v / max(np.linalg.norm(v), 1e-12)


def smooth01(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- MakeHuman base + targets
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
        FT.append([int(t.split('/')[1]) - 1 for t in toks])
        G.append(group)
V = np.array(V)
VT = np.array(VT)
BODY_TARGETS = {
    # lean athlete: muscular, low body fat, not a bodybuilder
    'macrodetails/universal-male-young-maxmuscle-averageweight': 0.65,
    'macrodetails/universal-male-young-maxmuscle-minweight': 0.35,
    'macrodetails/caucasian-male-young': 1.0,
}
for name, w in BODY_TARGETS.items():
    path = os.path.join(MH, 'targets', name + '.target')
    for line in open(path):
        if line.startswith('#') or not line.strip():
            continue
        a = line.split()
        V[int(a[0])] += w * np.array([float(x) for x in a[1:4]])
Vb = to_bl(V * 0.1)                                      # metres, Blender coordinates
body_faces = [i for i, g in enumerate(G) if g == 'body']
head_set = set(json.load(open(os.path.join(HEAD, 'head_faces.json')))['head_faces'])
faces = [F[body_faces[i]] for i in range(len(body_faces)) if i not in head_set]
fuv = [FT[body_faces[i]] for i in range(len(body_faces)) if i not in head_set]
log('MakeHuman body', len(faces), 'faces (head keeps', len(head_set), ')')

skel = json.load(open(os.path.join(MH, 'rigs', 'default.mhskel')))
bones, joints = skel['bones'], skel['joints']
weights = json.load(open(os.path.join(MH, 'rigs', 'default_weights.mhw')))['weights']


def joint(name):
    return Vb[joints[name]].mean(0)


rest_h = {b: joint(d['head']) for b, d in bones.items()}
rest_t = {b: joint(d['tail']) for b, d in bones.items()}

# ---------------------------------------------------------------- anatomy joints
hdr, meshes = bxm_py.read(BXM)
catalog = json.load(open(CATALOG))
structs = {s['id']: s for s in catalog['structures']}
AN = {k: to_bl(m['positions']) for k, m in meshes.items()}
NUM = ['first', 'second', 'third', 'fourth', 'fifth']


def ends(k, ref):
    """(near, far) ends of a long bone along its main axis; near = the end closer to ref."""
    P = AN[k]
    c = P.mean(0)
    a = np.linalg.svd(P - c, full_matrices=False)[2][0]
    t = (P - c) @ a
    lo, hi = np.percentile(t, [7, 93])
    e1, e2 = P[t <= lo].mean(0), P[t >= hi].mean(0)
    return (e1, e2) if np.linalg.norm(e1 - ref) < np.linalg.norm(e2 - ref) else (e2, e1)


A = {}
for s, S in (('l', 'L'), ('r', 'R')):
    sh, el = ends('humerus_' + s, np.array([0, 0, 3.0]))
    A['shoulder' + S], A['elbow' + S] = sh, el
    wr = (ends('radius_' + s, el)[1] + ends('ulna_' + s, el)[1]) / 2
    A['wrist' + S] = wr
    for k in range(5):
        mc = ends('%s_metacarpal_bone_%s' % (NUM[k], s), wr)
        A['mc%d%s' % (k + 1, S)] = mc
        prev = mc[1]
        for ph in ('proximal', 'middle', 'distal'):
            key = '%s_phalanx_of_%s_finger_of_hand_%s' % (ph, NUM[k], s)
            if key in AN:
                A['%s%d%s' % (ph, k + 1, S)] = ends(key, prev)
                prev = A['%s%d%s' % (ph, k + 1, S)][1]
    fe = AN['femur_' + s]
    c = fe.mean(0)
    ax = np.linalg.svd(fe - c, full_matrices=False)[2][0]
    t = (fe - c) @ ax
    if fe[np.argmax(t), 2] < fe[np.argmin(t), 2]:
        t = -t
    top = fe[t > np.percentile(t, 86)]
    A['hip' + S] = top[np.abs(top[:, 0]) <= np.percentile(np.abs(top[:, 0]), 40)].mean(0)    # femoral head (medial)
    A['knee' + S] = (fe[t < np.percentile(t, 5)].mean(0) + ends('tibia_' + s, np.array([0, 0, 3.0]))[0]) / 2
    A['ankle' + S] = AN['talus_' + s].mean(0) - np.array([0, 0, 0.03])     # MakeHuman's ankle joint sits low
    A['ball' + S] = ends('second_metatarsal_bone_' + s, A['ankle' + S])[1]

# ---------------------------------------------------------------- global fit (per-axis scale)
# width from the shoulders and hips (the rest pose spreads the arms and legs), height from the
# shoulders, hips, knees and ankles, depth like the width
tw = [(rest_h['upperarm01.' + S], A['shoulder' + S]) for S in 'LR'] + [(rest_h['upperleg01.' + S], A['hip' + S]) for S in 'LR']
th = tw + [(rest_h['lowerleg01.' + S], A['knee' + S]) for S in 'LR'] + [(rest_h['foot.' + S], A['ankle' + S]) for S in 'LR']
sc, tr = np.ones(3), np.zeros(3)
for k, prs in ((0, tw), (2, th)):
    M_ = np.array([p[k] for p, _ in prs])
    T_ = np.array([q[k] for _, q in prs])
    sc[k], tr[k] = np.linalg.lstsq(np.stack([M_, np.ones(len(M_))], 1), T_, rcond=None)[0]
# the rest pose holds the arms and legs diagonally: a strong sideways squeeze would flatten them,
# so the width scale goes only half way to the torso's (the fit takes the torso the rest of the way)
sc[0] = sc[1] = (sc[0] + sc[2]) / 2
tr[0] = np.mean([q[0] - sc[0] * p[0] for p, q in tw])
tr[1] = np.mean([q[1] - sc[1] * p[1] for p, q in tw])
log('global fit scale', sc.round(3), 'offset', tr.round(3))
if '--debug-joints' in ARGS:
    for S in 'L':
        for mh_b, an_k, end in (('upperarm01', 'shoulder', 'h'), ('upperarm02', 'elbow', 't'), ('lowerarm02', 'wrist', 't'),
                                ('upperleg01', 'hip', 'h'), ('upperleg02', 'knee', 't'), ('lowerleg02', 'ankle', 't'), ('foot', 'ball', 't')):
            m_ = (rest_h if end == 'h' else rest_t)[mh_b + '.' + S] * sc + tr
            print('   %-10s MH %s  anatomy %s' % (an_k, (1000 * m_).round(0), (1000 * A[an_k + S]).round(0)))
Vb = Vb * sc + tr
rest_h = {b: v * sc + tr for b, v in rest_h.items()}
rest_t = {b: v * sc + tr for b, v in rest_t.items()}


# ---------------------------------------------------------------- pose (forward kinematics)
def rot_between(a, b):
    a, b = unit(a), unit(b)
    v = np.cross(a, b)
    c = float(a @ b)
    if np.linalg.norm(v) < 1e-9:
        return np.eye(3) if c > 0 else -np.eye(3)
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx * (1 / (1 + c))


def rot_axis(axis, ang):
    return np.array(Matrix.Rotation(ang, 3, Vector(unit(axis)))).reshape(3, 3)


def stretch(axis, s):
    a = unit(axis)
    return np.eye(3) + (s - 1) * np.outer(a, a)


order = []
todo = [b for b, d in bones.items() if not d['parent']]
while todo:
    b = todo.pop(0)
    order.append(b)
    todo += [c for c, d in bones.items() if d['parent'] == b]

SEG = {}                 # first bone of a segment -> (bones, kind, targets)
for S in 'LR':
    SEG['shoulder01.' + S] = (['shoulder01.' + S], 'tail', A['shoulder' + S])
    SEG['upperarm01.' + S] = (['upperarm01.' + S, 'upperarm02.' + S], 'tail', A['elbow' + S])
    SEG['lowerarm01.' + S] = (['lowerarm01.' + S, 'lowerarm02.' + S], 'tail', A['wrist' + S])
    SEG['wrist.' + S] = (['wrist.' + S], 'dir', np.mean([A['mc%d%s' % (k, S)][0] for k in (2, 3, 4, 5)], 0) - A['wrist' + S])
    # fingers: each whole finger turns toward its fingertip (phalanges are too short for a reliable
    # axis of their own); MakeHuman keeps the joint angles inside the finger
    for k in (2, 3, 4, 5):
        SEG['metacarpal%d.%s' % (k - 1, S)] = (['metacarpal%d.%s' % (k - 1, S)], 'seg', A['mc%d%s' % (k, S)])
        tip = AN['distal_phalanx_of_%s_finger_of_hand_%s' % (NUM[k - 1], S.lower())].mean(0)
        SEG['finger%d-1.%s' % (k, S)] = (['finger%d-1.%s' % (k, S), 'finger%d-2.%s' % (k, S), 'finger%d-3.%s' % (k, S)],
                                         'seg', (A['mc%d%s' % (k, S)][1], tip))
    tip = AN['distal_phalanx_of_first_finger_of_hand_%s' % S.lower()].mean(0)
    SEG['finger1-1.' + S] = (['finger1-1.' + S, 'finger1-2.' + S, 'finger1-3.' + S], 'seg', (A['mc1' + S][0], tip))
    SEG['pelvis.' + S] = (['pelvis.' + S], 'tail', A['hip' + S])
    SEG['upperleg01.' + S] = (['upperleg01.' + S, 'upperleg02.' + S], 'tail', A['knee' + S])
    SEG['lowerleg01.' + S] = (['lowerleg01.' + S, 'lowerleg02.' + S], 'tail', A['ankle' + S])
    SEG['foot.' + S] = (['foot.' + S], 'tail', A['ball' + S])
FINGER_CURL = opt('finger-curl', 0.12)      # radians per finger joint: relaxed, not ruler-straight


STRETCH = {}


def pose(roll):
    Mx, H = {}, {}
    done = set()
    for b in order:
        p = bones[b]['parent']
        Mp = Mx[p] if p else np.eye(3)
        Hp = H[p] if p else rest_h[b]
        hp = rest_h[p] if p else rest_h[b]
        H[b] = Hp + Mp @ (rest_h[b] - hp)
        if b in done:                       # posed with its segment
            continue
        Mx[b] = Mp
        if b not in SEG:
            continue
        chain, kind, tgt = SEG[b]
        cur = Mp @ (rest_t[chain[-1]] - rest_h[chain[0]])
        if kind == 'tail':
            want = tgt - H[b]
        elif kind == 'dir':
            want = tgt * (np.linalg.norm(cur) / max(np.linalg.norm(tgt), 1e-9))
        else:
            want = tgt[1] - tgt[0]
        R = rot_between(cur, want)
        sgm = np.clip(np.linalg.norm(want) / max(np.linalg.norm(cur), 1e-9), 0.6, 1.6)
        if b.startswith(('foot.', 'finger', 'metacarpal', 'wrist', 'shoulder01')):
            sgm = 1.0                       # hands and feet keep MakeHuman's proportions, only turned
        STRETCH[b] = sgm
        if b.startswith('finger') and not b.startswith('finger1'):
            # a gentle curl toward the palm (the palm faces forward, -y)
            R = rot_axis(np.cross(unit(want), np.array([0, -1.0, 0])), FINGER_CURL) @ R
        prev_h = H[b]
        for i, cb in enumerate(chain):
            if i:
                H[cb] = prev_h + Mx[chain[i - 1]] @ (rest_h[cb] - rest_h[chain[i - 1]])
                prev_h = H[cb]
            Mcb = R @ Mp @ stretch(rest_t[cb] - rest_h[cb], sgm)
            r = roll.get(cb, 0.0)
            if r:
                Mcb = rot_axis(Mcb @ (rest_t[cb] - rest_h[cb]), r) @ Mcb
            Mx[cb] = Mcb
            done.add(cb)
    return Mx, H


def palm_angle(Mx, H, S):
    """Signed angle (about the hand's axis) from the posed palm normal to the anatomy's."""
    w = 'wrist.' + S
    d = unit(Mx[w] @ (rest_t[w] - rest_h[w]))
    k1 = H['metacarpal1.' + S] + Mx['metacarpal1.' + S] @ (rest_t['metacarpal1.' + S] - rest_h['metacarpal1.' + S])
    k4 = H['metacarpal4.' + S] + Mx['metacarpal4.' + S] @ (rest_t['metacarpal4.' + S] - rest_h['metacarpal4.' + S])
    n_mh = np.cross(d, k1 - k4)
    n_an = np.cross(d, A['mc2' + S][1] - A['mc5' + S][1])
    n_mh, n_an = n_mh - d * (n_mh @ d), n_an - d * (n_an @ d)
    return float(np.arctan2(np.cross(unit(n_mh), unit(n_an)) @ d, unit(n_mh) @ unit(n_an)))


roll = {}
for it in range(16):
    Mx, H = pose(roll)
    for S in 'LR':
        phi = palm_angle(Mx, H, S)
        roll['wrist.' + S] = roll.get('wrist.' + S, 0) + phi
        if it == 9:
            # the forearm takes most of the twist (pronation/supination), the wrist the rest
            tot = roll['wrist.' + S]
            roll['lowerarm01.' + S], roll['lowerarm02.' + S], roll['wrist.' + S] = 0.35 * tot, 0.35 * tot, 0.30 * tot
Mx, H = pose(roll)
log('segment stretch:', {k: round(v, 2) for k, v in STRETCH.items() if k.endswith('.L') and abs(v - 1) > 0.04})
for S in 'LR':
    log('palm twist %s: %.0f deg, residual %.1f deg' % (S, np.degrees(sum(roll.get(b + S, 0) for b in ('lowerarm01.', 'lowerarm02.', 'wrist.'))),
                                                       np.degrees(palm_angle(Mx, H, S))))

# linear-blend skinning
acc = np.zeros_like(Vb)
wsum = np.zeros(len(Vb))
for b, lst in weights.items():
    if b not in Mx:
        continue
    idx = np.array([i for i, _ in lst], int)
    w = np.array([x for _, x in lst])
    acc[idx] += w[:, None] * (H[b] + (Vb[idx] - rest_h[b]) @ Mx[b].T)
    wsum[idx] += w
has = wsum > 1e-6
Vp = Vb.copy()
Vp[has] = acc[has] / wsum[has, None]
log('posed: arms, hands, fingers and legs on the anatomy')


def dump(path, P_):
    with open(path, 'w') as f_:
        for p_ in P_:
            f_.write('v %.5f %.5f %.5f\n' % tuple(p_))
        for q in faces:
            f_.write('f ' + ' '.join(str(i + 1) for i in q) + '\n')


if '--dump' in ARGS:
    dump(os.path.join(OUT, 'stage_rest.obj'), Vb)
    dump(os.path.join(OUT, 'stage_posed.obj'), Vp)

# ---------------------------------------------------------------- the head (fitted, lifted) and its rim
from collections import defaultdict
hv, hf = [], []
for line in open(os.path.join(HEAD, 'head_skin.obj')):
    if line.startswith('v '):
        hv.append([float(x) for x in line.split()[1:4]])
    elif line.startswith('f '):
        idx = [int(t.split('/')[0]) - 1 for t in line.split()[1:]]
        for j in range(1, len(idx) - 1):
            hf.append((idx[0], idx[j], idx[j + 1]))
hv, hf = np.array(hv), np.array(hf)


def boundary_loops(T):
    ed = defaultdict(int)
    for t in T:
        for k in range(len(t)):
            a, b = t[k], t[(k + 1) % len(t)]
            ed[(min(a, b), max(a, b))] += 1
    nxt = defaultdict(list)
    for (a, b), n in ed.items():
        if n == 1:
            nxt[a].append(b)
            nxt[b].append(a)
    loops, seen = [], set()
    for s0 in list(nxt):
        if s0 in seen:
            continue
        loop, prev, cur = [s0], None, s0
        seen.add(s0)
        while True:
            cand = [x for x in nxt[cur] if x != prev and x not in seen]
            if not cand:
                break
            prev, cur = cur, cand[0]
            loop.append(cur)
            seen.add(cur)
        loops.append(loop)
    return loops


h_loop = min(boundary_loops(hf), key=lambda L: hv[L, 2].mean())      # the neck rim (eye openings are higher)
hc = hv[h_loop].mean(0)
axis_n = unit(np.linalg.svd(hv[h_loop] - hc, full_matrices=False)[2][2])
ref_u = unit(np.cross(axis_n, [0, 1.0, 0]))
ref_v = np.cross(axis_n, ref_u)


def ang(P_, c_):
    q = P_ - c_
    return np.arctan2(q @ ref_v, q @ ref_u)


def rim_targets(P_):
    # the head rim point at each point's angle around the rim (the rims follow the same base-mesh edges)
    th_h = ang(hv[h_loop], hc)
    o = np.argsort(th_h)
    th_s, pts = th_h[o], hv[h_loop][o]
    th_p = ang(P_, P_.mean(0))
    out = np.zeros_like(P_)
    for k in range(3):
        out[:, k] = np.interp(th_p, np.r_[th_s - 2 * np.pi, th_s, th_s + 2 * np.pi], np.r_[pts[:, k], pts[:, k], pts[:, k]])
    return out


# the body's neck carries over onto the head's rim: an affine map that takes the body's rim onto the
# head's, blended in from the base of the neck (none) to the rim (all)
base_rim = boundary_loops(faces)
base_rim = max(base_rim, key=lambda L: Vp[L, 2].mean())
Pm = Vp[base_rim]
Ph_ = rim_targets(Pm)
Aff = np.linalg.lstsq(np.c_[Pm, np.ones(len(Pm))], Ph_, rcond=None)[0]          # 4x3
z_rim = Pm[:, 2].mean()
z0 = np.mean([A['shoulderL'][2], A['shoulderR'][2]]) - 0.02
wN = smooth01((Vp[:, 2] - z0) / (z_rim - z0)) * (1 - smooth01((np.abs(Vp[:, 0]) - 0.10) / 0.12))
wN[Vp[:, 2] > z_rim] = 1.0
mapped = np.c_[Vp, np.ones(len(Vp))] @ Aff
log('neck adapter: rim moved %.1f mm on average' % (1000 * np.linalg.norm(Ph_ - Pm, axis=1).mean()))
Vp = Vp + wN[:, None] * (mapped - Vp)

# ---------------------------------------------------------------- subdivide once (with UVs)
used = np.unique(np.concatenate([np.array(f) for f in faces]))
remap = -np.ones(len(Vp), int)
remap[used] = np.arange(len(used))
me = bpy.data.meshes.new('mh_body')
me.from_pydata(Vp[used].tolist(), [], [[int(remap[i]) for i in f] for f in faces])
uvl = me.uv_layers.new(name='UVMap')
flat = [VT[t] for f in fuv for t in f]
uvl.data.foreach_set('uv', np.array(flat, np.float32).ravel())
ob = bpy.data.objects.new('mh_body', me)
bpy.context.scene.collection.objects.link(ob)
sub = ob.modifiers.new('sub', 'SUBSURF')
sub.levels = sub.render_levels = opt('subdiv', 1)
sub.uv_smooth = 'PRESERVE_BOUNDARIES'
dg = bpy.context.evaluated_depsgraph_get()
ev = ob.evaluated_get(dg).to_mesh()
ev.calc_loop_triangles()
co = np.array([v.co[:] for v in ev.vertices])
tri = np.array([t.vertices[:] for t in ev.loop_triangles], np.int64)
uvd = ev.uv_layers.active.data
tuv = np.array([[uvd[l].uv[:] for l in t.loops] for t in ev.loop_triangles])
ob.evaluated_get(dg).to_mesh_clear()
log('subdivided body', len(co), 'verts', len(tri), 'tris')


def vnormals(P, T):
    fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    vn = np.zeros_like(P)
    for k in range(3):
        np.add.at(vn, T[:, k], fn)
    return vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)


e = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
e = np.unique(np.sort(e, 1), axis=0)
e = np.vstack([e, e[:, ::-1]])
deg = np.bincount(e[:, 0], minlength=len(co)).astype(float)


def diffuse(f, it, fixed=None):
    f = f.copy()
    for _ in range(it):
        acc_ = np.zeros_like(f)
        np.add.at(acc_, e[:, 0], f[e[:, 1]])
        nf = 0.5 * f + 0.5 * acc_ / (deg[:, None] if f.ndim > 1 else deg)
        f = nf if fixed is None else np.where((fixed[:, None] if f.ndim > 1 else fixed), f, nf)
    return f


# ---------------------------------------------------------------- the anatomy's envelope
# muscles, tendons and bones (the clavicle fills the hollow above the shoulder; without it the skin
# would be pulled into the gap between trapezius and deltoid)
ENV_TISSUES = set(opt('env-tissues', 'muscle,tendon,connective,bone').split(','))
body_ids = [k for k in meshes if k in structs and structs[k]['tissue'] in ENV_TISSUES]
parts_co, parts_tri, off = [], [], 0
from regions import SPLITS
for k in body_ids:
    co_k = neck_fit.lift(AN[k])
    tri_k = meshes[k]['indices']
    if structs[k]['base'] in SPLITS and opt('six-pack', 1):
        # the obliques' sheet over the front of the abdomen lies flat over the rectus: a skin following it
        # would hide the six-pack the rectus shows through it (regions.SPLITS treats it as the rectus too)
        keep = ~SPLITS[structs[k]['base']][1](co_k)[tri_k].all(1)
        tri_k = tri_k[keep]
    parts_co.append(co_k)
    parts_tri.append(tri_k + off)
    off += len(AN[k])
ume = bpy.data.meshes.new('union')
ume.from_pydata(np.vstack(parts_co).tolist(), [], np.vstack(parts_tri).tolist())
uob = bpy.data.objects.new('union', ume)
bpy.context.scene.collection.objects.link(uob)
rm = uob.modifiers.new('remesh', 'REMESH')
rm.mode = 'VOXEL'
# coarse voxels close the gaps between muscles (a skin bridges them; it does not sink into them),
# then a smoothing pass rounds what is left: the envelope a skin with a thin fat layer would follow
rm.voxel_size = opt('voxel', 0.0055)
rm.adaptivity = 0.0
dg = bpy.context.evaluated_depsgraph_get()
uev = uob.evaluated_get(dg).to_mesh()
uev.calc_loop_triangles()
eco = np.array([v.co[:] for v in uev.vertices])
etri = np.array([t.vertices[:] for t in uev.loop_triangles], np.int64)
uob.evaluated_get(dg).to_mesh_clear()
ee = np.concatenate([etri[:, [0, 1]], etri[:, [1, 2]], etri[:, [2, 0]]])
ee = np.vstack([ee, ee[:, ::-1]])
edeg = np.bincount(ee[:, 0], minlength=len(eco)).astype(float)
for _ in range(opt('env-smooth', 4)):
    for f_ in (0.5, -0.53):
        acc_ = np.zeros_like(eco)
        np.add.at(acc_, ee[:, 0], eco[ee[:, 1]])
        eco = eco + f_ * (acc_ / np.maximum(edeg, 1)[:, None] - eco)
bvh_env = BVHTree.FromPolygons(eco.tolist(), etri.tolist())
log('anatomy envelope', len(eco), 'verts (closed, smoothed)')

# ---------------------------------------------------------------- fit
# region weights: hands and feet keep MakeHuman's (posed) shape: the vertices the rig's hand and foot
# bones drive (nearest base-mesh vertex of each subdivided vertex)
from mathutils.kdtree import KDTree
own = np.zeros(len(Vb))
for b_, lst in weights.items():
    if b_.startswith(('wrist', 'metacarpal', 'finger', 'foot', 'toe')):
        for i_, w_ in lst:
            own[i_] += w_
own = own / np.maximum(wsum, 1e-6)
kd_b = KDTree(len(used))
for j, i_ in enumerate(used):
    kd_b.insert(Vp[i_], j)
kd_b.balance()
hand_foot = np.array([own[used[kd_b.find(p_)[1]]] for p_ in co])
fit_w = 1 - smooth01((hand_foot - 0.25) / 0.5)
# near the head's rim the body follows the head, not the envelope
from mathutils.kdtree import KDTree
kd_rim = KDTree(len(h_loop))
for j, i in enumerate(h_loop):
    kd_rim.insert(hv[i], j)
kd_rim.balance()
d_rim = np.array([kd_rim.find(p_)[2] for p_ in co])
fit_w *= smooth01((d_rim - 0.01) / 0.10)          # a gentle fade: a steep one pinches the trapezius
fit_w *= opt('fit', 1.0)
ALPHA = opt('relief', 0.95)         # share of the envelope's fine relief (muscle separations) kept
FAT = opt('fat', 0.0025)
throat = (co[:, 2] > neck_fit.Z0 - 0.02) & (np.abs(co[:, 0]) < 0.07)
groin = (co[:, 2] < 0.96) & (co[:, 2] > 0.70) & (np.abs(co[:, 0]) < 0.11)


def relax(P_, it, lam=0.5, mu=-0.53, w=None):
    for _ in range(it):
        for f_ in (lam, mu):
            acc_ = np.zeros_like(P_)
            np.add.at(acc_, e[:, 0], P_[e[:, 1]])
            dP = acc_ / deg[:, None] - P_
            P_ = P_ + f_ * dP * (1 if w is None else w[:, None])
    return P_


for it_, smooth_it in ((0, 30), (1, 20), (2, 14), (3, 10), (4, 8), (5, 6)):
    N = vnormals(co, tri)
    d = np.zeros(len(co))
    ok = np.zeros(len(co), bool)
    for i in range(len(co)):
        # the envelope along the skin's normal, outward or inward, whichever is nearer
        best = None
        for sgn in (1.0, -1.0):
            # outward: the envelope must be left from inside (not another limb entered from outside);
            # inward: entered from outside
            hit = bvh_env.ray_cast((co[i] - sgn * N[i] * 0.0005).tolist(), (sgn * N[i]).tolist(), 0.04)
            if hit[0] is None or float(np.array(hit[1]) @ N[i]) <= 0.2:     # the envelope faces the way the skin does
                continue
            if best is None or hit[3] < abs(best):
                best = sgn * hit[3]
        if best is not None:
            d[i] = best
            ok[i] = True
    d = np.where(throat, np.maximum(d, -0.006), d)       # no trench down the front of the neck
    d = np.clip(d, -0.012, 0.035)                        # MakeHuman's surface is never far too big; deep pulls pinch
    okf = ok.astype(float)
    d_low = diffuse(d * okf, smooth_it) / np.maximum(diffuse(okf, smooth_it), 1e-3)
    # small steps along the current normals, relaxed in between: in concave corners (neck and
    # trapezius, armpits) neighbouring normals converge and one big step would fold the skin
    step = np.clip(d_low + ALPHA * (d - d_low) * ok, -0.010, 0.010) * 0.65 + (FAT if it_ == 0 else 0.0)
    Dv = diffuse(N * (fit_w * step)[:, None], 6)      # neighbours move together: no pinching in concave corners
    co = co + Dv
    co = relax(co, 4, w=fit_w)                            # no folds where neighbours moved differently
    log('fit pass', it_, 'mean |move| %.1f mm, %d%% found the envelope' % (1000 * np.abs(fit_w * step).mean(), 100 * ok.mean()))

# ---------------------------------------------------------------- weld to the head
b_loops = boundary_loops(tri)
b_loop = max(b_loops, key=lambda L: co[L, 2].mean())                 # the body's open neck rim
log('rims: head', len(h_loop), 'verts, body', len(b_loop), 'verts (body has', len(b_loops), 'open rims)')
th_h = ang(hv[h_loop], hc)
if np.sum(np.diff(np.unwrap(th_h))) < 0:                              # both rims counter-clockwise
    h_loop, th_h = h_loop[::-1], th_h[::-1]
th_b = ang(co[b_loop], hc)
if np.sum(np.diff(np.unwrap(th_b))) < 0:
    b_loop, th_b = b_loop[::-1], th_b[::-1]
# each body rim vertex goes to the head rim vertex nearest in angle (monotonic around the ring)
nh = len(h_loop)
dth = np.angle(np.exp(1j * (th_h[None, :] - th_b[:, None])))
match = np.argmin(np.abs(dth), axis=1)
delta = hv[h_loop][match] - co[b_loop]
log('seam offset (mean x, y, z mm):', (1000 * delta.mean(0)).round(1), ' rim radii head %.1f body %.1f mm' % (
    1000 * np.linalg.norm((hv[h_loop] - hc) - np.outer((hv[h_loop] - hc) @ axis_n, axis_n), axis=1).mean(),
    1000 * np.linalg.norm((co[b_loop] - hc) - np.outer((co[b_loop] - hc) @ axis_n, axis_n), axis=1).mean()))
log('seam gap before the weld: mean %.1f mm, max %.1f mm' % (1000 * np.linalg.norm(delta, axis=1).mean(), 1000 * np.linalg.norm(delta, axis=1).max()))
# fade the correction down the neck: diffuse it from the rim with the rim held
D_ = np.zeros_like(co)
D_[b_loop] = delta
fixed = np.zeros(len(co), bool)
fixed[b_loop] = True
D_ = diffuse(D_, opt('seam-fade', 160), fixed)
co = co + D_
co[b_loop] = hv[h_loop][match]
# iron out any fold the neck blend left on the trapezius and the nape (the rim stays on the head)
zone = smooth01((co[:, 2] - 1.36) / 0.05) * (1 - smooth01((np.abs(co[:, 0]) - 0.24) / 0.04))
zone[b_loop] = 0
co = relax(co, opt('neck-relax', 8), w=zone)
co[b_loop] = hv[h_loop][match]


# Tangent continuity at the seam: the neck leaves the head's rim along the head's own surface, not at
# an angle (which shows as a crease along the jaw line, like a mask's edge). Body vertices near the
# rim move toward the head's tangent plane at the nearest rim vertex, fully at the rim, fading out
# over --seam-tangent metres.
hN_rim = vnormals(hv, hf)[h_loop][match]
rim_p = co[b_loop].copy()
d_all = np.full(len(co), 1e9)
j_all = np.zeros(len(co), int)
for c0 in range(0, len(co), 4000):
    dd = np.linalg.norm(co[c0:c0 + 4000, None] - rim_p[None], axis=2)
    j_all[c0:c0 + 4000] = np.argmin(dd, 1)
    d_all[c0:c0 + 4000] = dd.min(1)
w_t = 1 - smooth01(d_all / opt('seam-tangent', 0.016))
w_t[b_loop] = 0
off_t = ((co - rim_p[j_all]) * hN_rim[j_all]).sum(1)
co = co - (w_t * off_t)[:, None] * hN_rim[j_all]
log('seam tangent: %d vertices moved, mean %.1f mm' % (int((w_t > 0.01).sum()), 1000 * float(np.abs(w_t * off_t)[w_t > 0.01].mean())))


# Repair creases: skin has no sharp edges, but where the fit pulled both sides of a thick MakeHuman
# shape toward a thinner anatomy (the top of the trapezius) the front and back surfaces can meet in
# a knife-edge crest, which shows as a thin flap on the shoulders' silhouette. Edges whose two
# triangles meet at a sharp angle, and a ring around them, are relaxed locally until none are left.
def face_n(P_):
    f_ = np.cross(P_[tri[:, 1]] - P_[tri[:, 0]], P_[tri[:, 2]] - P_[tri[:, 0]])
    return f_ / np.maximum(np.linalg.norm(f_, axis=1, keepdims=True), 1e-12)


_ek = np.sort(np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), axis=1)
_ef = np.tile(np.arange(len(tri)), 3)
_o = np.lexsort((_ek[:, 1], _ek[:, 0]))
_ek, _ef = _ek[_o], _ef[_o]
_same = np.all(_ek[1:] == _ek[:-1], axis=1)
pair_f = np.stack([_ef[:-1][_same], _ef[1:][_same]], 1)       # the two triangles of each inner edge
pair_e = _ek[:-1][_same]
n_sharp0 = None
for k_ in range(80):
    fnn = face_n(co)
    sharp = (fnn[pair_f[:, 0]] * fnn[pair_f[:, 1]]).sum(1) < 0.5
    if n_sharp0 is None:
        n_sharp0 = int(sharp.sum())
    if not sharp.any():
        break
    wv = np.zeros(len(co))
    wv[pair_e[sharp].ravel()] = 1.0
    wv = np.clip(diffuse(wv, 4) * 4, 0, 1)
    wv[b_loop] = 0
    co = relax(co, 2, lam=0.6, mu=0.0, w=wv)
log('creases: %d sharp edges before, %d after the repair (%d passes)' % (n_sharp0, int(sharp.sum()), k_))
# watertight: insert the head rim's in-between vertices into the body's rim triangles
pos_of = {int(b): int(m) for b, m in zip(b_loop, match)}
rim_set = set(int(b) for b in b_loop)
new_co = [co]
new_uv_rows = []
n0 = len(co)
extra = {}
tri_l = tri.tolist()
tuv_l = tuv.tolist()
out_tri, out_uv = [], []
for t, uvt in zip(tri_l, tuv_l):
    done_ = False
    for k in range(3):
        a, b, c = t[k], t[(k + 1) % 3], t[(k + 2) % 3]
        if a in rim_set and b in rim_set:
            ia, ib = pos_of[a], pos_of[b]
            # the head vertices strictly between ia and ib along the rim (the shorter way)
            fwd = (ib - ia) % nh
            back = (ia - ib) % nh
            mids = [(ia + s) % nh for s in range(1, fwd)] if fwd <= back else [(ia - s) % nh for s in range(1, back)]
            if not mids or len(mids) > 10:
                continue
            ua, ub, uc = uvt[k], uvt[(k + 1) % 3], uvt[(k + 2) % 3]
            chain_v = [a]
            chain_uv = [ua]
            for j, m in enumerate(mids):
                if m not in extra:
                    extra[m] = n0 + len(extra)
                chain_v.append(extra[m])
                f_ = (j + 1) / (len(mids) + 1)
                chain_uv.append([ua[0] + (ub[0] - ua[0]) * f_, ua[1] + (ub[1] - ua[1]) * f_])
            chain_v.append(b)
            chain_uv.append(ub)
            for j in range(len(chain_v) - 1):
                out_tri.append([chain_v[j], chain_v[j + 1], c])
                out_uv.append([chain_uv[j], chain_uv[j + 1], uc])
            done_ = True
            break
    if not done_:
        out_tri.append(t)
        out_uv.append(uvt)
ex_pos = np.zeros((len(extra), 3))
for m, vi in extra.items():
    ex_pos[vi - n0] = hv[h_loop[m]]
co = np.vstack([co, ex_pos])
tri = np.array(out_tri, np.int64)
tuv = np.array(out_uv)
log('welded: %d head rim vertices inserted' % len(extra))

# seam normals = the head's
hN = vnormals(hv, hf)
seam_idx = list(b_loop) + [vi for vi in extra.values()]
seam_head = [h_loop[pos_of[int(b)]] for b in b_loop] + [h_loop[m] for m in extra]
np.savez(os.path.join(OUT, 'body_seam.npz'), idx=np.array(seam_idx), normals=hN[np.array(seam_head)])


# ---------------------------------------------------------------- landmarks + output
def front_point(x, z, rx=0.03, rz=0.03):
    sel = np.nonzero((np.abs(co[:, 0] - x) < rx) & (np.abs(co[:, 2] - z) < rz) & (co[:, 1] < 0))[0]
    dd = (co[sel, 0] - x) ** 2 + (co[sel, 2] - z) ** 2
    near = sel[dd < np.percentile(dd, 25)]
    return co[near[np.argmin(co[near, 1])]]


nav = co[np.nonzero((np.abs(co[:, 0]) < 0.02) & (np.abs(co[:, 2] - 1.07) < 0.05) & (co[:, 1] < 0))[0]]
LM = {'navel': nav[np.argmax(nav[:, 1])].tolist() if len(nav) else [0, -0.1, 1.07]}
for sgn, nm in ((1, 'nipple_l'), (-1, 'nipple_r')):
    LM[nm] = front_point(sgn * 0.098, 1.292).tolist()
json.dump({k: [round(x, 5) for x in v] for k, v in LM.items()}, open(os.path.join(OUT, 'body_landmarks.json'), 'w'), indent=1)
with open(os.path.join(OUT, 'body_skin.obj'), 'w') as f:
    f.write('# BodyX athlete body skin (MakeHuman base mesh, CC0), posed and fitted to the anatomy\n')
    for p in co:
        f.write('v %.6f %.6f %.6f\n' % tuple(p))
    for t in tuv.reshape(-1, 2):
        f.write('vt %.6f %.6f\n' % tuple(t))
    for i, t in enumerate(tri):
        f.write('f %d/%d %d/%d %d/%d\n' % (t[0] + 1, 3 * i + 1, t[1] + 1, 3 * i + 2, t[2] + 1, 3 * i + 3))
log('wrote', os.path.join(OUT, 'body_skin.obj'), len(co), 'verts', len(tri), 'tris')
