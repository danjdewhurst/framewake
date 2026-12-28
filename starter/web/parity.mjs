// node starter/web/parity.mjs target/play target/firefly.wasm
import assert from "node:assert/strict"
import {execFileSync} from "node:child_process"
import {mkdtempSync, readFileSync, rmSync, writeFileSync} from "node:fs"
import {tmpdir} from "node:os"
import {join} from "node:path"
import {inflateSync} from "node:zlib"
import {createGame, WIDTH, HEIGHT} from "./engine.mjs"

const [play, wasm] = process.argv.slice(2)
if (!play || !wasm) throw new Error("Expected paths to the native player and Firefly WASM.")
const game = await createGame(readFileSync(wasm))
const env = {...process.env, SDL_VIDEODRIVER: "dummy", SDL_AUDIODRIVER: "dummy"}
const stride = WIDTH * 4

// draw.encode_png writes noninterlaced RGBA8 with filter zero on every row.
function nativeFrame(args) {
    const png = execFileSync(play, [...args, "--png"], {env, timeout: 15000})
    assert.equal(png.toString("hex", 0, 16), "89504e470d0a1a0a0000000d49484452")
    assert.equal(png.readUInt32BE(16), WIDTH)
    assert.equal(png.readUInt32BE(20), HEIGHT)
    assert.deepEqual([...png.subarray(24, 29)], [8, 6, 0, 0, 0])
    const data = []
    for (let at = 33; at < png.length;) {
        const size = png.readUInt32BE(at)
        if (png.toString("ascii", at + 4, at + 8) === "IDAT")
            data.push(png.subarray(at + 8, at + 8 + size))
        at += size + 12
    }
    const size = (stride + 1) * HEIGHT
    const rows = inflateSync(Buffer.concat(data), {maxOutputLength: size})
    assert.equal(rows.length, size)
    return rows
}

let checked = 0
function compare(label, ...args) {
    const rows = nativeFrame(args)
    const paused = args.includes("--resume") || args.includes("--smoke")
    const playback = args.includes("--demo") || args.includes("--replay")
    const pixels = game.paint(paused, undefined, args.includes("--boxes"), playback)
    assert.equal(pixels.length, stride * HEIGHT)
    for (let y = 0; y < HEIGHT; ++y) {
        const start = y * (stride + 1)
        assert.equal(rows[start], 0, `${label} PNG filter at row ${y}`)
        for (let i = 0; i < stride; ++i) {
            const actual = pixels[y * stride + i], expected = rows[start + 1 + i]
            if (actual !== expected)
                assert.equal(actual, expected, `${label} at (${Math.floor(i / 4)}, ${y}) ${"RGBA"[i % 4]}: WASM ${actual}, native ${expected}`)
        }
    }
    ++checked
}

const flight = inputs => Buffer.from(JSON.stringify({firefly: 1, inputs}))
const dir = mkdtempSync(join(tmpdir(), "firefly-parity-"))
const file = join(dir, "flight.json")
try {
    compare("start")
    assert.ok(game.demo())
    assert.equal(game.state().status, "won")
    compare("demo win", "--demo")
    const demo = Buffer.from(game.save())
    writeFileSync(file, demo)
    assert.ok(game.open(demo) && game.seek(600))
    compare("midflight pause", "--resume", file, "600")
    compare("midflight boxes", "--resume", file, "600", "--boxes")
    writeFileSync(file, flight(JSON.parse(demo).inputs.slice(0, 600)))
    compare("midflight progress", "--replay", file)

    const original = flight(".".repeat(144))
    writeFileSync(file, original)
    assert.ok(game.open(original) && game.seek(143))
    compare("last safe boundary", "--resume", file, "143", "--boxes")
    assert.ok(game.replayOne())
    assert.equal(game.state().status, "lost")
    compare("replay loss", "--replay", file)
    compare("editable loss", "--resume", file, "144")

    // Match the SDL smoke run, including the round trip to the original.
    assert.ok(game.seek(90))
    for (let i = 0; i < 30; ++i) assert.ok(game.step(i < 20))
    assert.ok(game.state().spare && game.swap())
    assert.equal(game.state().tick, 90)
    assert.deepEqual(Buffer.from(game.save()), original)
    assert.ok(game.swap())
    assert.equal(game.state().tick, 120)
    compare("paused retry with ghost", "--smoke")
} finally {
    rmSync(dir, {recursive: true, force: true})
}
console.log(checked, "Firefly frames matched native RGBA output.")
