"""Generate the editable master and portable exterior from the live Obsidian pack."""
import sys, math, json, os
from pathlib import Path
import bpy, numpy as np
from mathutils import Vector
R=Path(__file__).resolve().parents[2]; A=Path(os.environ.get('BODYX_PACK',R/'Assets/Obsidian'))
D=Path(os.environ.get('BODYX_DELIVERY','/workspace/shared/BodyX-Obsidian'))
(D/'render').mkdir(parents=True,exist_ok=True)
sys.path.insert(0,str(R/'tools/anatomy-pipeline'))
import bxm_py as bx
bpy.ops.wm.read_factory_settings(use_empty=True)
h,meshes=bx.read(A/'body_obsidian.bxm')
v2=h['obsidian'].get('version',1)>=2
upper_body=h['obsidian'].get('study')=='upper-body'
muscle_study=h['obsidian'].get('study')=='muscle-sculpt'
stem=os.environ.get('BODYX_STEM','BodyX-Upper-Body' if upper_body else 'BodyX-Muscle-Study' if muscle_study else 'BodyX-Obsidian-V2' if v2 else 'BodyX-Obsidian')
sc=bpy.context.scene;sc.render.engine='CYCLES';sc.cycles.samples=32;sc.cycles.use_denoising=False
sc.render.threads_mode='FIXED';sc.render.threads=5
sc.world=bpy.data.worlds.new('Gallery');sc.world.use_nodes=True
sc.world.node_tree.nodes['Background'].inputs[0].default_value=(.19,.22,.25,1)
sc.world.node_tree.nodes['Background'].inputs[1].default_value=.23
sc.view_settings.exposure=-.65
coll=bpy.data.collections.new('Anatomical atlas · reveal for dissection');sc.collection.children.link(coll);coll.hide_viewport=True;coll.hide_render=True
ex=bpy.data.collections.new('Obsidian · surface');sc.collection.children.link(ex)
def mat(name):
    m=bpy.data.materials.new(name);m.use_nodes=True
    bs=m.node_tree.nodes['Principled BSDF']
    colors={'graphite':(.034,.038,.044),'basalt':(.019,.021,.025),'smoky_quartz':(.055,.059,.064),'bone':(.16,.17,.18),'muscle':(.039,.043,.048),'tendon':(.087,.093,.10),'connective':(.065,.071,.075),'eye':(.09,.10,.11),'Gallery floor':(.004,.005,.0065)}
    if v2:colors.update(graphite=(.012,.014,.016),smoky_quartz=(.012,.016,.018))
    col=colors.get(name,(.035,.041,.046));bs.inputs['Base Color'].default_value=(*col,1);m.diffuse_color=(*col,1)
    bs.inputs['Metallic'].default_value=.025 if v2 else .13;bs.inputs['Roughness'].default_value=.55 if v2 else .62
    if name=='Gallery floor':
        bs.inputs['Metallic'].default_value=0;bs.inputs['Roughness'].default_value=.92;bs.inputs['Specular IOR Level'].default_value=.07
    if name=='obsidian':
        im=m.node_tree.nodes.new('ShaderNodeTexImage');im.image=bpy.data.images.load(str(A/'obsidian-ramp.png'),check_existing=True);im.extension='EXTEND';im.label='Anatomical inlay distance · 90 mm';im.location=(-400,200)
        m.node_tree.links.new(im.outputs['Color'],bs.inputs['Base Color'])
    return m
def coords(a):return np.stack([a[:,0],-a[:,2],a[:,1]],1)
for k,v in meshes.items():
    surface=k.startswith('skin_') or k in ('head','eyes')
    p,n,u,f=[v[a] for a in ['positions','normals','uvs','indices']]
    me=bpy.data.meshes.new(k);me.vertices.add(len(p));me.vertices.foreach_set('co',coords(p).astype('f').ravel())
    me.loops.add(f.size);me.loops.foreach_set('vertex_index',f.astype('i').ravel());me.polygons.add(len(f))
    me.polygons.foreach_set('loop_start',np.arange(0,f.size,3,dtype='i'))
    mi=np.zeros(len(f),'i')
    for j,s in enumerate(v['submeshes']):
        kind=s['material'];me.materials.append(bpy.data.materials.get(kind) or mat(kind));mi[s['start']//3:(s['start']+s['count'])//3]=j
    me.polygons.foreach_set('material_index',mi);me.polygons.foreach_set('use_smooth',np.ones(len(f),bool))
    uv=me.uv_layers.new(name='Anatomical field' if surface else 'Fibres');uv.data.foreach_set('uv',u[f].astype('f').ravel());me.update()
    me.normals_split_custom_set_from_vertices(coords(n).tolist())
    o=bpy.data.objects.new(k,me);(ex if surface else coll).objects.link(o);o['bodyx_id']=k
    if surface and k.startswith('skin_'):
        labels=np.floor(u[:,1]*128).astype(int)
        for j in np.unique(labels):
            label=h['obsidian']['regions'][j]['id']
            if label:o.vertex_groups.get(label) or o.vertex_groups.new(name=label)
            if label:o.vertex_groups[label].add(np.where(labels==j)[0].tolist(),1,'REPLACE')
def aim(o,target):o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler()
def light(name,loc,power,size,size_y,color,target):
    bpy.ops.object.light_add(type='AREA',location=loc);o=bpy.context.object;o.name=name;o.data.energy=power;o.data.shape='RECTANGLE';o.data.size=size;o.data.size_y=size_y;o.data.color=color;aim(o,target)
light('Tall warm softbox',(-1.5,-2.0,2.9),235,1.4,2.4,(1,.94,.87),(0,0,1.09))
light('Cool fill',(1.7,-1.6,1.55),94,1.2,2.3,(.79,.88,1),(0,0,1))
light('Left edge',(-1.4,.9,1.8),200,.55,2.5,(.79,.86,.93),(0,0,.95))
light('Crown and shoulder edge',(1.1,1.3,2.8),270,.8,2.0,(1,.98,.92),(0,0,1.16))
sole=min(v['positions'][:,1].min() for k,v in meshes.items() if k.startswith('skin_foot'))
bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,sole-.0004));bpy.context.object.name='Gallery floor';bpy.context.object.data.materials.append(mat('Gallery floor'))
bpy.ops.object.camera_add();cam=bpy.context.object;sc.camera=cam
views={'front':(0,.88,2.09),'side':(90,.88,2.09),'back':(180,.88,2.09),'three-quarter':(31,.88,2.09),'pectoral-contours':(16,1.275,.74),'dorsal-contours':(157,1.23,.78),'portrait':(25,1.61,.48),'quadriceps':(17,.61,.73)}
def frame(name):
    a,z,span=views[name];a=math.radians(a);cam.location=(4*math.sin(a),-4*math.cos(a),z+.18);aim(cam,(0,0,z));cam.data.type='ORTHO';cam.data.ortho_scale=span
    sc.render.resolution_x=610 if span>1 else 780;sc.render.resolution_y=840 if span>1 else 720;sc.render.resolution_percentage=100
if v2:
    views.update({'upper-arm':(65,1.255,.63),'glutes-and-hamstrings':(160,.76,.74),'calves':(140,.29,.57),'chest':(8,1.23,.70)})
    for view in ['front','side','back','three-quarter','pectoral-contours','dorsal-contours','quadriceps','upper-arm','glutes-and-hamstrings','calves']:
        views[view+'-unlined']=views[view]
frame('three-quarter')
sc['Attribution']='BodyX Obsidian, CC BY-SA 4.0. See LICENSE-ANATOMY.md. Adapted head by Lee Perry-Smith / Infinite-Realities, CC BY 3.0.'
if v2:sc['Attribution']='BodyX Athletic Sculpture, CC BY-SA 4.0. Z-Anatomy, BodyParts3D, MakeHuman and SMK KAS224. See LICENSE-ANATOMY.md.'
sc['Surface atlas']=json.dumps(h['obsidian'])
for area in bpy.context.screen.areas:
    if area.type=='VIEW_3D':area.spaces.active.region_3d.view_perspective='CAMERA';area.spaces.active.shading.type='MATERIAL'
bpy.ops.object.select_all(action='DESELECT')
sculpt_folder='upper-body' if upper_body else 'muscle-study' if muscle_study else 'obsidian-v2'
sculpt_source=Path(os.environ.get('BODYX_SCULPT_SOURCE',R/'out'/sculpt_folder/'fresh-surface.npz'))
if v2 and sculpt_source.exists():
    source=np.load(sculpt_source)
    me=bpy.data.meshes.new('Continuous editable body')
    me.from_pydata(coords(source['rest'] if 'rest' in source else source['p']).tolist(),[],source['f'].tolist());me.update()
    me.polygons.foreach_set('use_smooth',np.ones(len(me.polygons),bool))
    obj=bpy.data.objects.new('Athletic body · continuous sculpt',me)
    edit=bpy.data.collections.new('Sculpt master · isolate to edit');sc.collection.children.link(edit);edit.objects.link(obj)
    if 'offsets' in source:
        obj.shape_key_add(name='Registered baseline')
        rest=source['rest']
        for name,offset in zip(source['layer_names'],source['offsets']):
            key=obj.shape_key_add(name=str(name),from_mix=False)
            key.data.foreach_set('co',coords(rest+offset).astype('f').ravel())
            key.value=1.0
    for i,name in enumerate(k for k in meshes if k.startswith('skin_')):
        group=obj.vertex_groups.new(name=name)
        group.add(np.unique(source['f'][source['owner']==i]).tolist(),1,'REPLACE')
    me.materials.append(bpy.data.materials['graphite']);edit.hide_render=True;edit.hide_viewport=True
bpy.ops.file.pack_all();bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(D/(stem+'.blend')),compress=True)
for o in ex.objects:o.select_set(True)
bpy.ops.export_scene.gltf(filepath=str(D/(stem+'.glb')),use_selection=True,export_format='GLB',export_extras=True,export_attributes=False,export_skins=False)
for view in (sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else views):
    if v2:
        bs=bpy.data.materials['obsidian'].node_tree.nodes['Principled BSDF'];nt=bpy.data.materials['obsidian'].node_tree
        if view.endswith('-unlined'):
            if bs.inputs['Base Color'].is_linked:nt.links.remove(bs.inputs['Base Color'].links[0])
            bs.inputs['Base Color'].default_value=(.014,.017,.019,1)
        elif not bs.inputs['Base Color'].is_linked:nt.links.new(next(n for n in nt.nodes if n.type=='TEX_IMAGE').outputs['Color'],bs.inputs['Base Color'])
    frame(view);sc.render.filepath=str(D/'render'/(view+'.png'));bpy.ops.render.render(write_still=True)
