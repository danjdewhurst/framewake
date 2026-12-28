// The engine emits compact JSON with unsigned decimal lamp masks. Quote
// large masks before parsing so a Number conversion cannot round off bit 0.
// Keep safe masks numeric, just as for observations read from Wasm memory.
function mask(bits) {
    return bits <= Number.MAX_SAFE_INTEGER ? Number(bits) : bits
}

export function parseReport(text) {
    const quoted = text.replace(/"lit":(\d{16,})/g, '"lit":"$1"')
    return JSON.parse(quoted, (key, value) =>
        key === "lit" && typeof value === "string" ? mask(BigInt(value)) : value)
}

// One instance per game. State and pixels share scratch space. Read the
// current buffer after each Wasm call because growth detaches old views.
export async function createMote(wasm) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
    for (const name of [
        "mote_new", "mote_width", "mote_height", "mote_lamp_count", "mote_event", "mote_aim", "mote_advance",
        "mote_state", "mote_paint", "mote_max_bytes", "mote_save", "mote_open", "mote_rules", "mote_active_rules", "mote_diff", "mote_inspect", "mote_explain",
        "mote_replace_input", "mote_open_lamp_trial", "mote_lamp_evidence", "mote_open_pair", "mote_close_pair", "mote_pair_at", "mote_pair_gap", "mote_pair_paint",
        "mote_recording_paint", "mote_can_take", "mote_take_control", "mote_finish_trial", "mote_in_trial"
    ])
        if (typeof api[name] !== "function") throw new Error("Rebuild mote.wasm before making the page.")
    api.__wasm_call_ctors()
    const id = api.mote_new()
    const width = api.mote_width(), height = api.mote_height()
    const area = width * height
    const lampCount = api.mote_lamp_count()
    const maxRecordingBytes = api.mote_max_bytes()
    // Keep the 18-word open result separate from its input slice.
    // Both rule sets fit in 8 KiB even with 64 pairs of signed i32 coordinates each.
    const rulesLimit = 8192
    const capacity = Math.max(area * 4, rulesLimit + maxRecordingBytes, 20 * 8)
    const scratch = api.blood_alloc(capacity, 16) >>> 0
    let extra = 0
    const file = scratch + 18 * 8
    if (!id || !scratch) throw new Error("Cannot start Mote.")

    function recordingSize(bytes) {
        if (Reflect.get(Uint8Array.prototype, Symbol.toStringTag, bytes) !== "Uint8Array")
            throw new TypeError("Expected Uint8Array recording bytes.")
        // A subclass may shadow length. Never read an old suffix from Wasm scratch.
        const size = Reflect.get(Uint8Array.prototype, "length", bytes)
        if (!Number.isInteger(size) || size <= 0 || size > maxRecordingBytes) throw new RangeError("Invalid .mote size.")
        return size
    }
    function stableBytes(bytes) {
        // Either source can overlap either destination or detach on allocation.
        return Reflect.get(Uint8Array.prototype, "buffer", bytes) === api.memory.buffer
            ? new Uint8Array(bytes) : bytes
    }
    function readJSON(address, size) {
        const bytes = new Uint8Array(api.memory.buffer, address, size)
        const text = new TextDecoder("utf-8", {fatal: true}).decode(bytes)
        return lampCount <= 53 ? JSON.parse(text) : parseReport(text)
    }
    function compare(left, right, retain) {
        const a = recordingSize(left), b = recordingSize(right)
        left = stableBytes(left)
        right = stableBytes(right)
        // The fixed report contains only the first differing states and inputs.
        // Most pairs fit alongside it in scratch. Reserve overflow space once.
        const limit = 1024
        let second = scratch + a
        if (a + b + limit > capacity) {
            if (!extra) extra = api.blood_alloc(maxRecordingBytes + limit, 16) >>> 0
            if (!extra) throw new Error("Cannot allocate Mote comparison space.")
            second = extra
        }
        new Uint8Array(api.memory.buffer, scratch, a).set(left)
        new Uint8Array(api.memory.buffer, second, b).set(right)
        const size = retain
            ? api.mote_open_pair(id, scratch, a, second, b, second + b, limit)
            : api.mote_diff(scratch, a, second, b, second + b, limit)
        if (size <= 0 || size > limit) throw new Error("Invalid .mote recording or incompatible rules.")
        return readJSON(second + b, size)
    }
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
            lit: mask(words[at + 3]), won: !!words[at + 4]
        }
    }
    function input(words, at) {
        return words[at] === 2n ? {
            left: !!words[at + 6], right: !!words[at + 7],
            up: !!words[at + 8], down: !!words[at + 9]
        } : null
    }

    return {
        width, height, lampCount, maxRecordingBytes,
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
            const code = side === "live" ? 0 : side === "previous" ? 3 : side === "lamp" ? 4 : sideCode(side)
            const size = api.mote_save(id, code, file, maxRecordingBytes)
            if (size === -2) throw new RangeError("Play exceeded the recording limit. This flight cannot be saved.")
            if (size === -3) throw new Error("Cannot save this run in MOTR.")
            if (size <= 0 || size > maxRecordingBytes) throw new Error("Cannot save this Mote recording.")
            return new Uint8Array(api.memory.buffer, file, size).slice()
        },
        replaceInput(index, mask) {
            if (!validBoundary(index) || !Number.isInteger(mask) || mask < 0 || mask > 15)
                throw new RangeError("Invalid Mote input index or direction mask.")
            const size = api.mote_replace_input(id, index, mask, file, maxRecordingBytes)
            if (size <= 0 || size > maxRecordingBytes)
                throw new RangeError("Expected a reachable input and a different direction mask.")
            return new Uint8Array(api.memory.buffer, file, size).slice()
        },
        activeRules() {
            const written = api.mote_active_rules(id, scratch, rulesLimit)
            if (written <= 0 || written > rulesLimit) throw new Error("Open a Mote recording first.")
            return readJSON(scratch, written)
        },
        rules(bytes) {
            const size = recordingSize(bytes)
            // TypedArray.set handles overlapping views before Wasm can grow memory.
            new Uint8Array(api.memory.buffer, scratch, size).set(bytes)
            const written = api.mote_rules(scratch, size, scratch + size, rulesLimit)
            if (written <= 0 || written > rulesLimit) throw new Error("Invalid .mote recording.")
            return readJSON(scratch + size, written)
        },
        diff(left, right) { return compare(left, right, false) },
        openLampTrial(lamp, x, y) {
            // Reject coercions and wrapping before crossing the Wasm ABI.
            if (!Number.isInteger(lamp) || lamp < 0 || lamp > 0xffffffff ||
                !Number.isInteger(x) || x < 0 || x >= width || !Number.isInteger(y) || y < 0 || y >= height)
                throw new RangeError("Choose a lantern and a whole pixel inside the pond.")
            const size = api.mote_open_lamp_trial(id, lamp, x, y, scratch, capacity)
            if (size <= 0 || size > capacity) throw new Error("Cannot try this move. Choose a new lantern position.")
            return readJSON(scratch, size)
        },
        openPair(left, right) { return compare(left, right, true) },
        closePair() {
            if (!api.mote_close_pair(id)) throw new Error("Cannot close the Mote pair.")
        },
        pairAt(boundary) {
            if (!validBoundary(boundary)) throw new RangeError("Missing Mote boundary.")
            const size = api.mote_pair_at(id, boundary, scratch, capacity)
            if (size <= 0 || size > capacity) throw new RangeError("Missing Mote boundary.")
            return readJSON(scratch, size)
        },
        lampEvidence(boundary) {
            if (!validBoundary(boundary)) throw new RangeError("Missing Mote boundary.")
            const size = api.mote_lamp_evidence(id, boundary, scratch, capacity)
            if (size <= 0 || size > capacity) throw new RangeError("No lantern preview at this boundary.")
            return readJSON(scratch, size)
        },
        pairGap(boundary) {
            if (!validBoundary(boundary)) throw new RangeError("Expected a shared Mote boundary.")
            const size = api.mote_pair_gap(id, boundary, scratch, capacity)
            if (size <= 0 || size > capacity) throw new RangeError("Expected a shared Mote boundary.")
            return readJSON(scratch, size)
        },
        // Copy this view before painting the other side.
        pairPixels(side, boundary) {
            const code = side === "left" ? 1 : side === "right" ? 2 : 0
            if (!code || !validBoundary(boundary) || !api.mote_pair_paint(id, code, boundary, scratch, area))
                throw new RangeError("Missing Mote boundary or invalid side.")
            return new Uint8ClampedArray(api.memory.buffer, scratch, area * 4)
        },
        open(bytes) {
            if (api.mote_in_trial(id)) throw Error("Keep or discard the trial first.")
            const size = recordingSize(bytes)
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
            return readJSON(file, size)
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
                lit: mask(s[3]), won: !!s[4], focused: !!s[5]
            }
        },
        // The returned RGBA view is valid until the next call.
        pixels() {
            if (!api.mote_paint(id, scratch, area)) throw new Error("Cannot paint Mote.")
            return new Uint8ClampedArray(api.memory.buffer, scratch, area * 4)
        }
    }
}
