import {createRenderer} from "../gantryart/viewer.mjs"
import {openSkyhook,Op} from "./player.mjs"

const $ = id => document.getElementById(id)
const buttons = [...document.querySelectorAll("[data-bit]")]
const setPressed = (id,on) => $(id).setAttribute("aria-pressed",String(Boolean(on)))
const tickText = n => n === 1 ? "1 tick" : n+" ticks"

function showFailure(error) {
    $("notice").textContent = error.message || "Unable to run Skyhook."
    $("notice").hidden = false
}

function describe(s) {
    if (s.status === 2) return ["Docked", "The rider stopped in the beacon for eight consecutive ticks."]
    if (s.status === 1) return ["Rider fell", "The rider dropped below the course. Inspect the first press or return to the lift edge."]
    if (s.jump) return [s.jump === 2 ? "Buffered launch" : "Jump launched",
        s.support ? "The rider jumped from a platform." :
            "The rider launched with "+tickText(s.beforeGrace)+" of grace left."]
    if (s.pressed && !s.practice && s.fromLift && s.press===s.boundary-1)
        return ["Jump missed", "The press came "+tickText(s.press-s.departure)+" after leaving the lift. Grace lasted "+tickText(s.grace)+"."]
    if (s.pressed) return ["Jump missed", s.pending ?
        "No support or grace remained at the press. The jump is buffered for "+tickText(s.pending)+"." :
        "The rider had no support or grace at this press."]
    if (s.walkedOff) return ["Left the platform", "The rider can still launch for "+tickText(s.remaining)+" after losing support."]
    if (s.remaining) return ["Grace active", "A jump can still launch on the next input without touching the lift."]
    if (s.dwell) return ["Hold still", "Stay in the ring until all eight lights turn on."]
    if (s.floor === 22) return ["On the dock", "Move into the ring and release the controls to stop."]
    if (s.floor || !s.boundary) {
        if (s.writable) return ["Ready to jump", "Move right with D. Jump near the edge, then hold W toward the ring."]
        return ["On the lift", "Watch for the first tick without support. The grace counter starts there."]
    }
    if (s.pending) return ["Jump buffered", "The press is waiting for support. It expires in "+tickText(s.pending)+"."]
    return [s.velocity > 0 ? "Rising" : "In the air", "No support at this tick. A fresh press needs grace to launch immediately."]
}

function meter(id,value,total) {
    const row = $(id)
    if (row.dataset.value === value+"/"+total) return
    row.dataset.value = value+"/"+total
    row.replaceChildren()
    for (let i=0;i<total;i++) {
        const lamp = document.createElement("i")
        if (i<value) lamp.className = "on"
        row.append(lamp)
    }
    const text = document.createElement("span")
    text.textContent = value+"/"+total
    row.append(text)
}

const markers = [
    ["edge","Left lift","var(--sun)"],["press","Press","var(--warn)"],
    ["contact","Landed","var(--mint)"],["last","End","#cadce2"]
]

function timeline(s) {
    $("tick").textContent = s.boundary
    $("end").textContent = "/ "+s.end
    const bar = $("scrub")
    bar.max = s.end
    bar.value = s.boundary
    bar.style.setProperty("--progress",100*s.boundary/s.end+"%")
    const positions = [s.departure,s.press,s.pad,s.end]
    const key = positions.join("/")+"/"+s.fromLift
    const changed = $("marks").dataset.key !== key
    if (changed) {
        $("marks").replaceChildren()
        $("marks").dataset.key = key
    }
    markers.forEach(([id,label,colour],i)=>{
        const button = $(id), input = positions[i]
        const at = input + Number(i<3)
        button.setAttribute("aria-current",String(s.boundary===at && input >= 0))
        if (!changed) return
        if (id === "edge" && !s.fromLift) label = "Left"
        button.disabled = input < 0
        button.dataset.at = at
        button.textContent = label + (input<0 ? " –" : " "+input)
        button.style.setProperty("--dot",colour)
        if (input<0 || i===3) return
        const mark = document.createElement("i")
        mark.style.left = 100*at/s.end+"%"
        mark.style.setProperty("--dot",colour)
        $("marks").append(mark)
    })
}

function display(s) {
    timeline(s)
    const end = !s.replay && !s.writable
    const play = $("play")
    const title = s.running ? "Pause" : end ? "Replay jump" : "Play"
    play.title = title+" (P)"
    play.setAttribute("aria-label",title)
    $("playIcon").setAttribute("d",s.running ? "M5 4h5v16H5Zm9 0h5v16h-5Z" :
        end ? "M5 5h5v5L8 8a6 6 0 1 0 3-2V3A9 9 0 1 1 5 7Z" : "M6 3 21 12 6 21Z")
    $("previous").disabled = !s.boundary
    $("next").disabled = end
    $("rate").textContent = s.slow ? "¼×" : "1×"
    setPressed("rate",s.slow)
    setPressed("sample",!s.practice)
    setPressed("practice",s.practice)
    $("state").textContent = s.running ? (s.writable ? "Recording" : "Playing") : "Paused"
    $("state").dataset.running = Boolean(s.running)
    $("state").hidden = !!s.writable
    $("pad").hidden = !s.writable
    $("recording").textContent = ["Original","Grace trial","Lift trial"][s.trial]
    $("recording").style.setProperty("--dot",s.trial ? "var(--mint)" : "var(--sun)")
    $("input").textContent = s.boundary ? "Input "+(s.boundary-1) : "Start"
    const [titleText,reason] = describe(s)
    $("headline").textContent = titleText
    $("why").textContent = reason
    $("graceLabel").textContent = s.pressed ? "Grace at press" : "Grace left"
    meter("grace",s.pressed ? s.beforeGrace : s.remaining,s.grace)
    meter("buffer",s.pending,3)
    meter("dwell",s.dwell,8)
    // Signed X distance from the rider's trailing bound to the right edge.
    // It is independent of vertical support and the Z axis.
    $("distance").textContent = s.overlap === 0 ? "Aligned" :
        (Math.abs(s.overlap)/360).toFixed(1)+" cm "+(s.overlap < 0 ? "past" : "to go")
    $("edit").hidden = !!s.trial
    $("discard").hidden = !s.trial
    $("discard").disabled = !!s.running
    $("moreGrace").disabled = !!s.running
    $("moveLift").disabled = !!s.running || !s.fromLift
    $("branchLabel").textContent = s.trial ? "Trial active" : "Try a change"
    $("editHint").textContent = s.running ? "Pause to edit this recording." : s.trial ?
        "Discard to return to the exact tick you left." : !s.fromLift ?
        "The lift edit needs a recorded step off the lift." : "Replay the same inputs. Your original stays paused."
    $("restart").hidden = !s.practice || !!s.trial
    const result = $("result")
    result.textContent = ["Still flying","Fell","Docked"][s.outcome]
    result.style.setProperty("--dot",["#9cbac7","var(--warn)","var(--mint)"][s.outcome])
    const at = document.createElement("span")
    at.textContent = "Tick "+s.end
    result.append(at)
}

export async function startSkyhook({wasm,vert,frag}) {
    const canvas = $("world")
    const game = await openSkyhook(wasm)
    const s = game.info
    let renderer = createRenderer(canvas,vert,frag)
    let follow = false, yaw, pitch, drag, frame = 0, closing = false, firstPractice = true
    const clock = () => Math.round(performance.now()*1e6)
    let last = clock()
    const held = new Map()
    function resetCamera() {
        yaw = follow ? 1.71 : 1.89
        pitch = follow ? 0.34 : 0.48
        setPressed("wide",!follow)
        setPressed("follow",follow)
    }
    function clearControls() {
        held.clear()
        for (const b of buttons) b.classList.remove("held")
    }
    function send(op,arg) {
        if (!game.send(op,arg)) {
            showFailure(Error("That command is unavailable at this tick. Your recording is unchanged."))
            return false
        }
        return true
    }
    function pause() {
        clearControls()
        send(Op.pause)
    }
    function advance() {
        const now = clock()
        const elapsed = now-last
        last = now
        const changed = game.pump(elapsed)
        if (changed && !s.running) clearControls()
        return changed
    }
    function draw() {
        if (!renderer || closing) return
        const w = canvas.clientWidth, h = canvas.clientHeight
        if (!w || !h) return
        const dpr = Math.min(2,window.devicePixelRatio,2400/Math.max(w,h))
        const x = Math.max(1,Math.round(w*dpr)), y = Math.max(1,Math.round(h*dpr))
        if (canvas.width !== x || canvas.height !== y) {
            canvas.width = x
            canvas.height = y
        }
        game.draw(renderer,Math.min(6,Math.max(0.25,w/h)),yaw,pitch,follow)
    }
    function halt(error) {
        if (frame) cancelAnimationFrame(frame)
        frame = 0
        pause()
        display(s)
        showFailure(error)
    }
    function update() {
        display(s)
        draw()
        if (s.running && !frame) frame = requestAnimationFrame(loop)
    }
    function loop() {
        frame = 0
        if (closing || !s.running) return
        try {
            if (advance()) update()
            else frame = requestAnimationFrame(loop)
        } catch (e) { halt(e) }
    }
    // Charge each interval to the controls that were active throughout it.
    function act(change) {
        if (closing || !renderer) return
        $("notice").hidden = true
        try {
            const wasRunning = s.running
            advance()
            change(wasRunning)
            if (!wasRunning && s.running) last = clock()
            update()
        } catch (e) { halt(e) }
    }
    function seek(tick) {
        pause()
        send(Op.seek,Math.min(s.end,Math.max(0,tick)))
    }
    function play(wasRunning) {
        if (wasRunning) return pause()
        // A practice trial can consist solely of the 240-tick lead-in.
        if (!s.replay && !s.writable) seek(s.end > 240 ? 240 : 0)
        send(Op.run)
    }
    function select(practice,reset=false) {
        if (!reset && !!s.practice===practice) return
        pause()
        if (!game.select(practice,reset)) throw Error("Cannot open a new flight.")
        if (practice && (firstPractice || reset)) {
            firstPractice = false
            send(Op.slow,1)
        }
    }
    function view(value) {
        follow = value
        resetCamera()
    }
    function trial(op) {
        if (!send(op)) return
        if (window.innerWidth<=880) canvas.scrollIntoView({block:"start"})
        if (document.activeElement===document.body) $("play").focus({preventScroll:true})
    }
    const actions = {
        sample:()=>select(false), practice:()=>select(true),
        restart:()=>{pause(); $("confirmReset").showModal()},
        wide:()=>view(false), follow:()=>view(true), homeView:resetCamera,
        rate:()=>send(Op.slow,Number(!s.slow)), play,
        previous:()=>seek(s.boundary-1), next:()=>{ pause(); if(s.replay || s.writable) send(Op.step) },
        moreGrace:()=>trial(Op.grace), moveLift:()=>trial(Op.lift), discard:()=>trial(Op.discard),
        help:()=>{pause(); $("guide").showModal()}
    }
    for (const [id] of markers) actions[id]=()=>seek(Number($(id).dataset.at))
    for (const [id,action] of Object.entries(actions)) $(id).onclick = e=>{
        act(action)
        if (e.detail && s.writable && !$("guide").open && !$("confirmReset").open)
            canvas.focus({preventScroll:true})
    }
    $("confirmReset").onclose = e=>{
        if (e.target.returnValue !== "reset") return
        e.target.returnValue = ""
        act(()=>select(true,true))
        canvas.focus({preventScroll:true})
        canvas.scrollIntoView({block:"nearest"})
    }
    $("scrub").oninput = e => {
        const tick = e.target.valueAsNumber
        act(()=>seek(tick))
    }
    function control(key,value) {
        act(()=>{
            if (!s.writable) return
            if (value) held.set(key,value)
            else held.delete(key)
            let mask = value===16 ? 16 : 0
            for (const bit of held.values()) mask |= bit&15
            for (const b of buttons) b.classList.toggle("held",[...held.values()].includes(Number(b.dataset.bit)))
            if (send(Op.steer,mask) && value && !s.running) send(Op.run)
        })
    }
    for (const b of buttons) {
        b.onpointerdown = e=>{
            if (e.button!==0) return
            e.preventDefault()
            b.setPointerCapture(e.pointerId)
            control(e.pointerId, Number(b.dataset.bit))
        }
        b.onpointerup = b.onpointercancel = b.onlostpointercapture = e=>{
            if (held.has(e.pointerId)) control(e.pointerId,0)
        }
        // Keyboard activation without a pointer is a single input. Move
        // one tick while paused so a synthetic click cannot stick a key.
        b.onclick = e=>{
            if (e.detail===0 && s.writable) act(()=>{
                pause()
                if (send(Op.steer,Number(b.dataset.bit))) send(Op.step)
                pause()
            })
        }
    }
    const movement = {KeyW:4,KeyA:1,KeyS:8,KeyD:2,Space:16}
    const keys = {KeyP:"play",KeyQ:"rate",ArrowLeft:"previous",ArrowRight:"next",KeyG:"moreGrace",
        KeyM:"moveLift",Escape:"discard",KeyE:"edge",KeyJ:"press",KeyL:"contact",End:"last",KeyC:"homeView"}
    window.addEventListener("keydown",e=>{
        if (e.altKey || e.ctrlKey || e.metaKey || $("guide").open || $("confirmReset").open) return
        if (e.target === $("scrub") && ["ArrowLeft","ArrowRight","Home","End"].includes(e.code)) return
        if (e.code==="Space" && e.target instanceof HTMLButtonElement) return
        if (s.writable && movement[e.code]) {
            e.preventDefault()
            if (!e.repeat) {
                canvas.focus({preventScroll:true})
                control(e.code,movement[e.code])
            }
            return
        }
        const id = e.key==="?" ? "help" : e.code==="KeyV" ? (follow ? "wide":"follow") : keys[e.code]
        if (!id || $(id).disabled || !$(id).getClientRects().length) return
        e.preventDefault()
        if (!e.repeat || e.code.startsWith("Arrow")) act(actions[id])
    })
    window.addEventListener("keyup",e=>{
        if (held.has(e.code)) control(e.code,0)
    })
    canvas.onpointerdown = e=>{
        if (e.button || drag) return
        canvas.setPointerCapture(e.pointerId)
        drag = {id:e.pointerId,x:e.clientX,y:e.clientY,yaw,pitch}
    }
    canvas.onpointermove = e=>{
        if (e.pointerId!==drag?.id) return
        yaw = drag.yaw+(e.clientX-drag.x)*0.008
        pitch = Math.max(0.12,Math.min(1.44,drag.pitch+(e.clientY-drag.y)*0.007))
        draw()
    }
    canvas.onlostpointercapture = e=>{if (e.pointerId===drag?.id) drag=null}
    function suspend() {
        drag = null
        if (s.running || held.size) act(pause)
    }
    window.addEventListener("blur",suspend)
    document.addEventListener("visibilitychange",()=>{if (document.hidden) suspend()})
    canvas.addEventListener("webglcontextlost",e=>{
        e.preventDefault()
        renderer = null
        halt(Error("Graphics interrupted. Playback is paused until the scene is restored."))
    })
    canvas.addEventListener("webglcontextrestored",()=>{
        try {
            renderer = createRenderer(canvas,vert,frag)
            $("notice").hidden = true
            update()
        } catch (e) { halt(e) }
    })
    const resize = new ResizeObserver(()=>{if (!closing) act(()=>{})})
    resize.observe(canvas)
    window.addEventListener("pagehide",e=>{
        suspend()
        if (e.persisted) return
        closing = true
        resize.disconnect()
        if (frame) cancelAnimationFrame(frame)
        renderer?.destroy()
        game.close()
    })
    resetCamera()
    update()
    document.body.dataset.ready = "yes"
}
