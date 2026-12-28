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
    const sound = createEffects(game, 3, SAMPLE_RATE)
    const toggle = el("audio")
    toggle.onclick = async () => {
        let enabled = false
        try {
            enabled = await sound.toggle()
            if (enabled === undefined) return
        } catch { warn("Sound is unavailable. You can still play.") }
        toggle.setAttribute("aria-pressed", enabled)
        toggle.querySelector("use").setAttribute("href", enabled ? "#speaker" : "#mute")
        toggle.title = enabled ? "Mute sound" : "Enable sound"
    }
    return sound
}

function player(game, wasm) {
    const context = el("sky").getContext("2d", {alpha: false})
    const image = context.createImageData(WIDTH, HEIGHT)
    const sound = audioOutput(game)
    const held = new Map()
    const primary = el("primary"), watch = el("watch"), cursor = el("cursor")
    const guide = el("guide"), confirm = el("confirm")
    const comparison = el("comparison")
    let state = game.state(), mode = "ready", boxes = false
    let last, request, clockSource, pressed = 0
    const running = () => mode === "live" || mode === "watch"

    const inspector = el("inspector"), events = el("events"), filter = el("filter")
    const readout = inspector.querySelector(".event-readout")
    const pauseOn = el("stopOnHit")
    let armed = false

    function inspect() {
        if (inspector.hidden) return
        el("eventNotice").hidden = true
        el("prevEvent").disabled = state.tick <= 1
        el("nextEvent").disabled = state.tick >= state.end
        const report = state.tick ? game.explain(state.tick - 1) : null
        const ready = report?.result === "ready"
        el("eventHelp").hidden = ready
        el("eventDetails").hidden = !ready
        if (ready) describeTick(report)
        else el("eventHelp").textContent = report ? "No complete report for this step." :
            state.end ? "At the start. Choose Next to find the first match." :
            "Choose an event and turn on Auto-pause. Close Events and start a flight to stop on the first match."
    }
    function revealReport() {
        readout.scrollTop = 0
        readout.scrollIntoView({block: "nearest"})
    }
    function showEvents(open, focus = false) {
        inspector.hidden = !open
        main.classList.toggle("inspecting", open)
        events.setAttribute("aria-expanded", open)
        if (open) inspect()
        if (focus) {
            const close = el("closeEvents")
            const target = open && close.offsetWidth ? close : events
            target.focus({preventScroll: true})
            if (open) revealReport()
            else events.scrollIntoView({block: "nearest"})
        }
    }
    function jumpEvent(previous) {
        pause()
        const t = state.tick
        const step = previous ? (t ? game.previousEvent(t - 1, filter.value) : null) : game.nextEvent(t, filter.value)
        if (step?.result === "ready") {
            seek(step.boundary)
            if (inspector.hidden) showEvents(true, true)
            else revealReport()
            return
        }
        if (inspector.hidden) showEvents(true, true)
        const notice = el("eventNotice")
        notice.textContent = step?.result === "overflow" ? "No complete report for this step." :
            previous ? "No earlier match in this flight." : "No later match in this flight."
        notice.hidden = false
        notice.scrollIntoView({block: "nearest"})
    }
    events.onclick = () => {
        pause()
        showEvents(inspector.hidden, true)
    }
    el("closeEvents").onclick = () => showEvents(false, true)
    el("prevEvent").onclick = () => jumpEvent(true)
    el("nextEvent").onclick = () => jumpEvent(false)
    filter.onchange = () => {
        el("eventNotice").hidden = true
        markFilter()
    }
    pauseOn.onclick = () => {
        armed = !armed
        pauseOn.setAttribute("aria-pressed", armed)
        markFilter()
    }
    function markFilter() {
        const label = filter.selectedOptions[0].textContent
        events.classList.toggle("armed", armed)
        events.title = armed ? `Events (E) · Pausing on ${label.toLowerCase()}` : "Flight events (E)"
        events.setAttribute("aria-label", events.title)
    }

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
        inspect()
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
        sound.quiet()
        if (!running()) return
        stop()
        controls()
    }
    function edit(change) {
        if (!change()) {
            warn("Cannot make that change.")
            return false
        }
        refreshFlight()
        return true
    }
    function refreshFlight() {
        stop()
        sound.quiet()
        message.hidden = true
        clockSource = undefined
        state = game.state()
        controls()
    }
    function seek(tick) {
        const at = Math.max(0, tick)
        if (state.tick === at) return pause()
        edit(() => game.seek(at))
    }
    function advance(mask) {
        if (mode === "watch") {
            if (armed) return game.replayWatching(filter.value)
            return game.replayOne() ? "advanced" : "end"
        }
        if (armed) return game.stepWatching(filter.value, mask & 1, mask & 2)
        return game.step(mask & 1, mask & 2) ? "advanced" : "end"
    }
    function frame(timestamp) {
        if (!running()) return
        // Subtract rounded timestamps. Framewake keeps whole tick debt and
        // fractions between frames, including across a pause without edits.
        const now = Math.max(last ?? 0, Math.round(timestamp * 1e6))
        const count = game.ticks(now - (last ?? now))
        last = now
        sound.frame(count)
        for (let i = 0; i < count; ++i) {
            let mask = pressed
            for (const value of held.values()) mask |= value
            pressed = 0
            const result = advance(mask)
            if (result === "end") {
                pause()
                warn("Flight stopped. Save the recording before restarting.")
                return
            }
            const score = state.score
            state = game.state()
            if (result === "hit" || result === "overflow") {
                game.deferTicks(count - i - 1)
                stop()
                sound.quiet()
                controls()
                showEvents(true, true)
                if (result === "overflow") warn("Stopped. No complete event report.")
                return
            }
            const when = sound.tick()
            if (state.score > score) sound.play(0, when)
            if (state.status !== "playing") sound.play(state.status === "won" ? 2 : 1, when)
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
        sound.quiet()
        if (clockSource !== next) game.resetClock()
        clockSource = next
        if (!inspector.hidden) showEvents(false, inspector.contains(document.activeElement))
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
                // Only the engine can reject a replacement. A later display
                // error cannot undo the successful load.
                try { game.open(bytes) }
                catch { return warn("Invalid Firefly flight. Your flights are unchanged.") }
                refreshFlight()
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
    function comparisonFile(bytes) {
        // Larger files can only be comparisons. Look for the marker in
        // smaller files, leaving ordinary flight validation to Blood.
        if (bytes.length > MAX_BYTES) return true
        try { return Object.hasOwn(JSON.parse(new TextDecoder().decode(bytes)), "evidence") }
        catch { return false }
    }
    el("file").onchange = async event => {
        const file = event.target.files[0]
        event.target.value = ""
        if (!file || main.inert || comparison.open || guide.open || confirm.open) return
        pause()
        const sizes = "Choose a flight up to 65,536 bytes or a comparison up to 8 MiB."
        if (!file.size || file.size > EVIDENCE_LIMIT) return warn(sizes)
        main.inert = true
        let bytes, view
        try {
            bytes = new Uint8Array(await file.arrayBuffer())
            if (comparisonFile(bytes)) {
                try { view = await openEvidence(wasm, bytes) }
                catch {
                    return warn("Invalid Firefly comparison. Your flights are unchanged." +
                        (bytes.length > MAX_BYTES ? " Flight files cannot exceed 65,536 bytes." : ""))
                }
            }
        } catch { return warn("Unable to open this file.") }
        finally {
            main.inert = false
            el("open").focus({preventScroll: true})
        }
        if (!view) return replace(bytes)
        message.hidden = true
        try { showComparison(view) }
        catch { warn("Cannot display this comparison. Your flights are unchanged.") }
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
            guide.open || confirm.open || comparison.open || main.inert || document.hidden) return
        const key = event.code
        if (key === "Escape" && !inspector.hidden) {
            event.preventDefault()
            showEvents(false, true)
            return
        }
        if (key === "KeyE" || key === "BracketLeft" || key === "BracketRight") {
            event.preventDefault()
            if (event.repeat) return
            if (key === "KeyE") events.click()
            else jumpEvent(key === "BracketLeft")
            return
        }
        if (event.target === filter || (event.target === cursor && key.startsWith("Arrow"))) return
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
    const wasm = Uint8Array.from(atob(el("module").textContent), ch => ch.charCodeAt(0))
    player(await createGame(wasm), wasm)
} catch {
    message.textContent = "Cannot start Firefly. Open a complete copy in a WebAssembly browser."
}
