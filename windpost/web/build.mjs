// Build from the repository root. Embed the pristine shell so saved routes
// cannot carry browser extensions or edits to the live DOM into a new file.
import {closeSync, constants, fstatSync, openSync, readFileSync, readSync} from "node:fs"
import {notices, savePage} from "../../studio/bundle.mjs"
import {createWorkshop, MAX_PACK_BYTES} from "./engine.mjs"
import {pack} from "./pack.mjs"

const args = process.argv.slice(2)
if (args.length > 2 || args.some(arg => !arg.trim()))
    throw new Error("Usage: node windpost/web/build.mjs [NEW_OUTPUT.html [PACK.wpap]]")
const [destination, path] = args

function readPack(path) {
    // Inspect the opened file, avoid blocking on FIFOs and bound reads even if it grows.
    const fd = openSync(path, constants.O_RDONLY | constants.O_NONBLOCK)
    try {
        const file = fstatSync(fd)
        if (!file.isFile() || file.size > MAX_PACK_BYTES) throw new Error("Expected a Windpost pack file.")
        const bytes = Buffer.alloc(file.size + 1)
        let size = 0
        while (size < bytes.length) {
            const count = readSync(fd, bytes, size, bytes.length - size)
            if (!count) break
            size += count
        }
        if (size !== file.size) throw new Error("Windpost pack size changed while reading.")
        return bytes.subarray(0, size)
    } finally {
        closeSync(fd)
    }
}

const wasm = readFileSync("target/windpost.wasm")
const module = new WebAssembly.Module(wasm)
if (WebAssembly.Module.imports(module).length)
    throw new Error("Windpost must work without host imports.")
// Older builds still read historical routes but cannot power this inspector.
if (!WebAssembly.Module.exports(module).some(e => e.kind === "function" && e.name === "post_jump"))
    throw new Error("Rebuild Windpost WebAssembly for jump reports.")
const game = await createWorkshop(wasm)
let assets = null
if (path) {
    const bytes = readPack(path)
    if (!game.loadAssets(bytes)) throw new Error("Invalid Windpost asset pack.")
    assets = bytes.toString("base64")
}
game.paint(1, 46)
const read = name => readFileSync(new URL(name, import.meta.url), "utf8")
const escaped = notices.replaceAll("&", "&amp;").replaceAll("<", "&lt;")
const page = read("index.html")
    .replace("@@CSS@@", () => read("workshop.css"))
    .replace("@@NOTICES@@", () => escaped)
const code = ["engine.mjs", "../../studio/effects.mjs", "../../studio/movement.mjs",
    "pack.mjs", "rules.mjs", "art.mjs", "app.mjs"].map(read).join("\n")
if (/<\/script\b/i.test(code)) throw new Error("Invalid inline script.")
savePage("target/windpost.html", pack(page, wasm.toString("base64"), code, null, assets), destination)
