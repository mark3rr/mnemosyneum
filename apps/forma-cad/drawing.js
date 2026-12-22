async function sheet(){
 await busy(async()=>{
  const ids=(sel.length?sel:data.items.map((_,i)=>i)).filter(i=>world.children[i].visible&&!line(data.items[i]))
  ensure(ids.length,'Für das Blatt mindestens einen CAD-Körper einblenden oder auswählen.')
  const views=await cad({action:'Zeichnungsblatt',objects:ids.map(kernelObject)})
  const name=ids.length===1?data.items[ids[0]].name:data.name
  const d=$('sheet')
  d.innerHTML='<header><b>Zeichnungsblatt</b><small>A3 quer · mm</small><div class="grow"></div><label><input id="hiddenlines" type="checkbox" checked>Verdeckte Kanten</label><label><input id="measures" type="checkbox" checked>Maße</label><button id="savesvg">'+icon('Download')+'SVG</button><button id="print" class="primary">'+icon('Printer')+'Drucken / PDF</button><button id="dismiss">'+icon('X')+'</button></header><div id="paper"></div>'
  const maxScale=Math.min(...views.flatMap(({box:[x,y,w,h]})=>[153/w,87/h]))
  let scale=10**Math.floor(Math.log10(maxScale))
  scale*=[5,2.5,2,1].find(v=>v*scale<=maxScale)||1
  const ratio=scale<1?'1 : '+num(1/scale):num(scale)+' : 1'
  const text=(x,y,t,opts='')=>'<text stroke="none" x="'+x+'" y="'+y+'" '+(opts.includes('fill=')?'':'fill="#172435" ')+opts+'>'+esc(t)+'</text>'
  const lineD=(x,y,u,v)=>'<path d="M'+x+' '+y+' L'+u+' '+v+'"/>'
  function dimension(x,y,width,value,vertical=false){
   let t=String(num(value)).replace('.',',')
   return '<g transform="translate('+x+' '+y+') rotate('+(vertical?-90:0)+')" stroke="#25457a" stroke-width=".2">'+lineD(0,0,width,0)+[0,width].map(k=>lineD(k,-2,k,6)+lineD(k-1.3,1.3,k+1.3,-1.3)).join('')+text(width/2,-1.8,t,'text-anchor="middle" fill="#25457a"')+'</g>'
  }
  function viewSVG(v,i){
   let [left,top,w,h]=v.box, cx=113+(i%2)*198,cy=79+Math.floor(i/2)*122
   let x=cx-w*scale/2,y=cy-h*scale/2
   let paths=(p,hidden)=>'<g stroke="'+(hidden?'#728198':'#172435')+'" stroke-width="'+((hidden?.18:.34)/scale)+'" '+(hidden?'stroke-dasharray="'+2/scale+' '+1/scale+'"':'')+'>'+p.map(d=>'<path d="'+esc(d)+'"/>').join('')+'</g>'
   return text(cx-92,21+Math.floor(i/2)*122,['01   DRAUFSICHT','02   ISOMETRIE','03   VORDERANSICHT','04   RECHTE ANSICHT'][i],'font-size="3.1" font-weight="bold" letter-spacing=".35" fill="#54667d"')+
   '<g transform="translate('+x+' '+y+') scale('+scale+') translate('+(-left)+' '+(-top)+')">'+($('hiddenlines').checked&&i!==1?paths(v.hidden,true):'')+paths(v.visible,false)+'</g>'+
   ($('measures').checked&&i!==1?dimension(x,y-8,w*scale,w)+dimension(x-8,y+h*scale,h*scale,h,true):'')
  }
  function paint(){
   $('paper').innerHTML='<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" viewBox="0 0 420 297"><g font-family="Arial,sans-serif" fill="none" stroke="#1b314c" stroke-width=".3" font-size="3.7"><rect x="10" y="10" width="400" height="277"/>'+views.map(viewSVG).join('')+lineD(10,259,410,259)+lineD(225,259,225,287)+lineD(308,259,308,287)+lineD(366,259,366,287)+text(16,267,'FORMA CAD     /     '+String(data.name).slice(0,54),'font-size="3.3" fill="#45658e"')+text(16,280,String(name).slice(0,42),'font-size="7" font-weight="bold"')+text(231,267,'PROJEKTION · METHODE 3')+text(231,279,'Maße in mm · '+ids.length+' Körper')+text(314,267,'MASSSTAB')+text(314,279,ratio,'font-size="6"')+text(372,267,'A3     /     1 von 1')+text(372,279,new Date().toLocaleDateString('de-DE'))+'</g></svg>'
  }
  paint();$('hiddenlines').onchange=$('measures').onchange=paint
  $('savesvg').onclick=()=>download($('paper').innerHTML,'.svg')
  $('print').onclick=()=>window.print()
  $('dismiss').onclick=()=>d.close()
  d.showModal()
 })
}
