// Inspect a saved copy, including the redo tail. Only Retry moves the
// active cursor. Blood still validates the whole voyage for each query.
function turnInspector(game, current, retry) {
    const dialog = byId("turns"), slider = byId("selectOrder")
    const layout = dialog.querySelector(".turn-layout"), retryButton = byId("retryOrder")
    const previous = byId("prevOrder"), next = byId("nextOrder")
    const preview = byId("turnMap"), list = byId("turnLog")
    const orders = {N: "North", E: "East", S: "South", W: "West", ".": "Wait"}
    const point = p => `(${p.x}, ${p.y})`
    const route = actor => actor.before.x === actor.after.x && actor.before.y === actor.after.y
        ? `Stayed at ${point(actor.after)}` : `${point(actor.before)} → ${point(actor.after)}`
    let parent, run, bytes, report, after, image

    function entry(icon, label, value, detail) {
        const item = document.createElement("li")
        const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg")
        const use = document.createElementNS(svg.namespaceURI, "use")
        use.setAttribute("href", "#" + icon)
        svg.append(use)
        item.className = icon
        const name = document.createElement("strong")
        name.textContent = label
        const data = document.createElement("span")
        data.textContent = value
        item.append(svg, name, data)
        if (detail) {
            const reason = document.createElement("p")
            reason.textContent = detail
            item.append(reason)
        }
        list.append(item)
    }

    function describe() {
        text("orderName", orders[report.order])
        text("skiffRoute", route(report))
        text("turnScore", report.lanterns + " / 3")
        text("turnPursuit", report.pursuit ? "Pursuit turn" : "Rest turn")
        let title = report.pursuit ? "Patrol on watch" : "Patrol at rest"
        list.replaceChildren()
        for (const event of report.events) {
            if (event.Pickup) {
                title = "Lantern aboard"
                entry("lantern", "Lantern " + event.Pickup.lanterns, point(event.Pickup.at))
            } else if (event.GateOpened) {
                title = "Gates opened"
                entry("gate", "Gate opened", point(event.GateOpened.at))
            } else if (event.Patrol) {
                const p = event.Patrol
                const reason = p.capture === "at_start" ? "The patrol started on your destination cell." :
                    p.capture === "after_motion" ? "The patrol moved onto your cell." : ""
                entry("flag", "Patrol " + p.index, route(p), reason)
            } else if (event.Exit) {
                title = event.Exit.admitted ? "Safe in port" : "Exit refused"
                entry("sail", "Lighthouse", event.Exit.admitted ? "Arrived" : "Needs 3 lanterns")
            } else if (event === "TimedOut") {
                entry("timer", "Time limit", "512 turns")
            }
        }
        if (report.state === "captured") title = "Patrol caught you"
        if (report.state === "timed_out") title = "Out of time"
        text("turnOutcome", title)
        byId("turnOutcome").dataset.state = report.state
    }

    // Render the two actual boards with the current art pack. Corner marks
    // identify the cells in the report without covering the sprites.
    function paint() {
        const turn = report.turn + Number(after)
        text("orderProgress", `${turn} / ${run.end}`)
        const ctx = preview.getContext("2d", {alpha: false})
        image ??= ctx.createImageData(WIDTH, HEIGHT)
        game.paint(run, turn, image.data)
        ctx.putImageData(image, 0, 0)
        function mark(p, color, inset) {
            const left = p.x * 24, top = p.y * 24
            ctx.beginPath()
            for (const x of [-1, 1]) for (const y of [-1, 1]) {
                const a = left + 12 + x * (12 - inset), b = top + 12 + y * (12 - inset)
                ctx.moveTo(a - 6 * x, b)
                ctx.lineTo(a, b)
                ctx.lineTo(a, b - 6 * y)
            }
            ctx.strokeStyle = "#071923"
            ctx.lineWidth = 3
            ctx.stroke()
            ctx.strokeStyle = color
            ctx.lineWidth = 1.5
            ctx.stroke()
        }
        const phase = after ? "after" : "before"
        for (const event of report.events) {
            if (event.GateOpened) mark(event.GateOpened.at, "#ffcb79", 1)
            if (event.Patrol) mark(event.Patrol[phase], "#ff9483", 1)
        }
        mark(report[phase], "#69ebc8", 3)
        preview.setAttribute("aria-label", `Turn ${turn}, ${phase} order ${report.turn}. Skiff at ${point(report[phase])}.`)
        byId("turnBefore").setAttribute("aria-pressed", !after)
        byId("turnAfter").setAttribute("aria-pressed", after)
    }

    function displayPhase(end) {
        after = end
        try { if (report) paint() }
        catch { report = null }
        const focus = document.activeElement
        if (!report && (layout.contains(focus) || focus === retryButton)) {
            const target = slider.disabled ? dialog.querySelector(".close") : slider
            target.focus({preventScroll: true})
        }
        layout.hidden = !report
        byId("orderProgress").hidden = !report
        byId("turnError").hidden = !!report
        retryButton.disabled = !report
    }

    function select(index) {
        if (index < 0 || index >= run.end) return
        slider.value = index
        slider.setAttribute("aria-valuetext", `Order ${index}, turn ${index} to ${index + 1}`)
        text("orderIndex", "Order " + index)
        // Disabling the focused arrow would send subsequent keys to the page.
        const focused = document.activeElement
        previous.disabled = index === 0
        next.disabled = index + 1 === run.end
        if ((focused === previous || focused === next) && focused.disabled) slider.focus({preventScroll: true})
        text("turnBefore", "Before · " + index)
        text("turnAfter", "After · " + (index + 1))
        retryButton.querySelector("span").textContent = "Retry from turn " + index
        try {
            bytes ??= game.save(run)
            report = game.explain(bytes, index)
        } catch {
            report = null
        }
        if (report) describe()
        displayPhase(after)
    }
    function open(source) {
        const active = current()
        if (!active.run.end) return
        run = active.run
        parent = source
        bytes = null
        after = active.turn > 0
        text("turnTitle", game.title(run.district))
        slider.max = run.end - 1
        slider.disabled = run.end === 1
        select(Math.max(0, active.turn - 1))
        dialog.showModal()
        dialog.scrollTop = 0
    }
    on("inspectRun", () => open(byId("logbook")))
    on("inspectLast", () => open(byId("result")))
    on("turnBefore", () => displayPhase(false))
    on("turnAfter", () => displayPhase(true))
    on("prevOrder", () => select(slider.valueAsNumber - 1))
    on("nextOrder", () => select(slider.valueAsNumber + 1))
    slider.oninput = () => select(slider.valueAsNumber)
    dialog.onkeydown = event => {
        if (event.target === slider || event.altKey || event.metaKey || event.ctrlKey) return
        if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return
        event.preventDefault()
        select(slider.valueAsNumber + (event.key === "ArrowLeft" ? -1 : 1))
    }
    on("retryOrder", () => {
        const turn = report.turn
        dialog.close()
        parent.close()
        retry(turn)
    })
    dialog.onclose = () => {
        if (!dialog.open) run = bytes = report = null
    }
}
