const byId = id => document.getElementById(id)
const canvas = document.querySelector("canvas"), context = canvas.getContext("2d")
const pad = Array.from(byId("pad").children)
const keys = new Map(), pressed = new Set(), sessions = new Map()
let active, create, playing = false, frame, previous
// A read can outlive a second open, a round trip between games or even a
// whole trial. Only its own ticket may replace the selection or show an error.
let pendingRead

function message(text = "", error = false) {
    byId("notice").textContent = text
    byId("notice").classList.toggle("error", error)
}

function eventLabel(mark, report) {
    const level = mark.value === report.room ? report.level : report.destination
    switch (mark.kind) {
        case 1: return "Lantern lit"
        case 2: return "All lanterns lit"
        case 3: return "Jump " + mark.value
        case 4: return "Landed at Y " + mark.value
        case 5: return mark.value === 1 ? "Fell" : "Reached the beacon"
        case 100: return "Entered " + level
        case 101: return "Door to " + level
        case 102: return "Restarted " + level
        case 103: return "Unloaded " + level
    }
}

function events(r) {
    const key = JSON.stringify([active.game, r.recent])
    if (byId("events").dataset.list === key) return
    byId("events").dataset.list = key
    byId("events").replaceChildren(...r.recent.map(mark => {
        const item = document.createElement("li")
        const at = document.createElement("b"), label = document.createElement("span")
        at.textContent = mark.boundary
        label.textContent = eventLabel(mark, r)
        if (mark.kind === 100) item.className = "arrival"
        item.append(at, label)
        return item
    }))
}

function controls(r) {
    const trial = r.trial
    const pending = Boolean(active.pending)
    const limit = trial ? r.limit : r.end
    const stopped = r.at.boundary >= limit || (trial && !["Flying", "Running"].includes(r.outcome))
    const replay = !trial && stopped
    byId("playLabel").textContent = playing ? "Pause" : replay ? "Replay" : "Play"
    byId("playIcon").setAttribute("d", playing ? "M6 5h4v14H6zM14 5h4v14h-4z" : "M6 4l13 8-13 8Z")
    byId("play").disabled = pending || (stopped && !replay) || !limit
    byId("step").disabled = pending || stopped || playing
    byId("branchAction").hidden = trial
    byId("branchAction").disabled = r.at.boundary >= r.limit
    byId("discard").hidden = !trial
    byId("stops").hidden = trial || !r.stops.length
    byId("back").hidden = r.stops.length < 2
    byId("trial").hidden = !trial
    byId("enter").disabled = !r.can_enter || r.at.boundary >= r.limit
    byId("load").disabled = byId("enter").disabled
    byId("load").hidden = pending
    byId("cancel").hidden = !pending
    byId("restart").disabled = pending || r.at.boundary >= r.limit
    byId("open").disabled = trial
    byId("demo").hidden = !active.imported || trial
    const held = [...keys.values()]
    for (const button of pad) {
        button.disabled = pending || stopped
        button.classList.toggle("held", held.includes(button.dataset.key))
    }
    const hint = byId("hint")
    hint.classList.toggle("ready", r.can_enter)
    if (pending) hint.textContent = "Layout ready. Enter to load the art and switch levels, or cancel to stay here."
    else if (!trial) hint.textContent = r.can_enter
        ? "At the door to " + r.destination + ". Step through the recording or take control."
        : "Play the recording at quarter speed. Take control to try a different route."
    else if (r.at.boundary >= r.limit) hint.textContent = "Recording full. Save this trial or discard it to return."
    else if (stopped) hint.textContent = "Restart the level to play again. The original recording is still available."
    else if (r.can_enter) hint.textContent = "Press E to enter " + r.destination + ". Prepare lets you try loading and cancelling first."
    else hint.textContent = (active.game === 1 ? "Move with the arrows or WASD." : "Use ← and → to run. Press ↑ to jump.") +
        " Play pauses at the door. Press P to pause or resume."
}

function draw(r = active.session.query()) {
    active.report = r
    if (canvas.width !== r.width || canvas.height !== r.height) {
        canvas.width = r.width
        canvas.height = r.height
    }
    canvas.setAttribute("aria-label", r.level + " at boundary " + r.at.boundary)
    context.putImageData(new ImageData(active.session.paint(), r.width, r.height), 0, 0)
    byId("level").textContent = r.level
    byId("branch").textContent = r.trial ? "Trial from " + r.selected : active.imported ? "Opened run" : "Original"
    byId("branch").classList.toggle("trial", r.trial)
    byId("at").textContent = r.at.boundary
    byId("end").textContent = "/ " + (r.trial ? r.limit : r.end)
    byId("seek").max = r.trial ? r.limit : r.end
    byId("seek").value = r.at.boundary
    byId("seek").disabled = r.trial
    byId("destination").textContent = r.destination
    byId("outcome").textContent = r.outcome
    const key = ({entity}) => entity.birth_run + " / " + entity.serial
    byId("playerKey").textContent = key(r.rows[0])
    byId("levelKey").textContent = key(r.rows.find(row => row.field === 1 && row.value.Asset))
    byId("score").textContent = r.progress + (active.game === 1 ? " / 3" : "")
    byId("position").textContent = r.x + ", " + r.y + " px"
    byId("comparison").hidden = !r.trial
    if (r.trial) {
        const same = r.same
        byId("comparison").textContent = !same ? "Beyond the original run. No comparison available."
            : same.inputs && same.fields && same.facts ? "Inputs, fields and events match the original here."
            : same.values && !same.fields ? "Field values match. Level objects have new birth keys."
            : [same.inputs ? "Same input" : "New input", same.fields ? "same fields" : "changed fields",
               same.facts ? "same events" : "changed events"].join(", ") + "."
    }
    events(r)
    controls(r)
}

function pause() {
    // Choosing a game, seeking, editing and opening all pause first.
    pendingRead = null
    playing = false
    cancelAnimationFrame(frame)
    keys.clear()
    pressed.clear()
    active.session.clock(-1)
    controls(active.report)
}

// Keep taps that begin and end between frames. Jump is a press edge, so
// continuing to hold Up cannot jump a second time on landing.
function input() {
    const held = [...keys.values(), ...pressed]
    const jump = pressed.has("ArrowUp")
    pressed.clear()
    return (held.includes("ArrowLeft") ? 1 : 0) | (held.includes("ArrowRight") ? 2 : 0) |
        (active.game === 2 ? jump ? 4 : 0 : (held.includes("ArrowUp") ? 4 : 0) | (held.includes("ArrowDown") ? 8 : 0))
}

function advance() {
    pendingRead = null
    const r = active.report, s = active.session
    const ok = r.trial ? s.move(input()) : s.step()
    if (!ok) { pause(); return }
    const next = s.query()
    active.report = next
    if (r.trial ? (!r.can_enter && next.can_enter) || next.at.boundary === next.limit ||
        !["Flying", "Running"].includes(next.outcome) : next.at.boundary === next.end) pause()
}

function schedule() {
    // A cancelled callback belongs to the old interval even after resume.
    const id = requestAnimationFrame(now => {
        if (playing && frame === id) animate(now)
    })
    frame = id
}

function animate(now) {
    // The first frame timestamp can precede the Play click.
    const us = Math.max(previous, Math.round(now * 1000))
    const elapsed = us - previous
    previous = us
    const due = active.session.clock(elapsed * 1000)
    for (let i = 0; i < due && playing; i++) advance()
    if (due) draw(active.report)
    if (playing) schedule()
}

function play() {
    if (playing || active.pending) return
    pendingRead = null
    const {session, report} = active
    if (!report.trial && report.at.boundary === report.end) {
        if (!session.seek(0)) return
        draw()
    }
    message()
    playing = true
    previous = Math.round(performance.now() * 1000)
    schedule()
    controls(active.report)
}

function toggle() {
    if (playing) pause()
    else if (!byId("play").disabled) play()
}

function seek(at) {
    pause()
    if (!active.session.seek(at)) return message("Boundary unavailable.", true)
    message()
    draw()
}

function edit(operation) {
    pause()
    const ok = operation(active.session)
    message(ok ? "" : "The change was refused. Your current level is still available.", !ok)
    draw()
}

function enter() {
    if (byId("enter").disabled) return
    edit(s => {
        if (!active.pending) return s.enter()
        const load = active.pending
        active.pending = null
        if (load.complete(load.art) && load.commit()) return true
        load.cancel()
        return false
    })
}

function choose(game, replacement) {
    if (active) pause()
    if (replacement) {
        sessions.get(game)?.session.close()
        sessions.set(game, replacement)
    }
    if (!sessions.has(game)) {
        const session = create(game)
        const first = session.query().stops[0]
        if (first !== undefined) session.seek(first)
        sessions.set(game, {game, session})
    }
    active = sessions.get(game)
    const mote = game === 1
    byId("mote").setAttribute("aria-pressed", String(mote))
    byId("crossing").setAttribute("aria-pressed", String(!mote))
    byId("player").textContent = mote ? "Spirit" : "Courier"
    byId("scoreLabel").textContent = mote ? "Lanterns lit" : "Jumps"
    byId("down").hidden = !mote
    byId("up").textContent = mote ? "↑" : "Jump"
    byId("up").classList.toggle("jump", !mote)
    byId("up").setAttribute("aria-label", mote ? "Up" : "Jump")
    message()
    draw()
}

function press(source, key) {
    if (!active.report.trial || active.pending || keys.has(source) || byId("play").disabled) return
    if (![...keys.values()].includes(key)) pressed.add(key)
    keys.set(source, key)
    if (!playing) play()
}

function bind() {
    byId("mote").onclick = () => choose(1)
    byId("crossing").onclick = () => choose(2)
    byId("play").onclick = toggle
    byId("step").onclick = () => { advance(); draw(active.report) }
    byId("seek").oninput = e => seek(Number(e.target.value))
    byId("first").onclick = () => seek(active.report.stops[0])
    byId("back").onclick = () => seek(active.report.stops[1])
    byId("branchAction").onclick = () => edit(s => s.branch())
    byId("discard").onclick = () => edit(s => {
        if (!s.discard()) return false
        active.pending = null
        return true
    })
    byId("enter").onclick = enter
    byId("restart").onclick = () => edit(s => s.restart())
    byId("load").onclick = () => edit(s => {
        const load = s.load(active.report.at.boundary)
        if (!load?.complete(load.layout)) { load?.cancel(); return false }
        active.pending = load
        return true
    })
    byId("cancel").onclick = () => edit(() => {
        if (!active.pending.cancel()) return false
        active.pending = null
        return true
    })
    byId("save").onclick = () => {
        pause()
        const href = URL.createObjectURL(new Blob([active.session.save()], {type: "application/octet-stream"}))
        const a = document.createElement("a")
        a.href = href
        a.download = (active.game === 1 ? "mote" : "crossing") + (active.report.trial ? "-trial" : "-run") + ".fwrn"
        a.click()
        setTimeout(() => URL.revokeObjectURL(href), 10000)
    }
    byId("open").onclick = () => { pause(); byId("file").click() }
    byId("file").onchange = async event => {
        const [file] = event.target.files
        event.target.value = ""
        if (!file || active.report.trial) return
        const ticket = Symbol()
        pendingRead = ticket
        try {
            if (!file.size || file.size > 4*1024*1024) throw new Error("Invalid size")
            const bytes = new Uint8Array(await file.arrayBuffer())
            if (pendingRead !== ticket) return
            const game = active.game
            const session = create(game, bytes)
            choose(game, {game, session, imported: true})
        } catch {
            if (pendingRead === ticket) message("Could not verify this run. Check the game and content version.", true)
        }
    }
    byId("demo").onclick = () => {
        const game = active.game
        const session = create(game)
        session.seek(session.query().stops[0])
        choose(game, {game, session})
    }
    for (const button of pad) {
        button.onpointerdown = e => {
            if (e.button !== 0) return
            button.setPointerCapture(e.pointerId)
            press(e.pointerId, button.dataset.key)
        }
        button.onlostpointercapture = e => keys.delete(e.pointerId)
        button.oncontextmenu = e => e.preventDefault()
        button.onclick = e => {
            if (e.detail) return
            pause()
            pressed.add(button.dataset.key)
            advance()
            draw(active.report)
        }
    }
    const directions = {KeyA: "ArrowLeft", KeyD: "ArrowRight", KeyW: "ArrowUp", KeyS: "ArrowDown"}
    window.addEventListener("keydown", e => {
        if (e.altKey || e.ctrlKey || e.metaKey || e.target.tagName === "INPUT") return
        if (e.code === "KeyP" && !e.repeat) toggle()
        if (!active.report.trial) return
        if (e.code === "KeyE" && !e.repeat) enter()
        if (e.code === "KeyR" && !e.repeat && !byId("restart").disabled) byId("restart").click()
        const key = directions[e.code] ?? e.code
        if (!key.startsWith("Arrow") || (key === "ArrowDown" && active.game === 2)) return
        e.preventDefault()
        if (!e.repeat) press(e.code, key)
    })
    window.addEventListener("keyup", e => keys.delete(e.code))
    window.addEventListener("blur", pause)
    document.addEventListener("visibilitychange", () => { if (document.hidden) pause() })
}

try {
    const wasm = Uint8Array.from(atob(byId("module").textContent), c => c.charCodeAt(0))
    create = await createDoors(wasm)
    choose(1)
    bind()
    byId("boot").hidden = true
    document.querySelector("main").hidden = false
} catch {
    byId("boot").textContent = "Could not open the bundled game. Rebuild the offline page."
}
