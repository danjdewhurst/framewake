import assert from "node:assert/strict"
import {readFileSync, mkdtempSync, writeFileSync, rmSync} from "node:fs"
import {join} from "node:path"
import {execFileSync} from "node:child_process"
import {animationEngine} from "./engine.mjs"

const wasm = readFileSync("target/animation.wasm")
const tool = (...args) => execFileSync("target/poses", args)
const temp = mkdtempSync("target/poses-")
try {
    const engine = await animationEngine(wasm)
    const project = engine.demo()
    assert.deepEqual(project, JSON.parse(tool("demo")))
    const name = join(temp, "Tern 1.json"), saved = join(temp, "Tern 1.fwrn")
    function check(data) {
        writeFileSync(name, JSON.stringify(data))
        const tape = engine.preview(data)
        const bytes = engine.save(data)
        writeFileSync(saved, bytes)
        assert.deepEqual(tape, JSON.parse(tool("report", name)))
        assert.deepEqual(tape, JSON.parse(tool("report", saved)))
        assert.deepEqual(tape, engine.preview(bytes))
        assert.deepEqual(Buffer.from(bytes), tool("record", name))
        assert.deepEqual(Buffer.from(bytes), tool("record", saved))
        assert.deepEqual(engine.save(bytes), bytes)
        return tape.shots
    }
    const original = check(project)
    assert.equal(original.length, 181)
    assert.equal(original[41].decision.interrupted, true)
    assert.deepEqual(original[180].score, {steps: 7, strikes: 1, health: 90})
    const branch = {...project, take: 2, cues: project.cues.filter(c => c.at !== 41)}
    const other = check(branch)
    assert.deepEqual(original.slice(0, 41), other.slice(0, 41))
    assert.deepEqual(other[180].score, {steps: 7, strikes: 2, health: 100})
    assert.equal(other[42].decision.event, 2)
    const edit = structuredClone(project)
    edit.take = 3
    edit.graph.states[2].marks[0].tick = 6
    edit.graph.states[2].keys[0].delta.x -= 2
    edit.graph.states[2].sprites[1].cell = 1
    edit.graph.edges.find(e => e.source === 1 && e.target === 2).blend = 8
    assert.equal(check(edit)[40].decision.event, 2)
    for (const malformed of [new Uint8Array(), new Uint8Array(524289), {...project, extra: 1},
        {...project, atlas: {...project.atlas, revision: 2}}, {...project, cues: [{at: 0, signal: 1}]}]) {
        assert.throws(() => engine.preview(malformed))
    }
    const broken = engine.save(branch)
    broken[100] ^= 1
    assert.throws(() => engine.preview(broken))
    const cycle = () => {
        const frames = engine.preview(edit).shots
        assert.equal(frames[104].score.strikes, 2)
        assert.equal(engine.preview(branch, 2).shots.at(-1).score.strikes, 1)
        assert.deepEqual(engine.preview(engine.save(project)).shots, original)
    }
    for (let n = 0; n < 4; ++n) cycle()
    const baseline = engine.memory()
    for (let n = 0; n < 32; ++n) cycle()
    assert.equal(engine.memory(), baseline)
    console.log("Native/Wasm agreement at 3 × 181 boundaries, exact files, refusals and 32 repeats at", baseline, "bytes")
} finally {
    rmSync(temp, {recursive:true})
}
