import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import test from "node:test"
import {runInNewContext} from "node:vm"

const source = path => readFileSync(new URL(path, import.meta.url), "utf8")
const timer = source("../gantry/bench/display_timer.mjs").replace("export function", "function")
const frames = source("./frames.mjs")
const stills = [1,2,43,44,52,53,108]
const ticks = Array.from({length:108}, (_,i)=>i+1)

function fixture({failAt, delay=0, enabled=true, disjoint=false}={}) {
    let clock = 0, active = null, destroyed = 0, polls = 0
    const live = new Set(), draws = [], reads = []
    const renderer = {destroy() { destroyed++ }}
    const info = {tick:0, cues:26}
    const states = []
    const arena = {
        info, elapsed() {},
        step() {
            const pose = expected.get(++info.tick)
            if (pose) [info.x,info.z,info.yaw,info.pitch,info.botHp] = pose
            states[info.tick] = {...info}
        },
        scrub(t) {
            assert.equal(active, null)
            clock += 11
            return Object.assign(info, states[t])
        },
        draw(target) {
            const t = info.tick
            if (target !== renderer) {
                assert.equal(active, null)
                clock += 13
                for (const gun of [false,true]) target.draw(new Float32Array(32).fill(t), 0, gun)
                return
            }
            assert.equal(destroyed, 0)
            draws.push(active ? t : -t)
            if (active && t === failAt) throw Error("Draw failed at "+t)
            clock += 2
            if (active) active.ns += 3e6 + t*1000
        }
    }
    const gl = {
        CURRENT_QUERY:1, QUERY_RESULT_AVAILABLE:2, QUERY_RESULT:3, NO_ERROR:0,
        getExtension: name => enabled && name === "EXT_disjoint_timer_query_webgl2" ? {TIME_ELAPSED_EXT:4, QUERY_COUNTER_BITS_EXT:5} : null,
        getParameter: () => disjoint && polls > 0,
        getQuery: (_,key) => key === gl.CURRENT_QUERY ? active : 64,
        createQuery() {
            const q = {}
            live.add(q)
            return q
        },
        beginQuery(_,q) { active = q; q.ns = 0; q.ready = info.tick === 108 ? delay : 0 },
        endQuery() { active = null },
        getQueryParameter(q,key) {
            if (key === gl.QUERY_RESULT_AVAILABLE) return polls >= q.ready
            assert.ok(polls >= q.ready)
            return q.ns
        },
        deleteQuery(q) { assert.ok(live.delete(q)) },
        readPixels() {
            assert.equal(active, null)
            reads.push(info.tick)
            clock += 7
        },
        isContextLost: () => false, getError: () => 0
    }
    const canvas = {
        width:16, height:9, getContext: () => gl,
        toDataURL() {
            assert.equal(active, null)
            clock += 17
            return "data:image/png,"+info.tick
        }
    }
    const window = {}
    // Reuse the path's pose fixtures. This test concerns timing, not movement.
    const expected = runInNewContext([timer,frames,"expected"].join("\n"), {
        window, document:{querySelector:()=>canvas}, performance:{now:()=>clock},
        requestAnimationFrame: callback => callback(clock += 16),
        setTimeout(callback,ms) { assert.ok(++polls <= 8); clock += ms; callback() },
        loadArena:()=>arena, createRenderer:()=>renderer
    })
    return {draws, reads, polls:()=>polls, capture:(measure=true)=>window.captureFrames({}, measure), checkDisposed() {
        assert.equal(active, null)
        assert.equal(live.size, 0)
        assert.equal(destroyed, 1)
    }}
}

for (const schedule of [ticks,stills]) {
    test(`capture times only the ${schedule.length} replay draws and keeps samples in order`, async () => {
        const f = fixture()
        const result = await f.capture(schedule === ticks)
        f.checkDisposed()
        const warmup = [...stills,...stills]
        // Negative ticks mark unqueried draws for warmup and PNG capture.
        assert.deepEqual(f.draws, [...warmup.map(t=>-t), ...schedule, ...stills.map(t=>-t)])
        assert.deepEqual(f.reads, [...warmup,...schedule])
        assert.equal(result.queries.available, true)
        assert.equal(result.queries.issued, schedule.length)
        assert.deepEqual([...result.frames], schedule)
        assert.deepEqual([...result.submit], schedule.map(()=>2))
        assert.deepEqual([...result.wait], schedule.map(()=>7))
        assert.deepEqual([...result.gpu], schedule.map(t=>(3000+t)/1000))
        assert.deepEqual(Object.values(result.captures), stills.map(String))
        assert.deepEqual(Array.from(result.cameras, h=>h[0]), ticks.flatMap(t=>[t,t]))
    })
}

test("a failed timed draw closes the active query and releases the renderer", async () => {
    const f = fixture({failAt:3})
    await assert.rejects(f.capture(), /Draw failed at 3/)
    f.checkDisposed()
})

test("late, missing and disjoint query results retain their positions", async () => {
    for (const delay of [3,Infinity]) {
        const f = fixture({delay})
        const result = await f.capture()
        f.checkDisposed()
        assert.equal(f.polls(), Math.min(8,delay))
        assert.equal(result.gpu.length, 108)
        assert.equal(result.gpu[106], 3.107)
        assert.equal(result.gpu[107], delay === 3 ? 3.108 : null)
    }
    for (const enabled of [true,false]) {
        const f = fixture({enabled,disjoint:true})
        const result = await f.capture()
        f.checkDisposed()
        assert.equal(result.queries.available, enabled)
        assert.equal(result.queries.issued, enabled ? 108 : 0)
        assert.deepEqual([...result.gpu], ticks.map(()=>null))
        assert.deepEqual([...result.submit], ticks.map(()=>2))
    }
})
