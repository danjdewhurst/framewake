// Cross-check the packaged inspector's Wasm API against the native command.
import assert from "node:assert/strict"
import {spawnSync} from "node:child_process"
import {readFileSync} from "node:fs"
import {createInspector} from "./engine.mjs"

const binary = process.argv[2] ?? "target/inspect"
const wasm = readFileSync("target/inspector.wasm")
assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(wasm)), [])
const open = await createInspector(wasm)

function native(game, at, batch, steps, rejected = false) {
    const args = [game, String(at)]
    if (batch) args.push(JSON.stringify(batch), String(steps))
    const result = spawnSync(binary, args, {encoding: "utf8", timeout: 5000})
    assert.equal(result.status, rejected ? 1 : 0, result.error?.message ?? result.stderr)
    if (rejected) {
        assert.equal(result.stdout, "")
        assert.match(result.stderr, /Rejected/)
    } else return JSON.parse(result.stdout)
}

for (const [game, id, limit, at] of [["mote", 1, 124, 18], ["crossing", 2, 341, 27]]) {
    // A separate module reproduces the command's fresh fixture namespace.
    const player = (await createInspector(wasm))(id)
    assert(player.seek(0))
    for (let i = 0; i <= limit; i++) {
        assert.deepEqual(player.query(), native(game, i), game + " differs at " + i)
        assert.equal(player.step(), i < limit)
    }
    console.log(game + " reports match at boundaries 0–" + limit)

    assert(player.close() && !player.close())
    const session = open(id)
    assert(session.seek(at))
    const initial = session.query()
    const {width, height, format, rows, at: stamp} = initial
    const pixels = () => session.paint(width, height).slice()
    const frame = pixels()
    const first = {...rows[0], value: id === 1 ? {I32: {0: 80}} : {U32: {0: 0}}}
    const second = {...rows[1], value: {I32: {0: id === 1 ? 76 : 10}}}
    const good = {format, at: stamp, edits: [first, second]}
    for (const patch of [
        {format: 2}, {extra: 1}, {at: {...stamp, revision: 3}},
        {at: {...stamp, version: {...stamp.version, content: 2}}},
        {edits: [first, {...second, entity: {...second.entity, birth_run: 2}}]},
        {edits: [first, {...second, field: 999}]}, {edits: [first, first]},
        {edits: [first, {...second, value: {Bool: {0: false}}}]},
        {edits: [first, {...second, value: {I32: {0: -1}}}]},
        {edits: [first, rows[2]]}, {edits: []}
    ]) {
        const batch = {...good, ...patch}
        native(game, at, batch, 0, true)
        assert(!session.edit(batch))
        assert.deepEqual(session.query(), initial)
        assert.deepEqual(pixels(), frame)
    }
    assert(!session.seek(1.5) && !session.seek(2 ** 32) && !session.seek(limit + 1))
    assert.throws(() => session.edit({...good, at: {...stamp, run: 2 ** 54}}), RangeError)
    assert(!session.edit({...good, padding: "x".repeat(65536)}))
    assert.deepEqual(session.query(), initial)
    assert(session.edit(good) && !session.edit(good) && !session.seek(0))
    for (let i = 0; i <= 3; i++) {
        if (i) assert(session.step())
        assert.deepEqual(session.query(), native(game, at, good, i))
    }
    assert.notDeepEqual(pixels(), frame)
    assert(session.discard() && !session.discard() && !session.edit(good))
    const restored = session.query()
    assert.deepEqual(restored, {...initial, at: {...stamp, revision: 3}})
    assert.deepEqual(pixels(), frame)
    assert(session.close())
    const fresh = open(id)
    assert(fresh.seek(at) && !fresh.edit(good))
    assert(!session.step() && !session.close() && fresh.close())
    console.log(game + " matching edits, refusals and restored frame")
}
