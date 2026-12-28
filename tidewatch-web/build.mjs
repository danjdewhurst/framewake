import {readFileSync, statSync} from "node:fs"
import {notices, savePage} from "../studio/bundle.mjs"
import {createGame, MAX_PACK_BYTES} from "./engine.mjs"
import {gamePage} from "./page.mjs"

const args = process.argv.slice(2)
if (args.length > 2 || args.some(arg => !arg.trim()))
    throw new Error("Usage: node tidewatch-web/build.mjs [new-file [pack.twap]]")
const [destination, path] = args
const read = name => readFileSync(new URL(name, import.meta.url), "utf8")
const wasm = readFileSync("target/tidewatch.wasm")
const game = await createGame(wasm)
if (path) {
    const file = statSync(path)
    if (!file.isFile() || file.size > MAX_PACK_BYTES) throw new Error("Choose a Tidewatch asset pack.")
    game.usePack(readFileSync(path))
}
for (let district = 0; district < 5; ++district) {
    const run = game.demo(district)
    if (run.at(run.end)[214] !== 1) throw new Error("Invalid demo for " + game.title(district))
}
const shell = read("game.html")
    .replace("@@CSS@@", () => read("game.css"))
    .replace("@@SCRIPT@@", () => ["engine", "page", "workshop", "turns", "game"].map(id => read(id + ".mjs")).join("\n"))
    .replace("@@NOTICES@@", () => notices)
const html = gamePage(Buffer.from(shell).toString("base64"), wasm.toString("base64"),
    path ? Buffer.from(game.pack()).toString("base64") : "")
savePage("target/tidewatch.html", html, destination)
