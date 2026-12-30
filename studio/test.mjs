import assert from "node:assert/strict"
import {execFileSync} from "node:child_process"
import {mkdtempSync, readFileSync, rmSync, writeFileSync} from "node:fs"
import {join} from "node:path"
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
const spawn = {...trial, inputs: []}
const idle = {...trial, inputs: [0, 0, 0, 0, 0, 0]}
const cancel = {...original, inputs: [3, 3, 3, 3, 3, 3]}
const returnTwice = {...trial, inputs: [2, 1, 0, 2, 1, 0]}
const match = {
    first: 0, common_through: 0, compared_through: 0,
    first_difference: null, last_difference: null, different_boundaries: 0,
    unmatched_a: 0, unmatched_b: 0
}
assert.deepEqual(engine.compareAll(spawn, spawn), match)
assert.deepEqual(engine.compareAll(trial, spawn), {...match, unmatched_a: 341})
assert.deepEqual(engine.compareAll(idle, cancel), {...match, common_through: 6, compared_through: 6})
// The courier returns to spawn at 2 and 5, but velocity differs until 3 and 6.
assert.deepEqual(engine.compareAll(idle, returnTwice), {
    ...match, common_through: 6, compared_through: 6,
    first_difference: {boundary: 1, field: "SampleField.PositionX", slot: null},
    last_difference: 5, different_boundaries: 4
})
assert.deepEqual(engine.compareAll(original, trial), {
    first: 0, common_through: 39, compared_through: 39,
    first_difference: {boundary: 28, field: "SampleField.Grace", slot: null},
    last_difference: 39, different_boundaries: 12, unmatched_a: 0, unmatched_b: 302
})
assert.throws(() => engine.compareAll(trial, {...trial, inputs: [8]}))
function checkPair(a, b) {
    const {left, right, report} = engine.prepare(a, b)
    assert.deepEqual(report, {world: engine.compare(a, b), samples: engine.compareAll(a, b)})
    for (const take of [left, right]) {
        const single = engine.run(take.doc)
        assert.equal(take.end, single.end)
        assert.equal(take.slip, single.slip)
        for (let i = 0; i <= single.end; ++i) assert.deepEqual(take.at(i), single.at(i))
        if (take.end) assert.deepEqual(engine.explain(take, take.end-1), engine.explain(single, single.end-1))
    }
}
checkPair(original, trial)
checkPair(trial, spawn)
checkPair(idle, cancel)
checkPair(idle, returnTwice)
assert.throws(() => engine.prepare(original, {...trial, inputs: [8]}))
assert.throws(() => fall.at(40))
assert.throws(() => engine.live(original, 40))
assert.equal(fall.append(2), false)

const clipped = engine.explain(success, 0)
assert.deepEqual([clipped.requested.y, clipped.resolved.y], [1, 0])
assert.equal(clipped.landed, false)
for (const gravity of [5, 10]) {
    const lower = structuredClone(trial)
    lower.solids[1].y = 205
    lower.rules.speed = 64
    lower.rules.gravity = gravity
    lower.inputs = [2, 2, 0]
    const run = engine.run(lower)
    const down = engine.explain(run, 1)
    assert.ok(down.before.grounded && down.after.grounded && down.landed && !down.walked_off)
    assert.deepEqual([down.requested.y, down.resolved.y], [gravity, 5])
    assert.deepEqual([run.at(1)[12], run.at(2)[12], run.at(3)[12]], [-1, 1, -1])
    assert.equal(engine.explain(run, 2).landed, false)
}
const roof = {x: 48, y: 178, width: 12, height: 3}
const low = engine.run({...trial, solids: [...trial.solids, roof], inputs: [4]})
const hit = engine.explain(low, 0)
assert.deepEqual([hit.jump, hit.requested.y, hit.resolved.y, hit.after.ceiling], ["press", -10, -3, true])
const slip = engine.explain(success, 27)
assert.ok(slip.walked_off && slip.before.grounded && !slip.after.grounded)
assert.equal(slip.after.grace, 3)
const jump = engine.explain(success, 29)
assert.deepEqual([jump.input, jump.support, jump.jump, jump.resolved.y], [6, "grace", "press", -10])
const missed = engine.explain(fall, 29)
assert.deepEqual([missed.support, missed.jump, missed.after.buffer], ["unsupported", "none", 3])
assert.equal(engine.explain(fall, 38).outcome, "Outcome.Fell")
assert.equal(engine.explain(success, 340).outcome, "Outcome.Arrived")
const buffered = engine.live({...original, rules: {...original.rules, jump_speed: 1}})
for (const mask of [4, 0, 7, 0]) assert.ok(buffered.append(mask))
const landing = engine.explain(buffered, 2)
assert.equal(landing.landed, true)
assert.deepEqual([landing.input, landing.jump, landing.after.buffer], [7, "none", 3])
const launch = engine.explain(buffered, 3)
assert.deepEqual(launch.before, landing.after)
assert.deepEqual([launch.input, launch.support, launch.jump], [0, "ground", "buffer"])
// A new press and the buffered press move the courier identically.
// A changed document must not relabel the jump that was actually played.
for (const take of [buffered, engine.run(structuredClone(buffered.doc))]) {
    take.doc.inputs[3] = 4
    assert.throws(() => engine.explain(take, 3))
    take.doc.inputs[3] = 0
    assert.deepEqual(engine.explain(take, 3), launch)
}
success.at(29)[11] = 1
assert.throws(() => engine.explain(success, 29))
success.at(29)[11] = 0
success.at(29)[10] = 1
assert.throws(() => engine.explain(success, 29))
success.at(29)[10] = 2
assert.deepEqual(engine.explain(success, 29), jump)
const onGround = engine.run({...trial, inputs: [0, 4]})
onGround.at(1)[11] = 1
assert.throws(() => engine.explain(onGround, 1))
const branch = engine.live(trial, 29)
assert.throws(() => engine.explain(branch, 29), RangeError)
assert.ok(branch.append(6))
assert.deepEqual(engine.explain(branch, 29), jump)
for (const tick of [undefined, null, false, "0", NaN, Infinity, -1, 0.5, 39, 340, 2**32])
    assert.throws(() => engine.explain(fall, tick), RangeError)
assert.throws(() => engine.explain(engine.live(trial), 0), RangeError)
for (const mask of [undefined, null, 2.5, 2**32 + 6, 2]) {
    branch.doc.inputs[29] = mask
    assert.throws(() => engine.explain(branch, 29))
}
branch.doc.inputs[29] = 6
for (const [boundary, field] of [[29, 4], [29, 5], [29, 9], [29, 12], [30, 1], [30, 6], [30, 11]]) {
    const row = branch.at(boundary)
    row[field] ^= 1
    assert.throws(() => engine.explain(branch, 29))
    row[field] ^= 1
}
assert.deepEqual(engine.explain(branch, 29), jump)

// Pass a native wake executable after the Wasm path for cross-target checks.
if (process.argv[3]) {
    const dir = mkdtempSync("target/studio-explain-")
    try {
        const path = join(dir, "scene.json")
        const other = join(dir, "other.json")
        for (const [a, b] of [[original, trial], [trial, spawn], [spawn, spawn], [idle, cancel], [idle, returnTwice]]) {
            writeFileSync(path, engine.save(a))
            writeFileSync(other, engine.save(b))
            const report = execFileSync(process.argv[3], ["compare-all", path, other], {encoding: "utf8"})
            assert.equal(report.trimEnd(), JSON.stringify(engine.compareAll(a, b)))
        }
        for (const [label, run] of [["harbour", success], ["fall", fall], ["buffer", engine.run(buffered.doc)]]) {
            writeFileSync(path, engine.save(run.doc))
            const live = engine.live(run.doc)
            for (let i = 0; i <= run.end; i++) {
                const where = label + " at boundary " + i + " (checking 0.." + run.end + ")"
                const native = JSON.parse(execFileSync(process.argv[3], ["observe", path, String(i)]))
                const {x, y} = native.entities[0]
                const c = native.courier
                const outcome = ["Outcome.Playing", "Outcome.Fell", "Outcome.Arrived"].indexOf(native.outcome)
                if (i) assert.ok(live.append(run.doc.inputs[i-1]), where)
                assert.deepEqual(live.at(i), run.at(i), where)
                const [px, py, vx, vy, ground, jumped, result, , ceiling, wall, grace, pending] = live.at(i)
                assert.deepEqual([px, py, vx, vy, ground, jumped, result, ceiling, wall, grace, pending],
                    [x, y, c.vx, c.vy, +c.grounded, +c.jumped, outcome, +c.ceiling, +c.wall, c.grace, c.pending], where)
                assert.equal(native.previous_input, i ? run.doc.inputs[i-1] : null, where)
                assert.equal(native.through, run.end, where)
            }
            assert.equal(live.slip, run.slip)
            console.log(label + " native and Wasm boundaries 0.." + run.end + ": no difference")
        }
        for (const [run, ticks] of [
            [success, [0, 27, 29, 340]], [fall, [29, 38]], [buffered, [2, 3]], [branch, [29]], [low, [0]]
        ]) {
            writeFileSync(path, engine.save(run.doc))
            for (const tick of ticks) {
                const report = execFileSync(process.argv[3], ["explain", path, String(tick)])
                assert.deepEqual(engine.explain(run, tick), JSON.parse(report))
            }
        }
    } finally {
        rmSync(dir, {recursive: true, force: true})
    }
}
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
assert.deepEqual(engine.recipe(1), {seed: 4769, force: 210, material: "Wood"})
assert.throws(() => engine.recipe(4))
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
        assert.deepEqual(engine.explain(live, i), engine.explain(recorded, i))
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
assert.equal(engine.live(long, LIMIT).append(0), false)
const full = engine.run(long)
assert.equal(full.end, LIMIT)
assert.deepEqual(engine.compareAll(long, long), {...match, common_through: LIMIT, compared_through: LIMIT})
checkPair(long, long)
// No iteration, slicing or serialization of the recording during inspection.
long.inputs = new Proxy(long.inputs, {get(inputs, key) {
    assert.equal(key, String(LIMIT - 1))
    return inputs[key]
}})
assert.equal(engine.explain(full, LIMIT - 1).after.boundary, LIMIT)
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
console.log("Offline WebAssembly passed replay, live input, clock, sound, PNG, comparison, explanation and rejection tests.")
