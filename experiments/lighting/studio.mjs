const byId = id => document.getElementById(id)
const canvas = byId("view")
const tiers = ["", "Direct", "Standard", "High"]
const stages = [
    [], ["Lighting + tone"], ["Shadows", "Lighting", "Display"],
    ["Shadows", "Lighting", "Bloom", "Display"]
]

function report(text = "", warn = false) {
    byId("notice").textContent = text
    byId("notice").classList.toggle("warn", warn)
}

// Blood returns the canonical file and the tier actually installed. Copy
// results before calling into Wasm again, as the memory may have grown.
async function device(gl) {
    let api
    const driver = webGL(gl, () => api.memory)
    const binary = Uint8Array.from(atob(wasmData), ch => ch.charCodeAt(0))
    const {instance} = await WebAssembly.instantiate(binary, {env:driver.env})
    api = instance.exports
    api.__wasm_call_ctors()
    const data = api.blood_alloc(8224, 16) >>> 0
    if (!data) throw Error("Cannot reserve the file buffer.")
    const log = data + 4096, facts = log + 4096
    const encode = new TextEncoder(), decode = new TextDecoder()
    const view = () => new Uint8Array(api.memory.buffer, data, 4096)
    function check(result) {
        if (!result) {
            const bytes = new Uint8Array(api.memory.buffer, log, 4096)
            throw Error(decode.decode(bytes.subarray(0, bytes.indexOf(0))) || "Graphics device error.")
        }
        return result
    }
    return {
        forget() { driver.lost() },
        open(game) {
            const id = api.light_open(game)
            if (!id) throw Error("Cannot open the recording.")
            return {
                read() {
                    const n = api.light_read(id, data, 4096)
                    if (!n) throw Error("Cannot read the current recipe.")
                    return decode.decode(view().subarray(0, n))
                },
                apply(file) {
                    const bytes = typeof file === "string" ? encode.encode(file) : file
                    if (bytes.length > 4096) throw Error("The lighting file exceeds 4,096 bytes.")
                    view().set(bytes)
                    return check(api.light_edit(id, data, bytes.length, log, 4096))
                },
                draw(tick) {
                    const sent = check(api.light_draw(id, tick, facts, 5, log, 4096))
                    return [...new Int32Array(api.memory.buffer, facts, 5), sent]
                },
                // Four pictures of the tick and then one pixel after each further
                // draw. Reading one pixel waits for the device, so that the time of
                // a draw and the time of its readback stay apart.
                inspect(original, tick, x, y) {
                    const size = 800*450*4, room = 32768
                    const buffer = api.blood_alloc(size + room, 16) >>> 0
                    if (!buffer) throw Error("Cannot reserve room for the pictures.")
                    const pixel = (a,b) => gl.readPixels(a,b,1,1,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array(api.memory.buffer,buffer,4))
                    try {
                        const text = encode.encode(original)
                        view().set(text)
                        check(api.light_keep(id, data, text.length, log, 4096))
                        const pictures = [], cost = {draw:0, read:0, step:0, steps:0}
                        for (let slot=0; slot<4; slot++) {
                            const start = performance.now()
                            check(api.light_shoot(id, tick, slot, log, 4096))
                            pixel(0,0)
                            const drawn = performance.now()
                            const bytes = new Uint8Array(api.memory.buffer, buffer, size)
                            gl.readPixels(0,0,800,450,gl.RGBA,gl.UNSIGNED_BYTE,bytes)
                            cost.draw += drawn-start
                            cost.read += performance.now()-drawn
                            if (gl.getError() || !api.light_store(id, slot, buffer, size)) throw Error("Cannot read the picture back.")
                            pictures.push(new Uint8Array(api.memory.buffer, buffer, size).slice())
                        }
                        if (!api.light_ask(id, x, y)) throw Error("Choose a pixel in the picture.")
                        const start = performance.now()
                        while (check(api.light_next(id, log, 4096)) === 1) {
                            pixel(x,449-y)
                            if (gl.getError() || !api.light_answer(id, buffer, 4)) throw Error("Cannot read the pixel back.")
                            cost.steps++
                        }
                        cost.step = performance.now()-start
                        const n = api.light_evidence(id, buffer + size, room)
                        if (!n) throw Error("Cannot explain this pixel.")
                        const evidence = JSON.parse(decode.decode(new Uint8Array(api.memory.buffer, buffer + size, n)))
                        return {evidence, pictures, cost}
                    } finally { api.blood_free(buffer, size + room) }
                },
                // Where the recording has an object at a tick. It draws nothing.
                select(kind, number, tick) {
                    const n = api.light_select(id, kind, number, tick, data, 4096)
                    return n ? JSON.parse(decode.decode(view().subarray(0, n))) : undefined
                },
                leave() { api.light_leave(id) },
                close() { api.light_close(id) },
                lost() { api.light_lost(id) }
            }
        }
    }
}

const surfaces = [
    ["colour","Base colour","color"], ["metal","Metallic",0,100,"%"],
    ["rough","Roughness",5,100,"%"], ["normal","Normal map",["Smooth","Tiles","Ribs"]],
    ["strength","Strength",0,200,"%"], ["emission","Emission",0,800,"%"]
]
const lamps = [
    ["colour","Colour","color"], ["power","Intensity",0,2000,""],
    ["yaw","Azimuth",-180,180,"°"], ["elevation","Elevation",-85,90,"°"],
    ["distance","Distance",10,300," m",10]
]
const cargo = [
    ["show","Visible","checkbox"], ["cast","Cast shadow","checkbox"],
    ["x","Offset X",-300,300," cm"], ["z","Offset Z",-250,250," cm"],
    ["height","Height",20,240," cm"]
]
const groups = {
    Surfaces: [
        ["Deck","rig.deck",surfaces], ["Cargo paint","rig.paint",surfaces]
    ],
    Lights: [
        ["Key · spot","rig.key",lamps],
        ["Movement","rig",[["swing","Sweep",0,180,"°"], ["shadows","Shadows","checkbox"]]],
        ["Fill · point","rig.fill",lamps]
    ],
    Objects: [
        ["Cargo A","left",cargo], ["Cargo B","right",cargo,
            "Positions follow the first moving platform. These props only affect the picture."]
    ],
    Finish: [
        ["Environment","rig",[["sky","Sky","color"], ["ground","Ground","color"], ["ambient","Ambient",0,300,"%"]]],
        ["Display","rig",[["exposure","Exposure",5,400,"%"], ["film","Film curve","checkbox"],
            ["smooth","Edge AA","checkbox"], ["bloom","Bloom",0,200,"%"]],
            "High adds bloom. Standard keeps shadows and edge smoothing. Direct draws lighting and tone in one pass."]
    ]
}
const section = (recipe, key) => key.split(".").reduce((obj, part) => obj[part], recipe)
const hex = n => "#" + n.toString(16).padStart(6, "0")

async function start() {
    let gpu
    const records = [{name:"Gantry", scene:"Freight yard"}, {name:"Skyhook", scene:"Harbour lift"}]
    for (const item of records) Object.assign(item, {history:[], tick:0})
    let game, session, record, active = "Surfaces", effective, paused = true, revision = 0
    let lost = true, raf = 0, startTime, first
    const tick = byId("tick"), play = byId("play"), quality = byId("quality")
    const tabs = byId("tabs"), controls = byId("controls")
    const panel = () => JSON.parse(record.file)
    const inspector = pixelPanel({canvas, overlay:byId("marks"), host: {
        root:controls, pause, status, tick:() => record.tick, file:() => record.file, record:() => record,
        first:() => record.original, original:() => record.kept ?? record.original, keep(file) { record.kept = file },
        lost:() => lost, seek:t => seek(t), select:(kind,id) => session.select(kind,id,record.tick), report:text => report(text,true),
        // Put the ordinary frame back, also after a failure.
        inspect(x,y) {
            try { return session.inspect(record.kept ?? record.original,record.tick,x,y) }
            finally { draw(record.tick) }
        },
        jump(tab,path,key) {
            select(tab)
            const el = controls.querySelector(`[data-path="${path}"][data-key="${key}"]`)
            el.closest("fieldset").scrollIntoView({block:"nearest"})
            el.focus()
        }
    }})
    const fallback = () => tiers[effective] !== panel().rig.quality

    function status(info) {
        if (fallback()) {
            report((info ? info + " " : "") + "Requested " + panel().rig.quality +
                ". Using " + tiers[effective] + " because the device could not install that quality.", true)
        } else report(info)
    }
    function pause() {
        paused = true
        cancelAnimationFrame(raf)
        play.setAttribute("aria-label", "Play")
        byId("symbol").setAttribute("d", "M3 1v14l12-7Z")
    }
    function draw(t, frame) {
        if (lost) return
        const [x,y,z,count,bytes,sent] = frame ?? session.draw(t)
        record.tick = t
        tick.value = t
        byId("now").textContent = t
        byId("back").disabled = t === 0
        byId("next").disabled = t === 240
        byId("stats").textContent = tiers[effective] + " · " + count/3 + " triangles · " +
            (bytes / 1048576).toFixed(2) + " MiB textures · " + (sent / 1024).toFixed(0) + " KiB uploaded"
        // Grid coordinates are reported by both hosts for frame comparisons.
        canvas.dataset.frame = [t,effective,x,y,z,count,bytes,sent].join(" ")
        inspector.stale()
    }
    function seek(t) {
        pause()
        try { draw(t) } catch (e) { tick.value = record.tick; report(e.message, true) }
    }
    function update(time) {
        if (paused || lost) return
        startTime ??= time
        const t = Math.min(240, first + Math.floor(Math.max(0,time-startTime) * 60 / 1000))
        if (t !== record.tick) {
            try { draw(t) } catch (e) { pause(); report(e.message,true); return }
        }
        if (t === 240) pause()
        else raf = requestAnimationFrame(update)
    }
    function toggle() {
        if (!paused) return pause()
        if (lost) return
        if (record.tick === 240) seek(0)
        paused = false
        first = record.tick
        startTime = undefined
        play.setAttribute("aria-label", "Pause")
        byId("symbol").setAttribute("d", "M3 1h4v14H3zM10 1h4v14h-4z")
        raf = requestAnimationFrame(update)
    }

    function refresh() {
        const recipe = panel()
        quality.value = recipe.rig.quality
        byId("undo").disabled = !record.history.length
        byId("reset").disabled = record.file === record.original
        byId("pipeline").replaceChildren(...stages[effective].map(name => {
            const li = document.createElement("li")
            const span = document.createElement("span")
            span.textContent = name
            li.append(span)
            return li
        }))
        for (const el of controls.querySelectorAll("[data-key]")) {
            const {path,key} = el.dataset
            const value = section(recipe,path)[key]
            if (el.type === "checkbox") el.checked = value
            else if (el.type === "color") el.value = hex(value)
            else el.value = value
            el.disabled = ((key === "shadows" || key === "smooth") && effective < 2) ||
                (key === "bloom" && effective < 3) || (key === "strength" && !section(recipe,path).normal)
            if (el.type === "range") {
                const label = value / Number(el.dataset.scale) + el.dataset.unit
                el.nextElementSibling.textContent = label
                el.setAttribute("aria-valuetext",label)
            }
        }
    }
    function change(file, note = "", undo = false) {
        if (lost) return
        pause()
        revision++
        try {
            effective = session.apply(file)
            const current = session.read()
            if (undo) record.history.pop()
            else if (record.file !== current) {
                record.history.push(record.file)
                if (record.history.length > 50) record.history.shift()
            }
            record.file = current
            // The panel compares with these settings, also if no frame follows.
            inspector.edited()
            draw(record.tick)
            status(note)
        } catch (e) { report(e.message,true) }
        refresh()
    }
    function select(name) {
        if (active === "Pixel" && name !== active) {
            // Free the pictures and the further renderers with the tab.
            inspector.close()
            session.leave()
        }
        active = name
        for (const tab of tabs.children) tab.setAttribute("aria-pressed",tab.textContent === name)
        controls.replaceChildren()
        if (name === "Pixel") { inspector.open(); refresh(); return }
        for (const [title,path,fields,hint] of groups[name]) {
            const fieldset = document.createElement("fieldset")
            const legend = document.createElement("legend")
            legend.textContent = title
            fieldset.append(legend)
            for (const [key,label,type,max,unit,scale = 1] of fields) {
                const row = document.createElement("label")
                row.className = "setting"
                const text = document.createElement("span")
                text.textContent = label
                const el = document.createElement(Array.isArray(type) ? "select" : "input")
                Object.assign(el.dataset, {path,key})
                el.id = path.replace(".","-") + "-" + key
                el.setAttribute("aria-label",title + " · " + label)
                row.append(text,el)
                if (Array.isArray(type)) type.forEach((item,i) => el.add(new Option(item,i)))
                else if (typeof type === "number") {
                    Object.assign(el,{type:"range",min:type,max})
                    Object.assign(el.dataset,{unit,scale})
                    const output = document.createElement("output")
                    output.setAttribute("for",el.id)
                    row.append(output)
                } else el.type = type
                el.addEventListener("input",() => {
                    const recipe = panel()
                    section(recipe,path)[key] = type === "checkbox" ? el.checked :
                        type === "color" ? parseInt(el.value.slice(1),16) : Number(el.value)
                    change(JSON.stringify(recipe))
                })
                fieldset.append(row)
            }
            if (hint) {
                const help = document.createElement("p")
                help.textContent = hint
                fieldset.append(help)
            }
            controls.append(fieldset)
        }
        refresh()
    }
    function switchGame(index) {
        pause()
        revision++
        const candidate = gpu.open(index)
        const target = records[index]
        let tier, frame
        try {
            target.original ??= candidate.read()
            target.file ??= target.original
            tier = candidate.apply(target.file)
            frame = candidate.draw(target.tick)
        } catch (e) {
            candidate.close()
            if (session) draw(record.tick)
            throw e
        }
        session?.close()
        session = candidate
        record = target
        effective = tier
        game = index
        inspector.forget()
        byId("game").selectedIndex = index
        byId("scene").textContent = record.scene
        select(active)
        draw(record.tick, frame)
        status("")
    }
    for (const name of [...Object.keys(groups),"Pixel"]) {
        const tab = document.createElement("button")
        tab.textContent = name
        tab.onclick = () => select(name)
        tabs.append(tab)
    }
    byId("game").onchange = e => {
        try { switchGame(e.target.selectedIndex) }
        catch (err) { e.target.selectedIndex = game; report(err.message,true) }
    }
    quality.onchange = () => {
        const recipe = panel()
        recipe.rig.quality = quality.value
        change(JSON.stringify(recipe))
    }
    byId("undo").onclick = () => change(record.history.at(-1), "Undid the last lighting edit.",true)
    byId("reset").onclick = () => change(record.original, "Restored the original lighting.")
    byId("save").onclick = () => {
        const link = document.createElement("a")
        link.href = URL.createObjectURL(new Blob([record.file], {type:"application/json"}))
        link.download = record.name.toLowerCase() + ".lighting.json"
        link.click()
        setTimeout(() => URL.revokeObjectURL(link.href), 30000)
    }
    const input = byId("file")
    byId("load").onclick = () => { pause(); revision++; input.click() }
    input.onchange = async () => {
        const file = input.files[0]
        input.value = ""
        if (!file) return
        const epoch = ++revision
        try {
            if (file.size > 4096) throw Error("The lighting file exceeds 4,096 bytes.")
            const bytes = new Uint8Array(await file.arrayBuffer())
            if (epoch === revision) change(bytes, "Opened lighting for " + record.name + ".")
        } catch (err) { if (epoch === revision) report(err.message,true) }
    }
    tick.oninput = () => seek(Number(tick.value))
    byId("back").onclick = () => seek(record.tick-1)
    byId("next").onclick = () => seek(record.tick+1)
    play.onclick = toggle
    document.addEventListener("keydown",event => {
        if (lost || event.altKey || event.ctrlKey || event.metaKey || event.target.closest("input,select,button,summary")) return
        if (event.key === " ") toggle()
        else if (event.key === "ArrowLeft") seek(Math.max(0,record.tick-1))
        else if (event.key === "ArrowRight") seek(Math.min(240,record.tick+1))
        else return
        event.preventDefault()
    })
    document.addEventListener("visibilitychange", () => { if (document.hidden) pause() })
    // Keep save available with a lost device. A transient failure during
    // restoration should never force the user to reload and lose edits.
    const retry = byId("retry")
    function suspend() {
        pause()
        lost = true
        revision++
        for (const item of document.querySelectorAll("#stage, .bar, #controls, #tabs")) item.inert = true
        byId("game").disabled = byId("load").disabled = true
        byId("save").disabled = !session
        retry.hidden = true
    }
    suspend()
    const gl = canvas.getContext("webgl2", {alpha:false, antialias:false, preserveDrawingBuffer:true})
    if (!gl) throw Error("This editor needs WebGL 2.")
    function recover() {
        if (!gpu || gl.isContextLost()) return
        try {
            gl.bindFramebuffer(gl.FRAMEBUFFER, null)
            if (gl.drawingBufferWidth !== 800 || gl.drawingBufferHeight !== 450 ||
                gl.getParameter(gl.DEPTH_BITS) < 24 ||
                [gl.RED_BITS,gl.GREEN_BITS,gl.BLUE_BITS].some(key => gl.getParameter(key) < 8))
                throw Error("Lighting needs an 800 × 450 RGB8 canvas with 24-bit depth.")
            lost = false
            if (session) {
                effective = session.apply(record.file)
                draw(record.tick)
                refresh()
                status("Graphics restored.")
            } else switchGame(0)
            for (const item of document.querySelectorAll("#stage, .bar, #controls, #tabs")) item.inert = false
            byId("game").disabled = byId("load").disabled = byId("save").disabled = false
            retry.hidden = true
        } catch (err) {
            suspend()
            retry.hidden = gl.isContextLost()
            report(err.message, true)
        }
    }
    retry.onclick = recover
    // Install these before the asynchronous Wasm load and first draw.
    canvas.addEventListener("webglcontextlost", event => {
        event.preventDefault()
        suspend()
        session?.lost()
        gpu?.forget()
        inspector.forget()
        report(session ? "Graphics paused. You can still save your lighting." : "Waiting for WebGL to return.", true)
    })
    canvas.addEventListener("webglcontextrestored", recover)
    gpu = await device(gl)
    recover()
}
start().catch(err => report(err.message,true))
