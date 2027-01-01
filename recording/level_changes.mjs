// Integration test for FWRN, inspection and real scene changes. Use the
// native archive as input to Wasm, then send a Wasm fork back to native.
import assert from "node:assert/strict"
import {spawnSync} from "node:child_process"
import {readFileSync} from "node:fs"
import {crc32} from "node:zlib"
import {createDoors} from "../doors/engine.mjs"

const binary = process.argv[2] ?? "target/doorway"
const wasm = readFileSync("target/doors.wasm")
assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(wasm)), [])
const open = await createDoors(wasm)
const clockOpen = await createDoors(wasm)
function native(game, args, input, refused = false) {
    const result = spawnSync(binary, [game, ...args.map(String)], {input, maxBuffer: 16 << 20, timeout: 10000})
    assert.equal(result.status, refused ? 1 : 0, result.error?.message ?? result.stderr.toString())
    if (refused) assert.equal(result.stdout.length, 0)
    return result.stdout
}
const bytes = data => Buffer.from(data)
const trace = (name, recording) => native(name, ["trace"], recording).toString().trim().split("\n").map(line => JSON.parse(line))

function checkAll(name, game, file, frames) {
    const saved = trace(name, file)
    const s = open(game, file)
    const end = saved.length - 1
    for (let i = 0; i <= end; i++) {
        const got = s.query()
        assert.equal(got.at.boundary, i)
        assert.deepEqual(got, saved[i], name + " replay " + i)
        if (frames.includes(i))
            assert(bytes(s.paint()).equals(native(name, ["frame", i], file)), name + " RGBA " + i)
        assert.equal(s.step(), i < end)
    }
    for (let j = 0; j <= end; j++) {
        const i = end - j
        assert(s.seek(i))
        const expected = saved[i]
        assert.deepEqual(s.query(), {...expected, at: {...expected.at, revision: 2 + j}}, name + " seek " + i)
    }
    assert(!s.seek(-1) && !s.seek(0.5) && !s.seek(end + 1) && !s.seek(2 ** 32))
    assert(bytes(s.save()).equals(file) && s.close() && !s.close() && !s.step())
    return saved
}

for (const [name, game, first, end] of [["mote", 1, 40, 137], ["crossing", 2, 56, 177]]) {
    const file = native(name, ["record"])
    assert(file.equals(native(name, ["record", "art-first"])))
    const frames = [0, first, first+1, first+20, first+55, first+56, first+65, end]
    // Time partitioning changes display work, never the recorded result.
    for (const hz of [30, 60, 144]) {
        const player = clockOpen(game, file)
        let previous = 0
        for (let frame = 1; frame <= hz * 4; frame++) {
            const now = Math.floor(frame * 1e9 / hz)
            for (let ticks = player.clock(now - previous); ticks; ticks--) assert(player.step())
            previous = now
        }
        assert.equal(player.query().at.boundary, 60)
        assert(player.branch())
        assert.equal(player.clock(-1), 0)
        // The clock offers at most eight ticks. Each stays owed until played.
        let ticks = 0
        for (let due = player.clock(1e9); due; due = player.clock(0)) {
            assert.equal(due, Math.min(8, 60 - ticks))
            assert.equal(player.clock(0), due)
            for (let i = 0; i < due; i++, ticks++) assert(player.move(0))
        }
        assert.equal(ticks, 60)
        assert.equal(player.clock(0), 0)
        assert(player.close())
    }
    const saved = checkAll(name, game, file, frames)
    assert.equal(saved.length, end+1)
    assert.deepEqual(saved.filter(b => b.can_enter && b.inputs.length === 3), [])
    const entries = saved.filter(b => b.inputs.length === 3)
    assert.deepEqual(entries.map(b => b.at.boundary), [first+1, first+56, first+65])
    assert.deepEqual(entries.map(b => b.inputs), [[16, 2, 1], [16, 1, 1], [17, 1, 1]])
    assert.deepEqual(entries.map(b => b.progress), [1, 2, 0])
    for (const b of entries) {
        const old = saved[b.at.boundary-1]
        const entities = state => [...new Set(state.rows.map(row => row.entity.serial))]
        const ids = kind => b.facts.filter(f => f[kind]).map(f => f[kind][0].serial)
        assert.deepEqual(ids("Removed"), entities(old).slice(1))
        assert.deepEqual(ids("Created"), entities(b).slice(1))
        assert.deepEqual(b.facts.filter(f => f.Event).map(f => f.Event.kind), [b.inputs[0] === 16 ? 101 : 102, 103, 100])
        assert.equal(b.rows[0].entity.serial, 1)
        assert.equal(b.rows[0].entity.birth_run, 1)
        assert(entities(b).slice(1).every(n => !entities(old).includes(n)))
    }

    const s = open(game)
    assert(bytes(s.save()).equals(file))
    assert(s.seek(first) && s.query().can_enter && s.branch())
    assert(!s.branch() && !s.seek(0) && !s.move(16) && !s.move(-1))
    const selected = s.query(), image = bytes(s.paint()), prefix = bytes(s.save())
    const stale = s.load(first)
    assert(stale.complete(stale.art) && !stale.commit() && stale.cancel())
    const next = s.load(first)
    assert(!stale.complete(stale.layout) && !stale.cancel() && !stale.commit())
    assert(!next.complete({...next.layout, id: 404}) && !next.complete({...next.layout, revision: 2}))
    assert(!next.complete({...next.layout, project: 3-game}) && !next.complete({...next.art, id: 2**32 + next.art.id}))
    assert(!next.commit() && next.complete(next.art) && !next.complete(next.art) && !next.commit())
    assert.deepEqual(s.query(), selected)
    assert(image.equals(bytes(s.paint())) && prefix.equals(bytes(s.save())))
    assert(next.complete(next.layout) && next.commit())
    assert(!next.commit() && !next.cancel() && !next.complete(next.art))
    const actions = ["load", "art", "layout", "commit"]
    for (let i = 0; i < 54; i++) {
        const mask = game === 2 && i === 14 ? 5 : 1
        assert(s.move(mask))
        actions.push(mask)
    }
    assert(s.query().can_enter && s.enter())
    actions.push("enter")
    for (let i = 0; i < 8; i++) { assert(s.move(2)); actions.push(2) }
    assert(s.restart())
    actions.push("restart")
    const fork = bytes(s.save())
    assert(fork.equals(native(name, ["fork", first, 2, ...actions], file)))
    const trial = checkAll(name, game, fork, frames)
    for (let i = 0; i < trial.length; i++) {
        const a = saved[i], b = trial[i]
        assert.deepEqual(b.inputs, a.inputs)
        assert.equal(b.producer.run, i <= first ? 1 : 2)
        // Normalize only new local births. Values and event order must still match.
        const normalize = item => JSON.parse(JSON.stringify(item, (k, v) => k === "birth_run" ? 1 : v))
        for (const row of b.rows) {
            assert.equal(row.entity.birth_run, i <= first || row.entity.serial === 1 ? 1 : 2)
        }
        assert.deepEqual(normalize(b.rows), a.rows)
        assert.deepEqual(normalize(b.facts), a.facts)
    }
    assert(bytes(s.save(true)).equals(file))
    assert(s.discard() && !s.discard() && s.query().at.boundary === first)
    assert(bytes(s.paint()).equals(image) && bytes(s.save()).equals(file))
    for (let i = first; i <= end; i++) {
        const actual = s.query()
        assert.deepEqual(actual, {...saved[i], at: {...saved[i].at, revision: 4}})
        assert.equal(s.step(), i < end)
    }

    // Mutate the header and repair the checksum. The old session must never
    // be replaced with an incompatible game, build, schema or content set.
    // Studio records both games under schema 2. Even when the content
    // is otherwise compatible a Doors reader must reject that schema.
    assert.equal(file.readUInt32LE(16), 3)
    for (const offset of [8, 12, 16, 20]) {
        const changed = Buffer.from(file)
        changed.writeUInt32LE(offset === 16 ? 2 : 99, offset)
        changed.writeUInt32LE(crc32(changed.subarray(0, -4)), changed.length-4)
        assert.throws(() => open(game, changed))
        native(name, ["seek", 0], changed, true)
    }
    for (const args of [["fork", 0, 2, "enter"], ["fork", first, 1, "enter"], ["fork", first, 2, "load", "art", "commit"],
                        ["fork", first, 2, "load", "cancel", "commit"], ["fork", first, 2, "load"]])
        native(name, args, file, true)
    assert.throws(() => open(game, new Uint8Array()))
    assert.throws(() => open(game, new Uint8Array(4 * 1024 * 1024 + 1)))
    assert.throws(() => open(game, file.subarray(0, -1)))
    assert(s.branch() && s.restart() && !s.move(1.2))
    // After reservation and one restart, repeated retirement must not
    // grow Wasm linear memory. This is a high-water check, not a leak proof.
    const limit = s.query().limit
    const reserved = s.paint().buffer.byteLength
    for (let i = end+1; i < limit; i++) assert(s.restart())
    assert.equal(s.paint().buffer.byteLength, reserved)
    const full = bytes(s.save())
    assert.equal(s.query().at.boundary, limit)
    assert(!s.restart() && !s.move(0) && !s.load(limit, true) && bytes(s.save()).equals(full))
    const reopened = open(game, full)
    assert(reopened.seek(limit) && !reopened.branch() && !reopened.step())
    assert(bytes(reopened.save()).equals(full) && reopened.close())
    assert.equal(JSON.parse(native(name, ["seek", limit], full)).at.boundary, limit)
    assert(s.discard() && bytes(s.save()).equals(file) && s.close())
    // Use the first ticket in two consecutive hosts. Both requests have
    // identical game, tick, keys and ticket. Only the host ID differs.
    const previous = open(game)
    assert(previous.seek(first) && previous.branch())
    const orphan = previous.load(first)
    assert(orphan.complete(orphan.layout) && previous.close())
    const other = open(game)
    assert(other.seek(first) && other.branch())
    const pending = other.load(first)
    assert(!orphan.complete(orphan.art) && !orphan.cancel() && !orphan.commit())
    assert.throws(() => previous.query())
    assert(!previous.discard() && pending.complete(pending.art) && !pending.commit())
    assert(pending.complete(pending.layout) && pending.commit() && other.close())
    console.log(name, "native/Wasm original 0–" + end + ", fork 0–" + (trial.length-1),
        "matched. Compared", frames.length * 2 - 1, "frames.", limit-end,
        "restarts at", reserved, "Wasm bytes. Full recording", full.length, "bytes.")
}

// One page can open an older sibling or return to a demo. Neither action
// frees an exported birth key. Even an already open host uses the new floor.
const page = await createDoors(wasm)
const demo = page(1), sibling = page(1)
const original = bytes(demo.save())
assert(demo.seek(40) && demo.branch() && demo.enter())
const moonpool = bytes(demo.save())
assert(moonpool.equals(native("mote", ["fork", 40, 2, "enter"], original)))
assert(demo.discard() && demo.close())
assert(page(1, moonpool).close())
const replacement = page(1)
assert(replacement.seek(40) && replacement.branch() && replacement.restart())
assert(bytes(replacement.save()).equals(native("mote", ["fork", 40, 3, "restart"], original)))
assert(!replacement.branch(4) && replacement.discard() && bytes(replacement.save()).equals(original))
assert(sibling.branch() && sibling.query().at.run === 4 && sibling.close())

// Imports raise the floor only after verification. Refusal and retry must
// preserve both the active selection and the next available number.
const maximum = Number.MAX_SAFE_INTEGER
const wide = native("mote", ["fork", 40, BigInt(maximum) + 1n, "enter"], original)
assert.throws(() => page(1, wide))
const external = native("mote", ["fork", 40, 17], original)
assert(page(1, external).close() && page(1, moonpool).close())
const selected = replacement.query()
for (const invalid of [2, 17, -1, 18.5, "18", NaN, Infinity, maximum+1, 2n**64n+18n])
    assert(!replacement.branch(invalid))
assert.deepEqual(replacement.query(), selected)
assert(replacement.branch() && replacement.query().at.run === 18 && replacement.discard())
assert(replacement.branch(maximum) && replacement.enter())
assert(bytes(replacement.save()).equals(native("mote", ["fork", 40, maximum, "enter"], original)))
assert(page(1, replacement.save()).close() && replacement.close())
const exhausted = page(1)
assert(!exhausted.branch() && bytes(exhausted.save()).equals(original) && exhausted.close())
const otherGame = page(2)
assert(otherGame.branch() && otherGame.query().at.run === 2 && otherGame.close())
