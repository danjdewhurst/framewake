// Run against the packaged file, with no server or external dependencies at runtime.
const assert = require("node:assert/strict")
const {mkdirSync} = require("node:fs")
const {join} = require("node:path")
const {pathToFileURL} = require("node:url")
const {chromium} = require("playwright")

const captures = process.argv[2]
if (captures) mkdirSync(captures,{recursive:true})
const url = pathToFileURL(join(__dirname,"target/hangar.html")).href

async function open(browser, mobile) {
    const page = await browser.newPage({
        viewport:mobile ? {width:390,height:844} : {width:1180,height:840},
        deviceScaleFactor:mobile ? 2 : 1, isMobile:mobile, hasTouch:mobile, offline:true
    })
    const errors = []
    page.on("pageerror", error => errors.push(error.message))
    page.on("request", request => { if (request.url() !== url) errors.push(request.url()) })
    await page.addInitScript(() => {
        const proto = WebGL2RenderingContext.prototype
        window.calls = {}
        for (const name of ["bufferData","texImage2D","drawElements","deleteBuffer",
                            "deleteTexture","deleteVertexArray","deleteProgram"]) {
            const original = proto[name]
            calls[name] = 0
            proto[name] = function(...args) {
                calls[name]++
                return original.apply(this,args)
            }
        }
    })
    // Lose the first context immediately, before the first upload.
    if (!mobile) await page.addInitScript(() => {
        const original = HTMLCanvasElement.prototype.getContext
        HTMLCanvasElement.prototype.getContext = function(...args) {
            const context = original.apply(this,args)
            window.earlyLoss = context.getExtension("WEBGL_lose_context")
            earlyLoss.loseContext()
            return context
        }
    })
    await page.goto(url)
    if (!mobile) {
        await page.waitForFunction(() => statusLine.textContent === "Graphics unavailable")
        await page.evaluate(() => earlyLoss.restoreContext())
    }
    await page.waitForFunction(() => typeof gpu !== "undefined" && gpu && calls.drawElements > 26)
    await page.locator("#pause").click()
    await page.evaluate(() => {
        new Int32Array(api.memory.buffer,state,3).fill(0)
        elapsed = 0
        advance(0)
        render()
    })
    assert.deepEqual(errors,[])
    return {page,errors}
}

async function inspect(page,mobile) {
    const point = await page.evaluate(() => {
        const rect = canvas.getBoundingClientRect()
        if (document.body.scrollWidth > innerWidth || document.body.scrollHeight > innerHeight ||
            canvas.width !== Math.round(canvas.clientWidth*devicePixelRatio)) throw Error("layout")
        // Project the known cargo centre through the public camera matrix.
        const f = new Float32Array(api.memory.buffer,frame,16)
        const clip = i => f[i]*(-2.15)+f[i+4]*0.81+f[i+8]*(-1.82)+f[i+12]
        return [rect.x+(1+clip(0)/clip(3))*rect.width/2, rect.y+(1-clip(1)/clip(3))*rect.height/2]
    })
    if (mobile) await page.touchscreen.tap(...point)
    else await page.mouse.click(...point)
    assert.equal(await page.evaluate(() => selected),true)
    if (captures) await page.screenshot({path:join(captures,mobile ? "After-mobile.png" : "After-desktop.png")})
    await page.locator("canvas").click({position:{x:3,y:3}})
    assert.equal(await page.evaluate(() => selected),false)
}

async function verify(page) {
    await page.evaluate(() => {
        const check = (ok, message) => { if (!ok) throw Error(message) }
        const words = () => new Int32Array(api.memory.buffer,state,3)
        const read = (x,y) => {
            const rgb = new Uint8Array(4)
            gl.readPixels(x,639-y,1,1,gl.RGBA,gl.UNSIGNED_BYTE,rgb)
            return rgb
        }
        canvas.style.width = "960px"
        canvas.style.height = "640px"
        resize()
        for (const mode of [0,1]) {
            camera(mode)
            const [x,y] = mode ? [675,310] : [695,255]
            check(read(x,y)[2] > 180 && !api.deck_pick(state,3,960,640,mode,x,y),"occluder")
            gl.disable(gl.DEPTH_TEST)
            render()
            check(read(x,y)[2] < 65,"cargo behind occluder")
            gl.enable(gl.DEPTH_TEST)
        }
        camera(0)
        check(read(515,125)[1] > 210 && read(500,530)[2] < 65,"UV markers")
        check(read(348,204)[0] > 230 && read(535,150)[0] > 230,"mirrored wings")
        check(read(660,225)[2] < 65 && api.deck_pick(state,3,960,640,0,660,225),"cargo hit")
        const image = new Uint8Array(960*640*4)
        gl.readPixels(0,0,960,640,gl.RGBA,gl.UNSIGNED_BYTE,image)
        selected = true
        render()
        const wire = new Uint8Array(image.length)
        gl.readPixels(0,0,960,640,gl.RGBA,gl.UNSIGNED_BYTE,wire)
        check(image.some((v,i) => v !== wire[i]),"wireframe did not draw")
        // Compare every tick with an independent headless run through the
        // same Wasm export. Use a small framebuffer for the cadence probe.
        canvas.width = 240
        canvas.height = 160
        const reference = []
        for (let i=0; i<=60; i++) {
            if (i) check(api.deck_step(state,3),"headless step")
            reference.push(words().join())
        }
        for (const hz of [30,60,144]) {
            words().fill(0)
            for (let j=1;j<=hz;j++) {
                const target = api.deck_ticks(Math.floor(1000*j/hz))
                while (words()[0] < target) {
                    check(api.deck_step(state,3),"rendered step")
                    check(words().join() === reference[words()[0]],"tick mismatch")
                }
                render()
                check(words().join() === reference[target],"presentation mutated state")
            }
            check(words()[0] === 60,"missing ticks")
        }
        check(!gl.getError(),"WebGL error")
        check(calls.bufferData === 2 && calls.texImage2D === 1,"static upload count")
        canvas.style.cssText = ""
        resize()
    })
    const loss = await page.evaluate(() => {
        window.loss = gl.getExtension("WEBGL_lose_context")
        if (loss) loss.loseContext()
        return !!loss
    })
    assert(loss,"WEBGL_lose_context unavailable")
    await page.waitForFunction(() => !gpu)
    await page.evaluate(() => loss.restoreContext())
    await page.waitForFunction(() => gpu && calls.texImage2D === 2)
    assert.deepEqual(await page.evaluate(() => [calls.bufferData,...new Int32Array(api.memory.buffer,state,3),
        selected,paused,gl.getError()]),[4,60,60,60,true,true,0])
    await page.locator("#pause").click()
    await page.waitForFunction(() => new Int32Array(api.memory.buffer,state,3)[0] > 60)
    await page.evaluate(() => {
        cancelAnimationFrame(pending)
        // Seed the preceding tick to skip 24.9 days of simulation.
        const tick = Math.floor((2**31 - 1)*60/1000) - 1
        const words = new Int32Array(api.memory.buffer,state,3)
        words.set([tick,tick%360,tick%120])
        elapsed = 2**31 - 2
        last = 0
        animate(1)
        cancelAnimationFrame(pending)
        if (words[0] !== tick + 1 || pauseButton.disabled) throw Error("early stop")
        animate(2)
        if (words[0] !== tick + 1) throw Error("clock wrapped")
    })
    assert.deepEqual(await page.evaluate(() => [pauseButton.disabled,statusLine.textContent]),
                     [true,"Time limit reached. Reload to restart."])
    assert.deepEqual(await page.evaluate(() => {
        dispatchEvent(new PageTransitionEvent("pagehide"))
        return [calls.deleteBuffer,calls.deleteTexture,calls.deleteVertexArray,calls.deleteProgram,gl.getError()]
    }),[2,1,1,1,0])
}

async function main() {
    const browser = await chromium.launch({channel:"chrome",chromiumSandbox:true})
    try {
        for (const mobile of [false,true]) {
            const {page,errors} = await open(browser,mobile)
            if (mobile) await page.locator("#ortho").tap()
            await inspect(page,mobile)
            await page.setViewportSize({width:830,height:480})
            await page.locator("#perspective").click()
            await page.waitForFunction(() => canvas.width === Math.round(canvas.clientWidth*devicePixelRatio))
            if (!mobile) await verify(page)
            assert.deepEqual(errors,[])
            await page.close()
        }
        console.log("Offline WebGL2 checks passed")
    } finally { await browser.close() }
}
main().catch(error => { console.error(error); process.exitCode = 1 })
