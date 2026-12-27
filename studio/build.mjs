// Bundle a self-contained HTML game. No server, package manager or CDN.
import {readFileSync, writeFileSync, realpathSync, existsSync, statSync} from "node:fs"
import {dirname, join, delimiter, resolve} from "node:path"
import {BYTES, createEngine} from "./engine.mjs"

const read = name => readFileSync(new URL(name, import.meta.url), "utf8")
const wasm = readFileSync("target/studio.wasm")
const engine = await createEngine(wasm)
function readScene(path) {
    const file = statSync(path)
    if (!file.isFile() || file.size > BYTES) throw new Error("Choose a recording up to 262,144 bytes.")
    return engine.open(readFileSync(path))
}
const source = process.argv[2] ? readScene(process.argv[2]) : engine.demo()
const output = process.argv[3] ?? "target/crossing.html"
if (process.argv[2] && resolve(output) === resolve(process.argv[2]))
    throw new Error("Choose a new destination for the game.")
const compiler = process.env.PATH.split(delimiter).map(dir => join(dir, "blood")).find(existsSync)
if (!compiler) throw new Error("Add the Blood 0.0.25 compiler to PATH to bundle its notices.")
const lib = dirname(realpathSync(compiler))
const licenses = ["LICENSE", "THIRD-PARTY-NOTICES.md", "UNICODE-LICENSE.txt"]
const notices = "Framewake\n" + read("../LICENSE") + "\nBlood 0.0.25\n" +
    licenses.map(name => readFileSync(join(lib, name), "utf8")).join("\n")
const template = read("player.html")
    .replace("@@CSS@@", () => read("player.css"))
    .replace("@@SCRIPT@@", () => [read("engine.mjs"), read("runtime.mjs"), read("player.mjs")].join("\n"))
    .replace("@@NOTICES@@", () => notices)
const html = template.replace("@@ENGINE@@", wasm.toString("base64"))
    .replace("@@DOCUMENT@@", Buffer.from(engine.save(source)).toString("base64"))
writeFileSync(output, html)
console.log("Saved " + output + " (" + Buffer.byteLength(html) + " bytes)")
