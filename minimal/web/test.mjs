// node minimal/web/test.mjs
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {crc32} from "node:zlib"
import {createMote, parseReport} from "./engine.mjs"

// Match the numeric types used by the binary inspector on either side of
// the safe integer range, including the highest supported mask.
assert.deepEqual(parseReport('[{"lit":9007199254740991},{"lit":9007199254740993},{"lit":9223372036854775807}]'),
    [{lit: Number.MAX_SAFE_INTEGER}, {lit: 9007199254740993n}, {lit: 9223372036854775807n}])

const wasm = readFileSync("target/mote.wasm")
assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(wasm)), [])
const game = await createMote(wasm)
const start = {tick: 0, x: 24, y: 132, lit: 0, won: false, focused: true}
assert.deepEqual(game.state(), start)
assert.equal(game.width, 320)
assert.equal(game.height, 180)
assert.equal(game.lampCount, 3)
const initial = game.pixels().slice()
assert.ok(initial instanceof Uint8ClampedArray)
assert.equal(initial.length, 320 * 180 * 4)
assert.deepEqual([...initial.slice(0, 4)], [25, 22, 72, 255])

for (const value of [NaN, Infinity, 7.5, "7", 7n, null, true, 2 ** 32 + 7]) {
    assert.throws(() => game.event(value), RangeError)
    assert.throws(() => game.advance(value), RangeError)
}
for (const scan of [0, 1, 41, -41, -512, -513, 514, 515, 7 - 2 ** 32])
    assert.throws(() => game.event(scan), RangeError)
for (const ms of [-1, 2 ** 31]) assert.throws(() => game.advance(ms), RangeError)
for (const point of [[NaN, 0], [3, .5], [-1, -1], [320, 0], [0, 180], [2 ** 32, 1]])
    assert.throws(() => game.aim(...point), RangeError)

game.event(80)
game.event(-80)
game.advance(16)
assert.deepEqual(game.state(), start)
game.advance(34)
assert.deepEqual(game.state(), {...start, tick: 3, x: 22})
game.event(22)
game.event(81)
game.advance(17)
game.event(-81)
game.advance(17)
game.event(-22)
game.advance(17)
assert.equal(game.state().y, 136)

game.advance(0x7fffffff)
assert.equal(game.state().tick, 10)
game.advance(0)
assert.equal(game.state().tick, 14)
game.event(7)
game.advance(0)
const saved = game.state()
assert.equal(saved.tick, 18)
game.event(513)
game.event(21)
game.event(4)
game.advance(1000)
assert.deepEqual(game.state(), {...saved, focused: false})
game.event(512)
game.advance(1000)
assert.deepEqual(game.state(), saved)
game.advance(17)
assert.deepEqual(game.state(), {...saved, tick: 19})

for (const fps of [30, 60, 144]) {
    const run = await createMote(wasm)
    run.event(79)
    run.event(26)
    let previous = 0
    for (let frame = 1; frame <= fps; frame++) {
        const now = Math.floor(frame * 1000 / fps)
        run.advance(now - previous)
        assert.equal(run.state().tick, Math.floor(now * 60 / 1000))
        previous = now
    }
    assert.deepEqual(run.state(), {...start, tick: 60, x: 144, y: 12, lit: 1})
}

// Follow the demo through the same input and time interface as free play.
game.event(21)
game.event(-21)
game.advance(1000)
assert.deepEqual(game.state(), start)
game.event(79)
game.event(82)
const buffer = game.pixels().buffer
for (let tick = 0; tick < 124; tick++) {
    if (tick === 28) { game.event(-82); game.event(81) }
    if (tick === 58) game.event(-81)
    if (tick === 76) game.event(82)
    if (tick === 120) game.event(-82)
    game.advance(tick % 3 === 2 ? 16 : 17)
    assert.equal(game.state().tick, tick + 1)
    assert.equal(game.pixels().buffer, buffer)
}
game.advance(1000)
assert.deepEqual(game.state(), {...start, tick: 124, x: 272, y: 48, lit: 7, won: true})
assert.notDeepEqual(game.pixels(), initial)
const win = game.save()
game.open(win)
game.takeControl(123)
game.event(512)
game.advance(0)
game.advance(17)
game.event(79)
game.advance(17)
assert.equal(game.state().tick, 125)
const delayed = game.save()
game.finishTrial(false)
game.open(delayed)
assert.deepEqual(game.replaceInput(123, 2), win)
assert.deepEqual(game.save("original"), delayed)
assert.deepEqual(game.save(), win)
game.event(21)
game.advance(1000)
assert.deepEqual(game.pixels(), initial)
game.advance(17)
assert.deepEqual(game.state(), {...start, tick: 1})
game.aim(76, 80)
for (let i = 0; i < 15; ++i) game.advance([67, 67, 66][i % 3])
game.release()
assert.deepEqual(game.state(), {...start, tick: 61, lit: 1, x: 80, y: 76})

// A pointer's resolved directions survive export. Opening does not reset play.
const live = game.save()
const before = game.state()
// Reserve only the input count for each imported side. A short flight
// should not allocate another pair of full-length recording buffers.
const liveMemory = game.pixels().buffer.byteLength
assert.equal(game.open(live).equal, true)
assert.ok(game.pixels().buffer.byteLength - liveMemory < game.maxRecordingBytes)
assert.deepEqual(game.inspect(1).input, {left: false, right: true, up: true, down: false})
assert.equal(game.inspect(61).input, null)
assert.deepEqual(game.save("replay"), live)
assert.deepEqual(game.state(), before)

// Independently packed MOTR v1 fixture from motetape's format tests.
// Its spawn and result differ from current rules.
const historical = Uint8Array.of(
    77, 79, 84, 82, 1, 0, 0, 0, 64, 1, 0, 0, 180, 0, 0, 0, 3, 0, 0, 0, 1, 0, 0, 0,
    0, 0, 63, 1, 179, 0, 1, 0, 0, 0, 0, 0, 0, 0,
    9, 1, 0, 1, 0, 0, 0, 5, 0, 0, 0, 0, 0, 0, 0,
    155, 152, 35, 206
)
const reader = await createMote(wasm)
const current = {
    speed: 2, threshold_squared: 64, inset: 8,
    lamps: [{x: 80, y: 76}, {x: 176, y: 136}, {x: 280, y: 48}]
}
const matching = {recorded: current, current, equal: true}
assert.deepEqual(reader.rules(historical), {recorded: null, current, equal: null})
assert.deepEqual(reader.rules(live), matching)
assert.throws(() => reader.activeRules(), /Open a Mote/)
assert.throws(() => reader.replaceInput(0, 2), RangeError)
assert.throws(() => reader.inspect(0))
assert.throws(() => reader.explain(0), RangeError)
assert.throws(() => reader.recordingPixels("original", 0))
assert.throws(() => reader.save("replay"))
// A stored flight equals itself even when current rules would change it.
assert.equal(reader.diff(historical, historical).equal, true)
assert.throws(() => reader.pairAt(0), RangeError)
assert.throws(() => reader.pairGap(0), RangeError)
assert.throws(() => reader.pairPixels("left", 0), RangeError)
assert.throws(() => reader.inspect(0))
reader.event(79)
reader.advance(16)
const report = reader.open(historical)
assert.deepEqual(reader.activeRules(), reader.rules(historical))
assert.deepEqual(report, {
    equal: false, original_end: 1, replay_end: 1,
    original: {tick: 1, x: 1, y: 0, lit: 5, won: false},
    replay: {tick: 1, x: 22, y: 134, lit: 0, won: false},
    compared_from: 0, compared_through: 1, unmatched_original: 0, unmatched_replay: 0,
    first: 0, field: "x", last: 1, count: 2
})
const directions = {left: true, right: false, up: false, down: true}
assert.deepEqual(reader.inspect(0), {
    boundary: 0, original: {tick: 0, x: 319, y: 179, lit: 1, won: false},
    replay: {tick: 0, x: 24, y: 132, lit: 0, won: false}, input: directions, replay_input: directions
})
assert.deepEqual(reader.inspect(1), {
    boundary: 1, original: report.original, replay: report.replay, input: null, replay_input: null
})
const spawn = reader.explain(report.first)
assert.deepEqual(spawn, {
    boundary: 0, original_before: null, original: {tick: 0, x: 319, y: 179, lit: 1},
    input: null, replay_before: null, step: null, replay: reader.inspect(0).replay
})
const incoming = reader.explain(1)
assert.deepEqual(incoming.original_before, spawn.original)
assert.deepEqual(incoming.original, {tick: 1, x: 1, y: 0, lit: 5})
assert.deepEqual(incoming.input, directions)
assert.deepEqual(incoming.replay_before, spawn.replay)
assert.deepEqual(incoming.step.requested, {x: -2, y: 2})
assert.deepEqual(incoming.replay, report.replay)
assert.deepEqual(reader.recordingPixels("replay", 0), initial)
assert.notDeepEqual(reader.recordingPixels("original", 0), initial)
const replay = reader.save("replay")
assert.equal(Buffer.from(replay).readUInt32LE(4), 2)
assert.equal(replay.length, historical.length + 39)
assert.deepEqual(reader.rules(replay), matching)
const corrupt = historical.slice()
corrupt[38] ^= 1
// Prime the whole buffer, then offer a shorter file with a shadowed length.
reader.open(historical)
const short = historical.slice(0, -1)
Object.defineProperty(short, "length", {value: historical.length})
assert.throws(() => reader.open(short), /Invalid .mote/)
assert.deepEqual(reader.activeRules(), reader.rules(historical))
assert.deepEqual(reader.save("original"), historical)
const stored = reader.diff(historical, replay)
assert.deepEqual(stored.state, {
    first: 0, field: "x", last: 1, count: 2,
    left: spawn.original, right: {tick: 0, x: 24, y: 132, lit: 0}
})
assert.equal(stored.input.count, 0)
// Swap the two source slices in Wasm scratch. Writing the left argument
// directly would destroy the right one before it could be read.
const pixels = reader.pixels()
const right = new Uint8Array(pixels.buffer, pixels.byteOffset, replay.length)
const left = new Uint8Array(pixels.buffer, pixels.byteOffset + replay.length, historical.length)
right.set(replay)
left.set(historical)
assert.deepEqual(reader.diff(left, right), stored)
right.set(replay)
left.set(historical)
assert.deepEqual(reader.openPair(left, right), stored)
assert.deepEqual(reader.pairAt(0), {
    boundary: 0, left: {state: spawn.original, input: null}, right: {state: stored.state.right, input: null},
    input_equal: null, state_equal: false
})
const pairEnd = {
    boundary: 1, left: {state: incoming.original, input: directions},
    right: {state: {tick: 1, x: 22, y: 134, lit: 0}, input: directions},
    input_equal: true, state_equal: false
}
assert.deepEqual(reader.pairAt(1), pairEnd)
const both = {first: 0, last: 1, rejoin: null}
assert.deepEqual(reader.pairGap(1), {from: 1, common_through: 1, position: both, state: both})
assert.deepEqual(reader.pairPixels("left", 1).slice(), reader.recordingPixels("original", 1))
assert.deepEqual(reader.pairPixels("right", 1).slice(), reader.recordingPixels("replay", 1))
assert.equal(reader.diff(replay, replay).equal, true)
assert.deepEqual(reader.pairAt(1), pairEnd)
for (const bad of [-1, 0.5, NaN, Infinity, undefined, null, true, "0", 0n, {}, 2 ** 32, -(2 ** 32)]) {
    assert.throws(() => reader.replaceInput(bad, 2), RangeError)
    assert.throws(() => reader.replaceInput(0, bad), RangeError)
}
assert.throws(() => reader.replaceInput(0, 16), RangeError)
assert.throws(() => reader.replaceInput(1, 2), RangeError)
assert.throws(() => reader.replaceInput(0, 9), RangeError)
const corrected = reader.replaceInput(0, 2)
assert.ok(corrected instanceof Uint8Array)
assert.deepEqual(reader.rules(corrected), matching)
const another = reader.replaceInput(0, 2)
another.fill(0)
assert.equal(reader.diff(replay, corrected).input.first, 1)
assert.deepEqual(reader.save("original"), historical)
assert.deepEqual(reader.save("replay"), replay)
assert.deepEqual(reader.pairAt(1), pairEnd)
assert.deepEqual(reader.state(), start)
for (const bad of [null, [], historical.buffer, new Uint16Array(4), new Uint8ClampedArray(historical),
                   new DataView(historical.buffer), {[Symbol.toStringTag]: "Uint8Array"}]) {
    assert.throws(() => reader.open(bad), TypeError)
    assert.throws(() => reader.rules(bad), TypeError)
    assert.throws(() => reader.diff(bad, replay), TypeError)
    assert.throws(() => reader.diff(replay, bad), TypeError)
    assert.throws(() => reader.openPair(replay, bad), TypeError)
    assert.throws(() => reader.openPair(bad, replay), TypeError)
}
const detached = historical.slice()
structuredClone(detached.buffer, {transfer: [detached.buffer]})
for (const bad of [new Uint8Array(), detached, corrupt, short, historical.subarray(1),
                   new Uint8Array(reader.maxRecordingBytes + 1)]) {
    assert.throws(() => reader.open(bad), /Invalid .mote/)
    assert.throws(() => reader.rules(bad), /Invalid .mote/)
    assert.throws(() => reader.diff(bad, replay), /Invalid .mote/)
    assert.throws(() => reader.diff(replay, bad), /Invalid .mote/)
    assert.throws(() => reader.openPair(replay, bad), /Invalid .mote/)
    assert.throws(() => reader.openPair(bad, replay), /Invalid .mote/)
}
for (const bad of [-1, 2, 0.5, NaN, null, "0", 1n, 2 ** 32]) {
    assert.throws(() => reader.pairAt(bad), RangeError)
    assert.throws(() => reader.pairGap(bad), RangeError)
    assert.throws(() => reader.pairPixels("right", bad), RangeError)
    assert.throws(() => reader.inspect(bad), RangeError)
    assert.throws(() => reader.explain(bad), RangeError)
    assert.throws(() => reader.recordingPixels("original", bad), RangeError)
}
for (const side of [null, 1, "other", {}]) {
    assert.throws(() => reader.pairPixels(side, 0), RangeError)
    assert.throws(() => reader.save(side), RangeError)
    assert.throws(() => reader.recordingPixels(side, 0), RangeError)
}
assert.throws(() => reader.recordingPixels("live", 0), RangeError)
assert.deepEqual(reader.save("original"), historical)
assert.deepEqual(reader.save("replay"), replay)
assert.deepEqual(reader.explain(1), incoming)
assert.deepEqual(reader.state(), start)
reader.advance(1)
assert.deepEqual(reader.state(), {...start, tick: 1, x: 26})
assert.equal(reader.open(replay).equal, true)
assert.deepEqual(reader.activeRules(), matching)
assert.deepEqual(reader.save("original"), replay)
assert.notDeepEqual(reader.explain(1), incoming)
assert.deepEqual(reader.pairAt(1), pairEnd)
reader.closePair()
reader.closePair()
assert.throws(() => reader.pairAt(0), RangeError)
assert.throws(() => reader.pairGap(0), RangeError)
assert.throws(() => reader.pairPixels("right", 1), RangeError)
assert.deepEqual(reader.save("original"), replay)

// The historical pose cannot leak into a new trial. Preserve the paused
// player, both comparison exports and the last good trial on failed actions.
const trial = await createMote(wasm)
trial.event(79)
trial.advance(17)
const paused = trial.save()
assert.deepEqual(corrected, paused)
assert.throws(() => trial.save("previous"))
trial.event(513)
assert.equal(trial.canTake(0), false)
assert.throws(() => trial.takeControl(0), RangeError)
trial.open(historical)
for (const bad of [-1, 2, 0.5, NaN, null, "0", 1n, 2 ** 32]) {
    assert.equal(trial.canTake(bad), false)
    assert.throws(() => trial.takeControl(bad), RangeError)
}
assert.equal(trial.inTrial(), false)
assert.equal(trial.canTake(1), true)
trial.takeControl(1)
assert.equal(trial.inTrial(), true)
assert.deepEqual(trial.save("previous"), paused)
assert.deepEqual(trial.save(), replay)
assert.equal(trial.canTake(0), false)
assert.throws(() => trial.takeControl(0))
assert.throws(() => trial.open(live), /trial/)
assert.throws(() => trial.finishTrial(1))
assert.deepEqual(trial.save("original"), historical)
trial.event(512)
assert.throws(() => trial.event(21))
assert.throws(() => trial.finishTrial(false))
assert.deepEqual(trial.explain(1), incoming)
trial.advance(100)
trial.event(82)
assert.equal(trial.openPair(paused, live).input.first, 1)
// Change only the rule block. Identical observations can have different rules.
function seal(bytes) {
    bytes.writeUInt32LE(crc32(bytes.subarray(0, -4)), bytes.length - 4)
    return bytes
}
const alternate = Buffer.from(replay)
const block = historical.length - 4
alternate.writeInt32LE(-2147483648, block + 13)
alternate.writeInt32LE(2147483647, block + 17)
alternate.fill(0, block + 21, block + 30)
const recorded = {...current, lamps: [{x: -2147483648, y: 2147483647}, null, current.lamps[2]]}
seal(alternate)
assert.deepEqual(trial.rules(alternate), {recorded, current, equal: false})
assert.equal(trial.diff(alternate, replay).equal, true)
assert.equal(game.open(alternate).equal, true)
assert.deepEqual(game.activeRules(), {recorded, current, equal: false})
assert.deepEqual(game.save("original"), new Uint8Array(alternate))
assert.deepEqual(game.save("replay"), replay)
for (const presence of [0, 2]) {
    const malformed = Buffer.from(replay)
    malformed[block + 12] = presence // Absent with nonzero coordinates, or invalid flag.
    assert.throws(() => trial.rules(seal(malformed)), /Invalid .mote/)
}
assert.deepEqual(trial.replaceInput(0, 2), paused)
assert.throws(() => trial.openPair(live, corrupt), /Invalid .mote/)
assert.equal(trial.pairAt(1).input_equal, false)
assert.equal(trial.diff(paused, live).input.first, 1)
assert.throws(() => trial.diff(live, corrupt), /Invalid .mote/)
assert.equal(trial.inTrial(), true)
assert.deepEqual(trial.save(), replay)
assert.deepEqual(trial.save("previous"), paused)
assert.deepEqual(trial.save("original"), historical)
assert.deepEqual(trial.save("replay"), replay)
trial.advance(17)
trial.event(513)
assert.deepEqual(trial.state(), {...start, tick: 2, x: 22, focused: false})
trial.finishTrial(false)
assert.deepEqual(trial.save(), paused)
assert.deepEqual(trial.save("original"), historical)
assert.equal(trial.inTrial(), false)
trial.takeControl(1)
trial.finishTrial(true)
assert.throws(() => trial.save("previous"))
assert.throws(() => trial.finishTrial(false))
assert.deepEqual(trial.save(), replay)
assert.deepEqual(trial.save("original"), historical)

// A stored pair is a preview. Only a validated lamp trial may select a
// different pond for B. A v1 original stays byte-exact throughout.
const pond = await createMote(wasm)
assert.throws(() => pond.openLampTrial(2, 284, 48))
assert.throws(() => pond.lampEvidence(0), RangeError)
pond.open(historical)
const unchanged = pond.state()
assert.equal(pond.openLampTrial(2, 284, 48).equal, true)
const lantern = pond.save("lamp")
assert.deepEqual(pond.lampEvidence(0), {boundary: 0, id: 2, left: null, right: null})
const incomingCheck = pond.lampEvidence(1)
assert.equal(incomingCheck.left.centre.x, 280)
assert.equal(incomingCheck.right.centre.x, 284)
assert.deepEqual(incomingCheck.left.position, {x: 22, y: 134})
assert.equal(incomingCheck.left.distance_squared, 258 ** 2 + 86 ** 2)
assert.equal(incomingCheck.right.distance_squared, 262 ** 2 + 86 ** 2)
assert.equal(incomingCheck.right.lit_before, false)
assert.equal(incomingCheck.right.lit_this_step, false)
for (const bad of [3, 1.1, 2 ** 32 + 1, -1, "1", NaN, 1n])
    assert.throws(() => pond.lampEvidence(bad), RangeError)
const revised = structuredClone(current)
revised.lamps[2].x = 284
assert.deepEqual(pond.rules(lantern), {recorded: revised, current, equal: false})
assert.deepEqual(pond.pairPixels("left", 0), initial)
const movedView = pond.pairPixels("right", 0).slice()
assert.notDeepEqual(movedView, initial)
for (const bad of [2.1, 2 ** 32 + 2, -1, Infinity, "2", NaN, 2n, true, null]) {
    assert.throws(() => pond.openLampTrial(bad, 284, 48), RangeError)
    assert.throws(() => pond.openLampTrial(2, bad, 48), RangeError)
    assert.throws(() => pond.openLampTrial(2, 284, bad), RangeError)
}
for (const args of [[2, 320, 10], [2, 1, 180], [2, 280, 48], [3, 284, 48]])
    assert.throws(() => pond.openLampTrial(...args))
assert.deepEqual(pond.lampEvidence(1), incomingCheck)
assert.deepEqual(pond.save("lamp"), lantern)
assert.deepEqual(pond.pairPixels("right", 0), movedView)
assert.deepEqual(pond.save("original"), historical)
assert.deepEqual(pond.save("replay"), replay)
assert.deepEqual(pond.state(), unchanged)
pond.openPair(replay, lantern)
assert.throws(() => pond.lampEvidence(1), RangeError)
assert.deepEqual(pond.pairPixels("right", 0), initial)
assert.throws(() => pond.save("lamp"))
pond.openLampTrial(2, 0, 0)
pond.closePair()
assert.throws(() => pond.lampEvidence(0), RangeError)
assert.throws(() => pond.save("lamp"))

const long = await createMote(wasm)
const empty = long.save()
assert.equal(long.open(empty).compared_through, 0)
assert.throws(() => long.replaceInput(0, 1), RangeError)
assert.equal(long.openPair(empty, empty).shared_boundaries, 1)
assert.equal(long.pairAt(0).state_equal, true)
assert.throws(() => long.pairAt(1), RangeError)
for (const missing of ["left", "right"]) {
    const present = missing === "left" ? "right" : "left"
    if (missing === "left") long.openPair(empty, historical)
    else long.openPair(historical, empty)
    assert.deepEqual(long.pairAt(1), {
        boundary: 1, [missing]: null, [present]: pairEnd.left, input_equal: null, state_equal: null
    })
    assert.throws(() => long.pairGap(1), RangeError)
    assert.throws(() => long.pairPixels(missing, 1), RangeError)
    assert.ok(long.pairPixels(present, 1) instanceof Uint8ClampedArray)
}
long.closePair()
const memory = long.pixels().buffer
for (let i = 0; i < 9000; ++i) long.advance(100)
assert.equal(long.pixels().buffer, memory)
assert.equal(long.state().tick, 36000)
const complete = long.save()
assert.equal(complete.length, long.maxRecordingBytes)
// The first large pair can detach a source view while reserving space.
const frame = long.pixels()
const view = new Uint8Array(frame.buffer, frame.byteOffset, empty.length)
view.set(empty)
assert.equal(long.diff(complete, view).unmatched_left, 36000)
assert.equal(long.open(complete).compared_through, 36000)
assert.deepEqual(long.activeRules(), matching)
assert.throws(() => long.replaceInput(36000, 15), RangeError)
// Repeated full-length previews reuse the high-water mark and leave
// the source, replay and live player untouched.
for (let i = 0; i < 6; ++i) {
    const heap = long.pixels().buffer
    const comparison = long.openLampTrial(2, 284 + i, 48)
    assert.equal(comparison.common_through, 36000)
    assert.equal(comparison.equal, true)
    assert.equal(long.lampEvidence(36000).right.centre.x, 284 + i)
    assert.equal(long.save("lamp").length, complete.length)
    if (i >= 2) assert.equal(long.pixels().buffer, heap)
}
long.closePair()
assert.deepEqual(long.save("original"), complete)
assert.deepEqual(long.save("replay"), complete)
const changed = long.replaceInput(35999, 15)
assert.equal(changed.length, long.maxRecordingBytes)
assert.equal(long.diff(complete, changed).input.first, 36000)
for (let i = 0; i < 8; i++) {
    const heap = long.pixels().buffer
    const full = long.diff(complete, complete)
    assert.equal(full.equal, true)
    assert.equal(full.shared_boundaries, 36001)
    assert.equal(long.diff(empty, complete).unmatched_right, 36000)
    assert.throws(() => long.diff(complete, corrupt), /Invalid .mote/)
    if (i >= 2) assert.equal(long.pixels().buffer, heap)
}
assert.deepEqual(long.save(), complete)
// A maximum-size comparison can grow Wasm memory while all four
// histories (original, replay, paused player and trial) are live.
const reviewing = await createMote(wasm)
for (let i = 0; i < 9000; ++i) reviewing.advance(100)
reviewing.event(513)
reviewing.open(complete)
reviewing.takeControl(35999)
assert.equal(reviewing.state().tick, 35999)
const trialBytes = reviewing.save()
const scratch = reviewing.pixels()
const source = new Uint8Array(scratch.buffer, scratch.byteOffset, empty.length)
source.set(empty)
assert.equal(reviewing.openPair(complete, source).unmatched_left, 36000)
assert.equal(reviewing.pairAt(36000).right, null)
for (let i = 0; i < 8; ++i) {
    const heap = reviewing.pixels().buffer
    assert.equal(reviewing.openPair(complete, complete).equal, true)
    assert.equal(reviewing.pairAt(36000).input_equal, true)
    assert.equal(reviewing.diff(complete, complete).equal, true)
    assert.throws(() => reviewing.openPair(complete, corrupt), /Invalid .mote/)
    assert.throws(() => reviewing.diff(corrupt, complete), /Invalid .mote/)
    assert.equal(reviewing.pairAt(36000).state_equal, true)
    assert.deepEqual(reviewing.pairGap(0), {from: 0, common_through: 36000, position: null, state: null})
    assert.deepEqual(reviewing.pairPixels("right", 36000).slice(), reviewing.recordingPixels("original", 36000))
    assert.equal(reviewing.openPair(empty, complete).unmatched_right, 36000)
    assert.equal(reviewing.pairAt(36000).left, null)
    reviewing.closePair()
    assert.throws(() => reviewing.pairAt(0), RangeError)
    if (i >= 2) assert.equal(reviewing.pixels().buffer, heap)
}
assert.deepEqual(reviewing.save("previous"), complete)
assert.deepEqual(reviewing.save("original"), complete)
assert.deepEqual(reviewing.save("replay"), complete)
assert.deepEqual(reviewing.save(), trialBytes)
reviewing.finishTrial(false)
assert.deepEqual(reviewing.save(), complete)
const last = long.explain(36000)
assert.equal(last.replay.tick, 36000)
const warmed = long.pixels().buffer
for (let i = 0; i < 512; ++i) assert.equal(long.explain(i).boundary, i)
assert.equal(long.pixels().buffer, warmed)
long.advance(0)
assert.equal(long.state().tick, 36004)
assert.throws(() => long.save(), /recording limit/)
assert.deepEqual(long.save("original"), complete)
long.event(21)
assert.deepEqual(long.save(), empty)
assert.deepEqual(long.save("replay"), complete)
// Warm both replacement sizes. Alternating open operations must reuse
// the Wasm heap even when the incoming and outgoing tapes differ greatly.
for (let i = 0; i < 8; ++i) {
    const heap = long.pixels().buffer
    assert.equal(long.open(empty).original_end, 0)
    assert.equal(long.open(complete).replay_end, 36000)
    if (i >= 2) assert.equal(long.pixels().buffer, heap)
}
long.event(513)
assert.equal(long.canTake(36000), false)
assert.throws(() => long.takeControl(36000), RangeError)
for (let i = 0; i < 6; ++i) {
    const heap = long.pixels().buffer
    long.takeControl(35999)
    long.event(512)
    long.advance(0)
    long.advance(17)
    assert.deepEqual(long.save(), complete)
    long.advance(17)
    long.event(513)
    assert.throws(() => long.finishTrial(true))
    assert.deepEqual(long.explain(36000), last)
    assert.equal(long.inTrial(), true)
    long.finishTrial(false)
    assert.deepEqual(long.save(), empty)
    assert.deepEqual(long.save("original"), complete)
    if (i >= 2) assert.equal(long.pixels().buffer, heap)
}
