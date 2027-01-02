import {createRenderer} from "../gantryart/viewer.mjs"

const el = id => document.getElementById(id)
const AHEAD = 1, RUN = 2, HOLD = 4, GREET = 8
// A frame that comes late plays at most this many ticks and keeps the rest.
const CATCH_UP = 12

function showFailure(error) {
    el("message").hidden = false
    el("message").textContent = error.message
}

const unpack = text => Uint8Array.from(atob(text), x => x.charCodeAt(0))

async function startTowpath({wasm,vert,frag,source,target,map}) {
    const {instance:{exports:a}} = await WebAssembly.instantiate(unpack(wasm))
    a.__wasm_call_ctors()
    const corners = 2*(12288+72*32)+9216, words = 32+10*corners, limit = 3600
    const room = 65536
    const ptr = a.blood_alloc(4*(words+80)+room,16) >>> 0
    if (!ptr) throw Error("Cannot reserve the frame")
    const info = ptr+4*words, text = info+320
    const canvas = document.querySelector("canvas")
    let view = createRenderer(canvas,vert,frag)
    const gl = canvas.getContext("webgl2",{alpha:false,antialias:true})
    let id = 0n, take = 0, tick = 0, lost = false, drag
    let yaw = .32, near = .35, joints = false, correct = true, who = 0
    // 0 is the path, 1 both rest poses and then the clips of the map.
    let alone = 0, age = 0, fit = null
    // What moves now: "play" goes along a take, "live" adds ticks to your run.
    let mode = "", began = 0, done = 0, loop = 0
    // Each finger and key has its own hold, so one of them can go alone.
    const held = new Map(), once = []
    let runs = false, holds = false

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
    function learn() {
        // Names can be long, so ask for the length first.
        const n = a.tow_map(id,text,0), at = a.blood_alloc(Math.max(n,1),16) >>> 0
        if (n<0 || !at) throw Error("Cannot show the map.")
        try {
            a.tow_map(id,at,n)
            fit = JSON.parse(new TextDecoder().decode(new Uint8Array(a.memory.buffer,at,n)))
        } finally { a.blood_free(at,n) }
        const list = el("show"), old = alone>1 ? el("show").selectedOptions[0].textContent : ""
        list.replaceChildren(new Option("The path",0),new Option("Rest poses",1),...fit.map.clips.map((name,i)=>new Option("Clip: "+name,i+2)))
        // The same clip can have another number now.
        if (old) alone = Number([...list.options].find(o=>o.textContent === old)?.value ?? 0)
        list.value = alone
        // And it can be shorter.
        if (alone && a.tow_alone(id,alone,0) && a.tow_read(id,info,80)) age = Math.min(age,Math.max(0,read()[5]-1))
        rows()
    }

    // --- The map -------------------------------------------------------------
    function rows() {
        el("scale").value = fit.map.scale
        const limbs = fit.fitted.limbs
        const short = Math.max(0,...limbs.map(l=>l.short))
        el("fitted").textContent = (limbs.length ? "The legs are "+limbs[0].ratio.toFixed(3)+" times as long. " : "")+
            (short>.0005 ? "A leg is up to "+(short*1000).toFixed(0)+" mm too short for the clips. " : "")+
            (fit.fitted.still.length ? "At rest: "+fit.fitted.still.join(", ")+"." : "")
        const top = el("pairs").scrollTop
        el("pairs").replaceChildren(...fit.source.joints.map(name=>{
            const pair = fit.map.joints.find(p=>p.from === name)
            const row = document.createElement("div"), what = document.createElement("span")
            const list = document.createElement("select")
            row.className = "pair"
            what.textContent = name
            list.ariaLabel = "Pair of "+name
            list.add(new Option("None",""))
            for (const joint of fit.target.joints) list.add(new Option(joint,joint))
            list.value = pair?.to ?? ""
            list.onchange = () => change(m=>link(m,name,list.value))
            row.append(what,list)
            if (pair) {
                const label = document.createElement("label"), box = document.createElement("input")
                box.type = "checkbox"
                box.checked = pair.aim
                box.onchange = () => change(m=>{ m.joints.find(p=>p.from === name).aim = box.checked })
                label.title = "The rest poses differ here. Turn this joint as in the lamplighter first."
                label.append(box,"Aim")
                row.append(label)
            }
            return row
        }))
        el("pairs").scrollTop = top
    }
    // What a pair was told, for when it comes back.
    const told = new Map()
    // A joint that is in another pair changes places with this one.
    function link(m,from,to) {
        const mine = m.joints.find(p=>p.from === from), other = m.joints.find(p=>p.to === to)
        m.leave = m.leave.filter(n=>n !== from)
        const drop = pair => { told.set(pair.from,pair); m.joints = m.joints.filter(p=>p !== pair); m.leave.push(pair.from) }
        if (!to) { if (mine) drop(mine); else m.leave.push(from); return }
        if (other && other !== mine) {
            if (mine) other.to = mine.to
            else drop(other)
        }
        if (mine) mine.to = to
        else m.joints.push({...told.get(from),from,to})
    }
    // The old map stays until a new one has passed every check.
    function change(edit) {
        const next = structuredClone(fit.map)
        edit(next)
        replace(new TextEncoder().encode(JSON.stringify(next)),"fit","The map stays. ")
    }
    function replace(bytes,what,stays) {
        halt()
        const n = lend([bytes],(at,size)=>a["tow_"+what](id,at,size,text,room))
        if (n) showFailure(Error(stays+(n>0 ? said(n) : "")))
        else el("message").hidden = true
        learn()
        draw()
    }
    async function open(input,limit,what,stays) {
        const file = input.files[0]
        input.value = ""
        if (!file) return
        try {
            if (file.size>limit) throw Error(stays+"This file is too large.")
            replace(new Uint8Array(await file.arrayBuffer()),what,stays)
        } catch (error) { showFailure(error) }
    }

    // --- The picture ---------------------------------------------------------
    // A copy, because a call can make the memory grow.
    const read = () => new Int32Array(a.memory.buffer,info,80).slice()
    function numbers(state) {
        const lines = document.querySelectorAll("tbody tr")
        let pulled = false
        for (const lane of [0,1]) {
            const w = state.subarray(16+32*lane,48+32*lane), cells = lines[lane].querySelectorAll("td")
            const show = (cell,micro,none) => {
                const mm = Math.abs(micro)<50 ? 0 : micro/1000
                cell.textContent = none ? "–" : mm.toFixed(1)
                cell.className = none ? "none" : ""
            }
            for (const i of [0,1]) {
                show(cells[i],w[7+i],alone)
                // Above its ground a foot can be on its way. Below, it cannot.
                if (!alone && w[7+i]<-1000) cells[i].className = "off"
            }
            show(cells[2],w[9],alone || !w[3])
            if (!alone && w[3] && w[4] === 12 && w[9]>1000) cells[2].className = "off"
            pulled ||= Boolean(!alone && w[3] && w[10]>1000)
        }
        el("note").textContent = alone ? "The same clip on both. Each rests in its own way." :
            pulled ? "A handle is too far up. The arm points at it and gets no longer." :
            "Millimetres from each sole to the ground, and from the hand to its handle."
    }
    function draw() {
        if (lost || !id || !canvas.clientWidth || !canvas.clientHeight) return
        const aspect = view.resize(devicePixelRatio,1920,1080)
        if (!a.tow_alone(id,alone,age) || !a.tow_correct(id,correct)) throw Error("Cannot show this pose")
        const n = a.tow_frame(id,aspect,yaw+(alone ? .8 : 0),alone ? Math.min(1,near+.45) : near,who+(joints ? 8 : 0),ptr,words)
        if (n<0 || !a.tow_read(id,info,80)) throw Error("Cannot draw this tick")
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
        el("take1").disabled = !a.tow_end(id,1)
        el("joints").setAttribute("aria-pressed",String(joints))
        el("correct").setAttribute("aria-pressed",String(correct))
        numbers(state)
    }
    function stop() {
        if (loop) cancelAnimationFrame(loop)
        loop = 0
        mode = ""
        // A greeting that nobody played belongs to what was on the screen then.
        once.length = 0
        el("play").setAttribute("aria-label","Play")
        el("symbol").setAttribute("d","M6 3l15 9-15 9z")
    }
    function halt() { const was = mode; stop(); if (was) draw() }
    function seek(to,at=take) {
        if (!a.tow_seek(id,at,to)) return false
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
        if (holds) bits |= HOLD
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
                        if (!a.tow_drive(id,input()|(once.shift() || 0))) {
                            stop()
                            showFailure(Error("A run has at most "+limit+" ticks. Go back to play on."))
                            break
                        }
                        take = 1
                        tick++
                    }
                } else if (alone) age = (age+some)%(Number(el("time").max)+1)
                else {
                    const end = a.tow_end(id,take)
                    tick = Math.min(end,tick+some)
                    a.tow_seek(id,take,tick)
                    if (tick === end) stop()
                }
                draw()
            }
            if (mode) loop = requestAnimationFrame(present)
        } catch (error) { stop(); showFailure(error) }
    }
    function play() {
        if (mode || lost) return halt()
        if (!alone && tick === a.tow_end(id,take) && !seek(0)) return
        if (!el("play").disabled) start("play")
    }
    function step(by) {
        stop()
        if (alone) { age = Math.max(0,Math.min(Number(el("time").max),age+by)); draw() }
        else if (!seek(tick+by)) draw()
    }
    function live() {
        if (lost || mode === "live") return
        el("message").hidden = true
        alone = 0
        el("show").value = 0
        start("live")
    }
    function hold(key,bits) { held.set(key,bits); if (bits&(AHEAD|HOLD)) live(); show() }
    function free(key) { if (held.delete(key)) show() }
    function press(bits) { if (lost) return; live(); if (once.length<4) once.push(bits) }
    function show() {
        let bits = 0
        for (const v of held.values()) bits |= v
        document.querySelector("[data-hold]").classList.toggle("held",Boolean(bits&AHEAD))
        el("run").setAttribute("aria-pressed",String(runs !== Boolean(bits&RUN)))
        el("hold").setAttribute("aria-pressed",String(holds || Boolean(bits&HOLD)))
    }
    // A hand that left the window holds nothing.
    function leave() { held.clear(); show(); halt() }

    const keys = {ArrowRight:AHEAD,KeyD:AHEAD,ShiftLeft:RUN,ShiftRight:RUN,KeyH:HOLD}
    const busy = target => target.closest?.("input,select,summary,details")
    addEventListener("keydown",event => {
        if (event.ctrlKey || event.metaKey || event.altKey || busy(event.target)) return
        if (keys[event.code]) { if (!event.repeat) hold(event.code,keys[event.code]) }
        else if (event.code === "KeyE") { if (!event.repeat) press(GREET) }
        else if (event.code === "KeyP") { if (!event.repeat) play() }
        else if (event.code === "KeyC") { if (!event.repeat) el("correct").click() }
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
    for (const b of document.querySelectorAll("[data-once]")) b.onclick = () => press(Number(b.dataset.once))
    el("run").onclick = () => { runs = !runs; show() }
    el("hold").onclick = () => { holds = !holds; if (holds) live(); show() }
    el("play").onclick = play
    el("prev").onclick = () => step(-1)
    el("next").onclick = () => step(1)
    for (const t of [0,1]) el("take"+t).onclick = () => {
        stop()
        alone = 0
        el("show").value = 0
        seek(Math.min(tick,a.tow_end(id,t)),t)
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
    el("joints").onclick = () => { joints = !joints; draw() }
    el("correct").onclick = () => { correct = !correct; draw() }
    function drawer(open) {
        el("map").hidden = !open
        el("mapping").setAttribute("aria-pressed",String(open))
    }
    el("mapping").onclick = () => drawer(el("map").hidden)
    el("close").onclick = () => { drawer(false); el("mapping").focus() }
    el("scale").onchange = () => change(m=>{ m.scale = Number(el("scale").value) })
    el("savemap").onclick = () => {
        const link = document.createElement("a")
        link.href = URL.createObjectURL(new Blob([JSON.stringify(fit.map,null,2)+"\n"],{type:"application/json"}))
        link.download = "map.json"
        link.click()
        setTimeout(()=>URL.revokeObjectURL(link.href),1000)
    }
    el("openmap").onclick = () => el("mapfile").click()
    el("opencharacter").onclick = () => el("characterfile").click()
    el("mapfile").onchange = () => open(el("mapfile"),65536,"fit","The map stays. ")
    el("characterfile").onchange = () => open(el("characterfile"),33554432,"swap","The ferryman stays. ")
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
            a.tow_drop(id)
            id = 0n
        }
    })
    id = lend([unpack(source),unpack(target),unpack(map)],(...files)=>a.tow_open(...files))
    if (!id) throw Error("The characters of this page are damaged.")
    learn()
    new ResizeObserver(draw).observe(canvas)
    draw()
    document.body.dataset.ready = "true"
}
