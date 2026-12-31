// One scratch allocation per Wasm instance. A frame view expires on the
// next call. A saved recording is an independent copy.
export async function createDoors(wasm) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
    api.__wasm_call_ctors()
    const capacity = 4 * 1024 * 1024
    const scratch = api.blood_alloc(capacity, 16) >>> 0
    if (!scratch) throw new Error("Could not allocate the replay buffer.")
    const decoder = new TextDecoder("utf-8", {fatal: true})
    const word = n => Number.isInteger(n) && n >= 0 && n <= 0xffffffff
    function exact(_, n) {
        if (typeof n === "number" && !Number.isSafeInteger(n))
            throw new RangeError("Use the native reader for wide integers.")
        return n
    }
    function read(n) {
        if (n < 1 || n > capacity) throw new Error("Incomplete response.")
        return new Uint8Array(api.memory.buffer, scratch, n)
    }
    let owner = 0n
    // One allocator per game for all sessions opened by this instance.
    // Importing a prefix must reserve its header run, even before any births.
    const latest = new Map()
    return function open(game, source) {
        if (game !== 1 && game !== 2) throw new RangeError("Unknown project.")
        let length = 0
        if (source !== undefined) {
            if (!(source instanceof Uint8Array)) throw new TypeError("Expected FWRN bytes.")
            length = Reflect.get(Uint8Array.prototype, "length", source)
            if (!length || length > capacity) throw new RangeError("Invalid recording size.")
            new Uint8Array(api.memory.buffer, scratch, length).set(source)
        }
        const id = api.doors_open(game, ++owner, scratch, length)
        if (!id) throw new Error("This recording could not be verified for this game.")
        const action = op => Boolean(api.doors_action(id, op))
        const query = () => JSON.parse(decoder.decode(read(api.doors_query(id, scratch, capacity))), exact)
        try {
            latest.set(game, Math.max(latest.get(game) ?? 0, query().at.run))
        } catch (error) {
            api.doors_close(id)
            throw error
        }
        return {
            close: () => Boolean(api.doors_close(id)),
            query,
            save: (original = false) => read(api.doors_save(id, original, scratch, capacity)).slice(),
            paint() {
                const count = game === 1 ? 320 * 180 : 480 * 270
                if (!api.doors_paint(id, scratch, count)) throw new Error("Frame unavailable.")
                return new Uint8ClampedArray(api.memory.buffer, scratch, 4 * count)
            },
            seek: at => word(at) && Boolean(api.doors_seek(id, at)),
            clock(elapsed) {
                if (!Number.isSafeInteger(elapsed) || elapsed < -1) throw new RangeError("Invalid elapsed nanoseconds.")
                const due = api.doors_clock(id, BigInt(elapsed))
                if (due < 0) throw new Error("Clock unavailable.")
                return due
            },
            step: () => action(18),
            branch(fresh = latest.get(game) + 1) {
                if (!Number.isSafeInteger(fresh) || fresh <= latest.get(game) ||
                    !api.doors_branch(id, BigInt(fresh))) return false
                latest.set(game, fresh)
                return true
            },
            discard: () => action(20),
            move: mask => word(mask) && mask <= 15 && action(mask),
            enter: () => action(16),
            restart: () => action(17),
            load(tick, restart = false) {
                if (!word(tick) || typeof restart !== "boolean") return null
                const ticket = api.doors_load(id, tick, restart, scratch, 5)
                if (!ticket) return null
                const [project, level, rev, image, artRev] = new Uint32Array(api.memory.buffer, scratch, 5)
                return {
                    layout: {project, id: level, revision: rev},
                    art: {project, id: image, revision: artRev},
                    complete: key => word(key?.project) && word(key.id) && word(key.revision) &&
                        Boolean(api.doors_complete(id, ticket, key.project, key.id, key.revision)),
                    cancel: () => Boolean(api.doors_finish(id, ticket, false)),
                    commit: () => Boolean(api.doors_finish(id, ticket, true))
                }
            }
        }
    }
}
