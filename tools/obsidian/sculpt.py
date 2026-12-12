"""Build the Obsidian shell from the registered athlete and the superficial muscle bellies."""
import json
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/anatomy-pipeline'))
import bxm_py as bxm
from regions import Regions

source = ROOT / 'Assets/Anatomy'
out = ROOT / 'Assets/Obsidian'
out.mkdir(exist_ok=True)
head, meshes = bxm.read(source / 'body_athlete.bxm')
catalog = json.loads((source / 'catalog_athlete.json').read_text())
structures = {s['id']:s for s in catalog['structures']}
regions = Regions(json.loads((ROOT / 'Content/content.json').read_text()))
unit = bxm._unit

def compact(p, n, f):
    ids, inv = np.unique(f, return_inverse=True)
    return p[ids], n[ids], inv.reshape(-1, 3)

def put(p,n,uv,f,kind):
    return dict(P=p,N=n,UV=uv,I=f,sub=[(kind,0,f.size)])

def join(parts):
    offset = 0
    start = 0
    faces, subs = [], []
    for part in parts:
        faces.append(part['I'] + offset)
        subs.extend((kind,start+a,count) for kind,a,count in part['sub'])
        start += part['I'].size
        offset += len(part['P'])
    return dict(P=np.vstack([a['P'] for a in parts]),N=np.vstack([a['N'] for a in parts]),
                UV=np.vstack([a['UV'] for a in parts]),I=np.vstack(faces),sub=subs)

def smoothstep(t):
    t=np.clip(t,0,1)
    return t*t*(3-2*t)

def gauss(x,w):
    return np.exp(-(x/w)**2)

def geometry(k, s):
    mesh=meshes[k]
    faces=mesh['indices'].ravel()[s['start']:s['start']+s['count']].reshape(-1,3)
    return compact(mesh['positions'],mesh['normals'],faces)

# Weld the exterior before sculpting so individual cutaway pieces remain coincident.
parts=[]; owners=[]; offset=0
for k,mesh in meshes.items():
    if not k.startswith('skin_'): continue
    for s in mesh['submeshes']:
        if s['material'] not in ('skin','face'):continue
        p,n,f=geometry(k,s)
        parts.append((p,n,f+offset));offset+=len(p)
        owners.extend([k]*len(f))
P,iv=np.unique(np.vstack([q[0] for q in parts]),axis=0,return_inverse=True)
N=np.zeros_like(P);np.add.at(N,iv,np.vstack([q[1] for q in parts]));N=unit(N)
F=iv[np.vstack([q[2] for q in parts])];owners=np.array(owners)
# Add samples on large triangles before projecting curved muscle boundaries.
edges=np.sort(np.concatenate([F[:,[0,1]],F[:,[1,2]],F[:,[2,0]]]),axis=1)
pairs,ei=np.unique(edges,axis=0,return_inverse=True)
mid=np.arange(len(pairs))+len(P)
need=np.linalg.norm(P[pairs[:,0]]-P[pairs[:,1]],axis=1)>.009
P=np.vstack([P,P[pairs].mean(1)]);N=unit(np.vstack([N,N[pairs].mean(1)]))
# Propagate each edge split to both incident faces. Preserve short edges on the hands
# and feet without creating junctions or imposing their density on the rest of the body.
mids=mid[ei].reshape(3,-1).T;mask=need[ei].reshape(3,-1).T
codes=mask@[1,2,4];faces=[];patches=[]
for code in range(8):
    selected=codes==code
    k=int(np.flatnonzero([(code>>j)&1 for j in range(3)])[0]) if code in (1,2,4) else {3:0,6:1,5:2}.get(code,0)
    a,b,c=np.roll(F[selected],-k,axis=1).T
    ab,bc,ca=np.roll(mids[selected],-k,axis=1).T
    if code==0: pieces=[(a,b,c)]
    elif code in (1,2,4):pieces=[(a,ab,c),(ab,b,c)]
    elif code in (3,6,5):pieces=[(ab,b,bc),(a,ab,c),(ab,bc,c)]
    else:pieces=[(a,ab,ca),(ab,b,bc),(ca,bc,c),(ab,bc,ca)]
    for piece in pieces:faces.append(np.column_stack(piece));patches.append(owners[selected])
F=np.vstack(faces);owners=np.concatenate(patches)
used,iv=np.unique(F,return_inverse=True);P,N,F=P[used],N[used],iv.reshape(-1,3)
x,y,z=P.T;ax=abs(x)
eligible=(y>.105)&(y<1.53)&~((ax>.223)&(y<.865))
# Register the expanded chest to the thoracic wall before measuring atlas distances.
query=P.copy()
pectoral=smoothstep((z-.035)/.095)*gauss(ax-.083,.115)*gauss(y-1.293,.120)
query[:,2]-=.054*pectoral
abdominal=smoothstep((z-.039)/.068)*gauss(ax,.095)*gauss(y-1.106,.113)
query[:,2]-=.017*abdominal
limit=.052+.057*gauss(ax-.095,.125)*gauss(y-1.31,.19)*smoothstep((z-.002)/.07)
limit+=.018*gauss(y-.65,.22)*gauss(ax-.105,.078)
limit+=.019*gauss(y-1.24,.16)*gauss(ax-.245,.045)
# Distances use only fleshy submeshes, excluding broad overlying aponeuroses.
# Adjacent bellies are represented individually; multi-part rectus retains the same atlas ID.
include=('pectoralis_major','part_of_deltoid','part_of_trapezius','latissimus_dorsi','teres_major',
'rectus_abdominis','external_abdominal_oblique','serratus_anterior','head_of_biceps_brachii','brachialis_muscle',
'head_of_triceps_brachii','brachioradialis','extensor_carpi_radialis_longus','extensor_digitorum_muscle',
'flexor_carpi_radialis','flexor_carpi_ulnaris','gluteus_maximus','gluteus_medius','tensor_fasciae',
'rectus_femoris','vastus_lateralis','vastus_medialis','sartorius','adductor_longus','adductor_magnus',
'semitendinosus','semimembranosus','long_head_of_biceps_femoris','head_of_gastrocnemius','soleus_muscle',
'tibialis_anterior','fibularis_longus','iliocostalis_lumborum','infraspinatus','sternocleidomastoid')
entries=[dict(id=None,target=None,part=0)]
fields=[limit.astype('f')]
for k,m in meshes.items():
    s=structures[k]
    if s['tissue']!='muscle' or not any(t in k for t in include):continue
    fs=[m['indices'].ravel()[v['start']:v['start']+v['count']].reshape(-1,3) for v in m['submeshes'] if v['material']=='muscle']
    if not fs:continue
    tris=m['positions'][np.vstack(fs)]
    cloud=np.vstack([tris.mean(1),tris[:,0],(tris[:,0]+tris[:,1])*.5,(tris[:,1]+tris[:,2])*.5])
    tree=cKDTree(cloud)
    d=np.full(len(P),.20,dtype='f')
    window=eligible & (query>=tris.min((0,1))-.13).all(1)&(query<=tris.max((0,1))+.13).all(1)
    if not window.any():continue
    near=tree.query(query[window],k=8)[0]
    d[window]=np.sqrt((near**2).mean(1))
    if 'rectus_abdominis' in k:
        d-=.010
    if 'external_abdominal' in k:
        d+=.020*gauss(ax,.077)*smoothstep((z-.017)/.055)
    if 'sartorius' in k:d+=.002
    if 'pectoralis_major' in k:d-=.006
    if 'clavicular_head_of_pectoralis' in k:d-=.008
    if 'pectoralis_major' in k:
        # The clavicle bounds the upper origin. Beyond it the neck stays inactive.
        clavicle=1.408+.019*np.sin(np.pi*np.clip(ax/.19,0,1))-.004*gauss(ax,.025)
        d+=np.maximum(0,y-clavicle)*4.5
    # Taper into the tendons rather than ending in level bands around joints.
    wrist=smoothstep((.916-y)/.069)*smoothstep((ax-.205)/.04)
    ankle=smoothstep((.18-y)/.076)
    d+=.068*(wrist+ankle)
    if 'abdominal_part_of_pectoralis' in k:continue
    if 'rectus_abdominis' in k:
        level=y-.095*ax+.010*gauss(ax-.046,.028)-.004*np.tanh(x/.040)
        for j,(lo,hi) in enumerate([(-2,1.043),(1.043,1.102),(1.102,1.164),(1.164,2)]):
            fields.append(d+np.maximum.reduce([lo-level,level-hi,np.zeros(len(y))])*.92)
            entries.append(dict(id=k,target=regions.target_id(regions.region_of(s)),part=j))
    else:
        fields.append(d);entries.append(dict(id=k,target=regions.target_id(regions.region_of(s)),part=0))
D=np.column_stack(fields)
# Smooth the anatomical distance fields on the connected skin before finding their intersections.
E=np.vstack([F[:,[0,1]],F[:,[1,2]],F[:,[2,0]]]);E=np.vstack([E,E[:,::-1]])
w=np.clip(np.linalg.norm(P[E[:,0]]-P[E[:,1]],axis=1),.00015,.015)
adj=coo_matrix((w,E.T),shape=(len(P),len(P))).tocsr();deg=adj.sum(1).A1.clip(1e-9)
for _ in range(4):
    D=.52*D+.48*(adj@D/deg[:,None]).astype('f')
# Develop the broad anatomical masses and carve the intermuscular sulci.
wins=D.argmin(1);two=np.partition(D,1,axis=1)[:,:2];margin=two[:,1]-two[:,0]
front=smoothstep((z+.006)/.084);back=smoothstep((.025-z)/.080)
pec=gauss(ax-.091,.076)*gauss(y-1.301-.27*(ax-.09),.064)*front
delt=gauss(ax-.213,.042)*gauss(y-1.354,.071)
arm=gauss(ax-.244,.034)*gauss(y-1.219,.086)
abs_=sum(gauss(y-h-.08*ax,.023) for h in [1.018,1.076,1.135,1.193])*gauss(ax-.044,.031)*front
quad=gauss(ax-.117,.053)*gauss(y-.670,.163)
calf=gauss(ax-.093,.062)*gauss(y-.298,.087)*(.42+.58*back)
lat=gauss(ax-.123,.052)*gauss(y-1.232,.12)*back
displacement=.011*pec+.010*delt+.008*arm+.006*abs_+.011*quad+.010*calf+.010*lat
displacement+=eligible*(.0028*np.tanh(margin/.008)-.0018*gauss(margin,.003))
# Keep a flatter sternocostal plane, with a clean inferior shelf and an axillary fan.
displacement-=.026*pec
P=P+N*displacement[:,None]*(1-smoothstep((y-1.453)/.022))[:,None]
Ngeom=bxm.vertex_normals(P,F);flip=(N*Ngeom).sum(1)<0
Ngeom[flip]*=-1;N=unit(.43*N+.57*Ngeom)
# Clip triangles where the nearest projected bellies meet. Each output region stores
# signed-distance magnitude and anatomy index in UV, independently of its peelable skin patch.
rows={};segments=[]
fw=wins[F];same=(fw[:,0]==fw[:,1])&(fw[:,1]==fw[:,2])
for owner in np.unique(owners):
    sel=np.where((owners==owner)&same)[0]
    if len(sel):rows[owner]=[(P[F[sel]],N[F[sel]],wins[F[sel,0]])]
for fi in np.where(~same)[0]:
    f=F[fi];d=D[f];cand=np.flatnonzero(d.min(0)<=d.min(1).max()+1e-7)
    for j in cand:
        poly=np.eye(3)
        for k in cand:
            if j==k:continue
            sd=poly@(d[:,k]-d[:,j])
            if sd.min()>=0:continue
            if sd.max()<=0:poly=[];break
            new=[]
            for h,(aa,bb) in enumerate(zip(poly,np.roll(poly,-1,axis=0))):
                da,db=sd[h],sd[(h+1)%len(sd)]
                if da>=0:new.append(aa)
                if (da>=0)!=(db>=0):new.append(aa+(bb-aa)*(da/(da-db)))
            poly=np.array(new)
            if len(poly)<3:break
        if len(poly)<3:continue
        pos=poly@P[f];nor=unit(poly@N[f])
        for aa,bb,pa,pb in zip(poly,np.roll(poly,-1,axis=0),pos,np.roll(pos,-1,axis=0)):
            if not np.any((np.abs(aa)<1e-6)&(np.abs(bb)<1e-6)) and np.linalg.norm(pa-pb)>.00003:
                segments.append((pa,pb))
        ix=np.array([[0,h,h+1] for h in range(1,len(poly)-1)])
        rows.setdefault(owners[fi],[]).append((pos[ix],nor[ix],np.full(len(ix),j)))
# A contour on an existing source edge (particularly the linea alba) does
# not cross a triangle interior. Include those shared edges as well.
all_p=np.vstack([g[0] for group in rows.values() for g in group])
labels=np.concatenate([g[2] for group in rows.values() for g in group])
v,ix=np.unique(all_p.reshape(-1,3).round(5),axis=0,return_inverse=True)
tris=ix.reshape(-1,3);ed=np.sort(np.vstack([tris[:,[0,1]],tris[:,[1,2]],tris[:,[2,0]]]),axis=1)
ordered=np.lexsort((ed[:,1],ed[:,0]));edges=ed[ordered];labs=np.tile(labels,3)[ordered]
shared=(edges[1:]==edges[:-1]).all(1)&(labs[1:]!=labs[:-1])
segments=np.vstack([np.array(segments),v[edges[:-1][shared]]])
# Distance to the traced anatomical curves in millimetres, also used by the portable GLB.
samples=[]
for aa,bb in segments:
    samples.extend(aa+np.linspace(0,1,max(2,int(np.linalg.norm(aa-bb)/.001)+1))[:,None]*(bb-aa))
edge_tree=cKDTree(samples)
built={}
for owner,groups in rows.items():
    points=np.vstack([g[0] for g in groups]).reshape(-1,3);normals=np.vstack([g[1] for g in groups]).reshape(-1,3)
    label=np.repeat(np.concatenate([g[2] for g in groups]),3)
    key=np.column_stack([points.round(7),label])
    _,idx,inv=np.unique(key,axis=0,return_index=True,return_inverse=True)
    p,n,lab=points[idx],normals[idx],label[idx]
    dist=edge_tree.query(p)[0]
    wrist=smoothstep((.902-p[:,1])/.049)*smoothstep((abs(p[:,0])-.212)/.036)
    ankle=smoothstep((.168-p[:,1])/.051)
    taper=np.maximum(wrist,ankle)
    u=np.clip((dist+.006*taper+.007*smoothstep((p[:,1]-1.456)/.025))/.090,0,1)
    # For the GLB as well as the web shader, U describes the physical border width.
    # V is the per-muscle index; its local fraction runs transversely across the fibres.
    phase=np.zeros(len(p))
    for j in np.unique(lab):
        if not j:continue
        k=entries[j]['id'];g=structures[k]['group'];mask=lab==j;px,py,pz=p[mask].T
        sx=np.sign(structures[k]['center'][0]);sx=1 if sx==0 else sx
        lateral=sx*px
        if g=='chest':field=py-.54*lateral+.90*(py-1.32)*(lateral-.13)*6
        elif g in ('traps','serratus','obliques','lats','upper_back'):field=.74*lateral+.45*(py-1.15)
        elif g=='shoulders':field=.63*lateral+.78*pz+.25*(py-1.34)
        else:field=lateral+.38*pz+.08*(py-structures[k]['center'][1])
        phase[mask]=.48+.96*np.tanh((field-(structures[k]['center'][1]-.54*abs(structures[k]['center'][0]) if g=='chest' else .10))/.40)*.48
    uv=np.c_[u,(lab+.06+.88*phase)/128]
    built[owner]=put(p,n,uv,inv.reshape(-1,3),'obsidian')
print('surface cells',len(entries),'anatomical segments',len(segments),flush=True)
assert len(entries)<=128
# Carve a swept solid crop on the scanned cranial vault. The ridges are swept
# along the shell, narrowing toward the crown and tapering naturally at the hairline.
import bpy
from mathutils.bvhtree import BVHTree
face=next(s for s in meshes['head']['submeshes'] if s['material']=='face')
p,n,f=geometry('head',face)
tree=BVHTree.FromPolygons(p.tolist(),f.tolist(),all_triangles=True)
origin=np.array([0.,1.650,.014])
def cap():
    cols,levels=144,49
    pts=[];rings=[]
    for t in np.linspace(0,.995,levels):
        ring=[]
        for a in np.arange(cols)*2*np.pi/cols:
            front=np.cos(a);side=np.sin(a)
            temple=np.exp(-((abs(side)-.81)/.115)**2)*max(0,front)
            edge=-.22+.39*front+.045*max(front,0)**3-.15*temple-.045*side-.060*np.exp(-((a-.40)/.33)**2)
            elev=edge+(np.pi/2-edge)*t
            direction=np.array([.087*np.cos(elev)*side,.116*np.sin(elev),.100*np.cos(elev)*front])
            direction/=np.linalg.norm(direction)
            hit=tree.ray_cast(origin,direction,.245)[0]
            if hit is None:
                scale=1/np.linalg.norm(direction/np.array([.082,.103,.102]))
                base=origin+scale*direction
            else:base=np.array(hit)
            guide=a+1.48*t+.31*t*t+.08*np.sin(2*a)+.17*t*np.sin(3*a)
            crest=np.cos(15*guide+.77*np.sin(4*guide)+.36*np.sin(6*a+3*t))
            relief=(.0013+.0045*(.5+.5*crest)**1.6)*np.cos(t*np.pi/2)**.67
            volume=.002+.007*gauss(t-.53,.43)+.016*max(front,0)*gauss(t-.48,.32)*(.80+.20*np.sin(a+1))
            volume+=.0035*(.5+.5*np.cos(5*guide))**2*gauss(t-.58,.36)
            blend=.2+.8*smoothstep(t/.10)
            v=base+direction*(volume+relief)*blend
            v[0]-=.019*t**1.4;v[1]+=.004*t+.004*max(front,0)*gauss(t-.55,.28)
            ring.append(v)
        rings.append(ring)
    grid=np.array(rings);pts=grid.reshape(-1,3)
    lower=grid[0]-.003*unit(grid[0]-origin)
    pts=np.vstack([pts,lower,grid[-1].mean(0)])
    fs=[]
    for j in range(levels-1):
        for i in range(cols):
            a=j*cols+i;b=j*cols+(i+1)%cols
            fs.extend([[a,b,b+cols],[a,b+cols,a+cols]])
    for i in range(cols):
        j=(i+1)%cols;a=(levels-1)*cols
        fs.extend([[a+i,a+j,len(pts)-1],[j,i,levels*cols+i],[j,levels*cols+i,levels*cols+j]])
    fs=np.array(fs);return put(pts,bxm.vertex_normals(pts,fs),np.zeros((len(pts),2)),fs,'basalt')
# The source has split UV and scan-island vertices. Weld before smoothing to avoid
# opening a fissure along the forehead or separating the neck from the torso.
p,idx,inv=np.unique(p.round(6),axis=0,return_index=True,return_inverse=True)
source_normals=n[idx];f=inv[f]
# The source scan was selectively subdivided before the eye and neck fit.
# Join split edge midpoints to the coarse side before smoothing the forehead.
for _ in range(2):
    all_edges=np.sort(np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]),axis=1)
    pairs,ei,count=np.unique(all_edges,axis=0,return_inverse=True,return_counts=True)
    midpts=p[pairs].mean(1);dist,near=cKDTree(p).query(midpts)
    lengths=np.linalg.norm(p[pairs[:,0]]-p[pairs[:,1]],axis=1)
    split=(count==1)&(dist<np.maximum(.000075,.035*lengths))&(near!=pairs[:,0])&(near!=pairs[:,1])
    if not split.any():break
    code=split[ei].reshape(3,-1).T@[1,2,4];mi=near[ei].reshape(3,-1).T;new=[]
    for h0 in range(8):
        m0=code==h0
        off={2:1,4:2,6:1,5:2}.get(h0,0)
        a,b,c=np.roll(f[m0],-off,axis=1).T;ab,bc,ca=np.roll(mi[m0],-off,axis=1).T
        if h0==0:ps=[(a,b,c)]
        elif h0 in (1,2,4):ps=[(a,ab,c),(ab,b,c)]
        elif h0 in (3,5,6):ps=[(ab,b,bc),(a,ab,c),(ab,bc,c)]
        else:ps=[(a,ab,ca),(ab,b,bc),(ca,bc,c),(ab,bc,ca)]
        new.extend(np.column_stack(t) for t in ps)
    f=np.vstack(new)
e=np.vstack([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]);boundary,counts=np.unique(np.sort(e,axis=1),axis=0,return_counts=True)
e=np.vstack([e,e[:,::-1]])
adj=coo_matrix((np.ones(len(e)),e.T),shape=(len(p),len(p))).tocsr();deg=np.maximum(1,adj.sum(1).A1)
weight=.34*smoothstep((p[:,1]-1.534)/.045)
weight[np.unique(boundary[counts==1])]=0.
for _ in range(3):p+=weight[:,None]*(adj@p/deg[:,None]-p)
n=unit(.73*source_normals+.27*bxm.vertex_normals(p,f))
built['head']=join([put(p,n,np.zeros((len(p),2)),f,'graphite'),cap()])
eye=next(s for s in meshes['eyes']['submeshes'] if s['material']=='eyeball')
p,n,f=geometry('eyes',eye)
built['eyes']=put(p,n,np.zeros((len(p),2)),f,'smoky_quartz')
# Preserve the original quantized interior streams, including tangents, indices and UVs. Requantize positions to the common bounds.
# The new exterior fits inside the previous pack bounds apart from the athletic silhouette.
# Keep the original quantization volume, extending only if required.
import struct
raw=(source/'body_athlete.bxm').read_bytes()
hsize=struct.unpack_from('<I',raw,4)[0];old=raw[8+hsize:];blob=bytearray(old)
lo=np.array(head['bounds']['min']);hi=np.array(head['bounds']['max'])
def append(arr):
    blob.extend(bytes((-len(blob))%4));start=len(blob);blob.extend(arr.tobytes());return start
for part in built.values():
    lo=np.minimum(lo,part['P'].min(0)-.0001);hi=np.maximum(hi,part['P'].max(0)+.0001)
head['bounds']=catalog['bounds']=dict(min=lo.tolist(),max=hi.tolist())
for record in head['meshes']:
    k=record['id']
    if k not in built:
        p=meshes[k]['positions']
        record['positions']=append(np.round((p-lo)/(hi-lo)*65535).astype('<u2'))
        continue
    v=built[k];p,n,uv,f=[v[a] for a in ('P','N','UV','I')]
    assert (p>=lo-.00005).all() and (p<=hi+.00005).all(),(k,p.min(0),p.max(0))
    uvt=uv.astype('<f2')
    t=np.cross(n,[0.,0.,1.]);bad=np.linalg.norm(t,axis=1)<.01;t[bad]=np.cross(n[bad],[1.,0.,0.]);t=unit(t)
    record.update(vertexCount=len(p),indexCount=f.size,index32=len(p)>65535,
      positions=append(np.round((p-lo)/(hi-lo)*65535).clip(0,65535).astype('<u2')),
      normals=append(bxm.oct_encode(n)),uvs=append(uvt),tangents=append(np.c_[bxm.oct_encode(t),np.ones(len(p),dtype='<i2')].astype('<i2')),
      indices=append(f.astype('<u4' if len(p)>65535 else '<u2')),
      submeshes=[dict(material=s,start=int(a),count=int(c)) for s,a,c in v['sub']])
    st=structures[k];mn,mx=p.min(0),p.max(0)
    st.update(min=mn.round(5).tolist(),max=mx.round(5).tolist(),
              radius=round(float(np.linalg.norm(mx-mn)/2),4),triangles=len(f))
# Pack only reachable arrays after requantizing positions.
payload=bytearray()
for record in head['meshes']:
    nv=record['vertexCount'];ni=record['indexCount']
    for name,length in [('positions',nv*6),('normals',nv*4),('uvs',nv*4),('tangents',nv*6),('indices',ni*(4 if record['index32'] else 2))]:
        off=record[name];payload.extend(bytes((-len(payload))%4));record[name]=len(payload);payload.extend(blob[off:off+length])
head['obsidian']={'regions':entries,'rows':128,'distanceScale':.09}
hj=json.dumps(head,separators=(',',':')).encode();hj+=b' '*((-len(hj))%4)
(out/'body_obsidian.bxm').write_bytes(b'BXM1'+struct.pack('<I',len(hj))+hj+payload)
(out/'catalog_obsidian.json').write_text(json.dumps(catalog,separators=(',',':')))
# Portable PBR base colour strip. The corresponding mobile shader uses a derivative-
# filtered version of the same distance field and a small per-exercise colour palette.
w=1024;u=(np.arange(w)+.5)*.09/w
line=1-smoothstep((u-.00065)/.00050)
groove=gauss(u-.0020,.0010)
tone=(1-.26*groove)[:,None]*np.array([46,49,53])[None,:]
rgb=tone*(1-line[:,None])+np.array([210,217,218])*line[:,None]
Image.fromarray(np.broadcast_to(rgb.astype('uint8'),(8,w,3)).copy()).save(out/'obsidian-ramp.png')
print('exterior',sum(len(m['I']) for m in built.values()),'triangles;',len(payload),'bytes',flush=True)
