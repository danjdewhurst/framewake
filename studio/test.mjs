import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {createEngine, WIDTH, HEIGHT, LIMIT, BYTES} from "./engine.mjs"

const wasm = readFileSync(process.argv[2] ?? "target/studio.wasm")
assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(wasm)), [])
const engine = await createEngine(wasm)
const trial = engine.demo()
const original = {...trial, rules: {...trial.rules, grace: 0}}
assert.equal(trial.inputs.length, 341)
assert.deepEqual(engine.open(engine.save(trial)), trial)
const fall = engine.run(original), success = engine.run(trial)
assert.deepEqual([fall.slip, fall.end, fall.at(39)[6]], [27, 39, 1])
assert.deepEqual([success.slip, success.end, success.at(341)[6]], [27, 341, 2])
assert.deepEqual(Array.from(success.at(38).subarray(0, 2)), [162, 133])
assert.deepEqual(engine.compare(original, trial), {
    first: 0, common_through: 39, compared_through: 30,
    first_difference: {boundary: 30, field: "Field.PositionY", slot: 0},
    unmatched_a: 0, unmatched_b: 302
})
assert.equal(engine.compare(trial, trial).first_difference, null)
assert.equal(engine.compare({...trial, inputs: []}, trial).unmatched_b, 341)
assert.throws(() => fall.at(40))
assert.throws(() => engine.live(original, 40))
assert.equal(fall.append(2), false)
const frame = new Uint8ClampedArray(WIDTH * HEIGHT * 4)
engine.paint(success, 38, frame)
const png = readFileSync(new URL("../docs/crossing.png", import.meta.url))
assert.deepEqual(Buffer.from(engine.png()), png)
const actor = new Uint8ClampedArray(frame.length)
engine.actor(success, 38, actor, 0)
assert.ok(actor.some(n => n !== 0))
assert.equal(actor[3], 0)
assert.equal(actor[((133 + 4) * WIDTH + 162 + 10) * 4 + 3], 255)
assert.deepEqual(Buffer.from(engine.png()), png)
engine.actor(success, 38, actor, 500)
assert.ok(!actor.some(n => n !== 0))
const still = frame.slice()
engine.paint(success, 38, frame, 140)
assert.notDeepEqual(frame, still)
assert.throws(() => engine.paint(success, 38, frame, -1))
assert.deepEqual(Buffer.from(engine.archive(trial)).subarray(0, 4).toString(), "FWTL")
for (const [i, samples] of [6144, 4096, 17408, 12288].entries()) {
    const sound = engine.sound(i)
    assert.equal(sound.length, samples)
    assert.ok(sound.some(x => x > 0) && sound.some(x => x < 0))
}
assert.throws(() => engine.sound(4))
for (const rate of [30, 60, 144]) {
    engine.resetClock()
    let last = 0, total = 0
    for (let frame = 1; frame <= rate; frame++) {
        const now = Math.floor(frame * 1e9 / rate)
        total += engine.ticks(now - last)
        last = now
    }
    assert.equal(total, 60)
}
engine.resetClock()
assert.equal(engine.ticks(1e9), 8)
for (let i = 0; i < 6; ++i) assert.equal(engine.ticks(0), 8)
assert.equal(engine.ticks(0), 4)
assert.equal(engine.ticks(0), 0)

function replay(doc, start = 0) {
    const recorded = engine.run(doc), live = engine.live(doc, start)
    assert.deepEqual(live.at(start), recorded.at(start))
    for (let i = start; i < recorded.end; ++i) {
        assert.ok(live.append(doc.inputs[i]))
        assert.deepEqual(live.at(i + 1), recorded.at(i + 1))
    }
    assert.equal(live.slip, recorded.slip)
    assert.deepEqual(live.doc.inputs, doc.inputs.slice(0, recorded.end))
    if (recorded.at(recorded.end)[6]) assert.equal(live.append(0), false)
}
for (const start of [0, 27, 28, 29, 30, 38, 39]) {
    replay(trial, start)
    replay(original, start)
}
let seed = 35
for (let n = 0; n < 20; ++n) {
    const inputs = Array.from({length: 512}, () => {
        seed = seed * 48271 % 2147483647
        return (seed & 3) + (seed % 29 === 0 ? 4 : 0)
    })
    replay({...trial, inputs})
}
const long = {...trial, inputs: Array(LIMIT).fill(0)}
assert.equal(engine.run(long).end, LIMIT)
assert.equal(engine.live(long, LIMIT).append(0), false)
assert.equal(engine.live(trial).append(8), false)
for (const inputs of [[-1], [8], [false], Array(LIMIT+1).fill(0)]) {
    assert.throws(() => engine.run({...trial, inputs}))
}
assert.throws(() => engine.save({...trial, solids: []}))
assert.throws(() => engine.open(new Uint8Array([255])))
assert.throws(() => engine.open(new Uint8Array(BYTES+1)))
assert.throws(() => engine.open(new TextEncoder().encode("{}")))
assert.equal(success.end, 341)
engine.paint(success, 38, frame)
assert.deepEqual(frame, still)
console.log("Offline WebAssembly passed replay, live input, clock, sound, PNG, comparison and rejection tests.")
