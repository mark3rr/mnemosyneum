import init from 'replicad-opencascadejs'
import * as R from 'replicad'
const ready=init({locateFile:f=>self.localKernel||new URL(f,import.meta.url).href}).then(R.setOC)
const axes=[[1,0,0],[0,1,0],[0,0,1]],zero=[0,0,0]
const close=(x,y)=>Math.abs(x-y)<1e-5
function requireCAD(test,reason){if(!test)throw Error(reason)}
function profile(o){
 const [x,y]=o.d
 if(o.type==='Kreis'||o.profile==='Kreis'){
  let edge=close(x,y)?R.makeCircle(x/2):R.makeEllipse(Math.max(x,y)/2,Math.min(x,y)/2,zero,axes[2],axes[x>y?0:1])
  return R.assembleWire([edge])
 }
 if(o.type==='Rechteck'||o.profile==='Rechteck')return R.drawRectangle(x,y).sketchOnPlane('XY').wire
 if(o.poly&&o.closed){
  let p=o.local.slice(0,-1)
  return R.assembleWire(p.map((a,i)=>R.makeLine(a,p[(i+1)%p.length])))
 }
 throw Error('Ein geschlossenes Profil auswählen')
}
function position(s,o){
 for(const i of [2,1,0])if(o.r[i])s=s.rotate(o.r[i],zero,axes[i])
 return s.translate(o.p)
}
function shape(o){
 let [x,y,z]=o.d,s
 const cylinder=(r,h,base=-h/2)=>R.makeCylinder(r,h,[0,0,base])
 function ratio(base){
  const k=x/base[0]
  requireCAD(base.every((b,i)=>close(b*k,o.d[i])),o.name+' ist ungleichmäßig skaliert. Für exakte CAD-Operationen proportional skalieren.')
  return k
 }
 switch(o.type){
 case 'NURBS':return exactSurface(o.nurbs)
 case 'Quader':s=R.makeBox([-x/2,-y/2,-z/2],[x/2,y/2,z/2]);break
 case 'Zylinder':case 'Extrusion':
  s=R.basicFaceExtrusion(R.makeFace(profile(o.type==='Zylinder'?{...o,profile:'Kreis'}:o)),new R.Vector([0,0,z])).translateZ(-z/2);break
 case 'Kugel':ratio([1,1,1]);s=R.makeSphere(x/2);break
 case 'Base':
  s=R.drawRoundedRectangle(146,100,13).sketchOnPlane('XY',-7).extrude(14)
  for(let u of [-56,56])for(let v of [-33,33])s=s.cut(cylinder(7,18).translate([u,v,0]))
  s=s.cut(cylinder(16,18)).fillet(1,f=>f.parallelTo('XY')).scale(ratio([146,100,14]));break
 case 'Ear':
  s=R.draw([-28,-32]).lineTo([28,-32]).lineTo([28,4]).threePointsArcTo([-28,4],[0,32]).close().sketchOnPlane('XY',-9).extrude(18)
  s=s.cut(cylinder(12,22).translateY(4)).fillet(1,f=>f.parallelTo('XY')).rotate(90,zero,axes[0]).rotate(90,zero,axes[2]).scale(ratio([18,56,64]));break
 case 'Ring':s=cylinder(18,6).cut(cylinder(12,8)).fillet(.5).scale(ratio([36,36,6]));break
 case 'CAD':s=R.deserializeShape(o.brep);let k=ratio(o.original);if(!close(k,1))s=s.scale(k);break
 default:throw Error(o.name+' ist kein exakter CAD-Körper. Für Netze 3DM oder STL nutzen.')
 }
 return position(s,o)
}
function result(s){
 let bounds=s.boundingBox.bounds
 let center=bounds[0].map((n,i)=>(n+bounds[1][i])/2)
 requireCAD(center.every(Number.isFinite),'Leeres Ergebnis')
 s=s.translate(center.map(x=>-x))
 const brep=s.serialize(),m=s.mesh({tolerance:.035,angularTolerance:.18})
 requireCAD(m.triangles.length,'Keine Fläche im Ergebnis')
 return {brep,center,vertices:m.vertices,triangles:m.triangles,normals:m.normals}
}
async function compute({action,objects,value,filter,file}){
 if(action==='Zeichnungsblatt'){
  const shapes=objects.map(shape)
  const assembly=shapes.length===1?shapes[0]:R.makeCompound(shapes)
  return [[0,0,1],[1,-1,1],[0,-1,0],[1,0,0]].map(direction=>{
   const {visible,hidden}=R.drawProjection(assembly,new R.ProjectionCamera(zero,direction))
   const box=visible.toSVGViewBox(0).split(/ +/).map(Number)
   requireCAD(box.every(Number.isFinite)&&box[2]>0&&box[3]>0,'Ansicht konnte nicht erzeugt werden.')
   return {box,visible:visible.toSVGPaths().flat(),hidden:hidden.toSVGPaths().flat()}
  })
 }
 if(action==='STEP öffnen')return result(await R.importSTEP(file))
 if(action==='Loft'){
  requireCAD(objects.length>=2,'Mindestens zwei Profile wählen')
  return result(R.loft(objects.map(o=>position(profile(o),o)),{}))
 }
 if(action==='Rotation'){
  const o=objects[0]
  return result(R.revolution(position(R.makeFace(profile(o)),o),zero,axes[filter],value))
 }
 if(action==='STEP')return R.exportSTEP(objects.map(o=>({shape:shape(o),name:o.name,color:o.color})))
 const s=shape(objects[0])
 if(action==='Abstand')return {distance:R.measureDistanceBetween(s,shape(objects[1]))}
 if(action==='Analyse'&&objects[0].nurbs)return {area:R.measureArea(s)}
 if(action==='Analyse')return {area:R.measureArea(s),volume:R.measureVolume(s),edges:s.edges.length,faces:s.faces.length}
 if(action==='Spiegeln')return result(s.mirror(axes[filter],zero))
 if(action==='Verrunden'||action==='Fase'){
  let fn=filter==='alle'?undefined:f=>filter.length===1?f.inDirection(axes[+filter]):f.parallelTo(filter)
  return result(action==='Fase'?s.chamfer(value,fn):s.fillet(value,fn))
 }
 let op={Differenz:'cut',Vereinigung:'fuse',Schnittmenge:'intersect'}[action]
 return result(s[op](shape(objects[1])))
}
export async function localCompute(payload){await ready;return compute(payload)}
if(typeof document==="undefined")self.onmessage=async({data})=>{
 try{await ready;self.postMessage({result:await compute(data)})}
 catch(e){self.postMessage({error:e.message||'Operation fehlgeschlagen. Abmessungen und Kanten prüfen.'})}
}

function exactSurface({points,u,v}){
 const oc=R.getOC(),owned=[]
 function hold(x){owned.push(x);return x}
 function knotData(k){
  let knots=[],counts=[]
  for(let x of k){
   if(knots.at(-1)===x)counts[counts.length-1]++
   else {knots.push(x);counts.push(1)}
  }
  let values=hold(new oc.NCollection_Array1_double(1,knots.length)),mult=hold(new oc.NCollection_Array1_int(1,knots.length))
  knots.forEach((x,i)=>{values.SetValue(i+1,x);mult.SetValue(i+1,counts[i])})
  return [values,mult]
 }
 try{
  const a=points.length,b=points[0].length
  const p=hold(new oc.NCollection_Array2_gp_Pnt(1,a,1,b)),weights=hold(new oc.NCollection_Array2_double(1,a,1,b))
  points.forEach((row,i)=>row.forEach(([x,y,z,w],j)=>{
   const q=new oc.gp_Pnt(x,y,z);p.SetValue(i+1,j+1,q);q.delete();weights.SetValue(i+1,j+1,w)
  }))
  const [ku,mu]=knotData(u),[kv,mv]=knotData(v)
  const surf=hold(new oc.Geom_BSplineSurface(p,weights,ku,kv,mu,mv,u.length-a-1,v.length-b-1,false,false))
  const maker=hold(new oc.BRepBuilderAPI_MakeFace(surf,1e-7))
  if(!maker.IsDone())throw Error('Fläche konnte nicht aufgebaut werden.')
  return new R.Face(maker.Face())
 }finally{for(let obj of owned.reverse())obj.delete()}
}
