// The benchmark owns TIME_ELAPSED_EXT and polls once per frame.
export function displayTimer(gl, capacity = 0, now = () => performance.now()) {
    const samples = new Array(capacity), pool = []
    let count = 0, issued = 0
    const ext = gl.getExtension("EXT_disjoint_timer_query_webgl2")
    const target = ext?.TIME_ELAPSED_EXT
    if (ext && gl.getQuery(target, ext.QUERY_COUNTER_BITS_EXT) > 0) {
        for (let i = 0; i < 8; i++) {
            const query = gl.createQuery()
            if (!query) break
            pool.push({query, frame:null, started:0})
        }
    }

    let active = null
    function begin() {
        const frameIndex = count++
        samples[frameIndex] = null
        const slot = pool.find(s => s.frame === null)
        if (!slot) return
        slot.started = now()
        gl.beginQuery(target, slot.query)
        // A rejected begin must never attribute an old result to this frame.
        if (gl.getQuery(target, gl.CURRENT_QUERY) !== slot.query) return
        issued++
        slot.frame = frameIndex
        active = slot
    }
    function end() {
        if (!active) return
        gl.endQuery(target)
        active = null
    }
    function poll() {
        if (!pool.length) return
        for (const slot of pool) {
            if (slot.frame === null || slot === active) continue
            if (!gl.getQueryParameter(slot.query, gl.QUERY_RESULT_AVAILABLE)) continue
            const ns = gl.getQueryParameter(slot.query, gl.QUERY_RESULT)
            // A timestamp mistaken for a duration can dwarf the whole run.
            // Allow one millisecond for rounding on privacy-reduced clocks.
            const age = now() - slot.started
            if (Number.isFinite(ns) && ns >= 0 && ns / 1e6 <= age + 1) {
                samples[slot.frame] = ns / 1e6
            }
            slot.frame = null
        }
        // Check after reading so a disjoint during collection also counts.
        // We cannot locate the clock change within the run.
        if (gl.getParameter(ext.GPU_DISJOINT_EXT) !== false) {
            samples.fill(null,0,count)
            for (const slot of pool) slot.frame = null
        }
    }
    function finish() {
        end()
        poll()
        for (const slot of pool) gl.deleteQuery(slot.query)
        pool.length = 0
        return samples.slice(0,count)
    }
    return {
        begin, end, poll, finish, available:pool.length > 0,
        get issued() { return issued },
        get pending() { return pool.some(slot=>slot.frame !== null) }
    }
}
