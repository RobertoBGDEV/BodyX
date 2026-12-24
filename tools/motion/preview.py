"""Quick pictures of a posed body for checking (numba): skin() poses the points, draw() rasterises triangles."""
import numpy as np
from numba import njit, prange


def matrices(bones):
    M = np.zeros((len(bones), 3, 4))
    for i, (R, t) in enumerate(bones):
        M[i, :, :3], M[i, :, 3] = R, t
    return M


@njit(parallel=True, cache=True, fastmath=True)
def skin(P, N, ix, w, M):
    Q, K = np.empty_like(P), np.empty_like(N)
    for i in prange(len(P)):
        A = np.zeros((3, 4))
        for j in range(4):
            if w[i, j]:
                A += M[ix[i, j]] * (w[i, j] / 255.0)
        for r in range(3):
            Q[i, r] = A[r, 0] * P[i, 0] + A[r, 1] * P[i, 1] + A[r, 2] * P[i, 2] + A[r, 3]
            K[i, r] = A[r, 0] * N[i, 0] + A[r, 1] * N[i, 1] + A[r, 2] * N[i, 2]
        K[i] /= np.sqrt((K[i] ** 2).sum()) + 1e-12
    return Q, K


@njit(cache=True, fastmath=True)
def raster(S, K, C, I, W, H, img, zb):
    for t in range(len(I)):
        a, b, c = I[t, 0], I[t, 1], I[t, 2]
        x0, y0, x1, y1, x2, y2 = S[a, 0], S[a, 1], S[b, 0], S[b, 1], S[c, 0], S[c, 1]
        den = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(den) < 1e-9:
            continue
        lx, hx = int(max(0, np.floor(min(x0, x1, x2)))), int(min(W - 1, np.ceil(max(x0, x1, x2))))
        ly, hy = int(max(0, np.floor(min(y0, y1, y2)))), int(min(H - 1, np.ceil(max(y0, y1, y2))))
        for y in range(ly, hy + 1):
            for x in range(lx, hx + 1):
                u = ((x1 - x) * (y2 - y) - (x2 - x) * (y1 - y)) / den
                v = ((x2 - x) * (y0 - y) - (x0 - x) * (y2 - y)) / den
                q = 1 - u - v
                if u < -1e-6 or v < -1e-6 or q < -1e-6:
                    continue
                z = u * S[a, 2] + v * S[b, 2] + q * S[c, 2]
                if z >= zb[y, x]:
                    continue
                zb[y, x] = z
                for r in range(3):
                    img[y, x, r] = u * K[a, r] + v * K[b, r] + q * K[c, r]
                    img[y, x, 3 + r] = u * C[a, r] + v * C[b, r] + q * C[c, r]


def camera(yaw, pitch, target, dist, fov=26):
    """from yaw degrees round to the body's left of straight in front, pitch degrees above"""
    a, b = np.radians(yaw), np.radians(pitch)
    f = np.array([np.sin(a) * np.cos(b), np.sin(b), np.cos(a) * np.cos(b)])
    r = np.array([np.cos(a), 0, -np.sin(a)])
    u = np.cross(f, r)
    return np.stack([r, u, f]), np.asarray(target, float) + f * dist, fov


def draw(meshes, cam, size=(420, 520)):
    """meshes: (points, normals, triangles, colour per point or one colour)"""
    W, H = size
    R, eye, fov = cam
    k = H / 2 / np.tan(np.radians(fov) / 2)
    img, zb = np.zeros((H, W, 6)), np.full((H, W), 1e9)
    for P, N, I, C in meshes:
        q = (P - eye) @ R.T
        z = np.maximum(-q[:, 2], 1e-3)
        S = np.stack([W / 2 + q[:, 0] / z * k, H / 2 - q[:, 1] / z * k, z], 1)
        C = np.broadcast_to(np.asarray(C, float), (len(P), 3)).copy()
        raster(S, N @ R.T, C, I, W, H, img, zb)
    n, c = img[..., :3], img[..., 3:]
    n = n / (np.linalg.norm(n, axis=2, keepdims=True) + 1e-9)
    lit = .16 + .62 * np.clip(n[..., 0] * -.35 + n[..., 1] * .55 + n[..., 2] * .75, 0, 1) + .35 * (1 - np.clip(n[..., 2], 0, 1)) ** 3
    out = np.where((zb < 1e8)[..., None], c * lit[..., None], np.array([.035, .04, .055]))
    return (np.clip(out, 0, 1) ** (1 / 1.6) * 255).astype(np.uint8)
