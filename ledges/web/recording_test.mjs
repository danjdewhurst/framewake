// Compare the same verified files through Wasm and the standalone Linux tool.
import assert from "node:assert/strict"
import {execFileSync, spawnSync} from "node:child_process"
import {existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync} from "node:fs"
import {tmpdir} from "node:os"
import {join} from "node:path"
import {createLedgeTrial} from "./engine.mjs"

const motion = process.argv[2] ?? "target/motion"
const compare = await createLedgeTrial(readFileSync("target/ledges.wasm"))
const dir = mkdtempSync(join(tmpdir(), "ledge-recording-"))
const source = join(dir, "jump.json")
const run = (...args) => execFileSync(motion, args, {timeout: 5000})
const encode = report => Buffer.from(JSON.stringify(report) + "\n")
const original = encode(compare(13, 11))
const pending = compare.retry(original, "buffer", 1)
const reports = [
    compare(12, 12), compare(13, 12), pending,
    compare.retry(encode(compare(13, 13)), "grace", 1),
    compare.retry(encode(pending), "grace", 0),
]

function checkLane(path, lane) {
    for (const p of lane.boundaries) {
        const pose = JSON.parse(run("--inspect", path, String(p.boundary)))
        assert.deepEqual(pose.position, {x: p.x, y: p.y})
        for (const key of ["velocity", "grounded", "ceiling", "wall", "jumped", "grace", "pending"])
            assert.deepEqual(pose[key], p[key])
        const tick = lane.ticks[p.boundary]
        if (!tick) {
            assert.equal(pose.next, null)
            continue
        }
        const {left, right, jump} = pose.next.input
        const input = Number(left) + 2 * Number(right) + 4 * Number(jump)
        assert.deepEqual({...pose.next, input}, tick)
    }
}

try {
    for (const [i, report] of reports.entries()) {
        const bytes = encode(report)
        writeFileSync(source, bytes)
        const a = compare.recording(bytes, "A")
        const b = compare.recording(bytes, "B")
        // Each returned buffer must survive writes to the shared Wasm region.
        compare(28, 18)
        const files = []
        for (const [side, data, lane] of [["A", a, report.original], ["B", b, report.trial]]) {
            const path = join(dir, i + side + ".fwmr")
            run("--from-lab", source, side, path)
            assert.deepEqual(readFileSync(path), Buffer.from(data))
            checkLane(path, lane)
            files.push(path)
        }
        const delta = JSON.parse(run("--compare", ...files))
        assert.equal(delta.common_through, 22)
        assert.equal(delta.differences?.first ?? null, report.first_difference)
        const changed = report.original.ticks
            .map(({tick, jump}, t) => ({tick, a: jump, b: report.trial.ticks[t].jump}))
            .filter(d => d.a !== d.b)
        assert.deepEqual(JSON.parse(run("--compare-jumps", ...files)), {
            compared_ticks: 22, unmatched_a: 0, unmatched_b: 0,
            first_difference: changed[0] ?? null, last_difference: changed.at(-1)?.tick ?? null,
            different_ticks: changed.length
        })
        assert.deepEqual(readFileSync(source), bytes)
    }
    const unused = join(dir, "unused.fwmr")
    writeFileSync(source, original)
    const alias = spawnSync(motion, ["--from-lab", source, "B", source], {timeout: 5000})
    assert.equal(alias.status, 1)
    assert.deepEqual(readFileSync(source), original)

    // The other runner belongs to the same evidence, even when exporting A alone.
    const edited = JSON.parse(original)
    edited.trial.boundaries.at(-1).x++
    for (const [bytes, side] of [[original, "C"], [Buffer.from("{}"), "A"],
        [Buffer.alloc(16385), "B"], [encode(edited), "A"]]) {
        writeFileSync(source, bytes)
        assert.throws(() => compare.recording(bytes, side))
        const bad = spawnSync(motion, ["--from-lab", source, side, unused], {timeout: 5000})
        assert.equal(bad.status, 1)
        assert.equal(bad.stdout.length, 0)
        assert.ok(!existsSync(unused))
        assert.deepEqual(readFileSync(source), bytes)
    }
    assert.deepEqual(compare.recording(original, "B"), compare.recording(encode(pending), "A"))
    console.log("Ten lane exports matched native FWMR, every pose and decision, with invalid-file recovery.")
} finally {
    rmSync(dir, {recursive: true, force: true})
}
