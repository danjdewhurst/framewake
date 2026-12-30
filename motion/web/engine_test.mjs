import assert from "node:assert/strict"
import {execFileSync} from "node:child_process"
import {mkdtempSync, readFileSync, rmSync, writeFileSync} from "node:fs"
import {tmpdir} from "node:os"
import {join, resolve} from "node:path"
import {fileURLToPath} from "node:url"
import {createMotion} from "./engine.mjs"

const target = fileURLToPath(new URL("../../target/", import.meta.url))
const binary = resolve(process.argv[2] ?? join(target, "motion"))
const wasm = readFileSync(join(target, "motion.wasm"))
const {open, retry, retime, setInput, truncate, compare, comparePair} = await createMotion(wasm)
const root = mkdtempSync(join(tmpdir(), "motion-"))

function run(...args) {
    return execFileSync(binary, args.map(String), {cwd: root, encoding: "utf8", timeout: 5000})
}

function load(name) {
    return readFileSync(join(root, name))
}

async function checkBridge(bytes, ticks) {
    // Existing readers reserve only the five trace words per input.
    const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
    api.__wasm_call_ctors()
    const words = 2 + ticks * 5
    const capacity = Math.max(4 * words, bytes.length)
    const out = api.blood_alloc(capacity + bytes.length, 16)
    assert.ok(out)
    const input = out + capacity
    new Uint8Array(api.memory.buffer, input, bytes.length).set(bytes)
    assert.equal(api.motion_check(input, bytes.length, out, words), 1)
    const legacy = new DataView(api.memory.buffer, out, 4 * words)
    const word = i => legacy.getInt32(4 * i, true)
    assert.deepEqual([word(0), word(1)], [20, 0])
    assert.deepEqual(Array.from({length: 5}, (_, i) => word(2 + 12 * 5 + i)), [0, 0, 2, 2, 0])
    // Bypass the JS range checks and test publication at the Wasm boundary.
    const result = () => new Uint8Array(api.memory.buffer, out, bytes.length)
    result().fill(99)
    const set = (tick, mask, size = bytes.length) => api.motion_set(input, bytes.length, tick, mask, out, size)
    const trim = (boundary, size = bytes.length) => api.motion_truncate(input, bytes.length, boundary, out, size)
    for (const mask of [8, 256, 0xffffffff]) assert.equal(set(0, mask), -1)
    assert.equal(set(ticks + 1, 0), -1)
    assert.equal(trim(ticks + 1), -1)
    assert.equal(set(0, 0, bytes.length - 1), -1)
    assert.equal(trim(ticks, bytes.length - 1), -1)
    assert.deepEqual(new Uint8Array(api.memory.buffer, input, bytes.length), bytes)
    new Uint8Array(api.memory.buffer, input, bytes.length)[bytes.length - 25] ^= 1
    assert.equal(set(0, 0), -1)
    assert.equal(trim(0), -1)
    assert.deepEqual(result(), new Uint8Array(bytes.length).fill(99))
}

function inspect(name, report) {
    const {bytes, poses, timings, ...metadata} = report
    assert.equal(bytes.constructor, Uint8Array)
    assert.deepEqual(bytes, new Uint8Array(load(name)))
    assert.equal(poses.length, metadata.ticks + 1)
    for (const [i, pose] of poses.entries()) {
        assert.deepEqual({...metadata, ...pose}, JSON.parse(run("--inspect", name, i)))
    }
    const misses = new Map()
    for (const {boundary, next} of poses) {
        if (!next?.input.jump) continue
        const {result} = JSON.parse(run("--jump", name, boundary))
        if (result === "expired" || result === "replaced")
            misses.set(boundary, JSON.parse(run("--jump-options", name, boundary)))
    }
    assert.deepEqual(timings, misses)
    assert.deepEqual(structuredClone(report), report)
}

try {
    run("--record", "original")
    const input = load("original")
    const original = open(input)
    input.fill(0)
    inspect("original", original)
    const saved = structuredClone(original)
    const {bytes, ticks} = original

    await checkBridge(bytes, ticks)

    run("--retry", "original", "grace", 1, "trial")
    const trial = retry(bytes, "grace", 1)
    inspect("trial", trial)
    const savedTrial = structuredClone(trial)
    run("--retry", "original", "buffer", 0xffffffff, "buffered")
    inspect("buffered", retry(bytes, "buffer", 0xffffffff))
    assert.deepEqual(retry(trial.bytes, "grace", 0), original)

    run("--retime", "original", 12, 11, "early")
    const early = retime(bytes, 12, 11)
    inspect("early", early)
    assert.deepEqual(retime(early.bytes, 11, 12), original)
    for (const [from, to] of [[0, 11], [12, 12], [12, ticks], [ticks, 12]])
        assert.throws(() => retime(bytes, from, to), /Cannot replay/)
    assert.throws(() => retime(bytes, 12, 11, 0), RangeError)
    for (const n of [-1, 36_000, 0x100000000 + 12, 1.5, NaN, Infinity, "12", true, null, 1n]) {
        assert.throws(() => retime(bytes, n, 11), RangeError)
        assert.throws(() => retime(bytes, 12, n), RangeError)
    }

    for (let mask = 0; mask <= 7; mask++) {
        run("--set", "original", 11, mask, `mask-${mask}`)
        inspect(`mask-${mask}`, setInput(bytes, 11, mask))
    }
    run("--truncate", "original", 12, "prefix")
    const prefix = truncate(bytes, 12)
    inspect("prefix", prefix)
    run("--set", "prefix", 12, 7, "appended")
    inspect("appended", setInput(prefix.bytes, 12, 7))
    assert.deepEqual(truncate(bytes, ticks), original)
    assert.throws(() => setInput(bytes, ticks + 1, 0), /Cannot replay/)
    assert.throws(() => truncate(bytes, ticks + 1), /Cannot replay/)
    assert.throws(() => setInput(bytes, 0), RangeError)
    assert.throws(() => setInput(bytes, 0, 0, 0), RangeError)
    assert.throws(() => truncate(bytes), RangeError)
    assert.throws(() => truncate(bytes, 0, 0), RangeError)
    for (const n of [-1, 36_001, 0x100000000, 1.5, NaN, Infinity, "1", true, null, 1n]) {
        assert.throws(() => setInput(bytes, n, 0), RangeError)
        assert.throws(() => setInput(bytes, 0, n), RangeError)
        assert.throws(() => truncate(bytes, n), RangeError)
    }
    assert.throws(() => setInput(bytes, 36_000, 0), RangeError)
    assert.throws(() => setInput(bytes, 0, 8), RangeError)

    // Keep only the spawn to exercise a run with no outgoing decisions.
    const inputs = 52 + load("original").readUInt32LE(8)
    const poses = inputs + ticks
    run("--truncate", "original", 0, "spawn")
    const spawn = load("spawn")
    inspect("spawn", truncate(bytes, 0))
    for (const [a, b] of [["original", "trial"], ["trial", "trial"], ["buffered", "original"], ["original", "early"],
        ["original", "spawn"], ["spawn", "trial"]]) {
        const comparison = JSON.parse(run("--compare", a, b))
        const decisions = JSON.parse(run("--compare-jumps", a, b))
        assert.deepEqual(compare(load(a), load(b)), comparison)
        assert.deepEqual(comparePair(load(a), load(b)), {comparison, decisions})
    }

    // A truncated view cannot inherit a valid suffix left by an earlier upload.
    const short = bytes.subarray(0, -1)
    Object.defineProperty(short, "length", {value: bytes.length})
    compare(bytes, bytes)
    assert.throws(() => open(short), /Invalid movement recording/)
    assert.throws(() => retry(short, "grace", 1), /Invalid movement recording/)
    assert.throws(() => retime(short, 12, 11), /Invalid movement recording/)
    assert.throws(() => setInput(short, 0, 0), /Invalid movement recording/)
    assert.throws(() => truncate(short, 0), /Invalid movement recording/)
    assert.throws(() => compare(bytes, short), /Invalid movement recording/)

    for (const bad of [null, [], "FWMR", bytes.buffer, new Int8Array(bytes), new Uint8Array(),
        new Uint8Array(1_132_722), bytes.subarray(1), bytes.subarray(0, -1), Buffer.concat([bytes, Buffer.of(0)])]) {
        assert.throws(() => open(bad))
        assert.throws(() => retry(bad, "grace", 1))
        assert.throws(() => compare(bytes, bad))
        assert.throws(() => compare(bad, bytes))
    }
    for (const n of [-1, 0x100000000, 1.5, NaN, Infinity, "1", true, null, 1n])
        assert.throws(() => retry(bytes, "buffer", n), RangeError)
    for (const rule of [0, 1, "jump", ["buffer"], null])
        assert.throws(() => retry(bytes, rule, 0), RangeError)
    assert.throws(() => open(bytes, 0), RangeError)
    assert.throws(() => retry(bytes, "grace", 1, 2), RangeError)
    assert.throws(() => compare(bytes, bytes, bytes), RangeError)

    for (const [boundary, offset, bit, field] of [
        [0, 0, 1, "position.x"], [12, 24, 4, "wall"], [ticks, 20, 1, "pending"]
    ]) {
        const corrupt = bytes.slice()
        corrupt[poses + 25 * boundary + offset] ^= bit
        const error = {message: `Replay differs at boundary ${boundary} in ${field}.`}
        assert.throws(() => open(corrupt), error)
        assert.throws(() => retry(corrupt, "grace", 1), error)
        assert.throws(() => retime(corrupt, 12, 11), error)
        assert.throws(() => setInput(corrupt, 0, 0), error)
        assert.throws(() => truncate(corrupt, 0), error)
        assert.throws(() => compare(bytes, corrupt), error)
        assert.throws(() => compare(corrupt, bytes), error)
        corrupt[corrupt.length - 1] |= 16
        assert.throws(() => open(corrupt), /Invalid movement recording/)
    }
    // At both limits, keep the character still on the original support tile.
    const mapSize = 36 + 3 * 256 * 256
    const full = Buffer.alloc(52 + mapSize + 36_000 + 25 * 36_001)
    full.set(bytes.subarray(0, 52 + 36))
    full.writeUInt32LE(mapSize, 8)
    full.writeUInt32LE(36_000, 12)
    full.writeUInt32LE(256, 52 + 8)
    full.writeUInt32LE(256, 52 + 12)
    full.set([1, 0, 1], 52 + 36 + 3 * (2 * 256 + 1))
    full.fill(spawn.subarray(-25), 52 + mapSize + 36_000)
    assert.equal(full.length, 1_132_721)
    writeFileSync(join(root, "full"), full)
    assert.equal(open(full).poses.length, 36_001)
    assert.deepEqual(truncate(full, 36_000).bytes, new Uint8Array(full))
    assert.deepEqual(setInput(truncate(full, 35_999).bytes, 35_999, 0).bytes, new Uint8Array(full))
    assert.deepEqual(retry(full, "buffer", 0).bytes, new Uint8Array(full))
    assert.deepEqual(compare(full, full), JSON.parse(run("--compare", "full", "full")))
    assert.deepEqual(comparePair(full, full).decisions, JSON.parse(run("--compare-jumps", "full", "full")))
    // All presses miss in zero gravity over empty space. Every slot is
    // occupied and the choices for each miss must survive worker transfer.
    const blocked = Buffer.from(full)
    blocked.fill(0, 16, 52)
    for (const at of [24, 28, 32, 40]) blocked.writeUInt32LE(1, at)
    blocked.fill(0, 52 + 36)
    blocked.fill(4, 52 + mapSize, 52 + mapSize + 36_000)
    const misses = structuredClone(open(blocked).timings)
    assert.equal(misses.size, 36_000)
    for (const index of [0, 17_999, 35_999])
        assert.deepEqual(misses.get(index), {earlier: null, later: null})
    assert.equal(open(full).timings.size, 0)
    full[full.length - 25] ^= 1
    assert.throws(() => open(full), /boundary 36000 in position.x/)
    assert.deepEqual(original, saved)
    assert.deepEqual(trial, savedTrial)
    assert.deepEqual(open(load("original")), saved)
} finally {
    rmSync(root, {recursive: true, force: true})
}
