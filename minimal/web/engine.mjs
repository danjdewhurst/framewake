// One instance per game. State and pixels share scratch space. Read the
// current buffer after each Wasm call because growth detaches old views.
export async function createMote(wasm) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
    for (const name of [
        "mote_new", "mote_width", "mote_height", "mote_event", "mote_aim", "mote_advance",
        "mote_state", "mote_paint", "mote_max_bytes", "mote_save", "mote_open", "mote_inspect", "mote_explain",
        "mote_recording_paint", "mote_can_take", "mote_take_control", "mote_finish_trial", "mote_in_trial"
    ])
        if (typeof api[name] !== "function") throw new Error("Rebuild mote.wasm before making the page.")
    api.__wasm_call_ctors()
    const id = api.mote_new()
    const width = api.mote_width(), height = api.mote_height()
    const area = width * height
    const maxRecordingBytes = api.mote_max_bytes()
    // Keep the 18-word open result separate from its input slice.
    const scratch = api.blood_alloc(Math.max(area * 4, 18 * 8 + maxRecordingBytes, 20 * 8), 16) >>> 0
    const file = scratch + 18 * 8
    if (!id || !scratch) throw new Error("Cannot start Mote.")

    function sideCode(side) {
        if (side === "original") return 1
        if (side === "replay") return 2
        throw new RangeError("Expected original or replay.")
    }
    function validBoundary(i) {
        return Number.isInteger(i) && i >= 0 && i <= 0xffffffff
    }
    function observation(words, at) {
        return {
            tick: Number(words[at]), x: Number(words[at + 1]), y: Number(words[at + 2]),
            lit: Number(words[at + 3]), won: !!words[at + 4]
        }
    }
    function input(words, at) {
        return words[at] === 2n ? {
            left: !!words[at + 6], right: !!words[at + 7],
            up: !!words[at + 8], down: !!words[at + 9]
        } : null
    }

    return {
        width, height, maxRecordingBytes,
        inTrial() { return !!api.mote_in_trial(id) },
        canTake(i) { return validBoundary(i) && !!api.mote_can_take(id, i) },
        takeControl(i) {
            if (!validBoundary(i) || !api.mote_take_control(id, i))
                throw new RangeError("The replay cannot continue at this boundary.")
        },
        finishTrial(keep) {
            if (typeof keep !== "boolean" || !api.mote_finish_trial(id, keep))
                throw Error("Cannot finish this trial. Pause first. An incomplete flight can only be discarded.")
        },
        // Saves own their bytes. Opening a file leaves live controls and time intact.
        save(side = "live") {
            const code = side === "live" ? 0 : side === "previous" ? 3 : sideCode(side)
            const size = api.mote_save(id, code, file, maxRecordingBytes)
            if (size === -2) throw new RangeError("Play exceeded the recording limit. This flight cannot be saved.")
            if (size === -3) throw new Error("Cannot save this run in MOTR v1.")
            if (size <= 0 || size > maxRecordingBytes) throw new Error("Cannot save this Mote recording.")
            return new Uint8Array(api.memory.buffer, file, size).slice()
        },
        open(bytes) {
            if (api.mote_in_trial(id)) throw Error("Keep or discard the trial first.")
            if (Reflect.get(Uint8Array.prototype, Symbol.toStringTag, bytes) !== "Uint8Array")
                throw new TypeError("Expected Uint8Array recording bytes.")
            // A subclass may shadow length. Never read an old suffix from Wasm scratch.
            const size = Reflect.get(Uint8Array.prototype, "length", bytes)
            if (!Number.isInteger(size) || size <= 0 || size > maxRecordingBytes) throw new RangeError("Invalid .mote size.")
            new Uint8Array(api.memory.buffer, file, size).set(bytes)
            if (!api.mote_open(id, file, size, scratch, 18)) throw new Error("Invalid .mote recording or incompatible rules.")
            const r = new BigUint64Array(api.memory.buffer, scratch, 18)
            const original = observation(r, 0), replay = observation(r, 5)
            return {
                equal: !!r[13], original_end: original.tick, replay_end: replay.tick, original, replay,
                compared_from: 0, compared_through: Number(r[10]),
                unmatched_original: Number(r[11]), unmatched_replay: Number(r[12]),
                first: r[17] ? Number(r[14]) : null, field: [null, "x", "y", "lit"][Number(r[15])],
                last: r[17] ? Number(r[16]) : null, count: Number(r[17])
            }
        },
        inspect(boundary) {
            if (!validBoundary(boundary) || !api.mote_inspect(id, boundary, scratch, 20))
                throw new RangeError("Missing Mote boundary.")
            const r = new BigUint64Array(api.memory.buffer, scratch, 20)
            return {
                boundary, original: observation(r, 1), replay: r[10] ? observation(r, 11) : null,
                input: input(r, 0), replay_input: input(r, 10)
            }
        },
        explain(boundary) {
            if (!validBoundary(boundary)) throw new RangeError("Missing Mote boundary.")
            const size = api.mote_explain(id, boundary, file, maxRecordingBytes)
            if (size <= 0 || size > maxRecordingBytes) throw new RangeError("Cannot explain this Mote boundary.")
            const bytes = new Uint8Array(api.memory.buffer, file, size)
            return JSON.parse(new TextDecoder("utf-8", {fatal: true}).decode(bytes))
        },
        // Like pixels(), this RGBA view expires on the next call.
        recordingPixels(side, boundary) {
            if (!validBoundary(boundary) || !api.mote_recording_paint(id, sideCode(side), boundary, scratch, area))
                throw new RangeError("Missing Mote boundary.")
            return new Uint8ClampedArray(api.memory.buffer, scratch, area * 4)
        },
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
