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
    for (const mode of ["dev", "release"]) {
        const args = [bundle.text, readFileSync(cache + "/" + mode + ".wasm").toString("base64")]
        console.log("node", process.version, mode, execute(args))
        console.log("chrome", browser.version(), mode, await page.evaluate(execute, args))
    }
} finally {
    await browser.close()
}
