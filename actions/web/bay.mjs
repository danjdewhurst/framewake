const item = id => document.getElementById(id)
const canvas = document.querySelector("canvas")
const ctx = canvas.getContext("2d", {alpha: false})
const bytes = text => Uint8Array.from(atob(text), c => c.charCodeAt(0))
const update = (node, text) => { if (node.textContent !== text) node.textContent = text }
const storageKey = "framewake.beacon-bay.controls.1"

function message(text, failed = false) {
    item("notice").classList.toggle("error", failed)
    update(item("notice"), text)
}

function failure() {
    item("boot").hidden = false
    update(item("boot"), "Beacon Bay stopped. Reopen the offline page to try again.")
}

function start(api) {
    api.__wasm_call_ctors()
    const id = api.bay_new()
    const info = api.blood_alloc(9 * 4, 16) >>> 0
    function read() {
        if (!api.bay_info(id, info, 9)) throw Error("Missing session")
        return new Uint32Array(api.memory.buffer, info, 9)
    }
    if (!id || !info) throw Error("Cannot start")
    const [width, height, maxRun, maxProfile] = read()
    const area = width * height
    const scratch = api.blood_alloc(Math.max(4 * area, maxRun, maxProfile, 512), 16) >>> 0
    if (!scratch) throw Error("Cannot allocate game buffers")
    canvas.width = width
    canvas.height = height
    const decoder = new TextDecoder()
    let dirty = true
    let focused = true
    let previous = null

    // Wasm growth can detach views. Make a fresh one after each call and
    // copy bytes leaving the scratch buffer before the next game operation.
    function save(profile) {
        const limit = profile ? maxProfile : maxRun
        const n = api.bay_save(id, profile, scratch, limit)
        if (n <= 0 || n > limit) throw Error("Cannot save")
        return new Uint8Array(api.memory.buffer, scratch, n).slice()
    }
    function load(profile, data) {
        if (!data.length || data.length > (profile ? maxProfile : maxRun)) return false
        new Uint8Array(api.memory.buffer, scratch, data.length).set(data)
        if (!api.bay_load(id, profile, scratch, data.length)) return false
        dirty = true
        return true
    }
    function stored(ok) {
        api.bay_stored(id, ok)
        item("persistence").classList.toggle("error", !ok)
        update(item("persistence"), ok ? "Remaps saved in this browser." :
            "Controls are active for this session. Save them to a file to keep them.")
    }
    function persist() {
        const encoded = btoa(String.fromCharCode(...save(true)))
        try {
            localStorage.setItem(storageKey, encoded)
            stored(true)
        } catch { stored(false) }
    }
    try {
        const saved = localStorage.getItem(storageKey)
        if (saved !== null) {
            if (saved.length > 4 * Math.ceil(maxProfile / 3) || !load(true, bytes(saved)))
                throw Error("Invalid settings")
            stored(true)
        }
    } catch {
        stored(false)
        message("Could not read saved controls. Using defaults.", true)
    }

    // Save changes immediately, including remaps made between two display frames.
    function changed() {
        dirty = true
        if (read()[7]) persist()
    }
    let wasWatching = false
    function paint() {
        const [, , , , tick, end, watching, , connected] = read()
        if (wasWatching && !watching) message("Back to your live run.")
        wasWatching = watching
        if (!api.bay_paint(id, scratch, area)) throw Error("Cannot paint")
        const pixels = new Uint8ClampedArray(api.memory.buffer, scratch, area * 4)
        ctx.putImageData(new ImageData(pixels, width, height), 0, 0)
        api.bay_presented(id)
        const n = api.bay_help(id, scratch, 512)
        if (n <= 0 || n > 512) throw Error("Missing prompts")
        update(item("help"), decoder.decode(new Uint8Array(api.memory.buffer, scratch, n)))
        update(item("position"), watching ? tick + " / " + end + " ticks" : end + (end === 1 ? " tick" : " ticks"))
        item("save").disabled = !end
        item("pad").classList.toggle("connected", !!connected)
        update(item("pad"), connected ? "Gamepad connected" : "No gamepad")
        dirty = false
    }

    const scans = {ArrowLeft: 80, ArrowRight: 79, ArrowUp: 82, ArrowDown: 81, Space: 44, Enter: 40, Escape: 41}
    function key(event) {
        const down = event.type === "keydown"
        if (down && (event.ctrlKey || event.altKey || event.metaKey)) return
        const code = /^Key[A-Z]$/.test(event.code) ? event.code.charCodeAt(3) - 61 : scans[event.code]
        if (!Number.isInteger(code)) return
        event.preventDefault()
        if (!focused || event.repeat) return
        api.bay_key(id, code, down)
        changed()
    }
    canvas.addEventListener("keydown", key)
    canvas.addEventListener("keyup", key)

    const contacts = new Map()
    function freeSlot(entries) {
        for (let slot = 0; slot < 8; slot++)
            if (!entries.some(e => e.slot === slot)) return slot
        return -1
    }
    function contact(event) {
        const pointer = event.pointerId
        let entry = contacts.get(pointer)
        let phase = event.type === "pointerdown" ? 0 : event.type === "pointermove" ? 1 : 2
        // When another mouse button is held, primary down is a move.
        // Require the transition so dragging in or refocusing cannot press.
        if (!entry && phase === 1 && event.pointerType === "mouse" &&
            event.button === 0 && (event.buttons & 1)) phase = 0
        if (phase === 0) {
            if (entry || event.button !== 0) return
            canvas.focus({preventScroll: true})
            const touch = event.pointerType === "touch"
            const slot = freeSlot([...contacts.values()].filter(c => c.touch === touch))
            if (slot < 0) return
            entry = {touch, slot}
            contacts.set(pointer, entry)
            canvas.setPointerCapture(pointer)
        }
        if (!entry) return
        // With another mouse button down, releasing primary sends a move.
        if (phase === 1 && !entry.touch && !(event.buttons & 1)) phase = 2
        if (phase === 2) contacts.delete(pointer)
        const rect = canvas.getBoundingClientRect()
        const x = Math.floor((event.clientX - rect.left) * width / rect.width)
        const y = Math.floor((event.clientY - rect.top) * height / rect.height)
        api.bay_contact(id, entry.touch, entry.slot, phase, x, y)
        changed()
    }
    for (const event of ["pointerdown", "pointermove", "pointerup", "pointercancel", "lostpointercapture"])
        canvas.addEventListener(event, contact)

    // Track standard Gamepad indices until disconnect. Never use index as a
    // persistent binding. A replacement can reuse the browser index.
    const pads = new Map()
    function disconnect(index) {
        const old = pads.get(index)
        if (!old) return
        api.bay_hotplug(id, old.slot, false)
        pads.delete(index)
        dirty = true
    }
    const removed = new Set()
    window.addEventListener("gamepaddisconnected", e => removed.add(e.gamepad.index))
    const codes = [0, 1, 2, 3, 4, 5, 9, 12, 13, 14, 15]
    function buttons(input, pad, down) {
        for (const code of codes) {
            if (input.pressed[code] === down || !!pad.buttons[code]?.pressed !== down) continue
            input.pressed[code] = down
            api.bay_button(id, input.slot, code, down)
            changed()
        }
    }
    function poll() {
        let list
        try { list = navigator.getGamepads?.() || [] } catch { list = [] }
        // A poll is one snapshot. Add owners on surviving pads before any
        // release or removal, so handing off a held button creates no tap.
        for (const [index, input] of pads) {
            const pad = list[index]
            if (!pad?.connected || pad.id !== input.id || pad.mapping !== "standard") removed.add(index)
            else if (!removed.has(index)) buttons(input, pad, true)
        }
        // Retire stale slots before accepting replacements at the same index.
        for (const index of removed) disconnect(index)
        removed.clear()
        for (const pad of list) {
            if (!pad?.connected || pad.mapping !== "standard" || pads.has(pad.index)) continue
            const slot = freeSlot([...pads.values()])
            if (slot < 0) continue
            const input = {slot, id: pad.id, pressed: Array(16).fill(false), axes: [0, 0, 0, 0]}
            pads.set(pad.index, input)
            api.bay_hotplug(id, slot, true)
            dirty = true
            buttons(input, pad, true)
        }
        for (const [index, input] of pads) {
            const pad = list[index]
            buttons(input, pad, false)
            for (let i = 0; i < 4; i++) {
                const raw = Number.isFinite(pad.axes[i]) ? pad.axes[i] : 0
                const value = Math.sign(raw) * Math.round(Math.min(1, Math.abs(raw)) * 1000)
                if (value === input.axes[i]) continue
                input.axes[i] = value
                api.bay_axis(id, input.slot, i, value)
                changed()
            }
        }
    }

    function focus(active) {
        if (active === focused) return
        // Sample pads while the model still ignores input, so controls
        // pressed in a hidden tab cannot leak through on its first tick.
        if (active) poll()
        focused = active
        contacts.clear()
        api.bay_focus(id, active)
        previous = null
        dirty = true
    }
    const syncFocus = () => focus(!document.hidden && document.hasFocus() && document.activeElement === canvas)
    window.addEventListener("blur", () => focus(false))
    window.addEventListener("focus", syncFocus)
    document.addEventListener("visibilitychange", syncFocus)
    canvas.addEventListener("blur", () => focus(false))
    canvas.addEventListener("focus", syncFocus)

    function files(profile, saveButton, openButton, picker) {
        const field = item(picker)
        let revision = 0
        item(saveButton).onclick = () => {
            const url = URL.createObjectURL(new Blob([save(profile)], {type: "application/octet-stream"}))
            const a = document.createElement("a")
            a.href = url
            a.download = profile ? "beacon-bay.fwam" : "beacon-bay.fwrn"
            a.click()
            setTimeout(() => URL.revokeObjectURL(url), 30000)
            canvas.focus({preventScroll: true})
        }
        item(openButton).onclick = () => field.click()
        field.oncancel = () => canvas.focus({preventScroll: true})
        field.onchange = async () => {
            const file = field.files[0]
            field.value = ""
            if (!file) return
            // Only the latest choice may load or report a problem.
            const epoch = ++revision
            try {
                if (file.size > (profile ? maxProfile : maxRun)) throw Error("Invalid file")
                const data = new Uint8Array(await file.arrayBuffer())
                if (epoch !== revision) return
                if (!load(profile, data)) throw Error("Invalid file")
                if (profile) {
                    persist()
                    message("Controls loaded.")
                } else {
                    message("Verified every boundary from 0 to " + read()[5] + ".")
                }
            } catch {
                if (epoch !== revision) return
                message(profile ? "Invalid controls. Current bindings kept." : "Invalid run. Current recording kept.", true)
            }
            canvas.focus({preventScroll: true})
        }
    }
    files(false, "save", "open", "runFile")
    files(true, "export", "import", "profileFile")

    function frame(time) {
        try {
            poll()
            const now = Math.round(time)
            const elapsed = previous === null ? 0 : Math.max(0, now - previous)
            previous = now
            const advanced = api.bay_advance(id, elapsed)
            if (advanced < 0) throw Error("Invalid tick")
            if (dirty || advanced) paint()
            requestAnimationFrame(frame)
        } catch (error) { failure(); throw error }
    }
    canvas.focus({preventScroll: true})
    syncFocus()
    paint()
    item("boot").hidden = true
    requestAnimationFrame(frame)
}

item("credits").textContent = item("notices").textContent
try {
    const {instance} = await WebAssembly.instantiate(bytes(item("module").textContent))
    start(instance.exports)
} catch (error) { failure(); throw error }
