import {createRenderer} from "../gantryart/viewer.mjs"

const el = id => document.getElementById(id)

function showFailure(error) {
    el("message").hidden = false
    el("message").textContent = error.message
}

async function startLookout({wasm,vert,frag}) {
    const bytes = Uint8Array.from(atob(wasm), x => x.charCodeAt(0))
    const {instance:{exports:a}} = await WebAssembly.instantiate(bytes)
    a.__wasm_call_ctors()
    const capacity = 32+10*8192
    const ptr = a.blood_alloc((capacity+64)*4,16) >>> 0
    if (!ptr) throw Error("Cannot reserve the frame")
    const canvas = document.querySelector("canvas")
    const gl = canvas.getContext("webgl2",{alpha:false,antialias:true})
    if (!gl) throw Error("Lookout needs WebGL 2")
    let view = createRenderer(canvas,vert,frag)
    let id, source, tick, end, aspect, lost = false
    let parallel = false, yaw = 0.96, drag, playback
    const range = el("time")
    function draw() {
        if (lost || !id || !canvas.clientWidth || !canvas.clientHeight) return
        aspect = view.resize(devicePixelRatio,1920,1080)
        const n = a.look_frame(id,aspect,parallel,yaw,ptr,capacity)
        if (n < 0 || !a.look_state(id,ptr+4*capacity,64)) throw Error("Cannot project this boundary")
        const state = new Int32Array(a.memory.buffer,ptr+4*capacity,64)
        gl.clearColor(0.064,0.102,0.15,1)
        if (n) view.draw(new Float32Array(a.memory.buffer,ptr,capacity),n)
        else gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
        el("tick").textContent = tick
        range.value = tick
        el("situation").textContent = source === 1 ?
            "Gantry  /  "+[...state[1].toString(2)].filter(bit=>bit==="1").length+" of 5 cells" :
            source === 2 ? "Blood Rush  /  "+state[1]+" HP" : "No objects"
        el("prev").disabled = !tick
        el("next").disabled = tick === end
        el("parallel").setAttribute("aria-pressed",String(parallel))
        el("perspective").setAttribute("aria-pressed",String(!parallel))
    }
    function stop() {
        if (playback) cancelAnimationFrame(playback.frame)
        playback = null
        el("play").setAttribute("aria-label","Play")
        el("symbol").setAttribute("d","M6 3l15 9-15 9z")
    }
    function seek(t) {
        if (t<0 || t>end || !a.look_seek(id,t)) return false
        tick = t
        draw()
        return true
    }
    function select(x,y) {
        const address = a.look_pick(id,aspect,parallel,yaw,x,y)
        if (address < 0) return
        el("selection").textContent = address ? "Selected object "+address : "Drag to orbit · Tap to pick"
        draw()
    }
    function reset() {
        a.look_clear(id)
        yaw = 0.96
        parallel = false
        el("selection").textContent = "Drag to orbit · Tap to pick"
        draw()
    }
    function open() {
        stop()
        const next = Number(el("game").value)
        const handle = a.look_open(next)
        if (!handle) {
            if (id) el("game").value = source
            throw Error("Cannot open that scene")
        }
        if (id) a.look_drop(id)
        id = handle
        source = next
        drag = null
        tick = 0
        end = a.look_end(source)
        range.max = end
        range.disabled = el("play").disabled = !end
        el("end").textContent = end
        el("title").textContent = ["Empty scene","Freight lift","Foundry 07"][source]
        el("selection").textContent = "Drag to orbit · Tap to pick"
        draw()
    }
    function play() {
        if (playback) return stop()
        if (!end || lost) return
        if (tick === end) seek(0)
        playback = {at:performance.now(),tick}
        el("play").setAttribute("aria-label","Pause")
        el("symbol").setAttribute("d","M5 4h5v16H5zM14 4h5v16h-5z")
        function present(now) {
            if (!playback) return
            if (gl.isContextLost()) return stop()
            const at = Math.min(end,playback.tick+Math.floor(Math.max(now-playback.at,0)*60/1000))
            if (at !== tick && !seek(at)) return stop()
            if (tick === end) return stop()
            playback.frame = requestAnimationFrame(present)
        }
        playback.frame = requestAnimationFrame(present)
    }
    function step(delta) { stop(); seek(tick+delta) }
    el("game").onchange = open
    el("reset").onclick = reset
    el("play").onclick = play
    el("prev").onclick = () => step(-1)
    el("next").onclick = () => step(1)
    range.oninput = () => { stop(); seek(Number(range.value)) }
    el("parallel").onclick = () => { parallel = true; draw() }
    el("perspective").onclick = () => { parallel = false; draw() }
    canvas.onkeydown = event => {
        if (event.code === "Space") { if (!event.repeat) play() }
        else if (event.key === "ArrowRight") step(1)
        else if (event.key === "ArrowLeft") step(-1)
        else return
        event.preventDefault()
    }
    canvas.onpointerdown = event => {
        if (!event.isPrimary || event.button !== 0 || lost) return
        canvas.setPointerCapture(event.pointerId)
        drag = {id:event.pointerId,x:event.clientX,y:event.clientY,yaw,moved:false}
    }
    canvas.onpointermove = event => {
        if (drag?.id !== event.pointerId) return
        const dx = event.clientX-drag.x
        drag.moved ||= Math.hypot(dx,event.clientY-drag.y)>5
        if (drag.moved) { yaw = drag.yaw+dx*0.009; draw() }
    }
    canvas.onpointerup = event => {
        if (drag?.id !== event.pointerId) return
        if (!drag.moved) {
            const box = canvas.getBoundingClientRect()
            select(2*(event.clientX-box.left)/box.width-1,1-2*(event.clientY-box.top)/box.height)
        }
        drag = null
    }
    canvas.onlostpointercapture = () => { drag = null }
    canvas.addEventListener("webglcontextlost",event => {
        event.preventDefault()
        stop()
        lost = true
        drag = null
        showFailure(Error("Waiting for graphics to recover…"))
    })
    canvas.addEventListener("webglcontextrestored",() => {
        try {
            view = createRenderer(canvas,vert,frag)
            lost = false
            draw()
            el("message").hidden = true
        } catch(error) { showFailure(error) }
    })
    window.addEventListener("blur",stop)
    document.addEventListener("visibilitychange",() => { if (document.hidden) stop() })
    window.addEventListener("pagehide",event => {
        stop()
        if (!event.persisted && id) {
            view.destroy()
            a.look_drop(id)
            id = 0n
            a.blood_free(ptr,(capacity+64)*4)
        }
    })
    new ResizeObserver(draw).observe(canvas)
    open()
    document.body.dataset.ready = "true"
}
