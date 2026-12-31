// Replay the actual projects module from the offline Studio build. The
// native executable runs from an empty directory with no PATH or account.
import assert from "node:assert/strict"
import {spawnSync} from "node:child_process"
import {existsSync, linkSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync} from "node:fs"
import {join, resolve} from "node:path"
import {crc32, inflateSync} from "node:zlib"
import {createProjects} from "../studio/project_engine.mjs"

const wake = resolve(process.argv[2] ?? "target/wake")
const html = readFileSync("target/framewake.html", "utf8")
const wasm = Buffer.from(html.match(/id="projectWasm">([A-Za-z0-9+/=]+)<\/script>/)[1], "base64")
assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(wasm)), [])
const studio = await createProjects(wasm)
const cwd = mkdtempSync(resolve("target/wake-studio-"))
const path = name => join(cwd, name)
const read = name => readFileSync(path(name))
const save = (name, bytes) => writeFileSync(path(name), bytes)
let commands = 0

function invoke(args, code = "ok", status = code === "ok" ? 0 : 1) {
    const p = spawnSync(wake, ["studio", ...args.map(String)], {cwd, env: {}, timeout: 10000, encoding: "utf8"})
    assert.equal(p.status, status, JSON.stringify({args, error: p.error, out: p.stdout, err: p.stderr}))
    assert.equal(p.stderr, "")
    assert.match(p.stdout, /^[^\n]+\n$/)
    const reply = JSON.parse(p.stdout)
    assert.equal(reply.version, 1)
    assert.equal(reply.code, code, p.stdout)
    assert.equal(reply.ok, code === "ok")
    if (!reply.ok) assert(reply.message && reply.data === null)
    else assert(reply.data && reply.message === "")
    if (args[0] === "export" && reply.ok) assert.equal(read(args[3]+"/report.json").toString(), p.stdout)
    ++commands
    return reply.data
}

function sameState(actual, expected) {
    // The CLI starts a new process for each command. The Wasm host allocates
    // an increasing instance ID. Retain and compare every other stamp field.
    assert.equal(actual.at.run, 1)
    assert.deepEqual({...actual, at: {...actual.at, run: expected.at.run}}, expected)
}

function samePixels(file, {width, height}, reference) {
    // draw.encode_png uses one IDAT and an unfiltered RGBA row per line.
    const png = read(file)
    assert.equal(png.readUInt32BE(16), width)
    assert.equal(png.readUInt32BE(20), height)
    assert.equal(png.toString("ascii", 37, 41), "IDAT")
    const bytes = inflateSync(png.subarray(41, 41+png.readUInt32BE(33)))
    const stride = 4*width
    assert.equal(bytes.length, (stride+1)*height)
    for (let y = 0; y < height; ++y) {
        const start = y*(stride+1)
        assert.equal(bytes[start], 0)
        assert(bytes.subarray(start+1, start+1+stride).equals(reference.subarray(y*stride, (y+1)*stride)), file+" row "+y)
    }
}

const seek = boundary => ({Seek: {boundary}})
const row = (serial, field, number, type = "I32") =>
    ({entity: {birth_run: 1, serial}, field, value: {[type]: {0: number}}})
const fields = (...rows) => ({Fields: {rows}})
const input = mask => ({Input: {mask}})
function apply(p, change) {
    if (change.Input) {
        p.send({Stage: change.Input})
        return p.send("ApplyInput")
    }
    return p.send({Edit: change.Fields})
}

function incompatible(source, pair = false) {
    // Keep valid checksums on every envelope. Only the content revision
    // changes, in the trial side when testing an FWTR pair.
    const bytes = Buffer.from(source)
    const begin = pair ? 16+bytes.readUInt32LE(8) : 0
    const end = pair ? begin+bytes.readUInt32LE(12) : bytes.length
    bytes.writeUInt32LE(999, begin+20)
    bytes.writeUInt32LE(crc32(bytes.subarray(begin, end-4)), end-4)
    if (pair) bytes.writeUInt32LE(crc32(bytes.subarray(0, -4)), bytes.length-4)
    return bytes
}

function checkExport(name, at, trialEnd, originalEnd = at) {
    const dir = name+"-evidence-"+at
    const result = invoke(["export", name, at, dir])
    const pair = read(name)
    const source = studio.open(pair)
    assert.deepEqual(result.scene, source.scene)
    assert.equal(result.boundary, at)
    const saved = source.query()
    assert.deepEqual(result.selection, saved.selection)
    if (at === saved.selection.boundary) {
        const report = source.evidence()
        for (const side of ["original", "trial"]) {
            if (report[side]) report[side].state.at.run = 1
        }
        assert.deepEqual(result, report)
        assert.deepEqual(source.query(), saved)
        assert.deepEqual(Buffer.from(source.save()), pair)
    }
    assert.deepEqual(read(dir+"/project.fwtrial"), pair)
    const frames = []
    for (const side of ["original", "trial"]) {
        const trial = side === "trial"
        assert.deepEqual(read(dir+"/"+side+".fwrn"), Buffer.from(source.recording(trial)))
        const frame = dir+"/"+side+".png"
        if (at > (trial ? trialEnd : originalEnd)) {
            assert.equal(result[side], null)
            assert(!existsSync(path(frame)))
            continue
        }
        // Use an independent copy. Switching to the other side first would
        // clear the staged input we are trying to check.
        const p = studio.open(pair)
        if (p.state.selection.trial !== trial) p.send({View: {trial}})
        const state = p.send(seek(at))
        // Only the reference has issued View or Seek commands.
        sameState(result[side].state, {...state, at: {...state.at, revision: saved.at.revision}})
        assert.deepEqual(result[side].explanation, p.explain())
        const pixels = Buffer.alloc(p.scene.width*p.scene.height*4)
        p.paint(pixels)
        samePixels(frame, p.scene, pixels)
        frames.push(pixels)
        assert(p.close())
    }
    if (frames.length === 2) {
        const mask = Buffer.alloc(frames[0].length)
        let changed = 0
        for (let i = 0; i < mask.length; i += 4) {
            const different = frames[0].readUInt32LE(i) !== frames[1].readUInt32LE(i)
            if (different) ++changed
            mask.writeUInt32LE(different ? 0xffffffff : 0xff000000, i)
        }
        assert.equal(result.changed_pixels, changed)
        samePixels(dir+"/difference.png", source.scene, mask)
    } else {
        assert.equal(result.changed_pixels, null)
        assert(!existsSync(path(dir+"/difference.png")))
    }
    assert(source.close())
    const report = read(dir+"/report.json")
    invoke(["export", name, at, dir], "create", 2)
    assert.deepEqual(read(dir+"/report.json"), report)
    assert.deepEqual(read(name), pair)
}

// Shorten a take, then reopen the saved pair on its locked original side.
// A new edit on Trial must still use the original recording's full future.
function checkShortTrial(file, game, end, short, change, restore) {
    const original = read(file)
    const p = studio.open(original)
    p.send(seek(end))
    const patch = (at, change) => save("patch.json", JSON.stringify({
        version: 1, target: p.scene.version, boundary: at, change
    }))
    patch(end, change)
    const name = game+"-short.fwtrial"
    const {state} = invoke(["edit", file, "patch.json", name])
    sameState(state, apply(p, change))
    assert.equal(state.end, short)
    assert.equal(state.selection.boundary, short)
    assert.equal(state.summary.observed.fields.unknown, end-short)
    assert.deepEqual(read(name), Buffer.from(p.save()))
    checkExport(name, end, short)
    save("short.fwrn", p.recording(true))
    p.send({View: {trial: false}})
    const locked = p.save()
    save("locked", locked)
    patch(short, restore)
    assert.throws(() => apply(p, restore), /Choose Trial/)
    invoke(["edit", "locked", "patch.json", "refused"], "read_only")
    assert(!existsSync(path("refused")))
    assert(p.close())
    const q = studio.open(locked)
    q.send({View: {trial: true}})
    q.send(seek(short))
    const revised = invoke(["edit", "locked", "patch.json", game+"-restored", "trial"])
    sameState(revised.state, apply(q, restore))
    assert.deepEqual(read(game+"-restored"), Buffer.from(q.save()))
    assert.deepEqual(Buffer.from(q.recording(true)), original)
    assert.deepEqual(read("locked"), Buffer.from(locked))
    assert.deepEqual(read(file), original)
    assert(q.close())

    // Start over from the shorter recording. Now the original is missing
    // at the final boundary and only the new trial has a frame.
    const longer = game+"-longer.fwtrial"
    const longerTrial = invoke(["edit", "short.fwrn", "patch.json", longer])
    assert.equal(longerTrial.state.summary.observed.unmatched_right, end-short)
    checkExport(longer, end, end, short)
}

function checkInputs(game, source, end) {
    const inputs = [2, 2, 6, 2]
    const file = game+"-custom.fwrn"
    save("inputs", JSON.stringify({version: 1, inputs}))
    const custom = invoke(["record", game, file, "inputs"])
    const p = studio.open(read(file))
    sameState(custom.state, p.state)
    assert.equal(p.state.end, inputs.length)
    for (const [at, mask] of inputs.entries()) {
        assert.equal(p.send(seek(at)).input, mask)
        assert.deepEqual(invoke(["explain", file, at]).explanation, p.explain())
    }
    assert(p.close())
    const {summary} = invoke(["compare", file, source])
    assert.equal(summary.original_inputs, inputs.length)
    assert.equal(summary.observed.common_through, inputs.length)
    assert.equal(summary.observed.unmatched_right, end-inputs.length)
    assert.equal(summary.observed.fields.unknown, end-inputs.length)

    // Preserve a valid FWRN envelope but change a future observation.
    // Both readers must verify past the requested boundary.
    const damaged = read(source)
    damaged[damaged.length-6] ^= 1 // last boolean before the final mask and CRC
    damaged.writeUInt32LE(crc32(damaged.subarray(0, -4)), damaged.length-4)
    save("mismatch", damaged)
    assert.throws(() => studio.open(damaged), /Incompatible or damaged/)
    invoke(["inspect", "mismatch", 0], "incompatible")
    invoke(["compare", file, "mismatch"], "incompatible")
    assert.deepEqual(read("mismatch"), damaged)
}

function checkGame({id, game, tick, end, mask, rule, level, invalid, first}) {
    const file = game+".fwrn", demo = studio.open(id)
    const recorded = invoke(["record", game, file])
    assert.deepEqual(recorded.scene, demo.scene)
    sameState(recorded.state, demo.state)
    const source = read(file)
    assert.deepEqual(source, Buffer.from(demo.recording()))
    assert.equal(demo.state.end, end)
    assert(demo.close())
    checkInputs(game, file, end)
    for (let at = 0; at <= end; ++at) {
        const p = studio.open(source)
        p.send(seek(at))
        const {scene, state} = invoke(["inspect", file, at])
        assert.deepEqual(scene, p.scene)
        sameState(state, p.state)
        if (at === end) {
            assert.equal(p.explain(), null)
            invoke(["explain", file, at], "unplayed")
        } else {
            const result = invoke(["explain", file, at])
            sameState(result.state, p.state)
            assert.deepEqual(result.explanation, p.explain())
            assert.equal(result.explanation.tick, at)
            assert.equal(result.explanation.boundary, at+1)
            assert.equal(result.explanation.input, state.input)
        }
        assert.deepEqual(p.query(), p.state)
        assert(p.close())
    }
    const patch = change => save("patch.json", JSON.stringify({version: 1, target: recorded.scene.version, boundary: tick, change}))
    const p = studio.open(source)
    const anchor = p.send(seek(tick))
    for (const [change, code, message] of [
        [fields(rule, rule), "rejected", /allowed range/],
        [fields(rule, row(1, 1, 99)), "rejected", /allowed range/],
        [fields({...rule, entity: {birth_run: 2, serial: 1}}), "rejected", /allowed range/],
        [fields({...rule, value: {I32: {0: -1}}}), "rejected", /allowed range/],
        [invalid, "invalid", /game rejected/], [input(128), "invalid", /game rejected/]
    ]) {
        patch(change)
        invoke(["edit", file, "patch.json", "refused"], code)
        assert.throws(() => apply(p, change), message)
        assert.deepEqual(p.query(), anchor)
        assert.deepEqual(read(file), source)
        assert(!existsSync(path("refused")))
    }
    assert(p.close())

    for (const [index, change] of [input(mask), fields(rule), fields(level)].entries()) {
        const name = game+"-"+index+".fwtrial"
        const q = studio.open(source)
        q.send(seek(tick))
        patch(change)
        const edit = invoke(["edit", file, "patch.json", name])
        sameState(edit.state, apply(q, change))
        const pair = read(name), trial = Buffer.from(q.recording(true))
        assert.deepEqual(pair, Buffer.from(q.save()))
        assert.deepEqual(source, Buffer.from(q.recording()))
        const expected = q.state.summary
        assert.equal(expected.observed.fields.first, first[index])
        assert.deepEqual(invoke(["compare", name]).summary, expected)
        save("independent", trial)
        assert.deepEqual(invoke(["compare", file, "independent"]).summary, expected)
        const copy = studio.open(pair)
        sameState(invoke(["inspect", name]).state, copy.query())
        const decision = invoke(["explain", name, tick, "trial"])
        sameState(decision.state, copy.send(seek(tick)))
        assert.deepEqual(decision.explanation, copy.explain())
        if (index === 2) {
            const draft = game+"-staged.fwtrial"
            const staged = copy.send({Stage: {mask}})
            assert.notEqual(staged.input, mask)
            save(draft, copy.save())
            const inspected = invoke(["inspect", draft]).state
            assert.deepEqual(inspected.selection, staged.selection)
            checkExport(draft, tick, q.state.end)
            checkExport(draft, tick+1, q.state.end)
        }
        assert(copy.close())
        checkExport(name, tick, q.state.end)
        checkExport(name, tick+1, q.state.end)
        if (id === 2 && index === 1) {
            assert.equal(q.state.end, 39)
            assert.equal(expected.observed.fields.unknown, 302)
            assert.equal(expected.observed.facts.first, 30)
            assert.equal(decision.explanation.decision.support, "unsupported")
            checkExport(name, 39, 39)
            checkExport(name, 341, 39)
            invoke(["inspect", name, 40, "trial"], "boundary")
            invoke(["explain", name, 39, "trial"], "unplayed")
        }
        for (const bad of [incompatible(source), incompatible(pair, true), pair.subarray(0, -1)]) {
            save("bad", bad)
            assert.throws(() => studio.open(bad), /Incompatible or damaged/)
            invoke(["inspect", "bad"], "incompatible")
            invoke(["edit", "bad", "patch.json", "refused"], "incompatible")
            invoke(["export", "bad", tick, "refused"], "incompatible")
            assert(!existsSync(path("refused")))
            assert.deepEqual(read("bad"), bad)
            assert.deepEqual(Buffer.from(q.save()), pair)
        }
        q.send("Discard")
        assert.deepEqual(Buffer.from(q.recording()), source)
        assert(q.close())
        assert.deepEqual(read(file), source)
    }

    linkSync(path(file), path(game+"-link"))
    symlinkSync(file, path(game+"-symlink"))
    for (const dest of [file, game+"-link", game+"-symlink"]) {
        invoke(["record", game, dest], "create", 2)
        invoke(["edit", file, "patch.json", dest], "create", 2)
    }
    assert.deepEqual(read(file), source)
    console.log(game, "matched Studio at boundaries 0–"+end+", all played ticks, three trials and six refusals.")
}

try {
    assert.deepEqual(invoke(["help"]).games, studio.games)
    save("oversize", Buffer.alloc(4194305))
    invoke(["inspect", "oversize"], "read")
    save("oversize", Buffer.alloc(65537))
    invoke(["record", "mote", "refused", "oversize"], "read")
    assert(!existsSync(path("refused")))
    checkGame({id: 1, game: "Mote", tick: 71, end: 124, mask: 1,
        rule: row(1, 11, 1), level: row(12, 1, 220), first: [72, 26, 72],
        invalid: fields(row(11, 1, 90), row(12, 1, 188))})
    checkGame({id: 2, game: "Crossing", tick: 29, end: 341, mask: 2,
        rule: row(1, 11, 0, "U32"), level: row(21, 3, 138), first: [30, 28, 28],
        invalid: fields(row(21, 2, 201), row(21, 3, 10))})
    checkShortTrial("Mote.fwrn", "Mote", 124, 102, fields(row(1, 11, 64)), fields(row(1, 11, 8)))
    checkShortTrial("Crossing.fwrn", "Crossing", 341, 39, fields(row(1, 11, 0, "U32")), fields(row(1, 11, 3, "U32")))
    invoke(["compare", "Crossing.fwrn", "Mote.fwrn"], "incompatible")
    invoke(["edit", "Mote.fwrn", "patch.json", "refused"], "incompatible")
    assert(!existsSync(path("refused")))
    console.log(commands, "offline wake studio invocations passed, including exact files, PNG pixels and incompatible content.")
} finally {
    rmSync(cwd, {recursive: true, force: true})
}
