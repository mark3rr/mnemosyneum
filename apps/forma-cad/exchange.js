import DxfParser from 'dxf-parser'
let lib
async function rhino(){
 if(!lib)lib=import(globalThis.formaAssets?.rhino||'./rhino.js').then(m=>m.default(globalThis.formaAssets?{locateFile:()=>globalThis.formaAssets.rhinoWasm}:{}))
 return lib
}
function vertex(p){return [p.X,p.Y,p.Z]}
function surface(g){
 const s=g instanceof Object&&g.knotsU?g:g.toNurbsSurface()
 const cp=s.points,points=[]
 for(let u=0;u<cp.countU;u++){
  let col=[]
  for(let v=0;v<cp.countV;v++){
   let p=cp.getPoint4d(u,v)[1]
   col.push([p.X/p.W,p.Y/p.W,p.Z/p.W,p.W])
  }
  points.push(col)
 }
 const knots=k=>[k.get(0),...Array.from({length:k.count},(_,i)=>k.get(i)),k.get(k.count-1)]
 return {nurbs:{points,u:knots(s.knotsU),v:knots(s.knotsV)}}
}
function mesh(g){
 const buf=g.toThreejsJSONRotate(false).data
 let a=buf.attributes.position.array
 return {xyz:buf.index?Array.from(buf.index.array).flatMap(i=>[a[3*i],a[3*i+1],a[3*i+2]]):Array.from(a)}
}
export async function readRhino(file){
 const R=await rhino(),f=R.File3dm.fromByteArray(new Uint8Array(await file.arrayBuffer()))
 let items=[],skipped=0,unit=f.settings.modelUnitSystem
 let scale=({Meters:1000,Centimeters:10,Millimeters:1,Inches:25.4,Feet:304.8,Microns:.001})[Object.keys(R.UnitSystem).find(k=>R.UnitSystem[k]?.value===unit.value)]
 if(!scale)scale=Number(prompt('Unbekannte 3DM-Einheit. Millimeter pro Einheit','1'))
 if(!(scale>0))throw Error('Keine gültige Einheit')
 const summary={blocks:0,missing:0,wires:0}
 for(let {ob,g} of rhinoEntities(R,f,summary)){
  let name=ob.attributes.name||g.constructor.name
  try{
   let part
   if(g instanceof R.Mesh)part=mesh(g)
   else if(g instanceof R.Surface)part=surface(g)
   else if(g instanceof R.Brep||g instanceof R.Extrusion){
    const b=g instanceof R.Brep?g:g.toBrep()
    const primitive=analytic(b)
    if(primitive)part={primitive:{...primitive,scale}}
    else if(b.isSurface)part=surface(b.faces.get(0))
    else part=brepDisplay(b,R,scale)
   }else if(g instanceof R.Point){
    part={point:vertex(g.location).map(x=>x*scale)}
   }else if(g instanceof R.Curve&&g.isClosed&&g.tryGetCircle()[0]){
    const circle=g.tryGetCircle()[1],pl=circle.Plane
    part={primitive:{type:'Kreis',scale,center:vertex(pl.Origin),d:[2*circle.Radius,2*circle.Radius,0],basis:[pl.XAxis,pl.YAxis,pl.ZAxis].map(vertex)}}
   }else if(g instanceof R.PolylineCurve){part={path:Array.from({length:g.pointCount},(_,i)=>vertex(g.point(i)))}
   }else if(g instanceof R.Curve){
    let d=g.domain,n=g instanceof R.LineCurve?1:160
    part={source:g.encode(),scale,path:Array.from({length:n+1},(_,i)=>vertex(g.pointAt(d.T0+(d.T1-d.T0)*i/n)))}
   }else throw Error()
   if(part.wire){summary.wires++;part.wire=part.wire.map(p=>p.map(x=>x*scale))}
   if(part.xyz)part.xyz=part.xyz.map(x=>x*scale)
   if(part.path)part.path=part.path.map(p=>p.map(x=>x*scale))
   if(part.nurbs)for(let col of part.nurbs.points)for(let p of col)for(let i=0;i<3;i++)p[i]*=scale
   const layer=f.layers.findIndex(ob.attributes.layerIndex)
   const color=layer?.color
   items.push({...part,name,layer:layer?{name:layer.name,hide:layer.isVisible===false||ob.attributes.visible===false,lock:layer.isLocked===true,color:'#'+[color.r,color.g,color.b].map(n=>n.toString(16).padStart(2,'0')).join('')}:null})
  }catch{skipped++}
 }
 f.delete?.()
 return {items,skipped:skipped+summary.missing,summary}
}
export async function writeRhino(objects){
 const R=await rhino(),f=new R.File3dm()
 f.settings.modelUnitSystem=R.UnitSystem.Millimeters
 const layerMap=new Map()
 for(let o of objects){
  let a=new R.ObjectAttributes();a.name=o.name
  if(o.layer){
   if(!layerMap.has(o.layer.name)){
    const l=new R.Layer();l.name=o.layer.name
    const [r,g,b]=o.layer.color.match(/../g).map(x=>parseInt(x,16))
    l.color={r,g,b,a:255};f.layers.add(l);layerMap.set(l.name,f.layers.count-1)
   }
   a.layerIndex=layerMap.get(o.layer.name)
  }
  if(o.point){let [X,Y,Z]=o.point;f.objects.addPoint({X,Y,Z},a)}
  else if(o.primitive?.type==='Kreis'){
   const temp=new R.File3dm()
   const id=temp.objects.addCircle(new R.Circle(o.primitive.d[0]/2))
   const g=temp.objects.findId(id).geometry
   f.objects.addCurve(transformGeometry(R,g,o.primitive.matrix),a)
  }
  else if(o.primitive)f.objects.addBrep(nativePrimitive(R,o.primitive),a)
  else if(o.source){
   const g=transformGeometry(R,R.CommonObject.decode(o.source),o.matrix)
   if(g instanceof R.Brep)f.objects.addBrep(g,a)
   else f.objects.addCurve(g,a)
  }
  else if(o.nurbs){
   const {points,u,v}=o.nurbs,n=points.length,m=points[0].length
   const s=R.NurbsSurface.create(3,true,u.length-n,v.length-m,n,m)
   u.slice(1,-1).forEach((x,i)=>s.knotsU.set(i,x))
   v.slice(1,-1).forEach((x,i)=>s.knotsV.set(i,x))
   points.forEach((col,i)=>col.forEach(([x,y,z,w],j)=>{
    let cp=new R.ControlPoint(x*w,y*w,z*w,w)
    s.points.setControlPoint(i,j,cp);s.points.setWeight(i,j,w);cp.delete?.()
   }))
   if(!s.isValid)throw Error('Ungültige NURBS-Fläche')
   f.objects.addSurface(s,a);s.delete?.()
  }else if(o.path)f.objects.addPolyline(o.path.map(([X,Y,Z])=>({X,Y,Z})),a)
  else{
   let g=R.Mesh.createFromThreejsBuffers({position:new Float32Array(o.xyz)},false)
   if(!g||!g.faces.count)throw Error('Netz konnte nicht konvertiert werden')
   f.objects.addMesh(g,a);g.delete?.()
  }
  a.delete?.()
 }
 let bytes=f.toByteArray();f.delete?.();return bytes
}
const pt=p=>[p.x,p.y,p.z||0]
function pathOf(e){
 if(e.type==='LINE')return (e.vertices||[e.startPoint,e.endPoint]).map(pt)
 if(['POLYLINE','LWPOLYLINE'].includes(e.type)){
  let vs=e.vertices.slice(),path=[]
  if(e.shape||e.flag&1)vs.push(vs[0])
  vs.forEach((a,i)=>{
   let b=vs[i+1],p=pt(a);path.push(p)
   if(a.bulge&&b){
    let dx=b.x-a.x,dy=b.y-a.y,k=(1-a.bulge**2)/(4*a.bulge)
    let cx=(a.x+b.x)/2-k*dy,cy=(a.y+b.y)/2+k*dx
    let r=Math.hypot(a.x-cx,a.y-cy),t=Math.atan2(a.y-cy,a.x-cx)
    for(let j=1;j<48;j++){
     let u=t+4*Math.atan(a.bulge)*j/48
     path.push([cx+r*Math.cos(u),cy+r*Math.sin(u),p[2]])
    }
   }
  })
  return path
 }
 if(['ARC','CIRCLE'].includes(e.type)){
  let a=e.startAngle||0,b=e.endAngle||Math.PI*2
  if(b<=a)b+=Math.PI*2
  return Array.from({length:97},(_,i)=>{
   let t=a+(b-a)*i/96
   return [e.center.x+e.radius*Math.cos(t),e.center.y+e.radius*Math.sin(t),e.center.z||0]
  })
 }
 throw Error()
}
export async function readDrawing(file,dwg){
 let entities,scale=1
 if(dwg){
  const {decoder,Dwg_File_Type}=await import(globalThis.formaAssets?.dwg||'./dwg.js')
  const lib=await decoder()
  const db=lib.dwg_read_data(new Uint8Array(await file.arrayBuffer()),Dwg_File_Type.DWG)
  try{entities=lib.convert(db).entities}finally{lib.dwg_free(db)}
 }else{
  let d=new DxfParser().parseSync(await file.text())
  entities=d.entities;scale=({1:25.4,2:304.8,4:1,5:10,6:1000})[d.header?.$INSUNITS]||1
 }
 let items=[],skipped=0
 for(let e of entities){
  try{
   const path=pathOf(e).map(p=>p.map(n=>n*scale))
   if(path.length<2||!path.flat().every(Number.isFinite))throw Error()
   items.push({name:e.layer||e.type,path,circle:e.type==='CIRCLE'})
  }catch{skipped++}
 }
 return {items,skipped}
}
export function writeDXF(objects){
 let d=['0','SECTION',2,'HEADER',9,'$INSUNITS',70,4,0,'ENDSEC',0,'SECTION',2,'ENTITIES']
 for(let o of objects){
  let path=o.path
  if(!path)continue
  for(let i=1;i<path.length;i++){
   d.push(0,'LINE',8,'0')
   for(let k=0;k<2;k++)for(let j=0;j<3;j++)d.push(10+k+j*10,path[i-1+k][j])
  }
 }
 d.push(0,'ENDSEC',0,'EOF','')
 return d.join('\r\n')
}
function analytic(b){
 if(!b.isSolid)return
 const faces=[...b.faces]
 if(faces.length===1&&faces[0].isSphere()){
  const [ok,s]=faces[0].tryGetSphere()
  if(ok)return {type:'Kugel',center:vertex(s.EquatorialPlane.Origin),d:Array(3).fill(2*s.Radius)}
 }
 if(faces.length===3&&faces.filter(f=>f.isPlanar()).length===2){
  const side=faces.find(f=>f.isCylinder()&&f.isSurface)
  if(side){
   const [ok,c]=side.tryGetCylinder()
   if(ok){
    const base=c.BasePlane,dir=vertex(base.ZAxis)
    if(!faces.filter(f=>f.isPlanar()).every(f=>Math.abs(dot(vertex(f.normalAt(0,0)),dir))>1-1e-8))return
    const center=vertex(base.Origin).map((v,i)=>v+dir[i]*(c.Height1+c.Height2)/2)
    return {type:'Zylinder',center,d:[2*c.Radius,2*c.Radius,Math.abs(c.Height2-c.Height1)],basis:[vertex(base.XAxis),vertex(base.YAxis),dir]}
   }
  }
 }
 if(faces.length===6&&b.vertices.count===8&&b.edges.count===12&&faces.every(x=>x.isPlanar())&&[...b.edges].every(e=>e.isLinear())){
  return {type:'Quader',corners:[...b.vertices].map(v=>vertex(v.location))}
 }
}
function dot(a,b){return a.reduce((s,x,i)=>s+x*b[i],0)}
function transformGeometry(R,g,e){
 const t=new R.Transform(1)
 for(let row=0;row<4;row++)for(let col=0;col<4;col++)t['M'+row+col]=e[4*col+row]
 if(!g.transform(t)||!g.isValid)throw Error('Rhino-Transformation fehlgeschlagen.')
 return g
}
function nativePrimitive(R,p){
 const [x,y,z]=p.d.map(v=>v/2),O={X:0,Y:0,Z:0}
 let g
 if(p.type==='Quader')g=R.Brep.createFromBox(new R.BoundingBox({X:-x,Y:-y,Z:-z},{X:x,Y:y,Z:z}))
 if(p.type==='Kugel')g=R.Brep.createFromSphere(new R.Sphere(O,x))
 if(p.type==='Zylinder'){
  g=R.Brep.createFromCylinder(new R.Cylinder(new R.Circle(x),2*z),true,true)
  const t=new R.Transform(1);t.M23=-z;g.transform(t)
 }
 return transformGeometry(R,g,p.matrix)
}

function* rhinoEntities(R,f,summary){
 function* visit(ob,matrices,ancestors){
  try{
   let g=ob.geometry
   if(g instanceof R.InstanceReferenceGeometry){
    if(ancestors.length>=24||ancestors.includes(g.parentIdefId))throw Error('Blockschleife')
    const definition=f.instanceDefinitions.findId(g.parentIdefId)
    if(!definition)throw Error('Fehlender Block')
    summary.blocks++
    for(const id of definition.getObjectIds())yield* visit(f.objects.findId(id),[g.xform,...matrices],[...ancestors,g.parentIdefId])
    return
   }
   if(matrices.length){
    g=R.CommonObject.decode(g.encode())
    for(const tr of matrices)if(!g.transform(tr))throw Error('Transformation nicht möglich')
   }
   yield {ob,g}
  }catch{summary.missing++}
 }
 for(const ob of f.objects)if(!ob.attributes.isInstanceDefinitionObject)yield* visit(ob,[],[])
}
function brepDisplay(b,R,scale){
 let xyz=[]
 for(let face of b.faces){
  const m=face.getMesh(R.MeshType.Render)
  if(!m){xyz=[];break}
  xyz=xyz.concat(mesh(m).xyz)
 }
 const source=b.encode()
 if(xyz.length)return {xyz,source,scale}
 const wire=[]
 for(let e of b.edges){
  const t=e.domain,n=e.isLinear()?1:48
  let prev=vertex(e.pointAt(t.T0))
  for(let i=1;i<=n;i++){
   const p=vertex(e.pointAt(t.T0+(t.T1-t.T0)*i/n))
   wire.push(prev,p);prev=p
  }
 }
 if(!wire.length)throw Error('Keine darstellbaren Kanten')
 return {wire,source,scale}
}
