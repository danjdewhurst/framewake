const el = id => document.getElementById(id)
const decoder = new TextDecoder("utf-8", {fatal: true})
function encoded(name, limit) {
    const data = el(name)?.textContent
    if (!data || data.length > 4 * Math.ceil(limit / 3)) throw new Error("Missing or oversized " + name)
    return data
}
function bytes(name, limit) {
    const data = Uint8Array.from(atob(encoded(name, limit)), c => c.charCodeAt(0))
    if (data.length > limit) throw new Error("Oversized " + name)
    return data
}

// A worker decodes one embedded level or reads one chosen file. Cancelling
// terminates the worker and retires its Blood ticket, including queued replies.
function readLevel(name, file, signal) {
    const source = file || encoded(name, 8192)
    if (file && file.size > 8192) throw new Error("This level exceeds 8 KiB.")
    const code = `onmessage = async ({data}) => {
        try {
            const bytes = typeof data === "string" ? Uint8Array.from(atob(data), c => c.charCodeAt(0))
                : new Uint8Array(await data.arrayBuffer())
            postMessage(bytes, [bytes.buffer])
        } catch { postMessage(null) }
    }`
    const url = URL.createObjectURL(new Blob([code], {type: "text/javascript"}))
    let worker
    try { worker = new Worker(url) } finally { URL.revokeObjectURL(url) }
    return new Promise((resolve, reject) => {
        signal.onabort = () => { worker.terminate(); reject(new Error("Cancelled.")) }
        worker.onerror = () => reject(new Error("Cannot read " + name))
        worker.onmessage = event => event.data ? resolve(event.data) : worker.onerror()
        worker.postMessage(source)
    }).finally(() => {
        signal.onabort = null
        if (!signal.aborted) worker.terminate()
    })
}

async function start() {
    const manifest = bytes("manifest.json", 8192)
    const {title, preset, files} = JSON.parse(decoder.decode(manifest))
    async function verified(name, limit) {
        const data = bytes(name, limit)
        const entry = files.find(row => row.name === name)
        const digest = await crypto.subtle.digest("SHA-256", data)
        const hex = Array.from(new Uint8Array(digest), n => n.toString(16).padStart(2, "0")).join("")
        if (entry?.size !== data.length || entry.sha256 !== hex) throw new Error("Damaged " + name)
        return data
    }
    el("notices").textContent = decoder.decode(await verified("NOTICES.txt", 1048576))
    const {instance: {exports: api}} = await WebAssembly.instantiate(await verified("engine.wasm", 16777216))
    api.__wasm_call_ctors()
    const scratch = api.blood_alloc(8192 + 480 * 270 * 4, 16) >>> 0
    if (!scratch) throw new Error("Cannot allocate the player buffers.")
    const data = scratch + 8192
    const memory = (n, ptr = data) => new Uint8Array(api.memory.buffer, ptr, n)
    memory(manifest.length, scratch).set(manifest)
    const canvas = document.querySelector("canvas"), ctx = canvas.getContext("2d")
    const controls = preset.features.includes("controls"), tracing = preset.features.includes("trace")
    const names = {mote: ["Twilight Pond", "Moonpool"], crossing: ["Old Harbour", "West Causeway"]}
    let owner = 0n, id = 0n, index = 0, pending = null
    let playing = false, checking = false, last = 0, trace = [], state
    const held = new Map()
    function report(player, trace) {
        const n = api.fw_tour_status(player, trace, data, 1024)
        if (!n) throw new Error("Cannot inspect this level.")
        return decoder.decode(memory(n))
    }
    const status = (player = id) => JSON.parse(report(player, false))
    function note(message, error = false) {
        el("notice").textContent = message
        el("notice").classList.toggle("error", error)
    }
    function draw() {
        const n = canvas.width * canvas.height
        if (!api.fw_tour_paint(id, data, n)) throw new Error("Frame unavailable.")
        const rgba = new Uint8ClampedArray(api.memory.buffer, data, n * 4)
        ctx.putImageData(new ImageData(rgba, canvas.width, canvas.height), 0, 0)
    }
    function update() {
        const s = state
        const locked = checking || !!pending
        const opening = pending?.opening
        const reserved = s.reserved + (opening?.reserved ?? 0)
        const canLoad = s.manual ? s.can_enter && s.boundary < s.end : s.required
        el("level").textContent = names[s.game][s.level - 1]
        el("at").textContent = "Boundary " + s.boundary + " / " + s.end
        el("mode").textContent = s.manual ? "Live" : "Recording"
        el("active").textContent = s.game + "-" + s.level + ".fwlb"
        el("pending").textContent = opening?.pending || s.pending || "None"
        el("amount").textContent = reserved.toLocaleString("en-US") + " / " + preset.budget.toLocaleString("en-US") + " B"
        el("budget").value = reserved
        el("play").textContent = playing ? "Pause" : "Play"
        el("play").disabled = el("step").disabled = locked || s.boundary === s.end
        el("next").disabled = locked || s.required || s.boundary === s.end
        el("next").hidden = s.manual
        el("take").hidden = !controls || s.manual
        el("take").disabled = locked
        el("pad").hidden = el("restart").hidden = !s.manual
        el("restart").disabled = locked || s.boundary === s.end
        el("enter").disabled = locked || !canLoad
        el("up").textContent = s.game === "mote" ? "Up" : "Jump"
        el("down").hidden = s.game !== "mote"
        el("load").hidden = el("replace").hidden = !!pending
        el("load").disabled = el("replace").disabled = locked || !canLoad
        el("cancel").hidden = !pending
        el("activate").hidden = !pending || !!opening || checking
        el("activate").disabled = !s.ready
        el("trace").hidden = !tracing
        for (const key of ["reset", "trace", "check"]) el(key).disabled = locked
        for (const [i, button] of Array.from(el("games").children).entries()) {
            button.disabled = locked
            button.setAttribute("aria-pressed", String(i === index))
        }
        for (const button of document.querySelectorAll("[data-key]")) {
            button.disabled = locked || s.boundary === s.end
            button.setAttribute("aria-pressed", String(held.has(button.dataset.key)))
        }
        el("hint").textContent = s.manual && s.boundary === s.end ? "Live limit reached. Reset to replay the original." :
            s.manual ? "Use the pad or arrow keys. Choose Enter or press E at a door. R restarts the level." :
            "Play the recording or stop at the next level change to try a bundle."
    }
    function record() {
        state = status()
        if (tracing) trace.push(report(id, true))
    }
    function pause() {
        playing = false
        held.clear()
        api.fw_tour_due(id, -1n)
    }
    function cancel() {
        if (!pending) return
        const job = pending
        pending = null
        job.controller.abort()
        // Release the staged player before another reset can reserve one.
        if (job.candidate) api.fw_tour_close(job.candidate)
        else api.fw_tour_finish(id, job.ticket, false)
        pause()
        state = status()
        note("Load cancelled. The active level is unchanged.")
        update()
    }
    function activate() {
        if (!pending || !state.ready) return false
        if (!api.fw_tour_finish(id, pending.ticket, true)) {
            cancel()
            note("Activation refused. The active level is unchanged.", true)
            return false
        }
        pending = null
        record()
        if (!checking) { draw(); update() }
        note("Activated at boundary " + state.boundary + ".")
        return true
    }
    async function load(mode, auto = false, file) {
        if (pending) return false
        const ticket = api.fw_tour_begin(id, mode)
        if (!ticket) { note("No load is available here.", true); return false }
        const job = pending = {ticket, controller: new AbortController()}
        state = status()
        update()
        note("Loading " + state.pending + "…")
        try {
            const chunk = await readLevel(state.pending, file, job.controller.signal)
            if (pending !== job) return false
            if (chunk.length > 8192) throw new Error("Bundle too large.")
            memory(chunk.length).set(chunk)
            if (!api.fw_tour_receive(id, ticket, data, chunk.length))
                throw new Error("Wrong or damaged bundle.")
            state = status()
            if (auto) return activate()
            note("Ready. Activate to enter the level or cancel to stay here.")
            update()
            return true
        } catch (error) {
            if (pending !== job) return false
            cancel()
            note(error.message + " The active level is unchanged.", true)
            return false
        }
    }
    async function open(i) {
        if (pending) return false
        if (id) pause()
        const job = pending = {controller: new AbortController()}
        try {
            const name = preset.assets[i]
            const route = bytes(name + ".fwrn", 262144)
            memory(route.length).set(route)
            const candidate = job.candidate = api.fw_tour_open(scratch, manifest.length, i, ++owner, data, route.length)
            if (!candidate) throw new Error("Cannot verify the recording.")
            const ticket = api.fw_tour_begin(candidate, 0)
            if (!ticket) throw new Error("Cannot reserve the first level.")
            job.opening = status(candidate)
            if (state) {
                update()
                note("Opening " + job.opening.pending + "…")
            }
            const chunk = await readLevel(job.opening.pending, null, job.controller.signal)
            if (pending !== job) return false
            if (chunk.length > 8192) throw new Error("Bundle too large.")
            memory(chunk.length).set(chunk)
            if (!api.fw_tour_receive(candidate, ticket, data, chunk.length) ||
                !api.fw_tour_finish(candidate, ticket, true)) throw new Error("Cannot open the first level.")
            if (id) api.fw_tour_close(id)
            id = candidate
            job.candidate = 0n
            index = i
            canvas.width = name === "mote" ? 320 : 480
            canvas.height = name === "mote" ? 180 : 270
            trace = []
            record()
            draw()
            note("Choose Next door to prepare a level.")
            return true
        } catch (error) {
            if (pending !== job) return false
            if (!id) throw error
            note(error.message + " The active level is unchanged.", true)
            return false
        } finally {
            if (pending === job) {
                if (job.candidate) api.fw_tour_close(job.candidate)
                pending = null
                if (state) update()
            }
        }
    }
    function move() {
        if (!api.fw_tour_tick(id, false)) {
            pause()
            note(state.manual ? "Restart the level to try again." : "Recording mismatch at tick " + state.boundary + ".", true)
            return false
        }
        record()
        return true
    }
    async function smoke() {
        checking = true
        try {
            if (!await open(index)) return
            while (state.boundary < state.end) {
                if (state.required ? !await load(0, true) : !move()) return
            }
            note("Verified boundaries 0–" + state.end + " of " + state.game + ".")
        } finally {
            checking = false
            draw()
            update()
        }
    }
    function toggle() {
        if (playing) pause()
        else {
            if (pending || checking || state.boundary === state.end) return
            playing = true
            last = Math.round(performance.now() * 1000)
        }
        update()
    }
    function frame(now) {
        if (playing && !pending && !checking) {
            // A frame timestamp may precede Play or level activation.
            const us = Math.max(last, Math.round(now * 1000))
            const ns = BigInt(us - last) * 1000n
            last = us
            if (api.fw_tour_due(id, ns)) {
                if (state.required) load(0, true).then(ok => { if (ok) last = Math.round(performance.now() * 1000) })
                else {
                    move()
                    if (state.boundary === state.end) pause()
                    draw()
                    update()
                }
            }
        }
        requestAnimationFrame(frame)
    }
    el("title").textContent = document.title = title
    el("budget").max = preset.budget
    for (const [i, name] of preset.assets.entries()) {
        const button = document.createElement("button")
        button.textContent = name[0].toUpperCase() + name.slice(1)
        button.onclick = () => open(i)
        el("games").append(button)
    }
    await open(0)
    el("boot").hidden = true
    document.querySelector("main").hidden = false
    el("play").onclick = toggle
    el("step").onclick = () => {
        pause()
        if (state.required) { load(0); return }
        move()
        draw()
        update()
    }
    el("next").onclick = () => {
        pause()
        while (state.boundary < state.end && !state.required && move()) {}
        draw()
        update()
        if (state.required) note("Load the next bundle or open a local copy.")
    }
    el("take").onclick = () => {
        pause()
        if (!api.fw_tour_tick(id, true)) return
        state = status()
        note("You have control. Reset returns to the recording.")
        update()
    }
    el("load").onclick = () => { pause(); load(state.manual ? 1 : 0) }
    el("enter").onclick = () => { pause(); load(1, true) }
    el("restart").onclick = () => { pause(); load(2, true) }
    el("cancel").onclick = cancel
    el("activate").onclick = activate
    el("reset").onclick = () => open(index)
    el("check").onclick = smoke
    el("replace").onclick = () => { pause(); update(); el("file").click() }
    el("file").onchange = event => {
        const file = event.target.files[0]
        event.target.value = ""
        if (file) load(state.manual ? 1 : 0, false, file)
    }
    el("trace").onclick = () => {
        const a = document.createElement("a")
        a.href = URL.createObjectURL(new Blob([trace.join("\n") + "\n"], {type: "application/x-ndjson"}))
        a.download = state.game + ".jsonl"
        a.click()
        setTimeout(() => URL.revokeObjectURL(a.href), 30000)
    }
    const bits = {ArrowLeft: 1, ArrowRight: 2, ArrowUp: 4, ArrowDown: 8}
    const press = (key, source) => {
        if (checking || pending || !state.manual) return
        if (!held.has(key)) {
            if (!api.fw_tour_input(id, bits[key], true)) return
            held.set(key, new Set())
        }
        held.get(key).add(source)
        if (!playing) toggle()
        update()
    }
    const release = (key, source) => {
        const sources = held.get(key)
        if (!sources?.delete(source) || sources.size) return
        held.delete(key)
        api.fw_tour_input(id, bits[key], false)
        update()
    }
    for (const button of document.querySelectorAll("[data-key]")) {
        const key = button.dataset.key
        button.onpointerdown = event => {
            button.setPointerCapture(event.pointerId)
            press(key, event.pointerId)
        }
        button.onlostpointercapture = event => release(key, event.pointerId)
        button.onkeydown = event => {
            if (event.repeat && event.key === "Enter") event.preventDefault()
        }
        button.onclick = event => {
            // Pointer input was already sampled. Keyboard and assistive
            // clicks latch one tap without releasing any held direction.
            if (event.detail || held.has(key) || !api.fw_tour_input(id, bits[key], true)) return
            api.fw_tour_input(id, bits[key], false)
            if (!playing) { move(); draw(); update() }
        }
    }
    window.onkeydown = event => {
        if (event.ctrlKey || event.metaKey || event.altKey) return
        if (state.manual && Object.hasOwn(bits, event.code)) event.preventDefault()
        if (event.repeat) return
        if (event.code === "Escape") { cancel(); return }
        if (pending || checking) return
        if (event.code === "KeyP") toggle()
        if (!state.manual) return
        if (event.code === "KeyE") el("enter").click()
        if (event.code === "KeyR") el("restart").click()
        if (Object.hasOwn(bits, event.code)) press(event.code, event.code)
    }
    window.onkeyup = event => release(event.code, event.code)
    function suspend() {
        if (pending && !checking) cancel()
        pause()
        update()
    }
    window.onblur = suspend
    document.onvisibilitychange = () => { if (document.hidden) suspend() }
    requestAnimationFrame(frame)
}
start().catch(error => { el("boot").textContent = "Cannot open this export. " + error.message })
