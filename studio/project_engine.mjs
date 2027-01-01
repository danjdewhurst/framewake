// The adapter module is loaded only on entering the project view. A recording
// or trial holds data only. A game module is Wasm that the developer built and
// chose. It has no imports, so it cannot reach the page, files or network.
export const PROJECT_FILE_LIMIT = 4194304
export const LEVEL_FILE_LIMIT = 1048576
export const PROJECT_CASE_LIMIT = 524288
export const GAME_MODULE_LIMIT = 16777216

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
    function readReport(data) {
        // Check the submitted bytes before JSON.parse can discard duplicate keys.
        if (data instanceof Uint8Array && data.length && data.length <= PROJECT_FILE_LIMIT) {
            bytes(data.length).set(data)
            if (api.project_suite_valid(scratch, data.length)) return json(data.length)
        }
        throw new Error("Choose a version 1 Framewake suite report.")
    }
    function failureList(data, name) {
        const report = /\.fwcase$/i.test(name) ? runSuite([{name: name.replace(/\.fwcase$/i, ".fwcase"), data}]) :
            readReport(data)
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
    function withTake(data, use) {
        const id = api.project_take_open(input, writeLevel(data))
        if (!id) return null
        try { return use(id) } finally { api.project_take_close(id) }
    }
    // Compare kept playtests with the draft. The handle holds its own copy of
    // the saved and edited projects. Close it after the next edit.
    function review(editor, items, all) {
        const id = api.project_review_open(editor)
        if (!id) throw new Error("Stop the playtest before checking edits.")
        const replay = (name, accepted) => {
            const size = api.project_review_replay(id, accepted, input, writeLevel(name), scratch, LEVEL_FILE_LIMIT)
            return size > 0 ? read(size).slice() : null
        }
        try {
            for (const {name, data} of items) {
                if (!withTake(data, take => api.project_review_add(id, take, all, input, writeLevel(name))))
                    throw new Error("Cannot check “" + name + "”. Remove it and add the playtest again.")
            }
            return {
                report: json(api.project_review_report(id, scratch, PROJECT_FILE_LIMIT)),
                // Both replay the recording added under this name.
                // A trial is the edited scene's run, even if it fails.
                trial: name => replay(name, false),
                // The recording to keep with an accepted edit, or null.
                accepted: name => replay(name, true),
                close: () => Boolean(api.project_review_close(id))
            }
        } catch (error) {
            api.project_review_close(id)
            throw error
        }
    }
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
                review: (items, all = false) => review(id, items, all),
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
        games, open, runSuite, openFailure, failureList, readReport,
        fileGame(data) {
            bytes(data.length).set(data)
            return api.project_file_game(scratch, data.length) >>> 0
        },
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

const clash = (a, b) => a.id === b.id || a.game.toLowerCase() === b.game.toLowerCase()

// The inspector builds one control per field from its kind and its value.
// Mirror Kind.check in inspection/schema.blood.
function checkValue(kind, value) {
    const only = item => {
        const entries = Object.entries(item)
        if (entries.length !== 1) throw new Error("Unexpected value.")
        return entries[0]
    }
    const whole = (low, high, ...items) => items.every(n => Number.isInteger(n) && n >= low && n <= high)
    const [type, cell] = only(value), [slot, now] = only(cell)
    const [name, rule] = typeof kind === "string" ? [kind] : only(kind)
    const range = {I32: [-0x80000000, 0x7fffffff], U32: [0, 0xffffffff]}[type]
    const ok = range ? rule && whole(...range, rule.min, rule.max) && whole(rule.min, rule.max, now) :
        type === "Bool" ? !rule && typeof now === "boolean" :
        type === "Asset" && rule && whole(1, Number.MAX_SAFE_INTEGER, rule.project, now.project, now.id, now.revision) &&
            now.project === rule.project
    if (slot !== "0" || name !== type || !ok) throw new Error("Unexpected value.")
}

// Check the parts of a scene and the state that Studio's panels read.
// The module checks the same things in Blood. Do not rely on that here.
export function checkProject({scene, state}, item) {
    const expect = ok => { if (!ok) throw new Error("Unexpected scene.") }
    const text = value => typeof value === "string" && value.trim() !== ""
    const list = value => { expect(Array.isArray(value)); return value }
    const key = id => id.birth_run + "." + id.serial
    expect(scene.version.game === item.id && scene.game === item.game && text(scene.name))
    expect([scene.width, scene.height].every(n => Number.isInteger(n) && n > 0) && scene.width * scene.height <= 129600)
    expect(list(scene.buttons).length > 0 && scene.buttons.length <= 8 && scene.buttons.every(text))
    expect(list(scene.events).every(text))
    const fields = new Map()
    for (const group of list(scene.groups)) {
        expect(text(group.name) && typeof group.hint === "string")
        for (const subject of list(group.subjects)) {
            expect(text(subject.name) && !fields.has(key(subject.id)))
            fields.set(key(subject.id), list(subject.fields))
            for (const field of subject.fields) {
                expect([field.name, field.component].every(text) && typeof field.unit === "string")
                const row = list(state.rows).find(row => key(row.entity) === key(subject.id) && row.field === field.id)
                checkValue(field.kind, row.value)
            }
        }
    }
    expect(fields.has(key(state.selection.entity)) && typeof state.status === "string")
    expect([state.end, state.inputs, state.at.boundary].every(Number.isSafeInteger))
    for (const {entity, rect} of list(state.bounds))
        expect(fields.has(key(entity)) && [rect.x, rect.y, rect.width, rect.height].every(Number.isInteger))
    for (const {Event: {kind, entity}} of list(state.events))
        expect(scene.events[kind - 1] && (!entity || fields.has(key(entity))))
}

// Validate everything about a chosen module before Studio lists it. Record,
// reopen and draw its demo to prove that its scene and its rules agree.
async function readGameModule(data, known) {
    const refuse = reason => { throw new Error(reason + " The open project is unchanged.") }
    if (!data.length || data.length > GAME_MODULE_LIMIT) refuse("Choose a game module up to 16 MiB.")
    let module
    try { module = await WebAssembly.compile(data) }
    catch { refuse("This file is not a complete WebAssembly module.") }
    if (WebAssembly.Module.imports(module).length) refuse("A game module cannot import host functions.")
    const names = new Set(WebAssembly.Module.exports(module)
        .filter(item => item.kind === (item.name === "memory" ? "memory" : "function")).map(item => item.name))
    const required = ["memory", "__wasm_call_ctors", "blood_alloc", ...["abi", "file_game", "list", "open", "close",
        "query", "command", "paint", "clock", "suite_new", "suite_add", "suite_report", "suite_close", "suite_valid",
        "failure"].map(name => "project_" + name)]
    const missing = required.filter(name => !names.has(name))
    if (missing.length) refuse("This is not a Framewake game module. Missing " + missing[0] + ".")
    const probe = await WebAssembly.instantiate(module)
    if (probe.exports.project_abi() !== 1) refuse("This game module needs a different version of Studio.")
    let engine
    try { engine = await createProjects(data) } catch { refuse("Cannot read the games in this module.") }
    if (!Array.isArray(engine.games) || !engine.games.length) refuse("This module has no games.")
    const seen = [...known]
    for (const item of engine.games) {
        if (typeof item?.game !== "string" || !item.game.trim() || typeof item.name !== "string" || !item.name.trim())
            refuse("A game in this module has no name.")
        const same = seen.find(other => clash(item, other))
        if (same) refuse(same.id === item.id ? "Game " + item.id + " is already open as " + same.game + "." :
            "A game named " + same.game + " is already open.")
        if (!Number.isInteger(item.id) || item.id < 1000 || item.id > 0xffffffff)
            refuse("Use a game number from 1000 up. Smaller numbers belong to Framewake.")
        seen.push(item)
        const opened = []
        try {
            const demo = engine.open(item.id)
            opened.push(demo)
            checkProject(demo, item)
            // Visit both ends, the way a person does with the slider.
            for (const boundary of [demo.state.end, 0]) {
                demo.send({Seek: {boundary}})
                checkProject(demo, item)
                demo.paint(new Uint8ClampedArray(demo.scene.width * demo.scene.height * 4))
                if (demo.state.at.boundary !== boundary) throw new Error("Different boundary.")
            }
            const bytes = demo.recording(), copy = engine.open(bytes)
            opened.push(copy)
            checkProject(copy, item)
            const again = copy.recording()
            if (engine.fileGame(bytes) !== item.id || bytes.length !== again.length ||
                bytes.some((byte, i) => byte !== again[i])) throw new Error("Different recording.")
        } catch { refuse("Cannot record and reopen " + item.game + " in this Studio.") }
        finally { for (const project of opened) project.close() }
    }
    return engine
}

// Present the built-in games and every opened module as one list. Each module
// keeps its own memory. A file goes to the game that its header names.
export async function createShelf(wasm) {
    const primary = await createProjects(wasm)
    const modules = [primary], games = [...primary.games]
    const owner = id => modules.find(engine => engine.games.some(item => item.id === id))
    function locate(id) {
        const engine = owner(id)
        if (!engine) throw new Error("Game " + id + " is not open. Open its game module (.wasm) first.")
        return engine
    }
    function decoded(data) {
        try { return JSON.parse(new TextDecoder("utf-8", {fatal: true}).decode(data)) } catch { return null }
    }
    return {
        ...primary, games,
        // Await the whole check, then add all of the games in one step. The
        // host can still remove them if it cannot show the first one.
        async install(data) {
            const engine = await readGameModule(data, games)
            return () => {
                // Another module can finish loading during this check.
                if (engine.games.some(item => games.some(other => clash(item, other))))
                    throw new Error("This game is already open. The open project is unchanged.")
                modules.push(engine)
                games.push(...engine.games)
                return {
                    games: engine.games,
                    remove() {
                        if (!modules.includes(engine)) return
                        modules.splice(modules.indexOf(engine), 1)
                        games.splice(0, games.length, ...games.filter(item => !engine.games.includes(item)))
                    }
                }
            }
        },
        open(source) {
            if (!(source instanceof Uint8Array)) return locate(source).open(source)
            const id = source.length && source.length <= PROJECT_FILE_LIMIT ? primary.fileGame(source) : 0
            return (id ? locate(id) : primary).open(source)
        },
        failureList(data, name) {
            // A case names one game. A report holds observations from the
            // wake tool that wrote it. It can also list foreign cases that
            // the tool refused. Those have a target but no observations.
            const content = decoded(data)
            const cases = Array.isArray(content?.cases) ? content.cases.filter(item => item?.observe) : []
            const ids = (content?.target ? [content] : cases).map(item => item.target?.game)
            const engines = new Set(ids.filter(Number.isInteger).map(locate))
            return (engines.size === 1 ? [...engines][0] : primary).failureList(data, name)
        },
        openFailure: item => locate(item.target.game).openFailure(item)
    }
}
