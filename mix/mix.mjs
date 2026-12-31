const el = id => document.getElementById(id)
const storageKey = "framewake.night-ferry.mix.1"
const show = (node, text) => { if (node.textContent !== String(text)) node.textContent = text }
function message(text, failed = false) {
    const node = el("notice")
    node.hidden = !text
    node.classList.toggle("bad", failed)
    show(node, text)
}
function warn(error) { message(error.message || "Cannot play this source.", true) }
function range(input, value) {
    input.value = value
    const position = (input.valueAsNumber - Number(input.min)) / (Number(input.max) - Number(input.min))
    input.style.setProperty("--value", (100*position)+"%")
}
function paint(state) {
    const {at, running, starting, silent, length, trial} = state
    const playing = running || starting
    const finished = at === length && !state.tail
    show(el("play").querySelector("span"), playing ? "Pause" : finished ? "Replay" : "Play")
    el("playIcon").setAttribute("d", playing ? "M3 2H8V18H3ZM12 2H17V18H12Z" : "M4 2 18 10 4 18Z")
    const label = starting ? "Preparing" : running ? silent ? "Silent" : "Playing" :
        finished ? "Finished" : at ? "Paused" : "Ready"
    show(el("transport"), (trial ? "Trial · " : "") + label)
    el("silent").checked = silent
    show(el("branch"), trial ? "Discard trial" : "Try without radio")
    el("branch").classList.toggle("active", trial)
    el("branch").disabled = !trial && !state.calls
    show(el("elapsed"), (at/48000).toFixed(2))
    const tick = Math.floor(at/800)
    range(el("position"), tick*800)
    el("position").setAttribute("aria-valuetext", "Tick " + tick + " of 960")
    for (const [name, value] of Object.entries({tick, starts:state.starts, queued:state.queued,
        underruns:state.underruns, missing:state.missing, muted:state.silentFrames, late:state.late}))
        show(el(name), value)
    el("left").value = running ? state.left : 0
    el("right").value = running ? state.right : 0
    el("port").classList.toggle("active", state.west)
    el("starboard").classList.toggle("active", state.east)
}

async function start() {
    const wasm = Uint8Array.from(atob(el("module").textContent), c => c.charCodeAt(0))
    const open = await createMix(wasm)
    let session = await open(), track, voice, operation = 0
    const initial = session.settings()
    const player = transport(session, paint, warn, () =>
        message("Audio output unavailable. Continuing silently. Clear Silent playback to retry.", true))
    const controls = []
    function sliders() {
        const mix = JSON.parse(session.settings())
        for (const control of controls) {
            const strip = mix[control.bus]
            control.mute.setAttribute("aria-pressed", String(strip.mute))
            show(control.mute, strip.mute ? "Unmute" : "Mute")
            for (const [key, input, value] of control.inputs) {
                range(input, strip[key])
                show(value, strip[key]+"%")
            }
        }
        range(el("duck"), mix.duck)
        show(el("duckValue"), mix.duck+"%")
    }
    function apply(text, fade) {
        if (!session.adjust(text, fade)) throw new Error("Invalid mix. The previous settings are unchanged.")
        sliders()
    }
    function edit(operationOnMix) {
        ++operation
        const mix = JSON.parse(session.settings())
        operationOnMix(mix)
        apply(JSON.stringify(mix), el("fade").valueAsNumber*48)
        message("")
    }
    for (const [bus, title] of [["music","Music"],["voice","Voice"],["effects","Effects"]]) {
        const strip = el("channel").content.firstElementChild.cloneNode(true)
        strip.dataset.bus = bus
        strip.querySelector("h3").textContent = title
        const mute = strip.querySelector("button")
        mute.id = bus + "Mute"
        mute.setAttribute("aria-label", "Mute "+bus)
        mute.onclick = () => edit(mix => { mix[bus].mute = !mix[bus].mute })
        const inputs = Array.from(strip.querySelectorAll("input"), (input, i) => {
            input.id = bus + (i ? "Filter" : "Volume")
            input.setAttribute("aria-label", title + (i ? " low-pass" : " volume"))
            const key = i ? "low_pass" : "level"
            input.oninput = () => edit(mix => { mix[bus][key] = input.valueAsNumber })
            return [key,input,input.previousElementSibling]
        })
        controls.push({bus,mute,inputs})
        el("buses").append(strip)
    }
    el("duck").oninput = event => edit(mix => { mix.duck = event.target.valueAsNumber })
    function fadeTime() {
        const input = el("fade")
        range(input, input.value)
        show(el("fadeValue"), input.value+" ms")
    }
    el("fade").oninput = fadeTime
    fadeTime()
    function move() {
        const x = el("x").valueAsNumber, y = el("y").valueAsNumber
        session.listen(x,y)
        range(el("x"),x)
        range(el("y"),y)
        show(el("xValue"),x)
        show(el("yValue"),y)
        el("boat").setAttribute("transform","translate("+(330+x*2.7)+" "+(216+y*0.43)+")")
    }
    el("x").oninput = el("y").oninput = move
    el("centre").onclick = () => { el("x").value = el("y").value = 0; move() }
    el("play").onclick = () => {
        const {running,starting} = player.state()
        if (running || starting) player.pause()
        else player.play()
    }
    el("rewind").onclick = () => player.seek(0)
    el("silent").onchange = () => { message(""); player.setSilent(el("silent").checked) }
    el("position").oninput = () => { message(""); player.seek(el("position").valueAsNumber) }
    el("branch").onclick = () => {
        message("")
        const discard = session.state().trial
        if (!(discard ? session.discard() : session.trial()))
            return message("Cannot change the trial at this point.", true)
        player.show()
        show(el("help"), discard ? "Original restored at the current sample. Earlier sounds stay in the past." :
            "Radio trial active. Upcoming calls are off. Calls already playing can finish.")
    }
    el("reset").onclick = () => {
        ++operation
        apply(initial, el("fade").valueAsNumber*48)
        message("Default mix restored. Save here to keep it.")
    }
    el("save").onclick = () => {
        ++operation
        try {
            localStorage.setItem(storageKey, session.settings())
            message("Mix saved. This browser will use it next time.")
        } catch { message("Browser storage unavailable. Download the mix to keep it.", true) }
    }
    el("download").onclick = () => {
        const link = document.createElement("a")
        link.href = URL.createObjectURL(new Blob([session.settings()+"\n"], {type:"application/json"}))
        link.download = "night-ferry.mix.json"
        link.click()
        setTimeout(() => URL.revokeObjectURL(link.href),5000)
    }
    async function changeSources(music, call, serial) {
        const next = await open(music,call)
        if (serial !== operation) { next.close(); return }
        if (!next.adjust(session.settings())) { next.close(); throw new Error("Cannot copy the current mix.") }
        player.replace(next)
        session = next
        track = music
        voice = call
        move()
        show(el("musicName"), track?.name ?? "Night ferry · Loop after intro")
        show(el("voiceName"), voice?.name ?? "Harbour radio · Synthesised")
        show(el("help"), "The trial skips future radio calls. Discard it to rejoin the original at the current sample.")
        message("Preview ready at the start. Your mix is unchanged.")
    }
    function browse(kind) {
        const serial = ++operation
        const chooser = el("choose")
        chooser.accept = kind === "mix" ? ".json,application/json" : ".wav,audio/wav"
        chooser.value = ""
        chooser.onchange = async () => {
            const file = chooser.files[0]
            if (!file || operation !== serial) return
            try {
                if (kind === "mix") {
                    if (!file.size || file.size > 1024) throw new Error("Choose a mix up to 1 KiB.")
                    const text = new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer())
                    if (operation !== serial) return
                    apply(text,el("fade").valueAsNumber*48)
                    message("Mix opened. Save here to keep it in this browser.")
                } else await changeSources(kind === "track" ? file : track, kind === "voice" ? file : voice, serial)
            } catch (error) { if (operation === serial) warn(error) }
        }
        chooser.click()
    }
    el("open").onclick = () => browse("mix")
    el("musicFile").onclick = () => browse("track")
    el("voiceFile").onclick = () => browse("voice")
    el("demo").onclick = () => {
        const serial = ++operation
        changeSources(null,null,serial).catch(error => { if (operation === serial) warn(error) })
    }
    try {
        const saved = localStorage.getItem(storageKey)
        if (saved !== null) {
            if (session.adjust(saved)) show(el("storageInfo"), "Opened the mix saved in this browser.")
            else message("Cannot read the saved mix. Using defaults.", true)
        }
    } catch { show(el("storageInfo"), "Local storage unavailable. Download your settings to keep them.") }
    document.addEventListener("visibilitychange", () => { if (document.hidden) player.pause() })
    addEventListener("pagehide", event => {
        ++operation
        if (event.persisted) player.pause()
        else player.close()
    })
    sliders()
    move()
    player.show()
    el("boot").hidden = true
    document.querySelector("main").hidden = false
}

start().catch(() => { el("boot").textContent = "Cannot start the mixer. Reopen the offline page in a browser with WebAssembly." })
