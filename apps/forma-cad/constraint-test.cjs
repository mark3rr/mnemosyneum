const fs=require('fs'),assert=require('node:assert/strict')
const code=fs.readFileSync('sketch.js','utf8').split('function limits')[0]
const {rules,equationSet,solveSketch}=Function('ensure',code+';return {rules,equationSet,solveSketch}')(assert.ok)
const vars={read:Number}
for(let kind of Object.keys(rules)){
 const points=[[0,0],[6,1],[9,9],[1,8]]
 const c={kind,a:0,b:kind==='parallel'?2:1,expr:kind==='angle'?'70':'5',target:[-2,3]}
 const s={points,closed:false,constraints:[c]}
 if(kind==='coincident')c.b=2
 const sol=solveSketch(s,vars)
 const residual=Math.hypot(...equationSet(s,vars)(sol.points.flat()))
 assert(residual<1e-5)
 console.log(kind,residual)
}
