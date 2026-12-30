// Compare the module actually embedded in Studio with the native CLI.
import assert from "node:assert/strict"
import {spawnSync} from "node:child_process"
import {readFileSync} from "node:fs"
import {crc32} from "node:zlib"
import {createCauseReader} from "./engine.mjs"

const cli = process.argv[2] ?? "target/watchtrace"
const html = readFileSync("target/framewake.html", "utf8")
const source = html.match(/id="causeEngine">([A-Za-z0-9+/=]+)<\/script>/)[1]
const wasm = Buffer.from(source, "base64")
assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(wasm)), [])
const read = await createCauseReader(wasm)
const player = readFileSync("target/crossing.html", "utf8")
assert(!player.includes("causeEngine") && !player.includes(source))

function native(args, input = Buffer.alloc(0), status = 0) {
    const result = spawnSync(cli, args, {input, timeout: 10000})
    assert.equal(result.status, status, args.join(" ") + "\n" + result.stderr)
    if (status) assert.equal(result.stdout.length, 0)
    return result.stdout
}

const saved = native(["record", "1", "...RRR.H"])
const demo = read("hit")
const encoded = Buffer.from(demo.text)
assert.deepEqual(read(saved), demo)
assert.deepEqual(read(encoded), {...demo, replayed: false})
const pretty = Buffer.from(JSON.stringify(demo.report, null, 2))
assert.deepEqual(read(pretty).report, demo.report)
assert.deepEqual(JSON.parse(native(["follow", "6"], pretty)), JSON.parse(native(["follow", "6"], encoded)))
const reordered = Buffer.from(JSON.stringify(demo.report, (_, value) =>
    value && typeof value === "object" && !Array.isArray(value)
        ? Object.fromEntries(Object.entries(value).reverse()) : value))
assert.deepEqual(read(reordered).report, demo.report)
assert.deepEqual(JSON.parse(native(["changes"], reordered)).changes.map(({decision}) => decision.sequence), [6, 9, 11])
const largest = Buffer.from(demo.text.padEnd(262144))
assert.deepEqual(read(largest).report, demo.report)
assert.equal(JSON.parse(native(["changes"], largest)).changes.length, 3)
const tooLarge = Buffer.concat([largest, Buffer.from(" ")])
assert.throws(() => read(tooLarge))
native(["changes"], tooLarge, 1)
assert.deepEqual(read(native(["record", "2", "...RRRDH"])), read("duck"))
assert.equal(read("duck").report.entries.at(-1).output.value.Bool[0], false)

// A different game consumes one unit each tick. Exercise both independent
// limits and verify the entire chain, including its oldest retained edge.
function countdown(count) {
    const report = structuredClone(demo.report)
    const actor = report.subjects[0]
    actor.name = "Beacon"
    actor.fields = [{id: 1, component: "Lamp", name: "Fuel", unit: "ml", kind: {I32: {min: 0, max: count}}, editable: false}]
    report.name = "Countdown"
    report.subjects = [actor]
    report.systems = [{id: 1, name: "Burn", inputs: [], rule: ""}]
    report.origin.version.game = 91
    report.end = count + 1
    report.evicted = 1
    report.entries = Array.from({length: count}, (_, i) => ({
        sequence: i + 2, tick: i + 1, system: 1,
        output: {entity: actor.id, field: 1, value: {I32: {0: count - i - 1}}},
        before: {I32: {0: count - i}}, inputs: [], evidence: "Observed",
        parent: i ? {Recorded: {0: i + 1}} : {Evicted: {0: 1}}
    }))
    return Buffer.from(JSON.stringify(report))
}
const full = countdown(1024)
const entries = read(full).report.entries
const chain = JSON.parse(native(["follow", "1025"], full))
assert.deepEqual(chain.steps.map(s => s.decision), entries.toReversed())
assert.deepEqual(chain.stop, {Evicted: {0: 1}})
const over = countdown(1025)
assert(over.length < 262144)
assert.throws(() => read(over))
native(["changes"], over, 1)

const cases = [
    ["...RRR.H", 64, 0], ["...RRRDH", 64, 0], ["...RRR.H", 7, 0], ["...RRR.H", 64, 6],
    ["...RRRH", 64, 0],
    ["...RRR.H", 1, 0], ["...RRR.H", 1, 8], ["...RRR.H", 1024, 2], ["", 64, 0],
    ["......D", 64, 0], ["RRR....", 64, 0], [".".repeat(17), 16, 0], ["RRRRRRRR", 64, 0],
    ["...RRR.HLRD".padEnd(64, "."), 64, 0], ["...RRR.HLRD".padEnd(64, "."), 5, 0]
]
let checked = 0
for (const [commands, limit, first] of cases) {
    const bytes = native(["record", "87", commands])
    const json = native(["trace", String(limit), String(first)], bytes)
    const result = read(bytes, limit, first)
    assert.equal(result.text, json.toString().trim())
    assert.deepEqual(read(json).report, result.report)
    const {entries, evicted} = result.report
    const index = JSON.parse(native(["changes"], json))
    assert.deepEqual(index.origin, result.report.origin)
    assert.equal(index.evicted, evicted)
    assert.deepEqual(index.changes.map(step => step.decision), entries.filter(e =>
        e.evidence === "Observed" && e.before && JSON.stringify(e.before) !== JSON.stringify(e.output.value)))
    for (const item of entries) {
        const {steps, stop} = JSON.parse(native(["follow", String(item.sequence)], json))
        let cursor = item
        for (const step of steps) {
            assert.deepEqual(step.decision, cursor)
            assert.equal(step.producer.id, cursor.system)
            assert.equal(step.field.id, cursor.output.field)
            if (cursor.parent.Recorded) cursor = entries[cursor.parent.Recorded[0] - evicted - 1]
        }
        assert.deepEqual(stop, cursor.parent)
        assert(!stop.Recorded)
        checked++
    }
    if (evicted) {
        const gone = JSON.parse(native(["follow", String(evicted)], json))
        assert.deepEqual(gone.steps, [])
        assert.deepEqual(gone.stop, {Evicted: {0: evicted}})
    }
}

for (const args of [["record", "0", "."], ["record", "1", "?"], ["trace", "0"], ["trace", "64", "9"],
    ["trace", "1025"], ["follow", "0"], ["follow", "12"], ["follow", "-1"], ["unknown"]]) {
    native(args, args[0] === "follow" ? encoded : saved, 1)
}
for (const [limit, first] of [[0, 0], [64, 9], [1025, 0], [-1, 0], [1.25, 0], [1, 2**32]]) {
    assert.throws(() => read(saved, limit, first))
}
const altered = Buffer.from(saved)
altered[altered.length - 9] ^= 1 // wrong final X, with a valid CRC
altered.writeUInt32LE(crc32(altered.subarray(0, -4)), altered.length - 4)
for (const bad of [altered, saved.subarray(0, -1), Buffer.alloc(262145)]) {
    native(["trace"], bad, 1)
    assert.throws(() => read(bad))
}
for (const bad of [
    Buffer.from([255]), Buffer.from("{}"), Buffer.from(demo.text.replace('"name":', '"name":"X","name":')),
    Buffer.from(demo.text.replace('"framewake_causes":1', '"framewake_causes":2')),
    Buffer.from(demo.text.replace('"Recorded":{"0":5}', '"Recorded":{"0":9}')),
    Buffer.from(demo.text.replace('"sequence":1', '"sequence":0')),
    Buffer.from(demo.text.replace('"Observed"', '"Possibly"')),
    Buffer.from(demo.text.replace('"Health"', JSON.stringify("A".repeat(97))))
]) {
    native(["follow", "6"], bad, 1)
    native(["changes"], bad, 1)
    assert.throws(() => read(bad))
}
const large = native(["record", "9007199254740993", "...RRR.H"])
const exact = native(["trace"], large)
assert(exact.toString().includes('"birth_run":9007199254740993'))
assert.throws(() => read(large), /exact range/)
assert.throws(() => read(exact), /exact range/)
assert.deepEqual(read(saved), demo)
console.log("Native and offline Wasm matched", cases.length, "runs and", checked, "cause paths. Invalid inputs refused.")
