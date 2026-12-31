// The adapter module is loaded only on entering the project view. No game
// code, scripts or URLs are read from a project file.
export const PROJECT_FILE_LIMIT = 4194304
export const LEVEL_FILE_LIMIT = 1048576
export const PROJECT_CASE_LIMIT = 524288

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
    function runSuite(entries) {
        const handle = api.project_suite_new()
        if (!handle) throw new Error("Cannot start the regression suite.")
        try {
            for (const {name, data} of entries) {
                const key = encoder.encode(name)
                const readable = data instanceof Uint8Array && data.length <= PROJECT_CASE_LIMIT
                const size = key.length + (readable ? data.length : 0)
                if (key.length > 255) throw new Error("Case filename exceeds 255 bytes.")
                const buffer = bytes(size)
                buffer.set(key)
                if (readable) buffer.set(data, key.length)
                if (!api.project_suite_add(handle, key.length, readable, scratch, size))
                    throw new Error("Supply up to 128 .fwcase files in bytewise filename order.")
            }
            const size = api.project_suite_report(handle, scratch, PROJECT_FILE_LIMIT)
            if (size < 1) throw new Error("Choose a nonempty suite with a report up to 4 MiB.")
            return json(size)
        } finally { api.project_suite_close(handle) }
    }
    function openFailure(item) {
        const data = encoder.encode(JSON.stringify(item, exact))
        if (data.length > 65536) throw new Error("The failure entry is too large.")
        bytes(data.length).set(data)
        const id = api.project_failure(BigInt(nextProjectRun++), scratch, data.length)
        if (!id) throw new Error("This build could not reproduce the reported difference.")
        return session(id)
    }
    function failureList(data, name) {
        const report = /\.fwcase$/i.test(name) ? runSuite([{name: name.replace(/\.fwcase$/i, ".fwcase"), data}]) :
            JSON.parse(decoder.decode(data), exact)
        if (report?.kind !== "framewake-suite" || report.version !== 1 ||
            !Array.isArray(report.cases) || !report.cases.length || report.cases.length > 128 ||
            report.cases.some(c => typeof c?.name !== "string" || !["pass", "failure", "missing"].includes(c.status)) ||
            ["pass", "failure", "missing"].some(s => report[s] !== report.cases.filter(c => c.status === s).length))
            throw new Error("Choose a version 1 Framewake suite report.")
        if (!report.failure) throw new Error(report.missing ?
            "Missing evidence. There is no observed difference to open." : "All cases passed. No difference to open.")
        return {report, failed: report.cases.filter(c => c.status === "failure")}
    }
    function open(source) {
        const file = source instanceof Uint8Array
        if (file && (!source.length || source.length > PROJECT_FILE_LIMIT))
            throw new RangeError("Choose a nonempty file up to 4 MiB.")
        if (!file && !games.some(item => item.id === source)) throw new Error("Unknown game.")
        if (file) bytes(source.length).set(source)
        const id = api.project_open(file ? 0 : source, BigInt(nextProjectRun++), scratch, file ? source.length : 0)
        if (!id) throw new Error("Incompatible or damaged project. The previous run is unchanged.")
        return session(id)
    }
    function session(id) {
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
    // Use disjoint regions of the existing scratch area when a request
    // needs input and output at once. Always refresh views after Wasm calls.
    const input = scratch + LEVEL_FILE_LIMIT
    function writeLevel(value) {
        const data = value instanceof Uint8Array ? value : encoder.encode(value)
        if (data.length > LEVEL_FILE_LIMIT) throw new RangeError("Choose a project up to 1 MiB.")
        new Uint8Array(api.memory.buffer, input, data.length).set(data)
        return data.length
    }
    const encode = request => writeLevel(JSON.stringify(request, exact))
    function level(mode, data, source = 0n) {
        const id = api.project_level_open(mode, BigInt(nextProjectRun++), source, input, writeLevel(data))
        if (!id) throw new Error(mode === 2 || mode === 4 ? "Use a project name of 1 to 40 characters." :
            "Cannot open this project. Check the format, scene IDs, parent links, template sources and bounds.")
        const close = () => Boolean(api.project_level_close(id))
        const query = (kind, scene = 0) => api.project_level_query(id, kind, scene, scratch, LEVEL_FILE_LIMIT)
        try {
            const catalogue = json(query(3))
            let state = json(query(0))
            function refresh() { return state = json(query(0)) }
            function send(action, at = state.at) {
                const error = api.project_level_command(id, input, encode({at, action}))
                if (error) throw new Error([
                    "", "The scene changed. Select the object again.",
                    "No change made. Check the name, dimensions, group and player position. Keep template branches intact.",
                    "This project can hold 16 scenes and 128 objects per scene.",
                    "Place one player clear of walls and thorns to play this scene.",
                    "Pause or stop play before making this change.", "That object or scene is no longer here."
                ][error] || "Invalid scene command.")
                return refresh()
            }
            return {
                catalogue, close, send, query: () => json(query(0)),
                get state() { return state },
                edit: (op, at) => send({Edit: {0: op}}, at),
                fork: name => level(4, name, id),
                inheritance: () => json(query(5)),
                effects: fields => json(api.project_level_effects(id, input, encode(fields), scratch, LEVEL_FILE_LIMIT)),
                recording() {
                    const size = query(6)
                    if (size <= 0) throw new Error("Cannot save the complete playtest. Start a new run.")
                    return read(size).slice()
                },
                projectFile: () => read(query(1)).slice(),
                sceneFile(scene = state.active) {
                    if (!state.files.some(item => item.id === scene)) throw new Error("Unknown scene.")
                    return read(query(2, scene)).slice()
                },
                prepare(previous) {
                    const n = api.project_level_prepare(id, previous !== undefined, input,
                        writeLevel(previous ?? ""), scratch, LEVEL_FILE_LIMIT)
                    if (!n) throw new Error("Another save exists or changed. Open it or save a copy under a new name.")
                    return {at: state.at, text: decoder.decode(read(n))}
                },
                acknowledge(at) {
                    if (!api.project_level_ack(id, input, encode(at)))
                        throw new Error("A different version was saved. Reopen it or save a copy.")
                    return refresh()
                },
                preview(request) {
                    return json(api.project_level_preview(id, input, encode(request), scratch, LEVEL_FILE_LIMIT))
                },
                advance(ns, held, pressed = 0) {
                    if (!Number.isSafeInteger(ns) || ns < 0 ||
                        ![held, pressed].every(n => Number.isInteger(n) && n >= 0 && n <= 15))
                        throw new RangeError("Invalid time or game input.")
                    const size = api.project_level_advance(id, BigInt(ns), held, pressed, scratch, LEVEL_FILE_LIMIT)
                    const {at, status, groups} = json(size)
                    if (status.mode !== "Playing") return refresh()
                    // Leave the full hierarchy in place. A pickup can affect
                    // several rows, so ask Blood which crystals were collected.
                    const taken = status.collected !== state.status.collected ? new Set(json(query(4))) : null
                    const before = state.status.position
                    let {nodes} = state
                    if (taken || status.position.x !== before.x || status.position.y !== before.y) {
                        nodes = nodes.map(n => {
                            if (n.id === status.player) return {...n, rect: status.position}
                            if (taken && n.kind === "Crystal") return {...n, taken: taken.has(n.id)}
                            if (!groups.length || n.kind !== "Group") return n
                            const group = groups.find(g => g.id === n.id)
                            return group ? {...n, rect: group.rect} : n
                        })
                    }
                    state = {...state, at, status, nodes}
                    return state
                },
                paint(target, tools = false) {
                    const count = catalogue.width * catalogue.height
                    if (target.length !== count * 4 || !api.project_level_paint(id, tools, scratch, count))
                        throw new Error("Cannot draw this scene.")
                    target.set(bytes(count * 4))
                }
            }
        } catch (error) {
            close()
            throw error
        }
    }
    function replay(data) {
        const id = api.project_take_open(input, writeLevel(data))
        if (!id) throw new Error("This is not a complete, compatible scene playtest.")
        return {
            close: () => Boolean(api.project_take_close(id)),
            seek(tick, target) {
                if (!Number.isSafeInteger(tick) || tick < 0 || tick > 0xffffffff ||
                    !(target instanceof Uint8ClampedArray) || target.length % 4 || target.length > LEVEL_FILE_LIMIT)
                    throw new RangeError("Invalid playtest tick or image.")
                const size = api.project_take_frame(id, tick, input, target.length / 4, scratch, LEVEL_FILE_LIMIT)
                if (size <= 0) throw new Error("Cannot replay this tick.")
                const frame = json(size)
                target.set(new Uint8Array(api.memory.buffer, input, target.length))
                return frame
            }
        }
    }
    return {
        games, open, runSuite, openFailure, failureList,
        levels: {
            replay,
            create: name => level(2, name),
            example: () => level(3, ""),
            open: (file, local = false) => level(local ? 1 : 0, file)
        },
        resetClock() { new Uint8Array(api.memory.buffer, carry, 16).fill(0) },
        ticks(ns) {
            if (!Number.isSafeInteger(ns) || ns < 0) throw new RangeError("Invalid replay time.")
            return api.project_clock(carry, 2, BigInt(ns))
        }
    }
}
