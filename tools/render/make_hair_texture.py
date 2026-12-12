"""
Strand texture for the real-time hair cards (make_head.py writes the cards; u across the card, v from
root to tip). Hundreds of thin wavy strands with per-strand colour variation (dark brown to near
black with lighter brown highlights, like the reference), darker roots and alpha that thins out
toward the tip (near-black brown with sparse lighter strands, as in the reference). RGBA PNG, used with alpha testing (web: alphaTest, iOS: opacityThreshold).

  python3 make_hair_texture.py <out.png> [width height]
"""
import sys
import numpy as np
from PIL import Image

out = sys.argv[1]
W = int(sys.argv[2]) if len(sys.argv) > 2 else 512
H = int(sys.argv[3]) if len(sys.argv) > 3 else 1024
rng = np.random.default_rng(4)
rgb = np.zeros((H, W, 3), np.float32)
alpha = np.zeros((H, W), np.float32)
v = np.linspace(0, 1, H)[:, None]                     # 0 root (bottom of the image is the root)
x = np.arange(W)[None, :]
# strands cluster toward the card's middle and thin out to its edges, so a card reads as a clump of
# hair, not a ribbon with a border; lengths vary, so the tips are wispy
for _ in range(620):
    x0 = W * np.clip(0.5 + rng.normal(0, 0.24), 0.02, 0.98)
    width = rng.uniform(0.9, 2.3)
    amp = rng.uniform(2, 14)
    freq = rng.uniform(1.0, 3.5)
    ph = rng.uniform(0, 2 * np.pi)
    length = rng.uniform(0.45, 1.0)
    cx = x0 + amp * np.sin(2 * np.pi * freq * v + ph) + rng.uniform(-6, 6) * v
    d = np.abs(x - cx)
    a = np.clip(1 - d / width, 0, 1) * (v < length) * np.clip((length - v) / 0.15, 0, 1) ** 0.7
    base = np.array([0.030, 0.021, 0.016]) * rng.uniform(0.6, 1.4)   # near-black brown
    hi = np.array([0.20, 0.13, 0.08])                 # brown highlights along a few strands
    t = np.clip(rng.uniform(-0.5, 0.45) + 0.3 * np.sin(2 * np.pi * freq * v + ph + 1.0), 0, 1)    # (H, 1)
    shade = (base + (hi - base) * t) * (0.55 + 0.45 * v)                                           # (H, 3), darker roots
    m = a > alpha
    rgb = np.where(m[..., None], shade[:, None, :], rgb)
    alpha = np.maximum(alpha, a)
u = (np.arange(W) + 0.5) / W
alpha = alpha * (1 - np.abs(2 * u - 1) ** 3)[None, :]      # no hard border along the card's sides
img = np.concatenate([np.clip(rgb, 0, 1) ** (1 / 2.2), alpha[..., None]], -1)
Image.fromarray((img[::-1] * 255).astype(np.uint8), 'RGBA').save(out)   # root at the bottom row (v = 0)
print('wrote', out, W, H)
