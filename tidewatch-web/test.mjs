// Run with an optional path to the native Logbook binary for every-turn parity.
import assert from "node:assert/strict"
import {execFileSync} from "node:child_process"
import {mkdtempSync, readFileSync, rmSync, writeFileSync} from "node:fs"
import {createGame, WIDTH, HEIGHT, LIMIT} from "./engine.mjs"

const wasm = readFileSync("target/tidewatch.wasm")
assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(wasm)), [])
const game = await createGame(wasm)
const pixels = new Uint8Array(WIDTH * HEIGHT * 4)
const [logbook] = process.argv.slice(2)
const folder = mkdtempSync("target/check-tidewatch-")
const file = folder + "/test.json"
const cli = (...args) => execFileSync(logbook, args.map(String), {timeout: 10000})
const position = id => ({x: id % 19, y: Math.floor(id / 19)})
const outcomes = ["playing", "arrived", "captured", "timed_out"]
const fall = game.run(0, ".".repeat(18))
const long = game.run(0, ".N" + "NNNNEEEEEEEEEEESSSSWWWWWWWWWWW".repeat(17))
assert.equal(fall.at(18)[214], 2)
assert.equal(long.end, LIMIT)
assert.equal(long.at(LIMIT)[214], 3)
let checked = 0
try {
    const wins = Array.from({length: 5}, (_, i) => game.demo(i))
    for (const demo of [...wins, fall, long]) {
        const i = demo.district
        assert.ok(game.title(i))
        assert.equal(demo.at(0)[214], 0)
        if (wins.includes(demo)) {
            assert.equal(demo.at(demo.end)[214], 1)
            assert.equal(demo.at(demo.end)[215], 3)
            if (logbook) assert.equal(game.open(cli("demo", i)).orders, demo.orders)
        }
        const saved = game.save(demo)
        const loaded = game.open(saved)
        assert.equal(loaded.orders, demo.orders)
        if (logbook) writeFileSync(file, saved, {flag: checked ? "w" : "wx"})
        for (let t = 0; t <= demo.end; ++t) {
            const row = loaded.at(t)
            assert.deepEqual(game.run(i, demo.orders.slice(0, t)).at(t), row)
            assert.deepEqual(demo.at(t), row)
            game.paint(demo, t, pixels)
            if (logbook) {
                const state = JSON.parse(cli("inspect", file, t))
                assert.equal(state.boundary, t)
                assert.equal(state.state, outcomes[row[214]])
                assert.equal(state.collected, row[215])
                assert.deepEqual(state.player, position(row[209]))
                assert.deepEqual(state.patrols, Array.from(row.subarray(211, 211 + row[210]), position))
                assert.deepEqual(game.png(loaded, t), new Uint8Array(cli("frame", file, t)))
            }
            checked++
        }
        assert.throws(() => game.run(i, demo.orders + "."))
        assert.throws(() => loaded.at(loaded.end + 1))
    }
} finally { rmSync(folder, {recursive: true}) }
console.log(checked, logbook ? "turns including native positions, outcomes, scores and PNGs matched." :
    "turns matched after round trip and replay from spawn.")

const original = game.png(fall, 18)
for (const invalid of [Buffer.from([0xff]), Buffer.alloc(4097), Buffer.from("{}"),
        Buffer.from('{"tidewatch":1,"district":0,"orders":"NS","orders":"."}'),
        Buffer.from('{"tidewatch":1,"district":0,"orders":"NSS"}')]) {
    assert.throws(() => game.open(invalid))
}
assert.throws(() => game.run(1, "EEEEENNE"))
assert.throws(() => game.run(0, "X"))
assert.throws(() => game.run(2 ** 32))
assert.deepEqual(game.png(fall, 18), original)
for (let i = 0; i < 6; ++i) {
    const clip = game.effect(i)
    assert.equal(clip.at(-1), 0)
    assert.ok(clip.length > 0 && clip.length <= 24000 && clip.some(x => x > 0.04))
    assert.ok(clip.every(x => Math.abs(x) < 0.5))
    assert.deepEqual(game.effect(i), clip)
}
const before = game.memoryBytes
for (let i = 0; i < 600; ++i) game.paint(long, i % 513, pixels, i, i % 25)
assert.equal(game.memoryBytes, before)
console.log("Rejection, capture, timeout, six effects and fixed frame memory passed.")
