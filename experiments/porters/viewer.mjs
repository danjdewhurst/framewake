import {createRenderer} from "../gantryart/viewer.mjs"

const el = id => document.getElementById(id)
const LEFT = 1, RIGHT = 2, RUN = 4, ACT = 8, SECOND = 64
const PORTERS = ["Lamplighter","Ferryman"]
// A frame that comes late plays at most this many ticks and keeps the rest.
const CATCH_UP = 12

function showFailure(error) {
    el("message").hidden = false
    el("message").textContent = error.message
}

const unpack = text => Uint8Array.from(atob(text), x => x.charCodeAt(0))

async function startPorters({wasm,vert,frag,first,second,sockets1,sockets2,items}) {
    const {instance:{exports:a}} = await WebAssembly.instantiate(unpack(wasm))
    a.__wasm_call_ctors()
    const corners = 2*12288+18432, words = 32+10*corners, limit = 3600
    const room = 65536
    const NUMBERS = 112, NOTE = 12, NOTES = 5
    const ptr = a.blood_alloc(4*(words+NUMBERS+NOTE*NOTES)+room,16) >>> 0
    if (!ptr) throw Error("Cannot reserve the frame")
    const info = ptr+4*words, notes = info+4*NUMBERS, text = notes+4*NOTE*NOTES
    const canvas = document.querySelector("canvas")
    let view = createRenderer(canvas,vert,frag)
    const gl = canvas.getContext("webgl2",{alpha:false,antialias:true})
    let id = 0n, take = 0, tick = 0, lost = false, drag
    let yaw = .32, near = .35, lines = false, who = 0, me = 0
    // 0 is the quay, 1 both rest poses and then the clips.
    let alone = 0, age = 0, files = null
    // What the panel shows: a socket by its number, and an item to try there.
    let socket = 0, kind = 0
    // What moves now: "play" goes along a take, "live" adds ticks to your run.
    let mode = "", began = 0, done = 0, loop = 0
    // Each finger and key has its own hold, so one of them can go alone.
    const held = new Map(), once = []
    let runs = false

    // Lend some files to one call.
    function lend(files,use) {
        const at = []
        try {
            for (const bytes of files) {
                const p = a.blood_alloc(Math.max(bytes.length,1),16) >>> 0
                if (!p) throw Error("There is no memory for this file.")
                at.push(p,bytes.length)
                new Uint8Array(a.memory.buffer,p,bytes.length).set(bytes)
            }
            return use(...at)
        } finally { for (let i=0;i<at.length;i+=2) a.blood_free(at[i],Math.max(at[i+1],1)) }
    }
    const said = n => new TextDecoder().decode(new Uint8Array(a.memory.buffer,text,n))
    // What the files hold. Names can be long, so ask for the length first.
    function learn() {
        const n = a.por_files(id,text,0), at = a.blood_alloc(Math.max(n,1),16) >>> 0
        if (n<0 || !at) throw Error("Cannot show the sockets.")
        try {
            a.por_files(id,at,n)
            files = JSON.parse(new TextDecoder().decode(new Uint8Array(a.memory.buffer,at,n)))
        } finally { a.blood_free(at,n) }
        panel()
    }

    // --- The sockets ---------------------------------------------------------
    const porter = () => Number(el("porter").value)
    const spot = () => files.outfits[porter()].sockets.find(s=>s.id === socket)
    const thing = () => files.kinds.find(k=>k.id === kind)
    const FIELDS = [["x","Left",.01],["y","Up",.01],["z","Ahead",.01],["yaw","Yaw °",5],["pitch","Pitch °",5],["roll","Roll °",5]]
    function fields(box,edit) {
        for (const [key,name,step] of FIELDS) {
            const label = document.createElement("label"), input = document.createElement("input")
            input.type = "number"
            input.step = step
            input.name = key
            input.onchange = () => edit(key,input.valueAsNumber)
            label.append(name+(step<1 ? " m" : ""),input)
            box.append(label)
        }
    }
    const fill = (box,from) => { for (const input of box.querySelectorAll("input")) input.value = Number(from[input.name].toFixed(4)) }
    function options(list,rows,value) {
        list.replaceChildren(...rows.map(([text,v])=>new Option(text,v)))
        list.value = value
    }
    function panel() {
        const sockets = files.outfits[porter()].sockets
        if (!sockets.some(s=>s.id === socket)) socket = sockets[0]?.id ?? 0
        options(el("socket"),sockets.map(s=>[s.name,s.id]),socket)
        const own = spot()
        el("place").disabled = el("joint").disabled = !own
        if (!own) return
        const fits = files.kinds.filter(k=>k.class === own.takes)
        if (!fits.some(k=>k.id === kind)) kind = fits[0]?.id ?? 0
        options(el("joint"),files.porters[porter()].joints.map(j=>[j,j]),own.joint)
        options(el("kind"),fits.map(k=>[k.name,k.id]),kind)
        fill(el("place"),own)
        el("grip").disabled = !kind
        if (kind) fill(el("grip"),thing())
    }
    const bytes = value => new TextEncoder().encode(JSON.stringify(value,null,2)+"\n")
    // The old files stay until the new one has passed every check, and both takes
    // have played again with it.
    function again(what,data) {
        halt()
        const n = lend([data],(at,size)=>a.por_change(id,what,at,size,text,room))
        if (n) showFailure(Error("Nothing changed. "+(n>0 ? said(n) : "")))
        else el("message").hidden = true
        learn()
        draw()
        // A clip that comes again can be shorter.
        if (alone && age>Number(el("time").max)) { age = Number(el("time").max); draw() }
    }
    function changeSocket(edit) {
        const next = structuredClone(files.outfits[porter()])
        edit(next.sockets.find(s=>s.id === socket))
        again(2+porter(),bytes(next))
    }
    function changeItem(key,value) {
        const kinds = structuredClone(files.kinds)
        kinds.find(k=>k.id === kind)[key] = value
        again(4,bytes({kinds}))
    }

    // --- Files ---------------------------------------------------------------
    const stem = () => PORTERS[porter()].toLowerCase()
    function keep(name,data) {
        const link = document.createElement("a")
        link.href = URL.createObjectURL(new Blob([data]))
        link.download = name
        link.click()
        setTimeout(()=>URL.revokeObjectURL(link.href),1000)
    }
    const saves = {
        sockets: () => keep(stem()+".sockets.json",bytes(files.outfits[porter()])),
        items: () => keep("wares.json",bytes({kinds:files.kinds})),
        game: () => {
            halt()
            const n = a.por_save(id,text,room)
            if (n<0) return showFailure(Error("This tick cannot be saved."))
            keep("porters.save",new Uint8Array(a.memory.buffer,text,n).slice())
        }
    }
    const opens = {
        sockets: [".json",65536,data=>again(2+porter(),data)],
        items: [".json",65536,data=>again(4,data)],
        character: [".fwc",33554432,data=>again(porter(),data)],
        game: [".save",65536,data=>{
            stop()
            if (!lend([data],(at,size)=>a.por_load(id,at,size))) showFailure(Error("Nothing changed. This is no save for these porters and items."))
            else { el("message").hidden = true; home(); take = 1; tick = 0 }
            draw()
        }]
    }
    let opening = ""
    async function open() {
        const input = el("file"), file = input.files[0], [,limit,use] = opens[opening]
        input.value = ""
        if (!file) return
        try {
            if (file.size>limit) throw Error("Nothing changed. This file is too large.")
            use(new Uint8Array(await file.arrayBuffer()))
        } catch (error) { showFailure(error) }
    }

    // --- The picture ---------------------------------------------------------
    // A copy, because a call can make the memory grow.
    const read = () => new Int32Array(a.memory.buffer,info,NUMBERS).slice()
    // All that hangs on the load of a porter, and on what hangs there.
    function carried(items,load) {
        const out = [load]
        for (const on of out) out.push(...items.filter(i=>i[3] === 3 && i[4] === on[0]))
        return out
    }
    const label = k => files.kinds.find(x=>x.id === k)?.name ?? "item "+k
    const where = ([what,n,at]) =>
        what === 0 ? "peg "+(n+1) : what === 1 ? "stand "+(n+1) :
        what === 2 ? PORTERS[n]+", "+(files.outfits[n].sockets.find(s=>s.id === at)?.name ?? at) :
        label(n)+", "+(files.kinds.find(k=>k.id === n)?.sockets.find(s=>s.id === at)?.name ?? at)
    const WHY = ["","nothing was there","the item is gone","this kind is unknown","there is no such socket","it does not fit there","another thing is there","it would hang on itself","the chain is too long","something hangs on it","there is no room"]
    function told(state) {
        const items = []
        for (let at=48;at<NUMBERS;at+=8) if (state[at+1]) items.push(state.subarray(at,at+6))
        document.querySelectorAll("tbody tr").forEach((line,lane)=>{
            const cells = line.querySelectorAll("td")
            for (const at of [1,2,3]) {
                const mine = items.find(i=>i[3] === 2 && i[4] === lane && i[5] === at)
                const names = mine ? carried(items,mine).map(i=>label(i[2])) : []
                const text = alone || !names.length ? "–" : names.join(" + ")
                if (cells[at-1].textContent !== text) cells[at-1].textContent = text
                cells[at-1].className = text === "–" ? "none" : ""
            }
        })
        const n = alone ? 0 : a.por_log(id,notes,NOTE*NOTES)
        if (n<0) throw Error("Cannot read what happened")
        const rows = new Int32Array(a.memory.buffer,notes,NOTE*NOTES)
        const lines = Array.from({length:n},(_,i)=>{
            const v = rows.subarray(NOTE*i,NOTE*i+NOTE)
            return [v[0],v[4] ? PORTERS[v[1]]+": "+WHY[v[4]] : label(v[3])+": "+where(v.subarray(5,8))+" → "+where(v.subarray(8,11))]
        })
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
    function draw() {
        if (lost || !id || !canvas.clientWidth || !canvas.clientHeight) return
        const aspect = view.resize(devicePixelRatio,1920,1080)
        if (!a.por_alone(id,alone,age,...(el("fit").hidden ? [0,0,0] : [porter()+1,socket,kind]))) throw Error("Cannot show this pose")
        const n = a.por_frame(id,aspect,yaw+(alone ? .5 : 0),alone ? Math.min(1,near+.35) : near,who+(lines ? 8 : 0),ptr,words)
        if (n<0 || !a.por_read(id,info,NUMBERS)) throw Error("Cannot draw this tick")
        const state = read()
        gl.clearColor(.775,.837,.86,1)
        view.draw(new Float32Array(a.memory.buffer,ptr,words),n)
        const last = alone ? Math.max(0,state[5]-1) : state[2], at = alone ? age : tick
        el("title").textContent = alone ? el("show").selectedOptions[0].textContent : mode === "live" ? "You play" : take ? "Your run" : "Recording"
        el("tick").textContent = at
        el("end").textContent = last
        el("time").max = last
        el("time").value = at
        el("time").disabled = !last
        el("play").disabled = !last && Boolean(alone)
        el("prev").disabled = !at
        el("next").disabled = at === last
        for (const t of [0,1]) el("take"+t).setAttribute("aria-pressed",String(!alone && take === t))
        el("take1").disabled = a.por_end(id,1)<0
        el("lines").setAttribute("aria-pressed",String(lines))
        const can = alone ? 0 : a.por_can(id,me)
        for (const b of document.querySelectorAll("[data-act]")) b.setAttribute("aria-disabled",String(!(can>>Number(b.dataset.act)&1)))
        // A pose on its own has no tick to play on from.
        for (const b of document.querySelectorAll("[data-hold]")) b.setAttribute("aria-disabled",String(Boolean(alone)))
        told(state)
    }
    function stop() {
        if (loop) cancelAnimationFrame(loop)
        loop = 0
        mode = ""
        // An act that nobody played belongs to what was on the screen then.
        once.length = 0
        el("play").setAttribute("aria-label","Play")
        el("symbol").setAttribute("d","M6 3l15 9-15 9z")
    }
    function halt() { const was = mode; stop(); if (was) draw() }
    function seek(to,at=take) {
        if (!a.por_seek(id,at,to)) return false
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
        if (runs) bits ^= RUN
        // Both ways at once is no way.
        if ((bits&(LEFT|RIGHT)) === (LEFT|RIGHT)) bits &= RUN
        return me ? bits|SECOND : bits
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
                        if (!a.por_drive(id,input()|(once.shift() || 0))) {
                            stop()
                            showFailure(Error("A run has at most "+limit+" ticks. Go back to play on."))
                            break
                        }
                        take = 1
                        tick++
                    }
                } else if (alone) age = (age+some)%(Number(el("time").max)+1)
                else {
                    const end = a.por_end(id,take)
                    tick = Math.min(end,tick+some)
                    a.por_seek(id,take,tick)
                    if (tick === end) stop()
                }
                draw()
            }
            if (mode) loop = requestAnimationFrame(present)
        } catch (error) { stop(); showFailure(error) }
    }
    function play() {
        if (mode || lost) return halt()
        if (!alone && tick === a.por_end(id,take) && !seek(0)) return
        if (!el("play").disabled) start("play")
    }
    function step(by) {
        stop()
        if (alone) { age = Math.max(0,Math.min(Number(el("time").max),age+by)); draw() }
        else if (!seek(tick+by)) draw()
    }
    function home() { alone = 0; el("show").value = 0 }
    function live() {
        if (lost || alone || mode === "live") return
        el("message").hidden = true
        start("live")
    }
    function hold(key,bits) {
        if (alone && bits&(LEFT|RIGHT)) return
        held.set(key,bits)
        if (bits&(LEFT|RIGHT)) live()
        show()
    }
    function free(key) { if (held.delete(key)) show() }
    // One act at a time. A porter that is busy does not hear the next one.
    function press(act) {
        if (lost || alone || once.length || !(a.por_can(id,me)>>act&1)) return
        live()
        once.push(ACT*act)
    }
    function show() {
        let bits = 0
        for (const v of held.values()) bits |= v
        for (const b of document.querySelectorAll("[data-hold]")) b.classList.toggle("held",Boolean(bits&Number(b.dataset.hold)))
        el("run").setAttribute("aria-pressed",String(runs !== Boolean(bits&RUN)))
        for (const n of [0,1]) el("me"+n).setAttribute("aria-pressed",String(me === n))
    }
    // A hand that left the window holds nothing.
    function leave() { held.clear(); show(); halt() }

    const keys = {ArrowLeft:LEFT,KeyA:LEFT,ArrowRight:RIGHT,KeyD:RIGHT,ShiftLeft:RUN,ShiftRight:RUN}
    const acts = {KeyE:1,KeyB:2,KeyG:3,KeyL:4,KeyH:5}
    const busy = target => target.closest?.("input,select,summary,details")
    addEventListener("keydown",event => {
        if (event.ctrlKey || event.metaKey || event.altKey || busy(event.target)) return
        if (keys[event.code]) { if (!event.repeat) hold(event.code,keys[event.code]) }
        else if (acts[event.code]) { if (!event.repeat) press(acts[event.code]) }
        else if (event.code === "KeyP") { if (!event.repeat) play() }
        else if (event.code === "KeyQ") { if (!event.repeat) turn(1-me) }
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
        b.onkeydown = event => { if ((event.code === "Space" || event.code === "Enter") && !event.repeat) hold("button",bits) }
        b.onkeyup = b.onblur = () => free("button")
        b.oncontextmenu = event => event.preventDefault()
    }
    for (const b of document.querySelectorAll("[data-act]")) b.onclick = () => press(Number(b.dataset.act))
    // Once he has the lead, the other one stops.
    function turn(to) { me = to; once.length = 0; show(); draw() }
    for (const n of [0,1]) el("me"+n).onclick = () => turn(n)
    el("run").onclick = () => { runs = !runs; show() }
    el("play").onclick = play
    el("prev").onclick = () => step(-1)
    el("next").onclick = () => step(1)
    for (const t of [0,1]) el("take"+t).onclick = () => {
        stop()
        home()
        seek(Math.min(tick,a.por_end(id,t)),t)
    }
    el("time").oninput = () => {
        const to = Number(el("time").value)
        stop()
        if (alone) { age = to; draw() } else seek(to)
    }
    el("show").onchange = () => {
        stop()
        alone = Number(el("show").value)
        age = 0
        draw()
        if (alone>1) start("play")
    }
    el("who").onchange = () => { who = Number(el("who").value); draw() }
    el("lines").onclick = () => { lines = !lines; draw() }
    function drawer(open) {
        el("fit").hidden = !open
        el("fitting").setAttribute("aria-pressed",String(open))
        draw()
    }
    el("fitting").onclick = () => drawer(el("fit").hidden)
    el("close").onclick = () => { drawer(false); el("fitting").focus() }
    fields(el("place"),(key,value)=>changeSocket(s=>{ s[key] = value }))
    fields(el("grip"),changeItem)
    el("porter").onchange = () => { panel(); draw() }
    el("socket").onchange = () => { socket = Number(el("socket").value); panel(); draw() }
    el("kind").onchange = () => { kind = Number(el("kind").value); panel(); draw() }
    el("joint").onchange = () => changeSocket(s=>{ s.joint = el("joint").value })
    for (const b of document.querySelectorAll("[data-save]")) b.onclick = () => saves[b.dataset.save]()
    for (const b of document.querySelectorAll("[data-open]")) b.onclick = () => {
        opening = b.dataset.open
        el("file").accept = opens[opening][0]
        el("file").click()
    }
    el("file").onchange = open
    canvas.onpointerdown = event => {
        el("message").hidden = true
        if (!event.isPrimary || event.button || lost) return
        canvas.setPointerCapture(event.pointerId)
        drag = {id:event.pointerId,x:event.clientX,yaw}
    }
    canvas.onpointermove = event => {
        if (drag?.id !== event.pointerId) return
        yaw = drag.yaw+(event.clientX-drag.x)*.006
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
            a.por_drop(id)
            id = 0n
        }
    })
    id = lend([first,second,sockets1,sockets2,items].map(unpack),(...files)=>a.por_open(...files))
    if (!id) throw Error("The files of this page are damaged.")
    learn()
    new ResizeObserver(draw).observe(canvas)
    draw()
    document.body.dataset.ready = "true"
}
