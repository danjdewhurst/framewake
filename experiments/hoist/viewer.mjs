import {createRenderer} from "../gantryart/viewer.mjs"
import {lend, openSolver, work} from "./solver.mjs"

const el = id => document.getElementById(id)
// A frame that comes late plays at most this many ticks and keeps the rest.
const CATCH_UP = 6
const LEFT = 1, RIGHT = 2, UP = 4, DOWN = 8, CRANE_LEFT = 32, CRANE_RIGHT = 64
const M = 36000, LONGEST = 2400

function showFailure(error) {
    el("message").hidden = false
    el("message").textContent = error.message
}

async function startHoist({wasm,solver:library,vert,frag}) {
    const bytes = text => Uint8Array.from(atob(text),x=>x.charCodeAt(0))
    const {instance:{exports:a}} = await WebAssembly.instantiate(bytes(wasm))
    a.__wasm_call_ctors()
    // The yard also opens where the browser cannot run the solver.
    let solver = null
    try { solver = await openSolver(bytes(library)) } catch (error) { console.error(error) }
    const words = 32+10*65535, NUMBERS = 40+4*20, NOTES = 5
    const ptr = a.blood_alloc(4*(words+NUMBERS+3*NOTES),16) >>> 0
    if (!ptr) throw Error("Cannot reserve the frame")
    const info = ptr+4*words, notes = info+4*NUMBERS
    const canvas = document.querySelector("canvas")
    let view = createRenderer(canvas,vert,frag)
    const gl = canvas.getContext("webgl2",{alpha:false,antialias:true})
    let id = 0n, take = 0, tick = 0, lost = false, drag = null, state = null
    let yaw = -.32, pitch = .34, near = .1, solid = true
    // `mode` is "still", "play" for ticks that are there and "live" for new ones.
    let mode = "still", began = 0, done = 0, loop = 0
    const held = new Map()
    let tapped = 0, checked = ""

    const jobs = () => { if (solver) work(a,id,solver) }
    function ask(call) { const ok = call(); jobs(); return ok }

    // --- Words ---------------------------------------------------------------
    const metres = v => (v/M).toFixed(2)+" m"
    function name(body) {
        if (!body) return "nothing"
        if (body === 3) return "the load"
        if (body === 4) return "the door"
        if (body === 20) return "the ground"
        if (body>=20 && body<40) return {23:"the thin fence",21:"the post"}[body] ?? (body<27 ? "the fence" : "the wall")
        if (body<60) return "crate "+(body-39)
        if (body<70) return "barrel "+(body-59)
        return {70:"the ball",72:"the wedge"}[body] ?? "bolt "+(body-199)
    }
    const KINDS = [["Solid","#1f9d55"],["Moves","#e5761c"],["Leans","#9a3fd0"],["No flat top","#2a79d0"],["In the way","#d02f3d"],["Old place","#6c757d"]]
    const WHY = ["solid","it moves","it leans","it has no flat top","the person is in the way"]
    const SAID = [n=>n+" is solid now",n=>n+" is no longer solid",n=>"Shoves "+n,()=>"Fires a bolt",()=>"Drops the load",n=>"Hits "+n,n=>n+" goes from under the person",()=>"Shoves at nothing"]
    const big = text => text[0].toUpperCase()+text.slice(1)
    for (const [text,colour] of KINDS) {
        const li = document.createElement("li"), dot = document.createElement("i")
        dot.style.borderColor = colour
        li.append(dot,text)
        el("key").append(li)
    }
    const put = (x,value) => { if (x.textContent !== value) x.textContent = value }
    function facts(rows) {
        const box = el("facts")
        while (box.children.length<2*rows.length) box.append(document.createElement("dt"),document.createElement("dd"))
        rows.flat().forEach((text,i)=>put(box.children[i],text))
    }
    function told() {
        const s = state, rows = Array.from({length:20},(_,i)=>s.subarray(40+4*i,44+4*i)), of = n => rows.find(r=>r[0] === n)
        put(el("title"),take ? "Your run" : "Recording")
        put(el("differs"),s[24]<0 ? "Your run is the same as the recording." : s[24] ? "Both runs are the same up to tick "+(s[24]-1)+"." : "The runs are not the same from the start.")
        const look = of(s[14])
        const sees = name(s[14])+(!look ? "" : look[1]<0 ? "" : look[1] === 0 ? ", solid" : ", "+WHY[look[1]]+(look[1] === 2 ? " "+(look[3]/10).toFixed(1)+"°" : ""))
        facts([["Stands on",s[8] ? name(s[8])+(s[6] ? " at "+metres(s[6]) : "") : "nothing, in the air"],["Looks at",sees],
            ["Load",s[12] ? "hangs" : "fell"],["Solid",s[15]+" of "+rows.length],["Solver",s[27] ? s[16]+" awake, "+s[17]+(s[17] === 1 ? " touch" : " touches") : "none at this tick"]])
        const alone = s[1]>s[18]
        el("source").className = alone ? "alone" : ""
        put(el("source"),checked || (s[22]>=0 && take ? `From tick ${s[22]} on this solver had other bodies than the file. The boxes of the file went on.`
            : alone ? "No solver made this tick. What is solid stays so, or is as the file says." : ""))
        el("source").hidden = !el("source").textContent
        const n = a.hst_log(id,notes,3*NOTES), v = new Int32Array(a.memory.buffer,notes,3*NOTES).slice()
        const lines = Array.from({length:n},(_,i)=>[v[3*i],big(SAID[v[3*i+1]](name(v[3*i+2])))])
        const key = JSON.stringify(lines)
        if (el("log").dataset.key === key) return
        el("log").dataset.key = key
        el("log").replaceChildren(...lines.map(([at,text])=>{
            const li = document.createElement("li"), b = document.createElement("b"), span = document.createElement("span")
            b.textContent = at
            span.textContent = text
            li.append(b,span)
            return li
        }))
    }

    // --- Picture -------------------------------------------------------------
    function draw() {
        if (lost || !id || !canvas.clientWidth || !canvas.clientHeight) return
        const aspect = view.resize(devicePixelRatio,1920,1080)
        const n = a.hst_frame(id,aspect,yaw,pitch,near,solid ? 1 : 0,ptr,words)
        if (n<0 || !a.hst_read(id,info,NUMBERS)) throw Error("Cannot draw this tick")
        state = new Int32Array(a.memory.buffer,info,NUMBERS).slice()
        gl.clearColor(.855,.883,.894,1)
        view.draw(new Float32Array(a.memory.buffer,ptr,words),n)
        take = state[0]
        tick = state[1]
        put(el("tick"),String(tick))
        put(el("end"),String(state[2]))
        el("time").max = state[2]
        el("time").value = tick
        el("prev").disabled = !tick
        el("next").disabled = tick === state[2]
        for (const t of [0,1]) el("take"+t).setAttribute("aria-pressed",String(take === t))
        el("solid").setAttribute("aria-pressed",String(solid))
        el("solver").setAttribute("aria-pressed",String(state[4] === 1))
        el("solver").disabled = !solver
        el("again").disabled = !state[4] || !state[18]
        el("key").hidden = !solid
        told()
    }
    function stop() {
        if (loop) cancelAnimationFrame(loop)
        loop = 0
        mode = "still"
        el("play").setAttribute("aria-label","Play")
        el("symbol").setAttribute("d","M6 3l15 9-15 9z")
    }
    function start(next) {
        stop()
        mode = next
        checked = ""
        el("message").hidden = true
        began = performance.now()
        done = 0
        el("play").setAttribute("aria-label","Pause")
        el("symbol").setAttribute("d","M5 4h5v16H5zM14 4h5v16h-5z")
        loop = requestAnimationFrame(present)
    }
    function seek(next,at=take) {
        checked = ""
        if (a.hst_seek(id,at,next)) draw()
    }
    // One new tick with the keys of now.
    function press() {
        const keys = [...held.values()].reduce((m,f)=>m|f(),tapped)
        tapped = 0
        if (!ask(()=>a.hst_press(id,keys))) return false
        return true
    }
    function present(now) {
        if (mode === "still") return
        try {
            // Ticks come from the clock. A slow frame owes them to the next.
            const some = Math.min(Math.max(0,Math.floor((now-began)*60/1000)-done),CATCH_UP)
            done += some
            if (some) {
                if (mode === "play") {
                    const next = Math.min(state[2],tick+some)
                    if (next === state[2]) stop()
                    seek(next)
                } else {
                    for (let i=0;i<some && mode === "live";i++) if (!press()) { stop(); showFailure(Error("A run has at most "+LONGEST.toLocaleString("en")+" ticks.")) }
                    draw()
                }
            }
            if (mode !== "still") loop = requestAnimationFrame(present)
        } catch (error) { stop(); showFailure(error) }
    }
    function play() {
        if (mode !== "still" || lost) return stop()
        // At the end of your run the time just goes on.
        if (tick === state[2]) { if (take && tick<LONGEST) return start("live"); seek(0) }
        start("play")
    }

    // --- Controls --------------------------------------------------------------
    // To the right on the screen, wherever the camera is.
    const quarter = () => ((Math.round(yaw/(Math.PI/2))%4)+4)%4, AROUND = [DOWN,RIGHT,UP,LEFT]
    const WAYS = {
        up:()=>AROUND[quarter()], left:()=>AROUND[(quarter()+1)%4], down:()=>AROUND[(quarter()+2)%4], right:()=>AROUND[(quarter()+3)%4],
        "crane-left":()=>Math.cos(yaw)>=0 ? CRANE_RIGHT : CRANE_LEFT, "crane-right":()=>Math.cos(yaw)>=0 ? CRANE_LEFT : CRANE_RIGHT,
    }
    function hold(what,bits) {
        if (lost) return
        held.set(what,bits)
        // A short tap still counts for one tick.
        tapped |= bits()
        if (mode !== "live") start("live")
    }
    const release = what => held.delete(what)
    for (const b of document.querySelectorAll("[data-way],[data-bit]")) {
        const bits = b.dataset.way ? WAYS[b.dataset.way] : () => Number(b.dataset.bit)
        b.onpointerdown = event => { if (event.button) return; b.setPointerCapture(event.pointerId); hold(b,bits) }
        b.onpointerup = b.onpointercancel = b.onlostpointercapture = () => release(b)
        b.oncontextmenu = event => event.preventDefault()
        // Enter and space on the button itself.
        b.onclick = event => { if (!event.detail) { hold(b,bits); release(b) } }
    }
    const KEYS = {ArrowUp:WAYS.up,KeyW:WAYS.up,ArrowLeft:WAYS.left,KeyA:WAYS.left,ArrowDown:WAYS.down,KeyS:WAYS.down,ArrowRight:WAYS.right,KeyD:WAYS.right,
        KeyQ:WAYS["crane-left"],KeyE:WAYS["crane-right"],Space:()=>16,KeyF:()=>128,KeyR:()=>256,KeyX:()=>512}
    addEventListener("keydown",event => {
        if (event.ctrlKey || event.metaKey || event.altKey) return
        const on = event.target.closest?.("input,summary,details,button")
        if (event.code in KEYS && !(on && (event.code === "Space" || on.matches("input")))) { if (!event.repeat) hold(event.code,KEYS[event.code]) }
        else if (on?.matches("input,summary,details")) return
        else if (event.code === "KeyP") { if (!event.repeat) play() }
        else if (event.code === "Comma") step(-1)
        else if (event.code === "Period") step(1)
        else if (event.code === "BracketLeft") { yaw -= .2; draw() }
        else if (event.code === "BracketRight") { yaw += .2; draw() }
        else return
        event.preventDefault()
    })
    addEventListener("keyup",event => release(event.code))

    canvas.oncontextmenu = event => event.preventDefault()
    canvas.onpointerdown = event => {
        el("message").hidden = true
        if (!event.isPrimary || event.button>2 || lost) return
        canvas.setPointerCapture(event.pointerId)
        drag = {id:event.pointerId,x:event.clientX,y:event.clientY,yaw,pitch}
    }
    canvas.onpointermove = event => {
        if (drag?.id !== event.pointerId) return
        yaw = drag.yaw+(event.clientX-drag.x)*.006
        pitch = Math.max(.12,Math.min(1.45,drag.pitch+(event.clientY-drag.y)*.005))
        if (mode === "still") draw()
    }
    canvas.onpointerup = canvas.onpointercancel = canvas.onlostpointercapture = event => { if (drag?.id === event.pointerId) drag = null }
    canvas.addEventListener("wheel",event => {
        event.preventDefault()
        near = Math.max(0,Math.min(1,near-Math.sign(event.deltaY)*.08))
        draw()
    },{passive:false})

    function step(by) { stop(); seek(Math.max(0,Math.min(state[2],tick+by))) }
    for (const t of [0,1]) el("take"+t).onclick = () => {
        stop()
        // Your run begins as a copy of the recording, so there is always something to see.
        a.hst_seek(id,t,0)
        a.hst_read(id,info,NUMBERS)
        seek(Math.min(tick,new Int32Array(a.memory.buffer,info,3)[2]),t)
    }
    el("play").onclick = play
    el("prev").onclick = () => step(-1)
    el("next").onclick = () => step(1)
    el("time").oninput = () => { const next = Number(el("time").value); stop(); seek(next) }
    el("solid").onclick = () => { solid = !solid; draw() }
    el("solver").onclick = () => { const was = mode; stop(); checked = ""; a.hst_live(id,state[4] ? 0 : 1); draw(); if (was !== "still") start(was) }
    el("again").onclick = () => {
        stop()
        ask(()=>a.hst_again(id,1))
        draw()
        const [count,from,first] = state.subarray(19,22), to = state[28], whole = from+count === to
        const rest = state[2]>to ? ` No solver made the ${state[2]-to} after them.` : ""
        checked = first>=0 ? `Played again from the start. Tick ${first} is the first that is not the same.`
            : state[29] || !whole ? `The solver failed after ${count} of ${to} ticks. It is off now.`
            : rest ? `Played again from the start. The first ${count} ticks are the same.${rest}` : `Played again from the start. All ${count} ticks are the same.`
        draw()
    }
    el("save").onclick = () => {
        const n = a.hst_write(id,0,0)
        const data = lend(a,new Uint8Array(n),p=>{ a.hst_write(id,p,n); return new Uint8Array(a.memory.buffer,p,n).slice() }), link = document.createElement("a")
        link.href = URL.createObjectURL(new Blob([data]))
        link.download = "hoist.json"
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
            const data = new Uint8Array(await file.arrayBuffer())
            stop()
            checked = ""
            const why = lend(a,data,p=>lend(a,new Uint8Array(200),q=>{ const n = a.hst_load(id,p,data.length,q,200); return new TextDecoder().decode(new Uint8Array(a.memory.buffer,q,n)) }))
            if (why) throw Error(why)
            jobs()
            el("message").hidden = true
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
    addEventListener("blur",() => { held.clear(); stop() })
    document.addEventListener("visibilitychange",() => { if (document.hidden) { held.clear(); stop() } })
    addEventListener("pagehide",event => {
        stop()
        if (!event.persisted && id) {
            view.destroy()
            a.hst_drop(id)
            solver?.close()
            id = 0n
        }
    })
    const title = new TextEncoder().encode(solver?.name ?? "")
    id = lend(a,title,p=>a.hst_open(p,title.length))
    if (!id) throw Error("The yard of this page does not work.")
    jobs()
    new ResizeObserver(draw).observe(canvas)
    draw()
    if (!solver) showFailure(Error("This browser cannot run the solver. The yard goes on without it."))
    document.body.dataset.ready = "true"
}
