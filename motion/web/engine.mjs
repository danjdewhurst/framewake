const capacity = 1_132_721 // MOVEMENT_RECORDING_LIMIT
const traceWords = 2 + (5 + 4) * 36_000
const fields = ["position.x", "position.y", "velocity.x", "velocity.y",
    "grounded", "ceiling", "wall", "jumped", "grace", "pending"]
// An own length property can hide a short view. TypedArray.set copies the
// internal element count, so the verifier must use that same count.
const lengthOf = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(Uint8Array.prototype), "length").get
const supports = ["unsupported", "ground", "grace"]
const jumps = ["none", "press", "buffer"]

// Read only verified FWMR bytes. The engine supplies the decisions that the
// recording omits. A tick's resolved movement is the following pose's velocity.
function decode(bytes, trace) {
    const data = new DataView(bytes.buffer)
    const signed = offset => data.getInt32(offset, true)
    const unsigned = offset => data.getUint32(offset, true)
    const pair = offset => ({x: signed(offset), y: signed(offset + 4)})
    const ticks = trace(0)
    const map = 52
    const inputs = map + unsigned(8)
    const poses = []
    for (let boundary = 0; boundary <= ticks; boundary++) {
        const at = inputs + ticks + 25 * boundary
        const flags = bytes[at + 24]
        const mask = bytes[inputs + boundary]
        const step = 2 + 5 * boundary
        poses.push({
            boundary, position: pair(at), velocity: pair(at + 8),
            grounded: !!(flags & 1), ceiling: !!(flags & 2),
            wall: !!(flags & 4), jumped: !!(flags & 8),
            grace: unsigned(at + 16), pending: unsigned(at + 20),
            next: boundary === ticks ? null : {
                tick: boundary,
                input: {left: !!(mask & 1), right: !!(mask & 2), jump: !!(mask & 4)},
                support: supports[trace(step)], jump: jumps[trace(step + 1)],
                requested: {x: trace(step + 2), y: trace(step + 3)},
                resolved: pair(at + 25 + 8), walked_off: trace(step + 4) === 1
            }
        })
    }
    // Reuse one empty result across back-to-back misses. The worker can
    // otherwise copy 36,000 identical objects before displaying a recording.
    const blocked = Object.freeze({earlier: null, later: null})
    const timings = new Map()
    for (let i = 0; i < trace(1); i++) {
        const row = 2 + ticks * 5 + i * 4
        const earlier = trace(row + 1), later = trace(row + 2), launch = trace(row + 3)
        timings.set(trace(row), earlier < 0 && later < 0 ? blocked : {
            earlier: earlier < 0 ? null : {press_tick: earlier, launch_tick: earlier, source: "press"},
            later: later < 0 ? null : {press_tick: later, launch_tick: launch, source: later === launch ? "press" : "buffer"}
        })
    }
    return {
        bytes, ticks, timings, size: pair(24),
        terrain: {
            columns: unsigned(map + 8), rows: unsigned(map + 12),
            cell: pair(map + 16), origin: pair(map + 24), frames: data.getUint16(map + 32, true)
        },
        rules: {
            speed: signed(32), gravity: signed(36), jump_speed: signed(40),
            grace: unsigned(44), buffer: unsigned(48)
        },
        poses
    }
}

export async function createMotion(wasm) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
    if (["motion_inspect", "motion_retry", "motion_retime", "motion_set", "motion_truncate", "motion_compare"].some(k => typeof api[k] !== "function"))
        throw new Error("Rebuild motion.wasm.")
    api.__wasm_call_ctors()

    // Two recordings share one allocation with the aligned trace/summary area.
    // Recreate views after engine calls because Wasm memory can grow.
    const output = api.blood_alloc(4 * traceWords + 2 * capacity, 16) >>> 0
    if (!output) throw new Error("Cannot allocate space for movement recordings.")
    const left = output + 4 * traceWords
    const right = left + capacity

    function upload(address, bytes) {
        const length = bytes instanceof Uint8Array ? lengthOf.call(bytes) : 0
        if (!length || length > capacity)
            throw new RangeError(`Choose a movement recording up to ${capacity} bytes.`)
        new Uint8Array(api.memory.buffer, address, length).set(bytes)
        return length
    }

    function check(address, length) {
        const status = api.motion_inspect(address, length, output, traceWords)
        const data = new DataView(api.memory.buffer, output, 4 * traceWords)
        const trace = index => data.getInt32(4 * index, true)
        if (status === 0)
            throw new Error(`Replay differs at boundary ${trace(0)} in ${fields[trace(1)]}.`)
        if (status !== 1) throw new Error("Invalid movement recording.")
        return trace
    }

    function read(address, length) {
        const trace = check(address, length)
        return decode(new Uint8Array(api.memory.buffer, address, length).slice(), trace)
    }

    function open(bytes) {
        if (arguments.length !== 1) throw new RangeError("Open one movement recording.")
        return read(left, upload(left, bytes))
    }

    function trial(bytes, operation, ...args) {
        const length = upload(left, bytes)
        const written = operation(left, length, ...args, right, capacity)
        if (written <= 0 || written > capacity) {
            // Verify again to distinguish a bad recording from a rejected edit.
            check(left, length)
            throw new Error("Cannot replay that change.")
        }
        return read(right, written)
    }

    function retry(bytes, rule, ticks) {
        if (arguments.length !== 3 || (rule !== "grace" && rule !== "buffer") ||
            !Number.isInteger(ticks) || ticks < 0 || ticks > 0xffffffff)
            throw new RangeError("Choose grace or buffer and 0 to 4294967295 ticks.")
        return trial(bytes, api.motion_retry, Number(rule === "buffer"), ticks)
    }

    function retime(bytes, from, to) {
        // Wasm i32 parameters would otherwise truncate or wrap invalid ticks.
        if (arguments.length !== 3 || ![from, to].every(n => Number.isInteger(n) && n >= 0 && n < 36_000))
            throw new RangeError("Choose two recorded ticks.")
        return trial(bytes, api.motion_retime, from, to)
    }

    function setInput(bytes, tick, mask) {
        if (arguments.length !== 3 || !Number.isInteger(tick) || tick < 0 || tick >= 36_000 ||
            !Number.isInteger(mask) || mask < 0 || mask > 7)
            throw new RangeError("Choose a tick from 0 to 35999 and a button mask from 0 to 7.")
        return trial(bytes, api.motion_set, tick, mask)
    }

    function truncate(bytes, boundary) {
        if (arguments.length !== 2 || !Number.isInteger(boundary) || boundary < 0 || boundary > 36_000)
            throw new RangeError("Choose a boundary from 0 to 36000.")
        return trial(bytes, api.motion_truncate, boundary)
    }

    function comparePair(leftBytes, rightBytes) {
        if (arguments.length !== 2) throw new RangeError("Compare two movement recordings.")
        const a = upload(left, leftBytes)
        const b = upload(right, rightBytes)
        if (api.motion_compare(left, a, right, b, output, 12) !== 1) {
            check(left, a)
            check(right, b)
            throw new Error("Cannot compare movement recordings.")
        }
        const data = new DataView(api.memory.buffer, output, 48)
        const word = index => data.getInt32(4 * index, true)
        const comparison = {
            common_through: word(0), unmatched_a: word(1), unmatched_b: word(2),
            differences: word(3) === 0 ? null : {
                first: word(4), last: word(5), field: fields[word(6)], count: word(3)
            }
        }
        const decisions = {
            compared_ticks: word(0), unmatched_a: word(1), unmatched_b: word(2),
            different_ticks: word(7), last_difference: word(7) === 0 ? null : word(9),
            first_difference: word(7) === 0 ? null : {
                tick: word(8), a: jumps[word(10)], b: jumps[word(11)]
            }
        }
        return {comparison, decisions}
    }
    const compare = (...args) => comparePair(...args).comparison
    return {open, retry, retime, setInput, truncate, compare, comparePair}
}
