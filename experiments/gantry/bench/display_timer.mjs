// The benchmark owns TIME_ELAPSED_EXT and polls once per frame.
// Only the returned sample array grows with the length of the run.
export function displayTimer(gl) {
    const samples = [], pool = []
    const ext = gl.getExtension("EXT_disjoint_timer_query_webgl2")
    const target = ext?.TIME_ELAPSED_EXT
    if (ext && gl.getQuery(target, ext.QUERY_COUNTER_BITS_EXT) > 0) {
        for (let i = 0; i < 8; i++) {
            const query = gl.createQuery()
            if (!query) break
            pool.push({query, frame:null})
        }
    }

    let active = null
    function begin(frameIndex) {
        samples[frameIndex] = null
        const slot = pool.find(s => s.frame === null)
        if (!slot) return
        gl.beginQuery(target, slot.query)
        // A rejected begin must never attribute an old result to this frame.
        if (gl.getQuery(target, gl.CURRENT_QUERY) !== slot.query) return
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
            if (Number.isFinite(ns) && ns >= 0) samples[slot.frame] = ns / 1e6
            slot.frame = null
        }
        // Check after reading so a disjoint during collection also counts.
        // We cannot locate the clock change within the run.
        if (gl.getParameter(ext.GPU_DISJOINT_EXT) !== false) {
            samples.fill(null)
            for (const slot of pool) slot.frame = null
        }
    }
    function finish() {
        end()
        poll()
        for (const slot of pool) gl.deleteQuery(slot.query)
        pool.length = 0
        return samples
    }
    return {begin, end, poll, finish}
}
