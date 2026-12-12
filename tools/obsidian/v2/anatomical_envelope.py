"""Build the outer tissue envelope in metres from atlas cross sections and a registered cast."""

import numpy as np
from scipy.ndimage import (
    gaussian_filter,
    gaussian_filter1d,
    grey_closing,
    map_coordinates,
)
from scipy.sparse import coo_matrix
from casts import tree, smooth, G, castdata

ARM = {"biceps", "triceps", "forearms", "hands", "shoulders"}
LEG = {"quads", "hamstrings", "calves", "shins", "adductors", "feet"}
AXES = {
    "trunk": [
        [0.735, 0, -0.025],
        [0.88, 0, -0.020],
        [1.0, 0, 0.005],
        [1.11, 0, 0.016],
        [1.25, 0, 0.00],
        [1.39, 0, -0.019],
        [1.53, 0, -0.014],
    ],
    "arm": [
        [0.79, 0.277, 0.046],
        [0.857, 0.273, 0.022],
        [0.95, 0.262, 0.000],
        [1.09, 0.237, -0.030],
        [1.18, 0.215, -0.030],
        [1.31, 0.190, -0.030],
        [1.42, 0.174, -0.034],
        [1.45, 0.167, -0.033],
    ],
    "leg": [
        [0.065, 0.094, -0.037],
        [0.16, 0.087, -0.045],
        [0.31, 0.081, -0.060],
        [0.443, 0.083, -0.029],
        [0.56, 0.082, -0.014],
        [0.71, 0.085, -0.012],
        [0.875, 0.097, -0.021],
        [0.94, 0.09, -0.030],
    ],
}
NA = 160


def axis(part, y):
    grid = np.asarray(AXES[part])
    return [np.interp(y, *grid[:, [0, j]].T) for j in (1, 2)]


def bonepart(k):
    if any(
        v in k
        for v in (
            "humerus",
            "radius_",
            "ulna_",
            "hand_",
            "carpal",
            "carp",
            "scaphoid",
            "triquetr",
            "pisiform",
            "capitate",
            "hamate",
            "trapezium",
            "trapezoid",
        )
    ):
        return "arm"
    if any(
        v in k
        for v in (
            "femur",
            "patella",
            "tibia",
            "fibula",
            "foot_",
            "talus",
            "calcaneus",
            "metatarsal",
            "cuneiform",
            "navicular",
            "cuboid",
        )
    ):
        return "leg"
    return "trunk"


def segment(s):
    if s["tissue"] == "bone":
        return bonepart(s["id"])
    return "arm" if s["group"] in ARM else "leg" if s["group"] in LEG else "trunk"


def join_tree(items):
    ps = []
    fs = []
    start = 0
    for m in items:
        p = m["positions"]
        ps.append(p)
        fs.append(m["indices"] + start)
        start += len(p)
    return tree(np.vstack(ps), np.vstack(fs))


def polar(part, side, M, S):
    selected = [
        m
        for k, m in M.items()
        if S[k]["tissue"] in ("muscle", "bone", "connective")
        and segment(S[k]) == part
        and (part == "trunk" or S[k]["side"] in ("c", side))
    ]
    bv = join_tree(selected)
    ys = np.arange(AXES[part][0][0], AXES[part][-1][0] + 0.003, 0.003)
    cx, cz = axis(part, ys)
    sg = -1 if side == "r" else 1
    th = np.arange(NA) * 2 * np.pi / NA
    dx, dz = sg * np.cos(th), np.sin(th)
    inv = np.c_[-dx, np.zeros(NA), -dz].tolist()
    rs = np.full((len(ys), NA), np.nan)
    radius = 0.43 if part == "trunk" else 0.22
    for j, (y, a, b) in enumerate(zip(ys, cx, cz)):
        origins = np.c_[sg * a + radius * dx, np.full(NA, y), b + radius * dz]
        for k, (origin, ray) in enumerate(zip(origins.tolist(), inv)):
            _, _, _, d = bv.ray_cast(origin, ray, radius - 0.0003)
            if d is not None:
                rs[j, k] = radius - d
        good = np.isfinite(rs[j])
        if good.any():
            rs[j] = np.interp(np.arange(NA), np.where(good)[0], rs[j, good], period=NA)
    for k in range(NA):
        ok = np.isfinite(rs[:, k])
        rs[:, k] = np.interp(ys, ys[ok], rs[ok, k])
    # Close small gaps between separate anatomical structures, then lay fascia over the surface.
    field = gaussian_filter(
        grey_closing(rs, size=(7, 5), mode=("nearest", "wrap")),
        (2.1, 1.25),
        mode=("nearest", "wrap"),
    )
    broad = gaussian_filter(field, (6, 3.4), mode=("nearest", "wrap"))
    return ys, 0.64 * field + 0.36 * broad


def polar_target(part, side, p, data):
    y = p[:, 1]
    cx, cz = axis(part, y)
    sg = -1 if side == "r" else 1
    xx = sg * p[:, 0] - cx
    zz = p[:, 2] - cz
    angle = np.arctan2(zz, xx)
    cs = np.cos(angle)
    sn = np.sin(angle)
    ys, field = data
    rs = map_coordinates(
        np.pad(field, ((0, 0), (2, 2)), mode="wrap"),
        [
            np.clip((y - ys[0]) / 0.003, 0, len(ys) - 1),
            np.mod(angle, 2 * np.pi) * NA / (2 * np.pi) + 2,
        ],
        order=1,
    )
    if part == "arm":
        tissue = (
            0.0048
            + 0.012 * G(y - 1.352, 0.078)
            + 0.0085 * G(y - 1.225, 0.087)
            + 0.0035 * G(y - 1.02, 0.077)
        )
        tissue += 0.004 * G(y - 1.24, 0.087) * np.maximum(0, sn) + 0.003 * G(
            y - 1.21, 0.075
        ) * np.maximum(0, -sn)
    elif part == "leg":
        tissue = (
            0.005
            + 0.008 * G(y - 0.645, 0.16)
            + 0.006 * G(y - 0.312, 0.09) * np.maximum(0, -sn)
            + 0.004 * G(y - 0.57, 0.13) * np.maximum(0, sn)
        )
    else:
        tissue = (
            0.007
            + 0.010 * G(y - 1.30, 0.092) * np.maximum(0, sn)
            + 0.006 * G(y - 1.05, 0.18)
            + 0.011 * G(y - 0.86, 0.094) * np.maximum(0, -sn)
        )
        tissue += 0.003 * G(y - 1.24, 0.12) * abs(cs) ** 2
    rs += tissue
    return np.c_[sg * (cx + rs * cs), y, cz + rs * sn]


def cast_depth(folder):
    p, f = castdata(folder, "lansdowne-heracles")
    bv = tree(p, f)
    ys = np.arange(0.86, 1.451, 0.003)
    xs = np.arange(-0.205, 0.206, 0.003)
    sy = np.interp(
        ys,
        [0.86, 0.925, 0.99, 1.055, 1.125, 1.205, 1.25, 1.31, 1.375, 1.42, 1.45],
        [1.016, 1.10, 1.17, 1.24, 1.32, 1.43, 1.505, 1.58, 1.66, 1.712, 1.75],
    )
    fields = []
    for sign in (1, -1):
        a = np.full((len(ys), len(xs)), np.nan)
        for j, h in enumerate(sy):
            for k, x in enumerate(xs):
                hit = bv.ray_cast([x / 0.83, h, sign], [0, 0, -sign], 1.8)[0]
                if hit is not None:
                    a[j, k] = hit.z
            good = np.isfinite(a[j])
            a[j] = np.interp(xs, xs[good], a[j, good])
        fields.append(a)
    center = gaussian_filter1d(
        (fields[0][:, len(xs) // 2] + fields[1][:, len(xs) // 2]) * 0.5, 10
    )
    return (
        ys,
        xs,
        [
            gaussian_filter(0.57 * a + 0.43 * a[:, ::-1], (0.9, 0.9)) - center[:, None]
            for a in fields
        ],
    )


def museum_trunk(p, q, depth):
    ys, xs, fields = depth
    x, y, z = q.T
    ax = abs(x)
    for sign, field in zip((1, -1), fields):
        cz = axis("trunk", y)[1]
        ang = (z - cz) / np.maximum(np.hypot(x, z - cz), 0.002)
        w = (
            smooth((ang * sign - 0.32) / 0.49)
            * smooth((y - 0.87) / 0.085)
            * smooth((1.445 - y) / 0.065)
        )
        d = map_coordinates(
            field,
            [
                np.clip((y - ys[0]) / 0.003, 0, len(ys) - 1),
                np.clip((x - xs[0]) / 0.003, 0, len(xs) - 1),
            ],
            order=1,
        )
        # A registered cast supplies the breast shelf and abdominal planes, a tissue floor
        # keeps the new surface outside the nearby atlas even where the statue twists.
        cast = cz + 0.94 * d
        target = np.maximum(sign * cast, sign * z - 0.0008)
        q[:, 2] += sign * w * (target - sign * z)
    x, y, z = q.T.copy()
    front = smooth((z - 0.015) / 0.068)
    back = smooth((-z - 0.015) / 0.06)
    ax = abs(x)
    # Pectoral fibres converge at the anterior axillary fold. The rectus inscriptions
    # are short and sloped, with a softer inferior section near the pelvis.
    fan = G((y - (1.29 + 0.18 * ax)), 0.052) * G(ax - 0.084, 0.070)
    q[:, 2] += front * (0.011 * fan - 0.004 * G(ax, 0.009) * G(y - 1.31, 0.068))
    rect = (
        G(ax - 0.038, 0.035) * smooth((y - 0.975) / 0.045) * smooth((1.236 - y) / 0.038)
    )
    q[:, 2] += front * (0.005 * rect - 0.0026 * G(ax, 0.006) * G(y - 1.107, 0.10))
    for yy in [1.041, 1.106, 1.170]:
        q[:, 2] -= (
            front
            * 0.0038
            * G(y - yy - 0.065 * ax - 0.0017 * np.sign(x), 0.006)
            * G(ax - 0.032, 0.036)
        )
    q[:, 2] -= front * 0.005 * G(x, 0.008) * G(y - 1.045, 0.011)
    for yy in [1.164, 1.191, 1.218]:
        q[:, 2] += (
            front
            * 0.003
            * G(y - yy + 0.43 * (ax - 0.115), 0.007)
            * G(ax - 0.117, 0.027)
        )
    q[:, 2] -= back * 0.004 * G(ax - 0.028, 0.017) * G(y - 1.07, 0.155)
    return q


def shell_weights(p, f, owners, names):
    armkeys = ("delt", "bicep", "tricep", "brach", "forearm", "hand")
    legkeys = (
        "femoris",
        "vasti",
        "sartorius",
        "hamstring",
        "adductor",
        "gastrocnemius",
        "soleus",
        "calf",
        "tibialis",
        "fibularis",
        "foot",
    )
    kind = np.array(
        [
            1
            if any(w in s for w in armkeys)
            else 2
            if any(w in s for w in legkeys)
            else 0
            for s in names
        ]
    )[owners]
    w = np.zeros((len(p), 3))
    for col in f.T:
        np.add.at(w, (col, kind), 1)
    w /= np.maximum(w.sum(1, keepdims=True), 1)
    ee = np.vstack([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    ee = np.vstack([ee, ee[:, ::-1]])
    adj = coo_matrix((np.ones(len(ee)), ee.T), shape=(len(p), len(p))).tocsr()
    deg = np.maximum(1, adj.sum(1).A1)
    for _ in range(22):
        w = 0.48 * w + 0.52 * (adj @ w) / deg[:, None]
    return w


def reconstruct(p, f, owner, names, M, S, folder):
    w = shell_weights(p, f, owner, names)
    y = p[:, 1]
    out = p.copy()
    weights = np.zeros(len(p))
    depth = cast_depth(folder)
    for i, part in enumerate(["trunk", "arm", "leg"]):
        for side in ["c"] if i == 0 else ["l", "r"]:
            gate = (
                np.ones(len(p))
                if i == 0
                else (p[:, 0] >= 0 if side == "l" else p[:, 0] < 0)
            )
            data = polar(part, side, M, S)
            q = polar_target(part, side, p, data)
            if i == 0:
                q = museum_trunk(p, q, depth)
                # Preserve shared collar vertices, soften the union near the crotch and armpit.
                coverage = smooth((y - 0.79) / 0.10) * smooth((1.506 - y) / 0.086)
                coverage *= 1 - 0.62 * smooth((abs(p[:, 0]) - 0.128) / 0.073) * smooth(
                    (y - 1.295) / 0.105
                )
            elif i == 1:
                coverage = smooth((y - 0.843) / 0.055) * smooth((1.46 - y) / 0.057)
                coverage *= 1 - 0.42 * smooth((y - 1.30) / 0.075) * smooth(
                    (0.19 - abs(p[:, 0])) / 0.032
                )
            else:
                coverage = smooth((y - 0.079) / 0.06) * smooth((0.89 - y) / 0.10)
            if i in (0, 1):
                coverage *= 1 - 0.85 * smooth((y - 1.325) / 0.083) * smooth(
                    (abs(p[:, 0]) - 0.071) / 0.091
                )
            strength = w[:, i] * gate * coverage
            delta = q - p
            # Tissue at the borders of neighboring cross-section charts transitions continuously.
            length = np.linalg.norm(delta, axis=1)
            limit = [0.073, 0.063, 0.044][i]
            delta *= np.minimum(1, limit / np.maximum(length, 0.00001))[:, None]
            out += delta * strength[:, None]
            weights += strength
    return out


def proportion_pass(p):
    """Height-matched breadth corrections and directional fascial relief, in metres."""
    p = p.copy()
    x, y, z = p.T.copy()
    ax = abs(x)
    sg = np.sign(x)
    trunk = 1 - smooth((ax - 0.163) / 0.045)
    flank = np.interp(
        y,
        [0.83, 0.92, 0.97, 1.015, 1.047, 1.073, 1.115, 1.17, 1.24],
        [0, 0.003, 0.005, 0.014, 0.022, 0.020, 0.014, 0.007, 0],
        left=0,
        right=0,
    )
    p[:, 0] += sg * trunk * smooth(ax / 0.115) * flank
    front = smooth((z - 0.015) / 0.068)
    back = smooth((-0.012 - z) / 0.063)
    thorax = G(y - 1.296, 0.108) * trunk
    p[:, 2] += thorax * (0.014 * back - 0.013 * front)
    # The long posterolateral and posteromedial thigh insertions diverge towards the knee.
    t = np.clip((y - 0.454) / 0.355, 0, 1)
    rear = back * smooth((y - 0.45) / 0.07) * smooth((0.83 - y) / 0.088)
    p[:, 2] -= rear * (
        0.0046 * G(ax - (0.119 - 0.018 * t), 0.020)
        + 0.0035 * G(ax - (0.055 + 0.013 * t), 0.015)
        - 0.0026 * G(ax - (0.076 + 0.003 * t), 0.011)
    )
    # Keep the distal vastus medialis lower than the lateral belly. A soft longitudinal
    # saddle separates rectus femoris from the neighbouring vastus on the anterior thigh.
    anterior = (
        smooth((z + 0.007) / 0.060)
        * smooth((y - 0.455) / 0.050)
        * smooth((0.80 - y) / 0.085)
    )
    p[:, 2] += anterior * (
        0.0038 * G(ax - (0.062 - 0.022 * t), 0.016) * G(y - 0.54, 0.075)
        - 0.0027 * G(ax - (0.095 + 0.028 * t), 0.010)
    )
    calf = back * G(y - 0.34, 0.074)
    p[:, 2] += calf * (0.0026 * G(ax - 0.084, 0.010) - 0.002 * G(ax - 0.061, 0.022))
    # Subtle change of plane between the long and lateral heads of the triceps.
    p[:, 2] += (
        0.0026 * G(y - 1.23, 0.087) * G(ax - (0.229 - 0.14 * (y - 1.22)), 0.011) * back
    )
    return p
