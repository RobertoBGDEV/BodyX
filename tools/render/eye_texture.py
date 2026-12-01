"""
Eye texture adjustment: a smaller iris on MakeHuman's eye texture (CC0).

The texture holds two eyeballs, each an iris disc with its pupil at the middle of a white. Shrinking
the iris (radially remapping the texture around each pupil, unchanged beyond the iris's margin)
shows more white, as an adult's eye does: the iris is about 11.5 mm across on a 24 mm eyeball.
"""
import numpy as np


def resize_iris(src_path, out_path, scale=0.88, r_in=0.125, r_out=0.19):
    """scale < 1 shrinks the iris; r_in, r_out: where the remap starts easing back to the identity,
    as fractions of the texture's size."""
    from PIL import Image
    import cv2
    im = np.asarray(Image.open(src_path).convert('RGBA')).astype(np.float32)
    h, w = im.shape[:2]
    lum = im[..., :3] @ np.array([0.299, 0.587, 0.114], np.float32) / 255
    # pupils: the two darkest blobs
    dark = (cv2.GaussianBlur(lum, (0, 0), w / 200) < 0.12).astype(np.uint8)
    n, lab, stats, cent = cv2.connectedComponentsWithStats(dark)
    order = np.argsort(-stats[1:, cv2.CC_STAT_AREA])[:2] + 1
    centres = cent[order]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    mx, my = xx.copy(), yy.copy()
    for cx, cy in centres:
        dx, dy = xx - cx, yy - cy
        r = np.hypot(dx, dy) / w
        t = np.clip((r - r_in) / (r_out - r_in), 0, 1)
        t = t * t * (3 - 2 * t)
        g = (1 / scale) * (1 - t) + t                     # sample further out: the iris appears smaller
        near = r < r_out
        mx[near] = (cx + dx * g)[near]
        my[near] = (cy + dy * g)[near]
    out = cv2.remap(im, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
    Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), 'RGBA').save(out_path)
    return out_path


def realtime_eye(src_path, out_path, scale=0.88):
    """The eye texture for the apps: the smaller iris, plus the colour work the studio renders do in
    their shader (render_photo.eye_material), baked in, since the real-time materials show the texture
    as it is: the iris turned to a warm mid brown (fibres kept), clear whites."""
    from PIL import Image
    import cv2
    resize_iris(src_path, out_path, scale)
    im = np.asarray(Image.open(out_path).convert('RGBA')).astype(np.float32) / 255
    rgb, a = im[..., :3], im[..., 3:]
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)                 # H in degrees, S and V in 0..1
    sat, val = hsv[..., 1], hsv[..., 2]
    iris = np.clip((sat - 0.30) / 0.25, 0, 1)[..., None]
    h2 = hsv.copy()
    h2[..., 0] = (h2[..., 0] + 0.035 * 360) % 360
    h2[..., 1] *= 0.8
    h2[..., 2] = np.clip(h2[..., 2] * 1.3, 0, 1)
    warm = cv2.cvtColor(h2, cv2.COLOR_HSV2RGB)
    s2l = lambda c: np.array([((v / 255 + 0.055) / 1.055) ** 2.4 for v in c], np.float32)
    lin = lambda x: np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)
    srgb = lambda x: np.where(x <= 0.0031308, x * 12.92, 1.055 * np.clip(x, 0, None) ** (1 / 2.4) - 0.055)
    c = lin(rgb) * (1 - iris) + lin(warm) * iris
    c = c * (1 - 0.25 * iris) + s2l((0x5c, 0x3a, 0x22)) * 0.25 * iris
    white = (1 - iris[..., 0]) * np.clip((val - 0.35) / 0.25, 0, 1)
    c = c * (1 - 0.42 * white[..., None]) + s2l((0xf2, 0xed, 0xe8)) * 0.42 * white[..., None]
    out = np.concatenate([srgb(c), a], -1)
    Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8), 'RGBA').save(out_path)
    return out_path
