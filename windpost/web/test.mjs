// node windpost/web/test.mjs
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {crc32} from "node:zlib"
import {customPack} from "./test_pack.mjs"
import {createWorkshop, WIDTH, HEIGHT, SCROLL, MAP_BYTES, LIMIT, ROUTE_LIMIT, MAX_ASSET_BYTES} from "./engine.mjs"

const wasm = readFileSync("target/windpost.wasm")
assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(wasm)), [])
const w = await createWorkshop(wasm)
const original = w.map(0), demo = w.keys(0)
const repair = Uint8Array.of(9, 10, 1)
assert.equal(original.length, MAP_BYTES)
assert.equal(demo.length, 583)
assert.deepEqual(w.state(0, 0), {
    end: 60, x: 51, y: 146, vx: 0, vy: 0, grounded: true, ceiling: false, wall: false,
    jumped: false, grace: 0, buffer: 0, left: false, score: 0, total: 6, status: 0,
    input: 2, camera: 0, cues: 0, originalEnd: 60, originalStatus: 2, trialEnd: 60,
    trialStatus: 2, canUndo: false, canRedo: false, remaining: 8192, through: 60,
    first: -1, field: -1, last: -1, different: 0, liveEnd: -1, liveStatus: -1, collected: 0
})
assert.equal(w.state(0, 60).input, 2)
assert.ok(!w.take(60) && !w.take(61) && !w.step() && !w.release() && !w.finish(false))
assert.equal(w.ticks(16666666), 0)
assert.equal(w.ticks(1), 1)
assert.equal(w.ticks(983333333), 8)
assert.equal(w.ticks(0), 8)
w.resetClock()
assert.equal(w.ticks(0), 0)
for (const n of [-1, 0.1, NaN, Infinity, "1", 1n, 2 ** 53]) assert.throws(() => w.ticks(n))

const invalid = [-1, 0.5, NaN, Infinity, "0", false, null, 0n, 2 ** 32]
for (const n of invalid) {
    assert.equal(w.take(n), false)
    for (const read of [w.map, w.keys, w.rules, w.route, w.sound]) assert.throws(() => read(n))
    for (const read of [w.state, w.paint, w.explain]) {
        assert.throws(() => read(n, 0))
        assert.throws(() => read(0, n))
    }
    assert.throws(() => w.paint(0, 0, -1, n))
    if (n !== -1) assert.throws(() => w.paint(0, 0, n))
}
for (const n of [42, "42", -1n, 1n << 64n]) assert.equal(w.seed(n), false)
for (const read of [w.map, w.keys, w.rules, w.route, w.state, w.paint, w.explain]) assert.throws(() => read(2, 0))
assert.throws(() => w.explain(3, 0), RangeError)
for (const tick of [60, 582, LIMIT]) assert.throws(() => w.explain(0, tick), RangeError)
assert.equal(w.explain(0, 46).walked_off, true)
assert.equal(w.explain(0, 46).landed, false)
assert.equal(w.explain(0, 59).outcome, "Status.Fell")
assert.deepEqual(w.explain(0, 0).requested, {x: 2, y: 1})
assert.deepEqual(w.explain(0, 0).resolved, {x: 2, y: 0})
assert.throws(() => w.sound(5))
assert.throws(() => w.state(0, 61))
assert.throws(() => w.paint(0, 0, SCROLL + 1))
assert.throws(() => w.paint(0, 0, -1, 8))

assert.ok(w.stroke(repair))
const fixed = w.map(1)
assert.notDeepEqual(fixed, original)
const end = w.state(1, 583)
assert.equal(end.input, -1)
assert.equal(end.camera, SCROLL)
assert.deepEqual([end.through, end.first, end.field, end.last, end.different], [60, 47, 1, 60, 14])
const frame = new Uint8ClampedArray(WIDTH * HEIGHT * 4)
assert.equal(w.paint(1, 52, 0, 4, frame), frame)
assert.notDeepEqual(frame, w.paint(1, 52, 0))
assert.deepEqual(w.paint(1, 61, SCROLL, 7), w.paint(1, 61, SCROLL, 3))
assert.throws(() => w.paint(1, 52, 0, 0, frame.subarray(1)))
assert.throws(() => w.paint(0, 61, 0, 0, frame))
assert.deepEqual(w.paint(1, 52, 0, 4), frame)
const sheet = w.brushes()
assert.ok(sheet instanceof Uint8ClampedArray && sheet.length === 80 * 16 * 4 && sheet.some(Boolean))
const sound = w.sound(3)
assert.ok(sound instanceof Float32Array && sound.some(Boolean))
assert.deepEqual(w.brushes(), sheet)
assert.deepEqual(w.sound(3), sound)

// Rejected imports must preserve the redo branch, including empty vs detached inputs.
assert.ok(w.undo())
const before = w.state(1, 60)
for (const n of invalid) {
    assert.ok(!w.revise(n, 2) && !w.revise(49, 6, 51, n))
}
assert.ok(!w.revise() && !w.revise(49) && !w.revise(...Array(2 * LIMIT + 2).fill(0)))
assert.ok(!w.revise(49, 6, 51, 8) && !w.revise(49, 6, 583, 2))
assert.deepEqual(w.keys(1), demo)
assert.deepEqual(w.state(1, 60), before)
assert.ok(w.revise(49, 0, 49, 6, 51, 2))
const early = demo.slice()
early[49] = 54
early[51] = 50
assert.deepEqual(w.keys(1), early)
assert.deepEqual(w.keys(0), demo)
assert.equal(w.state(1, 583).first, 50)
assert.ok(w.record(demo))
assert.deepEqual(w.state(1, 60), before)
const detached = new Uint8Array(3)
structuredClone(detached, {transfer: [detached.buffer]})
const oversized = new Uint8Array(MAP_BYTES + 1)
Object.defineProperty(oversized, "length", {value: 0})
for (const data of [null, [], "2", new Uint16Array(1), detached, oversized]) {
    assert.equal(w.open(fixed, data), false)
    assert.equal(w.record(data), false)
    assert.equal(w.stroke(data), false)
    assert.equal(w.loadMap(data), false)
}
const corrupt = fixed.slice()
corrupt[0] = 0
for (const data of [corrupt, fixed.slice(1)]) {
    assert.equal(w.open(data, demo), false)
    assert.equal(w.loadMap(data), false)
}
for (const data of ["8", "2\n2", "0".repeat(LIMIT + 1)]) {
    assert.equal(w.open(fixed, Buffer.from(data)), false)
    assert.equal(w.record(Buffer.from(data)), false)
}
for (const data of [[9, 10], [9, 10, 1, 3, 10, 0], [80, 0, 1], [1, 1, 6], new Uint8Array(3603)])
    assert.equal(w.stroke(Uint8Array.from(data)), false)
assert.deepEqual(w.state(1, 60), before)
assert.deepEqual(w.map(1), original)
assert.deepEqual(w.keys(1), demo)
assert.ok(w.redo())
assert.deepEqual(w.map(1), fixed)

assert.ok(w.take(61))
assert.equal(w.revise(0, 7), false)
assert.deepEqual(w.map(2), fixed)
assert.ok(!w.take(0) && !w.seed(42n) && !w.undo() && !w.record(demo) && !w.loadMap(original))
assert.ok(!w.open(original, demo) && !w.stroke(repair))
for (const n of [...invalid, 8]) assert.equal(w.sample(n), false)
assert.ok(!w.finish(1) && w.sample(6) && w.step() && w.finish(false))
assert.deepEqual(w.state(1, 583), end)
assert.ok(w.take(1) && w.sample(6) && w.step() && w.step() && w.release() && w.step())
assert.equal(w.state(2, 4).liveEnd, 4)
assert.equal(Buffer.from(w.keys(2)).toString(), "2620")
assert.equal(w.explain(2, 1).input, 6)
assert.equal(w.explain(2, 2).input, 2)
assert.equal(w.explain(1, 1).input, 2)
assert.throws(() => w.explain(2, 4), RangeError)
const live = w.paint(2, 4)
assert.ok(w.finish(true))
assert.deepEqual(w.paint(1, 4), live)
assert.deepEqual(w.keys(0), demo)
assert.deepEqual(w.map(0), original)
assert.ok(w.undo() && w.loadMap(fixed))
assert.deepEqual(w.map(1), fixed)

assert.ok(w.open(original, new Uint8Array()))
assert.equal(w.keys(0).length, 0)
assert.ok(w.record(Buffer.from("0".repeat(LIMIT) + "\r\n")))
assert.equal(w.keys(1).length, LIMIT)
assert.equal(w.state(1, LIMIT).status, 3)
assert.ok(!w.take(LIMIT) && w.take(LIMIT - 1) && w.step() && !w.step())
assert.equal(w.state(2, LIMIT).liveStatus, 3)
assert.equal(w.explain(2, LIMIT - 1).outcome, "Status.Late")
assert.ok(w.finish(true))

const full = w.route(1)
assert.equal(full.length, ROUTE_LIMIT)
assert.ok(w.loadRoute(w.route(0)) && w.keys(1).length === 0)
assert.ok(w.openRoute(full))
assert.deepEqual(w.route(0), full)

assert.ok(w.seed(42n))
const defaults = {speed: 2, gravity: 1, jump_speed: 9, grace: 3, buffer: 4}
const custom = {...defaults, grace: 5}
const baseline = w.route(0)
assert.deepEqual(baseline.slice(12, 12 + MAP_BYTES), original)
assert.deepEqual(baseline.slice(12 + MAP_BYTES), demo)
w.rules(0).speed = 0
w.route(0).fill(0)
assert.deepEqual(w.rules(0), defaults)
assert.deepEqual(w.route(0), baseline)
for (const [side, tick] of [[-1, 51], [3, 51], [0, 50], [0, 131], [0, -1], [1, 51.1], [1, 2**32 + 51], [2, 51]])
    assert.throws(() => w.jump(side, tick), RangeError)
assert.ok(w.retune(custom))
assert.deepEqual(w.rules(1), custom)
assert.deepEqual(w.keys(1), demo)
assert.deepEqual(w.map(1), original)
const rescued = w.state(1, 47)
assert.deepEqual([rescued.first, rescued.field, rescued.grace, w.state(0, 47).grace], [47, 8, 5, 3])
assert.equal(w.state(1, 51).input, 6)
assert.equal(w.state(1, 52).jumped, true)
assert.equal(w.state(0, 52).jumped, false)
assert.equal(w.state(0, 60).status, 2)
assert.equal(w.state(1, 583).status, 1)
assert.equal(w.state(1, 583).collected, 63)
const motion = (side, boundary) => {
    const {x, y, grounded, wall, ceiling, grace, buffer} = w.state(side, boundary)
    return {boundary, x, y, grounded, wall, ceiling, grace, buffer}
}
for (const side of [0, 1]) {
    const delta = {x: 2, y: side ? -9 : 6}
    assert.deepEqual(w.explain(side, 51), {
        tick: 51, input: 6, before: motion(side, 51), after: motion(side, 52),
        support: side ? "grace" : "unsupported", jump: side ? "press" : "none",
        requested: delta, resolved: delta, walked_off: false, landed: false, outcome: "Status.Running"
    })
}
assert.equal(w.explain(1, 582).outcome, "Status.Delivered")
assert.throws(() => w.explain(1, 583), RangeError)
const tuned = w.route(1)
const expected = baseline.slice()
expected[8] = 5
assert.deepEqual(tuned, expected)
assert.ok(w.take(51) && w.sample(6) && w.step())
assert.deepEqual(w.rules(2), custom)
assert.deepEqual(w.explain(2, 51), w.explain(1, 51))
assert.deepEqual(w.jump(2, 51), {...w.jump(1, 51), played_ticks: 52, landing: "unknown", landing_boundary: null})
const fork = w.route(2)
assert.deepEqual(fork.slice(12 + MAP_BYTES), demo.slice(0, 52))
assert.ok(!w.retune(defaults) && !w.openRoute(baseline) && !w.loadRoute(baseline))
assert.ok(w.finish(true))
assert.deepEqual(w.route(1), fork)
assert.ok(w.stroke(Uint8Array.of(2, 1, 1, 3, 1, 1)))
const marked = w.route(1)
assert.ok(w.undo() && w.loadRoute(tuned))
assert.deepEqual(w.state(1, 583).canRedo, true)

const snapshot = () => [w.route(0), w.route(1), w.state(0, 60), w.state(1, 583)]
const saved = snapshot()
// A valid FWTM v2 ledge cannot be represented by Windpost's frame palette.
const ledgeMap = fixed.slice()
ledgeMap[4] = 2
ledgeMap[38] = 2
const ledgeRoute = tuned.slice()
ledgeRoute.set(ledgeMap, 12)
assert.equal(w.loadMap(ledgeMap), false)
assert.equal(w.open(ledgeMap, demo), false)
assert.equal(w.openRoute(ledgeRoute), false)
assert.equal(w.loadRoute(ledgeRoute), false)
assert.deepEqual(snapshot(), saved)
for (const data of [null, undefined, {}, [], new Uint8Array(5), 1, "rules"])
    assert.equal(w.retune(data), false)
for (const [key, value] of Object.entries(custom)) {
    for (const n of [...invalid, undefined, 255, 256 + value, 2 ** 32 + value])
        assert.equal(w.retune({...custom, [key]: n}), false)
}
const tooLong = new Uint8Array(ROUTE_LIMIT + 1)
tooLong.set(full)
Object.defineProperty(tooLong, "length", {value: full.length})
const malformed = [null, undefined, [], "FWPR", detached, tooLong, new Uint8Array(),
    new Uint16Array(tuned), new DataView(tuned.buffer), tuned.buffer, tuned.slice(0, -1),
    Uint8Array.of(...tuned, 48), new Proxy(tuned, {})]
for (const [index, value] of [[0, 0], [4, 2], [8, 121], [10, 0], [12, 0], [tuned.length - 1, 10]]) {
    const data = tuned.slice()
    data[index] = value
    malformed.push(data)
}
for (const data of malformed) {
    assert.equal(w.openRoute(data), false)
    assert.equal(w.loadRoute(data), false)
}
assert.deepEqual(snapshot(), saved)
assert.ok(w.redo() && w.undo() && w.loadRoute(marked))
assert.equal(w.state(1, 52).remaining, 8190)
assert.deepEqual(w.route(1), marked)
assert.ok(w.undo())
assert.deepEqual(w.route(1), fork)
assert.ok(w.redo())
assert.deepEqual(w.route(1), marked)
assert.deepEqual(w.route(0), baseline)
assert.ok(w.openRoute(Buffer.from(tuned)))
assert.ok(!w.undo() && !w.redo())
assert.deepEqual(w.route(0), tuned)
assert.deepEqual(w.route(1), tuned)
assert.equal(w.state(0, 583).first, -1)

// A presentation swap during a live recording preserves even the pending
// input, fractional clock and redo branch. Compare every recorded boundary.
{
    const game = await createWorkshop(wasm)
    const defaults = game.assets(), custom = customPack(game)
    assert.equal(Buffer.from(defaults.subarray(0, 4)).toString(), "WPAP")
    assert.ok(game.stroke(repair) && game.stroke(Uint8Array.of(1, 1, 5)) && game.undo())
    assert.ok(game.take(51) && game.sample(6))
    const snapshot = () => [0, 1, 2].map(side => [
        game.route(side), Array.from({length: game.state(side, 0).end + 1}, (_, tick) => game.state(side, tick))
    ])
    const before = snapshot()
    const falling = game.paint(0, 58, 0), rising = game.paint(1, 58, 0), ghost = game.paint(1, 58, 0, 4)
    assert.equal(game.ticks(16666666), 0)
    const input = custom.slice()
    assert.ok(game.loadAssets(input))
    input.fill(0)
    game.assets().fill(0)
    assert.deepEqual(game.assets(), custom)
    assert.deepEqual(snapshot(), before)
    const edited = game.paint(0, 58, 0)
    assert.notDeepEqual(edited, falling)
    assert.deepEqual([...edited.slice((214 * WIDTH + 160) * 4, (214 * WIDTH + 161) * 4)], [255, 0, 255, 255])
    assert.deepEqual(game.paint(1, 58, 0), rising)
    assert.notDeepEqual(game.paint(1, 58, 0, 4), ghost)
    const png = game.atlas(), clips = Array.from({length: 5}, (_, i) => game.effect(i))
    assert.ok(png instanceof Uint8Array && clips.every(wav => wav instanceof Uint8Array))
    game.atlas().fill(0)
    game.effect(4).fill(0)
    assert.deepEqual(game.atlas(), png)
    assert.deepEqual(game.effect(4), clips[4])
    assert.ok(game.preset("dusk"))
    assert.notDeepEqual(game.paint(0, 58, 0), falling)
    assert.notDeepEqual(game.sound(3), sound)
    assert.ok(game.preset("day"))
    assert.deepEqual(game.assets(), defaults)
    assert.deepEqual(game.paint(0, 58, 0), falling)

    // A short view must never borrow the tail of the previous valid import.
    for (const [load, file] of [[game.loadAtlas, png], [data => game.loadEffect(4, data), clips[4]]]) {
        assert.ok(load(file))
        const short = file.subarray(0, 8)
        Object.defineProperty(short, "length", {value: file.length})
        assert.equal(load(short), false)
    }
    assert.deepEqual(game.paint(0, 58, 0), edited)
    assert.deepEqual(game.sound(3), sound)
    for (let i = 0; i < 4; ++i) assert.ok(game.loadEffect(i, clips[i]))
    assert.deepEqual(game.assets(), custom)

    // Valid ancillary chunks can take either file up to the full import limit.
    assert.equal(MAX_ASSET_BYTES, 1048576)
    const paddedPNG = Buffer.alloc(MAX_ASSET_BYTES)
    paddedPNG.set(png.subarray(0, 33))
    const crcOffset = paddedPNG.length - (png.length - 33) - 4
    paddedPNG.writeUInt32BE(crcOffset - 41, 33)
    paddedPNG.write("wpAT", 37)
    paddedPNG.writeUInt32BE(crc32(paddedPNG.subarray(37, crcOffset)), crcOffset)
    paddedPNG.set(png.subarray(33), crcOffset + 4)
    const paddedWAV = Buffer.alloc(MAX_ASSET_BYTES)
    paddedWAV.set(clips[4])
    paddedWAV.writeUInt32LE(paddedWAV.length - 8, 4)
    paddedWAV.write("JUNK", clips[4].length)
    paddedWAV.writeUInt32LE(paddedWAV.length - clips[4].length - 8, clips[4].length + 4)
    assert.ok(game.loadAtlas(paddedPNG) && game.loadEffect(4, paddedWAV))
    assert.deepEqual(game.assets(), custom)

    for (const index of [...invalid, 5, undefined]) {
        assert.throws(() => game.effect(index), RangeError)
        assert.equal(game.loadEffect(index, clips[0]), false)
    }
    for (const name of [undefined, null, 0, 1, "Day", "night", ["day"]]) assert.equal(game.preset(name), false)
    const oversized = new Uint8Array(MAX_ASSET_BYTES + 1)
    Object.defineProperty(oversized, "length", {value: 1})
    for (const data of [oversized, detached, null, [], new Uint16Array(4), new Uint8Array()]) {
        assert.equal(game.loadAtlas(data), false)
        assert.equal(game.loadEffect(4, data), false)
    }
    assert.equal(game.loadAtlas(clips[0]), false)
    assert.equal(game.loadEffect(4, png), false)
    const bad = custom.slice()
    bad[bad.length - 1] ^= 1
    for (const data of [bad, customPack(game, "TWAP"), custom.subarray(0, -1), new Uint8Array(custom.length + 1),
        detached, null, [], new Uint16Array(custom.buffer), new Uint8Array()]) {
        assert.equal(game.loadAssets(data), false)
    }
    assert.deepEqual(game.assets(), custom)
    assert.deepEqual(game.paint(0, 58, 0), edited)
    for (let i = 0; i < 5; ++i) {
        const samples = game.sound(i)
        assert.equal(samples.length, 24960)
        assert.equal(samples[0] * 32768, -100 - i)
    }
    assert.deepEqual(snapshot(), before)
    assert.equal(game.ticks(1), 1)
    assert.ok(game.step() && game.state(2, 52).jumped && game.finish(false) && game.redo())
    assert.ok(game.undo())
    assert.deepEqual(game.route(1), before[1][0])
    assert.ok(game.undo())
    assert.deepEqual(game.route(1), before[0][0])
    assert.ok(game.seed(42n) && game.open(original, demo) && game.openRoute(baseline) && game.loadRoute(tuned))
    assert.deepEqual(game.assets(), custom)
    assert.ok(game.loadAssets(defaults))
    assert.deepEqual(game.paint(0, 58, 0), falling)
    assert.deepEqual(game.sound(3), sound)
}

// Leave one write available and a redo entry. A multi-cell import cannot fit.
for (let i = 0; i < 7; ++i) {
    const stroke = new Uint8Array(3 * (i === 6 ? 991 : 1200))
    stroke.set([0, 0, i % 2 + 1], stroke.length - 3)
    assert.ok(w.stroke(stroke))
}
assert.ok(w.stroke(Uint8Array.of(1, 1, 1)) && w.undo())
assert.equal(w.state(1, 0).remaining, 1)
const crowded = snapshot()
assert.equal(w.loadRoute(marked), false)
assert.deepEqual(snapshot(), crowded)
assert.ok(w.redo())

for (let i = 0; i < 50; ++i) {
    assert.ok(w.open(original, demo) && w.stroke(repair) && w.take(51))
    assert.ok(w.sample(6) && w.step() && w.finish(true))
    assert.equal(w.state(1, 52).cues, 1)
    w.paint(1, 52, 0, 4, frame)
    assert.deepEqual(w.map(1), fixed)
}
// Failed imports can allocate temporary decoding storage, but must release it.
function reject() {
    assert.ok(!w.open(corrupt, demo) && !w.open(fixed, Buffer.from("8")))
    assert.ok(!w.openRoute(malformed.at(-1)) && !w.loadRoute(malformed.at(-1)))
    assert.ok(!w.record(Buffer.from("8")) && !w.loadMap(corrupt))
}
reject()
const memory = w.memoryBytes
for (let i = 0; i < 500; ++i) reject()
assert.equal(w.memoryBytes, memory)
assert.deepEqual(w.map(1), fixed)
assert.deepEqual(w.keys(1), demo.slice(0, 52))
console.log("Windpost workshop checks passed. WebAssembly bytes across failed imports", memory)
