// The bundle also supplies the engine, movement formatter, rule fields and packer.
const $ = id => document.getElementById(id)
const all = selector => Array.from(document.querySelectorAll(selector))
const equal = (a, b) => a.length === b.length && a.every((n, i) => b[i] === n)
// A full pack can exceed the browser's argument limit in a single call.
function base64(bytes) {
    let data = ""
    for (let i = 0; i < bytes.length; i += 16384)
        data += String.fromCharCode(...bytes.subarray(i, i + 16384))
    return btoa(data)
}
const decode = text => Uint8Array.from(atob(text), c => c.charCodeAt(0))
const pressed = (button, on) => button.setAttribute("aria-pressed", String(!!on))
const clamp = (n, max) => Math.max(0, Math.min(max, n))

function icon(id, name, label) {
    const button = $(id)
    button.querySelector("use").setAttribute("href", "#i-" + name)
    button.setAttribute("aria-label", label)
    button.title = label
}

function audioBank(w) {
    const sound = createEffects(w, 5, SAMPLE_RATE)
    function unavailable() {
        sound.quiet()
        icon("audio", "mute", "Turn sound on")
        $("audio").title = "Sound unavailable"
        $("audio").disabled = true
    }
    $("audio").onclick = async () => {
        try {
            const enabled = await sound.toggle({suspend: true, confirmation: 4})
            if (enabled === undefined) return
            if (enabled) icon("audio", "speaker", "Turn sound off")
            else icon("audio", "mute", "Turn sound on")
        } catch {
            unavailable()
        }
    }
    return {...sound, reload() {
        try { sound.reload() } catch { unavailable() }
    }}
}

const labels = ["Recording ends", "Delivered", "Fell", "Timed out"]
const fields = ["Position X", "Position Y", "Velocity X", "Velocity Y", "Ground contact",
    "Ceiling contact", "Wall contact", "Jump", "Grace", "Buffer", "Facing", "Stamps", "Status"]
const names = ["Empty", "Grass", "Blooms", "Soil", "Rock", "Stamp"]
const seedValid = value => typeof value === "string" && /^[0-9]{1,20}$/.test(value) && BigInt(value) < (1n << 64n)
const sameRules = (a, b) => Object.keys(a).every(key => a[key] === b[key])

function restore(w, data) {
    if (![0, 1].includes(data.side) || !Number.isInteger(data.tick)) return false
    if (Object.hasOwn(data, "aRoute") || Object.hasOwn(data, "bRoute")) {
        return (data.seed === null || seedValid(data.seed)) &&
            w.openRoute(decode(data.aRoute)) && w.loadRoute(decode(data.bRoute))
    }
    // The first workshop format stored only terrain and buttons.
    return seedValid(data.seed) && w.open(decode(data.aMap), decode(data.aKeys)) &&
        w.loadMap(decode(data.bMap)) && w.record(decode(data.bKeys))
}

async function start() {
    const module = $("wasm").textContent, code = $("code").textContent
    const template = JSON.parse($("pageSource").textContent)
    const w = await createWorkshop(decode(module))
    let assets = JSON.parse($("assets").textContent)
    if (assets !== null && (typeof assets !== "string" || assets.length > 4 * Math.ceil(MAX_PACK_BYTES / 3) ||
        !w.loadAssets(decode(assets)))) throw new Error("Cannot load Windpost assets.")
    const sound = audioBank(w)
    const demo = w.keys(0)
    let side = 1, tick = 46, seed = "42", previous = null, previousRules = null
    const data = JSON.parse($("project").textContent)
    if (data !== null) {
        if (!restore(w, data)) throw new Error("Cannot restore the saved workshop.")
        side = data.side
        tick = data.tick
        seed = data.seed
        w.state(side, tick)
    }

    const screen = $("screen"), ctx = screen.getContext("2d", {alpha: false})
    const frame = ctx.createImageData(WIDTH, HEIGHT)
    const overlay = $("preview").getContext("2d")
    const mini = $("mini").getContext("2d")
    const atlas = document.createElement("canvas")
    atlas.width = 5 * CELL
    atlas.height = CELL
    atlas.getContext("2d").putImageData(new ImageData(w.brushes(), atlas.width, CELL), 0, 0)
    const brushes = all("[data-brush]"), masks = all("[data-bit]"), pad = all("[data-key]")
    for (const el of brushes) {
        const brush = Number(el.dataset.brush)
        if (brush) el.querySelector("canvas").getContext("2d").drawImage(atlas, (1 - brush) * CELL, 0)
        el.onclick = () => choose(brush)
    }
    let state, maps, keys, rules, missedJump, markerKey
    let running = false, live = false, ready = false, from = 0, last = null, request = 0
    let camera = 0, follow = true, flags = 0, tool = "terrain"
    let brush = 1, cursor = null, stroke = null, panPointer = null, timer
    const sources = new Map()
    const canEdit = () => side === 1 && !running
    const canPaint = () => canEdit() && tool === "terrain"
    const showRules = ruleControls((key, value) => retune({...rules[1], [key]: value}))
    // FWTM v1. Blood validates the file before the host reads the frame numbers.
    const tile = (x, y) => maps[live ? 1 : side][36 + 3 * (y * COLUMNS + x)]
    function notice(message) {
        clearTimeout(timer)
        $("notice").hidden = !message
        $("notice").textContent = message
        if (message) timer = setTimeout(() => { $("notice").hidden = true }, 3500)
    }

    function refresh(remember = false) {
        stopSearch()
        sound.quiet()
        w.resetClock()
        maps = [w.map(0), w.map(1)]
        const trial = w.keys(1)
        if (remember && !equal(keys[1], trial)) previous = keys[1]
        keys = [w.keys(0), trial]
        const next = w.rules(1)
        if (remember && !sameRules(rules[1], next)) previousRules = rules[1]
        rules = [w.rules(0), next]
        // Offer the demo repairs only when this trial still misses that ledge.
        missedJump = equal(trial, demo) && w.state(1, 0).end === 60 &&
            w.explain(1, 46).walked_off && w.explain(1, 51).jump === "none"
        tick = Math.min(tick, w.state(side, 0).end)
        markerKey = null
        draw()
    }

    function markers() {
        const key = live ? "live" : side
        if (key === markerKey) return
        markerKey = key
        const dots = []
        if (!live) {
            for (let i = 0; i < state.end; ++i) {
                if (keys[side][i] & 4) {
                    const dot = document.createElement("i")
                    dot.style.left = i / state.end * 100 + "%"
                    dots.push(dot)
                }
            }
        }
        $("markers").replaceChildren(...dots)
    }

    function overview() {
        mini.clearRect(0, 0, 800, 48)
        for (let y = 0; y < ROWS; ++y) {
            for (let x = 0; x < COLUMNS; ++x) {
                const id = tile(x, y)
                if (!id) continue
                if (id === 5) {
                    mini.fillStyle = "#e9a527"
                    mini.fillRect(x * 10 + 2, y * 3 - 4, 6, 6)
                } else {
                    mini.fillStyle = id < 3 ? "#258777" : "#849b8c"
                    mini.fillRect(x * 10, y * 3, 10, 3)
                }
            }
        }
        mini.fillStyle = "#e34930"
        mini.fillRect(clamp(Math.round((state.x + 5) * 10 / CELL) - 4, 792), clamp(state.y * 3 / CELL - 8, 37), 8, 11)
        $("viewport").style.left = camera / (COLUMNS * CELL) * 100 + "%"
        $("pan").value = camera
        pressed($("follow"), follow)
    }

    function preview() {
        overlay.clearRect(0, 0, WIDTH, HEIGHT)
        const target = $("target")
        const left = 9 * CELL - camera
        target.hidden = !canPaint() || stroke || left < 0 || left + CELL > WIDTH ||
            tile(9, 10) !== 0 || !missedJump
        target.style.left = left / WIDTH * 100 + "%"
        if (canPaint() && cursor) {
            const {x, y} = cursor
            $("cellNote").textContent = "Cell (" + x + ", " + y + ") · " + names[tile(x, y)]
            overlay.globalAlpha = .76
            for (const cell of stroke ? stroke.cells.values() : [cursor]) {
                const px = cell.x * CELL - camera, py = cell.y * CELL
                if (brush) overlay.drawImage(atlas, (brush - 1) * CELL, 0, CELL, CELL, px, py, CELL, CELL)
                else {
                    overlay.fillStyle = "#ff625e"
                    overlay.fillRect(px, py, CELL, CELL)
                }
                overlay.strokeStyle = "#132f44"
                overlay.strokeRect(px + .5, py + .5, CELL - 1, CELL - 1)
            }
            overlay.globalAlpha = 1
            if (x === 9 && y === 10) target.hidden = true
        } else {
            $("cellNote").textContent = live ? "Keep or discard this take before editing."
                : side === 0 ? "Switch to Trial to edit the terrain."
                : running ? "Pause to paint the route." : "Click or drag to paint one stroke."
        }
    }

    // Committing a field on blur can replay the route between pointer-down
    // and click. Cancel that click if the action or destination changed.
    for (const button of document.querySelectorAll("#hint, #nextPress, #bEnd, #diff, #jumpTimeline button")) {
        let label
        button.onpointerdown = () => { label = button.textContent }
        button.addEventListener("click", event => {
            if (event.detail && label !== button.textContent) event.stopImmediatePropagation()
        }, true)
    }

    function mission() {
        const delivered = state.trialStatus === 1
        $("mission").classList.toggle("done", delivered && side === 1)
        $("seedName").textContent = seed === null ? "Imported" :
            side !== 0 && !equal(maps[0], maps[1]) ? "Edited map" : "Seed " + seed
        let heading, task, label, action
        if (live) {
            heading = state.status ? labels[state.status] : running ? "You have control" : ready ? "Ready to fly" : "Take paused"
            task = state.status ? "Keep this ending or discard it to return to the trial."
                : !ready && !running ? "Resume with Play or P, then press a direction to move."
                : "Use the arrows to move and Space to jump. You can also use the buttons below the route."
            label = state.status ? "Keep take" : running ? "Pause take" : ready ? "Start recording" : "Resume take"
            action = state.status ? () => finish(true) : toggle
        } else if (side === 0) {
            heading = "Original route"
            task = "This recording is protected. Try a change on the trial, then compare the two runs."
            label = "Edit trial"
            action = () => seek(tick, 1)
        } else if (delivered) {
            heading = "Letter delivered!"
            const end = w.state(1, state.trialEnd)
            task = "The courier collected " + end.score + " of " + end.total + " stamps in " + end.end + " ticks."
            label = "Replay delivery"
            action = () => { seek(0, 1, true); toggle() }
        } else if (tool === "rules" && missedJump && rules[1].grace < 5) {
            heading = "Extend jump grace"
            task = "The press at tick 51 comes too late. Try five extra ticks after leaving the ledge."
            label = "Set grace to 5"
            action = () => retune({...rules[1], grace: 5}, 51)
        } else if (tool === "inputs" && missedJump && rules[1].grace >= 3) {
            heading = "Jump earlier"
            task = "Move the first jump from tick 51 to tick 49. Keep every tile in place."
            label = "Move jump to 49"
            action = () => changeInputs(() => w.revise(49, 6, 51, 2))
        } else if (tool === "terrain" && !tile(9, 10) && missedJump) {
            heading = "Repair the ledge"
            task = "The courier leaves the ledge too soon. Paint grass in the marked square to extend it."
            label = "Place grass"
            action = () => edit(() => w.stroke(Uint8Array.of(9, 10, 1)))
        } else {
            heading = "Reach the mailbox"
            task = "Change a jump, a movement rule or the terrain. Keep the original for comparison."
            label = "Replay trial"
            action = () => { seek(0, 1, true); if (state.end) toggle() }
        }
        $("objective").textContent = heading
        $("task").textContent = task
        $("hint").textContent = label
        $("hint").onclick = action
        $("hint").disabled = !live && running
    }

    function jumpTimeline() {
        const timeline = $("jumpTimeline")
        timeline.hidden = live || running || tick >= state.end || !(keys[side][tick] & 4)
        if (timeline.hidden) return
        const jump = w.jump(side, tick)
        function event(id, label, at, unit = "Tick") {
            const el = $(id)
            el.hidden = at === null
            if (el.hidden) {
                el.textContent = ""
                el.onclick = null
                return
            }
            const where = document.createElement("strong")
            where.textContent = unit + " " + at
            el.replaceChildren(label + " ", where)
            if (el instanceof HTMLButtonElement) el.onclick = () => {
                seek(at, side, true)
                // Seeking usually hides this event. Keep keyboard navigation in the player.
                $("scrub").focus()
            }
        }
        event("walkOff", "Walked off", jump.walked_off_tick)
        event("unsupported", "First unsupported", jump.first_unsupported_tick)
        event("selectedPress", side ? "Trial press" : "Original press", tick)
        const outcomes = {expired: "Press expired", replaced: "Press replaced", buffer: "Buffered launch"}
        event("resolution", outcomes[jump.result], jump.result === "press" ? null : jump.resolved_tick)
        event("landing", "Landed", jump.landing_boundary, "Boundary")
        const note = $("jumpNote")
        note.textContent = jump.result === "unknown" ? "Pending · Result and landing unknown" :
            jump.landing === "unknown" ? "Landing unknown" :
            jump.landing === "stayed_grounded" ? "Stayed grounded" : ""
        note.hidden = !note.textContent
        return jump
    }

    function inspection() {
        showReduction(jumpTimeline())
        if (live) return
        let title, detail = "", result = ""
        if (running) title = "Pause to inspect a tick."
        else if (tick === state.end) {
            title = "Final boundary " + tick
            detail = keys[side].length > tick ? "Remaining inputs were not played." : "No next tick."
        } else {
            const report = describeMovement(w.explain(side, tick))
            title = report.title
            detail = report.detail
            result = report.result
        }
        $("stepTitle").textContent = title
        $("decision").textContent = detail
        $("destination").textContent = result
        const next = $("nextPress")
        let press = -1
        // Only seek to jump presses that were actually consumed.
        if (!running) {
            for (let i = 0; i < state.end; ++i) {
                if (i === tick || !(keys[side][i] & 4)) continue
                if (press < 0) press = i
                if (i > tick) { press = i; break }
            }
        }
        next.hidden = press < 0
        next.textContent = press < 0 ? "" : "Jump press · " + press
        next.onclick = () => {
            seek(press, side, true)
            $("jumpTimeline").scrollIntoView({block: "nearest"})
        }
    }

    function comparison() {
        const {originalEnd, originalStatus, trialEnd, trialStatus, first, through, field, different} = state
        for (const [id, end, status] of [["a", originalEnd, originalStatus], ["b", trialEnd, trialStatus]]) {
            const result = $(id + "Result")
            result.textContent = status ? labels[status] : "Stopped"
            result.className = !status ? "" : status === 1 ? "good" : "bad"
            $(id + "End").textContent = end
            $(id + "End").disabled = live
        }
        const end = Math.max(originalEnd, trialEnd)
        $("diff").disabled = live || first < 0
        $("diff").textContent = first >= 0 ? "First difference · " + fields[field] + " at " + first :
            through < end ? "Poses match through " + through : "No pose differences"
        const unknown = through === end ? "" : through + 1 === end ? " · Unknown at boundary " + end :
            " · Unknown for boundaries " + (through + 1) + "–" + end
        $("interval").textContent = live ? "Comparison excludes the live take." : "Compared 0–" + through +
            (different ? " · " + different + " differ · Last at " + state.last : " · " + (through + 1) + " poses match") + unknown
    }

    function controls() {
        for (const id of ["original", "trial", "newMap", "open", "save", "tilesTab", "keysTab", "rulesTab"])
            $(id).disabled = live
        for (const id of ["liveLabel", "finish", "pad"]) $(id).hidden = !live
        document.body.classList.toggle("recording", live)
        $("take").hidden = live
        $("take").disabled = side !== 1 || state.status !== 0
        $("restart").disabled = live
        $("scrub").disabled = live || !state.end
        $("play").disabled = live ? !!state.status : !state.end
        const action = running ? "Pause" : live ? ready ? "Start recording" : "Resume recording" : "Play"
        for (const button of pad) button.disabled = !running && !ready
        icon("play", running ? "pause" : "play", action)
        $("play").title = action + (live ? " (P)" : " (Space)")
        pressed($("original"), side === 0)
        pressed($("trial"), side !== 0)
        $("undo").disabled = !canEdit() || !state.canUndo
        $("redo").disabled = !canEdit() || !state.canRedo
        for (const [id, tab] of [["terrain", "tilesTab"], ["inputs", "keysTab"], ["rules", "rulesTab"]]) {
            $(id).hidden = tool !== id
            pressed($(tab), tool === id)
        }
        if (tool === "rules") showRules(rules[live ? 1 : side], rules[0], canEdit(), previousRules)
        for (const el of brushes) {
            pressed(el, Number(el.dataset.brush) === brush)
            el.disabled = !canEdit()
        }
        $("previousKeys").disabled = !canEdit() || !previous
        $("resetKeys").disabled = !canEdit() || equal(keys[0], keys[1])
        screen.classList.toggle("editing", canPaint())
        $("pan").disabled = live
        $("follow").disabled = live
        markers()
        mission()
        comparison()
        inspection()
    }

    function draw(advancing = false) {
        state = w.state(side, tick)
        if (follow) camera = state.camera
        w.paint(side, tick, camera, flags, frame.data)
        ctx.putImageData(frame, 0, 0)
        if (!advancing) controls()
        overview()
        preview()
        $("tick").textContent = tick
        $("end").textContent = " / " + (live ? LIMIT : state.end)
        $("scrub").max = live ? LIMIT : state.end
        $("scrub").value = tick
        $("scrub").style.setProperty("--progress", tick / (live ? LIMIT : state.end || 1) * 100 + "%")
        $("back").disabled = live || tick === 0
        $("next").disabled = live || tick >= state.end
        $("position").textContent = "X " + state.x + "  Y " + state.y
        $("velocity").textContent = "Vx " + state.vx + "  Vy " + state.vy
        $("score").textContent = state.score + "/" + state.total + " stamps"
        $("contacts").textContent = [
            state.grounded && "Ground", state.ceiling && "Ceiling", state.wall && "Wall"
        ].filter(Boolean).join(" + ") || "Air"
        $("motion").textContent = live && !running && !state.status ? ready ? "Waiting for input" : "Paused"
            : state.jumped ? "Jump" : state.grace ? "Grace " + state.grace :
            state.buffer ? "Buffer " + state.buffer : state.status ? labels[state.status] :
            running ? "60 ticks/s" : "Paused"
        $("outcome").hidden = tick !== state.end || !state.status
        $("outcome").textContent = (state.status === 1 ? "Letter delivered!" : labels[state.status]) +
            " · " + state.score + "/" + state.total + " stamps"
        if (tool === "inputs") {
            const available = state.input >= 0 && !state.status
            $("inputLabel").textContent = available ? "Recorded buttons at tick " + tick : "No next tick in this run"
            for (const el of masks) {
                pressed(el, available && (state.input & Number(el.dataset.bit)))
                el.disabled = !canEdit() || !available
            }
            $("inputNote").textContent = side === 0 ? "Switch to Trial to edit the inputs."
                : live ? "Keep or discard the take to edit the inputs."
                : available ? "Toggle a button to edit this tick." : "Step back to edit a recorded tick."
        }
    }

    function stop(ended = false) {
        if (!ended) sound.quiet()
        running = false
        ready = false
        cancelAnimationFrame(request)
        if (live) release()
    }

    function animate(now) {
        if (!running) return
        const stamp = Math.round(now * 1000000)
        const elapsed = last === null ? 0 : Math.max(0, stamp - last)
        last = stamp
        const steps = w.ticks(elapsed)
        sound.frame(steps)
        for (let i = 0; i < steps; ++i) {
            if (live && !w.step()) {
                stop()
                notice("Recording stopped. Discard to recover the trial.")
                break
            }
            const next = w.state(side, ++tick)
            const when = sound.tick()
            for (let bit = 0; bit < 5; ++bit) {
                if (next.cues & (1 << bit)) sound.play(bit, when)
            }
            if (next.status || (!live && tick === next.end)) {
                stop(true)
                break
            }
        }
        if (steps) draw(running)
        if (running) request = requestAnimationFrame(animate)
    }

    function toggle() {
        cancelStroke()
        if (running) stop()
        else {
            if (live ? state.status : !state.end) return
            if (!live && tick === state.end) {
                sound.quiet()
                tick = 0
                w.resetClock()
            }
            notice("")
            follow = true
            running = true
            ready = false
            last = null
            // Pause excludes wall time. Keep the partial tick and any debt
            // until seeking, replacing a run or switching to live controls.
            request = requestAnimationFrame(animate)
        }
        draw()
    }

    function seek(at, run = side, recenter = false) {
        if (live) return
        stopSearch()
        stop()
        cancelStroke()
        w.resetClock()
        notice("")
        side = run
        tick = clamp(at, w.state(side, 0).end)
        if (recenter) follow = true
        draw()
    }

    $("restart").onclick = () => seek(0, side, true)
    $("original").onclick = () => seek(tick, 0)
    $("trial").onclick = () => seek(tick, 1)
    $("scrub").oninput = e => seek(e.target.valueAsNumber)
    $("back").onclick = () => seek(tick - 1)
    $("next").onclick = () => seek(tick + 1)
    $("play").onclick = toggle
    $("aEnd").onclick = () => seek(state.originalEnd, 0, true)
    $("bEnd").onclick = () => seek(state.trialEnd, 1, true)
    $("diff").onclick = () => {
        flags |= 4
        pressed($("ghost"), true)
        seek(state.first, 1, true)
    }
    for (const [id, value] of [["ghost", 4], ["boxes", 2], ["grid", 1]]) {
        $(id).onclick = () => {
            flags ^= value
            pressed($(id), flags & value)
            draw()
        }
    }
    $("expand").onclick = () => {
        cancelStroke()
        const big = document.body.classList.toggle("expanded")
        icon("expand", big ? "contract" : "expand", big ? "Exit expanded player" : "Expand player")
        if (big) window.scrollTo(0, 0)
    }
    $("follow").onclick = () => {
        cancelStroke()
        follow = !follow
        draw()
    }

    function pan(x) {
        if (live) return
        cancelStroke()
        follow = false
        camera = clamp(Math.round(x), SCROLL)
        draw()
    }
    const slider = $("pan"), route = $("route")
    function panToPointer(e) {
        const box = slider.getBoundingClientRect()
        pan((e.clientX - box.left) / box.width * COLUMNS * CELL - WIDTH / 2)
    }
    slider.oninput = e => pan(e.target.valueAsNumber)
    // Use the map's full width for both mouse and touch. A native range drag
    // maps to the left edge of the camera, not the island under the finger.
    route.onpointerdown = e => {
        if (live || panPointer !== null || e.button) return
        e.preventDefault()
        slider.focus({preventScroll: true})
        route.setPointerCapture(e.pointerId)
        panPointer = e.pointerId
        panToPointer(e)
    }
    route.onpointermove = e => { if (e.pointerId === panPointer) panToPointer(e) }
    route.onlostpointercapture = () => { panPointer = null }

    // Collect a whole gesture in screen order, then submit one validated stroke.
    function edit(apply) {
        if (!canEdit()) return
        if (stroke) cancelStroke()
        if (!apply()) {
            notice(state.remaining === 0 ? "History full. Save and reopen the workshop."
                : "No change. Check the courier, mailbox, stamp limit and history space.")
            return
        }
        notice("")
        refresh()
        sound.play(4)
    }
    $("undo").onclick = () => edit(w.undo)
    $("redo").onclick = () => edit(w.redo)
    function mode(next) {
        if (live) return
        cancelStroke()
        tool = next
        draw()
    }
    $("tilesTab").onclick = () => mode("terrain")
    $("keysTab").onclick = () => mode("inputs")
    $("rulesTab").onclick = () => mode("rules")
    function choose(next) {
        if (!canEdit()) return
        if (stroke) cancelStroke()
        brush = next
        tool = "terrain"
        draw()
    }

    function point(e) {
        const rect = screen.getBoundingClientRect()
        if (e.clientX < rect.left || e.clientX >= rect.right || e.clientY < rect.top || e.clientY >= rect.bottom)
            return null
        const x = Math.floor((camera + WIDTH * (e.clientX - rect.left) / rect.width) / CELL)
        const y = Math.floor(ROWS * (e.clientY - rect.top) / rect.height)
        return {x, y}
    }

    function cancelStroke() {
        const id = stroke?.pointer
        stroke = null
        cursor = null
        if (id !== undefined && screen.hasPointerCapture(id)) screen.releasePointerCapture(id)
        preview()
    }
    function extend(e) {
        const here = point(e)
        if (!here) {
            cancelStroke()
            return
        }
        const {x, y} = cursor
        const dx = here.x - x, dy = here.y - y
        const n = Math.max(1, Math.abs(dx), Math.abs(dy))
        for (let i = 1; i <= n; ++i) {
            const cell = {x: x + Math.round(i * dx / n), y: y + Math.round(i * dy / n)}
            stroke.cells.set(cell.y * COLUMNS + cell.x, cell)
        }
        cursor = here
        preview()
    }
    screen.onpointerdown = e => {
        if (!canPaint() || e.button || stroke || !(cursor = point(e))) return
        e.preventDefault()
        screen.focus({preventScroll: true})
        screen.setPointerCapture(e.pointerId)
        stroke = {pointer: e.pointerId, cells: new Map()}
        extend(e)
    }
    screen.onpointermove = e => {
        if (!canPaint()) return
        if (!stroke) {
            cursor = point(e)
            preview()
        } else if (stroke.pointer === e.pointerId) extend(e)
    }
    screen.onpointerleave = () => { if (!stroke) cancelStroke() }
    screen.onpointercancel = screen.onlostpointercapture = e => {
        if (stroke?.pointer === e.pointerId) cancelStroke()
    }
    screen.onpointerup = e => {
        if (stroke?.pointer !== e.pointerId) return
        extend(e)
        if (!stroke) return
        const batch = []
        for (const {x, y} of stroke.cells.values()) if (tile(x, y) !== brush) batch.push(x, y, brush)
        cancelStroke()
        if (batch.length) edit(() => w.stroke(Uint8Array.from(batch)))
    }

    screen.onfocus = () => {
        if (screen.matches(":focus-visible")) keyboardCell("")
    }
    screen.onblur = () => { if (!stroke) cancelStroke() }
    function keyboardCell(code) {
        if (!canPaint() || stroke) return
        if (!cursor || cursor.x * CELL < camera || (cursor.x + 1) * CELL > camera + WIDTH) {
            cursor = {x: clamp(Math.floor(camera / CELL) + 9, COLUMNS - 1), y: 10}
            // The first Enter after losing the selection only reveals the cursor.
            if (code === "Enter") {
                preview()
                return
            }
        }
        if (code === "Enter") {
            const here = cursor
            edit(() => w.stroke(Uint8Array.of(here.x, here.y, brush)))
            return
        }
        const dx = Number(code === "ArrowRight") - Number(code === "ArrowLeft")
        const dy = Number(code === "ArrowDown") - Number(code === "ArrowUp")
        cursor.x = clamp(cursor.x + dx, COLUMNS - 1)
        cursor.y = clamp(cursor.y + dy, ROWS - 1)
        const left = cursor.x * CELL
        if (left < camera || left + CELL > camera + WIDTH) {
            follow = false
            camera = clamp(left - WIDTH / 2, SCROLL)
            draw()
        } else preview()
    }

    const reduceButton = $("reduceJump")
    const reductionNote = $("reductionNote")
    let search = null

    function stopSearch(message = "") {
        if (search) {
            clearTimeout(search.timeout)
            search.worker.terminate()
            search = null
        }
        reduceButton.textContent = "Isolate missed jump"
        reductionNote.textContent = message
    }

    function showReduction(jump) {
        const eligible = tool === "inputs" && canEdit() && !live &&
            jump?.result === "expired" && jump.support === "unsupported" &&
            jump.walked_off_tick !== null && jump.first_unsupported_tick !== null
        $("reduction").hidden = !eligible
        if (!eligible || search && search.tick !== tick) stopSearch()
        if (eligible && !reductionNote.textContent)
            reductionNote.textContent = "Clear extra inputs through tick " + jump.resolved_tick + " and keep this miss."
    }

    reduceButton.onclick = () => {
        if (search) return stopSearch("Search cancelled. Both runs are intact.")
        if ($("reduction").hidden || !canEdit() || live) return
        const route = w.route(1)
        const failed = "Could not isolate this jump. Both runs are intact."
        let url, worker
        try {
            url = URL.createObjectURL(new Blob([code], {type: "text/javascript"}))
            worker = new Worker(url)
        } catch {
            return stopSearch(failed)
        } finally {
            if (url) URL.revokeObjectURL(url)
        }
        const fail = () => { if (search?.worker === worker) stopSearch(failed) }
        search = {worker, tick, timeout: setTimeout(fail, 30000)}
        reduceButton.textContent = "Cancel search"
        reductionNote.textContent = "Replaying the trial with fewer inputs…"
        worker.onerror = worker.onmessageerror = fail
        worker.onmessage = ({data}) => {
            if (search?.worker !== worker) return
            if (!data || live || !canEdit() || tool !== "inputs" ||
                search.tick !== tick || !equal(route, w.route(1))) return fail()
            const {initial, remaining, complete, end} = data.result
            const removed = initial - remaining
            const limit = complete ? "" : " Reached the search limit."
            if (!removed) return stopSearch("No inputs cleared." + limit)
            if (!w.record(data.inputs)) return fail()
            refresh(true)
            stopSearch("Cleared " + removed + " of " + initial + " active inputs through tick " +
                (end - 1) + "." + limit + " Swap inputs to undo.")
        }
        try { worker.postMessage({wasm: decode(module), route, tick}) }
        catch { fail() }
    }

    function changeInputs(apply) {
        if (!canEdit()) return
        cancelStroke()
        if (!apply()) {
            notice("Cannot use those inputs. Both runs are intact.")
            return
        }
        refresh(true)
    }
    for (const el of masks) {
        el.onclick = () => changeInputs(() => w.revise(tick, state.input ^ Number(el.dataset.bit)))
    }
    $("previousKeys").onclick = () => changeInputs(() => w.record(previous))
    $("resetKeys").onclick = () => changeInputs(() => w.record(keys[0]))

    function retune(next, at = tick) {
        if (!canEdit()) return
        cancelStroke()
        if (!w.retune(next)) {
            showRules(rules[1], rules[0], true, previousRules)
            $("rulesNote").textContent = "Could not apply those rules. Both runs are intact."
            return
        }
        tick = at
        refresh(true)
    }
    $("previousRules").onclick = () => retune(previousRules)
    $("resetRules").onclick = () => retune(rules[0])

    function take() {
        if (side !== 1 || state.status) return
        stop()
        cancelStroke()
        if (!w.take(tick)) {
            notice("Choose a running boundary to take control.")
            draw()
            return
        }
        from = tick
        w.resetClock()
        side = 2
        live = true
        ready = true
        follow = true
        notice("Use the arrows to move. Press Space or tap Jump.")
        draw()
        screen.focus({preventScroll: true})
    }
    function finish(keep) {
        if (!live) return
        stop()
        if (!w.finish(keep)) {
            notice("Unable to keep this take. Discard to return to the trial.")
            draw()
            return
        }
        if (!keep) tick = from
        side = 1
        live = false
        notice(keep ? "Trial recording saved in this workshop." : "Trial restored.")
        refresh(keep)
    }
    $("take").onclick = take
    $("discard").onclick = () => finish(false)
    $("keep").onclick = () => finish(true)

    function reflect(mask) {
        for (const button of pad) button.classList.toggle("held", !!(mask & Number(button.dataset.key)))
    }
    function release() {
        sources.clear()
        reflect(0)
        w.release()
    }
    function held(source, bit) {
        if (!live || state.status || (!running && !ready)) return
        if (bit) sources.set(source, bit)
        else if (!sources.delete(source)) return
        let mask = 0
        for (const value of sources.values()) mask |= value
        w.sample(mask)
        reflect(mask)
        if (ready && bit) toggle()
    }
    for (const el of pad) {
        const bit = Number(el.dataset.key)
        el.onpointerdown = e => {
            if (e.button) return
            e.preventDefault()
            el.setPointerCapture(e.pointerId)
            held(e.pointerId, bit)
        }
        el.onpointerup = el.onpointercancel = el.onlostpointercapture = e => held(e.pointerId, 0)
        el.onkeydown = e => {
            if (!["Enter", "Space"].includes(e.code)) return
            e.preventDefault()
            e.stopPropagation()
            if (!e.repeat) held("pad" + e.code, bit)
        }
        el.onblur = () => { held("padEnter", 0); held("padSpace", 0) }
    }
    const buttons = {KeyA: 1, ArrowLeft: 1, KeyD: 2, ArrowRight: 2, ArrowUp: 4, KeyW: 4, Space: 4}
    let tabbing = false
    window.addEventListener("pointerdown", () => { tabbing = false }, true)
    window.addEventListener("keydown", e => {
        // A held Enter must not confirm a newly revealed cell or activate
        // the button that regained focus when a dialog closed.
        if (e.key === "Enter" && e.repeat && !e.isComposing) {
            e.preventDefault()
            return
        }
        if (e.code === "Tab") tabbing = true
        if (document.querySelector("dialog[open]") || e.altKey || e.target.matches?.("#ruleFields input")) return
        const code = e.code
        if (e.ctrlKey || e.metaKey) {
            if (!["KeyZ", "KeyY"].includes(code) || !canEdit()) return
            e.preventDefault()
            $(code === "KeyY" || e.shiftKey ? "redo" : "undo").click()
            return
        }
        if (code === "Space" && tabbing && e.target instanceof HTMLButtonElement) return
        if (live && buttons[code]) {
            e.preventDefault()
            if (!e.repeat) held(code, buttons[code])
            return
        }
        if (e.target === screen && canPaint() && (code.startsWith("Arrow") || code === "Enter")) {
            e.preventDefault()
            keyboardCell(code)
            return
        }
        if (code === "Space") e.preventDefault()
        if (e.repeat && !["Comma", "Period"].includes(code)) return
        const shortcut = {KeyG: "ghost", KeyH: "boxes", KeyI: "grid", KeyT: "take", KeyP: "play",
            Comma: "back", Period: "next", Space: "play"}[code]
        if (shortcut) $(shortcut).click()
        else if (code === "Escape" && stroke) cancelStroke()
        else if (code === "Escape" && live) finish(false)
        else if (code === "Escape" && document.body.classList.contains("expanded")) $("expand").click()
        else if (/^Digit[0-5]$/.test(code)) choose(Number(code.slice(-1)))
        else return
        e.preventDefault()
    })
    window.addEventListener("keyup", e => {
        held(e.code, 0)
        held("pad" + e.code, 0)
    })
    function pause() {
        stop()
        cancelStroke()
        draw()
    }
    window.addEventListener("blur", pause)
    document.addEventListener("visibilitychange", () => { if (document.hidden) pause() })

    function show(id) {
        stopSearch()
        pause()
        $(id).showModal()
    }
    for (const button of all("[data-close]")) button.onclick = () => button.closest("dialog").close()
    $("help").onclick = () => show("guide")
    $("license").onclick = () => show("notices")
    $("newMap").onclick = () => {
        $("seed").value = seed ?? "42"
        $("seedError").textContent = ""
        show("create")
        $("seed").select()
    }
    $("roll").onclick = () => {
        $("seed").value = crypto.getRandomValues(new Uint32Array(1))[0]
    }
    $("generate").onclick = () => {
        const value = $("seed").value
        if (!seedValid(value) || !w.seed(BigInt(value))) {
            $("seedError").textContent = "Enter a whole number from 0 to 18446744073709551615."
            return
        }
        $("create").close()
        resetWorkshop(BigInt(value).toString(), 46)
    }
    function resetWorkshop(source, at) {
        side = 1
        follow = true
        seed = source
        tick = at
        tool = "terrain"
        brush = 1
        previous = previousRules = null
        flags = 0
        for (const id of ["grid", "boxes", "ghost"]) pressed($(id), false)
        notice("")
        refresh()
    }
    $("seed").onkeydown = e => {
        if (e.key !== "Enter" || e.repeat || e.isComposing) return
        // Closing restores focus to New. Consume Enter before that button can fire.
        e.preventDefault()
        $("generate").click()
    }

    // The browser may finish reading after the dialog closes or another file wins.
    const importer = $("importer"), picker = $("file")
    let read = 0
    importer.onclose = () => { if (!importer.open) ++read }
    $("open").onclick = () => {
        ++read
        $("importError").textContent = ""
        show("importer")
    }
    function openFile(kind, accept, limit, apply, error) {
        const token = ++read
        picker.value = ""
        picker.accept = accept
        $("importError").textContent = ""
        picker.onchange = async () => {
            const file = picker.files[0]
            if (!file) return
            const current = () => read === token && importer.open
            try {
                if (file.size > limit) throw new Error(error)
                const bytes = new Uint8Array(await file.arrayBuffer())
                if (!current()) return
                if (!apply(bytes)) throw new Error(error)
            } catch {
                if (current()) {
                    $("importError").textContent = error
                    $("importError").scrollIntoView({block: "nearest"})
                }
                return
            }
            importer.close()
            if (kind === "both") {
                resetWorkshop(null, 0)
                notice("Opened route as Original and Trial.")
                return
            }
            side = 1
            tool = kind === "map" ? "terrain" : kind === "recording" ? "inputs" : "rules"
            follow = true
            refresh(true)
            notice("Opened " + kind + " in Trial.")
        }
        picker.click()
    }
    $("openMap").onclick = () => openFile("map", ".fwtm", MAP_BYTES, w.loadMap,
        "Use a valid 3,636-byte Windpost map. Check available history space.")
    $("openKeys").onclick = () => openFile("recording", ".keys,.txt", LIMIT + 2, w.record,
        "Use up to 1,800 digits from 0 to 7, with an optional final line break.")
    $("openRoute").onclick = () => openFile("route", ".fwpr", ROUTE_LIMIT, w.loadRoute,
        "Use a valid Windpost route. If map history is full, save and reopen the workshop.")
    $("openBoth").onclick = () => openFile("both", ".fwpr", ROUTE_LIMIT, w.openRoute,
        "Use a valid Windpost route. Both routes are unchanged.")
    function download(blob, suffix) {
        if (!blob) {
            notice("Could not create that file.")
            return
        }
        const link = document.createElement("a")
        link.href = URL.createObjectURL(blob)
        link.download = "windpost-" + suffix
        link.click()
        setTimeout(() => URL.revokeObjectURL(link.href), 30000)
    }
    $("save").onclick = () => {
        $("saveSide").textContent = (side ? "Trial" : "Original") + " · Boundary " + tick
        show("exporter")
    }
    $("saveAssets").onclick = () => {
        download(new Blob([w.assets()], {type: "application/octet-stream"}), "art.wpap")
        $("exporter").close()
    }
    setupArt(w, module, download, isDay => {
        assets = isDay ? null : base64(w.assets())
        sound.reload()
        draw()
        notice("Updated art and sound on both routes.")
    })
    const filename = () => side ? "trial" : "original"
    $("saveRoute").onclick = () => {
        download(new Blob([w.route(side)], {type: "application/octet-stream"}), filename() + ".fwpr")
        $("exporter").close()
    }
    $("saveMap").onclick = () => {
        download(new Blob([maps[side]], {type: "application/octet-stream"}), filename() + ".fwtm")
        $("exporter").close()
    }
    $("saveKeys").onclick = () => {
        download(new Blob([keys[side], "\n"], {type: "text/plain"}), filename() + ".keys")
        $("exporter").close()
    }
    $("saveImage").onclick = () => {
        const name = filename() + "-" + tick + ".png"
        screen.toBlob(blob => download(blob, name))
        $("exporter").close()
    }
    $("savePage").onclick = () => {
        const project = {seed, side, tick, aRoute: base64(w.route(0)), bRoute: base64(w.route(1))}
        const html = pack(template, module, code, project, assets)
        download(new Blob([html], {type: "text/html;charset=utf-8"}), "route-" + (seed ?? "imported") + ".html")
        $("exporter").close()
    }

    refresh()
    $("loading").hidden = true
    document.querySelector("main").hidden = false
}

// Reuse the embedded module in an isolated instance. A saved HTML page
// contains everything the worker needs, even when opened offline.
if (typeof document === "undefined") {
    self.onmessage = async ({data}) => {
        try {
            const w = await createWorkshop(data.wasm)
            const result = w.openRoute(data.route) && w.reduceJump(data.tick)
            self.postMessage(result ? {result, inputs: w.keys(1)} : null)
        } catch {
            self.postMessage(null)
        }
    }
} else {
    start().catch(error => {
        $("loading").textContent = "Could not load Windpost. Open an intact workshop in a browser with WebAssembly."
        console.error(error)
    })
}
