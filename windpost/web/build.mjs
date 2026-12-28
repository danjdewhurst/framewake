// Build from the repository root. Embed the pristine shell so saved routes
// cannot carry browser extensions or edits to the live DOM into a new file.
import {readFileSync} from "node:fs"
import {notices, savePage} from "../../studio/bundle.mjs"
import {createWorkshop} from "./engine.mjs"
import {pack} from "./pack.mjs"

const args = process.argv.slice(2)
if (args.length > 1 || args.some(arg => !arg.trim())) throw new Error("Expected one optional output path.")
const wasm = readFileSync("target/windpost.wasm")
if (WebAssembly.Module.imports(new WebAssembly.Module(wasm)).length)
    throw new Error("Windpost must work without host imports.")
const game = await createWorkshop(wasm)
game.paint(1, 46)
const read = name => readFileSync(new URL(name, import.meta.url), "utf8")
const escaped = notices.replaceAll("&", "&amp;").replaceAll("<", "&lt;")
const page = read("index.html")
    .replace("@@CSS@@", () => read("workshop.css"))
    .replace("@@NOTICES@@", () => escaped)
const code = ["engine.mjs", "../../studio/effects.mjs", "../../studio/movement.mjs", "pack.mjs", "rules.mjs", "app.mjs"].map(read).join("\n")
if (/<\/script\b/i.test(code)) throw new Error("Invalid inline script.")
savePage("target/windpost.html", pack(page, wasm.toString("base64"), code, null), args[0])
