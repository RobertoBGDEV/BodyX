"""
Training-target regions: the gym-level grouping shared by the studio renderer (ID maps), the skin
cutaway patches and the apps. A training target (Content/content.json) lists anatomical base names;
muscles not listed fall back to the closest target of their group. Indices are 1-based in target
order, 0 = not tappable (bone, head, jaw, eyes).
"""
import re
import numpy as np

GROUP_FALLBACK = {
    'chest': 'pec_mid', 'shoulders': 'delt_side', 'traps': 'traps_upper', 'lats': 'lats',
    'upper_back': 'rhomboids', 'rotator_cuff': 'rotator_cuff', 'serratus': 'serratus', 'biceps': 'biceps',
    'triceps': 'triceps_short', 'abs': 'rectus_abdominis', 'obliques': 'obliques', 'lower_back': 'erectors',
    'glutes': 'glute_med', 'quads': 'vasti', 'hamstrings': 'hamstrings', 'adductors': 'adductors',
    'calves': 'deep_calf', 'shins': 'tibialis_anterior', 'neck': 'neck_flexors', 'deep_hip': 'deep_rotators',
    'hip_flexors': 'hip_flexors', 'deep_core': 'transversus', 'feet': 'foot_intrinsics', 'pelvic_floor': 'pelvic_floor',
    'breathing': 'diaphragm', 'hands': 'hand_intrinsics',
}

# The atlas's oblique meshes include the aponeurosis over the front of the abdomen; on the surface
# that is where the six-pack shows. Blender coordinates: x lateral, -y front, z up.
ABS_SHEET = lambda c: (np.abs(c[:, 0]) < 0.082) & (c[:, 1] < 0) & (c[:, 2] > 0.93) & (c[:, 2] < 1.30)
SPLITS = {
    'External abdominal oblique muscle': ('rectus_abdominis', ABS_SHEET),
    'Internal abdominal oblique muscle': ('rectus_abdominis', ABS_SHEET),
}


class Regions:
    def __init__(self, content):
        self.targets = content['targets']
        self.tid = {t['id']: i + 1 for i, t in enumerate(self.targets)}
        self.base_to_region = {}
        for i, t in enumerate(self.targets):
            for b in t['bases']:
                self.base_to_region[b.strip('()')] = i + 1

    def region_of(self, s):
        """Training-target index (1-based) for a catalog structure, 0 if not tappable."""
        if s['tissue'] not in ('muscle', 'connective'):
            return 0
        r = self.base_to_region.get(s['base'])
        if r:
            return r
        if s['tissue'] != 'muscle':
            return 0
        if s['group'] == 'forearms':
            b = s['base'].lower()
            return self.tid['forearm_extensors'] if re.search(r'extensor|supinator|abductor pollicis longus', b) else self.tid['forearm_flexors']
        fb = GROUP_FALLBACK.get(s['group'])
        return self.tid[fb] if fb else 0

    def target_id(self, index):
        return self.targets[index - 1]['id'] if index > 0 else None
