({wasm, rows, save, total, ops}) => {
    const module = new WebAssembly.Module(Uint8Array.fromBase64(wasm))
    if (WebAssembly.Module.imports(module).length) throw Error("unexpected import")
    const api = new WebAssembly.Instance(module).exports
    api.__wasm_call_ctors()
    const ptr = api.blood_alloc(total*4, 16) >>> 0
    const values = api.blood_alloc(24, 16) >>> 0
    if (!ptr || !values) throw Error("allocation failed")
    const bytes = () => new Uint8Array(api.memory.buffer, ptr, total*4)
    const counts = control => {
        if (!api.base_counts(control, values, 3)) throw Error("counters")
        return Array.from(new BigUint64Array(api.memory.buffer, values, 3), Number)
    }
    const initial = counts(false)
    if (!counts(true).every((n, i) => n > initial[i])) throw Error("counter control")
    bytes().fill(0x55)
    if (!api.base_run(true, ptr, total) || !api.base_verify(ptr, total)) throw Error("Chrome replay")
    const reference = bytes().slice()
    const results = ops.map(op => {
        if (op !== "roundtrip") bytes().fill(0x55)
        const before = counts(false)
        const start = performance.now()
        const ok = op === "roundtrip" ? api.base_roundtrip(ptr+rows*4, 10*save)
                                      : api.base_run(op === "record", ptr, total)
        const elapsed = (performance.now() - start)*1e6
        const delta = counts(false).map((n, i) => n-before[i])
        if (!ok) throw Error(op)
        const actual = bytes()
        const lo = op === "step" ? (rows+10*save)*4 : 0
        for (let i = lo; i < (rows+11*save)*4; i++) {
            if (actual[i] !== reference[i]) throw Error(op + " mismatch at byte " + i)
        }
        return [elapsed, delta]
    })
    api.blood_free(values, 24)
    api.blood_free(ptr, total*4)
    return [reference.toBase64(), results]
}
