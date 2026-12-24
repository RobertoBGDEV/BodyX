#!/usr/bin/env python3
"""Look at the iOS app's body without a Mac: compile App/Sculpture/Pearl.metal with clang (shim/ stands in for the Metal
and RealityKit headers) and draw the app's own packs (Assets/Clay*/body_clay*.bxm) with it, through the camera, the light
values, the texture coordinates and the glow the app uses. It checks the shader's code and look, not the phone's exact
tones: the material is unlit, but RealityKit tone maps a little differently.

usage: python3 tools/looks/metal_check/draw.py OUT_DIR [scene ...]      (needs clang++, libglm-dev, numpy, Pillow)
scenes: body, breath_out, pullup, muscle, deep, map, woman (all by default), or an exercise's id, with where in the
movement (0 to 1) if you like: back-squat, barbell-bench-press@0.5. The app's movement files put the body there.
"""
import json, os, struct, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'anatomy-pipeline'))
import bxm_py  # noqa: E402

MAIN, HELPS, STEADIES = 0xeef2fa, 0x86a8ff, 0x66779f
CHART, DEEP, GLASS, SKIN, KIT = 1, 2, 4, 8, 32
FAR = 0.03


def borders(P, T):
    """BodyXCore MeshBorder.distances."""
    out = np.full(len(P), FAR)
    _, pid = np.unique(P, axis=0, return_inverse=True)
    pid = pid.ravel()
    E = pid[np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])]
    E = np.sort(E, 1)
    U, n = np.unique(E[E[:, 0] != E[:, 1]], axis=0, return_counts=True)
    U = U[n == 1]
    rep = np.zeros(pid.max() + 1, int); rep[pid] = np.arange(len(P))
    ends = {}
    for a, b in U:
        ends.setdefault(a, []).append(b); ends.setdefault(b, []).append(a)
    on = np.zeros(pid.max() + 1, bool); on[U.ravel()] = True
    out[on[pid]] = 0
    for t in T[on[pid[T]].any(1)]:
        for c in t:
            for e in ends.get(pid[c], ()):
                A, B = P[c], P[rep[e]]
                for v in t:
                    if not on[pid[v]]:
                        k = np.clip(np.dot(P[v] - A, B - A) / max(np.dot(B - A, B - A), 1e-12), 0, 1)
                        out[v] = min(out[v], np.linalg.norm(P[v] - A - k * (B - A)))
    return out


class Body:
    def __init__(self, folder, suffix):
        d = os.path.join(ROOT, 'Assets', folder)
        _, self.meshes = bxm_py.read(os.path.join(d, 'body_clay%s.bxm' % suffix))
        self.info = {s['id']: s for s in json.load(open(os.path.join(d, 'catalog_clay%s.json' % suffix)))['structures']}
        self.dir, self.pack = d, 'clay' + suffix
        self.border = {k: borders(m['positions'], m['indices']) for k, m in self.meshes.items() if self.info[k]['tissue'] == 'muscle' and self.info[k]['layer'] == 0}


def turned(q, v):
    t = 2 * np.cross(q[..., :3], v)
    return v + q[..., 3:] * t + np.cross(q[..., :3], t)


def perform(body, eid, u):
    """The body's meshes and the equipment that far into a movement, as BodyXCore Motion places them: positions and
    normals by mesh, the equipment's meshes, and the movement's camera."""
    raw = open(os.path.join(body.dir, 'motion_%s.bin' % body.pack), 'rb').read()
    n = struct.unpack('<I', raw[4:8])[0]
    head = json.loads(raw[8:8 + n]); num = np.frombuffer(raw, '<i2', offset=8 + n)
    mv, bones = head['moves'][eid], len(head['bones'])
    rows = num[mv['at']:mv['at'] + mv['n'] * (bones + len(mv['props'])) * 8].reshape(mv['n'], -1, 8).astype(float)
    x = u * (mv['n'] - 1); i = min(int(x), mv['n'] - 2)
    r = rows[i] * (1 - x + i) + rows[i + 1] * (x - i)
    q = r[:, :4] / np.linalg.norm(r[:, :4], axis=1, keepdims=True); p = r[:, 4:7] / head['unit']['place']; s = r[:, 7] / head['unit']['size']
    skin = np.fromfile(os.path.join(body.dir, 'skin_%s.bin' % body.pack), 'u1').reshape(-1, 8)
    at, P, N, origin = 0, {}, {}, np.array(head['origin'])
    for k, m in body.meshes.items():
        w = skin[at:at + len(m['positions'])]; at += len(w)
        b, a = w[:, :4], w[:, 4:, None] / 255
        P[k] = (a * (s[b][..., None] * turned(q[b], m['positions'][:, None] - origin[b]) + p[b])).sum(1)
        v = (a * turned(q[b], np.repeat(m['normals'][:, None], 4, 1))).sum(1)
        N[k] = v / np.linalg.norm(v, axis=1, keepdims=True)
    _, shapes = bxm_py.read(os.path.join(ROOT, 'Assets', 'Motion', 'props.bxm'))
    kit = []
    for j, name in enumerate(mv['props']):
        g, k = shapes[name], bones + j
        v = turned(q[k], g['normals'] / [1, max(s[k], 1e-6), 1])
        kit.append((turned(q[k], g['positions'] * [1, s[k], 1]) + p[k], v / np.linalg.norm(v, axis=1, keepdims=True), g['indices']))
    return P, N, kit, mv


def draw(exe, out, name, body, lights, eye, target, beat=0.5, size=(393, 852), scale=2, fov=30, chart=False, posed=None):
    """lights: id -> (colour, strength). The same choices as SculptureController.applyLight."""
    glass = any(body.info[k]['layer'] > 0 for k in lights)
    V, T, parts, nv, nt = [], [], [], 0, 0
    for k, m in body.meshes.items():
        s = body.info[k]
        deep = s['tissue'] == 'muscle' and s['layer'] > 0
        if deep and k not in lights:
            continue
        uv = np.stack([m['uvs'][:, 0], body.border.get(k, np.full(len(m['positions']), FAR))], 1)
        uv[(m['uvs'] == 0).all(1), 0] = -1000
        c, a = lights.get(k, (0, 0))
        kind = (CHART if chart else 0) + (DEEP if deep else GLASS if glass else 0) + (0 if s['tissue'] == 'muscle' else SKIN)
        at, up = (posed[0][k], posed[1][k]) if posed else (m['positions'], m['normals'])
        V.append(np.concatenate([at, up, uv], 1)); T.append(m['indices'] + nv)
        parts.append(struct.pack('<2I4f', nt, len(m['indices']), c, a, beat, kind))
        nv += len(m['positions']); nt += len(m['indices'])
    for at, up, T1 in posed[2] if posed else ():
        V.append(np.concatenate([at, up, np.full((len(at), 2), [0, FAR])], 1)); T.append(T1 + nv)
        parts.append(struct.pack('<2I4f', nt, len(T1), 0, 1, beat, KIT))
        nv += len(at); nt += len(T1)
    scene = os.path.join(out, name + '.bin')
    with open(scene, 'wb') as f:
        f.write(struct.pack('<6i12f', size[0] * scale, size[1] * scale, nv, nt, len(parts), 2, *eye, *target, fov, 3.0, beat, float(glass), 0, 0))
        f.write(np.concatenate(V).astype('<f4').tobytes()); f.write(np.concatenate(T).astype('<u4').tobytes()); f.write(b''.join(parts))
    subprocess.run([exe, scene, scene[:-4] + '.ppm'], check=True)
    Image.open(scene[:-4] + '.ppm').save(scene[:-4] + '.png')
    os.remove(scene); os.remove(scene[:-4] + '.ppm')
    print(name, flush=True)


def orbit(target, yaw, pitch, d, bias=0.0, fov=30):
    """OrbitState.eye, with the picture shifted up for a sheet as SculptureController.applyCamera does."""
    t = np.array(target, float)
    eye = t + d * np.array([np.sin(yaw) * np.cos(pitch), np.sin(pitch), np.cos(yaw) * np.cos(pitch)])
    f = (t - eye) / np.linalg.norm(t - eye); r = np.cross(f, [0, 1, 0]); r /= np.linalg.norm(r)
    shift = np.cross(r, f) * d * np.tan(np.radians(fov / 2)) * 2 * bias
    return eye - shift, t - shift


def main():
    out, want = sys.argv[1], sys.argv[2:]
    os.makedirs(out, exist_ok=True)
    exe = os.path.join(out, 'metal_check')
    subprocess.run(['clang++', '-std=c++17', '-O2', '-fms-extensions', '-D_MSC_EXTENSIONS', '-I' + os.path.join(HERE, 'shim'), '-Wno-everything',
                    os.path.join(HERE, 'main.cpp'), '-o', exe, '-lpthread'], check=True)
    man = Body('ClayStudio', '')
    content = json.load(open(os.path.join(ROOT, 'Content', 'content.json')))
    targets = {t['id']: [b.strip('()') for b in t['bases']] for t in content['targets']}
    level = {'minimal': .12, 'low': .35, 'moderate': .62, 'high': .92}

    def exercise(eid, body):
        e = next(x for x in content['exercises'] if x['id'] == eid)
        rows = {m['target']: m['overall'] and level.get(m['overall']['level']) for m in e['research']['muscles']}
        light = {}
        for role, col in [('stabilizer', STEADIES), ('secondary', HELPS), ('primary', MAIN)]:
            for m in e['muscles']:
                if m['role'] != role:
                    continue
                r = rows.get(m['target'])
                ids = [k for k, s in body.info.items() if s['base'] in targets[m['target']] and s['tissue'] == 'muscle']
                top = [k for k in ids if body.info[k]['layer'] == 0]
                for k in top or ids:
                    light[k] = (col, .16 + .98 * (r if r is not None else .47))
        return light
    of = lambda body, *names: [k for k, s in body.info.items() if s['base'] in names or s['id'] in names]
    group = lambda body, g: [k for k, s in body.info.items() if s['group'] == g and s['layer'] == 0]
    full = orbit((0, .88, 0), -.25, .05, 4.6)
    jobs = {
        'body': lambda: dict(body=man, lights={}, cam=full, beat=.5),
        'breath_out': lambda: dict(body=man, lights={}, cam=full, beat=1),
        'pullup': lambda: dict(body=man, lights={k: v for k, v in exercise('pull-up', man).items() if man.info[k]['layer'] == 0}, cam=orbit((0, 1.2, 0), np.pi - .35, .08, 3.4, .1)),
        'muscle': lambda: dict(body=man, lights={k: (MAIN, 1) for k in group(man, 'quads')}, cam=orbit((.12, .72, .02), .35, .1, 1.35, .15)),
        'deep': lambda: dict(body=man, lights={k: (MAIN, 1) for k, s in man.info.items() if s['base'].startswith('Psoas major')}, cam=orbit((0, 1.02, 0), .2, .08, 1.9, .1)),
        'map': lambda: dict(body=man, lights={k: (int(s['mapColor'].lstrip('#'), 16), 1) for k, s in man.info.items() if s.get('mapColor')}, cam=full, chart=True),
        'woman': lambda: (lambda w: dict(body=w, lights={k: (MAIN, 1) for k in group(w, 'glutes')}, cam=orbit((0, .9, 0), np.pi - .5, .05, 3.6, .1)))(Body('ClayFitWoman', '_woman')),
    }
    people = {'': man}

    def doing(what):
        eid, _, rest = what.partition('@')
        u, _, who = rest.partition(':')
        if who and who not in people:
            people[who] = Body(*{'fit': ('ClayFit', '_fit'), 'woman': ('ClayFitWoman', '_woman')}[who])
        body = people[who]
        posed = perform(body, eid, float(u or 0))
        # BodyMove.camera, between the bars and the resting sheet of a phone (SculptureController.room)
        h, top, low = 852, 59 + 112, 346
        free, k = 1 - (top + low) / h, np.tan(np.radians(15)); mv = posed[3]; w, t, d = mv['half']
        far = 1.06 * max(t / (k * free), w / (k * 393 / h)) + .6 * d
        return dict(body=body, lights=exercise(eid, body), posed=posed, cam=orbit(mv['look'], *np.radians(mv['camera']), min(far, 7.5), (low - top) / 2 / h))
    for n in want:
        if n not in jobs:
            jobs[n] = lambda n=n: doing(n)
    with ThreadPoolExecutor(2) as pool:
        for r in [pool.submit(lambda n: (lambda j: draw(exe, out, n, j['body'], j['lights'], *j['cam'], beat=j.get('beat', .5), chart=j.get('chart', False), posed=j.get('posed')))(jobs[n]()), n) for n in want or jobs]:
            r.result()


if __name__ == '__main__':
    main()
