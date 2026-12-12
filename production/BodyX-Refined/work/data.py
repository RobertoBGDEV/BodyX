import sys,json,struct,numpy as np
from pathlib import Path
from scipy.spatial import cKDTree
R=Path('/workspace/BodyX');D=Path('/workspace/shared/BodyX-Refined');S=D.parent/'BodyX-Next/source';O=R/'out/refined-athlete';A=R/'Assets/Fallback/Athlete-Previous'
sys.path.insert(0,str(R/'tools/anatomy-pipeline'));import bxm_py as b
raw=(S/'LeePerrySmith.glb').read_bytes();n=struct.unpack_from('<I',raw,12)[0];j=json.loads(raw[20:20+n]);buf=raw[28+n:]
def acc(k):
 a=j['accessors'][k];v=j['bufferViews'][a['bufferView']];dtype={5123:'<u2',5126:'<f4',5125:'<u4'}[a['componentType']];c={'VEC3':3,'VEC2':2,'SCALAR':1}[a['type']];return np.frombuffer(buf,dtype,count=a['count']*c,offset=v.get('byteOffset',0)+a.get('byteOffset',0)).reshape(-1,c).copy()
pr=j['meshes'][0]['primitives'][0];att=pr['attributes'];p=acc(att['POSITION']);u=acc(att['TEXCOORD_0']);i=acc(pr['indices']).reshape(-1,3);n=acc(att['NORMAL'])
h,M=b.read(A/'body_athlete.bxm')
def rimdata():
 pos=[];faces=[]
 for k,v in M.items():
  if not k.startswith('skin_'):continue
  f=v['indices'][:v['submeshes'][0]['count']//3]
  faces.append(f+len(pos));pos.extend(v['positions'])
 q=np.array(pos);q,inv=np.unique(q,axis=0,return_inverse=True);tri=inv[np.vstack(faces)];edges=np.concatenate([tri[:,[0,1]],tri[:,[1,2]],tri[:,[2,0]]]);e,c=np.unique(np.sort(edges,axis=1),axis=0,return_counts=True);e=e[(c==1)&(q[e[:,0],1]>1.46)&(q[e[:,1],1]>1.46)]
 return q,e
if __name__=='__main__':
 print('attr',att)
 for flip in [0,1]:
  print('flip',flip)
  for uv in [[.422,.295],[.57,.295],[.49,.465],[.5,.38],[.50,.60]]:
   d,k=cKDTree(u).query([uv[0],1-uv[1] if flip else uv[1]]);print(uv,p[k])
 q,e=rimdata(); print('boundary',len(e));print(q[np.unique(e)][::4].round(3))
 for z in [1.46,1.48,1.50,1.52,1.54]:
  print(z,[(k,int(((v['positions'][:,1]>z)&(v['positions'][:,1]<z+.01)).sum())) for k,v in M.items() if k.startswith('skin_') and (v['positions'][:,1]>z).any()])
