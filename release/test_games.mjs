// node release/test_games.mjs DOWNLOADS_038 TRUSTED_NEW_DOWNLOADS
// Run in the candidate checkout. This executes the candidate Linux programs,
// generated project and packaged Wasm. All intermediate files are temporary.
import assert from "node:assert/strict"
import {spawnSync} from "node:child_process"
import {createHash} from "node:crypto"
import {existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync} from "node:fs"
import {tmpdir} from "node:os"
import {join, resolve} from "node:path"
import {crc32} from "node:zlib"
import {createLedgeTrial} from "../ledges/web/engine.mjs"
import {createMote, parseReport} from "../minimal/web/engine.mjs"
import {createMotion} from "../motion/web/engine.mjs"
import {createGame, MAX_BYTES} from "../starter/web/engine.mjs"
import {openEvidence, EVIDENCE_LIMIT} from "../starter/web/evidence.mjs"
import {crossing, tidewatch, windpost} from "./documents.mjs"

if (process.argv.length !== 4) throw new Error("Expected 0.38.0 and trusted new download directories.")
const [published, candidate] = process.argv.slice(2).map(path => resolve(path))
const bundle = "framewake-linux-x86_64"
const root = mkdtempSync(join(resolve(tmpdir()), "game-upgrade-"))
const previous = join(root, "previous", bundle)
const current = join(root, "current", bundle)
const prior = name => join(previous, name)
const tool = name => join(current, name)
const read = path => readFileSync(path)
const json = value => Buffer.from(JSON.stringify(value) + "\n")
const save = (name, data) => {
    const path = join(root, name)
    writeFileSync(path, data, {flag: "wx"})
    return path
}

function run(command, args, {cwd = root, reject = null} = {}) {
    const result = spawnSync(command, args, {cwd, timeout: 90000, killSignal: "SIGKILL",
        env: {...process.env, BLOOD_OFFLINE: "1", XDG_CACHE_HOME: join(root, "cache")}})
    if (result.error) throw result.error
    assert.equal(result.status, reject ? 1 : 0, [command, ...args, result.stderr].join(" "))
    if (reject) {
        assert.equal(result.stdout.length, 0)
        assert.match(result.stderr.toString(), reject)
    }
    return result.stdout
}

// Check the actual bytes used by the test, including the old Ledge lab
// module. The published checksum list lives beside these downloads.
function historical(name, digest) {
    const bytes = read(join(published, name))
    assert.equal(createHash("sha256").update(bytes).digest("hex"), digest, "Expected 0.38.0 " + name)
    return bytes
}

function moduleBytes(html, id = "module") {
    const match = html.toString().match(new RegExp('id="' + id + '">([^<]+)</script>'))
    assert.ok(match, "Missing embedded Wasm")
    return Buffer.from(match[1], "base64")
}

function wasm(page, id) {
    return moduleBytes(read(join(candidate, page + ".html")), id)
}

function generate(cli, name) {
    run(cli, ["new", name, "--template", "minimal"])
    return join(root, name)
}

async function mote() {
    // Read the independent v1 fixture as numbers. Do not execute the old JS.
    const old = generate(prior("framewake"), "old-pond")
    const source = read(join(old, "web/test.mjs")).toString()
    const fixture = source.match(/const historical = Uint8Array\.of\(([^)]+)\)/)
    assert.ok(fixture)
    const first = Buffer.from(JSON.parse("[" + fixture[1] + "]"))
    const far = historical("far-lantern.mote", "243ad6687268ab85bafdaf1fc76eb292c88b92c8509de412e28b42f038be8e1c")
    const pond = generate(tool("framewake"), "pond")
    const demo = join(root, "demo")
    run("blood", ["build", "demo.main", "--release", "-o", demo], {cwd: pond})
    const game = await createMote(wasm("mote"))
    const rules = {speed: 2, threshold_squared: 64, inset: 8,
        lamps: [{x: 80, y: 76}, {x: 176, y: 136}, {x: 280, y: 48}]}
    const distant = {...rules, lamps: [...rules.lamps.slice(0, 2), {x: 284, y: 48}]}
    for (const [version, bytes, recorded, boundary] of [[1, first, null, 1], [2, far, distant, 124]]) {
        assert.equal(bytes.readUInt32LE(4), version)
        const path = save(version + ".mote", bytes)
        const cli = (flag, ...tail) => parseReport(run(demo, [flag, path, ...tail]).toString())
        const expected = {recorded, current: rules, equal: version === 1 ? null : false}
        assert.deepEqual(cli("--rules"), expected)
        assert.deepEqual(game.rules(bytes), expected)
        const report = game.open(bytes)
        assert.deepEqual(report, cli("--compare"))
        assert.deepEqual([report.first, report.field, report.original_end, report.replay_end],
            version === 1 ? [0, "x", 1, 1] : [124, "lit", 126, 124])
        const at = cli("--inspect", String(boundary))
        assert.deepEqual(game.inspect(boundary), at)
        if (version === 2) assert.deepEqual([at.original.lit, at.replay.lit], [3, 7])
        const replay = game.save("replay")
        assert.deepEqual(game.rules(replay), {recorded: rules, current: rules, equal: true})
        const unsupported = Buffer.from(bytes)
        unsupported.writeUInt32LE(3, 4)
        unsupported.writeUInt32LE(crc32(unsupported.subarray(0, -4)), unsupported.length - 4)
        assert.equal(game.maxRecordingBytes, 540081)
        const over = Buffer.alloc(game.maxRecordingBytes + 1)
        for (const [i, bad] of [bytes.subarray(0, -1), unsupported, over].entries()) {
            const invalid = save(version + "-" + i + ".mote", bad)
            const reject = bad === over ? /maximum 540081 bytes/ : /invalid \.mote recording/
            run(demo, ["--compare", invalid], {reject})
            const failure = bad === over ? {name: "RangeError", message: /Invalid \.mote size/}
                : /Invalid \.mote recording/
            assert.throws(() => game.open(bad), failure)
            assert.deepEqual(read(invalid), bad)
            assert.deepEqual(game.activeRules(), expected)
            assert.deepEqual(game.inspect(boundary), at)
            assert.deepEqual(Buffer.from(game.save("original")), bytes)
            assert.deepEqual(game.save("replay"), replay)
        }
        assert.deepEqual(read(path), bytes)
    }
    console.log("Mote v1 and v2 settings, replay and original bytes verified.")
}

async function firefly() {
    assert.equal(MAX_BYTES, 65536)
    assert.equal(EVIDENCE_LIMIT, 8388608)
    const module = wasm("firefly")
    const game = await createGame(module)
    for (const [file, tick, score, status] of [["climb.json", 1200, 12, "won"], ["glide.json", 144, 1, "lost"]]) {
        const path = prior(file)
        const bytes = read(path)
        const flight = JSON.parse(bytes)
        game.open(bytes)
        const end = game.state()
        assert.deepEqual([end.tick, end.end, end.score, end.status], [tick, tick, score, status])
        const saved = game.save()
        assert.deepEqual(JSON.parse(Buffer.from(saved)), flight)
        game.open(saved)
        assert.deepEqual(game.save(), saved)
        for (const t of [54, tick - 1]) {
            const report = run(tool("firefly"), ["--explain", path, String(t)])
            assert.deepEqual(game.explain(t), JSON.parse(report))
        }
        assert.deepEqual(read(path), bytes)
    }
    // Edit the loss, then try replacing the flight. The failed imports must
    // preserve the new cursor as well as the unused inputs in the old flight.
    const old = JSON.parse(read(prior("glide.json")))
    const original = game.save()
    assert.deepEqual(JSON.parse(Buffer.from(original)), old)
    assert.ok(game.seek(137) && game.step(true))
    const trial = game.save(), cursor = game.state()
    assert.deepEqual([cursor.tick, cursor.end], [138, 138])
    assert.ok(cursor.spare)
    assert.deepEqual(JSON.parse(Buffer.from(trial)), {firefly: 1, inputs: old.inputs.slice(0, 137) + "U"})
    const over = Buffer.concat([Buffer.from(original), Buffer.alloc(MAX_BYTES + 1 - original.length, 32)])
    const invalid = [Buffer.from(original.subarray(0, -1)), json({...old, firefly: 2}),
        json({...old, inputs: ".".repeat(1201)}), over]
    for (const [i, bad] of invalid.entries()) {
        const path = save("bad-flight-" + i, bad)
        run(tool("firefly"), ["--inspect", path], {reject: bad === over ? /maximum 65536 bytes/ : /invalid flight/})
        const failure = bad === over ? {name: "RangeError", message: /Invalid flight size/}
            : /Invalid Firefly flight/
        assert.throws(() => game.open(bad), failure)
        assert.deepEqual(read(path), bad)
        assert.deepEqual(game.state(), cursor)
        assert.deepEqual(game.save(), trial)
        assert.ok(game.swap())
        const restored = game.state()
        assert.deepEqual([restored.tick, restored.end], [137, 144])
        assert.deepEqual(game.save(), original)
        assert.ok(game.swap())
        assert.deepEqual(game.state(), cursor)
        assert.deepEqual(game.save(), trial)
    }

    const bytes = historical("firefly-assist.json", "1229d30c6d7eda8d5fa8b8dd0bdd66cc7b9aeb6c173746bea875d9d86e7509f3")
    const show = ["-IB", join(import.meta.dirname, "../starter/retry.py"), "--show"]
    const file = save("assist.json", bytes)
    const text = run("python3", [...show, file]).toString()
    assert.equal(run(tool("firefly"), ["--show", file]).toString(), text)
    assert.match(text, /fork 137.*lost at boundary 144/)
    assert.match(text, /Candidate: playing at boundary 144/)
    assert.match(text, /first change at boundary 138 .*last at 144/)
    const evidence = await openEvidence(module, bytes)
    assert.deepEqual(evidence.summary.baseline, {end: 144, status: "lost", score: 1})
    assert.deepEqual(evidence.summary.candidate, {end: 144, status: "playing", score: 1})
    assert.equal(evidence.summary.inputs, old.inputs)
    assert.equal(evidence.summary.fork, 137)
    assert.deepEqual(evidence.summary.boundaries, [138, 139, 140, 141, 142, 143, 144])
    const data = JSON.parse(bytes)
    for (const side of ["baseline", "candidate"]) {
        for (const [i, tick] of data[side].entries()) assert.deepEqual(evidence.tick(side, i), tick)
    }
    const stale = json({...data, comparison: {...data.comparison, first: 139}})
    const huge = Buffer.concat([bytes, Buffer.alloc(EVIDENCE_LIMIT + 1 - bytes.length, 32)])
    const rejected = [
        [stale, /inconsistent comparison/, /Inconsistent comparison/],
        [json({...data, evidence: 2}), /wrong evidence version or course/, /Unsupported version or course/],
        [huge, /exceeds 8388608 bytes/, /Expected at most 8 MiB/]
    ]
    for (const [i, [bad, reject, reason]] of rejected.entries()) {
        const path = save("bad-assist-" + i, bad)
        run("python3", [...show, path], {reject})
        run(tool("firefly"), ["--show", path], {reject: bad === huge ? /8 MiB/ : /invalid Firefly evidence/})
        await assert.rejects(openEvidence(module, bad), reason)
        assert.deepEqual(read(path), bad)
    }
    assert.deepEqual(read(file), bytes)
    console.log("Firefly flights, branch recovery and assist traces verified.")
}

async function ledges() {
    // Only the 0.38 page ships this writer. Create both report shapes
    // with its embedded Blood module and use the current readers.
    const page = historical("ledges.html", "b96071b1cba579f6e2d90395de6b353237719bb62a6237342f80e069938824bc")
    const old = await createLedgeTrial(moduleBytes(page))
    const lab = await createLedgeTrial(wasm("ledges"))
    const movement = await createMotion(wasm("motion"))
    const terrain = old(13, 11)
    const rules = old.retry(json(terrain), "buffer", 1)
    assert.deepEqual([rules.jump_rule, rules.first_field, rules.first_difference], [1, "pending", 12])
    for (const [name, value] of [["terrain", terrain], ["rules", rules]]) {
        const bytes = json(value)
        const file = save(name + ".json", bytes)
        assert.deepEqual(lab.reopen(bytes), value)
        const records = []
        for (const side of ["A", "B"]) {
            const expected = old.recording(bytes, side)
            const output = join(root, name + side + ".fwmr")
            run(tool("motion"), ["--from-lab", file, side, output])
            assert.deepEqual(read(output), Buffer.from(expected))
            assert.deepEqual(lab.recording(bytes, side), expected)
            const replay = movement.open(expected)
            assert.equal(replay.ticks, 22)
            assert.deepEqual(replay.bytes, expected)
            records.push(output)
        }
        const delta = JSON.parse(run(tool("motion"), ["--compare", ...records]))
        assert.equal(delta.common_through, 22)
        assert.equal(delta.differences.first, 12)
        assert.deepEqual(movement.compare(...records.map(read)), delta)
        assert.deepEqual(read(file), bytes)
    }

    const drift = structuredClone(terrain)
    drift.trial.boundaries[12].y++
    const report = json(rules)
    const over = Buffer.concat([report, Buffer.alloc(16385 - report.length, 32)])
    const invalid = [json(drift), json({...rules, jump_rule: 2}), report.subarray(0, -2), over]
    for (const [i, bytes] of invalid.entries()) {
        const path = save("bad-jump-" + i, bytes)
        const output = join(root, "rejected.fwmr")
        const size = {name: "RangeError", message: /up to 16 KiB/}
        const reject = bytes === over ? /up to 16 KiB/ : /Cannot verify that Ledge lab comparison/
        run(tool("motion"), ["--from-lab", path, "A", output], {reject})
        assert.equal(existsSync(output), false)
        assert.throws(() => lab.reopen(bytes), bytes === over ? size : /Could not verify the jump/)
        assert.throws(() => lab.recording(bytes, "A"), bytes === over ? size : /Could not verify the source/)
        assert.deepEqual(read(path), bytes)
    }
    assert.deepEqual(lab.reopen(report), rules)
    console.log("Ledge lab terrain, rule changes and all four movement exports verified.")
}

try {
    const archive = bundle + ".tar.gz"
    run("bash", [join(import.meta.dirname, "extract_038.sh"), join(published, archive), join(root, "previous")])
    mkdirSync(join(root, "current"))
    run("tar", ["-xzf", join(candidate, archive), "-C", join(root, "current")])
    await mote()
    await firefly()
    await ledges()
    const kit = {prior, tool, read, json, save, wasm, run}
    await crossing(kit)
    await tidewatch(kit)
    await windpost(kit)
    console.log("Crossing scenes, Studio projects, Tidewatch voyages and Windpost routes verified.")
} finally {
    rmSync(root, {recursive: true, force: true})
}
