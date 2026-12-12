from data import *
import cv2
from PIL import Image
rng=np.random.default_rng(913);cv2.setNumThreads(2)
# Periodic fibre pattern around each narrow tube, root at the top. The mask is stable under mipmapping.
w=256;h=384;y,x=np.mgrid[:h,:w].astype('f');t=y/(h-1);a=x/w*2*np.pi
phase=a*36+2.1*np.sin(a*2+t*10)+.78*np.sin(a*7-t*7)+1.2*t
sp=.5+.5*np.cos(phase);sub=.5+.5*np.cos(phase*2.03+.8*np.sin(t*14))
light=(.54+.54*sp+.23*sub+.11*np.sin(a*6+t*3))*(.86+.14*t)
opacity=35+195*np.clip(sp*1.06+.12*sub,0,1)
rgba=np.dstack([light*47,light*33,light*25,opacity])
Image.fromarray(np.uint8(np.clip(rgba,0,255))).save(O/'hair_strands.png')
# Cover the support mesh with overlapping curved microfibres in gaps between projected 3-D guides.
im=np.array(Image.open(O/'scalp_albedo.jpg'));orig=im.copy();sz=im.shape[0]
for j in range(5800):
 x0,y0=rng.uniform(0,sz,2);r=rng.uniform(4,16);angle=rng.uniform(-np.pi,np.pi);am=rng.uniform(2.4,5.7);ex=rng.uniform(.45,.79);sg=rng.choice([-1,1])
 theta=np.linspace(0,am,15)*sg;ph=rng.uniform(0,6.28)
 for jj in range(5):
  rad=r+jj*.75
  vx=rad*np.cos(theta+ph);vy=ex*rad*np.sin(theta+ph)+theta*r*.14
  xy=np.c_[x0+vx*np.cos(angle)-vy*np.sin(angle),y0+vx*np.sin(angle)+vy*np.cos(angle)]
  c=np.array([43,31,23])*rng.uniform(.64,1.29)
  cv2.polylines(im,[np.int32(xy*16)],False,tuple(map(int,c)),1,cv2.LINE_AA,4)
# Keep the shaved temple fade where skin pigment is present.
mask=np.clip((100-orig[:,:,0].astype('f'))/42,0,1)[:,:,None]*.88
result=orig*(1-mask)+im*mask
Image.fromarray(np.uint8(result)).save(O/'scalp_albedo.jpg',quality=94)
