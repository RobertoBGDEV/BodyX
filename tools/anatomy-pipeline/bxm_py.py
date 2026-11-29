"""Minimal numpy reader for BodyX mesh packs (BXM1), used by the pipeline tools."""
import json, struct
import numpy as np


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
        meshes[m['id']] = dict(positions=pos, indices=idx, submeshes=m['submeshes'])
    return header, meshes
