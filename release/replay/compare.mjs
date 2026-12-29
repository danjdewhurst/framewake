import assert from "node:assert/strict"
import {execFileSync} from "node:child_process"
import {readFileSync} from "node:fs"
import {resolve} from "node:path"

const capacity = 8 * 1024 * 1024
function native(mode, course, hz) {
    return execFileSync(resolve(mode), [course, String(hz)], {
        maxBuffer: capacity, timeout: 30000, killSignal: "SIGKILL"
    })
}

async function wasm(mode) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(readFileSync(mode + ".wasm"))
    api.__wasm_call_ctors()
    const ptr = api.blood_alloc(capacity, 16) >>> 0
    assert.ok(ptr)
    return (course, hz) => {
        const size = api.fly_check(course === "win", hz, ptr, capacity)
        assert.ok(size > 0 && size <= capacity)
        return Buffer.from(new Uint8Array(api.memory.buffer, ptr, size))
    }
}

function label(index) {
    return index % 2 ? "tick " + (index - 1) / 2 : "boundary " + index / 2
}

// Consume exactly the expected records, including a second observation
// of the seek boundary. Match the suffix to the original run in place.
function check(bytes, ticks, scheduled, name, reference = null) {
    const records = []
    let at = 0
    for (const start of scheduled ? [0, 137] : [0]) {
        for (let index = start * 2; index <= ticks * 2; index++) {
            const where = name + (start ? " after seek " : " ") + label(index)
            assert.ok(at + 8 <= bytes.length, "Missing " + where)
            const size = bytes.readUInt32LE(at)
            at += 4
            assert.ok(size >= 4 && at + size <= bytes.length, "Invalid length at " + where)
            const record = bytes.subarray(at, at + size)
            assert.equal(record.readUInt32LE(), index, "Expected " + where)
            if (reference) {
                if (!record.equals(reference[index])) {
                    const old = reference[index]
                    let i = 4
                    while (i < size && i < old.length && record[i] === old[i]) i++
                    assert.fail(where + " differs at byte " + i + " (" + record[i] + " vs " + old[i] + ")")
                }
            } else {
                records.push(record)
            }
            at += size
        }
    }
    assert.equal(at, bytes.length, "Extra records from " + name)
    return records
}

// Independently spot-check the native reference. A trace has its ID, two
// draws, tick, buttons, requested velocity, both actors, score and status,
// then an event count. Each event with a target takes 35 bytes.
function checkReference(records, ticks) {
    const traceHeader = 4 + 8 + 8 + 2 + 8 + 2 * 17 + 8 + 1
    const events = tick => {
        const row = records[tick * 2 + 1]
        const count = Number(row.readBigUInt64LE(traceHeader))
        const kinds = []
        let at = traceHeader + 8
        for (let i = 0; i < count; i++) {
            kinds.push(row.readUInt8(at))
            at += row.readUInt8(at + 1) ? 35 : 2
        }
        assert.equal(at, row.length)
        return kinds
    }
    for (let i = 0; i <= ticks; i++) {
        const state = records[2 * i]
        assert.equal(state.toString("ascii", 20, 24), "FWTL")
        // The FWTL archive starts after the record ID, stream and length.
        assert.equal(state.readBigUInt64LE(20 + 56), BigInt(i))
        if (i < ticks) assert.equal(records[2 * i + 1].readBigUInt64LE(12), BigInt(i))
    }
    assert.equal(records[1].readUInt32LE(4), 3)
    assert.equal(records[1].readUInt32LE(8), 2022422695)
    assert.equal(records[2].readBigUInt64LE(4), 0x78dde6e5fd29f054n)
    assert.deepEqual(events(54), [0, 1]) // contact, pickup
    assert.deepEqual(events(ticks - 1), ticks === 144 ? [0, 2] : [3]) // contact, loss or win
}

for (const [course, ticks] of [["win", 1200], ["loss", 144]]) {
    const reference = check(native("dev", course, 0), ticks, false, course)
    checkReference(reference, ticks)
    for (const mode of ["dev", "release"]) {
        const web = await wasm(mode)
        for (const hz of [0, 30, 60, 144, 1]) {
            const name = [mode, course, hz === 0 ? "headless" : hz === 1 ? "stall" : hz + " Hz"].join(" ")
            check(native(mode, course, hz), ticks, hz !== 0, name + " native", reference)
            check(web(course, hz), ticks, hz !== 0, name + " Wasm", reference)
        }
        console.log(mode, course, "matched native and Wasm headless, 30/60/144 Hz and stalled through", ticks,
                    "including replay from 137")
    }
}
