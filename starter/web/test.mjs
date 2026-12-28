// node starter/web/test.mjs [native-headless [wasm]] [--native-sound]
import assert from "node:assert/strict"
import {execFileSync} from "node:child_process"
import {mkdtempSync, readFileSync, rmSync, writeFileSync} from "node:fs"
import {tmpdir} from "node:os"
import {join} from "node:path"
import {parseArgs} from "node:util"
import {createGame, WIDTH, HEIGHT, MAX_BYTES, SAMPLE_RATE} from "./engine.mjs"

const {positionals, values} = parseArgs({allowPositionals: true, options: {"native-sound": {type: "boolean"}}})
const [native, path = "target/firefly.wasm"] = positionals
const wasm = readFileSync(path)
assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(wasm)), [])
const g = await createGame(wasm)
const watched = await createGame(wasm)
assert.throws(() => g.ticks(-1))
assert.throws(() => g.ticks(0.1))
assert.equal(g.ticks(16666666), 0)
assert.equal(g.ticks(1), 1)
assert.equal(g.ticks(983333333), 8)
assert.equal(g.ticks(0), 8)
g.resetClock()
assert.equal(g.ticks(0), 0)

// Hit on tick 54 in a four-tick batch. Resume at the same timestamp.
for (let i = 0; i < 54; ++i) assert.ok(watched.step())
assert.equal(watched.ticks(75000000), 4)
assert.equal(watched.stepWatching("pickup"), "hit")
assert.equal(watched.state().tick, 55)
for (const bad of [-1, 0.5, 5, NaN, "3"]) assert.throws(() => watched.deferTicks(bad), RangeError)
watched.deferTicks(3)
assert.throws(() => watched.deferTicks(3), RangeError)
assert.equal(watched.ticks(0), 3)
for (let i = 0; i < 3; ++i) assert.equal(watched.stepWatching("pickup"), "advanced")
assert.equal(watched.state().tick, 58)
assert.equal(watched.ticks(8333333), 0)
assert.equal(watched.ticks(1), 1)
assert.equal(watched.ticks(250000000), 8)
watched.deferTicks(5)
assert.equal(watched.ticks(0), 8)
assert.equal(watched.ticks(0), 4)
watched.resetClock()
assert.throws(() => watched.deferTicks(1), RangeError)
assert.equal(watched.ticks(0), 0)
assert.ok(watched.restart())

const cli = (...args) => execFileSync(native, args.map(String), {timeout: 10000, encoding: "utf8"}).trimEnd()
const flight = inputs => Buffer.from(JSON.stringify({firefly: 1, inputs}))
const saved = () => Buffer.from(g.save())
const initial = g.state()
assert.deepEqual(initial, {tick: 0, end: 0, score: 0, status: "playing", spare: false, x: 64, y: 104})
assert.ok(!g.swap() && !g.replayOne() && !g.seek(1))
assert.ok(g.demo())
const demo = saved()
if (native) assert.equal(demo.toString(), cli("--demo"))
assert.equal(g.state().tick, 1200)
assert.equal(g.state().status, "won")
assert.equal(g.state().score, 12)
assert.ok(!g.step() && !g.replayOne())

// Record live and follow the saved future. Compare each cursor with a
// native reconstruction from the complete file, including the terminal tick.
const folder = mkdtempSync(join(tmpdir(), "firefly-"))
const file = join(folder, "flight.json")
let checked = 0, reports = 0

function checkReports() {
    const data = saved(), state = g.state(), frame = g.paint(true, undefined, true)
    if (native) writeFileSync(file, data)
    function compare(report, command, at, ...filter) {
        if (native) assert.equal(JSON.stringify(report), cli(command, file, at, ...filter))
        ++reports
    }
    // The cursor can be anywhere. Query both sides without following matches.
    const missing = {result: "missing"}
    let previous = missing
    const hits = []
    for (let at = 0; at <= state.end; ++at) {
        const detail = g.explain(at), found = g.previousEvent(at)
        compare(detail, "--explain", at)
        compare(found, "--previous", at, "any")
        assert.deepEqual(found, previous)
        if (at === state.end) assert.deepEqual(detail, missing)
        else {
            assert.equal(detail.tick, at)
            assert.equal(detail.boundary, at + 1)
            if (detail.events.length) {
                hits.push(detail)
                previous = detail
            }
        }
    }
    for (let at = 0; at <= state.end; ++at) {
        const found = g.nextEvent(at)
        compare(found, "--next", at, "any")
        assert.deepEqual(found, hits.find(hit => hit.tick >= at) ?? missing)
    }
    for (const filter of ["contact", "light", "thorn", "pickup", "loss", "win"]) {
        compare(g.previousEvent(state.end, filter), "--previous", state.end, filter)
        compare(g.nextEvent(0, filter), "--next", 0, filter)
    }
    for (const query of [g.explain, g.previousEvent, g.nextEvent]) {
        for (const at of [-1, 0.5, state.end + 1, 0xffffffff, 2 ** 32, NaN, Infinity, "0", null])
            assert.throws(() => query(at), RangeError)
    }
    for (const filter of ["", "Any", "any\0", "☀", "x".repeat(MAX_BYTES), null, 1]) {
        assert.throws(() => g.previousEvent(state.end, filter), RangeError)
        assert.throws(() => g.nextEvent(0, filter), RangeError)
    }
    assert.deepEqual(g.state(), state)
    assert.deepEqual(saved(), data)
    assert.deepEqual(g.paint(true, undefined, true), frame)
}

// Compare both live recording and playback with ordinary play. Use the
// recorded search as an independent oracle for where each watch should hit.
function checkWatching(data, inputs, states) {
    for (const filter of ["any", "contact", "light", "thorn", "pickup", "loss", "win"]) {
        for (const replay of [false, true]) {
            if (replay) assert.ok(watched.open(data) && watched.seek(0))
            else assert.ok(watched.restart())
            let next = g.nextEvent(0, filter)
            for (let tick = 0; tick < inputs.length; ++tick) {
                const c = inputs[tick]
                const result = replay ? watched.replayWatching(filter)
                    : watched.stepWatching(filter, c === "U" || c === "B", c === "D" || c === "B")
                assert.equal(result, tick === next.tick ? "hit" : "advanced")
                const state = states[tick + 1]
                assert.deepEqual(watched.state(), replay ? state : {...state, end: tick + 1})
                if (result === "hit") {
                    assert.deepEqual(watched.explain(tick), next)
                    next = g.nextEvent(tick + 1, filter)
                }
            }
            assert.deepEqual(next, {result: "missing"})
            assert.equal(watched.replayWatching(filter), "end")
            if (states.at(-1).status !== "playing") assert.equal(watched.stepWatching(filter), "end")
            assert.deepEqual(watched.state(), states.at(-1))
            assert.deepEqual(Buffer.from(watched.save()), data)
        }
    }
}

try {
    if (values["native-sound"]) compareNativeSound(folder)
    for (const data of [flight(""), demo, flight(".".repeat(144)), flight(".UDB")]) {
        const {inputs} = JSON.parse(data)
        if (native) writeFileSync(file, data)
        assert.ok(g.restart())
        const states = []
        for (let tick = 0; tick <= inputs.length; ++tick) {
            const state = g.state()
            assert.equal(state.tick, tick)
            assert.equal(state.end, tick)
            assert.equal(state.spare, false)
            assert.deepEqual(saved(), flight(inputs.slice(0, tick)))
            if (native) {
                const label = {playing: "Playing", won: "Won", lost: "Lost"}[state.status]
                assert.equal(cli("--inspect", file, tick),
                    `tick ${tick}, Status.${label}, score ${state.score}/12, firefly at (${state.x}, ${state.y})`)
            }
            states.push({...state, end: inputs.length})
            ++checked
            if (tick < inputs.length) {
                const c = inputs[tick]
                assert.ok(g.step(c === "U" || c === "B", c === "D" || c === "B"))
            }
        }
        if (g.state().status !== "playing") assert.ok(!g.step())
        assert.ok(g.open(data) && g.seek(0))
        checkReports()
        checkWatching(data, inputs, states)
        for (const state of states) {
            assert.deepEqual(g.state(), state)
            assert.deepEqual(saved(), data)
            assert.equal(g.replayOne(), state.tick < inputs.length)
        }
    }
    // Keep different cursors on the retry and the displaced flight.
    const loss = flight(".".repeat(144))
    assert.ok(g.open(loss) && g.seek(90) && g.step(true) && g.seek(54))
    const retry = saved()
    checkReports()
    assert.ok(g.swap())
    assert.equal(g.state().tick, 90)
    assert.deepEqual(saved(), loss)
    checkReports()
    assert.ok(g.swap())
    assert.equal(g.state().tick, 54)
    assert.deepEqual(saved(), retry)
    assert.ok(g.replayOne())
    assert.equal(g.state().score, 1)
} finally { rmSync(folder, {recursive: true}) }
console.log(reports, native ? "reports matched native JSON." : "reports checked.")
console.log(checked, native ? "boundaries matched native inspection and replay." : "boundaries matched replay.")

// A matching live input follows the future. A changed one forks it.
// The selected filter survives replacement and unrelated report requests.
assert.ok(watched.demo() && watched.seek(89))
assert.equal(watched.stepWatching("thorn"), "advanced")
assert.equal(watched.state().spare, false)
assert.equal(watched.stepWatching("thorn"), "advanced")
assert.equal(watched.state().spare, true)
assert.ok(watched.seek(90))
assert.equal(watched.stepWatching("thorn", false, true), "advanced")
const branch = watched.save(), branchState = watched.state()
assert.deepEqual(Buffer.from(branch), flight(".".repeat(90) + "D"))
assert.ok(watched.swap() && watched.seek(54))
const fork = watched.state()
assert.equal(watched.nextEvent(54, "pickup").tick, 54)
for (const invalid of [undefined, null, false, 0, {}, "", "Any", "any\0", "☀", "x".repeat(MAX_BYTES)]) {
    assert.throws(() => watched.stepWatching(invalid, true), RangeError)
    assert.throws(() => watched.replayWatching(invalid), RangeError)
}
assert.throws(() => watched.open(flight("U?")))
assert.deepEqual(watched.state(), fork)
assert.deepEqual(Buffer.from(watched.save()), demo)
assert.equal(watched.replayWatching("thorn"), "advanced")
assert.ok(watched.swap())
assert.deepEqual(watched.state(), branchState)
assert.deepEqual(watched.save(), branch)
assert.ok(watched.swap())
assert.equal(watched.state().tick, 55)
assert.ok(watched.open(demo) && watched.seek(54))
assert.equal(watched.replayWatching("thorn"), "advanced")
assert.ok(watched.restart())
for (let i = 0; i < 143; ++i) assert.equal(watched.stepWatching("thorn"), "advanced")
assert.equal(watched.stepWatching("thorn"), "hit")
assert.equal(watched.state().status, "lost")

function watchDemo() {
    assert.ok(watched.seek(0))
    for (let i = 0; i < 1199; ++i) assert.equal(watched.replayWatching("win"), "advanced")
    assert.equal(watched.replayWatching("win"), "hit")
    assert.equal(watched.replayWatching("win"), "end")
}
assert.ok(watched.demo())
watchDemo()
const watchMemory = watched.memoryBytes
for (let pass = 0; pass < 50; ++pass) watchDemo()
assert.equal(watched.memoryBytes, watchMemory)
console.log("60,000 watched replay ticks passed. WebAssembly bytes after warmup", watchMemory)

assert.ok(g.open(demo) && g.seek(89) && g.step())
assert.equal(g.state().spare, false)
assert.deepEqual(saved(), demo)
const before = g.paint(true)
assert.ok(g.step() && g.seek(90))
assert.equal(g.state().spare, true)
assert.notDeepEqual(g.paint(true), before)
assert.ok(g.step(false, true))
const trial = saved(), cursor = g.state()
assert.deepEqual(trial, flight(".".repeat(90) + "D"))
for (const tick of [-1, 0.5, 92, 2 ** 32, NaN, "1"]) assert.equal(g.seek(tick), false)
for (const bad of [null, "{}", Buffer.alloc(0), Buffer.from([255]), Buffer.alloc(MAX_BYTES + 1),
    Buffer.from('{"firefly":1,"inputs":"?","inputs":"."}'), Buffer.from('{"firefly":2,"inputs":""}'),
    flight("U?"), flight(".".repeat(145)), flight("B".repeat(1201))]) {
    assert.throws(() => g.open(bad))
    assert.deepEqual(g.state(), cursor)
    assert.deepEqual(saved(), trial)
}
assert.ok(g.swap())
assert.deepEqual(saved(), demo)
assert.equal(g.state().tick, 90)
assert.ok(g.replayOne() && g.replayOne() && g.swap())
assert.deepEqual(g.state(), cursor)
assert.deepEqual(saved(), trial)
assert.ok(g.swap())
assert.equal(g.state().tick, 92)
const padded = Buffer.alloc(MAX_BYTES, 32)
demo.copy(padded)
assert.ok(g.open(padded))
assert.deepEqual(saved(), demo)
assert.equal(g.state().spare, false)
assert.ok(g.restart())
assert.deepEqual(g.state(), initial)

const frame = new Uint8ClampedArray(WIDTH * HEIGHT * 4)
assert.equal(g.paint(false, frame), frame)
assert.notDeepEqual(g.paint(true), frame)
assert.deepEqual(g.paint(), frame)
assert.throws(() => g.paint(false, frame.subarray(1)))
for (let i = 0; i < 3; ++i) {
    const sound = g.sound(i)
    assert.ok(sound instanceof Float32Array && sound.length <= SAMPLE_RATE && sound.some(x => x !== 0))
    assert.deepEqual(g.sound(i), sound)
}
for (const i of [-1, 0.5, 3, 2 ** 32]) assert.throws(() => g.sound(i))

function compareNativeSound(folder) {
    // Run the native player's clip generator as a standalone Blood script.
    const effects = readFileSync(new URL("../scene/effects.blood", import.meta.url), "utf8")
    writeFileSync(join(folder, "pcm.blood"), effects + `
pub fn main() -> u8 needs { std.sys.Stdio } {
    let bank = clips()
    std.sys.Stdio.write_out("$bank") ?? return 1
    0
}
`)
    const bank = JSON.parse(execFileSync("blood", ["run", "pcm.blood", "--release", "--frozen"],
        {cwd: folder, timeout: 60000, encoding: "utf8"}))
    assert.deepEqual(bank.map(clip => clip.length), [9600, 14000, 26400])
    for (const [i, clip] of bank.entries()) {
        const sound = g.sound(i)
        assert.equal(sound.length, clip.length)
        for (let j = 0; j < clip.length; ++j)
            assert.equal(sound[j] * 32768, clip[j], `clip ${i}, sample ${j}`)
    }
    console.log("50,000 PCM samples matched native clips.")
}

function cycle() {
    assert.ok(g.open(demo) && g.seek(90) && g.step() && g.swap() && g.replayOne())
    assert.equal(g.explain(1199).status, "won")
    assert.equal(g.previousEvent(1200, "pickup").score, 12)
    assert.deepEqual(g.nextEvent(0, "loss"), {result: "missing"})
    g.paint(false, frame)
    assert.ok(g.restart())
}
cycle()
const memory = g.memoryBytes
for (let i = 0; i < 50; ++i) cycle()
assert.equal(g.memoryBytes, memory)
console.log("Branch, import, frame and sound checks passed. WebAssembly bytes after warmup", memory)
