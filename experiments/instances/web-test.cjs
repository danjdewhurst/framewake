const {chromium} = require("playwright")
const {join} = require("node:path")
const {pathToFileURL} = require("node:url")
const assert = require("node:assert/strict")

async function main() {
    const browser = await chromium.launch({
        channel:"chrome",chromiumSandbox:true
    })
    try {
        const page = await browser.newPage({offline:true})
        const url = pathToFileURL(process.argv[2] || join(__dirname,"target/instances.html")).href
        const errors = []
        page.on("pageerror",error => errors.push(error.message))
        page.on("request",request => { if (request.url() !== url) errors.push(request.url()) })
        await page.goto(url)
        const {samples,...evidence} = await page.evaluate(() => run())
        assert.deepEqual(errors,[])
        for (const sample of samples) console.log(JSON.stringify(sample))
        console.log(JSON.stringify({...evidence,chrome_version:browser.version()}))
    } finally {
        await browser.close()
    }
}
main().catch(error => { console.error(error); process.exitCode = 1 })
