// node windpost/web/parity.mjs target/post
import assert from "node:assert/strict"
import {execFileSync, spawnSync} from "node:child_process"
import {mkdtempSync, readFileSync, rmSync, writeFileSync} from "node:fs"
import {tmpdir} from "node:os"
import {join} from "node:path"
import {inflateSync} from "node:zlib"
import {customPack} from "./test_pack.mjs"
import {createWorkshop, WIDTH, HEIGHT, SAMPLE_RATE} from "./engine.mjs"

const post = process.argv[2]
if (!post) throw new Error("Expected the path to the native post binary.")
const native = (...args) => execFileSync(post, args.map(String), {timeout: 10000})
const w = await createWorkshop(readFileSync("target/windpost.wasm"))
const status = ["Running", "Delivered", "Fell", "Late"]
let poses = 0, frames = 0, samples = 0

// draw.encode_png emits RGBA8 rows with filter zero.
function frame(side, tick, png) {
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
    return pixels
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
    for (const tick of ticks) frame(side, tick, native("frame", map, tick, keys))
}

function sound(i, wav) {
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
    return pcm
}

const effects = ["jump", "stamp", "fall", "delivery", "tile"]
const defaults = effects.map((_, i) => sound(i, native("sound", i)))

const dir = mkdtempSync(join(tmpdir(), "windpost-parity-"))
function save(name, bytes) {
    const file = join(dir, name)
    writeFileSync(file, bytes)
    return file
}

function rejected(...args) {
    const result = spawnSync(post, args, {timeout: 10000})
    assert.equal(result.status, 1)
    assert.equal(result.stdout.length, 0)
    assert.match(result.stderr.toString(), /^post: /)
}

function routes(map, keys, held) {
    const fall = native("route", map, keys)
    assert.ok(w.openRoute(fall))
    assert.deepEqual(Buffer.from(w.route(0)), fall)
    const tape = readFileSync(keys).subarray(0, -1)
    assert.ok(tape.length > w.state(0, 0).end)
    assert.deepEqual(Buffer.from(w.keys(0)), tape)

    const original = save("fall.fwpr", w.route(0))
    const repaired = native("tune", original, "grace", 5)
    assert.ok(w.retune({...w.rules(0), grace: 5}))
    assert.deepEqual(Buffer.from(w.route(1)), repaired)
    const trial = save("trial.fwpr", w.route(1))
    assert.deepEqual(native("keys", trial), readFileSync(keys))

    // Corrupt only the last input, long after the original fall.
    const bad = Buffer.from(fall)
    bad[bad.length - 1] = "8".charCodeAt(0)
    rejected("keys", save("bad.fwpr", bad))
    for (const load of [w.openRoute, w.loadRoute]) {
        assert.equal(load(bad), false)
        assert.deepEqual(Buffer.from(w.route(0)), fall)
        assert.deepEqual(Buffer.from(w.route(1)), repaired)
    }

    function explain(side, file, tick) {
        const report = w.explain(side, tick)
        assert.deepEqual(report, JSON.parse(native("explain", file, tick)))
        return report
    }
    assert.equal(explain(0, original, 46).walked_off, true)
    assert.equal(explain(0, original, 51).jump, "none")
    assert.equal(explain(1, trial, 51).jump, "press")
    assert.equal(explain(0, original, 59).outcome, "Status.Fell")
    assert.equal(explain(1, trial, 582).outcome, "Status.Delivered")
    assert.throws(() => w.explain(0, 60), RangeError)
    rejected("explain", original, "60")

    const take = native("take", trial, 49, save("buttons", held))
    assert.ok(w.take(49))
    for (const key of held) assert.ok(w.sample(Number(key)) && w.step())
    assert.deepEqual(Buffer.from(w.route(2)), take)
    explain(2, save("take.fwpr", take), 49)
    assert.ok(w.finish(true))
    assert.deepEqual(Buffer.from(w.route(1)), take)

    const high = native("tune", trial, "jump_speed", 32)
    assert.ok(w.loadRoute(high))
    assert.deepEqual(Buffer.from(w.route(1)), high)
    assert.ok(w.state(1, 57).y < 0)
    frame(1, 57, native("frame", save("high.fwpr", high), 57))

    // Compare the falling courier at two positions on the same saved route.
    const before = [55, 58].map(tick => ({
        tick, pixels: frame(0, tick, native("frame", original, tick)),
        state: w.state(0, tick), report: explain(0, original, tick)
    }))
    const day = native("pack"), dusk = native("pack", "dusk")
    assert.deepEqual(Buffer.from(w.assets()), day)
    assert.ok(w.preset("dusk"))
    assert.deepEqual(Buffer.from(w.assets()), dusk)
    const preset = save("dusk.wpap", dusk)
    const atlas = native("atlas", preset), tile = native("effect", preset, "tile")
    assert.deepEqual(Buffer.from(w.atlas()), atlas)
    assert.deepEqual(Buffer.from(w.effect(4)), tile)
    assert.ok(w.preset("day"))
    assert.deepEqual(Buffer.from(w.assets()), day)
    const pngPath = save("dusk.png", atlas), wavPath = save("tile.wav", tile)
    const mixed = native("set-atlas", save("day.wpap", day), pngPath)
    assert.ok(w.loadAtlas(atlas))
    assert.deepEqual(Buffer.from(w.assets()), mixed)
    const expected = native("set-effect", save("mixed.wpap", mixed), "tile", wavPath)
    assert.ok(w.loadEffect(4, tile))
    assert.deepEqual(Buffer.from(w.assets()), expected)
    assert.equal(w.loadEffect(4, atlas), false)
    assert.equal(w.loadAtlas(tile), false)
    rejected("set-effect", preset, "tile", pngPath)
    rejected("set-atlas", preset, wavPath)
    assert.deepEqual(Buffer.from(w.assets()), expected)

    const edited = customPack(w)
    const pack = save("edited.wpap", edited)
    assert.ok(w.loadAssets(edited))
    for (const {tick, pixels, state, report} of before) {
        const png = native("--assets", pack, "frame", original, tick)
        assert.ok(!frame(0, tick, png).equals(pixels), `Unchanged courier at boundary ${tick}`)
        assert.deepEqual(w.state(0, tick), state)
        assert.deepEqual(explain(0, original, tick), report)
    }
    effects.forEach((name, i) => {
        const pcm = sound(i, native("effect", pack, name))
        assert.equal(pcm.length, 24960)
        assert.notDeepEqual(pcm, defaults[i], `Unchanged ${name} effect`)
    })
    assert.deepEqual(Buffer.from(w.route(0)), fall)
    assert.deepEqual(Buffer.from(w.route(1)), high)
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
    frame(1, 55, native("frame", original, 55, live))
    routes(original, demo, held)
} finally {
    rmSync(dir, {recursive: true, force: true})
}
console.log(poses, "Windpost poses, stamp and cue masks,", frames, "RGBA frames and", samples, "PCM samples matched native output.")
