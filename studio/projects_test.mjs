// Read the actual packaged module. Cross-check its observations against
// standalone native tools and its bytes against an independent FWRN reader.
import assert from "node:assert/strict"
import {execFileSync} from "node:child_process"
import {mkdtempSync, readFileSync, rmSync, writeFileSync} from "node:fs"
import {createHash} from "node:crypto"
import {crc32} from "node:zlib"
import {createProjects, PROJECT_FILE_LIMIT} from "./project_engine.mjs"
import {createInspector} from "../inspector/engine.mjs"

const html = readFileSync("target/framewake.html", "utf8")
const wasm = Buffer.from(html.match(/id="projectWasm">([A-Za-z0-9+/=]+)<\/script>/)[1], "base64")
assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(wasm)), [])
assert(!readFileSync("target/crossing.html", "utf8").includes("projectWasm"))
const projects = await createProjects(wasm)
const open = projects.open
// A host can recreate the wrapper while an older view still has a request.
const first = open(1), other = (await createProjects(wasm)).open(1)
const original = other.query()
assert.throws(() => other.send({Stage: {mask: 1}}, first.state.at), /Selection changed/)
assert.deepEqual(other.query(), original)
assert(first.close() && other.close())
assert.deepEqual(projects.games.map(g => g.game), ["Mote", "Crossing", "Fernway"])
// Saved recordings depend on these exact bytes. Update a digest only with a
// deliberate change to that game's rules, content or recording format.
for (const [id, digest] of [[1, "3d768854dd0c13f6ed22067ed95c950fe01a243a164c29c84a68246121b0e2ee"],
                            [2, "1d795f152aebc53d250fe72ceee74b28cf14968250c2fd1db8ed0feb9b86b111"]]) {
    const project = open(id)
    assert.equal(createHash("sha256").update(project.recording()).digest("hex"), digest)
    assert(project.close())
}
assert.throws(() => open(0))
for (const file of [new Uint8Array(), new Uint8Array(PROJECT_FILE_LIMIT+1), Buffer.from("FWRN")])
    assert.throws(() => open(file))
const id = serial => ({birth_run: 1, serial})
const row = (serial, field, type, value) => ({entity: id(serial), field, value: {[type]: {0: value}}})
const edit = (...rows) => ({Edit: {rows}})
const seek = boundary => ({Seek: {boundary}})
const value = row => Object.values(row.value)[0][0]
const frame = project => {
    const pixels = new Uint8Array(project.scene.width * project.scene.height * 4)
    project.paint(pixels)
    return pixels
}

// The scene codecs here use no random streams, one checkpoint, one
// button mask per played tick and three kinds of dynamic field.
function decodeRun(bytes) {
    const data = Buffer.from(bytes)
    assert.equal(data.toString("ascii", 0, 4), "FWRN")
    assert.equal(crc32(data.subarray(0, -4)), data.readUInt32LE(data.length-4))
    assert.equal(data.readUInt32LE(4), 1)
    assert.equal(data.readUInt32LE(36), 0)
    const end = data.readUInt32LE(40)
    let i = 56, source
    const states = []
    function byte() { return data[i++] }
    function word() { i += 4; return data.readUInt32LE(i-4) }
    function wide() { i += 8; return Number(data.readBigUInt64LE(i-8)) }
    for (let at = 0; at <= end; ++at) {
        assert.equal(wide(), 1)
        assert.equal(word(), 1)
        assert.equal(byte(), 3)
        const size = word(), snapshot = word(), facts = word(), fields = word()
        const events = []
        for (let n = 0; n < facts; ++n) {
            const type = byte()
            assert.equal(wide(), 1)
            const serial = wide()
            if (type === 3) events.push([serial, word(), wide()])
            else assert.equal(type, 1)
        }
        const rows = []
        for (let n = 0; n < fields; ++n) {
            assert.equal(wide(), 1)
            const serial = wide(), field = word(), type = byte()
            assert(type >= 1 && type <= 3)
            const val = type === 1 ? word() | 0 : type === 2 ? word() : Boolean(byte())
            rows.push([serial, field, val])
        }
        assert.equal(size, Number(at > 0))
        const input = at ? byte() : null
        if (at === 0) source = JSON.parse(data.subarray(i, i + snapshot))
        else assert.equal(snapshot, 0)
        i += snapshot
        states.push({input, events, rows})
    }
    assert.equal(i, data.length-4)
    return {states, source}
}

function check(project, expected, at, atName) {
    const state = project.send(seek(at)), rows = state.rows.map(r => [r.entity.serial, r.field, value(r)])
    assert.deepEqual(rows.slice(0, expected.rows.length), expected.rows, atName)
    const events = state.events.map(({Event: e}) => [e.entity.serial, e.kind, e.value])
    assert.deepEqual(events, expected.events, atName)
}

// Give every altered file a valid envelope. Rejection must come from
// semantic checks on the game version, evidence or selected state.
function seal(body) {
    const crc = Buffer.alloc(4)
    crc.writeUInt32LE(crc32(body))
    return Buffer.concat([body, crc])
}

function invalidFiles(pair, middle, end) {
    const prefix = pair.subarray(0, end)
    const marks = JSON.parse(pair.subarray(end, -4))
    for (const patch of [
        {origin: {...marks.origin, trial: true}},
        {current: {...marks.current, boundary: 1025}},
        {current: {...marks.current, entity: id(1000)}},
        {current: {...marks.current, stop: {Event: {kind: 0}}}},
        {current: {...marks.current, pending: 128}},
        {current: {...marks.current, boundary: 0, trial: false, pending: 1}}, {extra: true}
    ]) {
        const text = Buffer.from(JSON.stringify({...marks, ...patch}))
        assert.throws(() => open(seal(Buffer.concat([prefix, text]))))
    }
    const damaged = Buffer.from(pair.subarray(middle, end-4))
    // The final row in both demos is a boolean, followed by the played input.
    damaged[damaged.length-2] ^= 1
    const fake = seal(damaged)
    assert.throws(() => open(fake))
    assert.throws(() => open(seal(Buffer.concat([pair.subarray(0, middle), fake, pair.subarray(end, -4)]))))
    for (const offset of [8, 12, 16, 20]) {
        const incompatible = Buffer.from(pair.subarray(16, middle-4))
        incompatible.writeUInt32LE(999, offset)
        assert.throws(() => open(seal(incompatible)))
    }
}

const pond = open(1), harbour = open(2)
const left = pond.recording(), right = harbour.recording()
const mote = execFileSync(process.argv[3] ?? "target/mote", ["--record"])
assert.equal(mote.toString("ascii", 0, 4), "MOTR")
const flight = decodeRun(left)
assert.equal(flight.states.length, 125)
for (const [at, archived] of flight.states.entries()) {
    const offset = 24 + at*15, input = at ? mote[offset-1] : null
    const x = mote.readUInt16LE(offset+2), y = mote.readUInt16LE(offset+4)
    const lit = Number(mote.readBigUInt64LE(offset+6))
    const where = "Mote boundary " + at
    assert.equal(archived.input, input, where)
    assert.deepEqual(archived.rows.map(r => r[2]), [x, y, lit === 7, !!(lit&1), !!(lit&2), !!(lit&4)], where)
    check(pond, archived, at, where)
}
const wake = process.argv[2] ?? "target/wake"
const tmp = mkdtempSync("target/game-projects-")
try {
    const path = tmp + "/harbour.json"
    writeFileSync(path, execFileSync(wake, ["demo"]))
    const crossing = decodeRun(right)
    assert.equal(crossing.states.length, 342)
    for (const [at, archived] of crossing.states.entries()) {
        const native = JSON.parse(execFileSync(wake, ["observe", path, String(at)]))
        const {x, y} = native.entities[0], c = native.courier
        const where = "Crossing boundary " + at
        assert.equal(archived.input, native.previous_input, where)
        assert.deepEqual(archived.rows.map(r => r[2]), [x, y, c.grace, c.grounded, c.jumped,
            c.vx, c.vy, c.pending, native.outcome === "Outcome.Fell", native.outcome === "Outcome.Arrived"], where)
        check(harbour, archived, at, where)
    }
} finally { rmSync(tmp, {recursive: true}) }
console.log("Native, packaged Wasm and FWRN agree at Mote 0–124 and Crossing 0–341.")

// The earlier inspector uses its own replay, schema and picking code. Extra
// subjects are allowed, but its existing keys must retain their meanings.
if (process.argv[4]) {
    const inspect = await createInspector(readFileSync(process.argv[4]))
    for (const [game, p] of [[1, pond], [2, harbour]]) {
        const other = inspect(game), {width, height} = p.scene
        const pixels = new Uint8ClampedArray(width*height*4)
        for (let at = 0; at <= p.state.end; ++at) {
            assert(other.seek(at))
            const ref = other.query(), state = p.send(seek(at))
            for (const row of ref.rows) {
                const here = state.rows.find(r => r.entity.serial === row.entity.serial && r.field === row.field)
                assert.deepEqual(here, row)
            }
            for (const {entity, ...rect} of ref.bounds) {
                const here = state.bounds.find(b => b.entity.serial === entity.serial)
                const {layer, ...area} = here.rect
                assert(Number.isSafeInteger(layer))
                assert.deepEqual({entity: here.entity, rect: area}, {entity, rect})
            }
            p.paint(pixels)
            assert.deepEqual(pixels, other.paint(width, height), p.scene.game + " at " + at)
        }
        assert(other.close())
        console.log(p.scene.game, "inspector rows, picking and frames match at 0–" + p.state.end)
    }
}

for (const [p, original, at, serial, input, rule, level] of [
    [pond, left, 71, 12, 1, row(1, 11, "I32", 1), row(12, 1, "I32", 220)],
    [harbour, right, 29, 22, 2, row(1, 11, "U32", 0), row(22, 1, "I32", 300)]
]) {
    p.send(seek(at))
    p.send({Select: {entity: id(serial)}})
    p.send({Watch: {stop: {Change: {entity: id(1), field: 1}}}})
    p.send({Stage: {mask: input}})
    const anchor = p.state, pixels = frame(p)
    const single = p.evidence()
    assert.deepEqual(single.selection, anchor.selection)
    assert.deepEqual(single.original, {state: anchor, explanation: p.explain()})
    assert.equal(single.trial, null)
    assert.equal(single.changed_pixels, null)
    assert.equal(single.original.explanation.input, anchor.input)
    assert.notEqual(anchor.input, input)
    assert.deepEqual(p.query(), anchor)
    const invalid = [
        edit({...rule, field: 0}), edit({...rule, entity: {birth_run: 99, serial: 1}}),
        edit(rule, rule), edit(rule, {...level, value: {I32: {0: -1}}}),
        edit({...rule, value: {Bool: {0: true}}}), edit(row(1, 1, "I32", 20)), edit(),
        seek(p.state.end+1), seek(1.2), seek(2 ** 54), {Stage: {mask: 99}},
        {Watch: {stop: {Event: {kind: 99}}}}, {Seek: {boundary: 0, other: 1}}
    ]
    for (const action of invalid) {
        assert.throws(() => p.send(action))
        assert.deepEqual(p.state, anchor)
        assert.deepEqual(p.query(), anchor)
        assert.deepEqual(frame(p), pixels)
        assert.deepEqual(p.recording(), original)
    }
    for (const action of ["ApplyInput", edit(rule), edit(level)]) {
        p.send(action)
        const before = p.state
        assert(before.summary.first)
        assert.equal(before.summary.observed.fields.first, action === "ApplyInput" ? at+1 :
            action.Edit.rows[0] === rule ? (p === pond ? 26 : 28) : (p === pond ? 72 : 50))
        if (p === harbour && action.Edit?.rows[0] === rule) {
            assert.equal(before.end, 39)
            assert.equal(before.summary.observed.fields.unknown, 302)
            assert.deepEqual(decodeRun(p.recording(true)).source.inputs, decodeRun(original).source.inputs)
        }
        assert.throws(() => p.send("Discard", anchor.at))
        assert.throws(() => p.send(edit(rule, rule)))
        assert.deepEqual(p.state, before)
        assert.deepEqual(p.query(), before)
        const trialBytes = p.recording(true)
        const file = p.save(), pair = Buffer.from(file)
        const evidence = p.evidence()
        assert.deepEqual(evidence.selection, before.selection)
        assert.deepEqual(evidence.trial, {state: before, explanation: p.explain()})
        assert.equal(evidence.trial.state.selection.pending, action === "ApplyInput" ? null : input)
        assert.equal(evidence.original.state.selection.pending, null)
        assert.deepEqual(evidence.original.explanation, single.original.explanation)
        assert.deepEqual(p.query(), before)
        assert.deepEqual(p.save(), file)
        const start = 16, middle = start + pair.readUInt32LE(8), end = middle + pair.readUInt32LE(12)
        assert.deepEqual(file.slice(start, middle), original)
        assert.deepEqual(file.slice(middle, end), trialBytes)
        invalidFiles(pair, middle, end)
        const copy = open(file)
        assert.deepEqual(copy.save(), file)
        assert.deepEqual(copy.state.selection, before.selection)
        assert.deepEqual(copy.state.summary, before.summary)
        assert.throws(() => copy.send("Undo", before.at))
        assert.deepEqual(copy.send("Discard").selection, anchor.selection)
        assert.deepEqual(copy.recording(), original)
        assert(copy.close() && !copy.close())
        const replacement = open(original)
        assert.throws(() => copy.send("Undo"))
        assert.throws(() => copy.recording())
        assert.throws(() => copy.evidence())
        assert.deepEqual(replacement.recording(), original)
        assert(replacement.close())
        const corrupt = file.slice()
        corrupt[20] ^= 1
        assert.throws(() => open(corrupt))
        assert.throws(() => open(file.slice(0, -1)))
        assert.deepEqual(p.save(), file)
        assert.deepEqual(p.send("Undo").selection, anchor.selection)
        assert.deepEqual(p.send("Redo").selection, before.selection)
        assert.deepEqual(p.save(), file)
        p.send(seek(before.end))
        p.send("Discard")
        assert.deepEqual(p.state.selection, anchor.selection)
        assert.deepEqual(frame(p), pixels)
        assert.deepEqual(p.recording(), original)
    }
}
assert(pond.close() && harbour.close())
// The camera, scenery and particles are settings. None of them can change
// an observation, so a trial without them must match at every boundary.
{
    const forest = open(401), original = forest.recording(), boundary = forest.state.at.boundary
    const pixels = frame(forest), last = forest.state.end
    for (const change of [[40, 1, "Bool", false], [10, 1, "I32", 60], [23, 2, "I32", 90], [31, 1, "U32", 7]]) {
        const {summary} = forest.send({Edit: {rows: [row(...change)]}})
        assert.deepEqual([summary.observed.fields.same, summary.observed.fields.changed], [last + 1, 0])
        assert.deepEqual([summary.first, summary.first_events, summary.changed_inputs], [null, null, 0])
        assert.notDeepEqual(frame(forest), pixels)
        forest.send(seek(0))
        forest.send(seek(boundary))
        const copy = open(forest.save())
        assert.deepEqual(frame(copy), frame(forest))
        assert(copy.close())
        forest.send("Discard")
        assert.deepEqual(frame(forest), pixels)
    }
    assert.throws(() => forest.send({Edit: {rows: [[31, 2, "U32", 1], [31, 3, "U32", 64]].map(item => row(...item))}}))
    assert.deepEqual(forest.recording(), original)
    assert(forest.close())
}
for (const hz of [30, 60, 144]) {
    projects.resetClock()
    let ticks = 0
    for (let i = 1; i <= hz; ++i)
        ticks += projects.ticks(Math.floor(i*1e9/hz) - Math.floor((i-1)*1e9/hz))
    assert.equal(ticks, 60)
}
console.log("Input, rule and level trials, stale requests, history, exact bytes and discard passed.")
