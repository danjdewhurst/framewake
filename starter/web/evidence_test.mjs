// node starter/web/evidence_test.mjs [wasm [native assist.json]]
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {createGame, WIDTH, HEIGHT} from "./engine.mjs"
import {EVIDENCE_LIMIT, openEvidence} from "./evidence.mjs"

const examples = process.argv[2] === "--examples"
const wasm = readFileSync(examples ? "target/firefly.wasm" : process.argv[2] ?? "target/firefly.wasm")
const encode = value => Buffer.from(JSON.stringify(value))
const open = data => openEvidence(wasm, encode(data))
const game = await createGame(wasm)

function trace(inputs) {
    game.open(encode({firefly: 1, inputs}))
    return Array.from(inputs, (_, i) => game.explain(i))
}

function fixture(inputs, fork, motion = inputs, facts = {}) {
    const baseline = trace(inputs), candidate = trace(motion)
    for (const tick of candidate) tick.input = {...baseline[tick.tick].input}
    return {
        evidence: 1, course: 1, flight: {firefly: 1, inputs}, fork, baseline, candidate,
        comparison: {first: null, last: null, field: null, left: null, right: null,
            differing: 0, unmatched: 0, ...facts}
    }
}

const unchanged = fixture(".UDB", 3)
const same = await open(unchanged)
assert.deepEqual(same.summary.boundaries, [])
assert.deepEqual(same.summary.comparison, unchanged.comparison)
assert.deepEqual(same.tick("candidate", 3).input, {up: true, down: true})
assert.deepEqual(Object.keys(same).sort(), ["paint", "summary", "tick"])
assert.throws(() => { same.summary.baseline.end = 2 }, TypeError)
const copy = same.tick("baseline", 1)
copy.after.position.y = -1
assert.deepEqual(same.tick("baseline", 1), unchanged.baseline[1])

const straight = ".".repeat(144)
const climb = ".".repeat(137) + "U".repeat(6) + "."
const assist = fixture(straight, 137, climb, {
    first: 138, last: 144, field: "after.position.y", left: 104, right: 102, differing: 7
})
// File field order must not determine the reported first change.
assist.baseline[137] = Object.fromEntries(Object.entries(assist.baseline[137]).reverse())
const view = await open(assist)
assert.deepEqual(view.summary, {
    inputs: straight, fork: 137, baseline: {end: 144, score: 1, status: "lost"},
    candidate: {end: 144, score: 1, status: "playing"}, comparison: assist.comparison,
    boundaries: [138, 139, 140, 141, 142, 143, 144]
})
assert.deepEqual(view.tick("candidate", 137), assist.candidate[137])
assert.deepEqual(view.tick("baseline", 143), assist.baseline[143])
if (process.argv[3]) {
    const native = await openEvidence(wasm, readFileSync(process.argv[3]))
    assert.deepEqual(native.summary, view.summary)
    for (const side of ["baseline", "candidate"])
        for (let i = 0; i < straight.length; ++i) assert.deepEqual(native.tick(side, i), view.tick(side, i))
}
assert.throws(() => view.summary.boundaries.pop(), TypeError)
assert.throws(() => { view.summary.comparison.first = 0 }, TypeError)

const pixels = new Uint8ClampedArray(WIDTH * HEIGHT * 4)
function parity(subject, side, inputs, boundary, boxes) {
    game.open(encode({firefly: 1, inputs}))
    assert.ok(game.seek(boundary))
    assert.equal(subject.paint(side, boundary, pixels, boxes), pixels)
    assert.deepEqual(pixels, game.paint(false, undefined, boxes))
}
for (const boundary of [144, 0, 137, 138, 54, 144]) {
    parity(view, "candidate", climb, boundary, true)
    parity(view, "baseline", straight, boundary, false)
}
const rejoined = await open(fixture("B..", 0, "DU.", {
    first: 1, last: 2, field: "after.position.y", left: 104, right: 106, differing: 2
}))
assert.deepEqual(rejoined.summary.boundaries, [1, 2])
assert.deepEqual(rejoined.tick("candidate", 0).input, {up: true, down: true})

assert.ok(game.demo())
const demo = JSON.parse(Buffer.from(game.save())).inputs
const shorter = fixture(demo, 90, straight, {
    first: 91, last: 144, field: "after.position.y", left: 102, right: 104,
    differing: 54, unmatched: 1056
})
const loss = await open(shorter)
assert.deepEqual(loss.summary.baseline, {end: 1200, score: 12, status: "won"})
assert.deepEqual(loss.summary.candidate, {end: 144, score: 1, status: "lost"})
assert.deepEqual(loss.tick("candidate", 90).input, {up: true, down: false})
assert.deepEqual(loss.tick("baseline", 1199).events, [{kind: "win", target: null}])
parity(loss, "baseline", demo, 1200, true)
parity(loss, "candidate", straight, 144, true)
const last = pixels.slice()
for (const at of [-1, 1.5, "1", NaN, 145, 1200, 2 ** 32]) {
    assert.throws(() => loss.paint("candidate", at, pixels), RangeError)
    assert.throws(() => loss.tick("candidate", at), RangeError)
}
assert.throws(() => loss.tick("candidate", 144), RangeError)
assert.throws(() => loss.paint("other", 0, pixels), RangeError)
assert.throws(() => loss.tick("__proto__", 0), RangeError)
assert.deepEqual(pixels, last)

async function rejectEdits(source, edits) {
    for (const edit of edits) {
        const data = structuredClone(source)
        edit(data)
        await assert.rejects(open(data), /Invalid Firefly evidence/, String(edit))
    }
}
await rejectEdits(unchanged, [
    d => d.evidence = true, d => d.course = 2, d => d.flight.firefly = "1",
    d => d.flight.extra = null, d => d.extra = true, d => d.flight.inputs = ".UDB".repeat(301),
    d => d.flight.inputs = ".UDX", d => d.flight.inputs = "", d => d.flight.inputs = null,
    d => d.fork = -1, d => d.fork = 4, d => d.fork = 1.5, d => d.fork = false,
    d => d.baseline.pop(), d => d.candidate.push(d.candidate[3]), d => d.candidate = {},
    d => d.baseline.reverse(), d => d.candidate[1] = null, d => d.candidate[0].tick = false,
    d => d.baseline[1].boundary++, d => d.baseline[1].result = "missing",
    d => d.baseline[0].input.up = true, d => d.candidate[3].input.down = false,
    d => d.candidate[2].resolved.y = 1, d => d.candidate[3].requested.x = 2,
    d => d.candidate[3].after.size.x++, d => d.baseline[1].before.position.x++,
    d => d.baseline[0].events = {}, d => d.candidate[0].score = false,
    d => d.baseline[1].extra = 1, d => delete d.candidate[1].requested,
    d => d.comparison.first = 0, d => d.comparison.extra = null, d => delete d.comparison
])
await rejectEdits(assist, [
    d => d.fork++, d => d.candidate.pop(), d => d.candidate[137].input.up = true,
    d => d.candidate[137].requested.y = 0, d => d.candidate[143].status = "lost",
    d => d.baseline[143].events.reverse(), d => d.baseline[143].events[0].target.index++,
    d => d.baseline[143].events[1].target.actor.position.x++,
    d => d.baseline[143].events[0].target.motion.y++, d => d.baseline[143].events.pop(),
    d => d.candidate[143].events = d.baseline[143].events,
    ...Object.keys(assist.comparison).map(key => d => d.comparison[key] = null)
])
await rejectEdits(shorter, [d => d.candidate.push(d.baseline[144])])
// A self-consistent pair still cannot replace the baseline's actual inputs.
const forged = fixture("U", 0)
forged.flight.inputs = "."
for (const side of [forged.baseline, forged.candidate]) side[0].input.up = false
await assert.rejects(open(forged), /Report mismatch/)

const edge = fixture("U".repeat(53), 52)
await open(edge)
await rejectEdits(edge, [d => d.candidate[52].resolved.y = -2])

const json = JSON.stringify(unchanged)
for (const bytes of [
    json, new Uint16Array(2), Buffer.alloc(0), Buffer.alloc(EVIDENCE_LIMIT + 1),
    Buffer.from([0xff]), Buffer.from("\ufeff" + json), Buffer.from(json + "{}"),
    Buffer.from(json.slice(1)), Buffer.from("null"), Buffer.from("[]"),
    Buffer.from(json.replace('"course":1', '"course":1.0')),
    Buffer.from(json.replace('"score":0', '"score":1e-999')),
    Buffer.from(json.replace('"up":false', '"up":true,"up":false')),
    Buffer.from(json.replace('"course":1', '"course":2,"co\\u0075rse":1'))
]) await assert.rejects(openEvidence(wasm, bytes))
await openEvidence(wasm, Buffer.from(json.padEnd(EVIDENCE_LIMIT)))
console.log(examples ? JSON.stringify({assist, shorter, unchanged}) : "Firefly evidence replay and frame parity passed.")
