// One instance per game. State and pixels share scratch space. Read the
// current buffer after each Wasm call because growth detaches old views.
export async function createMote(wasm) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
    for (const name of ["mote_new", "mote_width", "mote_height", "mote_event", "mote_aim", "mote_advance", "mote_state", "mote_paint"])
        if (typeof api[name] !== "function") throw new Error("Rebuild mote.wasm before making the page.")
    api.__wasm_call_ctors()
    const id = api.mote_new()
    const width = api.mote_width(), height = api.mote_height()
    const area = width * height
    const scratch = api.blood_alloc(area * 4, 16) >>> 0
    if (!id || !scratch) throw new Error("Cannot start Mote.")

    return {
        width, height,
        event(scan) {
            if (!Number.isInteger(scan) || scan < -513 || scan > 513 || !api.mote_event(id, scan))
                throw new RangeError("Invalid Mote input.")
        },
        aim(x, y) {
            if (!Number.isInteger(x) || x < 0 || x >= width ||
                !Number.isInteger(y) || y < 0 || y >= height || !api.mote_aim(id, x, y))
                throw new RangeError("Invalid point on the pond.")
        },
        release() { api.mote_aim(id, -1, -1) },
        advance(elapsedMs) {
            if (!Number.isInteger(elapsedMs) || elapsedMs < 0 || elapsedMs > 0x7fffffff ||
                !api.mote_advance(id, elapsedMs)) throw new RangeError("Invalid elapsed time.")
        },
        state() {
            if (!api.mote_state(id, scratch, 6)) throw new Error("Cannot read Mote state.")
            const s = new BigUint64Array(api.memory.buffer, scratch, 6)
            return {
                tick: Number(s[0]), x: Number(s[1]), y: Number(s[2]),
                lit: Number(s[3]), won: !!s[4], focused: !!s[5]
            }
        },
        // The returned RGBA view is valid until the next call.
        pixels() {
            if (!api.mote_paint(id, scratch, area)) throw new Error("Cannot paint Mote.")
            return new Uint8ClampedArray(api.memory.buffer, scratch, area * 4)
        }
    }
}
