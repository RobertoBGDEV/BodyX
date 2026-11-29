"""
Packs a render_hero.py output folder for the app and the web preview.

  python3 pack_hero.py <render out dir> <Assets/Hero>

Writes hero_NNN.webp (beauty, with alpha), hero_id_NNN.png (8-bit training-target index per pixel)
and hero_regions.json: frame count and angle step, plus for every training target its pixel count
per frame, the frame where it is seen best and its bounding box there (normalised 0..1), which the
viewers use to spin to and zoom on a tapped or searched muscle.
"""
import sys, os, json
import numpy as np
from PIL import Image

src, dst = sys.argv[1], sys.argv[2]
os.makedirs(dst, exist_ok=True)
m = json.load(open(os.path.join(src, 'regions.json')))
N, W, H = m['frames'], m['width'], m['height']
R = len(m['regions'])
MIN_PIXELS = 400        # targets that only peek through gaps (deep muscles) are not tappable here
counts = np.zeros((R + 1, N), np.int64)
boxes = {}
size = 0
for i in range(N):
    b = Image.open(os.path.join(src, 'beauty', 'f%03d.png' % i)).convert('RGBA')
    out = os.path.join(dst, 'hero_%03d.webp' % i)
    b.save(out, 'WEBP', quality=86, method=6)
    ids = np.asarray(Image.open(os.path.join(src, 'ids', 'f%03d.png' % i)).convert('RGB'))[:, :, 0].copy()
    ids[np.asarray(b)[:, :, 3] < 8] = 0                       # nothing tappable outside the silhouette
    out_id = os.path.join(dst, 'hero_id_%03d.png' % i)
    Image.fromarray(ids, 'L').save(out_id, optimize=True)
    size += os.path.getsize(out) + os.path.getsize(out_id)
    for k in np.unique(ids):
        if k == 0 or k > R:
            continue
        ys, xs = np.nonzero(ids == k)
        counts[k, i] = len(xs)
        boxes[(int(k), i)] = [xs.min() / W, ys.min() / H, (xs.max() + 1) / W, (ys.max() + 1) / H]

regions = []
for r in m['regions']:
    k = r['index']
    c = counts[k]
    best = int(c.argmax())
    regions.append({**r, 'visible': bool(c.max() >= MIN_PIXELS), 'bestFrame': best if c.max() > 0 else 0,
                    'box': [round(v, 4) for v in boxes.get((k, best), [0, 0, 1, 1])],
                    'pixels': c.tolist()})
json.dump({'frames': N, 'angleStep': m['angleStep'], 'width': W, 'height': H, 'style': m.get('style'),
           'camera': m.get('camera'), 'regions': regions},
          open(os.path.join(dst, 'hero_regions.json'), 'w'), separators=(',', ':'))
print('packed', N, 'frames,', round(size / 1e6, 2), 'MB;', sum(r['visible'] for r in regions), 'of', R, 'targets visible')
