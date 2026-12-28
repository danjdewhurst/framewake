// Use only new paths. Check that a custom game cannot overwrite its inputs.
import assert from "node:assert/strict"
import {spawnSync} from "node:child_process"
import {existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync} from "node:fs"
import {fileURLToPath} from "node:url"
import {createGame, MAX_PACK_BYTES} from "./engine.mjs"
import {decode64, encode64, gamePage} from "./page.mjs"

const dir = mkdtempSync("target/tidewatch-build-")
const wasm = readFileSync("target/tidewatch.wasm")
const game = await createGame(wasm)
const build = (...args) => {
    const run = spawnSync(process.execPath, ["tidewatch-web/build.mjs", ...args], {timeout: 10000})
    if (run.error) throw run.error
    return run.status
}
try {
    // Simulate a build left over from before the workshop. Rename an
    // export in a private copy without changing its byte length or type.
    const stale = Buffer.from(wasm)
    const offset = stale.indexOf("tw_defaults")
    assert.ok(offset >= 0)
    stale.write("xx_defaults", offset)
    assert.ok(WebAssembly.validate(stale))
    mkdirSync(dir + "/target")
    writeFileSync(dir + "/target/tidewatch.wasm", stale)
    const result = spawnSync(process.execPath, [fileURLToPath(new URL("build.mjs", import.meta.url))],
        {cwd: dir, encoding: "utf8", timeout: 10000})
    assert.equal(result.status, 1)
    assert.match(result.stderr, /tw_defaults/)
    assert.ok(!existsSync(dir + "/target/tidewatch.html"))

    const pack = dir + "/test.twap", output = dir + "/play.html", invalid = dir + "/bad.twap"
    game.replaceEffect(5, game.effectWAV(0))
    const selected = game.pack()
    writeFileSync(pack, selected)
    for (const data of [selected.subarray(0, -2), new Uint8Array(MAX_PACK_BYTES + 1)]) {
        writeFileSync(invalid, data)
        assert.equal(build(output, invalid), 1)
        assert.ok(!existsSync(output))
    }
    assert.equal(build(output, dir), 1)
    assert.equal(build(output, pack, "extra"), 1)
    assert.equal(build(output, " "), 1)
    assert.ok(!existsSync(output))
    assert.equal(build(pack, pack), 1)
    assert.deepEqual(new Uint8Array(readFileSync(pack)), selected)
    symlinkSync("absent", dir + "/link")
    assert.equal(build(dir + "/link", pack), 1)
    assert.ok(!existsSync(dir + "/absent"))
    assert.equal(build(output, pack), 0)
    const html = readFileSync(output, "utf8")
    assert.equal(build(output), 1)
    assert.equal(readFileSync(output, "utf8"), html)
    const value = id => html.match(new RegExp('id="' + id + '">([A-Za-z0-9+/=]+)</script>'))[1]
    const source = value("source"), engine = value("module"), assets = value("assets")
    assert.deepEqual(decode64(assets), selected)
    assert.equal(encode64(selected), assets)
    assert.equal(gamePage(source, engine, assets), html)
    assert.ok(!html.includes(pack))
    const copy = await createGame(decode64(engine))
    copy.usePack(decode64(assets))
    assert.deepEqual(copy.effect(5), game.effect(0))
    console.log("Offline game pack validation, collision handling and reproducible export passed.")
} finally { rmSync(dir, {recursive: true}) }
