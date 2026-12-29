import {createDeck, PACK_BYTES} from "./deck.mjs"
import {createRenderer} from "../gantryart/viewer.mjs"

const element = id => document.getElementById(id)
const clamp = (value,min,max) => Math.max(min,Math.min(value,max))
const decode = text => Uint8Array.from(atob(text),c => c.charCodeAt(0))

function problem(message) {
    element("problem").textContent = message
    element("problem").hidden = !message
}

function showFailure(error) {
    console.error(error)
    problem("Cannot draw this deck. Check that WebGL 2 is available, then reopen the viewer.")
    for (const button of document.querySelectorAll("button:not(#help,dialog button)")) button.disabled = true
}

function orient(frame) {
    // Each column of the camera basis projects one world axis into the dial.
    for (const [i,axis] of ["X","Y","Z"].entries()) {
        const group = element("axis"+axis)
        const x = 40*frame[28+i]
        const y = -40*frame[4*i+1]/frame[27]
        group.querySelector("line").setAttribute("x2",x)
        group.querySelector("line").setAttribute("y2",y)
        group.querySelector("circle").setAttribute("cx",x)
        group.querySelector("circle").setAttribute("cy",y)
        group.querySelector("text").setAttribute("x",x)
        group.querySelector("text").setAttribute("y",y)
    }
}

export async function startViewer(assets) {
    const canvas = element("scene")
    const guide = element("guide")
    const samples = {beacon:"Breakwater light",parcel:"Parcel deck"}
    const pointers = new Map()
    let renderer, animation, noticeTimer, selection = 0, closed = false
    let yaw, pitch, zoom, info = ""
    element("help").onclick = () => { pointers.clear(); guide.showModal() }
    const deck = await createDeck(decode(assets.wasm))
    const surface = () => createRenderer(canvas,assets.vert,assets.frag)

    function notify(text) {
        clearTimeout(noticeTimer)
        const status = element("notice")
        status.textContent = text
        status.hidden = !text
        if (text) noticeTimer = setTimeout(() => { status.hidden = true },4000)
    }
    function draw() {
        animation = 0
        if (closed || !renderer) return
        const ratio = Math.min(devicePixelRatio,2,2560/Math.max(canvas.clientWidth,canvas.clientHeight))
        const w = Math.round(canvas.clientWidth*ratio), h = Math.round(canvas.clientHeight*ratio)
        if (!w || !h) return
        if (canvas.width !== w) canvas.width = w
        if (canvas.height !== h) canvas.height = h
        try {
            const n = deck.prepare([yaw,pitch,zoom,w/h])
            if (!n) throw new Error("Invalid deck camera")
            renderer.draw(deck.frame,n)
            orient(deck.frame)
            element("details").textContent = info+" · "+n/3+(n === 3 ? " triangle" : " triangles")
            element("zoom").value = Math.round(zoom*100)+"%"
            element("out").disabled = zoom <= 0.25
            element("in").disabled = zoom >= 4
            element("stage").dataset.ready = "true"
        } catch (error) { fail(error) }
    }
    function request() {
        if (!animation && !closed && renderer) animation = requestAnimationFrame(draw)
    }
    function reset() {
        pointers.clear()
        yaw = 2.1
        pitch = 0.56
        zoom = 1
        request()
    }
    function move(x,y,factor = 1) {
        if (!renderer) return
        yaw = Math.atan2(Math.sin(yaw+x),Math.cos(yaw+x))
        pitch = clamp(pitch+y,-1.52,1.52)
        zoom = clamp(zoom*factor,0.25,4)
        request()
    }
    function install(data,name,sample) {
        try {
            if (!deck.open(data,renderer.upload)) return notify("Invalid FWA1 pack. The current deck is unchanged.")
        } catch (error) {
            if (!deck.texture) throw error
            return notify("Cannot upload the texture. The current deck is unchanged.")
        }
        const head = new DataView(data.buffer,data.byteOffset,data.byteLength)
        const draws = head.getInt32(36,true), meshes = head.getInt32(40,true)
        info = draws+" draw"+(draws === 1 ? "" : "s")+" · "+meshes+" mesh"+(meshes === 1 ? "" : "es")
        element("support").textContent = "Support "+head.getInt32(8,true)
        element("title").textContent = name
        element("title").title = name
        for (const id in samples) element(id).setAttribute("aria-pressed",String(sample === id))
        notify("")
        reset()
    }
    function choose(id) {
        selection++
        if (renderer) install(decode(assets[id]),samples[id],id)
    }
    async function open(file) {
        const token = ++selection
        if (!renderer || closed) return
        if (!file || !file.size || file.size%4 || file.size > PACK_BYTES)
            return notify("Choose one FWA1 pack up to 188,148 bytes.")
        let data
        try { data = new Uint8Array(await file.arrayBuffer()) }
        catch {
            if (token === selection) notify("Could not read this file. The current deck is unchanged.")
            return
        }
        if (token === selection && renderer && !closed) install(data,file.name)
    }
    for (const id in samples) element(id).onclick = () => choose(id)
    element("open").onclick = () => element("file").click()
    element("file").onchange = event => {
        const [file] = event.target.files
        event.target.value = ""
        if (file) open(file).catch(fail)
    }
    window.ondragover = event => event.preventDefault()
    window.ondrop = event => {
        event.preventDefault()
        const files = event.dataTransfer.files
        if (!guide.open) open(files.length === 1 ? files[0] : null).catch(fail)
    }
    element("reset").onclick = reset
    element("in").onclick = () => move(0,0,1.125)
    element("out").onclick = () => move(0,0,1/1.125)
    const shortcuts = {
        ArrowLeft:() => move(-0.1,0), ArrowRight:() => move(0.1,0),
        ArrowUp:() => move(0,0.1), ArrowDown:() => move(0,-0.1),
        "+":element("in").onclick, "=":element("in").onclick, "-":element("out").onclick,
        "1":() => choose("beacon"), "2":() => choose("parcel"), r:reset, R:reset
    }
    window.onkeydown = event => {
        if (guide.open || !renderer || event.ctrlKey || event.altKey || event.metaKey) return
        if (!Object.hasOwn(shortcuts,event.key)) return
        event.preventDefault()
        if (!event.repeat || !["1","2"].includes(event.key)) shortcuts[event.key]()
    }
    canvas.onwheel = event => {
        if (event.ctrlKey || !event.deltaY) return
        event.preventDefault()
        move(0,0,1.125**-Math.sign(event.deltaY))
    }
    canvas.onpointerdown = event => {
        if (!renderer || event.button !== 0 || pointers.size >= 2) return
        canvas.setPointerCapture(event.pointerId)
        pointers.set(event.pointerId,event)
    }
    canvas.onpointermove = event => {
        const prev = pointers.get(event.pointerId)
        if (!prev) return
        pointers.set(event.pointerId,event)
        if (pointers.size === 1) {
            move((event.clientX-prev.clientX)*0.008,(event.clientY-prev.clientY)*0.008)
        } else {
            const other = Array.from(pointers.values()).find(e => e !== event)
            const distance = p => Math.hypot(p.clientX-other.clientX,p.clientY-other.clientY)
            move(0,0,Math.max(distance(event),8)/Math.max(distance(prev),8))
        }
    }
    canvas.onpointercancel = canvas.onpointerup = canvas.onlostpointercapture =
        event => pointers.delete(event.pointerId)
    window.onblur = () => pointers.clear()
    function controls(disabled) {
        for (const id of ["open","in","out","reset","beacon","parcel"]) element(id).disabled = disabled
    }
    canvas.addEventListener("webglcontextlost",event => {
        if (closed) return
        event.preventDefault()
        selection++
        pointers.clear()
        controls(true)
        renderer = null
        problem("Graphics paused. Waiting for WebGL to recover.")
    })
    canvas.addEventListener("webglcontextrestored",() => {
        if (closed) return
        try {
            renderer = surface()
            renderer.upload(deck.texture)
            problem("")
            controls(false)
            request()
        } catch (error) { fail(error) }
    })
    const observer = new ResizeObserver(request)
    observer.observe(canvas)
    window.addEventListener("resize",request)
    function close() {
        if (closed) return
        closed = true
        observer.disconnect()
        renderer?.destroy()
        renderer = null
        deck.close()
    }
    function fail(error) {
        close()
        showFailure(error)
    }
    window.addEventListener("pagehide",event => { if (!event.persisted) close() })
    try {
        renderer = surface()
        choose("beacon")
        controls(false)
    } catch (error) { fail(error) }
}
