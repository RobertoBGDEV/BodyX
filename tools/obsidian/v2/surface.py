"""Re-tessellate smooth semantic interfaces on the continuous reconstructed surface."""

import json, struct
import numpy as np
from PIL import Image
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
import bxm_py as bx
import casts
from retopology import collar


def macro(entry):
    t = entry["target"] or ""
    side = entry["id"][-1:] if entry["id"] else ""
    if t in ("delt_side", "delt_front", "delt_rear"):
        t = "deltoid"
    if t.startswith("traps_"):
        t = "traps"
    if t in ("rotator_cuff", "teres_major"):
        t = "scapular"
    if t.startswith("pec_"):
        t = "pectoral"
    if t.startswith("triceps_"):
        t = "triceps"
    if t in ("brachialis", "brachioradialis", "forearm_extensors", "forearm_flexors"):
        t = "forearm"
    if t in ("erectors", "lats"):
        t = "dorsal"
    if t in ("glute_med", "glute_max"):
        t = "gluteal"
    if t == "gastrocnemius":
        t = "gastrocnemius"
    if t in ("soleus", "fibularis", "tibialis_anterior"):
        t = "lower leg"
    if t in ("sartorius", "adductors"):
        t = "adductors"
    if t == "rectus_abdominis":
        t = "abdomen"
    return t, side


def pack_surface(stage, h, M, cat, S, old, names, p, f, owner, uv, adj, deg, cast_folder=None):
    new = p
    entries = h["obsidian"]["regions"]
    groups = sorted(set(map(macro, entries)))
    lookup = np.array([groups.index(macro(r)) for r in entries])
    label = lookup[np.floor(np.median(uv, axis=1) * 128).astype(int)]
    score = np.zeros((len(p), len(groups)), dtype="f")
    for col in f.T:
        np.add.at(score, (col, label), 1)
    score /= np.maximum(score.sum(1, keepdims=True), 1)
    score[:, groups.index(("", ""))] *= 0.60
    for _ in range(86):
        score = 0.39 * score + 0.61 * (adj @ score) / deg[:, None]
    # Area weighting reduces mesh-density ripples along the contours.
    area = np.linalg.norm(
        np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]]), axis=1
    )
    mass = np.bincount(f.ravel(), weights=np.repeat(area, 3), minlength=len(p))
    nt = bx.vertex_normals(p, f)
    nearby = cKDTree(p)
    smoothed = np.empty_like(score)
    for block in np.array_split(np.arange(len(p)), 32):
        d, near = nearby.query(p[block], k=64)
        agree = np.einsum("ij,ikj->ik", nt[block], nt[near])
        w = np.exp(-0.5 * (d / 0.014) ** 2) * mass[near] * np.clip(agree, 0, 1) ** 3
        smoothed[block] = np.einsum("ij,ijk->ik", w, score[near]) / np.maximum(
            w.sum(1, keepdims=True), 1e-12
        )
    score = smoothed
    li, ri = groups.index(("pectoral", "l")), groups.index(("pectoral", "r"))
    total = score[:, li] + score[:, ri]
    left = 0.5 + 0.5 * np.tanh(p[:, 0] / 0.012)
    score[:, li] = total * left
    score[:, ri] = total * (1 - left)
    winner = score.argmax(1)
    ed, crossmap = np.unique(casts.edges(f), axis=0, return_inverse=True)
    crossmap = crossmap.reshape(3, -1).T
    A, B = ed.T
    i = winner[A]
    j = winner[B]
    cross = i != j
    a = score[A, i] - score[A, j]
    b = score[B, i] - score[B, j]
    frac = np.clip(a / np.where(abs(a - b) > 1e-9, a - b, 1), 0, 1)
    xe = new[A] + (new[B] - new[A]) * frac[:, None]
    flags = cross[crossmap]
    ct = flags.sum(1)

    # Preserve a small vocabulary of anatomical divisions. Suppress uncertain regions,
    # center-line back seams, lower-leg networks and separate lobes of the same muscle.
    def meaningful(i, j):
        (a, sa), (b, sb) = groups[i], groups[j]
        if not a or not b:
            return False
        if a == b:
            return a in ("pectoral",)
        return not (
            {a, b} <= {"forearm", "brachialis", "biceps"}
            or {a, b} <= {"dorsal", "traps", "scapular"}
            and "traps" not in (a, b)
        )

    enabled = np.array([meaningful(a, b) for a, b in zip(i, j)])
    segments = []
    face_edges = {}
    tri_junction = {}
    for ti in np.flatnonzero(ct >= 2):
        ee = crossmap[ti][flags[ti]]
        if len(ee) == 2:
            if enabled[ee].all():
                segments.append((ee[0], ee[1], ti))
        else:
            node = len(ed) + ti
            tri_junction[node] = xe[ee].mean(0)
            segments.extend((ei, node, ti) for ei in ee if enabled[ei])

    def location(ei):
        return xe[ei] if ei < len(ed) else tri_junction[ei]

    seen_nodes = {}
    nodes = []
    links = []
    for a, b, ti in segments:
        for v in (a, b):
            if v not in seen_nodes:
                seen_nodes[v] = len(nodes)
                nodes.append(v)
        links.append((seen_nodes[a], seen_nodes[b]))
    links = np.asarray(links)
    graph = coo_matrix(
        (np.ones(len(links)), links.T), shape=(len(nodes), len(nodes))
    ).tocsr()
    _, component = connected_components(graph, directed=False)
    length = np.linalg.norm(
        np.array([location(a) - location(b) for a, b, _ in segments]), axis=1
    )
    arc = np.bincount(component[links[:, 0]], weights=length)
    samples = []
    for (a, b, ti), le, (v, _) in zip(segments, length, links):
        if arc[component[v]] < 0.073:
            continue
        pa, pb = location(a), location(b)
        steps = max(1, int(np.ceil(le / 0.00065)))
        samples.extend(pa + (pb - pa) * np.linspace(0, 1, steps + 1)[:, None])
        face_edges.setdefault(ti, set()).update((a, b))
    print("inlay", len(face_edges), "triangles traversed", flush=True)
    disttree = cKDTree(samples)
    dist = np.minimum(0.09, disttree.query(new)[0])
    N = casts.cervical_normals(new, bx.vertex_normals(new, f))

    def partgeom(mask):
        faceids = np.flatnonzero(mask)
        ff = f[faceids]
        pp = new[ff].reshape(-1, 3).tolist()
        nn = N[ff].reshape(-1, 3).tolist()
        tex = np.stack([dist[ff] / 0.09, uv[faceids]], axis=2).reshape(-1, 2).tolist()
        changed = np.array([ti in face_edges for ti in faceids])
        allf = (np.arange(3 * len(ff)).reshape(-1, 3)[~changed]).tolist()
        for local in np.flatnonzero(changed):
            ti = faceids[local]
            corn = f[ti]
            ring = []
            weight = []
            mark = []
            for j0 in range(3):
                ring.append(3 * local + j0)
                weight.append(np.eye(3)[j0])
                ei = crossmap[ti, j0]
                if ei in face_edges[ti]:
                    j1 = (j0 + 1) % 3
                    t = frac[ei] if corn[j0] == ed[ei, 0] else 1 - frac[ei]
                    w = (1 - t) * np.eye(3)[j0] + t * np.eye(3)[j1]
                    mark.append(len(ring))
                    ring.append(len(pp))
                    weight.append(w)
                    pp.append(xe[ei])
                    nn.append(w @ N[corn])
                    tex.append([0.0, w @ uv[ti]])
            if len(mark) == 2 and len(ed) + ti not in face_edges[ti]:
                m, k = mark
                polys = [ring[m : k + 1], ring[k:] + ring[: m + 1]]
                for poly in polys:
                    for l in range(1, len(poly) - 1):
                        allf.append([poly[0], poly[l], poly[l + 1]])
            else:
                v = len(pp)
                center = tri_junction.get(len(ed) + ti, new[corn].mean(0))
                pp.append(center)
                nn.append(N[corn].mean(0))
                tex.append([0.0, uv[ti].mean()])
                allf.extend([[v, a, b] for a, b in zip(ring, ring[1:] + ring[:1])])
        pp = np.asarray(pp)
        nn = casts.unit(np.asarray(nn))
        tex = np.asarray(tex)
        packed, ix, inv = np.unique(
            np.round(np.c_[pp, nn, tex], 8),
            axis=0,
            return_index=True,
            return_inverse=True,
        )
        faces = inv[np.asarray(allf)]
        return pp[ix], nn[ix], tex[ix], faces, "obsidian"

    built = {k: partgeom(owner == i) for i, k in enumerate(names)}
    neck = collar(M["head"])
    hp, hn, hf, eye = casts.prepare(cast_folder or stage, "lansdowne-heracles", neck)
    for name, mask, kind in [("head", ~eye, "graphite"), ("eyes", eye, "smoky_quartz")]:
        inds, inv = np.unique(hf[mask], return_inverse=True)
        built[name] = (
            hp[inds],
            hn[inds],
            np.zeros((len(inds), 2)),
            inv.reshape(-1, 3),
            kind,
        )
    lo = np.array(h["bounds"]["min"])
    hi = np.array(h["bounds"]["max"])
    bounds = (lo.copy(), hi.copy())
    for pp, *_ in built.values():
        lo = np.minimum(lo, pp.min(0))
        hi = np.maximum(hi, pp.max(0))
    h["bounds"] = cat["bounds"] = dict(min=lo.tolist(), max=hi.tolist())
    payload = bytearray()

    def append(data):
        payload.extend(bytes((-len(payload)) % 4))
        start = len(payload)
        payload.extend(data)
        return start

    def quant(p):
        return np.rint(np.clip((p - lo) / (hi - lo), 0, 1) * 65535).astype("<u2")

    for record in h["meshes"]:
        k = record["id"]
        nv = record["vertexCount"]
        ni = record["indexCount"]
        if k not in built:
            for name, size in [
                ("positions", nv * 6),
                ("normals", nv * 4),
                ("uvs", nv * 4),
                ("tangents", nv * 6),
                ("indices", ni * (4 if record["index32"] else 2)),
            ]:
                off = record[name]
                data = old[off : off + size]
                if name == "positions" and not (
                    np.array_equal(lo, bounds[0]) and np.array_equal(hi, bounds[1])
                ):
                    data = quant(M[k]["positions"]).tobytes()
                record[name] = append(data)
            continue
        pp, nn, tt, ff, kind = built[k]
        t = casts.unit(
            np.cross(
                nn, np.where((abs(nn[:, 2]) < 0.95)[:, None], [0, 0, 1], [1, 0, 0])
            )
        )
        record.update(
            vertexCount=len(pp),
            indexCount=ff.size,
            index32=len(pp) > 65535,
            submeshes=[dict(material=kind, start=0, count=ff.size)],
        )
        for name, data in [
            ("positions", quant(pp)),
            ("normals", bx.oct_encode(nn)),
            ("uvs", tt.astype("<f2")),
            ("tangents", np.c_[bx.oct_encode(t), np.ones(len(pp), dtype="<i2")]),
            ("indices", ff.astype("<u4" if record["index32"] else "<u2")),
        ]:
            record[name] = append(data.tobytes())
        S[k].update(
            min=pp.min(0).round(5).tolist(),
            max=pp.max(0).round(5).tolist(),
            radius=round(float(np.linalg.norm(np.ptp(pp, axis=0)) / 2), 4),
            triangles=len(ff),
        )
    h["obsidian"]["version"] = 2
    hj = json.dumps(h, separators=(",", ":")).encode()
    hj += b" " * (-len(hj) % 4)
    (stage / "body_obsidian.bxm").write_bytes(
        b"BXM1" + struct.pack("<I", len(hj)) + hj + payload
    )
    (stage / "catalog_obsidian.json").write_text(json.dumps(cat, separators=(",", ":")))
    u = (np.arange(1024) + 0.5) * 0.09 / 1024
    line = 1 - casts.smooth((u - 0.00070) / 0.00055)
    rgb = (1 - line[:, None]) * [27, 30, 33] + line[:, None] * [176, 185, 185]
    Image.fromarray(np.tile(rgb.astype("uint8"), (8, 1, 1))).save(
        stage / "obsidian-ramp.png"
    )
    print("finished", len(payload), flush=True)
