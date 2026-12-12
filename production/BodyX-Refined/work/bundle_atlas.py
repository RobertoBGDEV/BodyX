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
