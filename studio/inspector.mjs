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
        const {report, samples} = project, run = player.run
        const rows = []
        function eventRow(label, value, index, hint) {
            const button = make("button")
            button.className = "event"
            button.append(make("i"), make("span", label), make("b", value))
            button.onclick = () => editor.seek(index)
            button.title = hint
            rows.push({index, button})
            return button
        }
        if (run.slip >= 0)
            eventRow("Left platform", "Tick " + run.slip, run.slip + 1, "Show the first pose after walking off the edge.")
        const press = run.doc.inputs.findIndex((mask, i) => i >= run.slip && i < run.end && (mask & 4))
        if (press >= 0) eventRow("Jump pressed", "Tick " + press, press, "Show the state just before the jump input.")

        // The two reports use different field enums. A shared first change
        // needs a single stop, even when it belongs to both comparisons.
        const world = report.first_difference, first = samples.first_difference
        const field = diff => diff.field.split(".").at(-1)
        const shared = first && world && first.boundary === world.boundary && field(first) === field(world)
        function difference(diff, hint) {
            const name = field(diff), at = diff.boundary
            const label = name === "Pending" ? "Jump buffer" : name.replace(/([a-z])([A-Z])/g, "$1 $2")
            const button = eventRow(label + " differs", "Boundary " + at, at, hint)
            button.classList.add("focus")
            const column = {PositionX: 0, PositionY: 1, VelocityX: 2, VelocityY: 3,
                Grounded: 4, Jumped: 5, Outcome: 6, Ceiling: 8, Wall: 9, Grace: 10, Pending: 11}[name]
            if (column === undefined) return
            function value(take) {
                const n = take.at(at)[column]
                if (name === "Outcome") return ["Playing", "Fell", "Arrived"][n]
                if ([4, 5, 8, 9].includes(column)) return n ? "Yes" : "No"
                return String(n)
            }
            const a = value(project.original), b = value(project.trial)
            const pair = make("small", a + " → ")
            pair.append(make("em", b))
            pair.setAttribute("aria-hidden", "true")
            button.querySelector("span").append(pair)
            button.title += ". Original " + a + ". Trial " + b + "."
            button.setAttribute("aria-description", button.title)
        }
        if (first && !shared) difference(first, "First courier difference")
        if (world) difference(world, shared ? "First courier and world difference" : "First world difference")
        else eventRow("Worlds match", "0–" + report.compared_through, report.compared_through,
            "Position and velocity match. The world excludes the controller and scenery.")
        rows.sort((a, b) => a.index - b.index)
        el("events").replaceChildren(...rows.map(row => row.button))

        el("coverage").textContent = "Boundaries 0–" + samples.compared_through
        const interval = el("interval"), count = samples.different_boundaries
        interval.textContent = count ? count + (count === 1 ? " boundary differs" : " boundaries differ") : "Courier states match"
        if (count > 1) {
            const last = make("button", "Last at " + samples.last_difference)
            last.title = "Show the last shared boundary where the courier states differ."
            last.onclick = () => editor.seek(samples.last_difference)
            interval.append(" · ", last)
        }
        const tail = samples.unmatched_a || samples.unmatched_b
        if (tail) interval.append(" · " + tail + " extra in " + (samples.unmatched_a ? "Original" : "Trial"))
    }
    return {configure, pose, comparison}
}
