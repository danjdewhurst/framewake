// Draw what the module paints, put the ring of the package over it, and pass keys on.
// No rule of a game or of the package is here.

const item = name => document.getElementById(name)
const update = (node, text) => { if (node.textContent !== text) node.textContent = text }
const plural = (n, word) => n.toLocaleString("en") + " " + word + (n === 1 ? "" : "s")
const WINDOW = 46, PIXELS = 480 * 270

function start(api) {
    const id = api.stretch_new(1), scratch = api.blood_alloc(PIXELS * 4, 16) >>> 0
    if (!id || !scratch) throw Error("Cannot start")
    const state = what => api.stretch_state(id, what)
    const pen = item("field").getContext("2d"), small = document.createElement("canvas")
    let game = 1, keys = 0, tapped = 0, before = Math.floor(performance.now() * 1000), drawn = "", listed = ""

    // --- The picture -----------------------------------------------------------------------
    function paint() {
        const wide = state(10), high = state(11), scale = item("field").width / wide
        if (!api.stretch_paint(id, scratch, PIXELS)) throw Error("Cannot paint")
        small.width = wide
        small.height = high
        small.getContext("2d").putImageData(new ImageData(new Uint8ClampedArray(api.memory.buffer, scratch, wide * high * 4), wide, high), 0, 0)
        pen.imageSmoothingEnabled = false
        pen.drawImage(small, 0, 0, item("field").width, item("field").height)
        const count = state(2), left = state(4)
        if (!left) return
        // The ring closes while the time of the streak runs out.
        const x = state(5) * scale, y = state(6) * scale, turn = left / WINDOW * 2 * Math.PI
        for (const [width, colour, to] of [[10, "#17143d", 2 * Math.PI], [5, "#ffd45e", turn]]) {
            pen.beginPath()
            pen.lineWidth = width
            pen.strokeStyle = colour
            pen.arc(x, y, 34, -Math.PI / 2, -Math.PI / 2 + to)
            pen.stroke()
        }
        pen.font = "700 28px system-ui, sans-serif"
        pen.textAlign = "center"
        pen.lineWidth = 7
        pen.strokeStyle = "#17143d"
        pen.fillStyle = "#ffd45e"
        const above = y > 90 ? y - 46 : y + 68
        pen.strokeText("×" + count, x, above)
        pen.fillText("×" + count, x, above)
    }
    function goal() {
        const end = state(7), count = state(2), best = state(3)
        const streak = count ? "Streak of " + count + ", and " + plural(state(4), "tick") + " to make it longer." : best ? "No streak now. The longest had " + best + "." : "No streak yet."
        if (end) return (end === 1 ? "The run is over, and you made it. " : "The run is over. Try again. ") + "The longest streak had " + best + "."
        if (state(0) >= 7200) return "Two minutes are over. Start again."
        return streak + " " + (matchMedia("(pointer: coarse)").matches ? game === 1 ? "Light the lanterns." : "Run, and jump over the gaps." : game === 1 ? "Light the lanterns with the arrow keys or WASD." : "Run with the arrow keys or A and D, and jump with Space.")
    }
    function ends() {
        const n = api.stretch_ends(id, scratch, PIXELS) >>> 0, all = [...new Uint32Array(api.memory.buffer, scratch, 2 * n)], key = game + ":" + all.join()
        if (key === listed) return
        listed = key
        item("list").replaceChildren(...Array.from({length: n}, (_, i) => {
            const [tick, long] = all.slice(2 * i, 2 * i + 2), row = document.createElement("li"), button = document.createElement("button")
            button.type = "button"
            button.append(Object.assign(document.createElement("span"), {textContent: "Tick " + tick}), Object.assign(document.createElement("span"), {textContent: "Streak of " + long}))
            button.onclick = () => look(tick - 1)
            row.append(button)
            return row
        }))
        item("none").hidden = n > 0
    }
    function show() {
        const now = [game, ...[0, 1, 7, 8, 9].map(state)].join()
        if (now === drawn) return
        drawn = now
        paint()
        update(item("goal"), goal())
        item("at").max = state(1)
        item("at").value = state(0)
        update(document.querySelector("output"), "Tick " + state(0).toLocaleString("en") + " of " + state(1).toLocaleString("en"))
        item("on").disabled = !state(8)
        item("back").disabled = !state(9)
        for (const button of document.querySelectorAll("[data-game]")) button.setAttribute("aria-pressed", String(Number(button.dataset.game) === game))
        ends()
        if (state(13) === -1) update(item("same"), "")
    }

    // --- Time and keys ------------------------------------------------------------------------
    let away = document.hidden
    function until(time) {
        const micros = Math.max(0, Math.floor(time * 1000) - before)
        before += micros
        if (away) return
        for (let left = micros; left > 0; left -= 0xffffffff) {
            api.stretch_pass(id, Math.min(left, 0xffffffff), keys, tapped)
            tapped = 0
        }
    }
    function frame(now) { until(now); show(); requestAnimationFrame(frame) }
    const KEYS = {ArrowLeft: 1, KeyA: 1, ArrowRight: 2, KeyD: 2, ArrowUp: 4, KeyW: 4, Space: 4, ArrowDown: 8, KeyS: 8}
    const held = new Set()
    const hold = () => { keys = [...held].reduce((all, code) => all | (KEYS[code] ?? Number(code)), 0) }
    addEventListener("keydown", event => {
        if (!KEYS[event.code] || event.ctrlKey || event.metaKey || event.altKey || event.target.closest("input, button, summary, pre, ol")) return
        event.preventDefault()
        until(event.timeStamp)
        if (!event.repeat) tapped |= KEYS[event.code]
        held.add(event.code)
        hold()
    })
    addEventListener("keyup", event => { until(event.timeStamp); held.delete(event.code); hold() })
    const release = () => { held.clear(); hold(); tapped = 0 }
    addEventListener("blur", event => { until(event.timeStamp); release() })
    document.addEventListener("visibilitychange", event => { until(event.timeStamp); away = document.hidden; release() })
    for (const button of document.querySelectorAll("#pad button")) {
        const key = button.dataset.key
        button.onpointerdown = event => { event.preventDefault(); button.setPointerCapture(event.pointerId); until(event.timeStamp); tapped |= Number(key); held.add(key); hold() }
        button.onpointerup = button.onpointercancel = button.onlostpointercapture = event => { until(event.timeStamp); held.delete(key); hold() }
        button.onclick = event => { if (!event.detail) { until(event.timeStamp); tapped |= Number(key) } }
        button.oncontextmenu = event => event.preventDefault()
    }

    // --- Controls --------------------------------------------------------------------------
    function look(tick) { until(performance.now()); api.stretch_look(id, tick); drawn = "" }
    function restart(next, demo) {
        until(performance.now())
        game = next
        api.stretch_restart(id, game, demo)
        tapped = 0
        drawn = ""
    }
    // The keys go to the game and not to the button.
    const free = () => document.activeElement?.blur()
    for (const button of document.querySelectorAll("[data-game]")) button.onclick = () => restart(Number(button.dataset.game), 1)
    item("at").oninput = () => look(Number(item("at").value))
    item("play").onclick = () => { restart(game, 0); free() }
    item("demo").onclick = () => restart(game, 1)
    item("on").onclick = () => { until(performance.now()); if (!api.stretch_again(id)) throw Error("Cannot go on"); drawn = ""; free() }
    item("back").onclick = () => { until(performance.now()); if (!api.stretch_back(id)) throw Error("Cannot go back"); drawn = "" }
    item("bare").onclick = () => {
        until(performance.now())
        const n = api.stretch_bare(id)
        show()
        update(item("same"), n < 0 ? "The game was not the same without it." : "The game did the same at " + (n === 1 ? "the one boundary" : "all " + n.toLocaleString("en") + " boundaries") + ", and its whole state was the same in " + plural(state(14), "save") + ". Nothing of the package is there.")
    }
    item("save").onclick = () => {
        until(performance.now())
        const size = api.stretch_save(id, scratch, 0) >>> 0, room = api.blood_alloc(size, 16) >>> 0
        api.stretch_save(id, room, size)
        const url = URL.createObjectURL(new Blob([new Uint8Array(api.memory.buffer, room, size).slice()]))
        Object.assign(document.createElement("a"), {href: url, download: (game === 1 ? "mote" : "crossing") + ".fwrn"}).click()
        setTimeout(() => URL.revokeObjectURL(url), 1000)
    }
    const about = JSON.parse(item("manifest").textContent)
    item("facts").replaceChildren(...[["Name", about.name], ["Version", about.version], ["Licence", about.licence], ["Capabilities", about.capabilities.join(", ") || "none"], ["Targets", about.targets.join(", ")]].flatMap(([name, text]) => [Object.assign(document.createElement("dt"), {textContent: name}), Object.assign(document.createElement("dd"), {textContent: text})]))
    item("boot").hidden = true
    requestAnimationFrame(frame)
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
