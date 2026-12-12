from data import *
import bpy,cv2,ctypes as ct
from PIL import Image
from mathutils.bvhtree import BVHTree
cv2.setNumThreads(2);size=2048
_,meshes=b.read(O/'body_athlete.bxm')
def load(name):return np.array(Image.open(A/name).convert('RGB'),dtype='f')
alb=load('skin_albedo.jpg');rough=load('skin_roughness.jpg');roughsize=rough.shape[0]
if roughsize!=size:rough=cv2.resize(rough,(size,size))
hand=[(.217,.718,.0058,.0041,-.15),(.234,.703,.0061,.0047,-.19),(.276,.697,.0068,.0048,-.12),(.300,.707,.0064,.0049,-.35),(.330,.758,.0055,.0045,-.48)]
foot=[(.0827,.1519,.0053,.0071,-.20),(.0990,.1518,.0033,.0044,-.18),(.1091,.1430,.0032,.0041,-.15),(.1184,.1293,.0031,.0037,-.12),(.1274,.1180,.0027,.0031,-.08)]
lib=ct.CDLL(str(D/'work/atlas.so')).atlas
def uv_atlas(m,data):
 out=np.zeros((size,size,3),'f');arr=[m['indices'].astype('i'),m['uvs'].astype('f'),data.astype('f'),out]
 lib(size,len(arr[0]),*[v.ctypes.data_as(ct.c_void_p) for v in arr]);return out
for isfoot in (False,True):
 for side in (-1,1):
  name='skin_'+('foot_' if isfoot else 'hand_')+('r' if side<0 else 'l')
  m=meshes[name];po=uv_atlas(m,m['positions']);nm=uv_atlas(m,m['normals'])
  tree=BVHTree.FromPolygons(m['positions'].tolist(),m['indices'].tolist(),all_triangles=True)
  x=po[:,:,0]*side;z=po[:,:,2] if isfoot else po[:,:,1]
  for xc,zc,rx,rz,lean in foot if isfoot else hand:
   orig=(xc*side,.3,zc) if isfoot else (xc*side,zc,-.25)
   direction=(0,-1,0) if isfoot else (0,0,1);loc=tree.ray_cast(orig,direction)[0]
   if loc is None:continue
   # Limit the mask to the dorsal face of each ungual phalanx, including turning normals at the free edge.
   vis=abs(po[:,:,1]-loc[1])<.008 if isfoot else abs(po[:,:,2]-loc[2])<.0075
   vis&=(nm[:,:,1]>-.06 if isfoot else nm[:,:,2]<.16)
   px=(x-xc-lean*(z-zc))/rx;py=(z-zc)/rz*(1 if isfoot else -1)
   dist=(abs(px)**3+abs(py+.05*px**2)**3)**(1/3)
   mask=np.clip((1.07-dist)/.17,0,1)*vis
   # Translucent nail bed, pale free edge, and a restrained crescent near the proximal fold.
   old=alb.copy();nail=old*.48+np.array([181,133,124])*.52
   edge=np.clip((py-.65+px**2*.19)/.25,0,1);moon=np.exp(-((py+.79+.14*px**2)/.20)**2)*np.exp(-px**2/.49)
   nail+=edge[:,:,None]*np.array([24,24,18])+moon[:,:,None]*np.array([7,6,5])
   alb+=mask[:,:,None]*(nail-alb);rough+=mask[:,:,None]*(95-rough)
   print(name,xc,round(float(mask.sum())))
Image.fromarray(np.uint8(np.clip(alb,0,255))).save(O/'skin_albedo.jpg',quality=95,subsampling=0)
if roughsize!=size:rough=cv2.resize(rough,(roughsize,roughsize),interpolation=cv2.INTER_AREA)
Image.fromarray(np.uint8(np.clip(rough[:,:,0],0,255))).save(O/'skin_roughness.jpg',quality=95)
