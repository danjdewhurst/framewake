// The host owns the output buffer. Emit little-endian elapsed ns followed
// by unmodified trace bytes so the same comparator checks both targets.
import {readFileSync} from "node:fs"
import {once} from "node:events"

const module = new WebAssembly.Module(readFileSync(process.argv[2]))
if (WebAssembly.Module.imports(module).length) throw Error("Unexpected Wasm import")
const api = new WebAssembly.Instance(module).exports
api.__wasm_call_ctors()
const {cases, runs} = JSON.parse(readFileSync(0, "utf8"))
const bytes = Math.max(...cases.map(c => c.bytes))
const ptr = api.blood_alloc(bytes, 16) >>> 0
if (!ptr) throw Error("Wasm scratch allocation failed")
for (const {name, arg, words, bytes} of cases) {
    const fn = api[name]
    for (let i = 0; i < runs; i++) {
        // Different sentinels expose unwritten fields on repeated runs.
        new Uint8Array(api.memory.buffer, ptr, bytes).fill(i % 2 ? 0xaa : 0x55)
        const start = process.hrtime.bigint()
        const ok = fn(arg, ptr, words)
        const elapsed = process.hrtime.bigint() - start
        if (!ok) throw Error(`${name} rejected ${arg}`)
        const header = Buffer.alloc(8)
        header.writeBigUInt64LE(elapsed)
        process.stdout.write(header)
        // Copy before reusing Wasm memory, even with buffered stdout.
        const trace = Buffer.from(new Uint8Array(api.memory.buffer, ptr, bytes))
        if (!process.stdout.write(trace)) await once(process.stdout, "drain")
    }
}
api.blood_free(ptr, bytes)
