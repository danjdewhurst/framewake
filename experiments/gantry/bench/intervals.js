([tapeText, rowText, width]) => {
    const tape = Uint8Array.fromBase64(tapeText)
    const rows = Uint8Array.fromBase64(rowText)
    const builds = new Map()
    window.install = (gap, text) => {
        const module = new WebAssembly.Module(Uint8Array.fromBase64(text))
        if (WebAssembly.Module.imports(module).length) throw Error("unexpected Wasm imports")
        const api = new WebAssembly.Instance(module).exports
        api.__wasm_call_ctors()
        const data = api.blood_alloc(tape.length, 16) >>> 0
        const first = api.blood_alloc(rows.length, 16) >>> 0
        const counts = api.blood_alloc(24, 16) >>> 0
        if (!data || !first || !counts) throw Error("scratch reservation")
        new Uint8Array(api.memory.buffer, data, tape.length).set(tape)
        new Uint8Array(api.memory.buffer, first, rows.length).set(rows)
        const row = i => first + i * width * 4
        const retryEnd = first + rows.length - width * 4
        const read = (control = false) => {
            if (!api.yard_stages_counts(control, counts, 3)) throw Error("Wasm counters")
            return Array.from(new BigUint64Array(api.memory.buffer, counts, 3), Number)
        }
        builds.set(gap, jobs => {
            const before = read()
            let start = performance.now()
            const id = api.yard_interval_open(gap, data, tape.length)
            const opened = performance.now() - start
            if (!id) throw Error("Wasm scene import " + gap)
            try {
                const ready = read()
                if (!api.yard_interval_check(id, retryEnd - width * 4, width))
                    throw Error("wrong initial scene")
                const times = []
                for (const [i, t] of jobs) {
                    start = performance.now()
                    const ok = api.yard_interval_seek(id, t)
                    times.push((performance.now() - start) * 1000)
                    if (!ok || !api.yard_interval_check(id, row(i), width))
                        throw Error("Wasm scene mismatch at " + gap + "/" + t)
                }
                const sought = read()
                start = performance.now()
                const ok = api.yard_interval_retry(id, retryEnd, width)
                const revised = performance.now() - start
                const after = read()
                if (!ok || !api.yard_interval_check(id, row(jobs.at(-1)[0]), width))
                    throw Error("Wasm retry or source mismatch")
                return [opened, times, revised, before, ready, sought, after]
            } finally {
                api.yard_interval_drop(id)
            }
        })
        return [read(), read(true)]
    }
    window.run = (gap, jobs) => builds.get(gap)(jobs)
}
