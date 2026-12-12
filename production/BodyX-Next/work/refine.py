from pathlib import Path
p=Path('build.py');s=p.read_text()
s=s.replace('sculpt*=1-sm((y-1.404)/.05)','''sculpt*=1-sm((y-1.404)/.05)
# Keep flesh inside the tailored shorts and soften fascia transitions between muscle bellies.
sculpt*=np.maximum(sm((y-.989)/.066),1-sm((y-.715)/.085))
sculpt=.031*np.tanh(sculpt/.031)''')
s=s.replace('B=Q.copy()',"""weight*=np.asarray(adj.sum(1)>0)
for _ in range(3):sculpt=.56*sculpt+.44*(adj@sculpt)/degree[:,0]
B=Q.copy()""")
s=s.replace('baseN=b.vertex_normals',"""for k in (0,2):
 low=np.array(h['bounds']['min'])[k];high=np.array(h['bounds']['max'])[k];delta=B[:,k]-Q[:,k]
 B[:,k]=Q[:,k]+delta*np.where(delta<0,sm((Q[:,k]-low)/.022),sm((high-Q[:,k])/.022))
baseN=b.vertex_normals""")
# Radially conform photometric field at junction from measured body/scan UVs.
s=s.replace('ring=np.unique', '''def image_samples(im,uv):
 return im[np.clip(((1-uv[:,1])*im.shape[0]).astype(int),0,im.shape[0]-1),np.clip((uv[:,0]*im.shape[1]).astype(int),0,im.shape[1]-1)]
from PIL import Image
bodytex=np.array(Image.open(A/'skin_albedo.jpg'))
ring_p=[];ring_color=[]
for gr in Pout.values():
 for kind,(v,n0,uv,ii) in gr:
  if kind=='skin':
   sel=abs(v[:,1]-CAP)<.006;ring_p.extend(v[sel]);ring_color.extend(image_samples(bodytex,uv[sel]))
np.savez(D/'work/ring.npz',p=ring_p,color=ring_color)
ring=np.unique''')
s=s.replace("(-.395,-1.16) if side<0 else (.156,.925)","(-.432,-1.101) if side<0 else (.185,.856)").replace("(-.395,-1.16) if sign<0 else (.156,.925)","(-.432,-1.101) if sign<0 else (.185,.856)")
s=s.replace("(.196 if side<0 else .204)","(.169 if side<0 else .18)").replace("Y=lo+(up-lo)*(v*1.16-.08)","Y=lo+(up-lo)*(v*1.09-.045)").replace("wz=depth(wx,wy)-.00047+.0019*env","wz=depth(wx,wy)-.00110+.00070*env").replace("1.723 if sign<0 else 1.713","1.697 if sign<0 else 1.688")
s=s.replace("sp,sn,su,si=clip((sp,sn,su,si),dist)","""sp,sn,su,si=clip((sp,sn,su,si),dist)
 X,Y=rawxy(sp);par,lo,up=eyelid(X,sign);fall=np.maximum(0,1-par**2)**.72*sm((sp[:,2]-.069)/.014)
 # Tarsal roll over the globe and the crease above it; thin lower lid turning outward.
 sp[:,2]+=fall*(.0019*G(Y-up,.057)-.0015*G(Y-up-.104,.035)+.0011*G(Y-lo,.039))
 sn=b._unit(sn+fall[:,None]*(b.vertex_normals(sp,si)-sn)*.82)""")
s=s.replace("line=1.57+.114*f**1.5", "line=1.573+.031*np.exp(-((np.abs(az)-1.60)/.49)**2)+.114*f**1.5")
s=s.replace("lift=edge*(.0013+.0060*top)","lift=edge*(.0007+.0090*top)").replace("ng=1320","ng=1580")
s=s.replace("trajectory+=r", """# Follow scalp curvature across the top and temples instead of projecting a tangent into air.
trajectory-=norm[:,None,:]*(length[:,None,None]**2*t*t/(2*.085))
trajectory+=r""")
s=s.replace("(.004+top*.020)","(.003+top*.018)").replace(".67+.33*fade",".72+.28*fade")
s=s.replace("sel=rng.choice(ng,270",'''# Bake the dense layer of microfibres onto the curved undercoat in its own UV layout.
np.savez(D/'work/growth.npz',roots=roots,trajectory=trajectory,cp=cp,cu=cu,ci=ci)
sel=rng.choice(ng,270''')
p.write_text(s)
