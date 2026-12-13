#!/usr/bin/env python3
"""Extract muscle attachment points from OpenSim .osim models.

Standard library only (xml.etree). Reads every .osim file in
tools/muscle/data/opensim/ (or the files given on the command line) and writes
tools/muscle/data/opensim_attachments.json.

For each model the output holds:
  * provenance: file, sha256, source URL, licence summary, credits, publications
  * bodies: name, parent body and joint, mesh (geometry) file names with scale
    factors, and the body frame's origin and rotation in ground in the model's
    default pose (all coordinates at their <default_value>)
  * muscles: name, type, side, basic architecture (max isometric force, optimal
    fibre length, tendon slack length, pennation), wrap objects, and the ordered
    path points. Each path point has its body, its location in that body's frame
    (metres, as stored in the file) and its location in ground in the default
    pose. "origin" is the first path point and "insertion" the last, which is
    the OpenSim convention (path order runs origin -> insertion).

Conditional path points (active only over a coordinate range) and moving path
points (location is a function of a coordinate) are flagged; a moving point's
location is evaluated at the default pose.

Usage:
    python3 tools/muscle/opensim_attachments.py            # all models
    python3 tools/muscle/opensim_attachments.py a.osim ... # chosen files
    python3 tools/muscle/opensim_attachments.py --show bic  # print matches
"""

import argparse
import hashlib
import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
OSIM_DIR = HERE / "data" / "opensim"
OUT_PATH = HERE / "data" / "opensim_attachments.json"

# Files were downloaded from the opensim-org/opensim-models GitHub repository,
# pinned to this commit (2025-11-05). See data/opensim_notes.md for licences.
COMMIT = "d9b05d470b1a481c222372c85b75772faf8f7792"
RAW = "https://raw.githubusercontent.com/opensim-org/opensim-models/" + COMMIT + "/"
SOURCES = {
    "Rajagopal2016.osim": {
        "source_url": RAW + "Models/Rajagopal/Rajagopal2016.osim",
        "upstream_project": "https://simtk.org/projects/full_body",
        "licence": "No licence text in the file or in the opensim-models repo. "
                   "SimTK full_body download licence reported as MIT, "
                   "Copyright (c) 2015 Stanford University (not verified "
                   "first-hand, simtk.org unreachable). See opensim_notes.md.",
        "citation": "Rajagopal A, Dembia CL, DeMers MS, Delp DD, Hicks JL, "
                    "Delp SL (2016) Full-body musculoskeletal model for "
                    "muscle-driven simulation of human gait. IEEE Trans Biomed "
                    "Eng 63(10):2068-2079. doi:10.1109/TBME.2016.2586891",
    },
    "RajagopalLaiUhlrich2023.osim": {
        "source_url": RAW + "Models/Rajagopal/RajagopalLaiUhlrich2023.osim",
        "upstream_project": "https://simtk.org/projects/full_body ; "
                            "https://simtk.org/projects/model-high-flex ; "
                            "https://simtk.org/projects/fbmodpassivecal",
        "licence": "No licence text in the file or repo. Upstream SimTK "
                   "packages reported as MIT (Stanford University 2015/2016/"
                   "2020), not verified first-hand. See opensim_notes.md.",
        "citation": "Rajagopal et al. 2016; Lai AKM, Arnold AS, Wakeling JM "
                    "(2017) Ann Biomed Eng doi:10.1007/s10439-017-1920-7; "
                    "Uhlrich SD et al. (2022) Sci Rep "
                    "doi:10.1038/s41598-022-13386-9",
    },
    "FullBodyModel_Hamner2010_v2_0.osim": {
        "source_url": RAW + "Models/Hamner/FullBodyModel_Hamner2010_v2_0.osim",
        "upstream_project": "https://simtk.org/projects/runningsim",
        "licence": "No licence text in the file or repo; upstream licence not "
                   "checked (simtk.org unreachable). Treat as unverified.",
        "citation": "Hamner SR, Seth A, Delp SL (2010) Muscle contributions to "
                    "propulsion and support during running. J Biomech "
                    "43(14):2709-2716",
    },
    "arm26.osim": {
        "source_url": RAW + "Models/Arm26/arm26.osim",
        "upstream_project": "https://github.com/opensim-org/opensim-models",
        "licence": "In-file <credits>: Creative Commons (CCBY 3.0), "
                   "http://creativecommons.org/licenses/by/3.0/ - adapted by "
                   "the OpenSim Development Team from the Holzbaur model.",
        "citation": "Holzbaur KRS, Murray WM, Delp SL (2005) A model of the "
                    "upper extremity for simulating musculoskeletal surgery "
                    "and analyzing neuromuscular control. Ann Biomed Eng "
                    "33(6):829-840",
    },
}

FUNCTION_TAGS = {
    "Constant", "LinearFunction", "PolynomialFunction", "SimmSpline",
    "NaturalCubicSpline", "PiecewiseLinearFunction", "PiecewiseConstantFunction",
    "StepFunction", "MultiplierFunction", "GCVSpline",
}

# --------------------------------------------------------------------------
# small linear algebra (3x3 as tuple of rows, vectors as tuples)
# --------------------------------------------------------------------------
I3 = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def mm(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3))
                 for i in range(3))


def mv(a, v):
    return tuple(sum(a[i][k] * v[k] for k in range(3)) for i in range(3))


def tr(a):
    return tuple(tuple(a[j][i] for j in range(3)) for i in range(3))


def vadd(a, b):
    return tuple(a[i] + b[i] for i in range(3))


def vscale(a, s):
    return tuple(x * s for x in a)


def axis_angle(axis, angle):
    n = math.sqrt(sum(x * x for x in axis))
    if n == 0.0 or angle == 0.0:
        return I3
    x, y, z = (c / n for c in axis)
    c, s = math.cos(angle), math.sin(angle)
    t = 1.0 - c
    return ((t * x * x + c, t * x * y - s * z, t * x * z + s * y),
            (t * x * y + s * z, t * y * y + c, t * y * z - s * x),
            (t * x * z - s * y, t * y * z + s * x, t * z * z + c))


def body_xyz(angles):
    """Body-fixed X-Y-Z Euler rotation (OpenSim <orientation>)."""
    a, b, c = angles
    return mm(mm(axis_angle((1, 0, 0), a), axis_angle((0, 1, 0), b)),
              axis_angle((0, 0, 1), c))


class Xform:
    """Rigid transform X_AB: R maps B-frame vectors to A, p is B's origin in A."""

    def __init__(self, R=I3, p=(0.0, 0.0, 0.0)):
        self.R, self.p = R, tuple(p)

    def __mul__(self, o):
        return Xform(mm(self.R, o.R), vadd(self.p, mv(self.R, o.p)))

    def inv(self):
        Rt = tr(self.R)
        return Xform(Rt, vscale(mv(Rt, self.p), -1.0))

    def apply(self, v):
        return vadd(self.p, mv(self.R, v))


# --------------------------------------------------------------------------
# OpenSim functions
# --------------------------------------------------------------------------
def floats(text):
    return [float(t) for t in (text or "").split()]


def simm_spline_coeffs(x, y):
    """Port of OpenSim SimmSpline::calcCoefficients (FMM end conditions)."""
    n = len(x)
    TINY = 1e-7
    b, c, d = [0.0] * n, [0.0] * n, [0.0] * n
    if n < 2:
        return b, c, d
    if n == 2:
        t = max(TINY, x[1] - x[0])
        b[0] = b[1] = (y[1] - y[0]) / t
        return b, c, d
    nm1, nm2 = n - 1, n - 2
    d[0] = max(TINY, x[1] - x[0])
    c[1] = (y[1] - y[0]) / d[0]
    for i in range(1, nm1):
        d[i] = max(TINY, x[i + 1] - x[i])
        b[i] = 2.0 * (d[i - 1] + d[i])
        c[i + 1] = (y[i + 1] - y[i]) / d[i]
        c[i] = c[i + 1] - c[i]
    b[0] = -d[0]
    b[nm1] = -d[nm2]
    c[0] = 0.0
    c[nm1] = 0.0
    if n > 3:
        d31 = max(TINY, x[3] - x[1])
        d20 = max(TINY, x[2] - x[0])
        d1 = max(TINY, x[nm1] - x[n - 3])
        d2 = max(TINY, x[nm2] - x[n - 4])
        d30 = max(TINY, x[3] - x[0])
        d3 = max(TINY, x[nm1] - x[n - 4])
        c[0] = c[2] / d31 - c[1] / d20
        c[nm1] = c[nm2] / d1 - c[n - 3] / d2
        c[0] = c[0] * d[0] * d[0] / d30
        c[nm1] = -c[nm1] * d[nm2] * d[nm2] / d3
    for i in range(1, n):
        t = d[i - 1] / b[i - 1]
        b[i] -= t * d[i - 1]
        c[i] -= t * c[i - 1]
    c[nm1] /= b[nm1]
    for j in range(nm1):
        i = nm2 - j
        c[i] = (c[i] - d[i] * c[i + 1]) / b[i]
    b[nm1] = (y[nm1] - y[nm2]) / d[nm2] + d[nm2] * (c[nm2] + 2.0 * c[nm1])
    for i in range(nm1):
        b[i] = (y[i + 1] - y[i]) / d[i] - d[i] * (c[i + 1] + 2.0 * c[i])
        d[i] = (c[i + 1] - c[i]) / d[i]
        c[i] *= 3.0
    c[nm1] *= 3.0
    d[nm1] = d[nm2]
    return b, c, d


def natural_spline_coeffs(x, y):
    """Natural cubic spline (zero second derivative at both ends)."""
    n = len(x)
    if n < 3:
        return simm_spline_coeffs(x, y)
    h = [x[i + 1] - x[i] for i in range(n - 1)]
    alpha = [0.0] * n
    for i in range(1, n - 1):
        alpha[i] = 3.0 / h[i] * (y[i + 1] - y[i]) - 3.0 / h[i - 1] * (y[i] - y[i - 1])
    l, mu, z = [1.0] * n, [0.0] * n, [0.0] * n
    for i in range(1, n - 1):
        l[i] = 2.0 * (x[i + 1] - x[i - 1]) - h[i - 1] * mu[i - 1]
        mu[i] = h[i] / l[i]
        z[i] = (alpha[i] - h[i - 1] * z[i - 1]) / l[i]
    b, c, d = [0.0] * n, [0.0] * n, [0.0] * n
    for j in range(n - 2, -1, -1):
        c[j] = z[j] - mu[j] * c[j + 1]
        b[j] = (y[j + 1] - y[j]) / h[j] - h[j] * (c[j + 1] + 2.0 * c[j]) / 3.0
        d[j] = (c[j + 1] - c[j]) / (3.0 * h[j])
    b[n - 1] = b[n - 2] + 2.0 * c[n - 2] * h[n - 2] + 3.0 * d[n - 2] * h[n - 2] ** 2
    return b, c, d


def make_cubic(x, y, coeffs):
    b, c, d = coeffs(x, y)
    n = len(x)

    def f(args):
        a = args[0]
        if a <= x[0]:
            return y[0] + (a - x[0]) * b[0]
        if a >= x[n - 1]:
            return y[n - 1] + (a - x[n - 1]) * b[n - 1]
        k = 0
        while k < n - 2 and a > x[k + 1]:
            k += 1
        dx = a - x[k]
        return y[k] + dx * (b[k] + dx * (c[k] + dx * d[k]))
    return f


def parse_function(el):
    """Return a callable taking a list of coordinate values, or None."""
    if el is None:
        return None
    tag = el.tag
    if tag == "Constant":
        v = float(el.findtext("value") or 0.0)
        return lambda args: v
    if tag == "LinearFunction":
        co = floats(el.findtext("coefficients")) or [1.0, 0.0]
        slope, icpt = co[0], (co[1] if len(co) > 1 else 0.0)
        return lambda args: slope * args[0] + icpt
    if tag == "PolynomialFunction":
        co = floats(el.findtext("coefficients")) or [1.0]

        def poly(args):
            acc = 0.0
            for cc in co:
                acc = acc * args[0] + cc
            return acc
        return poly
    if tag in ("SimmSpline", "NaturalCubicSpline"):
        x, y = floats(el.findtext("x")), floats(el.findtext("y"))
        return make_cubic(x, y, simm_spline_coeffs if tag == "SimmSpline"
                          else natural_spline_coeffs)
    if tag == "PiecewiseLinearFunction":
        x, y = floats(el.findtext("x")), floats(el.findtext("y"))

        def pwl(args):
            a = args[0]
            if len(x) == 1:
                return y[0]
            k = 0
            if a > x[0]:
                while k < len(x) - 2 and a > x[k + 1]:
                    k += 1
            return y[k] + (a - x[k]) * (y[k + 1] - y[k]) / (x[k + 1] - x[k])
        return pwl
    if tag == "PiecewiseConstantFunction":
        x, y = floats(el.findtext("x")), floats(el.findtext("y"))

        def pwc(args):
            a, val = args[0], y[0]
            for xi, yi in zip(x, y):
                if a >= xi:
                    val = yi
            return val
        return pwc
    if tag == "MultiplierFunction":
        inner = None
        holder = el.find("function")
        for ch in (list(holder) if holder is not None else list(el)):
            if ch.tag in FUNCTION_TAGS:
                inner = parse_function(ch)
                break
        scale = float(el.findtext("scale") or 1.0)
        if inner is None:
            return None
        return lambda args: scale * inner(args)
    return None


def child_function(el):
    if el is None:
        return None
    for ch in el:
        if ch.tag in FUNCTION_TAGS:
            return ch
    return None


# --------------------------------------------------------------------------
# model parsing
# --------------------------------------------------------------------------
def resolve_path(owner, path):
    """Resolve an OpenSim component path relative to an owner path."""
    path = (path or "").strip()
    if path.startswith("/"):
        return path.rstrip("/")
    parts = [p for p in owner.split("/") if p]
    for seg in path.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            if parts:
                parts.pop()
        else:
            parts.append(seg)
    return "/" + "/".join(parts)


def leaf(path):
    return (path or "").rstrip("/").split("/")[-1]


def tidy(v, nd=6):
    return [round(x, nd) + 0.0 for x in v]


def side_of(name, bodies):
    n = name.lower()
    if n.endswith("_r") or n.startswith("r_"):
        return "r"
    if n.endswith("_l") or n.startswith("l_"):
        return "l"
    sides = set()
    for b in bodies:
        b = b.lower()
        if b.endswith("_r") or b.startswith("r_"):
            sides.add("r")
        elif b.endswith("_l") or b.startswith("l_"):
            sides.add("l")
    return sides.pop() if len(sides) == 1 else None


class Model:
    def __init__(self, path):
        self.path = Path(path)
        self.root = ET.parse(self.path).getroot()
        self.model = self.root.find("Model")
        if self.model is None:
            raise ValueError(f"{path}: no <Model> element")
        self.version = self.root.get("Version")
        self.warnings = []
        self.frames = {"/ground": None}      # path -> (parent_path, Xform)
        self.bodies = {}                      # name -> element
        self.coords = {}                      # name -> default value
        self.coord_range = {}
        self.joint_of_child = {}
        self.world = {"/ground": Xform()}     # frame path -> X_G_frame
        self._read_bodies()
        self._read_joints()
        self._apply_couplers()
        self._solve_pose()

    # -- structure ---------------------------------------------------------
    def _offset_frames(self, owner_path, container):
        if container is None:
            return
        for fr in container:
            if fr.tag != "PhysicalOffsetFrame":
                continue
            fpath = owner_path + "/" + fr.get("name")
            parent = resolve_path(fpath, fr.findtext("socket_parent") or "..")
            X = Xform(body_xyz(floats(fr.findtext("orientation")) or [0, 0, 0]),
                      floats(fr.findtext("translation")) or [0, 0, 0])
            self.frames[fpath] = (parent, X)
            self._offset_frames(fpath, fr.find("components"))

    def _read_bodies(self):
        bs = self.model.find("BodySet/objects")
        if bs is None:
            raise ValueError(f"{self.path}: no BodySet (OpenSim 3.x format is not supported)")
        for b in bs:
            if b.tag != "Body":
                continue
            name = b.get("name")
            self.bodies[name] = b
            self.frames["/bodyset/" + name] = None
            self._offset_frames("/bodyset/" + name, b.find("components"))
        g = self.model.find("Ground")
        self._offset_frames("/ground", g.find("components") if g is not None else None)

    def _read_joints(self):
        self.joints = []
        js = self.model.find("JointSet/objects")
        for j in (js if js is not None else []):
            jpath = "/jointset/" + j.get("name")
            self._offset_frames(jpath, j.find("frames"))
            coords = []
            for c in j.findall("coordinates/Coordinate"):
                cname = c.get("name")
                self.coords[cname] = float(c.findtext("default_value") or 0.0)
                self.coord_range[cname] = floats(c.findtext("range"))
                coords.append(cname)
            parent = resolve_path(jpath, j.findtext("socket_parent_frame"))
            child = resolve_path(jpath, j.findtext("socket_child_frame"))
            self.joints.append({"el": j, "name": j.get("name"), "type": j.tag,
                                "parent": parent, "child": child, "coords": coords})

    def _apply_couplers(self):
        for cc in self.model.iter("CoordinateCouplerConstraint"):
            fn = parse_function(child_function(cc.find("coupled_coordinates_function")))
            ind = (cc.findtext("independent_coordinate_names") or "").split()
            dep = (cc.findtext("dependent_coordinate_name") or "").strip()
            if fn and dep in self.coords and all(i in self.coords for i in ind):
                self.coords[dep] = fn([self.coords[i] for i in ind])

    def base_body(self, fpath):
        """Return (body path, X_body_frame) for any frame path."""
        X = Xform()
        p = fpath
        seen = 0
        while self.frames.get(p) is not None:
            parent, Xpf = self.frames[p]
            X = Xpf * X
            p = parent
            seen += 1
            if seen > 50:
                raise ValueError("frame loop at " + fpath)
        if p not in self.frames:
            raise KeyError(f"unknown frame {fpath!r} (stopped at {p!r})")
        return p, X

    def joint_transform(self, jt):
        """X_FM for the joint at its default coordinates."""
        q = [self.coords.get(c, 0.0) for c in jt["coords"]]
        t = jt["type"]
        if t == "CustomJoint":
            R, p = I3, (0.0, 0.0, 0.0)
            st = jt["el"].find("SpatialTransform")
            for i, axname in enumerate(("rotation1", "rotation2", "rotation3",
                                        "translation1", "translation2", "translation3")):
                ax = st.find(f"TransformAxis[@name='{axname}']") if st is not None else None
                if ax is None:
                    continue
                fn = parse_function(child_function(ax))
                cn = (ax.findtext("coordinates") or "").split()
                if fn is None:
                    if cn:
                        self.warnings.append(f"{jt['name']}/{axname}: unsupported function, using 0")
                    continue
                val = fn([self.coords.get(c, 0.0) for c in cn] or [0.0])
                axis = floats(ax.findtext("axis")) or [0, 0, 0]
                if i < 3:
                    R = mm(R, axis_angle(axis, val))
                else:
                    n = math.sqrt(sum(a * a for a in axis)) or 1.0
                    p = vadd(p, vscale(axis, val / n))
            return Xform(R, p)
        if t == "WeldJoint":
            return Xform()
        if t == "PinJoint":
            return Xform(axis_angle((0, 0, 1), q[0] if q else 0.0))
        if t == "SliderJoint":
            return Xform(I3, (q[0] if q else 0.0, 0.0, 0.0))
        if t == "UniversalJoint":
            q = (q + [0.0, 0.0])[:2]
            return Xform(mm(axis_angle((1, 0, 0), q[0]), axis_angle((0, 1, 0), q[1])))
        if t in ("BallJoint", "GimbalJoint"):
            return Xform(body_xyz((q + [0.0] * 3)[:3]))
        if t == "FreeJoint":
            q = (q + [0.0] * 6)[:6]
            return Xform(body_xyz(q[:3]), q[3:])
        if t == "PlanarJoint":
            q = (q + [0.0] * 3)[:3]
            return Xform(axis_angle((0, 0, 1), q[0]), (q[1], q[2], 0.0))
        self.warnings.append(f"joint {jt['name']}: type {t} not supported, identity used")
        return Xform()

    def _solve_pose(self):
        pending = list(self.joints)
        while pending:
            progress = False
            for jt in list(pending):
                pbody, X_pb_pf = self.base_body(jt["parent"])
                if pbody not in self.world:
                    continue
                cbody, X_cb_cf = self.base_body(jt["child"])
                X_G_pf = self.world[pbody] * X_pb_pf
                X_G_cf = X_G_pf * self.joint_transform(jt)
                self.world[cbody] = X_G_cf * X_cb_cf.inv()
                self.joint_of_child[cbody] = (jt["name"], jt["type"], pbody)
                pending.remove(jt)
                progress = True
            if not progress:
                for jt in pending:
                    self.warnings.append(f"joint {jt['name']}: parent not connected to ground")
                break

    # -- output ------------------------------------------------------------
    def bodies_out(self):
        out = []
        for name, b in self.bodies.items():
            bpath = "/bodyset/" + name
            geoms = []
            for m in b.findall("attached_geometry/Mesh"):
                geoms.append({"mesh_file": m.findtext("mesh_file"),
                              "scale_factors": floats(m.findtext("scale_factors")) or [1, 1, 1],
                              "frame": name})
            for fr in b.iter("PhysicalOffsetFrame"):
                for m in fr.findall("attached_geometry/Mesh"):
                    geoms.append({"mesh_file": m.findtext("mesh_file"),
                                  "scale_factors": floats(m.findtext("scale_factors")) or [1, 1, 1],
                                  "frame": fr.get("name"), "note": "mesh is in this offset frame"})
            jn = self.joint_of_child.get(bpath)
            X = self.world.get(bpath)
            entry = {"name": name,
                     "mass_kg": float(b.findtext("mass") or 0.0),
                     "parent_body": leaf(jn[2]) if jn else None,
                     "joint": jn[0] if jn else None,
                     "joint_type": jn[1] if jn else None,
                     "geometry": geoms,
                     "wrap_objects": [w.get("name") for w in b.findall("WrapObjectSet/objects/*")]}
            if X is not None:
                entry["origin_in_ground_default_pose"] = tidy(X.p)
                entry["rotation_in_ground_default_pose"] = [tidy(r) for r in X.R]
            out.append(entry)
        return out

    def point_out(self, pp):
        frame = resolve_path("/", pp.findtext("socket_parent_frame") or pp.findtext("body") or "")
        if frame.startswith("/") and frame.count("/") == 1 and frame != "/ground" \
                and ("/bodyset" + frame) in self.frames:
            frame = "/bodyset" + frame               # bare body name
        body, X_b_f = self.base_body(frame)
        rec = {"name": pp.get("name"), "type": pp.tag, "body": leaf(body)}
        if frame != body:
            rec["frame"] = frame
        if pp.tag == "MovingPathPoint":
            loc, info = [], {}
            for ax in ("x", "y", "z"):
                cpath = pp.findtext(f"socket_{ax}_coordinate") or pp.findtext(f"{ax}_coordinate") or ""
                cname = leaf(cpath)
                fn = parse_function(child_function(pp.find(f"{ax}_location")))
                val = fn([self.coords.get(cname, 0.0)]) if fn else 0.0
                loc.append(val)
                info[f"{ax}_coordinate"] = cname
            rec["moving"] = info
            rec["note"] = "location is a function of a coordinate; value at default pose"
            loc_f = loc
        else:
            loc_f = floats(pp.findtext("location")) or [0.0, 0.0, 0.0]
        if pp.tag == "ConditionalPathPoint":
            cname = leaf(pp.findtext("socket_coordinate") or pp.findtext("coordinate") or "")
            rng = floats(pp.findtext("range"))
            q = self.coords.get(cname, 0.0)
            rec["conditional"] = {"coordinate": cname, "range": rng,
                                  "active_in_default_pose": bool(rng) and rng[0] <= q <= rng[-1]}
        loc_b = X_b_f.apply(loc_f) if frame != body else tuple(loc_f)
        rec["location"] = tidy(loc_b, 7)
        if body in self.world:
            rec["location_in_ground_default_pose"] = tidy(self.world[body].apply(loc_b))
        return rec

    def muscles_out(self):
        out = []
        fs = self.model.find("ForceSet/objects")
        for f in (fs if fs is not None else []):
            gp = f.find("GeometryPath")
            if gp is None:
                continue
            pts = [self.point_out(pp) for pp in gp.findall("PathPointSet/objects/*")]
            if not pts:
                continue
            spanned = []
            for p in pts:
                if p["body"] not in spanned:
                    spanned.append(p["body"])
            m = {"name": f.get("name"), "type": f.tag,
                 "is_muscle": "Muscle" in f.tag,
                 "side": side_of(f.get("name"), spanned),
                 "bodies_spanned": spanned}
            for key in ("max_isometric_force", "optimal_fiber_length",
                        "tendon_slack_length", "pennation_angle_at_optimal"):
                if f.findtext(key) is not None:
                    m[key] = float(f.findtext(key))
            m["wrap_objects"] = [w.findtext("wrap_object") for w in
                                 gp.findall("PathWrapSet/objects/PathWrap")]
            m["origin"] = {"point": pts[0]["name"], "body": pts[0]["body"],
                           "location": pts[0]["location"]}
            m["insertion"] = {"point": pts[-1]["name"], "body": pts[-1]["body"],
                              "location": pts[-1]["location"]}
            m["path_points"] = pts
            out.append(m)
        return out

    def to_json(self):
        src = SOURCES.get(self.path.name, {})
        muscles = self.muscles_out()
        try:
            rel = str(self.path.resolve().relative_to(HERE.parent.parent))
        except ValueError:
            rel = str(self.path)
        return {
            "model": self.model.get("name"),
            "file": rel,
            "sha256": hashlib.sha256(self.path.read_bytes()).hexdigest(),
            "osim_format_version": self.version,
            **src,
            "credits": " ".join((self.model.findtext("credits") or "").split()),
            "publications": " ".join((self.model.findtext("publications") or "").split()),
            "length_units": (self.model.findtext("length_units") or "").strip(),
            "gravity": floats(self.model.findtext("gravity")),
            "default_coordinates": {k: round(v, 6) for k, v in self.coords.items()},
            "n_bodies": len(self.bodies),
            "n_muscles": sum(1 for m in muscles if m["is_muscle"]),
            "n_path_actuators": len(muscles),
            "warnings": self.warnings,
            "bodies": self.bodies_out(),
            "muscles": muscles,
        }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("files", nargs="*", help=".osim files (default: data/opensim/*.osim)")
    ap.add_argument("-o", "--out", default=str(OUT_PATH))
    ap.add_argument("--show", action="append", default=[],
                    help="print muscles whose name contains this text")
    args = ap.parse_args(argv)
    files = [Path(f) for f in args.files] or sorted(OSIM_DIR.glob("*.osim"))
    if not files:
        sys.exit(f"no .osim files found in {OSIM_DIR}")
    models = []
    for f in files:
        m = Model(f).to_json()
        models.append(m)
        print(f"{f.name}: model={m['model']} bodies={m['n_bodies']} "
              f"muscles={m['n_muscles']} path_actuators={m['n_path_actuators']} "
              f"warnings={len(m['warnings'])}")
        for w in m["warnings"]:
            print("   warning:", w)
    doc = {
        "generated_by": "tools/muscle/opensim_attachments.py",
        "units": "metres; angles in radians",
        "conventions": (
            "location = path point in its body's frame as stored in the .osim. "
            "origin = first path point, insertion = last path point (OpenSim path order). "
            "location_in_ground_default_pose / origin_in_ground_default_pose use every "
            "coordinate at its <default_value>. Ground: +X anterior, +Y superior, "
            "+Z to the subject's right. See data/opensim_notes.md."),
        "models": models,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=1) + "\n")
    print(f"wrote {out} ({out.stat().st_size // 1024} KiB), "
          f"{sum(m['n_muscles'] for m in models)} muscles in {len(models)} models")
    for pat in args.show:
        for m in models:
            for mu in m["muscles"]:
                if pat.lower() in mu["name"].lower():
                    print(f"\n[{m['model']}] {mu['name']} ({mu['type']}) spans {mu['bodies_spanned']}")
                    for p in mu["path_points"]:
                        g = p.get("location_in_ground_default_pose")
                        flag = " conditional" if "conditional" in p else (" moving" if "moving" in p else "")
                        print(f"   {p['name']:<22} {p['body']:<12} {p['location']}  ground={g}{flag}")


if __name__ == "__main__":
    main()
