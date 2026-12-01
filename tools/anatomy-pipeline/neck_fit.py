"""
Neck proportions and head carriage of the reference athlete (lean, long neck, head carried slightly
forward), applied as one smooth space warp so every layer moves together: make_head.py warps the head
assets it writes, make_skin.py warps the anatomy before building the skin (neck muscles, trapezius,
cervical spine follow), so skin, muscles and head stay in register for selection and cutaways.

Measured on the face turnaround (tools/anatomy-pipeline/reference/face_reference.json) with cameras
fitted to the face landmarks:
  front panel   chin to suprasternal notch ~97 mm in the photo, ~50 mm on the anatomy (its shoulders
                start right under the jaw)  ->  the head rises 40 mm over the neck band; the athlete
                goes from 1.73 m to 1.77 m (the full-body sheet says 1.78 m)
  profile       relative to the face, the photo's throat sits 17-27 mm and its nape 30-45 mm further
                back than the anatomy's  ->  the head moves 30 mm forward over the neck, pivoting
                along the jaw line (the neck below it stays over the torso)

Blender coordinates (Z up, -Y forward, metres). Directions (normals) are unchanged: above the jaw
line the warp is a pure translation, and the neck is re-normalled from its new surface.
"""
import numpy as np

LIFT = 0.040                  # how far the head rises
Z0, Z1 = 1.395, 1.475         # neck band that stretches: at the suprasternal notch .. under the jaw
X_IN, X_OUT = 0.085, 0.150    # full lift inside |x| < X_IN; the shoulders (|x| > X_OUT) stay put
FWD = 0.030                   # how far the head moves forward over the neck
# pivot line ~1 cm under the mandible's lower border (chin -> jaw angle), rising steeply behind the jaw
# angle to the skull base, on the original anatomy
JAW = dict(z=1.440, y=-0.070, slope=0.22, y_angle=0.030, slope_back=0.80)


def _smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def headness(P):
    """1 on the head (above the jaw line / skull base), 0 on the neck, smooth in between."""
    y = P[:, 1]
    z_jaw = JAW['z'] + (np.minimum(y, JAW['y_angle']) - JAW['y']) * JAW['slope'] + np.maximum(y - JAW['y_angle'], 0) * JAW['slope_back']
    return _smooth((P[:, 2] - z_jaw + 0.010) / 0.030)


def lift(P):
    """Warped copy of points P (n, 3)."""
    P = np.asarray(P, dtype=np.float64)
    out = P.copy()
    z = P[:, 2]
    ramp = _smooth((z - Z0) / (Z1 - Z0))
    side = 1.0 - _smooth((np.abs(P[:, 0]) - X_IN) / (X_OUT - X_IN))
    g = np.where(z >= Z1, 1.0, side)
    out[:, 2] = z + LIFT * ramp * g
    out[:, 1] = P[:, 1] - FWD * headness(P)
    return out
