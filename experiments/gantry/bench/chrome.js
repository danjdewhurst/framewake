({wasm, words}) => {
    const module = new WebAssembly.Module(Uint8Array.fromBase64(wasm))
    if (WebAssembly.Module.imports(module).length) throw Error("unexpected Wasm imports")
    const api = new WebAssembly.Instance(module).exports
    api.__wasm_call_ctors()
    const data = api.blood_alloc(words * 4, 16) >>> 0
    const counts = api.blood_alloc(24, 16) >>> 0
    if (!data || !counts) throw Error("scratch reservation")
    function read(control) {
        if (!api.yard_bench_counts(control, counts, 3)) throw Error("counter read")
        return Array.from(new BigUint64Array(api.memory.buffer, counts, 3), Number)
    }
    const before = read(false)
    const control = read(true).map((x, i) => x - before[i])
    window.measure = ({lanes, groups}) => {
        const id = api.yard_bench_new(lanes, data, words)
        if (!id || !api.yard_bench_check(id, 0, 0)) throw Error("initial state")
        const states = new Uint8Array(api.memory.buffer, data, words * 4).toBase64()
        const results = groups.map(jobs => {
            const times = []
            const start = read(false)
            for (const [t, ...ops] of jobs) {
                for (const op of ops) {
                    const a = performance.now()
                    const ok = api.yard_bench_do(id, op, t)
                    const elapsed = performance.now() - a
                    if (!ok) throw Error("operation " + op + " at " + t)
                    times.push(elapsed * 1000)
                }
                if (!api.yard_bench_check(id, ops[0], t)) throw Error("mismatch at " + t)
            }
            return [times, read(false).map((x, i) => x - start[i])]
        })
        api.yard_bench_drop(id)
        return [states, results]
    }
    return control
}
