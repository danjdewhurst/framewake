// Ask the real property editor about each thing in the games of Studio, and check that the
// page refuses what a module has no right to say.
// usage: tools_test.mjs places.wasm
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {crc32, deflateSync} from "node:zlib"
import {createProjects} from "./project_engine.mjs"
import {checkPanel, readReply, readTool} from "./tools/host.mjs"

const wasm = readFileSync(process.argv[2])
const {exports: api} = (await WebAssembly.instantiate(wasm, {})).instance
api.__wasm_call_ctors()
function panel(question) {
    const data = Buffer.from(JSON.stringify(question)), room = 1 << 20
    const input = api.blood_alloc(data.length, 16) >>> 0, output = api.blood_alloc(room, 16) >>> 0
    new Uint8Array(api.memory.buffer, input, data.length).set(data)
    const size = api.tool_panel(input, data.length, output, room)
    assert(size >= 0)
    return size ? JSON.parse(Buffer.from(api.memory.buffer, output, size).toString()) : null
}
const html = readFileSync("target/framewake.html", "utf8")
const projects = await createProjects(Buffer.from(html.match(/id="projectWasm">([A-Za-z0-9+/=]+)<\/script>/)[1], "base64"))
const maps = {}
let sample
for (const {id, game} of projects.games) {
    const {scene, state, close} = projects.open(id), subjects = scene.groups.flatMap(group => group.subjects)
    const rows = state.rows.filter(row => !row.value.Asset)
    maps[game] = []
    for (const subject of subjects) {
        const question = {game: scene.game, width: scene.width, height: scene.height, entity: subject.id, subjects, rows}
        const answer = panel(question)
        if (!answer) continue
        checkPanel(answer, subject)
        assert.equal(answer.map.marks.filter(mark => mark.here).length, 1)
        maps[game].push(subject.name)
        sample ??= {subject, answer}
        // Half a question gets no answer, and the tool is still there for the next one.
        const data = Buffer.from(JSON.stringify(question).slice(1)), input = api.blood_alloc(data.length, 16) >>> 0, output = api.blood_alloc(64, 16) >>> 0
        new Uint8Array(api.memory.buffer, input, data.length).set(data)
        assert.equal(api.tool_panel(input, data.length, output, 64), -1)
    }
    close?.()
}
assert(maps.Mote.includes("Lantern 2") && !maps.Mote.includes("Spirit") && maps.Crossing.includes("Landing pier"))

// --- What an editor may offer ----------------------------------------------------------------
const {subject, answer} = sample, refused = change => {
    const copy = structuredClone(answer)
    copy.choices = [{name: "Move", rows: [{entity: structuredClone(subject.id), field: copy.map.x, value: {I32: {0: 8}}}]}]
    checkPanel(copy, subject)
    change(copy, copy.choices[0], copy.choices[0].rows[0])
    assert.throws(() => checkPanel(copy, subject), change.toString())
}
const fixed = subject.fields.find(field => !field.editable).id
for (const change of [
    p => { p.title = " " }, p => { p.title = "x".repeat(81) }, p => { p.text = null }, p => { p.choices = {} }, p => { p.choices = Array(17).fill(p.choices[0]) },
    p => { p.map.x = p.map.y }, p => { p.map.x = fixed }, p => { p.map.y = 9999 }, p => { p.map.width = 0 }, p => { p.map.left = .5 }, p => { p.map.height = 65537 }, p => { p.map.name = "" },
    p => { p.map.marks = Array(257).fill(p.map.marks[0]) }, p => { p.map.marks[0].width = -1 }, p => { p.map.marks[0].x = "0\" onload=\"" }, p => { p.map.marks[0].here = 1 },
    (p, c) => { c.name = "" }, (p, c) => { c.rows = [] }, (p, c, r) => { r.field = fixed }, (p, c, r) => { r.entity.serial += 1 }, (p, c, r) => { r.value = {I32: {0: 1e9}} },
    (p, c, r) => { r.value = {U32: {0: 1}} }, (p, c, r) => { r.value = {I32: {0: 1.5}} }, (p, c, r) => { r.value = {Bool: {0: true}} }, (p, c, r) => { r.value = {} }
]) refused(change)

// A number that the game alone moves, with a value that would be fine.
{
    const number = {id: 1, name: "Position X", editable: false, kind: {I32: {min: 0, max: 9}}}, thing = {id: {birth_run: 1, serial: 1}, fields: [number]}
    const offer = {title: "Move", text: "", map: null, choices: [{name: "Move", rows: [{entity: thing.id, field: 1, value: {I32: {0: 5}}}]}]}
    assert.throws(() => checkPanel(offer, thing))
    number.editable = true
    checkPanel(offer, thing)
}

// --- The file of a tool --------------------------------------------------------------------------
const manifest = JSON.parse(readFileSync("extensions/places/extension.json"))
const file = {framewake_tool: 1, manifest, licence_text: "MIT", size: wasm.length, crc32: crc32(wasm), wasm: wasm.toString("base64")}
const bytes = item => new TextEncoder().encode(JSON.stringify(item))
assert.deepEqual(Buffer.from(readTool(bytes(file)).wasm), wasm)
for (const [change, why] of [
    [f => { f.framewake_tool = 2 }, /another version/], [f => { f.manifest.format = 2 }, /another version/], [f => { f.licence_text = " " }, /does not say what it is/],
    [f => { f.manifest.name = "../places" }, /does not say what it is/], [f => { f.manifest.version = "1" }, /does not say what it is/], [f => { f.manifest.licence = "" }, /does not say what it is/],
    [f => { f.manifest.kind = "theme" }, /not an editor and not an importer/], [f => { f.manifest.contract = 2 }, /is for contract 2, and this Studio has 1/],
    [f => { f.manifest.capabilities = [".Fs"] }, /gives a tool nothing/], [f => { f.manifest.targets = ["studio", "web"] }, /is not for Studio/],
    [f => { f.wasm = f.wasm.replace("AGFz", "AGFy") }, /is damaged/], [f => { f.size -= 1 }, /is damaged/], [f => { f.wasm = "!" }, /is damaged/]
]) {
    const copy = structuredClone(file)
    change(copy)
    assert.throws(() => readTool(bytes(copy)), why)
}
for (const broken of [new Uint8Array(), bytes(file).subarray(0, 900), Uint8Array.of(0xff), bytes(null), new Uint8Array(12582913)]) assert.throws(() => readTool(broken))

// --- The answer of an importer ----------------------------------------------------------------------
const reply = (say, data, size) => {
    const head = Buffer.from(JSON.stringify(say)), length = Buffer.alloc(4)
    length.writeUInt32LE(size ?? head.length)
    return new Uint8Array(Buffer.concat([length, head, data]))
}
const chunk = (name, body) => { const size = Buffer.alloc(4); size.writeUInt32LE(body.length); return Buffer.concat([Buffer.from(name), size, body, Buffer.alloc(body.length % 2)]) }
const form = Buffer.from("0100010080bb00000077010002001000", "hex"), pcm = chunk("data", Buffer.from([1, 0, 255, 127, 0, 128]))
const riff = (...parts) => chunk("RIFF", Buffer.concat([Buffer.from("WAVE"), ...parts])), sound = riff(chunk("fmt ", form), pcm)
const say = (name, data) => ({ok: true, name, text: "Made it.", size: data.length}), good = say("bell-48k.wav", sound)
const {pcm: samples, ...rest} = await readReply(reply(good, sound))
assert.deepEqual([...samples], [1, 32767, -32768])
assert.deepEqual({...rest, file: Buffer.from(rest.file)}, {text: "Made it.", name: "bell-48k.wav", kind: "sound", file: sound})
assert.deepEqual(await readReply(reply({ok: false, name: "", text: "No.", size: 0}, Buffer.alloc(0))), {text: "No."})
const note = chunk("LIST", Buffer.from("abc"))
assert.equal((await readReply(reply(say("a.wav", riff(note, chunk("fmt ", form), note, pcm, note)), riff(note, chunk("fmt ", form), note, pcm, note)))).pcm.length, 3)
for (const [words, data, size] of [
    [{...good, size: 1}, sound], [{...good, text: 1}, sound], [{...good, text: "x".repeat(401)}, sound], [{...good, ok: "yes"}, sound], [good, sound, 1 << 30], [good, sound, 3],
    [{ok: false, name: "", text: " ", size: 0}, Buffer.alloc(0)], [{ok: false, name: "", text: "x".repeat(401), size: 0}, Buffer.alloc(0)], [{ok: false, name: "", text: "No.", size: sound.length}, sound],
    [say("a.wav", Buffer.alloc(8388609)), Buffer.alloc(8388609)]
]) await assert.rejects(readReply(reply(words, data, size)), /no valid answer/)
await assert.rejects(readReply(new Uint8Array(3)), /no valid answer/)
for (const name of ["../bell.wav", "bell.html", ".wav", "bell.png", "x".repeat(77) + ".wav"]) await assert.rejects(readReply(reply({...good, name}, sound)), /no game can read/)
const at = (data, place, byte) => { const copy = Buffer.from(data); copy[place] = byte; return copy }
for (const data of [
    sound.subarray(0, 44), Buffer.concat([sound, Buffer.alloc(2)]), at(sound, 4, 1), at(sound, 20, 3), at(sound, 22, 2), at(sound, 24, 1), at(sound, 28, 1), at(sound, 32, 4), at(sound, 34, 8), at(sound, 40, 4), at(sound, 40, 200),
    riff(pcm, chunk("fmt ", form)), riff(chunk("fmt ", form), pcm, pcm), riff(chunk("fmt ", form), chunk("fmt ", form), pcm), riff(chunk("fmt ", form)), riff(chunk("fmt ", form), pcm, Buffer.alloc(3))
]) await assert.rejects(readReply(reply(say("a.wav", data), data)), /no game can read/)

const piece = (name, body) => { const size = Buffer.alloc(4), sum = Buffer.alloc(4), named = Buffer.concat([Buffer.from(name), body]); size.writeUInt32BE(body.length); sum.writeUInt32BE(crc32(named)); return Buffer.concat([size, named, sum]) }
const START = Buffer.from("89504e470d0a1a0a", "hex"), top = (width, height, ...kind) => { const b = Buffer.alloc(13); b.writeUInt32BE(width); b.writeUInt32BE(height, 4); b.set(kind, 8); return piece("IHDR", b) }
const rows = (width, height, depth, filter = 0) => Buffer.concat(Array.from({length: height}, () => Buffer.concat([Buffer.from([filter]), Buffer.alloc(width * depth, 90)])))
const png = (...parts) => Buffer.concat([START, ...parts, piece("IEND", Buffer.alloc(0))]), ihdr = top(3, 2, 8, 6, 0, 0, 0), packed = deflateSync(rows(3, 2, 4)), idat = piece("IDAT", packed), text = piece("tEXt", Buffer.from("a\0b"))
const halves = [piece("IDAT", packed.subarray(0, 5)), piece("IDAT", packed.subarray(5))], empty = piece("IDAT", Buffer.alloc(0))
for (const data of [png(ihdr, idat), png(ihdr, text, ...halves, text), png(top(3, 2, 8, 2, 0, 0, 0), piece("PLTE", Buffer.alloc(6)), piece("IDAT", deflateSync(rows(3, 2, 3, 4))))])
    assert.equal((await readReply(reply(say("a.png", data), data))).kind, "picture")
for (const data of [
    png(ihdr, idat).subarray(0, -1), Buffer.concat([png(ihdr, idat), Buffer.alloc(1)]), at(png(ihdr, idat), 45, 0), at(png(ihdr, idat), 1, 0), png(idat), png(ihdr), png(ihdr, empty), png(ihdr, ihdr, idat), png(ihdr, halves[0], text, halves[1]),
    png(ihdr, halves[0]), png(ihdr, piece("tRNS", Buffer.alloc(6)), idat), png(ihdr, piece("ABCD", Buffer.alloc(0)), idat), png(ihdr, piece("tExt", Buffer.alloc(0)), idat), png(ihdr, idat, piece("PLTE", Buffer.alloc(6))), png(top(3, 2, 16, 6, 0, 0, 0), idat), png(top(3, 2, 8, 6, 0, 0, 1), idat), png(top(0, 2, 8, 6, 0, 0, 0), idat),
    png(ihdr, piece("IDAT", deflateSync(rows(3, 2, 4, 5)))), png(ihdr, piece("IDAT", deflateSync(rows(3, 3, 4)))), png(ihdr, piece("IDAT", deflateSync(rows(3, 1, 4)))), png(top(4096, 1025, 8, 6, 0, 0, 0), idat), png(ihdr, piece("IDAT", deflateSync(Buffer.alloc(1 << 26))))
]) await assert.rejects(readReply(reply(say("a.png", data), data)), /no game can read/)
// A small file that grows to 64 MiB is given up after the first bytes.
const Inflate = globalThis.DecompressionStream
let grown = 0
globalThis.DecompressionStream = class {
    constructor(kind) {
        const real = new Inflate(kind)
        this.writable = real.writable
        this.readable = real.readable.pipeThrough(new TransformStream({transform(value, out) { grown += value.length; out.enqueue(value) }}))
    }
}
const bomb = png(ihdr, piece("IDAT", deflateSync(Buffer.alloc(1 << 26))))
await assert.rejects(readReply(reply(say("a.png", bomb), bomb)), /no game can read/)
assert(grown > 0 && grown < 1 << 20, `${grown} bytes came out of the picture`)
globalThis.DecompressionStream = Inflate
console.log("Places has a map for " + Object.entries(maps).map(([game, names]) => names.length + " things in " + game).join(", ") + ".")
