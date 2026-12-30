// The two deterministic examples use small IDs. Never silently round a wider
// recording identity into the address of a different entity.
export async function createInspector(wasm) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
    api.__wasm_call_ctors()
    const capacity = 65536, area = 480 * 270
    const scratch = api.blood_alloc(area * 4, 16) >>> 0
    if (!scratch) throw new Error("Cannot allocate the inspection buffer.")
    const decoder = new TextDecoder("utf-8", {fatal: true}), encoder = new TextEncoder()
    function exact(_key, value) {
        if (typeof value === "number" && !Number.isSafeInteger(value))
            throw new RangeError("This value needs a full-width integer reader.")
        return value
    }
    const lastRun = new Map()
    return function open(game) {
        const run = (lastRun.get(game) ?? 0) + 1
        if (![1, 2].includes(game) || !Number.isSafeInteger(run)) throw new RangeError("Invalid game or run.")
        const id = api.inspect_open(game, BigInt(run))
        if (!id) throw new Error("Cannot open this game.")
        lastRun.set(game, run)
        return {
            close: () => Boolean(api.inspect_close(id)),
            query() {
                const n = api.inspect_query(id, scratch, capacity)
                if (n <= 0 || n > capacity) throw new Error("Incomplete observation.")
                return JSON.parse(decoder.decode(new Uint8Array(api.memory.buffer, scratch, n)), exact)
            },
            edit(batch) {
                const bytes = encoder.encode(JSON.stringify(batch, exact))
                if (bytes.length > capacity) return false
                new Uint8Array(api.memory.buffer, scratch, bytes.length).set(bytes)
                return Boolean(api.inspect_edit(id, scratch, bytes.length))
            },
            step: () => Boolean(api.inspect_step(id)),
            seek: at => Number.isInteger(at) && at >= 0 && at <= 0xffffffff && Boolean(api.inspect_seek(id, at)),
            discard: () => Boolean(api.inspect_discard(id)),
            // The view expires on the next call, including a query or an edit.
            paint(width, height) {
                const count = width * height
                if (!Number.isSafeInteger(count) || count <= 0 || count > area || !api.inspect_paint(id, scratch, count))
                    throw new Error("Cannot paint this boundary.")
                return new Uint8ClampedArray(api.memory.buffer, scratch, 4 * count)
            }
        }
    }
}
