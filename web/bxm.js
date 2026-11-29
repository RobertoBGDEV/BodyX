// Decoder for BodyX mesh packs (body.bxm), shared format with the iOS app.
// Layout: "BXM1" | u32 headerLength | JSON header | binary blob (4-byte aligned arrays).
import * as THREE from 'three';

function octDecode(x, y) {
  let nx = x / 32767, ny = y / 32767;
  let nz = 1 - Math.abs(nx) - Math.abs(ny);
  if (nz < 0) {
    const ox = nx, oy = ny;
    nx = (1 - Math.abs(oy)) * (ox >= 0 ? 1 : -1);
    ny = (1 - Math.abs(ox)) * (oy >= 0 ? 1 : -1);
  }
  const l = Math.hypot(nx, ny, nz) || 1;
  return [nx / l, ny / l, nz / l];
}

export async function loadBXM(url, onProgress) {
  const res = await fetch(url);
  const buf = await res.arrayBuffer();
  return parseBXM(buf);
}

export function parseBXM(buf) {
  const dv = new DataView(buf);
  const magic = String.fromCharCode(dv.getUint8(0), dv.getUint8(1), dv.getUint8(2), dv.getUint8(3));
  if (magic !== 'BXM1') throw new Error('Not a BXM1 file');
  const hlen = dv.getUint32(4, true);
  const header = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 8, hlen)));
  const base = 8 + hlen;
  const { min, max } = header.bounds;
  const ext = [max[0] - min[0], max[1] - min[1], max[2] - min[2]];
  const meshes = header.meshes.map((m) => {
    const n = m.vertexCount;
    const q = new Uint16Array(buf, base + m.positions, n * 3);
    const pos = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) for (let k = 0; k < 3; k++) pos[i * 3 + k] = min[k] + (q[i * 3 + k] / 65535) * ext[k];
    const on = new Int16Array(buf, base + m.normals, n * 2);
    const nrm = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) { const d = octDecode(on[i * 2], on[i * 2 + 1]); nrm.set(d, i * 3); }
    const hu = new Uint16Array(buf, base + m.uvs, n * 2);
    const uv = new Float32Array(n * 2);
    for (let i = 0; i < n * 2; i++) uv[i] = THREE.DataUtils.fromHalfFloat(hu[i]);
    const ot = new Int16Array(buf, base + m.tangents, n * 3);
    const tan = new Float32Array(n * 4);
    for (let i = 0; i < n; i++) { const d = octDecode(ot[i * 3], ot[i * 3 + 1]); tan.set([d[0], d[1], d[2], ot[i * 3 + 2] < 0 ? -1 : 1], i * 4); }
    const idx = m.index32 ? new Uint32Array(buf, base + m.indices, m.indexCount) : new Uint16Array(buf, base + m.indices, m.indexCount);
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    g.setAttribute('normal', new THREE.BufferAttribute(nrm, 3));
    g.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
    g.setAttribute('tangent', new THREE.BufferAttribute(tan, 4));
    g.setIndex(new THREE.BufferAttribute(m.index32 ? new Uint32Array(idx) : new Uint16Array(idx), 1));
    m.submeshes.forEach((s, i) => g.addGroup(s.start, s.count, i));
    g.computeBoundingSphere();
    return { id: m.id, geometry: g, submeshes: m.submeshes };
  });
  return { header, meshes };
}
