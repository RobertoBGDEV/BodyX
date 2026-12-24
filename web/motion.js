// The body performing an exercise: reads the movements (Assets/<body>/motion_*.bin, written by tools/motion/bake.py,
// which describes the file) and works out where every bone and piece of equipment is at any moment. Pure functions (no
// page, no three.js): web/clay.js draws with them, web/motion.test.mjs checks them, and
// Packages/BodyXCore/Sources/BodyXCore/Motion.swift is the same thing for the iOS app.
//
// A pose is rows of eight numbers, one row a bone and then one a piece of equipment: turn (quaternion x y z w), place
// (metres) and size. A standing point x goes to size * turn(x - origin) + place.
export const ROW = 8;

export function parseMotion(buf) {
  const dv = new DataView(buf);
  if (String.fromCharCode(...new Uint8Array(buf, 0, 4)) !== 'BXP1') throw new Error('Not a movement file');
  const n = dv.getUint32(4, true), head = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 8, n)));
  return { bones: head.bones, parent: head.parent, origin: Float32Array.from(head.origin.flat()), unit: head.unit, moves: head.moves,
    data: new Int16Array(buf, 8 + n, (buf.byteLength - 8 - n) >> 1) };
}

const wrap = (t) => t - Math.floor(t);
// how far along its movement (0 the start, 1 the far end; round and round for a loop) a body is at t of the beat. An
// exercise you hold still keeps breathing: its movement is small and slow
export const progress = (move, t) => (move.loop ? wrap(wrap(t) * move.loop) : 0.5 - 0.5 * Math.cos(2 * Math.PI * wrap(t)));

function unitTurn(q, o) {
  const l = 1 / (Math.hypot(q[o], q[o + 1], q[o + 2], q[o + 3]) || 1);
  q[o] *= l; q[o + 1] *= l; q[o + 2] *= l; q[o + 3] *= l;
}
export const rowsOf = (pack, move) => pack.bones.length + move.props.length;
// the pose u (0 .. 1) of the way through a movement
export function poseAt(pack, move, u, out = new Float32Array(rowsOf(pack, move) * ROW)) {
  const { data, unit } = pack, rows = rowsOf(pack, move), w = rows * ROW;
  const x = Math.min(1, Math.max(0, u)) * (move.n - 1), i = Math.min(move.n - 2, Math.floor(x)), f = x - i;
  const a = move.at + i * w, b = a + w;
  for (let r = 0; r < w; r += ROW) {
    for (let k = 0; k < ROW; k++) out[r + k] = (data[a + r + k] * (1 - f) + data[b + r + k] * f) / (k < 4 ? unit.turn : k < 7 ? unit.place : unit.size);
    unitTurn(out, r);
  }
  return out;
}
// the standing body, as a pose
export function standing(pack) {
  const out = new Float32Array(pack.bones.length * ROW);
  for (let i = 0; i < pack.bones.length; i++) {
    out[ROW * i + 3] = out[ROW * i + 7] = 1;
    for (let k = 0; k < 3; k++) out[ROW * i + 4 + k] = pack.origin[3 * i + k];
  }
  return out;
}

// v turned by the quaternion at q[o], into out[at]; back: the other way
function turned(q, o, x, y, z, out, at, back = false) {
  const s = back ? -1 : 1, a = s * q[o], b = s * q[o + 1], c = s * q[o + 2], w = q[o + 3];
  const tx = 2 * (b * z - c * y), ty = 2 * (c * x - a * z), tz = 2 * (a * y - b * x);
  out[at] = x + w * tx + b * tz - c * ty;
  out[at + 1] = y + w * ty + c * tx - a * tz;
  out[at + 2] = z + w * tz + a * ty - b * tx;
}
// each bone as seen from the bone it hangs on (its turn, where it sits, its size), and back again
export function loosen(pack, pose, out = new Float32Array(pack.bones.length * ROW)) {
  pack.parent.forEach((p, i) => {
    const o = ROW * i, q = ROW * p;
    if (p < 0) { for (let k = 0; k < ROW; k++) out[o + k] = pose[o + k]; return; }
    const x = -pose[q], y = -pose[q + 1], z = -pose[q + 2], w = pose[q + 3], a = pose[o], b = pose[o + 1], c = pose[o + 2], d = pose[o + 3];
    out[o] = w * a + x * d + y * c - z * b; out[o + 1] = w * b - x * c + y * d + z * a;
    out[o + 2] = w * c + x * b - y * a + z * d; out[o + 3] = w * d - x * a - y * b - z * c;
    turned(pose, q, pose[o + 4] - pose[q + 4], pose[o + 5] - pose[q + 5], pose[o + 6] - pose[q + 6], out, o + 4, true);
    out[o + 7] = pose[o + 7];
  });
  return out;
}
export function fasten(pack, loose, out = new Float32Array(pack.bones.length * ROW)) {
  pack.parent.forEach((p, i) => {
    const o = ROW * i, q = ROW * p;
    if (p < 0) { for (let k = 0; k < ROW; k++) out[o + k] = loose[o + k]; return; }
    const x = out[q], y = out[q + 1], z = out[q + 2], w = out[q + 3], a = loose[o], b = loose[o + 1], c = loose[o + 2], d = loose[o + 3];
    out[o] = w * a + x * d + y * c - z * b; out[o + 1] = w * b - x * c + y * d + z * a;
    out[o + 2] = w * c + x * b - y * a + z * d; out[o + 3] = w * d - x * a - y * b - z * c;
    turned(out, q, loose[o + 4], loose[o + 5], loose[o + 6], out, o + 4);
    for (let k = 4; k < 7; k++) out[o + k] += out[q + k];
    out[o + 7] = loose[o + 7];
  });
  return out;
}
// f of the way from one loose pose to another: every joint turns the short way round
export function mix(a, b, f, out = new Float32Array(a.length)) {
  for (let o = 0; o < a.length; o += ROW) {
    let c = a[o] * b[o] + a[o + 1] * b[o + 1] + a[o + 2] * b[o + 2] + a[o + 3] * b[o + 3];
    const s = c < 0 ? -1 : 1;
    c = Math.min(1, c * s);
    const h = Math.acos(c), k = Math.sin(h);
    const u = k > 1e-3 ? Math.sin((1 - f) * h) / k : 1 - f, v = (k > 1e-3 ? Math.sin(f * h) / k : f) * s;
    for (let j = 0; j < 4; j++) out[o + j] = a[o + j] * u + b[o + j] * v;
    unitTurn(out, o);
    for (let j = 4; j < ROW; j++) out[o + j] = a[o + j] * (1 - f) + b[o + j] * f;
  }
  return out;
}
// the bones as three rows of four numbers each, which take a standing point straight to its place
export function matrices(pack, pose, out = new Float32Array(pack.bones.length * 12)) {
  for (let i = 0; i < pack.bones.length; i++) {
    const o = ROW * i, m = 12 * i, [x, y, z, w] = [pose[o], pose[o + 1], pose[o + 2], pose[o + 3]], k = pose[o + 7];
    out[m] = k * (1 - 2 * (y * y + z * z)); out[m + 1] = k * 2 * (x * y - z * w); out[m + 2] = k * 2 * (x * z + y * w);
    out[m + 4] = k * 2 * (x * y + z * w); out[m + 5] = k * (1 - 2 * (x * x + z * z)); out[m + 6] = k * 2 * (y * z - x * w);
    out[m + 8] = k * 2 * (x * z - y * w); out[m + 9] = k * 2 * (y * z + x * w); out[m + 10] = k * (1 - 2 * (x * x + y * y));
    const a = pack.origin[3 * i], b = pack.origin[3 * i + 1], c = pack.origin[3 * i + 2];
    for (let r = 0; r < 3; r++) out[m + 4 * r + 3] = pose[o + 4 + r] - (out[m + 4 * r] * a + out[m + 4 * r + 1] * b + out[m + 4 * r + 2] * c);
  }
  return out;
}
// points moved by their bones: xyz in, xyz out; skin holds four bone numbers and four weights (255ths) a point, from
// point first on
export function skinned(points, skin, first, mats, out = new Float32Array(points.length)) {
  for (let v = 0, n = points.length / 3; v < n; v++) {
    const s = 8 * (first + v), x = points[3 * v], y = points[3 * v + 1], z = points[3 * v + 2];
    let a = 0, b = 0, c = 0;
    for (let j = 0; j < 4; j++) {
      const w = skin[s + 4 + j] / 255;
      if (!w) continue;
      const m = 12 * skin[s + j];
      a += w * (mats[m] * x + mats[m + 1] * y + mats[m + 2] * z + mats[m + 3]);
      b += w * (mats[m + 4] * x + mats[m + 5] * y + mats[m + 6] * z + mats[m + 7]);
      c += w * (mats[m + 8] * x + mats[m + 9] * y + mats[m + 10] * z + mats[m + 11]);
    }
    out[3 * v] = a; out[3 * v + 1] = b; out[3 * v + 2] = c;
  }
  return out;
}
