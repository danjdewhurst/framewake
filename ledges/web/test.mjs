// From the repository root, after building target/ledges.wasm and target/ledges.
import assert from "node:assert/strict"
import {execFileSync, spawnSync} from "node:child_process"
import {createHash} from "node:crypto"
import {readFileSync} from "node:fs"
import {createLedgeTrial} from "./engine.mjs"
import {checkRetries} from "./retry_test.mjs"

const wasm = readFileSync("target/ledges.wasm")
assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(wasm)), [])
const compare = await createLedgeTrial(wasm)
const demo = process.argv[2] ?? "target/ledges"
// Check both the raw bytes that cross the ABI and the browser's serialized report.
const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
api.__wasm_call_ctors()
const capacity = 16384
const address = api.blood_alloc(capacity, 16) >>> 0
assert(address > 0)
const first = compare(28, 12)
const initial = JSON.stringify(first)
assert.equal(first.first_difference, 12)
assert.equal(first.original.ticks[12].jump, "none")
assert.equal(first.trial.ticks[12].jump, "press")
assert.equal(first.trial.boundaries[22].grounded, true)
assert.equal(first.trial.ticks[22], undefined)
assert.equal(compare(19, 7).trial.boundaries[18].wall, true)
const summary = execFileSync(demo, [], {timeout: 5000, encoding: "utf8"}).trim().split("\n")
assert.equal(summary.length, 5)
assert.match(summary[1], /^First difference at boundary 12 /)
assert.match(summary[4], /matched all 23 boundaries/)

for (const bad of [-1, 1.5, 7.2, 2 ** 32 + 12, 0, 29, "12", true, 12n, null, Infinity, NaN]) {
    assert.throws(() => compare.terrain(bad), RangeError)
    assert.throws(() => compare(bad, 12), RangeError)
    assert.throws(() => compare(28, bad), RangeError)
}
assert.throws(() => compare.terrain(13, 12), RangeError)
assert.throws(() => compare(13), RangeError)
assert.throws(() => compare(13, 12, 99), RangeError)
assert.throws(() => compare(13, 6), RangeError)
assert.throws(() => compare(13, 19), RangeError)
for (const args of [[], ["0"], ["29"], ["-1"], ["13", "12"], ["4294967309"], ["1.5"]]) {
    const r = spawnSync(demo, ["--map", ...args], {timeout: 5000})
    assert.equal(r.status, 1, args.join(" "))
    assert.equal(r.stdout.length, 0)
}
for (let width = 1; width <= 28; width++) {
    const bytes = compare.terrain(width)
    compare(28, 18)
    const map = Buffer.from(bytes)
    assert.ok(map.equals(execFileSync(demo, ["--map", String(width)], {timeout: 5000})))
    assert.equal(map.length, 36 + 3 * 80 * 3)
    assert.equal(map.toString("ascii", 0, 4), "FWTM")
    assert.deepEqual(Array.from({length: 7}, (_, i) => map.readInt32LE(4 + 4 * i)), [2, 80, 3, 1, 4, 0, 12])
    for (let i = 0; i < 240; i++) {
        const x = i % 80, flag = map[36 + 3 * i + 2]
        const ledge = x >= 20 && x < 20 + width
        const solid = x < 32 || x >= 48
        assert.equal(flag, i < 80 ? Number(ledge) * 2 : Number(solid))
    }
}
for (const args of [["0", "12"], ["29", "12"], ["13", "6"], ["13", "19"], ["-1", "9"],
                    ["1.5", "12"], ["4294967309", "12"], ["13"], ["13", "12", "extra"]]) {
    const r = spawnSync(demo, ["--json", ...args], {timeout: 5000})
    assert.equal(r.status, 1, args.join(" "))
    assert.equal(r.stdout.length, 0)
}

// Keep the native line intact. This also checks the JSON file downloaded by the page.
// Freeze the 336 compact downloads from the published v0.32.0 ledges.html,
// in press-major order with one newline after each JSON document.
const previous = createHash("sha256")
let comparisons = 0, largest = 0
for (let press = 7; press <= 18; press++) {
    const reference = compare(1, press).original
    for (let width = 1; width <= 28; width++) {
        const data = compare(width, press)
        const expected = execFileSync(demo, ["--json", String(width), String(press)], {timeout: 5000})
        previous.update(expected)
        assert.deepEqual(compare.reopen(expected), data)
        const length = api.ledge_compare(width, press, address, capacity)
        assert.equal(length, expected.length - 1)
        largest = Math.max(largest, length)
        assert.ok(Buffer.from(api.memory.buffer, address, length).equals(expected.subarray(0, -1)))
        assert.ok(expected.equals(Buffer.from(JSON.stringify(data) + "\n")), `Width ${width}, press ${press}`)
        assert.deepEqual(data.original, reference)
        assert.equal(data.first_difference, width <= 12 ? null : 12)
        const landing = data.trial.boundaries[12]
        assert.equal(landing.overlap, Math.max(0, Math.min(width - 12, 4)))
        assert.equal(landing.grounded, width > 12)
        assert.equal(data.trial.ticks[12].jump, width > 12 && press === 12 ? "press" : "none")
        for (const lane of [data.original, data.trial]) {
            assert.equal(lane.boundaries.length, 23)
            assert.equal(lane.ticks.length, 22)
            for (const [tick, step] of lane.ticks.entries()) {
                const from = lane.boundaries[tick], to = lane.boundaries[tick + 1]
                assert.equal(step.tick, tick)
                assert.equal(step.input, tick === 6 || tick === press ? 6 : 2)
                assert.equal(to.x, from.x + step.resolved.x)
                assert.equal(to.y, from.y + step.resolved.y)
            }
        }
        comparisons++
    }
}
assert.equal(previous.digest("hex"), "47e59d8d821dc30e8f093e0edbbaa2074eca9656e8c13313134680d5159f5a94")
checkRetries(compare, demo)
assert.equal(JSON.stringify(first), initial)
assert.deepEqual(compare(28, 12), first)
console.log("Largest report:", largest, "bytes of", capacity)
console.log(comparisons, "native reports match the Wasm comparisons and all 23 boundaries per lane.")
