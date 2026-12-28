// This dialog only has access to the two checked replays. Closing it drops
// the listeners and their Wasm instances, leaving the player's slots alone.
function showComparison(view) {
    const dialog = el("comparison"), cursor = el("pairCursor")
    const {fork, baseline, candidate, boundaries, comparison} = view.summary
    const {first, last, field, left, right, differing, unmatched} = comparison
    const end = baseline.end
    const image = new ImageData(WIDTH, HEIGHT)
    let zoom = true
    cursor.max = end
    el("zoomPair").setAttribute("aria-pressed", true)
    const lead = el("firstChange")
    if (first === null) lead.textContent = "No change in the recorded steps."
    else {
        const key = document.createElement("code")
        key.textContent = field
        const values = document.createElement("strong")
        values.textContent = `${left} → ${right}`
        lead.replaceChildren(`First change at boundary ${first}`, key, values)
    }
    el("pairExtent").textContent = `${differing} of ${candidate.end} shared steps differ.` +
        (unmatched ? ` ${unmatched} unmatched in the original.` : "")

    const marks = el("differences")
    marks.width = end
    const strip = marks.getContext("2d")
    strip.fillStyle = "#ffdf76"
    for (const boundary of boundaries) strip.fillRect(boundary - 1, 0, 1, 1)
    strip.fillStyle = "#8485a5"
    strip.fillRect(candidate.end, 0, unmatched, 1)

    const nav = el("boundaries")
    nav.replaceChildren()
    function jump(label, at) {
        const button = document.createElement("button")
        button.textContent = label + " " + at
        button.value = at
        nav.append(button)
    }
    jump("Fork", fork)
    if (first !== null && first !== end) jump("First", first)
    if (last !== null && last !== first && last !== end) jump("Last", last)
    if (unmatched && last !== candidate.end) jump("Trial end", candidate.end)
    jump("End", end)

    // Use the same crop on each side. Widen both views when the two
    // positions are far apart so that separation stays visible.
    function crop(a, b) {
        const low = Math.min(a.y, b.y), high = Math.max(a.y, b.y)
        const scale = !zoom ? 1 : high - low <= 30 ? 4 : high - low <= 84 ? 2 : 1
        const w = WIDTH / scale, h = HEIGHT / scale
        const x = Math.max(0, a.x + 5 - w / 2)
        const y = Math.max(0, Math.min(HEIGHT - h, Math.round((low + high + 8 - h) / 2)))
        return {x, y, w, h}
    }

    function paint(side, at, report, area) {
        const pane = el(side), canvas = pane.querySelector("canvas")
        const status = pane.querySelector("div span")
        const caption = pane.querySelector("figcaption"), events = pane.querySelector("p")
        pane.dataset.state = report?.status ?? "missing"
        canvas.hidden = caption.hidden = events.hidden = !report
        if (!report) {
            status.textContent = "No step"
            el("noTrial").textContent = "Trial ended at " + candidate.end
            return
        }
        view.paint(side, at, image.data)
        if (canvas.width !== area.w || canvas.height !== area.h) {
            canvas.width = area.w
            canvas.height = area.h
        }
        canvas.getContext("2d").putImageData(image, -area.x, -area.y)
        status.textContent = !at ? "Start" : {playing: "Flying", lost: "Lost", won: "Won"}[report.status]
        const y = report.before.position.y
        caption.querySelector("b").textContent = at ? `Y ${y} → ${report.after.position.y}` : "Y " + y
        caption.querySelector("span").textContent = at ? `Lights ${report.score}/12` : ""
        events.textContent = at ? report.events.map(eventLabel).join(" → ") || "Free flight" : "Before tick 0"
    }

    function disable(id, disabled) {
        const button = el(id)
        // A disabled button loses focus to the document outside the dialog.
        if (disabled && document.activeElement === button) cursor.focus({preventScroll: true})
        button.disabled = disabled
    }
    function seek(at) {
        if (at < 0 || at > end) return
        const index = at ? at - 1 : 0
        const a = view.tick("baseline", index)
        const b = at <= candidate.end ? view.tick("candidate", index) : null
        const pose = at ? "after" : "before"
        const area = crop(a[pose].position, (b ?? a)[pose].position)
        paint("baseline", at, a, area)
        el("noTrial").hidden = !!b
        paint("candidate", at, b, area)
        cursor.value = at
        cursor.setAttribute("aria-valuetext", `Boundary ${at} of ${end}`)
        el("pairStep").textContent = at ? `Tick ${index} → ${at}` : "Boundary 0"
        el("pairInput").textContent = at ? "Input · " + inputLabel(a.input) : "Before input"
        const position = boundaries.indexOf(at)
        el("pairMatch").textContent = !b ? "Unmatched" : position < 0 ? "Match" :
            `Change ${position + 1} of ${differing}`
        el("pairMatch").classList.toggle("different", position >= 0)
        disable("pairBack", at === 0)
        disable("pairNext", at === end)
        disable("prevChange", first === null || first >= at)
        disable("nextChange", last === null || last <= at)
        for (const button of nav.children) button.setAttribute("aria-current", +button.value === at)
    }

    seek(first ?? fork)
    const listeners = new AbortController()
    function on(target, type, callback) {
        target.addEventListener(type, callback, {signal: listeners.signal})
    }
    on(el("closePair"), "click", () => dialog.close())
    on(el("zoomPair"), "click", () => {
        zoom = !zoom
        el("zoomPair").setAttribute("aria-pressed", zoom)
        seek(cursor.valueAsNumber)
    })
    on(cursor, "input", () => seek(cursor.valueAsNumber))
    on(nav, "click", event => {
        if (event.target.tagName === "BUTTON") seek(+event.target.value)
    })
    on(el("pairBack"), "click", () => seek(cursor.valueAsNumber - 1))
    on(el("pairNext"), "click", () => seek(cursor.valueAsNumber + 1))
    on(el("prevChange"), "click", () => seek(boundaries.findLast(n => n < cursor.valueAsNumber)))
    on(el("nextChange"), "click", () => seek(boundaries.find(n => n > cursor.valueAsNumber)))
    on(dialog, "keydown", event => {
        if (event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return
        const action = {ArrowLeft: "pairBack", ArrowRight: "pairNext",
            BracketLeft: "prevChange", BracketRight: "nextChange"}[event.code]
        if (action) {
            event.preventDefault()
            el(action).click()
        }
    })
    dialog.addEventListener("close", () => listeners.abort(), {once: true})
    dialog.showModal()
    dialog.scrollTop = 0
}
