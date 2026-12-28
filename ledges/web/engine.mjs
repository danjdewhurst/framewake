// Keep input and output in separate halves of one reusable buffer.
// A successful operation replaces both lanes with one decoded report.
export async function createLedgeTrial(wasm) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
    if (["ledge_compare", "ledge_terrain", "ledge_reopen", "ledge_retry", "ledge_recording"].some(k => typeof api[k] !== "function"))
        throw new Error("Rebuild ledges.wasm.")
    api.__wasm_call_ctors()
    const capacity = 16384
    const address = api.blood_alloc(2 * capacity, 16) >>> 0
    if (!address) throw new Error("Cannot allocate space for the comparison.")
    const decoder = new TextDecoder("utf-8", {fatal: true})

    const input = address + capacity
    function upload(bytes) {
        if (!(bytes instanceof Uint8Array) || bytes.length < 1 || bytes.length > capacity)
            throw new RangeError("Choose a Ledge lab JSON file up to 16 KiB.")
        new Uint8Array(api.memory.buffer, input, bytes.length).set(bytes)
        return bytes.length
    }

    function read(length) {
        if (length <= 0 || length > capacity) throw new Error("Could not verify the jump. Use an unchanged Ledge lab JSON file.")
        const report = JSON.parse(decoder.decode(new Uint8Array(api.memory.buffer, address, length)))
        if ([report.original, report.trial].some(run => run.boundaries.length !== 23 || run.ticks.length !== 22))
            throw new Error("Incomplete comparison. Rebuild ledges.wasm.")
        return report
    }

    const validWidth = width => Number.isInteger(width) && width >= 1 && width <= 28
    function compare(width, press) {
        // The Wasm ABI silently truncates fractions and wraps large integers.
        if (arguments.length !== 2 || !validWidth(width) ||
            !Number.isInteger(press) || press < 7 || press > 18)
            throw new RangeError("Choose a width from 1 to 28 and a jump tick from 7 to 18.")
        const report = read(api.ledge_compare(width, press, address, capacity))
        if (report.press !== press || report.ledge.width !== width)
            throw new Error("Incomplete comparison. Rebuild ledges.wasm.")
        return report
    }

    function terrain(width) {
        if (arguments.length !== 1 || !validWidth(width))
            throw new RangeError("Choose a width from 1 to 28.")
        const length = api.ledge_terrain(width, address, capacity)
        if (length <= 0 || length > capacity) throw new Error("Could not save the map.")
        // A later comparison reuses this buffer, so give the caller an owned copy.
        return new Uint8Array(api.memory.buffer, address, length).slice()
    }
    // Keep the original comparison callable for existing integrations.
    compare.terrain = terrain
    compare.reopen = function(bytes) {
        if (arguments.length !== 1) throw new RangeError("Open one JSON file.")
        return read(api.ledge_reopen(input, upload(bytes), address, capacity))
    }
    compare.retry = function(bytes, rule, ticks) {
        if (arguments.length !== 3 || (rule !== "grace" && rule !== "buffer") ||
            !Number.isInteger(ticks) || ticks < 0 || ticks > 6)
            throw new RangeError("Choose grace or buffer and 0 to 6 ticks.")
        return read(api.ledge_retry(input, upload(bytes), Number(rule === "buffer"), ticks, address, capacity))
    }
    compare.recording = function(bytes, side) {
        if (arguments.length !== 2 || (side !== "A" && side !== "B"))
            throw new RangeError("Choose runner A or B.")
        const length = api.ledge_recording(input, upload(bytes), Number(side === "B"), address, capacity)
        if (length <= 0 || length > capacity)
            throw new Error("Could not verify the source for this recording.")
        return new Uint8Array(api.memory.buffer, address, length).slice()
    }
    return compare
}
