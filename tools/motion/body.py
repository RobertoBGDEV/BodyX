"""One of the three sculpted bodies (Assets/Clay*), read for the rigging tools: its skin, its muscle labels, which
points belong to the arm, the leg, the trunk, and the middle of a limb at a height."""
import json
import os
import sys
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'anatomy-pipeline'))
import bxm_py  # noqa: E402

BODIES = {'clay': 'ClayStudio', 'fit': 'ClayFit', 'woman': 'ClayFitWoman'}
ARM_GROUPS = ('biceps', 'triceps', 'forearms', 'hands', 'shoulders')


class Body:
    def __init__(self, key):
        self.key = key
        self.dir = os.path.join(ROOT, 'Assets', BODIES[key])
        m = bxm_py.read(os.path.join(self.dir, 'surface.bxm'))[1]['body_surface']
        self.P, self.N, self.I = m['positions'], m['normals'], m['indices']
        with open(os.path.join(self.dir, 'surface_labels.json')) as f:
            names = json.load(f)['labels']
        with open(os.path.join(ROOT, 'Assets', 'Anatomy', 'catalog.json')) as f:
            self.catalog = {s['id']: s for s in json.load(f)['structures']}
        self.label = np.fromfile(os.path.join(self.dir, 'surface_labels.bin'), '<u2')
        self.names = [n.split('#')[0] for n in names]
        self.groups = [(self.catalog.get(n) or {}).get('group', n) for n in self.names]
        self.name = np.array(self.names)[self.label]
        self.group = np.array(self.groups)[self.label]
        # the borders are cut into the mesh, so neighbours can be two points in one place: weld them
        _, first, w = np.unique(np.round(self.P * 1e6).astype(np.int64), axis=0, return_index=True, return_inverse=True)
        self.weld = w.ravel()
        self.first = first
        self.n = len(first)
        self.WI = self.weld[self.I]
        self.WP = self.P[first]
        self.wname, self.wgroup = self.name[first], self.group[first]
        T = self.WI
        E = np.r_[T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]
        E = np.unique(np.sort(E, 1), axis=0)
        self.E = E[E[:, 0] != E[:, 1]]
        a, b, c = self.WP[T[:, 0]], self.WP[T[:, 1]], self.WP[T[:, 2]]
        ar = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 6
        self.area = np.bincount(T.ravel(), np.repeat(ar, 3), self.n)
        self._parts()

    def component(self, keep, seed):
        """points of keep that the mesh joins to the seed point without leaving keep"""
        e = self.E[keep[self.E].all(1)]
        A = coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(self.n, self.n))
        c = connected_components(A, False)[1]
        return keep & (c == c[seed])

    def _parts(self):
        P, g, nm = self.WP, self.wgroup, self.wname
        side = np.sign(P[:, 0])
        self.arm, self.leg = np.zeros(self.n, bool), np.zeros(self.n, bool)
        for s in (1, -1):
            x = P[:, 0] * s
            hand = np.argmax(np.where(P[:, 1] < 0.95, x, -9))
            for top in np.arange(1.20, 1.0, -0.01):         # as high as the arm is still free of the chest
                low = self.component((P[:, 1] < top) & (x > 0.1), hand)
                if not (low & np.isin(g, ('abs', 'obliques', 'glutes', 'quads', 'lats', 'back', 'core'))).sum() > 200:
                    break
            self.arm |= low
            self.arm |= (x > 0.08) & (P[:, 1] >= top) & np.isin(g, ARM_GROUPS)
            self.free = top
        # bare skin round the elbow and shoulder joins its neighbours
        A = coo_matrix((np.ones(2 * len(self.E)), (np.r_[self.E[:, 0], self.E[:, 1]], np.r_[self.E[:, 1], self.E[:, 0]])),
                       shape=(self.n, self.n)).tocsr()
        deg = np.maximum(np.asarray(A.sum(1)).ravel(), 1)
        a = self.arm.astype(float)
        for _ in range(12):
            a = np.where(np.isin(g, ('bone', 'none')) & (P[:, 1] >= self.free), A @ a / deg, a)
        self.arm = a > 0.5
        self.side = side
        self.adj, self.deg = A, deg

    def middle(self, keep, at, axis, half=0.006):
        """centre of the skin's cross-section through `at`, square to `axis`: middle of its outline by area"""
        d = (self.WP - at) @ axis
        k = keep & (np.abs(d) < half)
        q, w = self.WP[k], self.area[k]
        return (q * w[:, None]).sum(0) / w.sum() if len(q) else np.asarray(at, float)
