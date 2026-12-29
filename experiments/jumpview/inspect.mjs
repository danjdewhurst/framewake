import {createFlight, PACK_BYTES} from "./flight.mjs"
import {createRenderer} from "../gantryart/viewer.mjs"
import {element, metrics, setTimeline, explain, showTrace} from "./readout.mjs"

const clamp = (value, lo, hi) => Math.max(lo,Math.min(value,hi))
const decode = text => Uint8Array.from(atob(text), c => c.charCodeAt(0))

let noticeTimer
function notice(text, persistent = false) {
    clearTimeout(noticeTimer)
    element("notice").textContent = text
    element("notice").hidden = !text
    if (text && !persistent) noticeTimer = setTimeout(() => notice(""),6000)
}

function showFailure(error) {
    console.error(error)
    notice("Cannot draw the jump. Check that WebGL 2 is available and reopen this file.",true)
}

function makePane(key, name, letter) {
    const root = element(key)
    root.append(element("pane").content.cloneNode(true))
    const get = css => root.querySelector(css)
    get(".badge").textContent = letter
    get(".caption strong").textContent = name
    const download = get(".download")
    download.title = "Save "+name.toLowerCase()+" recording (.gscn)"
    download.setAttribute("aria-label",download.title)
    const canvas = get("canvas")
    canvas.setAttribute("aria-label",name+" scene")
    return {root, name, canvas, download, label:get(".filename"), select:get("select"),
        discard:get(".discard"), empty:get(".absent"), values:root.querySelectorAll(".metrics strong"),
        clip:null, row:new Int32Array(40), renderer:null}
}

export async function startInspector(assets) {
    const main = document.querySelector("main")
    const guide = element("guide"), details = element("details")
    const original = makePane("original","Original","A")
    const revision = makePane("revision","Revision","B")
    original.select.remove()
    original.discard.remove()
    const panes = [original,revision]
    const modes = Array.from(document.querySelectorAll("[data-mode]"))
    const sample = name => ({data:decode(assets[name]), name:name+".pack", sample:name})
    const flight = await createFlight(decode(assets.wasm))
    let at = 59, end = 180, mode = 0, wide = false
    let yaw = 1.92, pitch = 0.18, zoom = 1.12, drag = null
    let pending = 0, playing = false, start, from, sequence = 0

    function draw(pane, partner) {
        const {canvas,renderer,clip} = pane
        if (!renderer || !clip || at > clip.end) return
        const ratio = Math.min(devicePixelRatio,2,2560/Math.max(canvas.clientWidth,canvas.clientHeight))
        const w = Math.round(canvas.clientWidth*ratio), h = Math.round(canvas.clientHeight*ratio)
        if (!w || !h) return
        if (canvas.width !== w) canvas.width = w
        if (canvas.height !== h) canvas.height = h
        if (!flight.paint(clip.id,partner.clip?.id ?? 0n,at,mode+(wide ? 2 : 0),
                          [yaw,pitch,zoom,w/h],renderer.draw)) throw new Error("Cannot prepare frame")
    }
    function redraw() {
        if (!pending) pending = requestAnimationFrame(render)
    }
    function render(now) {
        pending = 0
        try {
            if (playing) {
                at = clamp(from+Math.floor((now-start)*60/1000),from,end)
                if (at === end) pause()
                else redraw()
            }
            for (const pane of panes) {
                if (pane.clip && at <= pane.clip.end && !flight.read(pane.clip.id,at,pane.row))
                    throw new Error("Missing recorded boundary")
                metrics(pane,at)
            }
            element("current").textContent = at
            element("seek").value = at
            element("cursor").style.left = 100*at/end+"%"
            element("back").disabled = !at
            element("next").disabled = at === end
            for (const button of document.querySelectorAll(".markers button"))
                button.classList.toggle("current",Number(button.value) === at)
            element("finding").textContent = explain(at,original,revision)
            draw(original,revision)
            draw(revision,original)
            main.dataset.boundary = at
        } catch (error) { pause(); showFailure(error) }
    }
    function pause() {
        playing = false
        element("play").setAttribute("aria-label","Play")
        element("play").querySelector("path").setAttribute("d","M7 4v16l13-8Z")
    }
    function play() {
        if (playing) return pause()
        if (at === end) at = 0
        start = performance.now()
        from = at
        playing = true
        element("play").setAttribute("aria-label","Pause")
        element("play").querySelector("path").setAttribute("d","M7 5h3v14H7ZM14 5h3v14h-3Z")
        redraw()
    }
    function seek(value) {
        pause()
        at = clamp(value,0,end)
        redraw()
    }
    function camera() {
        main.classList.toggle("flat",mode === 5)
        for (const button of modes)
            button.setAttribute("aria-pressed",Number(button.dataset.mode) === mode)
        element("hint").textContent = mode === 5 ? "Side view · 25 cm grid" : "Drag to orbit · Scroll to zoom"
        element("wide").setAttribute("aria-pressed",wide)
        element("reset").textContent = Math.round(zoom*100)+"%"
        element("out").disabled = zoom <= 0.25
        element("in").disabled = zoom >= 4
        redraw()
    }
    function reset() {
        yaw = 1.92
        pitch = 0.18
        zoom = 1.12
        wide = false
        drag = null
        camera()
    }
    function magnify(factor) {
        zoom = clamp(zoom*factor,0.25,4)
        camera()
    }

    function present() {
        for (const pane of panes) {
            pane.label.textContent = pane.label.title = pane.clip?.name ?? ""
            pane.download.disabled = !pane.clip
        }
        revision.discard.disabled = !revision.clip
        revision.select.value = revision.clip?.sample ?? "empty"
        end = setTimeline(original.clip,revision.clip)
        seek(at)
    }
    // Both sample packs must pass the same validation as dropped files.
    // Stage the CPU clips and GPU textures before retiring either old run.
    function change(a, b) {
        ++sequence
        pause()
        drag = null
        const prepared = []
        function prepare(pane, file, source) {
            if (!pane.renderer) throw new Error("Display unavailable. Wait for graphics recovery.")
            const id = flight.load(file.data,source)
            if (!id) throw new Error("Invalid jump pack. Revisions need the same deck ID.")
            const item = {id, pane, name:file.name, sample:file.sample, meta:new Int32Array(40)}
            prepared.push(item)
            if (!flight.read(id,0,item.meta) ||
                !flight.paint(id,0n,1,1,[yaw,pitch,zoom,1],() => {}))
                throw new Error("Cannot prepare the deck.")
            item.end = item.meta[1]
            item.finish = pane.renderer.stageTexture(flight.texture(id))
            return id
        }
        try {
            const source = a ? prepare(original,a,0n) : original.clip.id
            if (b) prepare(revision,b,source)
        } catch (error) {
            for (const item of prepared) {
                item.finish?.(false)
                flight.drop(item.id)
            }
            if (!original.clip) throw error
            present()
            notice(error.message+" The current recordings are unchanged.")
            return false
        }
        // A file read may finish after the trace was opened. Never leave
        // the previous comparison visible over the new recordings.
        if (details.open) details.close()
        for (const item of prepared) {
            item.finish(true)
            flight.drop(item.pane.clip?.id)
            item.pane.clip = {id:item.id, name:item.name, sample:item.sample, meta:item.meta, end:item.end}
        }
        if (!b) {
            flight.drop(revision.clip?.id)
            revision.clip = null
        }
        present()
        notice("")
        return true
    }
    function samples() {
        if (change(sample("original"),sample("trial"))) {
            mode = 0
            reset()
            seek(59)
        }
    }
    const discard = () => change(null,null)
    const compare = name => change(null,sample(name))
    async function readFile(pane, files) {
        pause()
        const ticket = ++sequence
        const file = files[0]
        if (files.length !== 1 || !file.size || file.size > PACK_BYTES || file.size%4)
            return notice("Choose one complete FWA1 pack. The current recordings are unchanged.")
        let bytes
        try { bytes = await file.arrayBuffer() }
        catch {
            if (ticket === sequence) notice("Cannot read this file. The current recordings are unchanged.")
            return
        }
        if (ticket !== sequence) return
        const next = {name:file.name, sample:"local", data:new Uint8Array(bytes)}
        if (pane === original) change(next,null)
        else change(null,next)
    }
    function choose(pane) {
        ++sequence
        pause()
        const input = element("pack")
        input.value = ""
        input.onchange = () => readFile(pane,input.files)
        input.click()
    }
    function save(pane) {
        pause()
        const data = flight.recording(pane.clip.id)
        const link = document.createElement("a")
        link.href = URL.createObjectURL(new Blob([data],{type:"application/octet-stream"}))
        link.download = pane.root.id+".gscn"
        link.click()
        setTimeout(() => URL.revokeObjectURL(link.href),30000)
    }

    function availability() {
        const lost = panes.some(p => !p.renderer)
        main.inert = lost
        element("open").disabled = element("replace").disabled = element("samples").disabled = lost
        notice(lost ? "Graphics paused. Waiting for WebGL to recover." : "",true)
    }
    function connect(pane) {
        const {canvas,root} = pane
        const renderer = () => createRenderer(canvas,assets.vert,assets.frag)
        pane.renderer = renderer()
        pane.download.onclick = () => save(pane)
        canvas.addEventListener("webglcontextlost",event => {
            event.preventDefault()
            pause()
            drag = null
            ++sequence
            pane.renderer = null
            availability()
        })
        canvas.addEventListener("webglcontextrestored",() => {
            try {
                const next = renderer()
                if (pane.clip) next.upload(flight.texture(pane.clip.id))
                pane.renderer = next
                availability()
                redraw()
            } catch (error) { showFailure(error) }
        })
        canvas.onpointerdown = event => {
            if (drag || mode === 5 || event.button !== 0) return
            canvas.setPointerCapture(event.pointerId)
            drag = {id:event.pointerId,x:event.clientX,y:event.clientY}
        }
        canvas.onpointermove = event => {
            if (drag?.id !== event.pointerId || mode === 5) return
            yaw = (yaw+(event.clientX-drag.x)*0.009)%(2*Math.PI)
            pitch = clamp(pitch+(event.clientY-drag.y)*0.008,-1.52,1.52)
            drag.x = event.clientX
            drag.y = event.clientY
            redraw()
        }
        canvas.onlostpointercapture = canvas.onpointercancel = event => {
            if (drag?.id === event.pointerId) drag = null
        }
        canvas.onwheel = event => {
            if (event.ctrlKey || event.metaKey) return
            event.preventDefault()
            magnify(Math.exp(-0.002*clamp(event.deltaY,-200,200)))
        }
        root.ondragover = event => { event.preventDefault(); root.classList.add("over") }
        root.ondragleave = event => {
            if (!root.contains(event.relatedTarget)) root.classList.remove("over")
        }
        root.ondrop = event => {
            event.preventDefault()
            root.classList.remove("over")
            readFile(pane,event.dataTransfer.files)
        }
        new ResizeObserver(redraw).observe(canvas)
    }
    for (const pane of panes) connect(pane)
    window.ondragover = window.ondrop = event => event.preventDefault()
    window.onresize = redraw
    document.onvisibilitychange = () => { if (document.hidden) pause() }

    element("play").onclick = play
    element("back").onclick = () => seek(at-1)
    element("next").onclick = () => seek(at+1)
    element("seek").oninput = event => seek(Number(event.target.value))
    for (const button of document.querySelectorAll(".markers button"))
        button.onclick = () => seek(Number(button.value))
    for (const button of modes) button.onclick = () => {
        drag = null
        mode = Number(button.dataset.mode)
        camera()
    }
    element("wide").onclick = () => { wide = !wide; camera() }
    element("reset").onclick = reset
    element("out").onclick = () => magnify(1/1.15)
    element("in").onclick = () => magnify(1.15)
    element("open").onclick = () => choose(original)
    element("replace").onclick = () => choose(revision)
    revision.select.onchange = () => compare(revision.select.value)
    revision.discard.onclick = discard
    element("help").onclick = () => { pause(); drag = null; guide.showModal() }
    element("samples").onclick = () => { guide.close(); samples() }
    element("trace").onclick = () => {
        pause()
        drag = null
        // A key or a pending file read can have sought since the last paint.
        if (pending) { cancelAnimationFrame(pending); render(performance.now()) }
        showTrace(at,original,revision)
    }
    document.onkeydown = event => {
        if (guide.open || details.open || event.ctrlKey || event.altKey || event.metaKey ||
            event.target.matches("select") || main.inert) return
        const key = event.key.toLowerCase()
        if (event.repeat && !["arrowleft","arrowright","-","=","+"].includes(key)) return
        if (key === " " && event.target.matches("button:focus-visible")) return
        if (key === " ") play()
        else if (key === "arrowleft") seek(at-1)
        else if (key === "arrowright") seek(at+1)
        else if (key === "home") seek(0)
        else if (key === "end") seek(end)
        else if (key === "escape") discard()
        else if (key === "1") compare("original")
        else if (key === "2") compare("visual")
        else if (key === "3") compare("trial")
        else if (key === "f" && !element("first").hidden) element("first").click()
        else if (key === "c") modes[(modes.findIndex(m => +m.dataset.mode === mode)+1)%modes.length].click()
        else if (key === "w") element("wide").click()
        else if (key === "r") reset()
        else if (key === "+" || key === "=") magnify(1.15)
        else if (key === "-") magnify(1/1.15)
        else return
        event.preventDefault()
    }
    samples()
    availability()
}
