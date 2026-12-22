import {LibreDwg,Dwg_File_Type} from '@mlightcad/libredwg-web'
import createModule from './node_modules/@mlightcad/libredwg-web/wasm/libredwg-web.js'
export {Dwg_File_Type}
export async function decoder(){
 const wasm=globalThis.formaAssets?.dwgWasm
 if(wasm)return LibreDwg.createByWasmInstance(await createModule({locateFile:()=>wasm}))
 return LibreDwg.create(new URL('.',import.meta.url).href.slice(0,-1))
}
