const el = id => document.getElementById(id)
const canvas = document.querySelector("canvas")
const tick = el("tick"), quality = el("quality"), source = el("source"), yaw = el("yaw")
const controls = el("controls"), notice = el("notice"), retry = el("retry")
const play = el("play"), capture = el("capture")
const end = Number(tick.max)
const stops = document.querySelectorAll("[data-tick]")

async function start() {
    const gl = canvas.getContext("webgl2", {alpha:false, antialias:false, preserveDrawingBuffer:true})
    if (!gl) throw Error("Tideglass needs WebGL 2.")
    let api, id, log, facts
    let tier = Number(quality.value), mask = Number(source.value), position = Number(tick.value)
    let animation = 0, ready = false, installed = false, lost = false
    const device = webGL(gl, () => api.memory)
    const decoder = new TextDecoder()
    const pixel = new Uint8Array(4)

    function check(value) {
        if (value) return value
        const bytes = new Uint8Array(api.memory.buffer, log, 4096)
        throw Error(decoder.decode(bytes.subarray(0,bytes.indexOf(0))) || "Graphics call failed.")
    }
    function pause() {
        cancelAnimationFrame(animation)
        animation = 0
        play.setAttribute("aria-label","Play")
        el("glyph").setAttribute("d","M3 1v14l12-7Z")
    }
    function suspend(message) {
        pause()
        ready = false
        controls.inert = true
        delete canvas.dataset.frame
        notice.textContent = message
        retry.hidden = gl.isContextLost()
    }
    function frameArgs() {
        const flags = Number(el("fog").checked) + 2*Number(el("local").checked)
        return [position,flags,Number(yaw.value),facts,10,log,4096]
    }
    function install(q, sources, resume = false) {
        const sent = check(resume ? api.tide_recover(id,lost,...frameArgs())
                                  : api.tide_install(id,q,sources,...frameArgs()))
        installed = true
        lost = false
        tier = q
        mask = sources
        quality.value = tier
        source.value = mask
        capture.disabled = el("local").disabled = tier === 1 || !(mask & 6)
        yaw.disabled = !(mask & 1)
        el("fallback").textContent = mask & 1 ? "Sky" : "Ambient"
        report(position,sent)
    }
    function installAvailable() {
        // A failed recovery retires the suspended graph. Lower tiers
        // start fresh with the same tick and lighting controls.
        const resume = installed
        installed = false
        let reason = ""
        for (let q = tier; q >= 1; q--) {
            try {
                install(q,mask,resume && q === tier)
                return reason && "Using "+quality.selectedOptions[0].text+". "+reason
            } catch (err) {
                if (q === 1 || gl.isContextLost()) throw err
                reason = err.message
            }
        }
    }
    function report(t, sent) {
        const data = new Int32Array(api.memory.buffer,facts,10)
        canvas.dataset.frame = [t,tier,...data,sent].join(" ")
        tick.value = t
        el("at").textContent = t
        el("angle").textContent = yaw.value+"°"
        el("prev").disabled = t === 0
        el("next").disabled = t === end
        el("state").textContent = data[5] ? "Docked" : "Recorded run"
        for (const stop of stops) {
            if (Number(stop.dataset.tick) === t) stop.setAttribute("aria-current","step")
            else stop.removeAttribute("aria-current")
        }
        const weights = [data[6],data[7],1000-data[6]-data[7]]
        for (const [i,name] of ["pier","hall","sky"].entries()) {
            const meter = el(name)
            meter.value = weights[i]
            meter.nextElementSibling.textContent = (weights[i]/10).toFixed(1).replace(/\.0$/,"")+"%"
        }
        const face = capture.disabled ? "No probes" : (tier === 3 ? "128 px faces" : "80 px faces")
        el("stats").textContent = face+" · "+(data[9]/1048576).toFixed(2)+" MiB textures"
    }
    function draw(t) {
        if (!ready) return
        position = t
        try { report(t,check(api.tide_draw(id,...frameArgs()))) }
        catch (err) { suspend(err.message) }
    }
    function recover() {
        if (!id || gl.isContextLost()) return
        try {
            gl.bindFramebuffer(gl.FRAMEBUFFER,null)
            if (gl.drawingBufferWidth !== 800 || gl.drawingBufferHeight !== 450 ||
                gl.getParameter(gl.DEPTH_BITS) < 24 ||
                [gl.RED_BITS,gl.GREEN_BITS,gl.BLUE_BITS].some(key => gl.getParameter(key) < 8))
                throw Error("Tideglass needs an 800 × 450 RGB8 canvas with 24-bit depth.")
            notice.textContent = installAvailable()
            ready = true
            controls.inert = false
            retry.hidden = true
        } catch (err) { suspend(err.message) }
    }
    function seek(t) {
        pause()
        draw(Math.max(0,Math.min(end,t)))
    }
    function toggle() {
        if (!ready) return
        if (animation) return pause()
        const first = position === end ? 0 : position
        const startTime = performance.now()
        const advance = now => {
            const t = Math.min(end, first+Math.floor(Math.max(0,now-startTime)*0.06))
            if (t !== position) draw(t)
            if (t === end || !ready) pause()
            else animation = requestAnimationFrame(advance)
        }
        play.setAttribute("aria-label","Pause")
        el("glyph").setAttribute("d","M3 1h4v14H3zM10 1h4v14h-4z")
        animation = requestAnimationFrame(advance)
    }
    tick.oninput = () => seek(Number(tick.value))
    for (const stop of stops) stop.onclick = () => seek(Number(stop.dataset.tick))
    el("prev").onclick = () => seek(position-1)
    el("next").onclick = () => seek(position+1)
    play.onclick = toggle
    for (const control of [yaw,el("fog"),el("local")]) control.oninput = () => seek(position)
    quality.onchange = source.onchange = () => {
        if (!ready) return
        pause()
        try {
            install(Number(quality.value),Number(source.value))
            notice.textContent = ""
        } catch (err) {
            quality.value = tier
            source.value = mask
            notice.textContent = "Kept the previous lighting. "+err.message
            // A rejected candidate may have written to the screen.
            draw(position)
        }
    }
    capture.onclick = () => {
        if (!ready || capture.disabled) return
        pause()
        try {
            // Drain any earlier presentation before timing probe work.
            gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel)
            if (gl.getError()) throw Error("Could not read the current view.")
            const startTime = performance.now()
            const bytes = check(api.tide_capture(id,log,4096))-1
            // Read the last face synchronously before the presentation
            // binds the screen. Exclude the redraw from this measurement.
            gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel)
            if (gl.getError()) throw Error("Could not read the final capture.")
            const elapsed = performance.now()-startTime
            capture.dataset.measure = bytes+" "+elapsed
            notice.textContent = "Captured in "+elapsed.toFixed(1)+" ms · "+(bytes/1048576).toFixed(2)+" MiB submitted."
            draw(position)
        } catch (err) { suspend(err.message) }
    }
    document.addEventListener("keydown", event => {
        if (!ready || event.altKey || event.ctrlKey || event.metaKey ||
            event.target.closest("input,select,button,summary")) return
        if (event.key === " ") toggle()
        else if (event.key === "ArrowLeft") seek(position-1)
        else if (event.key === "ArrowRight") seek(position+1)
        else return
        event.preventDefault()
    })
    window.addEventListener("blur", pause)
    document.addEventListener("visibilitychange", () => { if (document.hidden) pause() })
    canvas.addEventListener("webglcontextlost", event => {
        event.preventDefault()
        suspend("Graphics paused. Waiting for the device to return.")
        if (id) lost = api.tide_lost(id)
        device.lost()
    })
    canvas.addEventListener("webglcontextrestored", recover)
    retry.onclick = recover
    const binary = Uint8Array.from(atob(wasmData), ch => ch.charCodeAt(0))
    const {instance} = await WebAssembly.instantiate(binary,{env:device.env})
    api = instance.exports
    api.__wasm_call_ctors()
    log = api.blood_alloc(4144,16) >>> 0
    if (!log) throw Error("Cannot reserve the frame report.")
    facts = log+4096
    id = api.tide_open()
    if (!id) throw Error("Cannot open the Skyhook recording.")
    recover()
}
start().catch(err => { notice.textContent = err.message })
