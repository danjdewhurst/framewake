// Reuse one buffer for the whole page. No VM state or view is retained by
// the UI. A successful edit replaces both lanes with one decoded report.
export async function createLedgeTrial(wasm) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
    if (typeof api.ledge_compare !== "function" || typeof api.ledge_terrain !== "function")
        throw new Error("Rebuild ledges.wasm.")
    api.__wasm_call_ctors()
    const capacity = 16384
    const address = api.blood_alloc(capacity, 16) >>> 0
    if (!address) throw new Error("Cannot allocate space for the comparison.")
    const decoder = new TextDecoder("utf-8", {fatal: true})

    const validWidth = width => Number.isInteger(width) && width >= 1 && width <= 28
    function compare(width, press) {
        // The Wasm ABI silently truncates fractions and wraps large integers.
        if (arguments.length !== 2 || !validWidth(width) ||
            !Number.isInteger(press) || press < 7 || press > 18)
            throw new RangeError("Choose a width from 1 to 28 and a jump tick from 7 to 18.")
        const length = api.ledge_compare(width, press, address, capacity)
        if (length <= 0 || length > capacity) throw new Error("Could not replay the jump.")
        const bytes = new Uint8Array(api.memory.buffer, address, length)
        const report = JSON.parse(decoder.decode(bytes))
        if (report.press !== press || report.ledge.width !== width ||
            [report.original, report.trial].some(run => run.boundaries.length !== 23 || run.ticks.length !== 22))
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
    // Keep the original await createLedgeTrial(wasm) callable.
    compare.terrain = terrain
    return compare
}
