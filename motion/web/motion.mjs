const get = id => document.getElementById(id)
const text = (id, value) => { get(id).textContent = value }
const bytesOf = id => Uint8Array.from(atob(get(id).textContent), c => c.charCodeAt(0))
const pair = p => "(" + p.x + ", " + p.y + ")"
const count = (n, singular, plural) => n + " " + (n === 1 ? singular : plural)
const main = document.querySelector("main")
const cursor = get("cursor")
const fields = {
    "position.x": "Position X", "position.y": "Position Y",
    "velocity.x": "Velocity X", "velocity.y": "Velocity Y",
    grounded: "Ground contact", ceiling: "Ceiling contact", wall: "Wall contact",
    jumped: "Jump state", grace: "Grace", pending: "Buffered press"
}
let runs = [], names = [], active = 0, n = 0, last = 0, changes = [], jumpChanges = []
let timer = 0, revision = 0, worker, timeout, focused

function problem(message) {
    text("error", message)
    get("error").hidden = !message
    if (message) get("error").scrollIntoView({block: "nearest"})
}

function stop() {
    clearInterval(timer)
    timer = 0
    const play = get("play")
    play.title = "Play"
    play.setAttribute("aria-label", play.title)
    play.querySelector("use").setAttribute("href", "#playIcon")
}

function cancel() {
    revision++
    worker?.terminate()
    worker = undefined
    clearTimeout(timeout)
    // Inert and disabled controls lose focus. Give it back unless the user
    // has moved on. Hiding a focused Cancel button would lose focus as well.
    const lost = document.activeElement === document.body || document.activeElement === get("cancel")
    get("progress").hidden = true
    main.inert = false
    get("compare").disabled = !runs.length
    if (lost) focused?.focus({preventScroll: true})
    focused = null
}

// Keep the current run untouched while a file is being read or verified.
// A newer file, a cancelled read or a fresh example always wins the race.
async function request(kind, file, edit) {
    stop()
    cancel()
    const id = revision
    focused = document.activeElement
    get("progress").hidden = false
    main.inert = true
    // Compare must bind to an installed A, even if the file picker stays open.
    get("compare").disabled = true
    problem("")
    const fail = message => {
        if (id !== revision) return
        cancel()
        problem(message + (runs.length ? " The previous view is still open." : " Open a recording or reload the example."))
    }
    try {
        if (file && (!file.size || file.size > 1132721))
            throw new Error("Choose an FWMR file up to 1,132,721 bytes.")
        const bytes = file ? new Uint8Array(await file.arrayBuffer()) : null
        if (id !== revision) return
        const blob = new Blob([get("worker").textContent], {type: "text/javascript"})
        const url = URL.createObjectURL(blob)
        try {
            worker = new Worker(url)
        } finally {
            URL.revokeObjectURL(url)
        }
        worker.onerror = () => fail("Could not start the replay worker. Use a browser with WebAssembly and local workers.")
        worker.onmessageerror = () => fail("Could not read the replay result.")
        worker.onmessage = ({data}) => {
            if (id !== revision) return
            if (data.error) return fail(data.error)
            const a = data.a ?? runs[0]
            const b = data.b
            const trial = edit?.rule === "retime" ? `jump-${edit.from}-to-${edit.ticks}.fwmr` :
                edit ? edit.rule + "-" + edit.ticks + ".fwmr" : file?.name
            const name = kind === "demo" ? "fall.fwmr" : data.a ? file.name : names[0]
            const changed = b ? seekIndex(a, b, data.comparison, data.decisions) : {}
            if (!changed) return fail("The change index did not match the verified recordings.")
            cancel()
            install([a, b], [name, trial], data.comparison, changed, edit)
        }
        timeout = setTimeout(() => fail("The recording took too long to verify."), 30000)
        worker.postMessage({
            wasm: bytesOf("module"), edit,
            sample: kind === "demo" ? bytesOf("sample") : kind === "open" ? bytes : null,
            original: kind === "retry" || kind === "compare" ? runs[0].bytes : null,
            other: kind === "compare" ? bytes : null
        })
    } catch (error) {
        fail(error.message)
    }
}

// FWMR v1 encodes a complete pose in 25 bytes with no padding. Walk only
// the paired range and check the navigation index against Blood's summary.
function seekIndex(a, b, report, decisions) {
    const shared = Math.min(a.ticks, b.ticks)
    if (report.common_through !== shared || decisions?.compared_ticks !== shared) return null
    const offset = run => run.bytes.length - 25 * (run.ticks + 1)
    let ia = offset(a), ib = offset(b)
    const list = [], jumps = []
    for (let t = 0; t <= report.common_through; t++, ia += 25, ib += 25) {
        // Only the shared ticks have two outgoing decisions. A stored pose
        // can be identical after a buffered jump and a new press.
        if (t < shared && a.poses[t].next.jump !== b.poses[t].next.jump) jumps.push(t)
        for (let i = 0; i < 25; i++) {
            if (a.bytes[ia + i] !== b.bytes[ib + i]) {
                list.push(t)
                break
            }
        }
    }
    const d = report.differences
    if (list.length !== (d?.count ?? 0) || list[0] !== d?.first || list.at(-1) !== d?.last) return null
    const first = decisions.first_difference
    if (jumps.length !== decisions.different_ticks || jumps[0] !== first?.tick ||
        (jumps.at(-1) ?? null) !== decisions.last_difference) return null
    if (first && (a.poses[first.tick].next.jump !== first.a || b.poses[first.tick].next.jump !== first.b)) return null
    return {list, jumps}
}

function rows(id, values, items) {
    const body = get(id)
    body.replaceChildren()
    for (const [label, format] of items) {
        const tr = body.insertRow()
        const head = document.createElement("th")
        head.scope = "row"
        head.textContent = label
        tr.append(head)
        const entries = values.map(v => v ? String(format(v)) : "—")
        for (const entry of entries) tr.insertCell().textContent = entry
        tr.classList.toggle("changed", !!(values[0] && values[1]) && entries[0] !== entries[1])
    }
}

function describeJumps(a, b) {
    get("jumpSummary").hidden = !b
    if (!b) return
    const shared = Math.min(a.ticks, b.ticks)
    const first = jumpChanges[0]
    get("jumpChange").hidden = get("jumpSources").hidden = !jumpChanges.length
    const ticks = count(shared, "shared tick", "shared ticks")
    if (!jumpChanges.length) {
        text("jumpResult", shared ? "Jump decisions match on " + ticks : "No shared ticks to compare jumps")
        return
    }
    const multiple = jumpChanges.length > 1
    const label = {none: "No jump", press: "New press", buffer: "Buffered press"}
    text("jumpResult", count(jumpChanges.length, "jump change", "jump changes") + " in " + ticks)
    text("jumpAt", (multiple ? "First at tick " : "Tick ") + first)
    text("jumpA", label[a.poses[first].next.jump])
    text("jumpB", label[b.poses[first].next.jump])
    text("jumpChange", multiple ? "Next jump change" : "Go to tick " + first)
}

function install(pairOfRuns, filenames, report, index, edit, start = 0) {
    runs = pairOfRuns
    names = filenames
    changes = index.list ?? []
    jumpChanges = index.jumps ?? []
    const [a, b] = runs
    active = b ? 1 : 0
    last = Math.max(a.ticks, b?.ticks ?? 0)
    main.hidden = false
    main.classList.toggle("solo", !b)
    get("b").hidden = get("discard").hidden = !b
    get("tickTitle").colSpan = b ? 3 : 2
    get("compare").disabled = false
    text("bLabel", edit ? "Trial" : "Compare")
    text("discard", edit ? "Discard trial" : "Remove comparison")
    get("first").disabled = !changes.length
    get("different").disabled = changes.length < 2
    document.querySelector(".seek").hidden = !b
    describeJumps(a, b)
    text("location", "Checked " + count(a.ticks, "tick", "ticks") + (b ? " in A and " + b.ticks + " in B" : " in A"))
    const diff = report?.differences
    if (!b) {
        text("result", a.ticks ? "All " + (a.ticks + 1) + " poses verified" : "Spawn pose verified")
        text("detail", "Change a rule, edit the inputs or compare another recording.")
    } else {
        const tail = report.unmatched_a + report.unmatched_b
        const total = report.common_through + 1
        text("result", diff ? fields[diff.field] + " changes at boundary " + diff.first : "All shared poses match")
        text("detail", changes.length + " of " + total + " shared poses differ." +
            (tail ? " " + (report.unmatched_a ? "A" : "B") + " has " + count(tail, "unpaired pose.", "unpaired poses.") :
                " Compared through boundary " + report.common_through + "."))
        if (edit?.rule === "retime" && !diff && !jumpChanges.length)
            text("detail", `The press moved from tick ${edit.from} to ${edit.ticks}. The jump decisions stayed the same.`)
    }
    rows("settings", runs, [
        ["Grid", r => r.terrain.columns + " × " + r.terrain.rows],
        ["Cell", r => pair(r.terrain.cell)], ["Origin", r => pair(r.terrain.origin)],
        ["Body", r => pair(r.size)], ["Speed", r => r.rules.speed],
        ["Gravity", r => r.rules.gravity], ["Jump speed", r => r.rules.jump_speed],
        ["Grace", r => r.rules.grace], ["Buffer", r => r.rules.buffer]
    ])
    cursor.max = last
    cursor.disabled = !last
    get("play").disabled = !last
    get("rule").value = edit?.rule ?? "grace"
    suggest(edit)
    // Keep the edited boundary visible, even when the two inputs lead
    // to identical poses or the trial ends before the previous cursor.
    if (edit?.rule === "set" || edit?.rule === "truncate") {
        show(edit.ticks, true)
        return
    }
    const moved = edit?.rule === "retime" ? Math.min(edit.from, edit.ticks) : null
    show(changes[0] ?? jumpChanges[0] ?? moved ?? (b ? n : start), true)
}

function highlightTiming() {
    for (const button of get("timings").children)
        button.setAttribute("aria-pressed", String(Number(button.value) === enteredTick("ticks")))
}

// Only the verified A trace supplies choices. Picking one fills the form.
function showTimings() {
    const group = get("timings")
    group.replaceChildren()
    group.hidden = true
    if (get("from").disabled) return
    const tick = enteredTick("from")
    const choices = runs[0].timings.get(tick)
    if (!choices) {
        text("hint", "Move a press in A to a free tick from 0 to " + (runs[0].ticks - 1) + ".")
        return
    }
    for (const option of [choices.earlier, choices.later]) {
        if (!option) continue
        const button = document.createElement("button")
        button.type = "button"
        button.value = option.press_tick
        button.textContent = option.source === "press" ? "Jump at " + option.press_tick :
            "Press at " + option.press_tick + " · Jump at " + option.launch_tick
        button.onclick = () => {
            get("ticks").value = option.press_tick
            get("invalid").hidden = true
            highlightTiming()
            get("ticks").focus()
        }
        group.append(button)
    }
    highlightTiming()
    group.hidden = !group.childElementCount
    text("hint", group.hidden ? "No nearby launch for this miss in A." :
        "A missed at tick " + tick + ". Choose a jump.")
}

// The edits always start from A. Changing the target tick loads its actual
// input, including opposing directions. Only Run trial replaces B.
const keyButtons = [get("left"), get("right"), get("press")]

function inputMask() {
    return keyButtons.reduce((mask, button, i) =>
        button.getAttribute("aria-pressed") === "true" ? mask | (1 << i) : mask, 0)
}

function showInput(mask) {
    const tick = enteredTick("ticks"), a = runs[0]
    const setting = get("rule").value === "set"
    const limit = setting ? Math.min(a.ticks, 35999) : a.ticks
    const valid = Number.isInteger(tick) && tick <= limit
    for (const button of keyButtons) button.disabled = !valid || !setting
    if (!valid) {
        text("hint", "Choose a " + (setting ? "tick" : "boundary") + " from 0 to " + limit + ".")
        return
    }
    if (!setting) {
        text("hint", tick === 0 ? "Keep only the spawn pose in B." :
            "Keep the first " + count(tick, "tick", "ticks") + " of A. B ends at boundary " + tick + ".")
        return
    }
    const original = a.poses[tick].next?.input
    const buttons = [original?.left, original?.right, original?.jump]
    keyButtons.forEach((button, i) => {
        const down = mask == null ? !!buttons[i] : Boolean(mask & (1 << i))
        button.setAttribute("aria-pressed", String(down))
    })
    const selected = inputMask()
    const input = controls({left: selected & 1, right: selected & 2, jump: selected & 4})
    const from = original ? "A · " + controls(original) : "Append one tick"
    text("hint", from + "  →  B · " + input)
}

for (const button of keyButtons) {
    button.onclick = () => {
        button.setAttribute("aria-pressed", String(button.getAttribute("aria-pressed") !== "true"))
        showInput(inputMask())
    }
}

function suggest(edit) {
    const rule = get("rule").value
    const moving = rule === "retime"
    const setting = rule === "set"
    const form = document.querySelector(".retry")
    form.classList.toggle("moving", moving)
    form.classList.toggle("setting", setting)
    get("keys").hidden = !setting
    get("source").hidden = !moving
    get("timings").hidden = true
    text("units", moving ? "To tick" : "Ticks")
    get("invalid").hidden = true
    get("retry").disabled = get("ticks").disabled = false
    get("from").disabled = !moving
    if (setting || rule === "truncate") {
        stop()
        text("units", setting ? "Tick" : "Boundary")
        get("ticks").value = edit?.ticks ?? Math.min(n, runs[0].ticks)
        showInput(edit?.mask)
        return
    }
    if (moving) {
        // The trial always branches from A, even while inspecting B.
        const {poses, timings} = runs[0]
        const pressed = p => p.next?.input.jump
        const press = edit ? poses[edit.from] : poses.find(p => p.boundary >= n && pressed(p)) ?? poses.find(pressed)
        let to = press ? press.boundary - 1 : -1
        while (to >= 0 && pressed(poses[to])) to--
        if (press && to < 0) to = poses.findIndex(p => p.next && !pressed(p))
        get("retry").disabled = get("from").disabled = get("ticks").disabled = to < 0
        get("from").value = press?.boundary ?? ""
        const choices = timings.get(press?.boundary)
        get("ticks").value = to < 0 ? "" : edit?.ticks ?? choices?.earlier?.press_tick ?? choices?.later?.press_tick ?? to
        if (to < 0) text("hint", !press ? "A has no jump presses." : "Every tick in A has a jump press.")
        else showTimings()
        return
    }
    const value = runs[0].rules[rule]
    text("hint", (rule === "grace" ? "Jump just after leaving the floor." : "Keep an early press until landing.") +
        " A uses " + count(value, "tick.", "ticks."))
    get("ticks").value = edit?.ticks ?? (value ? 0 : 1)
}

function controls(keys) {
    return [keys.left && "Left", keys.right && "Right", keys.jump && "Jump"].filter(Boolean).join(" + ") || "None"
}

function decision(p, next) {
    if (!p) return "No pose was recorded here."
    const step = p.next
    if (!step) return "This is the final pose. No further input was recorded."
    if (step.jump === "buffer") return "The player uses a buffered press to jump."
    if (step.jump === "press") return step.support === "grace" ?
        "Grace lets the player jump after leaving the floor." : "The ground supports this jump press."
    if (step.input.jump) return next?.pending ?
        "No support yet. The jump press stays buffered for " + count(next.pending, "tick.", "ticks.") :
        "The player has no support for this jump press."
    if (step.walked_off) return "The player loses ground contact during this tick."
    return ""
}

function reason(p, next) {
    const what = decision(p, next)
    const step = p?.next
    if (!step) return what
    const {requested, resolved} = step
    const notes = []
    if (what) notes.push(what)
    if (requested.x !== resolved.x) notes.push("Horizontal movement was limited.")
    if (requested.y !== resolved.y) {
        if (requested.y < 0 && next.ceiling)
            notes.push(resolved.y ? "The ceiling cut the rise short." : "The ceiling stopped all upward movement.")
        else notes.push("Vertical movement was limited.")
    }
    return notes.join(" ") || "The player moves by the requested amount on this tick."
}

function refreshMarks() {
    const current = runs[active]
    drawMarks(get("marks"), current, last, changes)
    get("jump").disabled = !current.poses.some(p => p.next?.input.jump)
}

function show(boundary, refresh = false) {
    n = Math.min(last, Math.max(0, boundary))
    if (n > runs[active].ticks) {
        active = 1 - active
        refresh = true
    }
    if (refresh) {
        get("a").setAttribute("aria-pressed", String(active === 0))
        get("b").setAttribute("aria-pressed", String(active === 1))
        text("filename", names[active])
        get("filename").title = names[active]
        get("save").title = "Save " + (active ? "B" : "A") + " as an FWMR recording"
        get("save").setAttribute("aria-label", get("save").title)
        refreshMarks()
    }
    get("prev").disabled = !n
    get("next").disabled = n === last
    cursor.value = n
    text("now", n)
    text("end", last)
    const poses = runs.map(r => r?.poses[n])
    const alone = runs[1] && !poses[1 - active]
    get("sceneNote").hidden = !alone
    if (alone) text("sceneNote", (active ? "A" : "B") + " ended at boundary " + runs[1 - active].ticks)
    drawScene(get("view"), runs, active, n)
    text("poseTitle", "Boundary " + n)
    rows("pose", poses, [
        ["Position", p => pair(p.position)], ["Velocity", p => pair(p.velocity)],
        ["Grounded", p => p.grounded ? "Yes" : "No"], ["Wall", p => p.wall ? "Yes" : "No"],
        ["Ceiling", p => p.ceiling ? "Yes" : "No"], ["Jumped", p => p.jumped ? "Yes" : "No"],
        ["Grace left", p => p.grace], ["Buffered", p => p.pending]
    ])
    text("tickTitle", n === last ? "End of recording" : "Tick " + n + "  ·  " + n + " → " + (n + 1))
    rows("decision", poses.map(p => p?.next), n === last ? [] : [
        ["Input", t => controls(t.input)], ["Support", t => t.support],
        ["Jump", t => t.jump], ["Requested", t => pair(t.requested)],
        ["Resolved", t => pair(t.resolved)], ["Walked off", t => t.walked_off ? "Yes" : "No"]
    ])
    text("cause", (active ? "B · " : "A · ") + reason(poses[active], runs[active].poses[n + 1]))
}

function seek(boundary) {
    stop()
    show(boundary)
}

for (const [index, id] of ["a", "b"].entries()) {
    get(id).onclick = () => {
        stop()
        active = index
        show(Math.min(n, runs[index].ticks), true)
    }
}
cursor.oninput = () => seek(cursor.valueAsNumber)
get("prev").onclick = () => seek(n - 1)
get("next").onclick = () => seek(n + 1)
get("first").onclick = () => seek(changes[0])
get("different").onclick = () => seek(changes.find(change => change > n) ?? changes[0])
get("jumpChange").onclick = () => seek(jumpChanges.find(t => t > n) ?? jumpChanges[0])
get("jump").onclick = () => {
    const list = runs[active].poses
    const jump = p => p.next?.input.jump
    seek((list.find(p => p.boundary > n && jump(p)) ?? list.find(jump)).boundary)
}
get("play").onclick = () => {
    if (timer) return stop()
    if (n === last) show(0)
    const play = get("play")
    play.title = "Pause"
    play.setAttribute("aria-label", "Pause")
    play.querySelector("use").setAttribute("href", "#pauseIcon")
    timer = setInterval(() => {
        show(n + 1)
        if (n === last) stop()
    }, 150)
}
document.addEventListener("visibilitychange", () => { if (document.hidden) stop() })
new ResizeObserver(() => {
    if (!runs.length) return
    drawScene(get("view"), runs, active, n)
    refreshMarks()
}).observe(get("view"))

get("rule").onchange = () => suggest()
get("ticks").oninput = () => {
    get("invalid").hidden = true
    const rule = get("rule").value
    if (rule === "set" || rule === "truncate") showInput()
    if (rule === "retime") highlightTiming()
}
get("from").oninput = () => { get("invalid").hidden = true; showTimings() }
function invalid(id, message) {
    text("invalid", message)
    get("invalid").hidden = false
    get(id).focus()
}
function enteredTick(id) {
    const value = get(id).value.trim()
    return /^[0-9]+$/.test(value) ? Number(value) : NaN
}
document.querySelector(".retry").onsubmit = event => {
    event.preventDefault()
    if (get("retry").disabled) return
    const rule = get("rule").value, ticks = enteredTick("ticks")
    if (rule === "set" || rule === "truncate") {
        if (!Number.isInteger(ticks) || ticks > runs[0].ticks)
            return invalid("ticks", "Choose a boundary in A from 0 to " + runs[0].ticks + ".")
        if (rule === "set" && ticks === 36_000)
            return invalid("ticks", "A is full. Choose an existing tick from 0 to 35999.")
        request("retry", null, {rule, ticks, mask: rule === "set" ? inputMask() : undefined})
    } else if (rule === "retime") {
        const from = enteredTick("from")
        const poses = runs[0].poses
        if (!poses[from]?.next?.input.jump) return invalid("from", "Start at a tick with a jump press in A.")
        if (!poses[ticks]?.next) return invalid("ticks", "Choose a played tick from 0 to " + (runs[0].ticks - 1) + ".")
        if (poses[ticks].next.input.jump) return invalid("ticks", "Choose a tick without a jump press in A.")
        request("retry", null, {rule, from, ticks})
    } else {
        if (!Number.isInteger(ticks) || ticks > 4294967295) return invalid("ticks", "Use a whole number from 0 to 4294967295.")
        request("retry", null, {rule, ticks})
    }
}
get("discard").onclick = () => {
    stop()
    problem("")
    install([runs[0], null], [names[0], null], null, {}, null, n)
    get("a").focus()
}
get("cancel").onclick = cancel
for (const id of ["open", "compare"]) {
    get(id).onclick = () => {
        stop()
        const picker = get("file")
        picker.value = ""
        picker.onchange = () => {
            if (picker.files[0]) request(id, picker.files[0])
        }
        picker.click()
    }
}
get("save").onclick = () => {
    stop()
    try {
        const url = URL.createObjectURL(new Blob([runs[active].bytes], {type: "application/octet-stream"}))
        setTimeout(() => URL.revokeObjectURL(url), 10000)
        const link = document.createElement("a")
        link.download = active ? "motion-B.fwmr" : "motion-A.fwmr"
        link.href = url
        link.click()
        problem("")
    } catch {
        problem("Could not start the download. Your recording is still open.")
    }
}
get("demo").onclick = () => request("demo", null, {rule: "grace", ticks: 1})
get("demo").click()
