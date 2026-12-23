"""Full-screen frames of the glowing body, for a page that crossfades them on one shared beat.

    node tools/looks/render.cjs tools/looks/ui_glow_shots.json /tmp/glow
    python3 tools/looks/glow_frames.py /tmp/glow /tmp/glow/img

Every shot is a whole phone screen (330 x 714 points at 2x) with the body where the Today screen wants it. For each
variant (halo, pulse, stardust) it writes opaque frames on the variant's screen colour:
  <v>_a0, <v>_a1   glowing outline, soft and bright (crossfade them to breathe)
  <v>_b0, <v>_b1   the two muscle colours on either side of the outline, then swapped
  <v>_c0 .. c5     a band of light from below the feet to above the head (a breath rises and sinks through them)
  <v>_d0, <v>_d1   the body's glow spread over the whole screen, soft and bright
The body's silhouette comes from the same camera rendered with the opaque neon look on black and on white (_SK, _SW),
so the screen colour stays out of the body.
"""
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

W, H = 660, 1428
SCREEN = {'pulse': '#050506', 'stardust': '#000000'}   # halo: a dark navy glow behind the head, as on its Today screen
SPILL = {'halo': 0.52, 'pulse': 0.85, 'stardust': 0.42}


def hexc(h):
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)]) / 255


def screen(v):
    if v != 'halo':
        return np.ones((H, W, 3)) * hexc(SCREEN[v])
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    t = np.clip(1 - np.sqrt(((xx - W / 2) / (0.9 * W)) ** 2 + ((yy - 0.24 * H) / (0.8 * W)) ** 2) / 0.72, 0, 1)[..., None]
    return hexc('#070a11') * (1 - t) + hexc('#141c2e') * t


def blur(a, r):
    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(r))).astype(float) / 255


def main(src, out):
    os.makedirs(out, exist_ok=True)
    load = lambda n: np.asarray(Image.open(os.path.join(src, n + '.png')).convert('RGB')).astype(float) / 255
    save = lambda a, n: Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(out, n + '.webp'), quality=80, method=6)
    for v in ('halo', 'pulse', 'stardust'):
        k, w = load(f'glow_{v}_SK'), load(f'glow_{v}_SW')
        sil = np.clip(1 - (w - k).mean(axis=2) / (w[2, 2] - k[2, 2]).mean(), 0, 1)
        bg = screen(v)
        # the body's own pixels over the screen; alpha = silhouette, or the glow where it reaches past it
        comp = lambda beauty, under: beauty + under * (1 - np.maximum(sil, beauty.max(axis=2))[..., None])
        frames = {'a0': 'lo', 'a1': 'hi', 'b0': 'rimA', 'b1': 'rimB', **{f'c{i}': f'band{i}' for i in range(6)}}
        for key, name in frames.items():
            save(comp(load(f'glow_{v}_{name}'), bg), f'{v}_{key}')
        hi, lo = load(f'glow_{v}_hi'), load(f'glow_{v}_lo')
        spill = 0.55 * blur(hi * 2.2, 40) + blur(hi * 2.2, 120) + 0.9 * blur(hi * 2.2, 260)
        spill = spill / max(spill.max(), 1e-3) * SPILL[v]
        save(comp(hi, bg + spill), f'{v}_d1')
        save(comp(lo, bg + spill * 0.4), f'{v}_d0')
        print(v, 'done')


if __name__ == '__main__':
    main(*sys.argv[1:3])
