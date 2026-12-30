// node tape_test.mjs rush.wasm
import assert from "node:assert/strict"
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

const source = api.rush_open()
assert.ok(source)
const original = Array.from({length: 124}, (_, t) => [1, -128, 32, t % 3, 500 + t, 20 + t % 5])
const fork = [32, 32768, -32768, 2, 1400, 50]
const trial = [...original.slice(0, 119), fork, [4, -37, 71, 1, 900, 17]]
assert.equal(api.rush_elapsed(source, 3_000_000_000n), 180)
for (const command of original) assert.ok(api.rush_step(source, ...command) >= 0)
assert.equal(api.rush_branch(source, 119), 1)
assert.equal(api.rush_elapsed(source, 50_000_000n), 122)
for (const command of [...trial.slice(119), fork]) assert.ok(api.rush_step(source, ...command) >= 0)
// The discarded command still occupies storage until the next append.
assert.equal(api.rush_branch(source, 121), 1)
const live = pose(source)
const frames = futures(source)
assert.notDeepEqual(frames[1], frames[4])
assert.equal(api.rush_watch(source, 119), 1)
const preview = pose(source)
const tape = fixture(original, trial)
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
assert.equal(api.rush_elapsed(source, 25_000_000n), 122)
for (const desk of [source, id]) assert.ok(api.rush_step(desk, ...fork) >= 0)
assert.deepEqual(pose(id), pose(source))
api.rush_drop(id)
assert.equal(api.rush_save(id, ptr, capacity), 0)
assert.equal(api.rush_load(id, ptr, tape.length), 0)
api.rush_drop(source)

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
assert.deepEqual(pose(long), finish)
assert.equal(api.rush_save(long, ptr, capacity), capacity)
assert.deepEqual(bytes(capacity), maximum)
api.rush_drop(long)
api.blood_free(ptr, capacity)
