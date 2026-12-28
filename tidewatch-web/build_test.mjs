// Use only new paths. Check that a custom game cannot overwrite its inputs.
import assert from "node:assert/strict"
import {spawnSync} from "node:child_process"
import {existsSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync} from "node:fs"
import {createGame, MAX_PACK_BYTES} from "./engine.mjs"
import {decode64, encode64, gamePage} from "./page.mjs"

const dir = mkdtempSync("target/tidewatch-build-")
const game = await createGame(readFileSync("target/tidewatch.wasm"))
const build = (...args) => {
    const run = spawnSync(process.execPath, ["tidewatch-web/build.mjs", ...args], {timeout: 10000})
    if (run.error) throw run.error
    return run.status
}
try {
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
