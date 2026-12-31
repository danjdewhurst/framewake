// Deterministic device model for the web host. Verify submitted samples
// separately from physical latency, including an interrupted startup.
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {createMix} from "./engine.mjs"
import {transport} from "./transport.mjs"

const open = await createMix(readFileSync("target/mix.wasm"))
const d = await open()
let now = 0, device, failures = 0, loss = 0, view, gate, failStart = false
const timers = new Set()
globalThis.setInterval = fn => { timers.add(fn); return fn }
globalThis.clearInterval = fn => timers.delete(fn)
globalThis.performance = {now: () => now*1000}
globalThis.AudioContext = class {
    currentTime = 0
    state = "suspended"
    pending = new Set()
    submitted = []
    constructor() { device = this }
    async resume() {
        if (gate) await gate
        if (this.state !== "closed") this.state = "running"
    }
    async suspend() { this.state = "suspended" }
    async close() { this.state = "closed" }
    createBuffer(channels, n, rate) {
        assert.equal(channels,2)
        assert.equal(rate,48000)
        const pcm = [new Float32Array(n),new Float32Array(n)]
        return {duration:n/rate, getChannelData:i => pcm[i]}
    }
    createBufferSource() {
        const device = this
        return {
            connect() {},
            start(at) {
                if (failStart) throw new Error("Cannot start a buffer.")
                assert(at >= device.currentTime)
                this.at = at
                this.until = at + this.buffer.duration
                device.pending.add(this)
                device.submitted.push(this)
            },
            stop() { assert(this.at !== undefined); device.pending.delete(this) },
            disconnect() { device.pending.delete(this) }
        }
    }
}
const update = async () => { await new Promise(resolve => setImmediate(resolve)) }
async function pass(t) {
    for (let i = 0; i < t; ++i) {
        now += .01
        if (device?.state === "running") {
            device.currentTime += .01
            for (const node of device.pending) if (node.until <= device.currentTime) node.onended()
        }
        for (const fn of [...timers]) fn()
        assert(timers.size <= 1 && device.pending.size <= 6)
        await update()
    }
}
const player = transport(d, snapshot => { view = snapshot }, error => {
    ++failures
    console.error(error)
}, () => { ++loss })
let release
gate = new Promise(resolve => { release = resolve })
const loading = player.play()
player.pause()
release()
await loading
assert.equal(device.submitted.length,0)
assert.equal(timers.size,0)
gate = undefined
await player.play()
await pass(28)
assert.equal(view.starts,1)
player.pause()
const frame = view.at, queued = device.pending.size
assert(queued > 0)
await pass(20)
assert.equal(player.state().at,frame)
assert.equal(device.pending.size,queued)
await player.play()
await pass(5)
assert.equal(view.starts,1)
for (let i = 1; i < device.submitted.length; ++i)
    assert.equal(device.submitted[i].at,device.submitted[i-1].until)
assert.equal(view.late,0)
// A late task drains the device without starving the music source.
device.currentTime += .15
await pass(1)
assert.equal(view.late,1)
assert.equal(view.underruns,0)
assert.equal(view.starts,1)
const gone = device
gone.state = "closed"
gone.onstatechange()
await update()
assert.equal(loss,1)
assert.equal(gone.pending.size,0)
assert(view.silent && view.running)
await pass(90)
assert(view.silentFrames > 41000)
assert.equal(view.starts,2)
player.setSilent(false)
await update()
assert(device !== gone && view.running && !view.silent)
await pass(30)
assert.equal(view.starts,2)
assert(d.trial())
await pass(390)
assert.equal(view.starts,4)
assert(d.discard())
await pass(10)
assert.equal(view.starts,4)
player.seek(11999)
await update()
assert.equal(view.starts,1)
assert(!view.trial)
assert.equal(view.underruns,0)
assert.equal(view.silentFrames,0)
assert.equal(view.late,0)
player.seek(767200)
await update()
player.pause()
assert.equal(view.at,768000)
assert(view.tail)
await player.play()
await update()
await pass(20)
assert.equal(view.at,768000)
assert(!view.running)
assert.equal(timers.size,0)
assert.equal(device.pending.size,0)
failStart = true
await player.play()
await update()
assert.equal(loss,2)
assert(view.silent && view.running)
assert.equal(view.silentFrames,1024)
assert.equal(device.pending.size,0)
await pass(32)
assert.equal(view.silentFrames,view.at)
assert.equal(view.starts,1)
assert.equal(failures,0)
player.close()
player.pause()
player.close()
assert.equal(device.state,"closed")
console.log("Startup cancellation, scheduled times, pause, loss, silent advancement, discard and seek passed.")
