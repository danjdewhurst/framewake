function describeMovement(step) {
    const {before, after, input, jump, support, requested, resolved} = step
    const ticks = n => n + (n === 1 ? " tick" : " ticks")
    const buttons = ["Left", "Right", "Jump"].filter((_, i) => input & (1 << i))
    const title = "Tick " + step.tick + " · " + (buttons.join(" + ") || "No input")
    const footing = support === "ground" ? "On ground" :
        support === "grace" ? ticks(before.grace) + " of grace" : "No ground or grace"
    const details = []
    if (jump === "press") details.push(footing, "Jumped on press")
    else if (jump === "buffer") details.push(footing, "Jumped from buffer")
    else if (input & 4) details.push(footing, "No jump")
    else if (step.walked_off) details.push("Walked off the platform", ticks(after.grace) + " of grace")
    else if (before.buffer && !after.buffer) details.push("Buffered press expired")
    else if (before.grounded && !resolved.y) details.push("On ground")
    else if (!after.grounded) {
        details.push(support === "grace" ? footing : "Airborne")
        if (resolved.y) details.push(resolved.y < 0 ? "Rising" : "Falling")
    }
    // A fast step can reach a lower platform with both endpoints grounded.
    if (after.grounded && (!before.grounded || resolved.y > 0)) details.push("Landed")
    for (const axis of ["x", "y"]) {
        // The floor cancels gravity on every ordinary walking tick.
        if (axis === "y" && before.grounded && after.grounded && requested.y > 0 && !resolved.y) continue
        if (requested[axis] !== resolved[axis])
            details.push(axis.toUpperCase() + " clipped from " + requested[axis] + " to " + resolved[axis] + " px")
    }
    let result = "Boundary " + after.boundary + " · X " + after.x + " · Y " + after.y
    if (after.buffer) result += " · Buffered for " + ticks(after.buffer)
    return {title, detail: details.join(" · "), result}
}

function setupInspector(editor, engine) {
    const {project, player} = editor
    const rules = [
        ["speed", "Run speed", "px/tick", "Horizontal distance per tick."],
        ["gravity", "Gravity", "px/tick²", "Downward velocity change each tick."],
        ["jump_speed", "Jump speed", "px/tick", "Upward speed on a successful jump."],
        ["grace", "Jump grace", "ticks", "Extra time to jump after walking off a pier."],
        ["buffer", "Jump buffer", "ticks", "How long a press waits for the next landing."]
    ]
    const fields = rules.map(([key, name, unit, tip], index) => {
        const row = make("div"), label = make("label", name), input = make("input")
        const minus = make("button", "−"), plus = make("button", "+"), group = make("div")
        row.className = "rule"
        row.title = tip
        input.id = "rule-" + key
        label.htmlFor = input.id
        input.type = "number"
        input.step = 1
        input.min = index < 3 ? 1 : 0
        input.max = index < 3 ? 64 : 120
        minus.setAttribute("aria-label", "Decrease " + name.toLowerCase())
        plus.setAttribute("aria-label", "Increase " + name.toLowerCase())
        function change(value) {
            if (!Number.isInteger(value) || value < +input.min || value > +input.max) {
                notice("Enter a whole number from " + input.min + " to " + input.max + ".", true)
                input.value = player.run.doc.rules[key]
                return
            }
            editor.edit([[7, index, value]])
        }
        minus.onclick = () => change(+input.value - 1)
        plus.onclick = () => change(+input.value + 1)
        input.onchange = () => change(input.valueAsNumber)
        input.onkeydown = event => { if (event.key === "Enter") input.blur() }
        group.append(minus, input, plus)
        row.append(label, make("small", unit), group)
        el("rules").append(row)
        return {key, input, minus, plus, row}
    })
    on("resetRules", () => {
        editor.edit(rules.map(([key], index) => [7, index, project.original.doc.rules[key]]))
    })
    function configure() {
        const readonly = !editor.editable
        let changed = false
        for (const {key, input, minus, plus, row} of fields) {
            const n = player.run.doc.rules[key]
            const different = n !== project.original.doc.rules[key]
            row.classList.toggle("changed", different)
            changed ||= different
            input.value = n
            input.disabled = readonly
            minus.disabled = readonly || n <= +input.min
            plus.disabled = readonly || n >= +input.max
        }
        el("resetRules").disabled = readonly || !changed
        el("ruleHint").textContent = player.live ? "Finish the take before editing movement." :
            readonly ? "Original is locked. Select Trial to change a rule." :
            "Changes replay the same buttons from spawn. Jump grace extends the time to jump after leaving a pier."
    }
    function explain() {
        const {run, tick, live, playing} = player
        const box = el("explanation")
        if (editor.tab !== "inspect") return
        if (live || playing) {
            const message = live ? "Keep or discard the take to inspect a tick." : "Pause to inspect a tick."
            if (box.textContent !== message) box.textContent = message
        } else if (tick === run.end) {
            box.replaceChildren(make("b", "Final boundary " + tick),
                run.doc.inputs.length > tick ? "Remaining inputs were not played." : "No next tick.")
        } else {
            try {
                const {title, detail, result} = describeMovement(engine.explain(run, tick))
                box.replaceChildren(make("b", title), detail, make("br"), make("span", result))
            } catch {
                box.textContent = "Cannot explain tick " + tick + "."
            }
        }
    }
    function pose() {
        const {run, tick} = player, row = run.at(tick)
        for (const [i, id] of ["px", "py", "vx", "vy"].entries()) el(id).textContent = row[i]
        const status = el("pose")
        status.textContent = row[6] === 2 ? "Arrived" : row[6] ? "Fell" : row[4] ? "Grounded" : "Airborne"
        status.dataset.kind = row[6] === 1 ? "fall" : row[4] ? "land" : "air"
        status.title = "Grace left " + row[10] + " · Buffered press " + row[11] + " · Wall " + !!row[9] + " · Ceiling " + !!row[8]
        explain()
        const input = player.live ? tick - 1 : tick
        const mask = run.doc.inputs[input] ?? 0
        el("inputLabel").textContent = input < 0 ? "Ready" : input < run.end ? "Input " + input : "End of run"
        for (const [i, id] of ["left", "right", "jump"].entries()) {
            el(id).classList.toggle("active", input < run.end && !!(mask & (1 << i)))
        }
    }
    function comparison() {
        const report = project.report, diff = report.first_difference, run = player.run
        const events = el("events")
        events.replaceChildren()
        function eventRow(label, value, index, hint, focus = false) {
            const button = make("button")
            button.className = focus ? "event focus" : "event"
            button.append(make("i"), make("span", label), make("b", value))
            button.onclick = () => editor.seek(index)
            button.title = hint
            events.append(button)
        }
        if (run.slip >= 0)
            eventRow("Left platform", "Tick " + run.slip, run.slip + 1, "Show the first pose after walking off the edge.")
        const press = run.doc.inputs.findIndex((mask, i) => i >= run.slip && i < run.end && (mask & 4))
        if (press >= 0) eventRow("Jump pressed", "Tick " + press, press, "Show the state just before the jump input.")
        if (diff) {
            const field = diff.field.replace("Field.", "").replace(/([a-z])([A-Z])/g, "$1 $2")
            eventRow(field + " differs", "Boundary " + diff.boundary, diff.boundary,
                "First world difference at entity slot " + diff.slot, true)
        } else {
            eventRow("Worlds match", "0–" + report.compared_through, report.compared_through,
                "Comparison includes both endpoints. Controller state and scenery are excluded.")
        }
        const tail = report.unmatched_a || report.unmatched_b
        const suffix = tail ? " · " + tail + " extra in " + (report.unmatched_a ? "Original" : "Trial") : ""
        el("interval").textContent = "Compared 0–" + report.compared_through + suffix
        el("interval").title = "Shared interval 0–" + report.common_through + ". Only world state is compared."
    }
    return {configure, pose, comparison}
}
