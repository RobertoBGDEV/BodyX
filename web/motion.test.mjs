// The movements the web atlas plays (web/motion.js with Assets/<body>/motion_*.bin and skin.bin). node web/motion.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { ROW, fasten, loosen, matrices, mix, parseMotion, poseAt, progress, rowsOf, skinned, standing } from './motion.js';

const root = new URL('../', import.meta.url), file = (p) => { const b = readFileSync(new URL(p, root)); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); };
const BODIES = [['ClayStudio', 'clay'], ['ClayFit', 'clay_fit'], ['ClayFitWoman', 'clay_woman']];
const content = JSON.parse(readFileSync(new URL('Content/content.json', root)));
const headOf = (b) => { const n = new DataView(b).getUint32(4, true); return JSON.parse(new TextDecoder().decode(new Uint8Array(b, 8, n))); };
const props = new Set(headOf(file('Assets/Motion/props.bxm')).meshes.map((m) => m.id));
const near = (a, b, e, say) => { for (let i = 0; i < a.length; i++) assert.ok(Math.abs(a[i] - b[i]) < e, `${say} [${i}]: ${a[i]} and ${b[i]}`); };

for (const [folder, name] of BODIES) {
  const pack = parseMotion(file(`Assets/${folder}/motion_${name}.bin`)), N = pack.bones.length;
  test(`${folder}: every exercise has its movement, and its equipment is there`, () => {
    assert.deepEqual(Object.keys(pack.moves).sort(), content.exercises.map((e) => e.id).sort());
    for (const [id, m] of Object.entries(pack.moves)) {
      for (const k of m.props) assert.ok(props.has(k), `${id}: ${k}`);
      assert.ok(m.at + m.n * rowsOf(pack, m) * ROW <= pack.data.length, id);
      assert.ok(m.half.every((v) => v > 0.02 && v < 1.6), `${id}: camera ${m.half}`);
    }
  });
  test(`${folder}: the numbers make sense all the way through`, () => {
    for (const [id, m] of Object.entries(pack.moves)) for (let k = 0; k <= 40; k++) {
      const q = poseAt(pack, m, k / 40);
      for (let r = 0; r < q.length; r += ROW) {
        assert.ok(Math.abs(Math.hypot(q[r], q[r + 1], q[r + 2], q[r + 3]) - 1) < 1e-4, `${id}: a turn of length one`);
        assert.ok(q.subarray(r + 4, r + 7).every((v) => Math.abs(v) < 3.2), `${id}: a place near the body`);
        if (r < N * ROW) assert.ok(Math.abs(q[r + 7] - 1) < 0.2, `${id}: a bone keeps its size (${q[r + 7]})`);
      }
    }
  });
  test(`${folder}: a round-and-round movement ends where it starts, and none jumps`, () => {
    for (const [id, m] of Object.entries(pack.moves)) {
      const a = poseAt(pack, m, 0).slice(0, N * ROW), b = poseAt(pack, m, 1).slice(0, N * ROW);
      if (m.loop) near(matrices(pack, a), matrices(pack, b), 0.002, id);
      let was = null;
      for (let k = 0; k <= 200; k++) {
        const now = poseAt(pack, m, k / 200);
        if (was) for (let r = 0; r < N * ROW; r += ROW) for (let j = 4; j < 7; j++) assert.ok(Math.abs(now[r + j] - was[r + j]) < 0.05, `${id}: ${pack.bones[r / ROW]} jumps at ${k / 200}`);
        was = now;
      }
    }
  });
  test(`${folder}: limbs keep their length, also on the way into an exercise`, () => {
    const long = (q, a, b) => { const i = ROW * pack.bones.indexOf(a) + 4, j = ROW * pack.bones.indexOf(b) + 4; return Math.hypot(q[i] - q[j], q[i + 1] - q[j + 1], q[i + 2] - q[j + 2]); };
    const st = standing(pack), from = loosen(pack, st), pairs = ['_l', '_r'].flatMap((s) => [['arm', 'fore'], ['fore', 'hand'], ['thigh', 'shin'], ['shin', 'foot']].map((p) => p.map((n) => n + s)));
    for (const [id, m] of Object.entries(pack.moves)) for (const f of [0.2, 0.5, 0.8, 1]) {
      const q = fasten(pack, mix(from, loosen(pack, poseAt(pack, m, 0.3)), f));
      for (const [a, b] of pairs) assert.ok(Math.abs(long(q, a, b) - long(st, a, b)) < 0.012, `${id}: ${a} to ${b} at ${f}: ${long(q, a, b)} for ${long(st, a, b)}`);
    }
  });
  test(`${folder}: the skin's weights add up, and a standing body stays as it is`, () => {
    const skin = new Uint8Array(file(`Assets/${folder}/skin.bin`));
    assert.equal(skin.length % 8, 0);
    for (let o = 0; o < skin.length; o += 8) {
      assert.equal(skin[o + 4] + skin[o + 5] + skin[o + 6] + skin[o + 7], 255);
      for (let k = 0; k < 4; k++) assert.ok(skin[o + k] < N);
    }
    const p = Float32Array.from({ length: 3000 }, (_, i) => Math.sin(i * 7.3) * 0.5 + 0.8);
    near(skinned(p, skin, 100, matrices(pack, standing(pack))), p, 1e-5, 'standing');
  });
}

test('taking a pose apart and putting it together gives it back', () => {
  const pack = parseMotion(file('Assets/ClayStudio/motion_clay.bin')), m = pack.moves['back-squat'], N = pack.bones.length * ROW;
  const q = poseAt(pack, m, 0.7).slice(0, N);
  near(matrices(pack, fasten(pack, loosen(pack, q))), matrices(pack, q), 1e-4, 'back-squat');
  near(matrices(pack, fasten(pack, mix(loosen(pack, standing(pack)), loosen(pack, q), 1))), matrices(pack, q), 1e-3, 'at the end');
});
test('where a body is on the beat', () => {
  assert.equal(progress({ loop: 0 }, 0), 0);
  assert.ok(Math.abs(progress({ loop: 0 }, 0.5) - 1) < 1e-12);
  assert.ok(Math.abs(progress({ loop: 4 }, 0.3) - 0.2) < 1e-12);
});
