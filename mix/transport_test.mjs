// Deterministic device model for the web host. Verify submitted samples
// separately from physical latency, including an interrupted startup.
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {music, source} from "./fixture.mjs"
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
async function pass(t, seconds = .01) {
    for (let i = 0; i < t; ++i) {
        now += seconds
        if (device?.state === "running") {
            device.currentTime += seconds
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

// A clock tick can run before onended fires for the last buffer.
const fresh = (session) => transport(session, snapshot => { view = snapshot },
    e => { throw e }, () => {})
failStart = false
const end = fresh(await open())
end.seek(767200)
await end.play()
assert(view.running && view.tail && view.at === 768000)
device.currentTime += .1
for (const fn of timers) fn()
const tailAtEnd = view.tail
await end.play()
end.seek(767200)
await update()
device.currentTime += .1
end.pause()
assert(view.tail && !view.running)
for (const node of device.pending) node.onended()
const pausedTail = view.tail
end.close()

// A file can remain unavailable across a device change or paused seek.
// Gate a range independently of both the device and the timer.
const file = source(music(96000,2))
const slice = file.slice
function hold() {
    file.slice = (a,b) => ({arrayBuffer: () => new Promise(resolve => {
        release = () => {
            file.slice = slice
            resolve(slice(a,b).arrayBuffer())
        }
    })})
    release = undefined
}
const pending = fresh(await open(file))
hold()
await pending.play()
assert(release)
device.state = "closed"
device.onstatechange()
await pass(35)
const silentProgress = [view.running,view.silent,view.at >= 20000,view.starts]
release()
await update()
pending.close()

// A reconnect can await the fifth read in an old refill just as its
// entire range expires. Prime again before submitting any device audio.
const song = music(96000,2)
const range = source(song)
const load = range.slice
const track = await open(range)
const dry = JSON.parse(track.settings())
dry.music.level = 100
dry.voice.mute = dry.effects.mute = true
assert(track.adjust(JSON.stringify(dry)))
let send
range.slice = (a,b) => ({arrayBuffer: () => new Promise(resolve => {
    send = () => {
        send = undefined
        resolve(load(a,b).arrayBuffer())
    }
})})
const resume = fresh(track)
await resume.play()
device.state = "closed"
device.onstatechange()
for (let i = 0; i < 4; ++i) {
    await pass(3)
    assert(send)
    send()
    await update()
}
await pass(20)
const reconnect = view.at
assert.equal(view.queued,0)
resume.setSilent(false)
await update()
assert(view.starting && send)
range.slice = load
send()
await update()
await update()
assert(view.running && !view.silent)
const recovered = {missing:view.missing,gaps:view.underruns}
const resumed = device.submitted
resume.close()
assert.deepEqual({tailAtEnd,pausedTail,recovered}, {
    tailAtEnd:false, pausedTail:false, recovered:{missing:0,gaps:0}
})
assert(resumed.length > 0)
let pos = reconnect
for (const {buffer} of resumed) {
    const channel = buffer.getChannelData(0)
    for (const value of channel) assert.equal(value,song.readInt16LE(44+4*pos++)/32768)
}

const take = await open(file)
const current = fresh(take)
await current.play()
await take.refill()
await update()
hold()
current.seek(12800)
await update()
assert(view.starting && release)
current.pause()
release()
await take.refill()
await update()
const afterPause = [view.at,view.queued,take.state().queued]
current.close()

// A 48 ms loop can starve forever on 40 ms range reads if every
// request is cut short at the seam. Keep a loop that fits in one read.
const short = music(2304,2)
const loop = source(short)
const session = await open(loop)
const levels = JSON.parse(session.settings())
levels.voice.mute = levels.effects.mute = true
levels.music.level = 100
assert(session.adjust(JSON.stringify(levels)))
const check = fresh(session)
let delay = 185, clock = 0, ready
loop.slice = (a,b) => ({arrayBuffer: () => new Promise(resolve => {
    ready = {at:clock + delay, done:() => resolve(short.subarray(a,b))}
    delay = 40
})})
await check.play()
for (let i = 0; i < 100; ++i) {
    clock += 12
    while (ready && ready.at <= clock) {
        const task = ready, tick = clock
        clock = task.at
        ready = undefined
        task.done()
        await update()
        clock = tick
    }
    await pass(1,.012)
}
const missing = view.missing
const submitted = device.submitted
check.close()
assert.deepEqual({missing,silentProgress,afterPause}, {
    missing:0, silentProgress:[true,true,true,1], afterPause:[12800,8192,8192]
})
let verified = 0
for (const {buffer} of submitted) {
    const left = buffer.getChannelData(0), right = buffer.getChannelData(1)
    for (let i = 0; i < left.length; ++i, ++verified) {
        const offset = 44 + (verified % 2304)*4
        assert.equal(left[i],short.readInt16LE(offset)/32768)
        assert.equal(right[i],short.readInt16LE(offset+2)/32768)
    }
}
assert(verified > 55000 && !timers.size)
console.log("Short-loop PCM, delayed callbacks, startup seeks and loss during a pending read passed.")
