// node replay_test.mjs path/to/rush.wasm
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"

const module = new WebAssembly.Module(readFileSync(process.argv[2]))
assert.deepEqual(WebAssembly.Module.imports(module), [])
const api = new WebAssembly.Instance(module).exports
api.__wasm_call_ctors()
const size = api.rush_steel_bytes()
assert.equal(size,256*256*4)
const surface = api.blood_alloc(size*2,16) >>> 0
assert.ok(surface)
new Uint8Array(api.memory.buffer,surface,size*2).fill(42)
assert.equal(api.rush_steel(surface,size,surface+size,size-1),0)
assert.ok(new Uint8Array(api.memory.buffer,surface,size*2).every(x=>x===42))
assert.equal(api.rush_steel(surface,size,surface+size,size),1)
const tile = new Uint8Array(api.memory.buffer,surface,size*2).slice()
assert.equal(api.rush_steel(surface,size,surface+size,size),1)
assert.deepEqual(new Uint8Array(api.memory.buffer,surface,size*2),tile)
assert.ok(tile.some((x,i)=>i<size && i%4===2 && x<135))
assert.ok(tile.every((x,i)=>i<size || i%4!==3 || x===255))

const samples = 18 * 1600
const ptr = api.blood_alloc(samples * 2, 16) >>> 0
assert.ok(ptr)
const fields = `tick hp score kills weapon cooldown fired hit hurt speed damage x y z turn look
    botHp botX botY botZ warning cues branched originalEnd activeEnd preview finished limit originalHp recovery`.split(/\s+/)

function read(id) {
    assert.equal(api.rush_read(id, ptr, fields.length), 1)
    const words = new Int32Array(api.memory.buffer, ptr, fields.length)
    return Object.fromEntries(fields.map((name, i) => [name, words[i]]))
}

function clips(id) {
    const gains = new Float32Array(api.memory.buffer, ptr, 2)
    gains.fill(-1)
    for (const index of [-1, 8]) {
        assert.equal(api.rush_clip(id, index, ptr, samples), 0)
        assert.equal(api.rush_route(id, index, ptr, 2), 0)
    }
    assert.equal(api.rush_route(id, 7, ptr, 1), 0)
    assert.deepEqual([...gains],[-1,-1])
    const starts = new Set()
    for (const [index, ticks] of [7, 14, 17, 4, 18, 12, 10, 16].entries()) {
        const size = ticks * 1600
        assert.equal(api.rush_clip(id, index, ptr, size - 1), 0)
        assert.equal(api.rush_clip(id, index, ptr, samples), size)
        const pcm = new Int16Array(api.memory.buffer, ptr, size)
        assert.equal(pcm[0], 0)
        assert.equal(pcm.at(-1), 0)
        const peak = [0, 0]
        for (let i = 0; i < size; i++) peak[i % 2] = Math.max(peak[i % 2], Math.abs(pcm[i]))
        assert.ok(Math.min(...peak) > 0)
        assert.equal(peak[1], peak[0])
        starts.add(pcm.slice(0, 1600).join())
    }
    assert.equal(starts.size, 8)
}

const idle = [0, 0, 0, 0, 850, 25]
function controls(t) {
    // Approach, jump, wound the drone twice, fire wide and aim back at it.
    const buttons = t < 12 ? (t === 2 ? 17 : 1) : [60, 100, 150].includes(t) ? 32 : 0
    const turn = t === 150 ? 16384 : t === 151 ? -16384 : 0
    return [buttons, turn, turn / 2, t < 100 ? 0 : t < 150 ? 1 : 2, 400 + t, 10 + t % 5]
}

function step(id, command) {
    const flags = api.rush_step(id, ...command)
    assert.ok(flags >= 0)
    const pose = read(id)
    assert.equal(pose.cues, flags)
    assert.deepEqual([pose.weapon, pose.speed, pose.damage], command.slice(3))
    return pose
}

function record(id, schedule) {
    const poses = [read(id)]
    let ns = 0n
    for (const delta of schedule) {
        ns += delta
        const due = api.rush_elapsed(id, delta)
        assert.equal(due, Number(ns * 60n / 1_000_000_000n))
        while (poses.length <= due) {
            const pose = step(id, controls(poses.length - 1))
            assert.equal(pose.tick, poses.length)
            assert.deepEqual([pose.branched, pose.preview, pose.originalEnd, pose.activeEnd, pose.originalHp],
                [0, 0, pose.tick, pose.tick, pose.hp])
            poses.push(pose)
        }
        assert.equal(api.rush_step(id, ...idle), -1)
    }
    assert.equal(poses.length, 410)
    assert.ok(poses[3].y > 0 && poses[3].x > poses[0].x)
    assert.equal(poses[151].turn, 16384)
    assert.equal(poses[151].look, 8192)
    assert.deepEqual(poses.filter(p => p.cues).map(p => [p.tick, p.cues]), [
        [3, 64], [61, 1 | 8], [79, 128], [101, 2 | 8], [121, 32], [151, 4],
        [175, 128], [217, 32], [271, 128], [313, 32], [367, 128], [409, 32],
    ])
    assert.equal(poses[79].warning, 42)
    assert.equal(poses[229].botHp, 45)
    assert.equal(poses[229].cooldown, 0)
    assert.equal(poses[408].hp, 25)
    assert.equal(poses[409].hp, 0)
    assert.equal(poses[409].finished, 1)
    assert.equal(api.rush_elapsed(id, 1_000_000_000n), -1)
    return poses
}

function watchOriginal(id, poses) {
    const live = read(id)
    const end = poses.at(-1)
    for (const pose of poses) {
        assert.equal(api.rush_watch(id, pose.tick), 1)
        assert.deepEqual(read(id), {...pose, preview: 1, branched: live.branched,
            activeEnd: live.tick, originalEnd: end.tick, originalHp: end.hp})
    }
    assert.equal(api.rush_watch(id, -1), 1)
    assert.deepEqual(read(id), live)
}

function retry(id, poses) {
    for (const at of [-1, 409, 410]) assert.equal(api.rush_branch(id, at), 0)
    assert.deepEqual(read(id), poses[409])
    assert.equal(api.rush_branch(id, 229), 1)
    const trial = poses.slice(0, 230).map(p => ({...p, branched: 1, originalEnd: 409, originalHp: 0}))
    assert.deepEqual(read(id), trial[229])
    // Stamp the shot before the clock makes another tick available.
    const target = api.rush_elapsed(id, 16_666_666n)
    assert.equal(target, 229)
    assert.equal(api.rush_step(id, ...idle), -1)
    assert.equal(api.rush_elapsed(id, 1n), target + 1)
    assert.equal(api.rush_watch(id, 79), 1)
    const preview = read(id)
    for (const at of [-2, 410]) assert.equal(api.rush_watch(id, at), 0)
    assert.equal(api.rush_elapsed(id, 1_000_000_000n), -1)
    assert.equal(api.rush_step(id, ...idle), -1)
    assert.equal(api.rush_branch(id, 0), 0)
    assert.deepEqual(read(id), preview)
    assert.equal(api.rush_watch(id, -1), 1)
    for (const [i, bad] of [64, -32769, 32769, 3, 399, 51].entries()) {
        const invalid = [...idle]
        invalid[i] = bad
        assert.equal(api.rush_step(id, ...invalid), -1)
        assert.deepEqual(read(id), trial[229])
    }
    assert.equal(api.rush_elapsed(id, 0n), target + 1)
    assert.equal(read(id).tick, target)
    const shot = step(id, [32, 0, 0, 2, 1400, 50])
    assert.deepEqual([shot.tick, shot.cues, shot.botHp, shot.score, shot.kills, shot.cooldown,
        shot.fired, shot.hit], [230, 4 | 8 | 16, 0, 100, 1, 56, 5, 8])
    trial.push(shot)
    assert.equal(api.rush_step(id, ...idle), -1)
    assert.equal(api.rush_elapsed(id, 2_983_333_333n), 409)
    while (trial.length <= 409) trial.push(step(id, idle))
    assert.equal(trial[409].hp, 50)
    assert.equal(trial[409].finished, 0)
    assert.equal(api.rush_elapsed(id, 300_000_000_000n), 18000)
    watchOriginal(id, poses)
    for (const t of [409, 230, 229, 0]) {
        assert.equal(api.rush_scrub(id,t),1)
        assert.deepEqual(read(id),{...trial[t], activeEnd:409, preview:1})
        assert.equal(api.rush_scrub(id,410),0)
        assert.equal(api.rush_scrub(id,-1),1)
        assert.deepEqual(read(id),trial[409])
    }
    assert.equal(api.rush_elapsed(id, 0n), 18000)

    // Watch selects the original. Rewind the active trial backwards to visit every prefix.
    for (let t = 409; t >= 0; t--) {
        assert.equal(api.rush_branch(id, t), 1)
        assert.deepEqual(read(id), trial[t])
        assert.equal(api.rush_elapsed(id, 0n), t)
        assert.equal(api.rush_branch(id, t + 1), 0)
    }
    watchOriginal(id, poses)
}

function survive() {
    const id = api.rush_open()
    assert.ok(id)
    // Running in a circle dodges each strike. Visit a checkpoint near
    // capacity and try a different last shot without erasing the finish.
    const circle = [1, 1024, 0, 0, 850, 25]
    assert.equal(api.rush_elapsed(id, 301_000_000_000n), 18000)
    const poses = []
    for (let t = 1; t <= 18000; t++) {
        assert.ok(api.rush_step(id, ...circle) >= 0)
        if (Math.abs(17880 - t) <= 1 || t >= 17999) poses.push(read(id))
    }
    const end = poses.at(-1)
    assert.deepEqual([end.tick, end.hp, end.finished, end.cues], [18000, 100, 1, 0])
    assert.equal(api.rush_branch(id, 18000), 0)
    assert.equal(api.rush_branch(id, 17999), 1)
    assert.equal(api.rush_elapsed(id, 20_000_000n), 18000)
    assert.equal(api.rush_step(id, 64, ...circle.slice(1)), -1)
    const trial = step(id, [32, 0, 0, 2, 1400, 50])
    assert.deepEqual([trial.tick, trial.finished, trial.cues], [18000, 1, 4])
    assert.equal(api.rush_step(id, ...circle), -1)
    watchOriginal(id, poses)
    api.rush_drop(id)
}

const first = api.rush_open(), second = api.rush_open()
assert.ok(first && second && first !== second)
assert.equal(api.rush_read(first, ptr, fields.length - 1), 0)
clips(first)
const initial = read(second)
assert.equal(initial.limit, 18000)
const poses = record(first, [6_816_666_667n])
assert.deepEqual(read(second), initial)
watchOriginal(first, poses)
const warmed = api.memory.buffer.byteLength
const frames = Array(409).fill(16_666_667n)
assert.deepEqual(record(second, frames), poses)
retry(first, poses)
api.rush_drop(first)
assert.equal(api.rush_read(first, ptr, fields.length), 0)
assert.deepEqual(read(second), poses[409])
retry(second, poses)
assert.equal(api.memory.buffer.byteLength, warmed)
api.rush_drop(second)
survive()
api.blood_free(ptr, samples * 2)
console.log(`Blood Rush passed: death 409, fork 229, survival 18000, last shot 17999, ${warmed} Wasm bytes`)
