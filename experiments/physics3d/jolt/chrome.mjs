import {readFileSync, writeFileSync} from "node:fs"
import {createRequire} from "node:module"
import {pathToFileURL} from "node:url"

const [work, target] = process.argv.slice(2)
const {chromium} = createRequire(work + "/package.json")("./package/index.js")
const read = name => readFileSync(work + "/" + name)
const html = `<!doctype html><meta charset=utf-8>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline' 'wasm-unsafe-eval'">
<title>Jolt headless probe</title>
<!-- ${read("LICENSE")} -->
<script>
const policy = new WebAssembly.Instance(new WebAssembly.Module(
    Uint8Array.from(atob("${read("policy.wasm").toString("base64")}"), c => c.charCodeAt(0)))).exports
policy.__wasm_call_ctors()
const ptr = policy.blood_alloc(2048, 4)
if (!ptr) throw Error("Blood allocation")
const scratch = new Uint32Array(policy.memory.buffer, ptr, 512)
var Module = {
    print: line => {
        console.log(line)
        if (line === "pass") {
            policy.blood_free(ptr, 2048)
            globalThis.complete = true
        }
    },
    onAbort: () => { globalThis.failed = true }
}
</script>
<script>${read(target + "/probe.js").toString().replaceAll("</script", "<\\/script")}</script>`
const path = work + "/" + target + ".html"
writeFileSync(path, html)
const browser = await chromium.launch({channel: "chrome", chromiumSandbox: true})
try {
    console.log(browser.version(), "HTML bytes", Buffer.byteLength(html))
    const context = await browser.newContext({offline: true})
    const page = await context.newPage()
    const requests = []
    page.on("request", r => requests.push(r.url()))
    page.on("console", msg => console.log(msg.text()))
    page.on("pageerror", err => console.error(err.message))
    const url = pathToFileURL(path).href
    await page.goto(url, {timeout: 120000})
    await page.waitForFunction(() => globalThis.complete || globalThis.failed, null, {timeout: 120000})
    if (requests.length !== 1 || requests[0] !== url) throw Error("Unexpected request")
    const size = await page.evaluate(() => {
        if (globalThis.failed) throw Error("probe failed")
        console.log("memory", trace.buffer.byteLength, policy.memory.buffer.byteLength)
        return trace.byteLength
    })
    const trace = Buffer.alloc(size)
    for (let i = 0; i < size; i += 1048576) {
        const part = await page.evaluate(i => globalThis.trace.subarray(i,i+1048576).toBase64(), i)
        trace.write(part, i, "base64")
    }
    writeFileSync(work + "/trace.bin", trace)
} finally {
    await browser.close()
}
