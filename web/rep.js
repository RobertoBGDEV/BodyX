// How a rep moves: the timing every moving graphic shares, how hard each muscle works at any moment of it, and the
// little figures of the joints. Pure functions (no page, no three.js): web/clay.js draws with them, web/rep.test.mjs
// checks them, and Packages/BodyXCore/Sources/BodyXCore/Rep.swift is the same thing for the iOS app.
//
// Everything moves on one beat of BEAT seconds: out (0 to 0.5) and back (0.5 to 1), slowing at both ends, together
// with the light round the body. An exercise's phases (Content/content.json research.phases) are one of
//   positions   places along the way: the first at the start of the movement, the last at the end of it
//   directions  the way out, then the way back: each has an equal share of the beat
//   hold        nothing moves
export const BEAT = 8;
export const LEVELS = ['minimal', 'low', 'moderate', 'high'];
const LEVEL = { minimal: 0.12, low: 0.35, moderate: 0.62, high: 0.92 };
const clamp01 = (x) => Math.min(1, Math.max(0, x));
const wrap = (t) => t - Math.floor(t);

// how far along the movement (0 the start, 1 the end) at t of the beat
export const travel = (kind, t) => (kind === 'hold' ? 1 : 0.5 - 0.5 * Math.cos(2 * Math.PI * wrap(t)));
// the moment of the beat (on the way out) at which the movement has come p of the way
export const timeAt = (p) => Math.acos(1 - 2 * clamp01(p)) / (2 * Math.PI);

// where the rep is on the phase columns, 0 .. n - 1 (whole numbers: the middle of a column)
export function along(kind, n, t) {
  if (n < 2 || kind === 'hold') return 0;
  if (kind === 'positions') return travel(kind, t) * (n - 1);
  return Math.min(n - 1, Math.max(0, wrap(t) * n - 0.5));
}
export const phaseAt = (kind, n, t) => {
  if (n < 2 || kind === 'hold') return 0;
  return kind === 'positions' ? Math.round(along(kind, n, t)) : Math.min(n - 1, Math.floor(wrap(t) * n));
};

// how hard a muscle works at t, 0 .. 1, or null when no study or estimate says. Between two phases that are both
// known it moves from one to the other; a phase nobody has looked at takes the level of the whole lift
export function effortAt(muscle, research, t) {
  const all = LEVEL[muscle.overall?.level] ?? null;
  const at = research.phases.map((p) => LEVEL[muscle.phases.find((x) => x.phase === p.id)?.level] ?? null);
  if (!at.some((x) => x != null)) return all;
  const x = along(research.rep, at.length, t), i = Math.min(at.length - 1, Math.floor(x)), j = Math.min(at.length - 1, i + 1);
  const a = at[i] ?? all, b = at[j] ?? all;
  if (a == null) return b;
  if (b == null) return a;
  const f = x - i;
  return a + (b - a) * f * f * (3 - 2 * f);
}
export const levelOf = (lv) => (lv?.level ? LEVELS.indexOf(lv.level) + 1 : 0);          // 1 .. 4, 0 unknown

// ---- the joints. Each figure is a person seen from the side, facing right (side: from the front; turn: from above).
// still: the parts that stay; at: the joint; rest: where the swinging part points at 0 degrees; dir: which way it
// turns as the number grows (1 clockwise on the screen); len: its length. Angles are screen degrees, 0 to the right,
// growing clockwise (y goes down). body: how to say it.
export const DIALS = {
  elbow: { at: [46, 56], still: [[46, 56, 46, 18]], rest: 90, dir: -1, len: 34 },
  knee: { at: [56, 50], still: [[56, 50, 56, 12]], rest: 90, dir: 1, len: 38 },
  hip: { at: [42, 54], still: [[42, 54, 42, 26]], head: [42, 15], rest: 90, dir: -1, len: 36 },
  lean: { at: [40, 56], still: [[40, 56, 40, 92]], rest: -90, dir: 1, len: 32, head: true },
  shoulder: { at: [48, 40], still: [[48, 40, 48, 86]], head: [48, 25], rest: 90, dir: -1, len: 34 },
  side: { at: [46, 38], still: [[46, 38, 34, 38], [40, 38, 40, 84]], head: [40, 23], rest: 90, dir: -1, len: 34 },
  turn: { at: [58, 66], still: [[58, 66, 20, 66]], head: [39, 66], rest: -90, dir: 1, len: 38 },
  ankle: { at: [34, 72], still: [[34, 72, 34, 24]], rest: 0, dir: -1, len: 34 },
};
const rad = (d) => (d * Math.PI) / 180;
export const screenAngle = (dial, deg) => DIALS[dial].rest + DIALS[dial].dir * deg;
export function tip(dial, deg, r) {
  const d = DIALS[dial], a = rad(screenAngle(dial, deg));
  return [d.at[0] + r * Math.cos(a), d.at[1] + r * Math.sin(a)];
}
const f1 = (x) => (Math.round(x * 10) / 10).toString();
// the arc the swinging part draws between two angles
export function arcPath(dial, a, b, r) {
  const p = tip(dial, a, r), q = tip(dial, b, r), big = Math.abs(b - a) > 180 ? 1 : 0;
  const sweep = (b - a) * DIALS[dial].dir > 0 ? 1 : 0;
  return `M${f1(p[0])} ${f1(p[1])}A${r} ${r} 0 ${big} ${sweep} ${f1(q[0])} ${f1(q[1])}`;
}
export const movement = (rom) => Math.abs(rom.swing[1] - rom.swing[0]);                // degrees of movement
export const heldAt = (rom) => (movement(rom) < 0.5 ? Math.abs(rom.swing[0]) : null);
export const swingAt = (rom, p) => rom.swing[0] + (rom.swing[1] - rom.swing[0]) * p;

// one joint's figure: the range it moves through as a soft band, the still part, and the swinging part in a group
// (class swing) that turns about the joint: set its transform to turnOf(rom, p) as the rep moves
export const turnOf = (rom, p) => {
  const d = DIALS[rom.dial];
  return `rotate(${f1(d.dir * swingAt(rom, p))} ${d.at[0]} ${d.at[1]})`;
};
export function dialSvg(rom, p = 0) {
  const d = DIALS[rom.dial], [x, y] = d.at, [a, b] = rom.swing, r = d.len - 8, held = heldAt(rom) != null;
  const [ex, ey] = [x + d.len * Math.cos(rad(d.rest)), y + d.len * Math.sin(rad(d.rest))];
  const still = d.still.map((s) => `<path class="still" d="M${s[0]} ${s[1]}L${s[2]} ${s[3]}"/>`).join('');
  const head = Array.isArray(d.head) ? `<circle class="head" cx="${d.head[0]}" cy="${d.head[1]}" r="6.5"/>` : '';
  const topHead = d.head === true ? `<circle class="head on" cx="${f1(ex + 11 * Math.cos(rad(d.rest)))}" cy="${f1(ey + 11 * Math.sin(rad(d.rest)))}" r="6.5"/>` : '';
  const band = held ? '' : `<path class="band" d="${arcPath(rom.dial, a, b, r)}"/>` +
    [a, b].map((v) => { const [tx, ty] = tip(rom.dial, v, d.len); return `<path class="end" d="M${x} ${y}L${f1(tx)} ${f1(ty)}"/>`; }).join('');
  return `<svg class="dial" viewBox="0 0 100 100" aria-hidden="true">${band}${head}${still}` +
    `<g class="swing" transform="${turnOf(rom, p)}"><path class="glow" d="M${x} ${y}L${f1(ex)} ${f1(ey)}"/><path class="limb" d="M${x} ${y}L${f1(ex)} ${f1(ey)}"/>${topHead}</g>` +
    `<circle class="joint" cx="${x}" cy="${y}" r="4"/></svg>`;
}
