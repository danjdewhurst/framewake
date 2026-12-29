import assert from "node:assert/strict"
import {readFileSync, statSync} from "node:fs"
import {join} from "node:path"

const file = name => join(process.argv[2], name)
const {instance: {exports: api}} = await WebAssembly.instantiate(readFileSync(file("jump.wasm")))
api.__wasm_call_ctors()

function input(name, limit, width = 1) {
    const path = file(name)
    const stat = statSync(path)
    assert.ok(stat.isFile() && stat.size > 0 && stat.size <= limit && stat.size % width === 0, name)
    const bytes = readFileSync(path)
    assert.equal(bytes.length, stat.size)
    const ptr = api.blood_alloc(bytes.length, 16) >>> 0
    assert.ok(ptr)
    new Uint8Array(api.memory.buffer, ptr, bytes.length).set(bytes)
    return [ptr, bytes.length / width]
}

const pack = name => input(name + ".pack", 47037 * 4, 4)
const original = pack("original")
for (const [name, end] of [["original", 180], ["visual", 180], ["trial", 98], ["moved", 180]]) {
    const replacement = name === "original" ? [0, 0] : pack(name === "moved" ? "trial" : name)
    const scene = input(name + ".gscn", 68800)
    // GOBS header, embedded scene, at most 19 masks and 602 words per row, CRC.
    const evidence = input(name + ".gobs", 20 + scene[1] + (end + 1) * 621 * 4)
    assert.equal(api.jump_verify(...original, ...replacement, ...scene, ...evidence, Number(name === "moved")), end, name)
    console.log(`${name}: native GSCN and GOBS match Wasm, replay verified at boundaries 0–${end}`)
}
