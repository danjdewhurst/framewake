const byId = id => document.getElementById(id)
const WIDTH = 800, HEIGHT = 450, END = 240
const tiers = ["", "Direct", "Standard", "High"], games = ["Gantry", "Skyhook"]

// Each device has the same operations. wait() ends when the device has done
// all work. read() returns RGBA rows from the top, as the page shows them.
async function openWebGL(canvas, memory) {
    const options = {alpha:false,antialias:false,depth:true,preserveDrawingBuffer:true}
    let gl = canvas.getContext("webgl2",options)
    // A lost WebGPU device can take the whole graphics process with it. The
    // browser then needs a moment to start that process again.
    for (let i=0;!gl && i<5;i++) {
        await new Promise(done => setTimeout(done,300))
        gl = canvas.getContext("webgl2",options)
    }
    if (!gl) throw Error("WebGL 2 is not available")
    const driver = webGL(gl,memory), tool = gl.getExtension("WEBGL_debug_renderer_info"), pixel = new Uint8Array(4)
    return {
        name:"WebGL 2", env:driver.env, forget:driver.lost, submit() {},
        // Blood asks for an error after each frame here.
        listen() {},
        adapter:gl.getParameter(tool ? tool.UNMASKED_RENDERER_WEBGL : gl.RENDERER),
        features:gl.getSupportedExtensions().sort(),
        bytes() {},
        async settled() { const e = gl.getError(); return e ? ["WebGL error "+e] : [] },
        async wait() { gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel) },
        async read() {
            const up = new Uint8Array(WIDTH*HEIGHT*4), out = new Uint8ClampedArray(up.length), row = WIDTH*4
            gl.readPixels(0,0,WIDTH,HEIGHT,gl.RGBA,gl.UNSIGNED_BYTE,up)
            for (let y=0;y<HEIGHT;y++) out.set(up.subarray(y*row,(y+1)*row),(HEIGHT-1-y)*row)
            return out
        },
        lost:new Promise(done => canvas.addEventListener("webglcontextlost",() => done("WebGL 2 context lost"),{once:true})),
        // A lost context has no extensions, and nothing left to lose.
        lose() { gl.getExtension("WEBGL_lose_context")?.loseContext() }
    }
}

async function openWebGPU(canvas, memory) {
    if (!navigator.gpu) throw Error("This browser has no WebGPU")
    const adapter = await navigator.gpu.requestAdapter()
    if (!adapter) throw Error("WebGPU has no adapter here")
    const device = await adapter.requestDevice()
    try { return wrapWebGPU(adapter,device,canvas,memory) } catch (error) { device.destroy(); throw error }
}
function wrapWebGPU(adapter, device, canvas, memory) {
    const context = canvas.getContext("webgpu"), format = navigator.gpu.getPreferredCanvasFormat()
    if (!context) throw Error("The canvas has no WebGPU context")
    context.configure({device,format,alphaMode:"opaque",usage:GPUTextureUsage.RENDER_ATTACHMENT|GPUTextureUsage.COPY_SRC})
    const driver = webGPU(device,context,format,memory), row = Math.ceil(WIDTH*4/256)*256
    const usage = GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ
    const last = device.createBuffer({size:256,usage})
    function copy(buffer, w, h) {
        const c = device.createCommandEncoder()
        c.copyTextureToBuffer({texture:context.getCurrentTexture()},{buffer,bytesPerRow:row},[w,h])
        device.queue.submit([c.finish()])
        return buffer.mapAsync(GPUMapMode.READ)
    }
    const {vendor,architecture,description,isFallbackAdapter} = adapter.info
    return {
        name:"WebGPU", env:driver.env, forget:driver.lost, submit:driver.submit,
        adapter:[vendor,architecture,description].filter(Boolean).join(" ")+(isFallbackAdapter ? " (fallback adapter)" : ""),
        features:[...adapter.features].sort(),
        bytes() { return driver.counts },
        settled:driver.settled, listen:driver.listen,
        async wait() { await copy(last,1,1); last.unmap() },
        async read() {
            const buffer = device.createBuffer({size:row*HEIGHT,usage})
            try {
                await copy(buffer,WIDTH,HEIGHT)
                const from = new Uint8Array(buffer.getMappedRange()), out = new Uint8ClampedArray(WIDTH*HEIGHT*4)
                for (let y=0;y<HEIGHT;y++) out.set(from.subarray(y*row,y*row+WIDTH*4),y*WIDTH*4)
                if (format === "bgra8unorm") for (let i=0;i<out.length;i+=4) [out[i],out[i+2]] = [out[i+2],out[i]]
                return out
            } finally { buffer.destroy() }
        },
        lost:device.lost.then(info => "WebGPU device lost: "+(info.message || info.reason).replace(/\.$/,"")),
        lose() { device.destroy() }
    }
}
const openers = {"WebGL 2":openWebGL, "WebGPU":openWebGPU}

// One Wasm instance holds the game. It can change its device at any time,
// because Blood keeps only numbers that the active driver gave it.
async function engine() {
    let api, device, trouble
    const env = {}
    // An exception here would leave Blood in the middle of a call, and the game with it.
    // Blood asks for an error after its work, so give it one then.
    for (const name of Object.keys(webGL(null,null).env)) env[name] = (...args) => {
        try { return trouble && name === "fwfx_error" ? 1 : device.env[name](...args) }
        catch (error) { trouble ??= error; return 0 }
    }
    const binary = Uint8Array.from(atob(wasmData),ch => ch.charCodeAt(0))
    const {instance} = await WebAssembly.instantiate(binary,{env})
    api = instance.exports
    api.__wasm_call_ctors()
    const data = api.blood_alloc(4128,16)>>>0, log = data+32
    if (!data) throw Error("Cannot reserve the report buffer.")
    const facts = () => [...new Int32Array(api.memory.buffer,data,8)]
    function check(result) {
        if (trouble) { const error = trouble; trouble = undefined; throw error }
        if (result) return result
        const bytes = new Uint8Array(api.memory.buffer,log,4096)
        throw Error(new TextDecoder().decode(bytes.slice(0,bytes.indexOf(0))) || "Graphics device error.")
    }
    return {
        memory:() => api.memory,
        use(next) { device = next },
        uses:one => device === one,
        open(game) {
            const id = api.twin_open(game)
            if (!id) throw Error("Cannot open the game.")
            return {
                step:() => !!api.twin_step(id),
                state() { api.twin_state(id,data,8); return facts() },
                load:tier => check(api.twin_load(id,tier,device.name === "WebGPU",log,4096)),
                draw(tick = -1) { const sent = check(api.twin_draw(id,tick,data,8,log,4096)); device.submit(); return [...facts(),sent] },
                content:() => api.twin_content(id),
                // The names are dead. Tell Blood first, so that it frees nothing on the next device.
                // Then give the device back. This is the only way in which one ends.
                release() {
                    if (!device) return
                    const old = device
                    api.twin_lost(id)
                    trouble = undefined
                    old.forget()
                    device = undefined
                    old.lose()
                },
                close() { this.release(); api.twin_close(id) }
            }
        }
    }
}

function surface() {
    const canvas = document.createElement("canvas")
    Object.assign(canvas,{width:WIDTH,height:HEIGHT})
    canvas.setAttribute("aria-label","Live game")
    return canvas
}

// Open a device, its shaders and its first frame. Nothing is trusted until
// the device has finished that frame without a fault. Somebody can want another
// device at each wait. Then `wanted` says no, and this one has touched nothing that
// the next one uses, or the next one has released it already.
async function prepare(name, core, view, tier, canvas, tick, wanted = () => true) {
    const begin = performance.now()
    const device = await openers[name](canvas,core.memory)
    if (!wanted()) { device.lose(); return }
    const ready = performance.now()
    core.use(device)
    try {
        const installed = view.load(tier), frame = view.draw(tick)
        const faults = await Promise.race([Promise.all([device.settled(),device.wait()]).then(r => r[0]),device.lost.then(r => [r])])
        if (!core.uses(device)) return
        if (faults.length) throw Error(faults[0])
        return {device,installed,frame,open:ready-begin,first:performance.now()-ready}
    } catch (error) {
        if (!core.uses(device)) return
        view.release()
        throw error
    }
}

const median = list => [...list].sort((a,b) => a-b)[list.length>>1]
function difference(a, b) {
    let sum = 0, high = 0, over = 0
    for (let i=0;i<a.length;i+=4) for (let c=0;c<3;c++) {
        const d = Math.abs(a[i+c]-b[i+c])
        sum += d
        high = Math.max(high,d)
        over += d > 24
    }
    return {mean:sum/(a.length/4*3),highest:high,channelsOver24:over}
}

// Draw the same recorded ticks on both devices. Each frame has to be finished before
// the next one begins. The order of the two changes in each round, so a slow moment does
// not hit one of them only.
async function measure(game, tier, rounds = 2, burst = 6) {
    const both = [], opened = []
    try {
        for (const name of ["WebGL 2","WebGPU"]) {
            const core = await engine(), view = core.open(game)
            opened.push(view)
            both.push({...await prepare(name,core,view,tier,surface(),0),view,frames:[],issue:[],images:[]})
        }
        const path = Array.from({length:13},(_,i) => i*20)
        for (let round=0;round<=rounds;round++) for (const tick of path) {
            for (const one of round%2 ? both : [...both].reverse()) {
                const {view,device} = one
                for (let i=0;i<burst;i++) {
                    const start = performance.now()
                    one.frame = view.draw(tick)
                    const issued = performance.now()
                    await device.wait()
                    // The first round fills caches and programs.
                    if (round) { one.frames.push(performance.now()-start); one.issue.push(issued-start) }
                    if (one.frame[0] !== tick) throw Error(device.name+" drew tick "+one.frame[0]+" for "+tick)
                }
                one.facts = one.frame.slice(0,7).join()+" "+view.content()
                // A new frame, as the page can have shown the last one.
                if (!round) { view.draw(tick); one.images[tick] = await device.read() }
                const faults = await device.settled()
                if (faults.length) throw Error(device.name+": "+faults[0])
            }
            if (both[0].facts !== both[1].facts) throw Error("The two devices got different content at tick "+tick)
        }
        const compare = later => path.map((tick,i) => ({tick,...difference(both[0].images[tick],both[1].images[path[(i+later)%path.length]])}))
        // `apart` has each picture with the one of the next tick. It says what a wrong picture looks like.
        return {game:games[game],tier:tiers[tier],rounds,burst,changes:compare(0),apart:compare(1),
            images:both.map(one => one.images[120]),
            backends:both.map(({device,frames,issue,open,first,frame}) => ({
                name:device.name,adapter:device.adapter,features:device.features,openMs:open,firstFrameMs:first,frames:frames.length,
                frameMs:median(frames),slowestMs:Math.max(...frames),issueMs:median(issue),
                triangles:frame[5]/3,uploadBytes:frame[8],textureBytes:frame[6],buffers:device.bytes()?.buffers}))}
    } finally {
        for (const view of opened) view.close()
    }
}

async function start() {
    const core = await engine()
    let view = core.open(0), device, run = 0, playing = false, clock = 0, left = 0, report
    // Nothing is drawn before somebody plays, so that a comparison starts cold on both.
    let cold = location.hash === "#compare"
    // Each tick that the game made, in the order in which it did.
    const made = []
    const gameBox = byId("game"), tierBox = byId("tier"), backendBox = byId("backend"), play = byId("play")
    const say = (text, warn = false) => { byId("notice").textContent = text; byId("notice").classList.toggle("warn",warn) }
    const fact = (id, text) => { byId(id).textContent = text }

    function show(frame) {
        const s = view.state()
        fact("now",s[0])
        fact("actor",s.slice(1,4).join(", "))
        fact("digest",[s[4],s[5]].map(n => n.toString(16).padStart(4,"0")).join(""))
        byId("stage").dataset.state = s.join(" ")
        if (frame) {
            fact("triangles",frame[5]/3)
            const own = device.bytes()
            fact("bytes",(frame[6]/1048576).toFixed(2)+" MiB textures"+(own ? ", "+(own.buffers/1048576).toFixed(2)+" MiB buffers" : ""))
        }
        for (const id of ["step","play"]) byId(id).disabled = !!s[6]
    }
    function draw() {
        if (!device) return show()
        try { show(view.draw()) } catch (error) { fail(device.name+": "+error.message) }
    }
    function fail(reason) {
        if (device) choose("WebGL 2",reason)
    }
    function step() {
        const moved = view.step()
        if (moved) made.push(view.state()[0])
        return moved
    }
    // The game goes on while this waits for a device. Only the last call counts. It
    // releases what an earlier one has open.
    async function choose(name, reason = "") {
        const mine = ++run, wanted = () => mine === run
        device = undefined
        cold = false
        view.release()
        // A device that failed in a step has not shown that step.
        show()
        byId("lose").disabled = true
        fact("name","Opening…")
        const reasons = reason ? [reason] : []
        for (const next of name === "WebGPU" ? ["WebGPU","WebGL 2"] : [name]) {
            const canvas = surface()
            try {
                const ready = await prepare(next,core,view,+tierBox.value,canvas,undefined,wanted)
                if (!wanted()) return
                // The game can be further by now.
                const frame = ready.frame[0] === view.state()[0] ? ready.frame : view.draw()
                const own = device = ready.device
                own.listen(text => { if (device === own) fail(next+": "+text) })
                own.lost.then(text => { if (device === own) fail(text) })
                byId("view").replaceChildren(canvas)
                byId("lose").disabled = false
                fact("name",next)
                fact("adapter",own.adapter)
                fact("features",own.features.length)
                byId("features").title = own.features.join(", ")
                fact("startup",ready.open.toFixed(0)+" ms device, "+ready.first.toFixed(0)+" ms to the first frame")
                byId("stage").dataset.backend = next
                show(frame)
                backendBox.value = next
                say(reasons.length ? reasons.join(". ")+". "+next+" continues at tick "+view.state()[0]+"." : "",!!reasons.length)
                return
            } catch (error) {
                if (!wanted()) return
                device = undefined
                view.release()
                reasons.push(next+": "+error.message)
            }
        }
        byId("stage").dataset.backend = "none"
        fact("name","None")
        say(reasons.join(". ")+". The game goes on without a picture.",true)
    }
    const wake = () => { if (cold) choose(backendBox.value) }
    function pause() { playing = false; play.textContent = "Play" }
    function loop(now) {
        if (!playing) return
        // At most 240 ticks can be due, so a slow moment loses none.
        left += now-clock
        clock = now
        let moved = false
        while (left >= 1000/60) {
            left -= 1000/60
            if (!step()) { pause(); break }
            moved = true
        }
        if (moved) draw()
        requestAnimationFrame(loop)
    }
    play.addEventListener("click",() => {
        if (playing) return pause()
        wake()
        playing = true
        play.textContent = "Pause"
        clock = performance.now()
        left = 0
        requestAnimationFrame(loop)
    })
    byId("step").addEventListener("click",() => { pause(); wake(); step(); draw() })
    function restart() {
        pause()
        device = undefined
        made.length = 0
        view.close()
        view = core.open(+gameBox.value)
        if (cold) show()
        else choose(backendBox.value)
    }
    byId("restart").addEventListener("click",() => { cold = false; restart() })
    gameBox.addEventListener("change",restart)
    tierBox.addEventListener("change",() => { if (!cold) choose(backendBox.value) })
    backendBox.addEventListener("change",() => choose(backendBox.value))
    byId("lose").addEventListener("click",() => device?.lose())

    byId("measure").addEventListener("click",async () => {
        pause()
        byId("measure").disabled = true
        const result = byId("result")
        fact("progress","Drawing 13 ticks on both…")
        try {
            report = await measure(+gameBox.value,+tierBox.value)
            const [gl,gpu] = report.backends, ms = n => n.toFixed(2)+" ms"
            const rows = [["Adapter",b => b.adapter],["Features",b => b.features.length],["Device",b => ms(b.openMs)],
                ["Shaders and first frame",b => ms(b.firstFrameMs)],["Frame, median",b => ms(b.frameMs)],["Frame, slowest",b => ms(b.slowestMs)],
                ["Page work for a frame",b => ms(b.issueMs)],["Textures",b => (b.textureBytes/1048576).toFixed(2)+" MiB"],["Upload for a frame",b => (b.uploadBytes/1024).toFixed(0)+" KiB"]]
            byId("rows").replaceChildren(...rows.map(([label,of]) => {
                const tr = document.createElement("tr")
                for (const [tag,value] of [["th",label],["td",of(gl)],["td",of(gpu)]]) {
                    const cell = document.createElement(tag)
                    cell.textContent = value
                    tr.append(cell)
                }
                tr.firstChild.scope = "row"
                return tr
            }))
            const [a,b] = report.images, apart = new Uint8ClampedArray(a.length)
            for (let i=0;i<a.length;i++) apart[i] = i%4 === 3 ? 255 : 16*Math.abs(a[i]-b[i])
            for (const [id,data] of [["left",a],["right",b],["apart",apart]]) byId(id).getContext("2d").putImageData(new ImageData(data,WIDTH,HEIGHT),0,0)
            const worst = Math.max(...report.changes.map(c => c.mean)), high = Math.max(...report.changes.map(c => c.highest))
            fact("parity","Same triangles and lights at "+report.changes.length+" ticks. Largest mean difference "+worst.toFixed(3)+" of 255. Largest in one channel "+high+".")
            result.hidden = false
            fact("progress",report.game+" · "+report.tier)
        } catch (error) {
            result.hidden = true
            fact("progress",error.message)
        }
        byId("measure").disabled = false
    })
    byId("save").addEventListener("click",() => {
        const {images,...data} = report
        const link = document.createElement("a")
        link.href = URL.createObjectURL(new Blob([JSON.stringify({format:1,browser:navigator.userAgent,...data},null,1)],{type:"application/json"}))
        link.download = "backends.json"
        link.click()
        setTimeout(() => URL.revokeObjectURL(link.href),1000)
    })
    // For the check: what the game did, and a wait for all that the device has to do.
    window.backends = {measure,engine,made,idle:async () => { await device.wait(); return [device.name,view.state()[0]] }}
    if (location.hash === "#webgpu") backendBox.value = "WebGPU"
    if (cold) {
        show()
        byId("stage").dataset.backend = "none"
        fact("name","None")
        say("Choose Compare both. The game gets its picture when you play it.")
    } else await choose(backendBox.value)
}
start().catch(error => { byId("notice").textContent = error.message })
