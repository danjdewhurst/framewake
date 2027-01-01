// Offline Wasm host. The packaged Blood module owns the game, comparison,
// aggregate and reduced cases. The host owns directory and file access.
import {closeSync, constants, fstatSync, lstatSync, mkdirSync, openSync, readFileSync, readdirSync, readSync, writeFileSync} from "node:fs"
import {sep} from "node:path"
import {createProjects, PROJECT_CASE_LIMIT} from "../studio/project_engine.mjs"

// Let the filesystem resolve the same directory as readdir and mkdir.
// path.join would collapse ".." before following a preceding symlink.
const child = (dir, name) => dir + sep + name

function readCase(path) {
    let fd
    try {
        if (!lstatSync(path).isFile()) return null
        fd = openSync(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK)
        const stat = fstatSync(fd)
        if (!stat.isFile() || stat.size > PROJECT_CASE_LIMIT) return null
        const data = Buffer.alloc(stat.size + 1)
        let length = 0
        while (length < data.length) {
            const n = readSync(fd, data, length, data.length-length)
            if (!n) break
            length += n
        }
        return length === stat.size ? data.subarray(0, length) : null
    } catch { return null }
    finally { if (fd !== undefined) closeSync(fd) }
}

function* entries(dir) {
    // When a filesystem omits file types, Node's Dirent fallback can also
    // normalize the path. Check the type on the exact child path instead.
    const names = readdirSync(dir, {encoding: "buffer"})
    const decoder = new TextDecoder("utf-8", {fatal: true, ignoreBOM: true})
    for (const file of names.sort(Buffer.compare)) {
        const name = decoder.decode(file)
        if (name.endsWith(".fwcase")) yield {name, data: readCase(child(dir, name))}
    }
}

async function run(dir, out, studio = "target/framewake.html") {
    const file = readFileSync(studio)
    let wasm = file
    // A project from "framewake new" has its own game module.
    if (!studio.endsWith(".wasm")) {
        const match = file.toString("utf8").match(/id="projectWasm">([A-Za-z0-9+/=]+)<\/script>/)
        if (!match) throw new Error("Choose the offline Framewake Studio build or a game module.")
        wasm = Buffer.from(match[1], "base64")
    }
    const game = await createProjects(wasm)
    const report = game.runSuite(entries(dir))
    mkdirSync(out, {mode: 0o700})
    for (const [i, item] of report.cases.entries()) {
        if (item.repro) {
            if (item.artifact !== "failure-" + (i+1) + ".fwcase") throw new Error("Invalid artifact name.")
            writeFileSync(child(out, item.artifact), JSON.stringify(item.repro), {flag: "wx"})
        }
    }
    const text = JSON.stringify(report) + "\n"
    writeFileSync(child(out, "report.json"), text, {flag: "wx"})
    process.stdout.write(text)
    return report.failure ? 1 : report.missing ? 2 : 0
}

try {
    if (![4, 5].includes(process.argv.length))
        throw new Error("Usage: node tools/suite.mjs CASE_DIR NEW_REPORT_DIR [STUDIO_HTML|GAME_WASM]")
    process.exitCode = await run(...process.argv.slice(2))
} catch (error) {
    console.error(error.message)
    process.exitCode = 2
}
