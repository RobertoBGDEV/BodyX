"""Cut the final-UI bodies out of their renders, for pages that put light behind the body.

    node tools/looks/render.cjs tools/looks/ui_final_shots.json /tmp/final
    python3 tools/looks/cutouts.py /tmp/final /tmp/final/img

For each variant (halo, pulse, stardust) and view (today, exercise) it writes:
  <v>_<view>.webp       the body on transparent, alpha = brightest channel, so it can sit on any light
  <v>_<view>_hole.webp  alpha 0 inside the body: a CSS mask that keeps glow layers behind the body
  <v>_<view>_aura.webp  a soft band just outside the outline: a CSS mask for the glow-outline style
  <v>_<view>_body.webp  the solid silhouette
and <v>_muscle.webp, the shoulder close-up.

The silhouette comes from the same camera rendered on black (_K or _SK) and on white (_W or _SW) with bloom off:
coverage = 1 - (white - black) / (white background - black background). The glass and points looks are see-through,
so their silhouettes use the opaque neon look (_SK/_SW).
"""
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

SIZE = {'today': (600, 1125), 'exercise': (900, 750)}
PAD_TODAY = 900  # the Today body gets clear sides so a round light never meets the picture edge


def load(path, size):
    return np.asarray(Image.open(path).convert('RGB').resize(size, Image.LANCZOS)).astype(float) / 255


def silhouette(k, w):
    bg = w[2, 2] - k[2, 2]
    cov = 1 - (w - k).mean(axis=2) / max(bg.mean(), 1e-3)
    return np.clip(cov, 0, 1)


def pad(a, width, fill):
    h, w = a.shape[:2]
    out = np.full((h, width) + a.shape[2:], fill, dtype=a.dtype)
    x = (width - w) // 2
    out[:, x:x + w] = a
    return out


def save_alpha(alpha, path):
    a = Image.fromarray((np.clip(alpha, 0, 1) * 255).astype(np.uint8))
    white = Image.new('L', a.size, 255)
    Image.merge('RGBA', [white, white, white, a]).save(path, quality=90, alpha_quality=100, method=6)


def main(src, out):
    os.makedirs(out, exist_ok=True)
    for v in ('halo', 'pulse', 'stardust'):
        for view, size in SIZE.items():
            base = os.path.join(src, f'final_{v}_{view}')
            beauty = load(base + '.png', size)
            sk, sw = (base + '_SK.png', base + '_SW.png') if os.path.exists(base + '_SK.png') else (base + '_K.png', base + '_W.png')
            sil = silhouette(load(sk, size), load(sw, size))
            alpha = beauty.max(axis=2)
            rgb = np.where(alpha[..., None] > 1e-3, beauty / np.maximum(alpha[..., None], 1e-3), 0)
            if view == 'today':
                rgb, alpha, sil = pad(rgb, PAD_TODAY, 0.0), pad(alpha, PAD_TODAY, 0.0), pad(sil, PAD_TODAY, 0.0)
            rgba = np.dstack([np.clip(rgb, 0, 1), alpha])
            Image.fromarray((rgba * 255).astype(np.uint8), 'RGBA').save(f'{out}/{v}_{view}.webp', quality=90, alpha_quality=100, method=6)
            save_alpha(sil, f'{out}/{v}_{view}_body.webp')
            save_alpha(1 - sil, f'{out}/{v}_{view}_hole.webp')
            blur = np.asarray(Image.fromarray((sil * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(20))).astype(float) / 255
            save_alpha(np.clip(blur * 3.0, 0, 1) ** 0.7 * (1 - sil), f'{out}/{v}_{view}_aura.webp')
        muscle = Image.open(os.path.join(src, f'final_{v}_muscle.png')).convert('RGB').resize((600, 600), Image.LANCZOS)
        muscle.save(f'{out}/{v}_muscle.webp', quality=90, method=6)
        print(v, 'done')


if __name__ == '__main__':
    main(*sys.argv[1:3])
