import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
def refine_edges(groups,join,compact,unit,anatomy):
    keys=[k for k in groups if k.startswith('skin_')]
    parts=[]; face_labels=[]; mats=[]
    for j,k in enumerate(keys):
        keep=[]
        for kind,m in groups[k]:
            active=(m[0][m[3],1].max(1)>1.14) if kind in ('skin','face') else np.zeros(len(m[3]),bool)
            if active.any():
                part=compact((*m[:3],m[3][active]));parts.append(part);face_labels.extend([j]*len(part[3]));mats.extend([kind]*len(part[3]))
            if (~active).any():keep.append((kind,compact((*m[:3],m[3][~active]))))
        groups[k]=keep
    P,N,U,I=join(parts);labels=np.array(face_labels);mats=np.array(mats);tri=P[I];ctr=tri.mean(1)
    # Filter label evidence in physical millimetres; weight samples by actual triangle area.
    area=np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1)
    q,iv=np.unique(P.round(6),axis=0,return_inverse=True);d,ix=cKDTree(ctr).query(q,k=60)
    weights=np.exp(-(d/.012)**2)*np.sqrt(np.maximum(area[ix],1e-12))
    scores=np.zeros((len(q),len(keys)))
    np.add.at(scores,(np.broadcast_to(np.arange(len(q))[:,None],ix.shape),labels[ix]),weights)
    # Keep the unbroken central trapezius attached to its own side of the atlas.
    for j,k in enumerate(keys):
        if k=='skin_body':
            dorsal=(np.abs(q[:,0])<.153)&(q[:,2]<-.022)&(q[:,1]>1.255)
            scores[dorsal,j]*=.33
    scores/=np.maximum(scores.sum(1,keepdims=True),1e-20)
    # Carry the acromial contour continuously into the upper pec and lateral deltoid.
    # Without this superior rim a shrug cuts away the entire shoulder thickness at the distal clavicle.
    x,y,z=q.T;ax=np.abs(x)
    def ramp(t):
        t=np.clip(t,0,1);return t*t*(3-2*t)
    crest=ramp((ax-.101)/.038)*ramp((.219-ax)/.031)*ramp((y-1.405)/.018)*ramp((z+.064)/.035)*ramp((.06-z)/.023)
    lateral=ramp((ax-.14)/.033)
    for side,mask in [('r',x<0),('l',x>=0)]:
        scores[:,keys.index('skin_delt_side_'+side)]+=1.65*crest*lateral*mask
        scores[:,keys.index('skin_pec_upper_'+side)]+=1.65*crest*(1-lateral)*mask
    a=np.column_stack([P,N,U]);vout={};fout={};unchanged={}
    def triangle(key,verts):
        vout.setdefault(key,[]).extend(verts);fout.setdefault(key,[]).append(0)
    for fid,inds in enumerate(I):
        vals=scores[iv[inds]];wins=vals.argmax(1);mat=mats[fid]
        if ctr[fid,1]<1.154:wins[:]=labels[fid]
        if wins[0]==wins[1]==wins[2]:
            unchanged.setdefault((wins[0],mat),[]).append(fid);continue
        candidates=np.flatnonzero(vals.max(0)>=vals.max(1).min()-1e-10)
        for j in candidates:
            poly=list(np.eye(3))
            for k in candidates:
                if j==k:continue
                v=vals[:,j]-vals[:,k];new=[]
                for aa,bb in zip(poly,poly[1:]+poly[:1]):
                    da,db=aa@v,bb@v
                    if da>=0:new.append(aa)
                    if (da>=0)!=(db>=0):new.append(aa+(bb-aa)*(da/(da-db)))
                poly=new
                if len(poly)<3:break
            if len(poly)>=3:
                vs=np.array(poly)@a[inds]
                for l in range(1,len(vs)-1):triangle((j,mat),vs[[0,l,l+1]])
    runs={}
    for key in set(unchanged)|set(vout):
        pieces=[]
        if key in unchanged:pieces.append(compact((P,N,U,I[unchanged[key]])))
        if key in vout:
            arr,iv2=np.unique(np.round(vout[key],9),axis=0,return_inverse=True)
            f=iv2.reshape(-1,3);valid=(f[:,0]!=f[:,1])&(f[:,1]!=f[:,2])&(f[:,0]!=f[:,2])
            pieces.append((arr[:,:3],unit(arr[:,3:6]),arr[:,6:8],f[valid]))
        runs[key]=join(pieces)
    # The two banks use coincident outer edges. Add a narrow inward-facing lip at shared cuts.
    lookup={};edges={}
    for (j,mat),(p,n,u,f) in runs.items():
        weld,wm=np.unique(np.round(p,6),axis=0,return_inverse=True)
        ee=np.concatenate((f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]));_,first,count=np.unique(np.sort(wm[ee],axis=1),axis=0,return_index=True,return_counts=True)
        for aa,bb in ee[first[count==1]]:
            pa,pb=map(tuple,np.round(p[[aa,bb]],6));ky=tuple(sorted((pa,pb)))
            if pa==pb or min(pa[1],pb[1])<1.18:continue
            lookup.setdefault(ky,set()).add(j);edges.setdefault((j,mat),[]).append((aa,bb,ky))
    import bpy
    from mathutils.bvhtree import BVHTree
    shell=[];faces=[]
    for k,m0 in anatomy.items():
        if k.startswith('skin_') or k in ('eyes','head'):continue
        p0=m0['positions'];f0=m0['indices']
        if p0[:,1].max()<1.30 or p0[:,1].min()>1.55:continue
        sub=f0[(p0[f0,1].max(1)>1.29)&(p0[f0,1].min(1)<1.55)]
        if len(sub):faces.extend(sub+len(shell));shell.extend(p0)
    interior=BVHTree.FromPolygons(np.array(shell).tolist(),np.array(faces).tolist(),all_triangles=True)
    def landing(p,n):
        # Terminate the lining inside the closest subcutaneous anatomy, across the superior shoulder.
        direction=np.array([-.24*np.sign(p[0]),-.92,.21])-n*.44
        direction/=np.linalg.norm(direction)
        meet=interior.ray_cast(p+.0002*direction,direction,.060)[0]
        if meet is None:meet=interior.find_nearest(p)[0]
        dest=np.array(meet);distance=np.linalg.norm(dest-p)
        if distance<.001:return p+direction*.002
        return p+(dest-p)*min(1.10,.052/distance)+direction*.0007
    for (j,mat),m in runs.items():
        p,n,u,f=m;lip=[(a,b) for a,b,k in edges.get((j,mat),[]) if len(lookup[k])>1]
        rim=[]
        for aa,bb,ky in edges.get((j,mat),[]):
            owners=lookup[ky];mid=(p[aa]+p[bb])*.5
            if len(owners)!=2 or not (.095<abs(mid[0])<.236 and mid[1]>1.351 and mid[2]<.045):continue
            if not any(keys[h].startswith(('skin_delt_front','skin_traps_upper','skin_traps_mid')) for h in owners):continue
            rim.append((aa,bb))
        if rim:
            pairs=np.array(rim);used,inv2=np.unique(pairs,return_inverse=True)
            inner=np.array([landing(p[t],n[t]) for t in used])[inv2.reshape(-1,2)]
            aa,bb=p[pairs[:,0]],p[pairs[:,1]];n0=n[pairs].mean(1)
            # Slightly undercut the upper bank, giving the fascia a continuous swept face.
            ring=np.stack([aa,bb,inner[:,1],inner[:,0]],1)
            across=unit(np.cross((aa+bb-inner[:,0]-inner[:,1])*.5,bb-aa))
            rimNormal=unit(.60*across+.70*n0+.24*np.array([0.,.7,-.7]))
            ind=np.arange(len(pairs)*4).reshape(-1,4)[:,[0,2,1,0,3,2]].reshape(-1,3)
            m=join([m,(ring.reshape(-1,3),np.repeat(rimNormal,4,axis=0),u[pairs[:,[0,1,1,0]]].reshape(-1,2),ind)])
        groups[keys[j]].append((mat,m))
    for k in keys:
        gr=groups[k];order=list(dict.fromkeys(i for i,_ in gr))
        groups[k]=[(mat,join([v for i,v in gr if i==mat])) for mat in order]
    print('shared upper-body cut segments',sum(len(v)>1 for v in lookup.values()))
