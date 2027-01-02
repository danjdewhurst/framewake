// All labels, components, field types and bounds come from the game. Keep
// the controls mounted on a seek so a keyboard or touch draft retains focus.
const entityKey = id => id.birth_run + "." + id.serial
function projectRow(rows, entity, field) {
    return rows?.find(row => entityKey(row.entity) === entityKey(entity) && row.field === field)
}
function valueOfRow(value) { return Object.values(value)[0][0] }
function valueLabel(value) {
    if (value.Bool) return value.Bool[0] ? "Yes" : "No"
    if (value.Asset) {
        const asset = value.Asset[0]
        return asset.project + "/" + asset.id + " · v" + asset.revision
    }
    return String(valueOfRow(value))
}

function projectInspector(send, pause, tools) {
    const root = el("deskValues"), form = el("deskEdit"), fields = el("deskFields")
    let selected, readings, drafts, current
    function dirty() {
        let changed = false
        for (const {input, original, type} of drafts) {
            const edited = type === "Bool" ? input.checked !== original : input.valueAsNumber !== original
            input.classList.toggle("changed", edited)
            changed ||= edited
        }
        el("deskApply").disabled = el("deskReset").disabled = !changed
        tools.changed()
    }
    const draftOf = ({input, type}) => type === "Bool" ? input.checked : input.valueAsNumber
    // What a tool may know and do: the values in the form, and how to put others there.
    tools.attach({
        question() {
            if (!current || !drafts.length || drafts.some(draft => Number.isNaN(draftOf(draft)))) return null
            const {state, scene} = current, subjects = scene.groups.flatMap(group => group.subjects)
            const rows = state.rows.filter(row => !row.value.Asset).map(row => {
                const draft = entityKey(row.entity) === entityKey(selected.id) && drafts.find(item => item.field.id === row.field)
                return draft ? {...row, value: {[draft.type]: {0: draftOf(draft)}}} : row
            })
            return {game: scene.game, width: scene.width, height: scene.height, entity: selected.id, subjects, rows}
        },
        values: ids => ids.map(id => draftOf(drafts.find(draft => draft.field.id === id))),
        fill(values) {
            for (const [id, value] of values) {
                const {input, type} = drafts.find(draft => draft.field.id === id)
                if (type === "Bool") input.checked = value
                else input.value = value
            }
            dirty()
        }
    })
    function populate(subject, state, scene) {
        selected = subject
        current = {state, scene}
        el("deskEntity").textContent = subject.name
        el("deskKey").textContent = "ID " + entityKey(subject.id)
        root.replaceChildren()
        fields.replaceChildren()
        readings = []
        drafts = []
        const locked = state.summary && !state.selection.trial
        let lastSection, lastEdit
        for (const field of subject.fields) {
            const row = projectRow(state.rows, subject.id, field.id)
            if (!field.editable || locked || row.value.Asset) {
                if (lastSection !== field.component) root.append(make("h4", field.component))
                lastSection = field.component
                const line = make("div"), output = make("output")
                line.className = "deskRow"
                output.setAttribute("aria-label", field.name)
                output.setAttribute("aria-live", "off")
                line.append(make("span", field.name), output)
                root.append(line)
                readings.push({field, output})
                continue
            }
            if (lastEdit !== field.component) fields.append(make("h4", field.component))
            lastEdit = field.component
            const line = make("div"), label = make("label", field.name), input = make("input")
            line.className = "deskField"
            input.id = label.htmlFor = "deskField" + field.id
            const type = Object.keys(row.value)[0], original = valueOfRow(row.value)
            if (type === "Bool") {
                input.type = "checkbox"
                input.defaultChecked = original
            } else {
                input.type = "number"
                input.required = true
                input.defaultValue = original
                const {min, max} = field.kind[type]
                input.min = min
                input.max = max
                input.title = min + " to " + max + " " + field.unit
            }
            line.append(label, make("small", field.unit), input)
            fields.append(line)
            drafts.push({field, input, type, original})
        }
        form.hidden = drafts.length === 0
        el("deskHint").textContent = scene.groups.find(group => group.subjects.includes(subject)).hint
        dirty()
    }
    function update(subject, state, scene, rebuild) {
        if (subject !== selected || rebuild) populate(subject, state, scene)
        for (const {field, output} of readings) {
            const here = valueLabel(projectRow(state.rows, subject.id, field.id).value)
            const other = projectRow(state.other, subject.id, field.id)
            const changed = other && valueLabel(other.value) !== here
            const unit = field.unit ? " " + field.unit : ""
            output.classList.toggle("changed", Boolean(changed && state.selection.trial))
            output.textContent = here + unit
            if (changed && state.selection.trial)
                output.prepend(make("span", valueLabel(other.value) + " → "))
        }
    }
    form.oninput = dirty
    form.onfocusin = pause
    // The browser puts the old values back only after this event, and after its microtasks.
    form.onreset = () => setTimeout(dirty)
    form.onsubmit = event => {
        event.preventDefault()
        const rows = []
        for (const {field, input, type, original} of drafts) {
            const value = type === "Bool" ? input.checked : input.valueAsNumber
            if (value !== original) rows.push({entity: selected.id, field: field.id, value: {[type]: {0: value}}})
        }
        // A game can refuse a valid number in combination with the rest of
        // the scene. Leave the inspector showing the last accepted values.
        if (rows.length && !send({Edit: {rows}})) form.reset()
    }
    // Copy the values that are not applied yet. Call the result to put them
    // back into a rebuilt form for the same subject.
    function keep() {
        const values = new Map(drafts?.map(({field, input}) => [field.id, [input.checked, input.value]]))
        return () => {
            for (const {field, input} of drafts)
                if (values.has(field.id)) [input.checked, input.value] = values.get(field.id)
            dirty()
        }
    }
    return {update, keep}
}

function projectButtons(scene, mask) {
    return scene.buttons.filter((name, i) => mask & (1 << i)).join(" + ") || "None"
}

function projectEvents(scene, subjects, events) {
    return events.map(({Event: {kind, entity, value}}) => {
        const who = entity ? " · " + subjects.get(entityKey(entity)).name : ""
        return scene.events[kind-1] + who + (value === 1 ? "" : " (" + value + ")")
    }).join(", ") || "None"
}

// Show at most 32 values so a large decision cannot hide the result below it.
function decisionValues(decision) {
    const values = new Map()
    function visit(value, path) {
        if (values.size === 32) return
        if (value !== null && typeof value === "object") {
            for (const [key, item] of Object.entries(value))
                visit(item, [...path, Array.isArray(value) ? String(Number(key) + 1) : key.replaceAll("_", " ") || "(no name)"])
        } else if (path.length) {
            const name = path.join(" · ")
            values.set(name[0].toUpperCase() + name.slice(1),
                typeof value === "boolean" ? (value ? "Yes" : "No") : String(value ?? "None"))
        }
    }
    visit(decision, [])
    return values
}

// Each column describes one played transition. Leave unplayed steps out
// of the table, including the final boundary of a shorter recording.
function projectExplanation({scene, boundary, selection, original, trial, changed_pixels}, subjects) {
    const box = document.createDocumentFragment(), table = make("table")
    const current = selection.trial ? trial : original
    const side = selection.trial ? "Trial" : "Original"
    const columns = []
    const heading = table.createTHead().insertRow()
    function label(line, text, scope) {
        const header = make("th", text)
        header.scope = scope
        line.append(header)
    }
    table.createCaption().textContent = "Tick " + boundary + " → Boundary " + current.explanation.boundary +
        " · " + side + " selected"
    label(heading, "Recorded step", "col")
    for (const [name, take] of [["Original", original], ["Trial", trial]]) {
        if (name === "Trial" && !current.state.summary) continue
        if (!take) box.append(make("p", name + " did not reach boundary " + boundary + ". Its result is unknown."))
        else if (!take.explanation) box.append(make("p", name + " ended at boundary " + boundary + ". No outgoing tick."))
        else {
            label(heading, name, "col")
            columns.push(take)
        }
    }
    if (selection.pending !== null)
        box.append(make("p", "Staged input (" + projectButtons(scene, selection.pending) + ") is excluded."))
    const body = table.createTBody()
    function row(name, describe) {
        const line = body.insertRow()
        label(line, name, "row")
        const values = columns.map(({explanation: step, state}) => describe(step.decision, step, state))
        if (values.length === 2 && values[0] !== values[1]) line.className = "different"
        for (const value of values) line.insertCell().textContent = value
    }
    const vector = v => "(" + v.x + ", " + v.y + ") px"
    row("Played input", (_, step) => projectButtons(scene, step.input))
    const decision = current.explanation.decision
    // Only the built-in games have their own layout. Another game can use the
    // same key for something else.
    if (scene.version.game === 1) {
        const unit = body.insertRow().insertCell()
        unit.colSpan = columns.length + 1
        unit.textContent = "Lighting · squared distance / squared limit (px²)"
        for (const {id} of decision.lamps) {
            row("Lantern " + (id+1), d => {
                const lamp = d.lamps.find(item => item.id === id)
                return lamp.distance_squared + " / " + lamp.threshold_squared +
                    (lamp.lit_this_step ? " · Lit now" : " · Unchanged")
            })
        }
        row("Requested motion", d => vector(d.requested))
        row("After bounds", d => vector(d.clamped))
    } else if (scene.version.game === 2) {
        row("Jump support", d => ({ground: "Ground", grace: "Grace", unsupported: "Unsupported"})[d.support])
        row("Jump", d => ({press: "On press", buffer: "From buffer", none: "No jump"})[d.jump])
        row("Grace (ticks)", d => d.before.grace + " → " + d.after.grace)
        row("Buffer (ticks)", d => d.before.buffer + " → " + d.after.buffer)
        row("Requested motion", d => vector(d.requested))
        row("Resolved motion", d => vector(d.resolved))
    } else {
        // Another game can return any JSON. Name each value by its keys.
        const steps = columns.map(({explanation}) => decisionValues(explanation.decision))
        for (const name of new Set(steps.flatMap(step => [...step.keys()])))
            row(name, decision => decisionValues(decision).get(name) ?? "None")
    }
    row("Events", (_, step) => projectEvents(scene, subjects, step.events))
    row("Result", (_, step) => step.status)
    // Align by field identity even when only one take changed that field.
    const changes = new Map()
    for (const {explanation} of columns) {
        for (const {before} of explanation.changes)
            changes.set(entityKey(before.entity) + "." + before.field, before)
    }
    for (const {entity, field} of changes.values()) {
        const item = subjects.get(entityKey(entity)), spec = item.fields.find(f => f.id === field)
        row(item.name + " · " + spec.name, (_, step, state) => {
            const change = step.changes.find(c => entityKey(c.before.entity) === entityKey(entity) && c.before.field === field)
            const value = valueLabel(projectRow(state.rows, entity, field).value)
            return value + (change ? " → " + valueLabel(change.after) : "") + (spec.unit ? " " + spec.unit : "")
        })
    }
    box.append(table)
    if (changed_pixels !== null)
        box.append(make("p", "Boundary " + boundary + " · " + changed_pixels + " differing pixels before the step."))
    const save = current.state.summary ? "Choose Save trial." : "Download Original under Recordings."
    box.append(make("p", save + " In the download folder, replace SAVED_FILE with the actual download name, " +
        "including any added number. Choose a new directory for NEW_DIR."),
        make("code", "wake studio export 'SAVED_FILE' " + boundary + " NEW_DIR"))
    return box
}

function projectComparison(state, scene, subjects, go) {
    const {summary} = state, box = el("deskDiff"), coverage = el("deskCoverage")
    box.replaceChildren()
    coverage.replaceChildren()
    const range = el("deskRange")
    if (!summary) {
        range.textContent = "Original · 0–" + state.end
        const hint = make("div", "Apply an input, rule or level change to start a trial. Both runs replay from the start.")
        hint.className = "note"
        box.append(hint)
        return
    }
    const {observed, first, first_events, first_input} = summary, {fields, facts, inputs} = observed
    range.textContent = "Boundaries 0–" + observed.common_through
    function button(title, [before, after], tick, where, entity, highlight = false) {
        const node = make("button"), label = make("span", title)
        node.className = "event" + (highlight ? " focus" : "")
        const values = make("small")
        values.append(make("em", before), " → " + after)
        label.append(values)
        node.setAttribute("aria-description", "Original " + before + ". Trial " + after + ".")
        node.append(make("i"), label, make("b", where + " " + tick))
        node.onclick = () => go(tick, entity)
        box.append(node)
    }
    function difference(delta) {
        const {entity, field, value} = delta.before
        const item = subjects.get(entityKey(entity))
        const title = item.name + " · " + item.fields.find(f => f.id === field).name
        return [title, [valueLabel(value), valueLabel(delta.after)]]
    }
    if (first) {
        const [title, value] = difference(first)
        button("First field · " + title, value, fields.first, "Boundary", first.before.entity, true)
    } else {
        const note = make("div", "Observed fields match at every shared boundary.")
        note.className = "note"
        box.append(note)
    }
    if (first_events) {
        const describe = events => projectEvents(scene, subjects, events)
        button("First event change", [describe(first_events.before), describe(first_events.after)], facts.first, "Boundary")
    }
    if (first_input) {
        const describe = mask => projectButtons(scene, mask)
        const {tick, before, after} = first_input
        if (inputs.changed) button("First input change", [describe(before), describe(after)], tick, "Tick")
        else box.append(make("div", "Input edited at tick " + tick + ", beyond the shared recording."))
    }
    for (const change of summary.settings) {
        const [title, value] = difference(change)
        button(title, value, 0, "From", change.before.entity)
    }
    const changed = fields.changed
    coverage.append("Fields differ at " + changed + " of " + (fields.same + changed) + " boundaries")
    if (changed > 1) {
        const last = make("button", "Last at " + fields.last)
        last.className = "flat"
        last.onclick = () => go(fields.last)
        coverage.append(" · ", last)
    }
    const count = (n, single, plural) => n + " " + (n === 1 ? single : plural)
    coverage.append(" · " + count(facts.changed, "event change", "event changes"))
    coverage.append(" · " + count(inputs.changed, "input change", "input changes"))
    if (summary.changed_inputs > inputs.changed) coverage.append(" · " + summary.changed_inputs + " edited in total")
    if (fields.unknown) {
        const side = observed.unmatched_left ? "Original" : "Trial"
        coverage.append(" · " + fields.unknown + " unpaired in " + side + " (unknown)")
    }
}
