import {readFileSync} from "node:fs"

const module = new WebAssembly.Module(readFileSync(process.argv[2]))
if (WebAssembly.Module.imports(module).length) throw Error("Unexpected Wasm import")
const api = new WebAssembly.Instance(module).exports
api.__wasm_call_ctors()
const cases = JSON.parse(readFileSync(0, "utf8"))
const bytes = Math.max(...cases.map(c => c.words)) * 8
const ptr = api.blood_alloc(bytes, 16) >>> 0
if (!ptr) throw Error("Scratch allocation failed")
for (const {name, args, words, valid} of cases) {
    new Float64Array(api.memory.buffer, ptr, words).fill(42)
    const ok = api["coordinates_" + name](...args.map(Number), ptr, words)
    if (ok !== Number(valid)) throw Error(`${name}(${args}): expected ${valid}, got ${ok}`)
    process.stdout.write(Buffer.from(new Uint8Array(api.memory.buffer, ptr, words * 8)))
}
api.blood_free(ptr, bytes)
