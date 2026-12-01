"""
Photographed skin micro-detail for the face, and a tileable patch of it for the body.

The face texture made from the reference turnaround carries identity and colour, but the reference
panels show the face at only 250-500 pixels, so up close it is soft: no pores, no fine lines. Real
skin detail comes from a photographed head texture instead: Microsoft Rocketbox (MIT licence), whose
heads are unwrapped photographs at 2048 px with matching normal and specular maps (about 0.25 mm per
pixel on the face). Only its fine scale is used (what a blur of a millimetre or so removes): pores,
stubble dots, lip lines, blemishes, the finest creases. Its mid-scale (folds, bags, the source man's
own wrinkles and shapes) is filtered out and strong local features are damped, so the source's age
and identity do not carry over. The detail is carried onto our head by surface correspondence: the source avatar's own head mesh
(it comes with the textures) is registered to ours through matching facial landmarks (a similarity
plus a 3D thin-plate spline), and every texel of our face texture takes the source texel at the
nearest point of the registered source surface. Lip lines land on the lips, nose pores on the nose,
and nothing stretches at the sides of the face. The result modulates our colour and drives a height
(bump) and a gloss map.

  det = face_detail_maps(pos, cov, landmarks3d, 'tools/render/reference/rocketbox_m010.json', avatar_dir)
  det['ratio']  (size, size, 3)  multiply into the linear albedo (~1)
  det['height'] (size, size)     fine height, unit standard deviation, 0 where there is no detail
  det['gloss']  (size, size)     fine specular variation (~0), for roughness
  det['oil']    (size, size)     broad specular level relative to the face's median (~1): T-zone sheen
  det['valid']  (size, size)     where the detail is defined

  tile = body_detail_tile(avatar_dir, ref_json, size)     # tileable fine detail for the body skin
"""
import json
import os
import numpy as np

try:
    import cv2
except ImportError:                                     # pragma: no cover
    cv2 = None

LUM = np.array([0.2126, 0.7152, 0.0722], np.float32)


def _blur(a, s):
    return cv2.GaussianBlur(np.ascontiguousarray(a, np.float32), (0, 0), float(s), borderType=cv2.BORDER_REFLECT)


def srgb_to_lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _load(path):
    from PIL import Image
    return np.asarray(Image.open(path).convert('RGB')).astype(np.float32) / 255


def height_from_normals(nrm):
    """Frankot-Chellappa: the height field whose gradients best match a tangent-space normal map
    (OpenGL convention, +Y up, image rows growing downward)."""
    nz = np.maximum(nrm[..., 2], 0.2)
    p, q = -nrm[..., 0] / nz, nrm[..., 1] / nz
    h, w = p.shape
    WX, WY = np.meshgrid(np.fft.fftfreq(w) * 2 * np.pi, np.fft.fftfreq(h) * 2 * np.pi)
    den = WX ** 2 + WY ** 2
    den[0, 0] = 1
    Z = (-1j * WX * np.fft.fft2(p) - 1j * WY * np.fft.fft2(q)) / den
    Z[0, 0] = 0
    return np.real(np.fft.ifft2(Z)).astype(np.float32)


def _tame(x, valid, sigma=20.0, keep=1.0):
    """Damp locally strong detail (creases, lid folds, brow hairs) down to the typical level of the
    surrounding skin, leaving the even pore texture as it is."""
    e = np.sqrt(_blur(x * x * valid, sigma) / np.maximum(_blur(valid, sigma), 1e-3))
    typ = float(np.median(e[valid > 0.5])) * keep
    return x * np.minimum(1.0, typ / np.maximum(e, 1e-6))


def _decohere(x, sigma=6.0, lo=0.15, hi=0.5, keep=0.1):
    """Damp line-like structure (creases, folds, the source's own wrinkles, stray hairs) and keep
    dot-like structure (pores): the local structure tensor's coherence is near 1 along a line and
    near 0 in an isotropic field of dots."""
    gx = cv2.Sobel(np.ascontiguousarray(x, np.float32), cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(np.ascontiguousarray(x, np.float32), cv2.CV_32F, 0, 1, ksize=3)
    jxx, jyy, jxy = _blur(gx * gx, sigma), _blur(gy * gy, sigma), _blur(gx * gy, sigma)
    tr = jxx + jyy
    coh = np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2) / np.maximum(tr, 1e-12)
    t = np.clip((coh - lo) / (hi - lo), 0, 1)
    return x * (1 - (1 - keep) * t * t * (3 - 2 * t))


def _island(mask, seed_xy):
    n, lab = cv2.connectedComponents(mask.astype(np.uint8), connectivity=8)
    return lab == lab[int(seed_xy[1]), int(seed_xy[0])]


def source_detail(tex_dir, ref, sigma_c=3.0, sigma_h=2.0):
    """Fine colour ratio, height, gloss, oil and validity in the source head texture's pixels."""
    f = ref['files']
    lm = ref['landmarks']
    C = srgb_to_lin(_load(os.path.join(tex_dir, f['color'])))
    lum = C @ LUM
    # the head's own island (the atlas also holds the mouth interior and the eyeball)
    head = _island(C.max(-1) > 0.02, lm['nose_tip'])
    # skin only: not the painted eye openings, not the hair at the temples and the top, not the brows
    loc = _blur(lum, 40)
    sat = (C.max(-1) - C.min(-1)) / np.maximum(C.max(-1), 1e-3)
    hair = (lum < 0.55 * loc) | ((lum < 0.06) & (sat < 0.45))
    hair = _blur(hair.astype(np.float32), 6) > 0.25
    valid = (head & ~hair).astype(np.float32)
    yy, xx = np.mgrid[0:C.shape[0], 0:C.shape[1]].astype(np.float32)
    for k in ('eye_l', 'eye_r'):
        x, y = lm[k]
        valid *= np.clip((((xx - x) / 64.0) ** 2 + ((yy - y) / 32.0) ** 2 - 1.0) / 0.5, 0, 1)
    for a, b in (('brow_in_l', 'brow_out_l'), ('brow_in_r', 'brow_out_r')):
        (x0, y0), (x1, y1) = lm[a], lm[b]
        t = np.clip(((xx - x0) * (x1 - x0) + (yy - y0) * (y1 - y0)) / ((x1 - x0) ** 2 + (y1 - y0) ** 2), -0.15, 1.1)
        d = np.hypot(xx - (x0 + t * (x1 - x0)), yy - (y0 + t * (y1 - y0)))
        valid *= np.clip((d - 26) / 14.0, 0, 1)
    valid = _blur(valid, 3) * head
    # colour: ratio to a blur of ~1 mm, damped where locally strong, in log space
    lr = np.log(np.maximum(C, 1e-4) / np.maximum(_blur(C, sigma_c), 1e-4))
    lr = np.clip(lr, -0.6, 0.45)
    lr = np.stack([_tame(_decohere(lr[..., c]), valid, 8.0) for c in range(3)], -1)
    ratio = np.exp(lr * valid[..., None])
    # height: Frankot-Chellappa from the normal map, band-passed to the pore scale
    H = height_from_normals(_load(os.path.join(tex_dir, f['normal'])) * 2 - 1)
    H = H - _blur(H, sigma_h)
    H = _tame(_tame(_decohere(H), valid, 8.0), valid, 3.0)
    H = H / max(float(H[valid > 0.5].std()), 1e-6)
    H = np.clip(H, -4, 4) * valid
    # specular: fine variation (pores catch less light) and the broad oily zones
    gloss, oil = np.zeros_like(lum), np.ones_like(lum)
    if f.get('specular') and os.path.exists(os.path.join(tex_dir, f['specular'])):
        sp = _load(os.path.join(tex_dir, f['specular'])) @ LUM
        gloss = np.clip(sp / np.maximum(_blur(sp, sigma_c), 1e-3) - 1, -1, 1)
        gloss = _tame(gloss, valid, 8.0) * valid
        broad = _blur(sp * valid, 24) / np.maximum(_blur(valid, 24), 1e-3)
        oil = np.clip(broad / max(float(np.median(broad[valid > 0.5])), 1e-3), 0.6, 1.7)
        oil = 1 + (oil - 1) * valid
    return dict(ratio=ratio.astype(np.float32), height=H.astype(np.float32), gloss=gloss.astype(np.float32),
                oil=oil.astype(np.float32), valid=valid.astype(np.float32), island=head)


def rocketbox_head(fbx_path, cache=None):
    """The source avatar's head surface: vertices (rest pose, metres, Z up, -Y forward), triangles and
    per-corner UVs of the faces that wear the head texture. Imported with Blender's FBX importer (call
    this inside Blender), then removed from the scene again; cached as .npz."""
    if cache and os.path.exists(cache):
        z = np.load(cache)
        return z['co'], z['tri'], z['uv']
    import bpy
    import addon_utils
    addon_utils.enable('io_scene_fbx')
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=fbx_path)
    new = [o for o in bpy.data.objects if o not in before]
    ob = max((o for o in new if o.type == 'MESH'), key=lambda o: len(o.data.vertices))
    me = ob.data
    me.calc_loop_triangles()
    head_mi = [i for i, m in enumerate(me.materials) if m and 'head' in m.name.lower()]
    co = np.array([tuple(ob.matrix_world @ v.co) for v in me.vertices])
    uvl = me.uv_layers[0].data
    tri, uv = [], []
    for lt in me.loop_triangles:
        if me.polygons[lt.polygon_index].material_index in head_mi:
            tri.append(tuple(lt.vertices))
            uv.append([tuple(uvl[l].uv) for l in lt.loops])
    for o in new:
        bpy.data.objects.remove(o, do_unlink=True)
    tri, uv = np.array(tri, np.int32), np.array(uv, np.float32)
    if cache:
        np.savez(cache, co=co, tri=tri, uv=uv)
    return co, tri, uv


def _uv_to_3d(co, tri, uv, q, rim_px=40.0, size=2048):
    """3D point of the source surface where its texture coordinate is q (uv). A point that falls in a
    hole of the layout (the eye openings) takes the centroid of the surface around it."""
    A, B, C = uv[:, 0], uv[:, 1], uv[:, 2]
    v0, v1, v2 = B - A, C - A, q[None] - A
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
    den = d00 * d11 - d01 * d01
    den = np.where(np.abs(den) < 1e-14, 1e-14, den)
    b1 = (d11 * d20 - d01 * d21) / den
    b2 = (d00 * d21 - d01 * d20) / den
    b0 = 1 - b1 - b2
    inside = (b0 >= -1e-6) & (b1 >= -1e-6) & (b2 >= -1e-6)
    if inside.any():
        i = int(np.flatnonzero(inside)[0])
        return b0[i] * co[tri[i, 0]] + b1[i] * co[tri[i, 1]] + b2[i] * co[tri[i, 2]], True
    cu = uv.reshape(-1, 2)
    cv = co[tri.reshape(-1)]
    d = np.linalg.norm(cu - q, axis=1) * size
    sel = d < rim_px
    return cv[sel].mean(0), False


def similarity(src, dst):
    """Least-squares similarity transform (Umeyama): dst ~ s * R @ src + t."""
    ms, md = src.mean(0), dst.mean(0)
    a, b = src - ms, dst - md
    U, S, Vt = np.linalg.svd(b.T @ a)
    D = np.eye(3)
    D[2, 2] = np.sign(np.linalg.det(U @ Vt))
    R = U @ D @ Vt
    s = np.trace(np.diag(S) @ D) / (a ** 2).sum()
    return s, R, md - s * R @ ms


def tps3_fit(src, dst, reg=1e-6):
    """3D thin-plate (biharmonic, U(r) = r) spline from src (n, 3) to dst (n, 3); reg (scalar or per
    point) trades exactness for smoothness."""
    n = len(src)
    K = np.linalg.norm(src[:, None] - src[None], axis=2) + np.diag(np.broadcast_to(np.asarray(reg, float), (n,)))
    P = np.c_[np.ones(n), src]
    A = np.zeros((n + 4, n + 4))
    A[:n, :n], A[:n, n:], A[n:, :n] = K, P, P.T
    b = np.zeros((n + 4, 3))
    b[:n] = dst
    return src, np.linalg.solve(A, b)


def tps3_eval(model, pts):
    src, W = model
    n = len(src)
    U = np.linalg.norm(pts[:, None] - src[None], axis=2)
    return U @ W[:n] + W[n] + pts @ W[n + 1:]


def tps2_fit(src, dst, reg=0.0):
    """2D thin-plate spline (U = r^2 log r) from src (n, 2) to dst (n, 2), on normalised coordinates;
    reg (scalar or per point) trades exactness for smoothness."""
    src, dst = np.asarray(src, float), np.asarray(dst, float)
    n = len(src)
    mu, sc = src.mean(0), np.abs(src - src.mean(0)).max()
    s = (src - mu) / sc
    d = np.linalg.norm(s[:, None] - s[None], axis=2)
    K = np.where(d > 0, d * d * np.log(d + 1e-12), 0.0) + np.diag(np.broadcast_to(np.asarray(reg, float), (n,)))
    P = np.c_[np.ones(n), s]
    A = np.zeros((n + 3, n + 3))
    A[:n, :n], A[:n, n:], A[n:, :n] = K, P, P.T
    b = np.zeros((n + 3, 2))
    b[:n] = dst
    return (mu, sc, s), np.linalg.solve(A, b)


def tps2_eval(model, pts):
    (mu, sc, s), W = model
    n = len(s)
    out = np.zeros((len(pts), 2))
    for c0 in range(0, len(pts), 20000):
        q = (pts[c0:c0 + 20000] - mu) / sc
        d = np.linalg.norm(q[:, None] - s[None], axis=2)
        U = np.where(d > 0, d * d * np.log(d + 1e-12), 0.0)
        out[c0:c0 + 20000] = U @ W[:n] + W[n] + q @ W[n + 1:]
    return out


def _bary(P, A, B, C):
    v0, v1, v2 = B - A, C - A, P - A
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
    den = np.maximum(d00 * d11 - d01 * d01, 1e-18)
    b1 = (d11 * d20 - d01 * d21) / den
    b2 = (d00 * d21 - d01 * d20) / den
    return np.stack([1 - b1 - b2, b1, b2], 1)


def face_detail_maps(cov, L3, ref_json, avatar_dir, ours, log=print, cache=None):
    """Source detail carried onto our head texture (see the module notes).

    cov: (size, size) texels of our head texture in use (rows = v, as baked), ours: our head mesh
    (vertices, triangles, per-corner UVs (n, 3, 2)).

    1. 3D registration: the source head mesh is brought onto ours by a similarity fitted to the facial
       landmarks, a 3D thin-plate spline through them, then a few rounds of smoothed non-rigid ICP.
    2. Correspondences: each source vertex that then lies on our surface (within a few millimetres,
       normals agreeing) pairs its texture coordinate with ours at that point.
    3. The mapping itself is a smooth 2D thin-plate spline between the two texture layouts through
       those pairs (and the landmarks), with outliers dropped: it cannot fold or collapse, as a
       per-texel 3D lookup can where the two faces differ in shape."""
    from mathutils.bvhtree import BVHTree
    ref = json.load(open(ref_json))
    src = source_detail(avatar_dir, ref)
    size = cov.shape[0]
    co, tri, uv = rocketbox_head(os.path.join(avatar_dir, ref['files']['fbx']), cache)
    S = float(ref.get('size', 2048))
    # only the outer skin: the head texture's atlas also maps the mouth interior, the teeth and the
    # eye sockets, which lie just under the face
    isl = src.pop('island')
    cu = np.clip((uv.mean(1) * [S, -S] + [0, S]).astype(int), 0, int(S) - 1)
    keep = isl[cu[:, 1], cu[:, 0]]
    tri, uv = tri[keep], uv[keep]
    V, T, TUV = ours
    ob_bvh = BVHTree.FromPolygons(V.tolist(), T.tolist())
    # --- 1. 3D registration
    pairs_s, pairs_o, names = [], [], []
    for k, (x, y) in ref['landmarks'].items():
        if k not in L3:
            continue
        p3, ok = _uv_to_3d(co, tri, uv, np.array([x / S, 1 - y / S]), size=S)
        if not np.all(np.isfinite(p3)):
            continue
        pairs_s.append(p3)
        pairs_o.append(np.array(L3[k], float))
        names.append(k)
    pairs_s, pairs_o = np.array(pairs_s), np.array(pairs_o)
    s_, R_, t_ = similarity(pairs_s, pairs_o)
    co_sim = (s_ * (R_ @ co.T)).T + t_
    lm_sim = (s_ * (R_ @ pairs_s.T)).T + t_
    err = np.linalg.norm(lm_sim - pairs_o, axis=1)
    log('skin detail: source head scaled %.3f to ours; landmark gaps after the similarity: median %.1f mm, max %.1f mm (%s)'
        % (s_, 1000 * np.median(err), 1000 * err.max(), names[int(np.argmax(err))]))
    e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), axis=1)
    eu, cnt = np.unique(e, axis=0, return_counts=True)
    rim = V[np.unique(eu[cnt == 1])]
    fn = np.cross(co[tri[:, 1]] - co[tri[:, 0]], co[tri[:, 2]] - co[tri[:, 0]])
    vn = np.zeros((len(co), 3))
    for j in range(3):
        np.add.at(vn, tri[:, j], fn)
    vn = (R_ @ vn.T).T
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-9)
    hv = np.unique(tri)
    rng = np.random.default_rng(3)
    samp = hv[rng.permutation(len(hv))[:500]]

    def warp_pts(model, idx):
        X = tps3_eval(model, co_sim[idx])
        Nw = tps3_eval(model, co_sim[idx] + 0.002 * vn[idx]) - X
        return X, Nw / np.maximum(np.linalg.norm(Nw, axis=1, keepdims=True), 1e-9)

    def on_ours(X, Nw, max_d):
        hits = []
        for x, nw in zip(X, Nw):
            h = ob_bvh.find_nearest(tuple(x), max_d)
            if h[0] is None or abs(np.dot(np.array(h[1]), nw)) < 0.6:
                hits.append(None)
                continue
            q = np.array(h[0])
            hits.append(None if np.min(np.linalg.norm(rim - q, axis=1)) < 0.012 else (q, h[2]))
        return hits
    model = tps3_fit(lm_sim, pairs_o)
    for it in range(4):
        X, Nw = warp_pts(model, samp)
        hits = on_ours(X, Nw, 0.03)
        ok = [i for i, h in enumerate(hits) if h is not None]
        src_c, dst_c = co_sim[samp[ok]], np.array([hits[i][0] for i in ok])
        log('skin detail: fit %d, %d surface pairs, median gap %.1f mm'
            % (it, len(ok), 1000 * np.median(np.linalg.norm(X[ok] - dst_c, axis=1))))
        model = tps3_fit(np.vstack([lm_sim, src_c]), np.vstack([pairs_o, dst_c]),
                         np.r_[np.full(len(lm_sim), 1e-5), np.full(len(src_c), 0.002)])
    # --- 2. texture-space correspondences: every source corner (vertex + its texture coordinate)
    cv_, cuv = tri.reshape(-1), uv.reshape(-1, 2)
    key = np.round(np.c_[cv_, cuv * 4096]).astype(np.int64)
    _, first = np.unique(key, axis=0, return_index=True)
    cv_, cuv = cv_[first], cuv[first]
    X, Nw = warp_pts(model, cv_)
    hits = on_ours(X, Nw, 0.004)
    ok = np.array([h is not None for h in hits])
    ti = np.array([h[1] for h in hits if h is not None])
    q = np.array([h[0] for h in hits if h is not None])
    b = _bary(q, V[T[ti, 0]], V[T[ti, 1]], V[T[ti, 2]])
    our_uv = (b[:, :, None] * TUV[ti]).sum(1)
    # keep only pairs inside our texture's head island
    oc = np.clip((our_uv * size).astype(int), 0, size - 1)
    inside = cov[oc[:, 1], oc[:, 0]]
    our_px = our_uv[inside] * size                                  # (col, row)
    src_px = np.c_[cuv[ok][inside][:, 0] * S, (1 - cuv[ok][inside][:, 1]) * S]   # (x, y)
    # landmarks: ours by their nearest surface point's texture coordinate
    for k, (x, y) in ref['landmarks'].items():
        if k not in L3 or k.startswith('eye_'):
            continue
        h = ob_bvh.find_nearest(tuple(L3[k]), 0.01)
        if h[0] is None:
            continue
        bb = _bary(np.array([h[0]]), V[T[h[2], 0]][None], V[T[h[2], 1]][None], V[T[h[2], 2]][None])[0]
        u_ = (bb[:, None] * TUV[h[2]]).sum(0) * size
        if cov[int(min(u_[1], size - 1)), int(min(u_[0], size - 1))]:
            our_px = np.vstack([our_px, u_])
            src_px = np.vstack([src_px, [x, y]])
    log('skin detail: %d texture correspondences' % len(our_px))
    # --- 3. smooth 2D mapping, robust to the odd bad pair
    use = np.ones(len(our_px), bool)
    for it in range(3):
        m2 = tps2_fit(our_px[use], src_px[use], 2e-4)
        res = np.linalg.norm(tps2_eval(m2, our_px) - src_px, axis=1)
        med = float(np.median(res[use]))
        use = res < max(4 * med, 6.0)
    log('skin detail: texture mapping residual median %.1f source px, %d of %d pairs kept' % (med, use.sum(), len(use)))
    g = 512
    gy, gx = np.mgrid[0:g, 0:g].astype(np.float64)
    grid = np.c_[(gx.ravel() + 0.5) * size / g, (gy.ravel() + 0.5) * size / g]
    mm = tps2_eval(m2, grid).reshape(g, g, 2).astype(np.float32)
    mx = cv2.resize(mm[..., 0], (size, size), interpolation=cv2.INTER_LINEAR) - 0.5
    my = cv2.resize(mm[..., 1], (size, size), interpolation=cv2.INTER_LINEAR) - 0.5
    # trust the mapping near the pairs only (a few centimetres of texture)
    cm = np.zeros((g, g), np.uint8)
    pc = np.clip((our_px[use] * g / size).astype(int), 0, g - 1)
    cm[pc[:, 1], pc[:, 0]] = 1
    dt = cv2.distanceTransform((1 - cm).astype(np.uint8), cv2.DIST_L2, 5)
    near = np.clip((24 - dt) / 12.0, 0, 1).astype(np.float32)
    near = cv2.resize(near, (size, size), interpolation=cv2.INTER_LINEAR) * cov
    dxs = np.hypot(np.diff(mx, axis=1), np.diff(my, axis=1))
    s_px = float(np.median(dxs[cov[:, 1:] & cov[:, :-1]]))
    log('skin detail: %.2f source pixels per texel (texture %d)' % (s_px, size))
    if s_px > 1.15:
        sg = 0.45 * s_px
        src = {k: (np.stack([_blur(v[..., c], sg) for c in range(v.shape[2])], -1) if v.ndim == 3 else _blur(v, sg))
               for k, v in src.items()}
        src['height'] /= max(float(src['height'][src['valid'] > 0.5].std()), 1e-6)

    def rem(a, border):
        return cv2.remap(a, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=border)
    out = dict(ratio=rem(src['ratio'], (1.0, 1.0, 1.0)), height=rem(src['height'], 0.0),
               gloss=rem(src['gloss'], 0.0), oil=rem(src['oil'], 1.0), valid=rem(src['valid'], 0.0))
    v = out['valid'] * near
    out['valid'] = v
    out['ratio'] = 1 + (out['ratio'] - 1) * v[..., None]
    out['height'] *= v
    out['gloss'] *= v
    out['oil'] = 1 + (out['oil'] - 1) * v
    out['map'] = (mx, my)
    return out


def body_detail_tile(avatar_dir, ref_json, size=512):
    """A tileable patch of fine skin detail for the body: the source avatar is clothed, so its body
    texture has no bare torso; a clean patch of its cheek (an even field of pores, no folds, no
    hair) serves instead. Its fine band only, strong features damped, made
    seamless by blending with a half-period shifted copy. Returns a 16-bit-ready RGB image:
    R height (0.5 + h / 10, unit std), G half the luminance ratio (~0.5), B unused (0.5)."""
    ref = json.load(open(ref_json))
    f = ref['files']
    x0, y0, w = ref.get('body_patch', (1180, 620, 200))
    sl = (slice(y0, y0 + w), slice(x0, x0 + w))
    C = srgb_to_lin(_load(os.path.join(avatar_dir, f['color'])))
    lum = C @ LUM
    lr = np.log(np.maximum(lum, 1e-4) / np.maximum(_blur(lum, 3.0), 1e-4))[sl]
    H = height_from_normals(_load(os.path.join(avatar_dir, f['normal'])) * 2 - 1)
    H = (H - _blur(H, 2.0))[sl]
    one = np.ones(lr.shape, np.float32)
    lr = _tame(_decohere(lr), one, 8.0)
    H = _tame(_tame(_decohere(H), one, 8.0), one, 3.0)
    H /= max(float(H.std()), 1e-6)

    def seamless(a):
        h = a.shape[0] // 2
        b = np.roll(a, (h, h), (0, 1))
        t = np.abs(np.linspace(-1, 1, a.shape[0], dtype=np.float32))
        wgt = np.maximum(t[:, None], t[None, :]) ** 2      # 1 at the patch borders, where b is continuous
        # variance-preserving blend so the mix does not wash the texture out
        return (a * (1 - wgt) + b * wgt) / np.sqrt((1 - wgt) ** 2 + wgt ** 2)
    lr, H = seamless(lr), seamless(H)
    if size != w:
        lr = cv2.resize(lr, (size, size), interpolation=cv2.INTER_CUBIC)
        H = cv2.resize(H, (size, size), interpolation=cv2.INTER_CUBIC)
    R = np.clip(0.5 + np.clip(H, -4, 4) / 10.0, 0, 1)
    G = np.clip(0.5 * np.exp(np.clip(lr, -0.4, 0.3)), 0, 1)
    return np.stack([R, G, np.full_like(R, 0.5)], -1).astype(np.float32)


def pack_detail(det):
    """16-bit RGB detail image (non-colour): R height, G gloss, B oil. Rows as given."""
    R = np.clip(0.5 + det['height'] / 10.0, 0, 1)
    G = np.clip(0.5 + det['gloss'] * 0.5, 0, 1)
    B = np.clip(det['oil'] * 0.5, 0, 1)
    return np.stack([R, G, B], -1)


def save_png16(path, rgb):
    """16-bit RGB PNG (numpy rows top to bottom)."""
    a = (np.clip(rgb, 0, 1) * 65535 + 0.5).astype(np.uint16)
    cv2.imwrite(path, a[..., ::-1])
