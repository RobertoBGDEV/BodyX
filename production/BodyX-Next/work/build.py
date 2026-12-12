from data import *
from scipy.ndimage import gaussian_filter,gaussian_filter1d
from scipy.sparse import coo_matrix
from scipy.interpolate import RegularGridInterpolator
scanNormals=n.copy()
rng=np.random.default_rng(435)
def sm(x):
 t=np.clip(x,0,1);return t*t*(3-2*t)
def G(x,w):return np.exp(-(x/w)**2)
def item(P,N,U,I):return (P,N,U,I)
def compact(m):
 P,N,U,I=m
 ids,iv=np.unique(I,return_inverse=True)
 return P[ids],N[ids],U[ids],iv.reshape(-1,3)
def join(parts):
 P=[];N=[];U=[];I=[];off=0
 for a,bn,c,d in parts:
  P.append(a);N.append(bn);U.append(c);I.append(d+off);off+=len(a)
 return np.vstack(P),np.vstack(N),np.vstack(U),np.vstack(I)
def subdiv(m):
 P,N,U,I=m
 E=np.concatenate([I[:,[0,1]],I[:,[1,2]],I[:,[2,0]]])
 pairs,inv=np.unique(np.sort(E,axis=1),axis=0,return_inverse=True)
 ab,bc,ca=(inv+len(P)).reshape(3,-1);a,b0,c=I.T
 def mid(arr):return np.vstack([arr,arr[pairs].mean(1)])
 return mid(P),b._unit(mid(N)),mid(U),np.vstack([np.c_[a,ab,ca],np.c_[ab,b0,bc],np.c_[ca,bc,c],np.c_[ab,bc,ca]])
def clip(m,dist):
 P,N,U,I=m;mask=dist>=0;counts=mask[I].sum(1);verts=np.c_[P,N,U].tolist();tris=I[counts==3].tolist();memo={}
 for face in I[(counts==1)|(counts==2)]:
  poly=[]
  for a,b0 in zip(face,np.roll(face,-1)):
   if mask[a]:poly.append(a)
   if mask[a]!=mask[b0]:
    key=tuple(sorted((a,b0)))
    if key not in memo:
     t=dist[a]/(dist[a]-dist[b0]);va=np.array(verts[a]);vb=np.array(verts[b0]);memo[key]=len(verts);verts.append(va+t*(vb-va))
    poly.append(memo[key])
  for k in range(1,len(poly)-1):tris.append([poly[0],poly[k],poly[k+1]])
 v=np.array(verts)
 return compact((v[:,:3],b._unit(v[:,3:6]),v[:,6:8],np.array(tris)))
# Anatomical surface guiding the new muscle volume: proximity to each atlas region determines its footprint.
muscle_regions={'chest':(.027,.045),'shoulders':(.018,.038),'biceps':(.012,.031),'triceps':(.011,.032),'lats':(.011,.044),'quads':(.007,.047),'abs':(.009,.025),'forearms':(.005,.023)}
C=json.loads((A/'catalog_athlete.json').read_text());byid={k['id']:k for k in C['structures']}
skin=[];F=[];qoff=0
for k,m in M.items():
 if not k.startswith('skin_'):continue
 ids=m['indices'][:m['submeshes'][0]['count']//3];skin.extend(m['positions']);F.extend(ids+qoff);qoff+=len(m['positions'])
Q,inv=np.unique(np.array(skin),axis=0,return_inverse=True);F=inv[np.array(F)]
tree=cKDTree(Q);normal=b.vertex_normals(Q,F)
sculpt=np.zeros(len(Q))
for group,(amp,width) in muscle_regions.items():
 pts=[M[k]['positions'][::3] for k,s in byid.items() if s.get('group')==group and s['tissue']=='muscle']
 if pts:
  dd=cKDTree(np.concatenate(pts)).query(Q)[0];sculpt+=amp*np.exp(-(dd/width)**2)
x,y,z=Q.T;ax=abs(x);sculpt*=1-sm((y-1.404)/.05)
# Keep flesh inside the tailored shorts and soften fascia transitions between muscle bellies.
sculpt*=np.maximum(sm((y-.989)/.066),1-sm((y-.715)/.085))
sculpt=.031*np.tanh(sculpt/.031)
# Relax narrow wrist and ankle pinches using welded neighbours across cutaway boundaries.
edges=np.vstack([F[:,[0,1]],F[:,[1,2]],F[:,[2,0]]]);ee=np.vstack([edges,edges[:,::-1]]);adj=coo_matrix((np.ones(len(ee)),ee.T),shape=(len(Q),len(Q))).tocsr();degree=np.maximum(1,np.asarray(adj.sum(1)))
weight=(.70*G(y-.066,.049)+.58*G(y-.868,.055)*sm((ax-.175)/.05))[:,None]
weight*=np.asarray(adj.sum(1)>0)
for _ in range(3):sculpt=.56*sculpt+.44*(adj@sculpt)/degree[:,0]
B=Q.copy()
for rep in range(10):B+=weight*(adj@B/degree-B)
B+=normal*sculpt[:,None]
# Preserve the supported foot sole; give the lateral hand and thigh a less rigid silhouette.
B[:,1]-=.0024*G(y-.805,.055)*sm((ax-.25)/.04)
B[:,2]+=.0038*G(y-.812,.047)*G(ax-.282,.033)
B[:,2]+=.007*G(y-1.315,.068)*G(ax-.085,.073)*sm((z-.035)/.06)
# Shape the inferior pec edge, oblique insertion, and staggered tendinous intersections in metres.
ant=sm((z-.040)/.065)
asym=np.tanh(x/.035)
pect=1.246+.045*(ax/.15)**1.7+.002*asym
belly=G(ax-.089,.067)
B[:,2]+=ant*belly*(.010*G(y-pect-.030,.039)-.0050*G(y-pect+.009,.022))
rect=G(ax-.044,.039);d=np.zeros(len(Q))
for level,amp in [(1.192,.0070),(1.133,.0082),(1.079,.0060),(1.023,.0036)]:
 yc=level+.0037*asym+.010*ax/.1
 d+=amp*G(y-yc,.024)-amp*.28*G(y-yc+.022,.013)
B[:,2]+=ant*rect*d*sm((y-.992)/.027)
# Broad medial plane over the sternum. Retain the depth of the skin patch walls for cutaways.
section=np.linspace(1.008,1.422,100);envelope=[]
for yc in section:
 band=(ax>.020)&(ax<.043)&(np.abs(y-yc)<.010)&(z>.084)
 envelope.append(np.percentile(B[band,2],62) if band.any() else np.nan)
envelope=np.array(envelope);good=np.isfinite(envelope);envelope=gaussian_filter1d(np.interp(section,section[good],envelope[good]),2.3)
level=np.interp(y,section,envelope);joinW=G(x,.021)*sm((y-1.010)/.065)*(1-sm((y-1.393)/.025))*sm((z-level+.052)/.032)
gap=.007+.003*G(y-1.31,.094)
B[:,2]+=joinW*np.maximum(0,level-gap-B[:,2])
# Gentle deltoid-to-brachialis transition below the shoulder insertion, plus the forearm extensor mass.
B+=normal*(.0065*G(ax-.214,.031)*G(y-1.307,.058)+.0043*G(ax-.245,.025)*G(y-1.166,.056)+.0027*G(ax-.272,.024)*G(y-1.005,.049))[:,None]
# Keep bilateral cutaway seam normals continuous. Transfer the change to the original smooth normals.
for k in (0,2):
 low=np.array(h['bounds']['min'])[k];high=np.array(h['bounds']['max'])[k];delta=B[:,k]-Q[:,k]
 B[:,k]=Q[:,k]+delta*np.where(delta<0,sm((Q[:,k]-low)/.022),sm((high-Q[:,k])/.022))
baseN=b.vertex_normals(Q,F);newN=b.vertex_normals(B,F)
CAP=1.465
Pout={}; patchSkin=[];patchLabels=[]
for k,m in M.items():
 if not k.startswith('skin_'):continue
 groups=[]
 for s in m['submeshes']:
  mi=m['indices'].ravel()[s['start']:s['start']+s['count']].reshape(-1,3);v,n,uv,ii=compact((m['positions'],m['normals'],m['uvs'],mi));ids=tree.query(v)[1];v=B[ids];n=b._unit(n+newN[ids]-baseN[ids])
  if s['material']=='skin':
   # Give coincident left and right midline vertices a common exterior normal.
   j=joinW[ids]*.93
   nx=.28*np.tanh(-v[:,0]/.017)
   ny=-np.interp(v[:,1],section,np.gradient(envelope,section))
   shared=b._unit(np.c_[nx,ny,np.ones(len(v))])
   n=b._unit(n*(1-j[:,None])+shared*j[:,None])
  if s['material']=='skin':
   sel=v[:,1]>CAP-.02;patchSkin.extend(v[sel]);patchLabels.extend([k]*sel.sum())
   if v[:,1].max()>CAP:v,n,uv,ii=clip((v,n,uv,ii),CAP-v[:,1])
  groups.append((s['material'],(v,n,uv,ii)))
 Pout[k]=groups
def image_samples(im,uv):
 return im[np.clip(((1-uv[:,1])*im.shape[0]).astype(int),0,im.shape[0]-1),np.clip((uv[:,0]*im.shape[1]).astype(int),0,im.shape[1]-1)]
from PIL import Image
bodytex=np.array(Image.open(A/'skin_albedo.jpg'))
ring_p=[];ring_color=[]
for gr in Pout.values():
 for kind,(v,n0,uv,ii) in gr:
  if kind=='skin':
   sel=abs(v[:,1]-CAP)<.006;ring_p.extend(v[sel]);ring_color.extend(image_samples(bodytex,uv[sel]))
np.savez(D/'work/ring.npz',p=ring_p,color=ring_color)
ring=np.unique(np.concatenate([v[np.abs(v[:,1]-CAP)<1e-7] for gr in Pout.values() for _,(v,n,uv,ii) in gr]),axis=0)
Cz=-.015
angle=lambda pp:np.arctan2(pp[:,0],pp[:,2]-Cz)
radius=lambda pp:np.hypot(pp[:,0],pp[:,2]-Cz)
def radiusAt(a,ring):return np.interp(a,angle(ring),radius(ring),period=2*np.pi)
# Original head scan transformed from its native coordinate system to anatomical metres.
# Its photographic texture is vertically aligned with the original OBJ UVs supplied in the .glb.
p0=p.copy();p0[:,0]=(.0472*(p[:,0]+.105));p0[:,1]=1.631+.052*(p[:,1]-1.67);p0[:,2]=.0488*p[:,2]+.011
# Relax the oral commissures while retaining the asymmetry of the original subject.
mf=np.exp(-((p[:,1]-.40)/.17)**2-((np.abs(p[:,0]+.105)-.46)/.25)**2)*sm((p[:,2]-.78)/.42)
p0[:,1]+=.0012*mf
scan=subdiv((p0,scanNormals,u,i))
scan=clip(scan,scan[0][:,1]-(CAP-.0004));sp,sn,su,si=scan
# Give the new palpebral openings enough perimeter vertices to carry the lid curvature.
q=sp[si].mean(1)
local=(q[:,1]>1.620)&(q[:,1]<1.645)&(abs(q[:,0])<.057)&(abs(q[:,0])>.010)&(q[:,2]>.065)
sp,sn,su,si=join([compact((sp,sn,su,si[~local])),subdiv(compact((sp,sn,su,si[local])))])
# Fit the inferior neck to the exact body section, fading into the untouched scan under the jaw.
sr=sp[np.abs(sp[:,1]-CAP+.0004)<1e-6];a=angle(sp);r=radius(sp)
# Match both the radius and the inclination of the original throat at the stitch.
original=clip((sp,sn,su,si),sp[:,1]-(CAP+.007))[0]
sr2=original[np.abs(original[:,1]-CAP-.007)<1e-6]
refs=np.concatenate([np.column_stack([v,n]) for gr in Pout.values() for kind,(v,n,uv,ii) in gr if kind=='skin'])
refs=refs[np.abs(refs[:,1]-CAP)<.001]
nearidx=cKDTree(np.c_[np.sin(angle(refs)),np.cos(angle(refs))]).query(np.c_[np.sin(a),np.cos(a)],k=3)[1]
seamnorm=b._unit(refs[nearidx,3:6].mean(1))
slope=np.clip(-seamnorm[:,1]/np.maximum(.18,seamnorm[:,0]*np.sin(a)+seamnorm[:,2]*np.cos(a)),-2.8,.7)
scanslope=np.clip((radiusAt(a,sr2)-radiusAt(a,sr))/.0074,-2.8,1.)
height=sp[:,1]-CAP
adjust=(slope-scanslope)*height*G(height,.023)
amount=adjust+(radiusAt(a,ring)-radiusAt(a,sr))*(1-sm((sp[:,1]-CAP)/.065))
sp[:,0]+=amount*np.sin(a);sp[:,2]+=amount*np.cos(a)
# The eyelid aperture follows the photographed canthi, whose heights differ across the scan.
def eyelid(X,side):
 # Signed lateral parameter, inner (-1) to outer (+1) on both sides.
 inner,outer=(-.448,-1.071) if side<0 else (.202,.829)
 s=((X-inner)/(outer-inner))*2-1
 arch=np.maximum(0,1-s*s)**.64
 line=(1.677 if side<0 else 1.665)-.010*s-.054*arch
 lower=line-.011*arch;upper=line+(.142 if side<0 else .151)*arch
 return s,lower,upper
def rawxy(pp): return pp[:,0]/.0472-.105,(pp[:,1]-1.631)/.052+1.67
for sign in [-1,1]:
 X,Y=rawxy(sp);s,lid,top=eyelid(X,sign)
 dist=np.maximum.reduce([lid-Y,Y-top,(np.abs(s)-1)*.39,(.066-sp[:,2])/.052])
 sp,sn,su,si=clip((sp,sn,su,si),dist)
 X,Y=rawxy(sp);par,lo,up=eyelid(X,sign);fall=np.maximum(0,1-par**2)**.72*sm((sp[:,2]-.069)/.014)
 # Tarsal roll over the globe and the crease above it; thin lower lid turning outward.
 sp[:,2]+=fall*(.0019*G(Y-up,.057)-.0015*G(Y-up-.104,.035)+.0011*G(Y-lo,.039))
 sn=b._unit(sn+fall[:,None]*(b.vertex_normals(sp,si)-sn)*.82)
# Preserve natural underlying scan normals except at neck fit; avoid recomputing UV-boundary shading.
nn=b.vertex_normals(sp,si);blend=(1-sm((sp[:,1]-CAP)/.061))[:,None];sn=b._unit(sn*(1-blend)+nn*blend)
import bpy
idxn=cKDTree(np.c_[np.sin(angle(refs)),np.cos(angle(refs))]).query(np.c_[np.sin(angle(sp)),np.cos(angle(sp))],k=3)[1]
w=(1-sm((sp[:,1]-CAP)/.025))[:,None]
sn=b._unit(sn*(1-w)+b._unit(refs[idxn,3:6].mean(1))*w)
from mathutils.bvhtree import BVHTree
def BV(pp,ii):return BVHTree.FromPolygons(pp.tolist(),ii.tolist(),all_triangles=True)
import bpy
orig=BV(p0,i)
def depth(x,y):
 h=orig.ray_cast((x,y,.35),(0,0,-1))[0];return h.z if h is not None else .07
def worldxy(X,Y):return (X+.105)*.0472,1.631+(Y-1.67)*.052
# The glossy anterior ocular surface fits the photographed rim at every sample.
eyes=[];lashes=[];margins=[]
for sign in [-1,1]:
 inner,outer=(-.448,-1.071) if sign<0 else (.202,.829);P=[];UV=[];I=[];rows=18;cols=52
 for row in range(rows+1):
  v=row/rows
  for col in range(cols+1):
   t=col/cols;X=inner+(outer-inner)*(t*1.05-.025);s,lo,up=eyelid(X,sign);Y=lo+(up-lo)*(v*1.09-.045)
   wx,wy=worldxy(X,Y);env=max(0,1-s*s)*max(0,1-(2*v-1)**2);yl=worldxy(X,lo)[1];yu=worldxy(X,up)[1]
   # Interpolate the orbital margins, leaving the old closed-eye crease out of the cornea.
   wz=(1-v)*depth(wx,yl)+v*depth(wx,yu)-.00072+.00120*env
   P.append([wx,wy,wz]);cx,cy=worldxy((inner+outer)/2,1.683 if sign<0 else 1.671)
   UV.append([.5+(wx-cx)/.037,.5+(wy-cy)/.037])
 for a0 in range(rows):
  for c in range(cols):
   k=a0*(cols+1)+c;I.extend([[k,k+1,k+cols+2],[k,k+cols+2,k+cols+1]])
 P=np.array(P);I=np.array(I);I=I[:,::-1] if sign<0 else I
 # Curvature of the clear corneal dome drives a moving catchlight on a separate iris image.
  # The flatter peripheral sclera turns into the two canthi.
 uv=np.array(UV);dx=(uv[:,0]-.5)*.037;dy=(uv[:,1]-.5)*.037
 nx=dx/.015;ny=dy/.0135;nz=np.sqrt(np.maximum(.095,1-nx**2-ny**2))
 globe=b._unit(np.c_[nx,ny,nz]);eyes.append((P,globe,uv,I))
 # Fleshy, rolled eyelid margins transition from the wet surface to the skin.
 for isupper in (False,True):
  pos=[];uvs=[];tri=[]
  for jj in range(5):
   v=jj/4
   for qq in range(65):
    t=qq/64;X=inner+(outer-inner)*t;s,lo,up=eyelid(X,sign);arc=max(0,1-s*s)**.65
    Y=(up if isupper else lo)+(1 if isupper else -1)*(-.012+v*.036)*arc
    wx,wy=worldxy(X,Y);z0=depth(wx,wy)
    lift=(.0019 if isupper else .0011)*arc
    wz=z0-.0011+(lift+.0011)*np.sin(v*np.pi*.52)*arc
    pos.append([wx,wy,wz]);uvs.append([(.13 if isupper else .72)+.12*t,v])
  for j0 in range(4):
   for qq in range(64):
    v=j0*65+qq;tri.extend([[v,v+1,v+66],[v,v+66,v+65]])
  pos=np.array(pos);tri=np.array(tri)
  if (sign<0)==isupper:tri=tri[:,::-1]
  margins.append((pos,b.vertex_normals(pos,tri),np.array(uvs),tri))
# Split the scanned neck over existing cutaway labels so opening the trapezius still reveals muscle.
near=np.array(patchSkin);lab=np.array(patchLabels);ct=sp[si].mean(1);theta=angle(ct)
oldrim=1.506-.031*np.cos(theta)
low=ct[:,1]<oldrim
labels=lab[cKDTree(near).query(ct[low])[1]]
for k in np.unique(labels):
 ids=np.flatnonzero(low)[labels==k];Pout[k].append(('face',compact((sp,sn,su,si[ids]))))
head=compact((sp,sn,su,si[~low]))
Pout['head']=[('face',head),('lidmargin',join(margins))];Pout['eyes']=[('eyeball',join(eyes))]
# A scalp-fitted swept curly crop. The fine geometry grows from the scan, including a tapered nape.
def scalp(P):
 x,y,z=P.T;az=np.arctan2(x,z-.008);f=(1+np.cos(az))/2
 line=1.573+.031*np.exp(-((np.abs(az)-1.60)/.49)**2)+.114*f**1.5+.013*np.exp(-((np.abs(az)-.78)/.31)**2)+.0028*np.sin(az*6+.3)+.0014*np.sin(az*13)
 return y-line,sm((y-1.627)/.097)
dist,top=scalp(sp);cap=clip((sp,sn,su,si),dist-.0007);cp,cn,cu,ci=cap
dist,top=scalp(cp);edge=sm(dist/.018)
# Rendered fibres cover three-dimensional clumps. The undercoat fills optical gaps between roots.
rootnorm=b._unit((cn+ b._unit(cp-np.array([0,1.658,.008])))*.5)
phase=cp[:,0]*238+17*np.sin(cp[:,2]*12)+cp[:,1]*64
lift=edge*(.0007+.0090*top)*(.82+.14*np.sin(phase)+.05*np.cos(cp[:,2]*350))
underP=cp+rootnorm*lift[:,None];underN=b.vertex_normals(underP,ci)
underUV=cu
Pout['head'].append(('undercoat',(underP,underN,underUV,ci)))
area=np.linalg.norm(np.cross(cp[ci[:,1]]-cp[ci[:,0]],cp[ci[:,2]]-cp[ci[:,0]]),axis=1);area/=area.sum()
# Uniform density by triangle area, then distribute independent fibres about a shared growth guide.
ng=1070;tri=ci[rng.choice(len(ci),ng,p=area)]
bary=rng.random((ng,2));bary[bary.sum(1)>1]=1-bary[bary.sum(1)>1];bary=np.c_[bary,1-bary.sum(1)]
roots=(cp[tri]*bary[:,:,None]).sum(1);norm=b._unit((rootnorm[tri]*bary[:,:,None]).sum(1))
border,top=scalp(roots);fade=sm(border/.018)
front=sm((roots[:,2]-.040)/.07)*top
flow=np.c_[.85*top-.16*(1-top),-.94*(1-top)-.31*front,.63*top-.82*(1-top)+.42*front]
flow=b._unit(flow-(flow*norm).sum(1)[:,None]*norm)
cross=b._unit(np.cross(flow,norm))
length=(.012+.030*top)*(.72+.28*fade)*rng.uniform(.68,1.25,ng)
r=(.0015+.0035*top)*(.29+.71*fade)*rng.uniform(.64,1.19,ng)
ts=np.linspace(0,1,16);t=ts[None,:,None];start=rng.uniform(0,6.28,ng);turns=rng.uniform(1.,2.25,ng)
w=start[:,None]+ts[None,:]*turns[:,None]*2*np.pi; sin=np.sin(w);cos=np.cos(w)
envelope=np.sin(ts*np.pi*.86)**.65
trajectory=roots[:,None,:]+flow[:,None,:]*(length[:,None,None]*t)+norm[:,None,:]*((.003+top*.018)[:,None,None]*np.sin(t*np.pi*.82)*(.32+.68*fade[:,None,None]))
# Follow scalp curvature across the top and temples instead of projecting a tangent into air.
trajectory-=norm[:,None,:]*(length[:,None,None]**2*t*t/(2*.085))
trajectory[:,:,1]-=.011*front[:,None]*ts[None,:]**1.7
trajectory+=r[:,None,None]*envelope[None,:,None]*(cross[:,None,:]*sin[:,:,None]+norm[:,None,:]*cos[:,:,None])
def make_fibre(lines,widths,shade,strip=False):
 count,steps,_=lines.shape;tan=np.gradient(lines,axis=1);tan/=np.maximum(1e-10,np.linalg.norm(tan,axis=2,keepdims=True))
 # Cylindrical optical normals and a three-sided section retain curved highlights edge-on.
 ref=np.repeat(np.array([[[.31,.93,.16]]]),count,axis=0)
 side=np.cross(tan,ref);side/=np.maximum(1e-10,np.linalg.norm(side,axis=2,keepdims=True));orth=np.cross(tan,side)
 ns=np.stack([side,-.5*side+.866*orth,-.5*side-.866*orth],2)
 T=np.linspace(0,1,steps);width=widths[:,None]*(.96-.90*T[None,:]**1.7)
 points=lines[:,:,None,:]+ns*width[:,:,None,None];uv=np.zeros((count,steps,3,2));uv[:,:,:,0]=shade[:,None,None];uv[:,:,:,1]=T[None,:,None]
 a=np.arange(count*steps*3).reshape(count,steps,3)[:,:-1,:];bb=np.roll(a,-1,axis=2)
 inds=np.stack([a,bb,a+3,bb,bb+3,a+3],axis=-1).reshape(-1,3)
 if strip:
  bitan=np.cross(tan,side)
  surf=np.stack([lines-side*width[:,:,None],lines+side*width[:,:,None]],2)
  norm2=np.stack([.75*bitan-.66*side,.75*bitan+.66*side],2)
  a0=np.arange(count*steps*2).reshape(count,steps,2)[:,:-1,0]
  inds=np.stack([a0,a0+1,a0+2,a0+1,a0+3,a0+2],axis=-1).reshape(-1,3)
  return surf.reshape(-1,3),norm2.reshape(-1,3),uv[:,:,:2,:].reshape(-1,2),inds
 return points.reshape(-1,3),ns.reshape(-1,3),uv.reshape(-1,2),inds
fibres=[]
for j in range(3):
 offset=(.0008+.0020*top)*rng.uniform(.6,1.4,ng)
 ph=rng.uniform(0,6.28,ng)[:,None]+ts[None,:]*rng.uniform(1.7,4.2,ng)[:,None]
 lines=trajectory+offset[:,None,None]*(cross[:,None,:]*np.sin(ph)[:,:,None]+norm[:,None,:]*np.cos(ph)[:,:,None])*(.30+.70*t)
 # One guide represents a fine bundle at game distance; tips taper to individual fibres.
 fibres.append(make_fibre(lines,(.00023+.00024*top)*rng.uniform(.65,1.30,ng)*[1,.68,.46][j],rng.uniform(.08,.98,ng),strip=True))
# Shorter overlapping fibres fill the curl interiors and break up the crown part.
for j2 in range(1):
 t2=np.linspace(0,1,9);ind=np.rint(t2*(len(ts)-1)).astype(int)
 inner=roots[:,None,:]+(trajectory[:,ind,:]-roots[:,None,:])*.78
 inner+=cross[:,None,:]*(rng.uniform(-.003,.003,ng)[:,None,None]+.0015*np.sin(6*t2[None,:,None]+start[:,None,None]))
 inner-=norm[:,None,:]*.0016*np.sin(t2[None,:,None]*2.84)
 fibres.append(make_fibre(inner,(.00027+.00022*top)*rng.uniform(.65,1.14,ng),rng.uniform(.14,.90,ng),strip=True))
# Continuous low layer follows the undercoat topology. The outer locks remain free to silhouette.
hcount=2500;steps=7;tt=np.linspace(0,1,steps)
tris=ci[rng.choice(len(ci),hcount,p=area)]
bb=rng.random((hcount,2));bb[bb.sum(1)>1]=1-bb[bb.sum(1)>1];bb=np.c_[bb,1-bb.sum(1)]
pt=(underP[tris]*bb[:,:,None]).sum(1);hn=b._unit((underN[tris]*bb[:,:,None]).sum(1));bd,ht=scalp(pt)
hfront=sm((pt[:,2]-.040)/.07)*ht
direction=np.c_[.85*ht-.16*(1-ht),-.94*(1-ht)-.31*hfront,.63*ht-.82*(1-ht)+.42*hfront]
bt=BV(underP,ci);seq=[];ph=rng.uniform(0,6.28,hcount);span=rng.uniform(.010,.023,hcount)*(1+.33*ht)
for j,t0 in enumerate(tt):
 seq.append(pt+hn*(.00028+.0012*np.sin(t0*np.pi))+(hn*.00014*np.sin(t0*5+ph)[:,None]))
 if j==len(tt)-1:break
 fwd=b._unit(direction-(direction*hn).sum(1)[:,None]*hn)
 step=b._unit(fwd+np.cross(hn,fwd)*(.44*np.sin(t0*8+ph))[:,None])
 closest=[bt.find_nearest(q) for q in pt+step*span[:,None]/(steps-1)]
 pt=np.array([v[0] for v in closest]);hn=b._unit(np.array([v[1] for v in closest]))
fibres.append(make_fibre(np.stack(seq,axis=1),rng.uniform(.00017,.00036,hcount),rng.uniform(.14,.86,hcount),strip=True))
# Sparse flyaways and lash/brow filaments get actual silhouettes.
# Bake the dense layer of microfibres onto the curved undercoat in its own UV layout.
np.savez(D/'work/growth.npz',roots=roots,trajectory=trajectory,cp=cp,cu=cu,ci=ci)
sel=rng.choice(ng,160,replace=False);lines=trajectory[sel]+norm[sel,None,:]*.003*np.sin(t*3.3);fibres.append(make_fibre(lines,np.full(len(sel),.000095),rng.uniform(.35,.85,len(sel))))
for sign in [-1,1]:
 lines=[]
 for j0 in range(320):
  t0=rng.uniform(0,1);inner,outer=(-.30,-1.25) if sign<0 else (.07,1.00)
  X=inner+(outer-inner)*t0;Y=1.945+.090*np.sin(t0*3.1)-.033*t0+rng.normal(0,.029)*(1-.4*t0)
  tt=np.linspace(0,1,5);xx,yy=worldxy(X+sign*(.023+.055*t0)*tt,Y+(.068*(1-t0)-.02*t0)*tt+.01*np.sin(tt*3))
  lines.append(np.c_[xx,yy,[depth(x,y)+.00022+.00025*np.sin(3*t1) for x,y,t1 in zip(xx,yy,tt)]])
 fibres.append(make_fibre(np.array(lines),rng.uniform(.00006,.000115,len(lines)),rng.uniform(.02,.43,len(lines))))
 lines=[]
 for j0 in range(88):
  t0=rng.uniform(.035,.965);inner,outer=(-.448,-1.071) if sign<0 else (.202,.829);X=inner+(outer-inner)*t0;_,low,upper=eyelid(X,sign);wx,wy=worldxy(X,upper);tt=np.linspace(0,1,6);wz=depth(wx,wy)+.00145*max(0,1-(2*t0-1)**2)
  lines.append(np.c_[wx+sign*(.0003+.0018*t0)*tt,wy+.0025*tt**2-.00050*tt,wz+.0032*tt])
 fibres.append(make_fibre(np.array(lines),rng.uniform(.000055,.00010,len(lines)),rng.uniform(.01,.24,len(lines))))
Pout['head'].append(('groom',join(fibres)))
# Store unchanged interior buffers verbatim, preserving the existing selection lattice.
raw=(A/'body_athlete.bxm').read_bytes();oldbase=8+struct.unpack_from('<I',raw,4)[0];blob=bytearray();lo=np.array(h['bounds']['min']);hi=np.array(h['bounds']['max'])
for rec in h['meshes']:
 k=rec['id'];names=['positions','normals','uvs','tangents','indices']
 if k in Pout:
  gr=Pout[k];P,N,U,I=join([m for _,m in gr]);T,sg=b.tangents(P,N,U,I)
  pos=(P-lo)/(hi-lo);q=np.clip(np.round(pos*65535),0,65535).astype('<u2')
  # Back muscles can push past the old box. Ease their displacement into its boundary.
  if np.max(np.maximum(lo-P,P-hi))>.0002:print(k,'bounds',P.min(0),P.max(0))
  data=[q.tobytes(),b.oct_encode(N).astype('<i2').tobytes(),U.astype('<f2').tobytes(),np.c_[b.oct_encode(T),sg].astype('<i2').tobytes(),I.astype('<u4' if len(P)>65535 else '<u2').tobytes()]
  start=0;sub=[]
  for kind,m in gr:
   sub.append(dict(material=kind,start=start,count=m[3].size));start+=m[3].size
  rec.update(vertexCount=len(P),indexCount=I.size,index32=len(P)>65535,submeshes=sub)
  mn=q.min(0)/65535*(hi-lo)+lo;mx=q.max(0)/65535*(hi-lo)+lo
  byid[k].update(min=mn.round(5).tolist(),max=mx.round(5).tolist(),triangles=len(I),radius=round(np.linalg.norm(mx-mn)/2,5))
  if k in ('head','eyes'):byid[k]['center']=((mn+mx)/2).round(5).tolist()
 else:
  nv=rec['vertexCount'];data=[raw[oldbase+rec[name]:oldbase+rec[name]+size] for name,size in zip(names,[nv*6,nv*4,nv*4,nv*6,rec['indexCount']*(4 if rec['index32'] else 2)])]
 for name,subdata in zip(names,data):
  blob.extend(b'\0'*((-len(blob))%4));rec[name]=len(blob);blob.extend(subdata)
hd=json.dumps(h,separators=(',',':')).encode();hd+=b' '*((-len(hd))%4);(O/'body_athlete.bxm').write_bytes(b'BXM1'+struct.pack('<I',len(hd))+hd+blob);(O/'catalog_athlete.json').write_text(json.dumps(C,separators=(',',':')))
print('head vertices',next(r['vertexCount'] for r in h['meshes'] if r['id']=='head'),'neck junction vertices',len(ring))
