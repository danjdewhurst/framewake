// The build inlines engine.mjs in this module. Only the Blood session can
// edit a flight. The browser owns the controls, clock samples and devices.
const el = id => document.getElementById(id)
const main = document.querySelector("main")
const message = el("message")
let timer

function warn(text) {
    clearTimeout(timer)
    message.textContent = text
    message.hidden = false
    timer = setTimeout(() => { message.hidden = true }, 4800)
}

function audioOutput(game) {
    let context, clips, enabled = false
    const voices = new Set()
    const toggle = el("audio")
    function quiet() {
        for (const voice of voices) voice.stop()
        voices.clear()
    }
    toggle.onclick = async () => {
        toggle.disabled = true
        try {
            if (enabled) {
                enabled = false
                quiet()
            } else {
                context ??= new AudioContext()
                clips ??= [0, 1, 2].map(i => {
                    const pcm = game.sound(i)
                    const clip = context.createBuffer(1, pcm.length, SAMPLE_RATE)
                    clip.copyToChannel(pcm, 0)
                    return clip
                })
                await context.resume()
                enabled = context.state === "running"
                if (!enabled) warn("Sound is unavailable. You can still play.")
            }
        } catch { warn("Sound is unavailable. You can still play.") }
        toggle.setAttribute("aria-pressed", enabled)
        toggle.querySelector("use").setAttribute("href", enabled ? "#speaker" : "#mute")
        toggle.title = enabled ? "Mute sound" : "Enable sound"
        toggle.disabled = false
    }
    function play(index) {
        if (!enabled || context.state !== "running") return
        const voice = context.createBufferSource()
        voice.buffer = clips[index]
        voice.connect(context.destination)
        voice.onended = () => voices.delete(voice)
        voices.add(voice)
        voice.start()
    }
    return {quiet, play}
}

function player(game) {
    const context = el("sky").getContext("2d", {alpha: false})
    const image = context.createImageData(WIDTH, HEIGHT)
    const sound = audioOutput(game)
    const held = new Map()
    const primary = el("primary"), watch = el("watch"), cursor = el("cursor")
    const guide = el("guide"), confirm = el("confirm")
    let state = game.state(), mode = "ready", boxes = false
    let last, request, clockSource, pressed = 0
    const running = () => mode === "live" || mode === "watch"

    function draw() {
        game.paint(mode === "paused", image.data, boxes, mode === "watch")
        context.putImageData(image, 0, 0)
    }

    function controls() {
        const ready = mode === "ready", paused = mode === "paused"
        const ended = state.status !== "playing"
        const future = state.tick < state.end
        primary.querySelector("span").textContent = ready ? "Play" : running() ? "Pause" :
            ended ? "Rewind" : future ? "Fly" : "Resume"
        primary.querySelector("use").setAttribute("href", running() ? "#pause" : ended ? "#rewind" : "#play")
        watch.hidden = running() || (!ready && !state.end)
        watch.querySelector("span").textContent = ready ? "Watch demo" : future ? "Watch" : "Replay"
        el("goal").hidden = !ready
        el("steer").hidden = mode !== "live"
        el("watching").hidden = mode !== "watch"
        el("rew").hidden = ready || ended
        el("swap").hidden = !paused || !state.spare
        el("tools").hidden = !paused
        el("boxes").setAttribute("aria-pressed", boxes)
        el("timeline").hidden = !paused
        el("save").disabled = ready
        el("back").disabled = !state.tick
        el("next").disabled = !future
        cursor.disabled = !state.end
        cursor.max = state.end
        cursor.value = state.tick
        el("time").textContent = "Tick " + state.tick + " / " + state.end
        el("status").textContent = [ended ? state.status : mode, "tick " + state.tick,
            state.score + (state.score === 1 ? " light" : " lights"), state.spare ? "two flights" : ""].join(" ")
        el("hint").textContent = mode === "watch" ? "Pause to inspect a tick or take control." :
            running() || ready ? (matchMedia("(pointer: coarse)").matches ?
                "Hold Up or Down to steer. Release to fly level." : "Steer with ↑ and ↓ or W and S. Press P to pause.") :
            state.spare ? "Swap flights to compare. Save each one separately." :
            ended ? "Drag the timeline to try a different route." :
            future ? "Watch the recorded flight or fly from here to try a change." :
            "Step back with ← or rewind one second with Z."
        draw()
    }

    function mark() {
        let mask = 0
        for (const value of held.values()) mask |= value
        el("climb").classList.toggle("held", !!(mask & 1))
        el("dive").classList.toggle("held", !!(mask & 2))
    }
    function steer(id, mask) {
        if (!mask) {
            if (held.delete(id)) mark()
        } else if (mode === "live") {
            held.set(id, mask)
            pressed |= mask
            mark()
        }
    }
    function stop() {
        cancelAnimationFrame(request)
        held.clear()
        pressed = 0
        mark()
        last = undefined
        mode = "paused"
    }
    function pause() {
        if (!running()) return
        stop()
        sound.quiet()
        controls()
    }
    function edit(change) {
        // The Blood operation validates its candidate before replacement.
        // If loading throws, keep the current browser mode and controls too.
        if (!change()) {
            warn("Cannot make that change.")
            return false
        }
        stop()
        sound.quiet()
        message.hidden = true
        clockSource = undefined
        state = game.state()
        controls()
        return true
    }
    function seek(tick) { edit(() => game.seek(Math.max(0, tick))) }
    function frame(timestamp) {
        if (!running()) return
        // Subtract rounded timestamps. Framewake keeps whole tick debt and
        // fractions between frames, including across a pause without edits.
        const now = Math.max(last ?? 0, Math.round(timestamp * 1e6))
        const count = game.ticks(now - (last ?? now))
        last = now
        for (let i = 0; i < count; ++i) {
            let mask = pressed
            for (const value of held.values()) mask |= value
            pressed = 0
            if (!(mode === "watch" ? game.replayOne() : game.step(mask & 1, mask & 2))) {
                pause()
                warn("Flight stopped. Save the recording before restarting.")
                return
            }
            const score = state.score
            state = game.state()
            if (state.score > score) sound.play(0)
            if (state.status !== "playing") sound.play(state.status === "won" ? 2 : 1)
            if (state.status !== "playing" || (mode === "watch" && state.tick === state.end)) {
                stop()
                controls()
                return
            }
        }
        if (count) draw()
        request = requestAnimationFrame(frame)
    }
    function run(next) {
        if (document.hidden) return
        message.hidden = true
        // Retain debt only when continuing the same source of controls.
        // A slow replay frame must never drive the first live inputs.
        if (clockSource !== next) game.resetClock()
        clockSource = next
        mode = next
        controls()
        request = requestAnimationFrame(frame)
    }

    function ask(title, warning, action, apply) {
        el("confirmTitle").textContent = title
        el("warning").textContent = warning
        el("replace").textContent = action
        el("replace").onclick = () => {
            confirm.close()
            apply()
        }
        confirm.showModal()
    }
    el("cancel").onclick = () => confirm.close()
    primary.onclick = () => {
        if (running()) return pause()
        if (state.status !== "playing") return seek(state.tick - 60)
        if (state.spare && state.tick < state.end) {
            ask("Fly from this tick?", "Both slots are full. Changing an input will replace the rest of this flight. The other flight stays available. Cancel to save first.",
                "Fly", () => run("live"))
        } else run("live")
    }
    watch.onclick = () => {
        if (mode === "ready" && !game.demo()) return warn("This course has no complete demo.")
        state = game.state()
        if (state.tick === state.end) seek(0)
        if (state.tick < state.end) run("watch")
    }
    el("rew").onclick = () => seek(state.tick - 60)
    el("back").onclick = () => seek(state.tick - 1)
    el("next").onclick = () => edit(() => game.replayOne())
    el("swap").onclick = () => edit(() => game.swap())
    el("boxes").onclick = () => {
        boxes = !boxes
        controls()
    }
    cursor.oninput = () => seek(cursor.valueAsNumber)
    el("help").onclick = () => {
        pause()
        guide.showModal()
    }
    el("closeGuide").onclick = () => guide.close()

    function replace(bytes) {
        pause()
        function apply() {
            if (bytes) {
                try { edit(() => game.open(bytes)) }
                catch { warn("Invalid Firefly flight. Your flights are unchanged.") }
            } else if (edit(() => game.restart())) run("live")
        }
        if (!state.end && !state.spare) return apply()
        ask(bytes ? "Open this flight?" : "Start a new flight?",
            state.spare ? "This will replace both flights." : "This will replace the current flight.",
            bytes ? "Open" : "Restart", apply)
    }
    el("again").onclick = () => replace()
    el("open").onclick = () => {
        pause()
        el("file").click()
    }
    el("file").onchange = async event => {
        const file = event.target.files[0]
        event.target.value = ""
        if (!file) return
        pause()
        if (!file.size || file.size > MAX_BYTES) return warn("Choose a flight from 1 to 65,536 bytes.")
        main.inert = true
        try { replace(new Uint8Array(await file.arrayBuffer())) }
        catch { warn("Unable to open this file.") }
        finally { main.inert = false }
    }
    el("save").onclick = () => {
        pause()
        const link = document.createElement("a")
        link.href = URL.createObjectURL(new Blob([game.save()], {type: "application/json"}))
        link.download = "firefly-" + state.end + ".json"
        link.click()
        setTimeout(() => URL.revokeObjectURL(link.href), 30000)
    }

    const directions = {ArrowUp: 1, KeyW: 1, ArrowDown: 2, KeyS: 2}
    window.addEventListener("keydown", event => {
        if (event.ctrlKey || event.metaKey || event.altKey || event.isComposing ||
            guide.open || confirm.open || main.inert || document.hidden) return
        const key = event.code
        if (event.target === cursor && key.startsWith("Arrow")) return
        if (directions[key]) {
            event.preventDefault()
            if (!event.repeat) steer(key, directions[key])
        } else if (["KeyP", "KeyR", "KeyH", "KeyX", "KeyZ", "ArrowLeft", "ArrowRight"].includes(key)) {
            event.preventDefault()
            if (event.repeat && !key.startsWith("Arrow")) return
            if (key === "KeyP") primary.click()
            if (key === "KeyR") replace()
            if (key === "KeyH") el("boxes").click()
            if (key === "KeyX" && state.spare) el("swap").click()
            if (key === "KeyZ" && mode !== "ready") seek(state.tick - 60)
            if (key === "ArrowLeft" && mode !== "ready") seek(state.tick - 1)
            if (key === "ArrowRight" && mode !== "ready") {
                if (state.tick < state.end) edit(() => game.replayOne())
                else pause()
            }
        }
    })
    window.addEventListener("keyup", event => steer(event.code, 0))
    for (const [button, mask] of [[el("climb"), 1], [el("dive"), 2]]) {
        button.onpointerdown = event => {
            if (event.button !== 0) return
            button.setPointerCapture(event.pointerId)
            steer(event.pointerId, mask)
        }
        button.onpointerup = button.onpointercancel = button.onlostpointercapture =
            event => steer(event.pointerId, 0)
        button.onclick = event => {
            if (!event.detail && mode === "live") pressed |= mask
        }
    }
    window.addEventListener("blur", pause)
    document.addEventListener("visibilitychange", () => { if (document.hidden) pause() })
    controls()
    main.hidden = false
    message.hidden = true
}

try {
    player(await createGame(Uint8Array.from(atob(el("module").textContent), ch => ch.charCodeAt(0))))
} catch {
    message.textContent = "Cannot start Firefly. Open a complete copy in a WebAssembly browser."
}
