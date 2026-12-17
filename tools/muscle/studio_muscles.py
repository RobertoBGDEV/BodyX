"""
Exact muscle regions on the studio body, taken from the atlas's real muscles.

The studio body (ai_surface.py) carries labels transferred from the clay build, whose muscles were
inflated for mass; inflation changes which muscle reaches the skin where (semitendinosus shrank, the
extensor digitorum longus and adductor magnus vanished from the surface). This puts the atlas itself
(Z-Anatomy / BodyParts3D, true shapes and layering) inside the studio body and labels each skin point
by the muscle that lies under it:

  1. pose      atlas points get the clay build's pose (pose.py: feet turned out, arms hanging, forearms turned
               in, fingers curled)
  2. match     every studio skin vertex finds its place on the clay skin through the registration
               (ai_surface.py registered/: the clay surface drawn onto the studio body, median 1.3 mm), so
               the projection runs in clay space where the posed atlas fits. (--space studio instead warps
               the atlas into the studio body per segment; it came out less symmetric and is kept for tests.)
  3. project   from every skin point in the region, a cone of rays goes inward: toward the bone axis in the
               thigh and shank (femur; tibia and fibula), against the smoothed normal elsewhere. The first
               muscle hit names the point. Deep muscles (layer 2+, DEEP) are skipped so a gap between two
               surface muscles is never given to what lies under them; bone and tendon name the point (bare
               skin) only when they are under 22 mm of tissue, otherwise the gap is filled from its
               neighbours; toes are bare. Thin fascia (iliotibial tract, retinacula, aponeuroses) is
               see-through, and the iliotibial tract keeps only the strip with no muscle close beneath it.
               Each vertex votes together with its mirror twin (the studio body is symmetric to 2 mm).
  4. clean     majority vote, small islands merged into their neighbours, then the borders snap to the
               sculpt's grooves (a random walker on concavity-weighted edges, within 25 mm of the border);
               the right side is the mirror of the left. Trunk labels the atlas would only reshuffle
               (aponeuroses over the abdomen and sacrum) keep their previous muscle.
  5. deep      (--deep) region muscles that do not reach the skin are carried into the studio body by
               the skin displacement field (smoothed over the clay skin, and symmetric) and kept 3 mm under
               the skin (deep.bxm), for an x-ray view.

Regions run one after the other, each starting from the last one's output (studio dir) and keeping its deep
meshes: --region lower (hips to toes), then --region trunk (chest, abdomen, back and neck, above y 1.02), then
--region arms (shoulders, arms and hands).
The lower pass ends the rectus abdominis at the pubic crest (`below_pubis`: the crease where the belly meets the
bulge between the thighs, or on a body with no bulge where the front profile bends inward most), and gives the skin
of the external anal sphincter (between the buttocks, where the rays reach on some bodies) to its neighbours
(`hidden`).
The trunk pass differs where the atlas and the living body differ:
  - rays go level, toward the spine and ribs at the point's height (axis rays); skin facing up keeps its normal
  - the external oblique's aponeurosis over the rectus abdominis, and the latissimus dorsi's (the thoracolumbar
    fascia) over the lumbar erector spinae, are seen through (`over`): a ray that enters one of these sheets,
    leaves it within 12 mm and meets the muscle beneath within 10 mm names that muscle
  - the pectoralis major's three heads are re-divided in the atlas's own frontal proportions (atlas_split):
    the atlas head meshes leave the clavicular head a sliver under the clavicle on a bigger chest
  - the neck (up to y 1.50 in front and 1.555 behind) is the clay neck, 2-4 cm outside the atlas muscles: gaps
    and hits on throat or head muscles are filled from neighbours; only skull and jaw hits keep 'head'
  - arm, leg and head meshes stay in the scene as blockers; their skin keeps its labels
  - the ribs, the costal cartilages and the scapula's lower part never name the skin (`covered`): the muscles over
    them on a living body fill it
  - no skin below the pubic crest carries the rectus abdominis or the pyramidalis (`below_pubis`): they end there
  - muscles left with under 60 skin vertices a side (scaleni, spinalis) are removed and drawn in x-ray only
The arms pass:
  - the upper arm and the forearm are labelled from cylinder charts (limb_charts): each skin point takes the
    atlas muscle first met from outside at the same height along the bone and the same angle around the limb.
    Rays from the clay skin cannot do it there: the clay's forearm back lies inside the atlas extensors and
    its inner upper arm is fused to the chest. Heights are matched by the extent of the skin nearest each
    segment's bones, angles are measured round circles fitted to each cross-section (the studio skin's, the
    atlas muscles' outer surface), and the studio's own inner upper arm (skin facing out from the arm, below
    the armpit) is charted too, since its clay place lies on the chest
  - the shoulder cap and the scapula (the cuff), the elbow point and the hand keep the projection, with rays
    toward the humerus and forearm bone axes; in the hand the forearm muscles are tendons (bone), and the skin
    of the fingers is bone
  - deep arm muscles (DEEP_ARM: the cuff under the trapezius, coracobrachialis, the deep flexors and extensors,
    the small muscles of the palm) are x-ray meshes; muscles under 40 skin vertices a side are too

  python studio_muscles.py -- <atlas dir> <clay ref dir> <registered dir> <studio dir> <out dir>
        [--region lower|trunk|arms] [--deep] [--no-snap] [--band 0.025] [--space clay|studio]

  atlas dir       Assets/Anatomy (body.bxm, catalog.json)
  clay ref dir    the posed clay surface the studio body was registered from (surface.bxm)
  registered dir  ai_surface.py's <out>/registered (the clay surface drawn onto the studio body)
  studio dir      ai_surface.py's <out>: the studio surface with the labels carried from the clay build (not
                  Assets/ClayStudio, which already holds this script's output; the same inputs give the
                  same labels byte for byte); for a later region, the earlier region's out dir
  out dir         surface.bxm + surface_labels.{json,bin} (the region relabelled), studio_muscles.json
                  (per-muscle figures), deep.bxm + deep.json with --deep
"""
import sys
import os
import json
import time
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'anatomy-pipeline'))
sys.path.insert(0, HERE)
import bxm_py  # noqa: E402
from pose import Rig, LEG_GROUPS, ARM_BONES as pose_arm_bones, HAND_BONES  # noqa: E402

T0 = time.time()


def log(*a):
    print('[%6.1fs]' % (time.time() - T0), *a, flush=True)


ARM_GROUPS = {'forearms', 'hands', 'biceps', 'triceps', 'shoulders', 'rotator_cuff'}
ARM_BONES = ('humerus', 'radius', 'ulna', 'hand', 'metacarp', 'capitate', 'hamate', 'lunate', 'pisiform',
             'scaphoid', 'trapezi', 'triquetrum', 'scapula', 'clavicle')
SEGMENTS = {
    'pelvis': ('hip_bone', 'sacrum', 'coccyx', 'lumbar_vertebra', 'fifth_lumbar', 'fourth_lumbar'),
    'thigh': ('femur', 'patella'),
    'shank': ('tibia', 'fibula'),
    'foot': ('talus', 'calcaneus', 'navicular', 'cuboid', 'cuneiform', 'metatarsal', 'finger_of_foot',
             'sesamoid_bones_of_foot'),
    'trunk': ('rib', 'costal_cartilage', 'thoracic_vertebra', 'sternum', 'xiphoid', 'manubrium'),
}
# smoothing steps for the skin displacement that carries the deep muscles inside (a spread of about 2 cm on the
# clay mesh, whose edges are 3 mm)
FIELD_SMOOTH = 100
# thin sheets the rays pass through (the muscle under them names the skin)
SEE_THROUGH = ('iliotibial_tract', 'retinaculum', 'aponeurosis', 'transverse_metatarsal_ligament',
               'inguinal_ligament', 'thoracolumbar_fascia', 'linea_alba', 'tendon_of_extensor_digitorum_longus',
               'iliopectineal_arch', 'tendinous_arch')
# atlas muscles marked layer 1 that lie under others on a living leg (tibialis posterior, plantaris: under
# the calf; the deep layers of the sole): shown only in the x-ray view, never as a skin region
DEEP = ('tibialis_posterior', 'plantaris', 'popliteus', 'lumbrical', 'quadratus_plantae', 'plantar_interossei',
        'adductor_hallucis', 'lateral_head_of_flexor_hallucis_brevis', 'opponens_digiti_minimi')
SUBCUTANEOUS = 0.022   # a bone this close under the (clay) skin shows through it
TRUNK_GROUPS = {'chest', 'abs', 'obliques', 'deep_core', 'lats', 'lower_back', 'upper_back', 'serratus', 'traps',
                'breathing', 'neck'}
# trunk muscles that never reach the skin of a living body: under the big sheets (pectoralis major, trapezius,
# latissimus, external oblique), inside the chest and abdomen, deep in the grooves beside the spine, or deep in
# the neck. The other trunk muscles of layer 1 and 2 may name the skin where nothing covers them (the rectus
# abdominis under its sheath, teres major, the erector columns under the thoracolumbar fascia, the scalenes and
# omohyoid in the triangle behind the collarbone).
DEEP_TRUNK = ('pectoralis_minor', 'subclavius', 'rhomboid', 'serratus_posterior', 'intercostal', 'levatores',
              'transversus_thoracis', 'diaphragm', 'transversus_abdominis', 'quadratus_lumborum',
              'internal_abdominal_oblique', 'pyramidalis', 'multifidus', 'rotatores', 'interspinales',
              'intertransversarii', 'semispinalis', 'longissimus_capitis', 'longissimus_colli', 'spinalis_capitis',
              'spinalis_colli', 'iliocostalis_colli', 'splenius_colli', 'longus_capitis', 'longus_colli',
              'rectus_anterior_capitis', 'rectus_lateralis_capitis', 'obliquus_inferior_capitis',
              'obliquus_superior_capitis', 'rectus_posterior', 'digastric', 'mylohyoid', 'stylohyoid', 'geniohyoid',
              'thyrohyoid', 'sternothyroid')
# the skull and jaw: a ray from the neck that reaches them left the neck (the skin keeps its head label)
HEAD_BONES = ('frontal_bone', 'parietal_bone', 'occipital_bone', 'temporal_bone', 'sphenoid_bone', 'ethmoid_bone',
              'zygomatic_bone', 'maxilla', 'mandible', 'nasal', 'vomer', 'lacrimal_bone', 'palatine_bone', 'concha',
              'incus', 'malleus', 'stapes', 'canine', 'molar', 'premola', 'inciso', 'alar_cartilage')
# arm muscles that lie under others on a living arm: the cuff muscles under the trapezius and deltoid and in front
# of the scapula, coracobrachialis in the armpit, the deep forearm layer (under the superficial flexors and
# extensors: the outcropping thumb muscles on the back of the forearm may still name the skin), and the deep
# layers of the palm
DEEP_ARM = ('subscapularis', 'supraspinatus', 'coracobrachialis', 'deep_head_of_pronator_teres', 'flexor_digitorum_profundus',
            'flexor_pollicis_longus', 'supinator', 'ulnar_head_of_extensor_carpi_ulnaris', 'pronator_quadratus',
            'extensor_indicis', 'deep_head_of_flexor_pollicis_brevis', 'adductor_pollicis', 'opponens',
            'flexor_digiti_minimi', 'lumbrical', 'palmar_interossei')
REGIONS = {
    # skin to relabel: below the iliac crest (y in the pack frame) or already labelled with a leg group
    'lower': dict(y_max=1.02, groups=LEG_GROUPS, max_layer=1, deep=DEEP, sheets=SEE_THROUGH,
                  # the rectus abdominis and the pyramidalis end at the pubic crest (the top of the pubic
                  # symphysis; on the sculpt, the crease where the belly meets the bulge between the thighs): skin
                  # below it that carries one of them (the bulge, labelled from the abdomen above before any pass)
                  # has no muscle under it and is bare
                  below_pubis=('rectus_abdominis', 'pyramidalis'),
                  # the external anal sphincter lies between the buttocks; on a body whose crotch the rays reach (the
                  # woman's) it takes the skin there, which no chart colours: that skin goes to its neighbours, and
                  # the sphincter is drawn in the x-ray view as on the other bodies
                  hidden=('external_anal_sphincter',)),
    # skin labelled with a trunk group, bare skin over the trunk's bones, and the neck (the head label reaches
    # down to the collarbones on the clay and studio bodies): below a line from the chin (y 1.50, the mandible's
    # lower border) to the base of the skull (y 1.555, the occipital bone's lowest point). The arms and legs keep
    # their labels: a ray that reaches one of their muscles leaves the skin as it was.
    'trunk': dict(y_min=1.02, groups=TRUNK_GROUPS, max_layer=2, deep=DEEP_TRUNK, sheets=SEE_THROUGH + ('platysma',),
                  neck=(1.50, 1.555), keep_others=True, axis=True, min_skin=60,
                  # bones that lie under muscle on a living body: the ribs and their cartilages (under the
                  # pectoralis major, rectus abdominis, external oblique, serratus and latissimus) and the lower
                  # 45% of the scapula (the latissimus and teres major wrap its lower angle, the infraspinatus
                  # fills its blade; only its spine and the acromion lie under the skin). The studio's lean waist
                  # and back bring the atlas's 8th-9th cartilages and the scapula's lower angle 5-14 mm under the
                  # skin, which left a bare notch in the oblique. A ray that finds one of them, or skin whose
                  # nearest bone is one, is never bare: over a rib the muscles around fill it ('fill'); over the
                  # scapula the skin keeps its label ('keep'), so the arms pass still shares it among the cuff
                  # muscles. (name, fraction of the bone's height from below, mode)
                  covered=(('_rib_', 1.0, 'fill'), ('scapula', 0.45, 'keep')),
                  # the atlas draws the external oblique's aponeurosis over the whole rectus abdominis (the front
                  # of the rectus sheath) and the latissimus' over the lumbar erector spinae (the thoracolumbar
                  # fascia), as thick as their muscle: the muscle under them names the skin; for the latissimus
                  # only below T12 (y 1.15), higher up its fibres are muscle over the erectors
                  over=(('external_abdominal_oblique', ('rectus_abdominis',), 9.9),
                        ('latissimus_dorsi', ('iliocostalis', 'longissimus', 'spinalis'), 1.15)),
                  # the parts of pectoralis major keep the atlas's front-view proportions (atlas_split)
                  split=((('clavicular_head_of_pectoralis_major_muscle', 'sternocostal_head_of_pectoralis_major_muscle',
                           'abdominal_part_of_pectoralis_major_muscle'), (0, 0, -1)),),
                  # as in the lower pass: this pass relabels all trunk-labelled skin, the groin's included
                  below_pubis=('rectus_abdominis', 'pyramidalis')),
    # skin labelled with an arm group, and bare skin whose nearest bone is an arm bone (elbow, wrist, knuckles).
    # Rays aim at the humerus and the radius-ulna pair (arm_directions); the fingers carry tendons only; the
    # trunk keeps its labels (a ray that reaches a trunk muscle leaves the skin as it was)
    'arms': dict(groups=ARM_GROUPS, max_layer=1, deep=DEEP_ARM,
                 sheets=SEE_THROUGH + ('fibrous_sheath', 'transverse_metacarpal_ligament'),
                 arms=True, keep_others=True, min_skin=40),
}


def neck_line(X, front, back):
    """The neck's top edge at each point: the chin's height in front (z > 0), the skull base's behind
    (z < -0.03), blended between."""
    t = np.clip(-X[:, 2] / 0.03, 0, 1)
    return front + t * (back - front)


# ---- mesh helpers ---------------------------------------------------------------------------------------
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


def read_surface(d):
    _, M = bxm_py.read(os.path.join(d, 'surface.bxm'))
    s = M['body_surface']
    return s['positions'].astype(np.float64), s['indices'].reshape(-1, 3).astype(np.int64)


def kabsch(X, Y, w=None):
    """Rigid R, t minimising sum w |R x + t - y|^2."""
    w = np.ones(len(X)) if w is None else w
    w = w / w.sum()
    cx, cy = w @ X, w @ Y
    H = (X - cx).T @ ((Y - cy) * w[:, None])
    U, _, Vt = np.linalg.svd(H)
    D = np.diag([1, 1, np.sign(np.linalg.det(Vt.T @ U.T))])
    R = Vt.T @ D @ U.T
    return R, cy - R @ cx


# ---- 1-2: pose and warp ---------------------------------------------------------------------------------
class Warp:
    """Clay space -> studio space: per-segment rigid moves blended by bone distance, plus the residual
    surface displacement faded from the skin to the bone."""

    def __init__(self, bones, P, R, fit, sigma=0.012):
        self.sigma = sigma
        self.trees, self.names = [], []
        for seg, keys in SEGMENTS.items():
            for sd in (('l', 'r') if seg in ('thigh', 'shank', 'foot') else ('',)):
                pts = [B for k, B in bones.items() if any(b in k for b in keys) and
                       (not sd or k.endswith('_' + sd))]
                if seg in ('pelvis', 'trunk'):
                    pts = [B for k, B in bones.items() if any(b in k for b in keys)]
                if not pts:
                    continue
                self.trees.append(cKDTree(np.vstack(pts)[::2]))
                self.names.append(seg + ('_' + sd if sd else ''))
        self.bone_tree = cKDTree(np.vstack([t.data for t in self.trees]))
        # surface correspondences: the clay surface P and where the registration put it on the studio body
        W = self.weights(P)
        self.moves = []
        for s, name in enumerate(self.names):
            sel = (W[:, s] > 0.9) & fit
            Rm, t = kabsch(P[sel], R[sel])
            self.moves.append((Rm, t))
            ang = np.degrees(np.arccos(np.clip((np.trace(Rm) - 1) / 2, -1, 1)))
            log('  segment %-8s %6d surface points, turn %4.1f deg, move %s mm'
                % (name, sel.sum(), ang, np.round((Rm @ P[sel].mean(0) + t - P[sel].mean(0)) * 1e3)))
        self.P = P
        self.res = R - self.rigid(P, W)
        self.surf = cKDTree(P)
        log('  residual after the segment moves: median %.1f mm, 95%% %.1f mm'
            % tuple(np.percentile(np.linalg.norm(self.res, axis=1), [50, 95]) * 1e3))

    def weights(self, X):
        D = np.stack([t.query(X)[0] for t in self.trees], 1)
        W = np.exp(-(D - D.min(1, keepdims=True)) / self.sigma)
        return W / W.sum(1, keepdims=True)

    def rigid(self, X, W=None):
        W = self.weights(X) if W is None else W
        out = np.zeros_like(X)
        for s, (Rm, t) in enumerate(self.moves):
            out += W[:, s:s + 1] * (X @ Rm.T + t)
        return out

    def __call__(self, X, k=16):
        X = np.asarray(X, float)
        d, j = self.surf.query(X, k=k)
        w = 1.0 / (d + 0.002) ** 2
        w /= w.sum(1, keepdims=True)
        res = np.einsum('ik,ikj->ij', w, self.res[j])
        db, _ = self.bone_tree.query(X)
        f = db / (db + d[:, 0] + 1e-9)              # 1 at the skin, 0 at the bone
        return self.rigid(X) + f[:, None] * res


# ---- 3: projection ---------------------------------------------------------------------------------------
def cone(n, deg, k):
    """k unit directions at angle deg around each row of n (plus n itself first)."""
    a = np.where(np.abs(n[:, :1]) < 0.9, np.array([[1.0, 0, 0]]), np.array([[0, 1.0, 0]]))
    u = np.cross(n, a)
    u /= np.linalg.norm(u, axis=1, keepdims=True)
    v = np.cross(n, u)
    out = [n]
    s, c = np.sin(np.radians(deg)), np.cos(np.radians(deg))
    for i in range(k):
        phi = 2 * np.pi * i / k
        out.append(c * n + s * (np.cos(phi) * u + np.sin(phi) * v))
    return out


def project(O, D0, sel, meshes, depth=0.12, spread=9.0, nring=6, over=()):
    """Rays from O[sel] along D0[sel] (inward unit directions) and a cone around them; returns per vertex
    the voted structure index (-1: nothing hit), the first hit's depth and the iliotibial-style sheet hit.
    meshes: list of (id, P, T, kind), kind 'muscle' | 'block' (bone, tendon) | 'sheet'.
    over: (sheet, under, y_max) rules for muscles whose atlas mesh carries their flat tendon (aponeurosis): a ray
    that enters `sheet` below height y_max, leaves it within 12 mm and meets one of `under` within 10 mm more
    names that muscle."""
    import bpy  # noqa: F401  (loads mathutils)
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector

    def bvh(items):
        Ps, Ts, owner, off = [], [], [], 0
        for i, (_, P, T, _) in items:
            Ps.append(P)
            Ts.append(T + off)
            owner.append(np.full(len(T), i))
            off += len(P)
        P, T = np.vstack(Ps), np.vstack(Ts)
        return BVHTree.FromPolygons(P.tolist(), T.tolist(), epsilon=0.0), np.concatenate(owner)

    solid = [(i, m) for i, m in enumerate(meshes) if m[3] in ('muscle', 'block')]
    sheet = [(i, m) for i, m in enumerate(meshes) if m[3] == 'sheet']
    tree, owner = bvh(solid)
    through = {}
    for sk, under, ymax in over:
        us = {i for i, m in solid if any(u in m[0] for u in under)}
        for i, m in solid:
            if sk in m[0]:
                through[i] = (us, ymax)

    def under_sheet(m, loc, dv):
        us, ymax = through[m]
        if loc[1] >= ymax:
            return m
        l2, _, f2, _ = tree.ray_cast(loc + dv * 1e-5, dv, 0.012)
        if f2 is None or owner[f2] != m:
            return m
        l3, _, f3, _ = tree.ray_cast(l2 + dv * 1e-5, dv, 0.010)
        return owner[f3] if f3 is not None and owner[f3] in us else m
    stree, sowner = bvh(sheet) if sheet else (None, None)
    idx = np.nonzero(sel)[0]
    dirs = cone(D0[idx], spread, nring)
    K = len(meshes)
    votes = np.zeros((len(idx), K + 1), np.float32)          # last column: nothing hit
    first = np.full(len(idx), np.inf)
    sheet_hit = np.full(len(idx), -1)
    sheet_d = np.full(len(idx), np.inf)
    O = O[idx]
    for r, D in enumerate(dirs):
        wgt = 2.0 if r == 0 else 1.0
        for a in range(len(idx)):
            o, dv = Vector(O[a]), Vector(D[a])
            loc, _, fi, dist = tree.ray_cast(o, dv, depth)
            if fi is None:
                votes[a, K] += wgt
                continue
            m = owner[fi]
            if m in through:
                m = under_sheet(m, loc, dv)
            votes[a, m] += wgt
            if r == 0:
                first[a] = dist
                if stree is not None:
                    sl, _, sf, sd = stree.ray_cast(o, dv, depth)
                    if sf is not None:
                        sheet_hit[a], sheet_d[a] = sowner[sf], sd
    return idx, votes, first, sheet_hit, sheet_d


def axis_of(P, lo=0.08, hi=0.88):
    """The long axis of a bone (or bone pair) as a segment between fractions lo..hi of its length."""
    c = P.mean(0)
    u = np.linalg.svd(P - c, full_matrices=False)[2][0]
    t = (P - c) @ u
    t0, t1 = t.min(), t.max()
    return c + u * (t0 + lo * (t1 - t0)), c + u * (t0 + hi * (t1 - t0))


def closest_on_segment(X, a, b):
    ab = b - a
    t = np.clip((X - a) @ ab / (ab @ ab), 0, 1)
    return a + t[:, None] * ab


def inward_directions(O, N, bones, sigma=0.015):
    """Inward ray directions: in the thigh and the shank, toward the bone axis (femur; tibia with fibula),
    so every muscle keeps its share of the limb's circumference however far the skin lies from it (the
    built body is much bigger than the atlas); elsewhere against the skin normal."""
    segs = {}
    for sd in ('l', 'r'):
        fem = np.vstack([bones['femur_' + sd]])
        shk = np.vstack([bones['tibia_' + sd], bones['fibula_' + sd]])
        segs['thigh_' + sd] = (fem, axis_of(fem, 0.12, 0.90))
        segs['shank_' + sd] = (shk, axis_of(shk, 0.10, 0.90))
        segs['foot_' + sd] = (np.vstack([B for k, B in bones.items() if k.endswith('_' + sd) and any(
            f in k for f in SEGMENTS['foot'])]), None)
    segs['pelvis'] = (np.vstack([B for k, B in bones.items() if any(f in k for f in SEGMENTS['pelvis'])]), None)
    names = list(segs)
    Dist = np.stack([cKDTree(segs[k][0][::2]).query(O)[0] for k in names], 1)
    W = np.exp(-(Dist - Dist.min(1, keepdims=True)) / sigma)
    W /= W.sum(1, keepdims=True)
    D = np.zeros_like(O)
    for s, k in enumerate(names):
        ax = segs[k][1]
        if ax is None:
            d = -N
        else:
            d = closest_on_segment(O, *ax) - O
            d /= np.linalg.norm(d, axis=1, keepdims=True) + 1e-12
        D += W[:, s:s + 1] * d
    return D / (np.linalg.norm(D, axis=1, keepdims=True) + 1e-12)


def atlas_split(L, Q, meshes, parts, view, label_of, region, nbin=16, step=0.002):
    """Within the skin a muscle's parts cover together on the left side (`region`), each point takes the part
    the atlas shows at the same place in a projection along `view`: positions are measured across the group
    (u, 0..1) and, in each of `nbin` columns, up the group (t, 0..1), so the parts keep the atlas's proportions
    however unevenly the built body grew them (the inflated chest gave the clavicular head of pectoralis major
    half its share). Other muscles in front of the parts hide them, as on the atlas."""
    import bpy  # noqa: F401
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    pid = [i for i, m in enumerate(meshes) if any(m[0] == p + '_l' for p in parts)]
    occ = [i for i, m in enumerate(meshes) if m[3] in ('muscle', 'block') or i in pid]
    Ps, Ts, owner, off = [], [], [], 0
    for i in occ:
        Ps.append(meshes[i][1])
        Ts.append(meshes[i][2] + off)
        owner.append(np.full(len(meshes[i][2]), i))
        off += len(meshes[i][1])
    tree = BVHTree.FromPolygons(np.vstack(Ps).tolist(), np.vstack(Ts).tolist(), epsilon=0.0)
    owner = np.concatenate(owner)
    view = np.asarray(view, float)
    ax = [a for a in range(3) if view[a] == 0]                 # the projection plane's axes (across, up)
    Pp = np.vstack([meshes[i][1] for i in pid])
    lo, hi = Pp.min(0), Pp.max(0)
    start = (hi if view.sum() < 0 else lo) - view * 0.3
    hits = []
    for a in np.arange(lo[ax[0]], hi[ax[0]], step):
        for b in np.arange(lo[ax[1]], hi[ax[1]], step):
            o = start.copy()
            o[ax[0]], o[ax[1]] = a, b
            _, _, fi, _ = tree.ray_cast(Vector(o), Vector(view), 1.0)
            if fi is not None and owner[fi] in pid:
                hits.append((a, b, owner[fi]))
    H = np.array(hits)

    def normalise(U, V):
        u = (U - np.percentile(U, 1)) / (np.percentile(U, 99) - np.percentile(U, 1))
        cb = np.clip((u * nbin).astype(int), 0, nbin - 1)
        t = np.zeros(len(V))
        for c in range(nbin):
            m = cb == c
            if m.sum() > 3:
                v0, v1 = np.percentile(V[m], [1, 99])
                t[m] = (V[m] - v0) / max(v1 - v0, 1e-6)
        return np.stack([np.clip(u, 0, 1), np.clip(t, 0, 1)], 1)
    A_ = normalise(H[:, 0], H[:, 1])
    idx = np.nonzero(region)[0]
    S_ = normalise(Q[idx, ax[0]], Q[idx, ax[1]])
    _, j = cKDTree(A_).query(S_, k=7)
    own = H[j, 2].astype(int)
    out = L.copy()
    for r, v in enumerate(idx):
        vals, cnts = np.unique(own[r], return_counts=True)
        out[v] = label_of(meshes[vals[cnts.argmax()]][0])
    share = {meshes[i][0]: round(float((H[:, 2] == i).mean()), 3) for i in pid}
    got = {meshes[i][0]: round(float(np.mean([out[v] == label_of(meshes[i][0]) for v in idx])), 3) for i in pid}
    log('split %s: atlas view shares %s; skin shares now %s' % ('/'.join(parts), share, got))
    return out


def arm_directions(O, N, bones, sigma=0.015):
    """Inward ray directions for the arm, as inward_directions does for the leg: toward the humerus in the
    upper arm and the radius-ulna pair in the forearm, so each muscle keeps its share of the limb's
    circumference on the much bigger studio arm; the hand and the shoulder girdle (scapula, clavicle) and the
    trunk use the skin normal."""
    segs = {}
    for sd in ('l', 'r'):
        hum = bones['humerus_' + sd]
        fa = np.vstack([bones['radius_' + sd], bones['ulna_' + sd]])
        segs['upper_arm_' + sd] = (hum, axis_of(hum, 0.10, 0.90))
        segs['forearm_' + sd] = (fa, axis_of(fa, 0.08, 0.92))
        segs['hand_' + sd] = (np.vstack([B for k, B in bones.items() if k.endswith('_' + sd) and
                                         any(h in k for h in HAND_BONES)]), None)
        segs['girdle_' + sd] = (np.vstack([bones['scapula_' + sd], bones['clavicle_' + sd]]), None)
    segs['trunk'] = (np.vstack([B for k, B in bones.items() if any(b in k for b in SEGMENTS['trunk'])]), None)
    names = list(segs)
    Dist = np.stack([cKDTree(segs[k][0][::2]).query(O)[0] for k in names], 1)
    W = np.exp(-(Dist - Dist.min(1, keepdims=True)) / sigma)
    W /= W.sum(1, keepdims=True)
    D = np.zeros_like(O)
    for s_, k in enumerate(names):
        ax = segs[k][1]
        if ax is None:
            d = -N
        else:
            d = closest_on_segment(O, *ax) - O
            d /= np.linalg.norm(d, axis=1, keepdims=True) + 1e-12
        D += W[:, s_:s_ + 1] * d
    return D / (np.linalg.norm(D, axis=1, keepdims=True) + 1e-12)


def umeyama(X, Y):
    """Similarity s, R, t minimising |s R x + t - y|^2."""
    cx, cy = X.mean(0), Y.mean(0)
    A, B = X - cx, Y - cy
    U, S_, Vt = np.linalg.svd(B.T @ A / len(X))
    D = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))])
    Rm = U @ D @ Vt
    s = np.trace(np.diag(S_) @ D) / (A ** 2).sum(1).mean()
    return s, Rm, cy - s * Rm @ cx


def ring_centre(X2):
    """Centre of a cross-section's outline from its 2D points: a least-squares circle, refitted without the points
    far off it (a fold of skin, the armpit), so uneven sampling round the outline does not pull it aside."""
    keep = np.ones(len(X2), bool)
    c = X2.mean(0)
    for _ in range(3):
        x, y = X2[keep, 0], X2[keep, 1]
        A = np.column_stack([2 * x, 2 * y, np.ones(keep.sum())])
        sol = np.linalg.lstsq(A, x * x + y * y, rcond=None)[0]
        c = sol[:2]
        rad = np.sqrt(max(sol[2] + c @ c, 1e-12))
        d = np.abs(np.linalg.norm(X2 - c, axis=1) - rad)
        keep = d < max(2.5 * np.median(d[keep]), 0.004)
        if keep.sum() < 12:
            break
    return c, rad


def limb_charts(meshes, group, pbones, P, R, clay_arm, Q, NQ, O, sel, nt=160, nth=180, reach=0.2, free=0.72):
    """Cylinder charts for the upper arm and the forearm. On the clay arm the back of the forearm lies 1-2 cm from
    the bones (inside the atlas's extensors) and the inner upper arm is fused to the chest wall, so rays from the
    clay skin cannot name those muscles. Instead each studio skin point gets a height along the segment and an angle
    around it, and takes the arm structure the atlas shows first from outside at the same height and angle (rays
    toward the bone axis, with only that arm's muscles, tendons and bones), so every muscle keeps the atlas's share
    of the limb's circumference.
      - which points: a studio point belongs to a segment where its place on the clay skin (O) lies nearest that
        segment's bones; over the scapula, at the shoulder top and in the hand the projection stands. The clay's
        inner upper arm is fused to its chest, so there the studio's own arm is used too: skin facing out from the
        arm's centre within its outline, below the armpit (bone height < free).
      - height: the segment's studio points span the same stretch of the limb as the clay points nearest those
        bones, so their extent along the studio arm is mapped linearly onto the clay's.
      - angle: around the centre of each cross-section, the studio skin's for the studio and the atlas muscles'
        outer surface for the atlas (the built arm is much thicker than the atlas's and its bones sit elsewhere in
        it), in the bone frame turned onto the studio arm by a rotation fitted to the clay skin and its registered
        place.
    Returns {studio vertex: mesh index or -1}, and log lines."""
    import bpy  # noqa: F401
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    out, notes = {}, []
    ths = np.radians(np.arange(nth) * 360.0 / nth)
    for sd in ('l', 'r'):
        part = [i for i, m in enumerate(meshes) if m[0].endswith('_' + sd) and (
                (m[3] == 'muscle' and group.get(m[0]) in ARM_GROUPS) or
                (m[3] == 'block' and any(b in m[0] for b in pose_arm_bones)))]
        Ps, Ts, own, off = [], [], [], 0
        for i in part:
            Ps.append(meshes[i][1])
            Ts.append(meshes[i][2] + off)
            own.append(np.full(len(meshes[i][2]), i))
            off += len(meshes[i][1])
        tree = BVHTree.FromPolygons(np.vstack(Ps).tolist(), np.vstack(Ts).tolist(), epsilon=0.0)
        own = np.concatenate(own)
        side_bones = [k for k in pbones if k.endswith('_' + sd) or k[-2:] not in ('_l', '_r')]
        nb = cKDTree(np.vstack([pbones[k][::2] for k in side_bones]))
        nb_of = np.concatenate([np.full(len(pbones[k][::2]), i) for i, k in enumerate(side_bones)])
        names = np.array(side_bones, object)
        near_c = names[nb_of[nb.query(P)[1]]]                      # clay skin: nearest bone
        idx = np.nonzero(sel & ((Q[:, 0] > MIRROR_X) == (sd == 'l')))[0]
        near = names[nb_of[nb.query(O[idx])[1]]]                  # studio skin: nearest bone at its clay place
        pick = np.full(len(idx), -2)
        for name, keys in (('upper arm', ('humerus_' + sd,)), ('forearm', ('radius_' + sd, 'ulna_' + sd))):
            B = np.vstack([pbones[k] for k in keys])
            a, b = axis_of(B, 0.0, 1.0)
            prox = pbones['humerus_' + sd].mean(0) if name == 'forearm' else pbones['scapula_' + sd].mean(0)
            if np.linalg.norm(a - prox) < np.linalg.norm(b - prox):
                a, b = b, a                                       # t runs from the far end (0) to the near end (1)
            ln = np.linalg.norm(b - a)
            u = (b - a) / ln
            ref = pbones['radius_' + sd].mean(0) - pbones['ulna_' + sd].mean(0) if name == 'forearm' else np.array([0, 0, 1.0])
            e1 = ref - (ref @ u) * u
            e1 /= np.linalg.norm(e1)
            e2 = np.cross(u, e1)
            # the atlas table: first structure from outside at each height and angle, re-measured around the
            # centre of the outer surface those first hits draw
            lab = np.full((nt, nth), -1, np.int64)
            for ti, t in enumerate(np.linspace(0, 1, nt)):
                c = a + t * (b - a)
                hit, who = [], []
                for th in ths:
                    r = np.cos(th) * e1 + np.sin(th) * e2
                    loc, _, f, _ = tree.ray_cast(Vector(c + reach * r), Vector(-r), reach)
                    if f is not None:
                        hit.append(np.array(loc) - c)
                        who.append(own[f])
                if len(hit) < nth // 2:
                    continue
                hit = np.array(hit)
                h2 = np.column_stack([hit @ e1, hit @ e2])
                h2 -= ring_centre(h2)[0]
                ang = np.arctan2(h2[:, 1], h2[:, 0]) % (2 * np.pi)
                gap = np.abs((ths[:, None] - ang[None, :] + np.pi) % (2 * np.pi) - np.pi)
                lab[ti] = np.array(who)[gap.argmin(1)]
            # the segment on the clay and on the studio: the points nearest its bones
            fit = clay_arm & np.isin(near_c, keys)
            s_, Rm, t0 = umeyama(P[fit], R[fit])
            tc = (P[fit] - a) @ u / ln
            c_lo, c_hi = np.percentile(tc, [1, 99])
            mine = np.isin(near, keys)
            if mine.sum() < 50:
                continue
            u2, f1, f2 = Rm @ u, Rm @ e1, Rm @ e2
            X = Q[idx[mine]]
            q = X @ u2
            q_lo, q_hi = np.percentile(q, [1, 99])
            t = c_lo + (q - q_lo) / (q_hi - q_lo) * (c_hi - c_lo)
            # the studio cross-sections' centres (circles fitted to the outline), smoothed along the segment
            X2 = np.column_stack([X @ f1, X @ f2])
            bins = np.clip(((t - c_lo) / (c_hi - c_lo) * 30).astype(int), 0, 29)
            cen = np.array([np.r_[ring_centre(X2[bins == k_])] if (bins == k_).sum() > 30 else np.full(3, np.nan)
                            for k_ in range(30)])
            okc = ~np.isnan(cen[:, 0])
            mid = c_lo + (np.arange(30) + 0.5) / 30 * (c_hi - c_lo)
            cen = np.array([np.interp(mid, mid[okc], cen[okc, k_]) for k_ in range(3)]).T
            for _ in range(3):
                cen[1:-1] = 0.25 * cen[:-2] + 0.5 * cen[1:-1] + 0.25 * cen[2:]
            # the studio's own arm where the clay's is fused to the chest: skin of this side at the segment's
            # heights, facing out from the arm's centre, inside its outline, not taken by another segment
            extra = np.zeros(0, int)
            if name == 'upper arm':
                cand = np.nonzero(((Q[:, 0] > MIRROR_X) == (sd == 'l')) & ~np.isin(np.arange(len(Q)), idx[mine]))[0]
                tq = c_lo + (Q[cand] @ u2 - q_lo) / (q_hi - q_lo) * (c_hi - c_lo)
                inb = (tq > c_lo) & (tq < min(c_hi, free))
                cand, tq = cand[inb], tq[inb]
                C2 = np.array([np.interp(tq, mid, cen[:, k_]) for k_ in range(3)]).T
                Y2 = np.column_stack([Q[cand] @ f1, Q[cand] @ f2]) - C2[:, :2]
                rr = np.linalg.norm(Y2, axis=1)
                N2 = np.column_stack([NQ[cand] @ f1, NQ[cand] @ f2])
                outw = (N2 * Y2).sum(1) / (rr + 1e-9)
                nc = names[nb_of[nb.query(O[cand])[1]]]
                other = np.array([any(b in k_ for b in ('radius', 'ulna') + HAND_BONES) for k_ in nc], bool)
                extra = cand[(rr < 1.3 * C2[:, 2]) & (outw > 0.3) & ~other]
                mine_t = np.r_[t, c_lo + (Q[extra] @ u2 - q_lo) / (q_hi - q_lo) * (c_hi - c_lo)]
                X2 = np.r_[X2, np.column_stack([Q[extra] @ f1, Q[extra] @ f2])]
                X = np.r_[X, Q[extra]]
                t = mine_t
            D2 = X2 - np.array([np.interp(t, mid, cen[:, k_]) for k_ in range(2)]).T
            D = D2[:, :1] * f1 + D2[:, 1:] * f2
            th = np.arctan2(D2[:, 1], D2[:, 0]) % (2 * np.pi)
            ti = np.clip(np.round(t * (nt - 1)).astype(int), 0, nt - 1)
            hi = np.round(th / (2 * np.pi / nth)).astype(int) % nth
            pick[mine] = lab[ti[:mine.sum()], hi[:mine.sum()]]
            for v, ti_, hi_ in zip(extra, ti[mine.sum():], hi[mine.sum():]):
                out[v] = lab[ti_, hi_]
            if sd == 'l':
                notes.append('%s: %d studio skin points (+%d of the studio\'s own arm) over %.0f mm of the studio arm '
                             '(clay %.0f mm), radius %.0f mm (fit on %d clay points)'
                             % (name, mine.sum(), len(extra), (q_hi - q_lo) * 1e3, (c_hi - c_lo) * ln * 1e3,
                                np.median(np.linalg.norm(D, axis=1)) * 1e3, fit.sum()))
        for v, m in zip(idx, pick):
            if m != -2:
                out[v] = m
        if sd == 'l':
            got = np.unique(pick[pick >= 0], return_counts=True)
            notes.append('raw: ' + ', '.join('%s %d' % (meshes[m][0][:-2], c) for m, c in sorted(zip(*got), key=lambda x: -x[1])))
    return out, notes


AXIS_BONES = ('vertebra', 'atlas_c1', 'axis_c2', 'rib', 'costal_cartilage', 'sternum', 'xiphoid', 'manubrium',
              'sacrum')


def axis_directions(O, N, bones, lo=0.55, hi=0.85):
    """Inward ray directions for the trunk and neck: level (horizontal) toward the trunk's axis, the centre of
    its bones at the point's height (spine, ribs and sternum; the cervical spine in the neck), so a muscle keeps
    its height on the skin however much the body around it grew (on the built chest, rays against the normal fan
    downward off the bulge and the upper chest shrank to half the atlas's share). Skin that faces up (the tops of
    the shoulders) keeps the normal."""
    pts = np.vstack([B for k, B in bones.items() if any(b in k for b in AXIS_BONES)])
    edges = np.arange(0.90, 1.66, 0.01)
    cen = []
    for y in edges:
        s = pts[np.abs(pts[:, 1] - y) < 0.015]
        cen.append(s[:, [0, 2]].mean(0) if len(s) > 20 else [np.nan, np.nan])
    cen = np.array(cen)
    ok = ~np.isnan(cen[:, 0])
    cx = np.interp(O[:, 1], edges[ok], cen[ok, 0])
    cz = np.interp(O[:, 1], edges[ok], cen[ok, 1])
    D = np.stack([cx - O[:, 0], np.zeros(len(O)), cz - O[:, 2]], 1)
    D /= np.linalg.norm(D, axis=1, keepdims=True) + 1e-12
    w = np.clip((np.abs(N[:, 1]) - lo) / (hi - lo), 0, 1)[:, None]
    D = (1 - w) * D - w * N
    return D / (np.linalg.norm(D, axis=1, keepdims=True) + 1e-12)


def fill(L, A, todo):
    """Unknown vertices (todo) take the label of the nearest known vertex along the mesh (breadth-first)."""
    L = L.copy()
    indptr, indices = A.indptr, A.indices
    front = np.nonzero(~todo)[0]
    todo = todo.copy()
    while todo.any():
        nb_rows = np.repeat(front, np.diff(indptr)[front])
        nb = indices[np.concatenate([np.arange(indptr[v], indptr[v + 1]) for v in front])] if len(front) else []
        if len(nb) == 0:
            break
        m = todo[nb]
        new, src = nb[m], nb_rows[m]
        if len(new) == 0:
            break
        new, first = np.unique(new, return_index=True)
        L[new] = L[src[first]]
        todo[new] = False
        front = new
    return L


def majority(L, A, keep, rounds=3, self_w=1.5):
    rows, cols = A.nonzero()
    n = len(L)
    K = int(L.max()) + 1
    for _ in range(rounds):
        votes = coo_matrix((np.ones(len(rows)), (rows, L[cols])), shape=(n, K)).tocsr()
        votes = votes + coo_matrix((np.full(n, self_w), (np.arange(n), L)), shape=(n, K)).tocsr()
        sm = np.asarray(votes.argmax(1)).ravel()
        L = np.where(keep, L, sm)
    return L


def components(mask, A):
    from scipy.sparse.csgraph import connected_components
    idx = np.nonzero(mask)[0]
    sub = A[idx][:, idx]
    nc, cl = connected_components(sub, directed=False)
    return idx, cl, nc


def drop_islands(L, A, region, frac=0.03, min_v=40):
    """Regions of a label that are small next to that label's largest region join their neighbours."""
    rows, cols = A.nonzero()
    changed = 0
    for lb in np.unique(L[region]):
        idx, cl, nc = components(region & (L == lb), A)
        if nc < 2:
            continue
        sizes = np.bincount(cl)
        big = sizes.max()
        for c in np.nonzero((sizes < frac * big) | (sizes < min_v))[0]:
            if sizes[c] == big:
                continue
            vs = idx[cl == c]
            m = np.isin(rows, vs) & ~np.isin(cols, vs)
            nb = L[cols[m]]
            if len(nb):
                L[vs] = np.bincount(nb).argmax()
                changed += len(vs)
    return L, changed


MIRROR_X = 0.001     # the studio body's plane of symmetry (x, metres)
SIDE_TOL = 0.004     # metres from the midline beyond which a skin point has a side


def swap_side(k):
    for a, b in (('_l#', '_r#'), ('_r#', '_l#')):
        if a in k:
            return k.replace(a, b)
    if k.endswith('_l'):
        return k[:-2] + '_r'
    if k.endswith('_r'):
        return k[:-2] + '_l'
    return k


def mirror_index(Q):
    """For each vertex, the nearest vertex to its mirror image across x = MIRROR_X."""
    M = Q * np.array([-1.0, 1, 1]) + np.array([2 * MIRROR_X, 0, 0])
    return cKDTree(Q).query(M)[1]


# ---- 4b: borders onto the sculpt's grooves ------------------------------------------------------------------
def concavity(P, T, A, deg, smooth=4):
    """> 0 in a valley, < 0 on a ridge, normalised so the 95th percentile of |c| is 1."""
    N = normals(P, T)
    Ps = P.copy()
    for _ in range(2):
        Ps = 0.5 * Ps + 0.5 * (A @ Ps) / deg[:, None]
    c = np.einsum('ij,ij->i', (A @ Ps) / deg[:, None] - Ps, N)
    for _ in range(smooth):
        c = 0.5 * c + 0.5 * (A @ c) / deg
    return c / np.percentile(np.abs(c), 95)


def snap_to_grooves(P, T, L, region, band=0.025, beta=5.0, prior=0.02, frac=0.35):
    """Random walker on the mesh: vertices within `band` of a label border (less for a narrow muscle, so
    every muscle keeps a core) are re-decided between the labels whose cores surround them; walks cross the
    sculpt's valleys reluctantly (edge weight exp(-beta * valley depth)), so the borders settle in the
    grooves the sculptor drew between muscles, and a weak pull toward the projected label keeps them where
    the surface is smooth. Outside `region` nothing changes."""
    from scipy.sparse import diags, vstack as svstack, hstack as shstack, csr_matrix
    from scipy.sparse.csgraph import dijkstra
    from scipy.sparse.linalg import splu
    n = len(P)
    A, deg = graph(T, n)
    c = concavity(P, T, A, deg)
    rows, cols = A.nonzero()
    elen = np.linalg.norm(P[rows] - P[cols], axis=1)
    # geodesic distance to the nearest border (a virtual source joined to every border vertex)
    border = np.zeros(n, bool)
    border[rows[(L[rows] != L[cols])]] = True
    border &= region
    G = coo_matrix((elen, (rows, cols)), shape=(n + 1, n + 1)).tocsr()
    src = np.nonzero(border)[0]
    G = G + coo_matrix((np.full(len(src), 1e-9), (np.full(len(src), n), src)), shape=(n + 1, n + 1)).tocsr()
    dist = dijkstra(G, indices=n, limit=0.08)[:n]
    dist[~np.isfinite(dist)] = 0.08
    width = np.zeros(L.max() + 1)
    np.maximum.at(width, L[region], dist[region])
    free = region & (dist < np.minimum(band, frac * width[L]))
    # weights: reluctant across valleys
    cv = 0.5 * (c[rows] + c[cols])
    W = coo_matrix((np.exp(-beta * np.clip(cv, 0, None)) + 1e-3, (rows, cols)), shape=(n, n)).tocsr()
    Lap = diags(np.asarray(W.sum(1)).ravel()) - W
    u = np.nonzero(free)[0]
    sd = np.nonzero(~free)[0]
    Luu = Lap[u][:, u] + diags(np.full(len(u), prior))
    Lus = Lap[u][:, sd]
    labs = np.unique(np.concatenate([L[u], L[sd[np.asarray(abs(Lus).sum(0)).ravel() > 0]]]))
    li = {l: i for i, l in enumerate(labs)}
    Sd = np.zeros((len(sd), len(labs)), np.float32)
    m = np.isin(L[sd], labs)
    Sd[np.nonzero(m)[0], [li[l] for l in L[sd][m]]] = 1
    Pu = np.zeros((len(u), len(labs)), np.float32)
    Pu[np.arange(len(u)), [li[l] for l in L[u]]] = prior
    rhs = -(Lus @ Sd) + Pu
    lu = splu(Luu.tocsc())
    X = lu.solve(np.asarray(rhs, np.float64))
    out = L.copy()
    out[u] = labs[X.argmax(1)]
    log('grooves: %d border-band vertices re-decided between %d labels, %d changed'
        % (len(u), len(labs), (out != L).sum()))
    return out


# ---- 5: deep muscles into the studio body ---------------------------------------------------------------
class SkinField:
    """A displacement known on a closed skin, carried inside it: from each point, rays in 42 directions
    find the skin around it, and their displacements are averaged with weights 1/distance (a cheap
    mean-value interpolation). A point near the bone gets the average of the whole limb's skin: the
    limb's move (the studio legs stand apart) without the bulk the skin gained."""

    def __init__(self, P, T, D):
        import bpy  # noqa: F401
        from mathutils.bvhtree import BVHTree
        self.P, self.T, self.D = P, T, D
        self.bvh = BVHTree.FromPolygons(P.tolist(), T.tolist(), epsilon=0.0)
        g = (1 + 5 ** 0.5) / 2                               # icosahedron, subdivided once: 42 directions
        V = np.array([[-1, g, 0], [1, g, 0], [-1, -g, 0], [1, -g, 0], [0, -1, g], [0, 1, g], [0, -1, -g],
                      [0, 1, -g], [g, 0, -1], [g, 0, 1], [-g, 0, -1], [-g, 0, 1]], float)
        F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2),
             (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11),
             (6, 2, 10), (8, 6, 7), (9, 8, 1)]
        E = {tuple(sorted((a, b))) for f in F for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0]))}
        V = np.vstack([V] + [0.5 * (V[a] + V[b]) for a, b in E])
        self.dirs = V / np.linalg.norm(V, axis=1, keepdims=True)

    def __call__(self, X, reach=0.5):
        from mathutils import Vector
        out = np.zeros_like(X)
        dv = [Vector(d) for d in self.dirs]
        for i, x in enumerate(X):
            o = Vector(x)
            acc, wsum = np.zeros(3), 0.0
            for d in dv:
                loc, _, f, dist = self.bvh.ray_cast(o, d, reach)
                if f is None:
                    continue
                t = self.T[f]
                q = np.array(loc)
                bw = 1.0 / (np.linalg.norm(self.P[t] - q, axis=1) + 1e-6)
                disp = (bw[:, None] * self.D[t]).sum(0) / bw.sum()
                w = 1.0 / max(dist, 1e-3)
                acc += w * disp
                wsum += w
            out[i] = acc / wsum if wsum else 0.0
        return out


# ---- main -------------------------------------------------------------------------------------------------
def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    ATLAS, REF, REG, STUDIO, OUT = argv[:5]
    rname = argv[argv.index('--region') + 1] if '--region' in argv else 'lower'
    region = REGIONS[rname]
    others = region.get('keep_others', False)
    space = argv[argv.index('--space') + 1] if '--space' in argv else 'clay'
    os.makedirs(OUT, exist_ok=True)

    cat = json.load(open(os.path.join(ATLAS, 'catalog.json')))
    CS = {s['id']: s for s in cat['structures']}
    _, M = bxm_py.read(os.path.join(ATLAS, 'body.bxm'))
    bones = {k: m['positions'].astype(float) for k, m in M.items() if CS.get(k, {}).get('tissue') == 'bone'}
    rig = Rig(bones)

    def posed(P):
        return rig.pose(P, np.ones(len(P), bool))
    pbones = {k: posed(P) for k, P in bones.items()}

    P, TP = read_surface(REF)
    R, _ = read_surface(REG)
    Q, TQ = read_surface(STUDIO)
    names = json.load(open(os.path.join(STUDIO, 'surface_labels.json')))['labels']
    L0 = np.fromfile(os.path.join(STUDIO, 'surface_labels.bin'), dtype=np.uint16).astype(np.int64)
    log('studio surface %d vertices, %d labels; clay reference %d vertices' % (len(Q), len(names), len(P)))

    group = {s['id']: s.get('group') for s in cat['structures']}
    rn = json.load(open(os.path.join(REF, 'surface_labels.json')))['labels']
    rl = np.fromfile(os.path.join(REF, 'surface_labels.bin'), dtype=np.uint16).astype(np.int64)
    rg = np.array([group.get(n.split('#')[0]) for n in rn], object)
    fit = ~np.isin(rg, list(ARM_GROUPS) + ['head', 'neck', 'jaw'])[rl] & ~np.isin(np.array(rn, object), ['head'])[rl]
    log('warp: segment moves from the registration (%d of %d surface points: no arms or head)'
        % (fit.sum(), len(P)))
    warp = Warp({k: v for k, v in pbones.items() if not any(a in k for a in ARM_BONES)}, P, R, fit)

    def kind_of(k, s):
        if any(t in k for t in region['sheets']):
            return 'sheet'
        if s['tissue'] != 'muscle':
            return 'block'
        if s.get('group') in region['groups']:
            deep = s.get('layer', 1) > region['max_layer'] or any(t in k for t in region['deep'])
        else:
            deep = s.get('layer', 1) > 1 or any(t in k for t in DEEP)
        return 'deep' if deep else 'muscle'

    # structures for the projection: for the lower body everything below the chest that is not an arm; for the
    # trunk everything (the arms, legs and head stop the rays that reach them)
    meshes = []
    for k, m in M.items():
        s = CS.get(k)
        if s is None or s['tissue'] == 'eye':
            continue
        if not others and (s.get('group') in ARM_GROUPS or any(a in k for a in ARM_BONES)):
            continue
        if 'y_max' in region and s['min'][1] > region['y_max'] + 0.15:
            continue
        X = posed(m['positions'].astype(float))
        if space == 'studio':
            X = warp(X)
        T = m['indices'].reshape(-1, 3).astype(np.int64)
        meshes.append((k, X, T, kind_of(k, s)))
    log('%d structures warped into the studio body (%d muscles, %d sheets)'
        % (len(meshes), sum(m[3] == 'muscle' for m in meshes), sum(m[3] == 'sheet' for m in meshes)))

    base = [n.split('#')[0] for n in names]
    gl = np.array([group.get(b) for b in base], object)
    arm = np.isin(gl, list(ARM_GROUPS))
    A, deg = graph(TQ, len(Q))
    if space == 'studio':
        O, NO = Q, normals(Q, TQ)
        G, gdeg = A, deg
    else:
        # each studio point at its place on the clay skin (the registration's correspondence), so the rays
        # start from the skin the atlas was built under
        d, j = cKDTree(R).query(Q, k=4)
        w = 1.0 / (d + 1e-5)
        w /= w.sum(1, keepdims=True)
        O = np.einsum('ik,ikj->ij', w, P[j])
        NP = normals(P, TP)
        G, gdeg = graph(TP, len(P))
        for _ in range(12):
            NP = 0.5 * NP + 0.5 * (G @ NP) / gdeg[:, None]
        NO = np.einsum('ik,ikj->ij', w, NP[j])
        log('studio -> clay correspondence: median %.1f mm from the registered surface' % (np.median(d[:, 0]) * 1e3))
    if space == 'studio':
        for _ in range(12):                               # follow the body, not the sculpt's fine detail
            NO = 0.5 * NO + 0.5 * (A @ NO) / deg[:, None]
    NO /= np.linalg.norm(NO, axis=1, keepdims=True)
    neckm = np.zeros(len(Q), bool)
    bk = list(pbones)
    bt = cKDTree(np.vstack([pbones[k][::2] for k in bk]))
    bo = np.concatenate([np.full(len(pbones[k][::2]), i) for i, k in enumerate(bk)])
    armb = np.array([any(a in k for a in pose_arm_bones) for k in bk])

    def nearest_is_arm(X):
        return armb[bo[bt.query(X)[1]]]
    if 'y_max' in region:
        sel = ((Q[:, 1] < region['y_max']) & ~arm[L0]) | np.isin(gl, list(region['groups']))[L0]
    elif region.get('arms'):
        bare = np.isin(np.array(base, object), ['bone', 'none'])[L0]
        ib = np.nonzero(bare)[0]
        bare[ib[~nearest_is_arm(O[ib])]] = False
        sel = np.isin(gl, list(region['groups']))[L0] | bare
        log('arms: %d skin points with an arm label, %d bare' % (np.isin(gl, list(region['groups']))[L0].sum(), bare.sum()))
    else:
        bn = np.array(base, object)
        top = O[:, 1] < neck_line(O, *region['neck'])
        bare = np.isin(bn, ['bone', 'none'])[L0] & (O[:, 1] > region['y_min']) & top
        # bare skin nearest an arm bone (the elbow) is the arm's
        ib = np.nonzero(bare)[0]
        bare[ib[nearest_is_arm(O[ib])]] = False
        neck = (bn == 'head')[L0] & top
        sel = np.isin(gl, list(region['groups']))[L0] | bare | neck
        neckm = neck
        log('trunk: %d skin points with a trunk label, %d bare, %d neck (head label below the jaw and skull)'
            % (np.isin(gl, list(region['groups']))[L0].sum(), bare.sum(), neck.sum()))
    if space != 'clay':
        D0 = -NO
    elif region.get('arms'):
        D0 = arm_directions(O, NO, pbones)
    elif region.get('axis'):
        D0 = axis_directions(O, NO, pbones)
    else:
        D0 = inward_directions(O, NO, pbones)
    log('projecting %d skin points (%s space)' % (sel.sum(), space))
    idx, votes, first, sheet_hit, sheet_d = project(O, D0, sel, meshes, over=region.get('over', ()))
    # the studio body is left-right symmetric (mirror distance ~2 mm): each point also counts the votes of its
    # mirror image (sides swapped), which halves the noise of the correspondence and the rays
    mir = mirror_index(Q)
    pos = -np.ones(len(Q), np.int64)
    pos[idx] = np.arange(len(idx))
    mi = pos[mir[idx]]
    ids = [m[0] for m in meshes]
    where = {k: i for i, k in enumerate(ids)}
    perm = np.array([where.get(swap_side(k), i) for i, k in enumerate(ids)] + [len(ids)])
    ok = mi >= 0
    votes[ok] += votes[mi[ok]][:, perm]
    hit = votes.argmax(1)
    hit[hit == len(meshes)] = -1
    del votes
    # a sided structure names skin on its own side only: where the thighs nearly touch, the correspondence can
    # cross to the other leg (the inner thigh found the other side's gracilis and semimembranosus). The muscle
    # found is the right one, so it becomes its twin.
    side_x = Q[idx, 0] - MIRROR_X
    sfx = np.array([1 if k.endswith('_l') else -1 if k.endswith('_r') else 0 for k in ids] + [0])
    wrong = (sfx[hit] * np.sign(side_x) < 0) & (np.abs(side_x) > SIDE_TOL)
    hit[wrong] = perm[hit[wrong]]
    log('hits on the wrong side swapped to their twin: %d skin points' % wrong.sum())
    # a bone or tendon hit names the skin only where it lies just under it (shin, kneecap, ankle bones,
    # crest of the pelvis, Achilles tendon); deeper, the ray went through a gap between two muscles
    bone_keys = [k for k in pbones if others or not any(a in k for a in ARM_BONES)]
    bone_pts = np.vstack([pbones[k][::2] for k in bone_keys])
    bone_of = np.concatenate([np.full(len(pbones[k][::2]), i) for i, k in enumerate(bone_keys)])
    d_bone, j_bone = cKDTree(bone_pts).query(O[idx])
    digit = 'finger_of_hand' if region.get('arms') else 'finger_of_foot'
    toe = np.array([digit in bone_keys[b] for b in bone_of[j_bone]])
    hand = np.array([any(h in bone_keys[b] for h in HAND_BONES) for b in bone_of[j_bone]])
    log('projection done')

    # names: atlas ids; segmented labels (rectus abdominis #0..3) take the segment of the nearest old vertex
    new_names = list(names)
    name_ix = {n: i for i, n in enumerate(new_names)}

    def label_of(k):
        if k not in name_ix:
            name_ix[k] = len(new_names)
            new_names.append(k)
        return name_ix[k]
    def lgroup(Lx):
        lg = np.array([group.get(n.split('#')[0]) in region['groups'] or n.split('#')[0] in ('none', 'bone')
                       for n in names])
        return lg[Lx]
    seg_trees = {}
    for i, b in enumerate(base):
        if '#' in names[i]:
            seg_trees.setdefault(b, []).append(i)
    seg_trees = {b: (cKDTree(Q[np.isin(L0, ix)]), L0[np.isin(L0, ix)]) for b, ix in seg_trees.items()}
    L = L0.copy()
    none_ix, bone_ix = label_of('none'), label_of('bone')

    def covered(k, y):
        # region['covered']: the mode of the entry that covers bone k at height y, else None
        for name, frac, mode in region.get('covered', ()):
            if name in k:
                if k not in pbones:
                    return mode
                lo, hi = pbones[k][:, 1].min(), pbones[k][:, 1].max()
                return mode if y < lo + frac * (hi - lo) else None
        return None
    gap = np.zeros(len(Q), bool)
    cov = np.zeros(len(Q), bool)
    keep = np.zeros(len(Q), bool)
    for a, v in enumerate(idx):
        h = hit[a]
        if toe[a]:
            L[v] = bone_ix                                # the toes and fingers carry tendons only
            continue
        if h < 0:
            gap[v] = True
            continue
        k, _, _, kind = meshes[h]
        if others and kind == 'block' and any(b in k for b in HEAD_BONES):
            keep[v] = True                                # the skull or the jaw: the head's skin
            continue
        if region.get('arms') and kind == 'muscle' and group.get(k) == 'forearms' and hand[a]:
            L[v] = bone_ix                                # in the hand the forearm muscles are tendons
            continue
        if others and kind == 'muscle' and group.get(k) not in region['groups']:
            # an arm, leg or head muscle: not ours, except under the neck (the throat's muscles behind the
            # strap muscles), where the neck muscles around fill the gap
            if neckm[v]:
                gap[v] = True
            else:
                keep[v] = True
            continue
        if kind == 'block':
            # skin over a bone or tendon; a sheet in front of it (iliotibial tract) keeps the sheet
            if sheet_hit[a] >= 0 and 'iliotibial' in meshes[sheet_hit[a]][0] and sheet_d[a] < first[a]:
                L[v] = label_of(meshes[sheet_hit[a]][0])
            elif (d_bone[a] < SUBCUTANEOUS and not covered(bone_keys[bone_of[j_bone[a]]], O[v, 1])) or 'tendon' in k:
                L[v] = bone_ix
            elif d_bone[a] < SUBCUTANEOUS or covered(k, O[v, 1]):
                mode = covered(bone_keys[bone_of[j_bone[a]]], O[v, 1]) if d_bone[a] < SUBCUTANEOUS else covered(k, O[v, 1])
                if mode == 'keep':
                    keep[v] = True                        # over the scapula's blade: the label it had
                else:
                    gap[v] = cov[v] = True                # over a rib: the muscles around take it
            else:
                gap[v] = True
            continue
        if sheet_hit[a] >= 0 and 'iliotibial' in meshes[sheet_hit[a]][0] and first[a] - sheet_d[a] > 0.02:
            L[v] = label_of(meshes[sheet_hit[a]][0])        # the band lies well clear of any muscle here
            continue
        if k in seg_trees:
            t, lb = seg_trees[k]
            L[v] = lb[t.query(Q[v])[1]]
        else:
            L[v] = label_of(k)
    # this pass decides the leg muscles: where both the old and the new label belong to the trunk (an
    # oblique's or the latissimus' aponeurosis lies over the rectus abdominis and the sacrum in the atlas),
    # the old label stays
    def trunk_kept(L):
        lg = np.array([group.get(n.split('#')[0]) in region['groups'] or n.split('#')[0] in ('none', 'bone')
                       for n in new_names])
        keep = sel & ~lg[L] & ~lg[L0]
        return np.where(keep, L0, L)
    if region.get('arms'):
        # the upper arm and the forearm from cylinder charts (limb_charts); the shoulder top, the elbow's point and
        # the hand keep the projection
        rg = np.array([group.get(n.split('#')[0]) for n in rn], object)
        chart, notes = limb_charts(meshes, group, pbones, P, R, np.isin(rg, list(ARM_GROUPS))[rl], Q, normals(Q, TQ),
                                   O, sel)
        sel[list(chart)] = True
        for n_ in notes:
            log('chart ' + n_)
        for v, h in chart.items():
            gap[v] = keep[v] = False
            if h < 0:
                gap[v] = True
                continue
            k, _, _, kind = meshes[h]
            L[v] = bone_ix if kind == 'block' else label_of(k)
    L[gap] = L0[gap]
    L[keep] = L0[keep]
    if keep.any():
        log('rays that reached another region\'s muscle or the skull, skin left as it was: %d' % keep.sum())
    L = trunk_kept(L)
    # the clay build's head label reaches down the neck: a gap there is filled from the neck muscles around it
    gap &= lgroup(L0) | neckm
    L = fill(L, A, gap)
    log('gaps between muscles filled from their neighbours: %d skin points' % gap.sum())
    cov &= gap
    if cov.any():
        # skin over a rib takes the nearest muscle, never the bare skin of a bone beside it
        bare_l = np.array([n.split('#')[0] in ('none', 'bone') for n in new_names])
        L = np.where(cov, fill(L, A, cov | bare_l[L]), L)
        log('skin over the ribs given to the muscles around: %d skin points' % cov.sum())
    L = majority(L, A, ~sel, rounds=3)
    L, ch = drop_islands(L, A, sel)
    L = majority(L, A, ~sel, rounds=2)
    log('islands merged: %d vertices' % ch)
    for parts, view in region.get('split', ()):
        ids_l = [label_of(p_ + '_l') for p_ in parts]
        L = atlas_split(L, Q, meshes, parts, view, label_of, sel & (Q[:, 0] > MIRROR_X) & np.isin(L, ids_l))
    if '--no-snap' not in argv:
        L = snap_to_grooves(Q, TQ, L, sel, band=float(argv[argv.index('--band') + 1]) if '--band' in argv else 0.025)
        L, ch = drop_islands(L, A, sel)
        L = majority(L, A, ~sel, rounds=2)
    # the left side keeps no right-side label (cleanup can carry one across a border), then exact symmetry: the
    # right side takes the left side's labels, mirrored
    left = np.where(sel & (Q[:, 0] > MIRROR_X + SIDE_TOL))[0]
    nm = [new_names[i] for i in L[left]]
    stray = np.array([n.split('#')[0].endswith('_r') for n in nm], bool)
    for i in np.where(stray)[0]:
        L[left[i]] = label_of(swap_side(nm[i]))
    log('right-side labels left on the left side, swapped: %d skin points' % stray.sum())
    right = sel & (Q[:, 0] < MIRROR_X)
    src = mir[right]
    names_now = new_names
    sw = np.array([label_of(swap_side(n)) for n in list(names_now)])
    L[right] = sw[L[src]]
    L = trunk_kept(L)
    log('right side mirrored from the left: %d skin points' % right.sum())
    if region.get('min_skin'):
        # a muscle that only shows as a speck (under 60 skin points a side: the scalenus anterior behind the
        # sternocleidomastoid) is not a highlight: its skin goes to its neighbours and it is drawn in the x-ray view
        cnt = np.bincount(L, minlength=len(new_names))
        tiny = [i for i, n in enumerate(new_names) if 0 < cnt[i] < region['min_skin'] and
                group.get(n.split('#')[0]) in region['groups']]
        # the two sides go together: a muscle kept on one side only would lose that region to the mirror later
        # (borders.py), and be left with neither a region nor an x-ray mesh there
        tiny = sorted(set(tiny) | {label_of(swap_side(new_names[i])) for i in tiny})
        todo = np.isin(L, tiny)
        L = fill(L, A, todo)
        log('specks given to their neighbours (drawn in the x-ray view instead): %s'
            % ', '.join('%s %d' % (new_names[i], cnt[i]) for i in tiny if new_names[i].endswith('_l')))

    if region.get('hidden'):
        hid = [i for i, n in enumerate(new_names) if any(h in n for h in region['hidden'])]
        todo = np.isin(L, hid)
        if todo.any():
            L = fill(L, A, todo)
        log('skin of the muscles kept off it given to their neighbours: %d skin points (%s)' % (todo.sum(), ', '.join(region['hidden'])))

    if region.get('below_pubis'):
        # the sculpt's own pubic line: the crease where the belly meets the bulge between the thighs, i.e. the
        # deepest dip of the front midline profile within 12 cm above the atlas's pubic crest (the registration
        # puts the atlas's pelvis a few centimetres low here: the clay figure has no bulge to match). A body with
        # no bulge (the woman's) has no dip: its profile only recedes toward the crotch, and the crease is where
        # it bends inward most over 3 cm either side (the top of the mons pubis)
        hb = np.vstack([pbones[k] for k in pbones if k.startswith('hip_bone')])
        crest = hb[np.abs(hb[:, 0] - MIRROR_X) < 0.02, 1].max()
        mid = (np.abs(Q[:, 0] - MIRROR_X) < 0.02) & (Q[:, 2] > 0)

        def front_at(y):
            return Q[mid & (np.abs(Q[:, 1] - y) < 0.0025), 2].max(initial=-1.0)
        ys = np.arange(crest, crest + 0.12, 0.005)
        front = np.array([front_at(y) for y in ys])
        i, how = int(np.argmin(np.where(front > -1.0, front, 9.0))), 'dip'
        if i in (0, len(ys) - 1):
            near = np.array([[front_at(y - 0.03), front_at(y + 0.03)] for y in ys])
            bend = np.where((front > -1.0) & (near.min(1) > -1.0), front - near.mean(1), 9.0)
            i, how = int(np.argmin(bend)), 'bend'
        crease = ys[i]
        ends = np.array([any(m in n for m in region['below_pubis']) for n in new_names])
        low = ends[L] & (Q[:, 1] < crease) & (Q[:, 2] > 0)
        L[low] = none_ix
        log('below the pubic line (the crease at y %.3f, by its %s; the atlas crest at %.3f): %d skin points of the '
            'rectus abdominis or pyramidalis made bare' % (crease, how, crest, low.sum()))

    # write
    _, MS = bxm_py.read(os.path.join(STUDIO, 'surface.bxm'))
    import shutil
    shutil.copy(os.path.join(STUDIO, 'surface.bxm'), os.path.join(OUT, 'surface.bxm'))
    used = np.unique(L)
    remap = -np.ones(len(new_names), np.int64)
    remap[used] = np.arange(len(used))
    out_names = [new_names[i] for i in used]
    L = remap[L]
    meta = json.load(open(os.path.join(STUDIO, 'surface_labels.json')))
    # an earlier pass (the lower body before the trunk): its report and deep meshes carry over
    prev = meta.get('studio_muscles')
    meta['labels'] = out_names
    cnt = np.bincount(L, minlength=len(out_names))
    meta['counts'] = {n: int(c) for n, c in zip(out_names, cnt) if c}
    meta['vertices'], meta['triangles'] = int(len(Q)), int(len(TQ))
    if prev:
        done = prev.get('regions', [prev.get('region')])
        moved = prev.get('relabelled') if isinstance(prev.get('relabelled'), dict) else {done[0]: prev.get('relabelled')}
        meta['studio_muscles'] = dict(regions=[r for r in done if r != rname] + [rname],
                                      relabelled=dict(moved, **{rname: int(sel.sum())}))
    else:
        meta['studio_muscles'] = dict(region=rname, relabelled=int(sel.sum()))
    json.dump(meta, open(os.path.join(OUT, 'surface_labels.json'), 'w'))
    L.astype(np.uint16).tofile(os.path.join(OUT, 'surface_labels.bin'))
    rep = {}
    if prev and os.path.exists(os.path.join(STUDIO, 'studio_muscles.json')):
        rep = {n: r for n, r in json.load(open(os.path.join(STUDIO, 'studio_muscles.json'))).items()
               if n not in ('none', 'bone')}
    for i, n in enumerate(out_names):
        c = int((L == i).sum())
        if group.get(n.split('#')[0]) in region['groups'] or n in ('none', 'bone'):
            old = names.index(n) if n in names else -1
            rep[n] = dict(vertices=c, before=int((L0 == old).sum()) if old >= 0 else 0)
    json.dump(rep, open(os.path.join(OUT, 'studio_muscles.json'), 'w'), indent=1)
    log('wrote %s: %d labels' % (OUT, len(out_names)))

    if '--deep' in argv:
        # 5: the muscles that never reach the skin, as meshes inside the studio body
        on_skin = {n.split('#')[0] for n in out_names}
        # every region muscle that is not on the final skin: the deep ones, surface-layer ones the studio body
        # hides (the external anal sphincter between the buttocks), and muscle sheets the rays see through (the
        # platysma in the skin of the neck)
        deep = [m for m in meshes if m[0] not in on_skin and group.get(m[0]) in region['groups'] and (
            m[3] in ('deep', 'muscle') or (m[3] == 'sheet' and CS[m[0]]['tissue'] == 'muscle'))]
        # the registration is noisy where the clay and studio shapes differ most (the back of the neck: a 15 mm
        # spread, up to 6 cm between the two sides), so the skin displacement is smoothed over the clay surface
        # first, and the field is made symmetric: a point takes the mean of its own displacement and its mirror
        # twin's (the atlas and both bodies are symmetric), so the left and right meshes stay mirror images
        Dskin = R - P
        Gc, gc = graph(TP, len(P))
        for _ in range(FIELD_SMOOTH):
            Dskin = 0.5 * Dskin + 0.5 * (Gc @ Dskin) / gc[:, None]
        skin_field = SkinField(P, TP, Dskin)
        mir = np.array([-1.0, 1.0, 1.0])

        def field(X):
            return 0.5 * (skin_field(X) + skin_field(X * mir) * mir)

        def disp(X, n=2500):
            # the field is smooth: a big mesh (the intercostals, the diaphragm) takes it at n of its points and
            # interpolates the rest from the 6 nearest
            if not others or len(X) <= n:
                return field(X)
            s = np.unique(np.linspace(0, len(X) - 1, n).astype(int))
            Ds = field(X[s])
            d, j = cKDTree(X[s]).query(X, k=6)
            w = 1.0 / (d + 1e-4)
            w /= w.sum(1, keepdims=True)
            return np.einsum('ik,ikj->ij', w, Ds[j])
        NQs = normals(Q, TQ)
        qtree = cKDTree(Q)
        items, ids = [], []
        if prev and os.path.exists(os.path.join(STUDIO, 'deep.bxm')):
            _, MD = bxm_py.read(os.path.join(STUDIO, 'deep.bxm'))
            for k in json.load(open(os.path.join(STUDIO, 'deep.json')))['deep']:
                if group.get(k) in region['groups'] or k not in MD:
                    continue
                d = MD[k]
                items.append(dict(id=k, P=d['positions'].astype(np.float64), N=d['normals'].astype(np.float64),
                                  UV=np.zeros((len(d['positions']), 2)), I=d['indices'].astype(np.uint32)))
                ids.append(k)
            log('deep: %d meshes kept from the earlier pass' % len(ids))
        for k, X, T, _ in deep:
            t0 = time.time()
            Y = X + disp(X)
            # anything that pokes through the studio skin (foot edge, perineum: the studio body is slimmer
            # there) is drawn back to 3 mm under it
            d, j = qtree.query(Y)
            h = np.einsum('ij,ij->i', Y - Q[j], NQs[j])
            out = h > -0.003
            Y[out] -= (h[out] + 0.003)[:, None] * NQs[j[out]]
            N = normals(Y, T)
            items.append(dict(id=k, P=Y, N=N, UV=np.zeros((len(Y), 2)), I=T.astype(np.uint32)))
            ids.append(k)
            if others:
                log('  deep %-50s %6d vertices, %4.1f s' % (k, len(X), time.time() - t0))
        for it in items:
            it['T'], it['S'] = bxm_py.tangents(it['P'], it['N'], it['UV'], it['I'].reshape(-1, 3).astype(np.int64))
            it['sub'] = [('muscle', 0, it['I'].size)]
        bxm_py.write(os.path.join(OUT, 'deep.bxm'), items)
        json.dump(dict(deep=ids, note='muscles that never reach the skin, warped from the atlas into the studio '
                       'body (studio_muscles.py --deep, one pass per region); shown in the x-ray view'),
                  open(os.path.join(OUT, 'deep.json'), 'w'), indent=1)
        log('deep: %d muscles -> deep.bxm' % len(ids))


if __name__ == '__main__':
    main()
