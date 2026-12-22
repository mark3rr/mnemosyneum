import {readFileSync} from 'node:fs'
import {strict as assert} from 'node:assert'
import {NURBSSurface} from 'three/addons/curves/NURBSSurface.js'
import {Vector3,Vector4} from 'three'
const source=readFileSync('design.js','utf8')
const {refine,splitSurface}=Function('ensure',source.slice(source.indexOf('function blendPoint'),source.indexOf('function surfaceTool'))+';return {refine,splitSurface}')(assert.ok)
const k=[0,0,0,0,1,1,1,1]
const n={points:Array.from({length:4},(_,i)=>Array.from({length:4},(_,j)=>[i*25,j*10,(i-j)**2,1+i*.7+j*.1])),u:k,v:k}
function geometry(n){return new NURBSSurface(n.u.length-n.points.length-1,3,n.u,n.v,n.points.map(col=>col.map(p=>new Vector4(...p))))}
const before=geometry(n),refined=refine(n,.36),after=geometry(refined)
const [left,right]=splitSurface(refined,.61).map(geometry)
let max=0
for(let i=0;i<=100;i++)for(let j=0;j<=20;j++){
 const u=i/100,v=j/20,p=new Vector3(),q=new Vector3(),r=new Vector3()
 before.getPoint(u,v,p);after.getPoint(u,v,q)
 if(u<=.61)left.getPoint(u/.61,v,r);else right.getPoint((u-.61)/.39,v,r)
 max=Math.max(max,p.distanceTo(q),p.distanceTo(r))
}
console.log('Maximum deviation',max)
assert.ok(max<1e-8)

const {transition,reverseU}=Function('ensure','refine','transpose',readFileSync('blends.js','utf8')+';return {transition,reverseU}')(assert.ok,refine,n=>({u:n.v,v:n.u,points:n.points[0].map((_,i)=>n.points.map(row=>row[i]))}))
const m=structuredClone(n)
for(let row of m.points)for(let p of row)p[0]+=120
const bridge=geometry(transition(reverseU(n),m,2,.4,false)),other=geometry(m)
function evalAt(t,v){
 const p=new Vector3()
 if(t<0)before.getPoint(1+t*.4,v,p)
 else if(t>1)other.getPoint((t-1)*.4,v,p)
 else bridge.getPoint(t,v,p)
 return p
}
for(let t of [0,1])for(let v of [0,.25,.5,.75,1]){
 const h=.0001
 const sample=i=>evalAt(t+i*h,v)
 const d=sign=>sample(0).multiplyScalar(-3).addScaledVector(sample(sign),4).sub(sample(2*sign)).multiplyScalar(sign/(2*h))
 const dd=sign=>sample(0).multiplyScalar(2).addScaledVector(sample(sign),-5).addScaledVector(sample(2*sign),4).sub(sample(3*sign)).multiplyScalar(1/h/h)
 assert.ok(d(1).distanceTo(d(-1))<.0002)
 assert.ok(dd(1).distanceTo(dd(-1))<.02)
}
console.log('G2 verified')
