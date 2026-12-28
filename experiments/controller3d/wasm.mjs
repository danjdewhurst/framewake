// Read one request at a time. The host checks the previous output before
// starting a new timed call. Do not include transport or scratch allocation.
import {readFileSync} from "node:fs"
import {once} from "node:events"
import {createInterface} from "node:readline"

const module = new WebAssembly.Module(readFileSync(process.argv[2]))
if (WebAssembly.Module.imports(module).length) throw Error("unexpected import")
const api = new WebAssembly.Instance(module).exports
api.__wasm_call_ctors()
const size = Number(process.argv[3])
const requests = readFileSync(process.argv[4])
const ptr = api.blood_alloc(size, 16) >>> 0
const req = api.blood_alloc(requests.length, 16) >>> 0
const counters = api.blood_alloc(24, 8) >>> 0
if (!ptr || !req || !counters) throw Error("scratch allocation failed")
new Uint8Array(api.memory.buffer, req, requests.length).set(requests)

function counts(control = false) {
    if (!api.gantry_counts(control, counters, 3)) throw Error("cannot read counters")
    return new BigUint64Array(api.memory.buffer, counters, 3).slice()
}
const initial = counts()
if (!counts(true).every((n, i) => n > initial[i]) || !api.gantry_limits())
    throw Error("counter control or rejection check failed")

for await (const line of createInterface({input: process.stdin})) {
    const {args, words, fill} = JSON.parse(line)
    if (words * 4 > size) throw Error("invalid output length")
    new Uint8Array(api.memory.buffer, ptr, words * 4).fill(fill)
    const before = counts()
    const start = process.hrtime.bigint()
    const ok = args.length === 1
        ? api.gantry_bench(args[0], req, requests.length / 4, ptr, words)
        : api.gantry_trace(...args, ptr, words)
    const elapsed = process.hrtime.bigint() - start
    if (!ok || counts().some((n, i) => n !== before[i]))
        throw Error(`failed, allocated or copied in ${line}`)
    const header = Buffer.alloc(8)
    header.writeBigUInt64LE(elapsed)
    process.stdout.write(header)
    const bytes = Buffer.from(new Uint8Array(api.memory.buffer, ptr, words * 4))
    if (!process.stdout.write(bytes)) await once(process.stdout, "drain")
}
api.blood_free(counters, 24)
api.blood_free(req, requests.length)
api.blood_free(ptr, size)
