// After building target/mote.wasm, run node minimal/web/parity.mjs
// from the repository root or node web/parity.mjs from a generated project.
import assert from "node:assert/strict"
import {execFileSync, spawnSync} from "node:child_process"
import {cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync} from "node:fs"
import {tmpdir} from "node:os"
import {basename, join, resolve} from "node:path"
import {createMote, parseReport} from "./engine.mjs"

// Convert only the lit fields back to decimal integers when comparing the
// complete native JSON line. JSON.stringify cannot emit BigInt directly.
function reportLine(data) {
    const text = JSON.stringify(data, (_, value) => typeof value === "bigint" ? String(value) : value)
    return text.replace(/"lit":"(\d+)"/g, '"lit":$1') + "\n"
}

// Prefix the demo with a historical tape whose hero never moved. This
// gives us two unpaired steps even when the edited game starts by waiting.
// Each demo boundary has one JSON line followed by a complete raw RGBA frame.
const oracle = `namespace oracle

pub fn main() -> u8 {
    let s = mote.start()
    let pixels = Vec.filled((mote.WIDTH * mote.HEIGHT).to_u64(), 0u32)
    let bytes = Vec.with_capacity<u8>(pixels.len() * 4)
    let past = mote.start()
    let old = motetape.Tape.new()
    for i in 0u64..mote.DEMO_TICKS + 2 {
        past.tick += 1
        if !old.record(mote.demo(i), past) { return 1 }
    }
    let .Some(history) = old.encode() else { return 1 }
    provide { std.sys.SystemStdio } {
        std.sys.Stdio.write_out("\${history.len()}\\n") ?? return 2
        std.sys.Stdio.write_out(history) ?? return 2
        // The moved view must render its own pond, even when the same
        // controls stop early in the ordinary replay.
        let id = mote.LAMPS - 1
        let .Some(at) = mote.lamp(id) else { return 1 }
        let x = if at.x == 0 { 1 } else { 0 }
        let .Some(change) = mote.LanternMove.new(id, x, 0) else { return 1 }
        let .Some(moved) = old.move_lamp(change) else { return 1 }
        if !motescene.paint_with(moved.current(), .Some(change), mut pixels) { return 1 }
        std.sys.Stdio.write_out("[$id,$x,\${moved.end()}]\\n") ?? return 2
        for pixel in pixels { bytes.push_u32_le(pixel) }
        std.sys.Stdio.write_out(bytes) ?? return 2
        std.sys.Stdio.write_out("[\${mote.WIDTH},\${mote.HEIGHT},\${mote.DEMO_TICKS}]\\n") ?? return 2
        for tick in 0u64..=mote.DEMO_TICKS {
            let input = mote.demo(tick)
            if s.tick != tick || !motescene.paint(s, mut pixels) { return 1 }
            let keys = "\${input.left},\${input.right},\${input.up},\${input.down}"
            std.sys.Stdio.write_out("[\${s.tick},\${s.position.x},\${s.position.y},\\\"\${s.lit}\\\",\${s.won()},$keys]\\n") ?? return 2
            bytes.clear()
            for pixel in pixels { bytes.push_u32_le(pixel) }
            std.sys.Stdio.write_out(bytes) ?? return 2
            if tick < mote.DEMO_TICKS && !s.step(input) { return 1 }
        }
    }
    if s.won() { 0 } else { 1 }
}
`

function nativeDemo(game) {
    const dir = mkdtempSync(join(tmpdir(), "mote-parity-"))
    try {
        const cwd = join(dir, "source")
        mkdirSync(cwd)
        const packages = existsSync("vendor/engine")
            ? ["vendor/engine", "vendor/draw", "game", "scene", "recording", "headless"]
            : ["engine", "draw", "minimal/game", "minimal/scene", "minimal/recording", "minimal/headless"]
        for (const path of packages) cpSync(path, join(cwd, basename(path)), {recursive: true})
        writeFileSync(join(cwd, "workspace.blood"),
            'Workspace { toolchain: "0.0.25", members: ["engine", "draw", "game", "scene", "recording", "headless", "oracle"] }\n')
        mkdirSync(join(cwd, "oracle"))
        writeFileSync(join(cwd, "oracle/package.blood"), `Package {
    name: "oracle"
    entry: "oracle.main"
    deps: [Dep { name: "mote" }, Dep { name: "motescene" }, Dep { name: "motetape" }]
    caps: [.Stdio]
}\n`)
        writeFileSync(join(cwd, "oracle/main.blood"), oracle)
        // Blood requires a cache outside the workspace. Remove both after the comparison.
        const env = {...process.env, XDG_CACHE_HOME: join(dir, "cache")}
        const options = {cwd, env, timeout: 180000, maxBuffer: 64 * 1024 * 1024}
        const demo = join(dir, "demo")
        execFileSync("blood", ["build", "demo.main", "--release", "-o", demo], options)
        const recording = execFileSync(demo, ["--record"], options)
        const path = join(dir, "demo.mote")
        writeFileSync(path, recording)
        function checkDiff(left, right, preview) {
            const expected = parseReport(execFileSync(demo, ["--diff", left, right], options).toString())
            const a = readFileSync(left), b = readFileSync(right)
            assert.deepEqual(game.diff(a, b), expected)
            assert.deepEqual(preview ?? game.openPair(a, b), expected)
            const boundaries = new Set([0, expected.common_through, expected.left_end, expected.right_end,
                                        expected.state.first, expected.state.last, expected.input.first])
            if (expected.left_end !== expected.right_end) boundaries.add(expected.common_through + 1)
            for (const boundary of boundaries) {
                if (boundary === null) continue
                const args = ["--diff-at", left, right, String(boundary)]
                assert.equal(reportLine(game.pairAt(boundary)), execFileSync(demo, args, options).toString(),
                    `Stored pair at boundary ${boundary}`)
                if (boundary > expected.common_through) {
                    assert.throws(() => game.pairGap(boundary), RangeError)
                    continue
                }
                const search = ["--next-gap", left, right, String(boundary)]
                assert.equal(reportLine(game.pairGap(boundary)), execFileSync(demo, search, options).toString(),
                    `Stored gaps from boundary ${boundary}`)
            }
            game.closePair()
        }
        function check(file) {
            checkDiff(file, path)
            checkDiff(path, file)
            const expected = parseReport(execFileSync(demo, ["--compare", file], options).toString())
            const bytes = readFileSync(file)
            const rules = parseReport(execFileSync(demo, ["--rules", file], options).toString())
            assert.deepEqual(game.rules(bytes), rules)
            if (file === path) {
                assert.equal(rules.equal, true)
                assert.deepEqual(rules.recorded, rules.current)
            }
            const report = game.open(bytes)
            assert.deepEqual(report, expected)
            assert.ok(bytes.equals(game.save("original")))
            const boundaries = new Set([0, Math.floor(report.original_end / 2), report.original_end,
                                        report.first, report.last, report.compared_through])
            if (report.unmatched_original) boundaries.add(report.compared_through + 1)
            for (const boundary of boundaries) {
                if (boundary === null) continue
                const args = ["--inspect", file, String(boundary)]
                assert.deepEqual(game.inspect(boundary), parseReport(execFileSync(demo, args, options).toString()))
                const explanation = execFileSync(demo, ["--explain", file, String(boundary)], options)
                assert.equal(reportLine(game.explain(boundary)), explanation.toString(),
                    `Explanation at boundary ${boundary}`)
            }
            // The last shared input can precede a win in just one build.
            // Leave a distinct live flight so resetting to spawn cannot
            // pass as a successful discard.
            if (report.compared_through > 0) {
                const at = report.compared_through - 1
                game.event(80)
                game.advance(17)
                game.event(-80)
                game.event(513)
                assert.equal(game.state().tick, 1)
                const prior = game.save()
                for (const input of ["right", "still"]) {
                    const retry = execFileSync(demo, ["--retry", file, String(at), input], options)
                    const branch = join(dir, "retry.mote")
                    writeFileSync(branch, retry)
                    checkDiff(file, branch)
                    assert.ok(game.canTake(at))
                    game.takeControl(at)
                    game.event(512)
                    game.advance(0)
                    if (input === "right") game.event(79)
                    game.advance(17)
                    if (input === "right") game.event(-79)
                    game.event(513)
                    assert.ok(retry.equals(game.save()), "Wasm trial differs from native retry: " + input)
                    assert.deepEqual(game.save("previous"), prior)
                    game.finishTrial(false)
                    assert.deepEqual(game.save(), prior)
                    assert.ok(bytes.equals(game.save("original")))
                }
                game.event(512)
                game.event(21)
                game.advance(0)
            }
            return report
        }
        if (process.argv[2]) check(resolve(process.argv[2]))
        // Preserve the original 64 MiB demo budget. The moved view adds one
        // RGBA frame and a short header, even when the demo fills the budget.
        const extraFrame = Math.min(options.maxBuffer, game.width * game.height * 4 + 128)
        const native = execFileSync("blood", ["run", "oracle.main", "--release"],
            {...options, maxBuffer: options.maxBuffer + extraFrame})
        const start = native.indexOf(10) + 1
        const end = start + Number(native.toString("ascii", 0, start - 1))
        assert.ok(start > 0 && end > start && end < native.length)
        const historical = join(dir, "historical.mote")
        writeFileSync(historical, native.subarray(start, end))
        const past = check(historical)
        assert.equal(past.unmatched_original, 2)
        function rejectReplacement(index, name, mask, message) {
            const result = spawnSync(demo, ["--replace", historical, String(index), name], options)
            assert.equal(result.status, 1)
            assert.equal(result.stdout.length, 0)
            assert.match(result.stderr.toString(), message)
            assert.throws(() => game.replaceInput(index, mask), RangeError)
        }
        rejectReplacement(-1, "left", 1, /nonnegative/)
        rejectReplacement(2 ** 32, "left", 1, /no input/)
        rejectReplacement(0, "sideways", 16, /expected still/)
        // A custom demo may hold left after its win. Avoid testing a no-op here.
        if (savedMask(past.replay_end) === 1) rejectReplacement(past.replay_end, "right", 2, /unreachable/)
        else rejectReplacement(past.replay_end, "left", 1, /unreachable/)
        rejectReplacement(past.original_end, "left", 1, /no input/)
        const directions = {
            still: 0, left: 1, right: 2, up: 4, down: 8,
            "up-left": 5, "up-right": 6, "down-left": 9, "down-right": 10
        }
        function savedMask(index) {
            const {left, right, up, down} = game.inspect(index).input
            return left | right << 1 | up << 2 | down << 3
        }
        for (const [name, mask] of Object.entries(directions)) {
            let index = 0
            if (mask === savedMask(0)) {
                rejectReplacement(0, name, mask, /unchanged/)
                index = past.replay_end - 1
                if (mask === savedMask(index)) continue
            }
            const expected = execFileSync(demo, ["--replace", historical, String(index), name], options)
            assert.ok(expected.equals(game.replaceInput(index, mask)), `Replacement at ${index}: ${name}`)
        }
        const frame = native.indexOf(10, end) + 1
        assert.ok(frame > end)
        const [lamp, x, boundary] = JSON.parse(native.toString("ascii", end, frame))
        const replay = execFileSync(demo, ["--replay", historical], options)
        const moved = execFileSync(demo, ["--move-lamp", historical, String(lamp), String(x), "0"], options)
        const preview = game.openLampTrial(lamp, x, 0)
        assert.equal(preview.right_end, boundary)
        assert.ok(recording.equals(replay) && replay.equals(game.save("replay")))
        assert.ok(moved.equals(game.save("lamp")))
        const shared = Math.min(preview.left_end, preview.right_end)
        const endOfPair = Math.max(preview.left_end, preview.right_end)
        for (const at of new Set([0, Math.min(1, shared), shared, endOfPair])) {
            const args = ["--explain-lamp", historical, String(lamp), String(x), "0", String(at)]
            assert.equal(reportLine(game.lampEvidence(at)), execFileSync(demo, args, options).toString(),
                `Lantern check at boundary ${at}`)
        }
        assert.throws(() => game.lampEvidence(endOfPair + 1), RangeError)
        const next = frame + game.width * game.height * 4
        assert.ok(native.subarray(frame, next).equals(Buffer.from(game.pairPixels("right", boundary))),
            "Native and Wasm lantern views differ")
        const trial = join(dir, "lamp.mote")
        writeFileSync(trial, moved)
        checkDiff(path, trial, preview)
        assert.ok(native.subarray(start, end).equals(game.save("original")))
        check(path)
        return {native: native.subarray(next), recording}
    } finally {
        rmSync(dir, {recursive: true, force: true})
    }
}

const game = await createMote(readFileSync("target/mote.wasm"))
const {native, recording} = nativeDemo(game)
let offset = 0
function line() {
    const end = native.indexOf(10, offset)
    assert.ok(end >= 0, "Incomplete native demo")
    const values = JSON.parse(native.toString("utf8", offset, end))
    offset = end + 1
    return values
}

const [width, height, ticks] = line()
assert.deepEqual([game.width, game.height], [width, height])
game.openPair(recording, recording)
const scans = [80, 79, 82, 81]
let held = scans.map(() => false)
let elapsed = 0
for (let tick = 0; tick <= ticks; tick++) {
    const [boundary, x, y, mask, won, ...input] = line()
    const lit = Number.isSafeInteger(Number(mask)) ? Number(mask) : BigInt(mask)
    assert.equal(boundary, tick)
    assert.deepEqual(game.state(), {tick, x, y, lit, won, focused: true}, `State at tick ${tick}`)
    const end = offset + width * height * 4
    const frame = native.subarray(offset, end)
    assert.ok(frame.equals(Buffer.from(game.pixels())), `RGBA mismatch at tick ${tick}`)
    for (const side of ["left", "right"])
        assert.ok(frame.equals(Buffer.from(game.pairPixels(side, tick))), `${side} RGBA mismatch at tick ${tick}`)
    const sample = game.inspect(tick)
    for (const side of ["original", "replay"]) {
        assert.deepEqual(sample[side], {tick, x, y, lit, won})
        assert.ok(frame.equals(Buffer.from(game.recordingPixels(side, tick))), `${side} RGBA mismatch at tick ${tick}`)
    }
    const [left, right, up, down] = input
    assert.deepEqual(sample.input, tick === ticks ? null : {left, right, up, down})
    assert.deepEqual(sample.replay_input, sample.input)
    offset = end
    if (tick === ticks) break
    scans.forEach((scan, i) => {
        if (input[i] !== held[i]) game.event(input[i] ? scan : -scan)
    })
    held = input
    const next = Math.ceil((tick + 1) * 1000 / 60)
    game.advance(next - elapsed)
    elapsed = next
}
game.closePair()
assert.equal(offset, native.length)
for (const side of ["live", "original", "replay"]) assert.ok(recording.equals(game.save(side)), side)
console.log(ticks + 1, "Mote states and RGBA frames matched native output. Recording and CLI reports matched.")
