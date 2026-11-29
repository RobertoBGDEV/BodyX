"""
Generates the tiling muscle-fibre textures used by every muscle in BodyX.

One tile = K fibre bundles across (u) and one tile length along the fibres (v).
Outputs (sRGB PNG):
  fibre_albedo.png  - grey modulation (grooves darker, bundle crowns lighter); multiplied by the muscle tint
  fibre_normal.png  - tangent-space normal map (+Y up / OpenGL convention)
Both tile seamlessly in u and v.

  python make_fibre_textures.py <out_dir> [size]
"""
import sys, os, math
import numpy as np
from PIL import Image

OUT = sys.argv[1] if len(sys.argv) > 1 else '.'
S = int(sys.argv[2]) if len(sys.argv) > 2 else 1024
K = 8                  # bundles per tile (must match build_model.K_BUNDLES)
rng = np.random.default_rng(11)

u = (np.arange(S) + 0.5) / S
v = (np.arange(S) + 0.5) / S
U, V = np.meshgrid(u, v)          # rows = v (along fibres), cols = u (across)


def periodic_noise(freqs, amps, phase_seed):
    """Sum of integer-frequency sines in v: tiles seamlessly."""
    r = np.random.default_rng(phase_seed)
    out = np.zeros_like(V)
    for f, a in zip(freqs, amps):
        out += a * np.sin(2 * math.pi * (f * V) + r.uniform(0, 2 * math.pi))
    return out


def tile_value_noise(nu, nv, seed):
    """Bilinear value noise on an nu x nv lattice, wrapping in both axes."""
    r = np.random.default_rng(seed)
    g = r.uniform(-1, 1, (nv, nu))
    x = U * nu; y = V * nv
    x0 = np.floor(x).astype(int); y0 = np.floor(y).astype(int)
    fx = x - x0; fy = y - y0
    fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy)
    a = g[y0 % nv, x0 % nu]; b = g[y0 % nv, (x0 + 1) % nu]
    c = g[(y0 + 1) % nv, x0 % nu]; d = g[(y0 + 1) % nv, (x0 + 1) % nu]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


H = np.zeros_like(U)
for k in range(K):
    centre = (k + 0.5) / K + periodic_noise([1, 2], [0.035 / K, 0.02 / K], 100 + k)
    half = (0.5 / K) * (1.0 + 0.05 * rng.random()) * (1 + periodic_noise([1, 3], [0.03, 0.02], 200 + k))
    du = (U - centre + 0.5) % 1.0 - 0.5          # wrap across the tile edge
    x = np.clip(np.abs(du) / half, 0, 1)
    crown = np.clip(1 - x ** 2, 0, 1) ** 0.35  # rounded bundle, crisp groove
    # fibrils inside the bundle
    fib = 0.09 * np.cos(math.pi * 6 * du / half) * (x < 1)
    # bundle amplitude varies along its length; occasional soft breaks
    amp = 0.85 + 0.15 * periodic_noise([2, 5], [0.7, 0.3], 300 + k)
    H += (crown + fib) * amp * (x < 1)

micro = 0.05 * tile_value_noise(128, 128, 5) + 0.035 * tile_value_noise(48, 300, 6)
H = H + micro
H = (H - H.min()) / (H.max() - H.min())

# normal map from height gradient (tile-aware differences)
strength = 5.0
dHdu = (np.roll(H, -1, 1) - np.roll(H, 1, 1)) * 0.5 * S / K / 40
dHdv = (np.roll(H, -1, 0) - np.roll(H, 1, 0)) * 0.5 * S / 220
nx = -dHdu * strength
ny = dHdv * strength            # image rows go down; +Y (OpenGL) points up the texture
nz = np.ones_like(H)
n = np.stack([nx, ny, nz], -1)
n /= np.linalg.norm(n, axis=-1, keepdims=True)
normal = ((n * 0.5 + 0.5) * 255).round().astype(np.uint8)

albedo = 0.70 + 0.30 * H ** 0.8
albedo += 0.03 * tile_value_noise(64, 64, 9)
albedo = np.clip(albedo, 0, 1)
alb8 = (albedo * 255).round().astype(np.uint8)

os.makedirs(OUT, exist_ok=True)
Image.fromarray(normal, 'RGB').save(os.path.join(OUT, 'fibre_normal.png'), optimize=True)
Image.fromarray(np.stack([alb8] * 3, -1), 'RGB').save(os.path.join(OUT, 'fibre_albedo.png'), optimize=True)
print('wrote', OUT, S)
