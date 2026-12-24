"""Goes through every movement on every body and says what looks wrong: limbs that fall short of what they hold, sudden
jumps, arms turned past what a forearm can do, sides that should mirror but do not, skin below the floor, and joint
bends far from the studied ones.
  python check.py [clay fit woman] [--only exercise-id ...]"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

import moves
from pose import SIDES, Rig

ROOT = Path(__file__).resolve().parents[2]
N = 17
# movements that work one side at a time, or whose sides do different things
ONE_SIDED = set('''cable-lateral-raise cable-external-rotation single-arm-dumbbell-row dumbbell-pronation-supination
farmers-carry band-finger-extension band-finger-spread hand-gripper side-plank side-plank-hip-abduction pallof-press dead-bug
bird-dog serratus-punch bulgarian-split-squat walking-lunge step-up cable-hip-abduction side-lying-hip-abduction clamshell
hip-hitch single-leg-rdl single-leg-box-squat seated-hip-external-rotation cable-hip-flexion copenhagen-adduction
band-hip-adduction resisted-foot-adduction band-foot-eversion short-foot toe-spread towel-toe-curl
inspiratory-muscle-training expiratory-muscle-training front-squat'''.split())
STAGGERED = set('cable-fly low-to-high-cable-fly face-pull overhead-cable-extension'.split())


def swings():
    out = {}
    for x in json.loads((ROOT / 'Content/content.json').read_text())['exercises']:
        for q in (x.get('research') or {}).get('rom', []):
            if q.get('swing') and q.get('dial') != 'turn':
                out.setdefault(x['id'], []).append((q['dial'], q['swing']))
    return out


def turn(A, B):
    """degrees between two sets of turns (bones may also swell a little)"""
    t = np.einsum('nij,nij->n', A, B) / np.sqrt(np.einsum('nij,nij->n', A, A) * np.einsum('nij,nij->n', B, B))
    return np.degrees(np.arccos(np.clip((3 * t - 1) / 2, -1, 1)))


def one(job):
    key, names = job
    r, out, studied = Rig(key), [], swings()
    ix, w, rest = r.ix[::40], r.w[::40] / 255.0, r.P[::40]
    for n in names:
        mv = moves.MOVES[n]
        bad = []
        ps = np.linspace(0, 1, N)
        Ps = [mv.pose(r, p) for p in ps]
        short = max((v for P in Ps for v in P.note.values()), default=0)
        if short > .004:
            bad.append('short %.3f %s' % (short, {k for P in Ps for k, v in P.note.items() if v > .004}))
        A = [P.angles() for P in Ps]
        tw = np.array([[P.turned(s) for s in SIDES] for P in Ps])
        if tw.min() < -128 or tw.max() > 100:
            bad.append('forearm turned %d..%d | %d..%d' % (tw[:, 0].min(), tw[:, 0].max(), tw[:, 1].min(), tw[:, 1].max()))
        if n not in ONE_SIDED:
            d = {k: max(abs(a['l'][k] - a['r'][k]) for a in A) for k in ('elbow', 'shoulder', 'wrist') + (() if n in STAGGERED else ('knee', 'hip', 'ankle'))}
            d['turn'] = np.abs(tw[:, 0] - tw[:, 1]).max()
            d = {k: round(v) for k, v in d.items() if v > 6}
            if d:
                bad.append('sides differ %s' % d)
        wr = max(max(a[s]['wrist'] for s in 'lr') for a in A)
        if wr > 93:
            bad.append('wrist %d' % wr)
        M = [P.bones() for P in Ps]
        R, t = np.array([[b[0] for b in q] for q in M]), np.array([[b[1] for b in q] for q in M])
        step = np.array([turn(R[i], R[i + 1]) for i in range(N - 1)])
        i, b = np.unravel_index(step.argmax(), step.shape)
        if step.max() > 40:
            from rig import BONES
            bad.append('jump %d deg in %s at %.2f' % (step.max(), BONES[b], ps[i]))
        low, jump, prev = 9, 0, None
        for i in range(N):
            q = np.zeros_like(rest)
            for j in range(4):
                q += (np.einsum('nij,nj->ni', R[i][ix[:, j]], rest) + t[i][ix[:, j]]) * w[:, j:j + 1]
            low = min(low, q[:, 1].min() - r.floor)
            if prev is not None:
                jump = max(jump, np.linalg.norm(q - prev, axis=1).max())
            prev = q
        if low < -.045:
            bad.append('under the floor by %.3f' % -low)
        import props
        base = min([(props.mesh(m)[0] @ Rp.T * 1 + at)[:, 1].min() for P in Ps[:1] for m, at, Rp, st, _ in P.props if st is None] or [9]) - r.floor
        if min(low, base) > .03 and mv.focus is None:
            bad.append('lowest %.2f' % low)
        if jump > .22:
            bad.append('jump %.2f m' % jump)
        for dial, (a, b) in studied.get(n, []):
            have = [(A[i]['lean'],) if dial == 'lean' else [A[i][s][dial] for s in 'lr'] for i in (0, -1)]
            off = [min(abs(abs(v) - abs(g)) for v in h) for h, g in zip(have, (a, b))]
            if max(off) > 14:
                bad.append('%s %s>%s studied %d>%d' % (dial, [round(v) for v in have[0]], [round(v) for v in have[1]], a, b))
        if bad:
            out.append((n, key, bad))
    return out


if __name__ == '__main__':
    a = sys.argv[1:]
    only = a[a.index('--only') + 1:] if '--only' in a else list(moves.MOVES)
    keys = [x for x in (a[:a.index('--only')] if '--only' in a else a)] or ['clay', 'fit', 'woman']
    jobs = [(k, only[i::4]) for k in keys for i in range(4)]
    found = []
    with ProcessPoolExecutor(4) as ex:
        for f in ex.map(one, jobs):
            found += f
    found.sort(key=lambda f: (only.index(f[0]), f[1]))
    for n, k, bad in found:
        print('%-28s %-5s %s' % (n, k, '; '.join(bad)))
    print(len(found), 'of', len(keys) * len(only), 'have something to look at')
