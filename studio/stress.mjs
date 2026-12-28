import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {cpus} from "node:os"
import {createEngine, LIMIT, WIDTH, HEIGHT} from "./engine.mjs"

// A full ten-minute take with the maximum solid count. Keep the player on
// the first pier, with enough movement to exercise the controller.
const engine = await createEngine(readFileSync("target/studio.wasm"))
const scene = engine.demo()
for (let i = scene.solids.length; i < 128; ++i)
    scene.solids.push({x: 1200 + i * 100, y: 192, width: 75, height: 22})
const input = tick => (tick % 32 < 16 ? 2 : 1) | (tick % 60 === 9 ? 4 : 0)
const history = engine.run({...scene, inputs: Array.from({length: LIMIT}, (_, i) => input(i))})
const frame = new Uint8Array(WIDTH * HEIGHT * 4)
assert.equal(history.end, LIMIT)
const live = engine.live(scene)
const warmup = 600
const stepMs = [], paintMs = [], explainMs = []
let start, peak, digest = 0
for (let i = 0; i < LIMIT; ++i) {
    const before = performance.now()
    assert.ok(live.append(input(i)))
    const step = performance.now()
    engine.paint(live, i+1, frame)
    const paint = performance.now()
    const report = engine.explain(live, i)
    const explained = performance.now()
    const bytes = engine.memoryBytes
    if (i === warmup-1) start = peak = bytes
    if (i >= warmup) {
        stepMs.push(step - before)
        paintMs.push(paint - step)
        explainMs.push(explained - paint)
        peak = Math.max(peak, bytes)
    }
    const next = history.at(i+1)
    assert.deepEqual(live.at(i+1), next)
    assert.equal(report.input, input(i))
    assert.equal(report.after.boundary, i+1)
    assert.equal(report.after.x, next[0])
    assert.equal(report.after.y, next[1])
    digest = (Math.imul(digest, 31) ^ frame[(i*997) % frame.length]) >>> 0
}
assert.equal(live.end, LIMIT)
assert.equal(live.append(0), false)
const replayFrame = new Uint8Array(frame.length)
engine.paint(history, LIMIT, replayFrame)
assert.deepEqual(frame, replayFrame)
function stats(values) {
    values.sort((a,b) => a-b)
    return [0.5, 0.95, 0.99].map(q => +values[Math.floor(values.length*q)].toFixed(4))
}
console.log({cpu: cpus()[0].model, node: process.version, ticks: live.end, warmup, digest,
    stepMsP50P95P99: stats(stepMs), paintMsP50P95P99: stats(paintMs),
    explainMsP50P95P99: stats(explainMs),
    wasmBytesAfterWarmup: start, peakWasmBytes: peak, finalWasmBytes: engine.memoryBytes})
