// Build an offline comparison. Catch an old module before publishing it.
import {readFileSync} from "node:fs"
import {notices, savePage} from "../../studio/bundle.mjs"
import {createLedgeTrial} from "./engine.mjs"

const args = process.argv.slice(2)
if (args.length > 1 || args.some(x => !x.trim())) throw new Error("Expected one optional output path.")
const wasm = readFileSync("target/ledges.wasm")
if (WebAssembly.Module.imports(new WebAssembly.Module(wasm)).length)
    throw new Error("Ledge lab must be self-contained.")
const {compare, terrain} = await createLedgeTrial(wasm)
if (compare(12, 12).first_difference !== null || compare(13, 12).trial.ticks[12].jump !== "press")
    throw new Error("Unexpected landing. Rebuild ledges.wasm.")

if (!Buffer.from(terrain(13)).subarray(0, 4).equals(Buffer.from("FWTM")))
    throw new Error("Unexpected terrain. Rebuild ledges.wasm.")

const read = name => readFileSync(new URL(name, import.meta.url), "utf8")
const parts = {
    CSS: read("lab.css"),
    SCRIPT: ["engine.mjs", "scene.mjs", "lab.mjs"].map(read).join("\n"),
    WASM: wasm.toString("base64"),
    NOTICES: notices
}
const page = read("index.html").replace(/@@(CSS|SCRIPT|WASM|NOTICES)@@/g, (_, key) => parts[key])
savePage("target/ledges.html", page, args[0])
