// Offline Wasm host. The packaged Blood module owns the game, comparison,
// aggregate and reduced cases. The host owns directory and file access.
import {closeSync, constants, fstatSync, mkdirSync, openSync, readFileSync, readdirSync, readSync, writeFileSync} from "node:fs"
import {join} from "node:path"
import {createProjects, PROJECT_CASE_LIMIT} from "../studio/project_engine.mjs"

function readCase(path) {
    let fd
    try {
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
    const names = readdirSync(dir, {encoding: "buffer", withFileTypes: true})
    const decoder = new TextDecoder("utf-8", {fatal: true, ignoreBOM: true})
    for (const file of names.sort((a, b) => Buffer.compare(a.name, b.name))) {
        const name = decoder.decode(file.name)
        if (name.endsWith(".fwcase")) yield {name, data: file.isFile() ? readCase(join(dir, name)) : null}
    }
}

async function run(dir, out, studio = "target/framewake.html") {
    const html = readFileSync(studio, "utf8")
    const match = html.match(/id="projectWasm">([A-Za-z0-9+/=]+)<\/script>/)
    if (!match) throw new Error("Choose the offline Framewake Studio build.")
    const game = await createProjects(Buffer.from(match[1], "base64"))
    const report = game.runSuite(entries(dir))
    mkdirSync(out, {mode: 0o700})
    for (const [i, item] of report.cases.entries()) {
        if (item.repro) {
            if (item.artifact !== "failure-" + (i+1) + ".fwcase") throw new Error("Invalid artifact name.")
            writeFileSync(join(out, item.artifact), JSON.stringify(item.repro), {flag: "wx"})
        }
    }
    const text = JSON.stringify(report) + "\n"
    writeFileSync(join(out, "report.json"), text, {flag: "wx"})
    process.stdout.write(text)
    return report.failure ? 1 : report.missing ? 2 : 0
}

try {
    if (![4, 5].includes(process.argv.length))
        throw new Error("Usage: node tools/suite.mjs CASE_DIR NEW_REPORT_DIR [STUDIO_HTML]")
    process.exitCode = await run(...process.argv.slice(2))
} catch (error) {
    console.error(error.message)
    process.exitCode = 2
}
