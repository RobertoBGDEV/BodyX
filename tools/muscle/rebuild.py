"""
Rebuild a set of muscles from the atlas, one at a time, and write a review pack.

  python rebuild.py -- <out dir> --muscles id1,id2,... [--sides l,r] [--factor 1.35]
                       [--factors factors.json] [--pack Assets/Anatomy/body.bxm --catalog Assets/Anatomy/catalog.json]

For each muscle (in the order given, both sides): regenerate it from the atlas (musclelib), grow the
belly to its target volume (atlas volume x training factor, or a per-muscle factor from --factors),
push it out of the bones and of every muscle already rebuilt or lying deeper, then check:
  attachment   the ends lie within 2 mm of their origin / insertion bones
  volume       within 15 % of the target
  overlap      at most 1 mm inside bone or a neighbour
  mirror       left and right within 2 mm of mirror images (median)
Writes <out>/body.bxm + catalog.json (the atlas with the rebuilt muscles in place), report.json and
grids/<id>.npz (the regenerated grid, the base for hand-sculpt deltas).
"""
import sys
import os
import json
import time
import numpy as np
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import musclelib as ml  # noqa: E402

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
OUT = argv[0]


def opt(k, d):
    return type(d)(argv[argv.index('--' + k) + 1]) if '--' + k in argv else d


PACK = opt('pack', os.path.join(ml.REPO, 'Assets', 'Anatomy', 'body.bxm'))
CAT = opt('catalog', os.path.join(ml.REPO, 'Assets', 'Anatomy', 'catalog.json'))
FACTOR = opt('factor', 1.35)
FACTORS = json.load(open(opt('factors', ''))) if opt('factors', '') else {}
PRESET = opt('preset', '')
if PRESET:   # tools/muscle/data/build_presets.json: default, groups, families; explicit --factors win
    pr = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'build_presets.json')))[PRESET]
    FACTOR = pr.get('default', FACTOR)
    FACTORS = {**pr.get('groups', {}), **pr.get('families', {}), **FACTORS}
SPECS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'muscle_specs.json')))
SIDES = opt('sides', 'l,r').split(',')
_m = opt('muscles', '')
BASES = [b for b in (open(_m[1:]).read() if _m.startswith('@') else _m).replace('\n', ',').split(',') if b.strip()]
BASES = [b.strip() for b in BASES]
CONFORM = '--no-conform' not in argv
DCAP = opt('dcap', 0.035)     # most a muscle's surface may rise over its floor (m); the mass build uses 0.05
HMAX = opt('hmax', 0.06)
SOFT = '--soft' in argv       # saturate growth smoothly at DCAP (tanh) instead of clipping it flat
HSIG = tuple(float(x) for x in opt('hsig', '1.0,1.5').split(','))   # smoothing of the floor height (stations, around)
PEAKS = '--no-peaks' not in argv   # muscle_specs.json 'peak': where along the fibres the belly is fullest


def spec_of(b):
    """Per-muscle spec: the base id's own entry, else its family's (both deltoid parts share one)."""
    return SPECS.get(b) or SPECS.get(ml.family(b)) or {}
MIRROR = '--mirror' in argv   # build the left side only, the right side is its exact mirror image
if MIRROR:
    SIDES = ['l']
os.makedirs(os.path.join(OUT, 'grids'), exist_ok=True)
t0 = time.time()
pack = ml.Pack(PACK, CAT)
log = lambda *a: print('[%5.1fs]' % (time.time() - t0), *a, flush=True)


def smooth_grid_delta(D, K, N, sigma=1.0):
    D = D.reshape(K, N, 3)
    D = gaussian_filter(D, sigma=(sigma, sigma, 0), mode=('nearest', 'wrap', 'nearest'))
    return D.reshape(-1, 3)


report = {'factor_default': FACTOR, 'muscles': {}}
built = {}          # id -> (P, T, uv, tri_material)
for side in SIDES:
    done = []
    for b in BASES:
        sid = '%s_%s' % (b, side)
        if sid not in pack.M:
            log('skip (not in pack):', sid)
            continue
        P, T, mat, O, I, info = ml.attachment_patches(pack, sid)
        tendon_tri = (mat == 'tendon').astype(float)
        tv, cnt = np.zeros(len(P)), np.zeros(len(P))
        for i in range(3):
            np.add.at(tv, T[:, i], tendon_tri)
            np.add.at(cnt, T[:, i], 1)
        tv /= np.maximum(cnt, 1)
        notes = []
        if O is None or len(O) == 0:
            O = ml.fallback_end(P, I); notes.append('origin from shape (no bone contact)')
        if I is None or len(I) == 0:
            I = ml.fallback_end(P, O); notes.append('insertion from shape (no bone contact)')
        t = ml.geodesic_t(P, T, O, I)
        ts, G, tf = ml.build_grid(P, T, t, tv)
        K, N, _ = G.shape
        v_atlas = abs(ml.volume(P, T))
        fam = ml.family(b)
        fk = next((k for k in (b, fam, pack.S[sid].get('group')) if k in FACTORS), None)
        factor = float(FACTORS[fk]['factor'] if isinstance(FACTORS.get(fk), dict) else FACTORS[fk]) if fk else FACTOR
        target = v_atlas * factor
        pk = float(spec_of(b).get('peak', 0.5)) if PEAKS else 0.5
        prof = ml.belly_profile(tf, ts, peak=pk)
        bones_side = pack.side_bones(side)
        bidx = np.isin(np.array(pack.bones)[pack.BL], bones_side)
        BPs = pack.BP[bidx]
        btree = cKDTree(BPs)
        # floor: bones, muscles of other families already rebuilt, deeper atlas muscles
        Q0 = G.reshape(-1, 3)
        flo, fhi = Q0.min(0) - 0.06, Q0.max(0) + 0.06
        inbox = lambda Q: not (np.any(Q.max(0) < flo) or np.any(Q.min(0) > fhi))
        floor_ids, FPs, FTs, off = [], [], [], 0
        for k2, s2 in pack.S.items():
            if k2 == sid or k2 not in pack.M or ml.side_of(k2) not in (side, 'c'):
                continue
            if k2 in pack.bones:
                ok = k2 in bones_side
            elif s2['tissue'] in ('muscle', 'connective'):
                if ml.family(ml.base_id(k2)) == fam and k2 not in built:
                    continue     # sibling parts not built yet: the ray passes through them (no groove at the shared border)
                ok = True   # every other muscle: the inward ray only meets the ones beneath
            else:
                ok = False
            if not ok:
                continue
            Q, Tq = (built[k2][0], built[k2][1]) if k2 in built else (pack.M[k2]['positions'], pack.tris(k2, None)[0])
            if not inbox(Q):
                continue
            floor_ids.append(k2); FPs.append(Q); FTs.append(np.asarray(Tq) + off); off += len(Q)
        from mathutils.bvhtree import BVHTree as _B
        fbvh = _B.FromPolygons(np.vstack(FPs).tolist(), np.vstack(FTs).tolist())
        H, A = ml.floor_height_ray(G, fbvh, btree, BPs)
        dips = spec_of(b).get('dips', [])
        carve = None
        if dips:
            mult, carve = ml.dip_profile(ts, dips)
            prof = prof * mult
        dcap_b = float(spec_of(b).get('dcap', DCAP))     # a broad sheet (the lat) may rise further than a belly
        growfn = lambda g: ml.grow_floor(G, prof, H, A, g, hmax=HMAX, dcap=dcap_b, carve=carve, soft=SOFT, hsig=HSIG)
        g, v0, vg = ml.solve_growth_fn(G, ts, growfn, target)
        o_b = [bb for bb in info.get('origin_bones', []) if bb in pack.M]
        i_b = [bb for bb in info.get('insertion_bones', []) if bb in pack.M]
        from mathutils.bvhtree import BVHTree

        def contacts(X):
            lo, hi = X.min(0) - 0.01, X.max(0) + 0.01
            near = []
            for k2, s2 in pack.S.items():
                if k2 == sid or s2['tissue'] not in ('muscle', 'connective') or k2 not in pack.M:
                    continue
                if ml.side_of(k2) not in (side, 'c'):
                    continue
                Q = pack.M[k2]['positions']
                if np.any(Q.max(0) < lo) or np.any(Q.min(0) > hi):
                    continue
                deeper = s2['layer'] > pack.S[sid]['layer']
                if k2 in done or (deeper and k2 not in built and ml.base_id(k2) not in BASES):
                    near.append(k2)
            bone_near = [bb for bb in bones_side if not (np.any(pack.M[bb]['positions'].max(0) < lo) or np.any(pack.M[bb]['positions'].min(0) > hi))]
            bvhs = [BVHTree.FromPolygons(built[k2][0].tolist(), built[k2][1].tolist()) if k2 in built else pack.bvh([k2]) for k2 in near]
            return near, bone_near, bvhs

        def inflate_path():
            """Fallback for shapes one loop per station cannot hold (wide wrapped sheets, thin deep bellies):
            thicken the atlas mesh itself over its floor, keeping its topology and UVs."""
            To, mo = pack.tris(sid, None)
            Pw, Tw2, inv = ml.weld(pack.M[sid]['positions'], To)
            if len(Pw) != len(P):
                return None
            pv = np.sin(np.pi * ml.peak_warp(t, pk)) ** 0.6 * np.clip(1.0 - tv, 0, 1)
            if dips:
                pv = pv * ml.dip_profile(t, dips)[0]
            Hm, Nv, E = ml.mesh_floor_height(Pw, Tw2, fbvh)
            vol = lambda X: abs(ml.volume(X, Tw2))
            vA = vol(Pw)
            gfun = lambda gg: ml.inflate(Pw, E, pv, Hm, Nv, gg, hmax=HMAX, dcap=dcap_b, soft=SOFT)
            lo_, hi_ = 0.0, 0.25
            while vol(gfun(hi_)) < target and hi_ < 4.0:
                hi_ *= 2
            for _ in range(24):
                mid = 0.5 * (lo_ + hi_)
                lo_, hi_ = (mid, hi_) if vol(gfun(mid)) < target else (lo_, mid)
            gi = 0.5 * (lo_ + hi_)

            def contact(gg):
                X = gfun(gg)
                near_, bone_near_, bvhs_ = contacts(X)
                for it in range(3):
                    Y, nb, _ = ml.push_out(X, pack.bvh(bone_near_), gap=0.0006) if bone_near_ else (X, 0, 0)
                    nn = 0
                    for bvh in bvhs_:
                        Y, a, _ = ml.push_out(Y, bvh, gap=0.0004, reach=0.015)
                        nn += a
                    X = X + ml.lap_smooth(Y - X, E, 3)
                    if nb + nn == 0:
                        break
                if bone_near_:
                    X, _, _ = ml.push_out(X, pack.bvh(bone_near_), gap=0.0005)
                return X, vol(X), near_
            X, vf, near_ = contact(gi)
            for _ in range(3):
                if not (gi > 0 and abs(vf - target) > 0.03 * target and vf > vA):
                    break
                gi = float(np.clip(gi * (target - vA) / (vf - vA), 0.5 * gi, 1.6 * gi))
                X, vf, near_ = contact(gi)
            return X, Tw2, inv, To, mo, vf, gi, near_

        def shape(g):
            """grow, push out of bones and neighbours, snap the ends, final unsmoothed push (caps included)"""
            G2 = growfn(g)
            near, bone_near, bvhs = contacts(G2.reshape(-1, 3))
            X = G2.reshape(-1, 3)
            for it in range(3):
                Y, nb, _ = ml.push_out(X, pack.bvh(bone_near), gap=0.0006) if bone_near else (X, 0, 0)
                nn = 0
                for bvh in bvhs:
                    Y, a, _ = ml.push_out(Y, bvh, gap=0.0004, reach=0.015)
                    nn += a
                X = X + smooth_grid_delta(Y - X, K, N, 0.8)
                if nb + nn == 0:
                    break
            G3 = X.reshape(K, N, 3)
            if o_b and 'origin from shape (no bone contact)' not in notes:
                G3 = ml.snap_ends(G3, pack.bvh(o_b), (0, 1, 2), reach=0.02)
            if i_b and 'insertion from shape (no bone contact)' not in notes:
                G3 = ml.snap_ends(G3, pack.bvh(i_b), (K - 1, K - 2, K - 3), reach=0.02)
            Pg, Tg, uv, st, wid = ml.grid_mesh(G3, ts)
            if bone_near:
                Pg, _, _ = ml.push_out(Pg, pack.bvh(bone_near), gap=0.0005)
                G3 = Pg[:K * (N + 1)].reshape(K, N + 1, 3)[:, :N]
            Tg, vfinal = ml.orient_outward(Pg, Tg)
            return G3, Pg, Tg, uv, st, wid, vfinal, near, bone_near

        G3, Pg, Tg, uv, st, wid, vfinal, near, bone_near = shape(g)
        # contact handling changes the volume: one correction of the growth toward the target
        for _ in range(3):
            if not (g > 0 and abs(vfinal - target) > 0.03 * target and vfinal > v0):
                break
            g2 = float(np.clip(g * (target - v0) / (vfinal - v0), 0.5 * g, 1.6 * g))
            G3, Pg, Tg, uv, st, wid, vfinal, near, bone_near = shape(g2)
            g = g2
        tri_mat = np.where(ml.belly_profile(tf, ts)[st] < 0.25, 'tendon', 'muscle')
        method, ring_o, ring_i = 'grid', G3[0], G3[-1]
        if v0 < 0.7 * v_atlas or abs(vfinal - target) > 0.25 * target:
            res = inflate_path()
            if res is not None and abs(res[5] - target) < abs(vfinal - target):
                X, Tw2, inv, To, mo, vf, gi, near = res
                Pg, Tg, uv, tri_mat, wid = X[inv], To, pack.M[sid]['uvs'], mo, inv
                vfinal, g, method = vf, gi, 'inflate'
                ring_o = X[O] if len(O) else X[:1]
                ring_i = X[I] if len(I) else X[:1]
                notes.append('inflated atlas mesh (shape not representable as one loop per station)')
        if vfinal < 0.85 * v_atlas:
            notes.append('kept atlas mesh: rebuild lost volume (%.0f%% of atlas)' % (100 * vfinal / v_atlas))
            log('%-52s kept atlas (rebuild %.1f cm3 < atlas %.1f)' % (sid, vfinal * 1e6, v_atlas * 1e6))
            report['muscles'][sid] = dict(notes=notes, kept_atlas=True, volume_atlas_cm3=round(v_atlas * 1e6, 1),
                                          **{'pass': {'rebuilt': False}})
            continue
        built[sid] = (Pg, Tg, uv, tri_mat, wid)
        done.append(sid)
        # ---- checks
        # attachment: the closest third of each end ring to its own bones (or, for a head joining a shared
        # tendon, to the sibling it joins)
        def end_dist(ring, bone_ids, missing):
            if missing:
                sib = [kk for kk in built if kk != sid and ml.side_of(kk) == side and pack.S[kk]['group'] == pack.S[sid]['group']]
                if not sib:
                    return float('nan')
                d = cKDTree(np.vstack([built[kk][0] for kk in sib])).query(ring)[0]
            else:
                pts = np.vstack([pack.M[bb]['positions'] for bb in bone_ids]) if bone_ids else BPs
                d = cKDTree(pts).query(ring)[0]
            return float(np.median(np.sort(d)[:max(3, len(d) // 3)]))
        attach_o = end_dist(ring_o, o_b, 'origin from shape (no bone contact)' in notes)
        attach_i = end_dist(ring_i, i_b, 'insertion from shape (no bone contact)' in notes)
        pen_b, share_b = ml.penetration(Pg, pack.bvh(bone_near)) if bone_near else (0.0, 0.0)
        pen_atlas, _ = ml.penetration(P, pack.bvh(bone_near)) if bone_near else (0.0, 0.0)
        rep = dict(info={k: v for k, v in info.items() if k != 'spec'}, notes=notes, stations=int(K), loop_points=int(N),
                   volume_atlas_cm3=round(v_atlas * 1e6, 1), volume_regen_cm3=round(v0 * 1e6, 1), factor=factor,
                   volume_target_cm3=round(target * 1e6, 1), volume_final_cm3=round(vfinal * 1e6, 1),
                   method=method, growth=round(g, 4), attach_origin_mm=round(attach_o * 1e3, 2), attach_insertion_mm=round(attach_i * 1e3, 2),
                   bone_penetration_mm=round(pen_b * 1e3, 2), atlas_bone_penetration_mm=round(pen_atlas * 1e3, 2), neighbours=len(near))
        rep['volume_error_pct'] = round(100 * (vfinal - target) / target, 1)
        rep['pass'] = dict(attachment=bool(not (rep['attach_origin_mm'] > 2) and not (rep['attach_insertion_mm'] > 2)),
                           volume=bool(abs(rep['volume_error_pct']) <= 15), bone=bool(rep['bone_penetration_mm'] <= 1))
        report['muscles'][sid] = rep
        if method == 'grid':
            np.savez_compressed(os.path.join(OUT, 'grids', sid + '.npz'), grid=G3, stations=ts, tendon=tf, profile=prof)
        log('%-52s vol %6.1f -> %6.1f cm3 (x%.2f, err %+.1f%%)  attach %.1f/%.1f mm  bone %.1f mm  %s' % (
            sid, rep['volume_atlas_cm3'], rep['volume_final_cm3'], factor, rep['volume_error_pct'],
            rep['attach_origin_mm'], rep['attach_insertion_mm'], rep['bone_penetration_mm'],
            ('ok' if all(rep['pass'].values()) else 'CHECK ' + ','.join(k for k, v in rep['pass'].items() if not v)) + ('  [inflate]' if method == 'inflate' else '')))

# mirror check
for b in BASES:
    l, r = '%s_l' % b, '%s_r' % b
    if l in built and r in built:
        Pl, Pr = built[l][0], built[r][0] * [-1, 1, 1]  # noqa
        d, _ = cKDTree(Pr).query(Pl)
        report['muscles'][l]['mirror_median_mm'] = round(float(np.median(d)) * 1e3, 2)
        report['muscles'][l]['pass']['mirror'] = bool(report['muscles'][l]['mirror_median_mm'] <= 2)

# ---------------------------------------------------------------- mirror: right = left reflected across the midsagittal plane
if MIRROR:
    for k in [k for k in built if k.endswith('_l')]:
        kr = k[:-2] + '_r'
        if kr not in pack.M:
            continue
        P_, T_, uv_, tm_, wid_ = built[k]
        built[kr] = (P_ * np.array([-1.0, 1.0, 1.0]), T_[:, ::-1].copy(), uv_, tm_, wid_)
        report['muscles'][kr] = dict(report['muscles'][k], mirrored_from=k)
    SIDES = ['l', 'r']
    log('mirrored %d muscles to the right side' % sum(1 for k in built if k.endswith('_r')))

# ---------------------------------------------------------------- conform: everything not rebuilt moves out of the grown muscles
conformed = {}
if CONFORM and built:
    from mathutils.bvhtree import BVHTree
    for side in SIDES:
        ids = [k for k in built if ml.side_of(k) == side]
        if not ids:
            continue
        CP = np.vstack([built[k][0] for k in ids])
        offs = np.cumsum([0] + [len(built[k][0]) for k in ids])
        CT = np.vstack([built[k][1] + o for k, o in zip(ids, offs[:-1])])
        cb = BVHTree.FromPolygons(CP.tolist(), CT.tolist())
        lo, hi = CP.min(0) - 0.005, CP.max(0) + 0.005
        for k, s2 in pack.S.items():
            if k in built or k in pack.bones or k not in pack.M or s2['tissue'] not in ('muscle', 'connective'):
                continue
            if ml.side_of(k) not in (side, 'c'):
                continue
            Pk = conformed.get(k, pack.M[k]['positions'])
            sel = np.where(np.all((Pk >= lo) & (Pk <= hi), axis=1))[0]
            if not len(sel):
                continue
            D = np.zeros_like(Pk)
            hitm = np.zeros(len(Pk), bool)
            for i in sel:
                p = Pk[i]
                loc, nrm, _, d = cb.find_nearest(p.tolist(), 0.04)
                if loc is None:
                    continue
                loc, nrm = np.array(loc), np.array(nrm)
                sd = (p - loc) @ nrm
                if sd < 0.0004:
                    D[i] = loc + nrm * 0.0004 - p
                    hitm[i] = True
            if not hitm.any():
                continue
            # spread the push over the mesh so sheets move as a piece, not as spikes
            Tk = pack.M[k]['indices'].reshape(-1, 3)
            Pw, Tw_, inv = ml.weld(Pk, Tk)
            E = ml.edges_of(Tw_)
            Dw = np.zeros((len(Pw), 3)); np.add.at(Dw, inv, D)
            cnt = np.zeros(len(Pw)); np.add.at(cnt, inv, 1); Dw /= np.maximum(cnt, 1)[:, None]
            fixed = np.zeros(len(Pw), bool); fixed[inv[hitm]] = True
            for _ in range(12):
                acc = np.zeros_like(Dw); deg = np.zeros(len(Pw))
                np.add.at(acc, E[:, 0], Dw[E[:, 1]]); np.add.at(acc, E[:, 1], Dw[E[:, 0]])
                np.add.at(deg, E[:, 0], 1); np.add.at(deg, E[:, 1], 1)
                Dn = acc / np.maximum(deg, 1)[:, None]
                Dw = np.where(fixed[:, None], Dw, 0.5 * Dw + 0.5 * Dn)
            conformed[k] = Pk + Dw[inv]
    report['conformed'] = {k: round(float(np.linalg.norm(conformed[k] - pack.M[k]['positions'], axis=1).max() * 1e3), 1) for k in conformed}
    log('conformed %d structures (max push %.1f mm)' % (len(conformed), max(report['conformed'].values(), default=0)))

# ---------------------------------------------------------------- the review pack: atlas + rebuilt muscles
out_meshes = []
cat = pack.catalog
S = {s['id']: s for s in cat['structures']}
for rec in pack.header['meshes']:
    k = rec['id']
    m = pack.M[k]
    if k in built:
        P, T, uv, tm, wid = built[k]
        order = np.argsort(tm != 'muscle', kind='stable')
        T, tm = T[order], tm[order]
        n_mus = int((tm == 'muscle').sum())
        sub = [('muscle', 0, n_mus * 3)] + ([('tendon', n_mus * 3, (len(T) - n_mus) * 3)] if len(T) > n_mus else [])
        N_ = ml.welded_normals(P, T, wid)
        lo, hi = P.min(0), P.max(0)
        S[k].update(center=((lo + hi) / 2).round(4).tolist(), min=lo.round(4).tolist(), max=hi.round(4).tolist(),
                    radius=round(float(np.linalg.norm(hi - lo) / 2), 4), triangles=int(len(T)), rebuilt=True)
    else:
        P, T, uv, N_ = m['positions'], m['indices'].reshape(-1, 3), m['uvs'], m['normals']
        sub = [(s['material'], s['start'], s['count']) for s in m['submeshes']]
        if k in conformed:
            P = conformed[k]
            N_ = ml.welded_normals(P, T, ml.weld(P, T)[2])
    Tg, Sg = ml.bxm_py.tangents(P, N_, uv, T)
    out_meshes.append(dict(id=k, P=P, N=N_, UV=uv, T=Tg, S=Sg, I=T, sub=sub))
extra = {k: v for k, v in pack.header.items() if k not in ('format', 'version', 'bounds', 'upAxis', 'frontAxis', 'units', 'meshes')}
ml.bxm_py.write(os.path.join(OUT, 'body.bxm'), out_meshes, extra=extra)
json.dump(cat, open(os.path.join(OUT, 'catalog.json'), 'w'), separators=(',', ':'))
json.dump(report, open(os.path.join(OUT, 'report.json'), 'w'), indent=1)
fails = [k for k, r in report['muscles'].items() if not all(r['pass'].values())]
log('wrote', OUT, '| %d rebuilt, %d with checks to review' % (len(built), len(fails)))
