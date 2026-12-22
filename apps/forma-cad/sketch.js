const rules={
 fix:['Punkt fixieren','P'],x:['X-Koordinate','P','',1],y:['Y-Koordinate','P','',1],
 distance:['Abstand','P','P',1],horizontal:['Horizontal','K'],vertical:['Vertikal','K'],
 length:['Länge','K','',1],parallel:['Parallel','K','K'],perp:['Rechtwinklig','K','K'],
 equal:['Gleich lang','K','K'],angle:['Winkel (°)','K','K',1],mid:['Mittelpunkt','P','K'],
 pointLine:['Punkt auf Gerade','P','K'],coincident:['Deckungsgleich','P','P']
}
function edgeAt(p,i){let a=p[i],b=p[(i+1)%p.length];return [b[0]-a[0],b[1]-a[1]]}
function equationSet(sk,vars){
 const prepared=sk.constraints.map(c=>{
  const v=rules[c.kind][3]?vars.read(c.expr):0
  ensure(!['length','distance'].includes(c.kind)||v>0,'Ein Abstand oder eine Länge muss positiv sein.')
  return {...c,v}
 })
 return flat=>{
  const p=sk.points.map((_,i)=>[flat[2*i],flat[2*i+1]])
  return prepared.flatMap(({a,b,kind,v,target})=>{
   const [x,y]=p[a],u=edgeAt(p,a),w=edgeAt(p,b),d=Math.hypot(...u),e=Math.hypot(...w)
   const cross=u[0]*w[1]-u[1]*w[0],dot=u[0]*w[0]+u[1]*w[1],s=Math.max(d,e,1e-8)
   switch(kind){
   case 'fix':return [x-target[0],y-target[1]]
   case 'x':return x-v
   case 'y':return y-v
   case 'distance':return Math.hypot(x-p[b][0],y-p[b][1])-v
   case 'horizontal':return u[1]
   case 'vertical':return u[0]
   case 'length':return d-v
   case 'parallel':return cross/s
   case 'perp':return dot/s
   case 'equal':return d-e
   case 'angle':{
    const t=Math.atan2(cross,dot)-v*Math.PI/180
    return Math.atan2(Math.sin(t),Math.cos(t))*Math.max(1,Math.min(d,e))
   }
   case 'mid':return [x-p[b][0]-w[0]/2,y-p[b][1]-w[1]/2]
   case 'pointLine':return ((x-p[b][0])*w[1]-(y-p[b][1])*w[0])/Math.max(1e-8,e)
   case 'coincident':return [x-p[b][0],y-p[b][1]]
   default:throw Error('Unbekannte Bedingung')
   }
  })
 }
}
// Elimination with pivoting, also used to measure independent equations.
function eliminate(a,n){
 let row=0
 for(let j=0;j<n&&row<a.length;j++){
  let pivot=row
  for(let i=row+1;i<a.length;i++)if(Math.abs(a[i][j])>Math.abs(a[pivot][j]))pivot=i
  if(Math.abs(a[pivot][j])<1e-8)continue
  ;[a[row],a[pivot]]=[a[pivot],a[row]]
  const scale=a[row][j]
  for(let k=j;k<a[row].length;k++)a[row][k]/=scale
  for(let i=0;i<a.length;i++)if(i!==row){
   let f=a[i][j]
   if(f)for(let k=j;k<a[row].length;k++)a[i][k]-=f*a[row][k]
  }
  row++
 }
 return row
}
function solveSketch(sk,vars){
 const f=equationSet(sk,vars),cost=a=>a.reduce((s,x)=>s+x*x,0)
 let x=sk.points.flat(),n=x.length,r=f(x),lambda=.001
 function jacobian(){
  const J=r.map(()=>Array(n))
  for(let i=0;i<n;i++){
   const h=Math.max(1,Math.abs(x[i]))*1e-6
   let y=x.slice();y[i]+=h;let plus=f(y);y[i]-=2*h;let minus=f(y)
   r.forEach((v,j)=>J[j][i]=(plus[j]-minus[j])/(2*h))
  }
  return J
 }
 for(let it=0;it<90&&cost(r)>1e-15;it++){
  let J=jacobian()
  let A=x.map((_,i)=>Array.from({length:n+1},(_,j)=>J.reduce((s,z,k)=>s+z[i]*(j===n?-r[k]:z[j]),i===j?lambda:0)))
  if(eliminate(A,n)!==n){lambda*=10;continue}
  const y=x.map((v,i)=>v+A[i][n]),next=f(y)
  if(cost(next)<cost(r)){x=y;r=next;lambda=Math.max(1e-7,lambda*.25)}
  else lambda*=8
 }
 ensure(cost(r)<1e-10&&x.every(Number.isFinite),'Bedingungen widersprechen sich oder die Startform ist ungeeignet. Prüfe Maße und Richtungen.')
 const points=sk.points.map((_,i)=>x.slice(i*2,i*2+2).map(v=>Math.abs(v)<1e-9?0:v))
 for(let i=0;i<points.length-(sk.closed?0:1);i++)ensure(Math.hypot(...edgeAt(points,i))>1e-6,'Die Lösung würde eine Kante auf Länge null verkürzen.')
 const rank=eliminate(jacobian(),n)
 return {points,free:n-rank,redundant:r.length-rank}
}
function limits(p){
 let lo=[0,1].map(i=>Math.min(...p.map(a=>a[i]))),hi=[0,1].map(i=>Math.max(...p.map(a=>a[i])))
 return {lo,hi,d:hi.map((x,i)=>x-lo[i]),c:hi.map((x,i)=>(x+lo[i])/2)}
}
function applySketch(o,vars){
 const sk=o.sketch,old=limits(sk.points)
 const res=solveSketch(sk,vars),next=limits(res.points)
 if(sk.closed){
  const area=res.points.reduce((sum,[x,y],i)=>{let b=res.points[(i+1)%res.points.length];return sum+x*b[1]-y*b[0]},0)
  ensure(Math.abs(area)>1e-6,'Die Fläche ist leer.')
  const side=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
  const p=res.points,n=p.length
  for(let i=0;i<n;i++)for(let j=i+2;j<n;j++){
   if(!i&&j===n-1)continue
   const a=p[i],b=p[(i+1)%n],c=p[j],d=p[(j+1)%n]
   if([0,1].some(k=>Math.max(a[k],b[k])<Math.min(c[k],d[k])-1e-7||Math.max(c[k],d[k])<Math.min(a[k],b[k])-1e-7))continue
   ensure(side(a,b,c)*side(a,b,d)>1e-10||side(c,d,a)*side(c,d,b)>1e-10,'Das Profil überschneidet sich. Bedingungen prüfen.')
  }
 }
 let shift=new V(next.c[0]-old.c[0],next.c[1]-old.c[1],0).applyEuler(new T.Euler(...o.r.map(T.MathUtils.degToRad)))
 o.p=new V(...o.p).add(shift).toArray()
 sk.points=res.points
 o.path=sk.points.map(([x,y])=>[x,y,0])
 if(sk.closed)o.path.push(o.path[0].slice())
 o.d=[...next.d,o.d[2]]
 o.poly=true;o.closed=sk.closed
 if(o.type==='Rechteck')o.type='Linie'
 if(o.type==='Extrusion')o.profile='Linie'
 o.local=o.path.map(([x,y])=>[x-next.c[0],y-next.c[1],0])
 delete o.rhino
}
function sketchable(o){return o&&!o.wire&&!o.dim&&o.path&&o.type!=='Kreis'&&o.profile!=='Kreis'&&o.path.length<=49&&o.path.every(p=>p[2]===0)}
function createSketch(o){
 if(o.sketch)return structuredClone(o.sketch)
 const path=o.path.map(p=>p.slice(0,2)),closed=!!o.closed||o.type==='Rechteck'||o.profile==='Rechteck'
 if(closed)path.pop()
 const {lo,d}=limits(path)
 const points=path.map(p=>p.map((x,j)=>(x-lo[j])*o.d[j]/(d[j]||1)))
 const constraints=[]
 if(o.type==='Rechteck'||o.profile==='Rechteck')for(let a=0;a<4;a++)constraints.push({kind:a%2?'vertical':'horizontal',a,b:0})
 return {points,closed,constraints}
}
function sketchDialog(){
 const obj=data.items[sel[0]]
 ensure(sel.length===1&&sketchable(obj),'Wähle ein ebenes Rechteck, eine Linie, ein Polygon oder einen Linienzug mit höchstens 48 Kanten.')
 ensure(!Object.keys(obj.bindings||{}).some(k=>k==='d0'||k==='d1'),'Zuerst die direkten Formeln für Größe X und Y lösen. Parameter können anschließend als Kantenmaße dienen.')
 let sk=createSketch(obj),vars=parameterMap(data.parameters||''),n=sk.points.length
 const d=$('sketch')
 d.innerHTML='<header><b>Skizzenbedingungen</b><div class="grow"></div><small>'+esc(obj.name)+' · mm</small><button id="sCancel">Abbrechen</button><button class="primary" id="sSave">Übernehmen</button></header><div class="scontent"><div><svg id="sPreview" viewBox="0 0 530 400"></svg><div id="degrees"></div></div><div class="sbar"><strong>Neue Bedingung</strong><select id="rule">'+Object.entries(rules).map(([v,r])=>'<option value="'+v+'">'+r[0]+'</option>').join('')+'</select><div class="row"><select id="sA"></select><select id="sB"></select></div><input id="sVal" placeholder="Maß oder Parameter"><button id="sAdd">'+icon('Plus')+'Hinzufügen</button><div id="sList"></div><p id="sError" role="alert"></p></div></div>'
 const kinds=() => rules[$('rule').value]
 function inputs(){
  for(const [id,k] of [['sA',1],['sB',2]]){
   const code=kinds()[k],el=$(id)
   el.hidden=!code
   const prefix = code==='P' ? (english?'Point ':'Punkt ') : (english?'Edge ':'Kante ')
   el.innerHTML=Array.from({length:n-(code==='K'&&!sk.closed?1:0)},(_,i)=>'<option value="'+i+'">'+prefix+(i+1)+'</option>').join('')
   if(k===2&&el.options.length>1)el.value='1'
  }
  $('sVal').hidden=!kinds()[3];$('sVal').value=''
 }
 let solved
 function paint(){
  try{
   solved=solveSketch(sk,vars)
   $('sError').textContent='';$('sSave').disabled=false
  }catch(e){solved=null;$('sError').textContent=e.message;$('sSave').disabled=true}
  const ps=solved?.points||sk.points,{c,d}=limits(ps),scale=Math.min(435/(d[0]||1),300/(d[1]||1))
  const p=ps.map(([x,y])=>[265+(x-c[0])*scale,200-(y-c[1])*scale])
  $('sPreview').innerHTML='<polyline points="'+p.concat(sk.closed?[p[0]]:[]).join(' ')+'" fill="'+(sk.closed?'#d7e5ff':'none')+'" stroke="#2d60dd" stroke-width="2"/>'+p.map(([x,y],i)=>{
   const [u,v]=p[(i+1)%n]
   return '<g data-point="'+i+'"><circle cx="'+x+'" cy="'+y+'" r="5" fill="#2044ad"/><text x="'+x+'" y="'+(y<200?y-13:y+22)+'">P'+(i+1)+'</text></g>'+(sk.closed||i<n-1?'<text data-edge="'+i+'" x="'+(x+u)/2+'" y="'+((y+v)/2+4)+'">K'+(i+1)+' · '+num(Math.hypot(...edgeAt(ps,i)))+'</text>':'')
  }).join('')
  $('degrees').textContent=solved?(solved.free===0?'Vollständig bestimmt':solved.free+' freie Koordinaten')+(solved.redundant?' · '+solved.redundant+' redundante Gleichungen':''):'Konflikt · Ausgangsform'
  $('sList').innerHTML=sk.constraints.map(({kind,a,b,expr},i)=>{
   let [name,first,second,hasVal]=rules[kind]
   name=labelFor(name)
   return '<div class="row"><span class="grow">'+name+' '+first+(a+1)+(second?' / '+second+(b+1):'')+'</span>'+(hasVal?'<input data-v="'+i+'" value="'+esc(expr)+'">':'')+'<button title="Entfernen" data-drop="'+i+'">×</button></div>'
  }).join('')
 }
 $('sCancel').onclick=()=>d.close()
 $('rule').onchange=inputs
 $('sAdd').onclick=()=>{
  const a=+$('sA').value,b=+$('sB').value,kind=$('rule').value,expr=$('sVal').value.trim()
  if(kinds()[1]===kinds()[2]&&a===b){$('sError').textContent='Zwei verschiedene Elemente auswählen.';return}
  if(kinds()[3]&&!expr){$('sVal').focus();return}
  sk.constraints.push({a,b,kind,expr,target:(solved?.points||sk.points)[a].slice()});paint();$('sList').scrollTop=$('sList').scrollHeight
 }
 $('sList').onclick=e=>{const i=e.target.dataset.drop;if(i!=null){sk.constraints.splice(+i,1);paint()}}
 $('sList').onchange=e=>{sk.constraints[+e.target.dataset.v].expr=e.target.value;paint()}
 $('sSave').onclick=()=>{
  try{
   const next=structuredClone(obj)
   next.sketch=sk;applySketch(next,vars)
   if(!sk.constraints.length)delete next.sketch
   save();data.items[sel[0]]=next;d.close();tool('Auswahl')
  }catch(e){$('sError').textContent=e.message}
 }
 inputs();paint();d.showModal()
}
