const paneNames=['Oben','3D-Ansicht','Vorne','Rechts']
const panePlanes=['XY','XY','XZ','YZ']
const paneDirs=[[0,-.00001,1],[.95,-1.35,.93],[0,-1,0],[1,0,0]]
let multi=false,currentPane=1,states=[]
const panes=paneNames.map((name,i)=>{
 const el=document.createElement('div')
 el.className='pane'
 el.style.setProperty('--left',i%2*50+'%')
 el.style.setProperty('--top',Math.floor(i/2)*50+'%')
 el.innerHTML='<button title="Ansicht vergrößern">'+name+'</button>'
 el.firstChild.onclick=e=>{e.stopPropagation();togglePanes(false)}
 for(let type of ['pointerdown','wheel'])el.addEventListener(type,()=>activate(i),{capture:true,passive:true})
 view.insertBefore(el,$('mark'))
 return el
})
function paneLayout(){
 view.classList.toggle('multi',multi)
 panes.forEach((p,i)=>{
  p.hidden=!multi&&i!==currentPane;p.classList.toggle('current',i===currentPane)
  p.style.cursor=drawTools.includes(mode)?'crosshair':'default'
 })
 orbit.enableRotate=!multi||currentPane===1
 orbit.mouseButtons.LEFT=drawTools.includes(mode)?null:orbit.enableRotate?T.MOUSE.ROTATE:T.MOUSE.PAN
 dirty=true
}
function remember(){
 states[currentPane]={camera:camera.clone(),target:orbit.target.clone(),plane:planeName,level,rotation:grid.quaternion.clone(),position:grid.position.clone()}
}
function activate(i,force=false){
 if(!multi||(!force&&i===currentPane)||gizmo.dragging)return
 if(!force)remember()
 if(points.length){points=[];if(preview){dispose(preview);preview=null};msg('Neue Arbeitsebene · Ersten Punkt setzen')}
 drawMark(null)
 currentPane=i;angle=paneNames[i];down=null;gizmo.axis=null
 orbit.disconnect();gizmo.disconnect();orbit.connect(panes[i]);gizmo.connect(panes[i])
 const state=states[i]
 camera.copy(state.camera);orbit.target.copy(state.target);orbit.update()
 plane(state.plane,state.level)
 paneLayout();ui()
}
function resetPanes(i=currentPane){
 const b=new T.Box3()
 world.children.forEach(m=>{if(m.visible)b.expandByObject(m)})
 if(b.isEmpty())b.set(new V(-70,-50,0),new V(70,50,70))
 const target=b.getCenter(new V()),zoom=200/(Math.max(1,b.getSize(new V()).length())*Math.max(1,view.clientHeight/view.clientWidth)*1.13)
 states=paneDirs.map((dir,j)=>{
  let cam=camera.clone()
  cam.position.copy(target).addScaledVector(new V(...dir).normalize(),3000)
  cam.lookAt(target);cam.zoom=zoom;cam.updateProjectionMatrix();cam.updateMatrixWorld()
  plane(panePlanes[j])
  return {camera:cam,target:target.clone(),plane:panePlanes[j],level:0,rotation:grid.quaternion.clone(),position:grid.position.clone()}
 })
 activate(i,true)
}
function togglePanes(enable){
 multi=enable
 if(multi)resetPanes(Math.max(0,paneNames.indexOf(angle)))
 else{paneLayout();ui()}
}
function renderPanes(){
 if(!multi){renderer.render(scene,camera);return}
 const w=view.clientWidth/2,h=view.clientHeight/2
 const gp=grid.position.clone(),gq=grid.quaternion.clone()
 const helper=gizmo.getHelper(),show=helper.visible
 renderer.setScissorTest(true)
 for(let i=0;i<4;i++){
  const active=i===currentPane,state=states[i],x=i%2*w,y=i<2?h:0
  grid.position.copy(active?gp:state.position)
  grid.quaternion.copy(active?gq:state.rotation)
  helper.visible=active&&show
  renderer.setViewport(x,y,w,h);renderer.setScissor(x,y,w,h)
  renderer.render(scene,active?camera:state.camera)
 }
 grid.position.copy(gp);grid.quaternion.copy(gq);helper.visible=show
 renderer.setScissorTest(false);renderer.setViewport(0,0,2*w,2*h)
}
