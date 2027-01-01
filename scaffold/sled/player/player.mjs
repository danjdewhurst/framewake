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
    const size = 1048576, buffer = api.blood_alloc(size, 16) >>> 0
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
    let state = status(), playing = false, last = 0
    const pads = about.buttons.map((name, i) => {
        const button = document.createElement("button")
        button.textContent = name
        const press = down => {
            api.play_press(id, i, down)
            button.setAttribute("aria-pressed", String(down))
        }
        button.onpointerdown = event => { button.setPointerCapture(event.pointerId); press(true) }
        button.onpointerup = button.onpointercancel = button.onlostpointercapture = () => press(false)
        // Assistive software and the Enter key send a click without a pointer.
        button.onclick = event => { if (event.detail === 0) { press(true); press(false) } }
        el("pad").append(button)
        return {button, press}
    })
    function release() {
        command(RELEASE)
        for (const {button} of pads) button.setAttribute("aria-pressed", "false")
    }
    function draw() {
        const pixels = about.width * about.height
        if (!api.play_paint(id, buffer, pixels)) throw new Error("Cannot draw this boundary.")
        context.putImageData(new ImageData(new Uint8ClampedArray(view(pixels * 4)), about.width, about.height), 0, 0)
        state = status()
        el("at").textContent = (state.live ? "Live · " : "Recording · ") + state.boundary + " / " + state.end
        el("play").textContent = playing ? "Pause" : "Play"
        el("play").disabled = el("step").disabled = state.finished
        el("pad").hidden = !state.live
        el("note").textContent = state.text
    }
    function pause() {
        playing = false
        release()
        draw()
    }
    function run() {
        playing = true
        last = performance.now()
        requestAnimationFrame(frame)
        draw()
    }
    function frame(now) {
        if (!playing) return
        const elapsed = Math.max(0, now - last)
        last = now
        const due = api.play_due(id, BigInt(Math.round(elapsed * 1e6)), 4)
        for (let i = 0; i < due && command(TICK); ++i);
        if (status().finished) return pause()
        if (due) draw()
        requestAnimationFrame(frame)
    }
    function restart(kind) {
        playing = false
        release()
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
    el("play").onclick = () => playing ? pause() : run()
    el("step").onclick = () => { if (playing) pause(); command(TICK); draw() }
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
        if (i < 0 || !state.live || event.altKey || event.ctrlKey || event.metaKey) return
        event.preventDefault()
        if (!event.repeat) pads[i].press(down)
    }
    window.addEventListener("keydown", event => key(event, true))
    window.addEventListener("keyup", event => key(event, false))
    window.addEventListener("blur", () => { if (playing) pause() })
    document.addEventListener("visibilitychange", () => { if (document.hidden && playing) pause() })
    el("take").hidden = !preset.features.includes("controls")
    el("trace").hidden = !preset.features.includes("trace")
    for (const name of ["reset", "take", "check", "trace"]) el(name).disabled = false
    draw()
}

start().catch(error => {
    el("title").textContent = "Cannot start the game"
    el("note").textContent = error.message
})
