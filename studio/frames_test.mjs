import assert from "node:assert/strict"
import test from "node:test"
import {createFrameLoop} from "./frames.mjs"

function browser() {
    globalThis.window = new EventTarget()
    globalThis.document = new EventTarget()
    const pending = new Map()
    let id = 0
    globalThis.requestAnimationFrame = callback => {
        pending.set(id, callback)
        return id++
    }
    globalThis.cancelAnimationFrame = id => pending.delete(id)
    function next() {
        assert.equal(pending.size, 1)
        const [key, callback] = pending.entries().next().value
        pending.delete(key)
        return callback
    }
    return {pending, next}
}

test("rounds timestamps before subtraction and ignores clock regressions", () => {
    const {next} = browser()
    const deltas = []
    const loop = createFrameLoop(delta => deltas.push(delta), assert.fail)
    loop.start()
    for (const time of [5.0000004, 5.0000006, 4, 5.000001, 21.666667]) next()(time)
    assert.deepEqual(deltas, [0, 1, 0, 0, 16666666])
    loop.stop()
})

test("short frames still reach the caller, including zero millisecond deltas", () => {
    const {next} = browser()
    const deltas = []
    const loop = createFrameLoop(delta => deltas.push(delta), assert.fail, 1)
    loop.start()
    for (const time of [20.1, 20.4, 20.7, 21.1, 21.5]) next()(time)
    assert.deepEqual(deltas, [0, 0, 1, 0, 1])
    loop.stop()
})

test("stop cancels pending work and a stale callback cannot join a new run", () => {
    const {pending, next} = browser()
    const deltas = []
    const loop = createFrameLoop(delta => deltas.push(delta), assert.fail, 1)
    loop.start()
    loop.start()
    next()(10)
    const stale = pending.values().next().value
    loop.stop()
    assert.equal(pending.size, 0)
    loop.start()
    stale(100)
    next()(200)
    loop.start()
    next()(203)
    assert.deepEqual(deltas, [0, 0, 3])
    loop.stop()
})

test("stopping or restarting inside onFrame leaves only the requested work", () => {
    const {pending, next} = browser()
    const deltas = []
    const loop = createFrameLoop(delta => {
        deltas.push(delta)
        loop.stop()
        if (deltas.length === 1) loop.start()
    }, assert.fail)
    loop.start()
    next()(10)
    next()(20)
    assert.deepEqual(deltas, [0, 0])
    assert.equal(pending.size, 0)
})

test("blur and hiding suspend even when idle and never resume automatically", () => {
    const {pending} = browser()
    let suspends = 0
    const loop = createFrameLoop(assert.fail, () => ++suspends)
    for (const running of [true, false]) {
        if (running) loop.start()
        window.dispatchEvent(new Event("blur"))
        window.dispatchEvent(new Event("focus"))
        assert.equal(pending.size, 0)
        if (running) loop.start()
        document.hidden = true
        document.dispatchEvent(new Event("visibilitychange"))
        loop.start()
        document.hidden = false
        document.dispatchEvent(new Event("visibilitychange"))
        assert.equal(pending.size, 0)
    }
    assert.equal(suspends, 4)
})
