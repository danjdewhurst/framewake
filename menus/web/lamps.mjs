const el = id => document.getElementById(id)
const stage = el("stage"), canvas = el("view"), mirror = el("mirror"), menuButton = el("menu")
const context = canvas.getContext("2d", {alpha: false})
const encoder = new TextEncoder(), decoder = new TextDecoder()
const decode64 = text => Uint8Array.from(atob(text), c => c.charCodeAt(0))
const storageKey = "framewake.lamp-pond.settings.1"
const SCRATCH = 1 << 18

function failure() {
    el("boot").hidden = false
    el("boot").textContent = "The pond stopped. Reopen the offline page to try again."
}

function start(api) {
    api.__wasm_call_ctors()
    const scratch = api.blood_alloc(SCRATCH, 16) >>> 0
    if (!scratch) throw Error("Cannot allocate")
    // Wasm growth can detach views. Make a fresh one for each call.
    function put(data, at = 0) {
        if (at + data.length > SCRATCH) throw Error("Input too large")
        new Uint8Array(api.memory.buffer, scratch + at, data.length).set(data)
        return data.length
    }
    const loader = api.lamp_loader()
    for (const {kind, data} of JSON.parse(el("files").textContent)) {
        const bytes = decode64(data)
        const load = kind === "font" ? api.lamp_font : api.lamp_words
        if (!load(loader, scratch, put(bytes))) throw Error("Invalid " + kind)
    }
    const id = api.lamp_open(loader)
    if (!id) throw Error("Cannot open")
    function query(kind) {
        const size = api.lamp_query(id, kind, scratch, SCRATCH)
        if (size < 0) throw Error("Cannot read the session")
        return new Uint8Array(api.memory.buffer, scratch, size).slice()
    }

    // Settings stay in this browser only. Without storage they last until the
    // page closes. The first visit follows the system's own preferences.
    function first() {
        const size = parseFloat(getComputedStyle(document.documentElement).fontSize) / 16
        return JSON.stringify({
            lampmenu_settings: 1, language: "", text: Math.min(200, Math.max(100, Math.round(size * 4) * 25)),
            contrast: matchMedia("(prefers-contrast: more)").matches,
            still: matchMedia("(prefers-reduced-motion: reduce)").matches, name: ""
        })
    }
    function configure(text) {
        const settings = encoder.encode(text), tags = encoder.encode(navigator.languages.join(" "))
        return Boolean(api.lamp_configure(id, scratch, put(settings), scratch + settings.length, put(tags, settings.length)))
    }
    let saved = null
    try { saved = localStorage.getItem(storageKey) } catch {}
    if (!(saved && saved.length < 4096 && configure(saved)) && !configure(first())) throw Error("Cannot configure")
    function keepSettings() {
        const text = decoder.decode(query(1))
        if (text === saved) return
        saved = text
        try { localStorage.setItem(storageKey, text) } catch {}
    }

    let width = 0, height = 0, pixels = 0, room = 0, density = 1, dirty = true
    function resize() {
        const wide = stage.clientWidth, tall = stage.clientHeight
        if (!wide || !tall) return
        // The menu needs 160 layout pixels each way. A tiny stage gets a finer
        // picture, and then smaller parts.
        const finer = Math.max(Math.min(4, Math.max(1, devicePixelRatio || 1)), 160 / wide, 160 / tall)
        const w = Math.round(wide * finer), h = Math.round(tall * finer)
        const scale = Math.floor(Math.min(4, finer, w / 160, h / 160) * 100)
        if (w === width && h === height || !api.lamp_resize(id, w, h, scale)) return
        density = finer
        width = w
        height = h
        canvas.width = w
        canvas.height = h
        if (w * h > room) {
            if (pixels) api.blood_free(pixels, room * 4)
            room = w * h
            pixels = api.blood_alloc(room * 4, 16) >>> 0
            if (!pixels) throw Error("Cannot allocate a frame")
        }
        sync()
    }

    let state = null, shown = "", writing = false, composing = null, caret = 0
    const caretOf = node => encoder.encode(node.value.slice(0, node.selectionStart)).length
    const nodes = new Map()
    const tags = {Heading: "h2", Label: "p", List: "div", Slider: "input", Choice: "input", Field: "input"}
    function create(item) {
        const node = document.createElement(tags[item.kind] ?? "button")
        if (item.kind === "Slider" || item.kind === "Choice") node.type = "range"
        else if (item.kind === "Field") { node.type = "text"; node.autocomplete = "off"; node.spellcheck = false }
        else if (node.localName === "button") node.type = "button"
        if (item.kind === "Toggle") node.setAttribute("role", "switch")
        if (item.kind === "List") node.setAttribute("role", "group")
        if (item.kind === "Label") node.setAttribute("aria-live", "polite")
        node.dataset.kind = item.kind
        if (!item.id || item.kind === "List") return node
        node.dataset.id = item.id
        node.onfocus = () => { if (!writing) send({Focus: {id: item.id}}) }
        if (node.localName === "button") node.onclick = () => send({Activate: {id: item.id}})
        else if (node.type === "range") node.oninput = () => send({Set: {id: item.id, value: Number(node.value)}})
        else {
            // The browser owns composition and the phone's keyboard.
            const write = () => send({Write: {id: item.id, text: node.value,
                caret: caretOf(node)}})
            node.oninput = event => { if (!event.isComposing) write() }
            node.addEventListener("compositionstart", () => { composing = node })
            node.addEventListener("compositionend", () => { composing = null; write() })
        }
        return node
    }
    const set = (node, name, value) => { if (node.getAttribute(name) !== String(value)) node.setAttribute(name, value) }
    // Follow the menu's caret. A selection that starts there stays, unless a
    // click put the caret there.
    function place(node, caret, clicked = false) {
        if (caretOf(node) === caret && !clicked) return
        const at = decoder.decode(encoder.encode(node.value).slice(0, caret)).length
        node.setSelectionRange(at, at)
    }
    document.addEventListener("selectionchange", () => {
        const node = document.activeElement
        if (state?.playing || node?.dataset?.kind !== "Field" || node === composing || caretOf(node) === state.menu.caret) return
        send({Write: {id: Number(node.dataset.id), text: node.value, caret: caretOf(node)}})
    })
    // Copy the accessible tree into real elements. Keep each element while its
    // control exists, so that focus and composition survive.
    function reflect() {
        const {menu, locale, playing} = state
        mirror.hidden = playing
        menuButton.hidden = !playing
        document.documentElement.lang = locale
        stage.dir = menu.right ? "rtl" : "ltr"
        canvas.setAttribute("aria-label", state.title)
        menuButton.textContent = state.open
        document.title = state.title + " · Framewake"
        if (playing) { mirror.replaceChildren(); nodes.clear(); composing = null; shown = ""; return }
        const fresh = shown !== String(menu.screen)
        if (fresh) {
            mirror.replaceChildren()
            nodes.clear()
            composing = null
            shown = String(menu.screen)
            // A direction held for the game must not walk through a new menu.
            for (const code of pressed) stale.add(code)
            for (const code of held.keys()) held.set(code, Infinity)
        }
        set(mirror, "role", "dialog")
        set(mirror, "aria-label", menu.title)
        const keep = new Set(), groups = new Map(), places = new Map()
        menu.items.forEach((item, index) => {
            const key = item.id || item.kind + index
            keep.add(key)
            let node = nodes.get(key)
            if (!node) { node = create(item); nodes.set(key, node) }
            const parent = groups.get(item.group) ?? mirror
            const at = places.get(parent) ?? 0
            if (parent.children[at] !== node) parent.insertBefore(node, parent.children[at] ?? null)
            places.set(parent, at + 1)
            if (item.kind === "List") groups.set(item.id, node)
            const around = groups.get(item.group) && menu.items.find(other => other.id === item.group)
            node.style.left = (item.x - (around?.x ?? 0)) / density + "px"
            node.style.top = (item.y - (around?.y ?? 0)) / density + "px"
            node.style.width = item.width / density + "px"
            node.style.height = item.height / density + "px"
            if (item.disabled) set(node, "aria-disabled", true)
            else node.removeAttribute("aria-disabled")
            if (item.kind === "Heading" || item.kind === "Label" || node.localName === "button") {
                if (node.textContent !== item.text) node.textContent = item.text
            } else set(node, "aria-label", item.text)
            if (item.kind === "Label") node.id = "lampText" + index
            if (item.kind === "Toggle") set(node, "aria-checked", item.now === 1)
            if (node.type === "range") {
                node.min = item.lo
                node.max = item.hi
                node.step = item.step
                if (node.value !== String(item.now)) node.value = item.now
                set(node, "aria-valuetext", item.value)
            }
            // An unfinished composition belongs to the browser.
            if (item.kind === "Field" && node !== composing) {
                // The browser's own caret can be ahead of the menu's. Leave it
                // alone unless the menu changed something.
                const moved = menu.caret !== caret || node.value !== item.value
                if (node.value !== item.value) node.value = item.value
                if (moved && document.activeElement === node) place(node, menu.caret)
            }
        })
        for (const [key, node] of nodes) if (!keep.has(key)) { node.remove(); nodes.delete(key) }
        caret = menu.caret
        if (fresh) set(mirror, "aria-describedby", menu.items.map((item, i) => item.kind === "Label" ? "lampText" + i : "").join(" ").trim())
    }
    function sync() {
        const before = state
        state = JSON.parse(decoder.decode(query(0)))
        reflect()
        dirty = true
        const active = document.activeElement
        const ours = !active || active === document.body || stage.contains(active)
        // Never pull the focus out of the notices below the game.
        if (!ours && before) return
        const target = state.playing ? canvas : nodes.get(state.menu.focus)
        if (target && target !== active) {
            writing = true
            target.focus({preventScroll: true})
            writing = false
            if (target.type === "text") place(target, state.menu.caret)
        }
    }
    // `painted` and `ringed` are the screen and the focus that the player last saw.
    let previous = null, owed = 0, painted = "", ringed = 0
    // Time up to an input belongs to what was open before it. A menu keeps it
    // until the next frame, so that a press lands where the picture shows it.
    function pass(time, frame = false) {
        const ms = previous === null ? 0 : Math.max(0, Math.round(time - previous))
        previous = previous === null ? time : previous + ms
        owed = state.playing ? ms : owed + ms
        if (!state.playing && !frame) return
        const due = owed
        owed = 0
        if (!api.lamp_advance(id, due)) return
        dirty = true
        // A lamp can open a dialogue. A moving menu moves its controls.
        // Play alone leaves the page and its focus as they are.
        if (!state.playing || !api.lamp_playing(id)) sync()
    }
    // Returns false if that time opened a menu. The input was not meant for it.
    function settle() {
        const playing = state.playing
        pass(performance.now())
        return state.playing === playing
    }
    function send(input) {
        if (!settle()) return false
        const data = encoder.encode(JSON.stringify(input))
        const changed = api.lamp_input(id, scratch, put(data))
        sync()
        keepSettings()
        return Boolean(changed)
    }
    // Scrolling belongs to the menu. A browser may still try to reveal a
    // focused element inside the clipped layer.
    mirror.addEventListener("scroll", () => { mirror.scrollTop = mirror.scrollLeft = 0 }, true)
    stage.addEventListener("scroll", () => { stage.scrollTop = stage.scrollLeft = 0 })

    const sides = {ArrowLeft: 0, ArrowRight: 1, ArrowUp: 2, ArrowDown: 3, KeyA: 0, KeyD: 1, KeyW: 2, KeyS: 3}
    const keys = {ArrowUp: "Up", ArrowDown: "Down", ArrowLeft: "Left", ArrowRight: "Right", Enter: "Accept", NumpadEnter: "Accept",
        Space: "Accept", Escape: "Back", Home: "Home", End: "End", PageUp: "PageUp", PageDown: "PageDown"}
    // Keys that are down, and those that were down when a menu opened.
    const pressed = new Set(), stale = new Set()
    window.addEventListener("keydown", event => { if (!event.repeat) { pressed.add(event.code); stale.delete(event.code) } }, true)
    window.addEventListener("keyup", event => { pressed.delete(event.code); stale.delete(event.code) }, true)
    function pause() {
        if (!settle()) return
        api.lamp_pause(id)
        sync()
    }
    menuButton.onclick = pause
    stage.addEventListener("keydown", event => {
        if (event.ctrlKey || event.altKey || event.metaKey || event.isComposing) return
        if (state.playing) {
            if (event.target === menuButton) return
            if (event.code === "Escape" || event.code === "Enter") { event.preventDefault(); if (!event.repeat) pause(); return }
            const side = sides[event.code]
            if (side === undefined) return
            event.preventDefault()
            if (!event.repeat && settle()) api.lamp_hold(id, side, true)
            return
        }
        const key = keys[event.code]
        if (!key) return
        const field = event.target.type === "text"
        if (field && /^(ArrowLeft|ArrowRight|Home|End|Space)$/.test(event.code)) return
        event.preventDefault()
        // A held Enter must not press a button that appears under it.
        if (event.repeat && (key === "Accept" || key === "Back" || stale.has(event.code))) return
        send({Key: {key}})
    })
    window.addEventListener("keyup", event => {
        if (sides[event.code] !== undefined && settle()) api.lamp_hold(id, sides[event.code], false)
        // Buttons act on key down. Stop the browser's own click on key up.
        if (!state.playing && event.code === "Space" && event.target.localName === "button") event.preventDefault()
    })

    let pointer = null
    function spot(event) {
        const r = canvas.getBoundingClientRect()
        return {x: Math.floor((event.clientX - r.left) * width / r.width), y: Math.floor((event.clientY - r.top) * height / r.height)}
    }
    canvas.addEventListener("pointerdown", event => {
        if (pointer !== null || event.button !== 0) return
        // Keep the focus on the control that the menu chose.
        event.preventDefault()
        pointer = event.pointerId
        canvas.setPointerCapture(pointer)
        send({Down: {...spot(event), touch: event.pointerType !== "mouse"}})
    })
    canvas.addEventListener("pointermove", event => {
        if (event.pointerId === pointer) send({Move: spot(event)})
    })
    canvas.addEventListener("pointerup", event => {
        if (event.pointerId !== pointer) return
        pointer = null
        send({Up: spot(event)})
        const node = document.activeElement
        if (!state.playing && node?.dataset?.kind === "Field" && node !== composing) place(node, state.menu.caret, true)
    })
    for (const name of ["pointercancel", "lostpointercapture"]) canvas.addEventListener(name, event => {
        if (event.pointerId !== pointer) return
        pointer = null
        send("Cancel")
    })
    canvas.addEventListener("mousedown", event => event.preventDefault())
    canvas.addEventListener("wheel", event => {
        if (state.playing) return
        event.preventDefault()
        const unit = event.deltaMode === 1 ? 24 : event.deltaMode === 2 ? stage.clientHeight : 1
        send({Wheel: {...spot(event), by: Math.round(event.deltaY * unit * density)}})
    }, {passive: false})

    function rest() {
        api.lamp_release(id)
        held.clear()
        pressed.clear()
        previous = null
    }
    window.addEventListener("blur", rest)
    document.addEventListener("visibilitychange", rest)

    // Standard mapping: A accepts, B goes back, Start opens the menu and the
    // shoulder buttons step through the controls.
    const actions = {0: "Accept", 1: "Back", 4: "Previous", 5: "Next", 12: "Up", 13: "Down", 14: "Left", 15: "Right"}
    const held = new Map()
    function padState() {
        const now = new Set()
        let list = []
        try { list = navigator.getGamepads?.() ?? [] } catch {}
        for (const pad of list) {
            if (!pad?.connected || pad.mapping !== "standard") continue
            for (const code of [0, 1, 4, 5, 9, 12, 13, 14, 15]) if (pad.buttons[code]?.pressed) now.add(code)
            const [x = 0, y = 0] = pad.axes
            if (Math.max(Math.abs(x), Math.abs(y)) > .5) now.add(Math.abs(x) > Math.abs(y) ? (x < 0 ? 14 : 15) : y < 0 ? 12 : 13)
        }
        return now
    }
    function pollPads(time) {
        if (!document.hasFocus()) return
        const now = padState()
        for (const code of [...held.keys()]) if (!now.has(code)) {
            held.delete(code)
            if (code >= 12) api.lamp_hold(id, [2, 3, 0, 1][code - 12], false)
        }
        const fresh = new Set([...now].filter(code => !held.has(code))), before = shown
        // A press before the first picture of a screen was not meant for it.
        for (const code of fresh) held.set(code, shown === painted ? time + 400 : Infinity)
        if (shown !== painted) return
        for (const code of now) {
            // One button can open a screen. The others belong to the old one.
            if (shown !== before) return
            if (!fresh.has(code)) {
                if (state.playing || code < 12 || time < held.get(code)) continue
                held.set(code, time + 120)
            }
            if (state.playing) {
                if (code === 9) pause()
                else if (code >= 12) api.lamp_hold(id, [2, 3, 0, 1][code - 12], true)
            } else if (code === 9) send({Key: {key: "Back"}})
            // The focus can move between two frames. A presses what the picture shows.
            else if (code === 0 && state.menu.focus !== ringed) continue
            else send({Key: {key: actions[code], pad: true}})
        }
    }

    function frame(time) {
        try {
            // Buttons act on the last picture of a menu, before it moves on. The
            // game moves first, because its time passed before the press.
            const playing = state.playing
            if (playing) pass(time, true)
            pollPads(time)
            if (!playing) pass(time, true)
            if (dirty && width) {
                if (!api.lamp_paint(id, pixels, width * height)) throw Error("Cannot paint")
                context.putImageData(new ImageData(new Uint8ClampedArray(api.memory.buffer, pixels, width * height * 4), width, height), 0, 0)
                dirty = false
                painted = shown
                ringed = state.playing ? 0 : state.menu.focus
            }
            requestAnimationFrame(frame)
        } catch (error) { failure(); throw error }
    }
    new ResizeObserver(resize).observe(stage)
    resize()
    sync()
    el("boot").hidden = true
    requestAnimationFrame(frame)
}

el("credits").textContent = el("notices").textContent
try {
    const {instance} = await WebAssembly.instantiate(decode64(el("module").textContent))
    start(instance.exports)
} catch (error) { failure(); throw error }
