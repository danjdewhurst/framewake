// Bundle a self-contained HTML game. No server, package manager or CDN.
import {readFileSync, statSync} from "node:fs"
import {BYTES, createEngine} from "./engine.mjs"

const args = process.argv.slice(2)
if (args.length > 2 || args.some(arg => !arg.trim()))
    throw new Error("Usage: node studio/build.mjs [recording [destination]]")
const [recording, destination] = args

const read = name => readFileSync(new URL(name, import.meta.url), "utf8")
const wasm = readFileSync("target/studio.wasm")
const engine = await createEngine(wasm)
function readScene(path) {
    const file = statSync(path)
    if (!file.isFile() || file.size > BYTES) throw new Error("Choose a recording up to 262,144 bytes.")
    return engine.open(readFileSync(path))
}
const source = recording ? readScene(recording) : engine.demo()
const {notices, savePage} = await import("./bundle.mjs")
const template = read("player.html")
    .replace("@@CSS@@", () => read("player.css"))
    .replace("@@SCRIPT@@", () => [read("engine.mjs"), read("effects.mjs"), read("runtime.mjs"), read("player.mjs")].join("\n"))
    .replace("@@NOTICES@@", () => notices)
const html = template.replace("@@ENGINE@@", wasm.toString("base64"))
    .replace("@@DOCUMENT@@", Buffer.from(engine.save(source)).toString("base64"))

savePage("target/crossing.html", html, destination)

if (!recording) {
    const modules = ["engine", "effects", "runtime", "project", "tracks", "movement", "inspector", "scene", "inputs", "editor"]
    const editor = read("editor.html")
        .replace("@@CSS@@", () => read("editor.css"))
        .replace("@@ENGINE@@", wasm.toString("base64"))
        .replace("@@TEMPLATE@@", Buffer.from(template).toString("base64"))
        .replace("@@NOTICES@@", () => notices)
        .replace("@@SCRIPT@@", () => modules.map(name => read(name + ".mjs")).join("\n"))
    savePage("target/framewake.html", editor)
}
