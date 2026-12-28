export const WIDTH = 384, HEIGHT = 216, MAX_BYTES = 65536, SAMPLE_RATE = 48000
const AREA = WIDTH * HEIGHT, STATUS = ["playing", "won", "lost"]

const WATCH = ["end", "advanced", "hit", "overflow"]

// One instance owns one Session. Never return views of its memory. A Blood
// allocation can grow memory and detach all previous views.
export async function createGame(wasm) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
    if (["fly_report", "fly_filter", "fly_watch"].some(name => typeof api[name] !== "function"))
        throw new Error("Rebuild firefly.wasm for gameplay events.")
    api.__wasm_call_ctors()
    const id = api.fly_new()
    const frame = api.blood_alloc(AREA * 4, 16) >>> 0
    const scratch = api.blood_alloc(SAMPLE_RATE * 2, 16) >>> 0
    const clock = api.blood_alloc(16, 16) >>> 0
    if (!id || !frame || !scratch || !clock) throw new Error("Cannot start Firefly.")
    let issued = 0
    function resetClock() {
        new BigUint64Array(api.memory.buffer, clock, 2).fill(0n)
        issued = 0
    }
    resetClock()
    const bytes = size => new Uint8Array(api.memory.buffer, scratch, size)

    const encoder = new TextEncoder(), decoder = new TextDecoder()
    // Keep the filter beyond the JSON output in the shared sound buffer.
    const offset = scratch + MAX_BYTES
    function encodeFilter(filter) {
        if (typeof filter !== "string" || filter.length > 7) throw new RangeError("Unknown event filter.")
        const input = new Uint8Array(api.memory.buffer, offset, SAMPLE_RATE * 2 - MAX_BYTES)
        const {read, written} = encoder.encodeInto(filter, input)
        if (read !== filter.length) throw new RangeError("Unknown event filter.")
        return written
    }

    // Only parse a name when the selection changes. Reports and flight
    // replacement both leave the selected filter alone.
    let selected = "any"
    function watch(filter, buttons, recorded) {
        if (filter !== selected) {
            if (!api.fly_filter(id, offset, encodeFilter(filter))) throw new RangeError("Unknown event filter.")
            selected = filter
        }
        return WATCH[api.fly_watch(id, buttons, recorded)]
    }

    function report(mode, at, filter) {
        if (!Number.isInteger(at) || at < 0 || at > 0xffffffff) throw new RangeError("Invalid boundary.")
        const written = encodeFilter(filter)
        const size = api.fly_report(id, mode, at, offset, written, scratch, MAX_BYTES)
        if (size === -2) throw new RangeError("Boundary past the end of the flight.")
        if (size === -3) throw new RangeError("Unknown event filter.")
        if (size <= 0) throw new Error("Cannot read tick report.")
        return JSON.parse(decoder.decode(bytes(size)))
    }

    return {
        get memoryBytes() { return api.memory.buffer.byteLength },
        resetClock,
        ticks(nanos) {
            if (!Number.isSafeInteger(nanos) || nanos < 0) throw new RangeError("Invalid elapsed time.")
            issued = api.fly_clock(clock, 2, BigInt(nanos))
            return issued
        },
        // A breakpoint can interrupt a batch. Restore just its unused suffix
        // to Clock.debt once, preserving the fractional tick and old backlog.
        deferTicks(unused) {
            if (!Number.isInteger(unused) || unused < 0 || unused > issued)
                throw new RangeError("Invalid unused tick count.")
            const carry = new BigUint64Array(api.memory.buffer, clock, 2)
            const debt = carry[0] + BigInt(unused), max = 0xffffffffffffffffn
            carry[0] = debt > max ? max : debt
            issued = 0
        },
        state() {
            if (!api.fly_state(id, scratch, 7)) throw new Error("Cannot read flight.")
            const [tick, end, score, status, spare, x, y] = new Uint32Array(api.memory.buffer, scratch, 7)
            return {tick, end, score, status: STATUS[status], spare: !!spare, x, y}
        },
        step(up = false, down = false) {
            return !!api.fly_step(id, (up ? 1 : 0) | (down ? 2 : 0))
        },
        stepWatching(filter, up = false, down = false) {
            return watch(filter, (up ? 1 : 0) | (down ? 2 : 0), false)
        },
        replayWatching(filter) { return watch(filter, 0, true) },
        seek(tick) {
            return Number.isInteger(tick) && tick >= 0 && tick <= 0xffffffff && !!api.fly_seek(id, tick)
        },
        // Read the whole recording without moving the cursor. Previous excludes
        // the boundary, next includes it. Continue forward at the result's boundary.
        explain(tick) { return report(0, tick, "") },
        previousEvent(boundary, filter = "any") { return report(1, boundary, filter) },
        nextEvent(boundary, filter = "any") { return report(2, boundary, filter) },
        replayOne() { return !!api.fly_replay(id) },
        swap() { return !!api.fly_swap(id) },
        restart() { return !!api.fly_restart(id) },
        // Both demo and open leave the cursor at the end, as in Session.
        demo() { return !!api.fly_demo(id) },
        open(data) {
            if (!(data instanceof Uint8Array)) throw new TypeError("Expected flight bytes.")
            const size = Reflect.get(Uint8Array.prototype, "length", data)
            if (!size || size > MAX_BYTES) throw new RangeError("Invalid flight size.")
            bytes(size).set(data)
            if (!api.fly_open(id, scratch, size)) throw new Error("Invalid Firefly flight.")
            return true
        },
        save() {
            const size = api.fly_save(id, scratch, MAX_BYTES)
            if (size <= 0) throw new Error("Cannot save flight.")
            return bytes(size).slice()
        },
        paint(paused = false, pixels = new Uint8ClampedArray(AREA * 4), boxes = false, playback = false) {
            if (!(pixels instanceof Uint8ClampedArray || pixels instanceof Uint8Array) || pixels.length !== AREA * 4)
                throw new RangeError("Expected a 384 × 216 RGBA frame.")
            const flags = (paused ? 1 : 0) | (boxes ? 2 : 0) | (playback ? 4 : 0)
            if (!api.fly_paint(id, frame, AREA, flags)) throw new Error("Cannot paint flight.")
            Uint8Array.prototype.set.call(pixels, new Uint8Array(api.memory.buffer, frame, AREA * 4))
            return pixels
        },
        // Collected, loss and win, in that order. Mono PCM for Web Audio.
        sound(index) {
            if (!Number.isInteger(index) || index < 0 || index > 2) throw new RangeError("Unknown sound.")
            const size = api.fly_sound(index, scratch, SAMPLE_RATE)
            if (size <= 0) throw new Error("Cannot load sound.")
            return Float32Array.from(new Int16Array(api.memory.buffer, scratch, size), x => x / 32768)
        }
    }
}
