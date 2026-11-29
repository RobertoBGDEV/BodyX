"""Minimal numpy reader for BodyX mesh packs (BXM1), used by the pipeline tools."""
import json, struct
import numpy as np


def oct_decode(o):
    """Octahedral normal decoding (same as web/bxm.js and the Swift decoder)."""
    x, y = o[:, 0].copy(), o[:, 1].copy()
    z = 1 - np.abs(x) - np.abs(y)
    neg = z < 0
    ox, oy = x[neg].copy(), y[neg].copy()
    x[neg] = (1 - np.abs(oy)) * np.where(ox >= 0, 1, -1)
    y[neg] = (1 - np.abs(ox)) * np.where(oy >= 0, 1, -1)
    v = np.stack([x, y, z], 1)
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


def read(path):
    data = open(path, 'rb').read()
    assert data[:4] == b'BXM1', 'not a BXM1 file'
    hlen = struct.unpack('<I', data[4:8])[0]
    header = json.loads(data[8:8 + hlen].decode())
    base = 8 + hlen
    lo = np.array(header['bounds']['min']); hi = np.array(header['bounds']['max'])
    meshes = {}
    for m in header['meshes']:
        n = m['vertexCount']
        q = np.frombuffer(data, '<u2', n * 3, base + m['positions']).reshape(-1, 3).astype(np.float64)
        pos = lo + q / 65535 * (hi - lo)
        it = '<u4' if m['index32'] else '<u2'
        idx = np.frombuffer(data, it, m['indexCount'], base + m['indices']).reshape(-1, 3).astype(np.int64)
        on = np.frombuffer(data, '<i2', n * 2, base + m['normals']).reshape(-1, 2).astype(np.float64) / 32767
        uv = np.frombuffer(data, '<f2', n * 2, base + m['uvs']).reshape(-1, 2).astype(np.float64)
        meshes[m['id']] = dict(positions=pos, normals=oct_decode(on), uvs=uv, indices=idx, submeshes=m['submeshes'])
    return header, meshes
