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


# ---------------------------------------------------------------- writing
def oct_encode(n):
    n = n / np.maximum(np.abs(n).sum(1, keepdims=True), 1e-12)
    xy = n[:, :2].copy()
    neg = n[:, 2] < 0
    xy[neg] = (1 - np.abs(xy[neg][:, ::-1])) * np.where(xy[neg] >= 0, 1, -1)
    return np.clip(np.round(xy * 32767), -32767, 32767).astype(np.int16)


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-12)


def vertex_normals(P, I):
    fn = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]])
    N = np.zeros_like(P)
    for k in range(3):
        np.add.at(N, I[:, k], fn)
    return _unit(N)


def tangents(P, N, UV, I):
    """Per-vertex tangent + handedness from the UV layout (same method as build_model.py)."""
    p0, p1, p2 = P[I[:, 0]], P[I[:, 1]], P[I[:, 2]]
    w0, w1, w2 = UV[I[:, 0]], UV[I[:, 1]], UV[I[:, 2]]
    e1, e2 = p1 - p0, p2 - p0
    d1, d2 = w1 - w0, w2 - w0
    r = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    r = np.where(np.abs(r) < 1e-12, 1e-12, r)
    sdir = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / r[:, None]
    tdir = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) / r[:, None]
    Ta, Ba = np.zeros_like(P), np.zeros_like(P)
    for j in range(3):
        np.add.at(Ta, I[:, j], sdir)
        np.add.at(Ba, I[:, j], tdir)
    T = Ta - N * (Ta * N).sum(1, keepdims=True)
    bad = np.linalg.norm(T, axis=1) < 1e-12
    T[bad] = np.cross(N[bad], [0, 0, 1.0]) + 1e-6
    T = _unit(T)
    S = np.where((np.cross(N, T) * Ba).sum(1) < 0, -1.0, 1.0)
    return T, S


def write(path, meshes, extra=None):
    """meshes: list of dict(id, P (Y-up, metres), N, UV, T, S, I (tri indices), sub=[(material, start, count)])."""
    allP = np.concatenate([m['P'] for m in meshes])
    bmin, bmax = allP.min(0) - 1e-4, allP.max(0) + 1e-4
    ext = bmax - bmin
    blob = bytearray()

    def put(arr):
        while len(blob) % 4:
            blob.append(0)
        off = len(blob)
        blob.extend(arr.tobytes())
        return off

    records = []
    for m in meshes:
        q = np.clip(np.round((m['P'] - bmin) / ext * 65535), 0, 65535).astype('<u2')
        n = oct_encode(m['N']).astype('<i2')
        uv = m['UV'].astype('<f2')
        tg = np.concatenate([oct_encode(m['T']).astype('<i2'), np.where(m['S'] < 0, -1, 1).astype('<i2')[:, None]], 1)
        it = '<u2' if len(m['P']) <= 65535 else '<u4'
        I = np.ascontiguousarray(m['I']).astype(it)
        records.append(dict(id=m['id'], vertexCount=int(len(m['P'])), indexCount=int(I.size), index32=it == '<u4',
                            positions=put(q), normals=put(n), uvs=put(uv), tangents=put(tg), indices=put(I),
                            submeshes=[dict(material=s, start=int(a), count=int(c)) for s, a, c in m['sub']]))
    header = dict(format='BXM', version=1, bounds=dict(min=bmin.round(6).tolist(), max=bmax.round(6).tolist()),
                  upAxis='y', frontAxis='+z', units='m', meshes=records, **(extra or {}))
    hj = json.dumps(header, separators=(',', ':')).encode()
    pad = (-(8 + len(hj))) % 4
    with open(path, 'wb') as f:
        f.write(b'BXM1')
        f.write(struct.pack('<I', len(hj) + pad))
        f.write(hj + b' ' * pad)
        f.write(bytes(blob))
    return header
