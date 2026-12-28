const get = id => document.getElementById(id)
const pixels = value => value + " px"
const pair = v => "(" + v.x + ", " + v.y + ")"

function describeLane(side, name, label, draw) {
    const lane = get(side)
    lane.append(get("lane").content.cloneNode(true))
    const find = selector => lane.querySelector(selector)
    find("b").textContent = label
    find("h2 span").textContent = name
    const canvas = find("canvas")
    return (data, n, inspect) => {
        const pose = data[side].boundaries[n], tick = data[side].ticks[n]
        const state = pose.grounded ? "Grounded" : "Airborne"
        find(".state").textContent = state
        find(".state").classList.toggle("ground", pose.grounded)
        find(".feet").textContent = pixels(pose.feet_y)
        find(".overlap").textContent = side === "original" ? "—" : pixels(pose.overlap)
        find(".tick").textContent = tick ? "Tick " + n : "Run"
        find(".decision").textContent = !tick ? "End" : tick.jump === "press" ? "Jump" :
            (tick.input & 4) ? "Miss" : "Right"
        canvas.setAttribute("aria-label", name + " at " + pair(pose) + ". " + state +
            ". Feet Y " + pose.feet_y + (side === "trial" ? ". Horizontal overlap " + pixels(pose.overlap) : ""))
        draw(canvas, data, side, n, inspect)
    }
}

// Ticks describe the next step. The velocity here comes from the previous one.
function inspectStep(container, data, n, title) {
    const [a, b] = [data.original, data.trial]
    const caption = container.querySelector("caption")
    const body = container.querySelector("tbody")
    body.replaceChildren()
    function row(title, format) {
        const line = body.insertRow()
        const label = document.createElement("th")
        label.scope = "row"
        label.textContent = title
        line.append(label)
        for (const run of [a, b])
            line.insertCell().textContent = format(run.boundaries[n], run.ticks[n], run.boundaries[n + 1])
        line.classList.toggle("changed", line.cells[1].textContent !== line.cells[2].textContent)
    }
    row("Position", pair)
    row("Feet Y", p => pixels(p.feet_y))
    row("Velocity", p => pair(p.velocity))
    row("Grounded", p => p.grounded ? "Yes" : "No")
    row("Wall contact", p => p.wall ? "Yes" : "No")
    row("Ceiling", p => p.ceiling ? "Yes" : "No")
    if (!a.ticks[n]) {
        caption.textContent = "Boundary " + n + " · final pose, no next tick"
        return
    }
    caption.textContent = title + " · tick " + n + " · boundary " + n + " → " + (n + 1)
    row("Input", (_, t) => t.input & 4 ? "Right + Jump" : "Right")
    row("Support", (_, t) => t.support)
    row("Jump", (_, t) => t.jump)
    row("Requested", (_, t) => pair(t.requested))
    row("Resolved", (_, t) => pair(t.resolved))
    row("Walked off", (_, t) => t.walked_off ? "Yes" : "No")
    row("Next position", (_, t, next) => pair(next))
}

function explain(data, n) {
    const pose = data.trial.boundaries[n], tick = data.trial.ticks[n]
    const first = data.first_difference
    if (first === null) {
        const reason = data.ledge.width === 12 ? "The edges only touch at boundary 12." :
            "At boundary 12 the ledge ends short of the runner."
        return ["Both runs match", reason + " Try a width of 13 px to catch B."]
    }
    if (n === data.press && n < first)
        return ["The second press is too early", "Both runners are in the air. B lands at boundary 12. Try moving the press to tick 12."]
    if (n < first)
        return ["The runs still match", "Both runners have the same position and movement. Go to First change to see where B lands."]
    if (n === data.press && tick.jump === "press")
        return ["Only B can jump", "B has " + pixels(pose.overlap) + " of overlap with the ledge. A is in the air. Step forward to see the same press move them apart."]
    if (n === first)
        return ["B lands on the ledge", "The ledge stops B’s feet at Y " + pose.feet_y +
            ". A falls to Y " + data.original.boundaries[n].feet_y + ". The second press is at tick " + data.press + "."]
    if (n === data.press)
        return ["The second press is too late", "B has already left the ledge. Try a wider ledge or move the press to tick 12."]
    if (pose.jumped)
        return ["B jumped on tick " + (n - 1), "Both runners received the same press. Only B had support when the tick began."]
    if (pose.grounded && pose.feet_y === data.ledge.y)
        return ["B has support", "B is on the ledge with " + pixels(pose.overlap) + " of horizontal overlap. A is falling through the gap."]
    if (pose.grounded)
        return ["B reached the far side", "B is on the far floor. A missed the second jump and is still falling."]
    if (pose.wall)
        return ["B touches the far wall", "B is against the side of the far floor. Wall contact gives no support for a jump."]
    if (data.trial.ticks[data.press].jump === "none" && n > data.press)
        return ["Both runners are falling", "B landed at boundary 12, but the press at tick " + data.press +
            " came " + (data.press < first ? "before landing." : "after losing support.") + " Try tick 12."]
    return ["B is in the air", "The first change was at boundary " + first + ". Inspect movement to compare the two positions and velocities."]
}

function openLab({compare, terrain}) {
    const draw = shoreView()
    const lanes = [describeLane("original", "Original", "A", draw), describeLane("trial", "Trial", "B", draw)]
    const markers = Array.from({length: 23}, () => get("marks").appendChild(document.createElement("i")))
    const presets = document.querySelectorAll(".presets button")
    const movement = get("movement")
    for (const id of ["arrival", "outgoing"])
        get(id).append(get("trace").content.cloneNode(true))
    let data, n = 12, inspect = false, playing = 0

    function show(current) {
        n = Math.min(22, Math.max(current, 0))
        get("boundary").value = n
        get("when").textContent = n
        get("prev").disabled = n === 0
        get("next").disabled = n === 22
        for (const render of lanes) render(data, n, inspect)
        const [title, reason] = explain(data, n)
        get("result").textContent = title
        get("reason").textContent = reason
        if (!movement.hidden) {
            get("arrival").hidden = n === 0
            if (n > 0) inspectStep(get("arrival"), data, n - 1, "Arrival")
            inspectStep(get("outgoing"), data, n, "Next step")
        }
    }
    function stop() {
        clearInterval(playing)
        playing = 0
        get("play").setAttribute("aria-label", "Play")
        get("play").title = "Play"
        get("play").querySelector("use").setAttribute("href", "#playIcon")
        get("finding").setAttribute("aria-live", "polite")
    }
    function seek(current) {
        stop()
        show(current)
    }
    function edit(width, press) {
        stop()
        try {
            data = compare(width, press)
            get("error").hidden = true
        } catch (error) {
            if (!data) throw error
            get("error").textContent = "Could not replay the edit. The previous comparison is still open."
            get("error").hidden = false
        }
        get("width").value = data.ledge.width
        get("press").value = data.press
        get("widthValue").value = pixels(data.ledge.width)
        get("pressValue").value = "Tick " + data.press
        get("first").disabled = data.first_difference === null
        for (const button of presets) {
            const chosen = Number(button.dataset.width) === data.ledge.width || Number(button.dataset.press) === data.press
            button.setAttribute("aria-pressed", String(chosen))
        }
        markers.forEach((mark, i) => mark.classList.toggle("jump", !!(data.original.ticks[i]?.input & 4)))
        show(n)
    }

    for (const button of presets)
        button.onclick = () => edit(Number(button.dataset.width ?? data.ledge.width), Number(button.dataset.press ?? data.press))
    get("width").oninput = () => edit(get("width").valueAsNumber, data.press)
    get("press").oninput = () => edit(data.ledge.width, get("press").valueAsNumber)
    get("first").onclick = () => seek(data.first_difference)
    get("pressAt").onclick = () => seek(data.press)
    get("prev").onclick = () => seek(n - 1)
    get("next").onclick = () => seek(n + 1)
    get("boundary").oninput = () => seek(get("boundary").valueAsNumber)
    get("boxes").onclick = () => {
        inspect = !inspect
        get("boxes").setAttribute("aria-pressed", String(inspect))
        seek(n)
    }
    get("play").onclick = () => {
        if (playing) return stop()
        if (n === 22) show(0)
        get("play").setAttribute("aria-label", "Pause")
        get("play").title = "Pause"
        get("play").querySelector("use").setAttribute("href", "#pauseIcon")
        get("finding").setAttribute("aria-live", "off")
        playing = setInterval(() => {
            show(n + 1)
            if (n === 22) stop()
        }, 180)
    }
    document.addEventListener("visibilitychange", () => { if (document.hidden) stop() })
    get("inspect").onclick = () => {
        movement.hidden = !movement.hidden
        get("inspect").setAttribute("aria-expanded", String(!movement.hidden))
        seek(n)
    }
    function save(name, type, contents) {
        stop()
        try {
            const url = URL.createObjectURL(new Blob([contents()], {type}))
            setTimeout(() => URL.revokeObjectURL(url), 10000)
            const link = document.createElement("a")
            link.download = name
            link.href = url
            link.click()
            get("error").hidden = true
        } catch {
            get("error").textContent = "Could not start the download. The comparison is still open."
            get("error").hidden = false
        }
    }
    get("save").onclick = () => save("ledges-" + data.ledge.width + "-" + data.press + ".json",
        "application/json", () => JSON.stringify(data) + "\n")
    get("map").onclick = () => save("ledges-" + data.ledge.width + ".fwtm",
        "application/octet-stream", () => terrain(data.ledge.width))
    get("reset").onclick = () => {
        inspect = false
        get("boxes").setAttribute("aria-pressed", "false")
        movement.hidden = true
        get("inspect").setAttribute("aria-expanded", "false")
        n = 12
        edit(13, 12)
    }
    edit(13, 12)
    get("boot").hidden = true
    document.querySelector("main").hidden = false
}

try {
    const bytes = Uint8Array.from(atob(get("module").textContent), c => c.charCodeAt(0))
    openLab(await createLedgeTrial(bytes))
} catch {
    get("boot").textContent = "Could not open Ledge lab. Use a browser with WebAssembly or rebuild ledges.html."
}
