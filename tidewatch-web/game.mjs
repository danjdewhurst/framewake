const byId = id => document.getElementById(id)
const on = (id, fn) => byId(id).addEventListener("click", fn)
const text = (id, value) => { byId(id).textContent = value }
const two = n => String(n).padStart(2, "0")
const openDialog = () => document.querySelector("dialog[open]")
const reduced = matchMedia("(prefers-reduced-motion: reduce)")
const canvas = byId("view")
const controls = [...document.querySelectorAll("button[data-order]")]
const lamps = [...byId("lights").querySelectorAll("svg")]

function focusMap() { canvas.focus({preventScroll: true}) }

function download(data, name, type) {
    const a = document.createElement("a")
    const url = URL.createObjectURL(new Blob([data], {type}))
    a.download = name
    a.href = url
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 30000)
}

let fade
function message(value) {
    clearTimeout(fade)
    byId("flash").hidden = !value
    text("flash", value)
    if (value) fade = setTimeout(() => { byId("flash").hidden = true }, 2000)
}

function audioBank(game) {
    let audio, clips, muted = true, pending = 0
    const active = new Set()
    function stop() {
        ++pending
        for (const sound of active) sound.stop()
        active.clear()
    }
    // An asset edit only invalidates the playback cache. A device failure
    // belongs to the next playback attempt, never to the completed edit.
    function invalidate() {
        stop()
        clips = null
    }
    function prepare() {
        if (clips) return
        clips = Array.from({length: 6}, (_, i) => {
            const pcm = game.effect(i)
            // Allow two simultaneous voices. Scale only the playback copy.
            let peak = 0
            for (const sample of pcm) peak = Math.max(peak, Math.abs(sample))
            if (peak > 0.5) for (let j = 0; j < pcm.length; ++j) pcm[j] *= 0.5 / peak
            const clip = audio.createBuffer(1, pcm.length, 48000)
            clip.copyToChannel(pcm, 0)
            return clip
        })
    }
    async function ready() {
        if (!audio) audio = new AudioContext()
        prepare()
        if (audio.state !== "running") await audio.resume()
        if (audio.state !== "running") throw new Error()
    }
    const button = byId("sound")
    function setMuted(value) {
        muted = value
        if (muted) stop()
        button.title = muted ? "Enable sound" : "Mute sound"
        button.setAttribute("aria-label", button.title)
        button.setAttribute("aria-pressed", String(!muted))
        button.querySelector("use").setAttribute("href", muted ? "#off" : "#on")
    }
    on("sound", async () => {
        button.disabled = true
        try {
            if (muted) await ready()
            setMuted(!muted)
        } catch { message("Sound is unavailable on this device.") }
        finally { button.disabled = false }
    })
    function play(index) {
        if (muted || audio.state !== "running") return
        try { prepare(); emit(index) }
        catch {
            setMuted(true)
            message("Sound is unavailable on this device.")
        }
    }
    function emit(index) {
        if (active.size >= 2) {
            const oldest = active.values().next().value
            active.delete(oldest)
            oldest.stop()
        }
        const source = audio.createBufferSource()
        source.buffer = clips[index]
        source.connect(audio.destination)
        source.onended = () => active.delete(source)
        source.start()
        active.add(source)
    }
    async function preview(index) {
        stop()
        const wait = ready()
        const request = pending
        await wait
        if (pending === request) emit(index)
    }
    return {play, stop, invalidate, preview}
}

async function start() {
    const context = canvas.getContext("2d", {alpha: false})
    const image = context.createImageData(WIDTH, HEIGHT)
    const game = await createGame(decode64(byId("module").textContent))
    const art = byId("assets").textContent
    if (art) game.usePack(decode64(art))
    const sound = audioBank(game)
    const wins = new Set()
    const attempt = (run, turn = run.end) => ({run, turn})
    let active = attempt(game.run(0)), spare = null, replay = null
    let advancing = false, due = 0, startTime = null, lastClock = -1, loading = false
    const shown = () => replay ?? active
    const pose = () => shown().run.at(shown().turn)
    const names = Array.from({length: 5}, (_, i) => game.title(i))
    const busy = () => !!openDialog() || loading

    function draw(now) {
        const {run, turn} = shown()
        const elapsed = startTime === null ? Infinity : Math.max(0, now - startTime)
        const fraction = Math.min(1, elapsed / 165)
        const step = reduced.matches ? 24 : Math.round((1 - (1-fraction)**2) * 24)
        const clock = reduced.matches ? turn * 8 : Math.floor(now * 0.06)
        if (step === 24) startTime = null
        game.paint(run, turn, image.data, clock, step)
        context.putImageData(image, 0, 0)
        lastClock = clock
    }
    function animate(now) {
        if (replay && advancing && !busy() && now >= due) {
            replay.turn++
            due = now + 410
            if (replay.turn >= replay.run.end) advancing = false
            changed(true)
        }
        if (startTime !== null || (!busy() && !reduced.matches && now * 0.06 >= lastClock + 4)) draw(now)
        requestAnimationFrame(animate)
    }
    function instruction(row) {
        if (replay) return advancing ? "Watching a replay. Your voyage is unchanged." : "Scrub the route or return to your voyage."
        if (row[214] === 1) return "Safe in port. Select another district to sail again."
        if (row[214] === 2) return "Caught by a patrol. Undo a turn to try another route."
        if (row[214] === 3) return "Out of time. Undo a turn or restart from the Logbook."
        if (row[215] === 3) return "All lights aboard. Reach the green lighthouse."
        if (row[215] === 0 && row.includes(43)) return "Collect a gold lantern to open the striped gates."
        return "Collect three lanterns. Reach the green lighthouse."
    }
    function changed(moving = false) {
        // Another pointer may have changed the board during a swipe.
        drag = null
        const {run, turn} = shown()
        const row = pose(), status = row[214], score = row[215]
        const danger = turn % 2 === 1 && !status
        text("count", two(turn))
        text("score", score + " / 3")
        lamps.forEach((el, i) => el.classList.toggle("lit", i < score))
        text("guard", status ? ["", "Arrived", "Captured", "Time limit"][status] :
            danger ? "Patrol moves next" : "Patrol rests next")
        byId("watch").classList.toggle("danger", danger || status === 2)
        text("number", two(run.district + 1))
        text("name", names[run.district])
        text("objective", instruction(row))
        byId("objective").className = status === 1 ? "success" : status > 1 ? "danger" : ""
        byId("undo").disabled = !turn
        byId("redo").disabled = turn === run.end
        for (const el of controls) el.disabled = status !== 0
        for (const id of ["log", "district"]) byId(id).disabled = !!replay
        byId("controls").hidden = !!replay
        byId("replay").hidden = !replay
        text("mode", replay ? "Replay" : "Turn")
        byId("mode").classList.toggle("replaying", !!replay)
        byId("hint").hidden = true
        if (replay) {
            const b = byId("pauseReplay")
            b.querySelector("use").setAttribute("href", advancing ? "#pause" : "#play")
            b.setAttribute("aria-label", advancing ? "Pause replay" : "Play replay")
            byId("seek").max = run.end
            byId("seek").value = turn
            text("progress", turn + " / " + run.end)
        }
        message("")
        const now = performance.now()
        startTime = moving ? now : null
        draw(now)
        if (moving && turn) {
            const pickup = row[215] !== run.at(turn-1)[215]
            sound.play(status === 1 ? 3 : status === 2 ? 2 : pickup ? 1 : run.orders[turn-1] === "." ? 5 : 0)
            if (pickup && !status) message(score === 1 && run.at(0).includes(43) ? "Gates open" : "Lantern aboard")
        }
    }
    function finish() {
        const {turn, run} = active
        const status = pose()[214]
        if (status === 1) wins.add(run.district)
        text("outcome", status === 1 ? "Safe in port" : status === 2 ? "Patrol caught you" : "Out of time")
        text("details", names[run.district] + " · " + turn + " turns · " + pose()[215] + " of 3 lanterns")
        text("next", status === 1 ? run.district === 4 ? "Choose a district" : "Next district" : "Try again")
        byId("result").showModal()
    }
    function move(order) {
        if (busy() || replay || pose()[214]) return
        const {turn, run} = active
        if (run.orders[turn] === order) active.turn++
        else {
            let next
            try { next = game.run(run.district, run.orders.slice(0, turn) + order) }
            catch { sound.play(4); message("Route blocked"); return }
            // Keep the last displaced future until a different route is
            // branched or loaded. A rejected move never changes either line.
            if (turn < run.end) spare = active
            active = attempt(next)
        }
        changed(true)
        if (pose()[214]) finish()
    }
    function history(delta) {
        if (replay || busy()) return
        const turn = active.turn + delta
        if (turn < 0 || turn > active.run.end) return
        active.turn = turn
        changed()
    }
    function replace(next) {
        if (active.run.end) spare = active
        active = attempt(next)
        changed()
        focusMap()
    }
    function watch(run) {
        if (!run.end) return
        replay = attempt(run, 0)
        due = performance.now() + 650
        advancing = true
        changed()
        focusMap()
    }
    function pause() {
        if (advancing) { advancing = false; changed() }
        sound.stop()
    }
    on("pauseReplay", () => {
        if (!replay) return
        if (replay.turn === replay.run.end) replay.turn = 0
        advancing = !advancing
        due = performance.now() + 410
        changed()
    })
    byId("seek").oninput = event => {
        if (!replay) return
        advancing = false
        replay.turn = event.target.valueAsNumber
        changed()
    }
    function leave() {
        if (!replay) return
        pause()
        replay = null
        changed()
        focusMap()
    }
    on("leave", leave)
    window.addEventListener("blur", pause)
    document.addEventListener("visibilitychange", () => { if (document.hidden) pause() })

    function districts() {
        const list = byId("list")
        list.replaceChildren()
        for (let i = 0; i < 5; i++) {
            const b = document.createElement("button")
            const number = document.createElement("small")
            number.textContent = two(i + 1)
            b.append(number, names[i])
            b.classList.toggle("active", i === active.run.district)
            if (wins.has(i)) {
                const done = document.createElement("span")
                done.className = "won"
                done.textContent = "✓"
                b.append(done)
            }
            b.onclick = () => { byId("districts").close(); replace(game.run(i)) }
            list.append(b)
        }
        byId("districts").showModal()
    }
    on("district", districts)
    on("next", () => {
        byId("result").close()
        const i = active.run.district
        if (pose()[214] === 1 && i === 4) return districts()
        replace(game.run(i + (pose()[214] === 1 ? 1 : 0)))
    })
    on("review", () => { byId("result").close(); watch(active.run) })
    on("retry", () => { byId("result").close(); history(-1); focusMap() })
    for (const button of document.querySelectorAll(".close")) button.onclick = () => button.closest("dialog").close()
    on("help", () => { pause(); byId("directions").showModal() })

    const log = byId("logbook")
    const label = ({run, turn}) => names[run.district] + " · Turn " + turn + " of " + run.end
    workshop(game, sound, () => active, () => { draw(performance.now()); focusMap() })
    turnInspector(game, () => active, turn => {
        history(turn - active.turn)
        focusMap()
    })
    on("log", () => {
        text("summary", label(active))
        byId("inspectRun").disabled = !active.run.end
        byId("watchRun").disabled = !active.run.end
        byId("swap").hidden = !spare
        text("savedHint", "Save keeps the full voyage, including redo turns. Save frame captures the selected turn. " +
            (spare ? "Previous voyage in memory — " + label(spare) + ". " : "") +
            "Branching or replacing a voyage can replace the previous copy. Download it before closing.")
        log.showModal()
    })
    on("watchRun", () => { log.close(); watch(active.run) })
    on("solution", () => { log.close(); watch(game.demo(active.run.district)) })
    on("restart", () => { log.close(); replace(game.run(active.run.district)) })
    on("swap", () => {
        if (!spare) return
        const old = active
        active = spare
        spare = old
        log.close()
        changed()
        focusMap()
    })
    const stem = () => "tidewatch-" + two(active.run.district + 1)
    on("save", () => {
        log.close()
        download(game.save(active.run), stem() + ".json", "application/json")
    })
    on("image", () => {
        log.close()
        download(game.png(active.run, active.turn), stem() + "-" + active.turn + ".png", "image/png")
    })
    const file = byId("file")
    on("open", () => { if (!loading) { file.value = ""; file.click() } })
    file.onchange = async () => {
        const item = file.files[0]
        if (!item || loading) return
        loading = true
        log.close()
        const main = document.querySelector("main")
        main.inert = true
        try {
            if (item.size > MAX_BYTES) throw new Error("Choose a voyage up to 4,096 bytes.")
            replace(game.open(new Uint8Array(await item.arrayBuffer())))
        } catch (err) { message(err.message) }
        finally { loading = false; main.inert = false; focusMap() }
    }

    // A pointer click should leave Space available to wait. Keep focus on
    // buttons activated with the keyboard so Tab navigation still works.
    function action(button, run) {
        button.onclick = event => {
            if (event.detail) focusMap()
            run()
        }
    }
    action(byId("undo"), () => history(-1))
    action(byId("redo"), () => history(1))
    for (const button of controls) action(button, () => move(button.dataset.order))
    const keys = {ArrowUp: "N", ArrowRight: "E", ArrowDown: "S", ArrowLeft: "W",
        KeyW: "N", KeyD: "E", KeyS: "S", KeyA: "W", Space: "."}
    window.addEventListener("keydown", event => {
        if (busy() || event.metaKey || event.ctrlKey || event.altKey) return
        if (replay) {
            if (event.code === "Escape") leave()
            return
        }
        if (event.target.matches("input")) return
        if (event.code === "Space" && event.target.closest("button")) return
        const order = keys[event.code]
        if (!order && !["KeyZ", "KeyY"].includes(event.code)) return
        event.preventDefault()
        if (event.repeat) return
        focusMap()
        if (order) move(order)
        else history(event.code === "KeyZ" ? -1 : 1)
    })
    function direction(dx, dy) {
        if (Math.abs(dx) > Math.abs(dy)) return dx < 0 ? "W" : "E"
        return dy < 0 ? "N" : "S"
    }
    function towards(event) {
        const rect = canvas.getBoundingClientRect()
        const x = Math.floor((event.clientX - rect.x) / rect.width * 19)
        const y = Math.floor((event.clientY - rect.y) / rect.height * 11)
        const here = pose()[209], dx = x - here % 19, dy = y - Math.floor(here / 19)
        if (!dx && !dy) return null
        return direction(dx, dy)
    }
    const hint = byId("hint")
    let drag
    canvas.onpointermove = event => {
        if (event.pointerType !== "mouse" || replay || busy() || pose()[214]) return
        const order = towards(event)
        if (!order) { hint.hidden = true; return }
        const spot = pose()[209] + {N: -19, E: 1, S: 19, W: -1}[order]
        hint.style.left = (spot % 19 * 100 / 19) + "%"
        hint.style.top = (Math.floor(spot / 19) * 100 / 11) + "%"
        hint.classList.toggle("blocked", [35, 43].includes(pose()[spot]))
        hint.hidden = false
    }
    canvas.onpointerleave = () => { hint.hidden = true }
    // Chrome can treat a fast swipe as a fling and consume the next tap.
    // Only the board handles touch gestures itself. Keep button clicks native.
    canvas.addEventListener("touchstart", event => event.preventDefault(), {passive: false})
    canvas.onpointerdown = event => {
        if (drag || replay || busy() || event.button !== 0) return
        canvas.setPointerCapture(event.pointerId)
        drag = {id: event.pointerId, x: event.clientX, y: event.clientY}
    }
    canvas.onlostpointercapture = event => { if (event.pointerId === drag?.id) drag = null }
    canvas.onpointerup = event => {
        if (event.pointerId !== drag?.id) return
        const x = event.clientX - drag.x, y = event.clientY - drag.y
        drag = null
        const order = Math.hypot(x, y) > 14 ? direction(x, y) : towards(event)
        if (order) move(order)
    }

    changed()
    byId("boot").hidden = true
    document.querySelector("main").hidden = false
    requestAnimationFrame(animate)
}
start().catch(() => {
    byId("boot").hidden = true
    document.querySelector("main").hidden = true
    byId("startup").hidden = false
})
