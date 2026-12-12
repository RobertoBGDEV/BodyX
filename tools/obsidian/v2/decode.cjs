// Decode the public-domain museum GLBs to the flat arrays used by the sculpt.
const fs = require('node:fs');
const path = require('node:path');
const {createRequire} = require('node:module');
const dir = process.argv[2];
const source = path.join(__dirname, 'sources');
const decoderFile = path.join(dir,'draco-decoder.cjs');
fs.copyFileSync(path.resolve(__dirname,'../../../node_modules/three/examples/jsm/libs/draco/gltf/draco_decoder.js'),decoderFile);
(async () => {
 const draco = await createRequire(__filename)(decoderFile)({});
 for (const name of ['lansdowne-heracles','belvedere-antinous','apollo-belvedere']) {
  const buf=fs.readFileSync(path.join(source,name+'.glb')), length=buf.readUInt32LE(12);
  const g=JSON.parse(buf.toString('utf8',20,20+length)), ext=g.meshes[0].primitives[0].extensions.KHR_draco_mesh_compression;
  const view=g.bufferViews[ext.bufferView], start=28+length+(view.byteOffset||0);
  const input=new draco.DecoderBuffer(), dec=new draco.Decoder(), mesh=new draco.Mesh();
  input.Init(new Int8Array(buf.subarray(start,start+view.byteLength)),view.byteLength);
  if(!dec.DecodeBufferToMesh(input,mesh).ok())throw Error(name);
  const ps=new draco.DracoFloat32Array();dec.GetAttributeFloatForAllPoints(mesh,dec.GetAttributeByUniqueId(mesh,ext.attributes.POSITION),ps);
  fs.writeFileSync(path.join(dir,name+'.p'),Buffer.from(Float32Array.from({length:ps.size()},(_,i)=>ps.GetValue(i)).buffer));
  const faces=new Int32Array(mesh.num_faces()*3), face=new draco.DracoInt32Array();
  for(let i=0;i<mesh.num_faces();i++){dec.GetFaceFromMesh(mesh,i,face);for(let j=0;j<3;j++)faces[3*i+j]=face.GetValue(j);}
  fs.writeFileSync(path.join(dir,name+'.f'),Buffer.from(faces.buffer));
  for(const obj of [ps,face,mesh,input,dec])draco.destroy(obj);
 }
})();
