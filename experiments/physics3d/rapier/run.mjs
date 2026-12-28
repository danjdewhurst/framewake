import {readFileSync} from "node:fs"
import {resolve} from "node:path"
import {createRequire} from "node:module"

const cache = resolve(process.argv[2])
const require = createRequire(cache + "/package.json")
const {build} = require("esbuild")
const start = performance.now()
const {outputFiles: [bundle]} = await build({
    stdin: {contents: readFileSync("fixture.mjs", "utf8"), resolveDir: cache},
    format: "iife", globalName: "probe", bundle: true, write: false, minify: true,
    loader: {".wasm": "binary"},
    plugins: [{name: "wasm", setup(ctx) {
        ctx.onLoad({filter: /rapier_wasm3d\.js$/}, ({path}) => ({contents:
            readFileSync(path, "utf8").replace('import * as wasm from "./rapier_wasm3d_bg.wasm";', `
                import bytes from "./rapier_wasm3d_bg.wasm"
                import * as glue from "./rapier_wasm3d_bg.js"
                const wasm = new WebAssembly.Instance(new WebAssembly.Module(bytes),
                    {"./rapier_wasm3d_bg.js": glue}).exports
                globalThis.rapierMemory = wasm.memory
            `)
        }))
    }}],
})
console.log("bundle", bundle.contents.length, performance.now() - start)

function execute([source, base64]) {
    const fixture = Function(source + ";return probe")()
    const bytes = Uint8Array.from(atob(base64), c => c.charCodeAt(0))
    const api = new WebAssembly.Instance(new WebAssembly.Module(bytes)).exports
    return fixture.run(api)
}

const {chromium} = require("playwright-core")
const browser = await chromium.launch({channel: "chrome", chromiumSandbox: true})
try {
    const context = await browser.newContext({offline: true})
    const page = await context.newPage()
    let anchor
    for (const mode of ["dev", "release"]) {
        const args = [bundle.text, readFileSync(cache + "/" + mode + ".wasm").toString("base64")]
        const node = execute(args)
        console.log("node", process.version, mode, JSON.stringify(node.summary))
        anchor ??= node
        const ticks = anchor.reference.length - 1
        if (node !== anchor) {
            for (let t = 1; t <= ticks; t++) {
                anchor.compare(anchor.reference[t], node.reference[t], t, "node dev vs node " + mode)
            }
            anchor.compareFork(anchor.fork, node.fork, "node dev vs node " + mode)
            console.log("node dev vs node", mode, "matched ticks", ticks, "fork", node.fork.length)
        }
        const chrome = await page.evaluateHandle(execute, args)
        console.log("chrome", browser.version(), mode, JSON.stringify(await chrome.evaluate(r => r.summary)))
        // Transfer bounded chunks of raw row bytes. JSON numbers would lose signed zero.
        for (let first = 1; first <= ticks; first += 100) {
            const chunk = await chrome.evaluate(({reference}, start) =>
                reference.slice(start, start + 100).map(row => new Uint8Array(row.buffer).toBase64()), first)
            for (let i = 0; i < Math.min(100, ticks - first + 1); i++) {
                const row = new Uint32Array(Uint8Array.fromBase64(chunk[i]).buffer)
                anchor.compare(anchor.reference[first + i], row, first + i, "node dev vs chrome " + mode)
            }
        }
        const fork = await chrome.evaluate(({fork}) => fork.map(row => new Uint8Array(row.buffer).toBase64()))
        anchor.compareFork(anchor.fork, fork.map(s => new Uint32Array(Uint8Array.fromBase64(s).buffer)),
            "node dev vs chrome " + mode)
        await chrome.dispose()
        console.log("node dev vs chrome", mode, "matched ticks", ticks, "fork", fork.length)
    }
} finally {
    await browser.close()
}
