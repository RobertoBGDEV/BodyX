import numpy as np
def sm(x):
 t=np.clip(x,0,1);return t*t*(3-2*t)
def handpose(p):
 x,y,z=p.T;ax=np.abs(x);side=np.sign(x)
 weight=sm((ax-.181)/.032)*sm((y-.643)/.045)*(1-sm((y-.815)/.153))
 phi=-side*.268*weight
 c=np.cos(phi);ss=np.sin(phi);cx=side*(.263+.043*(.85-y));cz=.042+.13*(.85-y)
 dx=x-cx;dz=z-cz
 finger=(1-sm((y-.713)/.052))*weight
 return np.c_[cx+c*dx+ss*dz-.035*dx*finger,y+.0014*finger,cz-ss*dx+c*dz+.0045*finger]
