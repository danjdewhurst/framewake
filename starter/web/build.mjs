// Run from the workspace root, in this checkout or a generated project.
import {existsSync, readFileSync} from "node:fs"
import {createGame} from "./engine.mjs"

const args = process.argv.slice(2)
if (args.length > 1 || args.some(arg => !arg.trim())) throw new Error("Expected one optional output path.")
const wasm = readFileSync("target/firefly.wasm")
if (WebAssembly.Module.imports(new WebAssembly.Module(wasm)).length)
    throw new Error("Firefly must be self-contained.")
const game = await createGame(wasm)
game.paint()

const vendor = new URL("../vendor/studio/bundle.mjs", import.meta.url)
const bundle = existsSync(vendor) ? vendor : new URL("../../studio/bundle.mjs", import.meta.url)
const {notices, savePage} = await import(bundle)
const read = name => readFileSync(new URL(name, import.meta.url), "utf8")
// The page shares the same engine module as the standalone evidence reader.
const evidence = read("evidence.mjs").replace(/^import \{createGame\} from "\.\/engine\.mjs"\r?\n/, "")
const parts = {
    CSS: read("player.css"),
    SCRIPT: [read("engine.mjs"), evidence, read(new URL("effects.mjs", bundle)),
        read(new URL("frames.mjs", bundle)), read("inspector.mjs"), read("comparison.mjs"), read("player.mjs")].join("\n"),
    WASM: wasm.toString("base64"),
    NOTICES: notices
}
const page = read("player.html").replace(/@@(CSS|SCRIPT|WASM|NOTICES)@@/g, (_, key) => parts[key])
savePage("target/firefly.html", page, args[0])
