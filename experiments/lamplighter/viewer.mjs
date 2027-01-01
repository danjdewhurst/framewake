import {createRenderer} from "../gantryart/viewer.mjs"

const el = id => document.getElementById(id)
const KINDS = ["","Left foot","Right foot","Hand up","Takes off","Lands"]
const LEFT = 1, RIGHT = 2, RUN = 4, GREET = 8, HOP = 16
// A frame that comes late plays at most this many ticks and keeps the rest.
const CATCH_UP = 12

function showFailure(error) {
    el("message").hidden = false
    el("message").textContent = error.message
}

const unpack = text => Uint8Array.from(atob(text), x => x.charCodeAt(0))

async function startLamplighter({wasm,vert,frag,walker}) {
    const {instance:{exports:a}} = await WebAssembly.instantiate(unpack(wasm))
    a.__wasm_call_ctors()
    const corners = 23040, words = 32+10*corners, limit = 3600
    const ptr = a.blood_alloc(4*(words+64)+1024,16) >>> 0
    if (!ptr) throw Error("Cannot reserve the frame")
    const info = ptr+4*words, text = info+256
    const canvas = document.querySelector("canvas")
    let view = createRenderer(canvas,vert,frag)
    const gl = canvas.getContext("webgl2",{alpha:false,antialias:true})
    let id = 0n, take = 0, tick = 0, lost = false, drag, said
    let yaw = 0, near = .5, joints = false, clip = -1, age = 0
    // What moves now: "play" goes along a take, "live" adds ticks to your run.
    let mode = "", began = 0, done = 0, loop = 0
    // Each finger and key holds its own bits, so one of them can go alone.
    const held = new Map(), once = []
    let runs = false

    function withPack(bytes,use) {
        const at = a.blood_alloc(bytes.length,16) >>> 0
        if (!at) throw Error("There is no memory for this character.")
        try {
            new Uint8Array(a.memory.buffer,at,bytes.length).set(bytes)
            return use(at)
        } finally { a.blood_free(at,bytes.length) }
    }
    const words8 = n => new TextDecoder().decode(new Uint8Array(a.memory.buffer,text,n))
    function name(row) {
        const n = a.lamp_name(id,row,text,1024)
        return n<0 ? null : words8(n)
    }
    function clips() {
        const list = el("clip")
        list.length = 1
        for (let i=0,n;(n=name(i)) !== null;i++) list.add(new Option("Clip: "+n,i))
        list.value = clip = -1
    }
    // A copy, because a name can make the memory grow.
    const read = () => new Int32Array(a.memory.buffer,info,64).slice()

    function rows(state) {
        const bars = []
        if (clip>=0) bars.push([name(clip),age%state[57],1000,false])
        else for (let i=0;i<state[11];i++) {
            const at = 12+4*i
            bars.push([name(state[at]),state[at+1],state[at+2],state[at+3]])
        }
        el("weights").replaceChildren(...bars.map(([what,at,part,upper])=>{
            const row = document.createElement("div"), left = document.createElement("span")
            const right = document.createElement("span"), bar = document.createElement("i")
            row.className = "weight"
            left.textContent = what+(upper ? ", upper body" : "")
            right.textContent = part ? Math.round(part/10)+"%" : "0%"
            row.title = what+" at tick "+at
            bar.style.setProperty("--part",part/10+"%")
            row.append(left,right,bar)
            return row
        }))
        const marks = []
        for (let i=0;i<Math.min(state[32],5);i++) {
            const [at,kind,lamp] = state.subarray(33+3*i,36+3*i)
            const row = document.createElement("li"), when = document.createElement("span")
            row.append((KINDS[kind] || "Mark "+kind)+(lamp ? ", lamp "+lamp : "")+" ")
            when.textContent = at
            if (at === (clip<0 ? tick : age)) row.className = "now"
            row.append(when)
            marks.push(row)
        }
        el("marks").replaceChildren(...marks)
        el("count").textContent = clip>=0 ? "in this clip" : state[32] ? state[32]+" so far" : ""
    }
    function draw() {
        if (lost || !id || !canvas.clientWidth || !canvas.clientHeight) return
        const aspect = view.resize(devicePixelRatio,1920,1080)
        if (!a.lamp_preview(id,clip,age)) throw Error("Cannot show this clip")
        const n = a.lamp_frame(id,aspect,yaw,near,joints,ptr,words)
        if (n < 0 || !a.lamp_read(id,info,64)) throw Error("Cannot draw this tick")
        const state = read()
        gl.clearColor(.1,.14,.21,1)
        view.draw(new Float32Array(a.memory.buffer,ptr,words),n)
        const end = state[2], alone = clip>=0
        el("title").textContent = alone ? name(clip) : mode === "live" ? "You play" : take ? "Your run" : "Recording"
        el("situation").textContent = alone ?
            state[57]+" ticks"+(state[58] ? ", loop" : "")+(state[59] ? ", "+(state[59]/36000).toFixed(2)+" m" : "") :
            Math.abs(state[4]*60/36000).toFixed(2)+" m/s, "+[0,1,2,3].filter(i=>state[7]>>i&1).length+" of 4 lamps lit"
        el("tick").textContent = alone ? age : tick
        el("end").textContent = alone ? state[57]-1 : end
        el("time").max = alone ? state[57]-1 : end
        el("time").value = alone ? age : tick
        el("prev").disabled = !(alone ? age : tick)
        el("next").disabled = alone ? age === state[57]-1 : tick === end
        for (const t of [0,1]) el("take"+t).setAttribute("aria-pressed",String(!alone && take === t))
        el("take1").disabled = !a.lamp_end(id,1)
        el("joints").setAttribute("aria-pressed",String(joints))
        rows(state)
    }
    function stop() {
        if (loop) cancelAnimationFrame(loop)
        loop = 0
        mode = ""
        // An action that nobody played belongs to what was on the screen then.
        once.length = 0
        el("play").setAttribute("aria-label","Play")
        el("symbol").setAttribute("d","M6 3l15 9-15 9z")
    }
    function halt() { const was = mode; stop(); if (was) draw() }
    function seek(to,at=take) {
        if (!a.lamp_seek(id,at,to)) return false
        take = at
        tick = to
        draw()
        return true
    }
    function start(next) {
        stop()
        mode = next
        began = performance.now()
        done = 0
        el("play").setAttribute("aria-label","Pause")
        el("symbol").setAttribute("d","M5 4h5v16H5zM14 4h5v16h-5z")
        loop = requestAnimationFrame(present)
    }
    function input() {
        let bits = 0
        for (const v of held.values()) bits |= v
        // Left and right together are neither.
        if ((bits&3) === 3) bits &= ~3
        if (runs !== Boolean(bits&RUN)) bits |= RUN
        else bits &= ~RUN
        return bits
    }
    function present(now) {
        if (!mode) return
        try {
            // Ticks come from the clock. A slow frame owes them to the next.
            const due = Math.max(0,Math.floor((now-began)*60/1000)-done)
            const some = Math.min(due,CATCH_UP)
            done += some
            if (some) {
                if (mode === "live") {
                    for (let i=0;i<some;i++) {
                        if (!a.lamp_drive(id,input()|(once.shift() || 0))) {
                            stop()
                            said = setTimeout(()=>{ el("message").hidden = true },4000)
                            showFailure(Error("A run has at most "+limit+" ticks. Go back to play on."))
                            break
                        }
                        take = 1
                        tick++
                    }
                } else if (clip>=0) {
                    const ticks = Number(el("time").max)+1
                    age = (age+some)%ticks
                } else {
                    const end = a.lamp_end(id,take)
                    tick = Math.min(end,tick+some)
                    a.lamp_seek(id,take,tick)
                    if (tick === end) stop()
                }
                draw()
            }
            if (mode) loop = requestAnimationFrame(present)
        } catch (error) { stop(); showFailure(error) }
    }
    function play() {
        if (mode || lost) return halt()
        if (clip<0 && tick === a.lamp_end(id,take) && !seek(0)) return
        start("play")
    }
    function step(by) {
        stop()
        if (clip>=0) { age = Math.max(0,Math.min(Number(el("time").max),age+by)); draw() }
        else if (!seek(tick+by)) draw()
    }
    function live() {
        if (lost || mode === "live") return
        clearTimeout(said)
        el("message").hidden = true
        if (clip>=0) { clip = -1; el("clip").value = -1 }
        start("live")
    }
    function hold(key,bits) { held.set(key,bits); if (bits&3) live(); show() }
    function free(key) { if (held.delete(key)) show() }
    function press(bits) { if (lost) return; live(); if (once.length<4) once.push(bits) }
    function show() {
        let bits = 0
        for (const v of held.values()) bits |= v
        for (const b of document.querySelectorAll("[data-hold]")) b.classList.toggle("held",Boolean(bits&b.dataset.hold))
        el("run").setAttribute("aria-pressed",String(runs !== Boolean(bits&RUN)))
    }
    // A hand that left the window holds nothing.
    function leave() { held.clear(); show(); halt() }

    const keys = {ArrowLeft:LEFT,KeyA:LEFT,ArrowRight:RIGHT,KeyD:RIGHT,ShiftLeft:RUN,ShiftRight:RUN}
    const busy = target => target.closest?.("input,select,summary,details")
    addEventListener("keydown",event => {
        if (event.ctrlKey || event.metaKey || event.altKey || busy(event.target)) return
        const button = event.target.closest?.("button")
        if (keys[event.code]) { if (!event.repeat) hold(event.code,keys[event.code]) }
        else if (event.code === "KeyE") { if (!event.repeat) press(GREET) }
        else if (event.code === "Space" && !button) { if (!event.repeat) press(HOP) }
        else if (event.code === "KeyP") { if (!event.repeat) play() }
        else if (event.code === "Comma") step(-1)
        else if (event.code === "Period") step(1)
        else return
        event.preventDefault()
    })
    addEventListener("keyup",event => free(event.code))
    for (const b of document.querySelectorAll("[data-hold]")) {
        const bits = Number(b.dataset.hold)
        b.onpointerdown = event => { if (event.button) return; b.setPointerCapture(event.pointerId); hold("p"+event.pointerId,bits) }
        b.onpointerup = b.onpointercancel = b.onlostpointercapture = event => free("p"+event.pointerId)
        b.onkeydown = event => { if ((event.code === "Space" || event.code === "Enter") && !event.repeat) hold(b.ariaLabel,bits) }
        b.onkeyup = b.onblur = () => free(b.ariaLabel)
        b.oncontextmenu = event => event.preventDefault()
    }
    for (const b of document.querySelectorAll("[data-once]")) b.onclick = () => press(Number(b.dataset.once))
    el("run").onclick = () => { runs = !runs; show() }
    el("play").onclick = play
    el("prev").onclick = () => step(-1)
    el("next").onclick = () => step(1)
    el("take0").onclick = () => swapTake(0)
    el("take1").onclick = () => swapTake(1)
    function swapTake(to) {
        stop()
        clip = -1
        el("clip").value = -1
        seek(Math.min(tick,a.lamp_end(id,to)),to)
    }
    el("time").oninput = () => {
        const to = Number(el("time").value)
        stop()
        if (clip>=0) { age = to; draw() } else seek(to)
    }
    el("clip").onchange = () => {
        stop()
        clip = Number(el("clip").value)
        age = 0
        draw()
        if (clip>=0) start("play")
    }
    el("joints").onclick = () => { joints = !joints; draw() }
    el("choose").onclick = () => el("file").click()
    el("file").onchange = async () => {
        const file = el("file").files[0]
        el("file").value = ""
        if (!file) return
        clearTimeout(said)
        try {
            if (file.size > 33_554_432) throw Error("This file is too large.")
            const bytes = new Uint8Array(await file.arrayBuffer())
            halt()
            if (!withPack(bytes,at=>a.lamp_swap(id,at,bytes.length))) {
                const n = withPack(bytes,at=>a.lamp_why(at,bytes.length,text,1024))
                throw Error("The character stays. "+(n>0 ? words8(n) : "This file does not fit the run."))
            }
            tick = Math.min(tick,a.lamp_end(id,take))
            clips()
            el("message").hidden = true
            seek(tick)
        } catch (error) { showFailure(error) }
    }
    canvas.onpointerdown = event => {
        el("message").hidden = true
        if (!event.isPrimary || event.button || lost) return
        canvas.setPointerCapture(event.pointerId)
        drag = {id:event.pointerId,x:event.clientX,yaw}
    }
    canvas.onpointermove = event => {
        if (drag?.id !== event.pointerId) return
        // Houses are behind the street, so the camera stays before it.
        yaw = Math.max(-1.1,Math.min(1.1,drag.yaw+(event.clientX-drag.x)*.006))
        draw()
    }
    canvas.onpointerup = canvas.onlostpointercapture = () => { drag = null }
    canvas.addEventListener("wheel",event => {
        event.preventDefault()
        near = Math.max(0,Math.min(1,near-Math.sign(event.deltaY)*.08))
        draw()
    },{passive:false})
    canvas.addEventListener("webglcontextlost",event => {
        event.preventDefault()
        leave()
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
    addEventListener("blur",leave)
    document.addEventListener("visibilitychange",() => { if (document.hidden) leave() })
    addEventListener("pagehide",event => {
        leave()
        if (!event.persisted && id) {
            view.destroy()
            a.lamp_drop(id)
            id = 0n
        }
    })
    const first = unpack(walker)
    id = withPack(first,at=>a.lamp_open(at,first.length))
    if (!id) throw Error("The character of this page is damaged.")
    clips()
    new ResizeObserver(draw).observe(canvas)
    draw()
    document.body.dataset.ready = "true"
}
