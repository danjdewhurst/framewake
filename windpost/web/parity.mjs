// node windpost/web/parity.mjs target/post
import assert from "node:assert/strict"
import {execFileSync} from "node:child_process"
import {mkdtempSync, readFileSync, rmSync, writeFileSync} from "node:fs"
import {tmpdir} from "node:os"
import {join} from "node:path"
import {inflateSync} from "node:zlib"
import {createWorkshop, WIDTH, HEIGHT, SAMPLE_RATE} from "./engine.mjs"

const post = process.argv[2]
if (!post) throw new Error("Expected the path to the native post binary.")
const native = (...args) => execFileSync(post, args.map(String), {timeout: 10000})
const w = await createWorkshop(readFileSync("target/windpost.wasm"))
const status = ["Running", "Delivered", "Fell", "Late"]
let poses = 0, frames = 0, samples = 0

// draw.encode_png emits RGBA8 rows with filter zero.
function frame(side, tick, map, keys) {
    const png = native("frame", map, tick, keys)
    assert.equal(png.toString("hex", 0, 16), "89504e470d0a1a0a0000000d49484452")
    assert.equal(png.readUInt32BE(16), WIDTH)
    assert.equal(png.readUInt32BE(20), HEIGHT)
    assert.deepEqual([...png.subarray(24, 29)], [8, 6, 0, 0, 0])
    const data = []
    for (let i = 33; i < png.length;) {
        const size = png.readUInt32BE(i)
        if (png.toString("ascii", i + 4, i + 8) === "IDAT") data.push(png.subarray(i + 8, i + 8 + size))
        i += size + 12
    }
    const stride = WIDTH * 4, size = (stride + 1) * HEIGHT
    const rows = inflateSync(Buffer.concat(data), {maxOutputLength: size})
    assert.equal(rows.length, size)
    const pixels = Buffer.from(w.paint(side, tick))
    for (let y = 0; y < HEIGHT; ++y) {
        const at = y * (stride + 1)
        assert.equal(rows[at], 0)
        assert.ok(rows.subarray(at + 1, at + 1 + stride).equals(pixels.subarray(y * stride, (y + 1) * stride)),
            `RGBA mismatch on side ${side} at boundary ${tick}, row ${y}`)
    }
    ++frames
}

function compare(side, map, keys, end, ticks) {
    assert.deepEqual(Buffer.from(w.map(side)), readFileSync(map))
    const tape = readFileSync(keys)
    assert.equal(tape.at(-1), 10)
    assert.deepEqual(Buffer.from(w.keys(side)), tape.subarray(0, -1))
    let previous = "0"
    for (let tick = 0; tick <= end; ++tick) {
        const s = w.state(side, tick)
        assert.equal(s.end, end)
        assert.equal(s.input, tick < tape.length - 1 ? tape[tick] - 48 : -1)
        const text = native("inspect", map, tick, keys).toString().trimEnd()
        const [pose, mask] = text.split(", mask ")
        assert.match(mask, /^\d+$/)
        assert.equal(s.collected, Number(mask), `Stamp mask on side ${side} at boundary ${tick}`)
        assert.equal(pose, `Boundary ${tick}: Status.${status[s.status]}, position (${s.x}, ${s.y}), velocity (${s.vx}, ${s.vy})
grounded ${s.grounded}, ceiling ${s.ceiling}, wall ${s.wall}, jumped ${s.jumped}
grace ${s.grace}, buffer ${s.buffer}, facing ${s.left ? "left" : "right"}, stamps ${s.score}/${s.total}`)
        // The CLI exposes stamp masks and pose transitions, not cue bits.
        const cues = (pose.includes("jumped true") ? 1 : 0) | (mask !== previous ? 2 : 0) |
            (pose.includes("Status.Fell") ? 4 : 0) | (pose.includes("Status.Delivered") ? 8 : 0)
        assert.equal(s.cues, cues, `Cues on side ${side} at boundary ${tick}`)
        previous = mask
        ++poses
    }
    for (const tick of ticks) frame(side, tick, map, keys)
}

for (let i = 0; i < 5; ++i) {
    const wav = native("sound", i)
    assert.equal(wav.toString("ascii", 8, 16), "WAVEfmt ")
    assert.equal(wav.readUInt16LE(20), 1)
    assert.equal(wav.readUInt16LE(22), 1)
    assert.equal(wav.readUInt32LE(24), SAMPLE_RATE)
    assert.equal(wav.readUInt16LE(34), 16)
    assert.equal(wav.toString("ascii", 36, 40), "data")
    const pcm = w.sound(i)
    assert.equal(wav.readUInt32LE(40), pcm.length * 2)
    assert.equal(wav.length, 44 + pcm.length * 2)
    for (let j = 0; j < pcm.length; ++j)
        assert.equal(pcm[j] * 32768, wav.readInt16LE(44 + j * 2), `Clip ${i}, sample ${j}`)
    samples += pcm.length
}

const dir = mkdtempSync(join(tmpdir(), "windpost-parity-"))
function save(name, bytes) {
    const file = join(dir, name)
    writeFileSync(file, bytes)
    return file
}
try {
    const max = (1n << 64n) - 1n
    assert.ok(w.seed(max))
    assert.deepEqual(Buffer.from(w.map(0)), native("generate", max))
    assert.ok(w.seed(42n))
    const original = save("original", native("generate", 42))
    const demo = save("demo", native("demo"))
    compare(0, original, demo, 60, [0, 47, 60])

    const fixed = save("fixed", native("paint", original, 9, 10, 1))
    assert.ok(w.stroke(Uint8Array.of(9, 10, 1)))
    compare(1, fixed, demo, 583, [52, 92, 332, 583])

    // Move the six reachable stamps to bits 26..31 by placing 26 above the route.
    const high = Array.from({length: 26}, (_, x) => [x, 0, 5]).flat()
    const shifted = save("shifted", native("paint", fixed, ...high))
    assert.ok(w.stroke(Uint8Array.from(high)))
    compare(1, shifted, demo, 583, [583])
    assert.equal(w.state(1, 583).collected, 0xfc000000)
    assert.ok(w.undo())

    const early = save("early", native("input", demo, 51, 2, 49, 6))
    const tape = w.keys(0)
    tape[51] = "2".charCodeAt(0)
    tape[49] = "6".charCodeAt(0)
    assert.ok(w.undo() && w.record(tape))
    compare(1, original, early, 583, [50, 583])

    const held = "666262"
    const live = save("live", native("take", original, 49, demo, save("held", held)))
    assert.ok(w.record(w.keys(0)) && w.take(49))
    for (const key of held) assert.ok(w.sample(Number(key)) && w.step())
    compare(2, original, live, 55, [55])
    assert.ok(w.finish(true))
    assert.deepEqual(Buffer.from(w.keys(1)), readFileSync(live).subarray(0, -1))
    frame(1, 55, original, live)
} finally {
    rmSync(dir, {recursive: true, force: true})
}
console.log(poses, "Windpost poses, stamp and cue masks,", frames, "RGBA frames and", samples, "PCM samples matched native output.")
