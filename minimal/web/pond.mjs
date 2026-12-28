const byId = id => document.getElementById(id)
const keys = new Map([
    ["ArrowLeft", 80], ["ArrowRight", 79], ["ArrowUp", 82], ["ArrowDown", 81],
    ["KeyA", 4], ["KeyD", 7], ["KeyW", 26], ["KeyS", 22]
])

function playPond(game) {
    const canvas = document.querySelector(".pond canvas")
    canvas.width = game.width
    canvas.height = game.height
    const ctx = canvas.getContext("2d", {alpha: false})
    const meter = byId("lamps"), lamps = [...meter.children]
    const customCount = game.lampCount !== lamps.length
    if (customCount) canvas.setAttribute("aria-label", "Steer the spirit to light every lantern.")
    const hold = byId("hold"), veil = byId("veil"), pad = byId("pad")
    const stick = pad.querySelector("span")
    const frames = createFrameLoop(frame, pause, 1)
    let state = game.state(), contact = null
    let paintFailed = false

    function draw() {
        try {
            ctx.putImageData(new ImageData(game.pixels(), game.width, game.height), 0, 0)
            paintFailed = false
            return true
        } catch {
            // Keep the actual flight available for saving or discarding.
            // Hide any pixels left over from a different flight.
            paintFailed = true
            if (state.focused && !state.won) pause()
            else { frames.stop(); clear(); controls() }
            return false
        }
    }
    function controls() {
        const paused = !state.focused
        const trial = game.inTrial()
        byId("runs").querySelector("span").textContent = trial ? "Trial" : "Runs"
        byId("runs").title = trial ? "Save, keep or discard this trial" : "Save or compare a flight"
        byId("restart").disabled = trial
        const lit = litLamps(state.lit, game.lampCount)
        if (customCount) meter.textContent = lit.length + " / " + game.lampCount
        else lamps.forEach((lamp, i) => lamp.classList.toggle("lit", lit.includes(i + 1)))
        const remaining = game.lampCount - lit.length
        byId("status").textContent = paintFailed ? "Could not draw the pond" :
            state.won ? (customCount ? "All lanterns lit!" : "All three lanterns lit!") :
            paused ? (trial ? "Trial paused" : "Flight paused") :
            customCount ? (remaining === 1 ? "One lantern left" : remaining + " lanterns left") :
            ["", "One lantern left", "Two lanterns left", "Light the three lanterns"][remaining]
        canvas.style.visibility = paintFailed ? "hidden" : ""
        byId("resume").textContent = paintFailed ? "Retry drawing" : "Resume"
        veil.hidden = !paused && !paintFailed
        hold.disabled = state.won || paintFailed
        pad.inert = paused || state.won || paintFailed
        hold.setAttribute("aria-label", paused ? "Resume" : "Pause")
        hold.title = (paused ? "Resume" : "Pause") + " (P)"
        hold.querySelector("use").setAttribute("href", paused ? "#play" : "#pause")
    }

    // Keyboard and pointer can share one direction. Releasing one source
    // must leave the other held. Blood retains taps between simulation ticks.
    const keyboard = new Set(), pointer = new Set()
    function change(source, other, scan, down) {
        if (source.has(scan) === down) return
        if (down) source.add(scan)
        else source.delete(scan)
        if (!other.has(scan)) game.event(down ? scan : -scan)
    }
    function steer(x, y) {
        change(pointer, keyboard, 80, x < -4)
        change(pointer, keyboard, 79, x > 4)
        change(pointer, keyboard, 82, y < -4)
        change(pointer, keyboard, 81, y > 4)
    }
    function centrePad() {
        stick.style.transform = ""
        for (const b of pad.querySelectorAll("button")) b.classList.remove("active")
    }
    function clear() {
        keyboard.clear()
        pointer.clear()
        contact = null
        centrePad()
    }
    function frame(elapsed) {
        game.advance(elapsed)
        const previous = state
        state = game.state()
        if (state.tick !== previous.tick && !draw()) return
        if (state.lit !== previous.lit) controls()
        if (state.won) { frames.stop(); clear() }
    }
    function pause() {
        if (state.won || !state.focused) return
        frames.stop()
        clear()
        game.event(513)
        state = game.state()
        controls()
    }
    function resume(restart = false) {
        if (document.hidden || (state.won && !restart) || (restart && game.inTrial())) return
        frames.stop()
        clear()
        if (!state.focused) game.event(512)
        if (restart) game.event(21)
        state = game.state()
        if (!draw()) return
        controls()
        frames.start()
    }
    hold.onclick = () => state.focused ? pause() : resume()
    byId("resume").onclick = () => paintFailed ? refresh() : resume()
    byId("restart").onclick = () => resume(true)
    function refresh() {
        clear()
        state = game.state()
        if (draw()) controls()
        byId(state.won && !paintFailed ? "runs" : "resume").focus()
    }
    setupRuns(game, pause, refresh)
    document.addEventListener("keydown", e => {
        if (byId("recorder").open) return
        if (e.metaKey || e.ctrlKey || e.altKey || e.isComposing) return
        if (e.repeat) {
            if (keys.has(e.code)) e.preventDefault()
            return
        }
        if (e.code === "KeyR") resume(true)
        else if (e.code === "KeyP" || e.code === "Escape") hold.click()
        else if (keys.has(e.code) && state.focused && !state.won)
            change(keyboard, pointer, keys.get(e.code), true)
        else return
        e.preventDefault()
    })
    document.addEventListener("keyup", e => {
        if (keys.has(e.code)) change(keyboard, pointer, keys.get(e.code), false)
    })

    function aim(e) {
        const rect = e.currentTarget.getBoundingClientRect()
        const x = (e.clientX - rect.left) / rect.width
        const y = (e.clientY - rect.top) / rect.height
        if (e.currentTarget === canvas) {
            const pixel = (v, size) => Math.max(0, Math.min(size - 1, Math.floor(v * size)))
            game.aim(pixel(x, canvas.width), pixel(y, canvas.height))
            return
        }
        const length = Math.max(.18, Math.hypot(x - .5, y - .5))
        const dx = 10 * (x - .5) / length, dy = 10 * (y - .5) / length
        stick.style.transform = `translate(${dx * 6}%, ${dy * 6}%)`
        steer(dx, dy)
        for (const b of pad.querySelectorAll("button")) b.classList.toggle("active", pointer.has(+b.dataset.scan))
    }
    for (const surface of [canvas, pad]) {
        surface.onpointerdown = e => {
            if (e.button !== 0 || contact !== null || !state.focused || state.won) return
            surface.setPointerCapture(e.pointerId)
            contact = e.pointerId
            aim(e)
        }
        surface.onpointermove = e => { if (e.pointerId === contact) aim(e) }
        surface.onpointercancel = surface.onpointerup = surface.onlostpointercapture = e => {
            if (e.pointerId !== contact) return
            contact = null
            if (surface === canvas) game.release()
            else { steer(0, 0); centrePad() }
        }
        surface.oncontextmenu = e => e.preventDefault()
    }
    for (const button of pad.querySelectorAll("button")) {
        button.onclick = e => {
            if (e.detail || !state.focused || state.won) return
            const scan = +button.dataset.scan
            if (!keyboard.has(scan) && !pointer.has(scan)) { game.event(scan); game.event(-scan) }
        }
    }

    draw()
    controls()
    document.querySelector("main").hidden = false
    byId("message").hidden = true
    // The tab can lose focus before Wasm finishes loading and installs the listeners.
    if (document.hidden || !document.hasFocus()) pause()
    else if (!paintFailed) frames.start()
}

try {
    const bytes = Uint8Array.from(atob(byId("module").textContent), c => c.charCodeAt(0))
    playPond(await createMote(bytes))
} catch {
    byId("message").textContent = "Mote could not start. Open a fresh copy in a WebAssembly browser."
}
