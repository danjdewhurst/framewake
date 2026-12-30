import assert from "node:assert/strict"
import {crc32} from "node:zlib"
import {createEngine, BYTES} from "../studio/engine.mjs"
import {createProject, PROJECT_BYTES} from "../studio/project.mjs"
import {createGame, MAX_BYTES} from "../tidewatch-web/engine.mjs"
import {createWorkshop, MAP_BYTES, LIMIT, ROUTE_LIMIT} from "../windpost/web/engine.mjs"

// The Linux tools terminate canonical JSON with LF. The pages omit it.
function pageBytes(saved, packaged) {
    assert.deepEqual(Buffer.concat([saved, Buffer.from("\n")]), packaged)
}

// Pad a valid file with JSON whitespace so only the byte limit fails.
function oversized(bytes, limit) {
    return Buffer.concat([bytes, Buffer.alloc(limit + 1 - bytes.length, 32)])
}

export async function crossing({prior, tool, read, json, save, wasm, run}) {
    assert.deepEqual([BYTES, PROJECT_BYTES], [262144, 526336])
    const wake = tool("wake")
    const fall = prior("fall.json"), harbour = prior("harbour.json"), jump = prior("jump.fw.json")
    const player = await createEngine(wasm("crossing"))
    const project = createProject(await createEngine(wasm("framewake", "wasm")))
    const selection = project.open(read(jump))
    assert.deepEqual(selection, {view: "trial", boundary: 38})
    assert.equal(project.name, "Crossing")
    const snapshot = () => project.save(selection.view, selection.boundary)
    const saved = snapshot()
    pageBytes(saved, read(jump))
    assert.deepEqual(project.open(saved), selection)
    const reopened = save("reopened.fw.json", saved)
    assert.deepEqual(run(wake, ["pair", fall, harbour, "38"]), read(jump))

    for (const [side, file, end, outcome, y] of [
        ["original", fall, 39, "Outcome.Fell", 250],
        ["trial", harbour, 341, "Outcome.Arrived", 133]
    ]) {
        const bytes = read(file), doc = player.open(bytes)
        assert.deepEqual(run(wake, ["extract", jump, side]), bytes)
        assert.deepEqual(run(wake, ["extract", reopened, side]), bytes)
        pageBytes(player.save(doc), bytes)
        const take = project[side], replay = player.run(doc)
        assert.deepEqual(take.doc, JSON.parse(bytes))
        assert.deepEqual([take.slip, take.end, replay.end], [27, end, end])
        for (let i = 0; i <= end; i++) assert.deepEqual(take.at(i), replay.at(i))
        assert.deepEqual([...take.at(38).slice(0, 2)], [162, y])
        assert.partialDeepStrictEqual(JSON.parse(run(wake, ["inspect", file, "38"])), {
            inputs: 341, through: end, unused_inputs: 341 - end, outcome, boundary: 38, x: 162, y
        })
        assert.deepEqual(player.explain(replay, 29), JSON.parse(run(wake, ["explain", file, "29"])))
    }
    const compare = command => JSON.parse(run(wake, [command, fall, harbour]))
    assert.deepEqual(project.report, compare("compare"))
    assert.deepEqual(project.samples, compare("compare-all"))
    assert.partialDeepStrictEqual(project.report, {first_difference: {boundary: 30, field: "Field.PositionY"}})
    assert.partialDeepStrictEqual(project.samples, {
        first_difference: {boundary: 28, field: "SampleField.Grace"},
        compared_through: 39, different_boundaries: 12, unmatched_b: 302
    })
    assert.deepEqual(compare("compare-jumps").first_difference, {tick: 29, a: "none", b: "press"})

    // The published patch is a literal in the guide, not a separate kit file.
    const [, literal] = read(prior("edits.md")).toString().match(/^echo '(.+)' > trial\.patch\.json$/m)
    const patch = JSON.parse(literal)
    const edited = run(wake, ["edit", harbour, save("trial.patch.json", Buffer.from(literal + "\n"))])
    const expected = JSON.parse(read(fall))
    expected.inputs[340] = 7
    assert.deepEqual(edited, json(expected))
    project.edit(patch.edits)
    assert.deepEqual(project.trial.doc, expected)
    assert.equal(project.trial.end, 39)
    const active = snapshot()
    const selected = project.trial.at(selection.boundary).slice()
    assert.deepEqual(selected, project.original.at(selection.boundary))
    const checkActive = () => {
        assert.deepEqual(snapshot(), active)
        assert.deepEqual(project.trial.at(selection.boundary), selected)
        assert.equal(project.dirty, true)
    }
    const bad = structuredClone(expected)
    bad.inputs[340] = 8
    for (const [name, bytes, reject] of [
        ["mask", json(bad), /invalid Crossing document/],
        ["version", json({...expected, version: 2}), /invalid Crossing document/],
        ["size", oversized(read(fall), BYTES), /maximum 262144 bytes/]
    ]) {
        run(wake, ["inspect", save("scene-" + name + ".json", bytes)], {reject})
        const failure = name === "size" ? /at most 262,144 bytes/ : /Invalid scene/
        assert.throws(() => player.open(bytes), failure)
        assert.throws(() => project.open(bytes), failure)
        checkActive()
    }
    const original = JSON.parse(read(jump))
    for (const [name, bytes, reject] of [
        ["trial", json({...original, trial: bad}), /invalid Studio project/],
        ["version", json({...original, framewake_studio: 2}), /invalid Studio project/],
        ["size", oversized(read(jump), PROJECT_BYTES), /maximum 526336 bytes/]
    ]) {
        run(wake, ["extract", save("project-" + name + ".json", bytes), "original"], {reject})
        assert.throws(() => project.open(bytes), name === "size" ? /size limit/ : /Invalid scene/)
        checkActive()
    }
    // Studio accepts edit arrays. Only wake accepts a versioned patch file.
    const edits = [[7, 3, 1], [8, 340, 8]]
    for (const [name, bytes, reject] of [
        ["mask", json({...patch, edits}), /invalid edit batch/],
        ["version", json({...patch, version: 2}), /invalid edit batch/],
        ["size", oversized(json(patch), 65536), /maximum 65536 bytes/]
    ]) {
        run(wake, ["edit", harbour, save("patch-" + name + ".json", bytes)], {reject})
    }
    assert.throws(() => project.edit(edits), /Edit rejected/)
    checkActive()
    assert.equal(project.undo(), true)
    assert.deepEqual(snapshot(), saved)
}

// TWAP and WPAP v1 end with PCM16 clips and a CRC. Extend the last
// clip so the payload still matches the counts when only its limit fails.
function invalidPacks(pack, effects, limit) {
    const version = Buffer.from(pack)
    version.writeUInt32LE(2, 4)
    const last = 16 + 4 * (effects - 1)
    const extra = limit + 1 - pack.readUInt32LE(last)
    const audio = Buffer.concat([pack.subarray(0, -4), Buffer.alloc(2 * extra + 4)])
    audio.writeUInt32LE(limit + 1, last)
    for (const bytes of [version, audio]) {
        bytes.writeUInt32LE(crc32(bytes.subarray(0, -4)), bytes.length - 4)
    }
    return [["short", pack.subarray(0, -1)], ["version", version], ["audio", audio]]
}

// The 0.38 tools export a 44-byte header and mono PCM16 samples.
function playback(clip) {
    assert.equal(clip.readUInt32LE(40), clip.length - 44)
    const samples = new Float32Array((clip.length - 44) / 2)
    for (let i = 0; i < samples.length; ++i) samples[i] = clip.readInt16LE(44 + 2 * i) / 32768
    assert.ok(samples.some(sample => sample !== 0))
    return samples
}

function silentWAV(clip, count) {
    assert.equal(clip.toString("ascii", 36, 40), "data")
    const wav = Buffer.concat([clip.subarray(0, 44), Buffer.alloc(2 * count)])
    wav.writeUInt32LE(wav.length - 8, 4)
    wav.writeUInt32LE(wav.length - 44, 40)
    return wav
}

export async function tidewatch({prior, tool, read, json, save, wasm, run}) {
    assert.equal(MAX_BYTES, 4096)
    const game = await createGame(wasm("tidewatch"))
    const logbook = tool("logbook"), file = prior("gull-haven.json")
    const bytes = read(file), voyage = game.open(bytes)
    assert.equal(game.title(voyage.district), "Gull Haven")
    assert.equal(voyage.end, 22)
    const arrival = voyage.at(22)
    assert.deepEqual([arrival[214], arrival[215]], [1, 3]) // Arrived with all lanterns.
    const saved = game.save(voyage)
    pageBytes(saved, bytes)
    const reopened = save("reopened-voyage.json", saved)
    const report = JSON.parse(run(logbook, ["explain", file, "1"]))
    assert.deepEqual(game.explain(saved, 1), report)
    assert.partialDeepStrictEqual(report, {
        order: "N", before: {x: 3, y: 8}, after: {x: 3, y: 7},
        events: [{Pickup: {lanterns: 1}}, {Patrol: {before: {x: 2, y: 1}, after: {x: 2, y: 2}, capture: "none"}}]
    })
    assert.partialDeepStrictEqual(JSON.parse(run(logbook, ["inspect", reopened])), {
        orders: voyage.orders, boundary: 22, state: "arrived", collected: 3
    })
    assert.deepEqual(run(logbook, ["branch", reopened, "2", voyage.orders.slice(2)]), bytes)
    const branch = run(logbook, ["branch", file, "2", "."])
    const trial = game.open(branch)
    assert.equal(trial.orders, "NN.")
    assert.deepEqual(JSON.parse(run(logbook, ["compare", file, save("wait.json", branch)])), {
        common_through: 3, compared_through: 3, first_difference: 3, unmatched_a: 19, unmatched_b: 0
    })
    const selected = voyage.at(2).slice(), waiting = trial.at(3).slice()
    assert.deepEqual(trial.at(2), selected)
    assert.notDeepEqual(voyage.at(3), waiting)
    const base = prior("default.twap"), atlas = prior("tidewatch.png"), clip = prior("paddle.wav")
    game.usePack(read(base))
    assert.deepEqual(Buffer.from(game.pack()), read(base))
    // Change one pixel after the TWAP v1 header and six effect sizes.
    // Restoring the historical PNG must undo exactly this edit.
    const changed = read(base)
    changed[16 + 4 * 6] ^= 1
    changed.writeUInt32LE(crc32(changed.subarray(0, -4)), changed.length - 4)
    const variant = save("one-pixel.twap", changed)
    game.usePack(changed)
    assert.notDeepEqual(Buffer.from(game.atlasPNG()), read(atlas))
    game.replaceAtlas(read(atlas))
    assert.deepEqual(Buffer.from(game.atlasPNG()), read(atlas))
    assert.deepEqual(Buffer.from(game.pack()), read(base))
    assert.deepEqual(run(logbook, ["set-atlas", variant, atlas]), read(base))
    const atLimit = silentWAV(read(clip), 24000)
    const largest = run(logbook, ["set-effect", base, "5", save("limit-tide.wav", atLimit)])
    game.replaceEffect(5, atLimit)
    assert.deepEqual(Buffer.from(game.pack()), largest)
    game.usePack(largest)
    assert.deepEqual(Buffer.from(game.effectWAV(5)), atLimit)
    assert.deepEqual(game.effect(5), new Float32Array(24000))
    const modified = run(logbook, ["set-effect", base, "5", clip])
    assert.notDeepEqual(modified, read(base))
    game.replaceEffect(5, read(clip))
    assert.deepEqual(Buffer.from(game.effectWAV(5)), read(clip))
    assert.deepEqual(game.effect(5), playback(read(clip)))
    assert.deepEqual(Buffer.from(game.pack()), modified)
    const trialPack = save("paddle.twap", modified)
    assert.deepEqual(run(logbook, ["set-atlas", trialPack, atlas]), modified)
    const shortPNG = read(atlas).subarray(0, -1), shortWAV = read(clip).subarray(0, -1)
    // Playback reads the decoded bank separately from the exportable pack.
    const effects = () => Array.from({length: 6}, (_, i) => game.effect(i))
    const active = effects()
    const check = () => {
        assert.deepEqual(Buffer.from(game.pack()), modified)
        assert.deepEqual(effects(), active)
        assert.deepEqual(voyage.at(2), selected)
        assert.deepEqual(trial.at(3), waiting)
        pageBytes(game.save(voyage), bytes)
        pageBytes(game.save(trial), branch)
    }
    run(logbook, ["set-atlas", trialPack, save("short-tide.png", shortPNG)], {reject: /invalid atlas PNG/})
    assert.throws(() => game.replaceAtlas(shortPNG), /Invalid Tidewatch asset/)
    check()
    for (const [name, wav] of [["short", shortWAV], ["long", silentWAV(read(clip), 24001)]]) {
        run(logbook, ["set-effect", trialPack, "5", save(name + "-tide.wav", wav)], {reject: /invalid effect WAV/})
        assert.throws(() => game.replaceEffect(5, wav), /Invalid Tidewatch asset/)
        check()
    }
    assert.throws(() => game.usePack(read(prior("dusk.wpap"))), /Invalid Tidewatch pack/)
    check()
    for (const [name, pack] of invalidPacks(read(base), 6, 24000)) {
        run(logbook, ["check-assets", save(name + ".twap", pack)], {reject: /invalid Tidewatch pack/})
        assert.throws(() => game.usePack(pack), /Invalid Tidewatch pack/)
        check()
    }
    const original = JSON.parse(bytes)
    for (const [name, invalid, reject] of [
        ["tail", json({...original, orders: voyage.orders.slice(0, -1) + "X"}), /invalid voyage/],
        ["version", json({...original, tidewatch: 2}), /invalid voyage/],
        ["size", oversized(bytes, MAX_BYTES), /maximum 4096 bytes/]
    ]) {
        run(logbook, ["explain", save("voyage-" + name + ".json", invalid), "1"], {reject})
        const failure = name === "size" ? /Invalid file size/ : /Invalid Tidewatch voyage/
        assert.throws(() => game.open(invalid), failure)
        check()
        assert.throws(() => game.explain(invalid, 1), failure)
        check()
    }
}

export async function windpost({prior, tool, read, save, wasm, run}) {
    assert.deepEqual([MAP_BYTES, LIMIT, ROUTE_LIMIT], [3636, 1800, 5448])
    const post = tool("post")
    const w = await createWorkshop(wasm("windpost", "wasm"))
    const map = prior("original.fwtm"), fixed = prior("repaired.fwtm"), keys = prior("demo.keys")
    const original = prior("original.fwpr"), grace = prior("grace.fwpr")
    const route = read(original), tuned = read(grace)
    assert.deepEqual(run(post, ["route", map, keys]), route)
    assert.deepEqual(run(post, ["tune", original, "grace", "5"]), tuned)
    function fresh(expected) {
        for (const side of [0, 1]) assert.deepEqual(Buffer.from(w.route(side)), expected)
        const state = w.state(1, 0)
        assert.ok(!state.canUndo && !state.canRedo)
    }
    // Both historical routes share the same map and keys. Vary all three
    // parts so a reader cannot silently retain terrain, controls or rules.
    const prefix = read(keys).subarray(0, 51)
    const short = run(post, ["route", fixed, save("prefix.keys", prefix)])
    const shortTuned = run(post, ["tune", save("prefix.fwpr", short), "grace", "5"])
    assert.ok(w.open(read(fixed), prefix))
    fresh(short)
    assert.ok(w.open(read(map), read(keys)))
    fresh(route)
    assert.ok(w.loadMap(read(fixed)))
    assert.deepEqual(Buffer.from(w.route(1)), run(post, ["route", fixed, keys]))
    assert.equal(w.state(1, 583).collected, 63)
    assert.ok(w.undo())
    assert.deepEqual(Buffer.from(w.route(1)), route)
    assert.ok(w.state(1, 0).canRedo)
    for (const bytes of [short, tuned, shortTuned, route]) {
        assert.ok(w.openRoute(bytes))
        fresh(bytes)
    }
    assert.ok(w.loadMap(read(fixed)) && w.record(prefix))
    assert.deepEqual(Buffer.from(w.route(1)), short)
    assert.ok(w.loadRoute(tuned))
    assert.deepEqual(Buffer.from(w.route(0)), route)
    assert.deepEqual(Buffer.from(w.route(1)), tuned)
    // Replace the recording without replacing the rule change.
    assert.ok(w.record(prefix))
    assert.equal(w.state(1, 51).end, 51)
    assert.deepEqual(Buffer.from(w.map(1)), read(map))
    assert.deepEqual(Buffer.from(w.keys(1)), prefix)
    assert.deepEqual(w.rules(1), {...w.rules(0), grace: 5})
    assert.ok(w.record(read(keys)))
    for (const [side, path, end] of [[0, original, 60], [1, grace, 583]]) {
        assert.deepEqual(Buffer.from(w.route(side)), read(path))
        assert.deepEqual(run(post, ["map", path]), read(map))
        assert.deepEqual(run(post, ["keys", path]), read(keys))
        assert.deepEqual(Buffer.from(w.map(side)), read(map))
        assert.deepEqual(Buffer.from(w.keys(side)), read(keys).subarray(0, -1))
        const at = w.state(side, end)
        assert.deepEqual([at.end, at.status, at.first, at.through], [end, side ? 1 : 2, 47, 60])
        assert.equal(w.state(side, 52).jumped, side === 1)
        assert.deepEqual(w.explain(side, 51), JSON.parse(run(post, ["explain", path, "51"])))
        const final = w.explain(side, end - 1)
        assert.equal(final.outcome, side ? "Status.Delivered" : "Status.Fell")
        assert.deepEqual(final, JSON.parse(run(post, ["explain", path, String(end - 1)])))
        assert.throws(() => w.explain(side, end), /Tick unavailable/)
        run(post, ["explain", path, String(end)], {reject: /tick/})
    }

    // Leave a terrain edit on the redo stack during every failed import.
    assert.ok(w.loadMap(read(fixed)))
    const repaired = Buffer.from(w.route(1))
    assert.ok(w.undo())
    const check = () => {
        assert.deepEqual(Buffer.from(w.route(0)), route)
        assert.deepEqual(Buffer.from(w.route(1)), tuned)
        assert.ok(w.state(1, 583).canRedo)
    }
    check()
    const version = Buffer.from(route), tail = Buffer.from(route)
    version[4] = 2
    tail[tail.length - 1] = 56 // Invalid '8' after the original fall.
    const over = Buffer.concat([route.subarray(0, 12 + MAP_BYTES), Buffer.alloc(LIMIT + 1, 48)])
    over.writeUInt16LE(LIMIT + 1, 10)
    for (const [i, bad] of [tail, version, over].entries()) {
        const file = save("bad-route-" + i, bad)
        run(post, ["map", file], {reject: bad === over ? /maximum 5448 bytes/ : /invalid FWPR/})
        assert.equal(w.openRoute(bad), false)
        check()
        assert.equal(w.loadRoute(bad), false)
        check()
    }
    const invalid = read(map)
    invalid.writeUInt32LE(3, 4)
    run(post, ["route", save("bad.fwtm", invalid), keys], {reject: /invalid FWTM/})
    assert.equal(w.loadMap(invalid), false)
    check()
    const long = Buffer.alloc(LIMIT + 1, 48)
    for (const [i, bad] of [tail.subarray(12 + MAP_BYTES), long].entries()) {
        run(post, ["route", map, save("bad-keys-" + i, bad)], {reject: /1800 digits/})
        assert.equal(w.record(bad), false)
        check()
    }
    assert.ok(w.redo())
    assert.deepEqual(Buffer.from(w.map(1)), read(fixed))
    assert.ok(w.undo())
    check()

    // The 0.38 download contains the pack. Export the historical PNG
    // and WAV with the old program before handing them to the new one.
    const dusk = prior("dusk.wpap")
    const atlas = run(prior("post"), ["atlas", dusk])
    const clip = run(prior("post"), ["effect", dusk, "fall"])
    const day = run(prior("post"), ["pack"])
    assert.ok(w.loadAssets(read(dusk)))
    assert.deepEqual(Buffer.from(w.atlas()), atlas)
    assert.deepEqual(Buffer.from(w.effect(2)), clip)
    assert.ok(w.loadAssets(day))
    const recolored = run(post, ["set-atlas", save("day.wpap", day), save("dusk.png", atlas)])
    const packFile = save("recolored.wpap", recolored)
    const atLimit = silentWAV(clip, 24960)
    const largest = run(post, ["set-effect", packFile, "jump", save("limit-wind.wav", atLimit)])
    assert.ok(w.loadAtlas(atlas) && w.loadEffect(0, atLimit))
    assert.deepEqual(Buffer.from(w.assets()), largest)
    assert.ok(w.loadAssets(largest))
    assert.deepEqual(Buffer.from(w.effect(0)), atLimit)
    assert.deepEqual(w.sound(0), new Float32Array(24960))
    const modified = run(post, ["set-effect", packFile, "jump", save("fall.wav", clip)])
    assert.notDeepEqual(recolored, day)
    assert.notDeepEqual(modified, recolored)
    assert.ok(w.loadEffect(0, clip))
    assert.deepEqual(w.sound(0), playback(clip))
    assert.deepEqual(Buffer.from(w.assets()), modified)
    const shortPNG = atlas.subarray(0, -1), shortWAV = clip.subarray(0, -1)
    const effects = () => Array.from({length: 5}, (_, i) => w.sound(i))
    const active = effects()
    const checkAssets = () => {
        assert.deepEqual(Buffer.from(w.assets()), modified)
        assert.deepEqual(effects(), active)
        check()
        assert.ok(w.redo())
        assert.deepEqual(Buffer.from(w.route(1)), repaired)
        assert.ok(w.undo())
        check()
    }
    run(post, ["set-atlas", dusk, save("short-wind.png", shortPNG)], {reject: /expected a 240x24 PNG/})
    assert.equal(w.loadAtlas(shortPNG), false)
    checkAssets()
    for (const [name, wav] of [["short", shortWAV], ["long", silentWAV(clip, 24961)]]) {
        run(post, ["set-effect", dusk, "jump", save(name + "-wind.wav", wav)], {reject: /expected mono 48 kHz PCM16 WAV/})
        assert.equal(w.loadEffect(0, wav), false)
        checkAssets()
    }
    assert.equal(w.loadAssets(read(prior("default.twap"))), false)
    checkAssets()
    for (const [name, pack] of invalidPacks(day, 5, 24960)) {
        run(post, ["check-assets", save(name + ".wpap", pack)], {reject: /invalid WPAP/})
        assert.equal(w.loadAssets(pack), false)
        checkAssets()
    }
}
