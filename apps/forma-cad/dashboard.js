// The CAD document and its original command IDs remain portable between languages.
const hosted = !globalThis.formaAssets
let english = !/^de\b/i.test(navigator.language)
try {
 const lang = localStorage.getItem('mnemoLang')
 if (lang === 'de' || lang === 'en') english = lang === 'en'
} catch {}
document.documentElement.lang = english ? 'en' : 'de'
const labels = {
 'Ziehen zum Drehen · Rechts ziehen zum Verschieben':'Drag to orbit · Right-drag to pan',
 'Objekt wählen und Achse ziehen':'Select an object and drag an axis',
 'Rasterfang':'Grid snap','Objektfang':'Object snap','Neue Bedingung':'New constraint',
 'Punkt fixieren':'Fix point','X-Koordinate':'X coordinate','Y-Koordinate':'Y coordinate',
 'Abstand':'Distance','Vertikal':'Vertical','Länge':'Length','Rechtwinklig':'Perpendicular',
 'Gleich lang':'Equal length','Winkel (°)':'Angle (°)','Mittelpunkt':'Midpoint',
 'Punkt auf Gerade':'Point on line','Deckungsgleich':'Coincident','Hinzufügen':'Add',
 'Vollständig bestimmt':'Fully constrained','Konflikt · Ausgangsform':'Conflict · initial shape',
 'Breite (mm)':'Width (mm)','Tiefe (mm)':'Depth (mm)','Wölbung (mm)':'Bulge (mm)',
 'Anzahl inkl. Original':'Count including original','Winkel je Kopie (°)':'Angle per copy (°)',
 'Zentrum X':'Center X','Zentrum Y':'Center Y','Spiegelebene':'Mirror plane','Weltachse':'World axis',
 'Kanten':'Edges','Alle':'All','Maß oder Parameter':'Dimension or parameter',
 'Ebenenname':'Layer name','Projektname':'Project name','Neue Ebene':'New layer',
 'Datei':'File','Bearbeiten':'Edit','Zeichnen':'Draw','Modell':'Model','Ansicht':'View',
 'Neu':'New','Öffnen':'Open','Speichern':'Save','Zeichnungsblatt':'Drawing sheet','Umbenennen':'Rename',
 'Beispiel':'Example','Offline-Version':'Offline version','Rückgängig':'Undo','Wiederholen':'Redo',
 'Alles auswählen':'Select all','Kopieren':'Copy','Löschen':'Delete','Polylinie':'Polyline','Bogen':'Arc',
 'Bemaßung':'Dimension','Skizzenbedingungen':'Sketch constraints','Parameter':'Parameters',
 'Verrunden':'Fillet','Fase':'Chamfer','Rotation':'Revolve','Spiegeln':'Mirror','Reihe':'Linear array',
 'Kreisreihe':'Circular array','NURBS-Fläche':'NURBS surface','Flächenübergang':'Blend surfaces',
 'Kontrollpunkte':'Control points','Knoten einfügen':'Insert knot','Fläche teilen':'Split surface',
 'Glätten':'Smooth','Analyse':'Analyze','3D-Ansicht':'3D view','Oben':'Top','Vorne':'Front','Rechts':'Right',
 'Vier Ansichten':'Four views','Einpassen':'Fit','Startansicht':'Home','Vollbild':'Full screen',
 'Exportieren':'Export','Projektdatei':'Project file','Auswahl':'Select','Linie':'Line','Kreis':'Circle',
 'Rechteck':'Rectangle','Quader':'Box','Zylinder':'Cylinder','Kugel':'Sphere','Extrudieren':'Extrude',
 'Verschieben':'Move','Drehen':'Rotate','Skalieren':'Scale','Messen':'Measure','Schattiert':'Shaded',
 'Glatt':'Smooth','Drahtmodell':'Wireframe','Röntgen':'X-ray','Ebene hinzufügen':'Add layer',
 'Ebenen':'Layers','Ebene':'Layer','Objekte':'Objects','Eigenschaften':'Properties',
 'Kein Objekt ausgewählt':'No selection','Einheit':'Units','Raster':'Grid','Konstruktion':'Construction',
 'Lokale Größe · mm':'Local size · mm','Befehl':'Command','Befehl oder Koordinaten eingeben …':'Enter a command or coordinates …',
 'Schließen':'Close','Abbrechen':'Cancel','Übernehmen':'Apply','3D-Abstand':'3D distance',
 'Keine sichtbaren Körper':'No visible solids','Geometrie wird verarbeitet …':'Processing geometry …',
 'Beim ersten Aufruf wird das CAD-Modul geladen.':'The CAD module loads on first use.',
 'Zurück zum Dashboard':'Back to dashboard','STL zu groß (maximal 16 MiB)':'STL too large (maximum 16 MiB)',
 'Übergabe fehlgeschlagen. STL exportieren und im Slicer öffnen.':'Transfer failed. Export an STL and open it in Slicer.'
}
function labelFor(value) {
 return english && Object.hasOwn(labels, value) ? labels[value] : value
}
function localizeTools(container) {
 if (!english) return
 const nodes = document.createTreeWalker(container, NodeFilter.SHOW_TEXT)
 while(nodes.nextNode()){
  const node=nodes.currentNode
  if(node.parentElement.closest('#tree, #layers, #props option, textarea, [data-a="Umbenennen"], #paper, svg')) continue
  const key=node.data.trim()
  if(Object.hasOwn(labels,key)) node.data=node.data.replace(key,labels[key])
 }
 for(const button of container.querySelectorAll('[title]')) button.title=labelFor(button.title)
 for(const field of container.querySelectorAll('[placeholder]')) field.placeholder=labelFor(field.placeholder)
}
function attachDashboard(){
 document.getElementById('busy').oncancel = event => event.preventDefault()
 document.getElementById('cmd').placeholder = labelFor(document.getElementById('cmd').placeholder)
 localizeTools(document.body)
 if(english) new MutationObserver(changes=>{
  for(const entry of changes) if(entry.target instanceof Element) localizeTools(entry.target)
 }).observe(document.body,{childList:true,subtree:true})
}

// A single-use browser handoff. No server request, external URL or printer action.
async function transferSTL(bytes){
 if (!hosted) return
 if(bytes.byteLength>16*1024*1024) return msg(labelFor('STL zu groß (maximal 16 MiB)'))
 try {
  await new Promise((resolve,reject)=>{
   const open=indexedDB.open('mnemo-fabrication-v1',1)
   open.onupgradeneeded=()=>open.result.createObjectStore('models')
   open.onerror=open.onblocked=reject
   open.onsuccess=()=>{
    const store=open.result
    try {
     const tx=store.transaction('models','readwrite')
     tx.oncomplete=resolve
     tx.onabort=reject
     tx.objectStore('models').put({
      blob:new Blob([bytes],{type:'model/stl'}),name:'Forma.stl',created:Date.now()
     },'forma')
    } catch (error) { reject(error) }
    finally {store.close()}
   }
  })
  location.assign('/slicer.html#forma')
 } catch {msg(labelFor('Übergabe fehlgeschlagen. STL exportieren und im Slicer öffnen.'))}
}
attachDashboard()
