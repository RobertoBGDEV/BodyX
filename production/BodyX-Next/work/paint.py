from data import *
import cv2,ctypes as ct
from PIL import Image
cv2.setNumThreads(3)
def wr(name,pix,**args):Image.fromarray(np.clip(pix,0,255).astype('uint8')).save(O/name,**args)
def cimg(path):return np.asarray(Image.open(path).convert('RGB'),dtype='f')
def resize(a,size):return cv2.resize(a,(size,size),interpolation=cv2.INTER_CUBIC)
def blur(a,sigma):
 # A downsampled broad radiometric field is enough for illumination correction.
 if sigma>12:return cv2.resize(cv2.GaussianBlur(cv2.resize(a,None,fx=.125,fy=.125,interpolation=cv2.INTER_AREA),(0,0),sigma/8),a.shape[:2][::-1],interpolation=cv2.INTER_CUBIC)
 return cv2.GaussianBlur(a,(0,0),sigma)
def sat(x):return np.clip(x,0,1)
def world(size):
 dst=np.zeros((size,size,3),'f');atlas=ct.CDLL(str(D/'work/atlas.so')).atlas;order=np.argsort(p[i,2].mean(1));arr=[np.ascontiguousarray(i[order],dtype='i'),u.astype('f'),p.astype('f'),dst];atlas(size,len(i),*[v.ctypes.data_as(ct.c_void_p) for v in arr]);return dst
rng=np.random.default_rng(286);world1=world(1024);X,Y,Z=world1.transpose(2,0,1)
f=sat((Z-.50)/.9);A0=abs(X+.105)
def ga(v,w):return np.exp(-(v/w)**2)
# Native four-megapixel-per-quadrant scan reflectance. Retain melanin and vascular colour.
alb=cimg(S/'lambertian.jpg');lum=alb[:,:,0]*.26+alb[:,:,1]*.60+alb[:,:,2]*.14
# Remove residual broad exposure and cast shading. Protect brows, beard and lip pigment.
coarse=blur(lum,76);protect=ga(Y-2.02,.115)*ga(A0-.75,.47)+ga(Y-.43,.13)*ga(A0,.46)
mask=.32+.44*(1-sat(resize(protect,4096)));corr=np.clip((143+1)/(coarse+1),.80,1.26)**mask
alb*=corr[:,:,None];del corr
# Grade to matching olive/tan reflectance, retaining the real freckle distribution.
alb*=np.array([.826,.856,.802],dtype='f')
# The colour must flow into the existing body's UV atlas at the neck.
neck=resize(sat((-Y-.34)/1.24),4096);low=blur(alb,44)
target=np.array([133,101,78],dtype='f')
alb+=neck[:,:,None]*(target-low)*.91
wr('face_albedo.jpg',alb,quality=92,subsampling=0)
disp=np.asarray(Image.open(S/'Infinite-Level_02_Disp_NoSmoothUV-4096.jpg').convert('L'),dtype='f')
micro=disp-blur(disp,3.4)
wr('face_microdetail.png',128+micro*5.1)
macro=resize(cimg(S/'Infinite-Level_02_Tangent_SmoothUV.jpg')/127.5-1,2048)
d=resize(micro,2048);dx=cv2.Sobel(d,cv2.CV_32F,1,0,ksize=3);dy=cv2.Sobel(d,cv2.CV_32F,0,1,ksize=3)
macro[:,:,:2]*=.68
macro[:,:,0]-=.008*dx;macro[:,:,1]+=.008*dy;macro[:,:,2]=np.sqrt(np.maximum(.025,1-(macro[:,:,:2]**2).sum(2)));macro/=np.linalg.norm(macro,axis=2,keepdims=True)
wr('face_normal.png',(macro+1)*127.5)
spec=cv2.resize(cimg(S/'Map-SPEC.jpg')[:,:,0],(2048,2048))/255
oily=resize(f*(.7*ga(X+.1,.3)*ga(Y-1.4,.75)+.4*ga(Y-2.55,.60)),2048)
wr('face_roughness.jpg',165-spec*42-oily*15+np.clip(d,-5,5)*1.2,quality=93)
# The undercoat follows the scan UVs and the coiffure's flow, between individual geometric strands.
ang=np.arctan2(X+.105,Z-.02);flow=ang*195+Y*62+np.sin(ang*8+Y*4)*4
grain=rng.normal(0,1,X.shape);strand=.5+.5*np.cos(flow+1.4*np.sin(ang*27+Y*6))
rgb=np.array([32,24,20])+(.5*grain+strand*8+4*np.sin(ang*12+Y*4))[:,:,None]
wr('scalp_albedo.jpg',rgb,quality=94)
# Each strand samples its own longitudinal root-to-tip pigment trajectory.
y,x=np.mgrid[0:256,0:256]/255
brown=(.48+.95*x)*(.70+.30*(1-y))*(1+.03*np.sin(x*490+y*7))
wr('groom_albedo.png',np.array([52,37,28])*brown[:,:,None])
# Eye texture in physical units; iris radius 5.7mm, pupil radius 2.05mm, subtle scleral veins.
N=1024;y,x=np.mgrid[0:N,0:N].astype('f');x=(x+.5-N/2)*.037/N;y=(y+.5-N/2)*.037/N
r=np.hypot(x,y);ang=np.arctan2(y,x);irisr=.00585;rr=r/irisr
fib=np.zeros_like(x)
for mult,amp in [(41,.55),(77,.40),(153,.29),(232,.18),(309,.16)]:
 fib+=amp*np.sin(ang*mult+2.3*np.sin(ang*9+rr*4.9)+rr*rng.uniform(4,14))
fib+=.30*np.sin(rr*59+fib);ring=np.exp(-((rr-.91)/.105)**2)
iris=np.array([73,50,31])+fib[:,:,None]*np.array([16,13,8])+((1-rr)*14-ring*23)[:,:,None]
iris=iris*(.15+.85*sat((rr-.328)/.035))[:,:,None]
vein=ga(np.sin(ang*17+rr*4+np.sin(rr*7+ang*6)),.065)*sat((rr-1.2)/1.0)
white=np.array([214,204,195])-(3.5*vein+3.7*ga(rr-1,.15))[:,:,None]*np.array([.4,1.2,1.6])
mix=sat((1.002-rr)/.014)[:,:,None];wr('eye_brown.png',white*(1-mix)+iris*mix)
