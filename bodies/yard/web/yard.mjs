const item = id => document.getElementById(id)
const canvas = document.querySelector("canvas")
const ctx = canvas.getContext("2d", {alpha: false})
const update = (node, text) => { if (node.textContent !== text) node.textContent = text }

function failure() {
    item("boot").hidden = false
    update(item("boot"), "The scrapyard stopped. Reopen the page to try again.")
}

function start(api) {
    api.__wasm_call_ctors()
    const FIELDS = 15
    const id = api.yard_new()
    const facts = api.blood_alloc(4 * FIELDS, 16) >>> 0
    if (!id || !facts) throw Error("Cannot start")
    function read() {
        if (!api.yard_info(id, facts, FIELDS)) throw Error("Missing session")
        const [width, height, most, tick, end, film, rolling, full, kept, split, aim, shots, rung, held, pairs] =
            new Uint32Array(api.memory.buffer, facts, FIELDS)
        return {width, height, most, tick, end, film, rolling, full, kept, split, aim, shots, rung, held, pairs}
    }
    const {width, height, most} = read()
    const scratch = api.blood_alloc(Math.max(4 * width * height, most), 16) >>> 0
    if (!scratch) throw Error("Cannot allocate buffers")
    canvas.width = width
    canvas.height = height

    let last = 0
    let dirty = true
    let moved = false
    let state = read()
    function notice(text, failed = false) {
        item("notice").classList.toggle("error", failed)
        update(item("notice"), text)
    }

    function paint() {
        const before = state
        state = read()
        if (!api.yard_paint(id, scratch, width * height)) throw Error("Cannot paint")
        // Wasm growth detaches old views, so make a fresh one for each picture.
        ctx.putImageData(new ImageData(new Uint8ClampedArray(api.memory.buffer, scratch, 4 * width * height), width, height), 0, 0)
        const {tick, end, film, rolling, full, kept, split} = state
        update(item("mode"), film ? "Recording" : full ? "Run full" : "Live")
        item("mode").classList.toggle("film", !!film)
        const active = document.activeElement
        update(item("watch"), film ? "Back to live" : "Watch run")
        item("watch").disabled = !film && !end
        update(item("roll"), rolling ? "Stop" : "Roll")
        item("roll").disabled = !film || tick === end
        item("take").disabled = !film || tick === end && full
        const range = item("tick")
        range.disabled = !film
        range.max = end
        range.value = tick
        range.setAttribute("aria-valuetext", "Tick " + tick + " of " + end)
        update(item("position"), tick + " / " + end)
        for (const button of controls) button.disabled = !!film || !!full
        controls[3].disabled ||= !state.held
        update(item("aim"), state.aim + "°")
        update(item("shots"), String(state.shots))
        update(item("pairs"), state.pairs + (state.pairs === 1 ? " pair" : " pairs"))
        update(item("bell"), state.rung ? "Rung" : "Quiet")
        item("trade").disabled = !kept
        item("save").disabled = !end
        update(item("kept"), !kept ? "Watch a run, stop at any tick and play on from there. The first run stays whole." :
            "The other run has " + (kept - 1) + " ticks. " +
            (split ? "The two differ first at tick " + (split - 1) + "." : "The two are the same so far."))
        // News from play. A command shows another tick or run and says so itself.
        if (!film && !moved && !before.rung && state.rung) notice("The bell rang at tick " + tick + ".")
        if (!film && !moved && !before.full && full) notice("This run is full. Watch it, or start a new one.")
        // A button that switches itself off must not lose the keyboard's place.
        if (active instanceof HTMLButtonElement && active.disabled) canvas.focus({preventScroll: true})
        dirty = moved = false
    }

    // Each way to hold a control counts on its own. The last one lets go.
    const controls = [...document.querySelectorAll("[data-control]")]
    const holders = [new Set(), new Set(), new Set(), new Set()]
    function hold(control, holder, down) {
        const set = holders[control]
        const was = set.size !== 0
        if (down) set.add(holder)
        else set.delete(holder)
        const now = set.size !== 0
        if (now === was) return
        api.yard_hold(id, control, now)
        controls[control].classList.toggle("held", now)
    }
    function release() {
        holders.forEach((set, n) => { set.clear(); controls[n].classList.remove("held") })
        api.yard_let_go(id)
    }
    controls.forEach((button, n) => {
        button.addEventListener("pointerdown", event => {
            if (event.button !== 0 || button.disabled) return
            button.setPointerCapture(event.pointerId)
            hold(n, "p" + event.pointerId, true)
        })
        for (const type of ["pointerup", "pointercancel", "lostpointercapture"])
            button.addEventListener(type, event => hold(n, "p" + event.pointerId, false))
        // Enter, Space and assistive tools press a button once.
        button.addEventListener("click", event => {
            if (event.detail !== 0) return
            hold(n, "click", true)
            hold(n, "click", false)
        })
        button.addEventListener("contextmenu", event => event.preventDefault())
    })

    // A command can take longer than a frame. That time is not play.
    function command(done, text, refusal = "That did not work. Nothing changed.") {
        release()
        last = 0
        if (!done) return notice(refusal, true)
        notice(text)
        dirty = moved = true
    }
    // A long run takes a moment to check. Say so before the page waits for it.
    let busy = false
    async function check(work, text, refusal) {
        if (busy) return
        busy = true
        notice("Checking every tick…")
        await new Promise(done => requestAnimationFrame(() => setTimeout(done)))
        busy = false
        command(work(), text, refusal)
    }
    const seek = tick => command(api.yard_seek(id, tick), "")
    function watch() {
        if (read().film) return command(api.yard_leave(id), "Back to the live run.")
        check(() => api.yard_watch(id), "Every tick of this run replays to the same result.")
    }
    function roll() {
        api.yard_roll(id, !read().rolling)
        notice("")
        dirty = true
    }
    const keys = {ArrowUp: 0, KeyW: 0, ArrowDown: 1, KeyS: 1, Space: 2, KeyR: 3}
    canvas.addEventListener("keydown", event => {
        if (event.ctrlKey || event.altKey || event.metaKey) return
        const {film, tick, end} = read()
        if (film && ["ArrowLeft", "ArrowRight"].includes(event.code)) {
            event.preventDefault()
            const next = tick + (event.code === "ArrowLeft" ? -1 : 1)
            if (next >= 0 && next <= end) seek(next)
        } else if (event.code in keys) {
            event.preventDefault()
            if (event.repeat) return
            if (!film) hold(keys[event.code], event.code, true)
            else if (event.code === "Space") roll()
        }
    })
    canvas.addEventListener("keyup", event => { if (event.code in keys) hold(keys[event.code], event.code, false) })
    canvas.addEventListener("blur", () => { for (const code in keys) hold(keys[code], code, false) })
    canvas.addEventListener("pointerdown", () => canvas.focus({preventScroll: true}))

    item("watch").onclick = watch
    item("roll").onclick = roll
    item("tick").oninput = event => seek(Number(event.target.value))
    item("take").onclick = () => {
        const {tick} = read()
        command(api.yard_take_over(id), "You play on from tick " + tick + ". The earlier run stays whole.")
        canvas.focus({preventScroll: true})
    }
    item("trade").onclick = () => check(() => api.yard_trade(id), "Switched to the other run.")
    item("restart").onclick = () => command(api.yard_restart(id), "New run.")
    item("demo").onclick = () => {
        // Show the demo as a recording, so that it can roll at once.
        check(() => api.yard_demo(id) && api.yard_watch(id) && api.yard_seek(id, 0), "The demo is ready. Choose Roll.")
    }
    item("save").onclick = () => {
        const n = api.yard_save(id, scratch, most)
        if (n <= 0) return notice("Cannot save this run.", true)
        const link = document.createElement("a")
        link.href = URL.createObjectURL(new Blob([new Uint8Array(api.memory.buffer, scratch, n).slice()]))
        link.download = "scrapyard.fwrn"
        link.click()
        setTimeout(() => URL.revokeObjectURL(link.href), 1000)
        notice("Saved " + read().end + " ticks.")
    }
    item("open").onclick = () => item("file").click()
    item("file").onchange = async event => {
        const [file] = event.target.files
        if (!file) return
        const data = file.size <= most ? new Uint8Array(await file.arrayBuffer()) : new Uint8Array()
        event.target.value = ""
        check(() => {
            if (!data.length) return false
            new Uint8Array(api.memory.buffer, scratch, data.length).set(data)
            return api.yard_open(id, scratch, data.length)
        }, "Every tick of this file replays to the same result.", "This file is not a complete scrapyard recording. Nothing changed.")
    }
    const splinters = item("splinters")
    splinters.onchange = () => { api.yard_splinters(id, splinters.checked); dirty = true }
    splinters.checked = !matchMedia("(prefers-reduced-motion: reduce)").matches
    splinters.onchange()

    // Time stops and every control lets go while the page is out of sight.
    function away() { release(); last = 0 }
    document.addEventListener("visibilitychange", away)
    window.addEventListener("blur", away)
    function frame(now) {
        try {
            if (last && !document.hidden && api.yard_advance(id, Math.round(now) - last)) dirty = true
            last = Math.round(now)
            if (dirty) paint()
            requestAnimationFrame(frame)
        } catch (error) {
            failure()
            throw error
        }
    }
    item("boot").hidden = true
    requestAnimationFrame(frame)
}

try {
    item("credits").textContent = item("notices").textContent.trim()
    const code = Uint8Array.from(atob(item("module").textContent), c => c.charCodeAt(0))
    const {instance} = await WebAssembly.instantiate(code, {})
    start(instance.exports)
} catch (error) {
    failure()
    throw error
}
