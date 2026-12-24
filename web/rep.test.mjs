// node --test web/rep.test.mjs  (the same values are checked in Packages/BodyXCore/Tests/BodyXCoreTests/RepTests.swift)
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DIALS, along, arcPath, dialSvg, effortAt, heldAt, movement, phaseAt, swingAt, timeAt, tip, travel } from './rep.js';

const near = (a, b, e = 1e-6) => assert.ok(Math.abs(a - b) < e, `${a} is not ${b}`);
const content = JSON.parse(readFileSync(new URL('../Content/content.json', import.meta.url)));

test('the beat goes out and comes back, slowing at both ends', () => {
  near(travel('positions', 0), 0); near(travel('positions', 0.25), 0.5); near(travel('directions', 0.5), 1);
  near(travel('positions', 0.75), 0.5); near(travel('positions', 1), 0); near(travel('positions', 1.25), 0.5); near(travel('hold', 0.1), 1);
  for (const p of [0, 0.2, 0.5, 0.9, 1]) near(travel('positions', timeAt(p)), p);
});
test('places along the way: three columns, out and back', () => {
  near(along('positions', 3, 0), 0); near(along('positions', 3, 0.25), 1); near(along('positions', 3, 0.5), 2); near(along('positions', 3, 0.75), 1);
  assert.deepEqual([0, 0.25, 0.5, 0.75].map((t) => phaseAt('positions', 3, t)), [0, 1, 2, 1]);
});
test('the way out and the way back: half the beat each', () => {
  assert.deepEqual([0, 0.49, 0.51, 0.99].map((t) => phaseAt('directions', 2, t)), [0, 0, 1, 1]);
  near(along('directions', 2, 0.25), 0); near(along('directions', 2, 0.5), 0.5); near(along('directions', 2, 0.75), 1);
  assert.equal(phaseAt('hold', 1, 0.7), 0);
});
test('effort moves between known phases and falls back to the whole lift', () => {
  const research = { rep: 'positions', phases: [{ id: 'a' }, { id: 'b' }, { id: 'c' }] };
  const m = { overall: { level: 'moderate' }, phases: [{ phase: 'a', level: 'low' }, { phase: 'b', level: null }, { phase: 'c', level: 'high' }] };
  near(effortAt(m, research, 0), 0.35); near(effortAt(m, research, 0.25), 0.62); near(effortAt(m, research, 0.5), 0.92);
  near(effortAt({ overall: { level: 'low' }, phases: [] }, research, 0.3), 0.35);
  assert.equal(effortAt({ overall: null, phases: [] }, research, 0.3), null);
});
test('the joints turn the way a body does', () => {
  const [ex, ey] = DIALS.elbow.at;
  const bent = tip('elbow', 90, 10), over = tip('shoulder', 170, 10), knee = tip('knee', 90, 10), toes = tip('ankle', 20, 10), lean = tip('lean', 60, 10);
  assert.ok(bent[0] > ex + 9 && Math.abs(bent[1] - ey) < 1e-6, 'a bent elbow points forward');
  assert.ok(over[1] < DIALS.shoulder.at[1], 'a raised arm is above the shoulder');
  assert.ok(knee[0] < DIALS.knee.at[0], 'a bent knee takes the shin back');
  assert.ok(toes[1] < DIALS.ankle.at[1], 'lifted toes go up');
  assert.ok(lean[0] > DIALS.lean.at[0], 'the body leans forward');
  assert.match(arcPath('elbow', 0, 90, 26), /^M46 82A26 26 0 0 0 72 56$/);
});
test('every joint range in the content can be drawn', () => {
  let n = 0;
  for (const e of content.exercises) for (const q of e.research?.rom || []) {
    if (!q.dial) { assert.equal(q.swing, undefined); continue; }
    n++;
    assert.ok(DIALS[q.dial], q.dial);
    assert.equal(q.swing.length, 2);
    assert.ok(movement(q) <= 180 && q.swing.every((x) => Math.abs(x) <= 180), `${e.id} ${q.joint} ${q.swing}`);
    assert.ok(heldAt(q) != null || movement(q) >= 5, `${e.id} ${q.joint} hardly moves`);
    near(swingAt(q, 0), q.swing[0]); near(swingAt(q, 1), q.swing[1]);
    assert.doesNotMatch(dialSvg(q, 0.4), /NaN|undefined/);
  }
  assert.equal(n, 37);
});
test('every exercise says how its rep runs, and its hardest phase exists', () => {
  for (const e of content.exercises) {
    const r = e.research;
    assert.ok(['positions', 'directions', 'hold'].includes(r.rep), e.id);
    assert.equal(r.rep === 'hold', r.phases.length < 2, e.id);
    if (r.hardest) assert.ok(r.phases.some((p) => p.id === r.hardest.phase), e.id);
    for (const m of r.muscles) for (let t = 0; t < 1; t += 0.05) { const x = effortAt(m, r, t); assert.ok(x === null || (x >= 0.1 && x <= 1), `${e.id} ${m.name} ${x}`); }
  }
});
