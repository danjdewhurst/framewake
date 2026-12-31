// The adapter module is loaded only on entering the project view. No game
// code, scripts or URLs are read from a project file.
export const PROJECT_FILE_LIMIT = 4194304

// Commands carry the run number. Never reuse it when a host replaces a wrapper.
let nextProjectRun = 1

export async function createProjects(wasm) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
    api.__wasm_call_ctors()
    const scratch = api.blood_alloc(PROJECT_FILE_LIMIT, 16) >>> 0
    const carry = api.blood_alloc(16, 16) >>> 0
    if (!scratch || !carry) throw new Error("Cannot reserve the project workspace.")
    const decoder = new TextDecoder("utf-8", {fatal: true}), encoder = new TextEncoder()
    const bytes = n => new Uint8Array(api.memory.buffer, scratch, n)
    function exact(key, value) {
        if (typeof value === "number" && !Number.isSafeInteger(value))
            throw new RangeError("The browser needs an exact integer for this value.")
        return value
    }
    function read(length) {
        if (length <= 0 || length > PROJECT_FILE_LIMIT) throw new Error("Cannot read this project.")
        return bytes(length)
    }
    const json = n => JSON.parse(decoder.decode(read(n)), exact)
    const games = json(api.project_list(scratch, PROJECT_FILE_LIMIT))
    function open(source) {
        const file = source instanceof Uint8Array
        if (file && (!source.length || source.length > PROJECT_FILE_LIMIT))
            throw new RangeError("Choose a nonempty file up to 4 MiB.")
        if (!file && !games.some(item => item.id === source)) throw new Error("Unknown game.")
        if (file) bytes(source.length).set(source)
        const id = api.project_open(file ? 0 : source, BigInt(nextProjectRun++), scratch, file ? source.length : 0)
        if (!id) throw new Error("Incompatible or damaged project. The previous run is unchanged.")
        const query = kind => api.project_query(id, kind, scratch, PROJECT_FILE_LIMIT)
        const close = () => Boolean(api.project_close(id))
        try {
            const scene = json(query(0))
            let state = json(query(1))
            return {
                scene, close, query: () => json(query(1)),
                explain: () => state.input === null ? null : json(query(5)),
                evidence: () => json(query(6)),
                get state() { return state },
                send(action, at = state.at) {
                    const data = encoder.encode(JSON.stringify({at, action}, exact))
                    if (data.length > 65536) throw new RangeError("Too many edits in one request.")
                    bytes(data.length).set(data)
                    const error = api.project_command(id, scratch, data.length)
                    if (error) throw new Error([
                        "", "Selection changed. Check the current boundary and try again.",
                        "Choose Trial to edit this run.", "No values changed.",
                        "Check each field and its allowed range.",
                        "The game rejected this change. Check the scene and input."
                    ][error] || "Invalid project request.")
                    state = json(query(1))
                    return state
                },
                recording: (trial = false) => read(query(trial ? 3 : 2)).slice(),
                save: () => read(query(4)).slice(),
                paint(target) {
                    const count = scene.width * scene.height
                    if (target.length !== count * 4 || !api.project_paint(id, scratch, count))
                        throw new Error("Cannot draw this selection.")
                    target.set(bytes(count * 4))
                }
            }
        } catch (error) {
            close()
            throw error
        }
    }
    return {
        games, open,
        resetClock() { new Uint8Array(api.memory.buffer, carry, 16).fill(0) },
        ticks(ns) {
            if (!Number.isSafeInteger(ns) || ns < 0) throw new RangeError("Invalid replay time.")
            return api.project_clock(carry, 2, BigInt(ns))
        }
    }
}
