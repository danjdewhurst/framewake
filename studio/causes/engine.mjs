// Studio loads the second module only on first use. A failed import cannot
// invalidate views or change memory in the current game's Wasm instance.
export async function createCauseReader(wasm) {
    const {instance: {exports: fw}} = await WebAssembly.instantiate(wasm)
    fw.__wasm_call_ctors()
    const max = 262144
    const source = fw.blood_alloc(2 * max, 16) >>> 0
    if (!source) throw new Error("Cannot reserve the trace buffers.")
    const output = source + max
    const utf8 = new TextDecoder("utf-8", {fatal: true})
    return function read(input, limit = 64, first = 0) {
        const data = input instanceof Uint8Array ? input : new Uint8Array()
        if (data.length > max) throw new RangeError("Trace files can be at most 262,144 bytes.")
        const run = String.fromCharCode(...data.subarray(0, 4)) === "FWRN"
        const kind = input === "hit" ? 2 : input === "duck" ? 3 : run ? 1 : 0
        if (limit !== (limit >>> 0) || first !== (first >>> 0)) throw new RangeError("Invalid trace range.")
        new Uint8Array(fw.memory.buffer, source, data.length).set(data)
        const n = fw.fw_causes(kind, source, data.length, limit, first, output, max)
        if (n < 0) throw new Error("Open a valid field trace (JSON) or Watchpost run (FWRN).")
        const text = utf8.decode(new Uint8Array(fw.memory.buffer, output, n))
        const report = JSON.parse(text, (_, value) => {
            if (typeof value === "number" && !Number.isSafeInteger(value))
                throw new Error("This trace uses integers outside the browser’s exact range.")
            return value
        })
        return {report, text, replayed: kind !== 0}
    }
}
