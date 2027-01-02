// Tools that somebody chose, each in a worker of its own. A tool is Wasm with no imports.
// It gets one question at a time, and a clock runs. A tool that fails, lies or hangs is
// stopped, and the page and the other tools go on without it.
export const TOOL_CONTRACT = 1
export const TOOL_FILE_LIMIT = 12582912
export const TOOL_INPUT_LIMIT = 8388608
const TOOL_ANSWER_LIMIT = 1048576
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

// The reply of an importer: the length of its words, the words and the file.
export function readReply(data) {
    const broken = new Error("It gave no valid answer.")
    if (data.length < 4) throw broken
    const head = new DataView(data.buffer, data.byteOffset).getUint32(0, true)
    if (head > data.length - 4) throw broken
    let say
    try { say = JSON.parse(new TextDecoder("utf-8", {fatal: true}).decode(data.subarray(4, 4 + head))) } catch { throw broken }
    const file = data.subarray(4 + head)
    if (typeof say?.ok !== "boolean" || typeof say.text !== "string" || say.size !== file.length) throw broken
    if (!say.ok) return {text: say.text}
    const sound = /^[A-Za-z0-9_-][A-Za-z0-9._-]{0,75}\.wav$/.test(say.name) && file.length > 44 &&
        String.fromCharCode(...file.subarray(0, 4), ...file.subarray(8, 16)) === "RIFFWAVEfmt "
    const picture = /^[A-Za-z0-9_-][A-Za-z0-9._-]{0,75}\.png$/.test(say.name) && String.fromCharCode(...file.subarray(1, 4)) === "PNG"
    if (!sound && !picture) throw broken
    return {text: say.text, name: say.name, file, kind: sound ? "sound" : "picture"}
}

// Start a tool and keep it until it stops. "stopped" hears why, once.
export async function startTool(tool, stopped, times = TOOL_TIMES) {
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
    worker.onerror = event => { event.preventDefault(); stop("It could not start.") }
    const ask = (op, data) => new Promise((done, fail) => {
        if (ended) return fail(new Error("It is stopped."))
        const id = ++next
        waiting.set(id, {done, fail, timer: setTimeout(() => stop("It gave no answer in " + times[op] / 1000 + " seconds."), times[op])})
        worker.postMessage({id, op, data})
    })
    // An answer that breaks the rules stops a tool too.
    async function checked(op, data, read) {
        const answer = await ask(op, data)
        try { return read(answer) } catch (error) { stop(error.message); throw error }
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
        about, reads, stop,
        get ended() { return ended },
        panel: (question, subject) => checked("panel", {question: JSON.stringify(question)}, answer => answer === "" ? null : checkPanel(JSON.parse(answer), subject)),
        convert(name, bytes) {
            if (!bytes.length || bytes.length > TOOL_INPUT_LIMIT) throw new Error("Choose a file up to 8 MiB.")
            if (new TextEncoder().encode(name).length > 255) throw new Error("The name of this file is too long.")
            return checked("convert", {name, bytes}, readReply)
        }
    }
}
