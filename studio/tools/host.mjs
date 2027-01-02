// Tools that somebody chose, each in a worker of its own. A tool is Wasm with no imports.
// It gets one question at a time, and a clock runs. A tool that fails, lies or hangs is
// stopped, and the page and the other tools go on without it.
export const TOOL_CONTRACT = 1
export const TOOL_FILE_LIMIT = 12582912
export const TOOL_INPUT_LIMIT = 8388608
const TOOL_ANSWER_LIMIT = 1048576
const TOOL_PICTURE_LIMIT = 4194304
const TOOL_TIMES = {start: 15000, panel: 4000, convert: 40000}
const PLAIN_NAME = /^[a-z][a-z0-9-]{0,31}$/, PLAIN_VERSION = /^(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})$/

// The whole worker. It has no name of this page, so the page only hears what it posts.
const TOOL_WORKER = `
let api, input = 0, output = 0, room = 0, hall = 0
const LIMIT = ${TOOL_INPUT_LIMIT}, ANSWER = ${TOOL_ANSWER_LIMIT}
function space(need, answer) {
    if (need > room) { input = api.blood_alloc(need, 16) >>> 0; room = need }
    if (answer > hall) { output = api.blood_alloc(answer, 16) >>> 0; hall = answer }
    if (!input || !output) throw new Error("It has no memory left.")
}
function taken(size, limit) {
    if (size < 0) throw new Error("It gave no valid answer.")
    if (size > limit) throw new Error("Its answer is too large.")
    return new Uint8Array(api.memory.buffer, output, size).slice()
}
const text = bytes => new TextDecoder("utf-8", {fatal: true}).decode(bytes)
const work = {
    async start({wasm}) {
        const module = await WebAssembly.compile(wasm), needs = WebAssembly.Module.imports(module)
        if (needs.length) throw new Error("It needs " + needs[0].module + "." + needs[0].name + " from outside. Studio gives a tool nothing.")
        api = (await WebAssembly.instantiate(module, {})).exports
        api.__wasm_call_ctors()
        const contract = api.tool_contract()
        if (contract !== ${TOOL_CONTRACT}) throw new Error("It is for contract " + contract + ", and this Studio has ${TOOL_CONTRACT}.")
        space(65536, ANSWER)
        return text(taken(api.tool_hello(output, ANSWER), ANSWER))
    },
    async panel({question}) {
        const data = new TextEncoder().encode(question)
        space(data.length, ANSWER)
        new Uint8Array(api.memory.buffer, input, data.length).set(data)
        return text(taken(api.tool_panel(input, data.length, output, ANSWER), ANSWER))
    },
    async convert({name, bytes}) {
        const title = new TextEncoder().encode(name), size = title.length + bytes.length, most = LIMIT + 65536
        space(size, most)
        const place = new Uint8Array(api.memory.buffer, input, size)
        place.set(title)
        place.set(bytes, title.length)
        return taken(api.tool_convert(title.length, input, size, output, most), most)
    }
}
onmessage = async ({data: {id, op, data}}) => {
    try { postMessage({id, answer: await work[op](data)}) }
    catch (error) { postMessage({id, error: error instanceof WebAssembly.RuntimeError ? "It crashed." : String(error?.message ?? error)}) }
}
`

const crcTable = Uint32Array.from({length: 256}, (_, n) => { for (let k = 0; k < 8; ++k) n = n & 1 ? n >>> 1 ^ 0xedb88320 : n >>> 1; return n >>> 0 })
function crcOf(data) {
    let sum = 0xffffffff
    for (const byte of data) sum = sum >>> 8 ^ crcTable[(sum ^ byte) & 255]
    return (sum ^ 0xffffffff) >>> 0
}

// Read a .fwtool file. Nothing in it runs yet. "extend" makes and checks the same file.
export function readTool(source) {
    const refuse = reason => { throw new Error(reason) }
    let file = source
    if (source instanceof Uint8Array) {
        if (!source.length || source.length > TOOL_FILE_LIMIT) refuse("Choose a tool up to 12 MiB.")
        try { file = JSON.parse(new TextDecoder("utf-8", {fatal: true}).decode(source)) } catch { refuse("This is not a whole .fwtool file.") }
    }
    const words = (item, ...names) => names.every(name => typeof item?.[name] === "string" && item[name].trim())
    const about = file?.manifest
    if (file?.framewake_tool !== 1 || about?.format !== 1) refuse("This tool is for another version of Studio.")
    if (!words(file, "licence_text", "wasm") || !words(about, "name", "version", "about", "kind", "licence") ||
        !PLAIN_NAME.test(about.name) || !PLAIN_VERSION.test(about.version) || about.about.length > 120 || about.licence.length > 80) refuse("This tool does not say what it is.")
    const named = about.name + " " + about.version
    if (!["editor", "importer"].includes(about.kind)) refuse(named + " is not an editor and not an importer.")
    if (about.contract !== TOOL_CONTRACT) refuse(named + " is for contract " + about.contract + ", and this Studio has " + TOOL_CONTRACT + ".")
    if (!Array.isArray(about.capabilities) || about.capabilities.length) refuse(named + " wants to reach something outside. Studio gives a tool nothing.")
    if (!Array.isArray(about.targets) || about.targets.join() !== "studio") refuse(named + " is not for Studio.")
    let wasm
    try { wasm = Uint8Array.from(atob(file.wasm), c => c.charCodeAt(0)) } catch { refuse(named + " is damaged.") }
    if (wasm.length !== file.size || crcOf(wasm) !== file.crc32) refuse(named + " is damaged.")
    return {about, licence: file.licence_text, wasm}
}

// Check what a tool offers, as extensions/desk does in Blood. A module can say anything.
export function checkPanel(panel, subject) {
    const expect = ok => { if (!ok) throw new Error("It offered something that the form does not have.") }
    const text = (value, most, empty) => typeof value === "string" && value.length <= most && (empty || value.trim() !== "")
    const whole = (value, low = -0x80000000, high = 0x7fffffff) => Number.isInteger(value) && value >= low && value <= high
    const field = id => subject.fields.find(f => f.id === id)
    const point = id => { const f = field(id); return Boolean(f?.editable && (f.kind.I32 || f.kind.U32)) }
    expect(text(panel?.title, 80) && text(panel.text, 400, true) && Array.isArray(panel.choices) && panel.choices.length <= 16)
    if (panel.map) {
        const m = panel.map
        expect(text(m.name, 80) && m.x !== m.y && point(m.x) && point(m.y))
        expect(whole(m.left) && whole(m.top) && whole(m.width, 1, 65536) && whole(m.height, 1, 65536))
        expect(Array.isArray(m.marks) && m.marks.length <= 256)
        for (const k of m.marks) expect(whole(k.x) && whole(k.y) && whole(k.width, 0) && whole(k.height, 0) && typeof k.here === "boolean")
    }
    for (const choice of panel.choices) {
        expect(text(choice.name, 80) && Array.isArray(choice.rows) && choice.rows.length > 0 && choice.rows.length <= 16)
        for (const {entity, field: id, value} of choice.rows) {
            const f = field(id), [[type, cell]] = Object.entries(value), now = cell?.[0], rule = f?.kind[type]
            expect(f?.editable && entity.birth_run === subject.id.birth_run && entity.serial === subject.id.serial)
            expect(type === "Bool" ? f.kind === "Bool" && typeof now === "boolean" : rule && type !== "Asset" && whole(now, rule.min, rule.max))
        }
    }
    return panel
}

// These two read a whole file by the rules of decode_wav and decode_png in Blood, which each
// game has. What a tool says about its own file is no proof.
const tagAt = (data, at) => String.fromCharCode(...data.subarray(at, at + 4))
function soundIn(data) {
    const view = new DataView(data.buffer, data.byteOffset, data.length), word = at => view.getUint32(at, true)
    if (data.length < 12 || tagAt(data, 0) !== "RIFF" || word(4) !== data.length - 8 || tagAt(data, 8) !== "WAVE") return null
    let at = 12, form = false, pcm = null
    while (at < data.length) {
        if (data.length - at < 8) return null
        const name = tagAt(data, at), size = word(at + 4), body = at + 8
        if (size + size % 2 > data.length - body) return null
        if (name === "fmt ") {
            if (form || size !== 16 || word(body) !== 0x10001 || word(body + 4) !== 48000 || word(body + 8) !== 96000 || word(body + 12) !== 0x100002) return null
            form = true
        } else if (name === "data") {
            if (!form || pcm || !size || size % 2) return null
            pcm = Int16Array.from({length: size / 2}, (_, i) => view.getInt16(body + 2 * i, true))
        }
        at = body + size + size % 2
    }
    return pcm
}
async function pictureIn(data) {
    const view = new DataView(data.buffer, data.byteOffset, data.length), packed = []
    if (data.length < 8 || view.getBigUint64(0) !== 0x89504e470d0a1a0an) return false
    let at = 8, row = 0, rows = 0, palette = false, ended = false
    for (let last = false; !last;) {
        if (data.length - at < 12) return false
        const size = view.getUint32(at), name = tagAt(data, at + 4), body = at + 8
        if (size > data.length - at - 12 || crcOf(data.subarray(at + 4, body + size)) !== view.getUint32(body + size)) return false
        at = body + size + 4
        if (!rows) {
            const colour = data[body + 9], width = view.getUint32(body)
            rows = view.getUint32(body + 4)
            if (name !== "IHDR" || size !== 13 || data[body + 8] !== 8 || (colour !== 6 && colour !== 2) || data[body + 10] || data[body + 11] || data[body + 12]) return false
            if (!width || !rows || width * rows > TOOL_PICTURE_LIMIT) return false
            row = width * (colour === 6 ? 4 : 3) + 1
        } else if (name === "IDAT") {
            if (ended) return false
            packed.push(data.subarray(body, body + size))
        } else if (name === "IEND") {
            if (size || at !== data.length || !packed.length) return false
            last = true
        } else if (name === "PLTE") {
            if (palette || packed.length || !size || size > 768 || size % 3) return false
            palette = true
        } else {
            if (!/^[a-z][A-Za-z][A-Z][A-Za-z]$/.test(name) || name === "tRNS") return false
            ended = packed.length > 0
        }
    }
    // Stop at the size that the header says, so a small file cannot fill the memory.
    let seen = 0
    const reader = new Blob(packed).stream().pipeThrough(new DecompressionStream("deflate")).getReader()
    try {
        for (;;) {
            const {done, value} = await reader.read()
            if (done) return seen === row * rows
            if (seen + value.length > row * rows) { reader.cancel().catch(() => {}); return false }
            for (let i = (row - seen % row) % row; i < value.length; i += row) if (value[i] > 4) { reader.cancel().catch(() => {}); return false }
            seen += value.length
        }
    } catch { return false }
}

// The reply of an importer: the length of its words, the words and the file.
export async function readReply(data) {
    const broken = new Error("It gave no valid answer.")
    if (data.length < 4) throw broken
    const head = new DataView(data.buffer, data.byteOffset).getUint32(0, true)
    if (head > data.length - 4 || head > 4096) throw broken
    let say
    try { say = JSON.parse(new TextDecoder("utf-8", {fatal: true}).decode(data.subarray(4, 4 + head))) } catch { throw broken }
    const file = data.subarray(4 + head)
    if (typeof say?.ok !== "boolean" || typeof say.text !== "string" || say.text.length > 400 || say.size !== file.length || file.length > TOOL_INPUT_LIMIT) throw broken
    const unfit = new Error("It made a file that no game can read.")
    // The importer looked at its own file and saw that it is no good.
    if (say.broken === true) throw unfit
    if (!say.ok) { if (file.length || !say.text.trim()) throw broken; return {text: say.text} }
    if (!/^[A-Za-z0-9_-][A-Za-z0-9._-]{0,75}\.(wav|png)$/.test(say.name)) throw unfit
    const kind = say.name.endsWith(".wav") ? "sound" : "picture", pcm = kind === "sound" ? soundIn(file) : null
    if (kind === "sound" ? !pcm : !await pictureIn(file)) throw unfit
    return {text: say.text, name: say.name, file, kind, pcm}
}

// Start a tool and keep it until it stops. "stopped" hears why, once. The signal ends it at
// any time, also before it has started.
export async function startTool(tool, stopped, signal) {
    const url = URL.createObjectURL(new Blob([TOOL_WORKER], {type: "text/javascript"}))
    const worker = new Worker(url), waiting = new Map()
    let next = 0, ended = false
    function stop(reason) {
        if (ended) return
        ended = true
        worker.terminate()
        URL.revokeObjectURL(url)
        for (const {fail, timer} of waiting.values()) { clearTimeout(timer); fail(new Error(reason)) }
        waiting.clear()
        stopped(reason)
    }
    worker.onmessage = ({data}) => {
        const one = waiting.get(data?.id)
        if (!one) return
        waiting.delete(data.id)
        clearTimeout(one.timer)
        if (data.error) { one.fail(new Error(data.error)); stop(data.error) } else one.done(data.answer)
    }
    signal.addEventListener("abort", () => stop("It was turned off."), {once: true})
    worker.onerror = event => { event.preventDefault(); stop("It could not start.") }
    const ask = (op, data) => new Promise((done, fail) => {
        if (ended) return fail(new Error("It is stopped."))
        const id = ++next
        waiting.set(id, {done, fail, timer: setTimeout(() => stop("It gave no answer in " + TOOL_TIMES[op] / 1000 + " seconds."), TOOL_TIMES[op])})
        worker.postMessage({id, op, data})
    })
    // An answer that breaks the rules stops a tool too.
    async function checked(op, data, read) {
        const answer = await ask(op, data)
        try { return await read(answer) } catch (error) { stop(error.message); throw error }
    }
    const {about} = tool
    const reads = await checked("start", {wasm: tool.wasm}, answer => {
        const hello = JSON.parse(answer), same = ["name", "version", "contract", "kind"].every(key => hello.about?.[key] === about[key])
        if (!same) throw new Error("Its module is another one than its file says.")
        if (!Array.isArray(hello.reads) || !hello.reads.every(end => /^\.[a-z0-9]{1,8}$/.test(end)) || (about.kind === "importer") !== (hello.reads.length > 0))
            throw new Error("It does not say what it reads.")
        return hello.reads
    })
    return {
        reads,
        panel: (question, subject) => checked("panel", {question: JSON.stringify(question)}, answer => answer === "" ? null : checkPanel(JSON.parse(answer), subject)),
        convert(name, bytes) {
            if (!bytes.length || bytes.length > TOOL_INPUT_LIMIT) throw new Error("Choose a file up to 8 MiB.")
            if (new TextEncoder().encode(name).length > 255) throw new Error("The name of this file is too long.")
            return checked("convert", {name, bytes}, readReply)
        }
    }
}
