import {createRenderer} from "../gantryart/viewer.mjs"

const el = id => document.getElementById(id)
function showFailure(error) {
    el("error").hidden = false
    el("error").textContent = error.message
}

const names = {10:"Courier",11:"Platform",21:"Entry gate",28:"Scanner",32:"Loading bay",47:"Exit gate",60:"End stop"}
const change = ["","Enter","Stay","Exit"]
const reasons = ["Hit","Self","Mask","Kind"]
const caption = [
    "Cast from the courier’s centre towards the end stop.",
    "Slide a box the size of the courier along the line.",
    "Test the courier’s volume at this boundary."
]

async function startYard({wasm,vert,frag}) {
    const bytes = Uint8Array.from(atob(wasm),c=>c.charCodeAt(0))
    const {instance:{exports:a}} = await WebAssembly.instantiate(bytes)
    a.__wasm_call_ctors()
    const limit = 32+8192*10, size = 112
    const ptr = a.blood_alloc(4*(limit+size),16) >>> 0
    if (!ptr) throw Error("Cannot reserve the frame")
    const data = ptr+limit*4
    const canvas = document.querySelector("canvas")
    const gl = canvas.getContext("webgl2",{alpha:false,antialias:true})
    if (!gl) throw Error("Clearance requires WebGL 2.")
    let renderer = createRenderer(canvas,vert,frag)
    const original = a.yard_open(2,27000)
    if (!original) throw Error("Cannot record the rail journey.")
    let active = original, tick = 47, kind = 0, yaw = 1.05, lost = false, drag, playback, visible
    const tabs = [...document.querySelectorAll(".tabs button")]
    const layers = [...document.querySelectorAll("fieldset input")]
    function request() {
        const mask = layers.reduce((mask,box)=>box.checked ? mask|Number(box.value) : mask,0)
        return [kind,mask,el("exclude").checked ? 10 : 0,Number(el("capacity").value)]
    }
    function state(handle,at,q) {
        if (!a.yard_read(handle,at,...q,data,size)) throw Error("Invalid query or recording boundary.")
        return new Uint32Array(a.memory.buffer,data,size).slice()
    }
    function draw(handle,at,q) {
        if (lost || gl.isContextLost()) throw Error("Waiting for the graphics context.")
        if (!canvas.clientWidth || !canvas.clientHeight) throw Error("The scene has no visible area.")
        const aspect = renderer.resize(devicePixelRatio,1920,1080)
        const overlay = el("overlay").checked
        const count = a.yard_draw(handle,at,...q,aspect,yaw,overlay,ptr,limit)
        if (count <= 0) throw Error("Cannot draw the rail line.")
        gl.clearColor(.064,.102,.15,1)
        renderer.draw(new Float32Array(a.memory.buffer,ptr,limit),count)
        if (gl.getError() !== gl.NO_ERROR || gl.isContextLost()) throw Error("Failed to present the scene.")
        visible = {q,yaw,overlay}
        canvas.style.visibility = ""
    }
    function rollback(error) {
        pause()
        drag = null
        if (visible) {
            const {q,overlay} = visible
            kind = q[0]
            yaw = visible.yaw
            for (const box of layers) box.checked = !!(q[1] & Number(box.value))
            el("exclude").checked = !!q[2]
            el("capacity").value = q[3]
            el("overlay").checked = overlay
            el("cursor").value = tick
            // A failed draw may already have written pixels. Never show
            // them beside the previous tick's events or query results.
            try { draw(active,tick,q) }
            catch { canvas.style.visibility = "hidden" }
        }
        showFailure(error)
    }
    function report(row) {
        el("tick").textContent = tick
        el("cursor").value = tick
        el("prev").disabled = tick === 0
        el("next").disabled = tick === 120
        el("path").textContent = caption[kind]
        tabs.forEach((node,i)=>node.setAttribute("aria-pressed",String(i === kind)))
        document.querySelector(".legend").hidden = !el("overlay").checked
        const events = el("event")
        events.replaceChildren()
        for (let i=0; i<row[22]; ++i) {
            const id = row[23+i*2], action = row[24+i*2]
            const name = document.createElement("b")
            name.textContent = change[action]+" · "+names[id]
            if (i) events.append("\n")
            events.append(name,"  ·  ID "+id+(id === 32 && !row[47] ? " removed" : ""))
        }
        if (!row[22]) events.textContent = tick ? "No trigger event" : "Initial boundary"
        if (row[1]) events.append("  ·  Riding platform "+row[1])
        for (const item of document.querySelectorAll(".stops button"))
            item.setAttribute("aria-current",String(Number(item.value) === tick))
        el("removal").textContent = row[2] === 4 ?
            "The bay uses the service layer. The courier skips it, so its removal causes no exit." :
            "The loading bay is removed on tick 63. Step to boundary 64 to inspect the exit."
        el("totals").textContent = row[48]+" accepted   ·   "+row[49]+" rejected   ·   Mask "+row[53]
        el("overflow").hidden = !row[50]
        el("overflow").textContent = row[50]+" omitted by the limit. Grey outlines have no displayed result."
        const list = el("hits")
        list.replaceChildren()
        const count = Math.min(row[48],row[51])+Math.min(row[49],row[51])
        for (let i=0; i<count; ++i) {
            const [id,n,d,reason,trigger,layer] = row.subarray(56+i*8,62+i*8)
            const item = document.createElement("li")
            const label = document.createElement("span")
            const detail = document.createElement("small")
            label.className = reason ? "badge rejected" : "badge"
            label.textContent = id+" · "+names[id]
            const time = kind === 2 ? "" : " · "+(100*n/d).toFixed(1)+"%"
            detail.textContent = reasons[reason]+" · L"+layer+time
            item.title = (trigger ? "Trigger" : "Solid")+" · path fraction "+n+"/"+d
            item.append(label,detail)
            list.append(item)
        }
    }
    function present(at = tick, redrawOnly = false) {
        if (lost) return false
        try {
            const q = request()
            if (redrawOnly) {
                draw(active,tick,q)
            } else {
                const row = state(active,at,q)
                draw(active,at,q)
                tick = at
                report(row)
            }
            if (!redrawOnly) el("error").hidden = true
            return true
        } catch (error) {
            rollback(error)
            return false
        }
    }
    function pause() {
        if (playback) cancelAnimationFrame(playback.id)
        playback = null
        el("play").setAttribute("aria-label","Play")
        el("play").querySelector("path").setAttribute("d","M5 3 21 12 5 21Z")
    }
    function seek(at) {
        pause()
        if (!lost) present(Math.max(0,Math.min(120,at)))
    }
    function toggle() {
        if (lost) return
        if (playback) { pause(); return }
        if (tick === 120 && !present(0)) return
        playback = {origin:tick,begin:Math.round(performance.now()*1e6)}
        el("play").setAttribute("aria-label","Pause")
        el("play").querySelector("path").setAttribute("d","M5 4H10V20H5ZM14 4H19V20H14Z")
        function step(now) {
            if (!playback) return
            const dt = Math.max(0,Math.round(now*1e6)-playback.begin)
            const at = Math.min(120,playback.origin+Math.floor(60*dt/1e9))
            if (at > tick && !present(at)) return
            if (tick === 120) pause()
            else playback.id = requestAnimationFrame(step)
        }
        playback.id = requestAnimationFrame(step)
    }
    function markers(handle) {
        const items = []
        for (let at=1; at<=120; at++) {
            const row = state(handle,at,[0,0,10,0])
            for (let i=0; i<row[22]; ++i) {
                const action = row[24+i*2]
                if (action === 2) continue
                const item = document.createElement("button")
                item.type = "button"
                item.value = at
                item.textContent = change[action]+" "+at
                item.setAttribute("aria-label",change[action]+" "+names[row[23+i*2]]+" at "+at)
                item.onclick = () => seek(at)
                items.push(item)
            }
        }
        return items
    }
    function install(handle) {
        pause()
        if (!handle) throw Error("Invalid layer or volume.")
        const q = request()
        let items,row
        try {
            items = markers(handle)
            row = state(handle,tick,q)
            draw(handle,tick,q)
        } catch (error) {
            if (handle !== original) a.yard_close(handle)
            throw error
        }
        if (active !== original) a.yard_close(active)
        active = handle
        const trial = active !== original
        el("mode").textContent = trial ? "Trial" : "Original"
        el("mode").classList.toggle("trial",trial)
        el("undo").disabled = !trial
        el("layer").value = row[2]
        el("radius").value = row[3]
        document.querySelector(".stops").replaceChildren(...items)
        report(row)
        el("error").hidden = true
    }
    function replace(restore) {
        try {
            install(restore ? original : a.yard_open(Number(el("layer").value),Number(el("radius").value)))
        } catch (error) { rollback(error) }
    }
    el("record").onclick = () => replace(false)
    el("undo").onclick = () => replace(true)
    el("play").onclick = toggle
    el("prev").onclick = () => seek(tick-1)
    el("next").onclick = () => seek(tick+1)
    el("cursor").oninput = () => seek(el("cursor").valueAsNumber)
    el("home").onclick = () => { yaw = 1.05; present() }
    tabs.forEach((node,i)=>node.onclick = () => { kind = i; seek(tick) })
    for (const box of [...layers,el("exclude"),el("capacity"),el("overlay")]) box.onchange = () => seek(tick)
    canvas.onkeydown = e => {
        if (e.altKey || e.ctrlKey || e.metaKey) return
        if (e.key === "ArrowLeft") seek(tick-1)
        else if (e.key === "ArrowRight") seek(tick+1)
        else if (e.key === " ") { if (!e.repeat) toggle() }
        else if (e.key === "a" || e.key === "d") { yaw += e.key === "a" ? -.1 : .1; present() }
        else return
        e.preventDefault()
    }
    canvas.onpointerdown = e => {
        if (!e.isPrimary || e.button || lost) return
        canvas.focus({preventScroll:true})
        canvas.setPointerCapture(e.pointerId)
        drag = {id:e.pointerId,x:e.clientX,yaw}
    }
    canvas.onpointermove = e => {
        if (e.pointerId !== drag?.id || lost) return
        yaw = drag.yaw+(e.clientX-drag.x)*.008
        present(tick,true)
    }
    canvas.onlostpointercapture = () => { drag = null }
    canvas.addEventListener("webglcontextlost",e => {
        e.preventDefault()
        pause()
        drag = null
        lost = true
        document.querySelector(".layout").inert = true
        showFailure(Error("Graphics paused. Waiting for WebGL to return."))
    })
    canvas.addEventListener("webglcontextrestored",() => {
        try {
            renderer = createRenderer(canvas,vert,frag)
            lost = false
            present()
            document.querySelector(".layout").inert = false
        } catch (error) { showFailure(error) }
    })
    const observer = new ResizeObserver(() => {
        // A hidden or minimised viewport can briefly have no area.
        if (canvas.clientWidth && canvas.clientHeight) present(tick,true)
    })
    document.addEventListener("visibilitychange",() => { if (document.hidden) pause() })
    window.addEventListener("pagehide",e => {
        pause()
        if (e.persisted) return
        observer.disconnect()
        renderer.destroy()
        if (active !== original) a.yard_close(active)
        a.yard_close(original)
    })
    install(original)
    observer.observe(canvas)
}
