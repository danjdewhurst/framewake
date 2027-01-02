const item = id => document.getElementById(id)
const update = (node, text) => { if (node.textContent !== text) node.textContent = text }

function start(api) {
    api.__wasm_call_ctors()
    const WIDTH = 320, HEIGHT = 180, ROOM = 1024 * 1024, FIRE = 3
    const id = api.night_new(), scratch = api.blood_alloc(ROOM, 16) >>> 0
    if (!id || !scratch) throw Error("Cannot start")
    // Wasm growth detaches old views, so make a fresh one for each use.
    const words = n => new Uint32Array(api.memory.buffer, scratch, n)
    const bytes = n => new Uint8Array(api.memory.buffer, scratch, n)
    const text = what => {
        const n = api.night_text(id, what) >>> 0
        if (n > ROOM || !api.night_take(id, scratch, n)) throw Error("Cannot read a shader")
        return new TextDecoder().decode(bytes(n))
    }
    const atlases = []
    for (let n = 0, size; (size = api.night_atlas(id, n) >>> 0); n++) {
        const width = size & 65535, height = size >>> 16
        api.night_pixels(id, n, scratch, width * height)
        atlases.push({width, height, pixels: bytes(4 * width * height).slice()})
    }
    const shaders = {quadVertex: text(0), quadFragment: text(1), lightVertex: text(2), lightFragment: text(3), wholeVertex: text(4), postFragment: text(5), showFragment: text(6)}

    const surface = item("device"), flat = item("soft").getContext("2d")
    let device = null, wanted = "device"
    let keys = 0, tapped = 0, before = 0, drawn = -1, sum = 0, pictures = 0, shown = "–"
    const notice = text => update(item("notice"), text)

    // Open a device and give it all art again. The night goes on without one.
    function open() {
        try {
            device = createDevice(surface, shaders, atlases, api.night_pictures(id))
        } catch (error) {
            device = null
            notice(error.message + " Software draws the yard.")
        }
        if (device) {
            try { device.load(FIRE, text(32 + FIRE)) } catch (error) { fault(error.message + "\nThe built-in effect stands in.") }
            // Somebody asked for this one while there was no device.
            if (pending !== null) { const code = pending; pending = null; use(code) }
        }
        choose()
    }
    function choose() {
        const by = device && wanted === "device" ? "device" : "soft"
        for (const radio of document.querySelectorAll("#by input")) { radio.checked = radio.value === by; radio.disabled = !device && radio.value === "device" }
        surface.hidden = by !== "device"
        item("soft").hidden = by === "device"
        item("batch").disabled = by !== "device"
        item("compare").disabled = item("lose").disabled = by !== "device"
        sum = pictures = 0
        shown = "–"
        drawn = -1
    }
    surface.addEventListener("webglcontextlost", event => {
        event.preventDefault()
        device = null
        notice("The graphics device went away at tick " + (api.night_state(id, 0) >>> 0) + ". Software draws the yard until it comes back.")
        choose()
    })
    surface.addEventListener("webglcontextrestored", () => {
        open()
        if (device) notice("The device came back at tick " + (api.night_state(id, 0) >>> 0) + " with all of its art.")
    })

    // Fill the canvas for this tick and return its plan.
    function plan() {
        const on = name => item(name).checked
        const look = (on("lights") ? 1 : 0) | (on("shadows") ? 2 : 0) | (on("grade") ? 4 : 0) | (on("batch") ? 8 : 0)
        const n = api.night_show(id, look, Number(item("softness").value)) >>> 0
        if (!n || 4 * n > ROOM || !api.night_plan(id, scratch, n)) throw Error("Cannot draw the yard")
        return words(n)
    }
    function paint() {
        const next = plan()
        if (!surface.hidden && device) {
            if (device.draw(next)) return device.calls
            // Software has this frame and the next ones. If the browser took
            // the device away, its event follows and a new one can come.
            device = null
            notice("The graphics device failed at tick " + (api.night_state(id, 0) >>> 0) + ". Software draws the yard.")
            choose()
            return paint()
        }
        if (!api.night_paint(id, scratch, WIDTH * HEIGHT)) throw Error("Cannot paint the yard")
        flat.putImageData(new ImageData(new Uint8ClampedArray(bytes(4 * WIDTH * HEIGHT)), WIDTH, HEIGHT), 0, 0)
        return 0
    }

    function goal() {
        const state = what => api.night_state(id, what) >>> 0
        const left = 5 - state(2)
        if (state(4)) return "Every brazier burns, and the ghosts are gone."
        if (state(3)) return "A ghost blew out the lantern."
        if (state(5)) return matchMedia("(pointer: coarse)").matches ? "Press Light." : "Press Space to light the brazier."
        return left === 5 && state(0) < 300 ? "Light the five braziers. Move with the arrow keys or WASD." : left + (left === 1 ? " brazier is" : " braziers are") + " still cold."
    }
    function facts(calls) {
        const state = what => api.night_state(id, what) >>> 0
        const list = [["Tick", state(0)], ["State", state(1).toString(16).padStart(8, "0")], ["Sprites and tiles", state(6)], ["Draw calls", calls || "none"], ["CPU time to draw", shown]]
        const node = item("facts")
        if (!node.children.length) for (const [name] of list) node.append(Object.assign(document.createElement("dt"), {textContent: name}), document.createElement("dd"))
        list.forEach(([, value], i) => update(node.children[2 * i + 1], String(value)))
    }

    // Run the ticks up to a moment of the page's clock. A hidden page stands
    // still. Whole microseconds add up without a loss.
    let away = document.hidden
    function until(time) {
        if (away) return
        let micros = Math.max(0, Math.floor(time * 1000) - before)
        before += micros
        do {
            const some = Math.min(micros, 0xffffffff)
            api.night_pass(id, some, keys, tapped)
            tapped = 0
            micros -= some
        } while (micros)
    }
    function frame(now) {
        until(now)
        const tick = api.night_state(id, 0) >>> 0
        if (tick !== drawn) {
            const from = performance.now()
            const calls = paint()
            sum += performance.now() - from
            if (++pictures === 60) { shown = (sum / 60).toFixed(2) + " ms"; sum = pictures = 0 }
            drawn = tick
            facts(calls)
            update(item("goal"), goal())
        }
        requestAnimationFrame(frame)
    }

    const KEYS = {ArrowLeft: 1, KeyA: 1, ArrowRight: 2, KeyD: 2, ArrowUp: 4, KeyW: 4, ArrowDown: 8, KeyS: 8, Space: 16, KeyE: 16}
    const held = new Set()
    // Each press and release first runs the ticks before it, so it reaches the
    // same tick at any frame rate. One that the browser delivers after its tick
    // counts for the next.
    const hold = () => { keys = [...held].reduce((all, code) => all | (KEYS[code] ?? Number(code)), 0) }
    addEventListener("keydown", event => {
        if (!KEYS[event.code] || event.ctrlKey || event.metaKey || event.altKey || event.target.closest("input, textarea, button, summary, pre")) return
        event.preventDefault()
        until(event.timeStamp)
        if (!event.repeat) tapped |= KEYS[event.code]
        held.add(event.code)
        hold()
    })
    addEventListener("keyup", event => { until(event.timeStamp); held.delete(event.code); hold() })
    function release() {
        held.clear()
        hold()
        tapped = 0
        api.night_calm(id)
    }
    addEventListener("blur", event => { until(event.timeStamp); release() })
    document.addEventListener("visibilitychange", event => {
        // The time before the page hid counts, and the time away does not.
        until(event.timeStamp)
        before = Math.floor(event.timeStamp * 1000)
        away = document.hidden
        release()
    })
    for (const button of document.querySelectorAll("#pad button")) {
        const key = button.dataset.key
        button.onpointerdown = event => { event.preventDefault(); button.setPointerCapture(event.pointerId); until(event.timeStamp); tapped |= Number(key); held.add(key); hold() }
        button.onpointerup = button.onpointercancel = button.onlostpointercapture = event => { until(event.timeStamp); held.delete(key); hold() }
        // A keyboard or a screen reader presses without a pointer.
        button.onclick = event => { if (!event.detail) { until(event.timeStamp); tapped |= Number(key) } }
        button.oncontextmenu = event => event.preventDefault()
    }

    function restart(demo) {
        until(performance.now())
        api.night_restart(id, demo)
        tapped = 0
        drawn = -1
        document.activeElement?.blur()
    }
    item("play").onclick = () => restart(0)
    item("demo").onclick = () => restart(1)
    for (const radio of document.querySelectorAll("#by input")) radio.onchange = () => { wanted = radio.value; choose() }
    for (const name of ["batch", "lights", "shadows", "grade", "softness"]) item(name).oninput = () => { drawn = -1 }
    item("lights").addEventListener("input", () => { item("shadows").disabled = item("softness").disabled = !item("lights").checked })

    // The same canvas twice. Nothing but the plan goes to the device, and
    // nothing comes back into the night.
    item("compare").onclick = () => {
        // The next frame deals with a device that failed.
        drawn = -1
        if (!device || !device.draw(plan())) return
        const theirs = new Uint8Array(4 * WIDTH * HEIGHT)
        // The flames' own shader has no twin in software.
        const own = text(32 + FIRE)
        device.load(FIRE, "")
        const fine = device.draw(plan()) && device.read(theirs) && api.night_paint(id, scratch, WIDTH * HEIGHT)
        try { device.load(FIRE, own) } catch { /* It was refused before, too. */ }
        if (!fine) return
        const mine = bytes(theirs.length)
        let count = 0, most = 0
        for (let i = 0; i < mine.length; i += 4) {
            let apart = 0
            for (let k = 0; k < 4; k++) apart = Math.max(apart, Math.abs(mine[i + k] - theirs[i + k]))
            if (apart) count++
            most = Math.max(most, apart)
        }
        notice("Tick " + (api.night_state(id, 0) >>> 0) + " with built-in effects: " + (count ? count + " of 57,600 pixels differ, by at most " + most + " of 255." : "every pixel is the same."))
    }
    item("lose").onclick = () => {
        const gone = surface.getContext("webgl2")?.getExtension("WEBGL_lose_context")
        if (!gone) return notice("This browser cannot lose its device on request.")
        gone.loseContext()
        setTimeout(() => gone.restoreContext(), 2000)
    }

    const fault = (text, fine = false) => { update(item("fault"), text); item("fault").className = fine ? "fine" : "" }
    function tune() {
        api.night_tune(id, ...["lean", "speed", "blue"].map(name => Number(item(name).value)))
        drawn = -1
    }
    // Only a shader that a device has compiled goes to the flames, so a new
    // device always gets one that worked.
    let pending = null
    function use(source) {
        const code = new TextEncoder().encode(source)
        if (code.length > 8192) return fault("Use at most 8,192 bytes.")
        bytes(code.length).set(code)
        if (!code.length || !api.night_draft(id, scratch, code.length)) return fault("Write a shade function first.")
        // The browser can take the device away before its event says so.
        if (!device || device.lost) {
            pending = source
            return fault("No device can compile it now. The next one will.", true)
        }
        try {
            device.load(FIRE, text(8))
            api.night_keep(id)
            fault("The flames use this shader.", true)
        } catch (error) {
            if (device.lost) return use(source)
            fault(error.message + "\nThe last shader that worked stays.")
        }
        drawn = -1
    }
    item("code").value = text(7)
    for (const name of ["lean", "speed", "blue"]) item(name).oninput = tune
    item("apply").onclick = () => use(item("code").value)
    item("reset").onclick = () => {
        for (const name of ["lean", "speed", "blue", "code"]) item(name).value = item(name).defaultValue
        item("code").value = text(7)
        tune()
        use(text(7))
    }
    open()
    item("boot").hidden = true
    requestAnimationFrame(now => { before = Math.floor(now * 1000); frame(now) })
}

try {
    item("credits").textContent = item("notices").textContent.trim()
    const code = Uint8Array.from(atob(item("module").textContent), c => c.charCodeAt(0))
    const {instance} = await WebAssembly.instantiate(code, {})
    start(instance.exports)
} catch (error) {
    item("boot").hidden = false
    update(item("boot"), "The page stopped. Reopen it to try again.")
    throw error
}
