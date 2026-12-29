import assert from "node:assert/strict"
import test from "node:test"
import {displayTimer} from "./display_timer.mjs"

function fakeGL() {
    const ext = {TIME_ELAPSED_EXT:1, QUERY_COUNTER_BITS_EXT:2, GPU_DISJOINT_EXT:3}
    return {
        QUERY_RESULT_AVAILABLE:4, QUERY_RESULT:5, CURRENT_QUERY:6,
        ext, bits:64, queries:[], current:null, disjoint:false, reads:0,
        getExtension(name) {
            assert.equal(name, "EXT_disjoint_timer_query_webgl2")
            return this.ext
        },
        getQuery(target, key) {
            assert.equal(target, ext.TIME_ELAPSED_EXT)
            if (key === this.CURRENT_QUERY) return this.current
            assert.equal(key, ext.QUERY_COUNTER_BITS_EXT)
            return this.bits
        },
        createQuery() {
            const query = {}
            this.queries.push(query)
            return query
        },
        beginQuery(target, query) {
            assert.equal(target, ext.TIME_ELAPSED_EXT)
            assert.equal(this.current, null)
            assert.ok(!query.deleted)
            this.current = query
            query.ready = false
        },
        endQuery(target) {
            assert.equal(target, ext.TIME_ELAPSED_EXT)
            assert.ok(this.current)
            this.current = null
        },
        getQueryParameter(query, key) {
            assert.notEqual(query, this.current)
            assert.ok(!query.deleted)
            if (key === this.QUERY_RESULT_AVAILABLE) return query.ready
            assert.equal(key, this.QUERY_RESULT)
            assert.ok(query.ready, "read a pending result")
            this.reads++
            return query.ns
        },
        getParameter(key) {
            assert.equal(key, ext.GPU_DISJOINT_EXT)
            const value = this.disjoint
            this.disjoint = false
            return value
        },
        deleteQuery(query) {
            assert.notEqual(query, this.current)
            assert.ok(!query.deleted)
            query.deleted = true
        },
    }
}

function timed(gl) {
    let time = 0
    return displayTimer(gl, 0, () => time += 5)
}

function submit(timer, gl) {
    timer.poll()
    timer.begin()
    const query = gl.current
    timer.end()
    return query
}

test("ignore a duration longer than the available time, allowing for clock rounding", () => {
    const gl = fakeGL()
    let time = 0
    const timer = displayTimer(gl, 8, () => time)
    const first = submit(timer,gl)
    const second = submit(timer,gl)
    time = 2
    Object.assign(first, {ready:true, ns:2500000})
    Object.assign(second, {ready:true, ns:5500000})
    assert.deepEqual(timer.finish(), [2.5, null])
})

test("unavailable timers preserve each frame", () => {
    for (const options of [{ext:null}, {bits:0}, {createQuery:() => null}]) {
        const gl = Object.assign(fakeGL(), options)
        const timer = timed(gl)
        submit(timer, gl)
        submit(timer, gl)
        assert.deepEqual(timer.finish(), [null, null])
        assert.equal(gl.queries.length, 0)
    }
})

test("delayed results retain frame order and finish leaves pending frames unknown", () => {
    const gl = fakeGL(), timer = timed(gl)
    const first = submit(timer, gl)
    const second = submit(timer, gl)
    Object.assign(second, {ready:true, ns:0})
    submit(timer, gl)
    assert.equal(gl.reads, 1)
    Object.assign(first, {ready:true, ns:1250000})
    assert.deepEqual(timer.finish(), [1.25, 0, null])
    assert.equal(gl.reads, 2)
    assert.ok(gl.queries.every(q => q.deleted))
})

test("saturation skips frames until a query becomes available", () => {
    const gl = fakeGL(), timer = timed(gl)
    const first = submit(timer, gl)
    const pending = new Set([first])
    for (let i = 1; i < 100; i++) {
        const query = submit(timer, gl)
        if (!query) continue
        assert.ok(!pending.has(query))
        pending.add(query)
    }
    assert.ok(gl.queries.length <= 8)
    assert.equal(gl.reads, 0)
    Object.assign(first, {ready:true, ns:2000000})
    assert.equal(submit(timer, gl), first)
    Object.assign(first, {ready:true, ns:3000000})
    assert.deepEqual(timer.finish(), [2, ...Array(99).fill(null), 3])
    assert.ok(gl.queries.every(q => q.deleted))
})

test("disjoint invalidates prior and outstanding samples, including at finish", () => {
    const gl = fakeGL(), timer = timed(gl)
    Object.assign(submit(timer, gl), {ready:true, ns:1000000})
    const pending = submit(timer, gl)
    assert.equal(gl.reads, 1)
    gl.disjoint = true
    timer.poll()
    Object.assign(pending, {ready:true, ns:2000000})
    Object.assign(submit(timer, gl), {ready:true, ns:3000000})
    assert.deepEqual(timer.finish(), [null, null, 3])

    const next = timed(gl)
    Object.assign(submit(next, gl), {ready:true, ns:1000000})
    gl.disjoint = true
    assert.deepEqual(next.finish(), [null])
})

test("invalid results and rejected submissions cannot supply a time", () => {
    const gl = fakeGL(), timer = timed(gl)
    for (const ns of [null, NaN, -1, Infinity, 1000000]) {
        Object.assign(submit(timer, gl), {ready:true, ns})
    }
    gl.beginQuery = () => {}
    submit(timer, gl)
    assert.deepEqual(timer.finish(), [null, null, null, null, 1, null])
})
