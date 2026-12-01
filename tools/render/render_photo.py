"""
Photographic renders of the skin-covered BodyX athlete (Cycles), and texture baking for the apps.

Skin: physically based, with random-walk subsurface scattering (skin profile), colour variation at
three scales, redness at the joints, hands, feet, nose, cheeks and ears, areolas and lips, a stubble
shadow with follicle dots, faint veins and body hair, pores and fine skin texture in the bump, and
roughness variation. Hair: tens of thousands of strands (Principled Hair BSDF) grown along the curl
locks of make_head.py, plus eyebrow and eyelash strands. Eyes: MakeHuman's CC0 high-poly eyes with
their iris texture and a glossy cornea coat. Shorts: dark training shorts, fabric shading.
Light: a large soft key from the upper front, a soft fill, two strip rims and a floor that only
catches shadows (transparent frames for the apps) or a dark studio backdrop.

  render_photo.py -- --pack <dir with body_athlete.bxm + catalog_athlete.json> --head <make_head out dir>
      --content Content/content.json --out <dir>
      [--views front,tq,side,back,face] [--turntable 36] [--size 1080x1920] [--samples 160]
      [--bg transparent|dark|light] [--ids] [--bake <dir>] [--strands 70]

--turntable N renders N frames around the body (frame k = k*360/N degrees, like render_hero.py);
--ids adds the training-target ID map per frame (the skin patch's target, so a tap on the photo
selects the same muscles as a tap in the 3D app). --bake writes skin and face textures for the apps.
"""
import sys, os, json, math, time
import numpy as np
import bpy
import mathutils
from mathutils import Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'anatomy-pipeline'))
import bxm_py
from regions import Regions

argv = sys.argv[sys.argv.index('--') + 1:]


def opt(name, default=None):
    return argv[argv.index('--' + name) + 1] if '--' + name in argv else default


PACK, HEAD, CONTENT, OUT = opt('pack'), opt('head'), opt('content'), opt('out')
VIEWS = opt('views', 'front,tq,side,back,face').split(',') if not opt('turntable') else []
TURN = int(opt('turntable', 0))
ONLY = [int(v) for v in opt('only').split(',')] if opt('only') else None
W, H = (int(v) for v in opt('size', '1080x1920').split('x'))
SAMPLES = int(opt('samples', 160))
BG = opt('bg', 'transparent')
IDS = '--ids' in argv
BAKE = opt('bake')
STRANDS = int(opt('strands', 70))      # per curl
FACE_PHOTO, FACE_REF = opt('face-photo'), opt('face-ref')     # face reference turnaround + its landmarks
# photographed skin micro-detail (Microsoft Rocketbox, MIT): the avatar's folder (Textures/ + Export/),
# and the landmark file that registers it to our head (see skin_detail.py)
DETAIL_DIR = opt('skin-detail')
DETAIL_REF = opt('skin-detail-ref', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'reference', 'rocketbox_m010.json'))
DETAIL_IMG = None
os.makedirs(OUT, exist_ok=True)
T0 = time.time()


def log(*a):
    print('[%6.1fs]' % (time.time() - T0), *a, flush=True)


def to_bl(p):
    return np.stack([p[:, 0], -p[:, 2], p[:, 1]], 1)


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
root = bpy.data.objects.new('root', None)
scene.collection.objects.link(root)
regions = Regions(json.load(open(CONTENT)))
catalog = json.load(open(os.path.join(PACK, 'catalog_athlete.json')))
structs = {s['id']: s for s in catalog['structures']}
_, meshes = bxm_py.read(os.path.join(PACK, 'body_athlete.bxm'))


def add_mesh(name, co, tri, mat_index=None, uv_corner=None, normals=None, attrs=None):
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(co))
    me.vertices.foreach_set('co', co.astype(np.float32).ravel())
    me.loops.add(len(tri) * 3)
    me.loops.foreach_set('vertex_index', tri.astype(np.int32).ravel())
    me.polygons.add(len(tri))
    me.polygons.foreach_set('loop_start', np.arange(0, len(tri) * 3, 3, dtype=np.int32))
    if mat_index is not None:
        me.polygons.foreach_set('material_index', mat_index.astype(np.int32))
    me.polygons.foreach_set('use_smooth', np.ones(len(tri), bool))
    if uv_corner is not None:
        uv = me.uv_layers.new(name='UVMap')
        uv.data.foreach_set('uv', uv_corner.reshape(-1, 2).astype(np.float32).ravel())
    for k, v in (attrs or {}).items():
        a = me.attributes.new(k, 'FLOAT', 'POINT')
        a.data.foreach_set('value', v.astype(np.float32))
    me.update()
    me.validate()
    if normals is not None:
        me.normals_split_custom_set_from_vertices(normals.astype(np.float32).tolist())
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    ob.parent = root
    return ob


def read_obj(path):
    vs, vts, fs, fts, mi, names = [], [], [], [], [], []
    cur = 0
    for line in open(path):
        if line.startswith('v '):
            vs.append([float(x) for x in line.split()[1:4]])
        elif line.startswith('vt '):
            vts.append([float(x) for x in line.split()[1:3]])
        elif line.startswith('usemtl '):
            n = line.split()[1]
            if n not in names:
                names.append(n)
            cur = names.index(n)
        elif line.startswith('f '):
            toks = line.split()[1:4]
            fs.append([int(t.split('/')[0]) - 1 for t in toks])
            fts.append([int(t.split('/')[1]) - 1 if t.count('/') else 0 for t in toks])
            mi.append(cur)
    vt = np.array(vts) if vts else np.zeros((1, 2))
    return np.array(vs), np.array(fs, np.int64), np.array(mi, np.int64), names, vt[np.array(fts, np.int64)]


# ---------------------------------------------------------------- shader helpers
def srgb(h):
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple([x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c] + [1.0])


class G:
    """Tiny node-graph builder."""
    def __init__(self, mat):
        mat.use_nodes = True
        self.nt = mat.node_tree
        for n in list(self.nt.nodes):
            self.nt.nodes.remove(n)
        self.out = self.nt.nodes.new('ShaderNodeOutputMaterial')
        self.tc = self.nt.nodes.new('ShaderNodeTexCoord')

    def node(self, kind, **inputs):
        n = self.nt.nodes.new(kind)
        for k, v in inputs.items():
            self.set(n.inputs[k], v)
        return n

    def set(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.nt.links.new(v, sock)
        else:
            sock.default_value = v

    def attr(self, name):
        n = self.nt.nodes.new('ShaderNodeAttribute')
        n.attribute_name = name
        return n.outputs['Fac']

    def noise(self, scale, detail=2.0, rough=0.5, vec=None, out='Fac'):
        n = self.node('ShaderNodeTexNoise', Scale=scale, Detail=detail, Roughness=rough)
        self.set(n.inputs['Vector'], vec if vec is not None else self.tc.outputs['Object'])
        return n.outputs[out]

    def voronoi(self, scale, vec=None):
        n = self.node('ShaderNodeTexVoronoi', Scale=scale)
        self.set(n.inputs['Vector'], vec if vec is not None else self.tc.outputs['Object'])
        return n.outputs['Distance']

    def math(self, op, a, b=0.0, clamp=False):
        n = self.node('ShaderNodeMath')
        n.operation = op
        n.use_clamp = clamp
        self.set(n.inputs[0], a)
        self.set(n.inputs[1], b)
        return n.outputs[0]

    def ramp(self, x, lo, hi):
        n = self.node('ShaderNodeMapRange', **{'From Min': lo, 'From Max': hi, 'To Min': 0.0, 'To Max': 1.0})
        n.clamp = True
        self.set(n.inputs['Value'], x)
        return n.outputs['Result']

    def mix(self, a, b, fac):
        n = self.node('ShaderNodeMix')
        n.data_type = 'RGBA'
        self.set(n.inputs['Factor'], fac)
        self.set(n.inputs['A'], a)
        self.set(n.inputs['B'], b)
        return n.outputs['Result']


def skin_material(name, face=False, albedo=None, detail=None, tile=None):
    """Photographic skin. Masks come from mesh attributes: red, areola, veins, hairy (body) or
    brows, lips, beard, red, under_eye, scalp (face)."""
    m = bpy.data.materials.new(name)
    g = G(m)
    obj = g.tc.outputs['Object']
    # colour: base tone with variation at three scales
    c = g.mix(srgb('#a07656'), srgb('#8c6346'), g.ramp(g.noise(2.2, 3.0), 0.35, 0.65))
    c = g.mix(c, srgb('#ae6c58'), g.math('MULTIPLY', g.ramp(g.noise(28, 6.0, 0.6), 0.45, 0.75), 0.4))
    c = g.mix(c, srgb('#b27058'), g.math('MULTIPLY', g.ramp(g.noise(9, 4.0, 0.55), 0.5, 0.8), 0.45))      # blotches
    c = g.mix(c, srgb('#8a5d44'), g.math('MULTIPLY', g.ramp(g.noise(380, 2.0), 0.4, 0.8), 0.35))
    c = g.mix(c, srgb('#b98a6a'), g.math('MULTIPLY', g.ramp(g.noise(650, 2.0), 0.55, 0.8), 0.25))       # mottling
    c = g.mix(c, srgb('#a5604d'), g.math('MULTIPLY', g.attr('red'), 0.45))
    moles = g.ramp(g.voronoi(140), 0.035, 0.015)                                          # sparse small moles
    c = g.mix(c, srgb('#5d3f30'), g.math('MULTIPLY', moles, g.math('MULTIPLY', g.ramp(g.noise(40, 1.0), 0.62, 0.7), 0.6)))
    if not face:
        c = g.mix(c, srgb('#93604f'), g.math('MULTIPLY', g.attr('areola'), 0.85))
        vein = g.math('MULTIPLY', g.ramp(g.math('ABSOLUTE', g.math('SUBTRACT', g.noise(55, 2.0), 0.5)), 0.012, 0.0), g.attr('veins'))
        c = g.mix(c, srgb('#8f8494'), g.math('MULTIPLY', vein, 0.22))
        dots = g.ramp(g.voronoi(900), 0.18, 0.05)
        c = g.mix(c, srgb('#5e4436'), g.math('MULTIPLY', dots, g.math('MULTIPLY', g.attr('hairy'), 0.35)))
        bstub = g.ramp(g.voronoi(2600), 0.20, 0.05)
        c = g.mix(c, srgb('#6f5d55'), g.math('MULTIPLY', g.attr('beard'), 0.30))
        c = g.mix(c, srgb('#3a2c24'), g.math('MULTIPLY', bstub, g.math('MULTIPLY', g.attr('beard'), 0.35)))
    else:
        c = g.mix(c, srgb('#9c5a52'), g.math('MULTIPLY', g.attr('lips'), 0.85))
        c = g.mix(c, srgb('#7f5f55'), g.math('MULTIPLY', g.attr('under_eye'), 0.5))
        beard = g.attr('beard')
        c = g.mix(c, srgb('#6f5d55'), g.math('MULTIPLY', beard, 0.40))
        stub = g.ramp(g.voronoi(2600), 0.20, 0.05)
        c = g.mix(c, srgb('#3a2c24'), g.math('MULTIPLY', stub, g.math('MULTIPLY', beard, 0.35)))
        mp = g.node('ShaderNodeMapping', Scale=(160.0, 1800.0, 160.0))
        g.set(mp.inputs['Vector'], obj)
        brow_str = g.ramp(g.noise(1.0, 2.0, 0.5, vec=mp.outputs[0]), 0.35, 0.75)
        c = g.mix(c, srgb('#231914'), g.math('MULTIPLY', g.attr('brows'), g.math('ADD', 0.55, g.math('MULTIPLY', brow_str, 0.4))))
        c = g.mix(c, srgb('#241c18'), g.attr('scalp'))
    geo = g.node('ShaderNodeNewGeometry')
    cavity = g.ramp(geo.outputs['Pointiness'], 0.5, 0.44)
    ao = g.node('ShaderNodeAmbientOcclusion')
    ao.samples = 8
    ao.inputs['Distance'].default_value = 0.025
    occl = g.math('SUBTRACT', 1.0, ao.outputs['AO'])
    crease = g.math('ADD', g.math('MULTIPLY', cavity, 0.5), g.math('MULTIPLY', occl, 0.8), clamp=True)
    c = g.mix(c, srgb('#5e4036'), g.math('MULTIPLY', crease, 0.35))
    # tone: a multiplier on the procedural colour, or (with a face photo) the photo's own skin albedo,
    # the procedural network then only varying its brightness (mottling, pores, creases), never its hue
    tone = g.node('ShaderNodeRGB')
    tone.name = 'tone'
    tone.outputs[0].default_value = (1, 1, 1, 1)
    tm = g.node('ShaderNodeMix')
    tm.data_type = 'RGBA'
    tm.blend_type = 'MULTIPLY'
    tm.inputs['Factor'].default_value = 1.0
    g.set(tm.inputs['A'], c)
    g.nt.links.new(tone.outputs[0], tm.inputs['B'])
    bw = g.node('ShaderNodeRGBToBW')
    g.set(bw.inputs['Color'], c)
    kdiv = g.node('ShaderNodeMath')
    kdiv.operation = 'DIVIDE'
    kdiv.name = 'lumdiv'
    g.set(kdiv.inputs[0], bw.outputs['Val'])
    kdiv.inputs[1].default_value = 1.0
    tm2 = g.node('ShaderNodeMix')
    tm2.data_type = 'RGBA'
    tm2.blend_type = 'MULTIPLY'
    tm2.inputs['Factor'].default_value = 1.0
    g.set(tm2.inputs['A'], kdiv.outputs[0])
    g.nt.links.new(tone.outputs[0], tm2.inputs['B'])
    # ... and most of its colour variation too (redness at the joints, areolas, veins, mottling), relative
    # to the network's own mean colour, so the skin is not one flat tone at a normal viewing distance
    bcol = g.node('ShaderNodeRGB')
    bcol.name = 'basecol'
    bcol.outputs[0].default_value = (0.5, 0.5, 0.5, 1)
    dvn = g.node('ShaderNodeMix')
    dvn.data_type = 'RGBA'
    dvn.blend_type = 'DIVIDE'
    dvn.inputs['Factor'].default_value = 1.0
    g.set(dvn.inputs['A'], c)
    g.nt.links.new(bcol.outputs[0], dvn.inputs['B'])
    tm3 = g.node('ShaderNodeMix')
    tm3.data_type = 'RGBA'
    tm3.blend_type = 'MULTIPLY'
    tm3.inputs['Factor'].default_value = 1.0
    g.set(tm3.inputs['A'], dvn.outputs['Result'])
    g.nt.links.new(tone.outputs[0], tm3.inputs['B'])
    huev = g.mix(tm2.outputs['Result'], tm3.outputs['Result'], float(opt('body-hue', 0.65)))
    sel = g.node('ShaderNodeMix')
    sel.data_type = 'RGBA'
    sel.name = 'photo_tone'
    sel.inputs['Factor'].default_value = 0.0
    g.set(sel.inputs['A'], tm.outputs['Result'])
    g.set(sel.inputs['B'], huev)
    c = sel.outputs['Result']
    if albedo is not None:
        ti = g.node('ShaderNodeTexImage')
        ti.image = albedo
        g.set(ti.inputs['Vector'], g.tc.outputs['UV'])
        c_proc = c
        c = g.mix(ti.outputs['Color'], srgb('#5e4036'), g.math('MULTIPLY', crease, 0.15))
        # under the jaw, toward the head's rim, the head wears exactly the body's procedural skin (same
        # network, same tone, object-space noise continuous across the seam): no edge where they meet
        c = g.mix(c, c_proc, g.attr('neckw'))
    # roughness
    r = g.math('ADD', 0.56, g.math('MULTIPLY', g.math('SUBTRACT', g.noise(70, 2.0), 0.5), 0.16))
    if face:
        r = g.math('SUBTRACT', r, g.math('MULTIPLY', g.attr('red'), 0.08))       # nose / T-zone sheen
        r = g.math('SUBTRACT', r, g.math('MULTIPLY', g.attr('lips'), 0.1))
        r = g.math('ADD', r, g.math('MULTIPLY', g.attr('scalp'), 0.2))
    # pores + fine texture
    pores = g.ramp(g.voronoi(2300 if face else 1900), 0.0, 0.32)
    fine = g.noise(900, 3.0, 0.6)
    mid = g.math('ADD', g.noise(160, 4.0, 0.65), g.math('MULTIPLY', g.noise(450, 3.0, 0.6), 0.8))
    height = g.math('ADD', g.math('ADD', g.math('MULTIPLY', pores, 0.8), g.math('MULTIPLY', fine, 0.5)), g.math('MULTIPLY', mid, 0.6))
    if face:
        lmp = g.node('ShaderNodeMapping', Scale=(2200.0, 2200.0, 120.0))                     # vertical lip lines
        g.set(lmp.inputs['Vector'], obj)
        height = g.math('ADD', height, g.math('MULTIPLY', g.noise(1.0, 2.0, 0.5, vec=lmp.outputs[0]), g.math('MULTIPLY', g.attr('lips'), 1.2)))
    if detail is not None:
        # photographed detail (skin_detail.py): R height, G fine gloss, B broad oiliness. The procedural
        # pores stay underneath at a low weight (ears, scalp, where the photo has no detail)
        dt = g.node('ShaderNodeTexImage')
        dt.image = detail
        dt.interpolation = 'Cubic'
        g.set(dt.inputs['Vector'], g.tc.outputs['UV'])
        sep = g.node('ShaderNodeSeparateColor')
        g.set(sep.inputs['Color'], dt.outputs['Color'])
        hd = g.math('MULTIPLY', g.math('SUBTRACT', sep.outputs['Red'], 0.5), 10.0 * float(opt('detail-bump', 0.12)))
        keep_d = g.math('SUBTRACT', 1.0, g.attr('neckw'))          # the neck strip shades like the body
        hd = g.math('MULTIPLY', hd, keep_d)
        k_proc = float(opt('detail-proc', 0.35))
        height = g.math('ADD', g.math('MULTIPLY', height, g.math('ADD', k_proc, g.math('MULTIPLY', g.attr('neckw'), 1 - k_proc))), hd)
        oil = g.math('SUBTRACT', g.math('MULTIPLY', sep.outputs['Blue'], 2.0), 1.0)
        gl = g.math('SUBTRACT', g.math('MULTIPLY', sep.outputs['Green'], 2.0), 1.0)
        r = g.math('SUBTRACT', r, g.math('MULTIPLY', g.math('ADD', g.math('MULTIPLY', oil, float(opt('detail-oil', 0.06))), g.math('MULTIPLY', gl, 0.025)), keep_d))
    if tile is not None:
        # photographed pores for the body (skin_detail.body_detail_tile): a ~5 cm tile projected on
        # three axes in body space, so it needs no seams in the texture layout. R height, G half the
        # luminance ratio. It replaces most of the procedural pore cells.
        tm_ = g.node('ShaderNodeMapping', Scale=(1 / float(opt('tile-size', 0.05)),) * 3)
        g.set(tm_.inputs['Vector'], obj)
        tt = g.node('ShaderNodeTexImage')
        tt.image = tile
        tt.projection = 'BOX'
        tt.projection_blend = 0.35
        tt.interpolation = 'Cubic'
        g.set(tt.inputs['Vector'], tm_.outputs[0])
        tsep = g.node('ShaderNodeSeparateColor')
        g.set(tsep.inputs['Color'], tt.outputs['Color'])
        # on the head, only its neck strip takes the tile (so the skin's texture runs on across the seam)
        tw = g.attr('neckw') if face else 1.0
        height = g.math('ADD', g.math('MULTIPLY', height, g.math('SUBTRACT', 1.0, g.math('MULTIPLY', tw, 0.55))),
                        g.math('MULTIPLY', g.math('MULTIPLY', g.math('SUBTRACT', tsep.outputs['Red'], 0.5), 10.0 * float(opt('tile-bump', 0.14))), tw))
        lum_r = g.math('ADD', 1.0, g.math('MULTIPLY', g.math('SUBTRACT', g.math('MULTIPLY', tsep.outputs['Green'], 2.0), 1.0),
                                          g.math('MULTIPLY', tw, float(opt('tile-color', 0.6)))))
        cm_ = g.node('ShaderNodeMix')
        cm_.data_type = 'RGBA'
        cm_.blend_type = 'MULTIPLY'
        cm_.inputs['Factor'].default_value = 1.0
        g.set(cm_.inputs['A'], c)
        cr_ = g.node('ShaderNodeCombineColor')
        for ch in ('Red', 'Green', 'Blue'):
            g.set(cr_.inputs[ch], lum_r)
        g.set(cm_.inputs['B'], cr_.outputs['Color'])
        c = cm_.outputs['Result']
    bump = g.node('ShaderNodeBump', Strength=0.6 if face else 0.85, Distance=0.0005)
    g.set(bump.inputs['Height'], height)
    bsdf = g.node('ShaderNodeBsdfPrincipled')
    bsdf.subsurface_method = 'RANDOM_WALK_SKIN'
    g.set(bsdf.inputs['Base Color'], c)
    g.set(bsdf.inputs['Roughness'], r)
    g.set(bsdf.inputs['Normal'], bump.outputs['Normal'])
    bsdf.inputs['Subsurface Weight'].default_value = 1.0
    bsdf.inputs['Subsurface Radius'].default_value = (1.0, 0.36, 0.18)
    bsdf.inputs['Subsurface Scale'].default_value = float(opt('sss', 0.0012))
    bsdf.inputs['IOR'].default_value = 1.4
    bsdf.inputs['Specular IOR Level'].default_value = 0.38
    bsdf.inputs['Sheen Weight'].default_value = 0.08
    bsdf.inputs['Sheen Roughness'].default_value = 0.4
    g.nt.links.new(bsdf.outputs['BSDF'], g.out.inputs['Surface'])
    m['color_socket'] = c.node.name
    m['rough_socket'] = r.node.name
    return m


def cloth_material():
    m = bpy.data.materials.new('cloth')
    g = G(m)
    mp = g.node('ShaderNodeMapping', Scale=(2600.0, 2600.0, 900.0))
    g.set(mp.inputs['Vector'], g.tc.outputs['Object'])
    weave = g.noise(1.0, 1.0, 0.5, vec=mp.outputs[0])
    c = g.mix(srgb('#0f1012'), srgb('#18191c'), g.ramp(g.noise(30, 3.0), 0.3, 0.7))
    bump = g.node('ShaderNodeBump', Strength=0.35, Distance=0.0004)
    g.set(bump.inputs['Height'], weave)
    bsdf = g.node('ShaderNodeBsdfPrincipled', Roughness=0.86)
    g.set(bsdf.inputs['Base Color'], c)
    g.set(bsdf.inputs['Normal'], bump.outputs['Normal'])
    bsdf.inputs['Sheen Weight'].default_value = 0.25
    bsdf.inputs['Sheen Roughness'].default_value = 0.5
    bsdf.inputs['Specular IOR Level'].default_value = 0.25
    g.nt.links.new(bsdf.outputs['BSDF'], g.out.inputs['Surface'])
    return m


def hair_material(melanin=0.9, rough=0.28, redness=0.45, rand_color=0.35):
    m = bpy.data.materials.new('hair_strands')
    g = G(m)
    h = g.node('ShaderNodeBsdfHairPrincipled')
    h.parametrization = 'MELANIN'
    for k, v in (('Melanin', melanin), ('Melanin Redness', redness), ('Roughness', rough), ('Radial Roughness', 0.45),
                 ('Coat', 0.05), ('IOR', 1.55), ('Random Roughness', 0.15), ('Random Color', rand_color)):
        if k in h.inputs:
            h.inputs[k].default_value = v
    g.nt.links.new(h.outputs[0], g.out.inputs['Surface'])
    return m


def eye_material(tex_path):
    m = bpy.data.materials.new('eye')
    g = G(m)
    img = bpy.data.images.load(tex_path)
    t = g.node('ShaderNodeTexImage')
    t.image = img
    g.set(t.inputs['Vector'], g.tc.outputs['UV'])
    hsv = g.node('ShaderNodeSeparateColor')
    hsv.mode = 'HSV'
    g.set(hsv.inputs['Color'], t.outputs['Color'])
    iris = g.ramp(hsv.outputs['Green'], 0.30, 0.55)                       # saturated = iris
    # the texture's red-brown iris turned to the reference's warm mid brown, keeping its fibres
    hs = g.node('ShaderNodeHueSaturation', Hue=0.535, Saturation=0.8, Value=1.3)
    g.set(hs.inputs['Color'], t.outputs['Color'])
    col = g.mix(t.outputs['Color'], hs.outputs['Color'], iris)
    col = g.mix(col, srgb('#5c3a22'), g.math('MULTIPLY', iris, 0.25))
    # clear whites: the sclera only (bright and unsaturated), never the pupil (dark and unsaturated)
    white = g.math('MULTIPLY', g.math('SUBTRACT', 1.0, iris), g.ramp(hsv.outputs['Blue'], 0.35, 0.60))
    col = g.mix(col, srgb('#f2ede8'), g.math('MULTIPLY', white, 0.42))
    # the pupil is an opening in the modelled iris: what shows through it is the inside of the eyeball,
    # which is dark in a real eye (it would otherwise catch light as a grey disc)
    col = g.mix(col, srgb('#020202'), g.node('ShaderNodeNewGeometry').outputs['Backfacing'])
    bsdf = g.node('ShaderNodeBsdfPrincipled', Roughness=0.3)
    g.set(bsdf.inputs['Base Color'], col)
    bsdf.inputs['Subsurface Weight'].default_value = 0.45                 # the sclera is translucent
    bsdf.inputs['Subsurface Radius'].default_value = (1.0, 0.4, 0.3)
    bsdf.inputs['Subsurface Scale'].default_value = 0.002
    glass = g.node('ShaderNodeBsdfPrincipled', Roughness=0.0, IOR=1.376)
    glass.inputs['Transmission Weight'].default_value = 1.0
    glass.inputs['Base Color'].default_value = (1, 1, 1, 1)
    sep = g.node('ShaderNodeSeparateXYZ')
    g.set(sep.inputs['Vector'], g.tc.outputs['UV'])
    cornea = g.math('MULTIPLY', g.math('GREATER_THAN', sep.outputs['X'], 0.85), g.math('LESS_THAN', sep.outputs['Y'], 0.16))
    mx = g.node('ShaderNodeMixShader')
    g.set(mx.inputs['Fac'], cornea)
    g.nt.links.new(bsdf.outputs['BSDF'], mx.inputs[1])
    g.nt.links.new(glass.outputs['BSDF'], mx.inputs[2])
    g.nt.links.new(mx.outputs['Shader'], g.out.inputs['Surface'])
    return m


# ---------------------------------------------------------------- body skin + shorts (the app's skin patches)
def gauss(P, c, r):
    return np.exp(-np.sum((P - np.asarray(c)) ** 2, 1) / r ** 2)


lm = {k: to_bl(np.array([v]))[0] for k, v in catalog.get('skin', {}).get('landmarks', {}).items()}


def bone_points(pred):
    pts = []
    for k, s in structs.items():
        if s['tissue'] == 'bone' and pred(s['base'].lower()):
            pts.append(to_bl(meshes[k]['positions']))
    return np.vstack(pts) if pts else np.zeros((0, 3))


knees = [to_bl(np.array([structs[k]['center']]))[0] for k in ('patella_l', 'patella_r') if k in structs]
elbows = []
for k in ('ulna_l', 'ulna_r'):
    if k in meshes:
        P_ = to_bl(meshes[k]['positions'])
        elbows.append(P_[np.argmax(P_[:, 2])])
hand_pts = bone_points(lambda b: 'phalan' in b or 'metacarpal' in b)
foot_pts = bone_points(lambda b: 'metatarsal' in b or ('phalan' in b and 'foot' in b) or 'tarsal' in b)


_l3p = os.path.join(HEAD, 'face_landmarks3d.json')
L3_HEAD = json.load(open(_l3p)) if os.path.exists(_l3p) else None


def body_masks(P):
    red = np.zeros(len(P))
    for c in knees:
        red = np.maximum(red, 0.7 * gauss(P, c + np.array([0, -0.035, 0.0]), 0.045))
    for c in elbows:
        red = np.maximum(red, 0.6 * gauss(P, c, 0.04))
    if len(hand_pts):
        hz = hand_pts[:, 2].max()
        red = np.maximum(red, 0.65 * np.clip((hz + 0.02 - P[:, 2]) / 0.12, 0, 1) * (np.abs(P[:, 0]) > 0.2) * (P[:, 2] < hz + 0.02))
    red = np.maximum(red, 0.45 * np.clip((0.09 - P[:, 2]) / 0.08, 0, 1))                      # feet
    areola = np.zeros(len(P))
    for k in ('nipple_l', 'nipple_r'):
        if k in lm:
            r = np.linalg.norm(P - lm[k], axis=1)
            areola = np.maximum(areola, np.clip((0.0135 - r) / 0.003, 0, 1))
    forearm = (np.abs(P[:, 0]) > 0.17) & (P[:, 2] > 0.85) & (P[:, 2] < 1.15)
    veins = 0.9 * forearm + 0.5 * ((np.abs(P[:, 0]) > 0.17) & (P[:, 2] >= 1.15) & (P[:, 2] < 1.35))
    veins = veins + 0.35 * ((np.abs(P[:, 0]) > 0.05) & (np.abs(P[:, 0]) < 0.13) & (P[:, 2] > 0.93) & (P[:, 2] < 1.02) & (P[:, 1] < 0))
    hairy = 0.8 * forearm + 0.9 * ((P[:, 2] < 0.5) & (P[:, 2] > 0.1)) + 0.25 * ((P[:, 2] > 0.5) & (P[:, 2] < 0.78))
    # the beard's stubble carries on a few centimetres below the jaw, under the chin and down the throat
    beard = np.zeros(len(P))
    if L3_HEAD is not None:
        ch = np.array(L3_HEAD['chin'])
        z_line = ch[2] - 0.004 + (P[:, 1] - ch[1]) * 0.45
        beard = np.clip(1 - (z_line - P[:, 2]) / 0.045, 0, 1) * (P[:, 1] < 0.02) * (P[:, 2] > ch[2] - 0.09)
    return dict(red=red, areola=areola, veins=np.clip(veins, 0, 1), hairy=np.clip(hairy, 0, 1), beard=beard)


_tile_img = None
if DETAIL_DIR:
    import skin_detail as SD
    SD.save_png16(os.path.join(OUT, 'skin_tile.png'), SD.body_detail_tile(DETAIL_DIR, DETAIL_REF))
    _tile_img = bpy.data.images.load(os.path.join(OUT, 'skin_tile.png'))
    _tile_img.colorspace_settings.name = 'Non-Color'
skin_mat = skin_material('skin', tile=_tile_img)
face_mat = skin_material('face', face=True)
cloth_mat = cloth_material()
objects = []          # (object, [region per slot])
patch_ids = [k for k in meshes if k.startswith('skin_')]
BODY = opt('body')
if BODY and not BAKE and not opt('ids-only'):
    # the photographs show one continuous skin: the MakeHuman body as make_body.py wrote it (the
    # cutaway patches split it for the app); the shorts still come from the patches
    bco, btri, _, _, btuv = read_obj(os.path.join(BODY, 'body_skin.obj'))
    bN = np.zeros_like(bco)
    fn_ = np.cross(bco[btri[:, 1]] - bco[btri[:, 0]], bco[btri[:, 2]] - bco[btri[:, 0]])
    for k_ in range(3):
        np.add.at(bN, btri[:, k_], fn_)
    bN /= np.maximum(np.linalg.norm(bN, axis=1, keepdims=True), 1e-12)
    seam = np.load(os.path.join(BODY, 'body_seam.npz'))
    bN[seam['idx']] = seam['normals']
    ob = add_mesh('body', bco, btri, None, btuv, bN, body_masks(bco))
    ob.data.materials.append(skin_mat)
    objects.append((ob, [0]))
    log('body: one continuous skin', len(bco), 'verts')
for k in patch_ids:
    m = meshes[k]
    s = structs[k]
    tri = m['indices']
    mi = np.zeros(len(tri), int)
    for j, sm in enumerate(m['submeshes']):
        mi[sm['start'] // 3:(sm['start'] + sm['count']) // 3] = j
    P = to_bl(m['positions'])
    if BODY and not BAKE and not opt('ids-only'):
        sm_c = [sm for sm in m['submeshes'] if sm['material'] == 'cloth']
        if not sm_c:
            continue
        sm_c = sm_c[0]
        t_c = tri[sm_c['start'] // 3:(sm_c['start'] + sm_c['count']) // 3]
        ob = add_mesh(k + '_cloth', P, t_c, None, m['uvs'][t_c], to_bl(m['normals']), body_masks(P))
        ob.data.materials.append(cloth_mat)
        objects.append((ob, [0]))
        continue
    ob = add_mesh(k, P, tri, mi, m['uvs'][tri], to_bl(m['normals']), body_masks(P))
    for sm in m['submeshes']:
        ob.data.materials.append(cloth_mat if sm['material'] == 'cloth' else skin_mat)
    reg = regions.tid.get(s.get('target'), 0) if s.get('target') else 0
    objects.append((ob, [reg] * len(m['submeshes'])))
log('skin patches', len(patch_ids))

# ---------------------------------------------------------------- head, eyes, hair
# make_skin.py writes the head with its neck tucked under the body skin next to the pack; older packs
# lack it and use the head as sculpted
_hpath = os.path.join(PACK, 'head_skin.obj')
hco, htri, hmi, hnames, htuv = read_obj(_hpath if os.path.exists(_hpath) else os.path.join(HEAD, 'head_skin.obj'))
masks = dict(np.load(os.path.join(HEAD, 'head_masks.npz')))
# neck weight: 0 on the face, 1 at the rim under the jaw line (see skin_material)
_chin = np.array(json.load(open(os.path.join(HEAD, 'face_landmarks3d.json')))['chin'])
_zl = _chin[2] - 0.004 + (hco[:, 1] - _chin[1]) * 0.45
_ss = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1))
# ... and behind the jaw angle (under the ear, toward the nape, where no photo reaches) the head's
# lower strip within a couple of centimetres of its rim
_e = np.sort(np.concatenate([htri[:, [0, 1]], htri[:, [1, 2]], htri[:, [2, 0]]]), axis=1)
_eu, _cnt = np.unique(_e, axis=0, return_counts=True)
HEAD_RIM = hco[np.unique(_eu[_cnt == 1])]


def rim_dist(P):
    out = np.empty(len(P))
    for c0 in range(0, len(P), 20000):
        out[c0:c0 + 20000] = np.linalg.norm(P[c0:c0 + 20000, None] - HEAD_RIM[None], axis=2).min(1)
    return out


def neck_weight(P):
    zl = _chin[2] - 0.004 + (P[:, 1] - _chin[1]) * 0.45
    under_jaw = _ss((zl + 0.002 - P[:, 2]) / 0.010)
    behind = (1 - _ss((rim_dist(P) - 0.008) / 0.022)) * _ss((P[:, 1] + 0.045) / 0.025)
    return np.maximum(under_jaw, behind)


masks['neckw'] = neck_weight(hco).astype(np.float32)
head = add_mesh('head', hco, htri, None, htuv, None, {k: v for k, v in masks.items()})
head.data.materials.append(face_mat)
objects.append((head, [0]))


class no_sss:
    """Cycles bakes subsurface skin as zero diffuse colour: switch SSS off while baking colour."""
    def __init__(self, mat):
        self.b = [n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED']

    def __enter__(self):
        self.w = [n.inputs['Subsurface Weight'].default_value for n in self.b]
        for n in self.b:
            n.inputs['Subsurface Weight'].default_value = 0.0

    def __exit__(self, *a):
        for n, w in zip(self.b, self.w):
            n.inputs['Subsurface Weight'].default_value = w


def bake_to_array(ob, mat, size, kind='EMIT', float_buf=True):
    """Bake one pass of `mat` on `ob` into a (size, size, 4) array (alpha 0 where no UV island)."""
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 1
    keep = list(ob.data.materials)
    ob.data.materials.clear()
    ob.data.materials.append(mat)
    img = bpy.data.images.new('bake_' + mat.name, size, size, alpha=True, float_buffer=float_buf)
    img.generated_color = (0, 0, 0, 0)
    node = mat.node_tree.nodes.new('ShaderNodeTexImage')
    node.image = img
    mat.node_tree.nodes.active = node
    for o in scene.objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    if kind == 'EMIT':
        bpy.ops.object.bake(type='EMIT', margin=0, use_clear=True)
    else:
        with no_sss(mat):
            bpy.ops.object.bake(type='DIFFUSE', pass_filter={'COLOR'}, margin=0, use_clear=True)
    a_ = np.empty(size * size * 4, np.float32)
    img.pixels.foreach_get(a_)
    mat.node_tree.nodes.remove(node)
    ob.data.materials.clear()
    for m_ in keep:
        ob.data.materials.append(m_)
    return a_.reshape(size, size, 4)


def emission_of(name, socket_fn):
    m_ = bpy.data.materials.new(name)
    g_ = G(m_)
    em = g_.node('ShaderNodeEmission')
    g_.set(em.inputs['Color'], socket_fn(g_))
    g_.nt.links.new(em.outputs['Emission'], g_.out.inputs['Surface'])
    return m_


def fft_blur(img, sigma):
    try:
        import cv2
        return cv2.GaussianBlur(np.ascontiguousarray(img, np.float32), (0, 0), float(sigma), borderType=cv2.BORDER_REFLECT)
    except ImportError:
        pass
    h, w = img.shape[:2]
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.fftfreq(w)[None, :]
    k = np.exp(-2 * (np.pi * sigma) ** 2 * (fx ** 2 + fy ** 2))
    if img.ndim == 2:
        return np.real(np.fft.ifft2(np.fft.fft2(img) * k))
    return np.stack([np.real(np.fft.ifft2(np.fft.fft2(img[..., c]) * k)) for c in range(img.shape[2])], -1)


def smoothstep_np(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def pull_push(img, w):
    """Fill an image where the weights w are low from where they are high, coarse to fine."""
    levels = []
    c, ww = img * w[..., None], w.copy()
    while min(c.shape[:2]) > 4 and c.shape[0] % 2 == 0 and c.shape[1] % 2 == 0:
        levels.append((c, ww))
        h2, w2 = c.shape[0] // 2, c.shape[1] // 2
        c = c.reshape(h2, 2, w2, 2, 3).sum((1, 3))
        ww = ww.reshape(h2, 2, w2, 2).sum((1, 3))
    col = c / np.maximum(ww, 1e-6)[..., None]
    import cv2
    for c_l, w_l in reversed(levels):
        up = cv2.resize(col.astype(np.float32), (c_l.shape[1], c_l.shape[0]), interpolation=cv2.INTER_LINEAR)
        up = cv2.GaussianBlur(up, (0, 0), 1.0)
        known = c_l / np.maximum(w_l, 1e-6)[..., None]
        a = np.clip(w_l, 0, 1)[..., None]
        col = known * a + up * (1 - a)
    return col


def project_face_photo(size=2048):
    """Projects the reference photos onto the head's UV layout: per texel position + normal (baked),
    a weak-perspective camera per photo panel solved from the landmarks, z-buffered visibility, blending
    by how squarely each photo sees the surface, broad studio shading removed, uncovered texels left to
    the procedural skin. Returns an (size, size, 3) linear albedo and its coverage."""
    from PIL import Image as PILImage
    ref = json.load(open(FACE_REF))
    L3 = json.load(open(os.path.join(HEAD, 'face_landmarks3d.json')))
    photo = np.asarray(PILImage.open(FACE_PHOTO).convert('RGB')).astype(np.float32) / 255
    pos = bake_to_array(head, emission_of('pos', lambda g_: g_.node('ShaderNodeNewGeometry').outputs['Position']), size)
    nrm = bake_to_array(head, emission_of('nrm', lambda g_: g_.node('ShaderNodeNewGeometry').outputs['Normal']), size)
    base = bake_to_array(head, face_mat, size, kind='DIFFUSE')
    cov = pos[..., 3] > 0.5
    P_, N_ = pos[cov][:, :3], nrm[cov][:, :3]
    N_ /= np.maximum(np.linalg.norm(N_, axis=1, keepdims=True), 1e-9)
    quality = {'front': 1.0, 'close': 1.5, 'tq_l': 0.8, 'tq_r': 0.8, 'profile': 0.7}
    eyes_ = [np.array(L3['eye_l']), np.array(L3['eye_r'])]
    # the photos end at the jaw line: below it (the neck) the head wears the same procedural skin as the
    # body skin it meets, so the two read as one surface
    chin_ = np.array(L3['chin'])
    z_line = chin_[2] - 0.004 + (P_[:, 1] - chin_[1]) * 0.45
    below_jaw = np.clip((P_[:, 2] - z_line) / 0.012, 0, 1)
    eye_gap = below_jaw.copy()
    for e_ in eyes_:                                 # the 3D eyes show there, not the photo's
        eye_gap *= np.clip((np.linalg.norm(P_ - (e_ + np.array([0, 0.004, 0])), axis=1) - 0.0105) / 0.004, 0, 1)
    views = {}
    for name, pan in ref['panels'].items():
        lms = ref['landmarks'].get(name, {})
        keys = [k for k in lms if k in L3]
        if len(keys) < 4:
            continue
        Q = np.array([L3[k] for k in keys])
        uv = np.array([lms[k] for k in keys], float)
        best = None
        for th in np.radians(np.arange(pan['yaw'] - 25, pan['yaw'] + 25.1, 1.0)):
            xc = Q[:, 0] * np.cos(th) + Q[:, 1] * np.sin(th)
            A = np.vstack([np.stack([xc, np.ones_like(xc), np.zeros_like(xc)], 1), np.stack([-Q[:, 2], np.zeros_like(xc), np.ones_like(xc)], 1)])
            bvec = np.concatenate([uv[:, 0], uv[:, 1]])
            sol, res, *_ = np.linalg.lstsq(A, bvec, rcond=None)
            err = np.sqrt(np.mean((A @ sol - bvec) ** 2))
            if best is None or err < best[0]:
                best = (err, th, sol)
        err, th, (sc, tx, ty) = best
        log('photo %-7s yaw %5.1f deg, %.0f px/m, landmark error %.1f px' % (name, np.degrees(th), sc, err))
        xc = P_[:, 0] * np.cos(th) + P_[:, 1] * np.sin(th)
        depth = P_[:, 0] * np.sin(th) - P_[:, 1] * np.cos(th)
        u = sc * xc + tx
        v = -sc * P_[:, 2] + ty
        wpan = pan['x1'] - pan['x0']
        inside = (u > 2) & (u < wpan - 3) & (v > 2) & (v < photo.shape[0] - 3)
        view = np.array([np.sin(th), -np.cos(th), 0.0])
        facing = np.clip(N_ @ view, 0, 1)
        # z-buffer at the photo's resolution: only the surface nearest the camera takes the colour
        iu, iv = np.clip(np.round(u).astype(int), 0, wpan - 1), np.clip(np.round(v).astype(int), 0, photo.shape[0] - 1)
        zb = np.full((photo.shape[0], wpan), -1e9)
        np.maximum.at(zb, (iv[inside], iu[inside]), depth[inside])
        visible = inside & (depth >= zb[iv, iu] - 0.004)
        # bilinear sample
        u0, v0 = np.floor(u).astype(int), np.floor(v).astype(int)
        fu, fv = (u - u0)[:, None], (v - v0)[:, None]
        u0c, v0c = np.clip(u0, 0, wpan - 2) + pan['x0'], np.clip(v0, 0, photo.shape[0] - 2)
        col = (photo[v0c, u0c] * (1 - fu) * (1 - fv) + photo[v0c, u0c + 1] * fu * (1 - fv)
               + photo[v0c + 1, u0c] * (1 - fu) * fv + photo[v0c + 1, u0c + 1] * fu * fv)
        # resolution matters: a photo that sees the face larger gives sharper texels
        w = quality.get(name, 1.0) * (sc / 1600.0) * facing ** 3 * visible * eye_gap
        T = np.zeros((size, size, 3), np.float32)
        Wt = np.zeros((size, size), np.float32)
        T[cov] = col
        Wt[cov] = w
        views[name] = (T, Wt)
    # Each photo, projected through a head that is not exactly the photographed one, puts features
    # (brows, lids, nostrils, moles) at slightly different texels, and blending them ghosts. Align every
    # photo to the composite so far with dense optical flow in texture space (as in "floating textures"),
    # starting from the front photo the head was fitted to, then blend with a soft view selection.
    import cv2
    order = [n for n in ('front', 'close', 'tq_l', 'tq_r', 'profile') if n in views]
    lumw = np.array([0.299, 0.587, 0.114], np.float32)

    def norm_gray(T, Wt):
        g = T @ lumw
        m = (Wt > 0.02).astype(np.float32)
        mu = fft_blur(g * m, 10) / np.maximum(fft_blur(m, 10), 1e-3)
        sd = np.sqrt(np.maximum(fft_blur((g - mu) ** 2 * m, 10) / np.maximum(fft_blur(m, 10), 1e-3), 0))
        return np.clip((g - mu) / (sd + 0.03), -3, 3), m
    comp, cw = views[order[0]][0] * views[order[0]][1][..., None], views[order[0]][1].copy()
    gx, gy = np.meshgrid(np.arange(size, dtype=np.float32), np.arange(size, dtype=np.float32))
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    for name in order[1:]:
        T, Wt = views[name]
        C = comp / np.maximum(cw, 1e-6)[..., None]
        g0, m0 = norm_gray(C, cw)
        g1, m1 = norm_gray(T, Wt)
        both = m0 * m1
        if both.sum() < 2000:
            continue
        # outside the overlap the two images agree by construction, so the flow there is ~0
        a0 = np.where(both > 0, g0, 0.0)
        a1 = np.where(both > 0, g1, 0.0)
        to8 = lambda a: np.clip(a * 40 + 128, 0, 255).astype(np.uint8)
        flow = dis.calc(to8(a0), to8(a1), None)
        # keep it smooth and bounded, fade it out where the photos do not overlap
        conf = fft_blur(both, 3)
        flow = np.stack([fft_blur(flow[..., c] * conf, 6) / np.maximum(fft_blur(conf, 6), 1e-3) for c in range(2)], -1)
        mag = np.linalg.norm(flow, axis=-1, keepdims=True)
        flow = flow * np.minimum(1.0, 24.0 / np.maximum(mag, 1e-6))
        fade = np.clip(fft_blur(both, 24) / 0.25, 0, 1)[..., None]
        flow = (flow * fade).astype(np.float32)
        Tw = cv2.remap(T, gx + flow[..., 0], gy + flow[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        Ww = cv2.remap(Wt, gx + flow[..., 0], gy + flow[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        log('photo %-7s aligned: mean flow %.1f texels over the overlap' % (name, float(np.linalg.norm(flow, axis=-1)[both > 0].mean())))
        views[name] = (Tw, Ww)
        comp += Tw * Ww[..., None]
        cw += Ww
    # soft view selection: each texel takes mostly its best photo (sharp), blended across smooth seams
    names = list(views)
    Ws = np.stack([fft_blur(views[n][1], float(opt('view-blend', 10))) for n in names], 0).clip(0, None)   # wide seams between photos
    Wsel = Ws ** 4
    Wsel /= np.maximum(Wsel.sum(0), 1e-12)[None]
    srgb_tex = sum(views[n][0] * Wsel[i][..., None] for i, n in enumerate(names))
    wtot = sum(views[n][1] for n in names)
    tex = np.where(srgb_tex <= 0.04045, srgb_tex / 12.92, ((srgb_tex + 0.055) / 1.055) ** 2.4).astype(np.float32)
    wt = np.clip(wtot / 0.12, 0, 1) * cov
    # remove only the photos' broadest studio shading: the mid-scale shading (cheek hollows, the
    # jaw's shadow, eye sockets) is the same soft frontal key the studio views use, and keeping it
    # is much of what makes the face read as photographed rather than modelled
    lum = tex @ np.array([0.2126, 0.7152, 0.0722])
    DL_SIGMA = float(opt('delight-sigma', 22))
    sh = fft_blur(lum * wt, DL_SIGMA) / np.maximum(fft_blur(wt, DL_SIGMA), 1e-4)
    # skin texels only: the photos' hair (projected onto the scalp) and brows would pull the levels down
    skin_px = (wt > 0.6) & (lum > 0.02) & ((srgb_tex[..., 0] - srgb_tex[..., 2]) > 0.10) & (srgb_tex[..., 0] > 0.30)
    face_lum_raw = float(np.median(lum[skin_px])) if skin_px.any() else 0.2
    ref_lum = np.median(sh[skin_px]) if skin_px.any() else 0.2
    tex = tex * np.clip((ref_lum / np.maximum(sh, 1e-3)) ** float(opt('delight', 1.0)), 0.5, 2.0)[..., None]
    # photos carry the studio exposure: bring the skin to a physical albedo (tan skin ~0.2 luminance)
    if skin_px.any():
        tex *= float(opt('skin-albedo', 0.155)) / max(float(np.median((tex @ np.array([0.2126, 0.7152, 0.0722]))[skin_px])), 1e-4)
    base_lin = base[..., :3]
    global TONE
    if skin_px.any():
        # the body takes the colour of the photo's own neck and upper chest (front panel), on the same
        # exposure scale as the face, so face, neck and torso read as one skin
        pan = ref['panels']['front']
        ch = photo[590:715, pan['x0'] + 60:pan['x0'] + 320].reshape(-1, 3)
        ch = ch[(ch[:, 0] - ch[:, 2]) > 0.08]
        ch_lin = np.where(ch <= 0.04045, ch / 12.92, ((ch + 0.055) / 1.055) ** 2.4)
        # its hue from the photo; its level a little above the face's median (which includes the
        # brows' and the eye sockets' shade), since the chest in the photo is lit more squarely
        body_alb = np.median(ch_lin, 0)
        body_alb = body_alb * float(opt('skin-albedo', 0.155)) * float(opt('body-level', 1.0)) / float(body_alb @ np.array([0.2126, 0.7152, 0.0722]))
        global BASE_LUM
        lw = np.array([0.2126, 0.7152, 0.0722])
        BASE_LUM = float(np.median(base_lin[skin_px] @ lw))
        global BASE_COL
        BASE_COL = np.median(base_lin[skin_px], 0)
        TONE = body_alb
        # The photographed face is warmer and more saturated than the photo's neck and chest (its
        # light, its make-up of blood and sun), and on the model the face then reads as a mask over a
        # paler body. Bring the face's hue toward the body's: most of the way at the jaw, where the
        # two meet, part of the way (--face-match) over the face, which stays a little rosier.
        f_med = np.median(tex[skin_px], 0)
        gain = (body_alb / float(body_alb @ lw)) / (f_med / float(f_med @ lw))
        k_face = float(opt('face-match', 0.85))
        chin_m = np.array(json.load(open(os.path.join(HEAD, 'face_landmarks3d.json')))['chin'])
        Pm = pos[..., :3]
        zl = chin_m[2] - 0.004 + (Pm[..., 1] - chin_m[1]) * 0.45
        near_jaw = 1 - smoothstep_np((Pm[..., 2] - zl) / 0.05)
        k_map = (k_face + (0.9 - k_face) * near_jaw)[..., None]
        tex = tex * gain[None, None, :] ** k_map
        log('face hue matched to the body: gain %s (x%.2f on the face, x0.9 at the jaw)' % (np.round(gain, 3), k_face))
        log('photo body albedo', np.round(body_alb, 3), 'from', len(ch), 'neck/chest pixels; procedural luminance %.3f' % BASE_LUM)
        # procedural skin where the photos do not reach: the photo's albedo, varied in brightness only
        base_lin = body_alb[None, None, :] * ((base_lin @ lw) / BASE_LUM)[..., None]
        # Where the photos do not reach (temples, behind the ears, the jaw's underside, the nape), carry
        # the photos' own skin colour on outward (a pull-push fill from the skin texels around it), with
        # the procedural skin's brightness variation on top, so no edge marks where a photo ends; toward
        # the head's rim under the jaw it turns into the body's colour, which the neck continues.
        src = ((skin_px & cov).astype(np.float32) * np.clip(wt, 0, 1)).astype(np.float32)
        fill = pull_push(tex, src)
        P_t = pos[..., :3]
        chin_ = np.array(json.load(open(os.path.join(HEAD, 'face_landmarks3d.json')))['chin'])
        z_line = chin_[2] - 0.004 + (P_t[..., 1] - chin_[1]) * 0.45
        # the jaw's underside is neck skin: the body's colour from just under the jaw line on (a fill
        # taken from the lit jaw side would leave a light strip there, like a mask's edge)
        to_body = smoothstep_np((z_line + 0.004 - P_t[..., 2]) / 0.012)
        cov_t = pos[..., 3] > 0.5
        nw_t = np.zeros(cov_t.shape, np.float32)
        nw_t[cov_t] = neck_weight(P_t[cov_t].astype(np.float64))
        to_body = np.maximum(to_body, nw_t)[..., None]
        fill = fill * (1 - to_body) + body_alb[None, None, :] * to_body
        # The lids next to the eye opening take no photo (the photos' own eyes would land there): filled
        # from the nearest photo texels they turned the dark lash line and the socket's shadow into a dark
        # rim all round the eye. They take the face's own skin tone instead, a little deeper in the crease.
        face_tone = np.median(tex[skin_px], 0)
        lidw = np.zeros(cov_t.shape, np.float32)
        for e_ in eyes_:
            d_ = np.linalg.norm(P_t - (e_ + np.array([0, 0.004, 0])), axis=-1)
            lidw = np.maximum(lidw, 1 - smoothstep_np((d_ - 0.0105) / 0.005))
        lidw = (lidw * float(opt('lid-tone', 0.8)))[..., None]
        fill = fill * (1 - lidw) + face_tone[None, None, :] * 0.88 * lidw
        lumfac = ((base[..., :3] @ lw) / BASE_LUM)[..., None]
        base_lin = fill * (lumfac * (1 - to_body) + to_body)
    wt_s = np.clip(fft_blur(np.clip(wt, 0, 1) * cov, 5) / np.maximum(fft_blur(cov.astype(np.float32), 5), 1e-3), 0, 1)
    a_ = smoothstep_np((wt_s - 0.15) / 0.7)[..., None]
    out = base_lin * (1 - a_) + tex * a_
    # grow the islands a little (texture margin) so mipmaps never pull in the background
    for _ in range(24):
        empty = ~cov
        nb = (np.roll(out, 1, 0) + np.roll(out, -1, 0) + np.roll(out, 1, 1) + np.roll(out, -1, 1)) / 4
        out[empty] = nb[empty]
        cov = cov | (np.roll(cov, 1, 0) | np.roll(cov, -1, 0) | np.roll(cov, 1, 1) | np.roll(cov, -1, 1))
    log('photo coverage %.0f%% of the face texels' % (100 * (wt[pos[..., 3] > 0.5] > 0.5).mean()))
    return out


TONE = None
BASE_LUM = 1.0
BASE_COL = None
if FACE_PHOTO and FACE_REF:
    face_lin = project_face_photo(int(opt('face-size', 2048)))
    if DETAIL_DIR:
        # real skin micro-detail, finer than the photos: on a finer texture than the photo albedo. Pores,
        # fine lines and stubble dots modulate the colour; the matching height and gloss go to the
        # material (face_detail.png)
        import skin_detail as SD
        import cv2
        ds = int(opt('detail-size', 4096))
        cov_d = bake_to_array(head, emission_of('pos', lambda g_: g_.node('ShaderNodeNewGeometry').outputs['Position']), ds)[..., 3] > 0.5
        L3_ = json.load(open(os.path.join(HEAD, 'face_landmarks3d.json')))
        det = SD.face_detail_maps(cov_d, L3_, DETAIL_REF, DETAIL_DIR, (np.asarray(hco, float), np.asarray(htri), np.asarray(htuv, float)),
                                  log=log, cache=os.path.join(OUT, 'rocketbox_head.npz'))
        if face_lin.shape[0] != ds:
            face_lin = np.clip(cv2.resize(face_lin.astype(np.float32), (ds, ds), interpolation=cv2.INTER_CUBIC), 0, None)
        face_lin = face_lin * (1 + (det['ratio'] - 1) * float(opt('detail-color', 0.6)))
        DETAIL_IMG = SD.pack_detail(det)
        log('skin detail: colour ratio std %.3f on the detailed texels'
            % float((det['ratio'] @ np.array([0.2126, 0.7152, 0.0722]))[det['valid'] > 0.5].std()))
        if '--detail-debug' in argv:
            ref_ = json.load(open(DETAIL_REF))
            srcc = SD.srgb_to_lin(SD._load(os.path.join(DETAIL_DIR, ref_['files']['color'])))
            wc = cv2.remap(srcc.astype(np.float32), det['map'][0], det['map'][1], cv2.INTER_LINEAR)
            dbg = np.concatenate([face_lin, wc * 0.5 + face_lin * 0.5, np.repeat(np.clip(0.5 + det['height'] * 0.2, 0, 1)[..., None], 3, -1) * 0.2], 1)
            dbg = cv2.resize(dbg, (dbg.shape[1] // 2, dbg.shape[0] // 2), interpolation=cv2.INTER_AREA)
            dbg = np.where(dbg <= 0.0031308, dbg * 12.92, 1.055 * np.clip(dbg, 0, None) ** (1 / 2.4) - 0.055)
            from PIL import Image as PILImage
            PILImage.fromarray((np.clip(dbg[::-1], 0, 1) * 255).astype(np.uint8)).save(os.path.join(OUT, 'face_detail_debug.jpg'), quality=88)
        del det
    # 8-bit sRGB texture: the apps use it, and Cycles reads it back from disk (in-memory pixel edits
    # are not seen by the renderer)
    srgb8 = np.where(face_lin <= 0.0031308, face_lin * 12.92, 1.055 * np.clip(face_lin, 0, None) ** (1 / 2.4) - 0.055)
    from PIL import Image as PILImage
    PILImage.fromarray((np.clip(srgb8[::-1], 0, 1) * 255).astype(np.uint8)).save(os.path.join(OUT, 'face_albedo.png'))
    PILImage.fromarray((np.clip(srgb8[::-1], 0, 1) * 255).astype(np.uint8)).save(os.path.join(OUT, 'face_albedo.jpg'), quality=92)
    img = bpy.data.images.load(os.path.join(OUT, 'face_albedo.png'))
    img.colorspace_settings.name = 'sRGB'
    det_img = None
    if DETAIL_IMG is not None:
        import skin_detail as SD
        SD.save_png16(os.path.join(OUT, 'face_detail.png'), DETAIL_IMG[::-1])
        det_img = bpy.data.images.load(os.path.join(OUT, 'face_detail.png'))
        det_img.colorspace_settings.name = 'Non-Color'
    face_photo_mat = skin_material('face_photo', face=True, albedo=img, detail=det_img, tile=_tile_img)
    head.data.materials.clear()
    head.data.materials.append(face_photo_mat)
    face_mat = face_photo_mat
    if TONE is not None:
        for m_ in (skin_mat, face_photo_mat):          # the head's neck strip uses the body's network
            nt_ = m_.node_tree.nodes
            nt_['tone'].outputs[0].default_value = tuple(np.clip(TONE, 0.0, 1.0).tolist()) + (1.0,)
            nt_['lumdiv'].inputs[1].default_value = BASE_LUM
            if BASE_COL is not None:
                nt_['basecol'].outputs[0].default_value = tuple(np.clip(BASE_COL, 1e-4, 1.0).tolist()) + (1.0,)
            nt_['photo_tone'].inputs['Factor'].default_value = 1.0
    log('face albedo from the photos written')

eco, etri, _, _, etuv = read_obj(os.path.join(HEAD, 'head_eyes_hp.obj'))
eyes = add_mesh('eyes', eco, etri, None, etuv)
_eye_tex = os.path.join(HEAD, 'eye_brown.png')
if float(opt('iris-scale', 0.88)) != 1.0:
    import eye_texture
    _eye_tex = eye_texture.resize_iris(_eye_tex, os.path.join(OUT, 'eye_render.png'), float(opt('iris-scale', 0.88)))
eyes.data.materials.append(eye_material(_eye_tex))
objects.append((eyes, [0]))


def curves_object(name, strands, radii, mat):
    """strands: (N, K, 3) points; radii: (N, K)."""
    n, k = strands.shape[:2]
    crv = bpy.data.hair_curves.new(name)
    crv.add_curves([k] * n)
    crv.position_data.foreach_set('vector', strands.reshape(-1, 3).astype(np.float32).ravel())
    ra = crv.attributes.get('radius') or crv.attributes.new('radius', 'FLOAT', 'POINT')
    ra.data.foreach_set('value', radii.reshape(-1).astype(np.float32))
    ob = bpy.data.objects.new(name, crv)
    scene.collection.objects.link(ob)
    ob.parent = root
    ob.data.materials.append(mat)
    return ob


rng = np.random.default_rng(5)
hair_npz = np.load(os.path.join(HEAD, 'hair_locks.npz'))
paths, frames, radius = hair_npz['paths'], hair_npz['normals'], hair_npz['radius']
strands, rads = [], []
for path, fr, r0 in zip(paths, frames, radius):
    K = len(path)
    tang = np.gradient(path, axis=0)
    tang /= np.maximum(np.linalg.norm(tang, axis=1, keepdims=True), 1e-9)
    nk = fr - tang * (fr * tang).sum(1, keepdims=True)
    nk /= np.maximum(np.linalg.norm(nk, axis=1, keepdims=True), 1e-9)
    bk = np.cross(tang, nk)
    s_ = np.linspace(0, 1, K)[:, None]
    # some curls split into two sub-clumps toward the tip
    split = rng.uniform() < 0.25
    split_dir = rng.uniform(0, 2 * np.pi)
    for si in range(STRANDS):
        rho = r0 * 0.95 * np.sqrt(rng.uniform(0, 1))
        th = rng.uniform(0, 2 * np.pi)
        twist = th + s_[:, 0] * rng.uniform(-0.8, 0.8)
        # strands gather toward the tip, but a share of them fan out from the clump instead
        fan = rng.uniform() < 0.18
        spread = rho * ((1 - 0.65 * s_[:, 0] ** 1.2) + (rng.uniform(0.6, 1.8) * s_[:, 0] ** 3 if fan else 0.0))
        off = (np.cos(twist) * spread)[:, None] * nk + (np.sin(twist) * spread)[:, None] * bk
        if split and si % 2:
            sd = (np.cos(split_dir) * nk + np.sin(split_dir) * bk) * (r0 * 1.6 * np.clip((s_ - 0.55) / 0.45, 0, 1) ** 1.5)
            off = off + sd
        # frizz: smooth, small, growing toward the tip (not white noise, which reads as fuzz)
        fz = np.zeros((K, 3))
        for _f in range(2):
            fz += np.sin(s_ * rng.uniform(6, 14) * np.pi + rng.uniform(0, 6.3)) * rng.normal(0, 1, 3)
        frizz = fz * r0 * 0.10 * s_ ** 1.5
        jitter = rng.normal(0, r0 * 0.04, (K, 3)) * s_
        cut = rng.uniform(0.75, 1.0)                                       # varied strand lengths
        pts = path + off + jitter + frizz
        pts = pts[:max(4, int(K * cut))]
        pts = np.vstack([pts, np.repeat(pts[-1:], K - len(pts), 0)])       # pad (degenerate tail)
        strands.append(pts)
        rr = np.full(K, 0.000055)
        rr[-max(1, K // 6):] *= np.linspace(1, 0.2, max(1, K // 6))
        rads.append(rr)
    # strays: single hairs that leave the curl and wander, a little lighter than the clumps
    for _ in range(rng.poisson(0.6)):
        s0 = rng.uniform(0.25, 0.7)
        drift = rng.normal(0, 1, 3)
        drift /= np.linalg.norm(drift)
        wob = np.sin(s_ * rng.uniform(3, 7) * np.pi + rng.uniform(0, 6.3)) * rng.normal(0, 1, 3)
        t_ = np.clip((s_ - s0) / (1 - s0), 0, 1)
        pts = path + drift * r0 * 3.0 * t_ ** 1.3 + wob * r0 * 0.5 * t_
        strands.append(pts)
        rads.append(np.full(K, 0.000035))
# baby hairs: short, fine strands growing from the hairline band toward the hair flow
dh = masks.get('dh')
if dh is not None:
    band = np.nonzero((dh > -0.003) & (dh < 0.010))[0]
    hn = np.zeros_like(hco)
    fn = np.cross(hco[htri[:, 1]] - hco[htri[:, 0]], hco[htri[:, 2]] - hco[htri[:, 0]])
    for k_ in range(3):
        np.add.at(hn, htri[:, k_], fn)
    hn /= np.maximum(np.linalg.norm(hn, axis=1, keepdims=True), 1e-12)
    up = np.array([0, 0, 1.0])
    for i in band[rng.permutation(len(band))[:min(len(band), 9000)]]:
        p, n = hco[i], hn[i]
        d = up - n * (up @ n)
        d = d / max(np.linalg.norm(d), 1e-9) + rng.normal(0, 0.35, 3)
        d -= n * (d @ n) * 0.7
        d /= np.linalg.norm(d)
        L = rng.uniform(0.006, 0.016) * (0.5 + 0.5 * np.clip((dh[i] + 0.003) / 0.013, 0, 1))
        t = np.linspace(0, 1, 8)[:, None]
        bend = np.cross(d, n) * rng.uniform(-0.3, 0.3)
        pts = p + (d + bend * t) * L * t + n * (0.0015 * t ** 1.5)
        strands.append(np.vstack([pts, np.repeat(pts[-1:], len(strands[0]) - 8, 0)]))      # pad to the lock length
        rads.append(np.r_[np.linspace(0.00004, 0.000015, 8), np.full(len(strands[0]) - 8, 0.000015)])
hair_mat = hair_material(0.99, 0.30, 0.10, rand_color=0.30)   # brown-black, lighter brown strands (Random Color)
hair_ob = curves_object('hair', np.array(strands), np.array(rads), hair_mat)
objects.append((hair_ob, [0]))
log('hair strands', len(strands))

face_hair = np.load(os.path.join(HEAD, 'face_hair.npz'))
brow_s, brow_r = [], []
for p, d, n, w in zip(face_hair['brow_pts'], face_hair['brow_dir'], face_hair['brow_n'], face_hair['brow_w']):
    for _ in range(6 if w > 0.75 else 2):
        L = rng.uniform(0.005, 0.009)
        q = p + rng.normal(0, 0.0008, 3) + n * 0.0002
        dd = d + rng.normal(0, 0.18, 3)
        dd -= n * (dd @ n) * 0.8
        dd /= np.linalg.norm(dd)
        t = np.linspace(0, 1, 6)[:, None]
        pts = q + dd * L * t + n * (0.0012 * t ** 1.5 - 0.0002)
        brow_s.append(pts)
        brow_r.append(np.linspace(0.00007, 0.00003, 6))
# Eyelashes grow from the lid margins, in two or three irregular rows, longest at the middle and
# outer third, curving forward and then up (upper) or down (lower). The margins are found by casting
# rays at the eye from the front: the edge of where the eyeball shows is the opening, and the lid
# surface just outside it is the margin.
from mathutils.bvhtree import BVHTree
_head_bvh = BVHTree.FromPolygons(np.asarray(hco, float).tolist(), np.asarray(htri).tolist())
_eye_bvh = BVHTree.FromPolygons(np.asarray(eco, float).tolist(), np.asarray(etri).tolist())
eyes_c = face_hair['eyes']


def lid_margins(ec, step=0.00025):
    xs = np.arange(ec[0] - 0.020, ec[0] + 0.020, step)
    zs = np.arange(ec[2] - 0.011, ec[2] + 0.013, step)
    y0 = ec[1] - 0.06
    upper, lower = [], []
    for x in xs:
        col = []
        for z in zs:
            he = _eye_bvh.ray_cast((x, y0, z), (0, 1, 0), 0.12)
            hh = _head_bvh.ray_cast((x, y0, z), (0, 1, 0), 0.12)
            col.append(he[0] is not None and (hh[0] is None or he[3] < hh[3] - 0.0002))
        col = np.array(col)
        if col.sum() < 3:
            continue
        iz = np.flatnonzero(col)
        for zz, lst in ((zs[iz.max()] + step, upper), (zs[iz.min()] - step, lower)):
            hh = _head_bvh.ray_cast((x, y0, zz), (0, 1, 0), 0.12)
            if hh[0] is not None:
                lst.append(np.array(hh[0]))
    return np.array(upper), np.array(lower)


lash_s, lash_r, margins = [], [], []
for ec in eyes_c:
    up_m, lo_m = lid_margins(ec)
    margins.append((up_m, lo_m))
    if len(up_m) < 10:
        continue
    side = np.sign(ec[0])
    for m_, n_lash, Lr, upward, rad in ((up_m, 140, (0.0070, 0.0110), 1.0, 0.000050), (lo_m, 38, (0.0022, 0.0042), -1.0, 0.000025)):
        if len(m_) < 10:
            continue
        m_ = m_[np.argsort(m_[:, 0] * side)]                       # inner corner -> outer corner
        seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(m_, axis=0), axis=1))]
        for _ in range(n_lash):
            # denser and longer toward the middle and outer third, sparse at the inner corner
            t = rng.beta(2.2, 1.6)
            sl = t * seg[-1]
            j = min(np.searchsorted(seg, sl), len(m_) - 1)
            p = m_[j] + rng.normal(0, 0.00015, 3) + np.array([0, -0.0003, 0])
            L = rng.uniform(*Lr) * (0.55 + 0.45 * np.sin(np.pi * min(1.0, t * 1.15)))
            out_ = np.array([side * (0.25 + 0.5 * t), 0.0, 0.0])
            fwd = np.array([0, -1.0, 0])
            d0 = fwd + out_ * 0.6 + np.array([0, 0, upward * (0.25 if upward > 0 else 0.6)]) + rng.normal(0, 0.12, 3)
            d0 /= np.linalg.norm(d0)
            tt = np.linspace(0, 1, 8)[:, None]
            curl = np.array([0, 0.35, upward * 1.0])                  # curls up (or down) and back
            pts = p + d0 * L * tt + curl * L * 0.55 * tt ** 2
            lash_s.append(pts)
            lash_r.append(np.linspace(rad, rad * 0.25, 8))
log('lid margins (upper, lower points):', [(len(u), len(l)) for u, l in margins])
fh_mat = hair_material(0.99, 0.35, 0.15)
if not FACE_PHOTO:
    objects.append((curves_object('brows', np.array(brow_s), np.array(brow_r), fh_mat), [0]))
else:
    # over the photographed brows, a layer of real hairs gives them definition, depth and a lit edge
    keep_b = rng.uniform(size=len(brow_s)) < float(opt('brow-density', 0.7))
    objects.append((curves_object('brows', np.array(brow_s)[keep_b], np.array(brow_r)[keep_b] * 0.9, fh_mat), [0]))
lash_mat = hair_material(1.0, 0.40, 0.03, rand_color=0.05)          # lashes are near-black, not brown
objects.append((curves_object('lashes', np.array(lash_s), np.array(lash_r), lash_mat), [0]))
# the tear film: a thin wet line along the lower lid margin, where it meets the eye, catching the light
tear_s, tear_r = [], []
for ec, (up_m, lo_m) in zip(eyes_c, margins):
    if len(lo_m) < 8:
        continue
    line = lo_m[np.argsort(lo_m[:, 0])]
    line = line[np.linspace(0, len(line) - 1, 24).astype(int)]
    toward = ec - line
    toward /= np.maximum(np.linalg.norm(toward, axis=1, keepdims=True), 1e-9)
    tear_s.append(line + toward * 0.0005 + np.array([0, 0, 0.0003]))
    tear_r.append(np.full(len(line), 0.0003))
if tear_s:
    tear_mat = bpy.data.materials.new('tear')
    gt = G(tear_mat)
    tb = gt.node('ShaderNodeBsdfPrincipled', Roughness=0.03, IOR=1.336)
    tb.inputs['Transmission Weight'].default_value = 1.0
    gt.nt.links.new(tb.outputs['BSDF'], gt.out.inputs['Surface'])
    objects.append((curves_object('tear_film', np.array(tear_s), np.array(tear_r), tear_mat), [0]))
log('brow strands', len(brow_s), 'lashes', len(lash_s))

# ---------------------------------------------------------------- bake textures for the apps
if BAKE:
    os.makedirs(BAKE, exist_ok=True)
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 4
    size = int(opt('bake-size', 2048))

    def bake(ob, mat, kinds, prefix):
        # bake onto a joined copy of the given objects (one shared UV atlas)
        for o in bpy.context.scene.objects:
            o.select_set(False)
        bpy.context.view_layer.objects.active = ob
        ob.select_set(True)
        for kind in kinds:
            img = bpy.data.images.new('%s_%s' % (prefix, kind), size, size, alpha=False, float_buffer=False)
            if kind in ('normal', 'roughness'):
                img.colorspace_settings.name = 'Non-Color'
            node = mat.node_tree.nodes.new('ShaderNodeTexImage')
            node.image = img
            mat.node_tree.nodes.active = node
            if kind == 'albedo':
                with no_sss(mat):
                    bpy.ops.object.bake(type='DIFFUSE', pass_filter={'COLOR'}, margin=16, use_clear=True)
            elif kind == 'roughness':
                bpy.ops.object.bake(type='ROUGHNESS', margin=16, use_clear=True)
            else:
                bpy.ops.object.bake(type='NORMAL', normal_space='TANGENT', margin=16, use_clear=True)
            path = os.path.join(BAKE, '%s_%s.%s' % (prefix, kind, 'png' if kind == 'normal' else 'jpg'))
            img.filepath_raw = path
            img.file_format = 'PNG' if kind == 'normal' else 'JPEG'
            img.save()
            mat.node_tree.nodes.remove(node)
            log('baked', path)

    # body: join the skin faces of every patch into one object (they share the UV atlas)
    cos, tris, uvs, attrs, off = [], [], [], {k: [] for k in ('red', 'areola', 'veins', 'hairy', 'beard')}, 0
    for k in patch_ids:
        m = meshes[k]
        sk = [sm for sm in m['submeshes'] if sm['material'] == 'skin'][0]
        t_ = m['indices'][sk['start'] // 3:(sk['start'] + sk['count']) // 3]
        used = np.unique(t_)
        remap = -np.ones(len(m['positions']), int)
        remap[used] = np.arange(len(used))
        P = to_bl(m['positions'][used])
        cos.append(P)
        tris.append(remap[t_] + off)
        uvs.append(m['uvs'][t_])
        for kk, v in body_masks(P).items():
            attrs[kk].append(v)
        off += len(P)
    body = add_mesh('body_bake', np.vstack(cos), np.vstack(tris), None, np.vstack(uvs), None, {k: np.concatenate(v) for k, v in attrs.items()})
    body.data.materials.append(skin_mat)
    bake(body, skin_mat, ('albedo', 'roughness', 'normal'), 'skin')
    bake(head, face_mat, ('albedo', 'roughness', 'normal'), 'face')
    log('bake done')
    sys.exit(0)

# ---------------------------------------------------------------- studio: camera, lights, floor
cam_data = bpy.data.cameras.new('cam')
cam_data.sensor_fit = 'VERTICAL'
cam_data.sensor_height = 24
cam = bpy.data.objects.new('cam', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam


def place_camera(lens, fit, tz, cz, yaw=0.0, dof=None, ty=0.0, tx=0.0, focus=0.11):
    cam_data.lens = lens
    fov = 2 * math.atan(12 / lens)
    dist = (fit / 2) / math.tan(fov / 2)
    cam.location = (tx + dist * math.sin(yaw), ty - dist * math.cos(yaw), cz)
    d = Vector((tx, ty, tz)) - cam.location
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    cam_data.dof.use_dof = dof is not None
    if dof:
        # focus on the near surface (the face / chest), not the body's axis
        cam_data.dof.focus_distance = d.length - focus
        cam_data.dof.aperture_fstop = dof
    return dict(lens_mm=lens, sensor_height_mm=24, distance=dist, height=cz, target=[tx, ty, tz])


def light(name, loc, energy, size, size_y=None, aim=(0, 0, 1.1), temp=(1, 1, 1)):
    ld = bpy.data.lights.new(name, 'AREA')
    ld.energy = energy
    ld.shape = 'RECTANGLE'
    ld.size = size
    ld.size_y = size_y or size
    ld.color = temp
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    scene.collection.objects.link(ob)
    ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return ob


KEY = float(opt('key', 1.0))
# a large soft key a little left of the camera and above (the reference's beauty-dish/softbox look:
# lit eye sockets, soft shadow under the jaw), a broad low fill on the other side
# one soft but directional key (a 1.4 m softbox up and to the left), little fill, so form is modelled
# by real shadow fall-off; faint rims only to separate the dark hair from the backdrop
light('key', (-1.9, -3.2, 3.6), 1500 * KEY, 1.4, 1.6, aim=(0, 0, 1.35), temp=(1.0, 0.97, 0.93))
light('fill', (3.0, -3.2, 1.7), float(opt('fill', 70)) * KEY, 2.8, 2.8, aim=(0, 0, 1.2), temp=(0.95, 0.97, 1.0))
light('rim_l', (-2.6, 2.6, 2.2), 450 * KEY, 0.35, 2.2, aim=(0, 0, 1.1))
light('rim_r', (2.6, 2.8, 2.3), 550 * KEY, 0.35, 2.2, aim=(0, 0, 1.1))
light('top', (0.0, 0.5, 4.2), 90 * KEY, 1.2, 1.2, aim=(0, 0, 1.5))
# a faint on-axis fill near the camera (a reflector under the lens): it reaches into the deep-set eyes
# and puts the small catch-light in them that every studio portrait has
# a small soft source above and left of the lens: it opens the eye sockets and puts the catch-light
# where a photographer's would be, in the upper iris (not a disc over the pupil)
light('eye_fill', (-0.7, -3.4, 2.5), float(opt('eye-fill', 45)) * KEY, 0.45, 0.3, aim=(0, 0, 1.6), temp=(1.0, 0.98, 0.96))
world = bpy.data.worlds.new('world')
scene.world = world
world.use_nodes = True
bg_node = world.node_tree.nodes['Background']
bg_node.inputs['Color'].default_value = (0.35, 0.36, 0.38, 1)
bg_node.inputs['Strength'].default_value = 0.025
floor_me = bpy.data.meshes.new('floor')
floor_me.from_pydata([(-6, -6, 0.0), (6, -6, 0.0), (6, 6, 0.0), (-6, 6, 0.0)], [], [(0, 1, 2, 3)])
floor = bpy.data.objects.new('floor', floor_me)
scene.collection.objects.link(floor)
if BG == 'transparent':
    floor.is_shadow_catcher = True
else:
    fm = bpy.data.materials.new('backdrop')
    gg = G(fm)
    b = gg.node('ShaderNodeBsdfPrincipled', Roughness=0.9)
    b.inputs['Base Color'].default_value = srgb({'dark': '#17181b', 'studio': '#5a5b60'}.get(BG, '#d9dbdf'))
    gg.nt.links.new(b.outputs['BSDF'], gg.out.inputs['Surface'])
    floor.data.materials.append(fm)
    wall_me = bpy.data.meshes.new('wall')
    wall_me.from_pydata([(-6, 2.5, 0), (6, 2.5, 0), (6, 2.5, 6), (-6, 2.5, 6)], [], [(0, 1, 2, 3)])
    wall = bpy.data.objects.new('wall', wall_me)
    scene.collection.objects.link(wall)
    wall.data.materials.append(fm)
    floor.rotation_euler = (0, 0, 0)

r = scene.render
r.engine = 'CYCLES'
r.resolution_x, r.resolution_y, r.resolution_percentage = W, H, 100
r.film_transparent = BG == 'transparent'
r.use_persistent_data = True
r.image_settings.file_format = 'PNG'
r.image_settings.color_mode = 'RGBA'
cy = scene.cycles
cy.device = 'CPU'
cy.samples = SAMPLES
cy.use_adaptive_sampling = True
cy.adaptive_threshold = 0.015
cy.use_denoising = True
cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces, cy.transmission_bounces = 8, 3, 3, 4
cy.transparent_max_bounces = 8
scene.cycles_curves.shape = 'THICK'
# Khronos PBR Neutral keeps skin hue and saturation where AgX/Filmic wash bright skin out to pastel
scene.view_settings.view_transform = opt('view', 'Khronos PBR Neutral')
try:
    scene.view_settings.look = opt('look', 'None')
except TypeError:
    pass
scene.view_settings.exposure = float(opt('exposure', -2.35))

VIEW_DEFS = {
    'front': dict(lens=85, fit=1.95, tz=0.88, cz=0.98, yaw=0.0),
    'tq': dict(lens=85, fit=1.95, tz=0.88, cz=0.98, yaw=math.radians(-40)),
    'side': dict(lens=85, fit=1.95, tz=0.88, cz=0.98, yaw=math.radians(-90)),
    'back': dict(lens=85, fit=1.95, tz=0.88, cz=0.98, yaw=math.radians(180)),
    # head views framed like the face turnaround panels (eyes 41% from the top, eye spacing 14.5% of
    # the frame height): render them at the panels' aspect, e.g. --size 540x1028
    'face': dict(lens=105, fit=0.44, tz=1.59, cz=1.59, yaw=math.radians(-12), dof=8.0, ty=-0.035),
    'face_front': dict(lens=105, fit=0.44, tz=1.59, cz=1.59, yaw=0.0, dof=8.0, ty=-0.035),
    'face_tq': dict(lens=105, fit=0.44, tz=1.59, cz=1.59, yaw=math.radians(-35), dof=8.0, ty=-0.035),
    'face_tq_l': dict(lens=105, fit=0.44, tz=1.59, cz=1.59, yaw=math.radians(35), dof=8.0, ty=-0.035),
    'face_side': dict(lens=105, fit=0.44, tz=1.59, cz=1.59, yaw=math.radians(90), dof=8.0, ty=-0.035),
    'face_close': dict(lens=105, fit=0.25, tz=1.605, cz=1.605, yaw=0.0, dof=8.0, ty=-0.035),
    'eye_close': dict(lens=105, fit=0.09, tz=1.625, cz=1.625, yaw=0.0, dof=11.0, ty=-0.035, focus=0.065),   # focus on the eyes
    'bust_front': dict(lens=85, fit=0.78, tz=1.40, cz=1.52, yaw=0.0, dof=5.6, ty=-0.03),
    'eye_macro': dict(lens=105, fit=0.035, tz=1.630, cz=1.630, tx=-0.032, yaw=0.0, dof=16.0, ty=-0.080, focus=0.013),
    'bust': dict(lens=85, fit=0.85, tz=1.32, cz=1.42, yaw=math.radians(-28), dof=5.6),
}
for v in VIEWS:
    # like the reference turnarounds: the studio (camera, lights, backdrop) stays put and the subject
    # turns, so every view is lit the same way and has the backdrop behind it
    vd = dict(VIEW_DEFS[v])
    yaw = vd.pop('yaw', 0.0)
    root.rotation_euler = (0, 0, -yaw)
    bpy.context.view_layer.update()
    ty0, tx0 = vd.pop('ty', 0.0), vd.pop('tx', 0.0)
    # the head's offset, turned with it
    vd['tx'], vd['ty'] = ty0 * math.sin(yaw) + tx0 * math.cos(yaw), ty0 * math.cos(yaw) - tx0 * math.sin(yaw)
    camera = place_camera(**vd)
    r.filepath = os.path.join(OUT, '%s.png' % v)
    bpy.ops.render.render(write_still=True)
    log('rendered', v)

if TURN:
    camera = place_camera(85, 1.86, 0.875, 0.95)
    frames = ONLY if ONLY is not None else list(range(TURN))
    os.makedirs(os.path.join(OUT, 'beauty'), exist_ok=True)
    for i in frames:
        root.rotation_euler = (0, 0, math.radians(i * 360 / TURN))
        r.filepath = os.path.join(OUT, 'beauty', 'f%03d.png' % i)
        bpy.ops.render.render(write_still=True)
        log('beauty', i)
    if IDS:
        os.makedirs(os.path.join(OUT, 'ids'), exist_ok=True)
        id_mats = {}

        def id_mat(k):
            if k not in id_mats:
                m = bpy.data.materials.new('id_%d' % k)
                gg = G(m)
                em = gg.node('ShaderNodeEmission')
                v = k / 255
                em.inputs['Color'].default_value = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4, 0, 0, 1)
                gg.nt.links.new(em.outputs['Emission'], gg.out.inputs['Surface'])
                id_mats[k] = m
            return id_mats[k]
        for ob, regs in objects:
            for j in range(len(ob.data.materials)):
                ob.data.materials[j] = id_mat(regs[min(j, len(regs) - 1)])
        for o in scene.objects:
            if o.type == 'LIGHT':
                o.hide_render = True
        floor.hide_render = True
        bg_node.inputs['Strength'].default_value = 0.0
        cy.samples = 1
        cy.use_adaptive_sampling = False
        cy.use_denoising = False
        cy.filter_width = 0.01
        cy.max_bounces = 0
        r.film_transparent = True
        scene.view_settings.view_transform = 'Standard'
        scene.view_settings.look = 'None'
        scene.view_settings.exposure = 0.0
        r.dither_intensity = 0
        r.image_settings.color_mode = 'RGB'
        for i in frames:
            root.rotation_euler = (0, 0, math.radians(i * 360 / TURN))
            r.filepath = os.path.join(OUT, 'ids', 'f%03d.png' % i)
            bpy.ops.render.render(write_still=True)
            log('ids', i)
    json.dump({'frames': TURN, 'angleStep': 360 / TURN, 'width': W, 'height': H, 'style': 'photo', 'camera': camera,
               'regions': [{'index': i + 1, 'id': t['id'], 'name': t['name'], 'group': t['group']} for i, t in enumerate(regions.targets)]},
              open(os.path.join(OUT, 'regions.json'), 'w'), indent=1)
log('done')
