import {readFileSync} from "node:fs"
import {notices, savePage} from "../studio/bundle.mjs"
import {createGame} from "./engine.mjs"

const [destination, ...extra] = process.argv.slice(2)
if (extra.length || destination?.trim() === "") throw new Error("Usage: node tidewatch-web/build.mjs [new-file]")
const read = name => readFileSync(new URL(name, import.meta.url), "utf8")
const wasm = readFileSync("target/tidewatch.wasm")
const game = await createGame(wasm)
for (let district = 0; district < 5; ++district) {
    const run = game.demo(district)
    if (run.at(run.end)[214] !== 1) throw new Error("Invalid demo for " + game.title(district))
}
const html = read("game.html")
    .replace("@@CSS@@", () => read("game.css"))
    .replace("@@WASM@@", () => wasm.toString("base64"))
    .replace("@@SCRIPT@@", () => read("engine.mjs") + "\n" + read("game.mjs"))
    .replace("@@NOTICES@@", () => notices)
savePage("target/tidewatch.html", html, destination)
