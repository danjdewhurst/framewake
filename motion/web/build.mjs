// Build a self-contained inspector. The release and the page share one fall.
import {readFileSync, statSync} from "node:fs"
import {Script} from "node:vm"
import {notices, savePage} from "../../studio/bundle.mjs"
import {createMotion} from "./engine.mjs"

const args = process.argv.slice(2)
if (!args.length || args.length > 2 || args.some(x => !x.trim()))
    throw new Error("Expected a fall.fwmr sample and an optional output file.")
const file = statSync(args[0])
if (!file.isFile() || file.size > 1_132_721) throw new Error("Use the fall saved by motion --record.")
const sample = readFileSync(args[0])
const wasm = readFileSync("target/motion.wasm")
if (WebAssembly.Module.imports(new WebAssembly.Module(wasm)).length)
    throw new Error("Motion must be self-contained.")
const engine = await createMotion(wasm)
const original = engine.open(sample)
const trial = engine.retry(sample, "grace", 1)
const {comparison: {differences: diff}, decisions} = engine.comparePair(sample, trial.bytes)
if (original.ticks !== 20 || original.poses[20].position.y !== 55 ||
    decisions.different_ticks !== 1 || decisions.first_difference?.tick !== 12 ||
    trial.poses[20].position.y !== 10 || trial.poses[12].next.jump !== "press" ||
    diff?.first !== 12 || diff.field !== "grace" || diff.count !== 9)
    throw new Error("Unexpected example. Rebuild motion.wasm and save a fresh fall.")

const read = name => readFileSync(new URL(name, import.meta.url), "utf8")
// Module workers on file: pages can reject a blob URL in browsers that
// support classic workers. Bundle the same engine without its module export.
const engineSource = read("engine.mjs").replace(/^export (?=async function createMotion\()/m, "")
const worker = '"use strict"\n' + engineSource + "\n" + read("worker.mjs")
new Script(worker)
const parts = {
    CSS: read("motion.css"),
    SCRIPT: read("scene.mjs") + "\n" + read("motion.mjs"),
    WORKER: worker,
    WASM: wasm.toString("base64"),
    SAMPLE: sample.toString("base64"),
    NOTICES: notices
}
const page = read("index.html").replace(/@@(CSS|SCRIPT|WORKER|WASM|SAMPLE|NOTICES)@@/g, (_, key) => parts[key])
savePage("target/motion.html", page, args[1])
