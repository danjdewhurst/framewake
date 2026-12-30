// Exercise the real CLI without touching the developer's HTML or recordings.
import assert from "node:assert/strict"
import {spawnSync} from "node:child_process"
import {
    existsSync, linkSync, mkdirSync, mkdtempSync, readFileSync, readdirSync,
    readlinkSync, renameSync, rmSync, symlinkSync, unlinkSync, writeFileSync
} from "node:fs"
import {join} from "node:path"
import {createEngine} from "./engine.mjs"

const wasm = readFileSync("target/studio.wasm")
const engine = await createEngine(wasm)
const scene = engine.demo()
scene.rules.grace = 0
const original = Buffer.from(engine.save(scene))
const cwd = mkdtempSync("target/build-test-")
const path = name => join(cwd, name)
const input = "run.json", page = "target/crossing.html"

function build(expected, ...args) {
    const result = spawnSync("blood", ["run", "webexport.main", "--", "--in", cwd, "studio", ...args], {encoding: "utf8", timeout: 180000})
    assert.equal(result.status, expected, JSON.stringify(args) + "\n" + result.stderr)
    assert.deepEqual(readFileSync(path(input)), original)
    assert.equal(readdirSync(cwd, {recursive: true}).some(name => name.includes(".webexport.")), false)
}

async function checkGame(name, expectedEnd) {
    const html = readFileSync(path(name), "utf8")
    const embedded = id => Buffer.from(html.match(new RegExp('id="' + id + '">([A-Za-z0-9+/=]+)</script>'))[1], "base64")
    const player = await createEngine(embedded("module"))
    assert.equal(player.run(player.open(embedded("recording"))).end, expectedEnd)
}

try {
    mkdirSync(path("target"))
    writeFileSync(path("target/studio.wasm"), wasm)
    writeFileSync(path(input), original)
    build(1, input, "./run.json")
    build(1, input, "target")
    build(1, input, "")
    build(1, input, "extra.html", "unexpected")
    assert(!existsSync(path("extra.html")))

    for (const output of ["game.html", page]) {
        const args = output === page ? [input] : [input, output]
        const file = path(output)
        symlinkSync(output === page ? "../run.json" : input, file)
        build(1, ...args)
        assert.equal(readlinkSync(file), output === page ? "../run.json" : input)
        unlinkSync(file)
        linkSync(path(input), file)
        build(1, ...args)
        assert.deepEqual(readFileSync(file), original)
        unlinkSync(file)
        symlinkSync("missing", file)
        build(1, ...args)
        assert.equal(readlinkSync(file), "missing")
        assert(!existsSync(path("missing")) && !existsSync(path("target/missing")))
        unlinkSync(file)
        writeFileSync(file, "unrelated".repeat(100))
        build(1, ...args)
        assert.equal(readFileSync(file, "utf8"), "unrelated".repeat(100))
        unlinkSync(file)
    }

    build(0, input, "game.html")
    await checkGame("game.html", 39)
    const editor = path("target/framewake.html")
    assert(!existsSync(editor))
    const custom = readFileSync(path("game.html"))
    build(1, input, "game.html")
    assert.deepEqual(readFileSync(path("game.html")), custom)

    build(0)
    await checkGame(page, 341)
    const firstEditor = readFileSync(editor)
    assert.ok(firstEditor.includes('id="playerTemplate"'))
    unlinkSync(editor)
    symlinkSync("../run.json", editor)
    build(1)
    assert.equal(readlinkSync(editor), "../run.json")
    unlinkSync(editor)
    linkSync(path(input), editor)
    build(1)
    assert.deepEqual(readFileSync(editor), original)
    unlinkSync(editor)
    build(0)
    assert.deepEqual(readFileSync(editor), firstEditor)
    const demo = readFileSync(path(page))
    writeFileSync(path(page), firstEditor)
    build(1, input)
    assert.deepEqual(readFileSync(path(page)), firstEditor)
    writeFileSync(path(page), demo)
    writeFileSync(path(input), "broken")
    const invalid = spawnSync("blood", ["run", "webexport.main", "--", "--in", cwd, "studio", input], {timeout: 180000})
    assert.equal(invalid.status, 1)
    assert.deepEqual(readFileSync(path(page)), demo)
    writeFileSync(path(input), original)
    build(1, input, page)
    linkSync(path(page), path("copy.html"))
    build(1, input)
    assert.deepEqual(readFileSync(path(page)), demo)
    unlinkSync(path("copy.html"))
    build(0, input)
    await checkGame(page, 39)
    build(0)
    assert.deepEqual(readFileSync(path(page)), demo)

    renameSync(path("target"), path("other"))
    symlinkSync("other", path("target"))
    build(1, input)
    assert.deepEqual(readFileSync(path("other/crossing.html")), demo)
    console.log("Export collisions, default rebuilds and embedded game playback passed.")
} finally {
    rmSync(cwd, {recursive: true})
}
