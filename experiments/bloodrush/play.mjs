import {createRenderer} from "../gantryart/viewer.mjs"
import {createShadowMap} from "../material3d/shadow.mjs"
import {loadArena} from "./bridge.mjs"
import {makeInputs, makeAudio} from "./controls.mjs"

const el = id => document.getElementById(id)
const weapons = ["Pulse", "Scatter", "Rail"]
const pad = n => String(n).padStart(2,"0")
function timecode(t) {
    const seconds = Math.ceil(t/60)
    return pad(Math.floor(seconds/60))+":"+pad(seconds%60)
}
function showFailure(error) {
    document.body.dataset.mode = "error"
    for (const name of ["bar","title","corner","panel","files","changes","ruleEditor","hud","helpPage","replay"]) el(name).hidden = true
    el("status").hidden = false
    el("status").textContent = "The arena needs WebAssembly and WebGL 2. "+error.message
}

export function createRushRenderer(canvas, assets, arena, shadowSize=512) {
    const steel = arena.steel()
    const maps = [
        {name:"uDetail", rgba:steel?.detail ?? Uint8Array.of(128,128,153,188)},
        {name:"uAlbedo", rgba:steel?.albedo ?? Uint8Array.of(116,125,131,255), srgb:true}
    ]
    const gl = canvas.getContext("webgl2",{alpha:false,antialias:true})
    if (!gl) throw Error("WebGL2 unavailable")
    const light = createShadowMap(gl,shadowSize)
    if (!light) return createRenderer(canvas,assets.vert,assets.frag,maps)
    let view
    try {
        view = createRenderer(canvas,assets.vert,"#define LAMP\n"+assets.frag,maps)
        const cast = light.bind(view.program,1+maps.length)
        return {draw:view.draw,cast,destroy() { view.destroy(); light.destroy() }}
    } catch (error) {
        view?.destroy()
        light.destroy()
        throw error
    }
}

// Compile one variant per player, including after context recovery.
// Lighting is a display preference and never enters the command stream.
function coatedLighting(assets) {
    return {...assets,frag:"#define RUSH_COATED\n"+assets.frag}
}

export async function startRush(assets) {
    if (new URLSearchParams(location.search).get("lighting")==="coated") assets = coatedLighting(assets)
    const canvas = el("arena")
    const game = await loadArena(assets.wasm)
    const s = game.info
    const audio = makeAudio(game)
    const input = makeInputs(game,audio.play)
    let renderer = createRushRenderer(canvas,assets,game)
    let mode, previous, beforeHelp, startTick, until, playing, started, lost = false
    let inspecting = null, trial = null
    let enabled = true, touch = matchMedia("(pointer: coarse)").matches
    const down = new Set()
    const fingers = new Map()
    let trigger = false, stick = 0, weapon = s.weapon
    let aimFinger, stickFinger
    const held = (key,bit) => down.has(key) ? bit : 0
    function heldControls() {
        let buttons = stick | held("KeyW",1) | held("KeyS",2) | held("KeyA",4) | held("KeyD",8)
            | held("Space",16) | held("KeyF",32) | (trigger ? 32 : 0)
        for (const id of fingers.values()) buttons |= id
        const arrows = held("ArrowLeft",1) | held("ArrowRight",2) | held("ArrowUp",4) | held("ArrowDown",8)
        return {buttons, arrows}
    }
    function send(change) {
        if (mode === "play") input.send(performance.now(),change)
    }
    function choose(index) {
        weapon = (index+3)%3
        send({weapon})
    }
    function clearDevices() {
        down.clear()
        trigger = false
        aimFinger = stickFinger = null
        fingers.clear()
        stick = 0
        el("stick").firstElementChild.style.transform = ""
        send(heldControls())
    }
    function change(next) {
        clearRequest()
        candidate = null
        if (mode === "play") clearDevices()
        // Let the final impact ring out under the result. A new transport
        // action or muting still disconnects every voice on the old bus.
        if (mode !== "play" || next !== "end") audio.stop()
        mode = next
        document.body.dataset.mode = mode
        if (mode !== "play" && document.pointerLockElement === canvas) document.exitPointerLock()
        const replay = mode === "watch" || mode === "scrub"
        el("bar").hidden = mode === "play" || replay
        el("title").hidden = el("corner").hidden = mode !== "title"
        el("hud").hidden = mode !== "play" && !replay
        el("panel").hidden = !["pause","end","confirm"].includes(mode)
        el("helpPage").hidden = mode !== "help"
        el("changes").hidden = mode !== "changes"
        el("ruleEditor").hidden = mode !== "rules"
        el("files").hidden = mode !== "files"
        el("replay").hidden = !replay
        el("touch").hidden = mode !== "play" || !touch
        if (document.activeElement instanceof HTMLElement) document.activeElement.blur()
        if (!el("panel").hidden) el("panel").scrollTop = 0
        if (!el("helpPage").hidden) el("helpPage").scrollTop = 0
    }
    function render() {
        if (lost) return
        const width = Math.max(1,innerWidth), height = Math.max(1,innerHeight)
        const scale = Math.min(devicePixelRatio,1920/width,1080/height)
        const w = Math.max(1,Math.round(width*scale)), h = Math.max(1,Math.round(height*scale))
        if (canvas.width !== w || canvas.height !== h) {
            canvas.width = w
            canvas.height = h
        }
        const title = mode === "title" || (mode === "help" && beforeHelp === "title")
        const s = viewed().info
        viewed().draw(renderer,Math.max(.25,Math.min(6,w/h)),title)
        if (el("hud").hidden) return
        const retry = s.branched && mode !== "watch"
        el("hud").toggleAttribute("data-retry",retry)
        el("lane").textContent = retry ? retryName() : sourceName()
        el("score").textContent = String(s.score).padStart(6,"0")
        el("clock").textContent = timecode(s.limit-s.tick)
        el("hp").textContent = s.hp
        el("meter").style.setProperty("--lost",100-s.hp+"%")
        el("meter").style.setProperty("--life",s.hp<=25 ? "#ff452e" : "var(--paper)")
        el("gun").textContent = weapons[s.weapon]
        el("slot").textContent = pad(s.weapon+1)+" / 03"
        el("charge").style.setProperty("--fill",(s.cooldown ? 100-s.cooldown*100/s.recovery : 100)+"%")
        el("hit").hidden = !s.hit
        el("points").hidden = !s.hit || !!s.botHp
        el("lock").hidden = !s.warning
        el("flash").style.opacity = s.hurt/20
        if (mode === "scrub" || mode === "watch") {
            el("seek").value = s.tick
            el("boundary").textContent = (inspecting ? "Boundary "+s.tick : "Tick "+s.tick+" / "+until)+" · "+s.hp+" HP"
            el("take").disabled = !!s.finished
        }
    }
    function labels() {
        const speed = Number(el("speed").value)
        el("speedText").textContent = (speed/100).toFixed(speed%10 ? 2 : 1)+" m/s"
        el("damageText").textContent = el("damage").value
    }
    function tuning() {
        // Files from other hosts may contain any whole cm/s.
        el("speed").step = s.speed%50 ? 1 : 50
        el("speed").value = s.speed
        el("damage").value = s.damage
        labels()
    }
    function play() {
        if (lost) return
        change("play")
        if (!touch && canvas.requestPointerLock) {
            // Drag and arrow keys also work when the browser refuses mouse lock.
            try { canvas.requestPointerLock()?.catch(()=>{}) } catch {}
        }
        if (enabled) audio.start(game.audioTick())
        const now = performance.now()
        input.resume(now)
        input.send(now,{speed:Number(el("speed").value),damage:Number(el("damage").value)})
        render()
    }
    function panel(next) {
        change(next)
        const original = s.branched ? "Take 02" : "Original"
        const confirm = next === "confirm"
        const ended = next === "end"
        el("context").textContent = original+" / tick "+s.tick+" / "+s.score+" pts"
        el("heading").textContent = confirm ? "New run?" : !ended ? "Paused" : s.hp ? "Survived" : "Signal lost"
        el("message").textContent = confirm ? "This clears the original recording and any retry." :
            ended ? (s.hp ? "Five minutes in the foundry. Your run is ready to replay." :
                "The drone got you. Rewind three seconds, then dodge or shoot. Your original run stays intact.") :
            "Tuning changes are recorded on the next input tick. Rewind to try a different move."
        el("settings").hidden = next !== "pause"
        el("resume").hidden = ended
        el("resume").textContent = confirm ? "Cancel" : "Resume"
        el("rewind").hidden = confirm || !s.end
        el("compare").hidden = confirm || !s.branched
        el("testRule").hidden = confirm || (!s.original && !s.end)
        el("watch").hidden = confirm || !s.original
        el("help").hidden = el("recordings").hidden = confirm
        el("restart").textContent = confirm ? "Clear and start" : "New run"
        render()
    }
    function pause() { if (mode === "play") panel("pause") }
    function newRun() {
        if (lost) return
        game.reset()
        input.reset()
        weapon = s.weapon
        tuning()
        play()
    }
    // A picker or file read may outlive its menu. Only the latest request
    // from the current screen can offer to replace the runs.
    let picker, candidate
    function clearRequest() {
        picker = null
        el("titleNotice").textContent = el("fileNotice").textContent = ""
    }
    function filePanel(bytes = null) {
        candidate = bytes
        const replacing = !!bytes
        el("fileHeading").textContent = replacing ? "Replace runs?" : "Run files"
        el("fileHelp").textContent = replacing ?
            "Opening this file replaces your current runs and any unplayed changes. Save a copy first to keep them." :
            "Save your original and any retry together. Tuning changes enter the recording on the next tick."
        el("chooseRun").hidden = replacing
        el("replaceRun").hidden = !replacing
        el("fileBack").textContent = replacing ? "Cancel" : "Back"
        el("fileNotice").textContent = ""
        el("files").scrollTop = 0
        el(replacing ? "fileBack" : "saveRun").focus()
    }
    function files() {
        if (lost) return
        previous = mode
        change("files")
        const length = n => n+(n===1 ? " tick" : " ticks")
        el("originalLength").textContent = length(s.original)
        el("retryLabel").hidden = el("retryLength").hidden = !s.branched
        el("retryLength").textContent = length(s.end)
        filePanel()
    }
    function closeFiles() {
        if (candidate) {
            filePanel()
            el("chooseRun").focus()
        } else {
            panel(previous)
            el("recordings").focus()
        }
    }
    function saveRun() {
        if (lost || (mode !== "files" && !(mode === "changes" && trial))) return
        const notice = el(trial ? "trialNotice" : "fileNotice")
        try {
            const link = document.createElement("a")
            link.download = trial ? "blood-rush-trial-"+tick.valueAsNumber+".fwru" :
                "blood-rush-"+(s.branched ? "take-02-" : "")+s.tick+".fwru"
            const file = new Blob([viewed().save()],{type:"application/octet-stream"})
            const url = URL.createObjectURL(file)
            link.href = url
            setTimeout(()=>URL.revokeObjectURL(url),30000)
            link.click()
            notice.textContent = trial ?
                "Download requested. Reopen the file to see the source as Original and the trial as Take 02." :
                "Download requested. Check your browser’s downloads."
        } catch {
            notice.textContent = "Could not download the run. Try again."
        }
        notice.scrollIntoView({block:"nearest"})
    }
    function restoreRun(bytes) {
        if (lost || !bytes) return
        if (!game.load(bytes)) {
            if (mode === "files") filePanel()
            fileStatus("Cannot open this run. Choose a compatible Blood Rush file (.fwru).")
            return
        }
        input.reset()
        weapon = s.weapon
        tuning()
        panel(s.finished ? "end" : "pause")
        el(s.finished ? "rewind" : "resume").focus()
    }
    function fileStatus(message) {
        const notice = el(mode === "title" ? "titleNotice" : "fileNotice")
        notice.textContent = message
        notice.scrollIntoView({block:"nearest"})
    }
    function openRun() {
        if (lost || (mode !== "title" && mode !== "files")) return
        clearRequest()
        const file = document.createElement("input")
        picker = file
        file.type = "file"
        file.accept = ".fwru"
        file.onchange = async () => {
            const source = file.files[0]
            if (picker !== file || !source) return
            if (source.size > game.maxBytes) {
                fileStatus("This file is too large for Blood Rush.")
                return
            }
            fileStatus("Reading run…")
            let bytes
            try { bytes = new Uint8Array(await source.arrayBuffer()) }
            catch {
                if (picker === file) fileStatus("Could not read this file. Try again.")
                return
            }
            if (picker !== file) return
            clearRequest()
            if (mode === "title") restoreRun(bytes)
            else filePanel(bytes)
        }
        file.click()
    }
    function help() {
        beforeHelp = mode
        change("help")
        render()
    }
    function closeHelp() {
        if (beforeHelp === "title") { change("title"); render() }
        else panel(beforeHelp)
    }
    function cancel() {
        if (mode === "help") closeHelp()
        else if (mode === "files") closeFiles()
        else if (mode === "changes") closeChanges()
        else if (mode === "rules") closeEditor()
        else if (mode === "confirm") panel(previous)
        else if (mode === "pause") play()
        else if (mode === "watch" || mode === "scrub") back()
        else pause()
    }
    const source = el("sourceRun"), tick = el("startTick")
    const field = el("rule"), value = el("newValue")
    function refreshRule() {
        const speed = field.value === "0"
        const ticks = source.value === "1" ? s.end : s.original
        tick.max = ticks-1
        value.min = speed ? 400 : 10
        value.max = speed ? 1400 : 50
        el("tickRange").textContent = "0–"+tick.max
        el("valueRange").textContent = value.min+"–"+value.max
        el("ruleNotice").textContent = ""
        const rules = game.tuning(Number(source.value),tick.valueAsNumber)
        el("recorded").textContent = rules ?
            "Recorded at tick "+tick.valueAsNumber+" · "+(speed ? rules.speed+" cm/s" : rules.damage+" damage") :
            "Choose a whole tick from 0 to "+tick.max+"."
    }
    function editRule() {
        if (lost || (!s.original && !s.end)) return
        previous = mode
        source.options[0].disabled = !s.original
        source.options[1].disabled = !s.branched || !s.end
        source.value = source.options[1].disabled ? "0" : "1"
        const diff = s.branched && game.compare()
        tick.value = diff && diff.input >= 0 ? diff.input : 0
        field.value = 1
        value.value = 10
        change("rules")
        refreshRule()
        el("ruleEditor").scrollTop = 0
        el("ruleHeading").focus({preventScroll:true})
    }
    function closeEditor() {
        panel(previous)
        el("testRule").focus()
    }
    function testRule() {
        if (lost || mode !== "rules") return
        if (!tick.reportValidity() || !value.reportValidity()) return
        const next = game.retune(Number(source.value),tick.valueAsNumber,Number(field.value),value.valueAsNumber)
        if (!next) {
            el("ruleNotice").textContent = "Could not create a trial. Your runs are unchanged."
            el("ruleNotice").scrollIntoView({block:"nearest"})
            return
        }
        trial = next
        compareRuns()
        render()
    }
    function sourceName() {
        return trial && source.value === "1" ? "Take 02" : "Original"
    }
    function retryName() { return trial ? "Trial" : "Take 02" }
    function viewed() { return trial || game }
    // Run the comparison only when requested. The unchanged report can be
    // revisited until we leave the two read-only histories.
    function compareRuns() {
        if (lost || (!trial && !s.branched)) return
        if (!trial) previous = mode
        const c = viewed().compare()
        el("pair").textContent = sourceName()+"  /  "+retryName()
        el("diffHeading").textContent = trial ? "Trial results" : "Compare runs"
        el("saveTrial").hidden = !trial || !c
        el("dismiss").textContent = trial ? "Discard" : "Back"
        el("trialNotice").textContent = ""
        const events = el("events")
        events.replaceChildren()
        el("tail").hidden = true
        if (!c) {
            el("scope").textContent = "Could not compare these runs. Both recordings are unchanged."
        } else {
            el("scope").textContent = c.through === 0 ? "Only the starting state is shared. There are no ticks to compare." :
                "Compared boundaries 0–"+c.through+". "+(c.count ?
                c.count+(c.count === 1 ? " state differs." : " states differ.") :
                c.input >= 0 ? "Different inputs produced identical states." : "Inputs and states match.")
            if (trial) {
                const unit = field.value === "0" ? " cm/s" : " damage"
                el("scope").prepend(value.valueAsNumber+unit+" from tick "+tick.valueAsNumber+". ")
            }
            const extra = c.originalExtra || c.retryExtra
            if (extra) {
                const lane = c.originalExtra ? sourceName() : retryName()
                el("tail").hidden = false
                el("tail").textContent = "Unknown after "+c.through+". "+lane+" has "+extra+(extra === 1 ? " extra tick." : " extra ticks.")
            }
            function event(id, name, value, t) {
                const button = document.createElement("button")
                button.id = id
                const mark = document.createElement("b")
                mark.textContent = (id === "inputChange" ? "Tick " : "Boundary ")+t
                const detail = document.createElement("span")
                detail.textContent = value
                button.append(name,mark,detail)
                button.onclick = () => {
                    if (lost) return
                    inspecting = button
                    until = c.through
                    inspect("watch", t)
                }
                events.append(button)
            }
            if (trial && c.input < 0 && !c.count) {
                event("inspectMatch","Inspect both runs","Before the chosen input",tick.valueAsNumber)
            }
            if (c.input >= 0) {
                const controls = ["Buttons","Turn","Pitch","Weapon","Speed","Damage"]
                event("inputChange","First input change",controls.filter((_,i)=>c.mask & (1<<i)).join(" · "),c.input)
            }
            if (c.count) event("worldChange","First state change",
                c.last === c.first ? "Only this state differs" : "Last difference at "+c.last,c.first)
            if (c.score >= 0) event("scoreChange","First score change",c.originalScore+" → "+c.retryScore+" pts",c.score)
            if (c.hp >= 0) event("healthChange","First health change",c.originalHp+" → "+c.retryHp+" HP",c.hp)
        }
        change("changes")
        el("changes").scrollTop = 0
        el("diffHeading").focus({preventScroll:true})
    }
    function closeChanges() {
        if (trial) {
            trial.dispose()
            trial = null
            change("rules")
            render()
            el("runTest").focus()
            return
        }
        panel(previous)
        el("compare").focus()
    }
    function inspect(next,tick) {
        if (lost) return
        change(next)
        select(tick)
        stopPreview()
        el("which").textContent = next === "watch" ? sourceName() : retryName()
        el("switchLane").textContent = "View "+(next === "watch" ? retryName() : sourceName()).toLowerCase()
        el("seek").setAttribute("aria-label","Shared boundary")
        el("switchLane").hidden = false
        el("take").hidden = true
        el("seek").max = until
        render()
        el("switchLane").focus()
    }
    function select(tick) {
        if (!(mode === "watch" ? viewed().watch(tick) : viewed().scrub(tick))) throw Error("Recording unavailable")
    }
    function stopPreview(finished = false) {
        playing = 0
        if (!finished) audio.stop()
        el("review").textContent = viewed().info.tick === until ? "Replay" : "Play"
    }
    function runPreview(direction) {
        const s = viewed().info
        if (lost) return
        if (direction === 1 && s.tick === until) select(0)
        playing = direction
        startTick = s.tick
        if (direction === 1 && enabled) audio.start(startTick)
        started = performance.now()
        el("review").textContent = "Pause"
    }
    function preview(next) {
        if (lost) return
        previous = mode
        change(next)
        const original = mode === "watch"
        until = original ? s.original : s.end
        el("which").textContent = original ? "Original" : "« Rewind"
        el("seek").max = until
        el("seek").setAttribute("aria-label","Replay tick")
        el("switchLane").hidden = true
        el("take").hidden = original
        select(original ? 0 : until)
        if (original) runPreview(1)
        else if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
            select(Math.max(0,until-180))
            stopPreview()
        } else runPreview(-1)
        render()
    }
    function advancePreview() {
        const s = viewed().info
        const ticks = Math.floor((performance.now()-started)*.06)
        if (playing < 0) {
            const target = Math.max(0,until-180)
            select(Math.max(target,startTick-3*ticks))
            if (s.tick === target) stopPreview()
        } else {
            const end = Math.min(until,startTick+ticks,s.tick+8)
            while (s.tick < end) {
                select(s.tick+1)
                if (s.cues) audio.play(s.tick,s.cues,viewed())
            }
            if (s.tick === until) stopPreview(true)
        }
    }
    function back() {
        stopPreview()
        viewed().watch(-1)
        if (inspecting) {
            change("changes")
            render()
            inspecting.focus()
            inspecting = null
        } else panel(previous)
    }
    function take() {
        const tick = s.tick
        if (s.finished || lost || inspecting || trial) return
        stopPreview()
        game.watch(-1)
        if (!game.branch(tick)) { select(tick); render(); return }
        input.reset()
        weapon = s.weapon
        tuning()
        play()
    }
    function update() {
        if (lost) return
        if (mode === "play") {
            if (input.pump(performance.now())) {
                if (s.finished) panel("end")
                else render()
            }
        } else if ((mode === "watch" || mode === "scrub") && playing) {
            advancePreview()
            render()
        }
    }
    function loop() {
        try { update() }
        catch (error) { audio.stop(); showFailure(error); return }
        requestAnimationFrame(loop)
    }
    el("testRule").onclick = editRule
    el("ruleBack").onclick = closeEditor
    source.onchange = tick.oninput = refreshRule
    field.onchange = () => {
        value.value = field.value === "0" ? 1000 : 10
        refreshRule()
    }
    // Embedded games can run scripts but cannot submit a form.
    el("runTest").onclick = testRule
    tick.onkeydown = value.onkeydown = event => {
        if (event.key !== "Enter" || event.isComposing || event.repeat) return
        event.preventDefault()
        testRule()
    }
    el("compare").onclick = compareRuns
    el("dismiss").onclick = closeChanges
    el("switchLane").onclick = () => inspect(mode === "watch" ? "scrub" : "watch",viewed().info.tick)
    el("recordings").onclick = files
    el("saveRun").onclick = el("saveTrial").onclick = saveRun
    el("openRun").onclick = el("chooseRun").onclick = openRun
    el("replaceRun").onclick = () => restoreRun(candidate)
    el("fileBack").onclick = closeFiles
    window.addEventListener("pagehide",clearRequest)
    el("start").onclick = play
    el("pause").onclick = pause
    el("resume").onclick = cancel
    el("restart").onclick = () => {
        if (mode === "confirm") newRun()
        else { previous = mode; panel("confirm") }
    }
    el("guide").onclick = el("help").onclick = help
    el("close").onclick = closeHelp
    el("speed").oninput = el("damage").oninput = labels
    el("audio").onclick = () => {
        enabled = !enabled
        if (!enabled) audio.stop()
        el("audio").setAttribute("aria-pressed",String(enabled))
        el("audio").lastElementChild.textContent = enabled ? "Sound on" : "Sound off"
    }
    el("rewind").onclick = () => preview("scrub")
    el("watch").onclick = () => preview("watch")
    el("seek").oninput = () => {
        select(Number(el("seek").value))
        stopPreview()
        render()
    }
    el("review").onclick = () => {
        if (playing) stopPreview()
        else runPreview(1)
        render()
    }
    el("take").onclick = take
    el("back").onclick = back

    // Browser event handlers only sample device state. The simulator owns
    // movement, cooldown, aim bounds, contact resolution and replay.
    const keys = ["KeyW","KeyS","KeyA","KeyD","KeyF","Space","ArrowUp","ArrowDown","ArrowLeft","ArrowRight"]
    window.addEventListener("keydown",e => {
        if (e.altKey || e.ctrlKey || e.metaKey || e.repeat) return
        // A pointer lock loss can already have paused this run on Escape.
        if (e.code === "Escape" && mode === "pause") return
        if (e.code === "Escape" || (e.code === "KeyP" && (mode === "play" || mode === "pause"))) {
            cancel()
            return
        }
        if (mode !== "play") return
        if (/^Digit[123]$/.test(e.code)) choose(Number(e.code.at(-1))-1)
        if (!keys.includes(e.code)) return
        e.preventDefault()
        down.add(e.code)
        send(heldControls())
    })
    window.addEventListener("keyup",e => {
        if (down.delete(e.code)) send(heldControls())
    })
    canvas.addEventListener("wheel",e => {
        if (mode !== "play" || !e.deltaY) return
        e.preventDefault()
        choose(weapon+Math.sign(e.deltaY))
    },{passive:false})
    document.addEventListener("pointerlockchange",() => {
        if (document.pointerLockElement !== canvas) pause()
        else if (mode !== "play") document.exitPointerLock()
    })
    window.addEventListener("blur",pause)
    document.addEventListener("visibilitychange",() => {
        if (!document.hidden) return
        pause()
        if (mode === "watch" || mode === "scrub") stopPreview()
    })
    document.addEventListener("pointerdown",e => {
        if (e.pointerType !== "touch") return
        touch = true
        if (mode === "play") el("touch").hidden = false
    },true)
    let x, y
    canvas.onpointerdown = e => {
        if (mode !== "play" || e.button !== 0 || aimFinger !== null) return
        aimFinger = e.pointerId
        if (document.pointerLockElement !== canvas) canvas.setPointerCapture(aimFinger)
        x = e.clientX
        y = e.clientY
        if (e.pointerType !== "touch") { trigger = true; send(heldControls()) }
    }
    canvas.onpointermove = e => {
        if (mode !== "play") return
        if (document.pointerLockElement === canvas && e.pointerType === "mouse") {
            send({turn:e.movementX*22,look:e.movementY*22})
        } else if (aimFinger === e.pointerId) {
            const scale = e.pointerType === "touch" ? 48 : 32
            send({turn:(e.clientX-x)*scale,look:(e.clientY-y)*scale})
            x = e.clientX
            y = e.clientY
        }
    }
    function moveStick(e) {
        const box = el("stick").getBoundingClientRect()
        const dx = 2*(e.clientX-box.left)/box.width-1
        const dy = 2*(e.clientY-box.top)/box.height-1
        const m = Math.max(1,Math.hypot(dx,dy))
        el("stick").firstElementChild.style.transform = "translate("+dx*45/m+"%,"+dy*45/m+"%)"
        stick = (dx < -.32 ? 4 : dx > .32 ? 8 : 0) | (dy < -.32 ? 1 : dy > .32 ? 2 : 0)
        send(heldControls())
    }
    el("stick").onpointerdown = e => {
        if (stickFinger !== null) return
        stickFinger = e.pointerId
        e.currentTarget.setPointerCapture(e.pointerId)
        moveStick(e)
    }
    el("stick").onpointermove = e => { if (stickFinger === e.pointerId) moveStick(e) }
    for (const [name,bit] of [["trigger",32],["hop",16]]) {
        el(name).onpointerdown = e => {
            e.currentTarget.setPointerCapture(e.pointerId)
            fingers.set(e.pointerId,bit)
            send(heldControls())
        }
    }
    el("cycle").onclick = () => choose(weapon+1)
    function release(e) {
        if (e.pointerId === aimFinger) {
            aimFinger = null
            trigger = false
        } else if (e.pointerId === stickFinger) {
            stickFinger = null
            stick = 0
            el("stick").firstElementChild.style.transform = ""
        } else if (!fingers.delete(e.pointerId)) return
        send(heldControls())
    }
    for (const type of ["pointerup","pointercancel","lostpointercapture"]) window.addEventListener(type,release)
    window.addEventListener("resize",render)
    function disableTransport(disabled) {
        for (const button of el("events").children) button.disabled = disabled
        for (const id of ["testRule","runTest","saveTrial","compare","switchLane","start","resume","restart","rewind","watch","seek","review","openRun","recordings","saveRun","chooseRun","replaceRun"]) {
            el(id).disabled = disabled
        }
    }
    canvas.addEventListener("webglcontextlost",e => {
        e.preventDefault()
        lost = true
        clearRequest()
        if (mode === "files") filePanel()
        pause()
        stopPreview()
        disableTransport(true)
        el("take").disabled = true
        el("status").hidden = false
        el("status").textContent = "Graphics interrupted. Waiting for the device…"
    })
    canvas.addEventListener("webglcontextrestored",() => {
        try {
            renderer = createRushRenderer(canvas,assets,game)
            lost = false
            el("status").hidden = true
            render()
            disableTransport(false)
        } catch (error) {
            lost = true
            showFailure(error)
        }
    })
    clearDevices()
    change("title")
    tuning()
    render()
    el("status").hidden = true
    el("start").disabled = false
    requestAnimationFrame(loop)
}
