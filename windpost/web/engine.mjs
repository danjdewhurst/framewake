export const WIDTH = 432, HEIGHT = 240, CELL = 16, COLUMNS = 80, ROWS = 15, SCROLL = 848
export const MAP_BYTES = 3636, LIMIT = 1800, SAMPLE_RATE = 48000
export const ROUTE_LIMIT = 12 + MAP_BYTES + LIMIT
export const MAX_PACK_BYTES = 272680, MAX_ASSET_BYTES = 1048576
const STATE_WORDS = 33

// One instance owns one workshop. Large imports use a separate buffer.
// Read views only after the Blood call, since memory growth detaches old views.
export async function createWorkshop(wasm) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
    // Reject stale builds before embedding them in an offline workshop.
    for (const name of ["post_assets", "post_load_assets", "post_session_sound",
        "post_atlas", "post_effect", "post_load_atlas", "post_load_effect", "post_preset",
        "post_jump", "post_reduce_jump"]) {
        if (typeof api[name] !== "function") throw new Error("Rebuild Windpost WebAssembly. Missing " + name)
    }
    api.__wasm_call_ctors()
    const id = api.post_new()
    const area = WIDTH * HEIGHT
    const scratch = api.blood_alloc(area * 4, 16) >>> 0
    const clock = api.blood_alloc(16, 16) >>> 0
    if (!id || !scratch || !clock) throw new Error("Cannot start Windpost.")
    const resetClock = () => { new BigUint64Array(api.memory.buffer, clock, 2).fill(0n) }
    resetClock()

    const valid = (n, max) => Number.isInteger(n) && n >= 0 && n <= max
    const bytes = size => new Uint8Array(api.memory.buffer, scratch, size)
    // Use the intrinsic type and length even for subclasses with shadowed properties.
    function copy(data, max, address = scratch) {
        if (Reflect.get(Uint8Array.prototype, Symbol.toStringTag, data) !== "Uint8Array") return -1
        const size = Reflect.get(Uint8Array.prototype, "length", data)
        if (size > max) return -1
        try {
            new Uint8Array(api.memory.buffer, address, size).set(data)
        } catch {
            // Detached input must not be mistaken for a valid empty recording.
            return -1
        }
        return size
    }
    let staging = 0
    function loadFile(data, fn, ...args) {
        staging ||= api.blood_alloc(MAX_ASSET_BYTES, 16) >>> 0
        if (!staging) return false
        const size = copy(data, MAX_ASSET_BYTES, staging)
        return size > 0 && !!fn(id, ...args, staging, size)
    }
    // The canonical WPAP, PNG and WAV encodings all fit in the frame buffer.
    function exportAsset(fn, ...args) {
        const size = fn(id, ...args, scratch, MAX_PACK_BYTES)
        if (!valid(size, MAX_PACK_BYTES) || !size) throw new Error("Cannot export Windpost assets.")
        return bytes(size).slice()
    }
    function read(side, fn, max) {
        if (!valid(side, 2)) throw new RangeError("Invalid side.")
        const size = fn(id, side, scratch, max)
        if (!valid(size, max)) throw new RangeError("Run unavailable.")
        return bytes(size).slice()
    }

    function report(side, tick, fn) {
        if (!valid(side, 2) || !valid(tick, LIMIT - 1)) throw new RangeError("Invalid side or tick.")
        if (!fn) throw new Error("Rebuild Windpost WebAssembly for jump reports.")
        const size = fn(id, side, tick, scratch, area * 4)
        if (!valid(size, area * 4) || !size) throw new RangeError("Tick unavailable.")
        return JSON.parse(new TextDecoder().decode(bytes(size)))
    }

    return {
        get memoryBytes() { return api.memory.buffer.byteLength },
        resetClock,
        ticks(nanos) {
            if (!Number.isSafeInteger(nanos) || nanos < 0) throw new RangeError("Invalid elapsed time.")
            return api.post_clock(clock, 2, BigInt(nanos))
        },
        state(side, boundary) {
            if (!valid(side, 2) || !valid(boundary, LIMIT) || !api.post_state(id, side, boundary, scratch, STATE_WORDS))
                throw new RangeError("Run or boundary unavailable.")
            const s = new Int32Array(api.memory.buffer, scratch, STATE_WORDS)
            return {
                end: s[0], x: s[1], y: s[2], vx: s[3], vy: s[4], grounded: !!s[5], ceiling: !!s[6],
                wall: !!s[7], jumped: !!s[8], grace: s[9], buffer: s[10], left: !!s[11], score: s[12],
                total: s[13], status: s[14], input: s[15], camera: s[16], cues: s[17], originalEnd: s[18],
                originalStatus: s[19], trialEnd: s[20], trialStatus: s[21], canUndo: !!s[22], canRedo: !!s[23],
                remaining: s[24], through: s[25], first: s[26], field: s[27], last: s[28], different: s[29],
                liveEnd: s[30], liveStatus: s[31], collected: s[32] >>> 0
            }
        },
        map(side) { return read(side, api.post_map, MAP_BYTES) },
        keys(side) { return read(side, api.post_keys, LIMIT) },
        explain(side, tick) { return report(side, tick, api.post_explain) },
        jump(side, tick) { return report(side, tick, api.post_jump) },
        rules(side) {
            const [speed, gravity, jump_speed, grace, buffer] = read(side, api.post_rules, 5)
            return {speed, gravity, jump_speed, grace, buffer}
        },
        retune(rules) {
            if (!rules || typeof rules !== "object" || Array.isArray(rules) || ArrayBuffer.isView(rules)) return false
            const {speed, gravity, jump_speed, grace, buffer} = rules
            const values = [speed, gravity, jump_speed, grace, buffer]
            return values.every(n => valid(n, 255)) && !!api.post_retune(id, ...values)
        },
        route(side) { return read(side, api.post_route, ROUTE_LIMIT) },
        openRoute(data) {
            const size = copy(data, ROUTE_LIMIT)
            return size > 0 && !!api.post_open_route(id, scratch, size)
        },
        loadRoute(data) {
            const size = copy(data, ROUTE_LIMIT)
            return size > 0 && !!api.post_load_route(id, scratch, size)
        },
        open(map, keys) {
            if (copy(map, MAP_BYTES) !== MAP_BYTES) return false
            const size = copy(keys, LIMIT + 2, scratch + MAP_BYTES)
            return size >= 0 && !!api.post_open(id, scratch, MAP_BYTES, scratch + MAP_BYTES, size)
        },
        seed(value) {
            return typeof value === "bigint" && value >= 0n && value < (1n << 64n) && !!api.post_seed(id, value)
        },
        loadMap(map) {
            return copy(map, MAP_BYTES) === MAP_BYTES && !!api.post_load_map(id, scratch, MAP_BYTES)
        },
        record(keys) {
            const size = copy(keys, LIMIT + 2)
            return size >= 0 && !!api.post_record(id, scratch, size)
        },
        reduceJump(tick, budget = 4096) {
            if (!valid(tick, LIMIT - 1) || !valid(budget, 4096) || !budget ||
                !api.post_reduce_jump(id, tick, budget, scratch, 5)) return null
            const [end, initial, remaining, attempts, complete] = new Uint32Array(api.memory.buffer, scratch, 5)
            return {end, initial, remaining, attempts, complete: !!complete}
        },
        revise(...pairs) {
            if (!pairs.length || pairs.length % 2 || pairs.length > LIMIT * 2) return false
            for (let i = 0; i < pairs.length; i += 2) {
                if (!valid(pairs[i], LIMIT - 1) || !valid(pairs[i + 1], 7)) return false
            }
            new Uint32Array(api.memory.buffer, scratch, pairs.length).set(pairs)
            return !!api.post_revise(id, scratch, pairs.length)
        },
        stroke(triples) {
            const size = copy(triples, COLUMNS * ROWS * 3)
            return size >= 0 && !!api.post_stroke(id, scratch, size)
        },
        undo() { return !!api.post_undo(id) },
        redo() { return !!api.post_redo(id) },
        take(boundary) { return valid(boundary, LIMIT) && !!api.post_take(id, boundary) },
        sample(mask) { return valid(mask, 7) && !!api.post_sample(id, mask) },
        step() { return !!api.post_step(id) },
        release() { return !!api.post_release(id) },
        finish(keep) { return typeof keep === "boolean" && !!api.post_finish(id, keep) },
        paint(side, boundary, camera = -1, flags = 0, pixels = new Uint8ClampedArray(area * 4)) {
            const type = Reflect.get(Uint8Array.prototype, Symbol.toStringTag, pixels)
            if ((type !== "Uint8ClampedArray" && type !== "Uint8Array") ||
                Reflect.get(Uint8Array.prototype, "length", pixels) !== area * 4)
                throw new RangeError("Expected a 432 × 240 RGBA frame.")
            if (!valid(side, 2) || !valid(boundary, LIMIT) || !(camera === -1 || valid(camera, SCROLL)) ||
                !valid(flags, 7) || !api.post_paint(id, side, boundary, camera, flags, scratch, area))
                throw new RangeError("Invalid frame request.")
            Uint8Array.prototype.set.call(pixels, bytes(area * 4))
            return pixels
        },
        assets() { return exportAsset(api.post_assets) },
        atlas() { return exportAsset(api.post_atlas) },
        effect(index) {
            if (!valid(index, 4)) throw new RangeError("Unknown sound.")
            return exportAsset(api.post_effect, index)
        },
        preset(name) {
            return (name === "day" || name === "dusk") && !!api.post_preset(id, name === "dusk" ? 1 : 0)
        },
        loadAtlas(data) { return loadFile(data, api.post_load_atlas) },
        loadEffect(index, data) {
            return valid(index, 4) && loadFile(data, api.post_load_effect, index)
        },
        loadAssets(data) {
            const size = copy(data, MAX_PACK_BYTES)
            return size > 0 && !!api.post_load_assets(id, scratch, size)
        },
        brushes() {
            const count = 5 * CELL * CELL
            if (!api.post_brushes(scratch, count)) throw new Error("Cannot load brushes.")
            return new Uint8ClampedArray(bytes(count * 4))
        },
        sound(index) {
            if (!valid(index, 4)) throw new RangeError("Unknown sound.")
            const size = api.post_session_sound(id, index, scratch, SAMPLE_RATE)
            if (size <= 0 || size > SAMPLE_RATE) throw new Error("Cannot load sound.")
            return Float32Array.from(new Int16Array(api.memory.buffer, scratch, size), x => x / 32768)
        }
    }
}
