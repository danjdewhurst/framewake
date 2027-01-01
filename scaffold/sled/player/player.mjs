// Draws frames and forwards buttons and time. The Blood module owns the
// game, the recording and the clock. This page makes no network requests.
const el = id => document.getElementById(id)
const decoder = new TextDecoder("utf-8", {fatal: true})

function embedded(name) {
    const text = el(name)?.textContent
    if (!text) throw new Error("Missing " + name)
    return Uint8Array.from(atob(text), c => c.charCodeAt(0))
}

async function start() {
    const manifest = embedded("manifest.json")
    const {title, preset, files} = JSON.parse(decoder.decode(manifest))
    async function verified(name) {
        const data = embedded(name), entry = files.find(file => file.name === name)
        const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", data))
        const hex = Array.from(hash, n => n.toString(16).padStart(2, "0")).join("")
        if (entry?.size !== data.length || entry.sha256 !== hex) throw new Error("Damaged " + name)
        return data
    }
    el("credits").textContent = decoder.decode(await verified("NOTICES.txt"))
    const recording = await verified(preset.assets[0] + ".fwrn")
    const {instance: {exports: api}} = await WebAssembly.instantiate(await verified("engine.wasm"))
    api.__wasm_call_ctors()
    // Room for both inputs, a frame of 129,600 pixels or one line of text.
    const size = Math.max(1048576, manifest.length + recording.length), buffer = api.blood_alloc(size, 16) >>> 0
    if (!buffer) throw new Error("Cannot reserve the frame.")
    // Blood can grow its memory. Make a new view for every call.
    const view = (n, at = 0) => new Uint8Array(api.memory.buffer, buffer + at, n)
    const text = n => decoder.decode(view(n))
    const about = JSON.parse(text(api.play_about(buffer, size)))
    view(manifest.length).set(manifest)
    view(recording.length, manifest.length).set(recording)
    const id = api.play_open(buffer, manifest.length, buffer + manifest.length, recording.length)
    if (!id) throw new Error("This build cannot reproduce the packaged recording.")

    const canvas = document.querySelector("canvas"), context = canvas.getContext("2d")
    canvas.width = about.width
    canvas.height = about.height
    canvas.style.setProperty("--ratio", about.width / about.height)
    document.title = el("title").textContent = title
    const command = kind => api.play_command(id, kind)
    const [REWIND, LIVE, RELEASE, TICK] = [0, 1, 2, 3]
    const status = () => JSON.parse(text(api.play_status(id, 0, buffer, size)))
    let state = status(), active, request
    const pads = about.buttons.map((name, i) => {
        const button = document.createElement("button")
        button.textContent = name
        // A key and a finger can hold one button. Release it with the last.
        const holds = new Set()
        function press(source, down) {
            if (down) holds.add(source)
            else if (!holds.delete(source)) return
            api.play_press(id, i, holds.size > 0)
            button.setAttribute("aria-pressed", String(holds.size > 0))
        }
        button.onpointerdown = event => { button.setPointerCapture(event.pointerId); press(event.pointerId, true) }
        button.onpointerup = button.onpointercancel = button.onlostpointercapture = event => press(event.pointerId, false)
        // Assistive software and the Enter key send a click without a pointer.
        button.onclick = event => { if (event.detail === 0) { press("click", true); press("click", false) } }
        el("pad").append(button)
        return {button, holds, press}
    })
    function release() {
        command(RELEASE)
        for (const {button, holds} of pads) {
            holds.clear()
            button.setAttribute("aria-pressed", "false")
        }
    }
    function draw() {
        const pixels = about.width * about.height
        if (!api.play_paint(id, buffer, pixels)) throw new Error("Cannot draw this boundary.")
        context.putImageData(new ImageData(new Uint8ClampedArray(view(pixels * 4)), about.width, about.height), 0, 0)
        state = status()
        el("at").textContent = (state.live ? "Live · " : "Recording · ") + state.boundary + " / " + state.end
        el("play").textContent = active ? "Pause" : "Play"
        el("play").disabled = el("step").disabled = state.finished
        el("pad").hidden = !state.live
        el("note").textContent = state.text
    }
    function stop() {
        active = undefined
        cancelAnimationFrame(request)
        release()
    }
    function pause() {
        stop()
        draw()
    }
    function run() {
        let last
        function frame(timestamp) {
            // A cancelled callback can still arrive after another run starts.
            if (active !== frame) return
            // Round the time, not the steps, so no frame rate gains or loses time.
            const now = Math.max(last ?? 0, Math.round(timestamp * 1e6))
            const due = api.play_due(id, BigInt(now - (last ?? now)), 4)
            last = now
            for (let i = 0; i < due && command(TICK); ++i);
            if (status().finished) return pause()
            if (due) draw()
            request = requestAnimationFrame(frame)
        }
        cancelAnimationFrame(request)
        active = frame
        request = requestAnimationFrame(frame)
        draw()
    }
    function restart(kind) {
        stop()
        if (!command(kind)) throw new Error("Cannot start.")
        draw()
    }
    // Visit every recorded boundary. The module already compared the bytes.
    function visit(each) {
        restart(REWIND)
        for (;;) {
            each()
            if (status().finished) break
            if (!command(TICK)) throw new Error("Playback stopped early.")
        }
        draw()
    }
    el("play").onclick = () => active ? pause() : run()
    el("step").onclick = () => { if (active) pause(); command(TICK); draw() }
    el("reset").onclick = () => restart(REWIND)
    el("take").onclick = () => { restart(LIVE); run(); canvas.scrollIntoView({block: "nearest"}) }
    el("check").onclick = () => {
        visit(() => {})
        el("note").textContent = "Verified boundaries 0–" + state.boundary + " of " + preset.assets[0]
    }
    el("trace").onclick = () => {
        const lines = []
        visit(() => lines.push(text(api.play_status(id, 1, buffer, size)) + "\n"))
        const link = document.createElement("a")
        link.href = URL.createObjectURL(new Blob(lines, {type: "application/x-ndjson"}))
        link.download = preset.assets[0] + "-trace.jsonl"
        link.click()
        setTimeout(() => URL.revokeObjectURL(link.href), 30000)
    }
    function key(event, down) {
        const i = about.keys.indexOf(event.code)
        // A shortcut must not press a button. A release always counts, even
        // if a modifier went down in the meantime.
        if (i < 0 || !state.live || (down && (event.altKey || event.ctrlKey || event.metaKey))) return
        event.preventDefault()
        if (!event.repeat) pads[i].press(event.code, down)
    }
    window.addEventListener("keydown", event => key(event, true))
    window.addEventListener("keyup", event => key(event, false))
    // The page cannot see a release that happens elsewhere.
    const leave = () => active ? pause() : release()
    window.addEventListener("blur", leave)
    document.addEventListener("visibilitychange", () => { if (document.hidden) leave() })
    el("take").hidden = !preset.features.includes("controls")
    el("trace").hidden = !preset.features.includes("trace")
    for (const name of ["reset", "take", "check", "trace"]) el(name).disabled = false
    draw()
}

start().catch(error => {
    el("title").textContent = "Cannot start the game"
    el("note").textContent = error.message
})
