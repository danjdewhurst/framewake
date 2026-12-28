// After building target/mote.wasm, run node minimal/web/parity.mjs
// from the repository root or node web/parity.mjs from a generated project.
import assert from "node:assert/strict"
import {execFileSync} from "node:child_process"
import {cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync} from "node:fs"
import {tmpdir} from "node:os"
import {basename, join} from "node:path"
import {createMote} from "./engine.mjs"

// Each boundary has one JSON line followed by a complete raw RGBA frame.
const oracle = `namespace oracle

pub fn main() -> u8 {
    let s = mote.start()
    let pixels = Vec.filled((mote.WIDTH * mote.HEIGHT).to_u64(), 0u32)
    let bytes = Vec.with_capacity<u8>(pixels.len() * 4)
    provide { std.sys.SystemStdio } {
        std.sys.Stdio.write_out("[\${mote.WIDTH},\${mote.HEIGHT},\${mote.DEMO_TICKS}]\\n") ?? return 2
        for tick in 0u64..=mote.DEMO_TICKS {
            let input = mote.demo(tick)
            if s.tick != tick || !motescene.paint(s, mut pixels) { return 1 }
            let keys = "\${input.left},\${input.right},\${input.up},\${input.down}"
            std.sys.Stdio.write_out("[\${s.tick},\${s.position.x},\${s.position.y},\${s.lit},\${s.won()},$keys]\\n") ?? return 2
            bytes.clear()
            for pixel in pixels { bytes.push_u32_le(pixel) }
            std.sys.Stdio.write_out(bytes) ?? return 2
            if tick < mote.DEMO_TICKS && !s.step(input) { return 1 }
        }
    }
    if s.won() { 0 } else { 1 }
}
`

function nativeDemo() {
    const dir = mkdtempSync(join(tmpdir(), "mote-parity-"))
    try {
        const cwd = join(dir, "source")
        mkdirSync(cwd)
        const packages = existsSync("vendor/engine")
            ? ["vendor/engine", "vendor/draw", "game", "scene"]
            : ["engine", "draw", "minimal/game", "minimal/scene"]
        for (const path of packages) cpSync(path, join(cwd, basename(path)), {recursive: true})
        writeFileSync(join(cwd, "workspace.blood"),
            'Workspace { toolchain: "0.0.25", members: ["engine", "draw", "game", "scene", "oracle"] }\n')
        mkdirSync(join(cwd, "oracle"))
        writeFileSync(join(cwd, "oracle/package.blood"), `Package {
    name: "oracle"
    entry: "oracle.main"
    deps: [Dep { name: "mote" }, Dep { name: "motescene" }]
    caps: [.Stdio]
}\n`)
        writeFileSync(join(cwd, "oracle/main.blood"), oracle)
        // Blood requires a cache outside the workspace. Remove both after the comparison.
        const env = {...process.env, XDG_CACHE_HOME: join(dir, "cache")}
        return execFileSync("blood", ["run", "oracle.main", "--release"],
            {cwd, env, timeout: 180000, maxBuffer: 64 * 1024 * 1024})
    } finally {
        rmSync(dir, {recursive: true, force: true})
    }
}

const game = await createMote(readFileSync("target/mote.wasm"))
const native = nativeDemo()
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
const scans = [80, 79, 82, 81]
let held = scans.map(() => false)
let elapsed = 0
for (let tick = 0; tick <= ticks; tick++) {
    const [boundary, x, y, lit, won, ...input] = line()
    assert.equal(boundary, tick)
    assert.deepEqual(game.state(), {tick, x, y, lit, won, focused: true}, `State at tick ${tick}`)
    const end = offset + width * height * 4
    assert.ok(native.subarray(offset, end).equals(Buffer.from(game.pixels())), `RGBA mismatch at tick ${tick}`)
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
assert.equal(offset, native.length)
console.log(ticks + 1, "Mote states and RGBA frames matched native output.")
