export const WIDTH = 384, HEIGHT = 216, MAX_BYTES = 65536, SAMPLE_RATE = 48000
const AREA = WIDTH * HEIGHT, STATUS = ["playing", "won", "lost"]

// One instance owns one Session. Never return views of its memory. A Blood
// allocation can grow memory and detach all previous views.
export async function createGame(wasm) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
    api.__wasm_call_ctors()
    const id = api.fly_new()
    const frame = api.blood_alloc(AREA * 4, 16) >>> 0
    const scratch = api.blood_alloc(SAMPLE_RATE * 2, 16) >>> 0
    const clock = api.blood_alloc(16, 16) >>> 0
    if (!id || !frame || !scratch || !clock) throw new Error("Cannot start Firefly.")
    const resetClock = () => { new BigUint64Array(api.memory.buffer, clock, 2).fill(0n) }
    resetClock()
    const bytes = size => new Uint8Array(api.memory.buffer, scratch, size)

    return {
        get memoryBytes() { return api.memory.buffer.byteLength },
        resetClock,
        ticks(nanos) {
            if (!Number.isSafeInteger(nanos) || nanos < 0) throw new RangeError("Invalid elapsed time.")
            return api.fly_clock(clock, 2, BigInt(nanos))
        },
        state() {
            if (!api.fly_state(id, scratch, 7)) throw new Error("Cannot read flight.")
            const [tick, end, score, status, spare, x, y] = new Uint32Array(api.memory.buffer, scratch, 7)
            return {tick, end, score, status: STATUS[status], spare: !!spare, x, y}
        },
        step(up = false, down = false) {
            return !!api.fly_step(id, (up ? 1 : 0) | (down ? 2 : 0))
        },
        seek(tick) {
            return Number.isInteger(tick) && tick >= 0 && tick <= 0xffffffff && !!api.fly_seek(id, tick)
        },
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
