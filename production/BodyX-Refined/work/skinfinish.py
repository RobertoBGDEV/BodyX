from data import *
from PIL import Image
import cv2,ctypes as ct
from scipy.ndimage import distance_transform_edt
cv2.setNumThreads(2)
def rd(path):return np.array(Image.open(path).convert('RGB'),dtype='f')
def save(im,name):Image.fromarray(np.uint8(np.clip(im,0,255))).save(O/name,quality=94,subsampling=0)
def gaussian(v,w):return np.exp(-(v/w)**2)
base=R/'Assets/Fallback/Athlete-Scan';size=2048
_,meshes=b.read(base/'body_athlete.bxm');coords=np.zeros((size,size,3),'f')
atlas=ct.CDLL(str(D/'work/atlas.so')).atlas
for k,m in meshes.items():
 if not k.startswith('skin_'):continue
 for sub in m['submeshes']:
  if sub['material']!='skin':continue
  ii=m['indices'].ravel()[sub['start']:sub['start']+sub['count']].reshape(-1,3).astype('i')
  args=[ii,m['uvs'].astype('f'),m['positions'].astype('f'),coords]
  atlas(size,len(ii),*[a.ctypes.data_as(ct.c_void_p) for a in args])
valid=np.any(coords!=0,axis=2);idx=distance_transform_edt(~valid,return_distances=False,return_indices=True)
coord=coords[tuple(idx)];X,Y,Z=coord.transpose(2,0,1);ax=abs(X)
# Sample real cheek reflectance and microheight in object space so UV cut lines share the same detail.
uvface=u[cKDTree(p).query([.75,.96,1.8])[1]];cx,cy=(uvface*np.array([1,-1])+np.array([0,1]))*4096
im=rd(S/'lambertian.jpg');height=rd(S/'Infinite-Level_02_Disp_NoSmoothUV-4096.jpg')[:,:,0]
sl=(slice(int(cy)-142,int(cy)+142),slice(int(cx)-142,int(cx)+142))
patch=im[sl];patch=patch-cv2.GaussianBlur(patch,(0,0),10)
hp=height[sl]-cv2.GaussianBlur(height[sl],(0,0),3)
xx=X*3300+Z*1340+25*np.sin(Y*10);yy=Y*3550-460*X+Z*985
def tile(img):return cv2.remap(img,xx.astype('f'),yy.astype('f'),cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
fine=tile(hp);chrom=tile(patch);alb=rd(base/'skin_albedo.jpg')
# Unify low-frequency color across the sternum's two UV banks. Preserve pores and fine pigment.
mid=np.clip((.048-ax)/.029,0,1)*np.clip((Z-.075)/.045,0,1)*np.clip((Y-1.002)/.031,0,1)*np.clip((1.418-Y)/.035,0,1)
lo=cv2.GaussianBlur(alb,(0,0),6)
sec=np.linspace(1.005,1.425,84);cols=[]
for y in sec:
 mask=valid&(ax>.029)&(ax<.053)&(abs(Y-y)<.007)&(Z>.101)
 cols.append(np.median(alb[mask],axis=0) if mask.any() else [139,100,77])
co=np.array(cols);target=np.stack([np.interp(Y,sec,co[:,j]) for j in range(3)],axis=2)
alb+=mid[:,:,None]*(target-lo)*.93
detail=gaussian(Y-1.17,.46)*.33+.23;alb+=chrom*detail[:,:,None]
sun=.48*gaussian(Y-1.33,.13)+.34*gaussian(ax-.245,.07)*gaussian(Y-1.05,.24)
alb+=sun[:,:,None]*np.array([2.6,1.1,-.5])+np.array([1.6,2.9,3.1])
save(alb,'skin_albedo.jpg')
normal=cv2.resize(rd(base/'skin_normal.png'),(size,size),interpolation=cv2.INTER_CUBIC)/127.5-1
normal[:,:,:2]*=(.72-.58*mid)[:,:,None]
# Limit gradients at UV-island transitions to suppress false ridges at atlas seams.
gentle=(abs(cv2.Sobel(Y,cv2.CV_32F,1,0))<.04)&(abs(cv2.Sobel(Y,cv2.CV_32F,0,1))<.04)
for j,(a,bb,sgn) in enumerate([(1,0,-1),(0,1,1)]):normal[:,:,j]+=np.clip(cv2.Sobel(fine,cv2.CV_32F,a,bb)*.0045,-.145,.145)*sgn*gentle
normal[:,:,2]=np.sqrt(np.maximum(.05,1-np.sum(normal[:,:,:2]**2,axis=2)));save((normal+1)*127.5,'skin_normal.png')
rough=cv2.resize(rd(base/'skin_roughness.jpg')[:,:,0],(size,size),interpolation=cv2.INTER_CUBIC)
rough=145+.50*(rough-138)+.98*np.clip(fine,-7,7)+5*gaussian(Y-.78,.27)-6*sun
save(rough,'skin_roughness.jpg')
# Bronze/brown iris stroma, graded limbus and vascular sclera, with the medial area carried by the caruncle.
eye=rd(base/'eye_brown.png');N=eye.shape[0];y,x=np.mgrid[:N,:N]/N;dx=x-.5;dy=y-.5;rr=np.hypot(dx,dy)*.037/.006
ir=np.clip((1.03-rr)/.09,0,1);fib=gaussian(rr-.61,.25)
eye*=1-.12*ir[:,:,None];eye+=fib[:,:,None]*np.array([8,4,1])
sclr=(1-ir)*(.50+.5*np.clip(-dy*8+.4,0,1));eye-=sclr[:,:,None]*np.array([18,20,22])
save(eye,'eye_brown.png')
lid=rd(base/'lid_margin.png');lid[:,int(lid.shape[1]*.88):]=np.array([157,94,87]);save(lid,'lid_margin.png')
