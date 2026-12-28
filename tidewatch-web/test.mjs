// Run with an optional path to the native Logbook binary for every-turn parity.
import assert from "node:assert/strict"
import {execFileSync, spawnSync} from "node:child_process"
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

function checkReport(saved, voyage, turn) {
    const report = game.explain(saved, turn)
    if (logbook) assert.deepEqual(report, JSON.parse(cli("explain", file, turn)))
    const before = voyage.at(turn), after = voyage.at(turn + 1)
    assert.equal(report.version, 1)
    assert.equal(report.district, voyage.district)
    assert.equal(report.turn, turn)
    assert.equal(report.order, voyage.orders[turn])
    assert.deepEqual(report.before, position(before[209]))
    assert.deepEqual(report.after, position(after[209]))
    assert.deepEqual(report.applied, {x: report.after.x - report.before.x, y: report.after.y - report.before.y})
    assert.deepEqual(report.requested, report.applied)
    assert.equal(report.pursuit, turn % 2 === 1)
    assert.equal(report.lanterns, after[215])
    assert.equal(report.state, outcomes[after[214]])
    const patrols = report.events.filter(event => event.Patrol)
    assert.equal(patrols.length, before[210])
    patrols.forEach(({Patrol: patrol}, i) => {
        assert.equal(patrol.index, i)
        assert.deepEqual(patrol.before, position(before[211 + i]))
        assert.deepEqual(patrol.after, position(after[211 + i]))
        assert.deepEqual(patrol.applied, {x: patrol.after.x - patrol.before.x, y: patrol.after.y - patrol.before.y})
    })
    if (report.state === "arrived") assert.deepEqual(report.events.at(-1), {Exit: {admitted: true}})
    if (report.state === "timed_out") assert.equal(report.events.at(-1), "TimedOut")
}

function reject(data, turn) {
    assert.throws(() => game.explain(data, turn))
    if (!logbook) return
    writeFileSync(file, data)
    const result = spawnSync(logbook, ["explain", file, String(turn)], {timeout: 10000})
    assert.equal(result.status, 1)
    assert.equal(result.stdout.length, 0)
    assert.ok(result.stderr.length)
    assert.deepEqual(readFileSync(file), Buffer.from(data))
}

let checked = 0, explained = 0
try {
    const wins = Array.from({length: 5}, (_, i) => game.demo(i))
    // Branch before the last pursuit to enter the patrol's occupied cell.
    const original = game.save(fall)
    writeFileSync(file, original, {flag: "wx"})
    const branch = game.run(0, ".".repeat(16) + "N")
    if (logbook) assert.equal(game.open(cli("branch", file, 16, "N")).orders, branch.orders)
    const early = game.run(0, "NEEEEEEEEEEEES")
    for (const demo of [...wins, fall, long, branch, early]) {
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
        if (logbook) writeFileSync(file, saved)
        for (let t = 0; t <= demo.end; ++t) {
            if (t < demo.end) {
                checkReport(saved, loaded, t)
                explained++
            }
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
        if (demo !== early) assert.throws(() => game.run(i, demo.orders + "."))
        assert.throws(() => loaded.at(loaded.end + 1))
    }
    assert.deepEqual(game.explain(game.save(wins[1]), 11).events.slice(0, 3), [
        {Pickup: {at: {x: 5, y: 1}, lanterns: 1}},
        {GateOpened: {at: {x: 10, y: 3}}}, {GateOpened: {at: {x: 7, y: 7}}}
    ])
    assert.deepEqual(game.explain(game.save(early), 13).events.at(-1), {Exit: {admitted: false}})
    const edited = game.save(branch)
    const cursor = 16
    const active = game.png(branch, cursor), spare = game.png(fall, cursor + 2)
    const caught = game.explain(original, 17)
    assert.equal(caught.events[0].Patrol.capture, "after_motion")
    assert.equal(game.explain(edited, 16).events[0].Patrol.capture, "at_start")
    const recording = orders => Buffer.from(JSON.stringify({tidewatch: 1, district: 0, orders}))
    for (const bad of [Buffer.alloc(0), Buffer.alloc(4097), Buffer.from([255]), Buffer.from("{}"),
        Buffer.from('{"tidewatch":2,"district":0,"orders":"N"}'),
        Buffer.from('{"tidewatch":1,"district":0,"orders":"N","orders":"."}'),
        recording(""), recording("NSS"), recording("N?"), recording(".".repeat(19)),
        recording(long.orders + ".")]) reject(bad, 0)
    for (const turn of [-1, 1.5, 18, 512, 2 ** 32, NaN, Infinity]) reject(original, turn)
    for (const turn of [null, true, "0", 0n, [], {}]) assert.throws(() => game.explain(original, turn))
    for (const source of [null, {}, "N", original.buffer]) assert.throws(() => game.explain(source, 0))
    assert.throws(() => game.explain(original))
    assert.throws(() => game.explain(original, 0, 1))
    const timeout = game.save(long)
    const memory = game.memoryBytes
    for (let i = 0; i < 100; i++) {
        if (i % 10 === 0) assert.equal(game.explain(timeout, 511).state, "timed_out")
        assert.deepEqual(game.explain(original, 17), caught)
        assert.throws(() => game.explain(edited, 17), /Missing order/)
    }
    assert.equal(game.memoryBytes, memory)
    assert.deepEqual(game.save(fall), original)
    assert.deepEqual(game.save(branch), edited)
    assert.deepEqual(game.png(branch, cursor), active)
    assert.deepEqual(game.png(fall, cursor + 2), spare)
} finally { rmSync(folder, {recursive: true}) }
console.log(explained, "order reports checked.")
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
