// Read fresh views after each call. Packing and loading can grow Wasm memory.
export const TERRAIN_LIMIT = 1 << 20
export async function createTerrain(wasm) {
    const {instance: {exports: fw}} = await WebAssembly.instantiate(wasm)
    fw.__wasm_call_ctors()
    const input = fw.blood_alloc(3 * TERRAIN_LIMIT, 16) >>> 0
    if (!input) throw new Error("Cannot reserve the terrain buffers.")
    const output = input + TERRAIN_LIMIT, capacity = 2 * TERRAIN_LIMIT
    const encode = new TextEncoder(), decode = new TextDecoder("utf-8", {fatal: true})
    const empty = new Uint8Array()
    const errors = [
        "", "Invalid brush, sprite or replay boundary. Nothing changed.",
        "History is full. Undo a change or save and reopen this level.",
        "Stop the run before editing the level.", "Move the start clear of solid terrain.",
        "Check the PNG, slice size and available sprite slots. Auto-tile sheets need exactly 16 frames."
    ]
    function check(code) {
        if (code) throw new Error(errors[code] || "The editor refused this command.")
    }
    function put(bytes) {
        if (!(bytes instanceof Uint8Array) || bytes.length > TERRAIN_LIMIT)
            throw new RangeError("Use a file of at most 1 MiB.")
        new Uint8Array(fw.memory.buffer, input, bytes.length).set(bytes)
        return bytes.length
    }
    const write = action => put(encode.encode(JSON.stringify(action)))
    function editor(mode, bytes = empty) {
        const handle = fw.terrain_open(mode, input, put(bytes))
        if (!handle) throw new Error("Cannot read this terrain level. Check the file and version.")
        function read(n) {
            if (n <= 0 || n > capacity) throw new Error("Cannot read terrain data.")
            return new Uint8Array(fw.memory.buffer, output, n)
        }
        const query = kind => read(fw.terrain_query(handle, kind, output, capacity))
        function command(action) {
            check(fw.terrain_command(handle, input, write(action)))
        }
        function paint(pixels, visible = 7, collisions = false, brush = null) {
            if (!(pixels instanceof Uint8ClampedArray) || pixels.length % 4 ||
                pixels.length > capacity || !Number.isInteger(visible) || visible < 0 || visible > 8)
                throw new RangeError("Check the pixel buffer and visible layers.")
            const count = brush ? write({Stroke: {brush}}) : 0
            if (!fw.terrain_paint(handle, visible, collisions, input, count, output, pixels.length / 4))
                throw new Error("Cannot preview this stroke. Check the brush and remaining history.")
            pixels.set(new Uint8ClampedArray(fw.memory.buffer, output, pixels.length))
        }
        return {
            command, paint,
            close: () => !!fw.terrain_close(handle),
            report: () => JSON.parse(decode.decode(query(0))),
            save: () => query(1).slice(),
            manifest: () => decode.decode(query(2)),
            atlas: () => query(3).slice(),
            sample: () => JSON.parse(decode.decode(query(4))),
            frame: (collisions = false) => query(collisions ? 6 : 5).slice(),
            sheet(id) {
                if (!Number.isInteger(id) || id < 1 || id > 128) throw new RangeError("Choose an active sprite.")
                return read(fw.terrain_sheet(handle, id, output, capacity)).slice()
            },
            slice(png, width, height, auto = false) {
                if (![width, height].every(n => Number.isInteger(n) && n >= 1 && n <= 32))
                    throw new RangeError("Use whole frame sizes from 1 to 32 pixels.")
                check(fw.terrain_slice(handle, width, height, auto, input, put(png)))
            },
            advance(nanos, mask = 0) {
                if (!Number.isSafeInteger(nanos) || nanos < 0 || !Number.isInteger(mask) || mask < 0 || mask > 7 ||
                    !fw.terrain_advance(handle, BigInt(nanos), mask)) throw new Error("Cannot advance this run.")
            }
        }
    }
    return {open: bytes => editor(0, bytes), example: () => editor(1), blank: () => editor(2)}
}
