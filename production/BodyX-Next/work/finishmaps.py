from data import *
import cv2,bpy,ctypes as ct
from mathutils.bvhtree import BVHTree
from PIL import Image
rng=np.random.default_rng(105);cv2.setNumThreads(3)
def put(im,f):Image.fromarray(np.clip(im,0,255).astype('uint8')).save(O/f,quality=94)
def drawatlas(size,data):
 out=np.zeros((size,size,3),'f'); atlas=ct.CDLL(str(D/'work/atlas.so')).atlas
 arr=[np.ascontiguousarray(i,dtype='i'),u.astype('f'),data.astype('f'),out]
 atlas(size,len(i),*[a.ctypes.data_as(ct.c_void_p) for a in arr]);return out
pos=drawatlas(1024,p);X,Y,Z=pos.transpose(2,0,1)
# Spatially varying collar match, estimated from the original body at each section angle.
ring=np.load(D/'work/ring.npz');angles=np.arctan2(ring['p'][:,0],ring['p'][:,2]+.015)
theta=np.arctan2((X+.105)*.0472,.0488*Z+.026)
rgb=[]
for angle in np.arange(-np.pi,np.pi,np.pi/60):
 weights=np.exp((np.cos(angles-angle)-1)*13);rgb.append(np.average(ring['color'],weights=weights,axis=0))
rgb=np.array(rgb);tar=np.stack([np.interp(theta,np.arange(-np.pi,np.pi,np.pi/60),rgb[:,k],period=2*np.pi) for k in range(3)],2).astype('f')
def histface():
 im=np.asarray(Image.open(O/'face_albedo.jpg'),dtype='f');lo=cv2.GaussianBlur(cv2.resize(im,(512,512)),(0,0),6);lo=cv2.resize(lo,(1024,1024))
 factor=np.clip((.00-Y)/1.35,0,1);factor=factor*factor*(3-2*factor)
 # A warmer olive cast across the sun-exposed cheeks and neck (keep lip/brow/ear signal).
 im*=np.array([.994,.961,.914],'f')
 shift=(tar-lo*np.array([.994,.961,.914],'f'))*factor[:,:,None]
 im+=cv2.resize(shift,(4096,4096));put(im,'face_albedo.jpg')
histface()
# Warm photographic sclera, radial iris fibres and pupil sampled from the licensed previous eye atlas.
src=np.asarray(Image.open(A/'eye_brown.png').convert('RGB'),dtype='f');H,W=src.shape[:2]
lum=src.mean(2)
# Left/lower eyeball has one intact iris separated from the black accessory island.
yy,xx=np.indices((H,W));sel=(xx<W*.48)&(yy>H*.52)&(lum<58)
cy,cx=np.mean(yy[sel]),np.mean(xx[sel]);print('eye texture centre',cx,cy)
N=1024;y,x=np.indices((N,N),dtype='f');dx=x-N*.5;dy=y-N*.5
radius=np.hypot(dx,dy)/N*.037
# Locate the limbus in the source by outward brightness transition along the horizontal axis.
line=lum[int(cy),int(cx):int(cx)+int(W*.2)];rad=np.argmax(line>145);rad=rad if rad>20 else W*.118
ratio=rad/(N*.0060/.037);eye=cv2.remap(src,(cx+ratio*dx).astype('f'),(cy+ratio*dy).astype('f'),cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT)
rr=radius/.006;iris=np.clip((1.07-rr)/.12,0,1)
# Avoid sampling other UV islands beyond the photographed iris.
white=np.array([213,201,190],'f');w=np.clip((rr-1.02)/.48,0,1)[:,:,None]
eye=eye*(1-w)+white*w
edge=np.clip((np.abs(dx)/N-.21)/.28,0,1)
# Periocular tissue filters the light at the two canthi and under the upper lid.
shadow=(.84-.22*edge-.14*np.clip(-dy/N*8+.28,0,1))
eye*=((1-iris)*shadow+iris*.70)[:,:,None];eye[:,:,2]*=.96
# Thin vascular veil, roseate at the corners; retain radial photographic pigment in the iris.
veins=(np.exp(-(np.sin(11*np.arctan2(dy,dx)+.016*radius*N+1.1*np.sin(dx/47+dy/21))/.075)**2)*edge*np.clip((rr-1.12)*2,0,1))
eye-=((edge**1.7)*11+veins*3)[:,:,None]*np.array([.12,.73,.93])
irisface=np.clip((.995-rr)/.08,0,1)*np.clip((rr-.27)/.12,0,1)
eye+=irisface[:,:,None]*np.array([11,7,4])
put(eye,'eye_brown.png')
yy,xx=np.indices((128,256));upper=xx<128;t=yy/128
l=np.zeros((128,256,3));l[upper]=np.array([124,82,70]);l[~upper]=np.array([160,111,95]);l*=1-.20*t[:,:,None];put(l,'lid_margin.png')
# Independent indirect-light visibility field from rays cast on the actual scan mesh.
tree=BVHTree.FromPolygons(p.tolist(),i.tolist(),all_triangles=True);vis=np.zeros(len(p));N0=b._unit(n);samples=30
gold=np.pi*(3-np.sqrt(5))
for j0,(q,v) in enumerate(zip(p,N0)):
 side=np.cross(v,[0,1,0] if abs(v[1])<.92 else [0,0,1]);side/=max(np.linalg.norm(side),1e-9);orth=np.cross(v,side);occ=0.
 for j1 in range(samples):
  r=np.sqrt((j1+.5)/samples);angle=j1*gold+j0*.09;dr=v*np.sqrt(1-r*r)+r*(side*np.cos(angle)+orth*np.sin(angle))
  dist=tree.ray_cast(q+.004*v,dr,.52)[3];occ+=0 if dist is None else max(0,1-dist/.52)
 vis[j0]=1-occ/samples
ao=drawatlas(1024,np.repeat(vis[:,None],3,axis=1))[:,:,0];ao[ao==0]=1;put(ao*255,'face_occlusion.jpg')
# Strand layer on the undercoat, generated in the scan UVs from the same 3D groom guides.
f=np.load(D/'work/growth.npz');cp,cu,ci=f['cp'],f['cu'],f['ci'];guides=f['trajectory'];bt=BVHTree.FromPolygons(cp.tolist(),ci.tolist(),all_triangles=True)
out=[]
for q in guides.reshape(-1,3):
 pt,_,id0,_=bt.find_nearest(q);ids=ci[id0];a,b0,c=cp[ids];e=b0-a;v=c-a;w=np.array(pt)-a
 d00=e@e;d01=e@v;d11=v@v;d20=w@e;d21=w@v;den=max(d00*d11-d01*d01,1e-25)
 a1=(d11*d20-d01*d21)/den;a2=(d00*d21-d01*d20)/den;out.append(cu[ids[0]]+a1*(cu[ids[1]]-cu[ids[0]])+a2*(cu[ids[2]]-cu[ids[0]]))
out=np.array(out).reshape(*guides.shape[:2],2);out[:,:,1]=1-out[:,:,1];out*=2048
tex=np.zeros((2048,2048,3),np.uint8);tex[:]=[36,27,23];T=np.linspace(0,1,out.shape[1]);K=len(T)
for line in out:
 if np.max(np.abs(np.diff(line,axis=0)))>80:continue
 dxy=np.gradient(line,axis=0);side=np.c_[-dxy[:,1],dxy[:,0]];side/=np.maximum(np.linalg.norm(side,axis=1,keepdims=True),1e-8)
 for strand in range(37):
  off=rng.uniform(-6.8,6.8);phase=rng.uniform(0,6.28)
  l=line+side*(off*(.90+.39*np.sin(T*4+phase))+1.6*np.sin(T*7+phase))[:,None]+rng.normal(0,.3,(K,2))
  col=rng.uniform(.50,1.52)*np.array([48,35,28]);cv2.polylines(tex,[np.int32(l*16)],False,tuple(map(int,col)),int(rng.choice([1,1,2])),cv2.LINE_AA,4)
put(tex,'scalp_albedo.jpg')

height=cv2.GaussianBlur(tex[:,:,0].astype('f'),(0,0),.75)
dx=cv2.Sobel(height,cv2.CV_32F,1,0)*.008
dy=cv2.Sobel(height,cv2.CV_32F,0,1)*.008
nn=np.stack([-dx,dy,np.ones_like(dx)],2);nn/=np.linalg.norm(nn,axis=2,keepdims=True)
put((nn+1)*127.5,'scalp_normal.png')

# Cross-fade the scant terminal hairs into shaved temples and nape on the shared scan UV.
wx=(X+.105)*.0472;wy=1.631+.052*(Y-1.67);wz=.0488*Z+.011
az=np.arctan2(wx,wz-.008);front=(1+np.cos(az))/2;side=np.exp(-((abs(az)-1.65)/.86)**2)
line=1.573+.031*np.exp(-((abs(az)-1.60)/.49)**2)+.114*front**1.5+.013*np.exp(-((abs(az)-.78)/.31)**2)+.0028*np.sin(az*6+.3)+.0014*np.sin(az*13)
burn=.010*np.exp(-((abs(az)-1.22)/.11)**2)
distance=wy-line+burn
r=np.clip((distance+.003+.009*side)/(.008+.025*side),0,1)
r*=r*(3-2*r)
fade=cv2.resize(r,(2048,2048))
grain=rng.random(fade.shape).astype('f')
fade=np.clip(fade+(np.clip((grain-.79)*4,0,1)-.12)*fade*(1-fade)*2.7,0,1)
face=np.asarray(Image.open(O/'face_albedo.jpg'),dtype='f');loface=cv2.resize(face,(2048,2048),interpolation=cv2.INTER_AREA)
hair=tex.astype('f');interp=fade[:,:,None];put(loface*(1-interp)+hair*interp,'scalp_albedo.jpg')
fr=cv2.resize(fade,(4096,4096));mask=cv2.resize(np.clip((distance+.022)/.017,0,1),(4096,4096))
area=cv2.resize(((Y>-.34)&(np.abs(pos).sum(2)>0)).astype('f'),(4096,4096))
# Slightly warmer melanin values on the face for continuity with the existing olive body.
face*=1-area[:,:,None]*np.array([.019,.038,.055],'f')
face+=(cv2.resize(hair,(4096,4096))-face)*(fr*mask)[:,:,None]
put(face,'face_albedo.jpg')
