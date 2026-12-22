function reverseU(s){
 const sum=s.u[0]+s.u.at(-1)
 return {points:s.points.slice().reverse(),u:s.u.slice().reverse().map(x=>sum-x),v:s.v}
}
function normalizeSurface(s){
 const norm=k=>k.map(x=>(x-k[0])/(k.at(-1)-k[0]))
 let n={points:s.points,u:norm(s.u),v:norm(s.v)}
 for(let [k,m] of [[n.u,n.points.length],[n.v,n.points[0].length]]){
  const d=k.length-m-1
  ensure(d>0&&k[d]===0&&k[m]===1,'Nur offene, an den Rändern geklemmte Flächen können verbunden werden.')
 }
 return n
}
function boundary(n,edge){
 const s=edge.startsWith('V')?transpose(n):n
 return edge.endsWith('1')?reverseU(s):s
}
function homogeneous(p){return [p[0]*p[3],p[1]*p[3],p[2]*p[3],p[3]]}
function cartesian(p){
 ensure(p[3]>1e-8,'Das Gewicht wird zu klein. Reduziere die Spannung.')
 return [p[0]/p[3],p[1]/p[3],p[2]/p[3],p[3]]
}
const combination=(p,q,t)=>p.map((x,j)=>x+t*q[j])
const difference=(p,q,t)=>p.map((x,j)=>(x-q[j])*t)
function transition(a,b,continuity,tension,flip){
 if(flip)b=transpose(reverseU(transpose(b)))
 const vDegree=s=>s.v.length-s.points[0].length-1
 ensure(vDegree(a)===vDegree(b),'Die beiden Ränder benötigen denselben Splinegrad.')
 let knots=[...new Set([...a.v,...b.v])].filter(t=>t>0&&t<1)
 for(let t of knots){
  const count=s=>s.v.filter(x=>x===t).length
  const gap=count(a)-count(b)
  for(let i=0;i<Math.abs(gap);i++){
   if(gap>0)b=transpose(refine(transpose(b),t))
   else a=transpose(refine(transpose(a),t))
  }
 }
 ensure(a.v.length===b.v.length&&a.v.every((x,j)=>Math.abs(x-b.v[j])<1e-10),'Knotenvektoren der Randkurven sind inkompatibel.')
 const degree=2*continuity+1
 function end(s){
  const d=s.u.length-s.points.length-1
  const base=s.points[0].map(homogeneous),rows=[base]
  if(continuity){
   const h=s.u[d+1]
   const tangent=base.map((p,j)=>difference(p,homogeneous(s.points[1][j]),d/h))
   rows.push(base.map((p,j)=>combination(p,tangent[j],tension/degree)))
   if(continuity===2){
    let h2=s.u[d+2]-s.u[1]
    let second=tangent.map((v,j)=>d===1?v.map(()=>0):difference(difference(homogeneous(s.points[2][j]),homogeneous(s.points[1][j]),d/h2),v.map(x=>-x),(d-1)/h))
    rows.push(base.map((p,j)=>combination(combination(p,tangent[j],2*tension/degree),second[j],tension*tension/(degree*(degree-1)))))
   }
  }
  return rows.map(row=>row.map(cartesian))
 }
 const r=end(a),s=end(b)
 return {points:[...r,...s.reverse()],u:[...Array(degree+1).fill(0),...Array(degree+1).fill(1)],v:a.v}
}
function blendTool(){
 ensure(sel.length===2&&sel.every(i=>data.items[i].nurbs),'Zwei NURBS-Flächen mit Umschalttaste auswählen.')
 const [one,two]=sel.map(i=>normalizeSurface(paths(i).nurbs))
 const edges=['U0','U1','V0','V1']
 function cost(a,b,flip){
  const x=boundary(one,a).points[0],y=boundary(two,b).points[0]
  return new V(...x[0]).distanceTo(new V(...y.at(flip?-1:0)))+new V(...x.at(-1)).distanceTo(new V(...y.at(flip?0:-1)))
 }
 let pairs=edges.flatMap(a=>edges.map(b=>[a,b,Math.min(cost(a,b,true),cost(a,b,false))])).sort((a,b)=>a[2]-b[2])
 const choices=k=>[k,...edges.filter(x=>x!==k)].map(x=>[x,x[0]+(x[1]==='0'?' · Anfang':' · Ende')])
 const options=[['Rand 1',choices(pairs[0][0])],['Rand 2',choices(pairs[0][1])],['Anschluss',[['1','G1 · tangential'],['2','G2 · krümmungsstetig'],['0','G0 · Position']]],['Spannung (%)',40,1,300],['Richtung',[['auto','Automatisch'],['yes','Umkehren'],['no','Beibehalten']]]]
 form('Flächenübergang',options,(a,b,c,t,reverse)=>{
  ensure(cost(a,b,false)>1e-7&&cost(a,b,true)>1e-7,'Die Ränder fallen an den Endpunkten zusammen. Wähle getrennte Ränder.')
  let n=transition(boundary(one,a),boundary(two,b),+c,+t/100,reverse==='auto'?cost(a,b,true)<cost(a,b,false):reverse==='yes')
  let o=nurbsItem(n,'Übergang G'+c)
  o.l=data.items[sel[0]].l
  insert(o)
 })
}
