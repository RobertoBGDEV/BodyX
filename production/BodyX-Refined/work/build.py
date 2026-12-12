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
# Sculpt broad, overlapping bellies in the direction of their fibres.
front=sm((z-.014)/.079);back=sm((-z+.016)/.082)
dx=np.clip(ax/.19,0,1);long=1.259+.083*dx**1.65+.002*asym
pec=G(ax-.089,.073)*G(y-long,.054)
B[:,2]+=front*(.0175*pec+.006*G(ax-.078,.075)*G(y-1.355,.036)-.004*G(y-long+.050,.019)*G(ax-.090,.065))
B[:,1]-=.0034*front*pec
B+=normal*(.010*G(ax-.209,.040)*G(y-1.352,.066)+.007*G(ax-.237,.027)*G(y-1.232,.065)*sm((z+.025)/.065)+.007*G(ax-.232,.032)*G(y-1.234,.082)*sm((-z+.018)/.066))[:,None]
lat=G(ax-(.125+.08*(y-1.18)),.040)*G(y-1.235,.119)
B[:,0]+=np.sign(x)*(.009*lat*back+.0057*G(ax-.123,.030)*G(y-1.134,.071)*front)
B[:,2]-=.010*lat*back
for height,tilt in [(1.118,.32),(1.159,.38),(1.198,.46)]:
 B[:,2]+=front*.0048*G(ax-.101,.037)*G(y-height-tilt*(ax-.083),.016)
for height,amp in [(1.193,.0054),(1.135,.0060),(1.076,.0046)]:
 B[:,2]+=front*amp*G(ax-.047,.027)*G(y-height-asym*.004+.13*(ax-.046),.023)
thigh=G(ax-.116,.063)*sm((.802-y)/.082)
sweep=.093+.068*(y-.49)
B+=normal*(thigh*(.010*G(ax-sweep,.029)*G(y-.629,.10)+.0115*G(ax-.145,.036)*G(y-.626,.124)+.007*G(ax-.067,.027)*G(y-.491,.052)))[:,None]
# Geometric low-relief cephalic vein, branching across the forearm and tapering into the biceps.
vpath=.250+.054*(1.115-y)+.007*np.sin(18*y+asym*.38)
vein=.00155*G(ax-vpath,.007)*G(y-1.055,.122)*sm((z+.037)/.051)
tendon=.0016*G(ax-(.267+.024*(.94-y)),.0065)*G(y-.901,.057)*sm((z+.018)/.051)
B+=normal*(vein+tendon)[:,None]
# Reconstruct the anterior midline as a continuous surface between the two banks.
from scipy.interpolate import PchipInterpolator
section=np.linspace(.995,1.428,126)
def bank(x0):
 keep=(abs(x-x0)<.008)&(z>.064)
 pts=cKDTree(np.c_[x[keep],y[keep]])
 dist,ids=pts.query(np.c_[np.full(len(section),x0),section],k=12)
 vals=B[keep,2][ids];w=np.exp(-dist**2/.009**2)
 return gaussian_filter1d(np.sum(w*vals,1)/np.maximum(w.sum(1),1e-15),2.4)
banks=np.stack([bank(z0) for z0 in [-.045,-.028,.028,.045]])
def plane(xx,yy):
 ss=np.clip((xx+.028)/.056,0,1);z0,z1,z2,z3=[np.interp(yy,section,row) for row in banks]
 s2=ss*ss;s3=s2*ss
 ans=(2*s3-3*s2+1)*z1+(-2*s3+3*s2)*z2+(s3-2*s2+ss)*.056*np.clip((z1-z0)/.017,-.4,.1)+(s3-s2)*.056*np.clip((z3-z2)/.017,-.1,.4)
 ans-=.0020*G(xx-.0016*np.sin(yy*18),.019)*G(yy-1.20,.17)+.0030*G(xx+.002,.0065)*G(yy-1.039,.008)
 return ans
surf=plane(x,y);joinW=(1-sm((ax-.016)/.016))*sm((z-.061)/.023)*sm((y-1.000)/.020)*(1-sm((y-1.385)/.038))
B[:,2]+=joinW*(surf-B[:,2])
junction=G(ax-.178,.045)*G(y-1.331,.068)
di,ne=cKDTree(Q).query(Q,k=32);w=np.exp(-di**2/.017**2)
smoothDelta=((B-Q)[ne]*w[:,:,None]).sum(1)/w.sum(1)[:,None]
B+=junction[:,None]*(smoothDelta-(B-Q))
junction*=.5
for _ in range(5):
 B+=.42*junction[:,None]*(adj@B/degree-B)*(degree>1)
# Keep bilateral cutaway seam normals continuous. Transfer the change to the original smooth normals.
for k in (0,2):
 low=np.array(h['bounds']['min'])[k];high=np.array(h['bounds']['max'])[k];delta=B[:,k]-Q[:,k]
 room=np.maximum(.00002,np.where(delta<0,Q[:,k]-low,high-Q[:,k]))
 B[:,k]=Q[:,k]+delta/(1+(np.abs(delta)/room)**4)**.25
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
   j=joinW[ids]
   nx=-(plane(v[:,0]+.00025,v[:,1])-plane(v[:,0]-.00025,v[:,1]))/.0005
   ny=-(plane(v[:,0],v[:,1]+.00025)-plane(v[:,0],v[:,1]-.00025))/.0005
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
p0[:,1]+=.0022*mf
# Relax the raised inner brow over both orbits while preserving the scan's jaw and nasal planes.
brow=G(p[:,1]-2.03,.19)*G(np.abs(p[:,0]+.105)-.59,.52)*sm((p[:,2]-.75)/.48)
p0[:,1]-=.0017*brow;p0[:,2]+=.00065*brow
native=(p0,scanNormals,u,i);cen=p0[i].mean(1)
dense=(cen[:,1]<1.548)|((cen[:,2]>.058)&(cen[:,1]<1.678))
scan=join([subdiv(compact((*native[:3],i[dense]))),compact((*native[:3],i[~dense]))])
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
 line=(1.677 if side<0 else 1.665)+.027*s-.037*arch
 lower=line-.014*arch;upper=line+(.128 if side<0 else .132)*arch*(1-.09*s)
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
eyes=[];films=[];lashes=[];margins=[];fixation=np.array([.003,1.645,3.20])
for sign in [-1,1]:
 inner,outer=(-.448,-1.071) if sign<0 else (.202,.829);P=[];UV=[];I=[];rows=18;cols=52
 cx,cy=worldxy((inner+outer)/2,1.686 if sign<0 else 1.674)
 # Common fixation in anatomical metres; both visual axes start at their own globe centre.
 origin=np.array([cx,cy,depth(cx,cy)-.0121]);axis=(fixation-origin)/np.linalg.norm(fixation-origin)
 right=np.cross([0.,1.,0.],axis);right/=np.linalg.norm(right);upaxis=np.cross(axis,right)
 iriscenter=origin+axis*.0114
 for row in range(rows+1):
  v=row/rows
  for col in range(cols+1):
   t=col/cols;X=inner+(outer-inner)*(t*1.05-.025);s,lo,up=eyelid(X,sign);Y=lo+(up-lo)*(v*1.09-.045)
   wx,wy=worldxy(X,Y);env=max(0,1-s*s)*max(0,1-(2*v-1)**2);yl=worldxy(X,lo)[1];yu=worldxy(X,up)[1]
   # Interpolate the orbital margins, leaving the old closed-eye crease out of the cornea.
   wz=(1-v)*depth(wx,yl)+v*depth(wx,yu)-.00072+.00120*env
   rel=np.array([wx,wy,wz])-iriscenter
   px=rel@right;py=rel@upaxis;rr=np.hypot(px,py)/.006
   recess=.00090*max(0,1-rr*rr)**1.35
   P.append([wx,wy,wz-recess]);UV.append([.5+px/.037,.5+py/.037])
 for a0 in range(rows):
  for c in range(cols):
   k=a0*(cols+1)+c;I.extend([[k,k+1,k+cols+2],[k,k+cols+2,k+cols+1]])
 P=np.array(P);I=np.array(I);I=I[:,::-1] if sign<0 else I
 # Curvature of the clear corneal dome drives a moving catchlight on a separate iris image.
  # The flatter peripheral sclera turns into the two canthi.
 uv=np.array(UV);dx=(uv[:,0]-.5)*.037;dy=(uv[:,1]-.5)*.037
 nx=dx/.015;ny=dy/.0135;nz=np.sqrt(np.maximum(.095,1-nx**2-ny**2))
 globe=b._unit(nx[:,None]*right+ny[:,None]*upaxis+nz[:,None]*axis)
 rr=np.hypot(dx,dy)/.006
 irismask=(1-sm((rr-.91)/.12))[:,None]
 inner=b._unit(axis+np.c_[-.18*dx/.006,-.18*dy/.006,np.zeros(len(dx))])
 # Recessed iris vertices retain parallax; optical normals carry the overlying corneal reflection.
 eyes.append((P,b._unit(.89*globe+.11*inner*irismask),uv,I))
 # Clear corneal dome over a recessed pigment surface. The meniscus follows the lid.
 capP=P.copy();capP[:,2]+=.00012+.00155*np.maximum(0,1-rr**2)**1.35
 films.append((capP,globe,uv,I))
 # Medial caruncle, tapering into the nasal corner rather than exposing a white pointed slit.
 pp=[];uu=[];ff=[]
 for v0 in np.linspace(0,1,7):
  for t0 in np.linspace(.0001,.118,12):
   X=innerX=((-0.448 if sign<0 else .202)+((-1.071+.448) if sign<0 else (.829-.202))*t0)
   _,bot,top0=eyelid(X,sign);Y=bot+(top0-bot)*v0;wx,wy=worldxy(X,Y)
   e=np.sin(t0/.118*np.pi)*np.sin(v0*np.pi);pp.append([wx,wy,depth(wx,wy)-.00033+.00061*e])
   uu.append([.94,.1+.8*v0])
 for row0 in range(6):
  for col0 in range(11):
   aa=row0*12+col0;ff.extend([[aa,aa+1,aa+13],[aa,aa+13,aa+12]])
 pp=np.array(pp);ff=np.array(ff);ff=ff[:,::-1] if sign<0 else ff
 margins.append((pp,b.vertex_normals(pp,ff),np.array(uu),ff))
 inner=-.448 if sign<0 else .202
 # Fleshy, rolled eyelid margins transition from the wet surface to the skin.
 for isupper in (False,True):
  pos=[];uvs=[];tri=[]
  for jj in range(5):
   v=jj/4
   for qq in range(65):
    t=qq/64;X=inner+(outer-inner)*t;s,lo,up=eyelid(X,sign);arc=max(0,1-s*s)**.65
    Y=(up if isupper else lo)+(1 if isupper else -1)*(-.012+v*.026)*arc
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
near=np.array(patchSkin);lab=np.array(patchLabels)
rim=1.506-.031*np.cos(angle(sp));sd=sp[:,1]-rim
lower=clip((sp,sn,su,si),-sd);head=clip((sp,sn,su,si),sd)
lp,ln,lu,li=lower;labels=lab[cKDTree(near).query(lp[li].mean(1))[1]]
for k in np.unique(labels):
 Pout[k].append(('face',compact((lp,ln,lu,li[labels==k]))))
Pout['head']=[('face',head),('lidmargin',join(margins))];Pout['eyes']=[('eyeball',join(eyes)),('ocularfilm',join(films))]
# A scalp-fitted swept curly crop. The fine geometry grows from the scan, including a tapered nape.
def scalp(P):
 x,y,z=P.T;az=np.arctan2(x,z-.008);f=(1+np.cos(az))/2
 line=1.573+.031*np.exp(-((np.abs(az)-1.60)/.49)**2)+.114*f**1.5+.013*np.exp(-((np.abs(az)-.78)/.31)**2)+.0028*np.sin(az*6+.3)+.0014*np.sin(az*13)
 return y-line,sm((y-1.627)/.097)
dist,top=scalp(sp);cap=subdiv(clip((sp,sn,su,si),dist-.0004));cp,cn,cu,ci=cap
dist,top=scalp(cp);edge=sm(dist/.018)
# Rendered fibres cover three-dimensional clumps. The undercoat fills optical gaps between roots.
rootnorm=b._unit((cn+ b._unit(cp-np.array([0,1.658,.008])))*.5)
phase=cp[:,0]*238+17*np.sin(cp[:,2]*12)+cp[:,1]*64
textureWave=np.sin(phase*.63+1.2*np.sin(cp[:,2]*58))*np.cos(cp[:,2]*104-cp[:,0]*29)
lift=edge*(.006+.017*top)*(.86+.17*textureWave+.13*np.sin(phase*.33))+sm(dist/.006)*.003
lift+=edge*(1-top)*.007
underP=cp+rootnorm*lift[:,None];underN=b.vertex_normals(underP,ci)
underUV=cu
Pout['head'].append(('undercoat',(underP,underN,underUV,ci)))
area=np.linalg.norm(np.cross(cp[ci[:,1]]-cp[ci[:,0]],cp[ci[:,2]]-cp[ci[:,0]]),axis=1);area/=area.sum()
# Uniform density by triangle area, then distribute independent fibres about a shared growth guide.
ng=585;tri=ci[rng.choice(len(ci),ng,p=area)]
bary=rng.random((ng,2));bary[bary.sum(1)>1]=1-bary[bary.sum(1)>1];bary=np.c_[bary,1-bary.sum(1)]
roots=(cp[tri]*bary[:,:,None]).sum(1);norm=b._unit((rootnorm[tri]*bary[:,:,None]).sum(1))
border,top=scalp(roots);fade=sm(border/.018)
front=sm((roots[:,2]-.040)/.07)*top
flow=np.c_[(.53+.34*np.sin(roots[:,2]*24))*top-.19*(1-top),-.94*(1-top)-.31*front,.54*top-.84*(1-top)+.84*front]
flow=b._unit(flow-(flow*norm).sum(1)[:,None]*norm)
cross=b._unit(np.cross(flow,norm))
# Short underlayers at the temples, longer free fringe and asymmetric crown groups.
lift0=(lift[tri]*bary).sum(1)
length=(.020+.045*top+.014*front)*rng.uniform(.65,1.20,ng)
radius=(.0030+.0060*top+.0012*front)*rng.uniform(.58,1.32,ng)
ts=np.linspace(0,1,20);t=ts[None,:,None]
start=rng.uniform(0,2*np.pi,ng);turns=rng.uniform(1.05,2.56,ng)*rng.choice([-1,1],ng)
w=start[:,None]+2*np.pi*turns[:,None]*(ts[None,:]+.072*np.sin(4.6*ts[None,:]+start[:,None]))
envelope=np.sin(ts*np.pi*.81)**.48
base=roots+norm*(lift0*.66)[:,None]
height=(.010+.019*top)*rng.uniform(.71,1.25,ng)
trajectory=base[:,None,:]+flow[:,None,:]*length[:,None,None]*t
trajectory+=norm[:,None,:]*(height[:,None,None]*np.sin(t*np.pi*.77)-length[:,None,None]**2*t*t/.176)
trajectory+=radius[:,None,None]*envelope[None,:,None]*(cross[:,None,:]*np.sin(w)[:,:,None]+norm[:,None,:]*np.cos(w)[:,:,None])
trajectory[:,:,1]-=(.006+.012*front)[:,None]*ts[None,:]**1.65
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
for j in range(4):
 offset=(.0011+.0025*top)*rng.uniform(.6,1.4,ng)
 ph=rng.uniform(0,6.28,ng)[:,None]+ts[None,:]*rng.uniform(1.7,4.2,ng)[:,None]
 lines=trajectory+offset[:,None,None]*(cross[:,None,:]*np.sin(ph)[:,:,None]+norm[:,None,:]*np.cos(ph)[:,:,None])*(.30+.70*t)
 # One guide represents a fine bundle at game distance; tips taper to individual fibres.
 fibres.append(make_fibre(lines,(.00023+.00024*top)*rng.uniform(.65,1.30,ng)*[1,.84,.66,.50,.35][j],rng.uniform(.08,.98,ng),strip=True))
# Each curled optical bundle has a tubular cross section. The surface contains dozens
# of fine alpha-tested fibres; the outer groom strands supply individual silhouette hairs.
sel=rng.choice(ng,435,replace=False)
ii0=np.linspace(0,len(ts)-1,17).round().astype(int);tt=ts[ii0]
root=base[sel];line=root[:,None,:]+(trajectory[sel][:,ii0]-root[:,None,:])*.88
tan=np.gradient(line,axis=1);tan/=np.maximum(1e-12,np.linalg.norm(tan,axis=2,keepdims=True))
radial=norm[sel,None,:]-np.sum(norm[sel,None,:]*tan,axis=2,keepdims=True)*tan
radial/=np.maximum(1e-12,np.linalg.norm(radial,axis=2,keepdims=True));side=np.cross(tan,radial)
theta=np.linspace(0,2*np.pi,4)[None,None,:]+.36*np.sin(start[sel,None,None]+tt[None,:,None]*5.2)
ns=radial[:,:,None,:]*np.cos(theta)[:,:,:,None]+side[:,:,None,:]*np.sin(theta)[:,:,:,None]
rad=(.00088+.00110*top[sel])*rng.uniform(.7,1.16,len(sel));taper=(.68+.42*np.sin(tt*np.pi))*(1-.94*tt**3)
wp=line[:,:,None,:]+ns*rad[:,None,None,None]*taper[None,:,None,None]
uv=np.empty((*ns.shape[:3],2));uv[:,:,:,0]=np.linspace(0,1,4);uv[:,:,:,1]=1-tt[None,:,None]
ids=np.arange(wp.shape[0]*wp.shape[1]*4).reshape(wp.shape[:3]);aa=ids[:,:-1,:-1]
ff=np.stack([aa,aa+1,aa+4,aa+1,aa+5,aa+4],axis=-1).reshape(-1,3)
Pout['head'].append(('haircard',(wp.reshape(-1,3),ns.reshape(-1,3),uv.reshape(-1,2),ff)))
# Shorter overlapping fibres fill the curl interiors and break up the crown part.
for j2 in range(1):
 t2=np.linspace(0,1,9);ind=np.rint(t2*(len(ts)-1)).astype(int)
 inner=roots[:,None,:]+(trajectory[:,ind,:]-roots[:,None,:])*.78
 inner+=cross[:,None,:]*(rng.uniform(-.003,.003,ng)[:,None,None]+.0015*np.sin(6*t2[None,:,None]+start[:,None,None]))
 inner-=norm[:,None,:]*.0016*np.sin(t2[None,:,None]*2.84)
 fibres.append(make_fibre(inner,(.00027+.00022*top)*rng.uniform(.65,1.14,ng),rng.uniform(.14,.90,ng),strip=True))
# Continuous low layer follows the undercoat topology. The outer locks remain free to silhouette.
hcount=1480;steps=7;tt=np.linspace(0,1,steps)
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
sel=rng.choice(ng,95,replace=False);lines=trajectory[sel]+norm[sel,None,:]*.003*np.sin(t*3.3);fibres.append(make_fibre(lines,np.full(len(sel),.000095),rng.uniform(.35,.85,len(sel))))
for sign in [-1,1]:
 lines=[]
 for j0 in range(320):
  t0=rng.uniform(0,1);inner,outer=(-.30,-1.25) if sign<0 else (.07,1.00)
  X=inner+(outer-inner)*t0;Y=1.945+.090*np.sin(t0*3.1)-.033*t0+rng.normal(0,.029)*(1-.4*t0)
  tt=np.linspace(0,1,5);xx,yy=worldxy(X+sign*(.023+.055*t0)*tt,Y+(.068*(1-t0)-.02*t0)*tt+.01*np.sin(tt*3))
  lines.append(np.c_[xx,yy,[depth(x,y)+.00022+.00025*np.sin(3*t1) for x,y,t1 in zip(xx,yy,tt)]])
 fibres.append(make_fibre(np.array(lines),rng.uniform(.00006,.000115,len(lines)),rng.uniform(.02,.43,len(lines))))
 lines=[]
 for j0 in range(62):
  t0=rng.uniform(.035,.965);inner,outer=(-.448,-1.071) if sign<0 else (.202,.829);X=inner+(outer-inner)*t0;_,low,upper=eyelid(X,sign);wx,wy=worldxy(X,upper);tt=np.linspace(0,1,6);wz=depth(wx,wy)+.00145*max(0,1-(2*t0-1)**2)
  lines.append(np.c_[wx+sign*(.0003+.0018*t0)*tt,wy+.0013*tt**2-.00045*tt,wz+.00235*tt])
 fibres.append(make_fibre(np.array(lines),rng.uniform(.000035,.000065,len(lines)),rng.uniform(.01,.24,len(lines))))
Pout['head'].append(('groom',join(fibres)))
from boundaries import refine_edges
refine_edges(Pout,join,compact,b._unit,M)
# Keep the canonical picker pose. In Blender the coordinated alternative is a driven shape key.
# Interpolate the trapezius tendon insertion within original faces, retaining the original atlas surface.
for k,m in M.items():
 if 'part_of_trapezius_muscle' not in k:continue
 p,n,u,ii=[m[t] for t in ('positions','normals','uvs','indices')]
 fc=p[ii].mean(1);tissue=np.zeros(len(fc))
 for g in m['submeshes']:
  if g['material']=='tendon':tissue[g['start']//3:(g['start']+g['count'])//3]=1
 if not (tissue.min()==0 and tissue.max()==1):continue
 dd,near=cKDTree(fc).query(p,k=18);area=np.linalg.norm(np.cross(p[ii[:,1]]-p[ii[:,0]],p[ii[:,2]]-p[ii[:,0]]),axis=1)
 w=np.exp(-dd**2/.008**2)*np.sqrt(np.maximum(area[near],1e-12))
 score=(tissue[near]*w).sum(1)/np.maximum(w.sum(1),1e-20)-.50
 Pout[k]=[('muscle',clip((p,n,u,ii),-score)),('tendon',clip((p,n,u,ii),score))]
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
