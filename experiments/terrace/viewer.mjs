import {createRenderer} from "../gantryart/viewer.mjs"

const el = id => document.getElementById(id)
const NAMES = ["Ash","Birch","Cedar","Elm","Fir"]
const COLOURS = ["#d9622b","#2f7fc1","#b13f86","#e0ad1f","#2c9a86"]
const WIDE = 18, DEEP = 12
// A frame that comes late plays at most this many ticks and keeps the rest.
const CATCH_UP = 12

function showFailure(error) {
    el("message").hidden = false
    el("message").textContent = error.message
}

async function startTerrace({wasm,vert,frag}) {
    const {instance:{exports:a}} = await WebAssembly.instantiate(Uint8Array.from(atob(wasm),x=>x.charCodeAt(0)))
    a.__wasm_call_ctors()
    const words = 32+10*65535, NUMBERS = 48+13*5, NOTES = 5, room = 262144
    const ptr = a.blood_alloc(4*(words+NUMBERS+4*NOTES+5)+room,16) >>> 0
    if (!ptr) throw Error("Cannot reserve the frame")
    const info = ptr+4*words, notes = info+4*NUMBERS, found = notes+16*NOTES, text = found+20
    const main = document.querySelector("main"), canvas = document.querySelector("canvas")
    let view = createRenderer(canvas,vert,frag)
    const gl = canvas.getContext("webgl2",{alpha:false,antialias:true})
    let id = 0n, take = 1, tick = 0, lost = false, drag = null, state = null
    let yaw = .25, pitch = .82, near = .16, aspect = 1
    let mesh = true, ways = true, who = 1, tool = 0
    // The mark that the keyboard moves, from one tile to another.
    let from = null, to = null
    let playing = false, began = 0, done = 0, loop = 0

    const said = n => new TextDecoder().decode(new Uint8Array(a.memory.buffer,text,n))
    // A call that can refuse. It says why, and nothing changed then.
    function ask(call) {
        stop()
        const n = call()
        if (n) showFailure(Error(n>0 ? said(n) : "The garden is gone."))
        else el("message").hidden = true
        draw()
        return !n
    }

    // --- Words ---------------------------------------------------------------
    const metres = mm => (mm/1000).toFixed(2)+" m"
    const FLOORS = {0:"on the ground",1:"on a slope",2:"on steps",3:"on a planter",4:"on a deck",10:"on the lift",11:"on the punt"}
    const thing = by => NAMES[by-1] ?? {21:"the lift",22:"the punt",31:"the gate",32:"the cart"}[by] ?? "something"
    function doing(row) {
        const [,,,what,floor,by] = row
        const on = FLOORS[floor] ?? ""
        if (what === 1 && by) return "waits for "+thing(by)
        return ["stands "+on,"walks "+on,"waits for "+thing(by),"gets "+on,"rides "+on,"gets off","has no way"][what]
    }
    const SAID = ["sets off","turns, as %s is in the way","waits for %s","gets on %s","gets off %s","is there","has no way","could not hear you"]
    const VERDICTS = [["Open","#1f8f5a"],["Too steep","#d33b2c"],["Too low","#8b4fd0"],["Too tight","#e08a1e"],["A ferry comes here","#2a79d0"]]
    for (const [i,name] of NAMES.entries()) {
        const b = document.createElement("button"), dot = document.createElement("i"), span = document.createElement("span")
        dot.style.background = COLOURS[i]
        b.append(dot,name,span)
        b.onclick = () => choose(i+1)
        el("people").append(b)
    }
    for (const [i,[name,colour]] of VERDICTS.entries()) {
        const li = document.createElement("li"), dot = document.createElement("i"), n = document.createElement("span")
        dot.style.background = i ? `repeating-linear-gradient(135deg,${colour} 0 3px,transparent 3px 5px)` : colour
        if (!i) dot.className = "spot"
        li.append(dot,name,n)
        el("key").append(li)
    }
    const put = (x,value) => { if (x.textContent !== value) x.textContent = value }
    function told() {
        const d = state[3]
        el("title").textContent = take ? "Your run" : "Recording"
        put(el("differs"),d<0 ? "Your run is the same as the recording." : d ? "Both runs are the same up to tick "+(d-1)+"." : "The runs are not the same from the start.")
        const bad = state[7]
        el("checked").className = bad<0 ? "" : "bad"
        put(el("checked"),bad<0 ? "Player collision agrees in all "+state[6].toLocaleString("en")+" checks." : "Player collision does not agree at tick "+bad+".")
        for (const [i,b] of [...el("people").children].entries()) {
            const row = state.subarray(48+13*i,61+13*i)
            put(b.lastChild,doing(row))
            b.setAttribute("aria-pressed",String(who === i+1))
        }
        for (const [i,li] of [...el("key").children].entries()) put(li.lastChild,String(state[12+i]))
        put(el("baked"),state[17] ? `The edit at tick ${state[17]} baked ${state[18]} of ${state[20]} squares again. ${state[21] ? state[21]+" of 5 had to look for another way." : "Nobody had to look for another way."}`
            : state[18] === state[20] ? `All ${state[20]} squares were baked.` : `The edit at tick 0 baked ${state[18]} of ${state[20]} squares again.`)
        for (const [name,at] of [["width",8],["height",9],["step",10],["slope",11]]) {
            const box = el(name), value = String(name === "slope" ? state[at] : state[at]/1000)
            if (document.activeElement !== box) box.value = value
            box.disabled = !take
        }
        const on = state[24]
        el("trial").hidden = !on
        if (on) {
            const key = state.slice(24,36).join()
            if (el("figures").dataset.key !== key+state.slice(8,12)) {
                el("figures").dataset.key = key+state.slice(8,12)
                const rows = [["Way",metres(state[26])],["Time",(state[25]/60).toFixed(1)+" s"],["Up, down",metres(state[27])+", "+metres(state[28])],
                    ["Steepest slope",state[29]+" of "+state[11]+" %"],["Highest step",state[30]+" of "+state[10]+" mm"],
                    ["Room overhead",state[31]>=5000 ? "free" : metres(state[31])+" for "+metres(state[9])],["Rides",String(state[32])]]
                const title = document.createElement("b")
                title.textContent = NAMES[on-1]+" to this place"
                el("figures").replaceChildren(title,...rows.flat().map(x=>{ const s = document.createElement("span"); s.textContent = x; return s }))
            }
            el("send").textContent = "Send "+NAMES[on-1]
            el("send").disabled = !take
        }
        const n = a.ter_log(id,notes,4*NOTES), rows = new Int32Array(a.memory.buffer,notes,4*NOTES).slice()
        const lines = Array.from({length:n},(_,i)=>[rows[4*i],NAMES[rows[4*i+1]-1]+" "+SAID[rows[4*i+2]].replace("%s",thing(rows[4*i+3]))])
        const key = JSON.stringify(lines)
        if (el("log").dataset.key === key) return
        el("log").dataset.key = key
        el("log").replaceChildren(...lines.map(([at,words])=>{
            const li = document.createElement("li"), b = document.createElement("b"), span = document.createElement("span")
            b.textContent = at
            span.textContent = words
            li.append(b,span)
            return li
        }))
    }

    // --- Picture -------------------------------------------------------------
    function draw() {
        if (lost || !id || !canvas.clientWidth || !canvas.clientHeight) return
        aspect = view.resize(devicePixelRatio,1920,1080)
        a.ter_mark(id,from ?? -1,to ?? -1)
        const n = a.ter_frame(id,aspect,yaw,pitch,near,(mesh ? 1 : 0)+(ways ? 2 : 0),who,ptr,words)
        if (n<0 || !a.ter_read(id,info,NUMBERS)) throw Error("Cannot draw this tick")
        state = new Int32Array(a.memory.buffer,info,NUMBERS).slice()
        gl.clearColor(.812,.872,.849,1)
        view.draw(new Float32Array(a.memory.buffer,ptr,words),n)
        el("tick").textContent = tick
        el("end").textContent = el("time").max = state[2]
        el("time").value = tick
        el("prev").disabled = !tick
        el("next").disabled = tick === state[2]
        for (const t of [0,1]) el("take"+t).setAttribute("aria-pressed",String(take === t))
        for (const b of document.querySelectorAll("[data-tool]")) { b.setAttribute("aria-pressed",String(Number(b.dataset.tool) === tool)); b.disabled = !take && b.dataset.tool !== "0" }
        el("gate").textContent = state[22] ? "Open gate" : "Shut gate"
        el("gate").disabled = !take
        el("undo").disabled = !state[4]
        el("redo").disabled = !state[5]
        el("mesh").setAttribute("aria-pressed",String(mesh))
        el("ways").setAttribute("aria-pressed",String(ways))
        main.className = tool ? "edit" : ""
        told()
    }
    function stop() {
        if (loop) cancelAnimationFrame(loop)
        loop = 0
        playing = false
        el("play").setAttribute("aria-label","Play")
        el("symbol").setAttribute("d","M6 3l15 9-15 9z")
    }
    function seek(next,at=take) {
        if (!a.ter_seek(id,at,next)) return
        take = at
        tick = next
        if (!take) setTool(0)
        draw()
    }
    function present(now) {
        if (!playing) return
        try {
            // Ticks come from the clock. A slow frame owes them to the next.
            const some = Math.min(Math.max(0,Math.floor((now-began)*60/1000)-done),CATCH_UP)
            done += some
            if (some) {
                const next = Math.min(state[2],tick+some)
                if (next === state[2]) stop()
                seek(next)
            }
            if (playing) loop = requestAnimationFrame(present)
        } catch (error) { stop(); showFailure(error) }
    }
    function play() {
        if (playing || lost) return stop()
        if (tick === state[2]) seek(0)
        playing = true
        began = performance.now()
        done = 0
        el("play").setAttribute("aria-label","Pause")
        el("symbol").setAttribute("d","M5 4h5v16H5zM14 4h5v16h-5z")
        loop = requestAnimationFrame(present)
    }

    // --- Tools ---------------------------------------------------------------
    function setTool(next) {
        tool = next
        from = to = null
        drag = null
        if (tool) a.ter_aim(id,0,0,0,0,text,0)
    }
    function choose(n) { who = n; a.ter_aim(id,0,0,0,0,text,0); draw() }
    function pick(event) {
        const r = canvas.getBoundingClientRect()
        const x = 2*(event.clientX-r.left)/r.width-1, y = 1-2*(event.clientY-r.top)/r.height
        if (Math.abs(x)>1 || Math.abs(y)>1 || !a.ter_pick(id,aspect,yaw,pitch,near,x,y,found,5)) return null
        return new Int32Array(a.memory.buffer,found,5).slice()
    }
    const aim = (x,y,z) => ask(()=>a.ter_aim(id,who,x,y,z,text,room))
    function use() {
        const [p,q] = [from,to]
        if (ask(()=>a.ter_tool(id,tool,p,q,text,room))) { from = to = null; draw() }
    }
    const send = () => ask(()=>a.ter_send(id,text,room))
    const gate = () => ask(()=>a.ter_tool(id,0,0,0,text,room))
    function undo(back) {
        stop()
        if (take && a.ter_undo(id,back)) el("message").hidden = true
        else if (!take) { seek(tick,1); a.ter_undo(id,back) }
        draw()
    }
    function limits() {
        const value = (name,by) => Math.round(Number(el(name).value)*by)
        ask(()=>a.ter_limit(id,value("width",1000),value("height",1000),value("step",1000),value("slope",1),text,room))
    }

    canvas.oncontextmenu = event => event.preventDefault()
    canvas.onpointerdown = event => {
        el("message").hidden = true
        if (!event.isPrimary || event.button>2 || lost) return
        canvas.setPointerCapture(event.pointerId)
        stop()
        const edit = tool && event.button === 0
        drag = {id:event.pointerId,x:event.clientX,y:event.clientY,yaw,pitch,edit,far:false}
        if (edit) {
            const p = pick(event)
            from = to = p ? p[1] : null
            if (!p) drag.edit = false
        }
        draw()
    }
    canvas.onpointermove = event => {
        if (drag?.id !== event.pointerId) return
        if (drag.edit) {
            const p = pick(event)
            if (p && p[1] !== to) { to = p[1]; draw() }
            return
        }
        const x = event.clientX-drag.x, y = event.clientY-drag.y
        if (!drag.far && Math.hypot(x,y)<6) return
        drag.far = true
        yaw = drag.yaw+x*.006
        pitch = Math.max(.25,Math.min(1.45,drag.pitch+y*.005))
        draw()
    }
    canvas.onpointerup = event => {
        if (drag?.id !== event.pointerId) return
        const was = drag
        drag = null
        if (was.edit) { if (from !== null && to !== null) use(); from = to = null; return draw() }
        if (was.far || tool || event.button) return
        const p = pick(event)
        if (!p) return
        if (p[0]) choose(p[0])
        else aim(p[2],p[3],p[4])
    }
    // A finger that the system takes away changes nothing.
    canvas.onpointercancel = canvas.onlostpointercapture = event => { if (drag?.id === event.pointerId) { if (drag.edit) from = to = null; drag = null; draw() } }
    canvas.addEventListener("wheel",event => {
        event.preventDefault()
        near = Math.max(0,Math.min(1,near-Math.sign(event.deltaY)*.08))
        draw()
    },{passive:false})
    canvas.onkeydown = event => {
        const arrows = {ArrowRight:0,ArrowDown:1,ArrowLeft:2,ArrowUp:3}
        if (event.ctrlKey || event.metaKey || event.altKey) return
        if (event.code in arrows) {
            // To the right on the screen, wherever the camera is.
            const way = (arrows[event.code]+Math.round(yaw/(Math.PI/2))+400)%4
            const at = to ?? 9*WIDE+8, x = at%WIDE+[1,0,-1,0][way], z = Math.floor(at/WIDE)+[0,1,0,-1][way]
            if (x>=0 && x<WIDE && z>=0 && z<DEEP) { to = to === null ? at : z*WIDE+x; if (!event.shiftKey || from === null) from = to }
            draw()
        } else if (event.code === "Enter" && to !== null) {
            if (tool) use()
            else aim((to%WIDE)*36000+9000,event.shiftKey ? -36000 : 216000,Math.floor(to/WIDE)*36000+9000)
        } else if (event.code === "Escape") { from = to = null; choose(who) }
        else return
        event.preventDefault()
        event.stopPropagation()
    }
    canvas.onblur = () => { if (!drag && to !== null) { from = to = null; draw() } }

    addEventListener("keydown",event => {
        if (event.target.closest?.("input,summary,details")) return
        if ((event.ctrlKey || event.metaKey) && event.code === "KeyZ") { undo(!event.shiftKey); return event.preventDefault() }
        if (event.ctrlKey || event.metaKey || event.altKey) return
        const digit = /^Digit(\d)$/.exec(event.code)
        if (digit) { if (take) { setTool(Number(digit[1])); draw() } }
        else if (event.code === "KeyP") { if (!event.repeat) play() }
        else if (event.code === "Comma") step(-1)
        else if (event.code === "Period") step(1)
        else if (event.code === "KeyQ") choose(who%5+1)
        else if (event.code === "KeyG") { if (take && !event.repeat) gate() }
        else if (event.code === "KeyS") { if (state[24] && take) send() }
        else if (event.code === "BracketLeft") { yaw -= .2; draw() }
        else if (event.code === "BracketRight") { yaw += .2; draw() }
        else return
        event.preventDefault()
    })
    function step(by) { stop(); seek(Math.max(0,Math.min(state[2],tick+by))) }
    for (const b of document.querySelectorAll("[data-tool]")) b.onclick = () => { stop(); setTool(Number(b.dataset.tool)); draw() }
    for (const t of [0,1]) el("take"+t).onclick = () => { stop(); seek(tick,t) }
    el("gate").onclick = gate
    el("send").onclick = send
    el("undo").onclick = () => undo(true)
    el("redo").onclick = () => undo(false)
    el("play").onclick = play
    el("prev").onclick = () => step(-1)
    el("next").onclick = () => step(1)
    el("time").oninput = () => { const next = Number(el("time").value); stop(); seek(next) }
    el("mesh").onclick = () => { mesh = !mesh; draw() }
    el("ways").onclick = () => { ways = !ways; draw() }
    for (const name of ["width","height","step","slope"]) el(name).onchange = limits
    function drawer(open) { el("panel").hidden = !open; el("message").hidden = true; el("limits").setAttribute("aria-pressed",String(open)); draw() }
    el("limits").onclick = () => drawer(el("panel").hidden)
    el("close").onclick = () => { drawer(false); el("limits").focus() }
    el("again").onclick = () => ask(()=>a.ter_tool(id,10,0,0,text,room))
    el("save").onclick = () => {
        let n = a.ter_save(id,text,room), at = text
        if (n>room) { at = a.blood_alloc(n,16)>>>0; if (!at) return showFailure(Error("There is no memory for this plan.")); a.ter_save(id,at,n) }
        const data = new Uint8Array(a.memory.buffer,at,n).slice(), link = document.createElement("a")
        if (at !== text) a.blood_free(at,n)
        link.href = URL.createObjectURL(new Blob([data]))
        link.download = "terrace.json"
        link.click()
        setTimeout(()=>URL.revokeObjectURL(link.href),1000)
    }
    el("open").onclick = () => el("file").click()
    el("file").onchange = async () => {
        const file = el("file").files[0]
        el("file").value = ""
        if (!file) return
        try {
            if (file.size>4e6) throw Error("This file is too large.")
            const data = new Uint8Array(await file.arrayBuffer()), at = a.blood_alloc(Math.max(data.length,1),16)>>>0
            if (!at) throw Error("There is no memory for this file.")
            try {
                new Uint8Array(a.memory.buffer,at,data.length).set(data)
                if (ask(()=>a.ter_load(id,at,data.length,text,room))) take = 1
            } finally { a.blood_free(at,Math.max(data.length,1)) }
            draw()
        } catch (error) { showFailure(error) }
    }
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
        } catch (error) { showFailure(error) }
    })
    addEventListener("blur",stop)
    document.addEventListener("visibilitychange",() => { if (document.hidden) stop() })
    addEventListener("pagehide",event => {
        stop()
        if (!event.persisted && id) {
            view.destroy()
            a.ter_drop(id)
            id = 0n
        }
    })
    id = a.ter_open()
    if (!id) throw Error("The garden of this page does not work.")
    new ResizeObserver(draw).observe(canvas)
    draw()
    document.body.dataset.ready = "true"
}
