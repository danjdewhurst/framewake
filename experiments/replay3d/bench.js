({interval, requests}) => {
    const api = window.api
    const values = api.blood_alloc(128, 16) >>> 0
    const counters = () => Array.from(new BigUint64Array(api.memory.buffer, values, 3), Number)
    const count = control => {
        if (!api.r3_counts(control, values, 3)) throw Error("count")
        return counters()
    }
    const before = count(false)
    if (!count(true).every((x, i) => x > before[i])) throw Error("counter control")
    const id = api.r3_new(interval, values, 3)
    if (!id) throw Error("reservation")
    const memory = counters()
    const results = requests.map(([op, target, repeats]) => {
        if (!api.r3_prepare(id, op, target)) throw Error("prepare")
        const start = count(false)
        const t = performance.now()
        const ok = api.r3_measure(id, op, target, repeats)
        const elapsed = (performance.now() - t) * 1e6
        const delta = count(false).map((n, i) => n - start[i])
        if (!ok || !api.r3_result(id, op, values, 32)) throw Error("operation " + op)
        return [elapsed, delta, new Uint8Array(api.memory.buffer, values, 128).toBase64()]
    })
    api.r3_drop(id)
    api.blood_free(values, 128)
    return [memory, results]
}
