import * as T from 'three'
import {OrbitControls} from 'three/addons/controls/OrbitControls.js'
import {TransformControls} from 'three/addons/controls/TransformControls.js'
import {STLExporter} from 'three/addons/exporters/STLExporter.js'
import {STLLoader} from 'three/addons/loaders/STLLoader.js'
import {CSG} from 'three-csg-ts'
import {icons,createElement} from 'lucide'
const $=id=>document.getElementById(id),icon=k=>createElement(icons[k]).outerHTML,esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;')
const V=T.Vector3,scene=new T.Scene(),camera=new T.OrthographicCamera(-120,120,100,-100,.01,50000),renderer=new T.WebGLRenderer({antialias:true,alpha:true}),canvas=renderer.domElement,view=$('view')
view.prepend(canvas);renderer.setPixelRatio(Math.min(devicePixelRatio,2))
camera.up.set(0,0,1)
// PANES
const orbit=new OrbitControls(camera,panes[1]),gizmo=new TransformControls(camera,panes[1]),world=new T.Group()
scene.add(world,gizmo.getHelper(),new T.HemisphereLight(0xffffff,0x939eb8,1.65))
for(let [x,y,z,p] of [[-4,-6,9,2.1],[4,3,7,1.3],[1,4,0,.6]]){
 let l=new T.DirectionalLight(0xffffff,p);l.position.set(x,y,z);scene.add(l)
}
let grid=new T.Group()
for(let i=-100;i<=100;i++)for(let j of [0,1]){
 let a=new V(-1000,i*10,0),b=new V(1000,i*10,0)
 if(j){a.set(i*10,-1000,0);b.set(i*10,1000,0)}
 grid.add(new T.Line(new T.BufferGeometry().setFromPoints([a,b]),new T.LineBasicMaterial({color:i?0x8190a7:j?0x23a676:0xe2565a,transparent:true,opacity:i?i%5?.21:.36:.8})))
}
scene.add(grid)
let data,sel=[],past=[],future=[],mode='Auswahl',points=[],style='Schattiert',angle='3D-Ansicht',snap=true,ortho=false,osnap=false,active=0,preview,dirty=true
const colors=['#527edf','#a3b4cf','#f29846','#38aa92','#a180e5']
const item=(type,name,l,p,d,extra={})=>({type,name,l,p,d,r:[0,0,0],...extra})
function demo(){
 data={name:'Gelenkhalter',layers:['Gehäuse','Achse','Distanzringe','Skizzen'].map((name,i)=>({name,color:colors[i]})),items:[
 item('Base','Grundplatte',0,[0,0,7],[146,100,14]),
 ...[-1,1].map((s,i)=>item('Ear','Lagerbock 0'+(i+1),0,[s*34,0,46],[18,56,64])),
 item('Zylinder','Steckachse',1,[0,0,50],[24,24,112],{r:[0,90,0]}),
 ...[-1,1].map((s,i)=>item('Ring','Distanzring 0'+(i+1),2,[s*46,0,50],[36,36,6],{r:[0,90,0]}))]}
}
function extrude(s,h,b=.0){
 let g=new T.ExtrudeGeometry(s,{depth:h-2*b,bevelEnabled:!!b,bevelSize:b,bevelThickness:b,bevelSegments:3,curveSegments:40})
 return g.center()
}
function hole(s,x,y,r){let q=new T.Path();q.absarc(x,y,r,0,2*Math.PI,false);s.holes.push(q)}
function geometry(o){
 let s=new T.Shape(),g
 switch(o.type){
 case 'NURBS':return nurbsGeometry(o.nurbs)
 case 'CAD':
 g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(o.vertices,3));g.setIndex(o.triangles)
 if(o.normals?.length===o.vertices.length)g.setAttribute('normal',new T.Float32BufferAttribute(o.normals,3));else g.computeVertexNormals()
 return g
 case 'Base':
 s.moveTo(-60,-49);s.lineTo(60,-49);s.absarc(60,-37,12,-Math.PI/2,0);s.absarc(60,37,12,0,Math.PI/2);s.absarc(-60,37,12,Math.PI/2,Math.PI);s.absarc(-60,-37,12,Math.PI,1.5*Math.PI)
 for(let x of [-56,56])for(let y of [-33,33])hole(s,x,y,8)
 hole(s,0,0,17);return extrude(s,14,1)
 case 'Ear':
 s.moveTo(-27,-31);s.lineTo(27,-31);s.lineTo(27,4);s.absarc(0,4,27,0,Math.PI);s.closePath();hole(s,0,4,13)
 return extrude(s,18,1).rotateX(Math.PI/2).rotateZ(Math.PI/2)
 case 'Ring':s.absarc(0,0,17.5,0,Math.PI*2);hole(s,0,0,12.5);return extrude(s,6,.5)
 case 'Zylinder':return new T.CylinderGeometry(.5,.5,1,80).rotateX(Math.PI/2)
 case 'Kugel':return new T.SphereGeometry(.5,64,40)
 case 'Punkt':return new T.BufferGeometry().setFromPoints([new V()])
 case 'Netz':g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(o.xyz,3));g.computeVertexNormals();return g.center()
 case 'Linie':case 'Rechteck':case 'Kreis':case 'Extrusion':
 let ps=o.path.map(a=>new V(...a))
 return o.type==='Extrusion'?extrude(new T.Shape(ps.map(v=>new T.Vector2(v.x,v.y))),1):new T.BufferGeometry().setFromPoints(ps).center()
 default:return new T.BoxGeometry()
 }
}
function size(g){g.computeBoundingBox();return g.boundingBox.getSize(new V()).toArray()}
const line=o=>['Punkt','Linie','Kreis','Rechteck'].includes(o.type)
function make(o,i){
 let g=geometry(o),selected=sel.includes(i),color=selected?'#ff9637':data.layers[o.l].color
 let mesh=o.type==='Punkt'?new T.Points(g,new T.PointsMaterial({color,size:7,sizeAttenuation:false})):line(o)?new (o.wire?T.LineSegments:T.Line)(g,new T.LineBasicMaterial({color})):new T.Mesh(g,new T.MeshStandardMaterial({color,roughness:.48,metalness:.18,polygonOffset:true,polygonOffsetFactor:1,polygonOffsetUnits:1,wireframe:style==='Drahtmodell',transparent:style==='Röntgen',opacity:style==='Röntgen'?.42:1,side:T.DoubleSide}))
 if(!line(o)&&style!=='Glatt')mesh.add(new T.LineSegments(new T.EdgesGeometry(g,25),new T.LineBasicMaterial({color:selected?0xa64a09:0x172b50,transparent:true,opacity:.88})))
 mesh.userData={i,base:size(g)};mesh.position.fromArray(o.p);mesh.rotation.set(...o.r.map(T.MathUtils.degToRad));mesh.scale.fromArray(mesh.userData.base.map((n,j)=>n?o.d[j]/n:1));mesh.visible=!data.layers[o.l].hide
 if(o.dim)dimension(mesh,o);return mesh
}
function dispose(m){m.traverse(c=>{c.geometry?.dispose();c.material?.map?.dispose();c.material?.dispose()});m.removeFromParent()}
function draw(){
 gizmo.detach();[...world.children].forEach(dispose)
 data.items.forEach((o,i)=>world.add(make(o,i)))
 if(sel.length===1&&transform[mode]&&!(mode==='Skalieren'&&data.items[sel[0]].sketch)){gizmo.setMode(transform[mode]);gizmo.attach(world.children[sel[0]])}
 controls();dirty=true;ui()
 autosave()
}
function save(){past.push(JSON.stringify(data));while(past.length>1&&(past.length>50||past.reduce((a,x)=>a+x.length,0)>32000000))past.shift();future=[]}
function history(a,b){if(a.length){b.push(JSON.stringify(data));data=JSON.parse(a.pop());reset()}}
function reset(){sel=[];active=0;tool('Auswahl')}
function fit(){
 if(multi)return resetPanes()
 let b=new T.Box3()
 world.children.forEach(m=>{if(m.visible)b.expandByObject(m)})
 if(b.isEmpty())b.set(new V(-70,-50,0),new V(70,50,70))
 let center=b.getCenter(new V()),dir=camera.position.clone().sub(orbit.target).normalize()
 orbit.target.copy(center);camera.position.copy(center).addScaledVector(dir,3000)
 camera.zoom=200/(Math.max(1,b.getSize(new V()).length())*Math.max(1,view.clientHeight/view.clientWidth)*1.13)
 camera.updateProjectionMatrix();orbit.update();dirty=true
}
function look(a){
 if(multi){resetPanes(paneNames.indexOf(a));return}
 plane(({Vorne:'XZ',Rechts:'YZ'})[a]||'XY');points=[];if(preview){dispose(preview);preview=null};angle=a;camera.position.copy(orbit.target).add(new V(...({'Oben':[0,-.00001,1],'Vorne':[0,-1,0],'Rechts':[1,0,0]}[a]||[.95,-1.35,.93])))
 orbit.update();fit();ui()
}
function resize(){camera.right=100*view.clientWidth/view.clientHeight;camera.left=-camera.right;camera.updateProjectionMatrix();renderer.setSize(view.clientWidth,view.clientHeight);for(let state of states){state.camera.right=camera.right;state.camera.left=camera.left;state.camera.updateProjectionMatrix()}dirty=true}
new ResizeObserver(resize).observe(view)

orbit.addEventListener('change',()=>{dirty=true;drawMark(null)})
gizmo.addEventListener('change',()=>dirty=true)
gizmo.addEventListener('mouseDown',()=>{save();orbit.enabled=false})
gizmo.addEventListener('mouseUp',()=>{orbit.enabled=true;let m=gizmo.object,o=data.items[sel[0]];if(mode==='Kontrollpunkte'){updateCP(m.position.toArray());draw();return}let prior={p:o.p,d:o.d,r:o.r};o.p=m.position.toArray();o.r=m.rotation.toArray().slice(0,3).map(T.MathUtils.radToDeg);o.d=m.userData.base.map((n,i)=>n*Math.max(.001,m.scale.getComponent(i)));for(let k of Object.keys(o.bindings||{}))o[k[0]][k[1]]=prior[k[0]][k[1]];draw()})
function render(){requestAnimationFrame(render);if(!dirty)return;dirty=false
 renderPanes()
 $('axis').innerHTML=['X','Y','Z'].map((k,i)=>{
 let v=new V().setComponent(i,1).applyQuaternion(camera.quaternion.clone().invert()),x=v.x*34,y=-v.y*34,c=['#dd4d52','#159c69','#2863de'][i]
 return '<line x2="'+x+'" y2="'+y+'" stroke="'+c+'" stroke-width="2"/><circle cx="'+x+'" cy="'+y+'" r="9" fill="'+c+'"/><text x="'+x+'" y="'+(y+4)+'" fill="white" text-anchor="middle" font-size="11">'+k+'</text>'
 }).join('')
}
const transform={Verschieben:'translate',Drehen:'rotate',Skalieren:'scale'},drawTools=[...more,'Linie','Kreis','Rechteck','Quader','Zylinder','Kugel','Messen']
const buttons={Auswahl:'MousePointer2',Linie:'PenLine',Rechteck:'RectangleHorizontal',Kreis:'Circle',Quader:'Box',Zylinder:'Cylinder',Kugel:'Orbit',Extrudieren:'ArrowUpFromLine',Verschieben:'Move',Drehen:'RotateCw',Skalieren:'Scaling',Kopieren:'Copy',Boolean:'Blend',Messen:'Ruler',Löschen:'Trash2'}
const btn=(a,k='',label='',on=false)=>'<button data-a="'+a+'" title="'+a+'" class="'+(on?'on':'')+'">'+(k?icon(k):'')+label+'</button>'
const menu=(title,ls)=>'<details><summary>'+title+icon('ChevronDown')+'</summary><div>'+ls.map(a=>btn(a,'',a)).join('')+'</div></details>'
const num=n=>+n.toFixed(3)
function ui(){
 const back = hosted ? '<a href="/" aria-label="'+labelFor('Zurück zum Dashboard')+'" title="'+labelFor('Zurück zum Dashboard')+'">'+icon('ArrowLeft')+'</a>' : ''
 const slice = hosted ? btn('Slicer','Layers','Slicer') : ''
 $('head').innerHTML=back+'<svg style="width:32px;height:34px" viewBox="0 0 32 34"><path fill="#285de4" d="M1 9 16 1 31 9 16 17ZM1 12 15 20V34L1 26Z"/><path fill="#173fa4" d="M18 20 31 12V20L18 28Z"/></svg><b>Forma <span>CAD</span></b><i></i>'+menu('Datei',['Neu','Öffnen','Speichern','Zeichnungsblatt','Umbenennen','Beispiel',...(globalThis.formaAssets?[]:['Offline-Version'])])+menu('Bearbeiten',['Rückgängig','Wiederholen','Alles auswählen','Kopieren','Löschen'])+menu('Zeichnen',[...more,'Skizzenbedingungen'])+menu('Modell',['Parameter',...model])+menu('Ansicht',['3D-Ansicht','Oben','Vorne','Rechts','Vier Ansichten','Einpassen'])+'<div class="grow"></div>'+btn('Umbenennen','FileBox',esc(data.name))+'<div class="grow"></div>'+btn('Rückgängig','Undo2')+btn('Wiederholen','Redo2')+'<i></i>'+btn('Speichern','Save')+slice+menu(icon('Download')+'Exportieren',['Zeichnungsblatt','STEP','3DM','DXF','STL','Projektdatei'])
 $('head').lastChild.firstChild.className='primary'
 $('bar').innerHTML=Object.entries(buttons).map(([a,k],i)=>([1,4,8,13].includes(i)?'<i></i>':'')+btn(a,k,a,a===mode)).join('')
 $('views').innerHTML=menu(icon('Box')+angle,['3D-Ansicht','Oben','Vorne','Rechts'])
 $('cam').innerHTML=btn('Vier Ansichten','LayoutGrid','',multi)+btn('Einpassen','Scan')+btn('Startansicht','House')+btn('Vollbild','Maximize2')
 $('modes').innerHTML=btn('Schattiert','Box','',style==='Schattiert')+btn('Glatt','Circle','',style==='Glatt')+btn('Drahtmodell','Boxes','',style==='Drahtmodell')+btn('Röntgen','Layers','',style==='Röntgen')
 let o=sel.length===1&&data.items[sel[0]]
 $('panel').innerHTML='<h3>'+icon('Layers')+'Ebenen<div class="grow"></div>'+btn('Ebene hinzufügen','Plus')+'</h3><div id="layers">'+data.layers.map((l,i)=>'<div class="row '+(i===active?'on':'')+'">'+btn('eye'+i,l.hide?'EyeOff':'Eye')+'<input style="padding:0;border:none;width:17px;height:22px" type=color data-color="'+i+'" value="'+l.color+'"><button class="grow" data-a="layer'+i+'">'+esc(l.name)+'</button>'+btn('lock'+i,l.lock?'Lock':'LockOpen')+'</div>').join('')+'</div><h3>'+icon('Boxes')+'Objekte <small>'+data.items.length+'</small></h3><div id="tree">'+data.items.map((a,i)=>btn('pick'+i,line(a)?'Spline':a.type==='Zylinder'||a.type==='Ring'?'Cylinder':'Box','<span>'+esc(a.name)+'</span><div class="grow"></div><div class="chip" style="background:'+data.layers[a.l].color+'"></div>',sel.includes(i))).join('')+'</div><h3 style="border-top:1px solid #ddd">'+icon('SlidersHorizontal')+'Eigenschaften</h3><div id="props">'+(o?'<input data-name value="'+esc(o.name)+'"><label><span>Ebene</span><select data-l>'+data.layers.map((l,i)=>'<option value="'+i+'" '+(o.l===i?'selected':'')+'>'+esc(l.name)+'</option>').join('')+'</select></label>'+['p','d','r'].map((key,i)=>'<small>'+['Position · mm','Lokale Größe · mm','Rotation · °'][i]+'</small><label>'+o[key].map((n,j)=>'XYZ'[j]+'<input type=number step=any data-key="'+key+j+'" value="'+num(n)+'" '+(key==='d'&&!n?'disabled':'')+'>').join('')+'</label>').join(''):sel.length?sel.length+' Objekte ausgewählt':'<small>Kein Objekt ausgewählt</small><label><span>Einheit</span>Millimeter</label><label><span>Raster</span>'+step+' mm</label>')+'</div>'
 if(o){
  $('props').insertAdjacentHTML('beforeend',btn('Parameter','Variable','Parameter'+(bound(o)?' · aktiv':'')))
  for(const field of $('props').querySelectorAll('[data-key]')){
   const expr=o.bindings?.[field.dataset.key]
   if(expr){field.classList.add('on');field.title=expr+' · zum Ändern Parameter öffnen';field.readOnly=true;field.onclick=parameters}
  }
 }
 if(sketchable(o)){
  $('props').insertAdjacentHTML('afterbegin',btn('Skizzenbedingungen','DraftingCompass','Skizzenbedingungen'+(o.sketch?' · '+o.sketch.constraints.length:'')))
  if(o.sketch)for(let k of ['d0','d1']){let el=$('props').querySelector('[data-key="'+k+'"]');el.disabled=true;el.title='Über Skizzenbedingungen ändern'}
 }
 if(o&&(o.nurbs||line(o))&&!o.wire)$('props').insertAdjacentHTML('beforeend',btn('Analyse','Ruler','Analyse'))
 if(sel.length===2)$('props').insertAdjacentHTML('beforeend',btn('Analyse','Ruler','3D-Abstand'))
 if(o?.nurbs)$('props').insertAdjacentHTML('afterbegin','<small>'+o.nurbs.points.length+' × '+o.nurbs.points[0].length+' Kontrollpunkte</small>'+ (mode==='Kontrollpunkte'?pointProps(o):btn('Kontrollpunkte','Spline','Kontrollpunkte')))
 if(o&&!line(o)&&!o.nurbs&&o.type!=='Netz')$('props').insertAdjacentHTML('afterbegin','<div class="row">'+btn('Verrunden','','Verrunden')+btn('Fase','','Fase')+btn('Analyse','','Analyse')+'</div>')
 $('status').innerHTML='<span id="coords" style="font-family:monospace">X 0　 Y 0　 Z 0</span><div class="grow"></div>'+btn('Konstruktion','Axis3D',planeName+' · '+step+' mm')+btn('Raster','Grid3X3','Raster',grid.visible)+btn('Rasterfang','Magnet','Rasterfang',snap)+btn('Ortho','Axis3D','Ortho',ortho)+btn('Objektfang','Crosshair','Objektfang',osnap)+'<i></i>mm'
 $('help').innerHTML=icon('CircleHelp')
}
function msg(s){$('hint').textContent=s}
function tool(a){
 if(a==='Skalieren'&&sel.some(i=>data.items[i].sketch))return msg('Größe über Skizzenbedingungen ändern')
 if(drawTools.includes(a)&&a!=='Messen'&&(data.layers[active].hide||data.layers[active].lock))return msg('Bitte eine sichtbare, entsperrte Ebene aktivieren');drawMark(null);mode=a;points=[];if(preview){dispose(preview);preview=null}
 let drawing=drawTools.includes(a)
 orbit.mouseButtons.LEFT=drawing?null:T.MOUSE.ROTATE;orbit.mouseButtons.RIGHT=T.MOUSE.PAN
 paneLayout()
 msg(drawing?labelFor(a)+(english?' · Set first point (':' · Ersten Punkt setzen (')+planeName+')':labelFor(transform[a]?'Objekt wählen und Achse ziehen':'Ziehen zum Drehen · Rechts ziehen zum Verschieben'))
 draw()
}
function choose(i,multi){
 let l=data.layers[data.items[i].l]
 if(l.hide||l.lock)return msg('Ebene gesperrt oder ausgeblendet')
 sel=multi?sel.includes(i)?sel.filter(n=>n!==i):[...sel,i]:[i];draw()
}
function insert(o){save();sel=[data.items.push(o)-1];tool('Auswahl')}
function point(v,h){
 if(more.slice(0,4).includes(mode)){
  if(!points.at(-1)?.equals(v))points.push(v)
  if(mode==='Bogen'&&points.length===3){try{finishCurve()}catch(e){tool('Bogen');report(e)};return}
  return msg(mode+' · '+points.length+' Punkte · Enter zum Abschließen')
 }
 if(!drawTools.includes(mode))return;if(!points.length){points=[v];return msg(mode+' · Zweiten Punkt setzen')}
 let a=points[0],r=a.distanceTo(v),x=Math.abs(a.x-v.x),y=Math.abs(a.y-v.y),c=a.clone().lerp(v,.5),d=[x,y,0],path
 if(!r)return msg('Zwei unterschiedliche Punkte wählen')
 if(mode==='Bemaßung'){let q=curve([a.toArray(),v.toArray()],'Maß '+num(r)+' mm');q.dim=true;return insertDrawing(q)}
 if(mode==='Messen'){tool('Auswahl');return msg('Abstand '+num(r)+' mm')}
 if(['Quader','Rechteck'].includes(mode)&&!Math.min(x,y))return msg('Gegenüberliegende Ecke wählen')
 if(['Kreis','Zylinder','Kugel'].includes(mode)){c=a.clone();d=[2*r,2*r,0]}
 if(mode==='Linie')path=[a.toArray(),v.toArray()]
 if(mode==='Rechteck')path=[[0,0,0],[x,0,0],[x,y,0],[0,y,0],[0,0,0]]
 if(mode==='Kreis')path=Array.from({length:97},(_,i)=>[r*Math.cos(i*Math.PI/48),r*Math.sin(i*Math.PI/48),0])
 if(mode==='Kugel')d[2]=2*r
 if(['Quader','Zylinder'].includes(mode)){
 if(!h)return form(mode,[['Höhe in mm',20]],value=>{if(+value)point(v,+value);else msg('Höhe darf nicht 0 sein')})
 d[2]=Math.abs(h);c.z+=h/2
 }
 insertDrawing(item(mode,mode+' '+(data.items.length+1),active,c.toArray(),d,{path}))
}
const ray=new T.Raycaster();ray.params.Line.threshold=1
function cursor(e){
 let rect=panes[currentPane].getBoundingClientRect()
 ray.setFromCamera({x:2*(e.clientX-rect.x)/rect.width-1,y:1-2*(e.clientY-rect.y)/rect.height},camera)
 let v=ray.ray.intersectPlane(new T.Plane(new V(0,0,1).applyQuaternion(grid.quaternion),-level),new V())
 if(!v)return null
 v=fromWorld(v);v.z=0
 let unsnapped=v.clone();if(snap)v.divideScalar(step).round().multiplyScalar(step)
 if(osnap){
 let origin=unsnapped,near=12*200/camera.zoom/rect.height
 world.children.filter(m=>m.visible).forEach(m=>{
 let attr=m.geometry.attributes.position
 for(let i=-1;i<attr.count;i++){
 let p=i<0?m.position.clone():new V().fromBufferAttribute(attr,i).applyMatrix4(m.matrixWorld)
 p=fromWorld(p);p.z=0;let dist=origin.distanceTo(p);if(dist<near){near=dist;v=p}
 }
 })
 }
 if(ortho&&points.length&&['Linie','Messen'].includes(mode)){let a=points[0];if(Math.abs(v.x-a.x)>Math.abs(v.y-a.y))v.y=a.y;else v.x=a.x}
 return v
}
let down
for(const pane of panes){
pane.addEventListener('pointerdown',e=>{down=e.button===0&&!gizmo.axis?[e.clientX,e.clientY]:null})
pane.onpointerleave=()=>drawMark(null)
pane.onpointermove=e=>{
 if(pane!==panes[currentPane])return
 if(!multi&&e.buttons===1&&down&&!drawTools.includes(mode)&&Math.hypot(e.clientX-down[0],e.clientY-down[1])>5&&angle!=='3D-Ansicht'&&orbit.enabled){angle='3D-Ansicht';ui()}
 let v=cursor(e);if(!v)return
 drawMark(v);let w=toWorld(v);$('coords').textContent='X '+num(w.x)+'　 Y '+num(w.y)+'　 Z '+num(w.z)
 if(points.length){
 if(preview)dispose(preview)
 let a=points.at(-1),p=[...points,v]
 if(['Quader','Rechteck'].includes(mode))p=[a,new V(v.x,a.y,0),v,new V(a.x,v.y,0),a]
 if(['Kugel','Zylinder','Kreis'].includes(mode))p=Array.from({length:65},(_,i)=>a.clone().add(new V(Math.cos(i*Math.PI/32),Math.sin(i*Math.PI/32),0).multiplyScalar(a.distanceTo(v))))
 preview=new T.Line(new T.BufferGeometry().setFromPoints(p.map(toWorld)),new T.LineBasicMaterial({color:0x235cff,depthTest:false}));preview.renderOrder=10;scene.add(preview);dirty=true
 msg('ΔX '+num(v.x-a.x)+' · ΔY '+num(v.y-a.y)+' · Abstand '+num(a.distanceTo(v))+' mm')
 }
}
pane.onclick=e=>{
 if(!down||Math.hypot(e.clientX-down[0],e.clientY-down[1])>4)return
 let v=cursor(e)
 if(drawTools.includes(mode))return v?point(v):msg('Zum Zeichnen Ansicht Oben wählen')
 if(handles.length){
  let h=ray.intersectObjects(handles,false)[0]
  if(h){control=h.object.userData.point;draw();return}
  tool('Auswahl')
 }
 let hit=ray.intersectObjects(world.children.filter(m=>m.visible&&!data.layers[data.items[m.userData.i].l].lock),false)[0]
 if(hit)choose(hit.object.userData.i,e.shiftKey);else{sel=[];draw()}
}
}
function download(body,ext){
 let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([body]));a.download=data.name+ext;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
}
function net(g,name,l){
 if(g.index)g=g.toNonIndexed()
 let box=size(g),p=g.boundingBox.getCenter(new V()).toArray()
 if(!g.attributes.position.count||!box.every(Number.isFinite))throw Error('Leeres Ergebnis')
 return item('Netz',name,l,p,box,{xyz:Array.from(g.center().attributes.position.array)})
}
function popup(html){$('modal').innerHTML=html+'<br><form method=dialog><button class="primary">Schließen</button></form>';$('modal').showModal()}
function run(a,shift=false){
 if(['Knoten einfügen','Fläche teilen','Glätten'].includes(a)){try{return surfaceTool(a)}catch(e){return report(e)}}
 if(a==='Zeichnungsblatt')return sheet()
 if(a==='Skizzenbedingungen'){try{return sketchDialog()}catch(e){return report(e)}}
 if(a==='Parameter')return parameters()
 if(a==='Konstruktion')return settings()
 if(more.includes(a))return tool(a)
 if(model.includes(a)){try{return modelTool(a)}catch(e){return report(e)}}
 if(['STEP','DXF','3DM'].includes(a))return busy(()=>exportFile(a))
 let o=data.items[sel[0]],s
 if(Object.hasOwn(buttons,a)&&(['Auswahl',...drawTools].includes(a)||transform[a]))return tool(a)
 let m=a.match(/^(pick|layer|lock|eye)(\d+)$/)
 if(m){
 let i=+m[2],l=data.layers[i]
 if(m[1]==='pick')return choose(i,shift)
 if(m[1]==='layer'){if(active===i){s=prompt('Ebenenname',l.name);if(s){save();l.name=s}}active=i}
 else{save();if(m[1]==='eye')l.hide=!l.hide;else l.lock=!l.lock;sel=sel.filter(j=>data.items[j].l!==i)}
 return draw()
 }
 switch(a){
 case 'Neu':case 'Beispiel':save();demo();if(a==='Neu'){data.name='Unbenannt';data.items=[];data.layers=[{name:'Standard',color:colors[0]}]}reset();return look('3D-Ansicht')
 case 'Speichern':case 'Projektdatei':return download(JSON.stringify(data),'.forma')
 case 'Offline-Version':{let link=document.createElement('a');link.href='./Forma-Offline.zip';link.download='Forma-Offline.zip';link.click();return}
 case 'Öffnen':return $('file').click()
 case 'Slicer':
 case 'STL':{
 let g=new T.Group();world.children.forEach((m,i)=>{if(m.visible&&!line(data.items[i]))g.add(m.clone(false))})
 if(!g.children.length)return msg(labelFor('Keine sichtbaren Körper'))
 g.updateMatrixWorld()
 const bytes = new STLExporter().parse(g,{binary:true})
 if(a==='Slicer')return transferSTL(bytes)
 return download(bytes,'.stl')}
 case 'Umbenennen':s=prompt('Projektname',data.name);if(s){save();data.name=s}break
 case 'Ebene hinzufügen':s=prompt('Neue Ebene','Ebene '+(data.layers.length+1));if(s){save();active=data.layers.push({name:s,color:colors[data.layers.length%5]})-1}break
 case 'Rückgängig':return history(past,future)
 case 'Wiederholen':return history(future,past)
 case 'Alles auswählen':sel=data.items.map((o,i)=>i).filter(i=>{let l=data.layers[data.items[i].l];return !l.hide&&!l.lock});break
 case 'Startansicht':return look('3D-Ansicht')
 case '3D-Ansicht':case 'Oben':case 'Vorne':case 'Rechts':return look(a)
 case 'Vier Ansichten':return togglePanes(!multi)
 case 'Einpassen':return fit()
 case 'Vollbild':return document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen().catch(()=>msg('Vollbild im Browser aktivieren'))
 case 'Glatt':case 'Drahtmodell':case 'Schattiert':case 'Röntgen':style=a;break
 case 'Raster':grid.visible=!grid.visible;break
 case 'Rasterfang':snap=!snap;break
 case 'Ortho':ortho=!ortho;break
 case 'Objektfang':osnap=!osnap;break
 case 'Löschen':if(!o)return;save();data.items=data.items.filter((_,i)=>!sel.includes(i));sel=[];break
 case 'Kopieren':if(!o)return msg('Erst Objekt wählen');save();sel=sel.map(i=>{let q=structuredClone(data.items[i]);q.name+=' Kopie';unbind(q,'p');q.p[0]+=20;return data.items.push(q)-1});return tool('Verschieben')
 case 'Extrudieren':
 if(sel.length!==1||!line(o)||(!['Kreis','Rechteck'].includes(o.type)&&!(o.closed&&o.d[2]===0)))return msg('Ein geschlossenes, ebenes Profil auswählen')
 return form('Extrudieren',[['Höhe in mm',20]],value=>{
 s=+value;if(!s)return msg('Höhe darf nicht 0 sein')
 save();o.profile=o.type;o.type='Extrusion';o.name='Extrusion';o.d[2]=Math.abs(s);o.p=new V(...o.p).add(new V(0,0,s/2).applyQuaternion(world.children[sel[0]].quaternion)).toArray();tool('Auswahl')})
 case 'Boolean':
 if(sel.length!==2||sel.some(i=>line(data.items[i])||data.items[i].nurbs))return msg('Zwei Körper mit Umschalttaste auswählen')
 return popup('<b>Boolesche Operation</b><p>Erster Körper – '+esc(o.name)+'</p>'+['Differenz','Vereinigung','Schnittmenge'].map(k=>btn(k,'Blend',k)).join(''))
 case 'Differenz':case 'Vereinigung':case 'Schnittmenge':{
 $('modal').close()
 if(!sel.some(i=>['Netz','NURBS'].includes(data.items[i].type)))return operation(a)
 try{
 let [u,v]=sel.map(i=>{let m=world.children[i].clone(false);m.updateMatrix();return m})
 let res=CSG[{Differenz:'subtract',Vereinigung:'union',Schnittmenge:'intersect'}[a]](u,v)
 res.updateMatrix();let n=net(res.geometry.applyMatrix4(res.matrix),a,o.l)
 save();data.items=data.items.filter((_,i)=>!sel.includes(i));sel=[data.items.push(n)-1]
 }catch{msg('Kein gültiger Ergebniskörper')}break}
 default:return msg('Unbekannter Befehl · Hilfe mit ?')
 }
 draw()
}
$('help').onclick=()=>popup('<b>Forma CAD · Kurzhilfe</b><p>F4 oder das Vierer-Symbol schaltet die vier Ansichten ein und aus. Ein Klick auf den Titel vergrößert ein Fenster. In 3D dreht Ziehen mit links die Ansicht. Rechts ziehen verschiebt sie. Mit zwei Fingern scrollen zoomt. Umschalt-Klick wählt mehrere Teile. Esc bricht ab.</p><p>Die Ansichten Oben, Vorne und Rechts wählen XY, XZ und YZ. Unten im Fenster stellst du die Arbeitsebene, ihren Versatz und das Raster ein. Koordinaten beziehen sich auf die Arbeitsebene. Setze zwei Punkte per Klick oder gib je Punkt X Y in mm ein. Objektfang nutzt projizierte Netzpunkte. Maße und Position bearbeitest du rechts.</p><p>Zeichnen → Skizzenbedingungen verknüpft Punkte und Kanten. Modell → Parameter verknüpft Maße mit Formeln. Mit zwei gewählten CAD-Körpern zeigt Analyse den kleinsten 3D-Abstand. Datei → Zeichnungsblatt erzeugt Ansichten der ausgewählten CAD-Körper oder aller sichtbaren Körper.</p><p>Beispiele für die Befehlszeile mit Dezimalpunkt</p><code>Box 0 0 60 40 20<br>Circle 10 5 15<br>Cylinder 0 0 12 30<br>Line 0 0 50 20<br>Move 10 0 5</code><p>Box nutzt Eckpunkt und Größe, Circle und Cylinder den Mittelpunkt und Radius. Move verschiebt die Auswahl relativ. Mit ⌘S sicherst du eine Projektdatei. Datei → Offline-Version lädt das Programm als ZIP. Entpacke die Datei und öffne Start.html. Unter Zeichnen schließt Enter den Linienzug ab. Für Loft mehrere geschlossene Profile in Reihenfolge auswählen. Rotation dreht ein Profil um eine Weltachse. Unter Modell → NURBS-Fläche kannst du Kontrollpunkte ziehen und gewichten.</p><p>Datei → Öffnen lädt STEP, STL, 3DM, DXF und DWG. DWG und DXF übernehmen einfache Zeichnungselemente. STEP exportiert sichtbare CAD-Körper. 3DM speichert Quader, runde Zylinder und Kugeln als Rhino-Körper sowie freie NURBS-Flächen. Andere Körper können als Netz vorliegen. DXF exportiert Kurven als Linien. STL-Export enthält alle sichtbaren Körper.</p><a href="Anleitung.txt" target="_blank">Anleitung</a> · <a href="Lizenzen.txt" target="_blank">Lizenzen</a>')
document.addEventListener('click',e=>{
 let b=e.target.closest('[data-a]')
 document.querySelectorAll('details').forEach(d=>{if(b||!d.contains(e.target))d.open=false})
 if(b)run(b.dataset.a,e.shiftKey)
})
$('panel').onchange=e=>{
 let t=e.target,k=t.dataset,o=data.items[sel[0]]
 if(k.cp!=null){
  if(!t.value||(+k.cp===3&&+t.value<=0))return ui()
  save();let cp=o.nurbs.points.flat()[control].slice();cp[+k.cp]=+t.value;updateCP(cp);draw();return
 }
 save()
 if(k.color!=null)data.layers[k.color].color=t.value
 else if(k.name!=null)o.name=t.value
 else if(k.l!=null){o.l=+t.value;sel=[]}
 else if(k.key&&t.value&&(k.key[0]!=='d'||+t.value>0))o[k.key[0]][k.key[1]]=+t.value
 draw()
}
$('file').onchange=async e=>{
 let f=e.target.files[0];if(!f)return
 e.target.value=''
 let old=data
 try{
 if(/\.(step|stp|3dm|dwg|dxf)$/i.test(f.name))return busy(()=>importFile(f))
 if(/\.stl$/i.test(f.name))insert(net(new STLLoader().parse(await f.arrayBuffer()),f.name,active))
 else{
 let d=JSON.parse(await f.text())
 if(!Array.isArray(d.layers)||!d.layers.length||!d.layers.every(l=>/^#[0-9a-f]{6}$/i.test(l.color))||!d.items.every(o=>d.layers[o.l]&&[o.p,o.r,o.d].every(a=>a.length===3&&a.every(Number.isFinite))))throw Error()
 save();data=d;reset()
 }
 fit()
 }catch{data=old;reset();msg('Datei konnte nicht geladen werden')}
}
$('cmd').onkeydown=e=>{
 if(e.key!=='Enter')return
 e.preventDefault();e.stopPropagation();if(!e.target.value.trim()&&points.length&&more.slice(0,4).includes(mode)){e.target.blur();try{finishCurve()}catch(err){msg(err.message)}return}
 let a=e.target.value.trim().toLowerCase().replace(/^_/,'').split(/[ ,]+/),key=a[0],n=a.slice(1).map(Number)
 e.target.value='';e.target.blur()
 if(drawTools.includes(mode)&&a.length===2&&a.every(x=>Number.isFinite(+x)))return point(new V(+a[0],+a[1],0))
 let action=({constraints:'Skizzenbedingungen',blendsrf:'Flächenübergang',fourview:'Vier Ansichten',layout:'Zeichnungsblatt',parameters:'Parameter',fillet:'Verrunden',chamfer:'Fase',revolve:'Rotation',mirror:'Spiegeln',array:'Reihe',polyline:'Polylinie',arc:'Bogen',volume:'Analyse',box:'Quader',line:'Linie',rectangle:'Rechteck',circle:'Kreis',sphere:'Kugel',cylinder:'Zylinder',move:'Verschieben',delete:'Löschen',zoom:'Einpassen',undo:'Rückgängig',redo:'Wiederholen',copy:'Kopieren',extrude:'Extrudieren',rotate:'Drehen',scale:'Skalieren'})[key]||[...Object.keys(buttons),...model,...more,'Skizzenbedingungen','Parameter','Zeichnungsblatt','Neu','Beispiel','Oben','Vorne','Rechts','Einpassen'].find(x=>x.toLowerCase()===key)
 if(typeof action!=='string')return msg('Befehl unbekannt · Hilfe mit ?')
 if(!n.length)return run(action)
 if(!n.every(Number.isFinite))return msg('Zahlen mit Dezimalpunkt eingeben')
 if(action==='Skalieren'&&sel.some(i=>data.items[i].sketch))return msg('Größe über Skizzenbedingungen ändern')
 if(sel.some(i=>Object.keys(data.items[i].bindings||{}).some(k=>k[0]===({Drehen:'r',Skalieren:'d',Verschieben:'p'})[action])))return msg('Über Modell → Parameter ändern')
 if(action==='Drehen'&&n.length===1&&sel.length){save();sel.forEach(i=>data.items[i].r[2]+=n[0]);return draw()}
 if(action==='Skalieren'&&n.length===1&&n[0]>0&&sel.length){save();sel.forEach(i=>data.items[i].d=data.items[i].d.map(x=>x*n[0]));return draw()}
 if(['Verrunden','Fase'].includes(action)&&n.length===1&&n[0]>0&&sel.length===1)return operation(action,n[0],'alle')
 if(action==='Verschieben'&&n.length===3&&sel.length){save();sel.forEach(i=>data.items[i].p=data.items[i].p.map((x,j)=>x+n[j]));return draw()}
 let count={Quader:5,Linie:4,Rechteck:4,Kreis:3,Zylinder:4,Kugel:3}[action]
 if(n.length!==count)return msg('Parameter prüfen · Hilfe mit ?')
 let [x,y,w,h,z]=n,round=['Kreis','Zylinder','Kugel'].includes(action)
 tool(action);point(new V(x,y,0));point(new V(action==='Linie'?w:x+w,round?y:action==='Linie'?h:y+h,0),round?h:z)
}
document.onkeydown=e=>{
 if($('sketch').open||$('sheet').open||$('modal').open||$('busy').open)return
 if(e.key==='F4'){e.preventDefault();togglePanes(!multi);return}
 if(e.key==='Escape'){e.target.blur();sel=[];return tool('Auswahl')}
 if(e.target.matches('input,select'))return
 if(e.key==='Enter'&&more.slice(0,4).includes(mode)){try{finishCurve()}catch(err){msg(err.message)}return}
 if(e.ctrlKey||e.metaKey){
 let a={s:'Speichern',z:e.shiftKey?'Wiederholen':'Rückgängig',a:'Alles auswählen',d:'Kopieren',o:'Öffnen'}[e.key.toLowerCase()]
 if(a){e.preventDefault();run(a)}
 }else if(['Backspace','Delete'].includes(e.key))run('Löschen')
 else if(e.key.length===1)$('cmd').focus()
}
demo();await restore()
resize();reset();look('3D-Ansicht');render()
