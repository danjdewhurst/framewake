// Bundle one offline file from the checkout or from a generated project.
import {existsSync, readFileSync} from "node:fs"
import {createMote} from "./engine.mjs"

const args = process.argv.slice(2)
if (args.length > 1 || args.some(x => !x.trim())) throw new Error("Expected one optional output path.")
const wasm = readFileSync("target/mote.wasm")
if (WebAssembly.Module.imports(new WebAssembly.Module(wasm)).length)
    throw new Error("Mote must be self-contained.")
const game = await createMote(wasm)
game.pixels()

const vendor = new URL("../vendor/studio/bundle.mjs", import.meta.url)
const bundle = existsSync(vendor) ? vendor : new URL("../../studio/bundle.mjs", import.meta.url)
const {notices, savePage} = await import(bundle)
const read = name => readFileSync(new URL(name, import.meta.url), "utf8")
const parts = {
    CSS: read("pond.css"),
    SCRIPT: [read("engine.mjs"), read(new URL("frames.mjs", bundle)), read("runs.mjs"), read("pond.mjs")].join("\n"),
    WASM: wasm.toString("base64"),
    NOTICES: notices
}
const page = read("index.html").replace(/@@(CSS|SCRIPT|WASM|NOTICES)@@/g, (_, key) => parts[key])
savePage("target/mote.html", page, args[0])
