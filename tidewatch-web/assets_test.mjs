// Pass a native Logbook binary to compare file formats and rendering.
import assert from "node:assert/strict"
import {execFileSync} from "node:child_process"
import {mkdtempSync, readFileSync, rmSync, writeFileSync} from "node:fs"
import {createGame, WIDTH, HEIGHT, MAX_ASSET_BYTES, MAX_PACK_BYTES} from "./engine.mjs"

const wasm = readFileSync("target/tidewatch.wasm")
const game = await createGame(wasm)
const voyage = game.demo(0), saved = game.save(voyage)
const pixels = new Uint8ClampedArray(WIDTH * HEIGHT * 4)
const defaults = game.pack(), atlas = game.atlasPNG(), frame = game.png(voyage, 1)
const effects = Array.from({length: 6}, (_, i) => game.effectWAV(i))
game.paint(voyage, 1, pixels)
const original = pixels.slice()

// Default play streams the built-in art and sounds before the first edit.
// Also exercise each possible first edit without a prior call to pack().
const fresh = await createGame(wasm)
const initialMemory = fresh.memoryBytes
fresh.paint(voyage, 1, pixels)
assert.deepEqual(pixels, original)
assert.equal(fresh.memoryBytes, initialMemory)
for (let i = 0; i < 6; ++i) assert.deepEqual(fresh.effect(i), game.effect(i))
const shortVoyage = saved.slice(0, -1)
Object.defineProperty(shortVoyage, "length", {value: saved.length})
assert.equal(fresh.open(saved).orders, voyage.orders)
assert.throws(() => fresh.open(shortVoyage))

// Synthetic transparent 96x96 RGBA and three mono samples at 48 kHz.
const blank = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAGAAAABgCAYAAADimHc4AAAAO0lEQVR42u3BMQEAAADCoPVPbQhfoAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAgNcAkGAAAXyEu2cAAAAASUVORK5CYII=", "base64")
const wav = Buffer.from("UklGRioAAABXQVZFZm10IBAAAAABAAEAgLsAAAB3AQACABAAZGF0YQYAAAAAgP9///8=", "base64")
const pcm = new Float32Array([-1, 32767 / 32768, -1 / 32768])
game.replaceAtlas(blank)
const changed = game.pack()
game.replaceEffect(5, wav)
const edited = game.pack(), customFrame = game.png(voyage, 1)
fresh.replaceAtlas(blank)
assert.deepEqual(fresh.pack(), changed)
const withClip = await createGame(wasm)
withClip.replaceEffect(5, wav)
assert.deepEqual(withClip.effect(5), pcm)
const custom = await createGame(wasm)
custom.usePack(edited)
assert.deepEqual(custom.png(voyage, 1), customFrame)
assert.notDeepEqual(customFrame, frame)
game.paint(voyage, 1, pixels)
assert.notDeepEqual(pixels, original)
const customPixels = pixels.slice()
assert.deepEqual(game.effect(5), pcm)
assert.deepEqual(game.effectWAV(5), new Uint8Array(wav))
for (let i = 0; i < 5; ++i) assert.deepEqual(game.effectWAV(i), effects[i])
assert.deepEqual(game.save(voyage), saved)

const logbook = process.argv[2]
if (logbook) {
    const dir = mkdtempSync("target/check-assets-")
    const cli = (...args) => new Uint8Array(execFileSync(logbook, args.map(String), {timeout: 10000}))
    const pack = dir + "/pack", png = dir + "/atlas.png", clip = dir + "/clip.wav", file = dir + "/voyage"
    try {
        assert.deepEqual(defaults, cli("pack"))
        writeFileSync(pack, defaults)
        assert.deepEqual(atlas, cli("atlas", pack))
        for (let i = 0; i < 6; ++i) assert.deepEqual(effects[i], cli("effect", pack, i))
        writeFileSync(png, blank)
        assert.deepEqual(changed, cli("set-atlas", pack, png))
        writeFileSync(pack, changed)
        writeFileSync(clip, wav)
        assert.deepEqual(edited, cli("set-effect", pack, 5, clip))
        writeFileSync(pack, edited)
        writeFileSync(file, saved)
        assert.deepEqual(game.atlasPNG(), cli("atlas", pack))
        assert.deepEqual(game.effectWAV(5), cli("effect", pack, 5))
        assert.deepEqual(customFrame, cli("frame", file, 1, pack))
    } finally { rmSync(dir, {recursive: true}) }
    console.log("Native packs, PNGs and WAVs matched.")
}

function checkEdited() {
    assert.deepEqual(game.pack(), edited)
    assert.deepEqual(game.effect(5), pcm)
    game.paint(voyage, 1, pixels)
    assert.deepEqual(pixels, customPixels)
    assert.deepEqual(game.save(voyage), saved)
}
game.resetAssets()
assert.deepEqual(game.pack(), defaults)
assert.deepEqual(game.png(voyage, 1), frame)
game.paint(voyage, 1, pixels)
assert.deepEqual(pixels, original)
const source = edited.slice()
game.usePack(source)
assert.equal(game.explain(saved, 0).order, voyage.orders[0])
checkEdited()
assert.throws(() => game.explain(shortVoyage, 0))
checkEdited()
for (const copy of [source, game.pack(), game.atlasPNG(), game.effectWAV(5), game.effect(5)]) copy.fill(0)
checkEdited()
assert.deepEqual(game.effectWAV(5), new Uint8Array(wav))

assert.equal(MAX_ASSET_BYTES, 1048576)
assert.equal(MAX_PACK_BYTES, 324908)
const corrupt = defaults.slice()
corrupt[corrupt.length - 1] ^= 1
for (const data of [null, [], new Uint16Array(4), new Uint8Array(), new Uint8Array(MAX_ASSET_BYTES + 1)]) {
    assert.throws(() => game.usePack(data))
    assert.throws(() => game.replaceAtlas(data))
    assert.throws(() => game.replaceEffect(5, data))
}
for (const i of [-1, 6, 0.5, NaN, 2 ** 32, "0", undefined]) {
    assert.throws(() => game.effect(i), RangeError)
    assert.throws(() => game.effectWAV(i), RangeError)
    assert.throws(() => game.replaceEffect(i, wav), RangeError)
}
checkEdited()
// A short view cannot borrow the end of the previous staged pack.
game.usePack(defaults)
const short = defaults.slice(0, -1)
Object.defineProperty(short, "length", {value: defaults.length})
assert.throws(() => game.usePack(short))
game.usePack(edited)
assert.throws(() => game.usePack(corrupt))
assert.throws(() => game.usePack(defaults.subarray(0, -1)))
assert.throws(() => game.usePack(new Uint8Array(MAX_PACK_BYTES + 1)), RangeError)
assert.throws(() => game.replaceAtlas(frame))
assert.throws(() => game.replaceAtlas(atlas.subarray(0, -1)))
assert.throws(() => game.replaceEffect(5, effects[5].subarray(0, -1)))
checkEdited()

for (let i = 0; i < 6; ++i) game.replaceEffect(i, effects[3])
const full = game.pack()
assert.equal(full.length, MAX_PACK_BYTES)
function cycle() {
    game.resetAssets()
    game.usePack(full)
    assert.equal(game.effect(5).length, 24000)
    game.replaceAtlas(atlas)
    game.replaceEffect(5, wav)
    game.usePack(edited)
    checkEdited()
}
for (let i = 0; i < 4; ++i) cycle()
const memory = game.memoryBytes
for (let i = 0; i < 64; ++i) cycle()
assert.equal(game.memoryBytes, memory)
console.log("Asset replacement, isolation, rejection, reset and stable Wasm memory passed.")
