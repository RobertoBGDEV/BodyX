"""Build the athletic candidate on a new tissue envelope. The V1 cage carries cut registration."""

from pathlib import Path
import json, struct, sys, subprocess
import bpy, numpy as np
from scipy.sparse import coo_matrix
import casts
from anatomical_envelope import reconstruct, proportion_pass

R = Path(__file__).resolve().parents[3]
src = R / "Assets/Fallback/Obsidian-V1"
stage = R / "out/obsidian-v2"
stage.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(R / "tools/anatomy-pipeline"))
import bxm_py as bx

raw = (src / "body_obsidian.bxm").read_bytes()
hlen = struct.unpack_from("<I", raw, 4)[0]
old = raw[8 + hlen :]
h, M = bx.read(src / "body_obsidian.bxm")
cat = json.loads((src / "catalog_obsidian.json").read_text())
S = {s["id"]: s for s in cat["structures"]}
names = [k for k in M if k.startswith("skin_")]


def shell():
    points = []
    faces = []
    owners = []
    uv = []
    start = 0
    for j, k in enumerate(names):
        m = M[k]
        p = m["positions"]
        f = m["indices"]
        points.append(p)
        faces.append(f + start)
        uv.append(m["uvs"][f, 1])
        owners.extend([j] * len(f))
        start += len(p)
    p, inv = np.unique(np.vstack(points), axis=0, return_inverse=True)
    return p, inv[np.vstack(faces)], np.array(owners), np.vstack(uv)


p, f, owner, uv = shell()
if not (stage / "lansdowne-heracles.p").exists():
    subprocess.run(
        ["node", str(Path(__file__).with_name("decode.cjs")), str(stage)], check=True
    )
new = reconstruct(p, f, owner, names, M, S, stage)
# Stabilize the junction of the overlapping anatomical charts on the continuous welded skin.
edges = np.unique(casts.edges(f), axis=0)
e = np.vstack([edges, edges[:, ::-1]])
adj = coo_matrix((np.ones(len(e)), e.T), shape=(len(p), len(p))).tocsr()
deg = np.maximum(1, adj.sum(1).A1)
shift = new - p
for _ in range(3):
    shift = 0.61 * shift + 0.39 * (adj @ shift) / deg[:, None]
new = proportion_pass(p + shift)
np.savez(stage / "envelope.npz", p=p, new=new, f=f, owner=owner, uv=uv)
print("envelope", len(p), len(f), np.linalg.norm(shift, axis=1).max(), flush=True)
from retopology import register, collar, adjacency

interior = np.vstack(
    [
        m["positions"][m["indices"]]
        for k, m in M.items()
        if S[k]["tissue"] in ("bone", "muscle", "connective")
    ]
)
new, f, owner, uv = register(new, f, owner, uv, collar(M["head"]), interior)
p = new
adj, deg = adjacency(p, f)
np.savez(stage / "fresh-surface.npz", p=p, f=f, owner=owner, uv=uv)
from surface import pack_surface

pack_surface(stage, h, M, cat, S, old, names, p, f, owner, uv, adj, deg)
