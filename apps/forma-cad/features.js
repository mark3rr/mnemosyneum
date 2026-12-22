import {NURBSSurface} from 'three/addons/curves/NURBSSurface.js'
import {ParametricGeometry} from 'three/addons/geometries/ParametricGeometry.js'
const more=['Polylinie','Polygon','Spline','Bogen','Bemaßung']
const model=['Verrunden','Fase','Loft','Rotation','Spiegeln','Reihe','Kreisreihe','NURBS-Fläche','Flächenübergang','Kontrollpunkte','Knoten einfügen','Fläche teilen','Glätten','Analyse']
let worker,control=-1,handles=[],movingPoint=false
function ensure(ok,why){if(!ok)throw Error(why)}
function report(e){console.error(e);popup('<b>Hinweis</b><p>'+esc(e.message||'Die Operation konnte nicht ausgeführt werden.')+'</p>')}
function cad(payload){
 if(globalThis.formaAssets)return import(globalThis.formaAssets.kernel).then(module=>module.localCompute(payload))
 return new Promise((resolve,reject)=>{
  worker??=new Worker('./kernel.js',{type:'module'})
  worker.onmessage=({data})=>data.error?reject(Error(data.error)):resolve(data.result)
  worker.onerror=e=>{worker.terminate();worker=null;reject(Error(e.message||'Geometriekern konnte nicht geladen werden.'))}
  worker.postMessage(payload)
 })
}
async function busy(task){
 const dialog=$('busy');dialog.showModal()
 try{await task()}catch(e){report(e)}finally{dialog.close()}
}
function exactItem(res,name,l){
 const {center,brep,vertices,triangles,normals}=res
 const o=item('CAD',name,l,center,[],{brep,vertices,triangles,normals})
 o.d=size(geometry(o));o.original=o.d.slice()
 return o
}
function changeSelection(o,keep=false){
 save()
 if(!keep)data.items=data.items.filter((_,i)=>!sel.includes(i))
 sel=[data.items.push(o)-1];tool('Auswahl')
}
function kernelObject(i){
 let o=data.items[i]
 if(o.nurbs)return {...o,nurbs:paths(i).nurbs,color:data.layers[o.l].color}
 if(o.poly){
  const g=new T.BufferGeometry().setFromPoints(o.path.map(p=>new V(...p))).center(),b=size(g)
  const local=Array.from({length:o.path.length},(_,j)=>new V().fromBufferAttribute(g.attributes.position,j).multiply(new V(...b.map((n,k)=>n?o.d[k]/n:1))).toArray())
  return {...o,local}
 }
 return {...o,color:data.layers[o.l].color}
}
function operation(action,value,filter){
 return busy(async()=>{
  let objects=sel.map(kernelObject)
  let res=await cad({action,objects,value,filter})
  if(action==='Analyse'){
   if(objects[0].nurbs)return popup('<b>'+esc(objects[0].name)+'</b><p>Fläche · '+num(res.area)+' mm²</p>')
   popup('<b>'+esc(objects[0].name)+'</b><p>Volumen · '+num(res.volume)+' mm³<br>Oberfläche · '+num(res.area)+' mm²<br>'+res.faces+' Flächen · '+res.edges+' Kanten</p>');return
  }
  changeSelection(buildPart(res,action,objects,value,filter),['Loft','Rotation','Spiegeln'].includes(action))
 })
}
function form(title,fields,submit){
 const d=$('modal')
 d.innerHTML='<form><b>'+title+'</b>'+fields.map(([name,value,min,max],i)=>'<label><span>'+name+'</span>'+(Array.isArray(value)?'<select name="f'+i+'">'+value.map(([v,t])=>'<option value="'+v+'">'+t+'</option>').join('')+'</select>':'<input required type="number" step="any" name="f'+i+'" value="'+value+'" '+(min!=null?'min="'+min+'"':'')+(max!=null?' max="'+max+'"':'')+'>')+'</label>').join('')+'<div class="row"><button type=button id=cancel>Abbrechen</button><button class=primary>Übernehmen</button></div></form>'
 $('cancel').onclick=()=>d.close()
 d.firstChild.onsubmit=e=>{e.preventDefault();const values=[...new FormData(e.target).values()];d.close();try{submit(...values)}catch(err){report(err)}}
 d.showModal()
}
function modelTool(a){
 let o=data.items[sel[0]]
 if(a==='Flächenübergang')return blendTool()
 if(['Verrunden','Fase','Spiegeln'].includes(a)&&o?.nurbs)throw Error('Dieses Werkzeug ist für Volumenkörper vorgesehen.')
 if(a==='NURBS-Fläche'){
  ensure(!data.layers[active].lock&&!data.layers[active].hide,'Eine offene Ebene wählen.')
  return form(a,[['Breite (mm)',90,.01],['Tiefe (mm)',70,.01],['Wölbung (mm)',18]],(x,y,h)=>{
   const k=[0,0,0,0,1,1,1,1],points=Array.from({length:4},(_,i)=>Array.from({length:4},(_,j)=>[(i/3-.5)*x,(j/3-.5)*y,(i===1||i===2)&&(j===1||j===2)?h*16/9:0,1]))
   insert(nurbsItem({u:k,v:k,points},'Freiformfläche'));fit();tool('Kontrollpunkte')
  })
 }
 ensure(o,'Zuerst ein Objekt auswählen.')
 if(a==='Reihe'||a==='Kreisreihe'){
  let radial=a==='Kreisreihe'
  return form(a,[['Anzahl inkl. Original',4,2,200],...(radial?[['Winkel je Kopie (°)',90],['Zentrum X',0],['Zentrum Y',0]]:[['ΔX',30],['ΔY',0],['ΔZ',0]])],(n,x,y,z)=>{
   ensure(Number.isInteger(+n),'Die Anzahl muss ganzzahlig sein.')
   save();let ids=[]
   for(let j=1;j<n;j++)for(let i of sel){
    let q=structuredClone(data.items[i]),p=new V(...q.p)
    if(radial){
     const center=new V(+y,+z,0),rot=new T.Quaternion().setFromAxisAngle(new V(0,0,1),T.MathUtils.degToRad(j*x))
     p.sub(center).applyQuaternion(rot).add(center)
     q.r=new T.Euler().setFromQuaternion(rot.multiply(world.children[i].quaternion)).toArray().slice(0,3).map(T.MathUtils.radToDeg)
    }else p.add(new V(x*j,y*j,z*j))
    unbind(q,'p');if(radial)unbind(q,'r');q.p=p.toArray();q.name+=' '+(j+1);ids.push(data.items.push(q)-1)
   }
   sel=ids;tool('Auswahl');fit()
  })
 }
 if(a==='Loft')return operation(a)
 if(a==='Analyse'&&sel.length===2){
  ensure(sel.every(i=>!line(data.items[i])&&data.items[i].type!=='Netz'),'Zwei CAD-Körper oder NURBS-Flächen auswählen.')
  return busy(async()=>{
   let objects=sel.map(kernelObject)
   let answer=await cad({action:'Abstand',objects})
   popup('<b>Kleinster 3D-Abstand</b><p>'+objects.map(q=>esc(q.name)).join(' und ')+'</p><strong>'+num(answer.distance)+' mm</strong>')
  })
 }
 ensure(sel.length===1,'Ein einzelnes Objekt auswählen.')
 if(a==='Kontrollpunkte'){
  ensure(o.nurbs,'Eine NURBS-Fläche wählen.')
  control=0;return tool(a)
 }
 if(a==='Analyse'){
  ensure(!o.wire,'Für eine reine Kantendarstellung ist keine Volumenanalyse verfügbar.')
  if(line(o)){
   const points=paths(sel[0]).path
   let length=points.slice(1).reduce((sum,p,i)=>sum+new V(...p).distanceTo(new V(...points[i])),0)
   if(o.type==='Kreis'&&o.d[0]===o.d[1])length=Math.PI*o.d[0]
   return popup('<b>'+esc(o.name)+'</b><p>'+(o.type==='Punkt'?'Position · '+o.p.map(num).join(' / '):'Länge · '+num(length))+' mm</p>')
  }
  return operation(a)
 }
 const axis=[['0','X'],['1','Y'],['2','Z']]
 if(a==='Spiegeln')return form(a,[['Spiegelebene',[['0','YZ'],['1','XZ'],['2','XY']]]],k=>operation(a,0,k))
 if(a==='Rotation')return form(a,[['Weltachse',axis],['Winkel (°)',360,.001,360]],(k,v)=>operation(a,+v,k))
 return form(a,[[a==='Fase'?'Breite (mm)':'Radius (mm)',2,.001],['Kanten',[['alle','Alle'],...axis.map(([i,x])=>[i,'Parallel zu '+x]),...['XY','XZ','YZ'].map(k=>[k,'Parallel zu '+k])]]],(v,k)=>operation(a,+v,k))
}
function nurbsGeometry(n){
 let {points,u,v}=n
 let a=u.length-points.length-1,b=v.length-points[0].length-1
 let s=new NURBSSurface(a,b,u,v,points.map(col=>col.map(p=>new T.Vector4(...p))))
 const domain=(k,d,t)=>(k[d]+t*(k[k.length-d-1]-k[d])-k[0])/(k.at(-1)-k[0])
 return new ParametricGeometry((x,y,target)=>s.getPoint(domain(u,a,x),domain(v,b,y),target),48,48)
}
function nurbsItem(n,name){
 let g=nurbsGeometry(n),d=size(g),p=g.boundingBox.getCenter(new V()).toArray()
 for(let col of n.points)for(let cp of col)for(let i=0;i<3;i++)cp[i]-=p[i]
 return item('NURBS',name,active,p,d,{nurbs:n})
}
function controls(){
 handles=[]
 if(mode!=='Kontrollpunkte'||sel.length!==1)return
 const m=world.children[sel[0]],n=data.items[sel[0]].nurbs
 if(!n)return
 let rows=n.points,cols=rows[0].map((_,j)=>rows.map(row=>row[j]))
 for(let row of [...rows,...cols]){
  let wire=new T.Line(new T.BufferGeometry().setFromPoints(row.map(p=>new V(...p))),new T.LineBasicMaterial({color:0x26499c,depthTest:false}))
  wire.renderOrder=5;m.add(wire)
 }
 control=Math.min(Math.max(0,control),rows.flat().length-1)
 rows.flat().forEach((p,i)=>{
  let h=new T.Mesh(new T.SphereGeometry(1.25,12,10),new T.MeshBasicMaterial({color:i===control?0xfd3650:0x1b50c6,depthTest:false}))
  h.renderOrder=6;h.position.fromArray(p);h.userData.point=i;m.add(h);handles.push(h)
 })
 gizmo.setMode('translate');gizmo.attach(handles[control])
}
function updateCP(p){
 let o=data.items[sel[0]],cp=o.nurbs.points.flat()[control],m=world.children[sel[0]]
 cp.splice(0,p.length,...p)
 let g=nurbsGeometry(o.nurbs)
 o.d=size(g).map((x,i)=>x*m.scale.getComponent(i))
}
function pointProps(o){
 let cp=o.nurbs.points.flat()[control]
 return '<div class="cp"><b>Kontrollpunkt '+(control+1)+'</b>'+cp.map((x,i)=>'<label><span>'+['X','Y','Z','Gewicht'][i]+'</span><input type=number step=any data-cp="'+i+'" value="'+num(x)+'"></label>').join('')+btn('Auswahl','','Fertig')+'</div>'
}
function curve(path,name,closed=false){
 let g=new T.BufferGeometry().setFromPoints(path.map(p=>new V(...p))),d=size(g)
 return item('Linie',name,active,g.boundingBox.getCenter(new V()).toArray(),d,{path,closed,poly:true})
}
function finishCurve(){
 let ps=points.slice()
 if(mode==='Bogen'){
  ensure(ps.length===3,'Drei Punkte für den Bogen setzen.')
  let [a,b,c]=ps,u=b.clone().sub(a),v=c.clone().sub(a),det=2*(u.x*v.y-v.x*u.y)
  ensure(Math.abs(det)>1e-8,'Die Punkte liegen auf einer Geraden.')
  let center=new V((v.y*u.lengthSq()-u.y*v.lengthSq())/det,(u.x*v.lengthSq()-v.x*u.lengthSq())/det,0).add(a)
  let r=center.distanceTo(a),t=p=>Math.atan2(p.y-center.y,p.x-center.x)
  ps=new T.ArcCurve(center.x,center.y,r,t(a),t(c),det<0).getPoints(96).map(p=>new V(p.x,p.y,0))
 }else{
  ensure(ps.length>=(mode==='Polygon'?3:2),'Weitere Punkte setzen.')
  if(mode==='Polygon'&&!ps[0].equals(ps.at(-1)))ps.push(ps[0])
  if(mode==='Spline')ps=new T.CatmullRomCurve3(ps).getPoints(ps.length*24)
 }
 insertDrawing(curve(ps.map(p=>p.toArray()),mode,mode==='Polygon'))
}
function dimension(m,o){
 let c=document.createElement('canvas');c.width=384;c.height=76
 let ctx=c.getContext('2d');ctx.fillStyle='#153970';ctx.fillRect(0,0,384,76);ctx.fillStyle='white';ctx.font='bold 40px Arial';ctx.textAlign='center'
 ctx.fillText(num(Math.hypot(...o.d))+' mm',192,53,360)
 let sp=new T.Sprite(new T.SpriteMaterial({map:new T.CanvasTexture(c),depthTest:false}))
 sp.scale.set(29,5.75,1);sp.renderOrder=8;m.add(sp)
}
function paths(i){
 const m=world.children[i],o=data.items[i];m.updateMatrixWorld()
 let name=o.name
 if(o.nurbs){
  let n=structuredClone(o.nurbs)
  for(let col of n.points)for(let p of col)p.splice(0,3,...new V(...p).applyMatrix4(m.matrixWorld).toArray())
  return {name,nurbs:n}
 }
 if(line(o)){
  let a=m.geometry.attributes.position
  return {name,path:Array.from({length:a.count},(_,j)=>new V().fromBufferAttribute(a,j).applyMatrix4(m.matrixWorld).toArray())}
 }
 let g=m.geometry.index?m.geometry.toNonIndexed():m.geometry.clone()
 return {name,xyz:g.applyMatrix4(m.matrixWorld).attributes.position.array}
}
async function exportFile(a){
 let ids=world.children.flatMap((m,i)=>m.visible?[i]:[])
 ensure(ids.length,'Keine sichtbaren Objekte.')
 if(a==='STEP'){
  let objects=ids.filter(i=>!line(data.items[i])).map(kernelObject)
  ensure(objects.length,'Keine sichtbaren CAD-Körper.')
  let res=await cad({action:'STEP',objects});download(res,'.step');msg(objects.length+' Körper als STEP exportiert');return
 }
 let api=await import(globalThis.formaAssets?.exchange||'./exchange.js')
 if(a==='3DM')download(await api.writeRhino(ids.map(rhinoObject)),'.3dm')
 else{
  let curves=ids.filter(i=>line(data.items[i])&&!data.items[i].wire&&data.items[i].type!=='Punkt').map(paths)
  ensure(curves.length,'DXF exportiert sichtbare Kurven. Zuerst eine Skizze erstellen.')
  download(api.writeDXF(curves),'.dxf')
 }
}
async function importFile(f){
 if(/\.st(e)?p$/i.test(f.name)){
  insert(exactItem(await cad({action:'STEP öffnen',file:f}),f.name,active));fit();return
 }
 let api=await import(globalThis.formaAssets?.exchange||'./exchange.js')
 let {items,skipped,summary}=/\.3dm$/i.test(f.name)?await api.readRhino(f):await api.readDrawing(f,/\.dwg$/i.test(f.name))
 let added=[],layers=structuredClone(data.layers)
 for(let a of items){
  try{
   if(a.point)added.push(item('Punkt',a.name,active,a.point,[0,0,0]))
   else if(a.wire){let q=curve(a.wire,a.name);q.wire=true;q.poly=false;added.push(q)}
   else if(a.primitive){let part=primitivePart(a);ensure(part,'Kein Quader');added.push(part)}
   else if(a.nurbs)added.push(nurbsItem(a.nurbs,a.name))
   else if(a.xyz){
    let g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(a.xyz,3));added.push(net(g,a.name,active))
   }else{
    let q=curve(a.path,a.name,new V(...a.path[0]).distanceTo(new V(...a.path.at(-1)))<1e-6)
    if(a.circle){q.type='Kreis';q.poly=false}
    added.push(q)
   }
   const part=added.at(-1)
   if(a.source)part.rhino={origin:part.p.slice(),scale:a.scale,source:a.source}
   if(a.layer){
    let idx=layers.findIndex(l=>l.name===a.layer.name&&!!l.lock===!!a.layer.lock&&!!l.hide===!!a.layer.hide&&l.color===a.layer.color)
    if(idx<0)idx=layers.push(a.layer)-1
    part.l=idx
   }
  }catch{skipped++}
 }
 ensure(added.length,'Keine unterstützte Geometrie gefunden. Übersprungen: '+skipped)
 save();data.layers=layers;sel=[];for(let q of added)data.items.push(q)
 tool('Auswahl');fit();popup('<b>Import abgeschlossen</b><p>'+added.length+' Objekte eingefügt · '+skipped+' übersprungen</p>'+(summary?'<p>'+summary.blocks+' Blöcke in Einzelobjekte aufgelöst · '+summary.wires+' Körper als Kantendarstellung. Für diese Körper bleibt die Rhino-Geometrie beim 3DM-Export erhalten.</p>':'')+'<p>Kurven können als Linienzüge vorliegen. Prüfe Maßstab und Einheiten vor der Fertigung.</p>')
}
let planeName='XY',level=0,step=10
const toWorld=v=>v.clone().applyQuaternion(grid.quaternion).add(grid.position)
const fromWorld=v=>v.clone().sub(grid.position).applyQuaternion(grid.quaternion.clone().invert())
function plane(name,offset=0){
 planeName=name;level=offset
 grid.rotation.set(...({XY:[0,0,0],XZ:[Math.PI/2,0,0],YZ:[0,Math.PI/2,Math.PI/2]}[name]))
 grid.position.set(0,0,level).applyQuaternion(grid.quaternion)
 dirty=true
}
function insertDrawing(o){
 o.p=toWorld(new V(...o.p)).toArray()
 o.r=grid.rotation.toArray().slice(0,3).map(T.MathUtils.radToDeg)
 insert(o)
}
function settings(){
 let planes=[planeName,...['XY','XZ','YZ'].filter(k=>k!==planeName)].map(k=>[k,k])
 form('Konstruktion',[['Arbeitsebene',planes],['Versatz normal (mm)',level],['Raster (mm)',step,.01,10000]],(k,z,h)=>{
  step=+h;grid.scale.setScalar(step/10);plane(k,+z);tool('Auswahl')
 })
}
function drawMark(v){
 const el=$('mark')
 if(!v||!drawTools.includes(mode)){el.hidden=true;return}
 const p=toWorld(v).project(camera)
 el.hidden=false;el.style.left=((p.x+1)*(multi?25:50)+(multi?currentPane%2*50:0))+'%';el.style.top=((1-p.y)*(multi?25:50)+(multi?Math.floor(currentPane/2)*50:0))+'%'
}
function projectStore(){
 return new Promise((ok,no)=>{
  const request=indexedDB.open('forma-projects',1)
  request.onupgradeneeded=()=>request.result.createObjectStore('projects')
  request.onerror=()=>no(request.error)
  request.onsuccess=()=>ok(request.result)
 })
}
let db
async function restore(){
 try{
  db=await projectStore()
  let saved=await new Promise((resolve,reject)=>{
   let r=db.transaction('projects').objectStore('projects').get('current')
   r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error)
  })
  if(saved){data=saved;return}
 }catch{}
 try{data=JSON.parse(localStorage.getItem('forma-v1'))||data}catch{}
}
function autosave(){
 const warn=()=>msg('Lokales Speichern fehlgeschlagen · bitte ⌘S nutzen')
 try{
  if(!db){localStorage.setItem('forma-v1',JSON.stringify(data));return}
  let tx=db.transaction('projects','readwrite')
  tx.onabort=warn;tx.objectStore('projects').put(data,'current')
 }catch{warn()}
}
