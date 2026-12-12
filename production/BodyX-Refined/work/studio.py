from pathlib import Path
import bpy,sys,numpy as np,math,json,os
from mathutils import Vector
repo=Path('/workspace/BodyX'); dest=Path('/workspace/shared/BodyX-Refined')
sys.path.insert(0,str(repo/'tools/anatomy-pipeline'))
import bxm_py
stage=sys.argv[1]; base=stage=='before'; pack=repo/('Assets/Fallback/Athlete-Previous' if base else 'out/refined-athlete')
h,meshes=bxm_py.read(pack/'body_athlete.bxm')
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene; sc.render.engine='CYCLES';sc.cycles.device='CPU';sc.cycles.samples=14 if stage=='draft' else 32
sc.render.threads_mode='FIXED';sc.render.threads=4;sc.cycles.use_denoising=True
sc.world=bpy.data.worlds.new('Studio ambient');sc.world.use_nodes=True;sc.world.node_tree.nodes['Background'].inputs[0].default_value=(.47,.49,.52,1);sc.world.node_tree.nodes['Background'].inputs[1].default_value=.55
def material(kind):
 m=bpy.data.materials.new(kind);m.use_nodes=True
 tree=m.node_tree; bs=tree.nodes['Principled BSDF'];bs.inputs['Roughness'].default_value={'haircard':.56,'cloth':.81,'eyeball':.28,'cornea':.055}.get(kind,.48)
 def image_node(filename,color):
  n=tree.nodes.new('ShaderNodeTexImage');n.image=bpy.data.images.load(str(pack/filename),check_existing=True)
  if not color:n.image.colorspace_settings.name='Non-Color'
  return n
 def connect(n,src,d,key):tree.links.new(n.outputs[src],d.inputs[key])
 stem={'skin':'skin','face':'face','lips':'face'}.get(kind)
 if kind in ('bone','muscle','tendon','connective','eye'):
  bs.inputs['Base Color'].default_value={'bone':(.86,.76,.61,1),'muscle':(.38,.105,.075,1),'tendon':(.76,.65,.52,1),'connective':(.69,.61,.55,1),'eye':(.65,.69,.70,1)}[kind]
 if stem:
  connect(image_node(stem+'_albedo.jpg',True),'Color',bs,'Base Color')
  connect(image_node(stem+'_roughness.jpg',False),'Color',bs,'Roughness')
  n=tree.nodes.new('ShaderNodeNormalMap');n.inputs['Strength'].default_value=.52
  connect(image_node(stem+'_normal.png',False),'Color',n,'Color');connect(n,'Normal',bs,'Normal')
  if kind=='face' and not base:
   name='glTF Material Output';group=bpy.data.node_groups.get(name)
   if group is None:
    group=bpy.data.node_groups.new(name,'ShaderNodeTree');group.interface.new_socket(name='Occlusion',in_out='INPUT',socket_type='NodeSocketFloat')
   gn=tree.nodes.new('ShaderNodeGroup');gn.node_tree=group;connect(image_node('face_occlusion.jpg',False),'Color',gn,'Occlusion')
   master=image_node('face_microdetail.png',False);master.label='Scanned micro-height master (combined in tangent normal)';master.location=(-500,-480)
  bs.inputs['IOR'].default_value=1.45 if not base else 1.5;bs.inputs['Subsurface Weight'].default_value=.14;bs.inputs['Subsurface Scale'].default_value=.0026;bs.inputs['Subsurface Radius'].default_value=(1,.42,.21);bs.inputs['Specular IOR Level'].default_value=.29
 elif kind=='ocularfilm':
  bs.inputs['Base Color'].default_value=(.24,.19,.16,1);bs.inputs['Alpha'].default_value=.10
  bs.inputs['IOR'].default_value=1.376;bs.inputs['Roughness'].default_value=.052;bs.inputs['Coat Weight'].default_value=.95
  bs.inputs['Coat Roughness'].default_value=.045
 elif kind=='lidmargin':
  connect(image_node('lid_margin.png',True),'Color',bs,'Base Color')
  bs.inputs['Roughness'].default_value=.37;bs.inputs['Specular IOR Level'].default_value=.36
 elif kind in ('groom','undercoat'):
  connect(image_node('groom_albedo.png' if kind=='groom' else 'scalp_albedo.jpg',True),'Color',bs,'Base Color')
  bs.inputs['Roughness'].default_value=.53 if kind=='groom' else .78
  bs.inputs['Specular IOR Level'].default_value=.24 if kind=='groom' else .08
  if kind=='undercoat':
   n=tree.nodes.new('ShaderNodeNormalMap');n.inputs['Strength'].default_value=.48
   connect(image_node('scalp_normal.png',False),'Color',n,'Color');connect(n,'Normal',bs,'Normal')
  bs.inputs['Anisotropic'].default_value=.42 if kind=='groom' else .1
 elif kind=='haircard':
  bs.inputs['Specular IOR Level'].default_value=.22 if not base else .5;bs.inputs['Roughness'].default_value=.68 if not base else .56
  n=image_node('hair_strands.png',True);connect(n,'Color',bs,'Base Color');connect(n,'Alpha',bs,'Alpha');m.surface_render_method='DITHERED';m.use_backface_culling=False
 elif kind=='eyeball':
  connect(image_node('eye_brown.png',True),'Color',bs,'Base Color')
  bs.inputs['Coat Weight'].default_value=.55;bs.inputs['Coat Roughness'].default_value=.046
  bs.inputs['Roughness'].default_value=.23
 elif kind=='cornea':
  bs.inputs['Base Color'].default_value=(1,1,1,1);bs.inputs['Alpha'].default_value=.045
 elif kind=='cloth':
  bs.inputs['Base Color'].default_value=(.012,.016,.021,1)
  if not base:connect(image_node('shorts-knit.png',True),'Color',bs,'Base Color')
 # Keep the embedded PBR maps legible when opening the shader editor.
 imgs=[node for node in tree.nodes if node.type=='TEX_IMAGE']
 for j,node in enumerate(imgs):
  node.location=(-720,300-265*j);node.label=node.image.name
 for node in tree.nodes:
  if node.type=='NORMAL_MAP':node.location=(-390,-200)
  elif node.type=='GROUP':node.location=(-300,-490)
 bs.location=(0,300);tree.nodes['Material Output'].location=(350,300)
 return m
def coords(a):return np.stack([a[:,0],-a[:,2],a[:,1]],1)
objs=[]
atlas=bpy.data.collections.new('Internal anatomy');sc.collection.children.link(atlas);atlas.hide_viewport=True;atlas.hide_render=True
for k,v in meshes.items():
 exterior=k.startswith('skin_') or k in ('head','eyes')
 if not exterior and stage!='final':continue
 P,N,U,I=[v[x] for x in ('positions','normals','uvs','indices')]
 me=bpy.data.meshes.new(k);me.vertices.add(len(P));me.vertices.foreach_set('co',coords(P).astype('f').ravel());me.loops.add(I.size);me.loops.foreach_set('vertex_index',I.astype('i').ravel());me.polygons.add(len(I));me.polygons.foreach_set('loop_start',np.arange(0,I.size,3,dtype='i'));mi=np.zeros(len(I),'i')
 for j,s in enumerate(v['submeshes']):
  kind=s['material'];me.materials.append(bpy.data.materials.get(kind) or material(kind));mi[s['start']//3:(s['start']+s['count'])//3]=j
 me.polygons.foreach_set('material_index',mi);me.polygons.foreach_set('use_smooth',np.ones(len(I),bool));uv=me.uv_layers.new();uv.data.foreach_set('uv',U[I].astype('f').ravel());me.update();me.normals_split_custom_set_from_vertices(coords(N).tolist())
 o=bpy.data.objects.new(k,me)
 if exterior:
  sc.collection.objects.link(o);objs.append(o);o['bodyx_id']=k
  if k=='head':
   for s0 in v['submeshes']:
    ids=np.unique(I.ravel()[s0['start']:s0['start']+s0['count']]);o.vertex_groups.new(name=s0['material']).add(ids.tolist(),1.0,'REPLACE')
 else:
  atlas.objects.link(o);o['bodyx_anatomy_id']=k
def aim(o,t):o.rotation_euler=(Vector(t)-o.location).to_track_quat('-Z','Y').to_euler()
def light(n,loc,energy,size,c):
 bpy.ops.object.light_add(type='AREA',location=loc);o=bpy.context.object;o.name=n;o.data.energy=energy;o.data.shape='DISK';o.data.size=size;o.data.color=c;aim(o,(0,0,1.12))
light('Window',(-2.1,-2.6,3.45),215,2.35,(1,.933,.86));light('Bounce',(2.2,-1.9,2),88,2.8,(.86,.93,1));light('Edge',(.6,1.9,2.9),175,2,(1,.95,.87))
if not base:
 bpy.ops.object.light_add(type='AREA',location=(-.42,-.78,1.99));catch=bpy.context.object;catch.name='Eye catchlight';catch.data.energy=4;catch.data.shape='DISK';catch.data.size=.10;aim(catch,(0,-.10,1.63))
floor_z=min(m['positions'][:,1].min() for k,m in meshes.items() if k.startswith('skin_'))-.0006
# Continuous cove behind each orthographic view.
rings=[(.05,floor_z),(6.5,floor_z)]
for a in np.linspace(0,np.pi/2,24)[1:]:rings.append((6.5+2*np.sin(a),floor_z+2*(1-np.cos(a))))
rings.append((8.5,12))
v=[(r*np.cos(a),r*np.sin(a),z) for r,z in rings for a in np.arange(96)*2*np.pi/96]
f=[tuple(range(95,-1,-1))]+[(j*96+i,j*96+(i+1)%96,(j+1)*96+(i+1)%96,(j+1)*96+i) for j in range(len(rings)-1) for i in range(96)]
me=bpy.data.meshes.new('Cyclorama');me.from_pydata(v,[],[tuple(reversed(face)) for face in f]);me.update()
floor=bpy.data.objects.new('Neutral studio cove',me);sc.collection.objects.link(floor)
mat=bpy.data.materials.new('Backdrop');mat.diffuse_color=(.21,.23,.24,1);floor.data.materials.append(mat)
for poly in me.polygons:poly.use_smooth=True
bpy.ops.object.camera_add();cam=bpy.context.object;sc.camera=cam
views={'front':(0,.9,1.96),'side':(90,.9,1.96),'back':(180,.9,1.96),'three-quarter':(33,.9,1.96),'face':(12,1.638,.39),'hair':(138,1.682,.32),'torso':(12,1.217,.69)}
def frame(view):
 yaw,z,span=views[view];a=math.radians(yaw);cam.location=(4*math.sin(a),-4*math.cos(a),z+.035);aim(cam,(0,0,z));cam.data.type='ORTHO';cam.data.ortho_scale=span
 sc.render.resolution_x=560 if span>1 else 680;sc.render.resolution_y=800 if span>1 else 680;sc.render.resolution_percentage=100
if stage=='final':
 for screen in bpy.data.screens:
  for area in screen.areas:
   if area.type=='VIEW_3D':
    area.spaces.active.region_3d.view_perspective='CAMERA'
    area.spaces.active.shading.color_type='TEXTURE'
 bpy.ops.object.select_all(action='DESELECT');bpy.context.view_layer.objects.active=bpy.data.objects['head']
 sc['Attribution']='Adapted head scan by Lee Perry-Smith / Infinite-Realities, CC BY 3.0. BodyX atlas CC BY-SA 4.0. See accompanying notices.'
 # A single control drives the same spatial wrist deformation on surface, muscle, tendon and bone.
 from wrist import handpose
 sc['wrist_relax']=0.0;sc.id_properties_ui('wrist_relax').update(min=0.,max=1.,description='Relaxed wrist and finger study. Zero is the registered app pose.')
 for obj in [*objs,*atlas.objects]:
  data=obj.data;co=np.empty(len(data.vertices)*3,'f');data.vertices.foreach_get('co',co);co=co.reshape(-1,3)
  app=np.c_[co[:,0],co[:,2],-co[:,1]];moved=handpose(app);delta=moved-app
  if np.max(np.abs(delta))<.00001:continue
  obj.shape_key_add(name='Atlas pose');shape=obj.shape_key_add(name='Relaxed wrists')
  shape.data.foreach_set('co',coords(moved).astype('f').ravel())
  drv=shape.driver_add('value').driver;drv.type='AVERAGE';var=drv.variables.new();var.name='amount';var.targets[0].id_type='SCENE';var.targets[0].id=sc;var.targets[0].data_path='["wrist_relax"]'
 frame('three-quarter');bpy.ops.file.pack_all();bpy.context.preferences.filepaths.save_version=0
 bpy.ops.wm.save_as_mainfile(filepath=str(dest/'BodyX-Refined.blend'),compress=True)
 bpy.ops.object.select_all(action='DESELECT')
 for o in objs:o.select_set(True)
 bpy.ops.export_scene.gltf(filepath=str(dest/'BodyX-Refined.glb'),use_selection=True,export_format='GLB',export_extras=True,export_morph=False,export_cameras=False,export_lights=False)
for name in sys.argv[2:]:
 frame(name);sc.render.filepath=str(dest/'render'/(stage+'-'+name+'.png'));bpy.ops.render.render(write_still=True)
