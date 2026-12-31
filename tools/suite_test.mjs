// Exercise both file hosts from an empty working directory with no PATH.
// Optionally retain synthetic inputs for the Chrome check.
import assert from "node:assert/strict"
import {spawnSync} from "node:child_process"
import {existsSync, linkSync, mkdirSync, mkdtempSync, readFileSync, readdirSync,
        rmSync, symlinkSync, writeFileSync} from "node:fs"
import {tmpdir} from "node:os"
import {join, resolve} from "node:path"
import {crc32} from "node:zlib"
import {createProjects, PROJECT_FILE_LIMIT} from "../studio/project_engine.mjs"

const wake = resolve(process.argv[2] ?? "target/wake")
const html = resolve("target/framewake.html"), host = resolve("tools/suite.mjs")
const keep = process.argv[3]
const root = keep ? resolve(keep) : mkdtempSync(join(tmpdir(), "framewake-suite-"))
if (keep) mkdirSync(root, {mode: 0o700})
const path = name => join(root, name)
const read = name => readFileSync(path(name))
const json = name => JSON.parse(read(name))
const save = (name, data) => writeFileSync(path(name), JSON.stringify(data), {flag: "wx"})

function exec(cmd, args, status) {
    const result = spawnSync(cmd, args, {cwd: root, env: {}, timeout: 15000, maxBuffer: 5*1024*1024})
    assert.equal(result.status, status, JSON.stringify({args, out: result.stdout?.toString().slice(0, 500),
        err: result.stderr?.toString(), error: result.error}))
    return result.stdout
}
const studio = (...args) => JSON.parse(exec(wake, ["studio", ...args.map(String)], 0)).data
const suite = (status, ...args) => JSON.parse(exec(wake, ["suite", ...args], status))
function run(dir, out, status, actual = out) {
    const native = exec(wake, ["suite", "run", dir, out], status)
    const wasm = exec(process.execPath, [host, dir, out+"-wasm", html], status)
    assert(native.equals(wasm) && read(actual+"/report.json").equals(native))
    assert.deepEqual(readdirSync(path(actual)), readdirSync(path(actual+"-wasm")))
    for (const name of readdirSync(path(actual))) assert(read(actual+"/"+name).equals(read(actual+"-wasm/"+name)))
    return JSON.parse(native)
}
function edit(game, boundary, name, change) {
    const target = studio("inspect", game+".fwrn").scene.version
    save(name+".json", {version: 1, boundary, target, change})
    studio("edit", game+".fwrn", name+".json", name+".fwtrial")
}
const fields = (serial, field, value) =>
    ({Fields: {rows: [{entity: {birth_run: 1, serial}, field, value}]}})

function sortedJSON(value, indent) {
    const ordered = (_, v) => v && typeof v === "object" && !Array.isArray(v) ?
        Object.fromEntries(Object.keys(v).sort().map(k => [k, v[k]])) : v
    return Buffer.from(JSON.stringify(value, ordered, indent))
}

function checkReports(game, report, good, gaps) {
    const invalid = /version 1 Framewake suite report/
    function reject(original, edit) {
        const r = structuredClone(original)
        edit(r, r.cases[0])
        assert.throws(() => game.failureList(Buffer.from(JSON.stringify(r))), invalid, String(edit))
    }
    for (const edit of [
        r => r.pass++,
        r => r.version++,
        r => r.cases[1].target.build++,
        r => r.cases[1].target.schema++,
        r => r.cases[1].target.content++,
        (r, c) => r.cases[0] = {name: c.name, status: "pass"},
        (r, c) => c.reason = "unobserved",
        (r, c) => c.target = null,
        (r, c) => c.observe = null,
        (r, c) => c.observe.fields = [],
        (r, c) => {
            c.observe.fields = []
            c.observe.events = false
            c.fields.same = c.events.same = 0
        },
        (r, c) => c.observe.fields[0].field = 11,
        (r, c) => c.fields.same--,
        (r, c) => { c.fields.same--; c.fields.unknown++ },
        (r, c) => c.events.same = 0,
        (r, c) => delete c.events,
        (r, c) => c.first_unknown = 0,
        (r, c) => c.artifact = "failure-1.fwcase",
        (r, c) => c.fields.first = 0
    ]) reject(good, edit)
    for (const edit of [
        (r, c) => c.fields.last = c.fields.first,
        (r, c) => c.fields.changed++,
        (r, c) => c.first.tick++,
        (r, c) => c.first.difference.Field.actual = c.first.difference.Field.expected.value,
        (r, c) => c.repro = null,
        (r, c) => c.repro.expected_crc++,
        (r, c) => c.artifact = "failure-2.fwcase",
        r => r.cases[1].events.unknown--,
        r => r.cases[1].fields.same++,
        r => r.cases[1].first_unknown++,
        r => r.cases[2].observe.fields.splice(1, 1),
        r => r.cases[3].events.unknown++,
        r => r.cases[4].first_unknown = null,
        r => r.cases[4].reason = "matched",
        r => r.cases[4].name = r.cases[3].name
    ]) reject(report, edit)
    reject(gaps, (r, c) => c.end = 0)
    reject(gaps, (r, c) => c.events.same++)
    const duplicate = JSON.stringify(good).replace('"pass":2', '"pass":0,"pass":2')
    assert.throws(() => game.failureList(Buffer.from(duplicate)), invalid)
    const padded = Buffer.alloc(PROJECT_FILE_LIMIT+1, 32)
    Buffer.from(JSON.stringify(good)).copy(padded)
    assert.throws(() => game.failureList(padded), invalid)
    assert.throws(() => game.failureList(padded.subarray(0, PROJECT_FILE_LIMIT)), /All cases passed/)
    assert.throws(() => game.failureList(sortedJSON(good, 2)), /All cases passed/)
    assert.throws(() => game.failureList(sortedJSON(gaps, 2)), /Missing evidence/)
    const {failed} = game.failureList(sortedJSON(report, 2))
    assert.deepEqual(failed, report.cases.filter(c => c.status === "failure"))
    const session = game.openFailure(failed[1])
    assert.equal(session.state.at.boundary, 29)
    assert(session.close())
}

try {
    for (const dir of ["cases", "gaps", "ok", "limits", "failures"]) mkdirSync(path(dir))
    studio("record", "mote", "mote.fwrn")
    studio("record", "crossing", "crossing.fwrn")
    edit("mote", 71, "turn", {Input: {mask: 1}})
    edit("crossing", 29, "fall", fields(1, 11, {U32: {0: 0}}))
    edit("crossing", 28, "pier", fields(21, 3, {I32: {0: 138}}))
    save("events.json", {version: 1, first: 29, through: 341, fields: [], events: true})
    save("tail.json", {version: 1, first: 40, through: 341, fields: [], events: true})
    suite(0, "save", "mote.fwrn", "cases/pond.fwcase")
    suite(0, "save", "fall.fwtrial", "cases/tail.fwcase", "tail.json")
    suite(0, "save", "turn.fwtrial", "cases/lantern.fwcase")
    suite(0, "save", "fall.fwtrial", "cases/missed-jump.fwcase", "events.json")
    suite(0, "save", "pier.fwtrial", "cases/pier.fwcase")
    const before = new Map(readdirSync(path("cases")).map(n => [n, read("cases/"+n)]))
    const report = run("cases", "report", 1)
    assert(read("report/report.json").equals(readFileSync(new URL("../docs/suite-report.json", import.meta.url))))
    for (const data of [...before.values(), ...report.cases.filter(c => c.repro).map(c => read("report/"+c.artifact))]) {
        const c = JSON.parse(data)
        assert.equal(c.expected_crc, crc32(JSON.stringify(c.target) + JSON.stringify(c.observe) + JSON.stringify(c.expected)))
    }
    assert.deepEqual([report.pass, report.failure, report.missing], [1, 3, 1])
    const [turn, jump, pier, pond, tail] = report.cases
    assert.deepEqual(report.cases.map(c => c.name), [...before.keys()].sort())
    assert.deepEqual(turn.fields, {same: 72, changed: 53, unknown: 0, first: 72, last: 124})
    assert.deepEqual(turn.first.difference.Field.actual, {I32: {0: 164}})
    assert.deepEqual(turn.first.difference.Field.expected.value, {I32: {0: 168}})
    assert.equal(jump.events.first, 30)
    assert.equal(jump.events.unknown, 302)
    assert.equal(jump.first.difference.Events.expected[0].Event.kind, 2)
    assert.deepEqual(jump.first.difference.Events.actual, [])
    assert.deepEqual(pier.fields, {same: 319, changed: 23, unknown: 0, first: 28, last: 50})
    assert.equal(pond.status, "pass")
    assert.equal(tail.status, "missing")
    assert.equal(tail.first_unknown, 40)
    assert.equal(tail.first, null)
    assert.equal(tail.repro, null)
    const reduced = run("report", "again", 1)
    assert.deepEqual(reduced.cases.map(c => c.first), [turn.first, jump.first, pier.first])
    // The OS follows the link before "..". Lexical normalization would
    // read the opposite verdict and write into the existing decoy directory.
    mkdirSync(path("real/child"), {recursive: true})
    symlinkSync("real/child", path("route"))
    for (const [input, decoy, status] of [["pier", "pond", 1], ["pond", "pier", 0]]) {
        const dir = input+"-cases", out = input+"-out"
        for (const folder of [dir, "real/"+dir, out, out+"-wasm"]) mkdirSync(path(folder))
        linkSync(path("cases/"+input+".fwcase"), path("real/"+dir+"/case.fwcase"))
        linkSync(path("cases/"+decoy+".fwcase"), path(dir+"/case.fwcase"))
        const check = run("route/../"+dir, "route/../"+out, status, "real/"+out)
        assert.equal(check.cases[0].status, status ? "failure" : "pass")
        assert.deepEqual(readdirSync(path(out)), [])
        assert.deepEqual(readdirSync(path(out+"-wasm")), [])
    }
    const wasm = Buffer.from(readFileSync(html, "utf8").match(/id="projectWasm">([A-Za-z0-9+/=]+)<\/script>/)[1], "base64")
    assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(wasm)), [])
    const game = await createProjects(wasm)
    for (const item of [turn, jump, pier]) {
        assert.equal(item.repro.recording.inputs.length, item.first.boundary)
        assert.equal(item.repro.expected.length, 1)
        assert.deepEqual(item.repro, json("report/"+item.artifact))
        const p = game.openFailure(item)
        assert.equal(p.state.at.boundary, item.first.tick)
        assert.equal(p.state.end, item.first.boundary)
        const file = item.name+".fwrn"
        writeFileSync(path(file), p.recording())
        assert.deepEqual(p.explain(), studio("explain", file, item.first.tick).explanation)
        assert(p.close())
        const bad = structuredClone(item)
        bad.first.tick++
        assert.throws(() => game.openFailure(bad), /could not reproduce/)
    }
    // A failed write, even through a filesystem alias, never rebases a case.
    for (const alias of ["hard", "soft"]) {
        const dest = alias+".fwcase"
        if (alias === "hard") linkSync(path("cases/pond.fwcase"), path(dest))
        else symlinkSync("cases/pond.fwcase", path(dest))
        assert.equal(suite(2, "save", "turn.fwtrial", dest).code, "create")
    }
    assert.equal(suite(2, "run", "cases", "report").code, "create")
    exec(process.execPath, [host, "cases", "report", html], 2)
    for (const [name, data] of before) assert(read("cases/"+name).equals(data))
    assert.deepEqual(json("report/report.json"), report)
    const missing = {
        truncated_input: c => c.recording.inputs.pop(),
        changed_input: c => c.recording.inputs[0] ^= 1,
        changed_assets: c => c.recording.settings[1].value.I32[0]++,
        incompatible_build: c => c.target.build++,
        incompatible_schema: c => c.target.schema++,
        invalid_expectations: c => c.expected.pop()
    }
    for (const [reason, change] of Object.entries(missing)) {
        const c = json("cases/pond.fwcase")
        change(c)
        save("gaps/"+reason+".fwcase", c)
    }
    // A valid Y equal to the observed value used to turn this failure into a pass.
    const damaged = structuredClone(pier.repro)
    assert.equal(damaged.expected[0].values[0].I32[0], 185)
    damaged.expected[0].values[0].I32[0] ^= 1
    assert.deepEqual(damaged.expected[0].values[0], pier.first.difference.Field.actual)
    save("gaps/invalid_expectations.y.fwcase", damaged)
    const retargeted = structuredClone(pier.repro)
    retargeted.observe.fields[0].field = 1
    save("gaps/invalid_expectations.field.fwcase", retargeted)
    const edited = json("cases/pond.fwcase")
    edited.expected[0].values[0].I32[0] ^= 1
    save("gaps/invalid_expectations.saved.fwcase", edited)
    const event = structuredClone(jump.repro)
    event.expected[0].events[0].Event.kind = 1
    save("gaps/invalid_expectations.event.fwcase", event)
    const unchecked = structuredClone(pier.repro)
    delete unchecked.expected_crc
    save("gaps/invalid_case.unchecked.fwcase", unchecked)
    writeFileSync(path("gaps/invalid_case.fwcase"), read("cases/pond.fwcase").subarray(0, -1))
    writeFileSync(path("gaps/too-large.fwcase"), Buffer.alloc(524289))
    symlinkSync("../cases/pond.fwcase", path("gaps/link.fwcase"))
    mkdirSync(path("gaps/directory.fwcase"))
    const gaps = run("gaps", "missing", 2)
    assert.equal(gaps.missing, 15)
    for (const c of gaps.cases) {
        const reason = /^(too-large|link|directory)\./.test(c.name) ? "unreadable" : c.name.split(".")[0]
        assert.equal(c.reason, reason)
        assert.equal(c.repro, null)
    }
    assert.throws(() => game.failureList(read("missing/report.json")), /Missing evidence/)
    for (const n of [0, 1024]) {
        save(n+".json", {version: 1, inputs: Array(n).fill(0)})
        studio("record", "crossing", n+".fwrn", n+".json")
        suite(0, "save", n+".fwrn", "ok/"+n+".fwcase")
    }
    const good = run("ok", "pass", 0)
    assert.deepEqual(good.cases.map(c => c.fields.same), [1, 1025])
    assert.throws(() => game.failureList(read("pass/report.json")), /All cases passed/)
    checkReports(game, report, good, gaps)
    assert.equal(suite(2, "run", "limits", "empty").code, "cases")
    exec(process.execPath, [host, "limits", "empty", html], 2)
    assert(!existsSync(path("empty")))
    const names = Array.from({length: 124}, (_, i) => String(i))
    names.push("z".repeat(248), 'quote"tab\t', "éclair", "灯")
    for (const name of names) linkSync(path("ok/1024.fwcase"), path("limits/"+name+".fwcase"))
    const full = run("limits", "full", 0)
    assert.equal(full.pass, 128)
    assert(full.cases.every(c => c.fields.same === 1025 && c.events.same === 1025))
    // Every failure must retain the entire input prefix at the last boundary.
    edit("1024", 1023, "last-step", {Input: {mask: 2}})
    suite(0, "save", "last-step.fwtrial", "last-step.fwcase")
    for (const name of names) linkSync(path("last-step.fwcase"), path("failures/"+name+".fwcase"))
    const many = run("failures", "many", 1)
    assert.equal(many.failure, 128)
    assert(many.cases.every(c => c.first.tick === 1023 && c.first.boundary === 1024 && c.repro.inputs === 1024))
    const largest = read("many/report.json")
    assert(largest.length <= PROJECT_FILE_LIMIT)
    const {failed} = game.failureList(largest)
    assert.equal(failed.length, 128)
    assert.deepEqual(game.failureList(sortedJSON(many)).failed, failed)
    const last = game.openFailure(failed[127])
    assert.equal(last.state.at.boundary, 1023)
    assert.equal(last.state.end, 1024)
    assert(last.close())
    writeFileSync(path("limits/extra.fwcase"), "")
    assert.equal(suite(2, "run", "limits", "excess").code, "limit")
    exec(process.execPath, [host, "limits", "excess", html], 2)
    assert(!existsSync(path("excess")))
    console.log("Native and Wasm reports and reduced cases match. Mote tick 71, Crossing ticks 29 and 27.")
} finally {
    if (!keep) rmSync(root, {recursive: true, force: true})
}
