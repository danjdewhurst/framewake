// A file may be gigabytes. Keep its bytes outside Wasm except for one
// header and the requested PCM ranges. Only the short voice is decoded.
export async function createMix(wasm) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
    api.__wasm_call_ctors()
    const voiceLimit = 512 * 1024
    const scratch = api.blood_alloc(voiceLimit + 64, 16) >>> 0
    if (!scratch) throw new Error("Cannot allocate the sound check buffer.")
    const input = n => new Uint8Array(api.memory.buffer, scratch, n)
    const words = n => new BigUint64Array(api.memory.buffer, scratch, n)
    const encoder = new TextEncoder(), decoder = new TextDecoder("utf-8", {fatal: true})
    let nextAsset = 0n
    async function read(file, start, length) {
        const block = new Uint8Array(await file.slice(start, start + length).arrayBuffer())
        if (block.byteLength !== length) throw new Error("Incomplete audio file.")
        return block
    }

    return async function open(track, voice) {
        if (track && (!Number.isSafeInteger(track.size) || track.size <= 44 || track.size > 0xffffffff + 8))
            throw new RangeError("Choose a PCM WAV up to the RIFF size limit.")
        if (voice && (!Number.isSafeInteger(voice.size) || voice.size < 1 || voice.size > voiceLimit))
            throw new RangeError("Choose a voice file up to 512 KiB.")
        const header = track ? await read(track, 0, 44) : new Uint8Array()
        // A short loop can otherwise request only a few samples at
        // every seam and fall permanently behind an adequate source.
        // Keep at most one 16 KiB read outside Wasm for this case.
        const loop = track && track.size <= 44 + 16384 ? await read(track,44,track.size-44) : null
        const call = voice ? await read(voice, 0, voice.size) : new Uint8Array()
        const data = input(64 + call.length)
        data.set(header)
        data.set(call, 64)
        let id = api.mix_open(++nextAsset, scratch, header.length, BigInt(track?.size ?? 0), scratch+64, call.length)
        if (!id) throw new Error("Use 48 kHz, 16-bit PCM WAV. Check the length and channel count.")
        let reading, started, revision = 0
        const signed = n => Number.isInteger(n) && n >= -2147483648 && n <= 2147483647
        const control = (op, x = 0, y = 0) => signed(x) && signed(y) && Boolean(api.mix_control(id, op, x, y))
        function state() {
            if (!api.mix_state(id, scratch, 13)) throw new Error("This preview has closed.")
            const [length, at, queued, starts, missing, underruns, silent, left, right,
                trial, west, east, calls] = Array.from(words(13), Number)
            return {length, at, queued, starts, missing, underruns, silent, left, right,
                trial: Boolean(trial), west: Boolean(west), east: Boolean(east), calls: Boolean(calls)}
        }
        async function load() {
            // A full 8,192-frame queue can cross four seams in the
            // shortest supported file. Bound work even on a slow disk.
            for (let i = 0; i < 5; ++i) {
                const code = api.mix_request(id, scratch, 5)
                if (code < 0) throw new Error("Cannot request audio.")
                if (!code) return
                const [epoch, at, offset, count, frames] = words(5)
                const block = loop ? loop.subarray(Number(offset)-44,Number(offset+count)-44) :
                    await read(track, Number(offset), Number(count))
                if (!id) return
                input(block.length).set(block)
                // Only an unplayed suffix at the same seek epoch and
                // source position can survive a delayed read.
                // Retry an expired range immediately within the same
                // five-read limit. A different seek owns its own refill.
                if (!api.mix_fill(id, epoch, at, frames, scratch, block.length) && started !== revision) return
            }
        }
        function refill() {
            // An old read can finish after a paused seek. Serialize
            // reads, but never mistake its completion for a fresh fill.
            if (reading && started !== revision) return reading.then(() => id && refill())
            if (!reading) {
                started = revision
                reading = load().catch(error => {
                    if (id && revision === started) throw error
                }).finally(() => { reading = undefined })
            }
            return reading
        }
        function settings() {
            const n = api.mix_settings(id, scratch, 1024)
            if (n < 1) throw new Error("No mix settings.")
            return decoder.decode(input(n))
        }
        function adjust(text, fade = 0) {
            if (typeof text !== "string" || text.length > 1024 || !signed(fade) || fade < 0) return false
            const encoded = encoder.encode(text)
            if (encoded.length > 1024) return false
            input(encoded.length).set(encoded)
            return Boolean(api.mix_adjust(id, scratch, encoded.length, BigInt(fade)))
        }
        // Consume this view before any other call into the same module.
        function render(n, connected = true) {
            if (!Number.isInteger(n) || n < 1 || n > 2048 ||
                !api.mix_render(id, scratch, 2*n, connected))
                throw new RangeError("Choose a block of 1 to 2,048 frames.")
            return new Int16Array(api.memory.buffer, scratch, n*2)
        }
        function close() {
            if (!id) return false
            const closed = api.mix_close(id)
            id = 0n
            return Boolean(closed)
        }
        try { await refill() } catch (error) { close(); throw error }
        return {
            state, settings, adjust, refill, render, close,
            seek(frame) {
                if (!control(0, frame)) return false
                ++revision
                return true
            },
            pause: stopped => control(1, Number(stopped)),
            listen: (x, y) => control(2, x, y),
            trial: () => control(3),
            discard: () => control(4)
        }
    }
}
