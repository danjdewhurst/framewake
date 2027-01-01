// Open a generated project's module next to the packaged Studio games.
// usage: node scaffold/sled/studio_test.mjs STUDIO_HTML RESULTS_DIR
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {checkProject, createProjects, createShelf, GAME_MODULE_LIMIT} from "../../studio/project_engine.mjs"

const [page, results] = process.argv.slice(2)
const html = readFileSync(page, "utf8")
const studio = Buffer.from(html.match(/id="projectWasm">([A-Za-z0-9+/=]+)<\/script>/)[1], "base64")
const saved = name => new Uint8Array(readFileSync(results + "/" + name))
const sled = saved("sled.wasm")
const builtin = await createProjects(studio), shelf = await createShelf(studio)
const names = () => shelf.games.map(item => item.game)
assert.deepEqual(names(), ["Mote", "Crossing"])

// A missing game must say so. It must not look like a damaged file.
assert.throws(() => shelf.open(saved("demo.fwrn")), /Game 1000 is not open/)
assert.throws(() => shelf.failureList(saved("cases/slick.fwcase"), "slick.fwcase"), /Game 1000 is not open/)
for (const name of ["report", "mixed"])
    assert.throws(() => shelf.failureList(saved(name + "/report.json"), "report.json"), /Game 1000 is not open/)

// Each refusal happens before the list of games changes.
function renamed(from, to) {
    const copy = Buffer.from(sled), at = copy.indexOf(from)
    assert(at > 0 && from.length === to.length)
    copy.write(to, at)
    return new Uint8Array(copy)
}
// Export a global under the name of a required function.
const swapped = sled.slice(), entry = Buffer.from(sled).indexOf("\x0fproject_command\0") + 16
assert(entry > 16 && swapped[entry + 1] > 127 && swapped[entry + 2] < 128)
swapped.set([3, 128, 0], entry)
const imports = new Uint8Array([0, 97, 115, 109, 1, 0, 0, 0, 1, 4, 1, 96, 0, 0, 2, 7, 1, 1, 97, 1, 98, 0, 0])
for (const [data, reason] of [
    [new Uint8Array(), /up to 16 MiB/], [new Uint8Array(GAME_MODULE_LIMIT + 1), /up to 16 MiB/],
    [sled.slice(0, 1000), /not a complete WebAssembly module/], [imports, /cannot import/],
    [new Uint8Array([0, 97, 115, 109, 1, 0, 0, 0]), /Missing memory/],
    [renamed("project_abi", "project_abx"), /Missing project_abi/],
    // The game still starts, but Studio cannot draw this scene or its panels.
    [renamed('"groups"', '"grouqs"'), /Cannot record and reopen Sled/],
    [renamed('"min"', '"mim"'), /Cannot record and reopen Sled/],
    [swapped, /Missing project_command/],
    [new Uint8Array(studio), /Game 1 is already open as Mote/]
]) {
    await assert.rejects(shelf.install(data), error => reason.test(error.message) && /unchanged/.test(error.message))
    assert.deepEqual(names(), ["Mote", "Crossing"])
}

await assert.rejects((await createShelf(sled)).install(new Uint8Array(studio)), /game number from 1000 up/)

// A host can take a game out again if it cannot show it.
const undo = (await shelf.install(sled))()
assert.deepEqual(names(), ["Mote", "Crossing", "Sled"])
undo.remove()
undo.remove()
assert.deepEqual(names(), ["Mote", "Crossing"])
assert.throws(() => shelf.open(1000), /Game 1000 is not open/)

// Damage one field of a subject that is not selected. Every panel that could
// read it later must find out before Studio lists the game.
{
    const module = await createProjects(sled), project = module.open(1000), [item] = module.games
    const {scene, state} = project, subject = scene.groups.at(-1).subjects.at(-1), field = subject.fields[0]
    assert.notDeepEqual(subject.id, state.selection.entity)
    const attempt = change => {
        const copy = structuredClone({scene, state}), {id, fields} = copy.scene.groups.at(-1).subjects.at(-1)
        const row = copy.state.rows.find(r => r.entity.serial === id.serial && r.field === fields[0].id)
        change(fields[0], row, copy)
        checkProject(copy, item)
    }
    assert.deepEqual(Object.keys(field.kind), ["I32"])
    attempt(() => {})
    attempt((spec, row) => { spec.kind = "Bool"; row.value = {Bool: {0: true}} })
    const asset = {project: 4, id: 5, revision: 6}
    attempt((spec, row) => { spec.kind = {Asset: {project: 4}}; row.value = {Asset: {0: asset}} })
    for (const change of [
        spec => { delete spec.kind }, spec => { delete spec.kind.I32.min }, spec => { spec.kind.I32.max = -1 },
        spec => { spec.kind = "I32" }, spec => { spec.kind = "Bool" }, spec => { spec.kind.U32 = {min: 0, max: 9} },
        (spec, row) => { row.value.Asset = {} }, (spec, row) => { row.value.I32[1] = 2 },
        (spec, row) => { row.value = {} }, (spec, row) => { row.value.I32[0] = "7" },
        (spec, row) => { row.value.I32[0] = spec.kind.I32.max + 1 }, spec => { spec.kind.I32.max = 2 ** 31 },
        (spec, row, copy) => { copy.state.rows.splice(copy.state.rows.indexOf(row), 1) },
        ...[{...asset, project: 3}, {...asset, id: 0}, {...asset, revision: 0}, {}].map(value =>
            (spec, row) => { spec.kind = {Asset: {project: 4}}; row.value = {Asset: {0: value}} })
    ]) assert.throws(() => attempt(change), undefined, String(change))
    assert(project.close())
}

// Two checks can overlap. Only the first one to finish adds its game.
const [first, second] = await Promise.all([shelf.install(sled), shelf.install(sled)])
assert.deepEqual(names(), ["Mote", "Crossing"])
assert.deepEqual(first().games.map(item => [item.id, item.game, item.name]), [[1000, "Sled", "Night run"]])
assert.throws(second, /already open/)
await assert.rejects(shelf.install(sled), /Game 1000 is already open as Sled/)
assert.deepEqual(names(), ["Mote", "Crossing", "Sled"])

// The browser module and the native wake tool agree on every byte.
const open = name => shelf.open(saved(name))
const demo = shelf.open(1000), trial = open("slick.fwtrial")
assert.deepEqual(demo.recording(), saved("demo.fwrn"))
assert.deepEqual(trial.save(), saved("slick.fwtrial"))
// Studio numbers each recording it opens. The native command opens only one.
const evidence = value => JSON.parse(JSON.stringify(value, (key, item) => key === "run" ? 0 : item))
assert.deepEqual(evidence(trial.evidence()), evidence(JSON.parse(readFileSync(results + "/evidence.json")).data))
const suite = shelf.failureList(saved("report/report.json"), "report.json")
assert.deepEqual([suite.report.pass, suite.report.failure, suite.failed.length], [0, 1, 1])
const failure = shelf.openFailure(suite.failed[0])
assert.equal(failure.state.at.boundary, suite.failed[0].first.tick)
for (const project of [demo, trial, failure]) assert(project.close())

// A foreign case in a report is missing evidence. It does not choose the game.
const mixed = shelf.failureList(saved("mixed/report.json"), "report.json")
assert.deepEqual([mixed.report.failure, mixed.report.missing], [1, 1])
assert.deepEqual(mixed.report.cases.map(item => item.reason), ["incompatible_game", mixed.failed[0].reason])
const own = shelf.openFailure(mixed.failed[0])
assert.equal(own.scene.game, "Sled")
assert(own.close())
assert.throws(() => shelf.failureList(saved("mote.fwcase"), "mote.fwcase"), /All cases passed/)

// The built-in games keep their bytes with another game open beside them.
for (const id of [1, 2]) {
    const a = builtin.open(id), b = shelf.open(id)
    assert.deepEqual(a.recording(), b.recording())
    const copy = shelf.open(a.recording())
    assert.equal(copy.scene.version.game, id)
    for (const project of [a, b, copy]) assert(project.close())
}
console.log("Studio opened Sled beside Mote and Crossing and refused every invalid module.")
