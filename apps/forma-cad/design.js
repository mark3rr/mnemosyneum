// Parser for dimension expressions. Names refer only to project parameters.
function evaluateDimension(source,lookup){
 const ts=source.replaceAll(',','.').match(/(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?|[\p{L}_][\p{L}\d_]*|[^\s]/gu)||[]
 let i=0
 function atom(){
  const t=ts[i++]
  if(t==='-')return -atom()
  if(t==='+')return atom()
  if(t==='('){let x=sum();ensure(ts[i++]===')','Schließende Klammer fehlt.');return x}
  if(t&&/^\p{L}|^_/u.test(t))return lookup(t)
  ensure(t&&Number.isFinite(Number(t)),'Ungültiger Ausdruck „'+source+'“')
  return +t
 }
 function product(){
  let v=atom()
  while(['*','/'].includes(ts[i])){let op=ts[i++],r=atom();v=op==='*'?v*r:v/r}
  return v
 }
 function sum(){
  let v=product()
  while(['+','-'].includes(ts[i]))v+=ts[i++]==='+'?product():-product()
  return v
 }
 const x=sum()
 ensure(i===ts.length&&Number.isFinite(x)&&Math.abs(x)<1e9,'Ausdruck prüfen „'+source+'“')
 return x
}
function parameterMap(source){
 const expressions=new Map(),values=new Map(),stack=new Set()
 for(let row of source.split('\n').map(s=>s.trim()).filter(Boolean)){
  const m=row.match(/^([\p{L}_][\p{L}\d_]*)\s*=\s*(.+)$/u)
  ensure(m,'Je Zeile einen Namen und Wert eingeben, z. B. Breite = 80')
  ensure(!expressions.has(m[1]),m[1]+' ist doppelt definiert.')
  expressions.set(m[1],m[2])
 }
 function get(name){
  if(values.has(name))return values.get(name)
  ensure(expressions.has(name),'Unbekannter Parameter „'+name+'“')
  ensure(!stack.has(name),'Zirkelbezug bei „'+name+'“')
  stack.add(name)
  const result=evaluateDimension(expressions.get(name),get)
  stack.delete(name);values.set(name,result)
  return result
 }
 expressions.forEach((v,k)=>get(k))
 return {values,read:x=>evaluateDimension(x,get)}
}
function bound(o){return !!(o.sketch||o.recipe||Object.keys(o.bindings||{}).length)}
function unbind(o,group){
 if(o.bindings)for(const k of Object.keys(o.bindings))if(k.startsWith(group))delete o.bindings[k]
}
function buildPart(res,action,objects,value,filter){
 let o=exactItem(res,action,objects[0].l)
 if(objects.some(bound))o.recipe={action,objects,value,filter,center:res.center.slice()}
 return o
}
async function recalc(o,vars){
 if(o.sketch)applySketch(o,vars)
 if(o.recipe){
  const job=o.recipe
  for(let input of job.objects)await recalc(input,vars)
  const answer=await cad(job)
  const fresh=exactItem(answer,o.name,o.l)
  fresh.p=fresh.p.map((x,j)=>x+(o.p[j]-job.center[j]))
  fresh.d=fresh.d.map((x,j)=>x*o.d[j]/o.original[j])
  job.center=answer.center.slice()
  Object.assign(o,fresh,{r:o.r})
 }
 for(let [key,expr] of Object.entries(o.bindings||{})){
  ensure(/^[pdr][012]$/.test(key),'Ungültige Objektbindung')
  const x=vars.read(expr)
  ensure(key[0]!=='d'||x>0,o.name+' benötigt positive Abmessungen.')
  o[key[0]][key[1]]=x
 }
}
function parameters(){
 const obj=sel.length===1?data.items[sel[0]]:null,d=$('modal')
 d.innerHTML='<form id="params"><b>Parameter &amp; Formeln</b><p>Eine Definition je Zeile. Verwende Namen, Klammern und die Rechenzeichen + - * /.</p><textarea id="definitions" spellcheck="false" placeholder="Breite = 80&#10;Tiefe = Breite / 2">'+esc(data.parameters||'')+'</textarea><div id="values"></div>'+
 (obj?'<h3>'+esc(obj.name)+'</h3><div class="expr"><span></span><strong>X</strong><strong>Y</strong><strong>Z</strong>'+['d','p','r'].map((g,j)=>'<span>'+['Größe','Position','Winkel'][j]+'</span>'+obj[g].map((n,i)=>'<input aria-label="'+g+i+'" data-expr="'+g+i+'" placeholder="'+num(n)+'" value="'+esc(obj.bindings?.[g+i]||'')+'" '+(g==='d'&&(!n||(obj.sketch&&i<2))?'disabled':'')+'>').join('')).join('')+'</div><p>Trage etwa Breite - 2 bei Größe X ein. Leere Felder behalten den aktuellen Wert ohne Verknüpfung.</p>':'<p>Wähle ein einzelnes Objekt aus, um Maße zu verknüpfen.</p>')+
 '<div id="problem" role="alert"></div><div class="row"><button id="leave" type="button">Abbrechen</button><button class="primary">Aktualisieren</button></div></form>'
 const preview=()=>{
  $('problem').textContent='';$('values').textContent=''
  try{
   const vars=parameterMap($('definitions').value)
   $('values').textContent=[...vars.values].map(([k,v])=>k+' = '+num(v)).join('  ·  ')
   return vars
  }catch(e){$('problem').textContent=e.message}
 }
 $('leave').onclick=()=>d.close()
 $('definitions').oninput=preview;preview()
 $('params').onsubmit=async e=>{
  e.preventDefault()
  const vars=preview();if(!vars)return
  const next=structuredClone(data);next.parameters=$('definitions').value
  if(obj)next.items[sel[0]].bindings=Object.fromEntries([...d.querySelectorAll('[data-expr]')].filter(el=>el.value.trim()).map(el=>[el.dataset.expr,el.value.trim()]))
  $('busy').showModal()
  try{
   for(let o of next.items)await recalc(o,vars)
   save();data=next;d.close();tool('Auswahl');msg('Projektmaße aktualisiert')
  }catch(e){$('problem').textContent=e.message}
  finally{$('busy').close()}
 }
 d.showModal()
}
// Knot insertion uses homogeneous coordinates to preserve rational surfaces.
function blendPoint(a,b,t){
 const w=a[3]*(1-t)+b[3]*t
 ensure(w>0,'Nicht positive Gewichte werden nicht unterstützt.')
 return [0,1,2].map(i=>(a[i]*a[3]*(1-t)+b[i]*b[3]*t)/w).concat(w)
}
function transpose(n){
 return {u:n.v,v:n.u,points:n.points[0].map((_,j)=>n.points.map(row=>row[j]))}
}
function refine(n,t){
 const {points,u,v}=n,degree=u.length-points.length-1
 const k=u.findIndex(x=>x>t)-1
 const s=u.filter(x=>x===t).length
 ensure(k>=degree&&k<points.length&&s<degree,'An dieser Stelle ist die maximale Knotenzahl erreicht.')
 const rows=Array.from({length:points.length+1},(_,i)=>{
  if(i<=k-degree)return points[i]
  if(i>k-s)return points[i-1]
  let a=(t-u[i])/(u[i+degree]-u[i])
  return points[i].map((p,j)=>blendPoint(points[i-1][j],p,a))
 })
 return {points:rows,u:[...u.slice(0,k+1),t,...u.slice(k+1)],v}
}
function splitSurface(n,t){
 const degree=n.u.length-n.points.length-1
 while(n.u.filter(x=>x===t).length<degree)n=refine(n,t)
 const end=n.u.indexOf(t)
 ensure(end>0&&n.u.lastIndexOf(t)===end+degree-1,'Fläche ist an dieser Stelle bereits getrennt.')
 return [
  {points:n.points.slice(0,end),u:n.u.slice(0,end+degree).concat(t),v:n.v},
  {points:n.points.slice(end-1),u:[t,...n.u.slice(end)],v:n.v}
 ]
}
function surfaceTool(a){
 const o=data.items[sel[0]]
 ensure(sel.length===1&&o.nurbs,'Eine NURBS-Fläche auswählen.')
 const run=(dir,pct)=>{
  let n=paths(sel[0]).nurbs
  if(dir==='v')n=transpose(n)
  let parts
  if(a==='Glätten'){
   const p=n.points
   ensure(p.length>2&&p[0].length>2,'Keine inneren Kontrollpunkte.')
   n.points=p.map((row,i)=>row.map((q,j)=>{
    if(!i||!j||i===p.length-1||j===row.length-1)return q
    return q.map((x,k)=>k===3?x:x+(+pct/100)*((p[i-1][j][k]+p[i+1][j][k]+row[j-1][k]+row[j+1][k])/4-x))
   }))
   parts=[n]
  }else{
   const degree=n.u.length-n.points.length-1
   const t=n.u[degree]+(+pct/100)*(n.u[n.points.length]-n.u[degree])
   parts=a==='Fläche teilen'?splitSurface(n,t):[refine(n,t)]
  }
  const created=parts.map((p,i)=>{
   let q=nurbsItem(structuredClone(dir==='v'?transpose(p):p),o.name+(parts.length>1?' '+(i+1):''))
   q.l=o.l
   return q
  })
  save();data.items.splice(sel[0],1,...created);sel=[sel[0]];control=0
  tool(parts.length>1?'Auswahl':'Kontrollpunkte')
 }
 if(a==='Glätten')form('Innenpunkte glätten',[['Stärke (%)',35,1,100]],p=>run('u',p))
 else form(a,[['Richtung',[['u','U'],['v','V']]],['Position (%)',50,.01,99.99]],run)
}
function primitivePart(a){
 const {type,scale}=a.primitive
 let {center,d,basis,corners}=a.primitive
 if(corners){
  const pts=corners.map(v=>new V(...v)),o=pts[0]
  const choices=pts.slice(1).map(p=>p.clone().sub(o)).sort((a,b)=>a.length()-b.length())
  let axes=[]
  for(let v of choices)if(axes.every(x=>Math.abs(x.dot(v))<1e-7*x.length()*v.length()))axes.push(v)
  if(axes.length!==3)return
  const [x,y,z]=axes
  for(let i=1;i<8;i++){
   let p=o.clone()
   axes.forEach((v,j)=>{if(i&(1<<j))p.add(v)})
   if(!pts.some(q=>q.distanceTo(p)<1e-6))return
  }
  center=o.clone().addScaledVector(x,.5).addScaledVector(y,.5).addScaledVector(z,.5).toArray()
  if(x.clone().cross(y).dot(z)<0)z.negate()
  d=axes.map(v=>v.length());basis=axes.map(v=>v.normalize().toArray())
 }
 const part=item(type,a.name,active,center.map(x=>x*scale),d.map(x=>x*scale))
 if(type==='Kreis')part.path=Array.from({length:97},(_,i)=>[Math.cos(i*Math.PI/48),Math.sin(i*Math.PI/48),0])
 if(basis)part.r=new T.Euler().setFromRotationMatrix(new T.Matrix4().makeBasis(...basis.map(v=>new V(...v)))).toArray().slice(0,3).map(T.MathUtils.radToDeg)
 return part
}
function rhinoObject(i){
 const o=data.items[i],m=world.children[i],layer=data.layers[o.l]
 m.updateMatrixWorld()
 const [x,y,z]=o.d
 if(o.type==='Punkt')return {point:o.p,name:o.name,layer}
 const native=o.type==='Kreis'&&x===y||o.type==='Quader'||o.type==='Kugel'&&x===y&&y===z||o.type==='Zylinder'&&x===y
 if(native)return {name:o.name,layer,primitive:{type:o.type,d:o.d,matrix:new T.Matrix4().compose(m.position,m.quaternion,new V(1,1,1)).elements}}
 if(o.rhino&&(o.type==='Netz'||line(o))){
  const {origin,source,scale}=o.rhino
  let matrix=m.matrixWorld.clone().multiply(new T.Matrix4().makeTranslation(...origin.map(v=>-v))).multiply(new T.Matrix4().makeScale(scale,scale,scale))
  return {name:o.name,layer,source,matrix:matrix.elements}
 }
 return {...paths(i),layer}
}
