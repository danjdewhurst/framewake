// node tape_test.mjs rush.wasm [trials]
import assert from "node:assert/strict"
import {createHash} from "node:crypto"
import {readFileSync} from "node:fs"
import {crc32} from "node:zlib"

const api = new WebAssembly.Instance(new WebAssembly.Module(readFileSync(process.argv[2]))).exports
api.__wasm_call_ctors()
const capacity = api.rush_max_bytes()
assert.equal(capacity, 864032)
const ptr = api.blood_alloc(capacity, 16) >>> 0
assert.ok(ptr)

// Wasm calls can grow memory. Keep only copies across calls.
function bytes(length) {
    return Buffer.from(api.memory.buffer, ptr, length)
}

function pose(id) {
    assert.equal(api.rush_read(id, ptr, 30), 1)
    return Array.from(new Int32Array(api.memory.buffer, ptr, 30))
}

function compare(id, expected) {
    bytes(60).fill(42)
    assert.equal(api.rush_compare(id, ptr, 14), 1)
    assert.deepEqual(Array.from(new Int32Array(api.memory.buffer, ptr, 14)), expected)
    assert.equal(bytes(60).readUInt32LE(56), 0x2a2a2a2a)
}

function rejectComparison(id, count) {
    bytes(60).fill(42)
    assert.equal(api.rush_compare(id, ptr, count), 0)
    assert.deepEqual(bytes(60), Buffer.alloc(60, 42))
}

function fixture(original, trial) {
    const tape = Buffer.alloc(32 + 24 * (original.length + trial.length))
    tape.write("FWRU")
    let offset = 4
    for (const word of [1, 1, 60, 1, original.length, trial.length]) {
        offset = tape.writeUInt32LE(word, offset)
    }
    for (const command of [...original, ...trial]) {
        for (const word of command) offset = tape.writeInt32LE(word, offset)
    }
    tape.writeUInt32LE(crc32(tape.subarray(0, offset)), offset)
    return tape
}

function retune(id, source, tick, field, value, expected) {
    bytes(expected.length).fill(42)
    assert.equal(api.rush_retune(id, source, tick, field, value, ptr, expected.length), expected.length)
    assert.deepEqual(bytes(expected.length), expected)
}

function rejectRetune(id, source, tick, field, value, length = capacity) {
    bytes(capacity).fill(42)
    assert.equal(api.rush_retune(id, source, tick, field, value, ptr, length), 0)
    assert.deepEqual(bytes(capacity), Buffer.alloc(capacity, 42))
}

function futures(id) {
    const frames = []
    for (const seek of [api.rush_watch, api.rush_scrub]) {
        for (const tick of [119, 120, 121]) {
            assert.equal(seek(id, tick), 1)
            frames.push(pose(id))
        }
    }
    assert.equal(api.rush_scrub(id, -1), 1)
    return frames
}

function noTuning(id, source, tick, length=2) {
    bytes(12).fill(42)
    assert.equal(api.rush_tuning(id,source,tick,ptr,length), 0)
    assert.deepEqual(bytes(12), Buffer.alloc(12,42))
}

const source = api.rush_open()
assert.ok(source)
rejectComparison(source, 14)
const original = Array.from({length: 124}, (_, t) => [1, -128, 32, t % 3, 500 + t, 20 + t % 5])
const fork = [32, 32768, -32768, 2, 1400, 50]
const trial = [...original.slice(0, 119), fork, [4, -37, 71, 1, 900, 17]]
assert.equal(api.rush_elapsed(source, 3_000_000_000n), 180)
for (const command of original) assert.ok(api.rush_step(source, ...command) >= 0)
noTuning(source, 1, 0)
assert.equal(api.rush_branch(source, 119), 1)
assert.equal(api.rush_elapsed(source, 50_000_000n), 122)
for (const command of [...trial.slice(119), fork]) assert.ok(api.rush_step(source, ...command) >= 0)
// The discarded command still occupies storage until the next append.
assert.equal(api.rush_branch(source, 121), 1)
const live = pose(source)
const frames = futures(source)
assert.notDeepEqual(frames[1], frames[4])
assert.equal(api.rush_elapsed(source, 25_000_000n), 122)
assert.equal(api.rush_watch(source, 119), 1)
const preview = pose(source)
for (const [lane, commands] of [original, trial].entries()) {
    for (const [tick, command] of commands.entries()) {
        assert.equal(api.rush_tuning(source,lane,tick,ptr,2), 1)
        assert.deepEqual(Array.from(new Int32Array(api.memory.buffer,ptr,2)), command.slice(4))
    }
    noTuning(source, lane, commands.length)
}
noTuning(0n, 0, 0)
noTuning(source, 2, 0)
noTuning(source, 0, -1)
noTuning(source, 0, 0, 1)
noTuning(source, 0, 0, 3)
assert.deepEqual(pose(source), preview)
const tape = fixture(original, trial)

// Select the shortened retry even while watching the original.
const slower = fixture(trial, trial.map((c, t) => t < 117 ? c : c.with(4, 400)))
for (const args of [
    [-1, 0, 0, 850], [2, 0, 0, 850], [0, -1, 0, 850],
    [0, original.length, 0, 850], [1, trial.length, 0, 850],
    [0, 0, -1, 850], [0, 0, 2, 25],
    [0, 0, 0, 399], [0, 0, 0, 1401], [0, 0, 1, 9], [0, 0, 1, 51],
    [1, 117, 0, 400, slower.length - 1],
]) rejectRetune(source, ...args)
assert.deepEqual(pose(source), preview)
retune(source, 1, 117, 0, 400, slower)
assert.deepEqual(pose(source), preview)
retune(source, 0, 0, 0, 1400, fixture(original, original.map(c => c.with(4, 1400))))
assert.deepEqual(pose(source), preview)
assert.equal(api.rush_audio_tick(source), 122.5)
assert.deepEqual(futures(source), frames)
assert.deepEqual(pose(source), live)
assert.equal(api.rush_watch(source, 119), 1)

bytes(tape.length).fill(42)
assert.equal(api.rush_save(source, ptr, tape.length - 1), 0)
assert.deepEqual(bytes(tape.length), Buffer.alloc(tape.length, 42))
assert.equal(api.rush_save(source, ptr, tape.length), tape.length)
assert.deepEqual(bytes(tape.length), tape)
assert.deepEqual(pose(source), preview)

const id = api.rush_open()
assert.ok(id && id !== source)
assert.equal(api.rush_elapsed(id, 25_000_000n), 1)
assert.equal(api.rush_watch(id, 0), 1)
bytes(tape.length).set(tape)
assert.equal(api.rush_load(id, ptr, tape.length), 1)
assert.deepEqual(pose(id), live)
assert.equal(api.rush_audio_tick(id), 121)
assert.deepEqual(futures(id), frames)

// Use different histories so a partial replacement is visible even at the checkpoint.
const invalid = fixture(trial, [...original, [0, 0, 0, 0, 850, 51]])
assert.equal(api.rush_elapsed(id, 25_000_000n), 122)
for (const bad of [invalid, tape.subarray(0, -1)]) {
    assert.equal(api.rush_watch(id, 119), 1)
    bytes(bad.length).set(bad)
    assert.equal(api.rush_load(id, ptr, bad.length), 0)
    assert.deepEqual(pose(id), preview)
    assert.equal(api.rush_audio_tick(id), 122.5)
    assert.deepEqual(futures(id), frames)
    assert.deepEqual(pose(id), live)
}
assert.equal(api.rush_watch(source, -1), 1)
for (const desk of [source, id]) assert.ok(api.rush_step(desk, ...fork) >= 0)
assert.deepEqual(pose(id), pose(source))
api.rush_drop(id)
rejectComparison(id, 14)
rejectRetune(id, 0, 0, 0, 850)
assert.equal(api.rush_save(id, ptr, capacity), 0)
assert.equal(api.rush_load(id, ptr, tape.length), 0)
api.rush_drop(source)

const desk = api.rush_open()
assert.ok(desk)
const idle = [0, 0, 0, 0, 850, 25]
// A stronger shotgun blast cancels the strike on the final recorded tick.
const shot = [...Array(120).fill(idle), [32, 0, 0, 1, 850, 25]]
assert.equal(api.rush_elapsed(desk, 2_025_000_000n), 121)
for (const command of shot) assert.ok(api.rush_step(desk, ...command) >= 0)
noTuning(id, 0, 0)
rejectRetune(desk, 1, 0, 1, 50)
const blast = fixture(shot, [...shot.slice(0, 120), [32, 0, 0, 1, 850, 50]])
retune(desk, 0, 120, 1, 50, blast)
assert.equal(api.rush_open_replay(ptr, blast.length-1), 0n)
const replay = api.rush_open_replay(ptr, blast.length)
assert.ok(replay && replay !== desk)
assert.equal(api.rush_clip(replay, 0, ptr, capacity/2), 0)
compare(replay, [121, 0, 0, 120, 121, 121, 1, 121, 75, 100, 121, 0, 100, 32])
api.rush_drop(replay)
rejectComparison(desk, 14)
assert.equal(api.rush_audio_tick(desk), 121.5)

const death = Array(409).fill(idle)
// Reproduce the exact foundry-retry.fwru published with Blood Rush 0.2.
const rail = Array(409).fill(idle)
rail[229] = [32, 0, 0, 2, 850, 25]
rail.fill([0, 0, 0, 2, 850, 25], 230)
const sample = fixture(death, rail)
assert.equal(createHash("sha256").update(sample).digest("hex"),
    "b4e79291234cb3a31504718f26983b1c1671d500c9932f50b00a4a95b9a58589")
bytes(sample.length).set(sample)
assert.equal(api.rush_load(desk, ptr, sample.length), 1)
compare(desk, [409, 0, 0, 229, 230, 409, 180, 313, 25, 50, 230, 0, 100, 9])

// With a weaker rail shot the drone survives and kills the player at 409.
const extended = [...rail, idle]
assert.equal(api.rush_elapsed(desk, 20_000_000n), 410)
assert.ok(api.rush_step(desk, ...idle) >= 0)
const weaker = fixture(extended, rail.map((c, t) => t < 229 ? c : c.with(5, 10)))
retune(desk, 1, 229, 1, 10, weaker)

// Change the speed and damage settings as well on the firing tick.
const retry = death.slice()
retry[229] = [32, 0, 0, 2, 1400, 50]
const tuned = fixture(death, retry)
bytes(tuned.length).set(tuned)
assert.equal(api.rush_load(desk, ptr, tuned.length), 1)
assert.equal(api.rush_elapsed(desk, 25_000_000n), 410)
const end = pose(desk)
assert.equal(api.rush_watch(desk, 119), 1)
const watched = pose(desk)
rejectComparison(desk, 13)
rejectComparison(desk, 15)
const differences = [409, 0, 0, 229, 230, 409, 180, 313, 25, 50, 230, 0, 100, 57]
const warmed = api.memory.buffer.byteLength
for (let i = 0; i < 16; i++) compare(desk, differences)
assert.equal(api.memory.buffer.byteLength, warmed)
assert.deepEqual(pose(desk), watched)
assert.equal(api.rush_watch(desk, -1), 1)
assert.deepEqual(pose(desk), end)
assert.equal(api.rush_audio_tick(desk), 410.5)
assert.equal(api.rush_save(desk, ptr, capacity), tuned.length)
assert.deepEqual(bytes(tuned.length), tuned)

// Rewind past the shot. Its discarded command and effects must disappear.
assert.equal(api.rush_branch(desk, 229), 1)
compare(desk, [229, 180, 0, -1, -1, -1, 0, -1, -1, -1, -1, -1, -1, 0])
assert.equal(api.rush_branch(desk, 0), 1)
compare(desk, [0, 409, 0, -1, -1, -1, 0, -1, -1, -1, -1, -1, -1, 0])

// Both look commands clamp to the same angle. Only the unmatched tail turns.
const clamped = fixture([[0, 0, 15000, 0, 850, 25]], [[0, 0, 15001, 0, 850, 25], fork])
bytes(clamped.length).set(clamped)
assert.equal(api.rush_load(desk, ptr, clamped.length), 1)
compare(desk, [1, 0, 1, 0, -1, -1, 0, -1, -1, -1, -1, -1, -1, 4])
api.rush_drop(desk)

// The full five-minute run can be reopened even when the retry is also full.
const long = api.rush_open()
assert.ok(long)
assert.equal(api.rush_elapsed(long, 300_000_000_000n), 18000)
for (let t = 0; t < 18000; t++) assert.ok(api.rush_step(long, 1, 1024, 0, 0, 850, 25) >= 0)
assert.equal(api.rush_branch(long, 17999), 1)
assert.equal(api.rush_elapsed(long, 20_000_000n), 18000)
assert.ok(api.rush_step(long, ...fork) >= 0)
const finish = pose(long)
assert.equal(api.rush_save(long, ptr, capacity), capacity)
const maximum = Buffer.from(bytes(capacity))
assert.equal(api.rush_branch(long, 0), 1)
assert.equal(api.rush_load(long, ptr, capacity), 1)
const fullMemory = api.memory.buffer.byteLength
compare(long, [18000, 0, 0, 17999, 18000, 18000, 1, -1, -1, -1, -1, -1, -1, 63])
assert.equal(api.memory.buffer.byteLength, fullMemory)
assert.deepEqual(pose(long), finish)
assert.equal(api.rush_save(long, ptr, capacity), capacity)
assert.deepEqual(bytes(capacity), maximum)
// An unchanged edit still produces two complete timelines.
const run = Array(18000).fill([1, 1024, 0, 0, 850, 25])
const unchanged = fixture(run, run)
retune(long, 0, 0, 0, 850, unchanged)
const pair = api.rush_open_replay(ptr, capacity)
assert.ok(pair)
api.rush_drop(long)
assert.equal(api.rush_save(pair, ptr, capacity), capacity)
assert.deepEqual(bytes(capacity), unchanged)
api.rush_drop(pair)
api.blood_free(ptr, capacity)

if (process.argv[3]) {
    const {checkTrials} = await import("./trials_test.mjs")
    checkTrials(process.argv[3], {
        sample, tape, slower, maximum, unchanged, longer: fixture(death, extended), weaker
    })
}
