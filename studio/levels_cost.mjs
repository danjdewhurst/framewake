// Usage: node studio/levels_cost.mjs PATH_TO_PRIOR_FRAMEWAKE_HTML
// Both versions run through the same host bridge. Exclude startup, comparison,
// disk and browser presentation. Older builds can lack the scene builder.
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {cpus} from "node:os"
import {createProjects} from "./project_engine.mjs"

async function load(path) {
    const html = readFileSync(path,"utf8")
    const wasm = Buffer.from(html.match(/id="projectWasm">([A-Za-z0-9+/=]+)<\/script>/)[1],"base64")
    const engine = await createProjects(wasm)
    const available = WebAssembly.Module.exports(new WebAssembly.Module(wasm))
        .some(item => item.name === "project_level_open")
    return {page: Buffer.byteLength(html), module: wasm.length, project: engine.open(1), samples: [],
        level: available ? engine.levels.example() : null, times: []}
}
const before = await load(process.argv[2]), after = await load("target/framewake.html")
console.log(process.version,cpus()[0].model)
console.log("Studio HTML and project Wasm bytes",before.page,before.module,"→",after.page,after.module)
assert.deepEqual(before.project.recording(), after.project.recording())
const expected = []
function measure(version, reference = false) {
    const project = version.project
    const pixels = Buffer.alloc(project.scene.width*project.scene.height*4)
    let elapsed = 0n
    for (let boundary = 0; boundary <= 124; boundary++) {
        const start = process.hrtime.bigint()
        const report = project.send({Seek:{boundary}})
        project.paint(pixels)
        elapsed += process.hrtime.bigint()-start
        assert.equal(report.at.boundary,boundary)
        // Instance and request counter identify this call, not the game.
        const state = {...report, at:{...report.at, run:0, revision:0}}
        if (reference) expected.push({state, pixels:Buffer.from(pixels)})
        else {
            assert.deepEqual(state,expected[boundary].state)
            assert(pixels.equals(expected[boundary].pixels), "Frame mismatch at " + boundary)
        }
    }
    return Number(elapsed)/1e6
}
function timing(label, values) {
    const sorted = values.toSorted((a,b)=>a-b)
    console.log(label, "median", sorted[Math.floor(values.length/2)].toFixed(3),
        "ms, range",sorted[0].toFixed(3),"to",sorted.at(-1).toFixed(3),"ms")
}
measure(before,true)
for (let i = 0; i < 15; ++i) {
    for (const version of i%2 ? [before,after] : [after,before]) {
        const elapsed = measure(version)
        if (i >= 4) version.samples.push(elapsed)
    }
}
timing("Mote · 125 seeks, reports and paints before",before.samples)
timing("Mote · 125 seeks, reports and paints after",after.samples)
assert(before.project.close() && after.project.close())
const output = Buffer.alloc(after.level.catalogue.width*after.level.catalogue.height*4)
const frames = []
function measurePlay(level, reference = false) {
    level.send("Play")
    let elapsed = 0n
    for (let i = 1; i <= 193; ++i) {
        const held = i <= 28 ? 2 : i <= 56 ? 4 : i <= 144 ? 2 : i <= 172 ? 8 : 2
        const nanos = Math.ceil(i*1e9/60)-Math.ceil((i-1)*1e9/60)
        const start = process.hrtime.bigint()
        const {status} = level.advance(nanos,held)
        level.paint(output)
        elapsed += process.hrtime.bigint()-start
        if (reference) frames.push({status, pixels: Buffer.from(output)})
        else {
            assert.deepEqual(status,frames[i-1].status)
            assert(output.equals(frames[i-1].pixels),"Frame mismatch at " + i)
        }
    }
    assert.equal(level.state.status.mode,"Won")
    level.send("Stop")
    return Number(elapsed)/1e6
}
const versions = before.level ? [before, after] : [after]
measurePlay(versions[0].level, true)
for (let pass = 0; pass < 15; ++pass) {
    for (const version of pass%2 ? versions : versions.toReversed()) {
        const elapsed = measurePlay(version.level)
        if (pass >= 4) version.times.push(elapsed)
    }
}
for (const version of versions) {
    timing("Glow garden · 193 ticks, observations and paints " + (version === after ? "after" : "before"), version.times)
    assert(version.level.close())
}
