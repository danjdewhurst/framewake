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
        elapsedUs = 0
        advance(0)
        render()
    })
    assert.deepEqual(errors,[])
    return {page,errors}
}

async function inspect(page,mobile,capture=true) {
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
    if (capture && captures) await page.screenshot({path:join(captures,mobile ? "After-mobile.png" : "After-desktop.png")})
    await page.locator("canvas").click({position:{x:3,y:3}})
    assert.equal(await page.evaluate(() => selected),false)
}

async function verifyLimitedBuffer(page) {
    const samples = await page.evaluate(() => {
        canvas.style.width = "960px"
        canvas.style.height = "640px"
        camera(0)
        const sample = () => {
            resize()
            const blue = (x,y) => {
                const rgba = new Uint8Array(4)
                gl.readPixels(Math.floor(x*gl.drawingBufferWidth/960),639-y,
                    1,1,gl.RGBA,gl.UNSIGNED_BYTE,rgba)
                return rgba[2]
            }
            return {camera:Array.from(new Float32Array(api.memory.buffer,frame,16)),
                cargo:blue(660,225)<65, occluder:blue(695,255)>180,
                viewport:Array.from(gl.getParameter(gl.VIEWPORT))}
        }
        const full = sample()
        // Hold the display at 960x640 and halve only the buffer width.
        const width = Object.getOwnPropertyDescriptor(HTMLCanvasElement.prototype,"width")
        Object.defineProperty(canvas,"width",{
            configurable:true, get:() => 960, set:() => width.set.call(canvas,480)
        })
        return [full,sample()]
    })
    assert.deepEqual(samples[0].viewport,[0,0,960,640])
    assert.deepEqual(samples[1].viewport,[0,0,480,640])
    assert.deepEqual(samples[1].camera,samples[0].camera)
    assert(samples.every(s => s.cargo && s.occluder))
    await page.locator("canvas").click({position:{x:660,y:225}})
    assert.equal(await page.evaluate(() => selected),true)
    await page.locator("canvas").click({position:{x:695,y:255}})
    assert.equal(await page.evaluate(() => selected),false)
    await page.evaluate(() => {
        delete canvas.width
        canvas.style.cssText = ""
        resize()
        camera(0)
    })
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
    await page.locator("canvas").focus()
    await page.keyboard.down("Enter")
    await page.keyboard.down("Enter")
    await page.keyboard.up("Enter")
    assert.deepEqual(await page.evaluate(() => [running,selected]),[true,false])
    await verifyClock(page)
    assert.deepEqual(await page.evaluate(() => [pauseButton.disabled,statusLine.textContent]),
                     [true,"Time limit reached. Reload to restart."])
    assert.deepEqual(await page.evaluate(() => {
        dispatchEvent(new PageTransitionEvent("pagehide"))
        return [calls.deleteBuffer,calls.deleteTexture,calls.deleteVertexArray,calls.deleteProgram,gl.getError()]
    }),[2,1,1,1,0])
}

// Drive the packaged callbacks with synthetic timestamps, visibility and
// frame delivery. Use Chrome's real WebGL loss and restoration events.
async function verifyClock(page) {
    await page.evaluate(async () => {
        pauseButton.click()
        canvas.style.width = "240px"
        canvas.style.height = "160px"
        resize()
        let now = Math.ceil(performance.now()), callback
        const original = {requestAnimationFrame,cancelAnimationFrame}
        performance.now = () => now
        window.requestAnimationFrame = fn => {
            if (callback) throw Error("duplicate frame")
            callback = fn
            return 1
        }
        window.cancelAnimationFrame = () => { callback = null }
        const draw = () => {
            const fn = callback
            callback = null
            fn(now-20) // A paint timestamp can precede a resume.
        }
        const visible = show => {
            Object.defineProperty(document,"hidden",{value:!show,configurable:true})
            document.dispatchEvent(new Event("visibilitychange"))
        }
        const event = name => new Promise((resolve,reject) => {
            const timeout = setTimeout(() => reject(Error(name + " timed out")),5000)
            canvas.addEventListener(name,() => {
                clearTimeout(timeout)
                // Chrome must finish dispatching the loss before restoreContext.
                setTimeout(resolve,0)
            },{once:true})
        })
        const words = () => new Int32Array(api.memory.buffer,state,3)
        for (const hz of [30,60,144]) {
            const start = now
            words().fill(0)
            elapsedUs = 0
            pauseButton.click()
            let j = 1
            const check = (ms,active) => {
                const tick = Math.floor(Math.floor(ms)*60/1000)
                if (elapsedUs !== Math.round(ms*1000) || !!callback !== active ||
                    words().join() !== [tick,tick%360,tick%120].join())
                    throw Error(`${hz} Hz at ${now-start} ms: ${elapsedUs} us, state ${words()}`)
            }
            const until = (end,excluded) => {
                while (1000*j/hz < end) {
                    const ms = Math.round(1000000*j++/hz)/1000
                    now = start + ms
                    if (excluded !== undefined) {
                        draw()
                        check(ms-excluded,true)
                    }
                }
                now = start + end
            }
            until(25,0) // Before the first 30 Hz frame.
            pauseButton.click()
            check(25,false)
            until(75.25)
            pauseButton.click()
            check(25,true)
            now-- // A stale sample cannot move the baseline backwards.
            draw()
            check(25,true)
            until(110.5,50.25)
            visible(false)
            check(60.25,false)
            until(130)
            pauseButton.click()
            until(140)
            pauseButton.click()
            check(60.25,false) // Resume while hidden must not restart the clock.
            until(160.25)
            visible(true)
            check(60.25,true)
            until(212,100)
            const ext = gl.getExtension("WEBGL_lose_context")
            const lost = event("webglcontextlost")
            ext.loseContext()
            await lost
            check(112,false)
            until(262)
            const restored = event("webglcontextrestored")
            ext.restoreContext()
            await restored
            check(112,true)
            until(1150,150)
            pauseButton.click()
            check(1000,false)
        }
        delete document.hidden
        // Seed the preceding tick to skip 24.9 days of simulation.
        const tick = Math.floor((2**31 - 1)*60/1000) - 1
        words().set([tick,tick%360,tick%120])
        elapsedUs = limitUs - 2000
        pauseButton.click()
        now++
        draw()
        if (words()[0] !== tick + 1 || pauseButton.disabled) throw Error("early stop")
        now++
        pauseButton.click()
        if (callback || !pauseButton.disabled || words()[0] !== tick + 1) throw Error("clock wrapped")
        // Also cross the boundary on a late animation frame.
        elapsedUs = limitUs - 1000
        sync()
        pauseButton.click()
        now += 20
        draw()
        if (callback || words()[0] !== tick + 1) throw Error("late frame wrapped")
        delete performance.now
        Object.assign(window,original)
    })
}

async function main() {
    const browser = await chromium.launch({channel:"chrome",chromiumSandbox:true})
    try {
        for (const mobile of [false,true]) {
            const {page,errors} = await open(browser,mobile)
            if (mobile) await page.locator("#ortho").tap()
            await inspect(page,mobile)
            if (mobile) {
                for (const [width,height] of [[320,568],[568,320],[844,390]]) {
                    await page.setViewportSize({width,height})
                    await page.waitForFunction(w => innerWidth === w &&
                        canvas.width === Math.round(canvas.clientWidth*devicePixelRatio) &&
                        canvas.height === Math.round(canvas.clientHeight*devicePixelRatio),width)
                    assert.equal(await page.evaluate(() => new Set(
                        Array.from(document.querySelectorAll("nav button"),b => b.offsetTop)).size),1)
                    await inspect(page,true,false)
                }
            } else {
                await page.locator("#pause").focus()
                await page.keyboard.press("Tab")
                assert.equal(await page.evaluate(() => document.activeElement === canvas),true)
                for (const [key,expected] of [["Enter",true],["Space",false],["Space",true],["Escape",false]]) {
                    await page.keyboard.press(key)
                    assert.deepEqual(await page.evaluate(() => [selected,paused,elapsedUs]),[expected,true,0])
                }
            }
            if (!mobile) await verifyLimitedBuffer(page)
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
