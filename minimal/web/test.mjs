// node minimal/web/test.mjs
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {createMote} from "./engine.mjs"

const wasm = readFileSync("target/mote.wasm")
assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(wasm)), [])
const game = await createMote(wasm)
const start = {tick: 0, x: 24, y: 132, lit: 0, won: false, focused: true}
assert.deepEqual(game.state(), start)
assert.equal(game.width, 320)
assert.equal(game.height, 180)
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
game.event(21)
game.advance(1000)
assert.deepEqual(game.pixels(), initial)
game.advance(17)
assert.deepEqual(game.state(), {...start, tick: 1})
game.aim(76, 80)
for (let i = 0; i < 15; ++i) game.advance([67, 67, 66][i % 3])
game.release()
assert.deepEqual(game.state(), {...start, tick: 61, lit: 1, x: 80, y: 76})
