import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {createEngine, LIMIT} from "./engine.mjs"
import {createProject, PROJECT_BYTES} from "./project.mjs"
const engine = await createEngine(readFileSync("target/studio.wasm"))
const project = createProject(engine)
const usb = data => new TextEncoder().encode(JSON.stringify(data))
const initial = project.save("trial", 38)
assert.equal(project.dirty, false)
assert.equal(project.report.first_difference.boundary, 30)
assert.equal(project.report.unmatched_b, 302)
assert.deepEqual(project.samples, engine.compareAll(project.original.doc, project.trial.doc))
const harbour = project.samples
assert.equal(harbour.first_difference.boundary, 28)
assert.throws(() => project.original.doc.inputs.push(0), TypeError)
assert.ok(project.reset())
assert.equal(project.trial.end, 39)
assert.equal(project.report.first_difference, null)
assert.equal(project.samples.different_boundaries, 0)
assert.ok(!project.reset())
assert.ok(project.undo())
assert.deepEqual(project.samples, harbour)
assert.equal(project.dirty, false)
assert.ok(project.redo())
assert.ok(project.undo())
project.keep(engine.live(project.trial.doc, 30).doc)
assert.equal(project.trial.end, 30)
assert.equal(project.original.end, 39)
assert.equal(project.samples.unmatched_a, 9)
assert.ok(!project.canRedo)
assert.ok(project.pin())
assert.equal(project.original.end, 30)
assert.equal(project.samples.first_difference, null)
assert.ok(project.undo())
assert.equal(project.original.end, 39)
assert.throws(() => project.save("original", 40))
assert.throws(() => project.rename("   "))
const before = project.save("trial", 8)
const invalid = JSON.parse(new TextDecoder().decode(initial))
for (const broken of [
    {...invalid, framewake_studio: 2}, {...invalid, view: "bad"}, {...invalid, boundary: 342},
    {...invalid, trial: {}}, {...invalid, original: {...invalid.original, spawn: {x: 0, y: 0}}},
    null, [], {}
]) {
    assert.throws(() => project.open(usb(broken)))
    assert.deepEqual(project.save("trial", 8), before)
    assert.ok(project.canRedo)
}
assert.throws(() => project.open(new Uint8Array(PROJECT_BYTES + 1)))
assert.deepEqual(project.open(initial), {view: "trial", boundary: 38})
assert.deepEqual(project.save("trial", 38), initial)
project.blank()
assert.equal(project.trial.end, 0)
assert.equal(project.original.doc.solids.length, 1)
assert.deepEqual(project.open(engine.save(engine.demo())), {view: "trial", boundary: 0})
assert.equal(project.original.end, 341)
assert.equal(project.report.first_difference, null)
for (let i = 0; i < 40; i++) assert.ok(project.rename("Test " + i))
for (let i = 0; i < 32; i++) assert.ok(project.undo())
assert.equal(project.name, "Test 7")
assert.ok(!project.undo())
// Both reports must be ready before committing an edit or moving history.
let reject = false
const guarded = createProject({...engine, prepare(a, b) {
    if (reject) throw new Error("Report unavailable")
    return engine.prepare(a, b)
}})
guarded.reset()
const clean = guarded.samples
reject = true
assert.throws(() => guarded.undo(), /Report unavailable/)
assert.equal(guarded.samples, clean)
assert.ok(guarded.canUndo && !guarded.canRedo)
assert.throws(() => guarded.edit([[7, 3, 3]]), /Report unavailable/)
assert.equal(guarded.trial.doc.rules.grace, 0)
assert.ok(guarded.rename("Same recordings"))
assert.equal(guarded.samples, clean)
assert.ok(guarded.undo())
reject = false
assert.ok(guarded.undo())
assert.deepEqual(guarded.save("trial", 38), initial)
console.log("Project history, bounded undo, pin, discard and atomic import passed.")
project.demo()
const safe = project.save("trial", 38)
assert.ok(project.edit([[1, 0, 2, 202, 132, 22], [7, 3, 0]]))
assert.deepEqual(project.trial.doc.spawn, {x: 50, y: 186})
assert.equal(project.trial.doc.inputs.length, 341)
assert.ok(project.undo())
assert.deepEqual(project.save("trial", 38), safe)
assert.throws(() => project.edit([[7, 3, 0], [3, 0]]))
assert.deepEqual(project.save("trial", 38), safe)
assert.ok(project.canRedo)
assert.ok(project.edit([[8, 29, 2]]))
assert.equal(project.trial.end, 39)
assert.equal(project.original.doc.inputs[29], 6)
assert.ok(!project.canRedo)
assert.ok(project.edit([[9, 2], [8, 2, 7]]))
assert.deepEqual(project.trial.doc.inputs, [2, 2, 7])
assert.ok(project.edit([[3, 0], [2, 0, 200, 132, 22]]))
assert.throws(() => project.edit([[5, 0, -1]]))
assert.ok(project.edit([[4, 12, 180, 24, 20], [5, 80, 200], [6, 268]]))
assert.equal(project.trial.doc.size.x, 24)
assert.equal(project.trial.doc.beacon.x, 80)
assert.equal(project.trial.doc.fall_y, 268)
console.log("All nine edit operations passed in WebAssembly.")

const text = new TextDecoder().decode(initial)
const badInputs = text.replace('"inputs":[', '"inputs":[1,1],"inputs":[')
assert.notEqual(text, badInputs)
assert.throws(() => project.open(new TextEncoder().encode(badInputs)))
assert.throws(() => project.open(new TextEncoder().encode(text.replace('"boundary":38', '"boundary":38.0'))))
assert.throws(() => project.rename("x\ud83c"))
assert.ok(project.rename("a".repeat(59) + "🌸"))
assert.throws(() => project.rename("a".repeat(60) + "🌸"))
const unicodeProject = project.save("trial", 0)
project.open(unicodeProject)
assert.equal(project.name, "a".repeat(59) + "🌸")
console.log("Original project bytes and Unicode name limits passed.")

// Import must install the checked pair directly. Ordinary undo still prepares
// the previous documents, so enable that path again before travelling.
const short = {...invalid, name: "Short", view: "original", boundary: 39}
reject = true
assert.deepEqual(guarded.open(usb(short)), {view: "original", boundary: 39})
const left = guarded.original, right = guarded.trial
assert.equal(left.end, 39)
assert.equal(right.end, 341)
assert.ok(Object.isFrozen(left.doc.inputs) && Object.isFrozen(right.doc.inputs))
assert.ok(guarded.rename("Renamed") && guarded.undo())
assert.equal(guarded.original, left)
assert.equal(guarded.trial, right)
assert.ok(guarded.canRedo && !guarded.dirty)
for (const bad of [
    usb({...short, boundary: 40}),
    usb({...short, view: "trial", trial: short.original, original: short.trial, boundary: 40}),
    usb({...short, name: ""}),
    usb({...short, trial: {...short.trial, inputs: [8]}}),
    new TextEncoder().encode(badInputs),
    new TextEncoder().encode(text.replace('"boundary":38', '"boundary":0,"boundary":38'))
]) {
    assert.throws(() => engine.openProject(bad))
    assert.throws(() => guarded.open(bad))
    assert.equal(guarded.original, left)
    assert.equal(guarded.trial, right)
    assert.ok(guarded.canUndo && guarded.canRedo && !guarded.dirty)
}
assert.ok(guarded.redo() && guarded.dirty && guarded.undo())
reject = false
assert.ok(guarded.undo())
assert.deepEqual(guarded.save("trial", 38), initial)

const empty = {...short.original, inputs: []}
const long = {...short.trial, inputs: Array(LIMIT).fill(0)}
for (const file of [
    {...short, original: empty, trial: empty, boundary: 0},
    {...short, original: short.trial, trial: short.original, view: "trial"},
    {...short, original: long, trial: long, boundary: LIMIT}
]) {
    const bytes = usb(file)
    assert.deepEqual(guarded.open(bytes), {view: file.view, boundary: file.boundary})
    assert.deepEqual(guarded.save(file.view, file.boundary), bytes)
    assert.deepEqual(engine.openProject(bytes), file)
    assert.deepEqual(guarded.report, engine.compare(file.original, file.trial))
    assert.deepEqual(guarded.samples, engine.compareAll(file.original, file.trial))
}
// These runs must retain their original poses even when larger imports
// reuse the workspaces or force WebAssembly to grow its memory.
for (const take of [left, right]) {
    const single = engine.run(take.doc)
    assert.equal(take.slip, single.slip)
    for (let i = 0; i <= take.end; ++i) assert.deepEqual(take.at(i), single.at(i))
    assert.deepEqual(engine.explain(take, 29), engine.explain(single, 29))
}
console.log("Prepared imports passed terminal, history, retained pose and maximum length checks.")

const revisions = createProject(engine)
for (const boundary of [1.25, -1, 2**32, NaN, null, "0"])
    assert.throws(() => revisions.save("trial", boundary))
assert.throws(() => revisions.save("other", 0))
revisions.rename("Saved")
revisions.markSaved()
assert.ok(revisions.undo() && revisions.dirty)
assert.ok(revisions.rename("Branch") && revisions.dirty && !revisions.canRedo)
revisions.markSaved()
for (let i = 0; i < 33; ++i) revisions.rename("Edit " + i)
while (revisions.canUndo) assert.ok(revisions.undo() && revisions.dirty)
assert.equal(revisions.name, "Edit 0")

const movie = createProject(engine)
const clip = {first: 28, last: 55, keys: [
    {tick: 28, x: 0, cut: false}, {tick: 48, x: 100, cut: false}, {tick: 55, x: 40, cut: true}
]}
const view = movie.trial, samples = movie.samples
assert.ok(movie.setClip(clip))
assert.equal(movie.trial, view)
assert.equal(movie.samples, samples)
assert.ok(movie.dirty)
assert.equal(engine.camera(clip.keys, 33, 9), 16)
assert.equal(engine.camera(clip.keys, 38, 9), 50)
assert.equal(engine.camera(clip.keys, 54, 9), 100)
assert.equal(engine.camera(clip.keys, 55, 9), 40)
assert.equal(engine.camera([], 29, 9), 9)
const directed = movie.save("trial", 38)
assert.ok(movie.undo())
assert.deepEqual(movie.save("trial", 38), initial)
assert.ok(movie.redo())
const reopened = createProject(engine)
reopened.open(directed)
assert.deepEqual(reopened.clip, clip)
assert.deepEqual(reopened.save("trial", 38), directed)
assert.throws(() => reopened.clip.keys[0].x = 15, TypeError)
for (const invalid of [
    {...clip, keys: clip.keys.toReversed()}, {...clip, keys: Array.from({length: 129}, (_, tick) => ({tick, x: 100, cut: true}))},
    {...clip, first: 59}, {...clip, last: 36001}, {...clip, keys: [{tick: 28, x: -1, cut: false}]}
]) {
    assert.throws(() => reopened.open(usb({...JSON.parse(text), clip: invalid})))
    assert.deepEqual(reopened.save("trial", 38), directed)
}
const duplicate = new TextDecoder().decode(directed).replace('"first":28', '"first":1,"first":28')
assert.throws(() => reopened.open(new TextEncoder().encode(duplicate)))
assert.deepEqual(reopened.save("trial", 38), directed)
console.log("Clip interpolation, cuts, project history and rejected camera imports passed.")
