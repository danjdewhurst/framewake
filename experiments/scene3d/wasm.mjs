import {readFileSync} from "node:fs"

const module = new WebAssembly.Module(readFileSync(process.argv[2]))
if (WebAssembly.Module.imports(module).length) throw Error("Unexpected Wasm import")
const api = new WebAssembly.Instance(module).exports
api.__wasm_call_ctors()
if (api.scene3d_smoke() !== 1) throw Error("Scene smoke check failed")
console.log("Wasm scene smoke passed")
